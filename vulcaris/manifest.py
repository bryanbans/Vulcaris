"""Authoritative compatibility manifest loader & deterministic first-run recommender."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from vulcaris.hardware import HardwareProfile
from vulcaris.models import ModelSpec, load_catalog, load_manifest_raw
from vulcaris.planner import PLACEMENT_RANK, ExecutionPlan, plan_automatic, plan_workload
from vulcaris.setup_advice import explain
from vulcaris.runtime_profiles import DEFAULT_RUNTIME_PROFILE


@dataclass
class Recommendation:
    workload: str
    schema_version: str
    model: dict[str, Any]
    plan: dict[str, Any]
    support_tier: str
    download_gb: float
    scratch_gb: float
    total_disk_needed_gb: float
    rationale: str
    installed: bool
    can_start: bool
    measurement: dict[str, Any] | None = None
    explanation: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_manifest() -> dict[str, Any]:
    return load_manifest_raw()


def recommend_for_hardware(
    hw: HardwareProfile,
    workload: str = "coding",
    kv_quant: str | None = None,
    *,
    models: list[ModelSpec] | None = None,
    runtime_profile: str = DEFAULT_RUNTIME_PROFILE,
    reserve_gb: float = 0.0,
    explicit_model: bool = False,
    prefer_small: bool = False,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> Recommendation:
    """Resolve a single deterministic model + context recommendation shared by CLI and Desktop UI."""
    required = None
    if input_tokens is not None or output_tokens is not None:
        if any(type(n) is not int or n < 1 for n in (input_tokens, output_tokens)):
            raise ValueError("Supply positive input_tokens and output_tokens together.")
        if workload.lower() not in ("coding", "chat", "vision"):
            raise ValueError("Choose coding, chat or vision.")
        required = input_tokens + output_tokens
        if kv_quant is not None and kv_quant not in ("f16", "q8_0", "q4_0"):
            raise ValueError("Unsupported cache precision.")
    raw = load_manifest_raw()
    wl = workload.lower() if workload.lower() in ("chat", "coding", "vision") else "coding"

    candidates: list[tuple[tuple, ModelSpec, ExecutionPlan, str, bool, bool, float, float]] = []
    for spec in (load_catalog() if models is None else models):
        if wl not in spec.capabilities:
            continue
        if not explicit_model and runtime_profile == DEFAULT_RUNTIME_PROFILE and spec.id == "qwen2.5-coder-7b-q3_k_m":
            continue
        if required and required > spec.context_length:
            continue
        settings = dict(kv_quant=kv_quant, runtime_profile=runtime_profile, reserve_gb=reserve_gb)
        plan = (plan_workload(spec, hw, required, **settings) if required
                else plan_automatic(spec, hw, **settings))
        if required and kv_quant and plan.kv_quant != kv_quant:
            continue
        support_tier = spec.support.get(hw.gpu_backend, "experimental")
        installed = bool(spec.local_path and (not spec.mmproj_filename or spec.local_mmproj_path))
        download_gb = 0.0 if spec.local_path else spec.size_gb
        if spec.mmproj_filename and not spec.local_mmproj_path:
            download_gb += spec.mmproj_size_gb or spec.scratch_gb
        download_gb = round(download_gb, 2)
        # Match the downloader preflight while giving installed files credit.
        total_disk = 0.0 if installed else round(max(
            download_gb, (0.0 if spec.local_path else spec.size_gb) + spec.scratch_gb
        ), 2)
        rank = PLACEMENT_RANK[plan.tier_mode]
        can_start = rank >= PLACEMENT_RANK["cpu_ram"] and total_disk <= hw.disk_free_gb
        supported = installed or support_tier != "experimental"
        can_start = can_start and supported
        # Everyday chat prefers a model that answers directly: a reasoning model writes long working first.
        direct = not (wl == "chat" and "reasoning" in spec.capabilities)
        score = (
            can_start, rank, supported, direct,
            rank == PLACEMENT_RANK["hybrid_gpu_ram"] and spec.is_moe and plan.vram_allocated_gb >= 4,
            installed, spec.size_gb if rank == PLACEMENT_RANK["gpu_only"] else -spec.size_gb,
        )
        if prefer_small:
            score = (can_start, -plan.total_required_gb, installed, rank)
        candidates.append((score, spec, plan, support_tier, installed, can_start, download_gb, total_disk))

    if not candidates and required:
        raise ValueError(f"No matching model supports {required:,} tokens with these settings.")
    if not candidates:
        raise ValueError(f"No manifest models match workload '{wl}'")

    best = max(candidates, key=lambda item: item[0])
    _, best_spec, best_plan, support_tier, installed, can_start, download_gb, total_disk = best
    rationale = (
        f"Selected {best_spec.name} for {wl} on {hw.gpu_name} ({hw.gpu_vram_gb:.1f} GB VRAM, "
        f"{hw.ram_available_gb:.1f} GB free RAM): {best_plan.fit_label} at {best_plan.recommended_context} "
        f"context ({support_tier} on {hw.gpu_backend})."
    )

    if best_plan.placement_advice:
        rationale += " " + best_plan.placement_advice

    return Recommendation(
        workload=wl,
        schema_version=str(raw.get("schema_version", "1.0.0")),
        model=best_spec.to_dict(),
        plan=best_plan.to_dict(),
        support_tier=support_tier,
        download_gb=download_gb,
        scratch_gb=round(total_disk - download_gb, 2),
        total_disk_needed_gb=total_disk,
        rationale=rationale,
        installed=installed,
        can_start=can_start,
        explanation=explain(hw, wl, best, candidates, reserve_gb=reserve_gb, explicit=explicit_model),
    )
