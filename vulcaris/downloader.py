"""Resumable multi-artifact Hugging Face GGUF downloader with queue, pause/resume/delete, disk preflight, and SHA-256 recovery."""

from __future__ import annotations

import hashlib
import shutil
import threading
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from vulcaris.models import ModelSpec
from vulcaris.discovery import HubModel
from vulcaris.airlock import AIRLOCK
from vulcaris.gguf import split_part_paths
from vulcaris.provenance import legacy_record_path, record_path, write_provenance


@dataclass
class DownloadJob:
    model_id: str
    filename: str
    url: str
    dest_path: str
    artifacts: list[str] = field(default_factory=list)
    current_artifact: str = ""
    status: str = "queued"  # "queued", "downloading", "verifying", "paused", "completed", "error", "cancelled"
    bytes_downloaded: int = 0
    bytes_total: int = 0
    speed_mb_s: float = 0.0
    eta_seconds: float | None = None
    recovered_corrupt_partial: bool = False
    error: str | None = None

    @property
    def percent(self) -> float:
        if self.bytes_total <= 0:
            return 100.0 if self.status == "completed" else 0.0
        return round(min(100.0, (self.bytes_downloaded / self.bytes_total) * 100.0), 1)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["percent"] = self.percent
        return d


def hf_resolve_url(repo: str, filename: str, revision: str | None = None) -> str:
    """Pinned commits keep a file and its expected SHA-256 together even if the repository changes later."""
    return f"https://huggingface.co/{repo}/resolve/{revision or 'main'}/{filename}"


def verify_sha256(path: Path, expected_hex: str) -> bool:
    """Stream-hash a file and verify its SHA-256 digest."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower() == expected_hex.strip().lower()


def check_disk_space(dest_dir: Path, required_gb: float) -> tuple[bool, float]:
    """Return (has_enough_space, free_gb) before starting a large download."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    free_gb = round(shutil.disk_usage(dest_dir).free / (1024**3), 2)
    return free_gb >= required_gb, free_gb


def model_artifacts(model: ModelSpec) -> list[tuple[str, str | None]]:
    """Return ordered list of (filename, optional_sha256) required for a model (including vision mmproj)."""
    parts = getattr(model, "parts", ())
    if parts:
        return [(part.local, part.sha256) for part in parts]
    items: list[tuple[str, str | None]] = [(model.default_filename, model.sha256)]
    if model.mmproj_filename:
        items.append((model.mmproj_filename, model.mmproj_sha256))
    return items


def download_file(
    url: str,
    dest: Path,
    on_progress: Callable[[int, int, float, float | None], None] | None = None,
    cancel_event: threading.Event | None = None,
    expected_sha256: str | None = None,
    retry_corrupt: bool = True,
    on_corrupt_recovered: Callable[[], None] | None = None,
    hub: HubModel | None = None,
) -> Path:
    """Download a file with HTTP Range resume, speed/ETA telemetry, SHA-256 verification, and corrupt-partial recovery."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    if hub:
        if AIRLOCK.locked:
            raise ValueError("Offline Lock is on.")
        if dest.exists() or dest.is_symlink() or part.is_symlink() or (part.exists() and part.stat().st_nlink > 1):
            raise ValueError("Existing model or linked partial file. Choose another file.")
    had_existing_part = part.exists() and part.stat().st_size > 0
    existing = part.stat().st_size if had_existing_part else 0

    headers = {"User-Agent": "Vulcaris/0.2.0"}
    if existing > 0:
        headers["Range"] = f"bytes={existing}-"

    req = urllib.request.Request(url, headers=headers)
    t_start = time.monotonic()
    bytes_this_session = 0

    try:
        resp_ctx = urllib.request.urlopen(req, timeout=30)
    except urllib.error.HTTPError as http_err:
        # HTTP 416 Range Not Satisfiable -> stale/oversized .part file; wipe and restart cleanly from byte 0
        if http_err.code == 416 and existing > 0 and retry_corrupt:
            part.unlink(missing_ok=True)
            if on_corrupt_recovered:
                on_corrupt_recovered()
            return download_file(
                url,
                dest,
                on_progress=on_progress,
                cancel_event=cancel_event,
                expected_sha256=expected_sha256,
                retry_corrupt=False, hub=hub,
            )
        raise

    with resp_ctx as resp:
        status = getattr(resp, "status", 200)
        if status == 206:
            mode = "ab"
            total = existing + int(resp.headers.get("Content-Length", "0") or 0)
        else:
            mode = "wb"
            existing = 0
            total = int(resp.headers.get("Content-Length", "0") or 0)

        downloaded = existing
        with part.open(mode) as out:
            while True:
                if cancel_event and cancel_event.is_set():
                    raise RuntimeError("Download paused/cancelled (partial file preserved for resume)")
                chunk = resp.read(1024 * 512)
                if not chunk:
                    break
                if hub and (AIRLOCK.locked or downloaded + len(chunk) > hub.part(dest.name).size):
                    raise ValueError("Transfer stopped by Offline Lock or unexpected file size.")
                out.write(chunk)
                downloaded += len(chunk)
                bytes_this_session += len(chunk)
                elapsed = max(0.05, time.monotonic() - t_start)
                speed_mb_s = round((bytes_this_session / (1024**2)) / elapsed, 2)
                eta = (
                    round((total - downloaded) / (speed_mb_s * (1024**2)), 1)
                    if (total > downloaded and speed_mb_s > 0.01)
                    else 0.0
                )
                if on_progress:
                    on_progress(downloaded, total, speed_mb_s, eta)

    if expected_sha256:
        if not verify_sha256(part, expected_sha256):
            part.unlink(missing_ok=True)
            if had_existing_part and retry_corrupt:
                if on_corrupt_recovered:
                    on_corrupt_recovered()
                return download_file(
                    url,
                    dest,
                    on_progress=on_progress,
                    cancel_event=cancel_event,
                    expected_sha256=expected_sha256,
                    retry_corrupt=False, hub=hub,
                )
            raise ValueError(f"{dest.name} did not match its expected SHA-256, so Vulcaris deleted it. "
                             "The download was probably damaged in transit. Try again.")

    if hub:
        from vulcaris.gguf import inspect_gguf
        expected = hub.part(dest.name)
        header = inspect_gguf(part)
        # Later parts of a split model carry only split metadata, so only the first names the architecture.
        if (part.stat().st_size != expected.size or header.split_no != expected.index
                or (expected.index == 0 and header.architecture != hub.family)
                or header.split_count != len(hub.parts)):
            raise ValueError("File does not match the reviewed GGUF metadata.")
        # Publish atomically without overwriting a file created during the transfer.
        dest.hardlink_to(part)
        part.unlink()
    else:
        part.replace(dest)
    return dest


class DownloadManager:
    """Manages queued, resumable multi-artifact GGUF downloads (start/pause/resume/cancel/delete) for Vulcaris."""

    def __init__(self, models_dir: Path):
        self.models_dir = models_dir
        self._lock = threading.Lock()
        self._slot_sem = threading.Semaphore(1)
        self._jobs: dict[str, DownloadJob] = {}
        self._cancels: dict[str, threading.Event] = {}
        self._pause_flags: dict[str, bool] = {}

    def list_jobs(self) -> list[dict]:
        with self._lock:
            return [j.to_dict() for j in self._jobs.values()]

    def start(self, model: ModelSpec) -> DownloadJob:
        if model.hf_repo == "local":
            raise ValueError("Cannot download a local-only model.")

        with self._lock:
            existing_job = self._jobs.get(model.id)
            if existing_job and existing_job.status in ("queued", "downloading", "verifying"):
                return existing_job

        needed_gb = round(model.size_gb + model.scratch_gb, 2)
        dest = self.models_dir / model.default_filename
        part = dest.with_suffix(dest.suffix + ".part")
        already_on_disk_gb = 0.0
        if dest.is_file():
            already_on_disk_gb = dest.stat().st_size / (1024**3)
        elif part.is_file():
            already_on_disk_gb = part.stat().st_size / (1024**3)

        remaining_needed_gb = max(0.2, round(needed_gb - already_on_disk_gb, 2))
        ok_space, free_gb = check_disk_space(self.models_dir, remaining_needed_gb)
        if not ok_space:
            raise ValueError(
                f"Insufficient disk space in {self.models_dir}: needs {remaining_needed_gb:.1f} GB "
                f"(weights + scratch), only {free_gb:.1f} GB free."
            )

        artifacts = model_artifacts(model)
        hub = model if isinstance(model, HubModel) else None
        url = hub.url_for(hub.parts[0].local) if hub else hf_resolve_url(model.hf_repo, model.default_filename, model.revision)
        initial_done = part.stat().st_size if part.is_file() else 0
        job = DownloadJob(
            model_id=model.id,
            filename=model.default_filename,
            url=url,
            dest_path=str(dest),
            artifacts=[fname for fname, _ in artifacts],
            current_artifact=artifacts[0][0],
            status="queued",
            bytes_downloaded=initial_done,
        )
        cancel_ev = threading.Event()
        with self._lock:
            self._jobs[model.id] = job
            self._cancels[model.id] = cancel_ev
            self._pause_flags[model.id] = False

        def _worker() -> None:
            with self._slot_sem:
                if cancel_ev.is_set():
                    with self._lock:
                        job.status = "paused" if self._pause_flags.get(model.id) else "cancelled"
                        job.speed_mb_s = 0.0
                    return
                try:
                    for fname, sha in artifacts:
                        if cancel_ev.is_set():
                            raise RuntimeError("Download interrupted")
                        art_dest = self.models_dir / fname
                        if hub and (art_dest.exists() or art_dest.is_symlink()):
                            # A finished part of an interrupted split download is kept if it still matches.
                            if art_dest.is_symlink() or not art_dest.is_file() or len(hub.parts) < 2:
                                raise ValueError("This model already exists on disk.")
                            with self._lock:
                                job.current_artifact = fname
                                job.status = "verifying"
                            if not verify_sha256(art_dest, sha):
                                raise ValueError("A different file with this name is already on disk.")
                            continue
                        if art_dest.is_file():
                            if sha:
                                with self._lock:
                                    job.current_artifact = fname
                                    job.status = "verifying"
                                if verify_sha256(art_dest, sha):
                                    continue
                                art_dest.unlink(missing_ok=True)
                            else:
                                continue

                        art_url = hub.url_for(fname) if hub else hf_resolve_url(model.hf_repo, fname, model.revision)
                        with self._lock:
                            job.current_artifact = fname
                            job.status = "downloading"
                            job.error = None

                        def _prog(done: int, total: int, spd: float, eta: float | None) -> None:
                            with self._lock:
                                job.bytes_downloaded = done
                                job.bytes_total = total
                                job.speed_mb_s = spd
                                job.eta_seconds = eta

                        def _on_recovered() -> None:
                            with self._lock:
                                job.recovered_corrupt_partial = True

                        download_file(
                            art_url,
                            art_dest,
                            on_progress=_prog,
                            cancel_event=cancel_ev,
                            expected_sha256=sha,
                            on_corrupt_recovered=_on_recovered,
                            **({"hub": hub} if hub else {}),
                        )

                    write_provenance(model, self.models_dir)
                    with self._lock:
                        job.status = "completed"
                        if dest.is_file():
                            sz = dest.stat().st_size
                            job.bytes_downloaded = sz
                            job.bytes_total = max(job.bytes_total, sz)
                        job.speed_mb_s = 0.0
                        job.eta_seconds = 0.0
                except Exception as exc:
                    with self._lock:
                        if cancel_ev.is_set():
                            job.status = "paused" if self._pause_flags.get(model.id) else "cancelled"
                            job.error = None if self._pause_flags.get(model.id) else str(exc)
                        else:
                            job.status = "error"
                            job.error = str(exc)
                        job.speed_mb_s = 0.0

        threading.Thread(target=_worker, daemon=True).start()
        return job

    def pause(self, model_id: str) -> bool:
        """Pause an active or queued download while keeping .part on disk for resume."""
        with self._lock:
            job = self._jobs.get(model_id)
            ev = self._cancels.get(model_id)
            if not job or job.status not in ("queued", "downloading", "verifying"):
                return False
            self._pause_flags[model_id] = True
            job.status = "paused"
            job.speed_mb_s = 0.0
            if ev:
                ev.set()
            return True

    def resume(self, model: ModelSpec) -> DownloadJob:
        """Resume a paused, cancelled, or errored download from its .part offset."""
        return self.start(model)

    def cancel(self, model_id: str, remove_partial: bool = False) -> bool:
        with self._lock:
            job = self._jobs.get(model_id)
            ev = self._cancels.get(model_id)
            self._pause_flags[model_id] = False
            cancelled = False
            if ev and not ev.is_set():
                ev.set()
                cancelled = True
            if job and job.status in ("queued", "downloading", "paused"):
                job.status = "cancelled"
                job.speed_mb_s = 0.0
                cancelled = True
            artifacts = list(job.artifacts) if job else []

        if remove_partial:
            for fname in artifacts:
                p = (self.models_dir / fname).with_suffix(Path(fname).suffix + ".part")
                p.unlink(missing_ok=True)
        return cancelled

    def delete_model_files(self, model: ModelSpec) -> dict:
        """Cancel any download for `model` and delete its local GGUF + mmproj + .part files."""
        self.cancel(model.id, remove_partial=True)
        deleted: list[str] = []
        freed_bytes = 0

        candidates: list[Path] = []
        paths: list[Path] = []
        if model.local_path:
            paths.extend(split_part_paths(model.local_path))
        paths.extend(self.models_dir / fname for fname, _ in model_artifacts(model))
        for fp in paths:
            # Every part of a split model, any unfinished download, and the source record.
            candidates.extend([fp, fp.with_suffix(fp.suffix + ".part"), record_path(fp), legacy_record_path(fp)])

        seen: set[Path] = set()
        for c in candidates:
            rc = c.resolve() if c.exists() else c
            if rc in seen:
                continue
            seen.add(rc)
            if c.is_file():
                sz = c.stat().st_size
                c.unlink()
                deleted.append(c.name)
                freed_bytes += sz

        with self._lock:
            self._jobs.pop(model.id, None)
            self._cancels.pop(model.id, None)
            self._pause_flags.pop(model.id, None)

        return {
            "model_id": model.id,
            "deleted_files": deleted,
            "freed_bytes": freed_bytes,
            "freed_gb": round(freed_bytes / (1024**3), 2),
        }
