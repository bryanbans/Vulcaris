"""Matched Vulcaris versus pinned llama.cpp placement benchmarks."""

from __future__ import annotations

import hashlib
import re
import socket
import subprocess
import threading
import time
from dataclasses import replace
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from typing import Any, Callable

from vulcaris import __version__
from vulcaris.calibrate import ResourceSampler, _stream_timed_turn, sample_vram_used_gb
from vulcaris.engine import BenchEngine
from vulcaris.eval_coding import _save_eval, run_coding_eval
from vulcaris.hardware import detect_hardware
from vulcaris.planner import ExecutionPlan
from vulcaris.profiles import now_utc_iso
from vulcaris.runtime_profiles import profile_for_cache
from vulcaris.sandbox import verify_isolation_boundary
from vulcaris.storage import BenchConfig
from vulcaris.verify_tools import verify_external_coding_workflows

BASELINE_BUILD = 13171
BASELINE_COMMIT = "88405c1af"
BASELINE_RELEASE = "https://github.com/ggml-org/llama.cpp/releases/tag/b13171"
_PLACEMENT_LOG = re.compile(r"offloaded (\d+)/(\d+) layers to GPU")
_CODES = ("LARK-2794", "CEDAR-6318")


class _PlacementBenchmarkEngine(BenchEngine):
    """Use the same server and API for both arms, swapping the placement policy."""

    fit_margin_mib: int | None = None
    observed_gpu_layers: list[int] | None = None

    def _log(self, message: str) -> None:
        match = _PLACEMENT_LOG.search(message)
        if match:
            self.observed_gpu_layers = [int(value) for value in match.groups()]
        super()._log(message)

    def _launch_command(
        self, binary: str, plan: ExecutionPlan, gguf: Path, mmproj: Path | None,
    ) -> list[str]:
        self.observed_gpu_layers = None
        command = super()._launch_command(binary, plan, gguf, mmproj)
        command.append("--no-context-shift")
        if self.fit_margin_mib is None:
            return [*command, "--fit", "off"]
        # The comparison arm is stock llama.cpp: its own fit and its default memory-mapped loading.
        for flag in ("-ot", "--load-mode"):
            if flag in command:
                index = command.index(flag)
                del command[index:index + 2]
        command[command.index("-ngl") + 1] = "auto"
        return [*command, "--fit", "on", "--fit-target", str(self.fit_margin_mib)]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024**2), b""):
            digest.update(block)
    return digest.hexdigest()


def _probe_prompt(lines: int) -> str:
    log = [
        f"Entry {index:04d}. Room {index % 23 + 1} had a routine equipment check. No transfer code was recorded."
        for index in range(lines)
    ]
    log.insert(lines // 10, f"The morning transfer code was {_CODES[0]}.")
    log.insert(lines * 9 // 10, f"The evening transfer code was {_CODES[1]}.")
    return (
        "Read the venue operations log.\n\n" + "\n".join(log)
        + "\n\nReturn the morning and evening transfer codes in that order. Copy their spelling and digits exactly."
    )


def _context_probe(engine: BenchEngine, model_id: str, target: int) -> dict[str, Any]:
    # Build to length using the model tokenizer. Usage below includes the chat template.
    low, high = 1, target
    while low < high:
        mid = (low + high + 1) // 2
        data = engine._forward_json(engine.state.upstream_url + "/tokenize", {"content": _probe_prompt(mid)})
        tokens = data.get("tokens")
        if not isinstance(tokens, list):
            raise ValueError("The baseline did not return a tokenizer result.")
        if len(tokens) <= target - 64:
            low = mid
        else:
            high = mid - 1
    reply, ttft, decode, prefill, prompt_tokens = _stream_timed_turn(
        engine, model_id, [{"role": "user", "content": _probe_prompt(low)}], max_tokens=96,
        request_options={"temperature": 0, "seed": 42, "cache_prompt": False},
    )
    matches = re.findall(r"[A-Z]{4,5}-\d{4}", reply.upper())
    return {
        "target_prompt_tokens": target,
        "prompt_tokens": prompt_tokens,
        "passed": bool(prompt_tokens and prompt_tokens >= target * 0.95 and tuple(matches) == _CODES),
        "ttft_ms": ttft,
        "decode_tok_per_sec": round(decode, 1) if decode else None,
        "prefill_tok_per_sec": round(prefill, 1) if prefill else None,
    }


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def compare_hardware(
    config: BenchConfig,
    model_id: str,
    *,
    budgets: tuple[int, ...] = (8, 12),
    context_length: int = 16384,
    kv_quant: str = "f16",
    headroom_gib: float = 1.2,
    binary: Path | None = None,
    evals_root: Path | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> tuple[dict[str, Any], Path]:
    """Run paired workloads with matched flags and a repeatable VRAM budget."""
    from vulcaris.server import create_server

    if not budgets or any(size not in (8, 12) for size in budgets):
        raise ValueError("Choose an 8 or 12 GiB benchmark budget.")
    if not 4096 <= context_length <= 262144 or kv_quant not in ("f16", "q8_0", "q4_0"):
        raise ValueError("Use 4096 to 262144 context tokens and a supported cache precision.")
    if not 1.2 <= headroom_gib <= min(budgets) - 2.0:
        raise ValueError("Leave at least 1.2 GiB of headroom and 2 GiB for the runtime target.")
    hardware = detect_hardware(config.models_dir)
    if hardware.gpu_backend != "cuda" or len(hardware.gpus) != 1 or hardware.gpu_vram_gb + 0.25 < max(budgets):
        raise ValueError("The benchmark requires a single NVIDIA CUDA GPU with the requested VRAM capacity.")
    exe = binary or (Path(hardware.llama_server_path) if hardware.llama_server_path else None)
    if exe is None or not exe.is_file():
        raise ValueError("Provide a local llama-server executable from the pinned build.")
    exe = exe.resolve()
    try:
        version = subprocess.run(
            [str(exe), "--version"], capture_output=True, text=True, timeout=10, check=True, cwd=exe.parent,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.SubprocessError as exc:
        raise ValueError("Could not read the pinned llama-server version.") from exc
    version_text = (version.stdout + version.stderr).strip()
    if f"build {BASELINE_BUILD}, commit {BASELINE_COMMIT}" not in version_text:
        raise ValueError(f"Expected llama.cpp b{BASELINE_BUILD} ({BASELINE_COMMIT}), got {version_text}.")
    model = BenchEngine(hardware=hardware, config=config).resolve_model(model_id)
    if not model.local_path or model.mmproj_filename or context_length > model.context_length:
        raise ValueError("Choose an installed text GGUF and a context window supported by that model.")
    if not verify_isolation_boundary().verified:
        raise ValueError("Verified sandbox isolation is required to grade generated coding submissions.")
    model_sha = _sha256(Path(model.local_path))
    binary_sha = _sha256(exe)
    rows: list[dict[str, Any]] = []
    for budget in dict.fromkeys(budgets):
        allocation_limit = min(
            budget - headroom_gib,
            hardware.gpu_vram_gb - headroom_gib,
            hardware.gpus[0].vram_free_gb - 1.0,
        )
        if allocation_limit < 2.0:
            raise ValueError("Less than 2 GiB is available for the matched GPU runtime target.")
        for policy in ("vulcaris", "llama_cpp_auto_fit"):
            if on_progress:
                on_progress(f"{budget} GiB / {policy}")
            detected = replace(detect_hardware(config.models_dir), llama_server_path=str(exe))
            free_gib = detected.gpus[0].vram_free_gb
            if free_gib < allocation_limit + 0.8:
                raise ValueError("Close GPU workloads and retry. Too little free VRAM for a matched budget.")
            reserve = max(0.0, free_gib - allocation_limit - 0.8)
            engine = _PlacementBenchmarkEngine(
                hardware=detected, config=replace(config, api_key="", reasoning="default", speculative="off"), upstream_port=_free_port(),
            )
            if policy == "llama_cpp_auto_fit":
                engine.fit_margin_mib = round((free_gib - allocation_limit) * 1024)
            server, _ = create_server(port=0, engine=engine)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            root_url = f"http://127.0.0.1:{server.server_port}"
            idle_vram = sample_vram_used_gb()
            sampler = ResourceSampler(interval_s=0.2)
            sampler.start()
            try:
                # Keep comparison-arm details out of the normal coding recommendation history.
                with TemporaryDirectory() as arm_reports:
                    coding, _ = run_coding_eval(
                        engine, model_id, context_length=context_length, kv_quant=kv_quant,
                        runtime_profile=profile_for_cache(kv_quant), reserve_gb=reserve, max_turns=2,
                        evals_root=Path(arm_reports),
                        on_progress=(lambda event: on_progress(
                            f"  {event.get('task_id') or event['phase']} ({event.get('attempt', 0)})"
                        )) if on_progress else None,
                    )
                ready = engine.state.lifecycle == "ready" and coding["backend_mode"] == "llama-server"
                tools: list[dict[str, Any]] = []
                probes: list[dict[str, Any]] = []
                errors: dict[str, str] = {}
                if ready:
                    try:
                        tools = verify_external_coding_workflows(root_url, model.id, roundtrips_only=True)["checks"]
                    except (OSError, ValueError, KeyError, IndexError) as exc:
                        errors["tools"] = str(exc)
                    for target in (context_length // 4, context_length * 3 // 4):
                        try:
                            probes.append(_context_probe(engine, model.id, target))
                        except (OSError, ValueError, KeyError, IndexError) as exc:
                            probes.append({"target_prompt_tokens": target, "passed": False, "error": str(exc)})
                sampler.stop()
                peak_vram = sampler.peak_vram_gb
                vram_delta = round(max(0, peak_vram - idle_vram), 2) if peak_vram is not None and idle_vram is not None else None
                rates = [
                    rate for task in coding["tasks"] for turn in task["turns"]
                    if (rate := turn.get("tok_per_sec")) is not None
                ]
                prefill_rates = [
                    rate for probe in probes
                    if (rate := probe.get("prefill_tok_per_sec")) is not None
                ]
                rows.append({
                    "policy": policy,
                    "target_gpu_gib": budget,
                    "allocation_target_gib": round(allocation_limit, 2),
                    "fit_margin_mib": engine.fit_margin_mib,
                    "ready": ready,
                    "startup_error": coding.get("error") if not ready else None,
                    "gpu_layers": engine.observed_gpu_layers,
                    "expert_override": (coding.get("plan") or {}).get("moe_offload_pattern") if policy == "vulcaris" else None,
                    "requested_cache": kv_quant,
                    "coding_decode_tok_per_sec": round(median(rates), 1) if rates else None,
                    "prefill_tok_per_sec": round(median(prefill_rates), 1) if prefill_rates else None,
                    "coding_ms": coding["work_ms"] if ready else None,
                    "tasks": [
                        {"id": task["task_id"], "status": task["status"], "passed": task["passed"]}
                        for task in coding["tasks"]
                    ],
                    "tool_checks": tools,
                    "context_probes": probes,
                    "longest_verified_prompt": max((p["prompt_tokens"] for p in probes if p["passed"]), default=None),
                    "idle_vram_gib": idle_vram,
                    "peak_vram_gib": peak_vram,
                    "peak_vram_delta_gib": vram_delta,
                    "peak_ram_used_gib": sampler.peak_ram_used_gb or None,
                    "exceeds_nominal_budget": peak_vram > budget if peak_vram is not None else None,
                    "errors": errors,
                })
            finally:
                sampler.stop()
                engine.stop()
                server.shutdown()
                server.server_close()
            time.sleep(0.5)
    report = {
        "kind": "matched_hardware_benchmark",
        "schema_version": "1.0.0",
        "recorded_at_utc": now_utc_iso(),
        "vulcaris_version": __version__,
        "model_id": model.id,
        "model_name": model.name,
        "model_quantization": model.quantization,
        "model_sha256": model_sha,
        "llama_cpp": {
            "release": BASELINE_RELEASE, "version": version_text, "binary_sha256": binary_sha,
        },
        "hardware": {
            "gpu": hardware.gpu_name, "gpu_vram_gib": hardware.gpu_vram_gb,
            "cpu": hardware.cpu_name, "cpu_cores": hardware.cpu_cores,
            "cpu_physical_cores": hardware.cpu_physical_cores,
            "ram_gib": hardware.ram_total_gb, "os": hardware.os_name,
        },
        "context_length": context_length,
        "kv_quant": kv_quant,
        "headroom_gib": headroom_gib,
        "rows": rows,
    }
    return report, _save_eval(report, evals_root)
