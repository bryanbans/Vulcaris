"""Versioned local cases, comparable measurements, and portable data-only bundles."""

from __future__ import annotations

import ast
import base64
import hashlib
import json
import math
import re
from collections import defaultdict
from statistics import median
from typing import Any
from uuid import uuid4

from vulcaris.models import load_catalog
from vulcaris.storage import vulcaris_home

BUNDLE = "vulcaris.case/1"
LEGACY_BUNDLE = "benchlm.case/1"  # Case files exported before v0.46.0.
MAX_BUNDLE = 24 * 1024 * 1024
_PY_FILE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,60}\.py$")
_RAISES_RE = re.compile(r"^raises\s+([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.+)$")
_ALLOWED_EXCEPTIONS = {
    "ArithmeticError",
    "AttributeError",
    "Exception",
    "IndexError",
    "KeyError",
    "LookupError",
    "OverflowError",
    "RuntimeError",
    "TypeError",
    "ValueError",
    "ZeroDivisionError",
}


def digest(data):
    return hashlib.sha256(
        json.dumps(
            data, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def save_json(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_name(uuid4().hex + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def installation_id():
    path = vulcaris_home() / "installation-id"
    if not path.exists():
        tmp = path.with_name(uuid4().hex + ".tmp")
        tmp.write_text(uuid4().hex, encoding="ascii")
        try:
            try:
                path.hardlink_to(tmp)
            except FileExistsError:
                pass
        finally:
            tmp.unlink(missing_ok=True)
    return path.read_text(encoding="ascii").strip()


def clean_text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Enter a nonempty text value of at most {limit} characters.")
    return value.strip()


def _validate_py_filename(raw_name: Any) -> str:
    name = clean_text(raw_name, 64)
    if not _PY_FILE_RE.fullmatch(name):
        raise ValueError(f"Use a valid Python module filename such as 'solution.py' (got '{name}').")
    low = name.lower()
    if low == "__init__.py" or low.startswith("test_") or low.endswith("_test.py"):
        raise ValueError(f"Editable/starter module cannot be a test or __init__ file ('{name}').")
    return name


def _check_no_imports(tree: ast.AST, line_no: int) -> None:
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise ValueError(f"Check #{line_no}: omit import statements; target modules and `math` are imported automatically.")


def compile_coding_assertions(assertions: list[str], module_names: list[str]) -> tuple[str, dict[str, str]]:
    """Validate 1..16 Python check lines via `ast` and compile an isolated `unittest` module."""
    if not isinstance(assertions, list) or not 1 <= len(assertions) <= 16:
        raise ValueError("Add between one and sixteen Python checks.")

    imports: list[str] = ["import math", "import unittest"]
    for mod_file in module_names:
        stem = mod_file[:-3] if mod_file.endswith(".py") else mod_file
        imports.append(f"import {stem}")
        imports.append(f"from {stem} import *")

    methods: list[str] = []
    method_to_label: dict[str, str] = {}

    for idx, raw_line in enumerate(assertions, start=1):
        line = clean_text(raw_line, 500)
        if "\n" in line or "\r" in line:
            raise ValueError(f"Check #{idx} must be a single line.")
        m_name = f"test_check_{idx:02d}"
        method_to_label[m_name] = line

        m_raises = _RAISES_RE.match(line)
        if m_raises:
            exc_name, rest = m_raises.group(1), m_raises.group(2).strip()
            if exc_name not in _ALLOWED_EXCEPTIONS:
                allowed_s = ", ".join(sorted(_ALLOWED_EXCEPTIONS))
                raise ValueError(f"Check #{idx}: unsupported exception '{exc_name}' (choose from {allowed_s}).")
            try:
                tree = ast.parse(rest, mode="exec")
            except SyntaxError as exc:
                raise ValueError(f"Check #{idx} has invalid Python syntax: {exc.msg}") from exc
            if not tree.body:
                raise ValueError(f"Check #{idx}: provide an expression after 'raises {exc_name}:'.")
            _check_no_imports(tree, idx)
            body_lines = [f"            {ast.unparse(stmt)}" for stmt in tree.body]
            methods.append(
                f"    def {m_name}(self) -> None:\n"
                f"        with self.assertRaises({exc_name}):\n"
                + "\n".join(body_lines)
            )
            continue

        try:
            tree = ast.parse(line, mode="exec")
        except SyntaxError as exc:
            raise ValueError(f"Check #{idx} has invalid Python syntax: {exc.msg}") from exc
        if not tree.body:
            raise ValueError(f"Check #{idx} is empty.")
        _check_no_imports(tree, idx)

        setup_lines = [f"        {ast.unparse(stmt)}" for stmt in tree.body[:-1]]
        last = tree.body[-1]
        if isinstance(last, ast.Assert):
            test_node = last.test
        elif isinstance(last, ast.Expr) and isinstance(
            last.value, (ast.Compare, ast.BoolOp, ast.UnaryOp, ast.Call)
        ):
            test_node = last.value
        else:
            raise ValueError(
                f"Check #{idx} must evaluate a comparison/boolean call or use 'raises ValueError: ...' ({line})."
            )

        if isinstance(test_node, ast.Compare) and len(test_node.ops) == 1 and isinstance(test_node.ops[0], ast.Eq):
            left_s = ast.unparse(test_node.left)
            right_s = ast.unparse(test_node.comparators[0])
            final_line = f"        self.assertEqual(({left_s}), ({right_s}))"
        else:
            final_line = f"        self.assertTrue(bool({ast.unparse(test_node)}))"

        methods.append(f"    def {m_name}(self) -> None:\n" + "\n".join([*setup_lines, final_line]))

    code = "\n".join(imports) + "\n\n\nclass TestPersonalCodingCase(unittest.TestCase):\n" + "\n\n".join(methods) + "\n"
    return code, method_to_label


def _validate_coding_case(raw: dict[str, Any]) -> dict[str, Any]:
    name = clean_text(raw.get("name"), 120)
    prompt = clean_text(raw.get("prompt"), 16000)

    raw_starters = raw.get("starter_files") or []
    if not isinstance(raw_starters, list) or len(raw_starters) > 6:
        raise ValueError("Provide at most 6 starter Python files.")
    starter_files: list[dict[str, str]] = []
    seen_starter: set[str] = set()
    for item in raw_starters:
        if not isinstance(item, dict):
            raise ValueError("Invalid starter file record.")
        fname = _validate_py_filename(item.get("name"))
        if fname.casefold() in seen_starter:
            raise ValueError(f"Duplicate starter filename: {fname}")
        content = item.get("content", "")
        if not isinstance(content, str) or len(content) > 32768:
            raise ValueError(f"Starter file '{fname}' must be text of at most 32 KiB.")
        seen_starter.add(fname.casefold())
        starter_files.append({"name": fname, "content": content.replace("\r\n", "\n")})

    raw_editable = raw.get("editable_files")
    if raw_editable is None:
        editable_files = [s["name"] for s in starter_files[:4]] if starter_files else ["solution.py"]
    else:
        if not isinstance(raw_editable, list) or not 1 <= len(raw_editable) <= 4:
            raise ValueError("Specify between 1 and 4 editable Python filenames.")
        editable_files = []
        for ef in raw_editable:
            fn = _validate_py_filename(ef)
            if fn not in editable_files:
                editable_files.append(fn)
        if not editable_files:
            raise ValueError("Specify at least one editable Python filename.")

    raw_assertions = raw.get("assertions")
    if isinstance(raw_assertions, str):
        raw_assertions = [
            ln.strip()
            for ln in raw_assertions.splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
    if not isinstance(raw_assertions, list) or not 1 <= len(raw_assertions) <= 16:
        raise ValueError("Add between one and sixteen Python checks.")

    cleaned_assertions: list[str] = []
    for a in raw_assertions:
        line = clean_text(a, 500)
        if line in cleaned_assertions:
            raise ValueError(f"Duplicate check line: {line}")
        cleaned_assertions.append(line)

    all_modules = list(dict.fromkeys([*editable_files, *(s["name"] for s in starter_files)]))
    compile_coding_assertions(cleaned_assertions, all_modules)

    case = {
        "kind": "coding",
        "name": name,
        "prompt": prompt,
        "editable_files": editable_files,
        "starter_files": starter_files,
        "assertions": cleaned_assertions,
    }
    if len(json.dumps(case).encode()) > MAX_BUNDLE:
        raise ValueError("This case exceeds 24 MiB.")
    return case


def validate_case(raw):
    if not isinstance(raw, dict):
        raise ValueError("Invalid case record.")
    if raw.get("kind") == "coding":
        return _validate_coding_case(raw)
    case = {
        "name": clean_text(raw.get("name"), 120),
        "prompt": clean_text(raw.get("prompt"), 16000),
    }
    rules = raw.get("checks")
    if not isinstance(rules, dict) or not 1 <= len(rules) <= 16:
        raise ValueError("Add between one and sixteen checks.")
    case["checks"] = {}
    for key, value in rules.items():
        field = clean_text(key, 100)
        if (
            field.lower() in {"__proto__", "constructor", "prototype"}
            or field in case["checks"]
        ):
            raise ValueError("Use distinct descriptive field names.")
        case["checks"][field] = clean_text(value, 500)
    sources = raw.get("sources", [])
    if not isinstance(sources, list) or len(sources) > 32:
        raise ValueError("Use at most 32 sources per case.")
    case["sources"] = []
    names = set()
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("Invalid source record.")
        name = clean_text(source.get("name"), 255)
        if name in names or re.search(r"[\r\n\[\]/\\]", name):
            raise ValueError("Sources need distinct, plain filenames.")
        names.add(name)
        if source.get("kind") == "document":
            pages = source.get("pages")
            if (
                not isinstance(pages, list)
                or not 1 <= len(pages) <= 200
                or not all(isinstance(p, str) for p in pages)
                or sum(map(len, pages)) > 100000
            ):
                raise ValueError("Invalid document pages.")
            entry = {"name": name, "kind": "document", "pages": pages}
        elif source.get("kind") == "image":
            image = clean_text(source.get("content"), MAX_BUNDLE)
            header, _, encoded = image.partition(",")
            signatures = {
                "data:image/png;base64": b"\x89PNG\r\n\x1a\n",
                "data:image/jpeg;base64": b"\xff\xd8\xff",
                "data:image/webp;base64": b"RIFF",
            }
            if header not in signatures or not base64.b64decode(
                encoded, validate=True
            ).startswith(signatures[header]):
                raise ValueError(
                    "Case images must be embedded PNG, JPEG or WebP files."
                )
            entry = {"name": name, "kind": "image", "content": image}
        else:
            raise ValueError("Unsupported source type.")
        case["sources"].append(entry)
    if len(json.dumps(case).encode()) > MAX_BUNDLE:
        raise ValueError("This case exceeds 24 MiB.")
    return case


def save_case(raw):
    case = validate_case(raw)
    key = digest(case)
    save_json(vulcaris_home() / "cases" / (key + ".json"), case)
    return key


def get_case(key):
    if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Invalid personal case ID.")
    path = vulcaris_home() / "cases" / (key + ".json")
    if not path.is_file():
        raise ValueError("Case is unavailable on this PC.")
    return json.loads(path.read_text(encoding="utf-8"))


def read_records(folder):
    for path in sorted(
        folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
    ):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(record, dict):
                yield record
        except (ValueError, OSError):
            continue


def summarize_case_comparison(run_a: dict[str, Any], run_b: dict[str, Any]) -> dict[str, Any] | None:
    """Generate an assertion-driven comparison between two local model runs of the same case."""
    if not (isinstance(run_a, dict) and isinstance(run_b, dict)):
        return None
    checks_a = run_a.get("checks") if isinstance(run_a.get("checks"), dict) else {}
    checks_b = run_b.get("checks") if isinstance(run_b.get("checks"), dict) else {}
    all_keys = list(dict.fromkeys([*checks_a.keys(), *checks_b.keys()]))
    if not all_keys:
        return None

    name_a = str(run_a.get("model_name") or run_a.get("model_id") or "Model A")
    name_b = str(run_b.get("model_name") or run_b.get("model_id") or "Model B")
    if run_a.get("model_id") == run_b.get("model_id"):
        name_a += " (latest)"
        name_b += " (previous)"

    only_a = [k for k in all_keys if checks_a.get(k) and not checks_b.get(k)]
    only_b = [k for k in all_keys if checks_b.get(k) and not checks_a.get(k)]
    both_fail = [k for k in all_keys if not checks_a.get(k) and not checks_b.get(k)]
    hits_a = sum(1 for k in all_keys if checks_a.get(k))
    hits_b = sum(1 for k in all_keys if checks_b.get(k))
    total = len(all_keys)

    def _cost(r: dict[str, Any]) -> str:
        t_ms = r.get("total_elapsed_ms")
        t_s = f"{t_ms / 1000.0:.2f} s" if isinstance(t_ms, (int, float)) else "time unavailable"
        v = r.get("peak_vram_gb")
        v_s = f"{v:.2f} GiB peak VRAM" if isinstance(v, (int, float)) else "VRAM unmeasured"
        return f"{t_s}, {v_s}"

    if run_a.get("passed") and run_b.get("passed"):
        headline = f"Both passed all {total}/{total} checks. {name_a} took {_cost(run_a)} vs {_cost(run_b)} for {name_b}."
    else:
        parts: list[str] = [f"{name_a} scored {hits_a}/{total} ({_cost(run_a)}) vs {hits_b}/{total} for {name_b} ({_cost(run_b)})."]
        if only_a:
            parts.append(f"Only {name_a} passed: {', '.join(only_a[:3])}.")
        if only_b:
            parts.append(f"Only {name_b} passed: {', '.join(only_b[:3])}.")
        if both_fail:
            parts.append(f"Both missed: {', '.join(both_fail[:3])}.")
        headline = " ".join(parts)

    return {
        "headline": headline,
        "model_a": {"model_id": run_a.get("model_id"), "model_name": name_a, "passed": bool(run_a.get("passed")), "hits": hits_a, "total": total},
        "model_b": {"model_id": run_b.get("model_id"), "model_name": name_b, "passed": bool(run_b.get("passed")), "hits": hits_b, "total": total},
    }


def recommend(runs):
    """Rank reproducible configurations only from this installation's passing history."""
    groups = defaultdict(list)
    for r in runs:
        if (
            r.get("installation") == installation_id()
            and r.get("backend_mode") == "llama-server"
            and r.get("setup_key")
        ):
            groups[r["setup_key"]].append(r)
    ranked = []
    for records in groups.values():
        if not all(
            r.get("passed")
            and r.get("reserve_met") is not False
            and r.get("peak_vram_gb") is not None
            for r in records
        ):
            continue
        r = records[0]
        ranked.append(
            {
                "model_id": r["model_id"],
                "settings": r["settings"],
                "count": len(records),
                "peak": median(x["peak_vram_gb"] for x in records),
                "ms": median(x["total_elapsed_ms"] for x in records),
                "setup_key": r["setup_key"],
            }
        )
    return min(ranked, key=lambda x: (x["peak"], x["ms"])) if ranked else None


def public_run(raw):
    if not isinstance(raw, dict) or type(raw.get("passed")) is not bool:
        raise ValueError("Invalid evidence record.")
    result = {k: clean_text(raw.get(k), 160) for k in ("model_id", "gpu")}
    result["passed"] = raw["passed"]
    for k in ("vram_gb", "peak_vram_gb", "total_elapsed_ms"):
        v = raw.get(k)
        if v is not None and (
            type(v) not in (int, float) or not math.isfinite(v) or v < 0
        ):
            raise ValueError("Invalid evidence measurement.")
        result[k] = v
    for key in ("context_length", "check_count", "checks_passed"):
        value = raw.get(key)
        if value is not None:
            if type(value) is not int or value < 0:
                raise ValueError("Invalid benchmark count.")
            result[key] = value
    if raw.get("kv_quant") in ("q8_0", "q4_0", "f16"):
        result["kv_quant"] = raw["kv_quant"]
    return result


def export_bundle(key, runs, include_sources=False):
    builtin = key in ("night-signals-v1/saturday", "night-signals-v1/matinee")
    bundle = {"format": BUNDLE, "case_id": key, "runs": []}
    if not builtin:
        case = get_case(key)
        if include_sources:
            bundle["case"] = case
    for r in runs:
        if (
            r.get("case_id") == key
            and r.get("installation") == installation_id()
            and r.get("backend_mode") == "llama-server"
        ):
            public_model = (
                r["model_id"]
                if r["model_id"] in {m.id for m in load_catalog()}
                else "custom-local-model"
            )
            checks = r.get("checks", {})
            bundle["runs"].append(
                public_run(
                    {
                        **r,
                        **r["hardware"],
                        **r.get("settings", {}),
                        "model_id": public_model,
                        "check_count": len(checks),
                        "checks_passed": sum(checks.values()),
                    }
                )
            )
    bundle["runs"] = bundle["runs"][:100]
    return bundle


def import_bundle(bundle):
    if not isinstance(bundle, dict) or bundle.get("format") not in (BUNDLE, LEGACY_BUNDLE):
        raise ValueError("Choose a Vulcaris case bundle (version 1).")
    key = clean_text(bundle.get("case_id"), 100)
    builtin = key in ("night-signals-v1/saturday", "night-signals-v1/matinee")
    if not builtin and not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Unknown case version.")
    case = validate_case(bundle["case"]) if "case" in bundle else None
    if case and digest(case) != key:
        raise ValueError("The fixture differs from its case fingerprint.")
    runs = bundle.get("runs", [])
    if not isinstance(runs, list) or len(runs) > 100:
        raise ValueError("Invalid evidence list.")
    records = [public_run(r) for r in runs]
    if case:
        save_case(case)
    for r in records:
        record = {"case_id": key, **r}
        save_json(vulcaris_home() / "community" / (digest(record) + ".json"), record)
    return {
        "case_id": key,
        "runnable": builtin
        or bool(case)
        or (vulcaris_home() / "cases" / (key + ".json")).exists(),
        "runs": len(records),
    }
