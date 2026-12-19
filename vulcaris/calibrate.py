"""Live machine calibration: measures real load time, cold/warm TTFT, tok/s, and peak VRAM, and saves a Launch Profile."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from vulcaris import __version__
from vulcaris.cases import installation_id
from vulcaris.engine import BenchEngine
from vulcaris.hardware import _detect_ram_gb, sample_nvidia_vram_gib
from vulcaris.profiles import LaunchProfile, now_utc_iso, save_profile


def sample_vram_used_gb() -> float | None:
    """Read current total NVIDIA VRAM used across GPUs in GB, or None if unavailable."""
    return sample_nvidia_vram_gib("used")


class ResourceSampler:
    """Samples live peak VRAM and RAM delta on a background thread during calibration or evals."""

    def __init__(self, interval_s: float = 0.5):
        self.interval_s = interval_s
        self.peak_vram_gb: float | None = None
        self.peak_ram_used_gb: float = 0.0
        self.min_available_gib: float | None = None
        self.timeline = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self) -> None:
        while not self._stop.is_set():
            vram = sample_vram_used_gb()
            if vram is not None:
                if self.peak_vram_gb is None or vram > self.peak_vram_gb:
                    self.peak_vram_gb = vram
            try:
                total_ram, avail_ram = _detect_ram_gb(measured_only=True)
            except (OSError, ValueError):
                total_ram = avail_ram = 0.0
            used = round(max(0.0, total_ram - avail_ram), 2)
            if total_ram and (self.min_available_gib is None or avail_ram < self.min_available_gib):
                self.min_available_gib = avail_ram
            if used > self.peak_ram_used_gb:
                self.peak_ram_used_gb = used
            if self.timeline is not None:
                self.timeline.append((time.monotonic(), used if total_ram else None, vram))
            self._stop.wait(self.interval_s)


def _stream_timed_turn(
    engine: BenchEngine,
    model_id: str,
    messages: list[dict[str, Any]],
    max_tokens: int = 96,
    *,
    request_options: dict[str, Any] | None = None,
    cancel: threading.Event | None = None,
    events: list | None = None,
    track_arrival: bool = False,
) -> tuple[str, float | None, float | None, float | None, int | None]:
    """Measure first generated content (including reasoning) separately from visible text."""
    t0 = time.perf_counter()
    ttft_ms: float | None = None
    visible_ms = finish = generated = None
    chunks: list[str] = []
    prefill_tps = decode_tps = prompt_tokens = None
    prompt_ms = prompt_n = arrival_ms = None

    for raw in engine.stream_chat_completions(
        {
            "model": model_id,
            "messages": messages,
            "stream": True,
            "stream_options": {"include_usage": True},
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
            **(request_options or {}),
        }
    ):
        if cancel is not None and cancel.is_set():
            raise InterruptedError()
        line = raw.decode("utf-8", errors="ignore").strip()
        if not line.startswith("data:") or line == "data: [DONE]":
            continue
        try:
            if track_arrival and arrival_ms is None:
                arrival_ms = round((time.perf_counter() - t0) * 1000, 1)
            obj = json.loads(line[5:].strip())
            timings = obj.get("timings") or {}
            prompt_ms = timings.get("prompt_ms", prompt_ms)
            prompt_n = timings.get("prompt_n", prompt_n)
            prefill_tps = timings.get("prompt_per_second", prefill_tps)
            decode_tps = timings.get("predicted_per_second", decode_tps)
            prompt_tokens = (obj.get("usage") or {}).get("prompt_tokens", prompt_tokens)
            generated = (obj.get("usage") or {}).get("completion_tokens", generated)
            choices = obj.get("choices") or []
            if not choices:
                continue
            finish = choices[0].get("finish_reason") or finish
            delta = choices[0].get("delta") or {}
            piece = delta.get("content") or delta.get("reasoning_content") or ""
            if piece:
                if ttft_ms is None:
                    ttft_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                if delta.get("content"):
                    if visible_ms is None:
                        visible_ms = round((time.perf_counter() - t0) * 1000, 1)
                    chunks.append(delta["content"])
        except ValueError:
            pass

    if events is not None:
        events.append(dict(limit=max_tokens, first_ms=ttft_ms, visible_ms=visible_ms,
                           total_ms=round((time.perf_counter() - t0) * 1000, 1),
                           prompt_tokens=prompt_tokens, generated=generated, finish=finish,
                           prefill=prefill_tps, decode=decode_tps))
        if arrival_ms is not None:
            events[-1]["first_data_ms"] = arrival_ms
        if track_arrival and type(prompt_ms) in (int, float) and 0 < prompt_ms < float("inf"):
            events[-1]["prompt_ms"] = prompt_ms
        if track_arrival and type(prompt_n) is int and prompt_n > 0:
            events[-1]["prompt_n"] = prompt_n
    return "".join(chunks), ttft_ms, decode_tps, prefill_tps, prompt_tokens


def calibrate_model(
    engine: BenchEngine,
    model_id: str,
    context_length: int | None = None,
    kv_quant: str | None = None,
    profiles_root: Path | None = None,
    wait_timeout_s: float = 120.0,
    reserve_gb: float = 0.0,
    workload_text: str | None = None,
) -> tuple[LaunchProfile, Path]:
    """Run a calibration and save the cold and warm timings and peak memory."""
    ctx = context_length or engine.config.default_context
    model = engine.resolve_model(model_id)

    sampler = ResourceSampler(interval_s=0.4)
    sampler.start()
    t_launch = time.perf_counter()
    try:
        st = engine.launch(model_id, context_length=ctx, kv_quant=kv_quant, reserve_gb=reserve_gb)
        deadline = time.monotonic() + wait_timeout_s
        while st["lifecycle"] == "loading" and time.monotonic() < deadline:
            time.sleep(0.3)
            st = engine.status()

        cold_start_ms = round((time.perf_counter() - t_launch) * 1000.0, 1)
        plan = engine.state.active_plan
        assert plan is not None

        if st["lifecycle"] != "ready":
            err = st.get("last_error") or "Model did not reach ready state before timeout."
            adj = (
                f"Reduce context from {ctx} to {max(2048, ctx // 2)} and set KV cache to q4_0, "
                "or choose a smaller model."
            )
            failed_profile = LaunchProfile(
                schema_version="1.2.0", installation=installation_id(),
                vulcaris_version=__version__,
                recorded_at_utc=now_utc_iso(),
                status="failed",
                backend_mode=st["backend_mode"],
                model_id=model.id,
                model_name=model.name,
                quantization=model.quantization,
                download_gb=model.size_gb,
                os_name=engine.hardware.os_name,
                gpu_name=engine.hardware.gpu_name,
                gpu_vram_gb=engine.hardware.gpu_vram_gb,
                gpu_backend=engine.hardware.gpu_backend,
                ram_total_gb=engine.hardware.ram_total_gb,
                context_length=plan.recommended_context,
                kv_quant=plan.kv_quant,
                gpu_layers=plan.gpu_layers,
                total_layers=plan.total_layers,
                moe_offload_pattern=plan.moe_offload_pattern,
                cold_start_ms=cold_start_ms,
                cold_ttft_ms=None,
                cold_tok_per_sec=None,
                warm_ttft_ms=None,
                warm_tok_per_sec=None,
                peak_vram_gb=sampler.peak_vram_gb,
                peak_ram_gb=sampler.peak_ram_used_gb or None,
                failure_reason=err,
                recommended_adjustment=adj,
                reserve_gb=reserve_gb,
            )
            saved = save_profile(failed_profile, base_dir=profiles_root)
            return failed_profile, saved

        # Realistic shared coding prefix to exercise KV prefix caching
        shared_prefix = (
            "You are assisting with a Python local inference runtime. "
            "Keep answers concise and accurate.\n\n"
            "Context snippet:\n"
            "```python\n"
            "def split_layers(size_gb: float, layers: int, vram_gb: float) -> int:\n"
            "    per_layer = size_gb / max(1, layers)\n"
            "    return min(layers, int(max(0.0, vram_gb) / per_layer))\n"
            "```"
        )
        if workload_text:
            shared_prefix += "\n\nAdditional context for the calibration workload:\n" + workload_text
        history: list[dict[str, Any]] = [
            {"role": "system", "content": shared_prefix},
            {"role": "user", "content": "Explain what split_layers returns when vram_gb is 0, in two sentences."},
        ]
        reply1, cold_ttft, cold_tps, cold_prefill, cold_prompt_tokens = _stream_timed_turn(engine, model.id, history, max_tokens=72)
        history.append({"role": "assistant", "content": reply1})
        history.append({"role": "user", "content": "Now write a one-line pytest assertion for that edge case."})
        _, warm_ttft, warm_tps, warm_prefill, warm_prompt_tokens = _stream_timed_turn(engine, model.id, history, max_tokens=64)

        failed = st["backend_mode"] == "llama-server" and (
            cold_tps is None or warm_tps is None or cold_ttft is None or warm_ttft is None
        )
        profile = LaunchProfile(
            schema_version="1.2.0", installation=installation_id(),
            vulcaris_version=__version__,
            recorded_at_utc=now_utc_iso(),
            status="failed" if failed else "passed",
            backend_mode=st["backend_mode"],
            model_id=model.id,
            model_name=model.name,
            quantization=model.quantization,
            download_gb=model.size_gb,
            os_name=engine.hardware.os_name,
            gpu_name=engine.hardware.gpu_name,
            gpu_vram_gb=engine.hardware.gpu_vram_gb,
            gpu_backend=engine.hardware.gpu_backend,
            ram_total_gb=engine.hardware.ram_total_gb,
            context_length=plan.recommended_context,
            kv_quant=plan.kv_quant,
            gpu_layers=plan.gpu_layers,
            total_layers=plan.total_layers,
            moe_offload_pattern=plan.moe_offload_pattern,
            cold_start_ms=cold_start_ms,
            cold_ttft_ms=cold_ttft,
            cold_tok_per_sec=cold_tps,
            warm_ttft_ms=warm_ttft,
            warm_tok_per_sec=warm_tps,
            peak_vram_gb=sampler.peak_vram_gb,
            peak_ram_gb=sampler.peak_ram_used_gb or None,
            cold_prefill_tok_per_sec=cold_prefill,
            warm_prefill_tok_per_sec=warm_prefill,
            cold_prompt_tokens=cold_prompt_tokens,
            warm_prompt_tokens=warm_prompt_tokens,
            reserve_gb=reserve_gb,
            failure_reason="Runtime did not report complete generation timings for both turns." if failed else None,
        )
        saved = save_profile(profile, base_dir=profiles_root)
        return profile, saved
    finally:
        sampler.stop()
