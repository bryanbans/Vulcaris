"""Tests for the hardware lookup over matched benchmark results."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from vulcaris.benchmark_lookup import flatten, load_reports, lookup, published_dir, query

ROOT = Path(__file__).resolve().parent.parent


def _report(gpu: str = "Radeon RX 7800 XT", os_name: str = "Ubuntu 24.04", ready: bool = True) -> dict:
    return {
        "kind": "matched_hardware_benchmark", "schema_version": "1.0.0",
        "recorded_at_utc": "2026-12-09T10:00:00Z", "benchlm_version": "0.9.0",
        "model_id": "qwen2.5-coder-7b", "model_name": "Qwen 2.5 Coder 7B Instruct", "model_quantization": "Q4_K_M",
        "llama_cpp": {"release": "https://github.com/ggml-org/llama.cpp/releases/tag/b13041", "version": "build 13041"},
        "hardware": {"gpu": gpu, "gpu_vram_gib": 16.0, "cpu": "Test", "cpu_cores": 8, "ram_gib": 32.0, "os": os_name},
        "context_length": 8192, "kv_quant": "q8_0", "headroom_gib": 1.0,
        "rows": [{
            "policy": "benchlm", "target_gpu_gib": 16, "ready": ready, "startup_error": None if ready else "OOM",
            "requested_cache": "q8_0", "coding_decode_tok_per_sec": 88.0 if ready else None,
            "prefill_tok_per_sec": 1450.5 if ready else None,
            "tasks": [{"id": "single_file_bugfix", "passed": True}, {"id": "multifile_refactor", "passed": True},
                      {"id": "edge_case_algorithm", "passed": True}] if ready else [],
            "tool_checks": [{"name": "openai", "passed": True}, {"name": "anthropic", "passed": True}] if ready else [],
            "longest_verified_prompt": 12000 if ready else None,
            "peak_vram_gib": 7.1, "peak_ram_used_gib": 20.0, "exceeds_nominal_budget": False,
        }],
    }


class BenchmarkLookupTests(unittest.TestCase):
    def test_bundled_reports_match_the_published_docs(self) -> None:
        bundled = sorted(published_dir().glob("*.json"))
        self.assertTrue(bundled)
        for path in bundled:
            self.assertEqual(path.read_bytes(), (ROOT / "docs/benchmarks" / path.name).read_bytes(), path.name)
        for path in (ROOT / "docs/benchmarks").glob("*.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("kind") == "matched_hardware_benchmark":
                self.assertTrue((published_dir() / path.name).is_file(), f"{path.name} is not bundled")

    def test_every_published_row_carries_its_settings(self) -> None:
        rows = flatten(load_reports())
        self.assertEqual(len(rows), 18)
        for row in rows:
            settings = row["settings"]
            for key in ("quantization", "context_length", "kv_cache", "placement", "engine_build", "vram_budget_gib"):
                self.assertIsNotNone(settings[key], key)
            self.assertIn(settings["engine_build"], ("b13041", "b13171"))

    def test_latest_run_replaces_superseded_runs(self) -> None:
        latest = lookup(flatten(load_reports()))
        everything = lookup(flatten(load_reports()), latest_only=False)
        self.assertEqual(everything["count"], 18)
        self.assertEqual(latest["count"], 6)
        twelve = [r for r in latest["rows"] if r["model_id"] == "qwen3-30b-a3b" and r["vram_budget_gib"] == 12]
        self.assertTrue(all(r["vulcaris_version"] == "0.34.0" for r in twelve))
        self.assertTrue(all(r["settings"]["engine_build"] == "b13171" for r in latest["rows"]))

    def test_filters_and_completed_workloads(self) -> None:
        result = query({"vram": "8", "workload": "tool_calls", "completed": "1"})
        self.assertEqual({r["model_id"] for r in result["rows"]}, {"qwen2.5-coder-7b", "qwen3-30b-a3b"})
        self.assertTrue(all(r["vram_budget_gib"] <= 8 for r in result["rows"]))
        budget = query({"model": "qwen3", "workload": "within_budget", "completed": "1"})
        self.assertTrue(budget["rows"])
        self.assertTrue(all(r["results"]["exceeds_budget"] is False for r in budget["rows"]))
        self.assertEqual(query({"os": "Ubuntu 24.04"})["count"], 0)
        self.assertEqual(query({"context": "32768"})["count"], 0)
        with self.assertRaises(ValueError):
            query({"workload": "nope"})

    def test_this_pc_reports_join_the_lookup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / "eval_qwen_1.json").write_text(json.dumps(_report()), encoding="utf-8")
            (folder / "eval_failed_2.json").write_text(json.dumps(_report(gpu="Arc A770", ready=False)), encoding="utf-8")
            (folder / "other-kind.json").write_text(json.dumps({"kind": "coding_eval"}), encoding="utf-8")
            (folder / "broken.json").write_text("{", encoding="utf-8")
            result = query({"os": "Ubuntu 24.04"}, local_dir=folder)
            self.assertEqual(result["count"], 2)
            self.assertIn("Ubuntu 24.04", result["facets"]["os"])
            done = query({"os": "Ubuntu 24.04", "workload": "coding_suite", "completed": "1"}, local_dir=folder)
            self.assertEqual([r["gpu"] for r in done["rows"]], ["Radeon RX 7800 XT"])
            self.assertEqual(done["rows"][0]["source"], "this_pc")
            failed = next(r for r in result["rows"] if r["gpu"] == "Arc A770")
            self.assertFalse(failed["completed"]["started"])
            self.assertFalse(failed["completed"]["coding_suite"])
            self.assertEqual(done["rows"][0]["results"]["prefill_tok_per_sec"], 1450.5)
            self.assertIsNone(failed["results"]["prefill_tok_per_sec"])

    def test_prefill_tok_per_sec_falls_back_to_context_probes_for_published_reports(self) -> None:
        rows = flatten(load_reports())
        ready_rows = [r for r in rows if r["results"]["ready"]]
        self.assertTrue(ready_rows)
        for row in ready_rows:
            self.assertIsNotNone(row["results"]["prefill_tok_per_sec"], row["id"])
            self.assertGreater(row["results"]["prefill_tok_per_sec"], 0.0)


if __name__ == "__main__":
    unittest.main()
