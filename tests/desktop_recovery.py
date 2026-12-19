"""Replay recovery with an isolated home and installed Windows CUDA runtime.

Requires the verified Qwen2.5 Coder 7B Q4_K_M model and installed engine under
--source-home (default ~/.vulcaris, or ~/.benchlm from before the rename), and a free local port 4141. Hard links for
the runtime require the temporary directory and source home on the same volume.
The source files are read only. This opens and terminates two source desktops.
"""
import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
import tempfile
import urllib.error
import urllib.request
import secrets
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
default_home = next((p for p in (Path.home() / ".vulcaris", Path.home() / ".benchlm") if p.is_dir()), Path.home() / ".vulcaris")
parser.add_argument("--source-home", type=Path, default=default_home)
parser.add_argument("--desktop-exe", type=Path, help="Test a packaged Windows desktop instead of the source entry point.")
args = parser.parse_args()
test_home = tempfile.TemporaryDirectory(prefix="vulcaris-desktop-recovery-")
root = Path(test_home.name)
binary_dir = root / "bin"
binary_dir.mkdir(exist_ok=True)
original = args.source_home / "bin"
for source in original.iterdir():
    if source.is_file() and not (binary_dir / source.name).exists():
        os.link(source, binary_dir / source.name)
models = args.source_home / "models"
model_path = models / "qwen2.5-coder-7b-instruct-q4_k_m.gguf"
digest = hashlib.sha256()
with model_path.open("rb") as source:
    for block in iter(lambda: source.read(1024 * 1024), b""):
        digest.update(block)
model_digest = digest.hexdigest()
if model_digest != "509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c":
    raise ValueError("The installed model does not match the verified catalog digest.")
api_key = secrets.token_urlsafe(32)
config = {"models_dir": str(models), "default_model": "qwen2.5-coder-7b", "default_context": 4096,
          "runtime_profile": "quality", "airlock_locked": True, "setup_complete": True, "placement_check": False,
          "api_key": api_key}
(root / "config.json").write_text(json.dumps(config), encoding="utf-8")
bad = root / "corrupt.gguf"
bad.write_bytes(b"intentionally invalid GGUF for isolated startup recovery test")
repo = Path(__file__).resolve().parents[1]
env = {**os.environ, "VULCARIS_HOME": str(root), "PYTHONPATH": str(repo)}
base = "http://127.0.0.1:4141"

def request(path, data=None, desktop=False):
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + api_key}
    if desktop:
        headers.update({"X-Vulcaris-Client": "desktop", "Sec-Fetch-Site": "same-origin"})
    req = urllib.request.Request(base + path, data=json.dumps(data).encode() if data is not None else None, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{path}: {exc.code}: {exc.read().decode('utf-8')}") from exc

def await_status(target, timeout=120):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        try:
            last = request("/api/status")
            if last["lifecycle"] == target:
                return last
            if last["lifecycle"] == "error" and target != "error":
                raise RuntimeError(str(last.get("last_error")))
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            pass
        time.sleep(.25)
    raise TimeoutError(f"wanted {target}: {last}")

def start_desktop():
    command = [str(args.desktop_exe.resolve(strict=True))] if args.desktop_exe else [sys.executable, str(repo / "vulcaris_desktop.py")]
    return subprocess.Popen(command, cwd=str(repo), env=env,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

def stop_desktop(proc):
    try:
        request("/api/stop", {})
    finally:
        if args.desktop_exe:
            command = [str(Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"), "/PID", str(proc.pid), "/T"]
            subprocess.run(command, capture_output=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                subprocess.run([*command, "/F"], capture_output=True, timeout=15,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                proc.wait(timeout=10)
        else:
            proc.terminate()
            proc.wait(timeout=15)

def answer():
    result = request("/v1/chat/completions", {"model":"qwen2.5-coder-7b", "messages":[{"role":"user", "content":"Reply with exactly READY"}], "max_tokens":16, "temperature":0}, desktop=True)
    assert "READY" in result["choices"][0]["message"]["content"].upper(), result

with socket.socket() as probe:
    probe.bind(("127.0.0.1", 4141))

desktop = start_desktop()
try:
    await_status("ready")
    request("/api/launch", {"model_id":"qwen2.5-coder-7b", "context_length":4096,
                            "kv_quant":"f16", "reserve_gb":0.5, "gpu_offload":True,
                            "automatic":False, "runtime_profile":"quality"})
    good = await_status("ready")
    answer()
    request("/api/chats", {"id":"recovery-check", "model_id":"qwen2.5-coder-7b",
                           "messages":[{"role":"user", "content":"Synthetic recovery marker"}]})
    end = time.monotonic() + 120
    while time.monotonic() < end and not (root / "last-working-launch.json").exists():
        time.sleep(.25)
    assert (root / "last-working-launch.json").exists(), "working launch was not recorded"
    saved = json.loads((root / "last-working-launch.json").read_text())
    assert saved["settings"]["context_length"] == 4096 and saved["settings"]["reserve_gb"] == .5
    request("/api/launch", {"model_id":"qwen2.5-coder-7b", "gguf_path":str(bad), "context_length":4096,
                            "kv_quant":"f16", "reserve_gb":0.5, "automatic":False})
    failed = await_status("error")
    assert failed["recovery_available"] and failed["backend_mode"] == "llama-server"
    result = request("/v1/chat/completions", {"model":"qwen2.5-coder-7b", "messages":[{"role":"user", "content":"hello"}]})
    assert "exited during startup" in result["choices"][0]["message"]["content"], result
    deadline = time.monotonic() + 5
    while request("/api/activity")["active"] and time.monotonic() < deadline:
        time.sleep(.05)
    request("/api/recover-launch", {})
    recovered = await_status("ready")
    answer()
    assert recovered["active_plan"]["recommended_context"] == 4096
finally:
    stop_desktop(desktop)

deadline = time.monotonic() + 20
while True:
    try:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 4141))
        break
    except OSError:
        if time.monotonic() >= deadline:
            raise
        time.sleep(.2)
desktop = start_desktop()
try:
    reopened = await_status("ready")
    assert request("/api/airlock")["airlock_locked"] is True
    assert reopened["active_plan"]["recommended_context"] == 4096
    assert reopened["active_plan"]["kv_quant"] == "f16"
    assert reopened["active_plan"]["reserve_gb"] == .5
    history = request("/api/chats/recovery-check")
    assert history["messages"][0]["content"] == "Synthetic recovery marker"
    answer()
    print(json.dumps({"real_asynchronous_startup_failure": True, "restored_and_answered": True,
                      "desktop_process_restarted": True, "offline_lock_after_restart": True,
                      "restarted_and_answered": True, "chat_history_preserved": True,
                      "context":4096, "kv":"f16", "reserve_gib":.5,
                      "model":"qwen2.5-coder-7b", "backend":"cuda"}))
finally:
    stop_desktop(desktop)
