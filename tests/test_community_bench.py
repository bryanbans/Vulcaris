import io
import json
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from vulcaris import cli, community_bench as bench
from vulcaris.hardware import HardwareProfile


class CommunityBenchmarkTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "report.json"
        self.model = "qwen2.5-coder-1.5b"
        self.args = ["bench-hardware", self.model, "--export", str(self.path)]
        stack.enter_context(redirect_stderr(io.StringIO()))
        self.stdout = stack.enter_context(redirect_stdout(io.StringIO()))
        stack.enter_context(patch.object(cli, "load_config"))
        worker = stack.enter_context(patch.object(bench, "BenchEngine")).return_value
        worker.hardware = HardwareProfile("Windows", "private", 4, 8, 6, "private", 0,
                                          "cpu", 100, "private", "private")
        worker.all_models.return_value = [SimpleNamespace(id=self.model, local_path="private")]
        stack.enter_context(patch.object(bench, "plan_execution", return_value=SimpleNamespace(
            tier_mode="cpu_ram", ssd_mmap_gb=0, kv_quant="f16")))
        self.verify = stack.enter_context(patch.object(bench, "verify_sha256", return_value=True))
        self.measure = stack.enter_context(patch.object(bench, "measure", return_value=dict(
            samples=[(120, i) for i in range(9, 0, -1)], layers=0, tier="cpu_ram", ram=5,
            vram=None, load_s=2, first_ms=120, speed=5, checks=1, response="private",
            outcomes={"Fact lookup": True, "Arithmetic": False, "private": True})))

    def test_image_model_baseline_loads_projector_but_comparisons_stay_text_only(self):
        from vulcaris.models import get_model
        spec = get_model("gemma-3-12b-vision")
        self.assertTrue(spec.mmproj_filename)
        bench.BenchEngine.return_value.all_models.return_value = [SimpleNamespace(id=spec.id, local_path="private")]
        report = bench.benchmark(SimpleNamespace(), spec.id, 4096, "f16", lambda _: None,
                                 worker=bench.BenchEngine.return_value)
        self.assertTrue(report["image_projector_loaded"])
        self.assertNotIn("private", json.dumps(report))
        with self.assertRaises(ValueError):
            bench.benchmark(SimpleNamespace(), spec.id, 4096, "f16", lambda _: None,
                            worker=bench.BenchEngine.return_value, comparison={})
        text = bench.benchmark(SimpleNamespace(), self.model, 4096, "f16", lambda _: None,
                               worker=SimpleNamespace(all_models=lambda: [SimpleNamespace(id=self.model, local_path="p")],
                                                      hardware=bench.BenchEngine.return_value.hardware))
        self.assertNotIn("image_projector_loaded", text)

    @patch("vulcaris.optimize._measured")
    @patch("vulcaris.screening.compare")
    def test_paired_saved_preset(self, compare, measured):
        args = self.args + ["--paired", "--candidate", "balanced", "--paired-task", "coding", "--order-seed", "42"]
        measured.return_value = None
        self.assertNotEqual(cli.main(args), 0)
        self.assertFalse(self.path.exists())
        measured.return_value = SimpleNamespace(plan=dict(recommended_context=8192, kv_quant="f16", reserve_gb=.5),
                                                measurement=dict(threads=3))
        self.assertNotEqual(cli.main(args + ["--kv-quant", "f16"]), 0)
        compare.assert_not_called()
        compare.return_value = {}
        self.assertEqual(cli.main(args + ["--json"]), 0)
        settings = compare.call_args.args[1]
        self.assertEqual((settings["context_length"], settings["_threads"], settings["reserve_gb"]), (8192, 3, .5))
        self.assertEqual(compare.call_args.kwargs["seed"], 42)
        self.assertEqual(compare.call_args.kwargs["task"], "coding")
        self.assertIs(compare.call_args.kwargs["preset"], measured.return_value)

    @patch("vulcaris.screening.compare")
    def test_paired_cli_reports_misses_and_missing_headroom(self, compare):
        arm = dict(median_ms=81, low_ms=79, high_ms=88, decode=20, passed=9, ram=4, vram=None,
                   missed=["Arithmetic"], correct_ms=100, failed_ms=60, min_available_gib=None)
        row = dict(launch={"threads": "4"})
        compare.return_value = dict(stock=arm, candidate=arm, pairs=[dict(stock=row, candidate=row)],
                                    workload="chat-placement-v2", order_seed=7,
                                    protocol=dict(candidate="default", runtime_sha256="digest"),
                                    build=None, backend="cpu", requested={}, verdict="Accuracy check missed")
        self.assertEqual(cli.main(self.args + ["--paired"]), 0)
        self.assertIn("Missed Arithmetic", self.stdout.getvalue())
        self.assertIn("Minimum available RAM unmeasured", self.stdout.getvalue())
        self.assertNotIn("private", self.path.read_text())

    def test_cpu_export(self):
        self.assertEqual(cli.main(self.args + ["--json"]), 0)
        data = self.path.read_text()
        self.assertNotIn("private", data)
        report = json.loads(data)
        self.assertEqual(report, json.loads(self.stdout.getvalue()))
        self.assertEqual(report["first_three_tok_s"], 8)
        self.assertEqual(report["last_three_tok_s"], 2)
        self.assertEqual(report["chat_checks_passed"], 1)
        self.assertIsNone(report["peak_system_vram_gib"])
        self.assertEqual(self.measure.call_args.kwargs["repeats"], 9)
        self.assertEqual(cli.main(self.args), 1)
        self.assertEqual(self.path.read_text(), data)
        self.measure.assert_called_once()

    def test_stability_export_only_contains_window_summaries_and_known_checks(self):
        result = self.measure.return_value
        phase = dict(replies=3, first_token_ms=120, decode_tok_s=5, system_ram_gib=5,
                     system_vram_gib=None, prompt="private")
        result.update(phases=[phase] * 3, initial_checks=result["outcomes"],
                      final_checks=result["outcomes"], elapsed_s=61.2, replies=9)
        self.assertEqual(cli.main(self.args + ["--duration", "60", "--json"]), 0)
        data = self.path.read_text()
        self.assertNotIn("private", data)
        report = json.loads(data)
        self.assertEqual(report["kind"], "sustained_chat_benchmark")
        self.assertEqual(report["duration_s"], 60)
        self.assertEqual(len(report["phases"]), 3)
        self.assertNotIn("samples", report)
        self.assertNotIn("first_three_tok_s", report)
        self.assertEqual(report, json.loads(self.stdout.getvalue()))
        self.assertEqual(self.measure.call_args.kwargs["duration_s"], 60)

    def test_duration_requires_export(self):
        self.assertEqual(cli.main(["bench-hardware", self.model, "--duration", "300"]), 1)
        self.measure.assert_not_called()

    def test_disk_spill_explained_before_hash_or_launch(self):
        with patch.object(bench, "plan_execution", return_value=SimpleNamespace(
                tier_mode="tiered_gpu_ram_ssd", ssd_mmap_gb=1.25)):
            with self.assertRaisesRegex(ValueError, "1.25 GiB of disk-backed weights"):
                bench.benchmark(None, self.model, 2048, "f16", print)
        self.verify.assert_not_called()
        self.measure.assert_not_called()

    def test_reject_mixed_protocol_and_unverified_file(self):
        self.assertEqual(cli.main(self.args + ["--budget", "8"]), 1)
        self.verify.assert_not_called()
        self.verify.return_value = False
        self.assertEqual(cli.main(self.args), 1)
        self.verify.assert_called_once()
        self.measure.assert_not_called()
        self.assertFalse(self.path.exists())
