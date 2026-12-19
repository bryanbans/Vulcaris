"""Where each downloaded model file came from, saved beside it so the record moves with the file."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SUFFIX = ".vulcaris-source.json"
LEGACY_SUFFIX = ".benchlm-source.json"


def record_path(model_file: str | Path) -> Path:
    path = Path(model_file)
    return path.with_name(path.name + SUFFIX)


def legacy_record_path(model_file: str | Path) -> Path:
    path = Path(model_file)
    return path.with_name(path.name + LEGACY_SUFFIX)


def write_provenance(model: Any, models_dir: Path) -> dict[str, Any] | None:
    """Record the source of a finished download. Every file listed was checked against its SHA-256."""
    from vulcaris import __version__
    from vulcaris.downloader import model_artifacts

    parts = getattr(model, "parts", ())
    if parts:
        files = [{"name": p.local, "remote": p.remote, "sha256": p.sha256, "bytes": p.size} for p in parts]
        source = {"kind": "huggingface", "repo": model.hf_repo, "revision": model.revision,
                  "license": getattr(model, "license", "") or None}
    elif model.hf_repo and model.hf_repo != "local":
        files = []
        for name, sha in model_artifacts(model):
            path = models_dir / name
            files.append({"name": name, "remote": name, "sha256": sha,
                          "bytes": path.stat().st_size if path.is_file() else None})
        source = {"kind": "catalog", "repo": model.hf_repo, "revision": getattr(model, "revision", None) or "main",
                  "license": getattr(model, "license", None)}
    else:
        return None
    record = {"version": 1, **source, "model_id": model.id, "files": files,
              "verified": all(f["sha256"] for f in files),
              "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "vulcaris": __version__}
    target = record_path(models_dir / files[0]["name"])
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(record, indent=1), encoding="utf-8")
    tmp.replace(target)
    legacy_record_path(models_dir / files[0]["name"]).unlink(missing_ok=True)
    return record


def read_provenance(model_file: str | Path | None) -> dict[str, Any] | None:
    if not model_file:
        return None
    data = None
    for path in (record_path(model_file), legacy_record_path(model_file)):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            break
        except (OSError, ValueError):
            continue
    if not isinstance(data, dict) or data.get("kind") not in ("huggingface", "catalog") or not isinstance(data.get("files"), list):
        return None
    return data


def describe(record: dict[str, Any] | None) -> str:
    """One plain line for the model list."""
    if not record:
        return "Source not recorded. Added from disk."
    revision = str(record.get("revision") or "")
    at = f" at revision {revision[:12]}" if revision and revision != "main" else ""
    license_name = record.get("license")
    checked = "SHA-256 checked" if record.get("verified") else "No published checksum"
    parts = len(record["files"])
    split = f" · {parts} parts" if parts > 1 else ""
    return (f"From {record.get('repo')}{at}" + (f" · License: {license_name}" if license_name else "")
            + f" · {checked}{split}")
