"""Command-line interface for Vulcaris."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from vulcaris import active_settings
from vulcaris import __version__
from vulcaris.bench import build_redacted_diagnostics, run_benchmark
from vulcaris.calibrate import calibrate_model
from vulcaris.downloader import check_disk_space, download_file, hf_resolve_url, model_artifacts
from vulcaris.engine import BenchEngine, build_integration_snippets
from vulcaris.cases import (
    digest,
    export_bundle,
    get_case,
    import_bundle,
    read_records,
    save_case,
    summarize_case_comparison,
)
from vulcaris.eval_coding import (
    TASKS_BY_ID,
    classify_coding_report,
    dry_run_personal_coding_case,
    is_coding_report,
    list_eval_reports,
    recommend_coding_setup,
    run_coding_eval,
    run_personal_coding_case,
    summarize_coding_comparison,
)
from vulcaris.storage import vulcaris_home
from vulcaris.eval_vision import TIMES, run_vision_eval
from vulcaris.finder import query_hardware_finder
from vulcaris.gguf import inspect_gguf
from vulcaris.hardware import detect_hardware
from vulcaris.optimize import recommendation
from vulcaris.models import load_catalog, model_from_gguf
from vulcaris.planner import plan_execution
from vulcaris.setup_engine import bootstrap_llama_server
from vulcaris.storage import load_config
from vulcaris.tool_suite import DEFAULT_REPEATS, run_tool_suite
from vulcaris.verify_tools import verify_external_coding_workflows


def _cmd_hardware(_args: argparse.Namespace) -> int:
    cfg = load_config()
    hw = detect_hardware(cfg.models_dir)
    print("Vulcaris Hardware Profile")
    print("=" * 48)
    print(f"OS:           {hw.os_name}")
    if hw.cpu_physical_cores and hw.cpu_physical_cores != hw.cpu_cores:
        cpu_detail = f"{hw.cpu_physical_cores} physical / {hw.cpu_cores} logical cores"
    else:
        cpu_detail = f"{hw.cpu_cores} cores"
    print(f"CPU:          {hw.cpu_name} ({cpu_detail})")
    print(f"System RAM:   {hw.ram_available_gb:.1f} GB available / {hw.ram_total_gb:.1f} GB total")
    if hw.gpus:
        for g in hw.gpus:
            print(f"GPU [{g.index}]:      {g.name} — {g.vram_free_gb:.1f}/{g.vram_total_gb:.1f} GB VRAM ({g.backend})")
    else:
        print(f"GPU:          {hw.gpu_name}")
    print(f"SSD Free:     {hw.disk_free_gb:.1f} GB ({hw.disk_path})")
    print(f"Models Dir:   {cfg.models_dir}")
    print(f"llama-server: {hw.llama_server_path or 'Not found (run `vulcaris setup`; Demo Mode active)'}")
    return 0


def _print_acceleration(rows: list[dict], not_checked: list[str]) -> None:
    labels = {"verified": "Verified on this PC", "partial": "Partly on the GPU", "failed": "Failed"}
    for row in rows:
        speed = (f"prompt {row['prompt_tok_s']} tok/s, generation {row['generation_tok_s']} tok/s"
                 if row.get("generation_tok_s") else "no speed")
        print(f"{labels[row['status']]:<20} {row.get('device_name')} ({row.get('device')}, {row.get('engine')} engine "
              f"{row.get('engine_build') or 'unknown build'}): {speed}")
        print(f"{'':<21}{row.get('reason')}{' ' + row['advice'] if row.get('advice') else ''}")
    for name in not_checked:
        print(f"{'Experimental':<20} {name}: not checked on this PC")


def _cmd_acceleration(args: argparse.Namespace) -> int:
    from vulcaris import acceleration
    from vulcaris.setup_engine import install_extra_engine

    hw = detect_hardware()
    if args.install:
        if load_config().airlock_locked:
            print("Blocked by Offline Lock. Turn it off in Studio before downloading an engine.", file=sys.stderr)
            return 1
        try:
            res = install_extra_engine(args.install, dry_run=args.dry_run)
        except Exception as exc:
            print(f"Engine install failed: {exc}", file=sys.stderr)
            return 1
        asset = res["asset"]
        print(f"{'Would install' if res['dry_run'] else 'Installed'} {asset['asset_name']} ({asset['size_mb']} MB, "
              f"SHA-256 {asset['sha256']}) to {res.get('dest_dir') or res['llama_server_path']}")
        if res["dry_run"]:
            return 0
    if args.check:
        model = Path(args.model) if args.model else acceleration.default_model(
            load_config().models_dir, None)
        if not model or not model.is_file():
            print("Choose a GGUF with --model. No installed model was found.", file=sys.stderr)
            return 1
        print(f"Checking each device with {model.name}. Each check loads the model once.")
        acceleration.check_all(hw.llama_server_path, model, progress=print)
    result = acceleration.summary([g.name for g in hw.gpus] + _other_adapters())
    if not result["results"] and not result["not_checked"]:
        print("No acceleration results yet. Run `vulcaris acceleration --check`.")
    _print_acceleration(result["results"], result["not_checked"])
    return 0


def _other_adapters() -> list[str]:
    """Display adapters Windows lists that Vulcaris's GPU detection leaves out, such as integrated graphics."""
    from vulcaris.acceleration import driver_versions

    return [name for name in driver_versions() if "basic display" not in name.lower()]


def _cmd_setup(args: argparse.Namespace) -> int:
    if load_config().airlock_locked:
        print("Setup blocked by Offline Lock. Turn it off in Studio before checking engine downloads.", file=sys.stderr)
        return 1
    print("Resolving matching official llama.cpp release for this machine...")
    try:
        res = bootstrap_llama_server(backend_override=args.backend, dry_run=args.dry_run)
    except Exception as exc:
        print(f"Setup failed: {exc}", file=sys.stderr)
        return 1
    asset = res["asset"]
    print(f"Release:  {asset['tag']}")
    print(f"Asset:    {asset['asset_name']} ({asset['size_mb']} MB, backend={asset['backend']})")
    if res["dry_run"]:
        print(f"Dry run — would install to: {res['dest_dir']}")
        print(f"URL: {asset['download_url']}")
        return 0
    print(f"Installed: {res['llama_server_path']}")
    if res.get("version_output"):
        print(f"Verified:  {res['version_output']}")
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    eng = BenchEngine()
    hw = eng.hardware
    models = eng.all_models(args.capability)
    print(f"Vulcaris Models (matched to {hw.gpu_vram_gb:.1f}GB VRAM / {hw.ram_total_gb:.1f}GB RAM)")
    print("-" * 102)
    print(f"{'MODEL ID':<28} {'CAPS':<18} {'SIZE':>7}  {'LOCAL':<6} {'FIT':<25} {'SPEED'}")
    print("-" * 102)
    for m in models:
        plan = plan_execution(m, hw, context_length=args.context, kv_quant=args.kv_quant)
        caps = ",".join(m.capabilities)
        local_flag = "yes" if m.local_path else "no"
        print(
            f"{m.id:<28} {caps:<18} {m.size_gb:>5.1f}GB  "
            f"{local_flag:<6} {plan.fit_label:<25} {plan.estimated_speed}"
        )
        if m.local_path:
            from vulcaris.provenance import describe

            print(f"{'':<4}{describe(m.provenance)}")
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    from vulcaris.gguf_check import check_gguf

    report = check_gguf(
        args.gguf_path, detect_hardware(), mmproj_path=args.mmproj,
        runtime_profile=load_config().runtime_profile, context_length=args.context,
    )
    if args.json:
        print(json.dumps(report, indent=2))
        return 0 if report["can_launch"] else 2
    model = report.get("model") or {}
    print(f"GGUF check: {report['filename']}")
    print("=" * 64)
    if model:
        print(f"Model:        {model['name']}")
        print(f"Architecture: {model['architecture']} | Quantization: {model['quantization']} | "
              f"Size: {model['size_gb']:.2f} GB" + (f" in {model['parts']} parts" if model.get("parts", 1) > 1 else ""))
        print(f"Context:      {model['context_length']:,} tokens trained")
    marks = {"pass": "OK  ", "warn": "WARN", "fail": "FAIL"}
    for check in report["checks"]:
        print(f"[{marks[check['status']]}] {check['title']}")
        if check["status"] != "pass" or args.verbose:
            print(f"       {check['detail']}")
        if check.get("next_step") and check["status"] != "pass":
            print(f"       Next step: {check['next_step']}")
    plan = report.get("plan")
    if plan:
        print(f"Plan:         {plan['fit_label']} | GPU {plan['vram_allocated_gb']:.1f} GB · RAM "
              f"{plan['ram_allocated_gb']:.1f} GB · SSD {plan['ssd_mmap_gb']:.1f} GB · "
              f"{plan['recommended_context']:,}-token context")
    print("-" * 64)
    print(report["summary"])
    return 0 if report["can_launch"] else 2


def _cmd_lookup(args: argparse.Namespace) -> int:
    from vulcaris.benchmark_lookup import WORKLOADS, query
    from vulcaris.storage import evals_dir

    try:
        result = query({
            "gpu": args.gpu, "vram": args.vram, "os": args.os, "model": args.model, "context": args.context,
            "workload": args.workload, "completed": args.completed, "latest": not args.all_runs,
        }, local_dir=evals_dir())
    except ValueError as exc:
        print(f"Lookup: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    rows = result["rows"]
    print(f"{result['count']} of {result['total']} tested configurations"
          + (f" that completed: {WORKLOADS[args.workload]}" if args.completed and args.workload else ""))
    if not rows:
        print("No tested configuration matches. Loosen a filter, or run `vulcaris bench-hardware` on this PC.")
        return 0
    print(f"{'GPU / budget':<34} {'Model':<26} {'Settings':<34} {'Decode':>9} {'Prefill':>10} {'Coding':>6} {'Tools':>5} {'Peak VRAM':>9}")
    for row in rows:
        s, r = row["settings"], row["results"]
        gpu = f"{(row['gpu'] or '?').replace('NVIDIA GeForce ', '')} @ {row['vram_budget_gib']} GiB"
        settings = f"{s['quantization']} {s['context_length'] // 1024}K {s['kv_cache']} {s['placement_label']}"
        speed = f"{r['decode_tok_per_sec']} t/s" if r["decode_tok_per_sec"] else ("failed" if not r["ready"] else "n/a")
        prefill = f"{r['prefill_tok_per_sec']} t/s" if r.get("prefill_tok_per_sec") else "n/a"
        vram = f"{r['peak_vram_gib']:.2f}" if r["peak_vram_gib"] is not None else "n/a"
        tag = " (this PC)" if row["source"] == "this_pc" else ""
        print(f"{gpu + tag:<34.34} {row['model_name'] or row['model_id']:<26.26} {settings:<34.34} {speed:>9} {prefill:>10} "
              f"{r['coding_passed']}/{r['coding_total']:<4} {r['tools_passed']}/{r['tools_total']:<3} {vram:>9}")
    engines = sorted({r["settings"]["engine_build"] or "unknown" for r in rows})
    systems = sorted({r["os"] or "unknown" for r in rows})
    versions = sorted({r["vulcaris_version"] or "unknown" for r in rows})
    print(f"Engine {', '.join(engines)} · {', '.join(systems)} · Vulcaris {', '.join(versions)}. "
          "Use --json for every tested setting.")
    return 0


def _cmd_placement(args: argparse.Namespace) -> int:
    import time as _time

    from vulcaris.placement import POLICY_LABELS, clear_results, load_results, summarize
    from vulcaris.storage import save_config

    cfg = load_config()
    if args.on or args.off:
        cfg.placement_check = bool(args.on)
        save_config(cfg)
    if args.reset:
        print(f"Cleared {clear_results()} saved placement result(s).")
    if args.check:
        engine = BenchEngine(config=cfg)
        engine.launch(
            args.check, context_length=args.context, kv_quant=args.kv_quant,
            automatic=args.context is None and args.kv_quant is None, placement="fastest",
        )
        deadline = _time.monotonic() + 900
        try:
            while engine.state.lifecycle == "loading" and _time.monotonic() < deadline:
                _time.sleep(1)
            status = engine.status()
        finally:
            engine.stop()
        placement = status.get("placement") or {}
        if args.json:
            print(json.dumps({"lifecycle": status["lifecycle"], "error": status["last_error"],
                              "placement": placement}, indent=2))
        else:
            print(f"Engine:    {status['lifecycle']}{' (' + status['last_error'] + ')' if status['last_error'] else ''}")
            print(f"Placement: {placement.get('summary') or 'Vulcaris placement (no check ran).'}")
        return 0 if status["lifecycle"] == "ready" else 1
    results = load_results()
    if args.json:
        print(json.dumps({"placement_check": cfg.placement_check, "results": results}, indent=2))
        return 0
    print(f"Placement check: {'on' if cfg.placement_check else 'off'}")
    if not results:
        print("No saved results. A check runs the first time a model starts with part of it in system RAM.")
    for result in results.values():
        print(f"- {result.get('model_file') or result.get('model_id', 'model')} · "
              f"{result.get('context_length', '?')} ctx · {str(result.get('kv_quant', '')).upper()} cache · "
              f"{result.get('measured_at', '')}")
        print(f"  {summarize(result)} Starts with: {POLICY_LABELS[result['winner']]}.")
    return 0


def _cmd_sandbox_check(args: argparse.Namespace) -> int:
    from vulcaris.sandbox import verify_isolation_boundary

    status = verify_isolation_boundary()
    ok = status.available and status.verified and status.network_blocked and status.user_files_blocked
    if args.json:
        print(json.dumps({**status.to_dict(), "ok": ok}, indent=2))
    else:
        print(f"Sandbox:          {status.mechanism}")
        print(f"Starts:           {'yes' if status.available else 'no'}")
        print(f"Verified:         {'yes' if status.verified else 'no'}")
        print(f"Network blocked:  {'yes' if status.network_blocked else 'no'}")
        print(f"User files blocked: {'yes' if status.user_files_blocked else 'no'}")
        if not ok:
            print(f"Detail: {status.detail}")
    return 0 if ok else 1


def _cmd_plan(args: argparse.Namespace) -> int:
    eng = BenchEngine()
    try:
        model = eng.resolve_model(args.model_id)
    except ValueError as exc:
        print(f"Error: {exc}. Run `vulcaris list` to see available models.", file=sys.stderr)
        return 1
    plan = plan_execution(model, eng.hardware, context_length=args.context, kv_quant=args.kv_quant, reserve_gb=args.reserve_gb)
    if args.input_tokens is not None or args.output_tokens is not None:
        if not args.input_tokens or not args.output_tokens or min(args.input_tokens, args.output_tokens) < 1:
            print("Supply positive --input-tokens and --output-tokens together.", file=sys.stderr)
            return 2
        required = args.input_tokens + args.output_tokens
        print(f"Input plus answer needs {required:,} tokens. Selected window: {plan.recommended_context:,}.")
        if required > plan.recommended_context:
            if required > model.context_length:
                print("This exceeds the model limit. Use retrieval or a model with a larger window.")
            else:
                alternative = plan_execution(model, eng.hardware, context_length=required,
                                             kv_quant=args.kv_quant, reserve_gb=args.reserve_gb)
                print(f"Too little context. Recheck with --context {required} or use retrieval.")
                print(f"Estimated placement at that size: {alternative.fit_label}.")
                if alternative.gpu_layers < plan.gpu_layers:
                    print("More layers would run on the CPU, which can slow replies.")
            return 2
        print("The token budget fits. This estimate does not establish reliable recall.")
    print(f"Execution Plan: {model.name} ({model.quantization})")
    print("=" * 60)
    print(f"Mode:             {plan.fit_label}")
    print(f"Estimated Speed:  {plan.estimated_speed}")
    print(f"Context / KV:     {plan.recommended_context} tokens / {plan.kv_quant} (FlashAttn={'on' if plan.flash_attn else 'off'})")
    print(f"Total Required:   {plan.total_required_gb:.2f} GB (weights {model.size_gb:.1f} GB + KV {plan.kv_cache_gb:.2f} GB)")
    print(f"  -> GPU VRAM:    {plan.vram_allocated_gb:.2f} GB ({plan.gpu_layers}/{plan.total_layers} layers)")
    print(f"  -> System RAM:  {plan.ram_allocated_gb:.2f} GB")
    print(f"  -> SSD mmap:    {plan.ssd_mmap_gb:.2f} GB (mmap={'on' if plan.use_mmap else 'off'})")
    print(f"Notes:            {plan.notes}")
    print("\nEquivalent llama-server command:")
    print("  " + " ".join(plan.llama_server_args))
    saved = load_config()
    planned = [*plan.llama_server_args, *active_settings.reasoning_flags(saved.reasoning),
               *active_settings.speculative_flags(saved.speculative)]
    _print_settings(active_settings.summary(planned), "Settings this plan would use")
    return 0


def _print_settings(info: dict, title: str) -> None:
    if not info.get("settings"):
        return
    print(f"\n{title}:")
    width = max(len(item["name"]) for item in info["settings"])
    for item in info["settings"]:
        print(f"  [{item['effect_label']:<18}] {item['name']:<{width}}  {item['value']}")
    if info["full_quality"]:
        print("Full quality: nothing reduces the precision of this model.")
    else:
        print("Can change answers: " + ", ".join(info["reduced"])
              + ". The Quality (lossless) profile and model-default reasoning keep full quality.")
    print(info["guarantees"])


def _cmd_update_check(args: argparse.Namespace) -> int:
    from vulcaris import __version__, benchmark_history, update_check
    from vulcaris.hardware import detect_hardware
    hw = detect_hardware(load_config().models_dir)
    build = benchmark_history.engine_build(hw.llama_server_path)
    try:
        runs = benchmark_history.entries(vulcaris_home())
    except Exception as exc:  # noqa: BLE001 - report any unreadable history plainly
        print(f"Could not read benchmark history: {exc}")
        return 1
    machine = benchmark_history.machine_id(hw)
    runs = [r for r in runs if r.get("machine") == machine]
    print(f"Vulcaris {__version__}, engine {build or 'not installed'}")
    if not runs:
        print("No benchmarks on this PC yet. Run one in Benchmark My PC to compare future updates against it.")
        return 0
    shown: list[dict] = []
    status = 0
    for run in runs:
        if any(update_check.same_setup(run, other) for other in shown):
            continue
        shown.append(run)
        label = f"{run.get('model_id')} ({'quick' if not run.get('duration_s') else str(run['duration_s'] // 60) + '-minute'}"
        label += f", {run['preset']}" if run.get("preset") else ""
        label += ")"
        if (run.get("app"), run.get("build")) != (__version__, build):
            print(f"\n{label}: last measured on Vulcaris {run.get('app')} with engine {run.get('build')}. "
                  "Run it again in Benchmark My PC to compare with this version.")
            continue
        earlier = update_check.baseline_for(runs, run)
        if not earlier:
            print(f"\n{label}: measured on this version. No earlier version to compare with.")
            continue
        result = update_check.compare(run, earlier)
        print(f"\n{label}: {result['summary']}")
        b, n = result["before"], result["now"]
        print(f"  Generation  {b['decode_tok_s']} -> {n['decode_tok_s']} tok/s")
        print(f"  First token {b['first_token_ms']} -> {n['first_token_ms']} ms")
        print(f"  Load        {b['load_s']} -> {n['load_s']} s")
        for key, change in result["planned_changes"].items():
            print(f"  {key.replace('_', ' ').capitalize()} {change['before']} -> {change['now']}")
        if result["verdict"] == "slower":
            status = 2
    return status


def _cmd_status(args: argparse.Namespace) -> int:
    eng = BenchEngine()
    req = urllib.request.Request(f"http://127.0.0.1:{args.port}/api/status")
    if eng.config.api_key.strip():
        req.add_header("Authorization", f"Bearer {eng.config.api_key.strip()}")
    try:
        with urllib.request.urlopen(req, timeout=2) as response:
            status = json.load(response)
    except (OSError, ValueError) as exc:
        print(f"Vulcaris is not running on port {args.port} ({exc}). Start it with `vulcaris run`.")
        return 1
    if args.json:
        print(json.dumps(status, indent=2))
        return 0
    model = (status.get("active_model") or {}).get("name") or "No model"
    print(f"{model} · {status.get('lifecycle')} · profile {status.get('runtime_profile') or 'none'}")
    if status.get("active_command"):
        print("\nRunning llama-server command:")
        print("  " + " ".join(status["active_command"]))
    _print_settings(status.get("active_settings") or {}, "Settings in effect")
    return 0


def _cmd_pull(args: argparse.Namespace) -> int:
    eng = BenchEngine()
    try:
        model = eng.resolve_model(args.model_id)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if model.hf_repo == "local":
        print("Model is already local.")
        return 0

    models_dir = Path(eng.config.models_dir)
    needed_gb = round(model.size_gb + model.scratch_gb, 2)
    ok_space, free_gb = check_disk_space(models_dir, needed_gb)
    if not ok_space:
        print(f"Error: Need {needed_gb:.1f} GB free in {models_dir}, only {free_gb:.1f} GB available.", file=sys.stderr)
        return 1

    artifacts = model_artifacts(model)
    print(f"Downloading {model.name} ({len(artifacts)} artifact(s), ~{model.size_gb} GB)")
    for fname, sha in artifacts:
        dest = models_dir / fname
        url = hf_resolve_url(model.hf_repo, fname, model.revision)
        print(f"  -> {fname}")

        def _prog(done: int, total: int, spd: float, eta: float | None) -> None:
            if total > 0:
                pct = (done / total) * 100.0
                eta_str = f"{eta:.0f}s" if eta is not None else "?"
                print(
                    f"\r     {done / (1024**3):.2f}/{total / (1024**3):.2f} GB "
                    f"({pct:5.1f}%) • {spd:.1f} MB/s • ETA {eta_str}   ",
                    end="",
                    flush=True,
                )

        try:
            download_file(url, dest, on_progress=_prog, expected_sha256=sha)
            print("\n     Done.")
        except Exception as exc:
            print(f"\nDownload failed for {fname}: {exc}", file=sys.stderr)
            return 1
    from vulcaris.provenance import write_provenance

    write_provenance(model, models_dir)
    return 0


def _progress(done: int, total: int, spd: float, eta: float | None) -> None:
    if total > 0:
        print(f"\r     {done / 2**30:.2f}/{total / 2**30:.2f} GiB ({done / total * 100:5.1f}%) · {spd:.1f} MB/s   ",
              end="", flush=True)


def _cmd_discover(args: argparse.Namespace) -> int:
    from vulcaris.discovery import Discovery, search
    from vulcaris.hardware import engine_hardware
    from vulcaris.provenance import write_provenance

    if load_config().airlock_locked:
        print("Blocked by Offline Lock. Turn it off in Studio to search Hugging Face.", file=sys.stderr)
        return 1
    try:
        if not args.repo or "/" not in args.repo:
            for repo in search(args.repo or ""):
                print(repo)
            return 0
        eng = BenchEngine()
        models_dir = Path(eng.config.models_dir)
        models_dir.mkdir(parents=True, exist_ok=True)
        service = Discovery()
        review = service.review(args.repo, engine_hardware(eng.hardware), models_dir)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    status = "tested in Vulcaris" if review["architecture_status"] == "tested" else "experimental, not tested in Vulcaris"
    print(f"{review['repo']} at revision {review['revision'][:12]} · {review['architecture']} ({status}) · "
          f"License: {review['license']}")
    print(f"Available after reserves: {review['gpu']} GiB GPU, {review['ram']} GiB RAM, {review['disk']} GiB disk")
    for n, f in enumerate(review["files"], 1):
        parts = f" · {f['parts']} parts" if f["parts"] > 1 else ""
        flag = f"  <- Recommended: {f['recommended']}" if f.get("recommended") else ""
        low = " · lower accuracy" if f["low_precision"] else ""
        print(f"{n:>3}. {f['quant']:<11} {f['size']:>7.2f} GiB{parts} · {f['reason'] or f['tier'] + ' estimate'}{low}{flag}")
    if args.download is None:
        return 0
    rows = review["files"]
    pick = (next((f for f in rows if f.get("recommended")), None) if args.download == "recommended"
            else rows[int(args.download) - 1] if args.download.isdigit() and 0 < int(args.download) <= len(rows) else None)
    if not pick or not pick["available"]:
        print("Error: choose an available file number from the list, or `recommended`.", file=sys.stderr)
        return 1
    model = service.selected(pick["id"])
    print(f"Downloading {pick['name']} ({pick['size']} GiB, {len(model.parts)} file(s)) to {models_dir}")
    for part in model.parts:
        print(f"  -> {part.local}")
        try:
            download_file(model.url_for(part.local), models_dir / part.local, on_progress=_progress,
                          expected_sha256=part.sha256, hub=model)
        except Exception as exc:
            print(f"\nDownload failed for {part.local}: {exc}", file=sys.stderr)
            return 1
        print("\n     SHA-256 checked.")
    write_provenance(model, models_dir)
    print(f"Ready: {model.parts[0].local}")
    return 0


def _cmd_rm(args: argparse.Namespace) -> int:
    eng = BenchEngine()
    try:
        model = eng.resolve_model(args.model_id)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    res = eng.downloads.delete_model_files(model)
    if not res["deleted_files"]:
        print(f"No downloaded files found for {model.id}.")
        return 0
    print(f"Deleted {', '.join(res['deleted_files'])} ({res['freed_gb']} GB freed).")
    return 0


def _cmd_connect(args: argparse.Namespace) -> int:
    snippets = build_integration_snippets(port=args.port, model_id=args.model)
    print(f"Vulcaris Coding Tool Integrations (http://127.0.0.1:{args.port}/v1)")
    print("=" * 64)
    for tool_name, snippet in snippets.items():
        print(f"\n[{tool_name}]")
        print(snippet)

    if args.check:
        print("\nRunning live external coding-client verification suite (OpenAI + Anthropic + SSE cancel + load)...")
        try:
            rep = verify_external_coding_workflows(
                root_url=f"http://127.0.0.1:{args.port}",
                model_id=args.model,
            )
            for c in rep["checks"]:
                mark = "PASS" if c["passed"] else "FAIL"
                print(f"  [{mark}] {c['name']} ({c['elapsed_ms']} ms) -> {json.dumps({k: v for k, v in c.items() if k not in ('name', 'passed', 'elapsed_ms')})}")
            if not rep["all_passed"]:
                return 1
        except urllib.error.URLError as exc:
            print(f"FAILED: {exc} (is `vulcaris run` active on port {args.port}?)", file=sys.stderr)
            return 1
    return 0


def _cmd_tool_suite(args: argparse.Namespace) -> int:
    from vulcaris.eval_coding import _save_eval
    if not 1 <= args.repeats <= 20:
        print("Choose 1 to 20 repeats.", file=sys.stderr)
        return 2
    def progress(event: dict) -> None:
        if not args.json:
            print(f"\r  Task {event['task_index'] + 1}/{event['tasks_total']} {event['task']:<18} run {event['run']}/{event['repeats']}",
                  end="", flush=True)
    try:
        report = run_tool_suite(f"http://127.0.0.1:{args.port}", args.model, load_config().api_key,
                                repeats=args.repeats, on_progress=progress)
    except urllib.error.URLError as exc:
        print(f"\nFAILED: {exc} (is `vulcaris run` active on port {args.port}?)", file=sys.stderr)
        return 1
    saved = _save_eval(report, None)
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    rate = "n/a" if report["pass_rate"] is None else f"{report['pass_rate'] * 100:.0f}%"
    print(f"\r{report['model_id']} | {report['runs_passed']}/{report['runs_total']} runs passed ({rate}) | "
          f"temperature 0: {report['greedy_passed']}/{report['tasks_total']} tasks | "
          f"passed every run: {report['tasks_always_passed']}/{report['tasks_total']}")
    for task in report["tasks"]:
        score = f"{task['passes']}/{task['graded']}" if task["graded"] else "ungraded"
        print(f"  {score:<8} {task['protocol']:<9} {task['title']}")
    if report["tasks_ungraded"]:
        print("  Ungraded tasks need Vulcaris's isolated sandbox to check code the model wrote.")
    print(f"Saved report: {saved}")
    return 0


def _cmd_engine(args: argparse.Namespace) -> int:
    from vulcaris import engine_update as eu
    try:
        if args.action == "status":
            info = eu.status()
            print(f"Current engine:  {(info['current'] or {}).get('build') or 'not installed'}")
            print(f"Previous engine: {(info['previous'] or {}).get('build') or ('kept, version unknown' if info['previous'] else 'none')}")
            for entry in info["history"][:5]:
                when = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry["at"]))
                print(f"  {when}  {entry['action']} {entry.get('from') or '?'} -> {entry.get('to') or '?'}"
                      + (f"  ({entry['summary']})" if entry.get("summary") else "")
                      + ("  (no speed check)" if entry["action"] == "update" and not entry.get("checked") else ""))
            return 0
        if args.action == "rollback":
            entry = eu.rollback()
            print(f"Switched engines: {entry.get('from') or '?'} -> {entry.get('to') or '?'}. Run it again to switch back.")
            return 0
        info = eu.check()
        print(f"Installed {info['current']} · newest {info['latest']} · {info['download_mib']} MiB for {info['backend']}")
        if args.action == "check" or not info["newer"]:
            if not info["newer"]:
                print("You have the newest engine build.")
            return 0
        candidate = eu.stage(info["latest"], info["backend"], lambda text: print("  " + text))
        if args.unchecked:
            entry = eu.install(candidate, None, unchecked=True)
            print(f"Installed {entry['to']} without a speed check. `vulcaris-cli engine rollback` restores {entry['from']}.")
            return 0
        config = load_config()
        model_id = args.model or eu.default_model(config)
        if not model_id:
            eu.discard(candidate)
            print("Install a catalog chat model so the new engine can be measured, or pass --unchecked.", file=sys.stderr)
            return 1
        comparison = eu.measure(config, model_id, candidate, lambda text: print("  " + text))
        for which in ("current", "candidate"):
            for run in comparison["runs"][which]:
                print(f"  {which:<9} {run['decode_tok_s']} tok/s, first token {run['first_token_ms']} ms, "
                      f"load {run['load_s']} s, checks {run['chat_checks_passed']}/{run['chat_checks_total']}")
        if comparison["verdict"] == "slower":
            eu.discard(candidate)
            print(f"Kept {info['current']}: {info['latest']} was slower on this PC. " + "; ".join(comparison["reasons"]) + ".")
            return 2
        entry = eu.install(candidate, comparison)
        print(f"Updated to {entry['to']}. {comparison['summary']} `vulcaris-cli engine rollback` restores {entry['from']}.")
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Engine update: {exc}", file=sys.stderr)
        return 1


def _cmd_chat(args: argparse.Namespace) -> int:
    engine = BenchEngine()
    status = engine.launch(args.model_id, gguf_path=args.gguf, placement=engine.placement_mode())
    print(f"Vulcaris Chat — {status['active_model']['name']} [{status['backend_mode']}]")
    print("Type 'exit' or Ctrl+C to quit.\n")
    history: list[dict[str, str]] = []
    try:
        while True:
            prompt = input("you> ").strip()
            if not prompt or prompt.lower() in {"exit", "quit"}:
                break
            history.append({"role": "user", "content": prompt})
            print("\nvulcaris> ", end="", flush=True)
            full_reply = []
            for raw in engine.stream_chat_completions({"model": args.model_id, "messages": history, "stream": True}):
                line = raw.decode("utf-8", errors="ignore").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                try:
                    obj = json.loads(line[5:].strip())
                    piece = obj["choices"][0]["delta"].get("content", "")
                    if piece:
                        print(piece, end="", flush=True)
                        full_reply.append(piece)
                except (ValueError, KeyError, IndexError):
                    pass
            print("\n")
            history.append({"role": "assistant", "content": "".join(full_reply)})
    except (KeyboardInterrupt, EOFError):
        print("\nBye!")
    finally:
        engine.stop()
    return 0


def _cmd_recommend(args: argparse.Namespace) -> int:
    cfg = load_config()
    hw = detect_hardware(cfg.models_dir)
    eng = BenchEngine(hardware=hw, config=cfg)
    try:
        rec = recommendation(eng, args.workload, args.kv_quant, args.reserve_gb,
                             input_tokens=args.input_tokens, output_tokens=args.output_tokens,
                             model_id=args.model_id)
    except ValueError as exc:
        print(f"Cannot recommend a plan. {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(rec.to_dict(), indent=2))
        return 0
    print(f"Vulcaris Recommendation ({rec.workload} • manifest v{rec.schema_version})")
    print("=" * 64)
    print(f"Model:          {rec.model['name']} ({rec.model['id']})")
    print(f"Weights:        {rec.model['quantization']}")
    print(f"Support Tier:   {rec.support_tier} ({hw.gpu_backend})")
    speed = (f"{rec.measurement['speed']:.1f} tok/s measured on this PC" if rec.measurement
             else f"{rec.plan['estimated_speed']} estimated")
    if args.input_tokens is not None:
        print(f"Token budget:   {args.input_tokens:,} input + {args.output_tokens:,} answer"
              f" = {args.input_tokens + args.output_tokens:,} required")
        print(f"GPU layers:     {rec.plan['gpu_layers']} of {rec.plan['total_layers']} (estimated)")
    print(f"Fit Mode:       {rec.plan['fit_label']} ({speed})")
    print(f"Context / KV:   {rec.plan['recommended_context']} tokens / {rec.plan['kv_quant']}")
    print(f"Memory Split:   GPU {rec.plan['vram_allocated_gb']} GB | RAM {rec.plan['ram_allocated_gb']} GB | SSD {rec.plan['ssd_mmap_gb']} GB")
    print(f"Disk Needed:    {rec.total_disk_needed_gb} GB ({rec.download_gb} GB download + {rec.scratch_gb} GB scratch)")
    print(f"Why:            {rec.rationale}")
    if not rec.can_start:
        print("No supported model fits the available memory and storage.")
    return 0


def _cmd_bench(args: argparse.Namespace) -> int:
    eng = BenchEngine()
    try:
        result = run_benchmark(eng, model_id=args.model_id, require_live=True)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Benchmark stopped: {exc}", file=sys.stderr)
        return 1
    finally:
        eng.stop()
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    print(f"Vulcaris Local Benchmark — {result['model']['name']} [{result['backend_mode']}]")
    print("=" * 64)
    for r in result["runs"]:
        print(
            f"  {r['workload']:<16} TTFT: {r['ttft_ms']:>6.1f} ms | "
            f"Total: {r['total_ms']:>7.1f} ms | ~{r['approx_tok_per_sec']:.1f} tok/s"
        )
    return 0


def _cmd_queue_study(args):
    from vulcaris.queue_study import run
    try:
        report = run(load_config(), args.model_id, args.export)
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Queue study: {exc}", file=sys.stderr)
        return 1
    for condition, times in report["medians"].items():
        print(f"{condition} | Preparation {times['prepare_ms']} ms | Queue to slot {times['queue_ms']} ms | "
              f"First content {times['first_ms']} ms")
    print("Saved locally", args.export)
    return 0


def _cmd_desktop_study(args):
    from vulcaris.desktop_study import run

    try:
        report = run(load_config(), args.model_id, args.export, lambda text: print(text, file=sys.stderr, flush=True),
                     reverse=args.reverse)
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Desktop study: {exc}", file=sys.stderr)
        return 1
    print(report["conclusion"])
    print("Saved locally", args.export)
    return 0


def _cmd_bench_hardware(args: argparse.Namespace) -> int:
    from vulcaris.hardware_bench import compare_hardware

    def progress(message: str) -> None:
        if not args.json:
            print(message, file=sys.stderr, flush=True)

    try:
        if args.execute_checks and (not args.paired or args.paired_task != "coding"
                                    or (args.native_study is not None and not args.batch_study)):
            raise ValueError("--execute-checks requires --paired --paired-task coding. For native studies add --batch-study.")
        if args.batch_study and not args.native_study:
            raise ValueError("--batch-study requires --native-study.")
        if args.native_study is not None and (not args.paired or args.candidate not in ("balanced", "quality", "max_speed")):
            raise ValueError("--native-study requires --paired and a saved preset via --candidate.")
        if not args.paired and any(x is not None for x in (args.candidate, args.paired_task, args.order_seed, args.runtime_sha256)):
            raise ValueError("Comparison settings require --paired.")
        if args.candidate in ("quality", "balanced", "max_speed") and (args.context is not None or args.kv_quant):
            raise ValueError("Measured presets supply their own context and cache.")
        if args.paired and (not args.export or args.duration):
            raise ValueError("--paired requires --export without --duration.")
        if args.duration and not args.export:
            raise ValueError("--duration requires --export FILE.")
        if args.export:
            from vulcaris.community_bench import benchmark

            if args.budget or args.llama_server or args.output_dir or args.headroom_gib is not None:
                raise ValueError("--export runs on this PC. Remove matched comparison options.")
            if args.export.exists():
                raise ValueError("Export already exists. Choose a new file name.")
            if args.native_study:
                from vulcaris.native_study import run_study
                options = dict(model_id=args.model_id, context=2048, cache="f16", task=args.paired_task or "chat",
                               candidate=args.candidate, expected_runtime=args.runtime_sha256, batch_study=args.batch_study,
                               execute_checks=args.execute_checks)
                study = run_study(options, args.native_study, args.order_seed, args.export, progress)
                if args.json:
                    print(json.dumps(study, indent=2))
                else:
                    result = study["summary"]
                    print(result["conclusion"])
                    print("Native threads", study["native"]["threads"], "| Sessions", result["completed"])
                    if args.batch_study:
                        print("Native batch / microbatch", study["native"]["batch"] or "inherited")
                        selection = result.get("selection")
                        if selection:
                            print(f"Native search | {selection['eligible']} eligible settings | "
                                  f"{selection['gap_ms']} ms between the two lowest medians")
                            if selection["ranges_overlap"]:
                                print("Their timing ranges overlap. The fastest setting remains uncertain.")
                    repeat = result.get("repeatability")
                    if repeat:
                        print("Round leaders (threads, batch)", [(w["threads"], w["batch"]) for w in repeat["winners"]])
                        if not repeat["stable"]:
                            print("Native selection uncertain. No speed recommendation.")
                    for arm, label in (("stock", "Tuned native"), ("candidate", "Vulcaris")):
                        if arm in result:
                            row = result[arm]
                            print(f"{label} | {row['median_ms']:.2f} ms | {row['passed']}/{row['total']} checks")
                            if "prefill" in row and "first_ms" in row:
                                print(f"  Median prefill {row['prefill']} tok/s | First token {row['first_ms']} ms")
                            if "functions" in row:
                                f = row["functions"]
                                print(f"  Functions out of {f['total']} | Completed {f['completed']} | "
                                      f"Unfenced {f['format_ok']} | Behavior passed {f['semantic_ok']}")
                                print("  Predictions passed | Original / wording / spacing / equivalent")
                                for name, scores in row["contrasts"].items():
                                    print(f"  {name} | {scores['original']} / {scores['wording']['passed']} / "
                                          f"{scores['spacing']['passed']} / {scores['equivalent']['passed']}")
                            for miss in row.get("misses", []):
                                print(f"  {miss['check']} | {miss['reason']} in {miss['count']} sessions")
                    print("Native minus Vulcaris session medians (ms)", result["session_ms"])
                    if result["timing_interval_ms"]:
                        lo, hi = result["timing_interval_ms"]
                        print(f"Paired median {result['median_ms']:+.2f} ms | MAD {result['mad_ms']:.2f} ms")
                        print(f"95% timing interval {lo:+.2f} to {hi:+.2f} ms | Positive favors Vulcaris")
                        if lo <= 0 <= hi:
                            print("Includes zero. Neither side has a clear timing advantage.")
                        if result["accuracy_failures"]:
                            print(f"Accuracy-qualified interval withheld | {result['accuracy_failures']} sessions with misses")
                        elif result["qualified_interval_ms"]:
                            print("Both sides passed every check. Timing interval qualifies on this workload.")
                    print("Consecutive sessions may share background load and temperature.")
                    print("Saved locally", args.export)
                return 0
            started = last_update = 0.0

            def show_progress(count, phase):
                nonlocal started, last_update
                now = time.monotonic()
                if count == 0:
                    started = last_update = now
                    progress(phase)
                elif now - last_update >= 15:
                    progress(f"{int(now - started)} / {args.duration} s | {phase}")
                    last_update = now

            comparison = {} if args.paired else None
            try:
                report = benchmark(load_config(), args.model_id, args.context if args.context is not None else 2048,
                                   args.kv_quant or "f16", progress, duration_s=args.duration,
                                   candidate=args.candidate or "default", task=args.paired_task or "chat",
                                   execute_checks=args.execute_checks, seed=args.order_seed,
                                   expected_runtime=args.runtime_sha256, comparison=comparison,
                                   on_step=show_progress if args.duration and not args.json else None)
            except (OSError, ValueError, RuntimeError, KeyboardInterrupt):
                if args.execute_checks and comparison:
                    with args.export.open("x", encoding="utf8") as output:
                        json.dump(comparison, output, indent=2, allow_nan=False)
                raise
            payload = json.dumps(report, indent=2, allow_nan=False)
            with args.export.open("x", encoding="utf8") as output:
                output.write(payload + "\n")
            if args.json:
                print(payload)
            elif args.paired:
                print(report["verdict"], "| Screening only", report["build"], report["backend"])
                print("Requested", report["requested"])
                print(report["workload"], report["protocol"]["candidate"], "order seed", report["order_seed"])
                print("Runtime SHA-256", report["protocol"]["runtime_sha256"])
                for arm in ("stock", "candidate"):
                    summary = report[arm]
                    print(f"{arm}: {summary['median_ms']} ms ({summary['low_ms']}–{summary['high_ms']} ms), "
                          f"{summary['decode']:.2f} tok/s, {summary['passed']}/{15 if args.execute_checks else 10} checks, "
                          f"{_fmt_vram(summary['ram'])} RAM, {_fmt_vram(summary['vram'])} VRAM")
                    correct = "unavailable" if summary["correct_ms"] is None else f"{summary['correct_ms']} ms"
                    print(f"Correct checks median {correct} | "
                          f"Missed {', '.join(summary['missed']) or 'none'} ({summary['failed_ms']} ms) | "
                          f"Minimum available RAM {_fmt_vram(summary['min_available_gib'])}")
                    if args.execute_checks:
                        checks = [pair[arm]["events"][2] for pair in report["pairs"]]
                        print("Python functions |", " | ".join(
                            f"{label} {sum(e[key] is True for e in checks)}/5"
                            for key, label in (("completed", "Completed"), ("format_ok", "Unfenced"),
                                               ("semantic_ok", "Passed behavior tests"))))
                    print("Last launch", report["pairs"][-1][arm]["launch"])
            else:
                print(f"{report['placement']} | {report['load_s']} s startup | "
                      f"{report['first_token_ms']:.0f} ms first token | Chat checks {report['chat_checks_passed']}/2")
                if args.duration:
                    print(f"{report['replies']} replies in {report['elapsed_s']} s | Median {report['decode_tok_s']} tok/s")
                    print(f"Checks before {sum(report['initial_checks'].values())}/2 | "
                          f"After {sum(report['final_checks'].values())}/2")
                    for label, phase in zip(("Early", "Middle", "Late"), report["phases"]):
                        print(f"{label}: {phase['replies']} replies | {phase['decode_tok_s'] or 'N/A'} tok/s | "
                              f"{phase['first_token_ms'] or 'N/A'} ms first token | "
                              f"{_fmt_vram(phase['system_ram_gib'])} RAM | {_fmt_vram(phase['system_vram_gib'])} VRAM")
                else:
                    print(f"Decode median {report['decode_tok_s']} tok/s | "
                          f"First three {report['first_three_tok_s']} | Last three {report['last_three_tok_s']}")
                print(f"Review before sharing: {args.export} (nothing uploaded)")
            return 0
        report, saved = compare_hardware(
            load_config(), args.model_id, budgets=tuple(args.budget or (8, 12)),
            context_length=args.context if args.context is not None else 16384, kv_quant=args.kv_quant or "f16",
            headroom_gib=args.headroom_gib if args.headroom_gib is not None else 1.2,
            binary=args.llama_server, evals_root=args.output_dir, on_progress=progress,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Hardware benchmark: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{report['model_name']} | {report['context_length']:,} context | {report['kv_quant']} cache")
        for row in report["rows"]:
            if not row["ready"]:
                print(f"{row['target_gpu_gib']} GiB {row['policy']} | Startup failed")
                continue
            coding = sum(item["passed"] for item in row["tasks"])
            tools = sum(item["passed"] for item in row["tool_checks"])
            verified = row["longest_verified_prompt"]
            verified_label = f"{verified:,}" if verified is not None else "unverified"
            vram = _fmt_vram(row["peak_vram_gib"])
            ram = _fmt_vram(row["peak_ram_used_gib"])
            print(
                f"{row['target_gpu_gib']} GiB {row['policy']} | "
                f"{row['coding_decode_tok_per_sec'] or 'unavailable'} tok/s decode | "
                f"{row.get('prefill_tok_per_sec') or 'unavailable'} tok/s prefill | "
                f"{verified_label} prompt tokens verified | "
                f"{vram} peak VRAM / {ram} peak system RAM | "
                f"Coding {coding}/{len(row['tasks'])} | Tool checks {tools}/2"
                + (" | Above nominal VRAM" if row["exceeds_nominal_budget"] else "")
            )
        print(f"Saved report: {saved}")
    return 0


def _cmd_finder(args: argparse.Namespace) -> int:
    cfg = load_config()
    hw = detect_hardware(cfg.models_dir)
    res = query_hardware_finder(
        hw,
        vram_gb=args.vram,
        ram_gb=args.ram,
        workload=args.workload,
        context_length=args.context,
        kv_quant=args.kv_quant,
    )
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    thw = res["target_hardware"]
    print(f"Vulcaris Hardware Finder — {thw['gpu_name']} ({thw['gpu_vram_gb']} GB VRAM / {thw['ram_total_gb']} GB RAM)")
    print("=" * 108)
    print(f"{'MODEL':<24} {'SIZE':>6}  {'FIT':<22} {'EVIDENCE':<22} {'SPEED / TTFT'}")
    print("-" * 108)
    for r in res["rows"]:
        m = r["measured"]
        if m and r["status"] == "passed":
            perf = f"{m['warm_tok_per_sec']} tok/s | TTFT {m['warm_ttft_ms']}ms | Peak {m['peak_vram_gb'] or '?'}GB"
        elif r["status"] == "failed":
            perf = f"FAILED ({(m or {}).get('failure_reason', 'Insufficient resources')[:36]})"
        else:
            perf = f"{r['estimated_speed']} (est)"
        print(f"{r['model_id']:<24} {r['download_gb']:>5.1f}G  {r['fit_label']:<22} {r['evidence_source']:<22} {perf}")
    return 0


def _cmd_calibrate(args: argparse.Namespace) -> int:
    try:
        workload = Path(args.prompt_file).read_text(encoding="utf-8") if args.prompt_file else None
    except (OSError, UnicodeError) as exc:
        print(f"Could not read calibration prompt: {exc}", file=sys.stderr)
        return 1
    eng = BenchEngine(upstream_port=args.upstream_port)
    try:
        profile, saved_path = calibrate_model(
            eng,
            model_id=args.model_id,
            context_length=args.context,
            kv_quant=args.kv_quant,
            reserve_gb=args.reserve_gb,
            workload_text=workload,
        )
    finally:
        eng.stop()
    if args.json:
        print(json.dumps(profile.to_dict(), indent=2))
        return 0 if profile.status == "passed" else 1

    print(f"Vulcaris Calibration — {profile.model_name} [{profile.backend_mode}] -> {profile.status.upper()}")
    print("=" * 68)
    print(f"Hardware:        {profile.gpu_name} ({profile.gpu_vram_gb} GB VRAM / {profile.ram_total_gb} GB RAM)")
    print(f"Config:          ctx={profile.context_length} | kv={profile.kv_quant} | ngl={profile.gpu_layers}/{profile.total_layers}")
    if profile.moe_offload_pattern:
        print(f"MoE Offload:     -ot {profile.moe_offload_pattern}")
    if profile.status == "passed":
        print(f"Cold Start:      {profile.cold_start_ms} ms")
        for label, ttft, prefill, decode, tokens in (
            ("Cold Turn", profile.cold_ttft_ms, profile.cold_prefill_tok_per_sec,
             profile.cold_tok_per_sec, profile.cold_prompt_tokens),
            ("Warm Prefix", profile.warm_ttft_ms, profile.warm_prefill_tok_per_sec,
             profile.warm_tok_per_sec, profile.warm_prompt_tokens),
        ):
            prefill_label = f"{prefill:.1f} tok/s" if prefill is not None else "unavailable"
            decode_label = f"{decode:.1f} tok/s" if decode is not None else "unavailable"
            print(f"{label:<16} TTFT {ttft} ms | prefill {prefill_label} | decode {decode_label}"
                  + (f" | {tokens} input tokens" if tokens is not None else ""))
        print(f"Peak VRAM / RAM: {_fmt_vram(profile.peak_vram_gb)} VRAM / {_fmt_vram(profile.peak_ram_gb)} RAM")
    else:
        print(f"Failure:         {profile.failure_reason}")
        print(f"Adjustment:      {profile.recommended_adjustment}")
    print(f"Saved Profile:   {saved_path}")
    return 0 if profile.status == "passed" else 1


def _cmd_case(args):
    try:
        if args.action == "list":
            print("night-signals-v1/saturday  [vision]   Festival / Saturday")
            print("night-signals-v1/matinee   [vision]   Festival / Matinee")
            for case in read_records(vulcaris_home() / "cases"):
                kind_tag = (
                    "[coding]"
                    if case.get("kind") == "coding"
                    else ("[vision]" if any(s["kind"] == "image" for s in case.get("sources", [])) else "[document]")
                )
                print(f"{digest(case)}  {kind_tag:<10} {case['name']}")
        elif args.action == "create-coding":
            files = args.file or []
            readonly = args.readonly_file or []
            starter_files = []
            for fp in [*files, *readonly]:
                if not fp.is_file():
                    raise ValueError(f"Starter file not found: {fp}")
                starter_files.append({"name": fp.name, "content": fp.read_text(encoding="utf-8-sig")})
            readonly_names = {fp.name.casefold() for fp in readonly}
            editable = args.editable or ([fp.name for fp in files[:4]] or ["solution.py"])
            if any(name.strip().casefold() in readonly_names for name in editable):
                raise ValueError("A read-only starter cannot also be editable. Specify an editable filename.")
            draft = {
                "kind": "coding",
                "name": args.name,
                "prompt": args.prompt,
                "editable_files": editable,
                "starter_files": starter_files,
                "assertions": args.check,
            }
            if args.dry_run:
                result = dry_run_personal_coding_case(draft)
                if result["status"] != "completed":
                    raise ValueError(result["detail"])
                for label, passed in result["checks"].items():
                    print(f"{'PASS' if passed else 'FAIL'}  {label}", file=sys.stderr)
                if result["detail"] and not result["passed"]:
                    print(result["detail"], file=sys.stderr)
            print(save_case(draft))
        elif args.action == "import":
            if args.file.stat().st_size > 48 * 1024 * 1024:
                raise ValueError("Case bundle too large.")
            print(json.dumps(import_bundle(json.loads(args.file.read_text(encoding="utf-8-sig")))))
        elif args.action == "export":
            bundle = export_bundle(args.case_id, list_eval_reports(), args.include_sources)
            with args.file.open("x", encoding="utf-8") as output:
                json.dump(bundle, output, indent=2)
            print(args.file)
        else:
            builtin = args.case_id in ["night-signals-v1/" + v for v in TIMES]
            case = None if builtin else get_case(args.case_id)
            is_coding = bool(case and case.get("kind") == "coding")
            engine = BenchEngine(upstream_port=args.upstream_port)
            try:
                passed = True
                run_reports = []
                for model in args.models:
                    if is_coding:
                        report, path = run_personal_coding_case(
                            engine,
                            model,
                            personal_case=case,
                            reserve_gb=args.reserve_gb,
                        )
                    else:
                        report, path = run_vision_eval(
                            engine,
                            model,
                            args.case_id.split("/")[-1] if builtin else "personal",
                            personal_case=case,
                            reserve_gb=args.reserve_gb,
                        )
                    checks = report.get("checks") or {}
                    hits = sum(1 for v in checks.values() if v)
                    print(
                        f"{model} | {'PASSED' if report['passed'] else 'FAILED'} ({hits}/{len(checks)} checks) | "
                        f"{report.get('total_elapsed_ms')} ms | {_fmt_vram(report.get('peak_vram_gb'))} peak | {path}"
                    )
                    if report.get("error"):
                        print(f"  -> {report['error']}")
                    run_reports.append(report)
                    passed = passed and report["passed"]
                if len(run_reports) >= 2:
                    comp = summarize_case_comparison(run_reports[0], run_reports[1])
                    if comp:
                        print(f"\nComparison: {comp['headline']}")
                return 0 if passed else 1
            finally:
                engine.stop()
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


def _cmd_eval_vision(args):
    engine = BenchEngine(upstream_port=args.upstream_port)
    try:
        report, path = run_vision_eval(engine, args.model_id, args.variant, reserve_gb=args.reserve_gb)
    finally:
        engine.stop()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{args.model_id} | {'PASSED' if report['passed'] else 'FAILED'} | {sum(report['checks'].values())}/7 checks")
        print(f"Total {report['total_elapsed_ms']} ms | Sampled peak VRAM {report['peak_vram_gb']} GiB")
        if report.get("error"):
            print(report["error"])
        print(f"Report: {path}")
    return 0 if report["passed"] else 1


def _fmt_vram(val: float | None) -> str:
    return f"{val:.2f} GiB" if isinstance(val, (int, float)) else "unmeasured"


def _print_coding_report(report: dict, saved_path: Path | None = None) -> None:
    meta = classify_coding_report(report)
    status_str = str(report.get("status") or ("passed" if report.get("passed") else "failed")).upper()
    print(
        f"Vulcaris Coding Benchmark — {report['model_name']} [{report['backend_mode']}] -> {status_str} "
        f"({meta['tasks_passed']}/{meta['tasks_total']})"
    )
    print("=" * 78)
    print(f"Suite / Scope:   {meta['label']}")
    iso = report.get("isolation") or {}
    if iso:
        iso_tag = "verified" if iso.get("verified") else "UNAVAILABLE"
        print(f"Isolation:       {iso.get('mechanism', 'unknown')} ({iso_tag})")
    settings = report.get("settings") or {}
    if settings:
        res_s = f" | reserve={settings.get('reserve_gb', 0)} GiB" if settings.get("reserve_gb") else ""
        print(
            f"Settings:        ctx={settings.get('context_length')} | kv={settings.get('kv_quant')}{res_s} "
            f"| max_turns={settings.get('max_turns', 2)}"
        )
    print(f"Model Load:      {report.get('setup_ms')} ms")
    print(f"Total Wall Time: {report.get('total_elapsed_ms')} ms")
    ttg = report.get("total_time_to_green_ms") or report.get("time_to_pass_ms")
    print(f"Time to Green:   {f'{ttg} ms' if ttg is not None else 'did not pass'} (total attempts: {report.get('turns_used', 0)})")
    reserve_note = ""
    if settings.get("reserve_gb"):
        rm = report.get("reserve_met")
        reserve_note = f" (headroom target: {'met' if rm else 'below target' if rm is False else 'unmeasured'})"
    print(f"Sampled Peak:    {_fmt_vram(report.get('peak_vram_gb'))} VRAM{reserve_note}")

    for t in report.get("tasks", []):
        t_mark = "PASS" if t.get("passed") else t.get("status", "FAIL").upper()
        print(
            f"  [{t_mark}] {t['task_id']} (v{t.get('task_version', '2.0.0')}) — "
            f"{t.get('checks_passed', 0)}/{t.get('checks_total', 0)} checks | "
            f"{t.get('attempts', 0)} attempt(s) | {t.get('elapsed_ms', 0)} ms"
        )
        print(f"         {t.get('diagnostic', '')}")
    if saved_path:
        print(f"Saved Report:    {saved_path}")


def _cmd_eval_coding(args: argparse.Namespace) -> int:
    if args.history:
        reports = [r for r in list_eval_reports() if is_coding_report(r)]
        if args.json:
            print(json.dumps(reports, indent=2))
            return 0
        if not reports:
            print("No coding benchmark reports recorded yet.")
            return 0
        print("Vulcaris Saved Coding Benchmark History")
        print("=" * 96)
        for r in reports[:20]:
            meta = classify_coding_report(r)
            verdict = "PASS" if r.get("passed") else str(r.get("status") or "FAIL").upper()
            el_s = f"{(r.get('total_elapsed_ms') or 0) / 1000.0:.2f}s" if r.get("total_elapsed_ms") is not None else "—"
            print(
                f"{r.get('recorded_at_utc', ''):<21} {verdict:<6} "
                f"{meta['tasks_passed']}/{meta['tasks_total']}  {str(r.get('model_id')):<22} "
                f"{el_s:>7}  {_fmt_vram(r.get('peak_vram_gb')):<12}  {meta['label']}"
            )
        rec = recommend_coding_setup(reports)
        if rec:
            print("-" * 96)
            print(
                f"Scoped setup reuse ({rec['suite_id']} v{rec['suite_version']}): "
                f"{rec['model_id']} ({rec['count']} passing run(s), median {rec['peak_vram_gb']:.2f} GiB peak VRAM, "
                f"median {rec['total_elapsed_ms'] / 1000.0:.2f} s)"
            )
        return 0

    models_to_run = [args.model_id]
    if args.compare and args.compare != args.model_id:
        models_to_run.append(args.compare)

    eng = BenchEngine(upstream_port=args.upstream_port)
    results: list[tuple[dict, Path]] = []
    try:
        for mid in models_to_run:
            rep, saved_path = run_coding_eval(
                eng,
                model_id=mid,
                context_length=args.context,
                kv_quant=args.kv_quant,
                reserve_gb=args.reserve_gb,
                max_turns=args.max_turns,
                task_id=None if args.task == "all" else args.task,
            )
            results.append((rep, saved_path))
    finally:
        eng.stop()

    comparison = None
    if len(results) == 2 and results[0][0].get("mode") == "suite" and results[1][0].get("mode") == "suite":
        comparison = summarize_coding_comparison(results[0][0], results[1][0])

    if args.json:
        if len(results) == 1:
            print(json.dumps(results[0][0], indent=2))
        else:
            print(
                json.dumps(
                    {
                        "runs": [r for r, _ in results],
                        "comparison": comparison,
                    },
                    indent=2,
                )
            )
        return 0 if all(r.get("passed") for r, _ in results) else 1

    for idx, (rep, saved_path) in enumerate(results):
        if idx > 0:
            print()
        _print_coding_report(rep, saved_path)

    if comparison:
        print("\nSuite Comparison Summary")
        print("-" * 78)
        print(comparison["headline"])

    return 0 if all(r.get("passed") for r, _ in results) else 1


def _cmd_long_context_fixtures(args: argparse.Namespace) -> int:
    from vulcaris.long_context import fixture_summary

    summary = fixture_summary()
    if args.pack:
        summary["cases"] = [case for case in summary["cases"] if case["pack"] == args.pack]
        if not summary["cases"]:
            print("Unknown fixture pack.", file=sys.stderr)
            return 2
        summary["case_count"] = len(summary["cases"])
        summary["packs"] = [args.pack]
        summary["corpus_estimates"] = {args.pack: summary["corpus_estimates"][args.pack]}
    if args.json:
        print(json.dumps(summary, indent=2))
        return 0 if not summary["problems"] else 1
    print(f"Long-context fixtures: {summary['case_count']} cases, packs: {', '.join(summary['packs'])}")
    if summary["problems"]:
        print("PROBLEMS:")
        for problem in summary["problems"]:
            print(f"  - {problem}")
        return 1
    print("Structural validation: OK")
    print()
    print(f"{'case':<28} {'pack':<18} {'check':<18} {'rungs':<24} max_tokens")
    print("-" * 100)
    for case in summary["cases"]:
        rungs = ",".join(str(rung) for rung in case["rungs"])
        print(f"{case['id']:<28} {case['pack']:<18} {case['check']:<18} {rungs:<24} {case['max_tokens']}")
    print()
    print("Corpus estimates (tokens, documents only):")
    for pack, rungs in summary["corpus_estimates"].items():
        print(f"  {pack:<18} " + "  ".join(f"{rung}: {tokens}" for rung, tokens in rungs.items()))
    return 0


def _cmd_long_context(args: argparse.Namespace) -> int:
    from vulcaris.long_context import all_cases, resolve_configs, run_cancellation_study, run_study

    try:
        if args.export.exists():
            raise ValueError("Choose a new report path.")
        configs = resolve_configs(args.configs or ("short-f16" if args.cancellation else None))
        selected = None
        if args.cases == "all":
            selected = list(all_cases())
        elif args.cases is not None:
            wanted = {item.strip() for item in args.cases.split(",") if item.strip()}
            if not wanted:
                raise ValueError("Choose at least one case.")
            selected = [case for case in all_cases() if case.id in wanted]
            missing = wanted - {case.id for case in selected}
            if missing:
                print(f"Unknown case(s): {', '.join(sorted(missing))}", file=sys.stderr)
                return 2
        if args.cancellation:
            if len(configs) != 1:
                raise ValueError("Choose one cancellation configuration.")
            if args.budget_gib is not None:
                raise ValueError("Cancellation uses physical memory only.")
            report = run_cancellation_study(
                args.model_id,
                configs[0],
                iterations=args.iterations,
                window_tokens=args.window_tokens,
            )
        else:
            report = run_study(
                args.model_id,
                configs,
                cases=selected,
                windows=args.windows,
                budget_gib=args.budget_gib,
                runs=args.runs,
                include_responses=args.include_responses,
            )
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Long-context study: {exc}", file=sys.stderr)
        return 1

    output = args.export
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
    except OSError as exc:
        print(f"Cannot save study: {exc}", file=sys.stderr)
        return 1
    failed = report.get("launch_error") or any(
        row.get("status") == "error" or row.get("error") or
        (args.cancellation and not (row.get("phase_observed") and row.get("recovery_next_request_ok")))
        for row in report["results"]
    )
    code = 130 if report.get("interrupted") else int(bool(failed))
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
        return code
    if code:
        print("Interrupted or unverified trial. See the saved report for details.", file=sys.stderr)

    if report.get("schema", "").startswith(("vulcaris-long-cancellation", "benchlm-long-cancellation")):
        print(f"Cancellation study: {len(report.get('results', []))} trials")
        for row in report.get("results", []):
            print(
                f"  {row['mode']:<12} iter {row['iteration']} recovery={row['recovery_next_request_ok']} "
                f"observed={row.get('phase_observed')} idle_ms={row['stop_to_idle_ms']} recovery_ms={row['recovery_ms']}"
            )
        print(f"Saved locally: {output}")
        return code

    print("Long-context study")
    print("=" * 72)
    print(f"Model:  {report.get('model', {}).get('name', args.model_id)}")
    print(f"Mode:   {report.get('windows_mode')} | runs/case: {report.get('runs_per_case')}")
    print(f"{'config':<18} {'cases':>6} {'correct':>9} {'incorrect':>10} {'capacity':>9} {'unfinished':>11} {'errors':>7}")
    for config_id, data in report.get("summary", {}).get("by_config", {}).items():
        print(
            f"{config_id:<18} {data['cases']:>6} {data['correct']:>9} {data['incorrect']:>10} "
            f"{data['capacity_limited']:>9} {data['incomplete']:>11} {data['errors']:>7}"
        )
    print()
    print(report.get("summary", {}).get("outcome", ""))
    print(f"Saved locally: {output}")
    return code


def _cmd_diagnostics(args: argparse.Namespace) -> int:
    eng = BenchEngine()
    bundle = build_redacted_diagnostics(eng)
    req = urllib.request.Request(f"http://127.0.0.1:{args.port}/api/activity/summary")
    if eng.config.api_key.strip():
        req.add_header("Authorization", f"Bearer {eng.config.api_key.strip()}")
    try:
        with urllib.request.urlopen(req, timeout=1) as response:
            summary = json.load(response)
        bundle["api_activity"] = {**summary, "source": "running_server"}
    except (OSError, ValueError, TypeError):
        bundle["api_activity"]["source"] = "offline"
    text = json.dumps(bundle, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote redacted diagnostics bundle to {args.out}")
    else:
        print(text)
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    from vulcaris.server import serve_vulcaris

    return serve_vulcaris(
        model_id=args.model_id,
        host=args.host,
        port=args.port,
        gguf_path=args.gguf,
        mmproj_path=args.mmproj,
        context_length=args.context,
        kv_quant=args.kv_quant,
        reserve_gb=args.reserve_gb,
        open_ui=not args.no_browser,
        app_mode=args.app,
    )


def _cmd_terminal(args: argparse.Namespace) -> int:
    from vulcaris.terminal import run_terminal

    return run_terminal(args.port, attach=args.attach, color=not args.no_color)


def _cmd_mcp_folder(args: argparse.Namespace) -> int:
    from vulcaris.mcp_folder import create_folder_server

    try:
        server, endpoint = create_folder_server(args.folder, args.port)
    except (OSError, ValueError) as exc:
        print(f"Could not start the folder connector: {exc}", file=sys.stderr)
        return 1
    print("Paste this endpoint into MCP connector in your Private Space:", flush=True)
    print(endpoint, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    default_id = load_catalog()[0].id
    parser = argparse.ArgumentParser(
        prog="vulcaris",
        description="Vulcaris — Local AI workbench for chat, coding, and image analysis across GPU, RAM, and SSD.",
    )
    parser.add_argument("--version", action="version", version=f"vulcaris {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    p_mcp = sub.add_parser("mcp-folder", help="Share a selected folder as read-only MCP text resources")
    p_mcp.add_argument("folder", help="Existing folder to share")
    p_mcp.add_argument("--port", type=int, default=0, help="Loopback port (default: choose an available port)")
    p_mcp.set_defaults(func=_cmd_mcp_folder)

    p_hw = sub.add_parser("hardware", help="Inspect local GPU(s), RAM, CPU, and SSD resources")
    p_hw.set_defaults(func=_cmd_hardware)

    p_acc = sub.add_parser("acceleration", help="Check which GPUs and engines run models correctly on this PC")
    p_acc.add_argument("--check", action="store_true", help="Load a model on each device and measure it")
    p_acc.add_argument("--model", default=None, help="GGUF to check with (default: smallest installed model)")
    p_acc.add_argument("--install", choices=["vulkan"], default=None,
                       help="Install a pinned extra engine beside the main one, to check other GPUs")
    p_acc.add_argument("--dry-run", action="store_true", help="With --install, show the download without starting it")
    p_acc.set_defaults(func=_cmd_acceleration)

    p_setup = sub.add_parser("setup", help="Download and verify official llama-server binary for your GPU")
    p_setup.add_argument("--backend", choices=["auto", "cuda", "vulkan", "rocm", "metal", "cpu"], default="auto")
    p_setup.add_argument("--dry-run", action="store_true", help="Preview matching release without downloading")
    p_setup.set_defaults(func=_cmd_setup)

    p_list = sub.add_parser("list", help="List catalog + local GGUF models with fit ratings")
    p_list.add_argument("--capability", choices=["all", "chat", "coding", "vision"], default="all")
    p_list.add_argument("--context", type=int, default=8192)
    p_list.add_argument("--kv-quant", choices=["f16", "q8_0", "q4_0"], default="f16")
    p_list.set_defaults(func=_cmd_list)

    p_ins = sub.add_parser("inspect", help="Check a local .gguf before launch: integrity, architecture, memory, companions")
    p_ins.add_argument("gguf_path", help="Path to a local .gguf file")
    p_ins.add_argument("--mmproj", default=None, help="Vision projector to check with the model")
    p_ins.add_argument("--json", action="store_true", help="Print the full report as JSON")
    p_ins.add_argument("--verbose", action="store_true", help="Show details for passing checks too")
    p_ins.add_argument("--context", type=int, default=8192)
    p_ins.add_argument("--kv-quant", choices=["f16", "q8_0", "q4_0"], default="f16")
    p_ins.set_defaults(func=_cmd_inspect)

    p_look = sub.add_parser("lookup", help="Look up tested hardware configurations by GPU, VRAM, OS, model, and context")
    p_look.add_argument("--gpu", help="Exact GPU name, e.g. 'NVIDIA GeForce RTX 5070 Ti'")
    p_look.add_argument("--vram", type=float, help="Show configurations that fit in this much GPU memory (GiB)")
    p_look.add_argument("--os", help="Operating system, e.g. 'Windows 11'")
    p_look.add_argument("--model", help="Model id or name fragment, e.g. qwen3")
    p_look.add_argument("--context", type=int, help="Minimum tested context length")
    p_look.add_argument("--workload", choices=["started", "coding_suite", "multi_file", "tool_calls", "long_prompt", "within_budget"])
    p_look.add_argument("--completed", action="store_true", help="Only configurations that completed the workload")
    p_look.add_argument("--all-runs", action="store_true", help="Include superseded runs of the same configuration")
    p_look.add_argument("--json", action="store_true")
    p_look.set_defaults(func=_cmd_lookup)

    p_sbx = sub.add_parser("sandbox-check", help="Verify that generated code runs isolated from the network and your files")
    p_sbx.add_argument("--json", action="store_true")
    p_sbx.set_defaults(func=_cmd_sandbox_check)

    p_place = sub.add_parser(
        "placement", help="Show or run the check that keeps Vulcaris at least as fast as llama.cpp's own fit",
    )
    p_place.add_argument("--check", metavar="MODEL", help="Start MODEL with the faster placement, timing both if needed")
    p_place.add_argument("--context", type=int, default=None)
    p_place.add_argument("--kv-quant", choices=["f16", "q8_0", "q4_0"], default=None)
    p_place.add_argument("--reset", action="store_true", help="Forget saved results so the next start measures again")
    toggle = p_place.add_mutually_exclusive_group()
    toggle.add_argument("--on", action="store_true", help="Run the check on first launch (default)")
    toggle.add_argument("--off", action="store_true", help="Always use Vulcaris placement")
    p_place.add_argument("--json", action="store_true")
    p_place.set_defaults(func=_cmd_placement)

    p_plan = sub.add_parser("plan", help="Show tiered GPU/RAM/SSD execution plan for a model or .gguf")
    p_plan.add_argument("model_id", help="Model ID from `vulcaris list` or path to a .gguf file")
    p_plan.add_argument("--context", type=int, default=8192)
    p_plan.add_argument("--kv-quant", choices=["f16", "q8_0", "q4_0"], default="f16")
    p_plan.add_argument("--reserve-gb", type=float, default=0, help="Target free GPU memory in GiB")
    p_plan.add_argument("--input-tokens", type=int, help="Rendered input size, including history and template")
    p_plan.add_argument("--output-tokens", type=int, help="Tokens to reserve for the answer")
    p_plan.set_defaults(func=_cmd_plan)

    p_update = sub.add_parser("update-check", help="Compare your benchmarks with the same setup on an earlier version or engine")
    p_update.set_defaults(func=_cmd_update_check)

    p_status = sub.add_parser("status", help="Show the running model, its exact engine command and each setting's effect")
    p_status.add_argument("--port", type=int, default=4141, help="Port of the running Vulcaris server")
    p_status.add_argument("--json", action="store_true")
    p_status.set_defaults(func=_cmd_status)

    p_disc = sub.add_parser("discover", help="Search Hugging Face, review a GGUF repository and download a checked file")
    p_disc.add_argument("repo", nargs="?", default="", help="Search words, or owner/name of a repository to review")
    p_disc.add_argument("--download", default=None, metavar="N|recommended",
                        help="Download file N from the review list, or the recommended one")
    p_disc.set_defaults(func=_cmd_discover)

    p_pull = sub.add_parser("pull", help="Download a catalog GGUF model (and vision mmproj) from Hugging Face")
    p_pull.add_argument("model_id", help="Model ID from `vulcaris list`")
    p_pull.set_defaults(func=_cmd_pull)

    p_rm = sub.add_parser("rm", help="Delete downloaded GGUF weights (and vision mmproj / partial files) for a model")
    p_rm.add_argument("model_id", help="Model ID from `vulcaris list`")
    p_rm.set_defaults(func=_cmd_rm)

    p_run = sub.add_parser("run", help="Launch Vulcaris Desktop UI and OpenAI/Anthropic local APIs")
    p_run.add_argument("model_id", nargs="?", default=None, help="Model to start (default: the one saved in setup)")
    p_run.add_argument("--host", default="127.0.0.1")
    p_run.add_argument("--port", type=int, default=4141)
    p_run.add_argument("--gguf", default=None, help="Path to a local .gguf model file")
    p_run.add_argument("--mmproj", default=None, help="Path to a vision .gguf projector file")
    p_run.add_argument("--context", type=int, default=None, help="Target context window")
    p_run.add_argument("--kv-quant", choices=["f16", "q8_0", "q4_0"], default=None)
    p_run.add_argument("--app", action="store_true", help="Open in chromeless desktop app window (Edge/Chrome)")
    p_run.add_argument("--no-browser", action="store_true", help="Do not auto-open the UI")
    p_run.add_argument("--reserve-gb", type=float, default=0, help="Target free GPU memory in GiB")
    p_run.set_defaults(func=_cmd_run)

    p_terminal = sub.add_parser("terminal", help="Open the interactive local terminal workspace")
    p_terminal.add_argument("--port", type=int, help="Local API port (defaults to Vulcaris's configured port)")
    p_terminal.add_argument("--attach", action="store_true", help="Chat with or monitor an already-running Vulcaris server")
    p_terminal.add_argument("--no-color", action="store_true", help="Use plain text colors in the terminal workspace")
    p_terminal.set_defaults(func=_cmd_terminal)

    p_connect = sub.add_parser("connect", help="Print setup snippets for coding tools (and optionally test)")
    p_connect.add_argument("--port", type=int, default=4141)
    p_connect.add_argument("--model", default=default_id)
    p_connect.add_argument("--check", action="store_true", help="Send live chat + tool-call probes")
    p_connect.set_defaults(func=_cmd_connect)

    p_engine = sub.add_parser("engine", help="Show, update with a speed check, or roll back the llama.cpp engine")
    p_engine.add_argument("action", choices=["status", "check", "update", "rollback"])
    p_engine.add_argument("--model", default=None, help="Catalog chat model to measure both engines with")
    p_engine.add_argument("--unchecked", action="store_true", help="Install without measuring (not recommended)")
    p_engine.set_defaults(func=_cmd_engine)

    p_suite = sub.add_parser("tool-suite", help="Score tool calling on the running model with repeated OpenAI and Anthropic tasks")
    p_suite.add_argument("--port", type=int, default=4141)
    p_suite.add_argument("--model", default=default_id)
    p_suite.add_argument("--repeats", type=int, default=DEFAULT_REPEATS,
                         help="Runs per task. The first is at temperature 0, the rest sampled at 0.7.")
    p_suite.add_argument("--json", action="store_true")
    p_suite.set_defaults(func=_cmd_tool_suite)

    p_chat = sub.add_parser("chat", help="Start a streaming interactive terminal chat")
    p_chat.add_argument("model_id", nargs="?", default=default_id)
    p_chat.add_argument("--gguf", default=None)
    p_chat.set_defaults(func=_cmd_chat)

    p_rec = sub.add_parser("recommend", help="Get one authoritative model + context recommendation for this machine")
    p_rec.add_argument("--workload", choices=["coding", "chat", "vision"], default="coding")
    p_rec.add_argument("--kv-quant", choices=["f16", "q8_0", "q4_0"], help="Override automatic cache precision")
    p_rec.add_argument("--model-id", help="Keep this model fixed")
    p_rec.add_argument("--input-tokens", type=int, help="Full rendered prompt including history and template")
    p_rec.add_argument("--output-tokens", type=int, help="Space for the answer")
    p_rec.add_argument("--reserve-gb", type=float, default=0, help="Extra GPU reserve in GiB")
    p_rec.add_argument("--json", action="store_true", help="Output JSON")
    p_rec.set_defaults(func=_cmd_recommend)

    p_bench = sub.add_parser("bench", help="Run a reproducible local benchmark (cold + warm follow-up)")
    p_bench.add_argument("model_id", nargs="?", default=None)
    p_bench.add_argument("--json", action="store_true", help="Output versioned JSON report")
    p_bench.set_defaults(func=_cmd_bench)

    queue = sub.add_parser("queue-study", help="Time synthetic requests with a free or occupied llama.cpp slot")
    queue.add_argument("model_id", help="Installed catalog text model")
    queue.add_argument("--export", type=Path, required=True, help="New local JSON file")
    queue.set_defaults(func=_cmd_queue_study)

    desktop = sub.add_parser("desktop-study", help="Measure Windows message delay and prompt latency under simulated VRAM pressure")
    desktop.add_argument("model_id", help="Installed dense text model on a single Windows CUDA GPU")
    desktop.add_argument("--reverse", action="store_true", help="Reverse thread and prompt order for a second study")
    desktop.add_argument("--export", type=Path, required=True, help="New local JSON file")
    desktop.set_defaults(func=_cmd_desktop_study)

    long_context = sub.add_parser(
        "long-context",
        help="Run the long-context accuracy/placement study (fixtures, GPU vs hybrid, cancellation)",
    )
    long_context.add_argument("model_id", help="Installed catalog text model ID")
    long_context.add_argument(
        "--configs",
        default=None,
        help="Comma-separated configs: short-f16, fit13-f16, long-f16, max-f16, full-8k-q8, full-16k-q4, full-32k-q4, hybrid-16k-q8, hybrid-32k-q8, or ctx<N>:reserve<R>",
    )
    long_context.add_argument(
        "--windows",
        choices=("control", "medium", "matched", "extended", "scale"),
        default="matched",
        help="Fixed corpus targets of about 2K, 4K, 8K or 16K. Scale varies the corpus by configuration.",
    )
    long_context.add_argument("--budget-gib", type=float, help="Simulate the same free GPU memory for every accuracy trial")
    long_context.add_argument("--runs", type=int, default=1, help="Repeated runs per case and config (default: 1)")
    long_context.add_argument("--cases", help="Comma-separated case IDs or 'all' including reef and eclipse (default: original 18)")
    long_context.add_argument("--export", type=Path, required=True, help="New local JSON report")
    long_context.add_argument("--include-responses", action="store_true", help="Include up to 1,200 characters of each synthetic response")
    long_context.add_argument("--cancellation", action="store_true", help="Run cancellation/recovery instead of the accuracy matrix")
    long_context.add_argument("--iterations", type=int, default=3, help="Cancellation iterations (default: 3)")
    long_context.add_argument("--window-tokens", type=int, default=4096, help="Approximate cancellation input size")
    long_context.add_argument("--json", action="store_true", help="Print the full JSON report to stdout")
    long_context.set_defaults(func=_cmd_long_context)

    fixtures = sub.add_parser("long-context-fixtures", help="Validate and list the long-context study fixtures")
    fixtures.add_argument("--pack", help="Limit output to one pack")
    fixtures.add_argument("--json", action="store_true", help="Machine-readable output")
    fixtures.set_defaults(func=_cmd_long_context_fixtures)

    p_hw_bench = sub.add_parser("bench-hardware", help="Compare Vulcaris and pinned llama.cpp on coding, tools, and context")
    p_hw_bench.add_argument("--batch-study", action="store_true", help="Include native batch tuning and long prompts")
    p_hw_bench.add_argument("--native-study", type=int, choices=range(6, 31), metavar="SESSIONS",
                            help="Tune native threads then run 6 to 30 fresh five-pair sessions against a saved preset")
    p_hw_bench.add_argument("--candidate", choices=["default", "plan", "balanced", "quality", "max_speed"])
    p_hw_bench.add_argument("--execute-checks", action="store_true",
                            help="Run generated Python in verified Windows AppContainer for paired coding or coding batch studies")
    p_hw_bench.add_argument("--paired-task", choices=["chat", "coding"])
    p_hw_bench.add_argument("--order-seed", type=int, help="Replay the five-pair launch order")
    p_hw_bench.add_argument("--runtime-sha256", help="Require a matching paired runtime digest")
    p_hw_bench.add_argument("--paired", action="store_true", help="Screen native auto-fit against the selected candidate with --export")
    p_hw_bench.add_argument("model_id", help="Installed text model ID or GGUF path")
    p_hw_bench.add_argument("--budget", choices=[8, 12], type=int, action="append", help="VRAM budget in GiB, repeat for both. Default: 8 and 12")
    p_hw_bench.add_argument("--duration", type=int, choices=(60, 300), default=0,
                            help="Seconds of sustained inference with --export (default: nine replies)")
    p_hw_bench.add_argument("--export", type=Path, metavar="FILE", help="Run a native chat benchmark on an installed catalog ID and save redacted JSON locally")
    p_hw_bench.add_argument("--context", type=int, help="Tokens (default 2048 for export, 16384 for comparison)")
    p_hw_bench.add_argument("--kv-quant", choices=["f16", "q8_0", "q4_0"])
    p_hw_bench.add_argument("--headroom-gib", type=float, help="Leave additional room inside the nominal VRAM budget")
    p_hw_bench.add_argument("--llama-server", type=Path, help="Path to pinned build b13171. Default: installed engine")
    p_hw_bench.add_argument("--output-dir", type=Path, help="Directory for benchmark reports")
    p_hw_bench.add_argument("--json", action="store_true", help="Print the complete comparison as JSON")
    p_hw_bench.set_defaults(func=_cmd_bench_hardware)

    p_diag = sub.add_parser("diagnostics", help="Export a credential-redacted diagnostics bundle")
    p_diag.add_argument("--out", default=None, help="Optional file path to save JSON")
    p_diag.add_argument("--port", type=int, default=4141, help="Loopback port of the running Vulcaris server")
    p_diag.set_defaults(func=_cmd_diagnostics)

    p_find = sub.add_parser("finder", help="Hardware Finder: compare measured profiles and estimates for any PC")
    p_find.add_argument("--vram", type=float, default=None, help="Override GPU VRAM in GB to simulate another machine")
    p_find.add_argument("--ram", type=float, default=None, help="Override system RAM in GB")
    p_find.add_argument("--workload", choices=["all", "coding", "chat", "vision"], default="all")
    p_find.add_argument("--context", type=int, default=8192)
    p_find.add_argument("--kv-quant", choices=["f16", "q8_0", "q4_0"], default="f16")
    p_find.add_argument("--json", action="store_true")
    p_find.set_defaults(func=_cmd_finder)

    p_cal = sub.add_parser("calibrate", help="Measure real load time, TTFT, tok/s, and peak VRAM and save a Launch Profile")
    p_cal.add_argument("model_id", nargs="?", default=default_id)
    p_cal.add_argument("--context", type=int, default=8192)
    p_cal.add_argument("--kv-quant", choices=["f16", "q8_0", "q4_0"], help="Override the selected runtime profile for this run")
    p_cal.add_argument("--reserve-gb", type=float, default=0.0, help="Reserve this much GPU memory")
    p_cal.add_argument("--prompt-file", help="Include this UTF-8 file in both calibration turns")
    p_cal.add_argument("--upstream-port", type=int, default=4148)
    p_cal.add_argument("--json", action="store_true")
    p_cal.set_defaults(func=_cmd_calibrate)

    p_eval = sub.add_parser("eval-coding", help="Run the reproducible multi-task local coding benchmark suite")
    p_eval.add_argument("model_id", nargs="?", default=default_id)
    p_eval.add_argument("--compare", default=None, help="Optional second installed model ID to compare on the same suite")
    p_eval.add_argument(
        "--task",
        choices=["all", *TASKS_BY_ID.keys()],
        default="all",
        help="Run the full 3-task v2 suite ('all') or one specific task ID",
    )
    p_eval.add_argument("--max-turns", type=int, default=2, help="Maximum attempts per task (1-4)")
    p_eval.add_argument("--reserve-gb", type=float, default=0, help="Target free GPU memory in GiB")
    p_eval.add_argument("--context", type=int, default=8192)
    p_eval.add_argument("--kv-quant", choices=["f16", "q8_0", "q4_0"], help="Override the selected runtime profile for this run")
    p_eval.add_argument("--history", action="store_true", help="List saved coding benchmark reports without running inference")
    p_eval.add_argument("--upstream-port", type=int, default=4149)
    p_eval.add_argument("--json", action="store_true")
    p_eval.set_defaults(func=_cmd_eval_coding)

    vision = sub.add_parser("eval-vision", help="Replay a grounded festival schedule case")
    vision.add_argument("model_id", nargs="?", default="qwen2.5-vl-7b")
    vision.add_argument("--variant", choices=TIMES, default="saturday")
    vision.add_argument("--upstream-port", type=int, default=4153)
    vision.add_argument("--json", action="store_true")
    vision.add_argument("--reserve-gb", type=float, default=0, help="Target free GPU memory in GiB")
    vision.set_defaults(func=_cmd_eval_vision)

    case_cmd = sub.add_parser("case", help="Create, replay, and exchange versioned local Q&A, vision, and coding cases")
    case_cmd.set_defaults(func=_cmd_case)
    actions = case_cmd.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    cc = actions.add_parser("create-coding", help="Create a personal coding case verified inside the isolated sandbox")
    cc.add_argument("--name", required=True, help="Short descriptive name for the coding case")
    cc.add_argument("--prompt", required=True, help="Coding task prompt sent to the model")
    cc.add_argument("--check", action="append", required=True, help="Python check expression or 'raises ValueError: ...' (repeatable)")
    cc.add_argument("--file", type=Path, action="append", help="Optional starter/readonly .py file(s)")
    cc.add_argument("--readonly-file", type=Path, action="append", help="Add a read-only caller or helper (repeatable)")
    cc.add_argument("--dry-run", action="store_true", help="Grade starter files in the sandbox before saving")
    cc.add_argument("--editable", action="append", help="Target editable .py filename(s) (defaults to starter filenames or solution.py)")
    imp = actions.add_parser("import")
    imp.add_argument("file", type=Path)
    exp = actions.add_parser("export")
    exp.add_argument("case_id")
    exp.add_argument("file", type=Path)
    exp.add_argument("--include-sources", action="store_true")
    replay = actions.add_parser("run")
    replay.add_argument("case_id")
    replay.add_argument("models", nargs="+")
    replay.add_argument("--reserve-gb", type=float, default=0)
    replay.add_argument("--upstream-port", type=int, default=4153)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
