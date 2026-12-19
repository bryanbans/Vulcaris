"""Opt-in, local-only hardware measurements for manual community review."""
import platform
import threading
from pathlib import Path
from statistics import median

from vulcaris.downloader import verify_sha256
from vulcaris.engine import BenchEngine
from vulcaris.hardware import engine_hardware
from vulcaris.models import get_model
from vulcaris.optimize import CHECK_NAMES, measure
from vulcaris.planner import plan_execution
from vulcaris.stability import duration_seconds


def benchmark(config, model_id, context, cache, progress, *, worker=None, cancel=None, on_step=None,
              preset=None, duration_s=0, comparison=None, evidence=None, candidate="default",
              task="chat", seed=None, expected_runtime=None, study=None, batch_study=False, execute_checks=False):
    duration_seconds(duration_s)
    if preset:
        context = preset.plan["recommended_context"]
        cache = preset.plan["kv_quant"]
    spec = get_model(model_id)
    # A baseline of a catalog image model runs with its projector loaded, as it runs in chat.
    # Comparisons and studies stay text-only.
    plain = preset is None and comparison is None and study is None
    if not spec or not spec.sha256 or (spec.mmproj_filename and not plain) or "chat" not in spec.capabilities:
        raise ValueError("Choose a pinned chat-capable text model from the catalog.")
    if not 512 <= context <= spec.context_length:
        raise ValueError(f"Choose a context between 512 and {spec.context_length} tokens.")
    worker = worker or BenchEngine(config=config)
    model = next((m for m in worker.all_models() if m.id == spec.id and m.local_path), None)
    if not model:
        raise ValueError(f"Install {spec.id} before benchmarking.")
    hw = engine_hardware(worker.hardware)
    if not hw.llama_server_path:
        raise ValueError("Install the llama-server engine first.")
    if comparison is not None and candidate not in ("default", "plan") and not preset:
        from vulcaris.optimize import PRESETS, _measured
        preset = _measured(hw, [model], task, PRESETS[candidate], 0)
        if not preset:
            raise ValueError("No matching measured preset. Run Optimize My PC for this task and model first.")
        context, cache = preset.plan["recommended_context"], preset.plan["kv_quant"]
    reserve = preset.plan["reserve_gb"] if preset else 0
    plan = plan_execution(model, hw, context_length=context, kv_quant=cache, reserve_gb=reserve)
    if plan.tier_mode == "insufficient" or plan.ssd_mmap_gb:
        raise ValueError(
            f"The plan needs about {plan.ssd_mmap_gb:.2f} GiB of disk-backed weights. "
            "This benchmark requires the model to fit in memory. Close other apps and retry "
            "or choose a smaller model."
        )
    if cache != plan.kv_quant:
        raise ValueError(f"Unsupported cache for this backend. Try --kv-quant {plan.kv_quant}.")
    progress(f"Verifying {spec.id} against the catalog SHA-256...")
    if not verify_sha256(Path(model.local_path), spec.sha256):
        raise ValueError("Model checksum mismatch. Reinstall the catalog file.")
    threads = hw.cpu_physical_cores or hw.cpu_cores
    settings = dict(model_id=spec.id, context_length=context, kv_quant=cache, _threads=threads)
    if preset:
        threads = preset.measurement["threads"]
        settings.update(_threads=threads, reserve_gb=reserve)
    if comparison is not None:
        from vulcaris.screening import compare
        try:
            if study is not None:
                from vulcaris.native_study import stage
                return stage(worker, settings, spec.sha256, hw, progress, task, candidate, seed,
                             preset, expected_runtime, study, batch_study, execute_checks)
            return compare(worker, settings, spec.sha256, hw, cancel or threading.Event(), progress, comparison,
                           candidate=candidate, task=task, seed=seed, preset=preset, expected_runtime=expected_runtime,
                           execute_checks=execute_checks)
        finally:
            worker.screen_placements = None
    workload = f"{duration_s}s of repeated replies with checks before and after" if duration_s else "two chat checks and nine timed replies"
    progress(f"Running {workload} on {hw.gpu_backend}...")
    result = measure(worker, settings, "chat", cancel or threading.Event(), repeats=9, on_step=on_step, duration_s=duration_s)
    if evidence is not None and result.get("launch"):
        from uuid import uuid4
        evidence.update(schema=1, run_id=uuid4().hex, workload="chat-v1", requested=settings,
                        launch=result["launch"], events=result["events"], outcome="passed" if result["checks"] == 2 else "missed")
    if preset and (result["layers"] != plan.gpu_layers or result["tier"] != plan.tier_mode
                   or result["experts"] != plan.moe_offload_pattern):
        raise ValueError("Model placement changed. Run Optimize My PC again.")
    # Build from an allowlist. Never serialize a profile, engine state or generated text.
    report = dict(
        kind="native_chat_benchmark", version=1, model_id=spec.id, sha256=spec.sha256,
        os=platform.system(), logical_cores=hw.cpu_cores, ram_gib=round(hw.ram_total_gb),
        planned_backend=hw.gpu_backend, detected_vram_gib=round(hw.gpu_vram_gb, 1),
        threads=threads, context_length=context, kv_quant=cache,
        gpu_layers=result["layers"], placement=result["tier"],
        load_s=result["load_s"], first_token_ms=result["first_ms"],
        decode_tok_s=result["speed"],
        peak_system_ram_gib=result["ram"], peak_system_vram_gib=result["vram"],
        checks={name: result["outcomes"][name] for name in CHECK_NAMES["chat"]},
        chat_checks_passed=result["checks"], chat_checks_total=2,
    )
    if spec.mmproj_filename:
        report["image_projector_loaded"] = True
    if preset:
        report.update(kind="tuned_chat_benchmark", preset=preset.measurement["preset"],
                      tuning_task=preset.workload, reserve_gib=reserve)
    if duration_s:
        fields = ("replies", "decode_tok_s", "first_token_ms", "system_ram_gib", "system_vram_gib")
        report.update(kind="sustained_chat_benchmark", duration_s=duration_s,
                      elapsed_s=result["elapsed_s"], replies=result["replies"],
                      phases=[{k: phase[k] for k in fields} for phase in result["phases"]])
        for field in ("initial_checks", "final_checks"):
            report[field] = {name: result[field][name] for name in CHECK_NAMES["chat"]}
    else:
        speeds = [speed for _, speed in result["samples"]]
        report.update(first_three_tok_s=round(median(speeds[:3]), 2),
                      last_three_tok_s=round(median(speeds[-3:]), 2),
                      samples=[dict(first_token_ms=t, decode_tok_s=round(s, 2)) for t, s in result["samples"]])
    return report
