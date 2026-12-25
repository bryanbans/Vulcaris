"""Standalone native desktop GUI entrypoint for Vulcaris (`Vulcaris.exe`).

Runs the local Vulcaris HTTP/API server on a background thread and opens a native
OS WebView window via `pywebview` (Edge WebView2 on Windows, WKWebView on macOS)
with zero terminal window. Closing the window cleanly shuts down `llama-server`.
"""

from __future__ import annotations

import socket
import sys
import threading
import time
import webbrowser

if len(sys.argv) >= 2 and sys.argv[1] == "--sandbox-worker":
    from vulcaris.sandbox import sandbox_worker_main

    raise SystemExit(sandbox_worker_main(sys.argv[2:]))


def _pick_port(preferred: int = 4141) -> int:
    for port in (preferred, preferred + 10, preferred + 20, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return int(s.getsockname()[1])
            except OSError:
                continue
    return preferred


class DesktopApi:
    """Native helpers exposed to the page as window.pywebview.api."""

    def __init__(self) -> None:
        self._window = None

    def pick_project_folder(self) -> str | None:
        """Return just the local directory explicitly selected in the native picker."""
        import webview

        if self._window is None:
            return None
        dialog = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
        chosen = self._window.create_file_dialog(dialog, allow_multiple=False)
        if not chosen:
            return None
        return str(chosen[0] if isinstance(chosen, (list, tuple)) else chosen)

    def pick_gguf(self, purpose: str = "model") -> str | None:
        import webview  # type: ignore

        if self._window is None:
            return None
        dialog = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        label = "Vision projector" if purpose == "projector" else "GGUF model"
        chosen = self._window.create_file_dialog(
            dialog, allow_multiple=False, file_types=(f"{label} (*.gguf)", "All files (*.*)"),
        )
        if not chosen:
            return None
        return str(chosen[0] if isinstance(chosen, (list, tuple)) else chosen)


def probe_update() -> int:
    """Exercise the packaged server and WebView in a disposable profile before activation."""
    import os
    import tempfile
    import webview
    from vulcaris.server import create_server
    watchdog = threading.Timer(45, os._exit, args=(1,))
    watchdog.daemon = True
    watchdog.start()
    # WebView2 can hold a file for a moment after closing. That must not fail a check that passed.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        os.environ["VULCARIS_HOME"] = profile
        server, engine = create_server(host="127.0.0.1", port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        ok = threading.Event()
        try:
            window = webview.create_window("Vulcaris update check",
                                           f"http://127.0.0.1:{server.server_port}", hidden=True)

            def ready():
                try:
                    if window.evaluate_js("document.readyState === 'complete' && typeof localRequest === 'function' && !!document.getElementById('nav-models')"):
                        ok.set()
                finally:
                    window.destroy()

            window.events.loaded += ready
            webview.start(gui="edgechromium", private_mode=True, storage_path=profile)
        finally:
            engine.stop()
            server.shutdown()
            server.server_close()
    watchdog.cancel()
    return 0 if ok.is_set() else 1


def main() -> int:
    if sys.argv[1:] == ["--update-probe"]:
        try:
            return probe_update()
        except Exception:
            return 1
    from vulcaris import update_trial
    try:
        if not update_trial.begin():
            return 0
    except (OSError, ValueError):
        pass  # A broken trial record never blocks startup.
    try:
        from vulcaris.models import load_catalog
        from vulcaris.server import create_server
        from vulcaris.tempclean import sweep_in_background
        from vulcaris.updates import updates
        sweep_in_background()
        port = _pick_port(4141)
        server, engine = create_server(host="127.0.0.1", port=port)
        updates.start()
    except Exception:
        if update_trial.failed():
            return 1
        raise

    # Reserve the initial state while verification runs. A later user action
    # replaces this state and takes precedence over the background startup.
    catalog = load_catalog()
    initial_model = engine.config.default_model or catalog[0].id
    initial_state = engine.state
    initial_state.backend_mode = "llama-server"
    initial_state.lifecycle = "loading"
    # Start HTTP immediately; the UI can show that startup is in progress.
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()
    def start_default_model() -> None:
        try:
            from vulcaris import recovery
            saved = any(m.id == engine.config.default_model and m.local_path for m in engine.all_models())
            if engine.recovery_available() and recovery.auto_resume(engine.config, default_installed=saved):
                engine.restore_working(_startup_state=initial_state)
            else:
                with engine._lifecycle_lock:
                    if engine.state is initial_state:
                        engine.launch(initial_model, automatic=True, placement=engine.placement_mode(), reuse=True)
        except (OSError, ValueError) as exc:
            with engine._lifecycle_lock:
                if engine.state is initial_state:
                    engine.state.backend_mode = "llama-server"
                    engine.state.lifecycle = "error"
                    engine.state.last_error = str(exc)

    threading.Thread(target=start_default_model, daemon=True).start()

    url = f"http://127.0.0.1:{port}"

    try:
        try:
            import webview  # type: ignore

            webview.settings["ALLOW_DOWNLOADS"] = True
            desktop_api = DesktopApi()
            desktop_api._window = webview.create_window(
                "Vulcaris",
                url=url,
                width=1280,
                height=840,
                min_size=(960, 640),
                background_color="#171b1e",
                js_api=desktop_api,
            )
            window = desktop_api._window

            def loaded() -> None:
                try:
                    if window.evaluate_js("document.readyState === 'complete' && typeof localRequest === 'function' && !!document.getElementById('nav-models')"):
                        update_trial.confirm()
                except Exception:
                    pass  # The next start asks again.

            window.events.loaded += loaded
            # On Windows, prefer Edge WebView2; on macOS, WKWebView is automatic
            gui_hint = {"win32": "edgechromium", "linux": "gtk"}.get(sys.platform)
            webview.start(gui=gui_hint)
        except Exception:
            # Graceful fallback if WebView runtime is missing
            webbrowser.open(url)
            try:
                update_trial.confirm()
            except OSError:
                pass
            while True:
                time.sleep(1.0)
    except KeyboardInterrupt:
        pass
    finally:
        engine.wait_for_recovery_save()
        engine.stop()
        server.shutdown()
        server.server_close()

    try:
        updates.finish()
    except (OSError, ValueError):
        pass  # Fail closed if the staged installer changed.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
