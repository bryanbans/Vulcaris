"""Local last-working launch record, with artifact and machine revalidation."""
from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

from vulcaris.storage import vulcaris_home

FIELDS = ("model_id", "gguf_path", "mmproj_path", "context_length", "kv_quant", "gpu_offload",
          "reserve_gb", "automatic", "runtime_profile", "placement", "_threads",
          "_gpu_layers_override", "_force_full_moe_cpu", "_native_batch")


def _runtime_files(binary):
    binary = Path(binary)
    files = sorted(p for p in binary.parent.iterdir() if p.is_file()
                   and (p.suffix.lower() in (".dll", ".dylib", ".so") or ".so." in p.name))
    from vulcaris.hardware import engine_receipt
    receipt = engine_receipt(binary.parent)
    return [binary, *files, *([receipt] if receipt.is_file() else [])]


def _runtime_digest(binary):
    digest = hashlib.sha256()
    for path in _runtime_files(binary):
        digest.update(path.name.encode("utf-8") + b"\0" + bytes.fromhex(_digest(path)))
    return digest.hexdigest()


def stamps(settings, hw):
    """Detect replacement while the successful process or the hash worker runs."""
    binary = Path(hw.llama_server_path)
    paths = [Path(settings["gguf_path"]), *_runtime_files(binary)]
    if settings["mmproj_path"]:
        paths.append(Path(settings["mmproj_path"]))
    return tuple((str(p.resolve()), p.stat().st_size, p.stat().st_mtime_ns, p.stat().st_ctime_ns) for p in paths)


def preferences(config):
    return {name: getattr(config, name) for name in
            ("models_dir", "default_model", "default_context", "runtime_profile", "placement_check")}


def _digest(path):
    if path is None:
        return None
    p = Path(path)
    before = p.stat()
    digest = hashlib.sha256()
    with p.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    after = p.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_size, after.st_mtime_ns, after.st_ctime_ns):
        raise ValueError("A recovery file changed while it was being checked.")
    return digest.hexdigest()


def _machine(hw):
    return [hw.os_name, hw.cpu_name, hw.cpu_cores, hw.ram_total_gb, hw.gpu_name,
            hw.gpu_backend, hw.gpu_vram_gb]


def build(settings, hw, config):
    if set(settings) != set(FIELDS) or not hw.llama_server_path:
        raise ValueError("The working launch cannot be saved.")
    return {"version": 1, "settings": settings, "machine": _machine(hw), "preferences": preferences(config),
            "model_sha256": _digest(settings["gguf_path"]),
            "projector_sha256": _digest(settings["mmproj_path"]),
            "runtime_sha256": _runtime_digest(hw.llama_server_path)}


def save(record):
    target = vulcaris_home() / "last-working-launch.json"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         prefix=".launch-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(record, stream, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def exists():
    return (vulcaris_home() / "last-working-launch.json").is_file()


def auto_resume(config, default_installed=False):
    """Respect settings changed since the recorded launch; corrupt records still surface an error."""
    try:
        record = json.loads((vulcaris_home() / "last-working-launch.json").read_text(encoding="utf-8"))
        if default_installed and config.setup_complete and record["settings"]["model_id"] != config.default_model:
            return False  # Another model was used last. Start the one saved as the default.
        return record["preferences"] == preferences(config)
    except (OSError, ValueError, KeyError, TypeError):
        return True


def load(hw):
    from vulcaris.placement import NATIVE_BATCHES
    try:
        path = vulcaris_home() / "last-working-launch.json"
        if path.stat().st_size > 32768:
            raise ValueError("Recovery record is too large.")
        record = json.loads(path.read_text(encoding="utf-8"))
        settings = record["settings"]
        if (record["version"] != 1 or not isinstance(settings, dict) or set(settings) != set(FIELDS)
                or record["machine"] != _machine(hw) or not hw.llama_server_path
                or not isinstance(settings["model_id"], str) or not settings["model_id"]
                or not isinstance(settings["gguf_path"], str) or not settings["gguf_path"]
                or (settings["mmproj_path"] is not None and not isinstance(settings["mmproj_path"], str))
                or type(settings["gpu_offload"]) is not bool or type(settings["automatic"]) is not bool
                or type(settings["reserve_gb"]) not in (int, float)
                or not math.isfinite(settings["reserve_gb"]) or not 0 <= settings["reserve_gb"] <= 1024
                or (settings["context_length"] is not None and
                    (type(settings["context_length"]) is not int or settings["context_length"] < 1))
                or settings["kv_quant"] not in (None, "f16", "q8_0", "q4_0")
                or settings["runtime_profile"] not in ("quality", "balanced", "max_speed")
                or settings["placement"] not in ("plan", "fastest", "stock")
                or (settings["_threads"] is not None and
                    (type(settings["_threads"]) is not int or not 1 <= settings["_threads"] <= hw.cpu_cores))
                or (settings["_gpu_layers_override"] is not None and
                    (type(settings["_gpu_layers_override"]) is not int or not 0 <= settings["_gpu_layers_override"] <= 10000))
                or type(settings["_force_full_moe_cpu"]) is not bool
                or (settings["_native_batch"] is not None and
                    (not isinstance(settings["_native_batch"], list) or
                     tuple(settings["_native_batch"]) not in NATIVE_BATCHES or settings["placement"] != "stock"))):
            raise ValueError("The saved launch is invalid or this PC has changed.")
        if (_digest(settings["gguf_path"]) != record["model_sha256"]
                or _digest(settings["mmproj_path"]) != record["projector_sha256"]
                or _runtime_digest(hw.llama_server_path) != record["runtime_sha256"]):
            raise ValueError("The model, projector or engine changed since the saved launch.")
        if settings["_native_batch"] is not None:
            settings["_native_batch"] = tuple(settings["_native_batch"])
        return settings
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("The saved launch cannot be checked. Choose a model and launch it again.") from exc
