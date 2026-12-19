"""Long-context validation runner for Windows x64 CUDA.

The suite in :mod:`vulcaris.long_context_data` is deterministic and synthetic. This module
launches Vulcaris's real engine path, runs every case at every requested configuration,
records actual token counts and timings, classifies capacity limits separately from
incorrect answers, and writes a sanitized, versioned JSON report.

The runner is a study tool, not a product runtime. It does not modify personal data and
uses the process that launched it. Reports never include full model paths or full model
responses unless ``include_responses=True`` is passed explicitly.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import statistics
import sys
import threading
import time
import urllib.request
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Iterable

from vulcaris import __version__
from vulcaris.engine import BenchEngine
from vulcaris.hardware import _detect_ram_gb, detect_hardware, sample_nvidia_vram_gib
from vulcaris.hardware_bench import _sha256
from vulcaris.models import get_model
from vulcaris.screening import runtime_digest
from vulcaris.long_context_data import (
    SCHEMA as FIXTURE_SCHEMA,
    SYSTEM_PROMPT,
    Case,
    DEFAULT_CASES,
    all_cases,
    build_corpus,
    cases_for_pack,
    reorder_for_position,
    validate_fixtures,
)
from vulcaris.planner import plan_execution
from vulcaris.storage import load_config

SCHEMA = "vulcaris-long-context-v3"
CANCELLATION_SCHEMA = "vulcaris-long-cancellation-v2"



@dataclass(frozen=True)
class StudyConfig:
    id: str
    context_length: int
    reserve_gb: float = 0.0
    kv_quant: str = "q8_0"
    gpu_layers_override: int | None = None
    threads: int | None = None
    placement: str = "plan"
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_CONFIGS: dict[str, StudyConfig] = {
    "max-f16": StudyConfig("max-f16", 32768, kv_quant="f16"),
    "short-f16": StudyConfig("short-f16", 8192, kv_quant="f16"),
    "fit13-f16": StudyConfig("fit13-f16", 13312, kv_quant="f16"),
    "long-f16": StudyConfig("long-f16", 16384, kv_quant="f16"),
    "full-2k-q8": StudyConfig("full-2k-q8", 2048, 0.0, "q8_0", description="Full GPU, 2K, Q8 KV"),
    "full-4k-q8": StudyConfig("full-4k-q8", 4096, 0.0, "q8_0", description="Full GPU, 4K, Q8 KV"),
    "full-8k-q8": StudyConfig("full-8k-q8", 8192, 0.0, "q8_0", description="Full GPU, 8K, Q8 KV"),
    "full-16k-q4": StudyConfig("full-16k-q4", 16384, 0.0, "q4_0", description="Full GPU, 16K, Q4 KV"),
    "full-32k-q4": StudyConfig("full-32k-q4", 32768, 0.0, "q4_0", description="Full GPU, 32K, Q4 KV"),
    "hybrid-16k-q8": StudyConfig("hybrid-16k-q8", 16384, 8.5, "q8_0", description="Hybrid, 16K, Q8 KV"),
    "hybrid-32k-q8": StudyConfig("hybrid-32k-q8", 32768, 8.5, "q8_0", description="Hybrid, 32K, Q8 KV"),
    "full-8k": StudyConfig("full-8k", 8192, 0.0, "q8_0", description="Full GPU, 8K, Q8 KV (alias)"),
    "hybrid-16k": StudyConfig("hybrid-16k", 16384, 8.5, "q8_0", description="Hybrid, 16K, Q8 KV (alias)"),
    "full-16k": StudyConfig("full-16k", 16384, 0.0, "q8_0", description="Full GPU, 16K, Q8 KV (alias)"),
    "full-32k": StudyConfig("full-32k", 32768, 0.0, "q8_0", description="Full GPU, 32K, Q8 KV (alias)"),
    "hybrid-32k": StudyConfig("hybrid-32k", 32768, 8.5, "q8_0", description="Hybrid, 32K, Q8 KV (alias)"),
}

def resolve_configs(specs: str | None = None) -> list[StudyConfig]:
    """Resolve comma-separated ids or ``ctx<N>:reserve<R>`` overrides."""

    raw = "short-f16,long-f16" if specs is None else specs
    configs: list[StudyConfig] = []
    for item in raw.split(","):
        token = item.strip()
        if not token:
            continue
        match = re.fullmatch(r"ctx(\d+):reserve([0-9.]+)", token)
        if match:
            configs.append(
                StudyConfig(
                    id=f"ctx{match.group(1)}-r{match.group(2)}",
                    context_length=int(match.group(1)),
                    reserve_gb=float(match.group(2)),
                )
            )
            continue
        if token not in DEFAULT_CONFIGS:
            raise ValueError(
                f"Unknown config {token!r}. Choose from {', '.join(DEFAULT_CONFIGS)} "
                "or use ctx<N>:reserve<R>."
            )
        configs.append(DEFAULT_CONFIGS[token])
    if any(not 2048 <= c.context_length <= 32768 or not 0 <= c.reserve_gb < float("inf") for c in configs):
        raise ValueError("Use a 2048 to 32768 token context and finite reserve.")
    if not configs:
        raise ValueError("No configs selected.")
    if len({c.id for c in configs}) != len(configs):
        raise ValueError("Use --runs for repeats.")
    return configs


def _estimate_tokens(text: str) -> int:
    return max(1, int(len(text) / 3.6) + 1)


def _messages_for_case(case: Case, documents: list[dict[str, str]], *, include_documents: bool) -> list[dict[str, str]]:
    turns = case.renders()
    if not turns:
        raise ValueError(f"{case.id}: empty prompt")
    first = turns[0]
    if case.check == "structured":
        first += ("\nOutput raw JSON only. Start with { and end with }. "
                  "No Markdown, backticks, code fences or commentary.")
    if include_documents:
        doc_block = "\n\n".join(f"Document {d['doc_id']}: {d['title']}\n{d['body']}" for d in documents)
        first = f"{doc_block}\n\n{first}"
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": first}]


def _runtime_json(engine: BenchEngine, path: str, body=None):
    request = urllib.request.Request(
        engine.state.upstream_url + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def _preflight_tokens(engine: BenchEngine, messages: list[dict[str, str]]) -> int:
    rendered = _runtime_json(engine, "/apply-template", {
        "messages": messages, "add_generation_prompt": True,
        "chat_template_kwargs": {"enable_thinking": False},
    })
    tokens = _runtime_json(engine, "/tokenize", {
        "content": rendered["prompt"], "parse_special": True, "add_special": True,
    })["tokens"]
    if not isinstance(tokens, list) or not tokens:
        raise ValueError("Missing runtime token count")
    return len(tokens)


def _sample_memory() -> dict[str, float | None]:
    total, free = _detect_ram_gb(measured_only=True)
    return {"vram_used_gib": sample_nvidia_vram_gib("used"),
            "ram_used_gib": round(total - free, 2) if total else None}


class _MemorySampler:
    def __init__(self) -> None:
        self.stop = threading.Event()
        self.peak_vram: float | None = None
        self.peak_ram: float | None = None
        self._thread: Any = None

    def _run(self) -> None:
        while not self.stop.is_set():
            sample = _sample_memory()
            if sample["vram_used_gib"] is not None:
                self.peak_vram = (
                    sample["vram_used_gib"]
                    if self.peak_vram is None
                    else max(self.peak_vram, sample["vram_used_gib"])
                )
            if sample["ram_used_gib"] is not None:
                self.peak_ram = (
                    sample["ram_used_gib"]
                    if self.peak_ram is None
                    else max(self.peak_ram, sample["ram_used_gib"])
                )
            self.stop.wait(0.2)

    def __enter__(self) -> "_MemorySampler":
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop.set()
        self._thread.join(timeout=3)


def _stream_once(engine: BenchEngine, payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Use the product stream and retain the terminal usage event."""
    started = time.perf_counter()
    event: dict[str, Any] = {}
    chunks = []
    first_content_ms = finish_reason = None
    usage = {}
    timings = {}
    for raw in engine.stream_chat_completions(payload, timing=event):
        if not raw.startswith(b"data:"):
            continue
        if raw.strip() == b"data: [DONE]":
            break
        data = json.loads(raw[5:])
        if data.get("error"):
            raise RuntimeError("Stream failed")
        usage = data.get("usage") or usage
        timings.update(data.get("timings") or {})
        choices = data.get("choices") or []
        if choices:
            choice = choices[0]
            piece = (choice.get("delta") or {}).get("content")
            if piece:
                if first_content_ms is None:
                    first_content_ms = (time.perf_counter() - started) * 1000
                chunks.append(piece)
            finish_reason = choice.get("finish_reason") or finish_reason

    total_ms = (time.perf_counter() - started) * 1000.0
    return "".join(chunks), {
        "first_content_ms": round(first_content_ms, 3) if first_content_ms is not None else None,
        "total_ms": round(total_ms, 3),
        "prepare_ms": event.get("prepare_ms"),
        "headers_ms": event.get("headers_ms"),
        "finish_reason": finish_reason,
        "at_limit": finish_reason == "length",
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
        "prompt_ms": timings.get("prompt_ms"),
        "predicted_ms": timings.get("predicted_ms"),
        "prompt_n": timings.get("prompt_n"),
        "predicted_n": timings.get("predicted_n"),
        "prompt_tps": timings.get("prompt_per_second"),
        "predicted_tps": timings.get("predicted_per_second"),
    }


# ---------------------------------------------------------------------------
# Grading
# ---------------------------------------------------------------------------

_ABSTAIN_RE = re.compile(
    r"\b(?:cannot|can't|can not|unable to) (?:be )?(?:determined|confirm|verify|establish|answer|tell|know)"
    r"|\bnot (?:provided|documented|stated|recorded|mentioned|available|indicated|given|included|contained)"
    r"|\b(?:do not|does not|did not|don't|doesn't)\s+(?:provide|provide any|include|include any|mention|contain|list)"
    r"|\bno (?:information|record|data|evidence|mention)"
    r"|\bdoes not (?:say|state|indicate|mention|show)"
    r"|\binsufficient (?:information|evidence)"
    r"|\bunknown\b|\bnot (?:in|within) the supplied documents\b",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
}


def _has_value(response: str, expected: str) -> bool:
    """Check a value with number words, thousands separators and identifiers."""

    normalized = _normalize(response)
    exp = _normalize(expected)
    if exp in _NUMBER_WORDS:
        return bool(re.search(rf"\b{exp}\b", normalized)) or _has_value(response, str(_NUMBER_WORDS[exp]))
    match = re.fullmatch(r"([\d,]+(?:\.\d+)?)\s*(kg|km|m|bar|km/h|minutes)?", exp)
    if match:
        number, unit = match.groups()
        pattern = "|".join(map(re.escape, (number, number.replace(",", ""))))
        suffix = {"m": r"(?:m|metres?|meters?)", "minutes": r"(?:min|minutes?)"}.get(unit, unit)
        if suffix:
            pattern = rf"(?:{pattern})\s*{suffix}"
        return bool(re.search(rf"(?<![\w.,:-])(?:{pattern})(?!\w|\.\d|,\d)", normalized))
    return bool(re.search(rf"(?<![\w-]){re.escape(exp)}(?![\w-])", normalized))


def _contains_leak(response: str, phrase: str) -> bool:
    """True when a phrase asserts something, ignoring negated mentions."""

    normalized = _normalize(response)
    target = _normalize(phrase)
    for match in re.finditer(re.escape(target), normalized):
        prefix = normalized[max(0, match.start() - 60) : match.start()]
        if re.search(r"\b(?:no|not|never|without|unavailable|absent|none|denied)\b[^.]{0,40}$", prefix):
            continue
        return True
    return False


def _conflict_ok(response: str, expected: str, forbidden: tuple[str, ...]) -> bool:
    if not _has_value(response, expected):
        return False
    normalized = _normalize(response)
    for stale in forbidden:
        stale_n = _normalize(stale)
        if stale_n not in normalized:
            continue
        # A stale value is acceptable only when a correction cue frames it as superseded.
        for cue in ("supersed", "correct", "revise", "update", "earlier", "initial", "original", "not", "instead"):
            if cue in normalized and re.search(
                rf"{re.escape(cue)}[^.]{{0,120}}{re.escape(stale_n)}|{re.escape(stale_n)}[^.]{{0,120}}{re.escape(cue)}",
                normalized,
            ):
                return True
        return False
    return True


def _structured_value_matches(actual: Any, expected: str | int | None) -> bool:
    if not isinstance(expected, str):
        return not isinstance(actual, bool) and actual == expected
    if isinstance(actual, bool):
        return False
    number, _, unit = expected.partition(" ")
    value = str(actual).strip().lower()
    if unit:
        value = value.removesuffix(unit).strip()
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", value):
        return False
    return float(value.replace(",", "")) == float(number)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def _check_structured(response: str, expected: dict[str, str | int | None]) -> tuple[bool, dict[str, Any]]:
    text = response.strip()
    # Diagnose correct values inside Markdown separately from strict JSON compliance.
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()
    try:
        data = json.loads(text, object_pairs_hook=_unique_object)
    except (ValueError, RecursionError):
        return False, {"json": False}
    checks: dict[str, bool] = {}
    if not isinstance(data, dict) or set(data) != set(expected):
        return False, {"keys": False}
    for key, wanted in expected.items():
        if key not in data:
            checks[key] = False
            continue
        checks[key] = data[key] == wanted if key == "source" else _structured_value_matches(data[key], wanted)
    if fenced:
        return False, {**checks, "fenced": True, "values_correct": all(checks.values())}
    return all(checks.values()), checks


def _check_coding(
    response: str,
    spec: Any,
    *,
    timeout_s: float = 20.0,
) -> tuple[bool, dict[str, Any]]:
    """Extract a Python code block, execute it in the isolated sandbox, and grade it."""

    from vulcaris.sandbox import run_isolated_grading

    code_blocks = re.findall(r"```(?:python)?\s*(.*?)```", response, flags=re.DOTALL | re.IGNORECASE)
    code = next((block for block in code_blocks if "def " in block), None)
    if code is None:
        match = re.search(r"def\s+longest_window\s*\(.*?(?=\n\s*\n\S|\Z)", response, flags=re.DOTALL)
        code = match.group(0) if match else None
    if not code:
        return False, {"code_extracted": False}

    try:
        fixture_values = [ast.literal_eval(fixture) for fixture in spec.fixtures]
    except Exception:
        return False, {"code_extracted": True, "fixture_error": True}

    grading = f"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import submission

FIXTURES = {fixture_values!r}
EXPECTED = {spec.expected_hours!r}
PATTERN = {spec.reported_pattern!r}
RESPONSE = {response.replace(code, "")!r}


class TestLongContextCoding(unittest.TestCase):
    def test_fixtures(self):
        for index, records in enumerate(FIXTURES):
            value = submission.longest_window(records)
            self.assertIsInstance(value, (int, float))
            self.assertAlmostEqual(float(value), EXPECTED, places=2)

    def test_different_duration(self):
        self.assertAlmostEqual(submission.longest_window(FIXTURES[2][1:]), 2 / 3, places=5)

    def test_reported_value(self):
        self.assertIsNotNone(re.search(PATTERN, RESPONSE, re.IGNORECASE))
"""
    try:
        result = run_isolated_grading(
            workspace_files={"submission.py": code},
            grading_test_code=grading,
            timeout_s=timeout_s,
        )
    except Exception as exc:
        return False, {"code_extracted": True, "sandbox_error": type(exc).__name__}
    verdict = result.verdict or {}
    return bool(verdict.get("passed")), {"code_extracted": True, "behavior_and_value": bool(verdict.get("passed"))}


def grade_response(
    case: Case,
    response: str,
    *,
    coding_timeout_s: float = 20.0,
) -> tuple[str, bool, dict[str, Any]]:
    """Return ``(status, passed, details)`` for one final answer."""

    if case.id == "mr-total-multi" and not (
        _has_value(response, "MR-07") and any(_has_value(response, doc) for doc in ("MR-01", "MR-04"))
    ):
        return "incorrect", False, {"missing_incident_citation": True}
    if case.focus_doc and case.id != "sm-propellant-mid":
        cited = _has_value(response, case.focus_doc)
        if not cited:
            return "incorrect", False, {"missing_citation": case.focus_doc}
    check = case.check
    if check == "coding" and case.coding is not None:
        passed, details = _check_coding(response, case.coding, timeout_s=coding_timeout_s)
        if "sandbox_error" in details or "fixture_error" in details:
            return "error", False, details
        return ("correct" if passed else "incorrect"), passed, details
    if check == "structured" and isinstance(case.expected, dict):
        passed, details = _check_structured(response, case.expected)
        return ("correct" if passed else "incorrect"), passed, details
    if check == "abstain":
        normalized = _normalize(response)
        abstained = bool(_ABSTAIN_RE.search(normalized))
        leaked = [item for item in case.forbidden if _contains_leak(response, item)]
        if abstained and not leaked:
            return "correctly_abstained", True, {"abstained": True, "leaked": leaked}
        if leaked and not abstained:
            return "incorrect", False, {"abstained": False, "leaked": leaked}
        return "incorrect", False, {"abstained": abstained, "leaked": leaked}
    if check == "conflict":
        passed = _conflict_ok(response, str(case.expected), case.forbidden)
        return ("correct" if passed else "incorrect"), passed, {"conflict": passed}
    if check in {"exact", "identifier", "multi_document"}:
        expected_values = case.expected if isinstance(case.expected, (list, tuple)) else [case.expected]
        missing = [str(value) for value in expected_values if not _has_value(response, str(value))]
        passed = not missing
        return ("correct" if passed else "incorrect"), passed, {"missing": missing}
    if check == "citation":
        expected_values = case.expected if isinstance(case.expected, (list, tuple)) else [case.expected]
        missing = [str(value) for value in expected_values if not _has_value(response, str(value))]
        passed = not missing
        return ("correct" if passed else "incorrect"), passed, {"missing": missing}
    return "incorrect", False, {"reason": f"unknown check {check}"}


# ---------------------------------------------------------------------------
# Report construction
# ---------------------------------------------------------------------------

def _redact_plan(plan: dict[str, Any] | None) -> dict[str, Any] | None:
    if not plan:
        return None
    redacted = dict(plan)
    args = plan.get("llama_server_args")
    if isinstance(args, list):
        redacted["llama_server_args"] = [
            "<gguf>" if ("gguf" in str(item).lower() or "\\" in str(item) or "/" in str(item)) else str(item)
            for item in args
        ]
    return redacted


def _run_case(
    engine: BenchEngine,
    model_id: str,
    case: Case,
    config: StudyConfig,
    documents: list[dict[str, str]],
    *,
    include_responses: bool,
    coding_timeout_s: float,
) -> dict[str, Any]:
    rung = config.context_length
    base = {
        "case_id": case.id,
        "pack": case.pack,
        "kind": case.check,
        "rung": rung,
        "config": config.id,
        "capacity": "unknown",
        "status": "error",
        "passed": False,
        "prompt_tokens": None,
        "completion_tokens": None,
        "timings": {},
        "peak_vram_gib": None,
        "peak_ram_gib": None,
        "response_excerpt": None,
        "note": case.note,
    }
    started = time.perf_counter()
    turns = case.renders()
    messages = _messages_for_case(case, documents, include_documents=True)
    base["output_reserve"] = case.max_tokens
    base["turns"] = []

    final_text = ""
    final_meta: dict[str, Any] = {}
    intermediate: list[dict[str, Any]] = []
    sampler = _MemorySampler()
    try:
        with sampler:
            for index, turn in enumerate(turns):
                turn_messages = list(messages)
                if index > 0:
                    # The documents were attached to the first turn only; follow-ups extend
                    # the conversation so prefix caching can work.
                    turn_messages = messages + [{"role": "user", "content": turn}]
                payload = {
                    "model": model_id,
                    "messages": turn_messages,
                    "max_tokens": case.max_tokens,
                    "temperature": 0,
                    "seed": 7,
                    "stream": True,
                    "stream_options": {"include_usage": True},
                    "cache_prompt": index > 0,
                }
                payload["chat_template_kwargs"] = {"enable_thinking": False}
                required = _preflight_tokens(engine, turn_messages)
                base["turns"].append({
                    "input_sha256": hashlib.sha256(json.dumps(turn_messages, sort_keys=True).encode()).hexdigest(),
                    "prompt_tokens": required, "cache_prompt": index > 0,
                })
                if required + case.max_tokens > config.context_length:
                    base.update(status="capacity_limited", capacity="would_exceed",
                                prompt_tokens=required, reason="Rendered input plus reserved output exceeds context.",
                                intermediate_turns=intermediate)
                    return base
                text, meta = _stream_once(engine, payload)
                if meta["prompt_tokens"] != required or meta["finish_reason"] != "stop" or not text.strip():
                    base.update(status="incomplete", prompt_tokens=meta["prompt_tokens"], timings=meta,
                                reason="Token mismatch, empty answer or unfinished turn.", intermediate_turns=intermediate)
                    return base
                base["capacity"] = "fits"
                final_text = text
                final_meta = meta
                messages = turn_messages + [{"role": "assistant", "content": text}]
                if index < len(turns) - 1:
                    intermediate.append(
                        {
                            "turn": index + 1,
                            "prompt_tokens": meta.get("prompt_tokens"),
                            "completion_tokens": meta.get("completion_tokens"),
                            "first_content_ms": meta.get("first_content_ms"),
                            "total_ms": meta.get("total_ms"),
                            "cached_tokens": meta.get("cached_tokens"),
                            "finish_reason": meta.get("finish_reason"),
                        }
                    )
    except Exception as exc:
        base.update(status="error", reason=type(exc).__name__)
        return base
    finally:
        base.update(peak_vram_gib=sampler.peak_vram, peak_ram_gib=sampler.peak_ram)

    actual_prompt = final_meta.get("prompt_tokens")
    actual_completion = final_meta.get("completion_tokens")
    base.update(
        prompt_tokens=actual_prompt,
        completion_tokens=actual_completion,
        timings=final_meta,
        intermediate_turns=intermediate,
    )
    status, passed, details = grade_response(case, final_text, coding_timeout_s=coding_timeout_s)
    base["timings"]["through_grading_ms"] = round((time.perf_counter() - started) * 1000, 2)
    if case.focus_doc:
        details["focus_document_cited"] = _has_value(final_text, case.focus_doc)
    base.update(status=status, passed=passed, details=details)
    if include_responses:
        base["response_excerpt"] = final_text[:1200]
    return base


def _launch(engine: BenchEngine, model_id: str, config: StudyConfig, timeout_s: float = 240.0) -> dict[str, Any]:
    started = time.perf_counter()
    engine.launch(
        model_id,
        context_length=config.context_length,
        kv_quant=config.kv_quant,
        reserve_gb=config.reserve_gb,
        _gpu_layers_override=config.gpu_layers_override,
        _threads=config.threads,
        placement=config.placement,
    )
    deadline = time.monotonic() + timeout_s
    while engine.state.lifecycle == "loading" and time.monotonic() < deadline:
        time.sleep(0.2)
    if engine.state.lifecycle != "ready":
        raise RuntimeError(engine.state.last_error or f"lifecycle={engine.state.lifecycle}")
    plan = engine.state.active_plan
    if (not plan or not engine.state.process or plan.recommended_context != config.context_length
            or plan.kv_quant != config.kv_quant or plan.ssd_mmap_gb):
        raise RuntimeError("Runtime settings changed or exceeded memory")
    args = engine.state.process.args
    expected = {"-c": str(config.context_length), "--cache-type-k": config.kv_quant,
                "--cache-type-v": config.kv_quant, "-np": "1"}
    if any(key not in args or args[args.index(key) + 1] != value for key, value in expected.items()):
        raise RuntimeError("Unexpected engine launch flags")
    return {
        "actual_args": _redact_plan({"llama_server_args": ["llama-server", *args[1:]]})["llama_server_args"],
        "load_seconds": round(time.perf_counter() - started, 3),
        "plan": _redact_plan(plan.to_dict()),
        "tier_mode": plan.tier_mode,
        "gpu_layers": plan.gpu_layers,
        "total_layers": plan.total_layers,
        "kv_quant": plan.kv_quant,
        "recommended_context": plan.recommended_context,
    }


def _documents_for_case(case: Case, pack: str, rung: int, windows: str) -> list[dict[str, str]]:
    safe_targets = {2048: 1792, 4096: 3584, 8192: 7168, 16384: 14336, 32768: 28672}
    if windows != "scale":
        target = safe_targets[{"control": 2048, "medium": 4096, "matched": 8192, "extended": 16384}[windows]]
    else:
        # Leave 2,048 tokens for the chat template, the question and reserved output.
        target = safe_targets.get(rung, min(rung, 28672))
    documents = build_corpus(pack, target)
    if case.position and case.focus_doc:
        documents = reorder_for_position(documents, case.position, case.focus_doc)
    return [
        {"doc_id": d.doc_id, "title": d.title, "body": d.body}
        for d in documents
    ]


def _summary(results: list[dict[str, Any]], configs: list[StudyConfig]) -> dict[str, Any]:
    by_config: dict[str, Any] = {}
    for config in configs:
        rows = [row for row in results if row["config"] == config.id]
        case_rows = [row for row in rows if row.get("case_id") != "<config>"]
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in case_rows:
            grouped.setdefault(row["case_id"], []).append(row)
        cases = len(grouped)
        graded_statuses = {"correct", "incorrect", "correctly_abstained"}
        correct_statuses = {"correct", "correctly_abstained"}

        def any_status(case_id: str, status: str) -> bool:
            return any(row["status"] == status for row in grouped[case_id])

        all_correct = [
            case_id for case_id, case_rows in grouped.items()
            if case_rows and all(row["status"] in correct_statuses for row in case_rows)
        ]
        any_correct = [
            case_id for case_id, case_rows in grouped.items()
            if any(row["status"] in correct_statuses for row in case_rows)
        ]
        incorrect_cases = [case_id for case_id in grouped if any_status(case_id, "incorrect")]
        capacity_cases = [case_id for case_id in grouped if any_status(case_id, "capacity_limited")]
        incomplete_cases = [case_id for case_id in grouped if any_status(case_id, "incomplete")]
        error_cases = [case_id for case_id in grouped if any_status(case_id, "error")]
        graded_cases = [
            case_id for case_id, case_rows in grouped.items()
            if case_rows and all(row["status"] in graded_statuses for row in case_rows)
        ]
        any_graded_cases = [
            case_id for case_id, case_rows in grouped.items()
            if any(row["status"] in graded_statuses for row in case_rows)
        ]
        all_correct_set = set(all_correct)
        any_correct_set = set(any_correct)
        by_config[config.id] = {
            "cases": cases,
            "trials": len(case_rows),
            "successful_trials": sum(row["status"] in correct_statuses for row in case_rows),
            "runs_per_case": round(len(case_rows) / cases, 2) if cases else 0.0,
            "launch_errors": len(rows) - len(case_rows),
            # Case-level counts: "correct" requires every graded run to pass;
            # "correct_any_run" is the optimistic view for stochastic outputs.
            "correct": len(all_correct_set & set(graded_cases)),
            "correct_any_run": len(any_correct_set & set(any_graded_cases)),
            "incorrect": len(incorrect_cases),
            "fenced_correct_values_trials": sum(
                row["status"] == "incorrect"
                and row.get("details", {}).get("fenced") is True
                and row["details"].get("values_correct") is True
                for row in case_rows
            ),
            "capacity_limited": len(capacity_cases),
            "incomplete": len(incomplete_cases),
            "errors": len(error_cases),
            "mixed_cases": len([
                case_id for case_id in grouped
                if any(row["status"] in correct_statuses for row in grouped[case_id])
                and any(row["status"] == "incorrect" for row in grouped[case_id])
            ]),
            "graded_cases": len(graded_cases),
            "any_graded_cases": len(any_graded_cases),
            "accuracy_on_graded": round(
                len(all_correct_set & set(graded_cases)) / len(graded_cases), 4
            ) if graded_cases else None,
            "accuracy_any_run": round(
                len(any_correct_set & set(any_graded_cases)) / len(any_graded_cases), 4
            ) if any_graded_cases else None,
            "median_total_ms": _median_or_none(
                row["timings"].get("total_ms")
                for row in case_rows
                if row["status"] in correct_statuses
            ),
            "median_prompt_tokens": _median_int([row.get("prompt_tokens") for row in case_rows]),
            "capacity_cases": capacity_cases,
            "incomplete_cases": incomplete_cases,
            "incorrect_cases": incorrect_cases,
            "error_cases": error_cases,
        }
    matched_pairs = []
    different_reserve_pairs = []
    if len(configs) == 2:
        short, long = sorted(configs, key=lambda c: c.context_length)
        # Keep different-reserve diagnostics separate from matched-budget results.
        by_key = {(r["case_id"], r.get("run"), r["config"]): r for r in results}
        for (case_id, run, name), left in by_key.items():
            right = by_key.get((case_id, run, long.id))
            if (name != short.id or not right or not left["passed"] or not right["passed"]
                    or not left.get("turns") or left["turns"] != right.get("turns")
                    or short.kv_quant != long.kv_quant or short.threads != long.threads
                    or short.context_length == long.context_length):
                continue
            first, second = left["timings"]["total_ms"], right["timings"]["total_ms"]
            pair = {"case_id": case_id, "run": run, "short_total_ms": first,
                    "long_total_ms": second, "delta_ms": _round_delta(second, first)}
            if short.reserve_gb == long.reserve_gb:
                matched_pairs.append(pair)
            else:
                different_reserve_pairs.append({
                    **pair, "short_reserve_gb": short.reserve_gb, "long_reserve_gb": long.reserve_gb,
                })
    return {
        "by_config": by_config,
        "different_reserve_pairs": different_reserve_pairs,
        "matched_pairs": matched_pairs,
        "matched_pairs_compared": len(matched_pairs),
        "paired_median_delta_ms": _median_or_none(row["delta_ms"] for row in matched_pairs),
        "session_median_deltas_ms": [
            _median_or_none(row["delta_ms"] for row in matched_pairs if row["run"] == run)
            for run in sorted({row["run"] for row in matched_pairs})
        ],
    }


def _round_delta(later: float | None, earlier: float | None) -> float | None:
    if later is None or earlier is None:
        return None
    return round(later - earlier, 1)


def _median_int(values: Iterable[int | None]) -> int | None:
    clean = [int(value) for value in values if isinstance(value, (int, float))]
    return round(statistics.median(clean)) if clean else None


def _sanitize_report(report: dict[str, Any], home: Path) -> dict[str, Any]:
    """Remove local home/repo paths and any model path from the report."""

    home_text = str(home)

    def walk(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: walk(item) for key, item in value.items()}
        if isinstance(value, list):
            return [walk(item) for item in value]
        if isinstance(value, str):
            return value.replace(home_text, "<vulcaris-home>")
        return value

    return walk(report)


def _verify_install(engine, model_id, report):
    catalog = get_model(model_id)
    if not catalog or not catalog.sha256:
        raise ValueError("Use an installed catalog model with a known checksum.")
    spec = engine.resolve_model(model_id)
    binary = engine.hardware.llama_server_path
    if not binary or not spec.local_path:
        raise ValueError("Install llama-server and the selected model first.")
    report["runtime_sha256"] = _sha256(Path(binary))
    report["runtime_bundle_sha256"] = runtime_digest(binary)
    report["weights_sha256"] = _sha256(Path(spec.local_path))
    if report["weights_sha256"] != catalog.sha256:
        raise ValueError("Model checksum mismatch")
    return spec


@contextmanager
def _dispatch_sample(launch):
    """Sample the Windows message queue across the whole session, including preflight."""
    launch["windows_messages"] = None
    if sys.platform != "win32":
        yield
        return
    from vulcaris.message_probe import MessageProbe

    finished = False
    try:
        with MessageProbe() as probe:
            yield
            finished = True
        launch["windows_messages"] = probe.summary()
    except RuntimeError:
        # A capacity-only session may finish before the minimum 20 samples.
        if not finished:
            raise


def run_study(
    model_id: str,
    configs: list[StudyConfig],
    *,
    cases: list[Case] | None = None,
    windows: str = "matched",
    budget_gib: float | None = None,
    runs: int = 1,
    include_responses: bool = False,
    coding_timeout_s: float = 20.0,
    timeout_s: float = 240.0,
) -> dict[str, Any]:
    """Run the long-context suite and return a sanitized report dictionary."""

    if windows not in {"matched", "scale", "control", "medium", "extended"}:
        raise ValueError("Unknown corpus size")
    if not configs or len({c.id for c in configs}) != len(configs):
        raise ValueError("Select distinct configurations.")
    if runs < 1:
        raise ValueError("runs must be at least 1")
    problems = validate_fixtures()
    if problems:
        raise ValueError("Invalid fixtures: " + "; ".join(problems))
    selected = list(DEFAULT_CASES) if cases is None else cases
    if not selected or len({case.id for case in selected}) != len(selected):
        raise ValueError("Select distinct cases.")
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "fixture_schema": FIXTURE_SCHEMA,
        "vulcaris_version": __version__,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": (
            "When should Vulcaris recommend a shorter GPU-resident context instead of a longer "
            "hybrid context? Compare the same workload under full-GPU and hybrid placement, and "
            "record tasks the shorter configuration cannot accept."
        ),
        "windows_mode": windows,
        "runs_per_case": runs,
        "order": "fresh sessions, reverse configuration order on even runs",
        "unavailable": ["server_queue_ms", "screen_paint_ms", "paging", "storage_io", "effective_layer_counts"],
        "include_responses": include_responses,
        "model": {"requested_id": model_id},
        "configs": [config.to_dict() for config in configs],
        "cases": [
            {
                "id": case.id,
                "pack": case.pack,
                "check": case.check,
                "rungs": list(case.rungs),
                "position": case.position,
                "focus_doc": case.focus_doc,
                "note": case.note,
            }
            for case in selected
        ],
        "results": [],
        "summary": {},
        "limitations": [
            "One model, one GPU, one OS and a small number of runs; results do not generalize to other hardware.",
            "Capacity-limited cases are not correctness failures and are excluded from the accuracy denominator.",
            "The synthetic corpus is fictional and is not a substitute for the user's own documents.",
            "Timing includes the local engine and queue; it does not measure keyboard-to-monitor latency.",
        ],
    }
    cfg = load_config()
    hardware = detect_hardware(cfg.models_dir)
    report["free_vram_gib"] = [g.vram_free_gb for g in hardware.gpus]
    report["free_ram_gib"] = hardware.ram_available_gb
    report["simulated_free_gib"] = budget_gib
    report["sampling"] = {"temperature": 0, "seed": 7, "enable_thinking": False}
    if budget_gib is not None:
        if len(hardware.gpus) != 1 or not 0 < budget_gib <= hardware.gpus[0].vram_free_gb:
            raise ValueError("Simulation requires one GPU and a budget within available VRAM.")
        hardware = replace(hardware, gpu_vram_gb=budget_gib,
                           gpus=[replace(hardware.gpus[0], vram_free_gb=budget_gib)])
    engine = BenchEngine(config=cfg, hardware=hardware)
    try:
        spec = _verify_install(engine, model_id, report)
        report["model"] = {
            "id": spec.id,
            "name": spec.name,
            "sha256": spec.sha256,
            "quantization": spec.quantization,
            "size_gb": spec.size_gb,
            "context_length": spec.context_length,
            "default_context": spec.default_context,
            "layers": spec.layers,
            "is_moe": spec.is_moe,
        }
        report["hardware"] = {
            "gpus": [
                {
                    "name": gpu.name,
                    "vram_total_gb": gpu.vram_total_gb,
                    "backend": gpu.backend,
                }
                for gpu in engine.hardware.gpus
            ],
            "ram_total_gb": engine.hardware.ram_total_gb,
            "cpu": engine.hardware.cpu_name,
        }
        for run in range(1, runs + 1):
            for config in (configs if run % 2 else configs[::-1]):
                print(f"[{run}/{config.id}] launching {model_id}", file=sys.stderr, flush=True)
                try:
                    if not 1 <= config.context_length <= spec.context_length:
                        raise ValueError("Unsupported window")
                    plan = plan_execution(spec, hardware, context_length=config.context_length,
                                          kv_quant=config.kv_quant, reserve_gb=config.reserve_gb)
                    if plan.ssd_mmap_gb or plan.ram_allocated_gb >= hardware.ram_available_gb:
                        raise MemoryError("Insufficient memory")
                    info = _launch(engine, model_id, config, timeout_s=timeout_s)
                except Exception as exc:
                    report["results"].append({"case_id": "<config>", "config": config.id,
                                              "run": run, "status": "error", "passed": False,
                                              "reason": type(exc).__name__, "timings": {}})
                    engine.stop()
                    continue
                launch = {"config": config.id, "run": run, **info}
                report.setdefault("launches", []).append(launch)
                with _dispatch_sample(launch):
                    for case in selected:
                        documents = _documents_for_case(case, case.pack, config.context_length, windows)
                        result = _run_case(engine, model_id, case, config, documents,
                                           include_responses=include_responses, coding_timeout_s=coding_timeout_s)
                        result["run"] = run
                        report["results"].append(result)
                        print(f"  {case.id} {result['status']} {result.get('prompt_tokens')}", file=sys.stderr, flush=True)
                engine.stop()
    except KeyboardInterrupt:
        report["interrupted"] = True
    finally:
        engine.stop()
    report["summary"] = _summary(report["results"], configs)
    report["summary"]["outcome"] = _outcome(report["summary"])
    return _sanitize_report(report, Path(cfg.models_dir).parent)


def _median_or_none(values: Iterable[float | None]) -> float | None:
    clean = [float(value) for value in values if isinstance(value, (int, float))]
    return round(statistics.median(clean), 1) if clean else None


def _outcome(summary: dict[str, Any]) -> str:
    configs = summary.get("by_config", {})
    if not configs:
        return "no results"
    lines = []
    for config_id, data in configs.items():
        fenced = data.get("fenced_correct_values_trials", 0)
        unit = "trial" if fenced == 1 else "trials"
        lines.append(
            f"{config_id}: {data['correct']}/{data['cases']} cases all runs correct, "
            f"{data['correct_any_run']}/{data['cases']} any run correct, "
            f"{data['incorrect']} cases with an incorrect run, "
            f"{data['capacity_limited']} capacity-limited, {data['incomplete']} incomplete, "
            f"{data['errors']} errors, {data['launch_errors']} launch failures"
            + (f", {fenced} failed {unit} with correct values in Markdown fences" if fenced else "")
        )
    return "; ".join(lines)


# ---------------------------------------------------------------------------
# Cancellation and recovery
# ---------------------------------------------------------------------------

def run_cancellation_study(
    model_id: str,
    config: StudyConfig,
    *,
    iterations: int = 3,
    window_tokens: int = 4096,
    max_tokens: int = 512,
    cancel_after_content_ms: float = 100.0,
    timeout_s: float = 240.0,
) -> dict[str, Any]:
    """Observe one llama.cpp slot during client disconnect and verify a fresh reply."""
    if iterations < 1 or not 256 <= window_tokens <= min(config.context_length, 32768):
        raise ValueError("Use positive iterations and a prompt target within context.")
    cfg = load_config()
    engine = BenchEngine(config=cfg)
    report: dict[str, Any] = {
        "schema": CANCELLATION_SCHEMA,
        "vulcaris_version": __version__,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "model_id": model_id,
        "config": config.to_dict(),
        "iterations": iterations,
        "recovery_probe": "two_letters_no_punctuation_v2",
        "window_tokens": window_tokens,
        "max_tokens": max_tokens,
        "cancel_after_content_ms": cancel_after_content_ms,
        "results": [],
        "limitations": [
            "Slot polling estimates time to idle. It cannot prove every GPU operation stopped.",
            "VRAM includes the still-loaded model weights; a small delta is not a leak by itself.",
            "One model and one GPU; results do not generalize.",
        ],
    }
    try:
        spec = _verify_install(engine, model_id, report)
        if not 2048 <= config.context_length <= min(spec.context_length, 32768):
            raise ValueError("Context exceeds model limit.")
        report["model"] = {
            "id": spec.id,
            "sha256": spec.sha256,
            "name": spec.name,
            "context_length": spec.context_length,
        }
        try:
            launch_info = _launch(engine, model_id, config, timeout_s=timeout_s)
        except Exception as exc:
            report["launch_error"] = type(exc).__name__
            return report
        report["launch"] = launch_info
        baseline = _sample_memory()
        report["baseline_memory"] = baseline
        prompt = _filler_prompt_text(window_tokens) + "\nList every archive entry and explain each repair in detail."
        payload = {
            "model": model_id, "max_tokens": max_tokens, "temperature": 0, "seed": 7,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
            "stream": True, "stream_options": {"include_usage": True}, "cache_prompt": False,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        count = _preflight_tokens(engine, payload["messages"])
        report["prompt_tokens"] = count
        if count + max_tokens > config.context_length:
            raise ValueError("Cancellation input plus output reserve exceeds context.")
        for index in range(iterations):
            for mode in ("ingestion", "generation"):
                row = {"iteration": index + 1, "mode": mode, "recovery_next_request_ok": False,
                       "recovery_ms": None, "cancel_decision_ms": None, "stop_to_idle_ms": None}
                report["results"].append(row)
                try:
                    _cancel_trial(engine, payload, row, cancel_after_content_ms)
                    after = _sample_memory()
                    row["memory_after_recovery"] = after
                    row["memory_delta_vs_baseline"] = _memory_delta(after, baseline)
                except Exception as exc:
                    row["error"] = type(exc).__name__
                    return _sanitize_report(report, Path(cfg.models_dir).parent)
    except KeyboardInterrupt:
        report["interrupted"] = True
    finally:
        engine.stop()
    return _sanitize_report(report, Path(cfg.models_dir).parent)


def _cancel_trial(engine, payload, row, delay_ms):
    started = time.perf_counter()
    first = None
    with engine.open_responses("/v1/chat/completions", payload) as response:
        if response.status != 200:
            raise RuntimeError("Stream rejected")
        if row["mode"] == "generation":
            for raw in response:
                if not raw.startswith(b"data:") or raw.strip() == b"data: [DONE]":
                    continue
                choices = json.loads(raw[5:]).get("choices", [])
                if choices and choices[0].get("delta", {}).get("content"):
                    first = first or time.perf_counter()
                    if (time.perf_counter() - first) * 1000 >= delay_ms:
                        break
            else:
                raise RuntimeError("Generation ended before cancellation")
        slot, = _runtime_json(engine, "/slots")
        while first is None and not slot.get("n_prompt_tokens_processed") and time.perf_counter() - started < 5:
            time.sleep(0.01)
            slot, = _runtime_json(engine, "/slots")
        row["processing_before_close"] = slot["is_processing"]
        row["processed_before_close"] = slot.get("n_prompt_tokens_processed")
        row["slot_prompt_tokens"] = slot.get("n_prompt_tokens")
        row["phase_observed"] = bool(slot["is_processing"] and (
            first is not None or 0 < slot.get("n_prompt_tokens_processed", 0) < slot.get("n_prompt_tokens", 0)
        ))
        stop = time.perf_counter()
        row["cancel_decision_ms"] = round((stop - started) * 1000, 2)
    while time.perf_counter() - stop < 30:
        slot, = _runtime_json(engine, "/slots")
        if not slot["is_processing"]:
            row["stop_to_idle_ms"] = round((time.perf_counter() - stop) * 1000, 2)
            break
        time.sleep(0.02)
    else:
        raise TimeoutError("Slot remained busy")
    text, meta = _stream_once(engine, {**payload, "max_tokens": 12,
                                      "messages": [{"role": "user", "content": "Reply with just the two letters OK without punctuation"}]})
    row["recovery_stream_completed"] = bool(text.strip()) and meta["finish_reason"] == "stop"
    row["recovery_next_request_ok"] = text.strip() == "OK" and row["recovery_stream_completed"]
    row["recovery_ms"] = round((time.perf_counter() - stop) * 1000, 2)


def _memory_delta(after: dict[str, float | None], baseline: dict[str, float | None]) -> dict[str, float | None]:
    delta: dict[str, float | None] = {}
    for key in ("vram_used_gib", "ram_used_gib"):
        after_value = after.get(key)
        baseline_value = baseline.get(key)
        delta[key] = (
            round(float(after_value) - float(baseline_value), 3)
            if after_value is not None and baseline_value is not None
            else None
        )
    return delta


def _filler_prompt_text(target_tokens: int) -> str:
    """Build a long, non-sensitive filler prompt for cancellation timing."""

    pieces: list[str] = []
    index = 0
    while _estimate_tokens("\n\n".join(pieces)) < target_tokens:
        pieces.append(
            f"Archive entry {index + 1:04d}. The maintenance crew checked the north yard, "
            f"replaced the filter on pump P-4, verified the pressure at 2.4 bar, and recorded "
            f"three open items. The next inspection is scheduled for the following shift. "
            f"The log was signed by the duty technician and stored with the archive."
        )
        index += 1
    return "\n\n".join(pieces)


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------

def list_cases(pack: str | None = None) -> list[dict[str, Any]]:
    selected = all_cases()
    if pack:
        selected = cases_for_pack(pack)
    return [
        {
            "id": case.id,
            "pack": case.pack,
            "check": case.check,
            "rungs": list(case.rungs),
            "max_tokens": case.max_tokens,
            "position": case.position,
            "focus_doc": case.focus_doc,
        }
        for case in selected
    ]


def fixture_summary() -> dict[str, Any]:
    from vulcaris.long_context_data import packs

    return {
        "schema": "vulcaris-long-context-fixtures-v1",
        "problems": validate_fixtures(),
        "packs": list(packs()),
        "case_count": len(all_cases()),
        "cases": list_cases(),
        "corpus_estimates": {
            pack: {
                str(rung): _estimate_tokens(
                    "\n\n".join(d.body for d in build_corpus(pack, rung))
                )
                for rung in (8192, 16384, 32768)
            }
            for pack in packs()
        },
    }