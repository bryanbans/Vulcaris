"""Local HTTP server for Vulcaris Desktop UI, OpenAI API, Anthropic API (with SSE), chat storage, and auth hardening."""

from __future__ import annotations

import base64
import contextlib
import json
import os
import secrets
import select
import shutil
from http.client import HTTPException
import socket
import subprocess
import sys
import threading
import sqlite3
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from vulcaris.airlock import AIRLOCK, AirlockBlockedError
from vulcaris.mcp_connector import connector_action, connector_endpoint
from vulcaris.bench import build_redacted_diagnostics
from vulcaris.calibrate import calibrate_model
from vulcaris import assistant_builder, config_trial, corrections, decisions, report_card, staff_copy
from vulcaris.optimize import Optimizer, recommendation
from vulcaris.memory import memories
from vulcaris.knowledge import Knowledge
from vulcaris.workflows import Workflows
from vulcaris.projects import Projects
from vulcaris.engine import BenchEngine, ResponsesUnavailable, build_integration_snippets
from vulcaris.routing import route
from vulcaris.documents import extract_document, page_preview, MAX_FILE_BYTES, ScanNeedsVision
from vulcaris.redactor import redact_sensitive_text
from vulcaris import arena, scan_table
from vulcaris.sample_packs import get_sample_packs_metadata, instantiate_sample_space
from vulcaris.sandbox import run_isolated_script
from vulcaris.spaces import (
    add_pin_to_space,
    add_source_to_space,
    VALID_MODES,
    create_or_update_space,
    delete_pin_from_space,
    delete_space,
    format_space_brief_markdown,
    list_spaces,
    load_space,
    remove_source_from_space,
    render_space_pdf_page,
    retrieve_relevant_pages,
    space_index_path,
    space_exists,
    save_space_connector,
    update_pin_in_space,
)
from vulcaris.cases import (
    MAX_BUNDLE,
    digest,
    export_bundle,
    get_case,
    import_bundle,
    read_records,
    recommend,
    save_case,
    summarize_case_comparison,
    validate_case,
)
from vulcaris.storage import chats_dir, vulcaris_home, spaces_dir
from vulcaris.eval_vision import festival_case, run_vision_eval
from vulcaris.eval_profiles import compare_runtime_profiles
from vulcaris.runtime_profiles import RUNTIME_PROFILES
from vulcaris.eval_coding import (
    SUITE_ID,
    SUITE_VERSION,
    classify_coding_report,
    dry_run_personal_coding_case,
    get_suite_metadata,
    is_coding_report,
    list_eval_reports,
    recommend_coding_setup,
    run_coding_eval,
    run_personal_coding_case,
    summarize_coding_comparison,
)
from vulcaris.benchmark_lookup import query as benchmark_query
from vulcaris.finder import query_hardware_finder
from vulcaris.gguf_check import check_gguf
from vulcaris.placement import clear_results as clear_placement_results
from vulcaris.hardware import engine_hardware, installed_engine_backend
from vulcaris.manifest import load_manifest, recommend_for_hardware
from vulcaris.models import load_catalog
from vulcaris.planner import plan_execution, plan_workload
from vulcaris.profiles import list_profiles
from vulcaris.setup_engine import bootstrap_llama_server
from vulcaris.storage import REASONING_CHOICES, SPECULATIVE_CHOICES, delete_chat, list_chats, load_chat, save_chat, save_config
from vulcaris import acceleration
from vulcaris.monitor import ResourceMonitor
from vulcaris.scheduler import Admission, QueueFull
from vulcaris.telemetry import API_PATHS, RequestMetrics, client_label, current_request
from vulcaris.verify_tools import verify_external_coding_workflows


def _ui_root() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "vulcaris" / "ui"
    return Path(__file__).resolve().parent / "ui"


UI_INDEX_PATH = _ui_root() / "index.html"
UI_LOGO_PATH = _ui_root() / "logo.svg"
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _open_desktop_window(url: str, app_mode: bool = False) -> None:
    if app_mode and os.name == "nt":
        candidates = [
            shutil.which("msedge"),
            shutil.which("chrome"),
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        ]
        for exe in candidates:
            if exe and Path(exe).is_file():
                try:
                    subprocess.Popen([exe, f"--app={url}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
                except OSError:
                    pass
    webbrowser.open(url)


def _create_handler(
    engine: BenchEngine,
    host: str,
    port: int,
    chats_root: Path | None = None,
    spaces_root: Path | None = None,
    knowledge=None,
    workflows=None,
):
    from vulcaris.discovery import Discovery, search
    discovery = Discovery()
    setup_lock = threading.Lock()
    setup_progress = {}

    def report_setup(snapshot):
        nonlocal setup_progress
        setup_progress = snapshot

    local_only = host in _LOOPBACK_HOSTS

    projects = None
    projects_lock = threading.Lock()
    eval_lock = threading.Lock()
    optimizer = Optimizer(engine, eval_lock)
    coding_job_lock = threading.Lock()
    coding_job: dict[str, Any] = {
        "running": False,
        "phase": "idle",
        "model_index": 0,
        "models_total": 0,
        "current_model_id": None,
        "current_model_name": None,
        "task_id": None,
        "task_title": None,
        "task_index": 0,
        "task_total": 0,
        "attempt": 0,
        "max_attempts": 0,
        "completed_reports": [],
        "comparison": None,
        "profile_comparison": False,
        "current_profile": None,
        "error": None,
    }

    setup_lock = threading.Lock()
    setup_job: dict[str, Any] = {"running": False, "kind": None, "done": 0, "total": 0, "check": None,
                                 "profile": None, "phase": None, "error": None, "cancel": False, "result": None}

    def _setup_checks() -> list[dict[str, Any]]:
        """The sample task, then the newest saved checks that still match their files."""
        checks = [{"id": config_trial.SAMPLE, "kind": "sample", "name": "Print shop sample"}]
        for record in corrections.records():
            if len(checks) > config_trial.MAX_USER_CHECKS:
                break
            space = load_space(record["space_id"], base_dir=spaces_root) if record.get("space_id") else None
            if record.get("space_id") and (space is None or corrections.review(record, space)):
                continue
            version = corrections.current(record)
            question = " ".join(version["question"].split())
            short = question if len(question) <= 70 else question[:70].rstrip() + "\u2026"
            checks.append({"id": record["id"], "kind": "correction", "name": "\u201c" + short + "\u201d"})
        return checks

    def _run_setup_check(check: dict[str, Any], kv: str, model_id: str, context: int, reserve: float):
        root = vulcaris_home() / "setup-checks" / "runs"
        if check["kind"] == "sample":
            report, _ = run_vision_eval(engine, model_id, "personal", evals_root=root,
                                        personal_case=report_card.print_shop_case(), reserve_gb=reserve,
                                        context_length=context, kv_quant=kv, case_id=report_card.PRINT_SHOP,
                                        loose=True)
            return report
        record = corrections.get(check["id"])
        version = corrections.current(record)
        report, _ = run_vision_eval(engine, model_id, "personal", evals_root=root,
                                    personal_case=corrections.case_for_version(version), reserve_gb=reserve,
                                    context_length=context, kv_quant=kv, case_id=corrections.PREFIX + record["id"],
                                    checker=corrections.checker(version),
                                    extra={"task": "correction", "correction_version": version["version"]})
        return report

    def _launch_profile(model_id: str, context: int, reserve: float, profile: str) -> None:
        engine.launch(model_id, reuse=True, context_length=context, reserve_gb=reserve, gpu_offload=True,
                      automatic=True, parallel=engine.config.parallel_requests, runtime_profile=profile,
                      placement=engine.placement_mode())
        deadline = time.monotonic() + 240
        while engine.state.lifecycle == "loading" and time.monotonic() < deadline:
            time.sleep(0.2)
        if engine.state.lifecycle != "ready":
            raise ValueError(engine.state.last_error or "The model did not finish loading.")

    def _set_profile(profile: str) -> None:
        from dataclasses import replace
        updated = replace(engine.config, runtime_profile=profile)
        save_config(updated)
        engine.config = updated

    def _setup_progress(event: dict[str, Any]) -> None:
        with setup_lock:
            setup_job.update({k: event.get(k) for k in ("done", "total", "check", "profile", "phase")})

    def _setup_thread(kind: str, work: Callable[[], Any]) -> None:
        def body():
            try:
                result = work()
                with setup_lock:
                    setup_job["result"] = result
            except (OSError, ValueError, KeyError, RuntimeError) as exc:
                with setup_lock:
                    setup_job["error"] = str(exc)
            finally:
                with setup_lock:
                    setup_job["running"] = False
                eval_lock.release()
        with setup_lock:
            setup_job.update(running=True, kind=kind, done=0, total=0, check=None, profile=None, phase=None,
                             error=None, cancel=False, result=None)
        threading.Thread(target=body, daemon=True).start()

    def _setup_state() -> dict[str, Any]:
        with setup_lock:
            job = {k: v for k, v in setup_job.items() if k != "result"}
        return {"job": job, "trial": config_trial.latest(), "previous": config_trial.previous(),
                "last_revert": config_trial.last_revert(), "profile": engine.config.runtime_profile,
                "checks": [c["name"] for c in _setup_checks()]}

    monitor = ResourceMonitor(engine)
    accel_job = acceleration.CheckJob()
    admission = getattr(engine, "admission", None) or Admission(lambda: None)

    if workflows:
        workflows.busy = lambda: bool(eval_lock.locked() or coding_job["running"] or
                                      (projects and projects.data["queue"]) or
                                      getattr(getattr(engine, "api_activity", None), "active", False))
        if workflows.path.exists():
            workflows.start()

    def _build_coding_dashboard_payload() -> dict[str, Any]:
        all_reports = list_eval_reports()
        coding_reports: list[dict[str, Any]] = []
        for r in all_reports:
            if is_coding_report(r):
                coding_reports.append({**r, "report_meta": classify_coding_report(r)})

        # Find latest two distinct model runs on the current v2 full suite for comparison
        suite_by_model: list[dict[str, Any]] = []
        seen_models: set[str] = set()
        for r in coding_reports:
            if (
                r.get("mode") == "suite"
                and r.get("suite_id") == SUITE_ID
                and r.get("suite_version") == SUITE_VERSION
                and r.get("model_id")
                and r["model_id"] not in seen_models
            ):
                seen_models.add(r["model_id"])
                suite_by_model.append(r)
                if len(suite_by_model) == 2:
                    break

        auto_comparison = None
        if len(suite_by_model) == 2:
            with contextlib.suppress(ValueError):
                auto_comparison = summarize_coding_comparison(suite_by_model[0], suite_by_model[1])

        with coding_job_lock:
            job_snap = dict(coding_job)
            job_snap["completed_reports"] = list(coding_job["completed_reports"])

        return {
            "suite": get_suite_metadata(),
            "job": job_snap,
            "recommendation": recommend_coding_setup(coding_reports),
            "latest_comparison": job_snap.get("comparison") or auto_comparison,
            "latest_profile_comparison": next(
                (r for r in all_reports if r.get("kind") == "runtime_profile_comparison"), None
            ),
            "reports": coding_reports[:16],
        }

    class BenchHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def parse_request(self) -> bool:
            self._body_read = False
            return super().parse_request()

        def _discard_unread_body(self) -> None:
            """Read a refused request's small body first. Closing a socket with unread data makes
            Windows reset the connection, and the client can lose the reply."""
            if getattr(self, "_body_read", True) or self.command not in ("POST", "PUT", "PATCH", "DELETE"):
                return
            self._body_read = True
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if not 0 < length <= 1024 * 1024:
                self.close_connection = length != 0
                return
            try:
                self.rfile.read(length)
            except OSError:
                self.close_connection = True

        def _bound_port(self) -> int:
            return int(self.server.server_address[1]) if getattr(self, "server", None) else port

        def _local_authorities(self):
            return {f"{name}:{self._bound_port()}" for name in ("localhost", "127.0.0.1", "[::1]")}

        def _check_host(self) -> bool:
            if local_only and (len(self.headers.get_all("Host", [])) != 1
                               or self.headers.get("Host") not in self._local_authorities()):
                self._send_json({"error": "Open Vulcaris on this computer."}, HTTPStatus.FORBIDDEN)
                return False
            return True

        def _cors_origin(self) -> str:
            origin = self.headers.get("Origin", "")
            if not local_only and engine.config.api_key.strip() and urlparse(self.path).path.startswith("/v1/"):
                return origin or "*"
            if origin in {"http://" + name for name in self._local_authorities()}:
                return origin
            return f"http://127.0.0.1:{self._bound_port()}"

        def _check_auth(self) -> bool:
            required = engine.config.api_key.strip()
            if not required:
                return local_only or self._deny_auth()
            auth = self.headers.get("Authorization", "")
            x_key = self.headers.get("x-api-key", "")
            if auth == f"Bearer {required}" or x_key == required:
                return True
            return self._deny_auth()

        def _deny_auth(self) -> bool:
            self._send_json({"error": "Unauthorized"}, HTTPStatus.UNAUTHORIZED)
            return False

        def _send_json(self, data: Any, status: int = HTTPStatus.OK, extra_headers: dict | None = None) -> None:
            body = json.dumps(data).encode("utf-8")
            if status >= 400:
                self._discard_unread_body()
            self.send_response(status)
            for name, value in (extra_headers or {}).items():
                self.send_header(name, value)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", self._cors_origin())
            self.send_header(
                "Access-Control-Allow-Headers",
                "Content-Type, Authorization, x-api-key, anthropic-version, anthropic-beta",
            )
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            try:
                self.end_headers()
                self.wfile.write(body)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                # A Studio tab can close while a background status poll is in flight.
                self.close_connection = True

        def _send_html(self, html: str) -> None:
            body = html.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            self._body_read = True
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_OPTIONS(self) -> None:  # noqa: N802
            if not self._check_host():
                return
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Access-Control-Allow-Origin", self._cors_origin())
            self.send_header(
                "Access-Control-Allow-Headers",
                "Content-Type, Authorization, x-api-key, anthropic-version, anthropic-beta",
            )
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            self.end_headers()

        def do_DELETE(self) -> None:  # noqa: N802
            if not self._check_host() or not self._check_auth() or not self._local_admin():
                return
            path = urlparse(self.path).path
            if path.startswith("/api/chats/"):
                cid = path.split("/api/chats/", 1)[1]
                try:
                    ok = delete_chat(cid, base_dir=chats_root)
                    self._send_json({"deleted": ok})
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return
            if path.startswith("/api/spaces/"):
                from urllib.parse import unquote
                sid = unquote(path.split("/api/spaces/", 1)[1])
                try:
                    if not space_exists(sid, spaces_root):
                        self._send_json({"deleted": False})
                        return
                    if self.headers.get("Origin") not in (None, "http://" + self.headers.get("Host", "")):
                        self._send_json({"error": "Open Studio on this computer."}, 403)
                        return
                    if (vulcaris_home() / "memory.sqlite3").exists():
                        memories(vulcaris_home(), "workspace:" + sid, {"action": "clear"})
                    corrections.delete_for_space(sid)
                    doomed = load_space(sid, base_dir=spaces_root) or {}
                    if workflows and (doomed.get("assistant") or {}).get("workflow"):
                        workflows.forget_space(sid)
                    if knowledge:
                        with knowledge.lock:
                            knowledge.unlink(sid)
                            ok = delete_space(sid, base_dir=spaces_root)
                    else:
                        ok = delete_space(sid, base_dir=spaces_root)
                    self._send_json({"deleted": ok})
                except (ValueError, OSError) as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return
            if path.startswith("/api/models/") and optimizer.state["running"]:
                self._send_json({"error": "Finish the comparison first."}, 409)
                return
            if path.startswith("/api/models/"):
                from urllib.parse import unquote
                mid = unquote(path.split("/api/models/", 1)[1])
                try:
                    model = engine.resolve_model(mid)
                    if model.source == "imported":
                        self._send_json(
                            {"error": "Vulcaris doesn't delete files you opened from your own folders. "
                                      "Use Remove from list instead."},
                            HTTPStatus.CONFLICT,
                        )
                        return
                    if engine.state.active_model and engine.state.active_model.id == model.id:
                        engine.stop()
                    res = engine.downloads.delete_model_files(model)
                    engine.refresh_hardware()
                    self._send_json({"deleted": bool(res["deleted_files"]), **res})
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
                except OSError as exc:
                    self._send_json({"error": f"Failed to delete model files: {exc}"}, HTTPStatus.CONFLICT)
                return
            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)

            if not self._check_host():
                return
            if path in ("/", "/index.html"):
                if UI_INDEX_PATH.exists():
                    self._send_html(UI_INDEX_PATH.read_text(encoding="utf-8"))
                else:
                    self._send_html("<h1>Vulcaris UI missing</h1>")
                return

            if path == "/projects":
                body = (UI_INDEX_PATH.parent / "projects.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("X-Frame-Options", "SAMEORIGIN")
                self.send_header("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'self'")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path in ("/preferences.js", "/setup.js", "/optimize.js", "/documents.js", "/memory.js", "/knowledge.js", "/workflows.js", "/evidence.js", "/monitor.js"):
                body = (UI_INDEX_PATH.parent / path[1:]).read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/javascript; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path in ("/logo.svg", "/favicon.svg"):
                if UI_LOGO_PATH.exists():
                    body = UI_LOGO_PATH.read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "image/svg+xml")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(HTTPStatus.NOT_FOUND)
                    self.end_headers()
                return

            if path == "/api/health":
                self._send_json({"ok": True, "backend_mode": engine.state.backend_mode, "lifecycle": engine.state.lifecycle})
                return

            # Static assets and health above are public. Only the model API is remote.
            if path != "/v1/models":
                if not local_only and not self._check_auth():
                    return
                if not self._local_admin():
                    return

            if path == "/api/setup/progress":
                self._send_json(setup_progress)
                return

            if path == "/api/scan-table/image":
                try:
                    image = scan_table.image_path(query.get("table", [""])[0], query.get("name", [""])[0])
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 404)
                    return
                body = image.read_bytes()
                kind = {".jpg": "jpeg", ".jpeg": "jpeg"}.get(image.suffix.lower(), image.suffix.lower()[1:])
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/" + kind)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/api/hardware":
                if query.get("refresh", ["0"])[0] == "1":
                    engine.refresh_hardware()
                self._send_json(dict(engine.hardware.to_dict(), engine_backend=installed_engine_backend(engine.hardware)))
                return

            if path == "/api/config":
                cfg = engine.config.to_dict()
                if cfg.get("api_key"):
                    cfg["api_key"] = "***SET***"
                self._send_json(cfg)
                return

            if path == "/api/status":
                self._send_json(engine.status())
                return

            if path == "/api/downloads":
                self._send_json({"jobs": engine.downloads.list_jobs()})
                return

            if path == "/api/manifest":
                self._send_json(load_manifest())
                return

            if path == "/api/recommend":
                wl = query.get("workload", ["coding"])[0]
                kv_q = query.get("kv_quant", [None])[0]
                engine.refresh_hardware()
                try:
                    reserve = float(query.get("reserve_gb", ["0"])[0])
                    selected = query.get("model_id", [""])[0]
                    if query.get("discover") == ["1"]:
                        from dataclasses import replace as _adjust
                        hw = engine_hardware(engine.hardware)
                        if query.get("gpu") == ["0"]:
                            hw = _adjust(hw, gpu_backend="cpu", gpu_vram_gb=0, gpus=[])
                        space = shutil.disk_usage(engine.config.models_dir).free / 2**30
                        hw = _adjust(hw, disk_free_gb=space)
                        rec = recommend_for_hardware(hw, wl, kv_q, models=engine.all_models(wl),
                              runtime_profile=engine.config.runtime_profile, reserve_gb=reserve,
                              prefer_small=query.get("light") == ["1"],
                              input_tokens=int(query["input_tokens"][0]) if "input_tokens" in query else None,
                              output_tokens=int(query["output_tokens"][0]) if "output_tokens" in query else None)
                    elif "input_tokens" in query or "output_tokens" in query:
                        rec = recommendation(engine, wl, kv_q, reserve, model_id=selected,
                                             input_tokens=int(query.get("input_tokens", ["0"])[0]),
                                             output_tokens=int(query.get("output_tokens", ["0"])[0]))
                    elif selected:
                        models = [m for m in engine.all_models(wl) if m.id == selected]
                        from vulcaris.routing import planning_hardware
                        rec = recommend_for_hardware(planning_hardware(engine_hardware(engine.hardware), engine.state),
                                                     wl, kv_q, models=models,
                                                     runtime_profile=engine.config.runtime_profile,
                                                     reserve_gb=reserve, explicit_model=True)
                    else:
                        rec = recommendation(engine, wl, kv_q, reserve)
                    result = rec.to_dict()
                    part = Path(engine.config.models_dir) / (result["model"]["default_filename"] + ".part")
                    result["model"]["has_partial"] = part.is_file()
                    self._send_json(result)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/monitor":
                try:
                    since = max(0, int(query.get("since", ["0"])[0]))
                except ValueError:
                    since = 0
                self._send_json(monitor.snapshot(since))
                return

            if path == "/api/acceleration":
                if self._check_auth() and self._local_admin():
                    names = [g.name for g in engine.hardware.gpus]
                    if os.name == "nt":
                        names += [n for n in acceleration.driver_versions() if "basic display" not in n.lower()]
                    self._send_json({**acceleration.summary(names), "job": accel_job.state,
                                     "engines": acceleration.find_engines(engine.hardware.llama_server_path)})
                return

            if path == "/api/requests":
                if self._check_auth() and self._local_admin():
                    plan = engine.state.active_plan if engine.state.backend_mode == "llama-server" else None
                    self._send_json({**admission.snapshot(), "setting": engine.config.parallel_requests,
                                     "note": plan.parallel_note if plan else ""})
                return

            if path in ("/api/activity", "/api/activity/summary"):
                if self._check_auth():
                    self._send_json(engine.api_activity.snapshot(include_rows=path == "/api/activity"))
                return

            if path == "/api/feedback":
                from vulcaris.feedback import FORMS, report
                kind = (query.get("kind") or ["first-run"])[0]
                self._send_json(report(engine, kind if kind in FORMS else "first-run"))
                return

            if path == "/api/diagnostics":
                self._send_json(build_redacted_diagnostics(engine))
                return

            if path == "/api/profiles":
                self._send_json({"profiles": [p.to_dict() for p in list_profiles()]})
                return

            if path == "/api/festival-case":
                self._send_json(festival_case())
                return

            if path == "/api/airlock":
                self._send_json(AIRLOCK.snapshot(bound_host=host, storage_dir=str(vulcaris_home())))
                return

            if path == "/api/sample-packs":
                self._send_json({"packs": get_sample_packs_metadata()})
                return

            if (
                path in ("/api/cases", "/api/evals", "/api/eval-coding/status", "/api/chats", "/api/spaces")
                or path.startswith("/api/chats/")
                or path.startswith("/api/spaces/")
            ):
                if not self._check_auth():
                    return

            if path == "/api/spaces":
                self._send_json({"spaces": list_spaces(base_dir=spaces_root)})
                return

            if path == "/api/setup-check":
                if not self._check_auth() or not self._local_admin():
                    return
                self._send_json(_setup_state())
                return

            if path == "/api/corrections" or path.startswith("/api/corrections/"):
                if not self._check_auth() or not self._local_admin():
                    return
                try:
                    if path == "/api/corrections":
                        sid = query.get("space_id", [""])[0] or None
                        space = load_space(sid, base_dir=spaces_root) if sid else None
                        if sid and not space:
                            raise ValueError("Space not found.")
                        self._send_json({"corrections": corrections.listing(sid, space)})
                    else:
                        record = corrections.get(path.rsplit("/", 1)[1])
                        space = load_space(record["space_id"], base_dir=spaces_root) if record.get("space_id") else None
                        self._send_json(corrections.view(record, space))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path.startswith("/api/spaces/"):
                from urllib.parse import unquote
                sid = unquote(path.split("/api/spaces/", 1)[1])
                try:
                    sp = load_space(sid, base_dir=spaces_root)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                    return
                if not sp:
                    self._send_json({"error": "Space not found"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json({**sp, "decisions": decisions.view(sp), "staff_copies": staff_copy.view(sp)})
                return

            if path == "/api/eval-coding/status":
                self._send_json(_build_coding_dashboard_payload())
                return

            if path == "/api/cases/compare":
                try:
                    key = query.get("case_id", [""])[0]
                    pair = [query.get(k, [""])[0] for k in ("a", "b")]
                    if key in report_card.BUILTIN:
                        body = report_card.print_shop_case() if key == report_card.PRINT_SHOP else None
                        name = report_card.BUILTIN[key]["name"]
                    else:
                        body = get_case(key)
                        name = body["name"]
                    current = report_card.revision(body) if key == report_card.PRINT_SHOP else None
                    history = [r for r in list_eval_reports() if r.get("case_id") == key]
                    cards = []
                    for model_id in pair:
                        raw = next((r for r in history if r.get("model_id") == model_id), None)
                        if raw is None:
                            raise ValueError("Run both models on this case first.")
                        cards.append(report_card.build(raw, case=body, case_name=name, current_revision=current))
                    self._send_json(report_card.compare(*cards))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/cases":
                shop = report_card.print_shop_case()
                cases: list[dict[str, Any]] = [
                    {"id": key, **meta, "revision": report_card.revision(shop) if key == report_card.PRINT_SHOP else None}
                    for key, meta in report_card.BUILTIN.items()
                ]
                bodies: dict[str, Any] = {report_card.PRINT_SHOP: shop}
                for case in read_records(vulcaris_home() / "cases"):
                    is_coding = case.get("kind") == "coding"
                    bodies[digest(case)] = case
                    cases.append(
                        {
                            "id": digest(case),
                            "category": "Coding" if is_coding else "Personal",
                            "name": case["name"],
                            "kind": "coding" if is_coding else "qa",
                            "vision": False
                            if is_coding
                            else any(s["kind"] == "image" for s in case.get("sources", [])),
                            "editable_files": case.get("editable_files", []) if is_coding else [],
                        }
                    )
                history = list_eval_reports()
                for case in cases:
                    rows = [r for r in history if r.get("case_id") == case["id"]]
                    case["recommendation"] = recommend(rows)
                    distinct_runs: list[dict[str, Any]] = []
                    seen_m: set[str] = set()
                    for r in rows:
                        mid = r.get("model_id")
                        if mid and mid not in seen_m:
                            seen_m.add(mid)
                            distinct_runs.append(r)
                            if len(distinct_runs) == 2:
                                break
                    case["comparison"] = (
                        summarize_case_comparison(distinct_runs[0], distinct_runs[1])
                        if len(distinct_runs) == 2
                        else None
                    )
                    case["runs"] = [
                        {
                            k: r.get(k)
                            for k in (
                                "model_id",
                                "model_name",
                                "passed",
                                "checks",
                                "answer",
                                "test_output",
                                "error",
                                "total_elapsed_ms",
                                "peak_vram_gb",
                                "reserve_met",
                                "settings",
                                "case_kind",
                                "execution_available",
                            )
                        }
                        for r in rows[:12]
                    ]
                    for run, raw in zip(case["runs"], rows[:12]):
                        run["card"] = report_card.build(raw, case=bodies.get(case["id"]), case_name=case["name"],
                                                        current_revision=case.get("revision"))
                self._send_json({"cases": cases, "community": list(read_records(vulcaris_home() / "community"))})
                return

            if path == "/api/evals":
                enriched = [
                    ({**r, "report_meta": classify_coding_report(r)} if is_coding_report(r) else r)
                    for r in list_eval_reports()
                ]
                self._send_json({"evals": enriched})
                return

            if path == "/api/update-check":
                from vulcaris import __version__, benchmark_history, update_check
                build = benchmark_history.engine_build(engine.hardware.llama_server_path)
                try:
                    runs = [] if AIRLOCK.ephemeral_mode else benchmark_history.entries(vulcaris_home())
                except (OSError, sqlite3.Error, ValueError):
                    runs = []
                machine = benchmark_history.machine_id(engine.hardware)
                self._send_json({"app": __version__, "build": build,
                                 "pending": update_check.pending(runs, __version__, build, machine)})
                return

            if path == "/api/benchmarks":
                from vulcaris.storage import evals_dir
                params = {k: v[0] for k, v in query.items() if v}
                try:
                    self._send_json(benchmark_query(params, local_dir=evals_dir()))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/finder":
                vram_raw = query.get("vram", [None])[0]
                ram_raw = query.get("ram", [None])[0]
                wl = query.get("workload", ["all"])[0]
                ctx = int(query.get("context", [str(engine.config.default_context)])[0])
                kv_q = query.get("kv_quant", [RUNTIME_PROFILES[engine.config.runtime_profile]])[0]
                res = query_hardware_finder(
                    engine.hardware,
                    vram_gb=float(vram_raw) if vram_raw not in (None, "") else None,
                    ram_gb=float(ram_raw) if ram_raw not in (None, "") else None,
                    workload=wl,
                    context_length=ctx,
                    kv_quant=kv_q,
                )
                self._send_json(res)
                return

            if path == "/api/chats":
                self._send_json({"chats": list_chats(base_dir=chats_root)})
                return

            if path.startswith("/api/chats/"):
                cid = path.split("/api/chats/", 1)[1]
                try:
                    chat = load_chat(cid, base_dir=chats_root)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                    return
                if not chat:
                    self._send_json({"error": "Chat not found"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json(chat)
                return

            if path == "/api/models":
                cap = query.get("capability", ["all"])[0]
                ctx = int(query.get("context", [str(engine.config.default_context)])[0])
                kv_q = query.get("kv_quant", [RUNTIME_PROFILES[engine.config.runtime_profile]])[0]
                models_root = Path(engine.config.models_dir)
                items = []
                runtime_hw = engine_hardware(engine.hardware)
                for m in engine.all_models(cap):
                    plan = plan_execution(m, runtime_hw, context_length=ctx, kv_quant=kv_q, reserve_gb=float(query.get("reserve_gb", ["0"])[0]))
                    part_path = models_root / f"{m.default_filename}.part"
                    md = m.to_dict()
                    md["has_partial"] = part_path.is_file()
                    md["download_gb"] = m.download_gb()
                    items.append({"model": md, "plan": plan.to_dict()})
                self._send_json({"models": items})
                return

            if path == "/api/plan":
                catalog = load_catalog()
                model_id = query.get("model_id", [catalog[0].id])[0]
                ctx = int(query.get("context", [str(engine.config.default_context)])[0])
                kv_q = query.get("kv_quant", [RUNTIME_PROFILES[engine.config.runtime_profile]])[0]
                try:
                    model = engine.resolve_model(model_id)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
                    return
                if "input_tokens" in query or "output_tokens" in query:
                    from dataclasses import replace as _cpu_only
                    try:
                        prompt = int(query.get("input_tokens", ["0"])[0])
                        answer = int(query.get("output_tokens", ["0"])[0])
                        if min(prompt, answer) < 1:
                            raise ValueError("Enter positive counts for both prompt and answer.")
                        minimum = int(query.get("min_context", ["0"])[0])
                        if minimum < 0:
                            raise ValueError("Minimum context cannot be negative.")
                        required = max(prompt + answer, minimum)
                        if required > model.context_length:
                            raise ValueError(f"This model supports {model.context_length:,} tokens. Reduce the budget or choose a larger window.")
                        engine.refresh_hardware()
                        hw = engine_hardware(engine.hardware)
                        if query.get("gpu", ["1"])[0] == "0":
                            hw = _cpu_only(hw, gpu_backend="cpu", gpu_vram_gb=0, gpus=[])
                        plan = plan_workload(model, hw, required,
                                             runtime_profile=engine.config.runtime_profile,
                                             reserve_gb=float(query.get("reserve_gb", ["0"])[0]))
                        self._send_json(plan.to_dict())
                    except ValueError as exc:
                        self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                    return
                self._send_json(plan_execution(model, engine_hardware(engine.hardware), context_length=ctx, kv_quant=kv_q).to_dict())
                return

            if path == "/api/integrations":
                catalog = load_catalog()
                active_id = engine.state.active_model.id if engine.state.active_model else catalog[0].id
                model_id = query.get("model_id", [active_id])[0]
                bp = self._bound_port()
                self._send_json(
                    {
                        "base_url": f"http://127.0.0.1:{bp}/v1",
                        "anthropic_url": f"http://127.0.0.1:{bp}",
                        "model_id": model_id,
                        "requires_api_key": bool(engine.config.api_key),
                        "snippets": build_integration_snippets(port=bp, model_id=model_id, api_key='YOUR_VULCARIS_API_KEY' if engine.config.api_key else ''),
                    }
                )
                return

            if path == "/v1/models":
                if not self._check_auth():
                    return
                self._send_json(
                    {
                        "object": "list",
                        "data": [{"id": m.id, "object": "model", "owned_by": "vulcaris-local"} for m in engine.all_models()],
                    }
                )
                return

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

        def _release_when_client_leaves(self, metrics, finished) -> None:
            """Notice a closed browser or client socket while the engine is still ingesting the prompt.

            No bytes flow back during ingestion, so a failed write cannot reveal the departure.
            """
            connection = self.connection
            while not finished.wait(0.05):
                try:
                    if select.select([connection], [], [], 0)[0] and not connection.recv(1, socket.MSG_PEEK):
                        metrics.abandon()
                        return
                except (OSError, ValueError):
                    metrics.abandon()
                    return

        def _local_admin(self) -> bool:
            """Administration answers only this computer, and only same-origin pages when a browser asks."""
            origin = self.headers.get("Origin")
            authority = self.headers.get("Host", "")
            if (self.client_address[0] not in ("127.0.0.1", "::1")
                    or authority not in self._local_authorities()
                    or len(self.headers.get_all("Origin", [])) > 1
                    or (origin is not None and origin != "http://" + authority)
                    or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none")):
                self._send_json({"error": "Manage requests from this computer in Vulcaris."}, HTTPStatus.FORBIDDEN)
                return False
            return True

        def _is_desktop(self) -> bool:
            return (self.headers.get("X-Vulcaris-Client") == "desktop"
                    and self.headers.get("Sec-Fetch-Site") == "same-origin")

        def _client_name(self) -> str:
            return client_label(self.headers.get("User-Agent", ""), self._is_desktop())

        def _send_cancelled(self) -> None:
            try:
                self._send_json({"error": {"type": "cancelled", "message": "The request was cancelled in Vulcaris."}},
                                HTTPStatus.BAD_REQUEST)
            except ConnectionError:
                pass

        def _serve_inference(self, path: str) -> None:
            metrics = RequestMetrics()
            generation = engine.api_activity.begin()
            served_process = engine.state.process
            context = current_request.set(metrics)
            payload = {}
            streaming = False
            outcome = "error"
            headers_started = False
            model = None
            ticket = None
            watching = threading.Event()

            def deliver(data):
                nonlocal outcome
                try:
                    self.wfile.write(data)
                    self.wfile.flush()
                except ConnectionError:
                    outcome = "cancelled"
                    return False
                return True

            def start_sse():
                nonlocal headers_started, outcome
                headers_started = True
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Access-Control-Allow-Origin", self._cors_origin())
                try:
                    self.end_headers()
                except ConnectionError:
                    outcome = "cancelled"
                    return False
                return True

            try:
                try:
                    body = self._read_json()
                    if not isinstance(body, dict):
                        raise ValueError("Expected a JSON object.")
                    payload = body
                except (ValueError, UnicodeError):
                    self._send_json({"error": "Invalid JSON body"}, HTTPStatus.BAD_REQUEST)
                    return

                count_only = path in ("/v1/messages/count_tokens", "/v1/responses/input_tokens")
                anthropic = API_PATHS[path] == "anthropic"
                streaming = bool(payload.get("stream")) and not count_only
                if not count_only:
                    # Watch the socket for the whole request: a client that leaves gives up its place in
                    # the queue, or stops its own reply at the engine. Other requests are unaffected.
                    threading.Thread(target=self._release_when_client_leaves, args=(metrics, watching),
                                     daemon=True).start()
                    try:
                        ticket = admission.enter(
                            self._client_name(), path, str(payload.get("model") or "") or None, streaming,
                            metrics.abandon, metrics.abandoned,
                            key=self._client_name() + "|" + self.headers.get("User-Agent", "")[:200])
                    except QueueFull as exc:
                        headers_started = True
                        outcome = "rejected"
                        self._send_json({"error": {"type": "rate_limit_error", "message": str(exc)}},
                                        HTTPStatus.TOO_MANY_REQUESTS, {"Retry-After": str(exc.retry_after)})
                        return
                    if ticket is None:
                        outcome = "cancelled"
                        if not metrics.abandoned.is_set():
                            headers_started = True
                            self._send_cancelled()
                        return
                if API_PATHS[path] == "responses":
                    try:
                        upstream = engine.open_responses(path, payload)
                    except ResponsesUnavailable as exc:
                        self._send_json({"error": {"message": str(exc), "type": "server_error"}},
                                        HTTPStatus.SERVICE_UNAVAILABLE)
                        return
                    with upstream:
                        status = upstream.code
                        sse = status == HTTPStatus.OK and upstream.headers.get_content_type() == "text/event-stream"
                        if sse:
                            if not start_sse():
                                return
                            for chunk in upstream:
                                if not deliver(chunk):
                                    return
                                metrics.observe_sse(chunk)
                            metrics.error |= not metrics.complete
                        else:
                            if status == HTTPStatus.NOT_FOUND:
                                data = {"error": {"type": "server_error", "message":
                                    "The local engine does not expose this Responses endpoint. Install llama.cpp b13041 or a compatible build."}}
                            else:
                                data = json.load(upstream)
                            metrics.observe(data)
                            metrics.error |= status >= 400 or streaming
                            headers_started = True
                            try:
                                self._send_json(data, status)
                            except ConnectionError:
                                outcome = "cancelled"
                                return
                    outcome = "error" if metrics.error else "ok"
                    return
                if streaming:
                    if not start_sse():
                        return
                    generate = engine.stream_anthropic_messages if anthropic else engine.stream_chat_completions
                    with contextlib.closing(generate(payload)) as stream:
                        for chunk in stream:
                            if not deliver(chunk):
                                return
                            metrics.observe_sse(chunk)
                    if metrics.abandoned.is_set() and outcome == "error":
                        outcome = "cancelled"
                        return
                    if not metrics.complete:
                        metrics.error = True
                else:
                    if count_only:
                        result = engine.count_anthropic_tokens(payload)
                    elif anthropic:
                        result = engine.anthropic_messages(payload)
                    else:
                        result = engine.chat_completions(payload)
                    metrics.observe(result)
                    headers_started = True
                    try:
                        self._send_json(result)
                    except ConnectionError:
                        outcome = "cancelled"
                        return
                outcome = "error" if metrics.error else "ok"
            except Exception:
                if metrics.abandoned.is_set():
                    outcome = "cancelled"
                if not headers_started:
                    try:
                        if ticket is not None and ticket.cancelled_by_admin:
                            self._send_cancelled()
                        else:
                            self._send_json({"error": "Local inference failed."}, HTTPStatus.BAD_GATEWAY)
                    except ConnectionError:
                        outcome = "cancelled"
            finally:
                watching.set()
                if ticket is not None:
                    admission.leave(ticket)
                    if ticket.cancelled_by_admin:
                        outcome = "cancelled"
                elapsed = time.perf_counter() - metrics.started
                current_request.reset(context)
                if engine.state.active_model and path != "/v1/messages/count_tokens":
                    model = engine.state.active_model.id
                else:
                    model = next((m.id for m in load_catalog() if m.id == payload.get("model")), None)
                desktop = self._is_desktop()
                client = self._client_name()
                row = metrics.row(path, payload, model, client, streaming, outcome, elapsed, engine.api_vram_free())
                engine.api_activity.finish(generation, row)
                if (desktop and served_process is not None and outcome == "ok" and metrics.complete
                        and not metrics.error and not metrics.demo):
                    engine.remember_working(served_process)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path

            # Guard all write/control and inference endpoints when api_key is configured
            if not self._check_host() or not self._check_auth():
                return
            if path not in API_PATHS and not self._local_admin():
                return

            if path in ("/api/projects", "/api/memory", "/api/knowledge", "/api/workflows", "/api/optimize", "/api/plan/count"):
                nonlocal projects
                authority = self.headers.get("Host", "")
                allowed = {f"{name}:{self._bound_port()}" for name in ("localhost", "127.0.0.1", "[::1]")}
                if (not local_only or authority not in allowed or
                        self.headers.get("Origin") != "http://" + authority or
                        self.headers.get("Sec-Fetch-Site") not in (None, "same-origin") or
                        self.headers.get_content_type() != "application/json"):
                    self._send_json({"error": "Open Studio on this computer in Vulcaris."}, 403)
                    return
                try:
                    if not 0 < int(self.headers.get("Content-Length", "0")) <= 160000:
                        raise ValueError("Invalid request size.")
                    if path == "/api/plan/count":
                        from vulcaris.long_context import _runtime_json
                        data = self._read_json()
                        state = engine.state
                        if (not isinstance(data, dict) or state.lifecycle != "ready"
                                or state.backend_mode != "llama-server" or not state.active_model
                                or state.active_model.id != data.get("model_id")):
                            self._send_json({"error": "Load this model for a tokenizer count."}, 409)
                            return
                        messages = data.get("messages")
                        if not isinstance(messages, list) or not messages or any(
                            not isinstance(m, dict) or m.get("role") not in ("user", "assistant", "system")
                            or not isinstance(m.get("content"), str) for m in messages
                        ):
                            raise ValueError("Expected text messages.")
                        try:
                            clean = [{"role": m["role"], "content": m["content"]} for m in messages]
                            rendered = _runtime_json(engine, "/apply-template", {
                                "messages": clean, "add_generation_prompt": True})
                            tokens = _runtime_json(engine, "/tokenize", {
                                "content": rendered["prompt"], "parse_special": True, "add_special": True})["tokens"]
                            if engine.state is not state or not isinstance(tokens, list) or not tokens:
                                raise ValueError("Count unavailable")
                        except (OSError, ValueError, KeyError, TypeError):
                            self._send_json({"error": "Local tokenizer unavailable."}, 503)
                            return
                        self._send_json({"tokens": len(tokens)})
                        return
                    if path == "/api/optimize":
                        request = self._read_json()
                        if request.get("action") in ("start", "apply", "native", "restore_preset") and (
                                coding_job["running"] or engine.state.lifecycle == "loading" or
                                (projects and any(job["status"] != "paused" for job in projects.data["queue"]))):
                            raise ValueError("Wait for model loading or queued work to finish.")
                        self._send_json(optimizer.action(request))
                        return
                    if path == "/api/workflows":
                        self._send_json(workflows.api(self._read_json()))
                        return
                    if path == "/api/knowledge":
                        try:
                            self._send_json(knowledge.api(self._read_json()))
                        except (OSError, sqlite3.Error):
                            self._send_json({"error": "Folder or index unavailable. Check permissions and disk space."}, 400)
                        return
                    if path == "/api/memory":
                        if AIRLOCK.ephemeral_mode:
                            raise ValueError("Memory is off in Private Session.")
                        req = self._read_json()
                        scope = req["scope"]
                        if scope.startswith("workspace:"):
                            sid = scope[10:]
                            if not sid or not space_exists(sid, spaces_root):
                                raise ValueError("Choose an existing Private Space.")
                        elif scope.startswith("project:"):
                            with projects_lock:
                                if projects is None:
                                    projects = Projects(engine)
                            with projects.lock:
                                projects.project(scope[8:])
                        elif scope != "personal":
                            raise ValueError("Choose a memory scope.")
                        self._send_json(memories(vulcaris_home(), scope, req))
                        return
                    with projects_lock:
                        if projects is None:
                            projects = Projects(engine)
                    result = projects.api(self._read_json())
                except sqlite3.Error:
                    self._send_json({"error": "Local storage unavailable. Retry shortly."}, 503)
                    return
                except (ValueError, OSError, TypeError, KeyError, AttributeError, TimeoutError, subprocess.SubprocessError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                    return
                try:
                    self._send_json(result)
                except ConnectionError:
                    # Closing Projects can disconnect a waiting state request.
                    self.close_connection = True
                return

            if optimizer.state["running"] and (path in API_PATHS or path in (
                    "/api/launch", "/api/recover-launch", "/api/stop", "/api/settings/reset", "/api/settings/runtime-profile",
                    "/api/models/delete", "/api/models/forget", "/api/setup", "/api/benchmark")):
                self._send_json({"error": "Finish or stop Optimize My PC first."}, 409)
                return

            if path in API_PATHS:
                self._serve_inference(path)
                return

            if path in (
                "/api/activity/clear", "/api/cases/dry-run", "/api/airlock", "/api/sandbox/execute",
                "/api/models/check", "/api/models/import", "/api/models/forget", "/api/route", "/api/recover-launch",
            ):
                origin = self.headers.get("Origin")
                if origin and origin != f"http://{self.headers.get('Host', '')}":
                    self._send_json({"error": "Use Vulcaris's own page to perform this action."}, 403)
                    return

            if path.startswith(("/api/spaces/mcp/", "/api/discovery/", "/api/updates/")):
                origin = self.headers.get("Origin")
                authority = self.headers.get("Host", "")
                local = False
                try:
                    connector_endpoint(f"http://{authority}")
                    local = urlparse(f"http://{authority}").hostname in _LOOPBACK_HOSTS
                except ValueError:
                    pass
                if (host not in _LOOPBACK_HOSTS or not local
                        or (origin and origin != f"http://{authority}")
                        or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin")):
                    self._send_json({"error": "Open connectors from Vulcaris on this computer."}, 403)
                    return
                if (self.headers.get_content_type() != "application/json"
                        or not self.headers.get("Content-Length", "").isdigit()
                        or int(self.headers["Content-Length"]) > 32_768):
                    self._send_json({"error": "Expected a small JSON connector request."}, 400)
                    return

            if path == "/api/activity/clear":
                engine.api_activity.clear()
                self._send_json(engine.api_activity.snapshot(include_rows=True))
                return

            try:
                if path in ("/api/extract-document", "/api/document-page", "/api/spaces/sources/add") and int(self.headers.get("Content-Length", 0)) > MAX_FILE_BYTES * 4 // 3 + 4096:
                    self._send_json({"error": "Choose a file smaller than 20 MiB."}, 413)
                    return
                if path == "/api/scan-table" and int(self.headers.get("Content-Length", 0)) > scan_table.MAX_IMAGE_BYTES * 4 // 3 + 65536:
                    self._send_json({"error": "Each image can be up to 15 MB."}, 413)
                    return
                if path.startswith("/api/cases/") and int(self.headers.get("Content-Length", 0)) > MAX_BUNDLE * 2:
                    self._send_json({"error": "Case bundle too large."}, 413)
                    return
                payload = self._read_json()
                if not isinstance(payload, dict):
                    raise ValueError("Expected a JSON object.")
            except (ValueError, UnicodeError):
                self._send_json({"error": "Invalid JSON body"}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/updates/control":
                if origin != f"http://{authority}":
                    self._send_json({"error": "Use the desktop app to manage updates."}, 403)
                    return
                from vulcaris.updates import updates
                try:
                    self._send_json(updates.request(payload.get("action")))
                except OSError:
                    self._send_json({"error": "Could not save your update preference."}, 400)
                return

            if path == "/api/updates/engine":
                if origin != f"http://{authority}":
                    self._send_json({"error": "Use the desktop app to manage engine updates."}, 403)
                    return
                from vulcaris.engine_update import engine_updates
                action = payload.get("action", "status")
                if action not in ("status", "check", "start", "rollback", "cancel"):
                    self._send_json({"error": "Unknown engine update action."}, 400)
                    return
                self._send_json(engine_updates.request(action, engine, AIRLOCK.locked))
                return

            if path.startswith("/api/discovery/"):
                if AIRLOCK.locked:
                    self._send_json({"error": "Offline Lock is on. Use the local catalog."}, 403)
                    return
                try:
                    if path == "/api/discovery/search":
                        result = {"repos": search(payload.get("query"))}
                    elif path == "/api/discovery/review":
                        engine.refresh_hardware()
                        result = discovery.review(payload.get("repo"), engine_hardware(engine.hardware),
                                                  Path(engine.config.models_dir), payload.get("reserve", 0),
                                                  payload.get("gpu", True) is True)
                    elif path == "/api/discovery/download":
                        selected = discovery.selected(payload.get("id"))
                        result = engine.downloads.start(selected).to_dict()
                    else:
                        raise ValueError("Unknown discovery request.")
                    self._send_json(result)
                except (OSError, HTTPException, UnicodeError, RecursionError, json.JSONDecodeError):
                    self._send_json({"error": "Hugging Face is unavailable or returned incomplete metadata. Try again."}, 502)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if path == "/api/setup-check":
                if not self._check_auth() or not self._local_admin():
                    return
                origin = self.headers.get("Origin")
                if origin and origin != f"http://{self.headers.get('Host', '')}":
                    self._send_json({"error": "Use Vulcaris's own page to perform this action."}, 403)
                    return
                action = payload.get("action")
                try:
                    if action == "cancel":
                        with setup_lock:
                            setup_job["cancel"] = True
                        self._send_json(_setup_state())
                        return
                    if AIRLOCK.ephemeral_mode:
                        raise ValueError("Private conversations save nothing. Turn off Private to check a setup.")
                    if action == "apply":
                        trial = config_trial.get(str(payload.get("trial_id") or ""))
                        with setup_lock:
                            if setup_job["running"]:
                                raise ValueError("Wait for the setup check to finish.")
                        snapshot = config_trial.inventory(chats_root or chats_dir(), spaces_root or spaces_dir())
                        config_trial.apply(trial, engine.config.runtime_profile, snapshot,
                                           override=payload.get("override") is True)
                        _set_profile(trial["proposed"])
                        self._send_json(_setup_state())
                        return
                    if action not in ("start", "revert"):
                        raise ValueError("Unknown setup check action.")
                    if not config_trial.enough_disk():
                        raise ValueError("Free some disk space before checking a setup.")
                    if engine.state.lifecycle == "loading" or getattr(engine.api_activity, "active", False):
                        raise ValueError("Wait for the model to finish its current work.")
                    if action == "start":
                        proposed = payload.get("proposed")
                        current = engine.config.runtime_profile
                        if proposed not in RUNTIME_PROFILES or proposed == current:
                            raise ValueError("Choose a different performance profile to check.")
                        model = engine.resolve_model(str(payload.get("model_id") or ""))
                        if not model.local_path or not engine.hardware.llama_server_path:
                            raise ValueError("Install the engine and a model before checking a setup.")
                        context = int(payload.get("context_length") or engine.config.default_context)
                        reserve = float(payload.get("reserve_gb") or 0)
                        if not 256 <= context <= model.context_length or not 0 <= reserve <= 1024:
                            raise ValueError("Choose a supported context window and GPU memory reserve.")
                        checks = _setup_checks()
                    else:
                        record = config_trial.previous()
                        if not record:
                            raise ValueError("There is no earlier setup to restore.")
                    if not eval_lock.acquire(blocking=False):
                        raise ValueError("Another benchmark is running.")
                    with coding_job_lock:
                        busy = coding_job["running"]
                    if busy:
                        eval_lock.release()
                        raise ValueError("Another benchmark is running.")
                    if action == "start":
                        _setup_thread("check", lambda: config_trial.run(
                            model_id=model.id, model_name=model.name, context_length=context, reserve_gb=reserve,
                            current=current, proposed=proposed, checks=checks,
                            run_check=lambda check, kv: _run_setup_check(check, kv, model.id, context, reserve),
                            restore=lambda: _launch_profile(model.id, context, reserve, current),
                            cancelled=lambda: setup_job["cancel"], progress=_setup_progress))
                    else:
                        def revert():
                            _set_profile(record["runtime_profile"])
                            try:
                                model = engine.resolve_model(record["model_id"])
                                missing = not model.local_path
                            except ValueError:
                                missing = True
                            results = []
                            if not missing:
                                trial_checks = []
                                try:
                                    trial_checks = config_trial.get(record["trial_id"])["checks"]
                                except ValueError:
                                    pass
                                _setup_progress({"done": 0, "total": len(trial_checks), "phase": "restoring",
                                                 "profile": config_trial.NAMES[record["runtime_profile"]]})
                                _launch_profile(model.id, record["context_length"], record["reserve_gb"],
                                                record["runtime_profile"])
                                kv = RUNTIME_PROFILES[record["runtime_profile"]]
                                for index, check in enumerate(trial_checks):
                                    if setup_job["cancel"]:
                                        break
                                    _setup_progress({"done": index, "total": len(trial_checks), "check": check["name"],
                                                     "profile": config_trial.NAMES[record["runtime_profile"]]})
                                    try:
                                        report = _run_setup_check(check, kv, model.id, record["context_length"],
                                                                  record["reserve_gb"])
                                    except (OSError, ValueError, KeyError, RuntimeError) as exc:
                                        report = {"error": str(exc)}
                                    results.append({"id": check["id"], "name": check["name"], "report": report})
                                _launch_profile(model.id, record["context_length"], record["reserve_gb"],
                                                record["runtime_profile"])
                            snapshot = config_trial.inventory(chats_root or chats_dir(), spaces_root or spaces_dir())
                            return config_trial.finish_revert(record, results, snapshot, missing)
                        _setup_thread("revert", revert)
                    self._send_json(_setup_state())
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if path == "/api/arena":
                try:
                    self._send_json(arena_action(payload))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if path == "/api/scan-table":
                try:
                    self._send_json(scan_table_action(payload))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if path == "/api/corrections":
                try:
                    action = str(payload.get("action") or "")
                    sid = payload.get("space_id") or None
                    space = load_space(str(sid), base_dir=spaces_root) if sid else None
                    if sid and not space:
                        raise ValueError("Space not found.")
                    if action in ("save", "revise") and AIRLOCK.ephemeral_mode:
                        raise ValueError("Private conversations save nothing. Turn off Private to save a check.")
                    if action == "save":
                        record = corrections.save(payload, space)
                    elif action == "revise":
                        record = corrections.revise(str(payload.get("correction_id") or ""), payload, space)
                    elif action == "delete":
                        self._send_json({"deleted": corrections.delete(str(payload.get("correction_id") or ""))})
                        return
                    else:
                        raise ValueError("Unknown correction action.")
                    self._send_json(corrections.view(record, space))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if path.startswith("/api/cases/"):
                try:
                    key = payload.get("case_id")
                    if path == "/api/cases/validate":
                        validated = validate_case(payload)
                        result = {"valid": True, "kind": validated.get("kind", "qa")}
                    elif path == "/api/cases/dry-run":
                        if not eval_lock.acquire(blocking=False):
                            self._send_json({"error": "Another benchmark is running."}, 409)
                            return
                        try:
                            result = dry_run_personal_coding_case(payload)
                        finally:
                            eval_lock.release()
                    elif path == "/api/cases/save":
                        result = {"id": save_case(payload)}
                    elif path == "/api/cases/export":
                        result = export_bundle(key, list_eval_reports(), payload.get("include_sources") is True)
                    elif path == "/api/cases/import":
                        result = import_bundle(payload)
                    elif path == "/api/cases/run" and str(key or "").startswith(corrections.PREFIX):
                        if AIRLOCK.ephemeral_mode:
                            raise ValueError("Private conversations save nothing. Turn off Private to run a saved check.")
                        record = corrections.get(str(key)[len(corrections.PREFIX):])
                        version = corrections.current(record)
                        if not eval_lock.acquire(blocking=False):
                            self._send_json({"error": "Another benchmark is running."}, 409)
                            return
                        try:
                            report, _ = run_vision_eval(
                                engine, payload["model_id"], "personal",
                                evals_root=corrections.runs_dir(record["id"]),
                                personal_case=corrections.case_for_version(version),
                                reserve_gb=payload.get("reserve_gb", 0),
                                context_length=payload.get("context_length"),
                                kv_quant=payload.get("kv_quant"),
                                case_id=key, checker=corrections.checker(version),
                                extra={"task": "correction", "correction_version": version["version"],
                                       "correction_revision": version["revision"]},
                            )
                        finally:
                            eval_lock.release()
                        result = {"report": report, "card": corrections.card(report, record)}
                    elif path == "/api/cases/run":
                        shop = key == report_card.PRINT_SHOP
                        builtin = key in ("night-signals-v1/saturday", "night-signals-v1/matinee")
                        case = report_card.print_shop_case() if shop else None if builtin else get_case(key)
                        if not eval_lock.acquire(blocking=False):
                            self._send_json({"error": "Another benchmark is running."}, 409)
                            return
                        try:
                            if case is not None and case.get("kind") == "coding":
                                report, _ = run_personal_coding_case(
                                    engine,
                                    payload["model_id"],
                                    personal_case=case,
                                    reserve_gb=payload.get("reserve_gb", 0),
                                    context_length=payload.get("context_length"),
                                    kv_quant=payload.get("kv_quant"),
                                )
                            else:
                                report, _ = run_vision_eval(
                                    engine,
                                    payload["model_id"],
                                    key.split("/")[-1] if builtin else "personal",
                                    personal_case=case,
                                    reserve_gb=payload.get("reserve_gb", 0),
                                    context_length=payload.get("context_length"),
                                    kv_quant=payload.get("kv_quant"),
                                    **({"case_id": key, "loose": True} if shop else {}),
                                )
                        finally:
                            eval_lock.release()
                        name = report_card.BUILTIN.get(key, {}).get("name") or (case or {}).get("name", "")
                        result = {"report": report, "card": report_card.build(
                            report, case=case, case_name=name,
                            current_revision=report_card.revision(case) if shop else None)}
                    else:
                        self._send_json({"error": "Unknown case action."}, 404)
                        return
                    self._send_json(result)
                except (ValueError, TypeError, KeyError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if path in ("/api/extract-document", "/api/document-page", "/api/eval-vision"):
                try:
                    if path.endswith("document-page"):
                        result = {"image": page_preview(base64.b64decode(payload["data"], validate=True), int(payload["page"]))}
                    elif path.endswith("document"):
                        data = base64.b64decode(payload["data"], validate=True)
                        result = extract_document(str(payload["name"]), data, transcribe_page=(
                            None if payload.get("probe_scan") is True else engine.transcribe_pdf_page))
                    else:
                        if not eval_lock.acquire(blocking=False):
                            self._send_json({"error": "Another benchmark is running."}, 409)
                            return
                        try:
                            report, saved = run_vision_eval(engine, payload.get("model_id", "qwen2.5-vl-7b"), payload.get("variant", "saturday"), reserve_gb=payload.get("reserve_gb", 0))
                        finally:
                            eval_lock.release()
                        result = {"report": report, "saved_path": str(saved)}
                    self._send_json(result)
                except ScanNeedsVision as exc:
                    self._send_json({"error": str(exc), "code": "scan_needs_vision"}, HTTPStatus.BAD_REQUEST)
                except (KeyError, TypeError, ValueError) as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path in ("/api/launch", "/api/recover-launch", "/api/stop", "/api/settings/reset", "/api/settings/runtime-profile"):
                with coding_job_lock:
                    comparing_profiles = coding_job["running"] and coding_job["profile_comparison"]
                if comparing_profiles:
                    self._send_json({"error": "Wait for the profile comparison to finish."}, HTTPStatus.CONFLICT)
                    return
                with setup_lock:
                    checking_setup = setup_job["running"]
                if checking_setup:
                    self._send_json({"error": "Wait for the setup check to finish."}, HTTPStatus.CONFLICT)
                    return

            if path == "/api/route":
                if not local_only or self.headers.get_content_type() != "application/json":
                    self._send_json({"error": "Model routing requires local Studio."}, 403)
                    return
                if not eval_lock.acquire(blocking=False):
                    self._send_json({"error": "Finish the benchmark before routing."}, 409)
                    return
                try:
                    choice = route(engine, payload)
                    if payload.get("start") is True and choice["mode"] != "manual":
                        with projects_lock:
                            with (projects.lock if projects else contextlib.nullcontext()):
                                pending = projects and any(
                                    job["status"] != "paused" for job in projects.data["queue"])
                                if pending or coding_job["running"]:
                                    raise ValueError("Wait for queued work to finish before routing.")
                                choice["reused"] = engine.start_route(choice)
                    self._send_json(choice)
                except (TypeError, ValueError, OverflowError, OSError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                finally:
                    eval_lock.release()
                return

            if path == "/api/launch":
                model_id = payload.get("model_id")
                if not model_id:
                    self._send_json({"error": "model_id is required"}, HTTPStatus.BAD_REQUEST)
                    return
                try:
                    status = engine.launch(
                        model_id=model_id,
                        reuse=payload.get("force_reload") is not True,
                        gguf_path=payload.get("gguf_path") or None,
                        mmproj_path=payload.get("mmproj_path") or None,
                        context_length=payload.get("context_length"),
                        kv_quant=payload.get("kv_quant"),
                        reserve_gb=float(payload.get("reserve_gb", 0)),
                        gpu_offload=bool(payload.get("gpu_offload", True)),
                        automatic=payload.get("automatic") is True,
                        parallel=engine.config.parallel_requests,
                        runtime_profile=payload.get("runtime_profile"),
                        placement=engine.placement_mode(),
                    )
                    self._send_json(status)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/recover-launch":
                try:
                    self._send_json(engine.restore_working())
                except (ValueError, OSError) as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/models/check":
                raw = str(payload.get("path") or "").strip().strip('"')
                if not raw:
                    self._send_json({"error": "Choose a .gguf file to check."}, HTTPStatus.BAD_REQUEST)
                    return
                engine.refresh_hardware()
                self._send_json(check_gguf(
                    raw, engine.hardware, mmproj_path=payload.get("mmproj_path") or None,
                    runtime_profile=engine.config.runtime_profile,
                ))
                return

            if path == "/api/models/import":
                raw = str(payload.get("path") or "").strip().strip('"')
                if not raw:
                    self._send_json({"error": "Choose a .gguf file to add."}, HTTPStatus.BAD_REQUEST)
                    return
                engine.refresh_hardware()
                report = check_gguf(
                    raw, engine.hardware, mmproj_path=payload.get("mmproj_path") or None,
                    runtime_profile=engine.config.runtime_profile,
                )
                if not report["file_ok"]:
                    self._send_json({"error": report["summary"], "report": report}, HTTPStatus.UNPROCESSABLE_ENTITY)
                    return
                resolved = str(Path(report["path"]).resolve())
                entry = {"path": resolved, "mmproj_path": report.get("projector")}
                from dataclasses import replace as _replace
                kept = [e for e in engine.config.imported_models if str(Path(e["path"]).resolve()) != resolved]
                updated = _replace(engine.config, imported_models=[*kept, entry])
                try:
                    save_config(updated)
                except OSError:
                    self._send_json({"error": "Could not save the model list. Check the Vulcaris data folder."}, 500)
                    return
                engine.config = updated
                model = engine.resolve_model(resolved)
                self._send_json({"model": model.to_dict(), "report": report})
                return

            if path == "/api/models/forget":
                mid = str(payload.get("model_id") or "")
                try:
                    model = engine.resolve_model(mid)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
                    return
                if model.source != "imported" or not model.local_path:
                    self._send_json({"error": "Only models you opened from disk can be removed from the list."}, 400)
                    return
                from dataclasses import replace as _replace
                target = str(Path(model.local_path).resolve())
                kept = [e for e in engine.config.imported_models if str(Path(e["path"]).resolve()) != target]
                updated = _replace(engine.config, imported_models=kept)
                save_config(updated)
                engine.config = updated
                if engine.state.active_model and engine.state.active_model.id == model.id:
                    engine.stop()
                self._send_json({"removed": True, "file_kept": model.local_path})
                return

            if path == "/api/stop":
                engine.stop()
                self._send_json(engine.status())
                return

            if path == "/api/calibrate":
                model_id = str(payload.get("model_id") or load_catalog()[0].id)
                if not eval_lock.acquire(blocking=False):
                    self._send_json({"error": "Another benchmark is currently running."}, HTTPStatus.CONFLICT)
                    return
                try:
                    profile, saved_path = calibrate_model(
                        engine,
                        model_id=model_id,
                        context_length=payload.get("context_length"),
                        kv_quant=payload.get("kv_quant"),
                    )
                    self._send_json({"profile": profile.to_dict(), "saved_path": str(saved_path)})
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                finally:
                    eval_lock.release()
                return

            if path == "/api/eval-profiles/start":
                try:
                    model = engine.resolve_model(str(payload.get("model_id") or ""))
                    if not model.local_path or not engine.hardware.llama_server_path:
                        raise ValueError("Install a local engine and model before comparing profiles.")
                    context = int(payload.get("context_length") or min(engine.config.default_context, model.context_length))
                    reserve = float(payload.get("reserve_gb", 0))
                    if not 256 <= context <= model.context_length or not 0 <= reserve <= 1024:
                        raise ValueError("Choose a supported context window and GPU memory reserve.")
                except (ValueError, TypeError) as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                    return
                if not eval_lock.acquire(blocking=False):
                    self._send_json({"error": "Another benchmark is currently running."}, HTTPStatus.CONFLICT)
                    return
                with coding_job_lock:
                    coding_job.update(
                        running=True, profile_comparison=True, current_profile="quality", phase="starting",
                        current_model_id=model.id, current_model_name=model.name, model_index=1,
                        models_total=len(RUNTIME_PROFILES), task_index=0, task_total=3,
                        attempt=0, max_attempts=2, completed_reports=[], comparison=None, error=None,
                    )

                def profile_progress(profile: str, event: dict[str, Any]) -> None:
                    with coding_job_lock:
                        coding_job.update(
                            current_profile=profile, model_index=list(RUNTIME_PROFILES).index(profile) + 1,
                            phase=event["phase"], task_title=event.get("task_title"),
                            task_index=event.get("task_index", 0), attempt=event.get("attempt", 0),
                            tool_task_index=event.get("tool_task_index"), tool_tasks_total=event.get("tool_tasks_total"),
                            tool_run=event.get("tool_run"), tool_repeats=event.get("tool_repeats"),
                        )

                def profile_worker() -> None:
                    try:
                        compare_runtime_profiles(
                            engine, model.id, f"http://127.0.0.1:{self._bound_port()}",
                            context_length=context, reserve_gb=reserve, on_progress=profile_progress,
                        )
                        with coding_job_lock:
                            coding_job.update(running=False, phase="completed")
                    except Exception as exc:
                        with coding_job_lock:
                            coding_job.update(running=False, phase="error", error=str(exc))
                    finally:
                        eval_lock.release()

                threading.Thread(target=profile_worker, daemon=True).start()
                self._send_json(_build_coding_dashboard_payload())
                return

            if path == "/api/eval-coding/start":
                raw_models = payload.get("models")
                if isinstance(raw_models, list) and raw_models:
                    models = [str(m).strip() for m in raw_models if str(m).strip()]
                else:
                    models = [str(payload.get("model_id") or load_catalog()[0].id)]
                # Deduplicate while preserving order, max 2 models per comparison run
                seen_m: list[str] = []
                for mid in models:
                    if mid not in seen_m:
                        seen_m.append(mid)
                models = seen_m[:2]

                try:
                    for mid in models:
                        engine.resolve_model(mid)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                    return

                task_sel = payload.get("task")
                task_arg = None if task_sel in (None, "", "all", "suite") else str(task_sel)
                ctx_arg = payload.get("context_length")
                kv_arg = payload.get("kv_quant")
                res_arg = float(payload.get("reserve_gb", 0) or 0)
                turns_arg = int(payload.get("max_turns", 2) or 2)

                if not eval_lock.acquire(blocking=False):
                    self._send_json({"error": "Another benchmark is currently running."}, HTTPStatus.CONFLICT)
                    return

                with coding_job_lock:
                    coding_job.update(
                        running=True,
                        profile_comparison=False,
                        current_profile=None,
                        phase="starting",
                        model_index=1,
                        models_total=len(models),
                        current_model_id=models[0],
                        current_model_name=models[0],
                        task_id=task_arg or "all",
                        task_title=None,
                        task_index=0,
                        task_total=3 if task_arg is None else 1,
                        attempt=0,
                        max_attempts=turns_arg,
                        completed_reports=[],
                        comparison=None,
                        error=None,
                    )

                def _worker() -> None:
                    finished: list[dict[str, Any]] = []
                    try:
                        for m_idx, mid in enumerate(models, start=1):
                            m_spec = engine.resolve_model(mid)
                            with coding_job_lock:
                                coding_job.update(
                                    model_index=m_idx,
                                    current_model_id=mid,
                                    current_model_name=m_spec.name,
                                    phase="loading_model",
                                )

                            def _on_prog(ev: dict[str, Any], _idx: int = m_idx, _mid: str = mid, _mname: str = m_spec.name) -> None:
                                with coding_job_lock:
                                    coding_job.update(
                                        model_index=_idx,
                                        current_model_id=_mid,
                                        current_model_name=_mname,
                                        phase=ev.get("phase", "running_task"),
                                        task_id=ev.get("task_id"),
                                        task_title=ev.get("task_title"),
                                        task_index=int(ev.get("task_index", 0)),
                                        task_total=int(ev.get("task_total", coding_job["task_total"])),
                                        attempt=int(ev.get("attempt", 0)),
                                        max_attempts=int(ev.get("max_attempts", turns_arg)),
                                    )

                            rep, _ = run_coding_eval(
                                engine,
                                model_id=mid,
                                context_length=ctx_arg,
                                kv_quant=kv_arg,
                                reserve_gb=res_arg,
                                max_turns=turns_arg,
                                task_id=task_arg,
                                on_progress=_on_prog,
                            )
                            enriched_rep = {**rep, "report_meta": classify_coding_report(rep)}
                            finished.append(enriched_rep)
                            with coding_job_lock:
                                coding_job["completed_reports"] = list(finished)

                        comp = None
                        if len(finished) == 2 and finished[0].get("mode") == "suite" and finished[1].get("mode") == "suite":
                            with contextlib.suppress(ValueError):
                                comp = summarize_coding_comparison(finished[0], finished[1])
                        with coding_job_lock:
                            coding_job.update(running=False, phase="completed", comparison=comp)
                    except Exception as exc:
                        with coding_job_lock:
                            coding_job.update(running=False, phase="error", error=str(exc))
                    finally:
                        eval_lock.release()

                threading.Thread(target=_worker, daemon=True).start()
                self._send_json(_build_coding_dashboard_payload())
                return

            if path == "/api/eval-coding":
                model_id = str(payload.get("model_id") or load_catalog()[0].id)
                task_sel = payload.get("task")
                task_arg = None if task_sel in (None, "", "all", "suite") else str(task_sel)
                if not eval_lock.acquire(blocking=False):
                    self._send_json({"error": "Another benchmark is currently running."}, HTTPStatus.CONFLICT)
                    return
                try:
                    report, saved_path = run_coding_eval(
                        engine,
                        model_id=model_id,
                        context_length=payload.get("context_length"),
                        kv_quant=payload.get("kv_quant"),
                        reserve_gb=float(payload.get("reserve_gb", 0) or 0),
                        max_turns=int(payload.get("max_turns", 2) or 2),
                        task_id=task_arg,
                    )
                    self._send_json({"report": report, "saved_path": str(saved_path)})
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                finally:
                    eval_lock.release()
                return

            if path == "/api/airlock":
                from dataclasses import replace
                if "airlock_locked" in payload:
                    locked_val = bool(payload["airlock_locked"])
                    updated_cfg = replace(engine.config, airlock_locked=locked_val)
                    if locked_val:
                        AIRLOCK.set_locked(True)
                        engine.config = updated_cfg
                    try:
                        save_config(updated_cfg)
                    except OSError:
                        self._send_json({"error": "Could not save Offline Lock. Check storage and try again."}, 500)
                        return
                    engine.config = updated_cfg
                    AIRLOCK.set_locked(locked_val)
                if "ephemeral_mode" in payload:
                    if projects and payload["ephemeral_mode"]:
                        with projects.lock:
                            if projects.data["queue"]:
                                self._send_json({"error": "Finish or cancel project tasks before Private mode."}, 409)
                                return
                            AIRLOCK.set_ephemeral_mode(True)
                    else:
                        AIRLOCK.set_ephemeral_mode(bool(payload["ephemeral_mode"]))
                if workflows and "ephemeral_mode" in payload:
                    if AIRLOCK.ephemeral_mode:
                        workflows.private()
                    else:
                        workflows.review_before = time.time()
                self._send_json(AIRLOCK.snapshot(bound_host=host, storage_dir=str(vulcaris_home())))
                return

            if path == "/api/redact":
                try:
                    custom = payload.get("custom_terms")
                    terms = [str(x) for x in custom] if isinstance(custom, list) else None
                    self._send_json(redact_sensitive_text(str(payload.get("text") or ""), custom_terms=terms))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/sandbox/execute":
                if not eval_lock.acquire(blocking=False):
                    self._send_json({"error": "Another sandbox run or benchmark is currently running."}, HTTPStatus.CONFLICT)
                    return
                try:
                    raw_files = payload.get("data_files")
                    d_files = raw_files if isinstance(raw_files, dict) else None
                    res = run_isolated_script(str(payload.get("code") or ""), data_files=d_files, timeout_s=6.0)
                    self._send_json(res)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                finally:
                    eval_lock.release()
                return

            if path == "/api/spaces" or path.startswith("/api/spaces/"):
                try:
                    if path.startswith("/api/spaces/mcp/"):
                        sid = str(payload["space_id"])
                        action = path.rsplit("/", 1)[1]
                        if action == "save":
                            endpoint = str(payload.get("endpoint") or "").strip()
                            if AIRLOCK.ephemeral_mode:
                                raise ValueError("Turn off Ephemeral Mode to save connector settings.")
                            self._send_json(save_space_connector(
                                sid, connector_endpoint(endpoint) if endpoint else "", spaces_root,
                            ))
                        elif action in ("browse", "read", "call"):
                            sp = load_space(sid, spaces_root)
                            if not sp or not sp.get("mcp_endpoint"):
                                raise ValueError("Save a local MCP endpoint for this Space first.")
                            self._send_json(connector_action(
                                sp["mcp_endpoint"], action, str(payload.get("target") or ""), payload.get("arguments"),
                            ))
                        else:
                            self._send_json({"error": "Unknown connector action."}, 404)
                    elif path == "/api/spaces/assistant-plan":
                        self._send_json(assistant_builder.plan(payload.get("request")))
                    elif path == "/api/spaces/assistant":
                        if AIRLOCK.ephemeral_mode:
                            raise ValueError("Private conversations save nothing. Turn off Private to create an assistant.")
                        base = assistant_builder.plan(payload.get("request"))
                        mode = payload.get("answer_mode", base["answer_mode"])
                        preset = payload.get("preset", base["preset"])
                        if preset not in VALID_MODES:
                            raise ValueError("Choose how this assistant works.")
                        # The plan's schedule is kept even when it waits for files, so it can be turned on later.
                        schedule = base["schedule"]
                        model = payload.get("model")
                        sp = create_or_update_space(
                            name=str(payload.get("name") or base["name"]),
                            description=base["request"][:400],
                            default_mode=preset,
                            assistant_instructions=str(payload.get("instructions") or base["instructions"]),
                            answer_mode=mode,
                            assistant={"request": base["request"], "job": base["job"], "label": base["label"],
                                       "starters": base["starters"], "schedule": schedule,
                                       "schedule_text": base["schedule_text"] if schedule else None,
                                       "schedule_declined": bool(schedule) and payload.get("schedule") is False,
                                       "workload": base["workload"],
                                       "model": model if isinstance(model, str) and model else None,
                                       "workflow": None, "created_at": round(time.time(), 2)},
                            base_dir=spaces_root,
                        )
                        self._send_json(sp)
                    elif path == "/api/spaces/assistant-schedule":
                        sid = str(payload.get("space_id") or "")
                        sp = load_space(sid, base_dir=spaces_root) if sid else None
                        meta = (sp or {}).get("assistant") or {}
                        if not sp or not meta.get("schedule"):
                            raise ValueError("This assistant has no schedule.")
                        if meta.get("workflow"):
                            raise ValueError("This assistant's report is already scheduled. Change it in Workflows.")
                        if payload.get("decline") is True:
                            meta["schedule_declined"] = True
                            sp = create_or_update_space(name=sp["name"], description=sp.get("description", ""),
                                                        default_mode=sp.get("default_mode", "general"),
                                                        space_id=sid, assistant=meta, base_dir=spaces_root)
                            self._send_json({"space": sp})
                            return
                        if not sp.get("sources"):
                            raise ValueError("Add files to this assistant before scheduling a report.")
                        if payload.get("consent") is not True:
                            raise ValueError("Confirm that the report may read this assistant's files.")
                        if not workflows:
                            raise ValueError("Scheduled reports need local Studio.")
                        spec = assistant_builder.workflow_spec(
                            {"name": sp["name"], "instructions": sp.get("assistant_instructions") or "",
                             "schedule": meta["schedule"], "job": meta.get("job")},
                            sid, str(payload.get("model") or "@ready"))
                        saved = workflows.api({"action": "save", "spec": spec, "consent": True})
                        meta["workflow"] = True
                        meta["schedule_declined"] = False
                        sp = create_or_update_space(name=sp["name"], description=sp.get("description", ""),
                                                    default_mode=sp.get("default_mode", "general"),
                                                    space_id=sid, assistant=meta, base_dir=spaces_root)
                        self._send_json({"space": sp, "workflows": saved})
                    elif path == "/api/spaces":
                        sp = create_or_update_space(
                            name=str(payload.get("name") or ""),
                            description=str(payload.get("description") or ""),
                            default_mode=str(payload.get("default_mode") or "general"),
                            assistant_instructions=(
                                str(payload["assistant_instructions"])
                                if payload.get("assistant_instructions") is not None else None
                            ),
                            space_id=payload.get("id") or None,
                            base_dir=spaces_root,
                            answer_mode=payload.get("answer_mode") or None,
                        )
                        self._send_json(sp)
                    elif path == "/api/spaces/from-sample":
                        created = instantiate_sample_space(str(payload.get("pack_id") or ""), base_dir=spaces_root)
                        self._send_json(created)
                    elif path == "/api/spaces/sources/add":
                        sid = str(payload["space_id"])
                        fname = str(payload["name"])
                        if payload.get("image_data_url"):
                            sp = add_source_to_space(
                                sid,
                                name=fname,
                                image_data_url=str(payload["image_data_url"]),
                                base_dir=spaces_root,
                            )
                        else:
                            raw_b = base64.b64decode(payload["data"], validate=True)
                            extracted = (extract_document(fname, raw_b, transcribe_page=engine.transcribe_pdf_page)
                                         if fname.lower().endswith(".pdf") else None)
                            sp = add_source_to_space(
                                sid, name=fname, raw_bytes=raw_b, extracted_source=extracted, base_dir=spaces_root,
                            )
                        self._send_json(sp)
                    elif path == "/api/spaces/sources/remove":
                        sp = remove_source_from_space(
                            str(payload["space_id"]),
                            str(payload["name"]),
                            base_dir=spaces_root,
                        )
                        self._send_json(sp)
                    elif path == "/api/spaces/document-page":
                        img = render_space_pdf_page(
                            str(payload["space_id"]),
                            str(payload["name"]),
                            int(payload["page"]),
                            base_dir=spaces_root,
                        )
                        self._send_json({"image": img})
                    elif path == "/api/spaces/retrieve":
                        combined_sources: list[dict[str, Any]] = []
                        seen_names: set[str] = set()
                        sid_opt = payload.get("space_id")
                        sp_obj = None
                        if sid_opt:
                            sp_obj = load_space(str(sid_opt), base_dir=spaces_root)
                            if sp_obj:
                                for s in sp_obj.get("sources", []):
                                    combined_sources.append(s)
                                    seen_names.add(s.get("name", ""))
                        for extra in payload.get("sources") or []:
                            if isinstance(extra, dict) and extra.get("name") and extra["name"] not in seen_names:
                                combined_sources.append(extra)
                                seen_names.add(extra["name"])
                        budget = max(300 if payload.get("linked_folder") else 1200,
                                     min(28000, int(payload.get("token_budget") or 4800)))
                        ret = retrieve_relevant_pages(
                            combined_sources,
                            str(payload.get("query") or ""),
                            recent_context=str(payload.get("recent_context") or ""),
                            token_budget=budget,
                            index_path=(space_index_path(str(sid_opt), spaces_root)
                                        if sp_obj and not AIRLOCK.ephemeral_mode
                                        and not payload.get("ephemeral") and not payload.get("sources")
                                        else None),
                        )
                        block = decisions.prompt_block(sp_obj) if sp_obj else None
                        if block:
                            ret["decisions"] = {"used": block["decisions"], "withheld": block["withheld"],
                                                "text": block["text"]}
                        elif sp_obj:
                            held = [d["label"] for d in decisions.view(sp_obj) if d.get("status") == "approved" and d["review"]]
                            ret["decisions"] = {"used": [], "withheld": held}
                        self._send_json(ret)
                    elif path == "/api/spaces/staff":
                        sid = str(payload["space_id"])
                        action = str(payload.get("action") or "")
                        if action == "export":
                            sp_obj = load_space(sid, base_dir=spaces_root)
                            if not sp_obj:
                                raise ValueError("Space not found.")
                            self._send_json({"markdown": staff_copy.export(sp_obj, str(payload.get("copy_id") or ""))})
                        else:
                            self._send_json(staff_copy.act(sid, action, payload, base_dir=spaces_root))
                    elif path == "/api/spaces/decisions":
                        sid = str(payload["space_id"])
                        action = str(payload.get("action") or "")
                        if action == "add":
                            sp = decisions.add(sid, rule=payload.get("rule"), evidence=payload.get("evidence") or [],
                                               rationale=payload.get("rationale") or "",
                                               suggested=payload.get("suggested") is True, base_dir=spaces_root)
                        else:
                            sp = decisions.update(sid, str(payload.get("decision_id") or ""), action,
                                                  rule=payload.get("rule"), rationale=payload.get("rationale"),
                                                  evidence=payload.get("evidence"), base_dir=spaces_root)
                        self._send_json(sp)
                    elif path == "/api/spaces/pins/add":
                        sp = add_pin_to_space(
                            str(payload["space_id"]),
                            text=str(payload.get("text") or ""),
                            category=str(payload.get("category") or "Takeaways & Questions"),
                            base_dir=spaces_root,
                        )
                        self._send_json(sp)
                    elif path == "/api/spaces/pins/update":
                        sp = update_pin_in_space(
                            str(payload["space_id"]),
                            str(payload["pin_id"]),
                            checked=payload.get("checked") if "checked" in payload else None,
                            text=payload.get("text"),
                            category=payload.get("category"),
                            base_dir=spaces_root,
                        )
                        self._send_json(sp)
                    elif path == "/api/spaces/pins/delete":
                        sp = delete_pin_from_space(
                            str(payload["space_id"]),
                            str(payload["pin_id"]),
                            base_dir=spaces_root,
                        )
                        self._send_json(sp)
                    elif path == "/api/spaces/brief":
                        sp_obj = load_space(str(payload["space_id"]), base_dir=spaces_root)
                        if not sp_obj:
                            self._send_json({"error": "Space not found"}, HTTPStatus.NOT_FOUND)
                            return
                        custom = payload.get("custom_terms")
                        terms = [str(x) for x in custom] if isinstance(custom, list) else None
                        self._send_json(
                            format_space_brief_markdown(
                                sp_obj,
                                redact=bool(payload.get("redact")),
                                custom_redact_terms=terms,
                            )
                        )
                    else:
                        self._send_json({"error": "Unknown space action."}, HTTPStatus.NOT_FOUND)
                except (KeyError, TypeError, ValueError) as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/setup":
                if AIRLOCK.locked:
                    self._send_json(
                        {"error": "Offline Lock is ON. Turn off Offline Lock in the top bar before downloading engine updates."},
                        HTTPStatus.FORBIDDEN,
                    )
                    return
                if not payload.get("dry_run") and engine.state.process and engine.state.process.poll() is None:
                    self._send_json({"error": "Stop the active model before changing the engine."}, HTTPStatus.CONFLICT)
                    return
                installing = not payload.get("dry_run")
                if installing and not setup_lock.acquire(blocking=False):
                    self._send_json({"error": "Engine installation already in progress."}, HTTPStatus.CONFLICT)
                    return
                try:
                    res = bootstrap_llama_server(
                        report=report_setup if installing else None,
                        hw=engine.hardware,
                        backend_override=payload.get("backend"),
                        dry_run=bool(payload.get("dry_run", False)),
                    )
                    if res.get("installed"):
                        engine.refresh_hardware()
                    self._send_json(res)
                except AirlockBlockedError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_GATEWAY)
                finally:
                    if installing:
                        report_setup({})
                        setup_lock.release()
                return

            if path == "/api/chats":
                chat_id = str(payload.get("id") or f"chat_{int(secrets.randbelow(10**9))}")
                messages = payload.get("messages") or []
                if AIRLOCK.ephemeral_mode or payload.get("ephemeral") is True:
                    self._send_json(
                        {
                            "id": chat_id,
                            "title": payload.get("title") or "Private session",
                            "model_id": str(payload.get("model_id") or ""),
                            "space_id": str(payload.get("space_id") or ""),
                            "ephemeral": True,
                            "messages": messages,
                        }
                    )
                    return
                try:
                    saved = save_chat(
                        chat_id=chat_id,
                        messages=messages,
                        model_id=str(payload.get("model_id") or ""),
                        title=payload.get("title"),
                        space_id=str(payload.get("space_id") or ""),
                        base_dir=chats_root,
                    )
                    self._send_json(saved)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path in ("/api/downloads/start", "/api/downloads/resume"):
                if AIRLOCK.locked:
                    self._send_json(
                        {"error": "Offline Lock is ON. Turn off Offline Lock in the top bar before downloading a model."},
                        HTTPStatus.FORBIDDEN,
                    )
                    return
                model_id = payload.get("model_id")
                try:
                    model = engine.resolve_model(str(model_id or ""))
                    job = engine.downloads.start(model)
                    self._send_json(job.to_dict())
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/downloads/pause":
                ok = engine.downloads.pause(str(payload.get("model_id") or ""))
                self._send_json({"paused": ok})
                return

            if path == "/api/downloads/cancel":
                ok = engine.downloads.cancel(
                    str(payload.get("model_id") or ""),
                    remove_partial=bool(payload.get("remove_partial", False)),
                )
                self._send_json({"cancelled": ok})
                return

            if path == "/api/models/delete":
                mid = str(payload.get("model_id") or "")
                try:
                    model = engine.resolve_model(mid)
                    if model.source == "imported":
                        self._send_json(
                            {"error": "Vulcaris doesn't delete files you opened from your own folders. "
                                      "Use Remove from list instead."},
                            HTTPStatus.CONFLICT,
                        )
                        return
                    if engine.state.active_model and engine.state.active_model.id == model.id:
                        engine.stop()
                    res = engine.downloads.delete_model_files(model)
                    engine.refresh_hardware()
                    self._send_json({"deleted": bool(res["deleted_files"]), **res})
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
                except OSError as exc:
                    self._send_json({"error": f"Failed to delete model files: {exc}"}, HTTPStatus.CONFLICT)
                return

            if path in (
                "/api/settings/reset", "/api/settings/finish-setup",
                "/api/settings/workspace-mode", "/api/settings/runtime-profile",
                "/api/settings/placement-check", "/api/settings/parallel-requests",
                "/api/settings/reasoning", "/api/settings/speculative",
            ):
                origin = self.headers.get("Origin")
                if origin and origin != f"http://{self.headers.get('Host', '')}":
                    self._send_json({"error": "Use the Vulcaris window for this action."}, 403)
                    return
                from dataclasses import replace
                config = engine.config
                if path.endswith("/reset"):
                    updated = type(config)(
                        models_dir=config.models_dir, api_key=config.api_key, port=config.port,
                        imported_models=config.imported_models,
                    )
                elif path.endswith("/runtime-profile"):
                    profile = payload.get("profile")
                    if not isinstance(profile, str) or profile not in RUNTIME_PROFILES:
                        self._send_json({"error": "Choose Quality, Balanced, or Max Speed."}, 400)
                        return
                    updated = replace(config, runtime_profile=profile)
                elif path.endswith("/workspace-mode"):
                    mode = payload.get("mode")
                    if mode not in ("basic", "advanced"):
                        self._send_json({"error": "Choose Basic or Advanced."}, 400)
                        return
                    updated = replace(config, workspace_mode=mode)
                elif path.endswith("/placement-check"):
                    enabled = payload.get("enabled")
                    if not isinstance(enabled, bool):
                        self._send_json({"error": "Choose on or off for the placement check."}, 400)
                        return
                    if payload.get("clear_results") is True:
                        clear_placement_results()
                    updated = replace(config, placement_check=enabled)
                elif path.endswith("/parallel-requests"):
                    choice = payload.get("parallel")
                    if choice not in ("auto", "1", "2", "4"):
                        self._send_json({"error": "Choose Auto, 1, 2 or 4 parallel requests."}, 400)
                        return
                    updated = replace(config, parallel_requests=choice)
                elif path.endswith("/reasoning"):
                    choice = payload.get("reasoning")
                    if choice not in REASONING_CHOICES:
                        self._send_json({"error": "Choose model default, off, or a 1,024, 4,096 or 16,384 token limit."}, 400)
                        return
                    updated = replace(config, reasoning=choice)
                elif path.endswith("/speculative"):
                    choice = payload.get("speculative")
                    if choice not in SPECULATIVE_CHOICES:
                        self._send_json({"error": "Choose off or reuse repeated text."}, 400)
                        return
                    updated = replace(config, speculative=choice)
                else:
                    active = engine.state.active_model
                    chosen = payload.get("model_id")
                    if payload.get("require_ready") and not (
                            active and active.id == chosen and engine.state.lifecycle == "ready"
                            and engine.state.backend_mode == "llama-server"):
                        self._send_json({"error": "Start the selected model again before finishing setup."}, 409)
                        return
                    keep = payload.get("keep_default") is True and bool(config.default_model)
                    if keep:
                        updated = replace(config, setup_complete=True)
                    elif active and active.id == chosen and engine.state.lifecycle == "ready" and engine.state.backend_mode == "llama-server":
                        updated = replace(config, setup_complete=True, default_model=active.id)
                    else:
                        updated = replace(config, setup_complete=True)
                try:
                    save_config(updated)
                except OSError:
                    self._send_json({"error": "Could not save settings. Check the Vulcaris data folder."}, 500)
                    return
                engine.config = updated
                if path.endswith("/reset"):
                    engine.stop()
                self._send_json({"ok": True})
                return

            if path.startswith("/api/requests/") and path.endswith("/cancel"):
                if not self._local_admin():
                    return
                try:
                    ident = int(path.split("/")[3])
                except ValueError:
                    ident = 0
                if admission.cancel(ident):
                    self._send_json({"ok": True})
                else:
                    self._send_json({"error": "That request has already finished."}, HTTPStatus.NOT_FOUND)
                return

            if path in ("/api/acceleration/check", "/api/acceleration/cancel", "/api/acceleration/install"):
                if not self._local_admin():
                    return
                if path.endswith("/cancel"):
                    accel_job.cancel.set()
                    self._send_json({"ok": True})
                    return
                if path.endswith("/install"):
                    if AIRLOCK.locked:
                        self._send_json({"error": "Offline Lock is ON. Turn it off before downloading an engine."},
                                        HTTPStatus.FORBIDDEN)
                        return
                    if accel_job.state["running"]:
                        self._send_json({"error": "Wait for the acceleration check to finish."}, HTTPStatus.CONFLICT)
                        return
                    try:
                        from vulcaris.setup_engine import install_extra_engine
                        self._send_json(install_extra_engine(str(payload.get("backend") or ""),
                                                             dry_run=payload.get("dry_run") is True))
                    except AirlockBlockedError as exc:
                        self._send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
                    except Exception as exc:
                        self._send_json({"error": str(exc)}, HTTPStatus.BAD_GATEWAY)
                    return
                if engine.api_activity.active or engine.state.lifecycle == "loading" or optimizer.state["running"]:
                    self._send_json({"error": "Wait for running requests and model loading to finish."},
                                    HTTPStatus.CONFLICT)
                    return
                # Check with the model in use, so the results describe it; otherwise the smallest installed one.
                loaded = Path(engine.state.gguf_path) if engine.state.gguf_path else None
                model = (Path(payload["model_path"]) if payload.get("model_path") else
                         loaded if loaded and loaded.is_file() else acceleration.default_model(engine.config.models_dir))
                if not model or not model.is_file() or model.suffix.lower() != ".gguf":
                    self._send_json({"error": "Install a model first, or choose a GGUF file."}, HTTPStatus.BAD_REQUEST)
                    return
                # Each check needs the device to itself. Stop the current model first.
                engine.stop()
                if not accel_job.start(engine.hardware.llama_server_path, model):
                    self._send_json({"error": "An acceleration check is already running."}, HTTPStatus.CONFLICT)
                    return
                self._send_json({"ok": True, "model": model.name})
                return

            if path == "/api/engine/cache/clear":
                if not self._local_admin():
                    return
                try:
                    self._send_json(engine.clear_slot_caches())
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.CONFLICT)
                return

            if path == "/api/config":
                if "models_dir" in payload and payload["models_dir"]:
                    engine.config.models_dir = str(payload["models_dir"])
                if "default_context" in payload:
                    engine.config.default_context = int(payload["default_context"])
                if "kv_quant" in payload:
                    engine.config.kv_quant = str(payload["kv_quant"])
                save_config(engine.config)
                self._send_json(engine.config.to_dict())
                return

            if path == "/api/verify-tools":
                target_model = str(
                    payload.get("model_id")
                    or (engine.state.active_model.id if engine.state.active_model else load_catalog()[0].id)
                )
                try:
                    bp = self._bound_port()
                    report = verify_external_coding_workflows(
                        root_url=f"http://127.0.0.1:{bp}",
                        model_id=target_model,
                        api_key=engine.config.api_key,
                    )
                    self._send_json(report)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_GATEWAY)
                return

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    BenchHandler.optimizer = optimizer
    return BenchHandler


def arena_action(payload: dict[str, Any]) -> Any:
    """One Model arena request. Votes and the Automatic setting are not saved in a Private Session."""
    action = str(payload.get("action") or "")
    if action in ("vote", "guide", "delete", "clear") and AIRLOCK.ephemeral_mode:
        raise ValueError("Private conversations save nothing. Turn off Private to save votes.")
    if action == "board":
        return arena.board()
    if action == "vote":
        arena.record(payload)
        return arena.board()
    if action == "guide":
        arena.set_guide(payload.get("on"))
        return arena.board()
    if action == "delete":
        arena.delete_vote(payload.get("id"))
        return arena.board()
    if action == "clear":
        arena.clear()
        return arena.board()
    raise ValueError("Unknown arena action.")


def scan_table_action(payload: dict[str, Any]) -> Any:
    """One Scan to table request. Saving anything is refused in a Private Session."""
    action = str(payload.get("action") or "")
    tid = str(payload.get("table_id") or "")
    if action in ("create", "put_image", "put_row", "rename") and AIRLOCK.ephemeral_mode:
        raise ValueError("Private conversations save nothing. The table stays on this screen until you close it.")
    if action == "presets":
        return scan_table.presets()
    if action == "sample":
        return {"files": scan_table.sample()}
    if action == "build":
        return scan_table.build_row(str(payload.get("preset") or ""), payload.get("reply"), payload.get("bands"),
                                    name=str(payload.get("name") or ""), height=float(payload.get("height") or 0),
                                    date_order=str(payload.get("date_order") or "auto"),
                                    angle=float(payload.get("angle") or 0))
    if action == "recheck":
        row = payload.get("row")
        if not isinstance(row, dict) or not row.get("reply"):
            raise ValueError("Read the image first.")
        return scan_table.recheck(row, payload.get("edits"), payload.get("date_order"))
    if action == "csv":
        table = scan_table.get(tid) if tid else payload.get("table")
        if not isinstance(table, dict):
            raise ValueError("Unknown table.")
        return {"csv": scan_table.to_csv(table, "items" if payload.get("kind") == "items" else "rows")}
    if action == "create":
        return scan_table.create(payload.get("title"), payload.get("preset"))
    if action == "put_image":
        return scan_table.put_image(tid, payload.get("name"), payload.get("data"))
    if action == "put_row":
        row = payload.get("row")
        if not isinstance(row, dict) or not row.get("reply"):
            raise ValueError("Send a row.")
        # Saved statuses always come from the checks, never from the request.
        return scan_table.summary(scan_table.put_row(tid, scan_table.recheck(row)))
    if action == "list":
        return {"tables": scan_table.list_tables()}
    if action == "get":
        return scan_table.get(tid)
    if action == "rename":
        return scan_table.rename(tid, payload.get("title"))
    if action == "remove_image":
        return scan_table.summary(scan_table.remove_image(tid, payload.get("name")))
    if action == "delete":
        return {"deleted": scan_table.delete(tid)}
    raise ValueError("Unknown Scan to table action.")


def create_server(
    host: str = "127.0.0.1",
    port: int = 4141,
    engine: BenchEngine | None = None,
    chats_root: Path | None = None,
    spaces_root: Path | None = None,
) -> tuple[ThreadingHTTPServer, BenchEngine]:
    eng = engine or BenchEngine()
    AIRLOCK.set_locked(bool(eng.config.airlock_locked))
    if host not in _LOOPBACK_HOSTS and not eng.config.api_key.strip():
        eng.config.api_key = f"vulcaris_{secrets.token_urlsafe(18)}"
    knowledge = Knowledge(spaces_root or spaces_dir()) if host in _LOOPBACK_HOSTS else None

    workflows = Workflows(eng, knowledge, knowledge.spaces.parent, busy=None) if knowledge else None

    class StudioServer(ThreadingHTTPServer):
        def server_close(self):
            handler_cls.optimizer.cancel.set()
            worker = handler_cls.optimizer.worker
            if worker:
                worker.stop()
            if workflows:
                workflows.close()
            if knowledge:
                knowledge.close()
            super().server_close()

    handler_cls = _create_handler(eng, host, port, chats_root=chats_root, spaces_root=spaces_root,
                                  knowledge=knowledge, workflows=workflows)
    server = StudioServer((host, port), handler_cls)
    return server, eng


def serve_vulcaris(
    model_id: str | None = None,
    host: str = "127.0.0.1",
    port: int = 4141,
    gguf_path: str | None = None,
    mmproj_path: str | None = None,
    context_length: int | None = None,
    kv_quant: str | None = None,
    reserve_gb: float = 0,
    open_ui: bool = True,
    app_mode: bool = False,
) -> int:
    server, engine = create_server(host=host, port=port)
    catalog = load_catalog()
    initial_model = model_id or (engine.config.setup_complete and engine.config.default_model) or catalog[0].id
    status = engine.launch(
        initial_model,
        reuse=True,
        gguf_path=gguf_path,
        mmproj_path=mmproj_path,
        context_length=context_length,
        kv_quant=kv_quant, reserve_gb=reserve_gb,
        automatic=context_length is None and kv_quant is None,
        placement=engine.placement_mode(),
        parallel=engine.config.parallel_requests,
    )

    ui_url = f"http://{host}:{port}"
    print(f"Vulcaris Desktop UI:    {ui_url}")
    print(f"OpenAI-compatible API: {ui_url}/v1")
    print(f"Anthropic-compat API:  {ui_url}/v1/messages")
    if host not in _LOOPBACK_HOSTS:
        print(f"WARNING: Bound to non-loopback host ({host}). API key protection enabled:")
        print(f"  Authorization: Bearer {engine.config.api_key}")
    print(
        f"Active model:          {status['active_model']['name']} "
        f"[{status['backend_mode']} • {status['lifecycle']} • {status['active_plan']['fit_label']}]"
    )
    print("Press Ctrl+C to stop.\n")

    if open_ui:
        threading.Timer(0.4, lambda: _open_desktop_window(ui_url, app_mode=app_mode)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Vulcaris...")
    finally:
        engine.stop()
        server.server_close()
    return 0
