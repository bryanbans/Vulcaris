"""Hardware lookup over matched benchmark results.

Published reports ship with Vulcaris (vulcaris/benchmarks). Reports from this PC's own
`vulcaris bench-hardware` runs are read from the evals folder. Every row keeps the exact
settings it was tested with, so a result is never shown without its configuration.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from statistics import median
from typing import Any

REPORT_KIND = "matched_hardware_benchmark"

# Workloads a configuration can complete. Each maps a row to True (completed), False, or None (not measured).
WORKLOADS: dict[str, str] = {
    "started": "Model started",
    "coding_suite": "Full coding suite",
    "multi_file": "Multi-file refactor",
    "tool_calls": "Tool calls (OpenAI + Anthropic)",
    "long_prompt": "12K-token prompt verified",
    "within_budget": "Stayed within VRAM budget",
}
POLICY_LABELS = {"vulcaris": "Vulcaris placement", "benchlm": "Vulcaris placement", "llama_cpp_auto_fit": "llama.cpp auto-fit"}


def published_dir() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    base = Path(meipass) / "vulcaris" if meipass else Path(__file__).resolve().parent
    return base / "benchmarks"


def _read_reports(folder: Path, source: str) -> list[dict[str, Any]]:
    reports: list[dict[str, Any]] = []
    if not folder.is_dir():
        return reports
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("kind") == REPORT_KIND and isinstance(data.get("rows"), list):
            reports.append({**data, "_source": source, "_file": path.name})
    return reports


def load_reports(local_dir: Path | None = None) -> list[dict[str, Any]]:
    reports = _read_reports(published_dir(), "published")
    if local_dir is not None:
        reports += _read_reports(Path(local_dir), "this_pc")
    return reports


def _engine_build(report: dict[str, Any]) -> str | None:
    engine = report.get("llama_cpp") or {}
    match = re.search(r"(b\d{4,6})", str(engine.get("release") or "")) or re.search(
        r"build (\d+)", str(engine.get("version") or ""))
    if not match:
        return None
    build = match.group(1)
    return build if build.startswith("b") else f"b{build}"


def _completion(row: dict[str, Any]) -> dict[str, bool | None]:
    ready = bool(row.get("ready"))
    tasks = row.get("tasks") or []
    tools = row.get("tool_checks") or []
    multi = next((t for t in tasks if t.get("id") == "multifile_refactor"), None)
    verified = row.get("longest_verified_prompt")
    over = row.get("exceeds_nominal_budget")
    return {
        "started": ready,
        "coding_suite": (bool(tasks) and all(t.get("passed") for t in tasks)) if ready and tasks else (False if not ready else None),
        "multi_file": bool(multi.get("passed")) if ready and multi else (False if not ready else None),
        "tool_calls": (bool(tools) and all(t.get("passed") for t in tools)) if ready and tools else (False if not ready else None),
        "long_prompt": (verified is not None and verified >= 12000) if ready else False,
        "within_budget": (over is False) if ready and over is not None else (False if not ready else None),
    }


def _row_prefill(row: dict[str, Any]) -> float | None:
    direct = row.get("prefill_tok_per_sec")
    if direct is not None:
        return round(float(direct), 1)
    probes = row.get("context_probes") or []
    rates = [float(p["prefill_tok_per_sec"]) for p in probes if p.get("prefill_tok_per_sec") is not None]
    return round(median(rates), 1) if rates else None


def flatten(reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per tested configuration, carrying its full settings and outcome."""
    rows: list[dict[str, Any]] = []
    for report in reports:
        hw = report.get("hardware") or {}
        build = _engine_build(report)
        for row in report["rows"]:
            tasks = row.get("tasks") or []
            tools = row.get("tool_checks") or []
            rows.append({
                "id": f"{report['_source']}:{report['_file']}:{row.get('policy')}:{row.get('target_gpu_gib')}",
                "source": report["_source"],
                "report_file": report["_file"],
                "recorded_at": report.get("recorded_at_utc"),
                "vulcaris_version": report.get("vulcaris_version") or report.get("benchlm_version"),
                "gpu": hw.get("gpu"),
                "gpu_vram_gib": hw.get("gpu_vram_gib"),
                "vram_budget_gib": row.get("target_gpu_gib"),
                "os": hw.get("os"),
                "cpu": hw.get("cpu"),
                "ram_gib": hw.get("ram_gib"),
                "model_id": report.get("model_id"),
                "model_name": report.get("model_name"),
                "settings": {
                    "quantization": report.get("model_quantization"),
                    "context_length": report.get("context_length"),
                    "kv_cache": row.get("requested_cache") or report.get("kv_quant"),
                    "placement": "vulcaris" if row.get("policy") == "benchlm" else row.get("policy"),
                    "placement_label": POLICY_LABELS.get(row.get("policy"), row.get("policy")),
                    "vram_budget_gib": row.get("target_gpu_gib"),
                    "headroom_gib": report.get("headroom_gib"),
                    "allocation_target_gib": row.get("allocation_target_gib"),
                    "gpu_layers": row.get("gpu_layers"),
                    "moe_experts_on_cpu": bool(row.get("expert_override") or row.get("benchlm_expert_override")),
                    "engine_build": build,
                    "vulcaris_version": report.get("vulcaris_version") or report.get("benchlm_version"),
                },
                "results": {
                    "ready": bool(row.get("ready")),
                    "startup_error": row.get("startup_error"),
                    "decode_tok_per_sec": row.get("coding_decode_tok_per_sec"),
                    "prefill_tok_per_sec": _row_prefill(row),
                    "coding_passed": sum(1 for t in tasks if t.get("passed")),
                    "coding_total": len(tasks),
                    "tools_passed": sum(1 for t in tools if t.get("passed")),
                    "tools_total": len(tools),
                    "longest_verified_prompt": row.get("longest_verified_prompt"),
                    "peak_vram_gib": row.get("peak_vram_gib"),
                    "peak_ram_gib": row.get("peak_ram_used_gib"),
                    "exceeds_budget": row.get("exceeds_nominal_budget"),
                },
                "completed": _completion(row),
            })
    return rows


def _latest_only(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the newest run of each configuration so superseded runs don't crowd the results."""
    newest: dict[tuple, dict[str, Any]] = {}
    for row in rows:
        s = row["settings"]
        key = (row["source"], row["gpu"], row["os"], row["model_id"], s["context_length"], s["kv_cache"],
               s["placement"], row["vram_budget_gib"])
        if key not in newest or (row["recorded_at"] or "") > (newest[key]["recorded_at"] or ""):
            newest[key] = row
    return [r for r in rows if newest.get((r["source"], r["gpu"], r["os"], r["model_id"], r["settings"]["context_length"],
                                           r["settings"]["kv_cache"], r["settings"]["placement"], r["vram_budget_gib"])) is r]


def _num(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "", "any") else None
    except (TypeError, ValueError):
        return None


def lookup(
    rows: list[dict[str, Any]],
    *,
    gpu: str | None = None,
    vram: float | None = None,
    os_name: str | None = None,
    model: str | None = None,
    context: int | None = None,
    workload: str | None = None,
    completed_only: bool = False,
    latest_only: bool = True,
) -> dict[str, Any]:
    """Filter tested configurations. `vram` keeps configurations whose budget fits in that much GPU memory."""
    if workload and workload not in WORKLOADS:
        raise ValueError(f"Unknown workload: {workload}")
    facets = {
        "gpu": sorted({r["gpu"] for r in rows if r["gpu"]}),
        "vram": sorted({r["vram_budget_gib"] for r in rows if r["vram_budget_gib"] is not None}),
        "os": sorted({r["os"] for r in rows if r["os"]}),
        "model": sorted({(r["model_id"], r["model_name"]) for r in rows if r["model_id"]}),
        "context": sorted({r["settings"]["context_length"] for r in rows if r["settings"]["context_length"]}),
        "workloads": WORKLOADS,
    }
    picked = _latest_only(rows) if latest_only else list(rows)
    if gpu:
        picked = [r for r in picked if (r["gpu"] or "").lower() == gpu.lower()]
    if vram is not None:
        picked = [r for r in picked if r["vram_budget_gib"] is not None and r["vram_budget_gib"] <= vram]
    if os_name:
        picked = [r for r in picked if (r["os"] or "").lower() == os_name.lower()]
    if model:
        needle = model.lower()
        picked = [r for r in picked if needle in (r["model_id"] or "").lower() or needle in (r["model_name"] or "").lower()]
    if context:
        picked = [r for r in picked if (r["settings"]["context_length"] or 0) >= context]
    if completed_only:
        key = workload or "started"
        picked = [r for r in picked if r["completed"].get(key) is True]
    picked.sort(key=lambda r: (
        -(r["completed"].get(workload or "started") is True),
        -(r["results"]["decode_tok_per_sec"] or 0),
    ))
    return {
        "rows": picked,
        "count": len(picked),
        "total": len(rows),
        "facets": {**facets, "model": [{"id": i, "name": n} for i, n in facets["model"]]},
        "filters": {
            "gpu": gpu, "vram": vram, "os": os_name, "model": model, "context": context,
            "workload": workload, "completed_only": completed_only, "latest_only": latest_only,
        },
    }


def query(params: dict[str, Any], local_dir: Path | None = None) -> dict[str, Any]:
    """Run a lookup from loosely typed parameters (HTTP query strings or CLI arguments)."""
    def text(name: str) -> str | None:
        value = params.get(name)
        if value is None or str(value).strip().lower() in ("", "any", "all"):
            return None
        return str(value).strip()

    def flag(name: str, default: bool) -> bool:
        value = params.get(name)
        if value is None:
            return default
        return str(value).lower() in ("1", "true", "yes", "on")

    context = _num(params.get("context"))
    return lookup(
        flatten(load_reports(local_dir)),
        gpu=text("gpu"), vram=_num(params.get("vram")), os_name=text("os"), model=text("model"),
        context=int(context) if context else None, workload=text("workload"),
        completed_only=flag("completed", False), latest_only=flag("latest", True),
    )
