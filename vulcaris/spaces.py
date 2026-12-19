"""Private Spaces: persistent local document collections, BM25 page-level retrieval, and Working Briefs."""

from __future__ import annotations

import base64
import hashlib
import threading
import json
import math
import re
import shutil
import time
from collections import Counter
from pathlib import Path
from typing import Any
from uuid import uuid4

from vulcaris.documents import MAX_FILE_BYTES, extract_document, page_preview
from vulcaris.redactor import redact_sensitive_text
from vulcaris.storage import spaces_dir

ANSWER_MODES = ("General", "Grounded", "Strict", "Research")
VALID_MODES = {"general", "tutor", "questions", "gaps", "coding", "vision", "concise"}
MAX_SPACE_SOURCES = 48
_SPACE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,64}$")
_TOKEN_RE = re.compile(r"[A-Za-z0-9$%._-]{2,}")

_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "what", "which", "who", "whom", "whose",
    "when", "where", "why", "how", "can", "could", "should", "would", "will",
    "into", "about", "than", "then", "them", "they", "their", "there", "here",
    "your", "you", "our", "out", "all", "any", "each", "more", "most", "other",
    "some", "such", "only", "own", "same", "too", "very", "just", "also", "use",
    "using", "based", "attached", "file", "files", "document", "documents",
}


def _safe_space_id(space_id: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_-]", "", str(space_id or ""))[:64]
    if not _SPACE_ID_RE.fullmatch(clean):
        raise ValueError("Invalid space ID.")
    return clean


def _safe_filename(name: str) -> str:
    clean = str(name or "").strip()
    if not clean or len(clean) > 220 or re.search(r"[\r\n\[\]/\\]", clean):
        raise ValueError("Choose a plain filename without brackets or path slashes.")
    return clean


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


_index_lock = threading.Lock()


def space_exists(space_id, base_dir=None):
    return _safe_space_id(space_id) == space_id and _space_json_path(space_id, base_dir).is_file()


def space_index_path(space_id, base_dir=None):
    return _space_json_path(space_id, base_dir).with_suffix(".bm25")


def _space_json_path(space_id: str, base_dir: Path | None = None) -> Path:
    root = base_dir or spaces_dir()
    return root / f"{_safe_space_id(space_id)}.json"


def _space_blobs_dir(space_id: str, base_dir: Path | None = None) -> Path:
    root = base_dir or spaces_dir()
    return root / f"{_safe_space_id(space_id)}_blobs"


def list_spaces(base_dir: Path | None = None) -> list[dict[str, Any]]:
    root = base_dir or spaces_dir()
    root.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for fp in sorted(root.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            raw = json.loads(fp.read_text(encoding="utf-8"))
            sources = raw.get("sources") or []
            pins = raw.get("pins") or []
            total_pages = sum(len(s.get("pages") or []) for s in sources if s.get("kind") == "document")
            total_tokens = sum(int(s.get("estimated_tokens") or 0) for s in sources)
            items.append(
                {
                    "id": raw.get("id", fp.stem),
                    "name": raw.get("name", "Untitled Space"),
                    "description": raw.get("description", ""),
                    "default_mode": raw.get("default_mode", "general"),
                    "has_assistant": bool(raw.get("assistant_instructions")),
                    "source_count": len(sources),
                    "total_pages": total_pages,
                    "estimated_tokens": total_tokens,
                    "pin_count": len(pins),
                    "updated_at": raw.get("updated_at", fp.stat().st_mtime),
                }
            )
        except (OSError, ValueError, TypeError):
            continue
    return items


def load_space(space_id: str, base_dir: Path | None = None) -> dict[str, Any] | None:
    fp = _space_json_path(space_id, base_dir)
    if not fp.is_file():
        return None
    try:
        return json.loads(fp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def create_or_update_space(
    *,
    name: str,
    description: str = "",
    default_mode: str = "general",
    assistant_instructions: str | None = None,
    space_id: str | None = None,
    base_dir: Path | None = None,
    answer_mode: str | None = None,
    assistant: dict[str, Any] | None = None,
) -> dict[str, Any]:
    clean_name = str(name or "").strip()[:100]
    if not clean_name:
        raise ValueError("Enter a name for this Space.")
    clean_desc = str(description or "").strip()[:400]
    mode = default_mode if default_mode in VALID_MODES else "general"

    now = round(time.time(), 2)
    if space_id:
        sid = _safe_space_id(space_id)
        existing = load_space(sid, base_dir)
    else:
        sid = f"space_{uuid4().hex[:12]}"
        existing = None

    payload = existing or {
        "id": sid,
        "created_at": now,
        "sources": [],
        "pins": [],
    }
    payload["name"] = clean_name
    payload["description"] = clean_desc
    payload["default_mode"] = mode
    if assistant_instructions is not None:
        payload["assistant_instructions"] = assistant_instructions.strip()[:4000]
    if answer_mode is not None:
        if answer_mode not in ANSWER_MODES:
            raise ValueError("Choose how this Space answers.")
        payload["answer_mode"] = answer_mode
    if assistant is not None:
        payload["assistant"] = assistant
    payload["updated_at"] = now
    _atomic_write_json(_space_json_path(sid, base_dir), payload)
    return payload


def delete_space(space_id: str, base_dir: Path | None = None) -> bool:
    sid = _safe_space_id(space_id)
    fp = _space_json_path(sid, base_dir)
    blobs = _space_blobs_dir(sid, base_dir)
    if blobs.is_dir():
        shutil.rmtree(blobs, ignore_errors=True)
    if fp.is_file():
        with _index_lock:
            space_index_path(sid, base_dir).unlink(missing_ok=True)
            fp.unlink()
        return True
    return False


def save_space_connector(space_id: str, endpoint: str, base_dir: Path | None = None) -> dict:
    space = load_space(space_id, base_dir)
    if not space:
        raise ValueError("Space not found.")
    if endpoint:
        space["mcp_endpoint"] = endpoint
    else:
        space.pop("mcp_endpoint", None)
    _atomic_write_json(_space_json_path(space_id, base_dir), space)
    return space


def add_source_to_space(
    space_id: str,
    *,
    name: str,
    raw_bytes: bytes | None = None,
    image_data_url: str | None = None,
    extracted_source: dict[str, Any] | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    sid = _safe_space_id(space_id)
    space = load_space(sid, base_dir)
    if not space:
        raise ValueError("Space not found.")
    fname = _safe_filename(name)
    sources: list[dict[str, Any]] = space.setdefault("sources", [])
    if any(s.get("name", "").lower() == fname.lower() for s in sources):
        raise ValueError(f"'{fname}' is already in this Space. Remove it first or rename the new copy.")
    if len(sources) >= MAX_SPACE_SOURCES:
        raise ValueError(f"A Space can hold up to {MAX_SPACE_SOURCES} files.")

    if image_data_url:
        if len(image_data_url) > MAX_FILE_BYTES * 2:
            raise ValueError("Choose an image smaller than 20 MiB.")
        entry: dict[str, Any] = {
            "name": fname,
            "kind": "image",
            "content": image_data_url,
            "estimated_tokens": 300,
        }
    elif extracted_source is not None:
        entry = {
            "name": fname,
            "kind": "document",
            "pages": list(extracted_source["pages"]),
            "estimated_tokens": int(extracted_source["estimated_tokens"]),
            **{key: extracted_source[key] for key in ("ocr_pages", "scan_notice") if key in extracted_source},
        }
        if raw_bytes and fname.lower().endswith(".pdf"):
            blobs = _space_blobs_dir(sid, base_dir)
            blobs.mkdir(parents=True, exist_ok=True)
            blob_name = f"{uuid4().hex[:12]}.pdf"
            (blobs / blob_name).write_bytes(raw_bytes)
            entry["pdf_blob"] = blob_name
            entry["has_pdf"] = True
    elif raw_bytes is not None:
        extracted = extract_document(fname, raw_bytes)
        entry = {
            "name": fname,
            "kind": "document",
            "pages": extracted["pages"],
            "estimated_tokens": extracted["estimated_tokens"],
        }
        if fname.lower().endswith(".pdf"):
            blobs = _space_blobs_dir(sid, base_dir)
            blobs.mkdir(parents=True, exist_ok=True)
            blob_name = f"{uuid4().hex[:12]}.pdf"
            (blobs / blob_name).write_bytes(raw_bytes)
            entry["pdf_blob"] = blob_name
            entry["has_pdf"] = True
    else:
        raise ValueError("Provide document bytes or an image to add to this Space.")

    entry["space_id"] = sid
    sources.append(entry)
    space["updated_at"] = round(time.time(), 2)
    with _index_lock:
        space_index_path(sid, base_dir).unlink(missing_ok=True)
        _atomic_write_json(_space_json_path(sid, base_dir), space)
    return space


def remove_source_from_space(space_id: str, source_name: str, base_dir: Path | None = None) -> dict[str, Any]:
    sid = _safe_space_id(space_id)
    space = load_space(sid, base_dir)
    if not space:
        raise ValueError("Space not found.")
    kept: list[dict[str, Any]] = []
    blobs = _space_blobs_dir(sid, base_dir)
    for src in space.get("sources", []):
        if src.get("name") == source_name:
            blob_name = src.get("pdf_blob")
            if blob_name and (blobs / blob_name).is_file():
                (blobs / blob_name).unlink(missing_ok=True)
            continue
        kept.append(src)
    space["sources"] = kept
    space["updated_at"] = round(time.time(), 2)
    with _index_lock:
        space_index_path(sid, base_dir).unlink(missing_ok=True)
        _atomic_write_json(_space_json_path(sid, base_dir), space)
    return space


def render_space_pdf_page(space_id: str, source_name: str, page_number: int, base_dir: Path | None = None) -> str:
    sid = _safe_space_id(space_id)
    space = load_space(sid, base_dir)
    if not space:
        raise ValueError("Space not found.")
    hit = next((s for s in space.get("sources", []) if s.get("name") == source_name), None)
    if not hit:
        raise ValueError("Source not found in this Space.")
    blob_name = hit.get("pdf_blob")
    if blob_name:
        pdf_path = _space_blobs_dir(sid, base_dir) / str(blob_name)
        if pdf_path.is_file():
            return page_preview(pdf_path.read_bytes(), page_number)
    if hit.get("pdf"):
        return page_preview(base64.b64decode(hit["pdf"]), page_number)
    raise ValueError("Original PDF preview is unavailable for this source.")


# ---------------------------------------------------------------------------
# Working Brief (Pinned Takeaways, Questions, & Checklists)
# ---------------------------------------------------------------------------

def add_pin_to_space(
    space_id: str,
    *,
    text: str,
    category: str = "Takeaway",
    base_dir: Path | None = None,
) -> dict[str, Any]:
    sid = _safe_space_id(space_id)
    space = load_space(sid, base_dir)
    if not space:
        raise ValueError("Space not found.")
    clean_text = str(text or "").strip()
    if not clean_text or len(clean_text) > 12000:
        raise ValueError("Choose a takeaway or checklist item under 12,000 characters.")
    clean_cat = str(category or "Takeaway").strip()[:48] or "Takeaway"
    pins = space.setdefault("pins", [])
    pin = {
        "id": f"pin_{uuid4().hex[:10]}",
        "text": clean_text,
        "category": clean_cat,
        "checked": False,
        "created_at": round(time.time(), 2),
    }
    pins.append(pin)
    space["updated_at"] = round(time.time(), 2)
    _atomic_write_json(_space_json_path(sid, base_dir), space)
    return space


def update_pin_in_space(
    space_id: str,
    pin_id: str,
    *,
    checked: bool | None = None,
    text: str | None = None,
    category: str | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    sid = _safe_space_id(space_id)
    space = load_space(sid, base_dir)
    if not space:
        raise ValueError("Space not found.")
    found = False
    for pin in space.get("pins", []):
        if pin.get("id") == pin_id:
            if checked is not None:
                pin["checked"] = bool(checked)
            if text is not None and text.strip():
                pin["text"] = text.strip()[:12000]
            if category is not None and category.strip():
                pin["category"] = category.strip()[:48]
            found = True
            break
    if not found:
        raise ValueError("Pinned item not found.")
    space["updated_at"] = round(time.time(), 2)
    _atomic_write_json(_space_json_path(sid, base_dir), space)
    return space


def delete_pin_from_space(space_id: str, pin_id: str, base_dir: Path | None = None) -> dict[str, Any]:
    sid = _safe_space_id(space_id)
    space = load_space(sid, base_dir)
    if not space:
        raise ValueError("Space not found.")
    space["pins"] = [p for p in space.get("pins", []) if p.get("id") != pin_id]
    space["updated_at"] = round(time.time(), 2)
    _atomic_write_json(_space_json_path(sid, base_dir), space)
    return space


def format_space_brief_markdown(
    space: dict[str, Any],
    *,
    redact: bool = False,
    custom_redact_terms: list[str] | None = None,
) -> dict[str, Any]:
    """Build a clean, printable Markdown Working Brief from a Space's pinned items and source index."""
    lines: list[str] = [f"# {space.get('name', 'Working Brief')}"]
    if space.get("description"):
        lines.append(f"_{space['description']}_")
    lines.append("")

    pins = space.get("pins") or []
    if not pins:
        lines.append("No items pinned yet. Click **Pin to Brief** on any answer in Chat to build your checklist or question sheet.")
    else:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for p in pins:
            cat = p.get("category") or "Takeaways & Questions"
            grouped.setdefault(cat, []).append(p)
        for cat, items in grouped.items():
            lines.append(f"## {cat}")
            lines.append("")
            for item in items:
                box = "[x]" if item.get("checked") else "[ ]"
                body = str(item.get("text") or "").strip()
                lines.append(f"- {box} {body}")
            lines.append("")

    sources = space.get("sources") or []
    if sources:
        lines.append("## Reference Files (On This PC)")
        lines.append("")
        for s in sources:
            if s.get("kind") == "document":
                pg_cnt = len(s.get("pages") or [])
                lines.append(f"- {s['name']} ({pg_cnt} {'page' if pg_cnt == 1 else 'pages'})")
            else:
                lines.append(f"- {s['name']} (image)")
        lines.append("")

    raw_md = "\n".join(lines).strip() + "\n"
    if redact:
        scrubbed = redact_sensitive_text(raw_md, custom_terms=custom_redact_terms)
        return {
            "markdown": scrubbed["redacted_text"],
            "redacted": True,
            "redaction_counts": scrubbed["counts"],
            "total_redactions": scrubbed["total_redactions"],
        }
    return {
        "markdown": raw_md,
        "redacted": False,
        "redaction_counts": {},
        "total_redactions": 0,
    }


# ---------------------------------------------------------------------------
# Fast Deterministic BM25 + Phrase Page-Level Local Retrieval
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for m in _TOKEN_RE.finditer(text.lower()):
        tok = m.group(0).strip("._-")
        if len(tok) >= 2 and tok not in _STOPWORDS:
            tokens.append(tok)
    return tokens


def _page_counts(pages, path, sources):
    """Reuse term frequencies only for the identical ordered document set."""
    if path is not None:
        digest = hashlib.sha256(b"vulcaris-bm25-v1")
        for page in pages:
            for value in (page["name"], page["text"]):
                raw = value.encode()
                digest.update(len(raw).to_bytes(8, "big"))
                digest.update(raw)
        key = digest.hexdigest()
        try:
            cached = json.loads(path.read_bytes())
            counts = cached["counts"]
            if (cached["key"] == key and isinstance(counts, list) and len(counts) == len(pages)
                    and all(isinstance(row, dict) and all(type(v) is int and v > 0 for v in row.values())
                            for row in counts)):
                return counts
        except (OSError, ValueError, TypeError, KeyError):
            pass
    counts = [Counter(_tokenize(p["name"] + " " + p["text"])) for p in pages]
    if path is not None:
        try:
            with _index_lock:
                # A concurrent removal must never be undone by a late index writer.
                if path.suffix == ".bm25":
                    current = load_space(path.stem, path.parent)
                    if not current or current.get("sources") != sources:
                        return counts
                _atomic_write_json(path, {"key": key, "counts": counts})
        except (OSError, ValueError):
            pass  # A read-only Space can still answer questions.
    return counts


def retrieve_relevant_pages(
    sources: list[dict[str, Any]],
    query: str,
    *,
    recent_context: str = "",
    token_budget: int = 4800,
    index_path: Path | None = None,
) -> dict[str, Any]:
    """Select exact pages across a document collection to fit within `token_budget` while preserving page numbers."""
    doc_pages: list[dict[str, Any]] = []
    images: list[dict[str, Any]] = []

    for doc_idx, src in enumerate(sources):
        if src.get("kind") == "image":
            images.append({"name": src["name"], "content": src.get("content", "")})
            continue
        for p_idx, text in enumerate(src.get("pages") or []):
            clean = (text or "").strip()
            if not clean:
                continue
            est_tok = max(1, math.ceil(len(clean) / 4) + 12)
            doc_pages.append(
                {
                    "doc_idx": doc_idx,
                    "name": src["name"],
                    "page": p_idx + 1,
                    "text": clean,
                    "tokens": est_tok,
                }
            )

    total_doc_tokens = sum(p["tokens"] for p in doc_pages)
    total_pages = len(doc_pages)

    # Fast path: everything fits comfortably in the model's context window!
    if total_doc_tokens <= token_budget:
        return {
            "retrieved": False,
            "total_pages": total_pages,
            "selected_pages": total_pages,
            "estimated_tokens": total_doc_tokens,
            "pages": [
                {"name": p["name"], "page": p["page"], "text": p["text"]}
                for p in doc_pages
            ],
            "images": images,
        }

    # BM25 + bigram phrase + multi-document coverage selection
    combined_query = f"{query}\n{recent_context[-600:] if recent_context else ''}".strip()
    q_tokens = _tokenize(combined_query)
    q_bigrams = {f"{q_tokens[i]} {q_tokens[i + 1]}" for i in range(len(q_tokens) - 1)}

    if not q_tokens:
        # Overview query with no specific keywords: sample leading pages evenly across documents
        selected: list[dict[str, Any]] = []
        used_tokens = 0
        by_doc: dict[int, list[dict[str, Any]]] = {}
        for p in doc_pages:
            by_doc.setdefault(p["doc_idx"], []).append(p)
        round_idx = 0
        while used_tokens < token_budget:
            added = False
            for d_idx in sorted(by_doc.keys()):
                d_list = by_doc[d_idx]
                if round_idx < len(d_list):
                    cand = d_list[round_idx]
                    if used_tokens + cand["tokens"] <= token_budget or not selected:
                        selected.append(cand)
                        used_tokens += cand["tokens"]
                        added = True
            if not added:
                break
            round_idx += 1
        selected.sort(key=lambda x: (x["doc_idx"], x["page"]))
        return {
            "retrieved": True,
            "total_pages": total_pages,
            "selected_pages": len(selected),
            "estimated_tokens": used_tokens,
            "pages": [{"name": p["name"], "page": p["page"], "text": p["text"]} for p in selected],
            "images": images,
        }

    page_tfs = _page_counts(doc_pages, index_path, sources)
    page_lens = [max(1, sum(tf.values())) for tf in page_tfs]
    df = Counter(term for tf in page_tfs for term in tf)

    avg_dl = sum(page_lens) / max(1, len(page_lens))
    n_docs = len(doc_pages)
    k1 = 1.5
    b = 0.72

    q_counts = Counter(q_tokens)
    scored: list[tuple[float, int]] = []
    for idx, p in enumerate(doc_pages):
        tf = page_tfs[idx]
        dl = page_lens[idx]
        score = 0.0
        for term, q_freq in q_counts.items():
            f = tf.get(term, 0)
            if f == 0:
                continue
            n_q = df.get(term, 0)
            idf = math.log(1.0 + (n_docs - n_q + 0.5) / (n_q + 0.5))
            denom = f + k1 * (1.0 - b + b * (dl / avg_dl))
            score += idf * ((f * (k1 + 1.0)) / denom) * (1.0 + 0.25 * (q_freq - 1))

        low_body = p["text"].lower()
        low_name = p["name"].lower()
        for bg in q_bigrams:
            if bg in low_body:
                score += 2.2
        for term in q_counts:
            if len(term) >= 3 and term in low_name:
                score += 1.4
        # Slight bonus for page 1 executive summaries / headers when tied
        if p["page"] == 1:
            score += 0.25
        scored.append((score, idx))

    scored.sort(key=lambda pair: (-pair[0], pair[1]))

    selected_indices: set[int] = set()
    used_tokens = 0

    # First pass: ensure at least 1 best-matching page per distinct document that has a positive hit
    seen_docs: set[int] = set()
    for sc, idx in scored:
        if sc <= 0:
            break
        cand = doc_pages[idx]
        if cand["doc_idx"] in seen_docs:
            continue
        if used_tokens + cand["tokens"] <= token_budget or not selected_indices:
            selected_indices.add(idx)
            seen_docs.add(cand["doc_idx"])
            used_tokens += cand["tokens"]

    # Second pass: fill remaining budget in pure relevance order
    for _sc, idx in scored:
        if idx in selected_indices:
            continue
        cand = doc_pages[idx]
        if used_tokens + cand["tokens"] <= token_budget:
            selected_indices.add(idx)
            used_tokens += cand["tokens"]

    chosen = [doc_pages[i] for i in selected_indices]
    chosen.sort(key=lambda x: (x["doc_idx"], x["page"]))

    return {
        "retrieved": True,
        "total_pages": total_pages,
        "selected_pages": len(chosen),
        "estimated_tokens": used_tokens,
        "pages": [{"name": p["name"], "page": p["page"], "text": p["text"]} for p in chosen],
        "images": images,
    }
