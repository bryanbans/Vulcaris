"""Last-working launch records reject stale or corrupt artifacts."""
import json
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from vulcaris import recovery
from vulcaris.airlock import AIRLOCK
from vulcaris.engine import BenchEngine
from vulcaris.models import get_model
from vulcaris.storage import BenchConfig
from tests.test_core import _mock_hw
from tests.test_placement import FakeProc


class LaunchRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict("os.environ", {"VULCARIS_HOME": self.temp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.root = Path(self.temp.name)
        self.model = get_model("qwen2.5-coder-7b")
        self.weights = self.root / self.model.default_filename
        self.weights.write_bytes(b"fixture model")
        binary = self.root / "llama-server.exe"
        binary.write_bytes(b"fixture runtime")
        self.hw = _mock_hw(16, 32)
        self.hw.llama_server_path = str(binary)
        self.engine = BenchEngine(hardware=self.hw, config=BenchConfig(models_dir=str(self.root)))
        self.addCleanup(self.engine.stop)
        AIRLOCK.set_ephemeral_mode(False)
        self.addCleanup(AIRLOCK.set_ephemeral_mode, False)

    def test_saved_launch_revalidates_artifacts_and_private_session(self):
        def start(cmd, **kwargs):
            if start.fail:
                start.fail = False
                raise OSError("injected process creation failure")
            return FakeProc(cmd)
        start.fail = False
        with patch("vulcaris.engine.subprocess.Popen", side_effect=start), \
                patch("vulcaris.engine.threading.Thread") as thread:
            self.engine.launch(self.model.id, context_length=4096, kv_quant="f16", reserve_gb=0.5,
                               _threads=4, reuse=True)
            self.engine.state.lifecycle = "ready"
            self.engine.remember_working()
            thread.call_args.kwargs["target"]()
            saved = recovery.load(self.hw)
            self.assertEqual((saved["context_length"], saved["kv_quant"], saved["reserve_gb"]), (4096, "f16", 0.5))
            self.assertEqual(saved["_threads"], 4)
            self.assertTrue(recovery.auto_resume(self.engine.config))
            self.assertFalse(recovery.auto_resume(replace(self.engine.config, default_model="another-model")))
            other = replace(self.engine.config, default_model="another-model", setup_complete=True)
            with patch.object(recovery, "preferences", return_value=json.loads(
                    (recovery.vulcaris_home() / "last-working-launch.json").read_text(encoding="utf-8"))["preferences"]):
                self.assertFalse(recovery.auto_resume(other, default_installed=True))
                self.assertTrue(recovery.auto_resume(other))
            previous = self.engine.state.process
            start.fail = True
            failed = self.engine.launch(self.model.id, context_length=8192, reuse=True)
            self.assertEqual(failed["lifecycle"], "error")
            self.assertIn("injected", failed["last_error"])
            self.engine.restore_working()
            self.assertTrue(previous.stopped)
            self.assertEqual(self.engine.state.active_plan.recommended_context, 4096)
            args = self.engine.state.active_plan.llama_server_args
            self.assertEqual(args[args.index("-t") + 1], "4")
            AIRLOCK.set_ephemeral_mode(True)
            with self.assertRaisesRegex(ValueError, "Private Session"):
                self.engine.restore_working()
            AIRLOCK.set_ephemeral_mode(False)
            self.weights.write_bytes(b"changed model")
            with self.assertRaisesRegex(ValueError, "changed"):
                recovery.load(self.hw)

    def test_corrupt_record_is_not_silently_used(self):
        (self.root / "last-working-launch.json").write_text('{"version": 1}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "cannot be checked"):
            recovery.load(self.hw)

    def test_changed_runtime_hardware_and_failed_write_are_rejected(self):
        settings = {"model_id": self.model.id, "gguf_path": str(self.weights), "mmproj_path": None,
                    "context_length": 4096, "kv_quant": "f16", "gpu_offload": True,
                    "reserve_gb": .5, "automatic": False, "runtime_profile": "quality", "placement": "plan",
                    "_threads": 4, "_gpu_layers_override": None, "_force_full_moe_cpu": False,
                    "_native_batch": None}
        record = recovery.build(settings, self.hw, self.engine.config)
        recovery.save(record)
        path = self.root / "last-working-launch.json"
        before = path.read_bytes()
        with patch("vulcaris.recovery.os.replace", side_effect=OSError("injected")):
            with self.assertRaises(OSError):
                recovery.save(record)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.root.glob(".launch-*.tmp")), [])
        self.assertEqual(recovery.load(self.hw)["_threads"], 4)
        with self.assertRaisesRegex(ValueError, "PC has changed"):
            recovery.load(replace(self.hw, cpu_name="different CPU"))
        Path(self.hw.llama_server_path).write_bytes(b"changed runtime")
        with self.assertRaisesRegex(ValueError, "changed"):
            recovery.load(self.hw)

    def test_stop_during_verification_cancels_restore(self):
        entered, resume = threading.Event(), threading.Event()
        errors = []
        settings = {"model_id": self.model.id, "gguf_path": str(self.weights), "mmproj_path": None,
                    "context_length": 4096, "kv_quant": "f16", "gpu_offload": True,
                    "reserve_gb": 0.5, "automatic": False, "runtime_profile": "quality", "placement": "plan",
                    "_threads": None, "_gpu_layers_override": None, "_force_full_moe_cpu": False,
                    "_native_batch": None}

        def checked(_hw):
            entered.set()
            self.assertTrue(resume.wait(5))
            return settings

        def restore():
            try:
                self.engine.restore_working()
            except ValueError as exc:
                errors.append(str(exc))

        with patch("vulcaris.recovery.load", side_effect=checked), \
                patch.object(self.engine, "launch") as launch:
            worker = threading.Thread(target=restore)
            worker.start()
            self.assertTrue(entered.wait(5))
            self.engine.stop()
            resume.set()
            worker.join(5)
            self.assertFalse(worker.is_alive())
            launch.assert_not_called()
        self.assertIn("changed", errors[0])

    def test_startup_cannot_take_over_after_a_user_action(self):
        original = self.engine.state
        original.lifecycle = "loading"
        self.engine.stop()
        with patch("vulcaris.recovery.load") as load, patch.object(self.engine, "launch") as launch:
            with self.assertRaisesRegex(ValueError, "changed"):
                self.engine.restore_working(_startup_state=original)
            load.assert_not_called()
            launch.assert_not_called()

    def test_automatic_restore_preflights_the_automatic_plan(self):
        settings = {"model_id": self.model.id, "gguf_path": str(self.weights), "mmproj_path": None,
                    "context_length": None, "kv_quant": None, "gpu_offload": True,
                    "reserve_gb": 0.5, "automatic": True, "runtime_profile": "quality", "placement": "plan",
                    "_threads": None, "_gpu_layers_override": None, "_force_full_moe_cpu": False,
                    "_native_batch": None}
        with patch("vulcaris.recovery.load", return_value=settings), \
                patch("vulcaris.engine.plan_automatic", return_value=SimpleNamespace(tier_mode="insufficient", ssd_mmap_gb=0)) as plan, \
                patch.object(self.engine, "launch") as launch:
            with self.assertRaisesRegex(ValueError, "no longer fits"):
                self.engine.restore_working()
            self.assertIsNone(plan.call_args.kwargs["context_limit"])
            launch.assert_not_called()

    def test_completed_reply_can_be_recorded_after_engine_stops(self):
        with patch("vulcaris.engine.subprocess.Popen", side_effect=lambda cmd, **kw: FakeProc(cmd)), \
                patch("vulcaris.engine.threading.Thread") as thread:
            self.engine.launch(self.model.id, context_length=4096, reuse=True)
            self.engine.state.lifecycle = "ready"
            self.engine.remember_working()
            pending = thread.call_args.kwargs["target"]
            self.engine.stop()
            pending()
        self.assertTrue(recovery.exists())

    def test_private_session_does_not_record_a_completed_reply(self):
        with patch("vulcaris.engine.subprocess.Popen", side_effect=lambda cmd, **kw: FakeProc(cmd)), \
                patch("vulcaris.engine.threading.Thread") as thread:
            self.engine.launch(self.model.id, reuse=True)
            self.engine.state.lifecycle = "ready"
            AIRLOCK.set_ephemeral_mode(True)
            thread.reset_mock()
            self.engine.remember_working()
            thread.assert_not_called()
        self.assertFalse(recovery.exists())

    def test_reply_from_previous_process_cannot_record_a_new_launch(self):
        with patch("vulcaris.engine.subprocess.Popen", side_effect=lambda cmd, **kw: FakeProc(cmd)), \
                patch("vulcaris.engine.threading.Thread") as thread:
            self.engine.launch(self.model.id, reuse=True)
            old = self.engine.state.process
            self.engine.launch(self.model.id, context_length=4096, reuse=True)
            self.engine.state.lifecycle = "ready"
            thread.reset_mock()
            self.engine.remember_working(old)
            thread.assert_not_called()
        self.assertFalse(recovery.exists())
