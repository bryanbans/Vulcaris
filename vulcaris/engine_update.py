"""Update the llama.cpp engine only when the new build is measured to be no slower on this PC.

A candidate build is downloaded beside the current engine, checked against its published SHA-256 and
started once. Benchmark My PC's standard run then measures both builds with the same model and
settings, and the candidate replaces the current engine only if it is not slower and passes as many
chat checks. The replaced engine is kept, so one step rolls back.
"""

from __future__ import annotations

import json
import platform
import re
import shutil
import tempfile
import time
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable

from vulcaris import benchmark_history, update_check
from vulcaris.setup_engine import (
    _ENGINE_INSTALL_LOCK, _download_asset, _extract_archive, _verify_engine, select_release_asset,
)
from vulcaris.storage import vulcaris_home

RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases"
SERVER = "llama-server.exe" if platform.system() == "Windows" else "llama-server"
HISTORY_LIMIT = 20


def _home() -> Path:
    return vulcaris_home()


def current_dir() -> Path:
    return _home() / "bin"


def previous_dir() -> Path:
    return _home() / "bin-previous"


def staging_root() -> Path:
    return _home() / "engines"


def receipt(folder: Path) -> dict[str, Any] | None:
    """The engine record in a folder, or None when the folder has no llama-server."""
    if not (folder / SERVER).is_file():
        return None
    try:
        from vulcaris.hardware import engine_receipt
        data = json.loads(engine_receipt(folder).read_text("utf-8"))
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        data = {"backend": None, "version": None}  # Installed before Vulcaris recorded engine versions.
    data["build"] = benchmark_history.engine_build(folder / SERVER)
    return data


def _build_number(build: str | None) -> int | None:
    match = re.fullmatch(r"b(\d+)", build or "")
    return int(match[1]) if match else None


def _get_json(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": "Vulcaris", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def _assets(release: dict[str, Any], backend: str) -> list[dict[str, Any]]:
    """The engine archive and, for CUDA on Windows, its runtime archive. Every file must have a SHA-256."""
    choice = select_release_asset(release, platform.system(), platform.machine(), backend)
    by_name = {a["name"]: a for a in release.get("assets", [])}
    chosen = [by_name[choice.asset_name]]
    if choice.backend == "cuda" and platform.system() == "Windows":
        suffix = choice.asset_name.split("-win-cuda-", 1)[-1]
        runtime = next((a for name, a in by_name.items()
                        if name.startswith("cudart-") and name.endswith("-win-cuda-" + suffix)), None)
        if runtime is None:
            raise RuntimeError("The CUDA runtime archive is missing from this engine release.")
        chosen.append(runtime)
    for asset in chosen:
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", asset.get("digest") or ""):
            raise RuntimeError(f"{asset['name']} has no published SHA-256, so it cannot be verified.")
    return chosen


def status() -> dict[str, Any]:
    current, previous = receipt(current_dir()), receipt(previous_dir())
    return {"current": current, "previous": previous, "history": history()}


def check(backend: str | None = None) -> dict[str, Any]:
    """Compare the installed build with the newest llama.cpp release for this PC's backend."""
    current = receipt(current_dir())
    if not current:
        raise RuntimeError("Install the engine first.")
    backend = backend or current.get("backend") or "cpu"
    if backend == "rocm":
        raise RuntimeError("The experimental HIP engine is pinned to a qualified build and is not updated here.")
    releases = _get_json(RELEASES_API + "?per_page=10")
    # llama.cpp marks every build as a prerelease; the speed check, not that flag, decides.
    release = next((r for r in releases if not r.get("draft")
                    and any(str(a.get("name", "")).startswith("llama-") for a in r.get("assets", []))), None)
    if release is None:
        raise RuntimeError("No engine release was found.")
    assets = _assets(release, backend)
    newest, installed = _build_number(release["tag_name"]), _build_number(current.get("build"))
    return {
        "current": current.get("build"), "backend": backend, "latest": release["tag_name"],
        "newer": bool(newest and installed and newest > installed),
        "download_mib": round(sum(int(a.get("size") or 0) for a in assets) / 2**20, 1),
        "assets": [a["name"] for a in assets],
    }


def stage(tag: str, backend: str, progress: Callable[[str], None] = lambda _: None) -> Path:
    """Download, verify and start-check one build beside the current engine. Returns its folder."""
    if not re.fullmatch(r"b\d{1,7}", tag):
        raise ValueError("Engine builds look like b13468.")
    release = _get_json(f"{RELEASES_API}/tags/{tag}")
    assets = _assets(release, backend)
    root = staging_root()
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{tag}-{backend}"
    if receipt(target) and receipt(target).get("backend") == backend:
        return target
    with tempfile.TemporaryDirectory(dir=root) as td:
        temp = Path(td)
        staging = temp / "engine"
        server = None
        for asset in assets:
            progress(f"Downloading {asset['name']}…")
            archive = temp / asset["name"]
            _download_asset(asset, archive)
            try:
                server = _extract_archive(archive, staging)
            except RuntimeError:
                if not asset["name"].startswith("cudart-"):
                    raise
        if server is None:
            raise RuntimeError("The engine archive did not contain llama-server.")
        progress("Checking that the new engine starts…")
        version = _verify_engine(server)
        (staging / "vulcaris-engine.json").write_text(json.dumps({"backend": backend, "version": version, "tag": tag}),
                                                      encoding="utf-8")
        if target.exists():
            shutil.rmtree(target)
        staging.rename(target)
    return target


def _best(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Each engine's best result per measure, so one slow outlier does not decide."""
    best = dict(runs[0])
    for key, pick in (("decode_tok_s", max), ("first_token_ms", min), ("load_s", min), ("chat_checks_passed", max)):
        values = [r[key] for r in runs if isinstance(r.get(key), (int, float))]
        if values:
            best[key] = pick(values)
    return best


def measure(config, model_id: str, candidate: Path, progress: Callable[[str], None] = lambda _: None,
            cancel=None, bench=None) -> dict[str, Any]:
    """Benchmark the current and candidate engines alternately with the same model and settings.

    Each engine runs once. If the candidate looks slower, both run again and each keeps its best
    result, so a single noisy run cannot reject or accept a build.
    """
    from vulcaris.engine import BenchEngine
    from vulcaris.hardware import detect_hardware
    if bench is None:
        from vulcaris.community_bench import benchmark as bench
    hw = detect_hardware(config.models_dir)
    paths = {"current": current_dir() / SERVER, "candidate": candidate / SERVER}
    runs: dict[str, list[dict[str, Any]]] = {"current": [], "candidate": []}

    def run(which: str) -> None:
        if cancel is not None and cancel.is_set():
            raise InterruptedError()
        progress(f"Measuring the {'new' if which == 'candidate' else 'current'} engine…")
        worker = BenchEngine(hardware=replace(hw, llama_server_path=str(paths[which])), config=config)
        try:
            runs[which].append(bench(config, model_id, 2048, "f16", lambda _phase: None, worker=worker, cancel=cancel))
        finally:
            worker.stop()

    from vulcaris import __version__
    labels = {which: {"app": __version__, "build": benchmark_history.engine_build(path)} for which, path in paths.items()}

    def compare() -> dict[str, Any]:
        return update_check.compare({**_best(runs["candidate"]), **labels["candidate"]},
                                    {**_best(runs["current"]), **labels["current"]})

    run("current")
    run("candidate")
    result = compare()
    if result["verdict"] == "slower":
        run("candidate")
        run("current")
        result = compare()
    result["runs"] = {k: [{f: r.get(f) for f in ("decode_tok_s", "first_token_ms", "load_s", "chat_checks_passed",
                                                  "chat_checks_total")} for r in v] for k, v in runs.items()}
    result["model_id"] = model_id
    return result


def _swap_in(candidate: Path) -> None:
    current, previous = current_dir(), previous_dir()
    with _ENGINE_INSTALL_LOCK:
        if previous.exists():
            _remove(previous)
        current.rename(previous)
        try:
            candidate.rename(current)
        except OSError:
            previous.rename(current)
            raise


def _remove(folder: Path) -> None:
    # The engine folder can be a junction or symlink; remove the link, never its target.
    if folder.is_symlink() or (hasattr(folder, "is_junction") and folder.is_junction()):
        folder.unlink() if folder.is_symlink() else folder.rmdir()
    else:
        shutil.rmtree(folder)


def install(candidate: Path, comparison: dict[str, Any] | None, *, unchecked: bool = False) -> dict[str, Any]:
    """Make the candidate the current engine. Without a passing comparison, only with unchecked=True."""
    if comparison is None and not unchecked:
        raise ValueError("Measure the new engine first, or choose to install it without a speed check.")
    if comparison is not None and comparison["verdict"] == "slower":
        raise ValueError("The new engine was slower on this PC: " + "; ".join(comparison["reasons"]) + ".")
    before, after = receipt(current_dir()), receipt(candidate)
    if not after:
        raise ValueError("The staged engine is incomplete. Download it again.")
    try:
        _swap_in(candidate)
    except OSError as exc:
        raise RuntimeError("Could not replace the engine. Stop the running model and try again.") from exc
    entry = {"at": int(time.time()), "action": "update", "from": (before or {}).get("build"), "to": after.get("build"),
             "checked": comparison is not None, "verdict": (comparison or {}).get("verdict"),
             "summary": (comparison or {}).get("summary")}
    _record(entry)
    return entry


def rollback() -> dict[str, Any]:
    """Swap the current and previous engines."""
    current, previous = current_dir(), previous_dir()
    before, after = receipt(current), receipt(previous)
    if not after:
        raise ValueError("There is no previous engine to roll back to.")
    swap = current.with_name("bin-swap")
    with _ENGINE_INSTALL_LOCK:
        try:
            current.rename(swap)
            previous.rename(current)
            swap.rename(previous)
        except OSError as exc:
            if swap.exists() and not current.exists():
                swap.rename(current)
            raise RuntimeError("Could not switch engines. Stop the running model and try again.") from exc
    entry = {"at": int(time.time()), "action": "rollback", "from": (before or {}).get("build"), "to": after.get("build")}
    _record(entry)
    return entry


def discard(candidate: Path) -> None:
    if candidate.parent == staging_root() and candidate.exists():
        _remove(candidate)


def history() -> list[dict[str, Any]]:
    try:
        data = json.loads((_home() / "engine-history.json").read_text("utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _record(entry: dict[str, Any]) -> None:
    path = _home() / "engine-history.json"
    items = ([entry] + history())[:HISTORY_LIMIT]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, indent=1), encoding="utf-8")
    tmp.replace(path)


def default_model(config) -> str | None:
    """A pinned catalog chat model that is installed, preferring the saved default."""
    from vulcaris.models import load_catalog
    models_dir = Path(config.models_dir)
    installed = [s for s in load_catalog() if s.sha256 and not s.mmproj_filename and "chat" in s.capabilities
                 and (models_dir / s.default_filename).is_file()]
    if not installed:
        return None
    preferred = next((s for s in installed if s.id == config.default_model), None)
    return (preferred or min(installed, key=lambda s: s.size_gb)).id


class EngineUpdates:
    """One engine update or rollback at a time, for the desktop app. The running model is restored after."""

    def __init__(self):
        import threading
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.busy = False
        self.phase = ""
        self.available: dict[str, Any] | None = None
        self.result: dict[str, Any] | None = None
        self.message = ""

    def snapshot(self) -> dict[str, Any]:
        info = status()
        return {"current": (info["current"] or {}).get("build"), "previous": (info["previous"] or {}).get("build"),
                "has_previous": info["previous"] is not None, "busy": self.busy, "phase": self.phase,
                "available": self.available, "result": self.result, "message": self.message,
                "history": info["history"][:5]}

    def request(self, action: str, engine, offline: bool) -> dict[str, Any]:
        import threading
        with self.lock:
            if action == "cancel" and self.busy:
                self.cancel.set()
                self.phase = "Stopping after the current step…"
            elif action in ("check", "start", "rollback") and not self.busy:
                if offline and action != "rollback":
                    self.message = "Offline Lock pauses engine updates."
                elif action == "check":
                    try:
                        self.available = check()
                        self.message = (f"{self.available['latest']} is available ({self.available['download_mib']} MiB)."
                                        if self.available["newer"] else "You have the newest engine build.")
                    except Exception as exc:  # noqa: BLE001 - shown to the user
                        self.message = str(exc) or "Could not check for an engine update."
                else:
                    self.busy, self.result, self.message = True, None, ""
                    self.cancel.clear()
                    threading.Thread(target=self._run, args=(action, engine), daemon=True).start()
        return self.snapshot()

    def _progress(self, text: str) -> None:
        if self.cancel.is_set():
            raise InterruptedError()
        self.phase = text

    def _run(self, action: str, engine) -> None:
        state = engine.state
        restore = state.active_model if state.backend_mode == "llama-server" else None
        plan = state.active_plan
        try:
            engine.stop()
            if action == "rollback":
                entry = rollback()
                self.result = entry
                self.message = f"Switched back to {entry['to'] or 'the previous engine'}."
                return
            info = self.available if self.available and self.available.get("newer") else check()
            if not info["newer"]:
                self.message = "You have the newest engine build."
                return
            candidate = stage(info["latest"], info["backend"], self._progress)
            model_id = default_model(engine.config)
            if model_id is None:
                discard(candidate)
                self.message = "Install a catalog chat model first, so the new engine can be measured before it is used."
                return
            comparison = measure(engine.config, model_id, candidate, self._progress, self.cancel)
            self.result = {k: comparison.get(k) for k in ("verdict", "reasons", "summary", "change", "runs", "model_id")}
            if comparison["verdict"] == "slower":
                discard(candidate)
                self.message = (f"Kept {info['current']}. {info['latest']} was slower on this PC: "
                                + "; ".join(comparison["reasons"]) + ".")
                return
            install(candidate, comparison)
            self.available = None
            self.message = f"Updated to {info['latest']}. {comparison.get('summary') or ''}".strip()
        except InterruptedError:
            self.message = "Stopped. The current engine is unchanged."
        except Exception as exc:  # noqa: BLE001 - shown to the user
            self.message = (str(exc) or "The engine update failed.") + " The current engine is unchanged."
        finally:
            self.phase = ""
            self.busy = False
            if restore is not None and plan is not None:
                try:
                    engine.launch(restore.id, gguf_path=state.gguf_path, mmproj_path=state.mmproj_path,
                                  context_length=plan.recommended_context, kv_quant=plan.kv_quant,
                                  runtime_profile=state.runtime_profile, reserve_gb=plan.reserve_gb,
                                  gpu_offload=plan.gpu_layers > 0)
                except Exception:  # noqa: BLE001 - the user can start the model again
                    self.message += " Start your model again."


engine_updates = EngineUpdates()
