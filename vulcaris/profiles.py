"""Reusable, shareable Vulcaris Launch Profiles storing real measured performance and failures."""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from vulcaris import __version__
from vulcaris.storage import profiles_dir


@dataclass
class LaunchProfile:
    schema_version: str
    vulcaris_version: str
    recorded_at_utc: str
    status: str  # "passed" | "failed"
    backend_mode: str  # "llama-server" | "demo"
    model_id: str
    model_name: str
    quantization: str
    download_gb: float
    os_name: str
    gpu_name: str
    gpu_vram_gb: float
    gpu_backend: str
    ram_total_gb: float
    context_length: int
    kv_quant: str
    gpu_layers: int
    total_layers: int
    moe_offload_pattern: str | None
    cold_start_ms: float | None
    cold_ttft_ms: float | None
    cold_tok_per_sec: float | None
    warm_ttft_ms: float | None
    warm_tok_per_sec: float | None
    peak_vram_gb: float | None
    peak_ram_gb: float | None
    installation: str | None = None
    failure_reason: str | None = None
    recommended_adjustment: str | None = None

    cold_prefill_tok_per_sec: float | None = None
    warm_prefill_tok_per_sec: float | None = None
    cold_prompt_tokens: int | None = None
    warm_prompt_tokens: int | None = None
    reserve_gb: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> LaunchProfile:
        return cls(
            schema_version=str(raw.get("schema_version", "1.0.0")),
            vulcaris_version=str(raw.get("vulcaris_version") or raw.get("benchlm_version") or __version__),
            recorded_at_utc=str(raw.get("recorded_at_utc", "")),
            status=str(raw.get("status", "passed")),
            backend_mode=str(raw.get("backend_mode", "llama-server")),
            model_id=str(raw["model_id"]),
            model_name=str(raw.get("model_name", raw["model_id"])),
            quantization=str(raw.get("quantization", "GGUF")),
            download_gb=float(raw.get("download_gb", 0.0)),
            os_name=str(raw.get("os_name", "")),
            gpu_name=str(raw.get("gpu_name", "")),
            gpu_vram_gb=float(raw.get("gpu_vram_gb", 0.0)),
            gpu_backend=str(raw.get("gpu_backend", "cpu")),
            ram_total_gb=float(raw.get("ram_total_gb", 0.0)),
            context_length=int(raw.get("context_length", 8192)),
            kv_quant=str(raw.get("kv_quant", "q8_0")),
            gpu_layers=int(raw.get("gpu_layers", 0)),
            total_layers=int(raw.get("total_layers", 1)),
            moe_offload_pattern=raw.get("moe_offload_pattern"),
            cold_start_ms=raw.get("cold_start_ms"),
            cold_ttft_ms=raw.get("cold_ttft_ms"),
            cold_tok_per_sec=raw.get("cold_tok_per_sec"),
            warm_ttft_ms=raw.get("warm_ttft_ms"),
            warm_tok_per_sec=raw.get("warm_tok_per_sec"),
            peak_vram_gb=raw.get("peak_vram_gb"),
            peak_ram_gb=raw.get("peak_ram_gb"),
            installation=raw.get("installation"),
            failure_reason=raw.get("failure_reason"),
            recommended_adjustment=raw.get("recommended_adjustment"),
            cold_prefill_tok_per_sec=raw.get("cold_prefill_tok_per_sec"),
            warm_prefill_tok_per_sec=raw.get("warm_prefill_tok_per_sec"),
            cold_prompt_tokens=raw.get("cold_prompt_tokens"),
            warm_prompt_tokens=raw.get("warm_prompt_tokens"),
            reserve_gb=raw.get("reserve_gb", 0.0),
        )


def _safe_slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", text)[:80]


def save_profile(profile: LaunchProfile, base_dir: Path | None = None) -> Path:
    root = base_dir or profiles_dir()
    root.mkdir(parents=True, exist_ok=True)
    fname = f"{_safe_slug(profile.model_id)}__{profile.context_length}__{profile.kv_quant}.json"
    if profile.reserve_gb:
        fname = f"{Path(fname).stem}__reserve-{profile.reserve_gb:g}.json"
    out = root / fname
    out.write_text(json.dumps(profile.to_dict(), indent=2), encoding="utf-8")
    return out


def list_profiles(base_dir: Path | None = None) -> list[LaunchProfile]:
    root = base_dir or profiles_dir()
    if not root.exists():
        return []
    found: list[LaunchProfile] = []
    for fp in sorted(root.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            raw = json.loads(fp.read_text(encoding="utf-8"))
            found.append(LaunchProfile.from_dict(raw))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return found


def latest_profile_for_model(model_id: str, base_dir: Path | None = None) -> LaunchProfile | None:
    for p in list_profiles(base_dir=base_dir):
        if p.model_id == model_id and p.backend_mode == "llama-server":
            return p
    for p in list_profiles(base_dir=base_dir):
        if p.model_id == model_id:
            return p
    return None


def now_utc_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
