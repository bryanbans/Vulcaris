"""Physical acceleration checks: which devices on this PC actually run a model, correctly and how fast.

Each check starts the engine on one device with a real GGUF, confirms every layer was placed on that
device, asks a question with one right answer and measures prompt and generation speed from the
engine's own timings. A device is reported as verified only after it passes on this PC. Devices that
were never checked stay experimental, whatever the engine claims to support.
"""

from __future__ import annotations

import json
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from vulcaris import __version__
from vulcaris.hardware import native_subprocess_env
from vulcaris.storage import vulcaris_home

QUESTION = "What is 17 + 25? Reply with only the number."
ANSWER = "42"
SPEED_TOKENS = 128
# About 400 prompt tokens, enough for the engine to report a stable prompt speed.
SPEED_PROMPT = ("Summarize the following notes in one sentence.\n" +
                "The build runs tests, packages the app, signs checksums and publishes a release. " * 24)
STATUSES = ("verified", "partial", "failed")
_DEVICE = re.compile(r"^\s*([A-Za-z]+\d+):\s+(.+?)\s+\((\d+) MiB,\s*(\d+) MiB free\)\s*$")
_OFFLOAD = re.compile(r"offloaded (\d+)/(\d+) layers to GPU")
_BUFFER = re.compile(r"(\S+) (model|KV|compute) buffer size =\s+([\d.]+) MiB")


def results_path() -> Path:
    return vulcaris_home() / "acceleration.json"


def engines_dir() -> Path:
    return vulcaris_home() / "engines"


def _run(binary: Path, *args: str, timeout: float = 30) -> str:
    result = subprocess.run([str(binary), *args], capture_output=True, text=True, errors="replace",
                            timeout=timeout, cwd=binary.parent, env=native_subprocess_env(),
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return (result.stdout or "") + (result.stderr or "")


def parse_devices(text: str) -> list[dict[str, Any]]:
    devices = []
    for line in text.splitlines():
        match = _DEVICE.match(line)
        if match:
            devices.append({"id": match[1], "name": match[2], "total_mib": int(match[3]), "free_mib": int(match[4]),
                            "backend": re.sub(r"\d+$", "", match[1]).lower()})
    return devices


def engine_build(binary: Path) -> str | None:
    match = re.search(r"build (\d+), commit ([0-9a-f]+)", _run(binary, "--version", timeout=15))
    return f"b{match[1]} ({match[2]})" if match else None


def find_engines(main: str | None) -> list[dict[str, Any]]:
    """The main engine plus any extra engine installed under the Vulcaris engines folder."""
    found, seen = [], set()
    candidates = [("main", Path(main))] if main else []
    root = engines_dir()
    if root.is_dir():
        candidates += [(path.parent.name, path) for path in sorted(root.glob("*/llama-server.exe"))]
    for label, path in candidates:
        try:
            key = path.resolve()
        except OSError:
            continue
        if key in seen or not path.is_file():
            continue
        seen.add(key)
        found.append({"label": label, "path": str(path)})
    return found


def parse_engine_log(lines: list[str]) -> dict[str, Any]:
    offloaded = total = None
    buffers: dict[str, dict[str, float]] = {}
    for line in lines:
        if match := _OFFLOAD.search(line):
            offloaded, total = int(match[1]), int(match[2])
        if match := _BUFFER.search(line):
            device = re.sub(r"_Host$", " (host)", match[1])
            buffers.setdefault(device, {})[match[2].lower()] = buffers.get(device, {}).get(match[2].lower(), 0) + float(match[3])
    return {"layers_offloaded": offloaded, "layers_total": total, "buffers_mib": buffers}


def classify(result: dict[str, Any]) -> tuple[str, str]:
    """Return (status, reason). Verified needs a correct answer with the whole model on the device."""
    if result.get("error"):
        return "failed", result["error"]
    if result.get("answer_ok") is not True:
        return "failed", f"Wrong answer: {result.get('answer')!r}"
    if not result.get("generation_tok_s"):
        return "failed", "The engine reported no generation speed."
    if result["device"] == "CPU":
        return "verified", "Ran correctly on the CPU."
    offloaded, total = result.get("layers_offloaded"), result.get("layers_total")
    if not total:
        return "failed", "The engine did not report GPU layer placement."
    if offloaded == total:
        return "verified", f"All {total} layers ran on this device and the answer was correct."
    return "partial", f"{offloaded} of {total} layers ran on this device. The rest used the CPU."


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _post(url: str, body: dict, timeout: float) -> dict:
    request = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def check_device(binary: Path, device: str, gguf: Path, *, context: int = 2048, load_timeout: float = 300,
                 cancel: threading.Event | None = None) -> dict[str, Any]:
    """Run one physical check. ``device`` is an engine device id such as CUDA0 or Vulkan1, or CPU."""
    port = _free_port()
    cpu = device == "CPU"
    cmd = [str(binary), "-m", str(gguf), "--host", "127.0.0.1", "--port", str(port), "-c", str(context), "-np", "1",
           "-ngl", "0" if cpu else "999", "--device", "none" if cpu else device, "--jinja", "--no-ui",
           # Build 13171 prints layer placement and buffer sizes only at log level 4.
           "-lv", "4"]
    result: dict[str, Any] = {"device": device, "context": context, "model": gguf.name,
                              "model_bytes": gguf.stat().st_size}
    lines: deque[str] = deque(maxlen=4000)
    started = time.perf_counter()
    proc = subprocess.Popen(cmd, cwd=binary.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            errors="replace", env=native_subprocess_env(),
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    reader = threading.Thread(target=lambda: [lines.append(line.rstrip()) for line in proc.stdout], daemon=True)
    reader.start()
    root = f"http://127.0.0.1:{port}"
    try:
        while True:
            if cancel is not None and cancel.is_set():
                result["error"] = "Cancelled."
                return result
            if proc.poll() is not None:
                tail = [line for line in lines if line][-3:]
                result["error"] = "The engine exited while loading. " + " ".join(tail)[-300:]
                return result
            if time.perf_counter() - started > load_timeout:
                result["error"] = f"The model did not load within {load_timeout:.0f} s."
                return result
            try:
                with urllib.request.urlopen(root + "/health", timeout=2) as response:
                    if response.status == 200:
                        break
            except (OSError, ValueError):
                pass
            time.sleep(0.5)
        result["load_s"] = round(time.perf_counter() - started, 2)
        result.update(parse_engine_log(list(lines)))
        answer = _post(root + "/v1/chat/completions", {
            "messages": [{"role": "user", "content": QUESTION}], "max_tokens": 16, "temperature": 0}, 120)
        text = (answer["choices"][0]["message"].get("content") or "").strip()
        result["answer"] = text[:80]
        result["answer_ok"] = re.sub(r"[^\d]", "", text) == ANSWER
        # Warm up once so one-time shader and graph setup is not counted, then time a fresh prompt.
        for note in ("Warm-up.", "Timed."):
            timed = _post(root + "/v1/chat/completions", {
                "messages": [{"role": "user", "content": f"{note} {SPEED_PROMPT}"}], "max_tokens": SPEED_TOKENS,
                "temperature": 0, "ignore_eos": True, "cache_prompt": False}, 600)
        timings = timed.get("timings") or {}
        result["prompt_tokens"] = timings.get("prompt_n")
        result["prompt_tok_s"] = round(timings["prompt_per_second"], 1) if timings.get("prompt_per_second") else None
        result["generation_tokens"] = timings.get("predicted_n")
        result["generation_tok_s"] = (round(timings["predicted_per_second"], 1)
                                      if timings.get("predicted_per_second") else None)
        return result
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        result["error"] = f"The check request failed: {type(exc).__name__}."
        return result
    finally:
        result["elapsed_s"] = round(time.perf_counter() - started, 2)
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(10)
        reader.join(2)
        status, reason = classify(result)
        result["status"], result["reason"] = status, reason


def driver_versions() -> dict[str, str]:
    """Display adapter name to driver version, from Windows."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "Get-CimInstance Win32_VideoController | ForEach-Object { \"$($_.Name)|$($_.DriverVersion)\" }"],
                             capture_output=True, text=True, timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    return dict(line.strip().split("|", 1) for line in out.splitlines() if "|" in line)


def load_results() -> list[dict[str, Any]]:
    try:
        data = json.loads(results_path().read_text(encoding="utf-8"))
        return [r for r in data.get("results", []) if isinstance(r, dict) and r.get("status") in STATUSES]
    except (OSError, ValueError, AttributeError):
        return []


def _key(row: dict[str, Any]) -> tuple:
    return (row.get("engine_build"), row.get("device"), row.get("device_name"), row.get("driver"))


def save_results(rows: list[dict[str, Any]]) -> None:
    merged = {_key(r): r for r in load_results()}
    merged.update({_key(r): r for r in rows})
    path = results_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"version": 1, "results": list(merged.values())}, indent=1), encoding="utf-8")
    tmp.replace(path)


def check_all(main_engine: str | None, gguf: Path, *, include_cpu: bool = True,
              progress: Callable[[str], None] | None = None,
              cancel: threading.Event | None = None) -> list[dict[str, Any]]:
    """Check every device each installed engine can use, one at a time, and save the results."""
    drivers = driver_versions()
    rows: list[dict[str, Any]] = []
    cpu_done = False
    for engine in find_engines(main_engine):
        binary = Path(engine["path"])
        build = engine_build(binary)
        devices = parse_devices(_run(binary, "--list-devices"))
        targets = [(d["id"], d["name"]) for d in devices]
        if include_cpu and not cpu_done:
            targets.append(("CPU", "CPU"))
            cpu_done = True
        for device, name in targets:
            if cancel is not None and cancel.is_set():
                return rows
            if progress:
                progress(f"Checking {name} ({device}) with the {engine['label']} engine")
            row = check_device(binary, device, gguf, cancel=cancel)
            if cancel is not None and cancel.is_set():
                # A cancelled check says nothing about the device. Keep the earlier result.
                return rows
            row.update(engine=engine["label"], engine_path=engine["path"], engine_build=build, device_name=name,
                       driver=drivers.get(name), vulcaris_version=__version__,
                       checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            rows.append(row)
            save_results([row])
    return rows


def advise(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compare each device with the CPU result for the same model, so a working but slow GPU is not recommended."""
    cpu = {r.get("model"): r for r in rows if r.get("device") == "CPU" and r.get("status") == "verified"}
    out = []
    for row in rows:
        row = dict(row)
        base = cpu.get(row.get("model"))
        if row.get("device") != "CPU" and row.get("status") in ("verified", "partial") and base \
                and row.get("generation_tok_s") and base.get("generation_tok_s"):
            ratio = row["generation_tok_s"] / base["generation_tok_s"]
            row["vs_cpu"] = round(ratio, 2)
            row["advice"] = (f"{ratio:.1f}x the CPU's generation speed." if ratio >= 1.1 else
                             "About the same speed as the CPU." if ratio >= 0.9 else
                             f"Slower than the CPU on this PC ({ratio:.1f}x). Use the CPU or another GPU for this model.")
        out.append(row)
    return out


def summary(hardware_gpus: list[str] | None = None) -> dict[str, Any]:
    """Results for display. Detected GPUs without a result are listed as not checked (experimental)."""
    rows = advise(load_results())
    checked = {r.get("device_name") for r in rows}
    unchecked = [name for name in dict.fromkeys(hardware_gpus or []) if name not in checked]
    return {"results": rows, "not_checked": unchecked}


def default_model(models_dir: str, preferred: str | None = None) -> Path | None:
    """The preferred model file if installed, otherwise the smallest text GGUF."""
    root = Path(models_dir)
    files = [p for p in root.glob("*.gguf") if p.is_file() and not p.name.lower().startswith("mmproj")] \
        if root.is_dir() else []
    if preferred:
        match = next((p for p in files if p.name.lower() == preferred.lower()), None)
        if match:
            return match
    return min(files, key=lambda p: p.stat().st_size, default=None)


class CheckJob:
    """One acceleration check at a time, in the background, with progress and cancel."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.state: dict[str, Any] = {"running": False, "message": "", "finished_at": None, "error": None}

    def start(self, main_engine: str | None, gguf: Path) -> bool:
        with self.lock:
            if self.state["running"]:
                return False
            self.cancel.clear()
            self.state = {"running": True, "message": "Starting", "finished_at": None, "error": None,
                          "model": gguf.name}
        threading.Thread(target=self._run, args=(main_engine, gguf), daemon=True).start()
        return True

    def _run(self, main_engine, gguf):
        error = None
        try:
            check_all(main_engine, gguf, progress=lambda m: self.state.update(message=m), cancel=self.cancel)
        except Exception as exc:  # report, never crash the server
            error = f"{type(exc).__name__}: {exc}"
        self.state.update(running=False, error=error, finished_at=time.time(),
                          message="Cancelled" if self.cancel.is_set() else "Finished")
