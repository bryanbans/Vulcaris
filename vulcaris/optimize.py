"""Local, bounded tuning trials for Studio. Never download or execute model output."""
import hashlib
import json
import math
import sqlite3
import threading
import time
import uuid
from statistics import median

from vulcaris import benchmark_history, update_check
from vulcaris.airlock import AIRLOCK
from vulcaris.calibrate import ResourceSampler, _stream_timed_turn
from vulcaris.engine import BenchEngine
from vulcaris.gguf import file_identity
from vulcaris.hardware import engine_hardware
from vulcaris.manifest import Recommendation, recommend_for_hardware
from vulcaris.models import load_manifest_raw
from vulcaris.benchmark_advice import explain_run
from vulcaris.planner import plan_execution, plan_with_profile
from vulcaris.setup_advice import explain_measured
from vulcaris.storage import vulcaris_home
from vulcaris.stability import duration_seconds, sustained

CHECKS = {
    "chat": [
        ("Reply with only the city. Nia lives in Lima. Sol lives in Riga. Where does Sol live?", "riga"),
        ("Return just the total in digits. I bought 3 packs of 4 pens and gave away 5 pens.", "7"),
    ],
    "coding": [
        ("Only print the output of this Python expression: sum(range(2, 9, 2))", "20"),
        ("Return only the output of Python print('abcdef'[1::2]) without quotes.", "bdf"),
    ],
}
CHECK_NAMES = {"chat": ("Fact lookup", "Arithmetic"), "coding": ("Python range", "String slicing")}
PROMPTS = {
    "chat": "Write a detailed walking itinerary for a rainy weekend in Edinburgh with indoor alternatives.",
    "coding": "Write a Python function that merges overlapping intervals. Include examples and explain complexity.",
}


def fingerprint(hw, model):
    identity = ("tuning-v2", hw.cpu_name, hw.cpu_cores, hw.gpu_name, hw.gpu_backend, hw.gpu_vram_gb,
                hw.ram_total_gb, hw.os_name, file_identity(hw.llama_server_path),
                file_identity(model.local_path), file_identity(model.local_mmproj_path))
    return hashlib.sha256(repr(identity).encode()).hexdigest()


def candidates(hw, model, reserve):
    cores = hw.cpu_physical_cores or max(1, hw.cpu_cores // 2)
    seen = set()
    for profile, limit, threads, extra in (
        ("quality", 8192, cores, 0), ("balanced", 4096, cores, 0),
        ("max_speed", 2048, max(1, cores * 3 // 4), 0),
        ("balanced", 4096, max(1, cores * 3 // 4), 0),
        ("balanced", 4096, cores, 0.75),
    ):
        ctx = min(limit, model.context_length)
        plan = plan_with_profile(model, hw, profile, context_length=ctx, reserve_gb=reserve + extra)
        if plan.ssd_mmap_gb or (extra and not hw.gpu_vram_gb):
            continue
        key = (ctx, plan.kv_quant, threads, plan.gpu_layers, plan.moe_offload_pattern)
        if key in seen:
            continue
        seen.add(key)
        yield dict(model_id=model.id, context_length=ctx, kv_quant=plan.kv_quant,
                   reserve_gb=reserve + extra, _threads=threads)


def _usable(row, task):
    """Reject failed or inconsistent evidence. Older reports may lack individual samples."""
    try:
        if (row.get("failure") or row.get("checks") != len(CHECKS[task])
                or any(not math.isfinite(row[k]) or row[k] <= 0 for k in ("speed", "first_ms"))
                or ("outcomes" in row and row["outcomes"] != dict.fromkeys(CHECK_NAMES[task], True))):
            return False
        if "min_available_gib" in row:
            free = row["min_available_gib"]
            if not math.isfinite(free) or free < 1.5:
                return False
        if "samples" in row:
            samples = row["samples"]
            if len(samples) != 3 or any(len(s) != 2 or not all(math.isfinite(v) and v > 0 for v in s)
                                        for s in samples):
                return False
            first, rate = map(median, zip(*samples))
            if first != row["first_ms"] or round(rate, 2) != row["speed"]:
                return False
        return True
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def _reply_range(row):
    times = [first + 80000 / speed for first, speed in row["samples"]]
    return min(times), max(times)


def choose(rows, task, *, prefer_fewer=True):
    passed = [i for i, row in enumerate(rows) if _usable(row, task)]
    if not passed:
        return {}

    def rate(i):
        return rows[i]["speed"]

    def quality(i):
        r = rows[i]
        return (r["settings"]["context_length"], r["settings"]["kv_quant"] == "f16", r["size"], rate(i))

    def balance(i):
        r = rows[i]
        return (min(1, r["settings"]["context_length"] / 4096)
                / (r["first_ms"] / 1000 + 80 / rate(i)))

    winners = {name: max(passed, key=score) for name, score in (
        ("Fastest", rate), ("Balanced", balance), ("Context & Precision", quality))}
    best = winners["Balanced"]
    leader = rows[best]
    if prefer_fewer and "samples" in leader:
        low, high = _reply_range(leader)
        for i in passed:
            row = rows[i]
            if ("samples" not in row or balance(best) > 1.02 * balance(i)
                    or row["settings"]["_threads"] >= rows[winners["Balanced"]]["settings"]["_threads"]
                    or dict(row["settings"], _threads=None) != dict(leader["settings"], _threads=None)
                    or any(row.get(k) != leader.get(k) for k in ("tier", "layers", "experts"))):
                continue
            a, b = _reply_range(row)
            if max(a, low) <= min(b, high):
                winners["Balanced"] = i
    return winners


def measure(worker, settings, task, cancel, *, repeats=3, on_step=None, duration_s=0, fixtures=None,
            timed_prompt=None, strict_output=False, execute_checks=False, workload=None):
    sampler = ResourceSampler()
    if duration_s:
        sampler.timeline = []
    sampler.start()
    try:
        start = time.monotonic()
        if cancel.is_set():
            raise InterruptedError()
        worker.launch(**settings)
        while worker.state.lifecycle == "loading" and time.monotonic() - start < 180:
            if cancel.wait(.2):
                raise InterruptedError()
        state = worker.state
        if state.lifecycle != "ready" or state.backend_mode != "llama-server" or state.oom_retries:
            raise ValueError(state.last_error or "Could not start with the requested settings.")
        load = round(time.monotonic() - start, 2)
        plan = state.active_plan
        if plan.kv_quant != settings["kv_quant"] or plan.ssd_mmap_gb:
            raise ValueError("Memory availability changed. Skipped this configuration.")

        events = []

        def turn(prompt, tokens):
            if cancel.is_set():
                raise InterruptedError()
            return _stream_timed_turn(worker, settings["model_id"], [{"role": "user", "content": prompt}],
                                      tokens, cancel=cancel, events=events, track_arrival=workload is not None,
                                      request_options={"temperature": 0, "seed": 7, "cache_prompt": False})

        def check_answers():
            outcomes = {}
            for label, (prompt, answer) in fixtures or zip(CHECK_NAMES[task], CHECKS[task]):
                executable = execute_checks and isinstance(answer, list)
                if executable:
                    from vulcaris import code_screen
                response, _, rate, _, _ = turn(prompt, code_screen.LIMIT if executable else 32)
                if duration_s and (not response.strip() or not rate or not math.isfinite(rate) or rate <= 0):
                    raise ValueError("The engine did not complete an accuracy check. No stability result saved.")
                if fixtures:
                    from vulcaris.screening import check_result
                    event = events[-1]
                    if executable:
                        event.update(code_screen.grade(response, answer, event["finish"]))
                        result = event["result"]
                    elif strict_output:
                        from vulcaris.screening import coding_result
                        result = coding_result(response, answer, event["finish"])
                    else:
                        result = check_result(response, answer, event["finish"])
                    outcomes[label] = result == "pass"
                    event.update(check=label, result=result, passed=outcomes[label])
                else:
                    outcomes[label] = response.strip(" \n\t.'\"" + chr(96)).lower() == answer
                if on_step and not duration_s:
                    on_step(len(outcomes), label)
            return outcomes

        outcomes = check_answers()
        stability = {}
        if workload is not None:
            samples, stability = workload(turn)
        elif duration_s:
            samples, stability = sustained(turn, PROMPTS[task], duration_s, sampler, on_step)
            if on_step:
                on_step(len(samples), "Repeating both checks")
            final = check_answers()
            stability.update(initial_checks=outcomes, final_checks=final)
            outcomes = {key: ok and final[key] for key, ok in outcomes.items()}
        else:
            samples = []
            for _ in range(repeats):
                answer, first, speed, _, _ = turn(timed_prompt or PROMPTS[task], 80)
                if not answer.strip() or not all(x and math.isfinite(x) and x > 0 for x in (speed, first)):
                    raise ValueError("No usable output or engine token timings.")
                samples.append((first, speed))
                if on_step:
                    on_step(len(outcomes) + len(samples), f"Reply {len(samples)} of {repeats} at {speed:.1f} tok/s")
        checks = sum(outcomes.values())
        first, speed = map(median, zip(*samples))
        from vulcaris.screening import launch_view
        return dict(events=events, launch=launch_view(state), speed=round(speed, 2), first_ms=first, load_s=load, samples=samples,
                    checks=checks, outcomes=outcomes, **stability, ram=sampler.peak_ram_used_gb or None,
                    min_available_gib=sampler.min_available_gib, vram=sampler.peak_vram_gb,
                    layers=plan.gpu_layers, tier=plan.tier_mode, experts=plan.moe_offload_pattern)
    finally:
        sampler.stop()
        worker.stop()


PRESETS = {"quality": "Context & Precision", "balanced": "Balanced", "max_speed": "Fastest"}


def recommendation(engine, task, kv_quant=None, reserve_gb=0.0, *,
                   input_tokens=None, output_tokens=None, model_id=None):
    """Use local evidence only for the workload and placement actually measured."""
    from vulcaris.routing import planning_hardware
    # Memory held by Vulcaris's own loaded model is available to whichever model is chosen next.
    hw = planning_hardware(engine_hardware(engine.hardware), getattr(engine, "state", None))
    models = engine.all_models()
    profile = engine.config.runtime_profile
    if model_id or input_tokens is not None or output_tokens is not None:
        if model_id:
            models = [m for m in models if m.id == model_id]
        return recommend_for_hardware(hw, task, kv_quant, models=models, runtime_profile=profile,
                                      reserve_gb=reserve_gb, explicit_model=bool(model_id),
                                      input_tokens=input_tokens, output_tokens=output_tokens)
    if task in CHECKS and kv_quant is None and hw.llama_server_path and profile in PRESETS:
        measured = _measured(hw, models, task, PRESETS[profile], reserve_gb)
        if measured:
            return measured
    return recommend_for_hardware(hw, task, kv_quant, models=models, runtime_profile=profile,
                                  reserve_gb=reserve_gb)


def _read_presets(path):
    data = json.loads(path.read_text("utf8"))
    winners = data["winners"]
    if "Best Quality" in winners:
        winners.setdefault("Context & Precision", winners.pop("Best Quality"))
    return data


def _measured(hw, models, task, choice, reserve, report=None):
    try:
        report = report or _read_presets(vulcaris_home() / f"optimization-{task}.json")
        index = report["winners"][choice]
        if type(index) is not int or index < 0:
            return None
        row = report["rows"][index]
        settings = row["settings"]
        model = next(m for m in models if m.id == settings["model_id"] and m.local_path
                     and task in m.capabilities)
        if (report["task"] != task or row["stamp"] != fingerprint(hw, model)
                or not _usable(row, task)
                or settings["reserve_gb"] < reserve or not 0 <= reserve <= 1024
                or type(settings["_threads"]) is not int or not 1 <= settings["_threads"] <= hw.cpu_cores
                or type(settings["context_length"]) is not int
                or not 1 <= settings["context_length"] <= model.context_length
                or settings["kv_quant"] not in ("f16", "q8_0", "q4_0")
                or not all(math.isfinite(v) and v > 0 for v in (row["speed"], row["first_ms"]))):
            return None
        plan = plan_execution(model, hw, context_length=settings["context_length"],
                              kv_quant=settings["kv_quant"], reserve_gb=settings["reserve_gb"])
        if (plan.ssd_mmap_gb or plan.tier_mode != row["tier"] or plan.gpu_layers != row["layers"]
                or plan.moe_offload_pattern != row["experts"] or plan.kv_quant != settings["kv_quant"]):
            return None
        args = plan.llama_server_args
        args[args.index("-t") + 1] = str(settings["_threads"])
        evidence = dict(preset=choice, timestamp=int(report["timestamp"]), speed=row["speed"],
                        first_ms=row["first_ms"], checks=row["checks"], threads=settings["_threads"])
        note = " Only a short screen is available."
        if "samples" in row:
            low, high = _reply_range(row)
            evidence.update(reply_range_ms=[round(low, 1), round(high, 1)], sample_count=3)
            note = (f" Three replies in one launch suggest {low:.0f}–{high:.0f} ms for 80 tokens."
                    " Repeat across launches before treating this as a speed advantage.")
            if choice == "Balanced":
                leader = choose(report["rows"], task, prefer_fewer=False)["Balanced"]
                if leader != index and choose(report["rows"], task)["Balanced"] == index:
                    note += (" Balanced chose fewer threads because the ranges overlapped and estimated"
                             " reply times were within 2%.")
        return Recommendation(
            workload=task, schema_version=str(load_manifest_raw().get("schema_version", "1.0.0")),
            model=model.to_dict(), plan=plan.to_dict(), support_tier=model.support.get(hw.gpu_backend, "experimental"),
            download_gb=0, scratch_gb=0, total_disk_needed_gb=0, installed=True, can_start=True,
            measurement=evidence,
            explanation=explain_measured(hw, model, plan, choice, task),
            rationale=f"{choice} for {task} on this PC. Passed both short checks and measured "
                      f"{row['speed']:.1f} tok/s with {row['first_ms']:.1f} ms to first token "
                      f"using {settings['_threads']} threads.{note}",
        )
    except (OSError, ValueError, TypeError, KeyError, IndexError, StopIteration, OverflowError, AttributeError):
        return None


class Optimizer:
    def __init__(self, engine, lock):
        self.engine = engine
        self.lock = lock
        self.cancel = threading.Event()
        self.state = {"running": False}
        self.native_history = {}
        self.screens = {}
        self.screen_session = uuid.uuid4().hex
        self.native_findings = {}
        self.update_comparisons = {}
        self.baseline_stamps = {}
        self.native_status = {}
        self.worker = None

    def path(self, task):
        return vulcaris_home() / f"optimization-{task}.json"

    def saved(self, task):
        try:
            data = _read_presets(self.path(task))
            models = {m.id: m for m in self.engine.all_models() if m.local_path}
            for i in data["winners"].values():
                row = data["rows"][i]
                model = models[row["settings"]["model_id"]]
                if row["stamp"] != fingerprint(engine_hardware(self.engine.hardware), model):
                    return None
            return data
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            return None

    def reviewed_presets(self, task):
        saved = self.saved(task)
        if not saved:
            return None
        from vulcaris.screening import CODING, WORKLOAD

        for i in set(saved["winners"].values()):
            row = saved["rows"][i]
            model_id = row["settings"]["model_id"]
            key = model_id, AIRLOCK.ephemeral_mode
            if key not in self.screens and not key[1]:
                self.screens[key] = benchmark_history.latest_screen(vulcaris_home(), model_id)
            screen = self.screens.get(key) or {}
            tuning = screen.get("protocol", {}).get("tuning")
            if (tuning and tuning["timestamp"] == saved["timestamp"]
                    and screen["workload"] == (CODING if task == "coding" else WORKLOAD)
                    and screen["requested"] == row["settings"]):
                row["validation"] = dict(passed=screen["candidate"]["passed"], stock=screen["stock"]["passed"],
                                         missed=screen["candidate"]["missed"], recorded=screen["recorded"])
        return saved

    def start_preset(self, hw, report, choice):
        from pathlib import Path
        from vulcaris.downloader import verify_sha256
        from vulcaris.models import get_model

        task = report["task"]
        models = self.engine.all_models()
        rec = _measured(engine_hardware(hw), models, task, choice, 0, report)
        if not rec:
            raise ValueError("Recheck memory and passing settings in Optimize My PC.")
        row = report["rows"][report["winners"][choice]]
        settings = row["settings"]
        spec = get_model(settings["model_id"])
        verified = row.get("launch") and spec and spec.sha256 and not spec.mmproj_filename
        if verified and row.get("outcomes") != dict.fromkeys(CHECK_NAMES[task], True):
            raise ValueError("Missing screening checks. Run Optimize My PC again.")
        if verified and not verify_sha256(Path(rec.model["local_path"]), spec.sha256):
            raise ValueError("Model checksum changed. Reinstall the catalog file.")
        status = self.engine.launch(**{k: settings[k] for k in (
            "model_id", "context_length", "kv_quant", "reserve_gb", "_threads")}, _remember=True)
        if not verified:
            return status
        status = self.check_launch(spec.id, row["launch"])
        if not AIRLOCK.ephemeral_mode:
            snapshot = {k: row[k] for k in ("settings", "stamp", "speed", "first_ms", "tier", "layers",
                                             "experts", "checks", "outcomes", "launch")}
            benchmark_history.verified_plans(vulcaris_home(), dict(task=task, choice=choice, row=snapshot))
        return status

    def check_launch(self, model_id, expected):
        from vulcaris.screening import launch_view

        deadline = time.monotonic() + 180
        while self.engine.state.lifecycle == "loading" and time.monotonic() < deadline:
            time.sleep(.2)
        status = self.engine.status()
        state = self.engine.state
        if (state.lifecycle != "ready" or state.active_model.id != model_id or launch_view(state) != expected):
            raise ValueError("Launch did not match this run. Check active settings or restore another run.")
        return status

    def restore_run(self, run_id, hardware):
        from vulcaris.models import get_model

        if AIRLOCK.ephemeral_mode:
            raise ValueError("History is off in Private Session.")
        run = benchmark_history.get_entry(vulcaris_home(), run_id)
        hw = engine_hardware(hardware)
        spec = get_model(run["model_id"])
        model = next((m for m in self.engine.all_models() if m.id == run["model_id"] and m.local_path), None)
        if (not model or not spec or not spec.sha256 or spec.sha256 != run["sha256"]
                or not hw.llama_server_path or fingerprint(hw, model) != run["stamp"]):
            raise ValueError("The hardware, engine or model file changed. Benchmark this setup again.")
        context, threads, cache = run["context_length"], run["threads"], run["kv_quant"]
        reserve = run.get("reserve_gib", 0)
        if run["kind"] == "sustained_chat_benchmark":
            expected = dict.fromkeys(CHECK_NAMES["chat"], True)
            if (not duration_seconds(run.get("duration_s")) or run.get("initial_checks") != expected
                    or run.get("final_checks") != expected):
                raise ValueError("Choose a sustained run that passed both checks at the start and end.")
        kinds = ("native_chat_benchmark", "tuned_chat_benchmark", "sustained_chat_benchmark")
        if (run["version"] != 1 or run["kind"] not in kinds
                or run["chat_checks_passed"] != 2 or run["chat_checks_total"] != 2
                or type(context) is not int or not 512 <= context <= model.context_length
                or type(threads) is not int or not 1 <= threads <= hw.cpu_cores
                or cache not in ("f16", "q8_0", "q4_0")
                or type(reserve) not in (int, float) or not 0 <= reserve <= 1024):
            raise ValueError("Choose a valid run that passed both chat checks.")
        plan = plan_execution(model, hw, context_length=context, kv_quant=cache, reserve_gb=reserve)
        if (plan.ssd_mmap_gb or plan.tier_mode == "insufficient" or plan.tier_mode != run["placement"]
                or plan.gpu_layers != run["gpu_layers"] or plan.kv_quant != cache
                or hw.gpu_backend != run["planned_backend"]):
            raise ValueError("Memory or model placement changed. Free memory or run a new benchmark.")
        evidence = run.get("evidence")
        if evidence:
            if evidence.get("schema") != 1 or evidence.get("outcome") != "passed" or not evidence.get("launch"):
                raise ValueError("Invalid launch evidence. Run the benchmark again.")
            from pathlib import Path
            from vulcaris.downloader import verify_sha256
            if not verify_sha256(Path(model.local_path), spec.sha256):
                raise ValueError("Model checksum changed. Reinstall the catalog file.")
        status = self.engine.launch(model.id, context_length=context, kv_quant=cache,
                                    reserve_gb=reserve, _threads=threads, _remember=True)
        return self.check_launch(model.id, evidence["launch"]) if evidence else status

    def action(self, payload):
        task = payload.get("task", "chat")
        if task not in ("chat", "coding"):
            raise ValueError("Choose chat or coding.")
        action = payload.get("action")
        if action == "history":
            if AIRLOCK.ephemeral_mode:
                return dict(private=True, runs=[])
            plans = benchmark_history.verified_plans(vulcaris_home())
            return dict(private=False, runs=benchmark_history.entries(vulcaris_home()),
                        plans=[dict(id=p["id"], choice=p["choice"], task=p["task"],
                                    settings=p["row"]["settings"]) for p in plans])
        duration = duration_seconds(payload.get("duration_s", 0))
        if action == "native_status":
            state = self.state
            active = state.get("native") and state["running"]
            model_id = state["model_id"] if active else payload.get("model_id")
            if not isinstance(model_id, str):
                raise ValueError("Choose a model.")
            if active:
                duration = state["duration_s"]
            key = (model_id, duration)
            status = state if active else self.native_status
            screen_key = (model_id, AIRLOCK.ephemeral_mode)
            if not active and not duration and screen_key not in self.screens and not AIRLOCK.ephemeral_mode:
                self.screens[screen_key] = benchmark_history.latest_screen(vulcaris_home(), model_id)
            elapsed = int(time.monotonic() - state["timed_start"]) if active and "timed_start" in state else 0
            return dict(running=bool(active), tuning=state["running"] and not active,
                        model_id=model_id, duration_s=duration, elapsed_s=elapsed,
                        phase=status.get("phase") if status.get("key") == key else None,
                        screen=self.screens.get(screen_key) if not active and not duration else None,
                        findings=self.native_findings.get(key, []),
                        update_check=self.update_comparisons.get(key),
                        update_pending=None if active else self.update_pending(model_id, duration),
                        completed=status.get("completed", 0), history=self.native_history.get(key, []))
        if action == "native_cancel":
            if self.state.get("native") and self.state["running"]:
                self.cancel.set()
            return self.action({**payload, "action": "native_status"})
        if action == "status":
            if self.state["running"]:
                return self.state
            saved = self.reviewed_presets(task)
            if self.state.get("task") == task and not self.state.get("winners"):
                return {**self.state, "previous": bool(saved)}
            return saved or {"running": False}
        if action == "previous":
            return self.reviewed_presets(task) or {"running": False}
        if action == "cancel":
            if not self.state.get("native"):
                self.cancel.set()
            return self.state
        if not self.lock.acquire(False):
            raise ValueError("Another benchmark is running.")
        started = False
        try:
            if self.engine.api_activity.active or self.engine._ocr_lock.locked():
                raise ValueError("Finish the current request before tuning.")
            hw = self.engine.refresh_hardware()
            if action == "restore_preset":
                if AIRLOCK.ephemeral_mode:
                    raise ValueError("History is off in Private Session.")
                plans = benchmark_history.verified_plans(vulcaris_home())
                prior = next((p for p in plans if p["id"] == payload.get("plan_id")), None)
                if not prior:
                    raise ValueError("Refresh history and choose a saved preset.")
                report = dict(task=prior["task"], timestamp=0, rows=[prior["row"]], winners={prior["choice"]: 0})
                return self.start_preset(hw, report, prior["choice"])
            if action == "apply" and "run_id" in payload:
                return self.restore_run(payload["run_id"], hw)
            if action == "native":
                from vulcaris.models import get_model
                model_id = payload.get("model_id")
                spec = get_model(model_id)
                # Image models may run a plain baseline, with their projector, but no comparisons.
                plain = payload.get("preset") is None and payload.get("paired") is not True
                if (not spec or not spec.sha256 or (spec.mmproj_filename and not plain) or "chat" not in spec.capabilities
                        or not any(m.id == model_id and m.local_path for m in self.engine.all_models())):
                    raise ValueError("Install a verified catalog text model first." if not spec or not spec.mmproj_filename
                                     else "Comparisons use text models. Run a baseline for this image model instead.")
                if not hw.llama_server_path:
                    raise ValueError("Set up the local engine first.")
                key = (model_id, duration)
                target = payload.get("preset")
                paired = payload.get("paired") is True
                if paired and duration:
                    raise ValueError("Use a quick test for placement screening.")
                if target is not None:
                    if not isinstance(target, dict) or target.get("task") not in ("chat", "coding") or (
                            target.get("choice") not in ("Balanced", "Fastest", "Context & Precision")):
                        raise ValueError("Choose a measured preset from Optimize My PC.")
                    saved = self.saved(target["task"])
                    winner = saved and saved["winners"].get(target["choice"])
                    if (type(winner) is not int or winner < 0 or not saved.get("timestamp")
                            or target.get("timestamp") != saved["timestamp"]
                            or saved["rows"][winner]["settings"]["model_id"] != model_id):
                        raise ValueError("Preset changed. Select it again in Optimize My PC.")
                    if not paired and saved["rows"][winner]["stamp"] != self.baseline_stamps.get(key):
                        raise ValueError("Run a new baseline on this PC first.")
                self.cancel.clear()
                self.state = dict(native=True, running=True, task="chat", rows=[], model_id=model_id,
                                  phase="Preparing this PC", completed=0, duration_s=duration, key=key)
                threading.Thread(target=self.run_native, args=(model_id, target, AIRLOCK.ephemeral_mode, duration, paired), daemon=True).start()
                started = True
                return self.action({**payload, "action": "native_status"})
            if action == "apply" and "recommendation" in payload:
                rec = recommendation(self.engine, task, reserve_gb=float(payload.get("reserve_gb", 0)))
                if (not rec.measurement or rec.measurement != payload["recommendation"]
                        or rec.model["id"] != payload.get("model_id")):
                    raise ValueError("The measured setup has changed. Check the refreshed recommendation.")
                saved = self.saved(task)
                if saved and saved["rows"][saved["winners"][rec.measurement["preset"]]].get("launch"):
                    return self.start_preset(hw, saved, rec.measurement["preset"])
                return self.engine.launch(rec.model["id"], context_length=rec.plan["recommended_context"],
                                          kv_quant=rec.plan["kv_quant"], reserve_gb=rec.plan["reserve_gb"],
                                          _threads=rec.measurement["threads"])
            if action == "apply":
                saved = self.saved(task)
                choice = str(payload.get("choice"))
                if not saved or choice not in saved["winners"]:
                    raise ValueError("Hardware, model or engine changed. Run the comparison again.")
                return self.start_preset(hw, saved, choice)
            if action != "start" or not hw.llama_server_path:
                raise ValueError("Install the local llama.cpp engine first.")
            reserve = float(payload.get("reserve_gb", 0))
            if not 0 <= reserve <= 1023:
                raise ValueError("Invalid GPU reserve.")
            models = [m for m in self.engine.all_models(task) if m.local_path and
                      (not m.mmproj_filename or m.local_mmproj_path)]
            ids = payload.get("models")
            if ids:
                if not isinstance(ids, list) or len(ids) > 2:
                    raise ValueError("Choose up to two installed models.")
                models = [m for m in models if m.id in ids]
            if not models:
                raise ValueError("Install a compatible model in Models first.")
            self.cancel.clear()
            self.state = dict(task=task, running=True, phase="Checking available memory", rows=[])
            threading.Thread(target=self.run, args=(task, models, reserve), daemon=True).start()
            started = True
            return self.state
        finally:
            if not started:
                self.lock.release()

    def update_pending(self, model_id, duration):
        """This model's quick or timed baseline, when it was last measured on another version or engine."""
        if AIRLOCK.ephemeral_mode:
            return None
        try:
            runs = benchmark_history.entries(vulcaris_home())
        except (OSError, sqlite3.Error, ValueError):
            return None
        hw = self.engine.hardware
        build = benchmark_history.engine_build(hw.llama_server_path)
        from vulcaris import __version__
        return next((p for p in update_check.pending(runs, __version__, build, benchmark_history.machine_id(hw))
                     if p["model_id"] == model_id and (p["duration_s"] or 0) == (duration or 0) and not p["preset"]),
                    None)

    def run_native(self, model_id, target, private, duration, paired=False):
        key = (model_id, duration)
        from vulcaris.community_bench import benchmark

        def progress(phase):
            if self.cancel.is_set():
                raise InterruptedError()
            self.state = {**self.state, "phase": phase}

        def step(count, phase):
            progress(phase)
            if duration and count == 0:
                self.state = {**self.state, "timed_start": time.monotonic()}
            self.state = {**self.state, "completed": count}

        message = "Benchmark interrupted."
        try:
            if self.cancel.is_set():
                raise InterruptedError()
            self.engine.stop()
            self.worker = BenchEngine(config=self.engine.config)
            hw = engine_hardware(self.worker.hardware)
            model = next(m for m in self.worker.all_models() if m.id == model_id and m.local_path)
            stamp = fingerprint(hw, model)
            preset = None
            if target:
                preset = _measured(hw, [model], target["task"], target["choice"], 0)
                if (not preset or preset.measurement["timestamp"] != target["timestamp"]
                        or (not paired and stamp != self.baseline_stamps.get(key))):
                    raise ValueError("Preset or placement changed. Run Optimize My PC again.")
            if paired:
                screen = {}
                try:
                    benchmark(self.engine.config, model_id, 2048, "f16", progress,
                              worker=self.worker, cancel=self.cancel, comparison=screen, preset=preset,
                              task=target["task"] if target else "chat",
                              candidate=next(k for k, v in PRESETS.items() if v == target["choice"]) if target else "default")
                    self.screens[model_id, private or AIRLOCK.ephemeral_mode] = screen
                    message = "Placement screening complete. No preset applied."
                finally:
                    if screen and not private and not AIRLOCK.ephemeral_mode:
                        try:
                            home = vulcaris_home()
                            benchmark_history.save_screen(home, dict(screen, stamp=stamp, session=self.screen_session))
                            self.screens[model_id, False] = benchmark_history.latest_screen(home, model_id)
                        except (OSError, sqlite3.Error, ValueError):
                            message = "Screening complete. Could not save local history."
                return
            evidence = {}
            report = benchmark(self.engine.config, model_id, 2048, "f16", progress,
                               worker=self.worker, cancel=self.cancel, on_step=step, preset=preset,
                               duration_s=duration, evidence=evidence)
            if self.cancel.is_set():
                raise InterruptedError()
            history = self.native_history.get(key, [])
            if self.baseline_stamps.get(key) != stamp:
                history = []
            # A retest always references the latest fixed baseline, even after several retests.
            baseline = history[-1:] if history and history[0].get("preset") else history[:1]
            findings = explain_run(report, self.worker.hardware, baseline[0] if baseline else None)
            self.native_findings[key] = findings
            self.native_history[key] = [report] + baseline
            self.baseline_stamps[key] = stamp
            message = "Benchmark complete. Saved to local history."
            if private or AIRLOCK.ephemeral_mode:
                message = "Benchmark complete. Private runs stay out of history."
            else:
                try:
                    home = vulcaris_home()
                    benchmark_history.record(home, dict(report, evidence=evidence) if evidence else report, stamp, hw)
                    runs = benchmark_history.entries(home)
                    earlier = update_check.baseline_for(runs, runs[0]) if runs else None
                    self.update_comparisons[key] = update_check.compare(runs[0], earlier) if earlier else None
                except (OSError, sqlite3.Error, ValueError):
                    message = "Benchmark complete. Could not save history. Save a JSON copy before closing."
        except InterruptedError:
            message = "Stopped. Previous results are unchanged."
        except Exception as exc:
            message = str(exc) or "Benchmark failed. Check the engine and retry."
        finally:
            self.worker = None
            self.native_status = dict(key=key, phase=message)
            self.state = {"running": False}
            self.lock.release()

    def run(self, task, models, reserve):
        rows = []
        try:
            if self.cancel.is_set():
                raise InterruptedError()
            self.engine.stop()
            worker = self.worker = BenchEngine(config=self.engine.config)
            hw = engine_hardware(worker.hardware)
            trials = []
            for _ in range(min(2, len(models))):
                try:
                    rec = recommend_for_hardware(hw, task, models=models, reserve_gb=reserve)
                    model = next(m for m in models if m.id == rec.model["id"])
                except ValueError:
                    # The default quality recommendation excludes some low-bit files.
                    model = min(models, key=lambda m: m.size_gb)
                models.remove(model)
                trials.extend((model, cfg) for cfg in candidates(hw, model, reserve))
            if not trials:
                raise ValueError("No configuration fits without disk spill. Free memory or choose a smaller model.")
            for index, (model, settings) in enumerate(trials, 1):
                if self.cancel.is_set():
                    raise InterruptedError()
                self.state = dict(task=task, running=True, phase=model.name, index=index,
                                  total=len(trials), rows=rows.copy(), settings=settings)
                row = dict(name=model.name, size=model.size_gb, quant=model.quantization, settings=settings)
                try:
                    row["stamp"] = fingerprint(hw, model)
                    row.update(measure(worker, settings, task, self.cancel))
                except InterruptedError:
                    raise
                except Exception as exc:
                    row["failure"] = str(exc)[:240] or "Trial failed."
                rows.append(row)
            if self.cancel.is_set():
                raise InterruptedError()
            result = dict(task=task, running=False, rows=rows, winners=choose(rows, task), timestamp=int(time.time()))
            if result["winners"]:
                path = self.path(task)
                temp = path.with_suffix(".tmp")
                temp.write_text(json.dumps(result, allow_nan=False), "utf8")
                temp.replace(path)
            self.state = result
        except InterruptedError:
            self.state = dict(task=task, running=False, message="Stopped. Previous presets are unchanged.")
        except Exception as exc:
            self.state = dict(task=task, running=False, message=str(exc))
        finally:
            self.worker = None
            self.lock.release()
