"""Pre-launch checks for GGUF files that users open from disk.

The checker reads only the GGUF header and tensor directory, never the weights,
so it is fast enough to run before every launch of an imported model. Each
problem is reported with the specific reason and the next step to take.
"""

from __future__ import annotations

import json
import re
import struct
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, BinaryIO

from vulcaris.gguf import GGUF_MAGIC, GGUFInfo, inspect_gguf
from vulcaris.hardware import HardwareProfile
from vulcaris.models import ModelSpec, model_from_gguf

GIB = 1024**3

# ggml tensor types: id -> (name, elements per block, bytes per block).
GGML_TYPES: dict[int, tuple[str, int, int]] = {
    0: ("F32", 1, 4),
    1: ("F16", 1, 2),
    2: ("Q4_0", 32, 18),
    3: ("Q4_1", 32, 20),
    6: ("Q5_0", 32, 22),
    7: ("Q5_1", 32, 24),
    8: ("Q8_0", 32, 34),
    9: ("Q8_1", 32, 36),
    10: ("Q2_K", 256, 84),
    11: ("Q3_K", 256, 110),
    12: ("Q4_K", 256, 144),
    13: ("Q5_K", 256, 176),
    14: ("Q6_K", 256, 210),
    15: ("Q8_K", 256, 292),
    16: ("IQ2_XXS", 256, 66),
    17: ("IQ2_XS", 256, 74),
    18: ("IQ3_XXS", 256, 98),
    19: ("IQ1_S", 256, 50),
    20: ("IQ4_NL", 32, 18),
    21: ("IQ3_S", 256, 110),
    22: ("IQ2_S", 256, 82),
    23: ("IQ4_XS", 256, 136),
    24: ("I8", 1, 1),
    25: ("I16", 1, 2),
    26: ("I32", 1, 4),
    27: ("I64", 1, 8),
    28: ("F64", 1, 8),
    29: ("IQ1_M", 256, 56),
    30: ("BF16", 1, 2),
    34: ("TQ1_0", 256, 54),
    35: ("TQ2_0", 256, 66),
    39: ("MXFP4", 32, 17),
    40: ("NVFP4", 64, 36),
    41: ("Q1_0", 128, 18),
    42: ("Q2_0", 64, 18),
    43: ("F8_E4M3", 1, 1),
}

# Repacked ARM formats that llama.cpp stopped loading in favor of repacking Q4_0 at load time.
REMOVED_TYPES: dict[int, str] = {
    31: "Q4_0_4_4",
    32: "Q4_0_4_8",
    33: "Q4_0_8_8",
    36: "IQ4_NL_4_4",
    37: "IQ4_NL_4_8",
    38: "IQ4_NL_8_8",
}
REMOVED_FILE_TYPES = {33, 34, 35}

# Text architectures the pinned llama.cpp engine recognizes. An architecture not
# on this list may still load; the check reports it as unverified, not blocked.
KNOWN_ARCHITECTURES = frozenset({
    "afmoe", "apertus", "arcee", "arctic", "arwkv7", "baichuan", "bailingmoe", "bailingmoe2",
    "bitnet", "bloom", "chameleon", "chatglm", "codeshell", "cogvlm", "cohere2", "command-r",
    "dbrx", "deci", "deepseek", "deepseek2", "dots1", "dream", "ernie4_5", "ernie4_5-moe",
    "exaone", "exaone4", "falcon", "falcon-h1", "gemma", "gemma2", "gemma3", "gemma3n",
    "glm4", "glm4moe", "gpt-oss", "gpt2", "gptj", "gptneox", "granite", "granitehybrid",
    "granitemoe", "grok", "grovemoe", "hunyuan-dense", "hunyuan-moe", "internlm2", "jais",
    "jamba", "kimi-linear", "lfm2", "lfm2moe", "llada", "llada-moe", "llama", "llama4",
    "mamba", "mamba2", "minicpm", "minicpm3", "minimax-m2", "mistral3", "mpt", "nemotron",
    "nemotron_h", "olmo", "olmo2", "olmoe", "openelm", "orion", "pangu-embedded", "phi2",
    "phi3", "phimoe", "plamo", "plamo2", "plm", "qwen", "qwen2", "qwen2moe", "qwen2vl",
    "qwen3", "qwen3moe", "qwen3next", "qwen3vl", "qwen3vlmoe", "refact", "rnd1", "rwkv6",
    "rwkv6qwen2", "rwkv7", "seed_oss", "smallthinker", "smollm3", "stablelm", "starcoder",
    "starcoder2", "t5", "xverse",
})
EMBEDDING_ARCHITECTURES = frozenset({
    "bert", "gemma-embedding", "jina-bert-v2", "jina-bert-v3", "modern-bert", "neo-bert",
    "nomic-bert", "nomic-bert-moe", "t5encoder",
})
NON_TEXT_ARCHITECTURES = frozenset({"wavtokenizer-dec"})
# Architectures whose released checkpoints commonly pair with an mmproj vision projector.
VISION_ARCHITECTURES = frozenset({
    "cogvlm", "gemma3", "gemma3n", "llama4", "mistral3", "qwen2vl", "qwen3vl", "qwen3vlmoe",
})
_VISION_NAME_HINT = re.compile(r"(^|[-_. ])(vl|vision|llava|minicpm-?v|pixtral|moondream)([-_. ]|$)", re.I)
_SPLIT_NAME = re.compile(r"^(?P<prefix>.+)-(?P<index>\d{5})-of-(?P<count>\d{5})\.gguf$", re.I)
_LOW_PRECISION = ("IQ1", "IQ2", "Q2_K", "TQ1", "TQ2")


@dataclass
class Check:
    id: str
    status: str  # "pass", "warn", "fail"
    title: str
    detail: str
    next_step: str | None = None
    action: dict[str, Any] | None = None


@dataclass
class TensorLayout:
    version: int
    tensor_count: int
    meta: dict[str, Any]
    keys: set[str]
    data_start: int
    expected_end: int
    file_size: int
    type_bytes: dict[str, int] = field(default_factory=dict)
    unknown_types: set[int] = field(default_factory=set)
    removed_types: set[str] = field(default_factory=set)
    header_error: str | None = None


def _read(fh: BinaryIO, n: int) -> bytes:
    buf = fh.read(n)
    if len(buf) != n:
        raise EOFError
    return buf


def _read_str(fh: BinaryIO, limit: int) -> str | None:
    (length,) = struct.unpack("<Q", _read(fh, 8))
    if length > limit:
        fh.seek(length, 1)
        return None
    return _read(fh, length).decode("utf-8", errors="replace")


_SCALARS = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}


def _read_value(fh: BinaryIO, vtype: int) -> Any:
    if vtype in _SCALARS:
        fmt = _SCALARS[vtype]
        return struct.unpack(fmt, _read(fh, struct.calcsize(fmt)))[0]
    if vtype == 8:
        return _read_str(fh, 64 * 1024)
    if vtype == 9:
        elem, count = struct.unpack("<IQ", _read(fh, 12))
        if elem in _SCALARS:
            fh.seek(struct.calcsize(_SCALARS[elem]) * count, 1)
        else:
            for _ in range(count):
                _read_value(fh, elem)
        return f"<array:{count}>"
    raise ValueError(f"metadata value type {vtype}")


def read_layout(path: Path) -> TensorLayout:
    """Read GGUF metadata and the tensor directory, and compute where the tensor data must end."""
    size = path.stat().st_size
    with path.open("rb") as fh:
        if _read(fh, 4) != GGUF_MAGIC:
            raise ValueError("not a GGUF file")
        version, tensor_count, kv_count = struct.unpack("<IQQ", _read(fh, 20))
        layout = TensorLayout(version, tensor_count, {}, set(), 0, 0, size)
        if version not in (2, 3):
            return layout
        if kv_count > 1_000_000 or tensor_count > 1_000_000:
            layout.header_error = "The header declares an impossible number of entries."
            return layout
        try:
            for _ in range(kv_count):
                key = _read_str(fh, 64 * 1024) or ""
                (vtype,) = struct.unpack("<I", _read(fh, 4))
                layout.keys.add(key)
                layout.meta[key] = _read_value(fh, vtype)
            alignment = layout.meta.get("general.alignment", 32)
            if not isinstance(alignment, int) or alignment <= 0:
                alignment = 32
            end = 0
            for _ in range(tensor_count):
                _read_str(fh, 64 * 1024)
                (dims,) = struct.unpack("<I", _read(fh, 4))
                if not 0 < dims <= 4:
                    layout.header_error = "A tensor entry has an invalid shape."
                    return layout
                shape = struct.unpack(f"<{dims}Q", _read(fh, 8 * dims))
                ttype, offset = struct.unpack("<IQ", _read(fh, 12))
                elements = 1
                for n in shape:
                    elements *= n
                if ttype in REMOVED_TYPES:
                    layout.removed_types.add(REMOVED_TYPES[ttype])
                    continue
                if ttype not in GGML_TYPES:
                    layout.unknown_types.add(ttype)
                    continue
                name, block, block_bytes = GGML_TYPES[ttype]
                nbytes = (elements // block) * block_bytes
                layout.type_bytes[name] = layout.type_bytes.get(name, 0) + nbytes
                end = max(end, offset + nbytes)
            layout.data_start = ((fh.tell() + alignment - 1) // alignment) * alignment
            layout.expected_end = layout.data_start + end
        except (EOFError, struct.error):
            layout.header_error = "The file ends inside its header."
        except ValueError as exc:
            layout.header_error = f"The header has an unreadable entry ({exc})."
        return layout


def _gb(n: float) -> str:
    return f"{n / GIB:.2f} GB" if n >= GIB else f"{n / 1024**2:.1f} MB"


def _engine_info(hw: HardwareProfile) -> dict[str, Any]:
    binary = hw.llama_server_path
    info: dict[str, Any] = {"installed": bool(binary), "path": binary, "version": None, "backend": None}
    if binary:
        try:
            from vulcaris.hardware import engine_receipt
            receipt = json.loads(engine_receipt(Path(binary).parent).read_text(encoding="utf-8"))
            if isinstance(receipt, dict):
                info["version"] = receipt.get("version")
                info["backend"] = receipt.get("backend")
        except (OSError, ValueError):
            pass
    return info


def split_parts(path: Path) -> tuple[int, int, list[Path]] | None:
    """Return (index, count, all part paths) for a llama.cpp split file name, else None."""
    match = _SPLIT_NAME.match(path.name)
    if not match:
        return None
    count = int(match["count"])
    parts = [path.with_name(f"{match['prefix']}-{i:05d}-of-{count:05d}.gguf") for i in range(1, count + 1)]
    return int(match["index"]), count, parts


def find_projectors(model_path: Path) -> list[Path]:
    """List mmproj/CLIP projector files beside a model, best name match first."""
    found: list[Path] = []
    for candidate in sorted(model_path.parent.glob("*.gguf")):
        if candidate == model_path:
            continue
        if "mmproj" in candidate.name.lower():
            found.append(candidate)
            continue
        try:
            if inspect_gguf(candidate).is_vision_projector:
                found.append(candidate)
        except (OSError, ValueError):
            continue
    stem_tokens = set(re.split(r"[-_. ]+", model_path.stem.lower()))
    return sorted(found, key=lambda p: -len(stem_tokens & set(re.split(r"[-_. ]+", p.stem.lower()))))


def _projector_dim(path: Path) -> int | None:
    try:
        meta = read_layout(path).meta
    except (OSError, ValueError):
        return None
    for key, value in meta.items():
        if key.startswith("clip.") and key.endswith("projection_dim") and isinstance(value, int):
            return value
    return None


def _dominant_type(type_bytes: dict[str, int]) -> str | None:
    weights = {k: v for k, v in type_bytes.items() if k not in ("F32", "I32", "I64")}
    return max(weights, key=weights.get) if weights else None


def check_gguf(
    path: str | Path,
    hw: HardwareProfile,
    mmproj_path: str | Path | None = None,
    runtime_profile: str | None = None,
    context_length: int | None = None,
) -> dict[str, Any]:
    """Run every pre-launch check on a GGUF and return a report the UI and CLI can show."""
    from vulcaris.planner import plan_automatic  # local import avoids a cycle

    fp = Path(path).expanduser()
    checks: list[Check] = []
    report: dict[str, Any] = {
        "path": str(fp), "filename": fp.name, "model": None, "plan": None, "projector": None,
        "projector_candidates": [], "split_parts": [], "engine": _engine_info(hw), "checks": checks,
    }

    def finish() -> dict[str, Any]:
        fails = [c for c in checks if c.status == "fail"]
        file_fails = [c for c in fails if c.id != "engine"]
        report["checks"] = [asdict(c) for c in checks]
        report["file_ok"] = not file_fails
        report["can_launch"] = not fails
        report["status"] = "fail" if fails else ("warn" if any(c.status == "warn" for c in checks) else "pass")
        first = fails[0] if fails else None
        report["summary"] = (
            f"{first.title}. {first.next_step or ''}".strip() if first
            else "Ready to run on this PC." if report["status"] == "pass"
            else "Ready to run. Review the warnings below."
        )
        return report

    # 1. The file itself.
    if not fp.exists():
        checks.append(Check("file", "fail", "File not found", f"Nothing exists at {fp}.",
                            "Check the path, or choose the file again.", {"kind": "pick_file"}))
        return finish()
    if fp.is_dir():
        checks.append(Check("file", "fail", "That is a folder, not a model file",
                            f"{fp} is a folder.", "Choose the .gguf file inside it.", {"kind": "pick_file"}))
        return finish()
    lowered = fp.name.lower()
    if lowered.endswith((".part", ".crdownload", ".download", ".tmp")):
        checks.append(Check("file", "fail", "This download hasn't finished",
                            f"{fp.name} is a partial download file.",
                            "Let the download finish, then open the finished .gguf file.", {"kind": "pick_file"}))
        return finish()
    if lowered.endswith((".safetensors", ".bin", ".pt", ".pth", ".onnx")):
        checks.append(Check("file", "fail", "This isn't a GGUF model",
                            f"{fp.suffix} weights need converting before llama.cpp can run them.",
                            "Download the GGUF version of this model. Most Hugging Face models list one, "
                            "often in a repository whose name ends in -GGUF.", {"kind": "pick_file"}))
        return finish()
    try:
        layout = read_layout(fp)
    except PermissionError:
        checks.append(Check("file", "fail", "Vulcaris can't read this file",
                            "Your system denied read access.",
                            "Move the file to a folder you own, or close any app that has it locked.",
                            {"kind": "pick_file"}))
        return finish()
    except (OSError, EOFError, struct.error, ValueError) as exc:
        checks.append(Check("file", "fail", "This isn't a valid GGUF file",
                            f"The file doesn't start with a GGUF header ({exc}).",
                            "Download the model again, and make sure you pick the .gguf file.", {"kind": "pick_file"}))
        return finish()

    if layout.version == 1:
        checks.append(Check("format", "fail", "This GGUF uses the retired version 1 format",
                            "llama.cpp dropped GGUF v1 support in 2023.",
                            "Download a current copy of the model, or reconvert it with llama.cpp's convert script.",
                            {"kind": "pick_file"}))
        return finish()
    if layout.version not in (2, 3):
        checks.append(Check("format", "fail", f"Unknown GGUF version {layout.version}",
                            "This file is newer or older than the bundled engine understands.",
                            "Update the engine, or download the model again.", {"kind": "setup_engine"}))
        return finish()
    if layout.header_error:
        checks.append(Check("integrity", "fail", "The file is damaged or incomplete", layout.header_error,
                            "Download the model again. If it came from a browser, check the download finished.",
                            {"kind": "pick_file"}))
        return finish()

    meta = layout.meta
    arch = str(meta.get("general.architecture") or "")
    split_no = meta.get("split.no")
    split_count = meta.get("split.count")
    named_split = split_parts(fp)

    # 2. Split files: llama.cpp opens the first part and finds the rest itself.
    parts: list[Path] = [fp]
    if isinstance(split_count, int) and split_count > 1:
        index = (split_no if isinstance(split_no, int) else 0) + 1
        sibling = named_split[2] if named_split else []
        if index != 1:
            first = sibling[0] if sibling else None
            checks.append(Check(
                "split", "fail", f"This is part {index} of {split_count}, not the first part",
                "Split models load from part 1, which holds the model settings.",
                f"Open {first.name} instead." if first else "Open the file whose name ends in -00001-of-…gguf.",
                {"kind": "open_path", "path": str(first)} if first and first.is_file() else {"kind": "pick_file"},
            ))
            return finish()
        if not sibling:
            checks.append(Check("split", "fail", "The other parts of this split model can't be located",
                                f"The file says it is 1 of {split_count} parts, but its name doesn't follow the "
                                "-00001-of-0000N.gguf pattern llama.cpp uses to find them.",
                                "Restore the original file names, or download the parts again."))
            return finish()
        missing = [p.name for p in sibling if not p.is_file()]
        if missing:
            checks.append(Check("split", "fail", f"{len(missing)} of {split_count} parts are missing",
                                "Missing: " + ", ".join(missing) + ".",
                                "Download the missing parts into the same folder as part 1."))
            report["split_parts"] = [str(p) for p in sibling]
            return finish()
        parts = sibling
        report["split_parts"] = [str(p) for p in sibling]
        checks.append(Check("split", "pass", f"All {split_count} parts are present",
                            "Vulcaris will load them together from part 1."))

    # 3. Integrity: every part must contain all of its declared tensor data.
    for part in parts:
        part_layout = layout if part == fp else read_layout(part)
        if part_layout.header_error or part_layout.file_size < part_layout.expected_end:
            have, need = part_layout.file_size, part_layout.expected_end
            detail = part_layout.header_error or (
                f"{part.name} is {_gb(have)}, but its header says the weights need {_gb(need)}."
            )
            checks.append(Check("integrity", "fail", "The download is incomplete", detail,
                                "Download the file again. Resuming in your browser or download manager is fine.",
                                {"kind": "pick_file"}))
            return finish()
    checks.append(Check("integrity", "pass", "File is complete",
                        "Every tensor the header declares is present on disk."))

    # 4. What kind of model this is.
    if arch == "clip" or any(k.startswith("clip.") for k in layout.keys):
        checks.append(Check("architecture", "fail", "This is a vision projector, not a model",
                            "mmproj files add image support to a language model but can't run alone.",
                            "Open the language model .gguf instead. Vulcaris attaches this projector "
                            "automatically when it sits in the same folder.", {"kind": "pick_file"}))
        return finish()
    if not arch:
        checks.append(Check("architecture", "fail", "The file doesn't name its model architecture",
                            "general.architecture is missing, so no engine can know how to run it.",
                            "Download the model again from its original publisher.", {"kind": "pick_file"}))
        return finish()
    if arch in EMBEDDING_ARCHITECTURES or (meta.get(f"{arch}.pooling_type") not in (None, 0)
                                           and arch not in KNOWN_ARCHITECTURES):
        checks.append(Check("architecture", "fail", "This is an embedding model, not a chat model",
                            f"{arch} models turn text into vectors for search. They can't hold a conversation.",
                            "Open a chat or instruct model instead.", {"kind": "pick_file"}))
        return finish()
    if arch in NON_TEXT_ARCHITECTURES:
        checks.append(Check("architecture", "fail", "This model doesn't generate text",
                            f"{arch} is an audio component, not a language model.",
                            "Open a chat or instruct model instead.", {"kind": "pick_file"}))
        return finish()

    try:
        info = inspect_gguf(fp)
    except (OSError, ValueError) as exc:
        checks.append(Check("integrity", "fail", "The header couldn't be read", str(exc),
                            "Download the model again.", {"kind": "pick_file"}))
        return finish()

    engine_label = f"llama.cpp {report['engine']['version']}" if report["engine"]["version"] else "the bundled engine"
    if arch in KNOWN_ARCHITECTURES:
        checks.append(Check("architecture", "pass", f"Architecture supported ({arch})",
                            f"{engine_label[0].upper()}{engine_label[1:]} runs {arch} models."))
    else:
        checks.append(Check("architecture", "warn", f"Architecture not verified ({arch})",
                            f"{arch} isn't on Vulcaris's list for {engine_label}. It may still load.",
                            "Try launching. If the engine rejects it, Vulcaris will say so. Updating the engine "
                            "adds newer architectures.", {"kind": "setup_engine"}))

    # 5. Tensor formats and quantization.
    if layout.removed_types or meta.get("general.file_type") in REMOVED_FILE_TYPES:
        names = ", ".join(sorted(layout.removed_types)) or "Q4_0_4_4"
        checks.append(Check("quantization", "fail", f"Uses a retired format ({names})",
                            "llama.cpp no longer loads these pre-repacked ARM formats. It now repacks plain "
                            "Q4_0 automatically at load time.",
                            "Download the Q4_0 or Q4_K_M version of this model instead.", {"kind": "pick_file"}))
        return finish()
    if layout.unknown_types:
        ids = ", ".join(str(t) for t in sorted(layout.unknown_types))
        # Newer engines add formats first. Let the engine decide instead of blocking the file.
        checks.append(Check("quantization", "warn", "Uses a tensor format Vulcaris doesn't know yet",
                            f"Tensor type id {ids} is newer than Vulcaris's list. Memory estimates leave those "
                            f"tensors out, so the model may need more memory than shown. It may still load.",
                            "Try launching. If the engine rejects it, Vulcaris will say so. Updating Vulcaris "
                            "or the engine adds newer formats.", {"kind": "setup_engine"}))
    quant = info.quantization if info.quantization != "GGUF" else (_dominant_type(layout.type_bytes) or "GGUF")
    info = replace(info, quantization=quant)
    if quant.startswith(_LOW_PRECISION):
        checks.append(Check("quantization", "warn", f"Very low precision ({quant})",
                            "Answers from 1- and 2-bit files are noticeably worse than Q4 and above.",
                            "If memory allows, Q4_K_M is the usual balance of size and quality."))
    elif quant == "F32":
        checks.append(Check("quantization", "warn", "Unquantized F32 weights",
                            "F32 is twice the size of F16 and much slower than a quantized file.",
                            "A Q4_K_M or Q8_0 version of the same model runs faster in far less memory."))
    else:
        checks.append(Check("quantization", "pass", f"Quantization {quant}", "A format the engine runs natively."))

    # 6. Tokenizer and chat template.
    if "tokenizer.ggml.model" not in layout.keys:
        checks.append(Check("tokenizer", "fail", "The tokenizer is missing",
                            "This GGUF was exported without its vocabulary, so the engine can't read or write text.",
                            "Download a complete GGUF of the model from its publisher.", {"kind": "pick_file"}))
        return finish()
    if "tokenizer.chat_template" not in layout.keys:
        checks.append(Check("tokenizer", "warn", "No chat template",
                            "This looks like a base model, or the template was left out. Replies may ramble or "
                            "continue your text instead of answering.",
                            "For chat, use the Instruct or Chat version of this model."))
    else:
        checks.append(Check("tokenizer", "pass", "Tokenizer and chat template included",
                            "The model knows how to format a conversation."))

    # 7. Companion files: vision projector.
    total_bytes = sum(p.stat().st_size for p in parts)
    info = replace(info, size_gb=round(total_bytes / GIB, 2))
    projector: Path | None = None
    wants_vision = arch in VISION_ARCHITECTURES or bool(_VISION_NAME_HINT.search(fp.stem))
    candidates = find_projectors(fp) if (wants_vision or mmproj_path) else []
    report["projector_candidates"] = [str(c) for c in candidates]
    chosen = Path(mmproj_path).expanduser() if mmproj_path else (candidates[0] if candidates else None)
    if chosen is not None:
        dim = _projector_dim(chosen) if chosen.is_file() else None
        if not chosen.is_file():
            checks.append(Check("projector", "warn", "Vision projector not found",
                                f"{chosen} doesn't exist.", "Choose the projector again, or continue with text only."))
        elif dim is not None and info.embedding_length and dim != info.embedding_length:
            checks.append(Check("projector", "warn", f"{chosen.name} doesn't match this model",
                                f"The projector outputs {dim}-wide embeddings, but the model expects "
                                f"{info.embedding_length}. Image input would fail.",
                                "Download the mmproj file published with this exact model. Text chat still works."))
        else:
            projector = chosen
            checks.append(Check("projector", "pass", f"Vision projector: {chosen.name}",
                                "Image input is enabled for this model."))
    elif wants_vision:
        checks.append(Check("projector", "warn", "No vision projector found",
                            "This model can read images only with its mmproj file. Text chat works without it.",
                            "Download the model's mmproj-*.gguf into the same folder to turn on images."))
    report["projector"] = str(projector) if projector else None

    # 8. Memory fit on this PC.
    spec: ModelSpec = model_from_gguf(info)
    if projector:
        spec = replace(spec, mmproj_size_gb=projector.stat().st_size / GIB, local_mmproj_path=str(projector),
                       capabilities=tuple(dict.fromkeys((*spec.capabilities, "vision"))))
    plan = plan_automatic(spec, hw, context_limit=context_length, runtime_profile=runtime_profile)
    report["plan"] = plan.to_dict()
    report["model"] = {
        **spec.to_dict(), "architecture": arch, "embedding_length": info.embedding_length,
        "expert_count": info.expert_count, "parts": len(parts),
    }
    need = plan.total_required_gb
    if plan.tier_mode == "insufficient":
        checks.append(Check("memory", "fail", "Not enough memory on this PC",
                            f"This model needs about {need:.1f} GB. This PC has {hw.gpu_vram_gb:.1f} GB of GPU memory, "
                            f"{hw.ram_available_gb:.1f} GB of free RAM, and {hw.disk_free_gb:.0f} GB of free disk.",
                            "Choose a smaller quantization (Q4_K_M or Q3_K_M) or a model with fewer parameters.",
                            {"kind": "choose_model"}))
    elif plan.tier_mode == "tiered_gpu_ram_ssd":
        checks.append(Check("memory", "warn", "Runs, but partly from disk",
                            f"About {plan.ssd_mmap_gb:.1f} GB of the {need:.1f} GB model will stream from your SSD, "
                            "so replies will be slow.",
                            "A smaller quantization would fit in memory and run much faster."))
    elif plan.tier_mode == "cpu_ram":
        checks.append(Check("memory", "pass", "Fits in system RAM",
                            f"Runs on the CPU using about {need:.1f} GB of RAM. Expect slower replies than on a GPU."))
    else:
        checks.append(Check("memory", "pass", plan.fit_label,
                            f"Uses about {plan.vram_allocated_gb:.1f} GB of GPU memory and "
                            f"{plan.ram_allocated_gb:.1f} GB of RAM with a {plan.recommended_context:,}-token context."))
    if plan.tier_mode != "insufficient" and plan.recommended_context < 4096:
        checks.append(Check("context", "warn", f"Short context ({plan.recommended_context:,} tokens)",
                            "Memory limits how much text fits in one conversation.",
                            "Free up memory or choose a smaller quantization for longer chats and documents."))

    # 9. Engine.
    if not report["engine"]["installed"]:
        checks.append(Check("engine", "fail", "The local engine isn't installed",
                            "The file looks good, but Vulcaris needs its llama.cpp engine to run any model.",
                            "Set up the local engine. It downloads once and then works offline.",
                            {"kind": "setup_engine"}))
    return finish()


def spec_for_file(path: str | Path, mmproj_path: str | Path | None = None, source: str = "imported") -> ModelSpec:
    """Build a launchable ModelSpec for a GGUF on disk, counting every split part and its projector."""
    fp = Path(path).expanduser()
    info = inspect_gguf(fp)
    named = split_parts(fp)
    if named and named[0] == 1 and all(p.is_file() for p in named[2]):
        info = replace(info, size_gb=round(sum(p.stat().st_size for p in named[2]) / GIB, 2))
    spec = replace(model_from_gguf(info), source=source, id=f"local:{fp}" if source == "imported" else f"local:{fp.name}")
    projector = Path(mmproj_path).expanduser() if mmproj_path else None
    if projector and projector.is_file():
        spec = replace(
            spec, local_mmproj_path=str(projector), mmproj_size_gb=projector.stat().st_size / GIB,
            capabilities=tuple(dict.fromkeys((*spec.capabilities, "vision"))),
        )
    return spec


# llama-server log lines that identify why a launch failed, mapped to a plain reason and next step.
_ENGINE_FAILURES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"unknown model architecture: '([^']+)'", re.I),
     "The engine doesn't support the {0} architecture",
     "Update the engine with Repair engine, or choose a model with a supported architecture."),
    (re.compile(r"unknown pre-tokenizer type: '([^']+)'", re.I),
     "The engine doesn't know this model's tokenizer ({0})",
     "Update the engine with Repair engine. Newer models often need a newer engine."),
    (re.compile(r"(?:invalid|unknown) (?:ggml )?type (\d+)|tensor .* has invalid ggml type (\d+)", re.I),
     "The model uses a tensor format the engine can't load (type {0})",
     "Download a Q4_K_M or Q8_0 version of the model, or update the engine."),
    (re.compile(r"data is not within the file bounds|file is truncated|unexpected end of file", re.I),
     "The model file is incomplete",
     "Download the model again."),
    (re.compile(r"(?:clip|mmproj|mtmd).*(?:mismatch|failed|error)", re.I),
     "The vision projector couldn't be loaded with this model",
     "Remove the projector to use text only, or download the mmproj file published with this model."),
    (re.compile(r"failed to open .*gguf|No such file or directory", re.I),
     "The engine couldn't open the model file",
     "Check that the file is still in place and not on a disconnected drive."),
)


def explain_engine_failure(logs: list[str]) -> str | None:
    """Turn llama-server startup logs into a specific reason and next step, when one is recognizable."""
    text = "\n".join(logs[-120:])
    for pattern, reason, next_step in _ENGINE_FAILURES:
        match = pattern.search(text)
        if match:
            value = next((g for g in match.groups() if g), "") if match.groups() else ""
            return f"{reason.format(value)}. Next step: {next_step}"
    return None


def describe_failure(report: dict[str, Any]) -> str:
    """One-line reason plus next step for the first failing check."""
    for check in report["checks"]:
        if check["status"] == "fail":
            step = f" Next step: {check['next_step']}" if check.get("next_step") else ""
            return f"{check['title']}. {check['detail']}{step}"
    return report.get("summary") or "This model can't run."
