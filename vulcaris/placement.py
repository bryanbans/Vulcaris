"""Placement check: keep Vulcaris at least as fast as llama.cpp's own memory fitting on this PC.

The first time a model starts with a partial GPU placement, Vulcaris times its own plan and
llama.cpp's native `--fit` placement with the same engine, weights, context, and cache, then
keeps the faster one. The result is saved per model file, settings, GPU, and engine build so
later launches start directly with the winner.
"""

from __future__ import annotations

import hashlib
import json
import statistics
import time
import urllib.request
from pathlib import Path
from typing import Any

from vulcaris.planner import ExecutionPlan
from vulcaris.storage import vulcaris_home

NATIVE_BATCHES = ((512, 128), (1024, 512))


def batch_flags(args, override=None):
    """Expected logical and physical batches. None preserves an omitted flag."""
    if override is not None:
        if override not in NATIVE_BATCHES:
            raise ValueError("Unsupported native study batch.")
        return dict(batch=str(override[0]), microbatch=str(override[1]))
    return {key: args[args.index(flag) + 1] if flag in args else None
            for key, flag in (("batch", "-b"), ("microbatch", "-ub"))}


VULCARIS = "vulcaris"
LEGACY_VULCARIS = "benchlm"  # The same policy, as saved before v0.46.0.
NATIVE_FIT = "llama_cpp_fit"
POLICY_LABELS = {VULCARIS: "Vulcaris placement", NATIVE_FIT: "llama.cpp fit"}

# Decode must improve by at least this much before the native placement replaces Vulcaris's.
# Smaller differences are within run-to-run noise, and Vulcaris's plan usually leaves more VRAM free.
MIN_GAIN = 0.02
NATIVE_DEFAULT_MARGIN_MIB = 1024
MEASURE_TURNS = 3
MEASURE_TOKENS = 64
_CACHE_VERSION = 1

# A fixed prompt of roughly 400 tokens so prompt processing is measured too.
_PROMPT = (
    "You are reviewing a maintenance log for a small regional water utility. "
    + " ".join(
        f"Station {i} reported pressure within range, a routine valve inspection, and no customer complaints."
        for i in range(1, 21)
    )
    + " Summarize the overall condition of the network in one short paragraph."
)


def placement_eligible(plan: ExecutionPlan, gpu_backend: str) -> tuple[bool, str]:
    """Only partial GPU placements can differ between the two policies."""
    if gpu_backend == "cpu" or plan.gpu_layers <= 0:
        return False, "The model runs on the CPU, so there is no GPU placement to compare."
    if plan.tier_mode == "gpu_only" and not plan.moe_offload_pattern and plan.gpu_layers >= plan.total_layers:
        return False, "The whole model fits in VRAM, so both placements are the same."
    # Native fit removes tensor overrides. A timing win alone does not prove
    # that it kept a requested reserve or the memory-pressure placement.
    if plan.reserve_gb > 0 or (plan.moe_offload_pattern and plan.ubatch_size != plan.batch_size):
        return False, "Keeping the memory plan to protect GPU headroom."
    return True, ""


def native_fit_command(command: list[str], reserve_gb: float = 0.0) -> list[str]:
    """Turn a Vulcaris launch command into llama.cpp's own fitting with the same model and settings."""
    native = list(command)
    if "-ot" in native:
        index = native.index("-ot")
        del native[index:index + 2]
    if "-ngl" in native:
        native[native.index("-ngl") + 1] = "auto"
    else:
        native.extend(["-ngl", "auto"])
    margin = max(NATIVE_DEFAULT_MARGIN_MIB, round(reserve_gb * 1024))
    return [*native, "--fit", "on", "--fit-target", str(margin)]


def _file_stamp(path: str | None) -> list[Any]:
    if not path:
        return []
    try:
        stat = Path(path).stat()
        return [str(Path(path).resolve()), stat.st_size, stat.st_mtime_ns]
    except OSError:
        return [path]


def placement_key(
    *, gguf: str, mmproj: str | None, binary: str, command: list[str], gpus: list[dict[str, Any]],
) -> str:
    """Identify one model file, launch settings, GPU, and engine build.

    Vulcaris's own layer and expert split depends on how much VRAM happens to be free at
    launch, so those values are left out. Otherwise the saved result would rarely match.
    """
    settings = [arg for arg in command[1:]]
    for flag in ("-ot", "--slot-save-path"):  # the slot folder does not change placement
        if flag in settings:
            index = settings.index(flag)
            del settings[index:index + 2]
    for flag in ("-m", "--port", "--mmproj", "-ngl"):
        if flag in settings:
            settings[settings.index(flag) + 1] = ""
    material = {
        "model": _file_stamp(gguf),
        "mmproj": _file_stamp(mmproj),
        "engine": _file_stamp(binary),
        "settings": settings,
        "gpus": gpus,
    }
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode("utf-8")).hexdigest()[:32]


def cache_path() -> Path:
    return vulcaris_home() / "placement.json"


def load_results() -> dict[str, dict[str, Any]]:
    try:
        raw = json.loads(cache_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict) or raw.get("version") != _CACHE_VERSION or not isinstance(raw.get("results"), dict):
        return {}
    results = {}
    for key, value in raw["results"].items():
        if not isinstance(value, dict):
            continue
        if value.get("winner") == LEGACY_VULCARIS:
            value["winner"] = VULCARIS
        arms = value.get("arms")
        if isinstance(arms, dict) and LEGACY_VULCARIS in arms:
            arms[VULCARIS] = arms.pop(LEGACY_VULCARIS)
        if value.get("winner") in POLICY_LABELS:
            results[key] = value
    return results


def _write_results(results: dict[str, dict[str, Any]]) -> None:
    target = cache_path()
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps({"version": _CACHE_VERSION, "results": results}, indent=2), encoding="utf-8")
    tmp.replace(target)


def save_result(key: str, result: dict[str, Any]) -> None:
    results = load_results()
    results[key] = result
    _write_results(results)


def forget_result(key: str) -> None:
    results = load_results()
    if results.pop(key, None) is not None:
        _write_results(results)


def clear_results() -> int:
    count = len(load_results())
    _write_results({})
    return count


def measure_upstream(upstream: str, *, turns: int = MEASURE_TURNS, tokens: int = MEASURE_TOKENS,
                     timeout: float = 180.0) -> dict[str, Any]:
    """Time decode and prompt processing on a running llama-server with a fixed prompt."""

    def run(n_predict: int) -> dict[str, Any]:
        body = {
            "prompt": _PROMPT, "n_predict": n_predict, "temperature": 0, "seed": 7,
            "cache_prompt": False, "ignore_eos": True,
        }
        request = urllib.request.Request(
            f"{upstream}/completion", data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        timings = data.get("timings") or {}
        if not timings.get("predicted_per_second"):
            raise ValueError("The engine did not report generation timings.")
        return timings

    run(8)  # warm-up: first-token kernels and page faults
    decode: list[float] = []
    prefill: list[float] = []
    for _ in range(turns):
        timings = run(tokens)
        decode.append(float(timings["predicted_per_second"]))
        if timings.get("prompt_per_second"):
            prefill.append(float(timings["prompt_per_second"]))
    return {
        "decode_tok_per_sec": round(statistics.median(decode), 1),
        "prefill_tok_per_sec": round(statistics.median(prefill), 1) if prefill else None,
        "turns": turns,
        "tokens_per_turn": tokens,
    }


def choose_winner(ours: dict[str, Any] | None, native: dict[str, Any] | None) -> str:
    """Keep Vulcaris's plan unless llama.cpp's fit decodes measurably faster."""
    if not ours or not native:
        return VULCARIS if ours or not native else NATIVE_FIT
    if native["decode_tok_per_sec"] >= ours["decode_tok_per_sec"] * (1 + MIN_GAIN):
        return NATIVE_FIT
    return VULCARIS


def summarize(result: dict[str, Any]) -> str:
    winner = result.get("winner", VULCARIS)
    arms = result.get("arms") or {}
    ours, theirs = arms.get(VULCARIS) or {}, arms.get(NATIVE_FIT) or {}
    if ours.get("decode_tok_per_sec") and theirs.get("decode_tok_per_sec"):
        return (
            f"{POLICY_LABELS[winner]} kept: Vulcaris {ours['decode_tok_per_sec']} tok/s, "
            f"llama.cpp fit {theirs['decode_tok_per_sec']} tok/s."
        )
    if result.get("note"):
        return f"{POLICY_LABELS[winner]} kept. {result['note']}"
    return f"{POLICY_LABELS[winner]} kept."


def new_result(winner: str, arms: dict[str, Any], note: str | None = None) -> dict[str, Any]:
    return {
        "winner": winner,
        "arms": arms,
        "note": note,
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
