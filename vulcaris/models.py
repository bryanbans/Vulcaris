"""Single-source-of-truth model catalog loaded from manifest.json + dynamic local GGUF specs."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from vulcaris.gguf import GGUFInfo


def _resource_root() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "vulcaris"
    return Path(__file__).resolve().parent


MANIFEST_PATH = _resource_root() / "manifest.json"


@dataclass(frozen=True)
class ModelSpec:
    id: str
    name: str
    family: str
    parameters: str
    quantization: str
    size_gb: float
    layers: int
    context_length: int
    capabilities: tuple[str, ...]  # "chat", "coding", "vision"
    description: str
    hf_repo: str
    default_filename: str
    mmproj_filename: str | None = None
    scratch_gb: float = 1.5
    default_context: int = 8192
    is_moe: bool = False
    sha256: str | None = None
    mmproj_sha256: str | None = None
    support: dict[str, str] = field(default_factory=dict)
    local_path: str | None = None
    head_count: int | None = None
    head_count_kv: int | None = None
    embedding_length: int | None = None
    routed_expert_bytes: tuple[int, ...] = ()
    input_embedding_bytes: int = 0
    attention_key_length: int | None = None
    attention_value_length: int | None = None
    mmproj_size_gb: float | None = None
    mmproj_download_gb: float | None = None  # published projector size, for download labels only
    local_mmproj_path: str | None = None
    source: str = "catalog"  # "catalog", "local" (found in the models folder), or "imported" (opened from disk)
    provenance: dict[str, Any] | None = None  # where the local file came from, when Vulcaris downloaded it
    revision: str | None = None  # Hub commit the catalog files are pinned to
    license: str | None = None
    split_parts: int = 1

    def download_gb(self) -> float:
        """What is still to download: the model and, for image models, its projector."""
        size = 0.0 if self.local_path else self.size_gb
        if self.mmproj_filename and not self.local_mmproj_path:
            size += self.mmproj_download_gb or self.mmproj_size_gb or self.scratch_gb
        return round(size, 2)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("routed_expert_bytes")
        data.pop("input_embedding_bytes")
        data["capabilities"] = list(self.capabilities)
        if self.local_path:
            from vulcaris.provenance import describe

            data["source_note"] = describe(self.provenance)
        return data


def load_manifest_raw() -> dict[str, Any]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def load_catalog() -> tuple[ModelSpec, ...]:
    """Load the authoritative model catalog directly from vulcaris/manifest.json."""
    raw = load_manifest_raw()
    specs: list[ModelSpec] = []
    for entry in raw.get("models", []):
        specs.append(
            ModelSpec(
                id=entry["id"],
                name=entry["name"],
                family=entry["family"],
                parameters=entry["parameters"],
                quantization=entry["quantization"],
                size_gb=float(entry["size_gb"]),
                layers=int(entry["layers"]),
                context_length=int(entry["context_length"]),
                capabilities=tuple(entry["capabilities"]),
                description=entry["description"],
                hf_repo=entry["hf_repo"],
                default_filename=entry["default_filename"],
                mmproj_filename=entry.get("mmproj_filename"),
                scratch_gb=float(entry.get("scratch_gb", 1.5)),
                default_context=int(entry.get("default_context", 8192)),
                is_moe=bool(entry.get("is_moe", False)),
                head_count=entry.get("head_count"),
                head_count_kv=entry.get("head_count_kv"),
                embedding_length=entry.get("embedding_length"),
                attention_key_length=entry.get("attention_key_length"),
                attention_value_length=entry.get("attention_value_length"),
                mmproj_size_gb=entry.get("mmproj_size_gb"),
                mmproj_download_gb=entry.get("mmproj_download_gb"),
                sha256=entry.get("sha256"),
                mmproj_sha256=entry.get("mmproj_sha256"),
                support=dict(entry.get("support") or {}),
                revision=entry.get("revision"),
                license=entry.get("license"),
            )
        )
    return tuple(specs)


MODEL_CATALOG: tuple[ModelSpec, ...] = load_catalog()


def model_from_gguf(info: GGUFInfo) -> ModelSpec:
    """Create a ModelSpec directly from a parsed local GGUF file."""
    slug = f"local:{info.filename}"
    caps: list[str] = ["chat"]
    low = info.filename.lower()
    if any(k in low for k in ("coder", "code", "deepseek", "qwen")):
        caps.append("coding")
    if any(k in low for k in ("vision", "vl", "llava", "gemma-3")):
        caps.append("vision")
    return ModelSpec(
        id=slug,
        name=info.name,
        family=info.architecture.title(),
        parameters=f"{info.layers}L",
        quantization=info.quantization,
        size_gb=max(0.1, info.size_gb),
        layers=max(1, info.layers),
        context_length=max(2048, info.context_length),
        capabilities=tuple(caps),
        description=(f"Local GGUF ({info.architecture}, {info.tensor_count} tensors"
                     + (f", {info.split_count} parts" if info.split_count > 1 else "") + f") at {info.path}"),
        hf_repo="local",
        default_filename=info.filename,
        local_path=info.path,
        source="local",
        is_moe=info.expert_count > 1,
        head_count=info.head_count,
        head_count_kv=info.head_count_kv,
        embedding_length=info.embedding_length,
        routed_expert_bytes=info.routed_expert_bytes,
        input_embedding_bytes=info.input_embedding_bytes,
        attention_key_length=info.attention_key_length,
        attention_value_length=info.attention_value_length,
        split_parts=max(1, info.split_count),
    )


def get_model(model_id: str) -> ModelSpec | None:
    for m in load_catalog():
        if m.id == model_id:
            return m
    return None


def list_models(capability: str | None = None) -> list[ModelSpec]:
    catalog = list(load_catalog())
    if not capability or capability == "all":
        return catalog
    cap = capability.lower()
    return [m for m in catalog if cap in m.capabilities]
