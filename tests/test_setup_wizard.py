"""Setup preflight and completion checks against a disposable local server."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from vulcaris.engine import BenchEngine
from vulcaris.hardware import engine_hardware
from vulcaris.models import get_model
from vulcaris.server import create_server
from vulcaris.setup_engine import bootstrap_llama_server
from vulcaris.storage import BenchConfig
from dataclasses import replace

from vulcaris.manifest import recommend_for_hardware
from tests.test_core import _mock_hw


class WizardTests(unittest.TestCase):
    def test_engine_estimate_includes_only_matching_cuda_runtime(self):
        names = ["llama-b9999-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip",
                 "cudart-llama-bin-win-cuda-13.0-x64.zip"]
        assets = [{"name": name, "browser_download_url": "https://example.invalid/" + name,
                   "size": size * 2**20} for name, size in zip(names, [10, 15, 20])]
        with (patch("vulcaris.setup_engine.platform.system", return_value="Windows"),
              patch("vulcaris.setup_engine.platform.machine", return_value="AMD64"),
              patch("vulcaris.setup_engine.fetch_latest_release", return_value={"assets": assets}),
              patch("vulcaris.setup_engine._download_asset") as download):
            preview = bootstrap_llama_server(_mock_hw(8, 12), dry_run=True)
        self.assertEqual(preview["download_mib"], 25)
        self.assertEqual(preview["archives"], names[:2])
        download.assert_not_called()

    def test_windows_requires_checksums_and_reports_both_downloads(self):
        assets = [{"name": name, "browser_download_url": "https://example.invalid/" + name,
                   "digest": "sha256:" + str(i) * 64} for i, name in enumerate([
                       "llama-b9999-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip"])]
        events = []

        def download(url, path, expected_sha256, on_progress):
            self.assertEqual(expected_sha256, next(a["digest"][7:] for a in assets if a["name"] == path.name))
            on_progress(12, 24, 3, 4)

        with (tempfile.TemporaryDirectory() as td,
              patch("vulcaris.setup_engine.platform.system", return_value="Windows"),
              patch("vulcaris.setup_engine.platform.machine", return_value="AMD64"),
              patch("vulcaris.setup_engine.fetch_latest_release", return_value={"assets": assets}),
              patch("vulcaris.setup_engine.download_file", side_effect=download) as transfer,
              patch("vulcaris.setup_engine._extract_archive") as extract,
              patch("vulcaris.setup_engine._verify_engine", side_effect=RuntimeError("probe failed"))):
            def install():
                bootstrap_llama_server(_mock_hw(8, 12), target_bin_dir=Path(td) / "bin", report=events.append)

            with self.assertRaisesRegex(RuntimeError, "probe failed"):
                install()
            self.assertEqual([e["component"] for e in events if e.get("done") == 12], ["engine", "CUDA runtime"])
            self.assertEqual(events[-1], {"phase": "check"})
            transfer.reset_mock()
            extract.reset_mock()
            for index in [1, 0]:
                del assets[index]["digest"]
                with self.assertRaisesRegex(RuntimeError, "No SHA-256"):
                    install()
                self.assertEqual(transfer.call_count, index)
                self.assertEqual(extract.call_count, index)
                transfer.reset_mock()
                extract.reset_mock()

    def test_runtime_does_not_hide_physical_gpu(self):
        with tempfile.TemporaryDirectory() as td:
            hw = _mock_hw(8, 12)
            hw.llama_server_path = str(Path(td) / "llama-server")
            receipt = Path(td) / "benchlm-engine.json"
            receipt.write_text('{"backend":"cpu"}')
            cpu = engine_hardware(hw)
            self.assertEqual((cpu.gpu_backend, cpu.gpu_vram_gb, cpu.gpus), ("cpu", 0, []))
            self.assertEqual(hw.gpu_backend, "cuda")
            receipt.write_text('{"backend":"cuda"}')
            self.assertIs(engine_hardware(hw), hw)

    def test_count_is_local_and_requires_the_loaded_model(self):
        with tempfile.TemporaryDirectory() as td:
            engine = BenchEngine(hardware=_mock_hw(4, 10), config=BenchConfig(models_dir=td))
            target = "qwen2.5-coder-7b"
            engine.state.active_model = get_model(target)
            engine.state.lifecycle = "ready"
            engine.state.backend_mode = "llama-server"
            server, _ = create_server(port=0, engine=engine, spaces_root=Path(td) / "spaces")
            root = "http://127.0.0.1:" + str(server.server_port)
            threading.Thread(target=server.serve_forever, daemon=True).start()

            def count(model, origin):
                req = urllib.request.Request(root + "/api/plan/count", data=json.dumps({
                    "model_id": model, "messages": [{"role": "user", "content": "private"}]
                }).encode(), headers={"Content-Type": "application/json", "Origin": origin})
                with urllib.request.urlopen(req) as result:
                    return json.load(result)

            try:
                with patch("vulcaris.long_context._runtime_json") as runtime:
                    for model, origin, status in [(target, "https://example.com", 403), ("other", root, 409)]:
                        with self.assertRaises(urllib.error.HTTPError) as bad:
                            count(model, origin)
                        self.assertEqual(bad.exception.code, status)
                    runtime.assert_not_called()
                    runtime.side_effect = [{"prompt": "rendered"}, {"tokens": [1, 2, 3]}]
                    self.assertEqual(count(target, root), {"tokens": 3})
                    self.assertEqual(runtime.call_args.args[2]["content"], "rendered")
            finally:
                server.shutdown()
                server.server_close()

    def test_model_choice_and_finish_require_real_ready_model(self):
        with tempfile.TemporaryDirectory() as td, patch("vulcaris.server.save_config") as save:
            cfg = BenchConfig(models_dir=td, default_model="original")
            engine = BenchEngine(hardware=_mock_hw(4, 10), config=cfg)
            server, _ = create_server(port=0, engine=engine, spaces_root=Path(td) / "spaces")
            root = "http://127.0.0.1:" + str(server.server_port)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                target = "qwen2.5-coder-1.5b"
                url = root + "/api/plan?model_id=" + target + "&input_tokens=1500&gpu=0"
                with self.assertRaises(urllib.error.HTTPError) as bad:
                    urllib.request.urlopen(url)
                self.assertEqual(bad.exception.code, 400)
                with patch.object(engine, "refresh_hardware"), urllib.request.urlopen(url + "&output_tokens=600") as response:
                    preview = json.load(response)
                self.assertGreaterEqual(preview["recommended_context"], 2100)
                self.assertEqual(preview["gpu_layers"], 0)
                with patch.object(engine, "refresh_hardware"), urllib.request.urlopen(
                        url + "&output_tokens=600&min_context=8192") as response:
                    self.assertGreaterEqual(json.load(response)["recommended_context"], 8192)
                with self.assertRaises(urllib.error.HTTPError) as too_large:
                    urllib.request.urlopen(url + "&output_tokens=600&min_context=99999999")
                self.assertEqual(too_large.exception.code, 400)
                self.assertEqual(cfg.default_model, "original")
                save.assert_not_called()
                with urllib.request.urlopen(root + "/api/recommend?workload=coding&model_id=" + target) as r:
                    preview = json.load(r)
                self.assertEqual(preview["model"]["id"], target)
                self.assertEqual(preview["download_gb"], 1.04)
                with urllib.request.urlopen(root + "/setup.js") as r:
                    self.assertIn(b"require_ready", r.read())
                req = urllib.request.Request(root + "/api/settings/finish-setup",
                    data=json.dumps({"model_id": target, "require_ready": True}).encode(),
                    headers={"Content-Type": "application/json"})
                engine.state.active_model = get_model(target)
                for mode, status in [("demo", "ready"), ("llama-server", "loading")]:
                    engine.state.backend_mode = mode
                    engine.state.lifecycle = status
                    with self.assertRaises(urllib.error.HTTPError) as err:
                        urllib.request.urlopen(req)
                    self.assertEqual(err.exception.code, 409)
                    err.exception.close()
                save.assert_not_called()
                self.assertEqual(engine.config.default_model, "original")
                engine.state.lifecycle = "ready"
                # Setup for one assistant keeps the everyday default model.
                keep = urllib.request.Request(root + "/api/settings/finish-setup",
                    data=json.dumps({"model_id": target, "require_ready": True, "keep_default": True}).encode(),
                    headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(keep) as r:
                    self.assertEqual(r.status, 200)
                self.assertEqual(engine.config.default_model, "original")
                with urllib.request.urlopen(req) as r:
                    self.assertEqual(r.status, 200)
                self.assertEqual(engine.config.default_model, target)
                self.assertTrue(engine.config.setup_complete)
            finally:
                server.shutdown()
                server.server_close()


class SetupAdviceTests(unittest.TestCase):
    """Model selection explains one reason, the main limit and an alternative, as estimates only."""

    def advice(self, hw, task="chat", **kw):
        return recommend_for_hardware(hw, task, **kw).to_dict()

    def test_every_hardware_case_has_a_reason_limit_and_next_action(self):
        cases = {"gpu": _mock_hw(16, 24), "limited_gpu": _mock_hw(4, 10), "cpu": _mock_hw(0, 16),
                 "no_disk": _mock_hw(8, 12, 1.0),
                 "unreadable": replace(_mock_hw(8, 12), ram_total_gb=0, ram_available_gb=0, disk_free_gb=0)}
        kinds = {}
        for name, hw in cases.items():
            for task in ("chat", "coding", "vision"):
                rec = self.advice(hw, task)
                why = rec["explanation"]
                self.assertEqual(why["basis"], "estimate")
                self.assertIn("Not yet started or checked", why["basis_text"])
                self.assertTrue(why["reason"] and why["constraint"]["text"], (name, task))
                # Capacity is never described as ability.
                for word in ("better", "smarter", "best quality", "accurate"):
                    self.assertNotIn(word, (why["reason"] + why["constraint"]["text"]).lower())
                if why["alternative"]:
                    self.assertNotEqual(why["alternative"]["model_id"], rec["model"]["id"])
                    self.assertIn("Neither has been checked", why["alternative"]["trade_off"])
                kinds[name] = why
        self.assertEqual(kinds["cpu"]["constraint"]["kind"], "cpu")
        self.assertEqual(kinds["no_disk"]["constraint"]["kind"], "storage")
        self.assertIn("cannot start", kinds["no_disk"]["reason"])
        self.assertIsNone(kinds["no_disk"]["alternative"])
        self.assertEqual(len(kinds["unreadable"]["unknown"]), 2)
        self.assertEqual(kinds["gpu"]["unknown"], [])

    def test_alternative_shows_memory_trade_off_and_installed_model_is_credited(self):
        rec = self.advice(_mock_hw(8, 12), "coding")
        alt = rec["explanation"]["alternative"]
        self.assertEqual(alt["direction"], "lighter")
        self.assertLess(alt["memory_gb"], rec["plan"]["total_required_gb"])
        self.assertIn("leaving more memory for other apps", alt["trade_off"])
        with tempfile.TemporaryDirectory() as td:
            spec = replace(get_model("qwen2.5-coder-1.5b"), local_path=str(Path(td) / "m.gguf"))
            rec = self.advice(_mock_hw(4, 10), "coding", models=[spec], explicit_model=True)
        self.assertTrue(rec["installed"])
        self.assertIn("already installed", rec["explanation"]["reason"])
        self.assertTrue(rec["explanation"]["reason"].startswith("You chose"))
        self.assertIsNone(rec["explanation"]["alternative"])

    def test_wizard_keeps_estimate_reply_and_checks_separate(self):
        js = (Path(__file__).parents[1] / "vulcaris" / "ui" / "setup.js").read_text(encoding="utf8")
        for label in ("Estimated fit", "Answered locally", "Passed these checks", "no image was tested",
                      "was not run or scored", "What matters most", "Inspect ", "Back to ",
                      "Recommendation details", "no model for this task is installed"):
            self.assertIn(label, js)
        # A late reply or a restarted model cannot mark the current selection tested.
        self.assertIn("runKey(after) !== key", js)
        self.assertIn("testedFor !== runKey(st)", js)
        self.assertIn("Only Finish changes the default model", js)


class TestDownloadSize(unittest.TestCase):
    def test_label_adds_the_projector_and_specs_still_rebuild(self):
        from dataclasses import replace
        from vulcaris.models import ModelSpec, get_model
        gemma = get_model("gemma-3-12b-vision")
        self.assertEqual(gemma.download_gb(), 8.45)
        self.assertEqual(replace(gemma, local_path="x.gguf").download_gb(), 0.85)
        # Installed models are rebuilt from their own dictionary.
        self.assertEqual(ModelSpec(**gemma.to_dict()).id, gemma.id)
