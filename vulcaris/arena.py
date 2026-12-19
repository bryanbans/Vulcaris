"""Model arena: two installed models answer the same prompt blind and the owner votes.

Votes stay in Vulcaris home. They build a personal leaderboard per kind of prompt, which is a
record of preferences, not a measurement of quality. Answer times are measured on this PC and
kept apart from the votes. Only when the owner turns it on does a clear favourite guide
Automatic model choice, and only for everyday and reasoning prompts, after fit on this PC.
"""

from __future__ import annotations

import datetime as _dt
import json
import math
import threading
from pathlib import Path
from statistics import median
from typing import Any
from uuid import uuid4

from vulcaris.storage import vulcaris_home

MAX_VOTES = 2000
WINNERS = ("a", "b", "tie", "bad")
TASKS = ("everyday", "coding", "reasoning", "documents")
GUIDED_TASKS = ("everyday", "reasoning")
MIN_VOTES = 3
MIN_RATE = 0.6
STARTERS = [
    {"label": "Explain simply", "prompt": "Explain to a ten-year-old why the sky is blue, in under 120 words."},
    {"label": "Polite email", "prompt": "Write a short, polite email declining a meeting next Tuesday and offering two other times."},
    {"label": "Python function", "prompt": "Write a Python function that removes duplicate lines from a text file while keeping their order. Include a short example."},
    {"label": "Trick question", "prompt": "A bat and a ball cost $1.10 together. The bat costs $1.00 more than the ball. How much does the ball cost? Explain briefly."},
    {"label": "Plan a day", "prompt": "Plan a relaxed Saturday in a rainy city for two adults on a small budget. Use a short list."},
]
_lock = threading.Lock()


def _root(base_dir: Path | None = None) -> Path:
    return Path(base_dir) if base_dir else vulcaris_home() / "arena"


def _load(base_dir: Path | None = None) -> dict[str, Any]:
    try:
        data = json.loads((_root(base_dir) / "arena.json").read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("votes"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"votes": [], "guide_automatic": False}


def _save(data: dict[str, Any], base_dir: Path | None = None) -> None:
    root = _root(base_dir)
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / (uuid4().hex + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(root / "arena.json")
    finally:
        tmp.unlink(missing_ok=True)


def _number(value: Any, high: float) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, 3) if math.isfinite(number) and 0 <= number <= high else None


def _answer(raw: Any) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    model = raw.get("model_id")
    if not isinstance(model, str) or not 0 < len(model) <= 600:
        raise ValueError("Each answer needs the model that wrote it.")
    return {"model_id": model, "seconds": _number(raw.get("seconds"), 3600),
            "first_token_seconds": _number(raw.get("first_token_seconds"), 3600),
            "tokens": int(_number(raw.get("tokens"), 1_000_000) or 0) or None}


def record(payload: dict[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    """Save one blind vote. The prompt's kind comes from the same rules Automatic uses."""
    from vulcaris.routing import classify

    winner = payload.get("winner")
    if winner not in WINNERS:
        raise ValueError("Choose answer 1, answer 2, a tie or both bad.")
    a, b = _answer(payload.get("a")), _answer(payload.get("b"))
    if a["model_id"] == b["model_id"]:
        raise ValueError("Compare two different models.")
    prompt = " ".join(str(payload.get("prompt") or "").split())
    if not prompt:
        raise ValueError("Write a prompt first.")
    task = classify({"prompt": prompt})
    vote = {"id": uuid4().hex, "at": _dt.datetime.now().isoformat(timespec="seconds"), "task": task,
            "prompt": prompt[:300], "a": a, "b": b, "winner": winner}
    with _lock:
        data = _load(base_dir)
        data["votes"] = (data["votes"] + [vote])[-MAX_VOTES:]
        _save(data, base_dir)
    return vote


def writing_speed(answer: dict[str, Any]) -> float | None:
    """Tokens per second after the first text, measured. Short answers give no reliable figure."""
    tokens, seconds, first = answer.get("tokens"), answer.get("seconds"), answer.get("first_token_seconds") or 0
    if not tokens or tokens < 20 or not seconds or seconds - first <= 0.05:
        return None
    return tokens / (seconds - first)


def _results(votes: list[dict[str, Any]], task: str | None = None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for vote in votes:
        if task and vote.get("task") != task:
            continue
        sides = {"a": vote["a"], "b": vote["b"]}
        for side, answer in sides.items():
            row = out.setdefault(answer["model_id"], {"model_id": answer["model_id"], "comparisons": 0, "wins": 0,
                                                     "ties": 0, "losses": 0, "both_bad": 0, "_speeds": []})
            row["comparisons"] += 1
            if vote["winner"] == side:
                row["wins"] += 1
            elif vote["winner"] == "tie":
                row["ties"] += 1
            elif vote["winner"] == "bad":
                row["both_bad"] += 1
            else:
                row["losses"] += 1
            speed = writing_speed(answer)
            if speed:
                row["_speeds"].append(speed)
    for row in out.values():
        speeds = row.pop("_speeds")
        row["rate"] = round((row["wins"] + 0.5 * row["ties"]) / row["comparisons"], 3)
        row["tokens_per_second"] = round(median(speeds), 1) if speeds else None
    return out


def board(base_dir: Path | None = None) -> dict[str, Any]:
    data = _load(base_dir)
    votes = data["votes"]

    def ranked(results: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(results.values(), key=lambda r: (-r["rate"], -r["comparisons"], r["model_id"]))

    by_task = {task: ranked(_results(votes, task)) for task in TASKS if any(v["task"] == task for v in votes)}
    favourites = {task: favourite(votes, task) for task in GUIDED_TASKS}
    return {"total": len(votes), "overall": ranked(_results(votes)), "by_task": by_task,
            "guide_automatic": bool(data.get("guide_automatic")),
            "favourites": {k: v for k, v in favourites.items() if v},
            "recent": [dict(v) for v in reversed(votes[-20:])], "starters": STARTERS,
            "min_votes": MIN_VOTES}


def favourite(votes: list[dict[str, Any]], task: str) -> dict[str, Any] | None:
    """The owner's clear favourite for a kind of prompt, or None while the votes are too few or close."""
    rows = sorted(_results(votes, task).values(), key=lambda r: (-r["rate"], -r["comparisons"]))
    rows = [r for r in rows if r["comparisons"] >= MIN_VOTES]
    if not rows or rows[0]["rate"] < MIN_RATE or (len(rows) > 1 and rows[1]["rate"] == rows[0]["rate"]):
        return None
    return rows[0]


def preferences(base_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """Favourites that may guide Automatic, only when the owner has turned that on."""
    data = _load(base_dir)
    if not data.get("guide_automatic"):
        return {}
    found = {task: favourite(data["votes"], task) for task in GUIDED_TASKS}
    return {task: row for task, row in found.items() if row}


def set_guide(value: Any, base_dir: Path | None = None) -> bool:
    with _lock:
        data = _load(base_dir)
        data["guide_automatic"] = bool(value)
        _save(data, base_dir)
    return data["guide_automatic"]


def delete_vote(vote_id: Any, base_dir: Path | None = None) -> bool:
    with _lock:
        data = _load(base_dir)
        kept = [v for v in data["votes"] if v.get("id") != vote_id]
        if len(kept) == len(data["votes"]):
            return False
        data["votes"] = kept
        _save(data, base_dir)
    return True


def clear(base_dir: Path | None = None) -> None:
    with _lock:
        data = _load(base_dir)
        data["votes"] = []
        data["guide_automatic"] = False
        _save(data, base_dir)
