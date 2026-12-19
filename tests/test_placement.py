"""Placement check: Vulcaris starts with whichever of its plan and llama.cpp's fit decodes faster."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from vulcaris import placement
from vulcaris.engine import BenchEngine
from vulcaris.hardware import GPUDevice, HardwareProfile
from vulcaris.models import get_model
from vulcaris.planner import plan_execution
from vulcaris.storage import BenchConfig


def _hw(vram: float = 16.0, ram: float = 60.0, binary: str | None = None) -> HardwareProfile:
    return HardwareProfile(
        os_name="Windows 11", cpu_name="Test CPU", cpu_cores=16, ram_total_gb=ram + 4, ram_available_gb=ram,
        gpu_name="Test RTX GPU", gpu_vram_gb=vram, gpu_backend="cuda", disk_free_gb=500.0, disk_path="C:\\",
        llama_server_path=binary, gpus=[GPUDevice(0, "Test RTX GPU", vram, vram - 0.5, "cuda")],
    )


class FakeProc:
    def __init__(self, cmd=None):
        self.cmd = cmd
        self.stdout = None
        self.returncode = None
        self.stopped = False

    def poll(self):
        return self.returncode

    def terminate(self):
        self.stopped = True
        self.returncode = 0

    def kill(self):
        self.terminate()

    def wait(self, timeout=None):
        return self.returncode


BENCH_CMD = [
    "llama-server", "-m", "model.gguf", "--port", "4142", "-c", "8192", "-ngl", "40", "-t", "8",
    "-fa", "on", "-ot", r"\.ffn_.*_exps\.=CPU",
]


class PlacementRulesTest(unittest.TestCase):
    def test_native_command_drops_overrides_and_lets_llama_cpp_fit(self):
        native = placement.native_fit_command(BENCH_CMD, reserve_gb=0)
        self.assertNotIn("-ot", native)
        self.assertEqual(native[native.index("-ngl") + 1], "auto")
        self.assertEqual(native[-4:], ["--fit", "on", "--fit-target", "1024"])
        self.assertEqual(native[native.index("-c") + 1], "8192")
        self.assertIn("-ot", BENCH_CMD)
        self.assertEqual(placement.native_fit_command(BENCH_CMD, reserve_gb=2.5)[-1], "2560")

    def test_only_partial_gpu_placements_are_checked(self):
        hw = _hw()
        small = plan_execution(get_model("qwen2.5-coder-7b"), hw, context_length=8192)
        large = plan_execution(get_model("llama-3.3-70b"), hw, context_length=8192)
        self.assertFalse(placement.placement_eligible(small, "cuda")[0])
        self.assertTrue(placement.placement_eligible(large, "cuda")[0])
        self.assertFalse(placement.placement_eligible(large, "cpu")[0])
        self.assertFalse(placement.placement_eligible(replace(large, gpu_layers=0), "cuda")[0])

    def test_native_must_be_measurably_faster(self):
        ours = {"decode_tok_per_sec": 40.0}
        self.assertEqual(placement.choose_winner(ours, {"decode_tok_per_sec": 46.5}), placement.NATIVE_FIT)
        self.assertEqual(placement.choose_winner(ours, {"decode_tok_per_sec": 40.5}), placement.VULCARIS)
        self.assertEqual(placement.choose_winner(ours, {"decode_tok_per_sec": 30.0}), placement.VULCARIS)
        self.assertEqual(placement.choose_winner(ours, None), placement.VULCARIS)

    def test_key_ignores_port_and_tracks_settings(self):
        args = dict(gguf="m.gguf", mmproj=None, binary="llama-server", gpus=[{"name": "GPU", "vram_gb": 16}])
        base = placement.placement_key(command=BENCH_CMD, **args)
        moved = list(BENCH_CMD)
        moved[moved.index("--port") + 1] = "5555"
        longer = list(BENCH_CMD)
        longer[longer.index("-c") + 1] = "16384"
        replanned = [arg for arg in BENCH_CMD if arg not in ("-ot", r"\.ffn_.*_exps\.=CPU")]
        replanned[replanned.index("-ngl") + 1] = "36"
        self.assertEqual(base, placement.placement_key(command=moved, **args))
        self.assertEqual(base, placement.placement_key(command=replanned, **args))
        self.assertNotEqual(base, placement.placement_key(command=longer, **args))
        self.assertNotEqual(base, placement.placement_key(
            command=BENCH_CMD, **{**args, "gpus": [{"name": "Other", "vram_gb": 8}]}))

    def test_results_are_saved_and_forgotten(self):
        placement.clear_results()
        result = placement.new_result(placement.NATIVE_FIT, {"vulcaris": {"decode_tok_per_sec": 1}})
        placement.save_result("k1", result)
        self.assertEqual(placement.load_results()["k1"]["winner"], placement.NATIVE_FIT)
        placement.forget_result("k1")
        self.assertNotIn("k1", placement.load_results())
        placement.save_result("k2", result)
        self.assertEqual(placement.clear_results(), 1)
        self.assertEqual(placement.load_results(), {})


class PlacementRaceTest(unittest.TestCase):
    def setUp(self):
        placement.clear_results()
        self.engine = BenchEngine(hardware=_hw(), config=BenchConfig(models_dir=tempfile.gettempdir()))
        self.proc_a = FakeProc(BENCH_CMD)
        self.engine.state.process = self.proc_a
        self.engine.state.lifecycle = "loading"
        self.started: list[FakeProc] = []
        self.ctx = {
            "placement_key": "race-key", "placement_cmd": BENCH_CMD, "reserve_gb": 0.0,
            "model_id": "llama-3.3-70b", "gguf_path": "model.gguf", "context_length": 8192, "kv_quant": "f16",
        }

    def _start(self, cmd):
        proc = FakeProc(cmd)
        self.started.append(proc)
        return proc

    def _race(self, speeds, healthy=True):
        with patch.object(self.engine, "_start_engine_process", side_effect=self._start), \
                patch.object(self.engine, "_wait_for_health", return_value=healthy), \
                patch.object(self.engine, "api_vram_free_now", return_value=None), \
                patch("vulcaris.engine.measure_upstream", side_effect=[
                    {"decode_tok_per_sec": s, "prefill_tok_per_sec": 500.0} for s in speeds]):
            self.engine._run_placement_race(self.proc_a, "http://127.0.0.1:4142", self.ctx)

    def test_keeps_llama_cpp_fit_when_it_decodes_faster(self):
        self._race([40.0, 46.5])
        self.assertEqual(len(self.started), 1)
        self.assertIn("--fit", self.started[0].cmd)
        self.assertNotIn("-ot", self.started[0].cmd)
        self.assertTrue(self.proc_a.stopped)
        self.assertIs(self.engine.state.process, self.started[0])
        self.assertEqual(self.engine.state.lifecycle, "ready")
        self.assertEqual(self.engine.state.placement["policy"], placement.NATIVE_FIT)
        saved = placement.load_results()["race-key"]
        self.assertEqual(saved["winner"], placement.NATIVE_FIT)
        self.assertEqual(saved["arms"]["llama_cpp_fit"]["decode_tok_per_sec"], 46.5)
        self.assertEqual(saved["model_id"], "llama-3.3-70b")

    def test_restarts_vulcaris_placement_when_the_gain_is_noise(self):
        self._race([40.0, 40.5])
        self.assertEqual(len(self.started), 2)
        self.assertTrue(self.started[0].stopped)
        self.assertNotIn("--fit", self.started[1].cmd)
        self.assertIn("-ot", self.started[1].cmd)
        self.assertIs(self.engine.state.process, self.started[1])
        self.assertEqual(self.engine.state.lifecycle, "ready")
        self.assertEqual(placement.load_results()["race-key"]["winner"], placement.VULCARIS)

    def test_falls_back_when_llama_cpp_fit_does_not_start(self):
        with patch.object(self.engine, "_start_engine_process", side_effect=self._start), \
                patch.object(self.engine, "_wait_for_health", side_effect=[False, True]), \
                patch.object(self.engine, "api_vram_free_now", return_value=None), \
                patch("vulcaris.engine.measure_upstream", return_value={"decode_tok_per_sec": 40.0}):
            self.engine._run_placement_race(self.proc_a, "http://127.0.0.1:4142", self.ctx)
        self.assertEqual(self.engine.state.lifecycle, "ready")
        self.assertNotIn("--fit", self.engine.state.process.cmd)
        saved = placement.load_results()["race-key"]
        self.assertEqual(saved["winner"], placement.VULCARIS)
        self.assertIn("did not start", saved["note"])

    def test_stops_quietly_when_the_user_moves_on(self):
        def user_stops(cmd):
            proc = self._start(cmd)
            self.engine.state.process = None
            return proc
        with patch.object(self.engine, "_start_engine_process", side_effect=user_stops), \
                patch.object(self.engine, "api_vram_free_now", return_value=None), \
                patch("vulcaris.engine.measure_upstream", return_value={"decode_tok_per_sec": 40.0}):
            self.engine._run_placement_race(self.proc_a, "http://127.0.0.1:4142", self.ctx)
        self.assertTrue(self.started[0].stopped)
        self.assertNotIn("race-key", placement.load_results())


class PlacementLaunchTest(unittest.TestCase):
    def setUp(self):
        placement.clear_results()
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        model = get_model("llama-3.3-70b")
        (root / model.default_filename).write_bytes(b"weights")
        self.binary = root / "llama-server.exe"
        self.binary.write_bytes(b"engine")
        self.engine = BenchEngine(hardware=_hw(binary=str(self.binary)), config=BenchConfig(models_dir=str(root)))
        self.commands: list[list[str]] = []

    def tearDown(self):
        self.engine.stop()
        self.tmp.cleanup()

    def _launch(self, mode):
        def popen(cmd, **_kwargs):
            self.commands.append(cmd)
            return FakeProc(cmd)
        with patch("vulcaris.engine.subprocess.Popen", side_effect=popen), \
                patch("vulcaris.engine.threading.Thread"):
            return self.engine.launch("llama-3.3-70b", context_length=8192, placement=mode)

    def test_first_fastest_launch_starts_vulcaris_placement_and_compares(self):
        status = self._launch("fastest")
        self.assertEqual(status["placement"]["phase"], "comparing")
        self.assertNotIn("--fit", self.commands[0])

    def test_saved_native_result_starts_llama_cpp_fit_directly(self):
        class Always(dict):
            def get(self, _key, _default=None):
                return placement.new_result(placement.NATIVE_FIT, {})
        with patch("vulcaris.engine.load_results", return_value=Always()):
            status = self._launch("fastest")
        self.assertEqual(status["placement"]["phase"], "saved")
        self.assertIn("--fit", self.commands[0])
        self.assertNotIn("-ot", self.commands[0])

    def test_interactive_reuse_checks_settings_files_and_liveness(self):
        def launch(**opts):
            return self.engine.launch("llama-3.3-70b", reuse=True, **opts)

        with patch("vulcaris.engine.subprocess.Popen", side_effect=lambda cmd, **kw: FakeProc(cmd)), \
                patch("vulcaris.engine.threading.Thread"):
            launch()
            first = self.engine.state.process
            self.assertTrue(launch()["reused"])
            self.assertIs(self.engine.state.process, first)
            launch(reserve_gb=1)
            self.assertTrue(first.stopped)
            second = self.engine.state.process
            self.binary.write_bytes(b"updated engine")
            launch(reserve_gb=1)
            self.assertTrue(second.stopped)
            third = self.engine.state.process
            third.terminate()
            launch(reserve_gb=1)
            self.assertIsNot(self.engine.state.process, third)

    def test_plan_mode_never_compares(self):
        status = self._launch("plan")
        self.assertIsNone(status["placement"])
        self.assertNotIn("--fit", self.commands[0])

    def test_invalid_launch_options_keep_working_process(self):
        with patch("vulcaris.engine.subprocess.Popen", side_effect=lambda cmd, **kw: FakeProc(cmd)), \
                patch("vulcaris.engine.threading.Thread"):
            self.engine.launch("llama-3.3-70b")
            original = self.engine.state.process
            for options in ({"reserve_gb": -1}, {"reserve_gb": float("nan")},
                            {"_threads": 0}, {"_native_batch": (1, 1)},
                            {"gguf_path": str(self.binary.parent / "missing.gguf")},
                            {"mmproj_path": str(self.binary.parent / "missing-projector.gguf")}):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    self.engine.launch("llama-3.3-70b", **options)
                self.assertIs(self.engine.state.process, original)
                self.assertFalse(original.stopped)

    def test_routed_reuse_requires_matching_launch_options(self):
        def launch(**opts):
            return self.engine.launch("llama-3.3-70b", reuse=True, **opts)

        with patch("vulcaris.engine.subprocess.Popen", side_effect=lambda cmd, **kw: FakeProc(cmd)), \
                patch("vulcaris.engine.threading.Thread"):
            launch(automatic=True, placement="plan")
            original = self.engine.state.process
            context = self.engine.state.active_plan.recommended_context
            self.assertTrue(launch(context_length=context, placement="plan", _routed=True)["reused"])
            self.assertIs(self.engine.state.process, original)

            launch(automatic=True, gpu_offload=False, placement="plan")
            first = self.engine.state.process
            context = self.engine.state.active_plan.recommended_context
            launch(context_length=context, placement="plan", _routed=True)
            self.assertTrue(first.stopped)
            self.assertIsNot(self.engine.state.process, first)

            second = self.engine.state.process
            self.assertTrue(launch(context_length=context, placement="plan", _routed=True)["reused"])
            self.assertIs(self.engine.state.process, second)

    def test_setting_turns_the_check_off(self):
        self.assertEqual(self.engine.placement_mode(), "fastest")
        self.engine.config = replace(self.engine.config, placement_check=False)
        self.assertEqual(self.engine.placement_mode(), "plan")


if __name__ == "__main__":
    unittest.main()
