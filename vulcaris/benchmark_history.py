"""Bounded, local-only Studio measurements. Never store prompts or inference output."""
import hashlib
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from vulcaris import __version__

LIMIT = 100
FIELDS = (
    "kind", "version", "model_id", "sha256", "planned_backend", "threads", "context_length",
    "kv_quant", "gpu_layers", "placement", "load_s", "first_token_ms", "decode_tok_s",
    "peak_system_ram_gib", "peak_system_vram_gib", "chat_checks_passed", "chat_checks_total",
    "preset", "reserve_gib", "tuning_task", "duration_s", "elapsed_s", "replies", "phases",
    "initial_checks", "final_checks", "evidence",
)


def engine_build(binary):
    try:
        from vulcaris.hardware import engine_receipt
        receipt = engine_receipt(Path(binary).parent)
        version = json.loads(receipt.read_text("utf8"))["version"]
        match = (re.search(r"\bbuild\s+(\d+)\b", version, re.I)
                 or re.search(r"version:\s*b?(\d+)\b(?!\.)", version, re.I))
        return "b" + match[1] if match else None
    except (OSError, TypeError, KeyError, ValueError):
        return None


def _open(home):
    db = sqlite3.connect(home / "benchmark-history.sqlite3", timeout=2)
    db.execute("CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)")
    return db


def machine_id(hw):
    machine = (hw.cpu_name, hw.cpu_cores, hw.gpu_name, hw.gpu_backend, hw.gpu_vram_gb, hw.ram_total_gb)
    return hashlib.sha256(repr(machine).encode()).hexdigest()


def record(home, report, stamp, hw):
    data = {key: report[key] for key in FIELDS if key in report}
    data.update(stamp=stamp, recorded=int(time.time()), app=__version__, build=engine_build(hw.llama_server_path),
                machine=machine_id(hw))
    with closing(_open(home)) as db, db:
        db.execute("INSERT INTO runs(data) VALUES (?)", (json.dumps(data, allow_nan=False),))
        db.execute("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT ?)", (LIMIT,))


def verified_plans(home, plan=None):
    """Keep the two most recent distinct, successfully started presets across restarts."""
    with closing(_open(home)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS verified (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)")
        if plan is not None:
            data = json.dumps(plan, sort_keys=True, allow_nan=False)
            for key, previous in db.execute("SELECT id,data FROM verified").fetchall():
                if json.loads(previous)["row"]["settings"] == plan["row"]["settings"]:
                    db.execute("DELETE FROM verified WHERE id=?", (key,))
            db.execute("INSERT INTO verified(data) VALUES (?)", (data,))
            db.execute("DELETE FROM verified WHERE id NOT IN (SELECT id FROM verified ORDER BY id DESC LIMIT 2)")
        return [dict(json.loads(data), id=i) for i, data in db.execute("SELECT id,data FROM verified ORDER BY id DESC")]


def save_screen(home, screen):
    with closing(_open(home)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS screens (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        db.execute("INSERT INTO screens(data) VALUES (?)", (json.dumps(screen, allow_nan=False),))
        db.execute("DELETE FROM screens WHERE id NOT IN (SELECT id FROM screens ORDER BY id DESC LIMIT ?)", (LIMIT,))


def latest_screen(home, model_id):
    if not (home / "benchmark-history.sqlite3").exists():
        return None
    with closing(_open(home)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='screens'").fetchone():
            return None
        from vulcaris.screening import session_summary

        records = [json.loads(data) for (data,) in db.execute("SELECT data FROM screens ORDER BY id DESC")]
        for screen in records:
            if (screen.get("schema") == 1 and screen.get("outcome") == "complete"
                    and screen["requested"]["model_id"] == model_id):
                summary = session_summary(screen, records)
                if summary:
                    screen["history"] = summary
                screen.pop("stamp", None)
                screen.pop("session", None)
                return screen
    return None


def entries(home):
    with closing(_open(home)) as db:
        runs = []
        for run_id, data in db.execute("SELECT id,data FROM runs ORDER BY id DESC LIMIT ?", (LIMIT,)):
            run = dict(json.loads(data), id=run_id)
            if "evidence" in run:
                run["evidence"].pop("events", None)
            runs.append(run)
        return runs


def get_entry(home, run_id):
    if type(run_id) is not int or not 0 < run_id < 2**63:
        raise ValueError("Select a saved benchmark.")
    with closing(_open(home)) as db:
        row = db.execute("SELECT data FROM runs WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise ValueError("This run is no longer in history. Refresh history and try again.")
    return json.loads(row[0])
