"""Task-aware routing for installed local models. No inference or downloads during selection."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
import math
from pathlib import Path
import re
from statistics import median

from vulcaris.cases import installation_id
from vulcaris.eval_coding import SUITE_ID, SUITE_VERSION, list_eval_reports
from vulcaris.planner import PLACEMENT_RANK, plan_with_profile
from vulcaris.profiles import list_profiles
from vulcaris.runtime_profiles import profile_for_cache

MODES = ("automatic", "fastest", "quality", "manual")
CODE = re.compile(
    r"\b(debug|refactor|implement|code|coding|programming|traceback|regex|javascript|typescript|"
    r"python|rust|sql|codebase|compiler|algorithm|pytest|unit tests?|pull request|git diff|"
    r"recursion|api endpoint|stack trace|segfault|html|css|golang)\b|"
    r"\b(write|fix|build|optimi[sz]e|review|create|test)\b.{0,55}\b(function|script|class|app|api|query|bug)\b|"
    r"\bc\+\+|[.](py|js|cpp|rs|tsx?)\b|~~~|[\x60]{3}", re.I | re.S)


def classify(request):
    prompt = str(request.get("prompt") or "")
    if request.get("vision") or request.get("preset") == "vision":
        return "vision"
    if request.get("preset") == "coding" or request.get("code_context") or CODE.search(prompt):
        return "coding"
    if request.get("documents"):
        return "documents"
    if len(prompt) > 300 or re.search(
            r"\b(analy[sz]e|compare|investigate|reason|prove|evaluate|derive|synthesi[sz]e|design)\b", prompt, re.I):
        return "reasoning"
    return "everyday"


def planning_hardware(hw, state):
    """Estimate capacity after unloading the current process, capped at physical totals."""
    active = getattr(state, "active_plan", None)
    if not active or state.backend_mode != "llama-server" or state.lifecycle != "ready":
        return hw
    credit = active.vram_allocated_gb
    devices = []
    for gpu in hw.gpus:
        reclaim = min(credit, max(0, gpu.vram_total_gb - gpu.vram_free_gb))
        devices.append(replace(gpu, vram_free_gb=gpu.vram_free_gb + reclaim))
        credit -= reclaim
    ram = active.ram_allocated_gb + (active.vram_allocated_gb if hw.gpu_backend == "metal" else 0)
    return replace(hw, gpus=devices, ram_available_gb=min(hw.ram_total_gb, hw.ram_available_gb + ram))


def evidence(hw, profiles, reports, installation):
    """Only use real runs from this installation and GPU. Prefer comparable suite data."""
    speeds = defaultdict(list)
    scores = defaultdict(lambda: [0, 0])
    personal = defaultdict(lambda: [0, 0])
    for p in profiles:
        speed = p.warm_tok_per_sec or p.cold_tok_per_sec
        if (p.installation == installation and p.backend_mode == "llama-server" and p.status == "passed"
                and p.gpu_name == hw.gpu_name and p.gpu_backend == hw.gpu_backend
                and isinstance(speed, (int, float)) and math.isfinite(speed) and speed > 0):
            speeds[p.model_id].append(speed)
    for r in reports:
        if not isinstance(r, dict):
            continue
        hardware = r.get("hardware")
        mid = r.get("model_id")
        if (not isinstance(hardware, dict) or not isinstance(mid, str)
                or hardware.get("gpu_name", hardware.get("gpu")) != hw.gpu_name
                or r.get("installation") != installation or r.get("backend_mode") != "llama-server"
                or r.get("execution_available") is not True or r.get("reserve_met") is False):
            continue
        if (r.get("kind") == "coding_eval" and r.get("mode") == "suite"
                and r.get("suite_id") == SUITE_ID and r.get("suite_version") == SUITE_VERSION):
            passed, total = r.get("tasks_passed"), r.get("tasks_total")
            if type(total) is int and type(passed) is int and 0 <= passed <= total and total > 0:
                scores[mid][0] += passed
                scores[mid][1] += total
        elif (r.get("task") == "personal-case" and r.get("case_kind") == "coding"
              and type(r.get("passed")) is bool and r.get("checks")):
            personal[mid][0] += int(r["passed"])
            personal[mid][1] += 1
    results = {k: (*v, "personal cases") for k, v in personal.items()}
    results.update({k: (*v, "suite tasks") for k, v in scores.items()})
    return {k: median(v) for k, v in speeds.items()}, results


def _plan(model, hw, mode, minimum, target, reserve):
    # Preserve room for the actual prompt before trading context for GPU residency.
    profiles = ("quality", "balanced", "max_speed")
    if mode == "fastest":
        profiles = ("max_speed", "balanced", "quality")
    contexts = [n for n in (2048, 4096, 8192, 16384, 32768, 65536, 131072) if minimum <= n <= model.context_length]
    if not contexts and minimum <= model.context_length:
        contexts = [min(model.context_length, max(target, minimum))]
    candidates = []
    for context in contexts:
        for profile in profiles:
            plan = plan_with_profile(model, hw, profile, context_length=context, reserve_gb=reserve)
            if plan.tier_mode not in ("insufficient", "tiered_gpu_ram_ssd"):
                candidates.append(plan)
        if context >= target:
            break
    if not candidates:
        return None

    def rank(plan):
        fit = PLACEMENT_RANK[plan.tier_mode]
        precision = -profiles.index(profile_for_cache(plan.kv_quant))
        space = min(target, plan.recommended_context)
        if mode == "quality":
            return space, precision, fit
        if mode == "fastest":
            return fit, plan.gpu_layers, space, precision
        return fit, space, precision

    return max(candidates, key=rank)


def choose(request, models, hw, speeds, scores, favourites=None):
    mode = request.get("mode", "automatic")
    if mode not in MODES:
        raise ValueError("Choose Automatic, Fastest, Highest Quality, or Manual.")
    task = classify(request)
    reserve = float(request.get("reserve_gb", 0))
    if not 0 <= reserve <= 1024:
        raise ValueError("Invalid GPU memory reserve.")
    size = max(0, int(request.get("input_tokens", 0)), len(str(request.get("prompt", ""))) // 3)
    minimum = size + 1024
    document_tokens = max(0, int(request.get("document_tokens", 0)))
    target = max(minimum, min(32768, size + document_tokens + 2048), 8192)
    candidates = []
    for model in models:
        if not model.local_path or not Path(model.local_path).is_file():
            continue
        if mode == "manual" and model.id != request.get("model_id"):
            continue
        if task == "vision" and not ("vision" in model.capabilities and model.local_mmproj_path
                                     and Path(model.local_mmproj_path).is_file()):
            continue
        if mode == "manual":
            return {"model_id": model.id, "task": task, "mode": mode, "reason": "Manual selection"}
        plan = _plan(model, hw, mode, minimum, target, reserve)
        if not plan:
            continue
        speed = speeds.get(model.id)
        passed, total, kind = scores.get(model.id, (0, 0, ""))
        fit = PLACEMENT_RANK[plan.tier_mode]
        measured = (bool(speed), speed or 0)
        params = re.search(r"(\d+(?:\.\d+)?)\s*B", model.parameters, re.I)
        capacity = float(params[1]) if params else model.size_gb
        quality = (capacity, not model.local_mmproj_path, model.size_gb)
        coding = (passed > 0, passed > 0 and kind == "suite tasks", passed / max(1, total),
                  passed, "coding" in model.capabilities, total == 0)
        # Avoid heavy vision companions for ordinary text unless their results warrant it.
        light = (fit, not model.local_mmproj_path, -round(model.size_gb), measured, -model.size_gb)
        context = min(plan.recommended_context, target)
        # The owner's arena favourite comes right after fit, only when they turned that on.
        favourite = favourites.get(task) if favourites and mode == "automatic" else None
        liked = bool(favourite and favourite["model_id"] == model.id)
        if mode == "fastest":
            rank = (fit, measured, light)
        elif task == "coding":
            rank = (coding, context, quality, fit, measured)
        elif mode == "quality":
            rank = (context, quality, fit, measured)
        elif task == "everyday":
            rank = (fit, liked, light)
        elif favourite:
            rank = (fit, liked, context, quality, measured)
        else:
            rank = (context, fit, quality, measured)
        candidates.append((rank, model, plan, speed, passed, total, kind))
    if not candidates:
        if task == "vision":
            raise ValueError("Open Models and install a vision model with its matching projector that fits available memory.")
        raise ValueError("No installed model fits this request. Shorten the chat, free memory, or choose a model in Manual.")
    _, model, plan, speed, passed, total, kind = max(candidates, key=lambda c: c[0])
    favourite = (favourites or {}).get(task) if mode == "automatic" else None
    if favourite and favourite["model_id"] == model.id:
        reason = (f"Your arena favourite for {task} prompts: preferred in "
                  f"{favourite['wins'] + favourite['ties'] / 2:g} of {favourite['comparisons']} votes")
    elif mode == "fastest":
        reason = f"{speed:.1f} tokens/s measured on this PC" if speed else "Speed estimate from memory fit and size"
    elif task == "coding" and passed:
        reason = f"{passed}/{total} {kind} passed on this PC"
    elif task == "coding":
        reason = "Coding fit estimated • no passing local result"
    elif task == "vision":
        reason = "Vision model with a local projector"
    elif mode == "automatic" and task == "everyday":
        reason = "Lightweight fit for everyday chat"
    else:
        reason = ("Estimated fit for a longer conversation" if target > 8192 else
                  "Quality estimate from model capacity" if mode == "quality" else
                  "Estimated fit for document analysis" if task == "documents" else
                  "Estimated fit for reasoning")
    return dict(model_id=model.id, mode=mode, task=task, reason=reason, context_length=plan.recommended_context,
                reserve_gb=reserve, runtime_profile=profile_for_cache(plan.kv_quant), tier=plan.tier_mode,
                measured_tps=speed, coding_passed=passed, coding_total=total,
                estimated_vram_gb=plan.vram_allocated_gb)


def route(engine, request):
    hw = engine.refresh_hardware()
    if not hw.llama_server_path:
        raise ValueError("Install the local engine in Models first.")
    speeds, scores = evidence(hw, list_profiles(), list_eval_reports() if classify(request) == "coding" else [],
                              installation_id())
    from vulcaris.arena import preferences
    result = choose(request, engine.all_models(), planning_hardware(hw, engine.state), speeds, scores, preferences())
    result["free_vram_gb"] = round(sum(g.vram_free_gb for g in hw.gpus), 2) if hw.gpus else None
    return result
