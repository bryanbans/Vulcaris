"""Local storage and chat history. Profiles from before the rename (~/.benchlm) are reused in place."""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from vulcaris.runtime_profiles import DEFAULT_RUNTIME_PROFILE, RUNTIME_PROFILES

REASONING_CHOICES = ("default", "off", "1024", "4096", "16384")
SPECULATIVE_CHOICES = ("off", "repeat")


@dataclass
class BenchConfig:
    models_dir: str
    default_model: str = "qwen2.5-coder-7b"
    default_context: int = 8192
    kv_quant: str = "f16"  # "f16", "q8_0", "q4_0"
    port: int = 4141
    api_key: str = ""
    setup_complete: bool = False
    workspace_mode: str = "basic"
    airlock_locked: bool = False
    runtime_profile: str = DEFAULT_RUNTIME_PROFILE
    # Time Vulcaris placement against llama.cpp fit on first launch and keep the faster.
    placement_check: bool = True
    # "auto" adds a second engine slot only when it fits without reducing the model's plan.
    parallel_requests: str = "auto"
    # "default" leaves reasoning to the model, unrestricted. "off" or a token budget can change answers.
    reasoning: str = "default"
    # "repeat" drafts tokens from text already in the conversation (no extra model). Off by default.
    speculative: str = "off"
    # GGUF files opened from disk: [{"path": str, "mmproj_path": str | None}]
    imported_models: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def vulcaris_home() -> Path:
    env = os.environ.get("VULCARIS_HOME") or os.environ.get("BENCHLM_HOME")
    if env:
        base = Path(env).expanduser()
    else:
        base = Path.home() / ".vulcaris"
        legacy = Path.home() / ".benchlm"
        # Reuse an existing profile in place, including its absolute model and
        # engine paths. Previous installed versions continue to see the same data.
        if not base.exists() and legacy.is_dir():
            base = legacy
    base.mkdir(parents=True, exist_ok=True)
    return base


def default_models_dir() -> Path:
    d = vulcaris_home() / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def bin_dir() -> Path:
    d = vulcaris_home() / "bin"
    d.mkdir(parents=True, exist_ok=True)
    return d


def chats_dir() -> Path:
    d = vulcaris_home() / "chats"
    d.mkdir(parents=True, exist_ok=True)
    return d


def profiles_dir() -> Path:
    d = vulcaris_home() / "profiles"
    d.mkdir(parents=True, exist_ok=True)
    return d


def evals_dir() -> Path:
    d = vulcaris_home() / "evals"
    d.mkdir(parents=True, exist_ok=True)
    return d


def spaces_dir() -> Path:
    d = vulcaris_home() / "spaces"
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path() -> Path:
    return vulcaris_home() / "config.json"


def load_config() -> BenchConfig:
    cfg_file = config_path()
    default_cfg = BenchConfig(models_dir=str(default_models_dir()))
    if not cfg_file.exists():
        return default_cfg
    try:
        raw = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
        profile = str(raw.get("runtime_profile", DEFAULT_RUNTIME_PROFILE))
        return BenchConfig(
            runtime_profile=profile if profile in RUNTIME_PROFILES else DEFAULT_RUNTIME_PROFILE,
            workspace_mode="advanced" if raw.get("workspace_mode") == "advanced" else "basic",
            setup_complete=raw.get("setup_complete") is True,
            models_dir=str(raw.get("models_dir") or default_cfg.models_dir),
            default_model=str(raw.get("default_model") or default_cfg.default_model),
            default_context=int(raw.get("default_context") or default_cfg.default_context),
            kv_quant=str(raw.get("kv_quant") or default_cfg.kv_quant),
            port=int(raw.get("port") or default_cfg.port),
            api_key=str(raw.get("api_key") or ""),
            airlock_locked=raw.get("airlock_locked") is True,
            placement_check=raw.get("placement_check") is not False,
            parallel_requests=str(raw.get("parallel_requests", "auto"))
            if str(raw.get("parallel_requests", "auto")) in ("auto", "1", "2", "4") else "auto",
            reasoning=str(raw.get("reasoning", "default"))
            if str(raw.get("reasoning", "default")) in REASONING_CHOICES else "default",
            speculative=str(raw.get("speculative", "off"))
            if str(raw.get("speculative", "off")) in SPECULATIVE_CHOICES else "off",
            imported_models=_clean_imports(raw.get("imported_models")),
        )
    except (OSError, ValueError, TypeError):
        return default_cfg


def _clean_imports(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    cleaned: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, dict) and isinstance(item.get("path"), str) and item["path"]:
            mmproj = item.get("mmproj_path")
            cleaned.append({"path": item["path"], "mmproj_path": mmproj if isinstance(mmproj, str) and mmproj else None})
    return cleaned


def save_config(cfg: BenchConfig) -> Path:
    cfg_file = config_path()
    # Stage in the same directory so a failed write never truncates the live config.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=cfg_file.parent,
                                         prefix=".config-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(cfg.to_dict(), stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, cfg_file)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return cfg_file


def _safe_chat_id(chat_id: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_-]", "", chat_id)
    if not clean:
        raise ValueError("Invalid chat id")
    return clean[:64]


def list_chats(base_dir: Path | None = None) -> list[dict[str, Any]]:
    root = base_dir or chats_dir()
    root.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for fp in sorted(root.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            items.append(
                {
                    "id": data.get("id", fp.stem),
                    "title": data.get("title", "Untitled chat"),
                    "model_id": data.get("model_id", ""),
                    "space_id": data.get("space_id", ""),
                    "updated_at": data.get("updated_at", fp.stat().st_mtime),
                    "message_count": len(data.get("messages", [])),
                }
            )
        except (OSError, ValueError):
            continue
    return items


def load_chat(chat_id: str, base_dir: Path | None = None) -> dict[str, Any] | None:
    root = base_dir or chats_dir()
    fp = root / f"{_safe_chat_id(chat_id)}.json"
    if not fp.is_file():
        return None
    try:
        return json.loads(fp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save_chat(
    chat_id: str,
    messages: list[dict[str, Any]],
    model_id: str = "",
    title: str | None = None,
    space_id: str = "",
    base_dir: Path | None = None,
) -> dict[str, Any]:
    root = base_dir or chats_dir()
    root.mkdir(parents=True, exist_ok=True)
    cid = _safe_chat_id(chat_id)
    derived_title = title
    if not derived_title:
        for m in messages:
            if m.get("role") == "user":
                c = m.get("content", "")
                if isinstance(c, str) and c.strip():
                    derived_title = c.strip()[:48]
                    break
                if isinstance(c, list):
                    for part in c:
                        if isinstance(part, dict) and part.get("type") == "text" and part.get("text"):
                            derived_title = str(part["text"]).strip()[:48]
                            break
                    if derived_title:
                        break
    payload = {
        "id": cid,
        "title": derived_title or "New chat",
        "model_id": model_id,
        "space_id": space_id or "",
        "updated_at": round(time.time(), 2),
        "messages": messages,
    }
    (root / f"{cid}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def delete_chat(chat_id: str, base_dir: Path | None = None) -> bool:
    root = base_dir or chats_dir()
    fp = root / f"{_safe_chat_id(chat_id)}.json"
    if fp.is_file():
        fp.unlink()
        return True
    return False
