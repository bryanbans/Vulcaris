"""Tests for the deterministic long-context fixtures, graders and placement policy."""

from __future__ import annotations

import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch
from pathlib import Path

from vulcaris.hardware import GPUDevice, HardwareProfile
from vulcaris.long_context import (
    _cancel_trial,
    _messages_for_case,
    _outcome,
    _preflight_tokens,
    _run_case,
    _sanitize_report,
    _summary,
    fixture_summary,
    grade_response,
    resolve_configs,
    StudyConfig,
)
from vulcaris.long_context_data import (
    DEFAULT_CASES,
    all_cases,
    build_corpus,
    case_by_id,
    packs,
    reorder_for_position,
    validate_fixtures,
)
from vulcaris.manifest import recommend_for_hardware
from vulcaris.models import MODEL_CATALOG
from vulcaris.planner import plan_automatic, plan_execution


class FixtureTests(unittest.TestCase):
    def test_fixtures_are_structurally_valid(self):
        self.assertEqual(validate_fixtures(), [])

    def test_case_counts_and_packs(self):
        cases = all_cases()
        self.assertEqual(len(DEFAULT_CASES), 18)
        self.assertEqual(DEFAULT_CASES, tuple(c for c in cases if c.pack not in {"reef", "eclipse"}))
        self.assertEqual(len(cases), 24)
        self.assertEqual(set(packs()), {"mountain_rescue", "railway", "space_mission", "reef", "eclipse"})
        self.assertEqual(len({case.id for case in cases}), 24)
        coding = [case for case in cases if case.check == "coding"]
        self.assertEqual(len(coding), 1)
        self.assertIsNotNone(coding[0].coding)
        self.assertTrue(coding[0].coding.fixtures)

    def test_corpus_is_deterministic_and_scales(self):
        for pack in packs():
            first = build_corpus(pack, 16384)
            second = build_corpus(pack, 16384)
            self.assertEqual([doc.doc_id for doc in first], [doc.doc_id for doc in second])
            self.assertEqual([doc.body for doc in first], [doc.body for doc in second])
            small = build_corpus(pack, 8192)
            large = build_corpus(pack, 16384)
            self.assertLess(len(small), len(large))
            core_ids = {doc.doc_id for doc in first if not doc.doc_id.startswith(("MF-", "RF-", "SF-", "CF-", "EF-"))}
            self.assertTrue(core_ids.issubset({doc.doc_id for doc in large}))

    def test_corpus_has_no_unfilled_placeholders(self):
        for pack in packs():
            for rung in (8192, 16384, 32768):
                text = "\n\n".join(doc.body for doc in build_corpus(pack, rung))
                self.assertNotIn("{", text)
                self.assertNotIn("}", text)

    def test_position_reordering_keeps_documents(self):
        documents = build_corpus("mountain_rescue", 8192)
        for position in ("beginning", "middle", "end"):
            reordered = reorder_for_position(documents, position, "MR-01")
            self.assertEqual(len(reordered), len(documents))
            self.assertEqual(sorted(doc.doc_id for doc in reordered), sorted(doc.doc_id for doc in documents))
            if position == "beginning":
                self.assertEqual(reordered[0].doc_id, "MR-01")
            elif position == "end":
                self.assertEqual(reordered[-1].doc_id, "MR-01")
            else:
                self.assertIn("MR-01", [doc.doc_id for doc in reordered])


class GradingTests(unittest.TestCase):
    def test_exact_value(self):
        result = grade_response(case_by_id("mr-altitude-begin"), "The ridge was at 2,850 m. [Source: MR-01]")
        self.assertEqual(result[0], "correct")
        self.assertTrue(result[1])
        wrong = grade_response(case_by_id("mr-altitude-begin"), "The ridge was at 2,580 m. [Source: MR-01]")
        self.assertEqual(wrong[0], "incorrect")
        self.assertFalse(wrong[1])

    def test_conflict_accepts_superseded_value(self):
        result = grade_response(
            case_by_id("mr-wind-middle"),
            "The governing wind was 60 km/h. MR-04 revised the earlier 45 km/h reading.",
        )
        self.assertTrue(result[1])
        stale = grade_response(case_by_id("mr-wind-middle"), "The wind was 45 km/h.")
        self.assertEqual(stale[0], "incorrect")

    def test_missing_evidence_requires_abstention(self):
        good = grade_response(
            case_by_id("mr-missing-helicopter"),
            "The supplied documents do not document helicopter availability, so this cannot be determined.",
        )
        self.assertEqual(good[0], "correctly_abstained")
        self.assertTrue(good[1])
        bad = grade_response(
            case_by_id("mr-missing-helicopter"),
            "Yes, a helicopter was available on 15 August.",
        )
        self.assertEqual(bad[0], "incorrect")
        self.assertFalse(bad[1])

    def test_multi_document(self):
        result = grade_response(
            case_by_id("mr-total-multi"),
            "Fourteen hikers in MR-01 plus nine in MR-07 gives 23 total.",
        )
        self.assertTrue(result[1])
        missing = grade_response(case_by_id("mr-total-multi"), "The combined total was 23.")
        self.assertEqual(missing[0], "incorrect")

    def test_citation(self):
        good = grade_response(
            case_by_id("mr-citation-revision"),
            "MR-04, Revised Incident Report, contains the revision.",
        )
        self.assertTrue(good[1])
        bad = grade_response(case_by_id("mr-citation-revision"), "MR-02 contains the revision.")
        self.assertEqual(bad[0], "incorrect")

    def test_structured_output(self):
        good = grade_response(
            case_by_id("sm-structured"),
            '{"pressure": "2.9 bar", "propellant_kg": "1,840", "orbit_km": 412}',
        )
        self.assertTrue(good[1])
        fenced = '```json\n{"pressure": 2.9, "propellant_kg": 1840, "orbit_km": 412}\n```'
        status, passed, details = grade_response(case_by_id("sm-structured"), fenced)
        self.assertEqual(status, "incorrect")
        self.assertFalse(passed)
        self.assertTrue(details["values_correct"])
        self.assertFalse(grade_response(case_by_id("sm-structured"), "Here is the JSON\n" + fenced)[1])
        bad = grade_response(
            case_by_id("sm-structured"),
            '{"pressure": "2.4 bar", "propellant_kg": 1840, "orbit_km": 412}',
        )
        self.assertEqual(bad[0], "incorrect")
        not_json = grade_response(case_by_id("sm-structured"), "The pressure was 2.9 bar.")
        self.assertEqual(not_json[0], "incorrect")

    def test_grading_fixes_from_physical_smoke(self):
        abstained = grade_response(
            case_by_id("mr-missing-helicopter"),
            "The documents do not provide information about whether a helicopter was available.",
        )
        self.assertEqual(abstained[0], "correctly_abstained")
        structured = grade_response(
            case_by_id("sm-structured"),
            '{"pressure": 2.9, "propellant_kg": 1840, "orbit_km": 412}',
        )
        self.assertTrue(structured[1])
        wrong_unit = grade_response(
            case_by_id("sm-structured"),
            '{"pressure": 2.9 psi, "propellant_kg": 1840, "orbit_km": 412}',
        )
        self.assertEqual(wrong_unit[0], "incorrect")
        followup = grade_response(case_by_id("mr-followup"), "14 + 9 = 23. The combined total is 23.")
        self.assertTrue(followup[1])
        citation = grade_response(
            case_by_id("mr-citation-revision"),
            "Document MR-04, Revised Incident Report, contains the revision.",
        )
        self.assertTrue(citation[1])

    def test_coding_correct_and_incorrect(self):
        if os.name != "nt":
            self.skipTest("Windows AppContainer sandbox required")
        from vulcaris.sandbox import verify_isolation_boundary

        if not verify_isolation_boundary().available:
            self.skipTest("Isolation sandbox unavailable")
        case = case_by_id("sm-coding")
        correct = '''```python
def longest_window(records):
    from datetime import datetime
    best = 0.0
    for record in records:
        hours = (
            datetime.fromisoformat(record["evacuation"])
            - datetime.fromisoformat(record["arrival"])
        ).total_seconds() / 3600
        best = max(best, hours)
    return best
```
The longest window is 1.75 hours.'''
        wrong = '''```python
def longest_window(records):
    return 0.0
```
The longest window is 1.75 hours.'''
        self.assertTrue(grade_response(case, correct)[1])
        self.assertFalse(grade_response(case, wrong)[1])
        self.assertFalse(grade_response(case, wrong.replace("return 0.0", "return 1.75"))[1])

        # A prose-only answer still needs the fallback extraction path, whose
        # regular expression must stay balanced and must not swallow the reply.
        prose = """def longest_window(records):
    from datetime import datetime
    best = 0.0
    for record in records:
        hours = (
            datetime.fromisoformat(record["evacuation"])
            - datetime.fromisoformat(record["arrival"])
        ).total_seconds() / 3600
        best = max(best, hours)
    return best

The longest window is 1.75 hours."""
        self.assertTrue(grade_response(case, prose)[1])

    def test_value_needs_right_unit_and_source(self):
        case = case_by_id("mr-altitude-begin")
        for bad in ("2,850 m MR-010", "2,850 km MR-01", "2,850 m MR-02", "2,850 m"):
            self.assertFalse(grade_response(case, bad)[1], bad)

    def test_structured_prompt_does_not_change_grading(self):
        valid = '{"source":"EC-09","frames":32,"seconds_per_frame":7,"cloud_percent":null,"page":38}'
        for position in ("beginning", "middle", "end"):
            case = case_by_id("eclipse-" + position)
            prompt = _messages_for_case(case, [], include_documents=False)[1]["content"]
            self.assertIn("No Markdown", prompt)
            self.assertTrue(grade_response(case, valid)[1])
            for bad in ("```json\n" + valid + "\n```", valid.replace("null", "18"),
                        valid.replace("38", "41"), valid.replace("32", '45,"frames":32')):
                self.assertFalse(grade_response(case, bad)[1])
        case = case_by_id("mr-altitude-begin")
        self.assertEqual(_messages_for_case(case, [], include_documents=False)[1]["content"],
                         case.renders()[0])

    def test_reef_requires_final_values_page_and_explicit_null(self):
        valid = '{"source":"CR-02","tiles":61,"depth_m":18,"visibility_m":null,"page":27}'
        for position in ("beginning", "middle", "end"):
            case = case_by_id("reef-" + position)
            self.assertTrue(grade_response(case, valid)[1])
            for bad in (valid.replace("CR-02", "CR-01"), valid.replace("61", "74"), valid.replace("27", "32"),
                        valid.replace("null", "9"), valid.replace("null", '"null"'),
                        valid.replace("61", '74,"tiles":61')):
                self.assertFalse(grade_response(case, bad)[1])

    def test_no_prose_or_invalid_units_for_json(self):
        case = case_by_id("sm-structured")
        valid = '{"pressure":2.9,"propellant_kg":1840,"orbit_km":412}'
        for bad in ("Here is the JSON " + valid, valid.replace("412", '"412 miles"')):
            self.assertFalse(grade_response(case, bad)[1])


class TrialTests(unittest.TestCase):
    def test_template_includes_system_and_special_tokens(self):
        messages = [{"role": "system", "content": "test"}]
        with patch("vulcaris.long_context._runtime_json", side_effect=[{"prompt": "rendered"}, {"tokens": [1, 2]}]) as post:
            self.assertEqual(_preflight_tokens(None, messages), 2)
        self.assertEqual(post.call_args_list[0].args[2]["messages"], messages)
        self.assertEqual(post.call_args.args[2], {"content": "rendered", "parse_special": True, "add_special": True})

    def trial(self, counts, actual=100, reason="stop"):
        with patch("vulcaris.long_context._MemorySampler"), patch(
            "vulcaris.long_context._preflight_tokens", side_effect=counts
        ), patch("vulcaris.long_context._stream_once", return_value=(
            "14", {"prompt_tokens": actual, "finish_reason": reason}
        )) as stream:
            row = _run_case(None, "sample", case_by_id("mr-followup"), resolve_configs()[0], [],
                            include_responses=False, coding_timeout_s=10)
        return row, stream.call_count

    def test_check_followup_before_sending(self):
        row, calls = self.trial([100, 8033])
        self.assertEqual(calls, 1)
        self.assertEqual(row["status"], "capacity_limited")
        self.assertEqual(row["output_reserve"], 160)
        self.assertTrue(row["turns"][1]["cache_prompt"])
        row, calls = self.trial([8033])
        self.assertEqual(calls, 0)
        self.assertEqual(row["status"], "capacity_limited")

    def test_incomplete_turn_cannot_pass(self):
        for actual, reason in [(99, "stop"), (100, "length"), (100, None)]:
            row, calls = self.trial([100], actual, reason)
            self.assertEqual((calls, row["status"]), (1, "incomplete"))

    def test_tokenizer_failure_does_not_send_or_leak(self):
        row, calls = self.trial([ValueError("private")])
        self.assertEqual((calls, row["status"], row["reason"]), (0, "error", "ValueError"))

    def test_recovery_requires_idle_and_exact_answer(self):
        for answer, expected in [("OK", True), ("OK.", False), ("", False)]:
            engine = MagicMock()
            engine.open_responses.return_value.__enter__.return_value.status = 200
            row = {"mode": "ingestion"}
            slots = [[{"is_processing": True, "n_prompt_tokens_processed": 32, "n_prompt_tokens": 64}],
                     [{"is_processing": False}]]
            with patch("vulcaris.long_context._runtime_json", side_effect=slots), patch(
                "vulcaris.long_context._stream_once", return_value=(answer, {"finish_reason": "stop"})
            ):
                _cancel_trial(engine, {}, row, 0)
            self.assertTrue(row["phase_observed"])
            self.assertEqual(row["recovery_next_request_ok"], expected)
            self.assertGreaterEqual(row["recovery_ms"], row["stop_to_idle_ms"])

    def test_planner_preserves_explicit_window(self):
        from vulcaris.cli import build_parser

        args = build_parser().parse_args(["plan", "qwen2.5-coder-7b", "--context", "8192",
                                          "--input-tokens", "8100", "--output-tokens", "100"])
        model = next(m for m in MODEL_CATALOG if m.id == args.model_id)
        with patch("vulcaris.cli.BenchEngine") as engine, redirect_stdout(io.StringIO()) as output:
            engine.return_value.resolve_model.return_value = model
            engine.return_value.hardware = HardwareProfile("Windows", "CPU", 8, 64, 48, "", 0, "cpu", 100, ".", None)
            self.assertEqual(args.func(args), 2)
            self.assertIn("8,200", output.getvalue())
            self.assertIn("8,192", output.getvalue())
            engine.return_value.launch.assert_not_called()



class ReportTests(unittest.TestCase):
    def _row(self, case_id, config, status, total_ms=1000.0, prompt_tokens=100):
        return {
            "case_id": case_id,
            "pack": "test",
            "kind": "exact",
            "rung": 8192,
            "config": config,
            "status": status,
            "passed": status in {"correct", "correctly_abstained"},
            "prompt_tokens": prompt_tokens,
            "timings": {"total_ms": total_ms},
        }

    def test_fenced_values_never_win_on_speed(self):
        rows = [self._row("a", "short-f16", "incorrect") for _ in range(2)]
        for row, correct in zip(rows, (True, False)):
            row["details"] = {"fenced": True, "values_correct": correct}
        summary = _summary(rows, resolve_configs("short-f16"))
        config = summary["by_config"]["short-f16"]
        self.assertEqual(config["fenced_correct_values_trials"], 1)
        self.assertEqual(config["successful_trials"], 0)
        self.assertIsNone(config["median_total_ms"])
        self.assertIn("1 failed trial with correct values in Markdown fences", _outcome(summary))

    def test_summary_separates_capacity_from_incorrect(self):
        results = [
            self._row("a", "full-8k", "correct"),
            self._row("b", "full-8k", "correctly_abstained"),
            self._row("c", "full-8k", "incorrect"),
            self._row("d", "full-8k", "capacity_limited"),
            self._row("e", "full-8k", "incomplete"),
        ]
        summary = _summary(results, [type("C", (), {"id": "full-8k"})()])
        self.assertIn("2/5", _outcome(summary))
        config = summary["by_config"]["full-8k"]
        self.assertEqual(config["cases"], 5)
        self.assertEqual(config["correct"], 2)
        self.assertEqual(config["incorrect"], 1)
        self.assertEqual(config["capacity_limited"], 1)
        self.assertEqual(config["incomplete"], 1)
        self.assertEqual(config["errors"], 0)
        self.assertEqual(config["incomplete_cases"], ["e"])
        self.assertAlmostEqual(config["accuracy_on_graded"], 2 / 3, places=4)

    def test_summary_aggregates_runs_per_case(self):
        results = []
        for run in (1, 2, 3):
            results.append(dict(self._row("a", "full-8k", "correct"), run=run))
            results.append(dict(self._row("b", "full-8k", "correct" if run < 3 else "incorrect"), run=run))
        summary = _summary(results, [StudyConfig("full-8k", 8192)])
        config = summary["by_config"]["full-8k"]
        self.assertEqual(config["cases"], 2)
        self.assertEqual(config["runs_per_case"], 3.0)
        self.assertEqual(config["correct"], 1)          # only case a passes all runs
        self.assertEqual(config["correct_any_run"], 2)  # b still passes twice
        self.assertEqual(config["incorrect"], 1)         # b has an incorrect run
        self.assertEqual(config["mixed_cases"], 1)
        self.assertEqual(config["graded_cases"], 2)
        self.assertEqual(config["accuracy_on_graded"], 0.5)
        self.assertEqual(config["accuracy_any_run"], 1.0)

    def test_pairs_require_same_turns_and_keep_repeats(self):
        configs = resolve_configs()
        results = [
            dict(self._row("a", config.id, "correct", total_ms=100 + index),
                 run=run, turns=[{"input_sha256": "same"}])
            for run in (1, 2) for index, config in enumerate(configs)
        ]
        self.assertEqual(_summary(results, configs)["session_median_deltas_ms"], [1, 1])
        results[0]["turns"][0]["input_sha256"] = "different"
        self.assertEqual(_summary(results, configs)["matched_pairs_compared"], 1)
        results[2].update(passed=False, status="incorrect")
        self.assertEqual(_summary(results, configs)["matched_pairs_compared"], 0)

    def test_different_reserves_are_diagnostic_only(self):
        configs = resolve_configs("full-8k-q8,hybrid-16k-q8")
        results = [
            dict(self._row("a", configs[0].id, "correct", total_ms=100), run=1, turns=[{"input_sha256": "same"}]),
            dict(self._row("a", configs[1].id, "correct", total_ms=250), run=1, turns=[{"input_sha256": "same"}]),
        ]
        summary = _summary(results, configs)
        self.assertEqual(summary["matched_pairs_compared"], 0)
        self.assertIsNone(summary["paired_median_delta_ms"])
        self.assertEqual(summary["different_reserve_pairs"][0]["delta_ms"], 150)
        self.assertEqual(summary["different_reserve_pairs"][0]["short_reserve_gb"], 0.0)
        self.assertEqual(summary["different_reserve_pairs"][0]["long_reserve_gb"], 8.5)

    def test_ungraded_has_no_accuracy(self):
        configs = resolve_configs()
        summary = _summary([self._row("a", configs[0].id, "capacity_limited")], configs)
        self.assertIsNone(summary["by_config"][configs[0].id]["accuracy_on_graded"])

    def test_sanitize_report_removes_home(self):
        home = Path("C:/example/study")
        report = {"path": str(home / "outputs" / "report.json"), "text": "keep"}
        clean = _sanitize_report(report, home)
        self.assertEqual(Path(clean["path"]).as_posix(), "<vulcaris-home>/outputs/report.json")
        self.assertEqual(clean["text"], "keep")


class PlannerPolicyTests(unittest.TestCase):
    def test_small_budget_recommends_full_gpu_8k_over_hybrid_16k(self):
        small = HardwareProfile("Windows", "CPU", 16, 64, 48, "RTX", 6.2, "cuda", 200, ".", None,
                                [GPUDevice(0, "RTX", 6.2, 6.2, "cuda")])
        model = next(item for item in MODEL_CATALOG if item.id == "qwen2.5-coder-7b")
        short = plan_execution(model, small, context_length=8192, kv_quant="q8_0")
        long = plan_execution(model, small, context_length=16384, kv_quant="q8_0")
        self.assertEqual(short.tier_mode, "gpu_only")
        self.assertEqual(long.tier_mode, "hybrid_gpu_ram")
        q4_16 = plan_execution(model, small, context_length=16384, kv_quant="q4_0")
        self.assertEqual(q4_16.tier_mode, "gpu_only")
        automatic = plan_automatic(model, small, context_limit=16384)
        self.assertEqual(automatic.recommended_context, 16384)
        self.assertEqual(automatic.tier_mode, "gpu_only")
        self.assertEqual(automatic.kv_quant, "q4_0")
        self.assertIn("16,384", automatic.placement_advice)
        self.assertIn("GPU", automatic.placement_advice)


class WorkloadTests(unittest.TestCase):
    def setUp(self):
        self.model = next(m for m in MODEL_CATALOG if m.id == "qwen2.5-coder-7b")
        self.hw = HardwareProfile("Windows", "CPU", 16, 64, 48, "RTX", 6.4, "cuda", 200, ".", None,
                                  [GPUDevice(0, "RTX", 16, 6.4, "cuda")])

    def pick(self, n, answer=96, **kwargs):
        return recommend_for_hardware(self.hw, models=[self.model], input_tokens=n,
                                      output_tokens=answer, **kwargs)

    def test_full_prompt_and_reply_drive_gpu_placement(self):
        short = self.pick(6770).plan
        self.assertEqual((short["recommended_context"], short["gpu_layers"]), (8192, 28))
        long = self.pick(12705)
        self.assertEqual((long.plan["recommended_context"], long.plan["gpu_layers"]), (13312, 23))
        self.assertIn("16,384", long.rationale)
        self.assertIn("22 GPU layers", long.rationale)
        self.assertIsNone(long.measurement)
        self.assertGreater(self.pick(8192, 1).plan["recommended_context"], 8192)
        self.assertEqual(self.pick(12705, kv_quant="q8_0").plan["kv_quant"], "q8_0")
        self.assertEqual(self.pick(12705, reserve_gb=10).plan["gpu_layers"], 0)
        self.assertEqual(plan_automatic(self.model, self.hw, context_limit=16384,
                                        runtime_profile="quality").recommended_context, 16384)

    def test_never_silently_shorten_or_ignore_partial_budget(self):
        for n, answer in [(None, 1), (1, None), (0, 3), (True, 2), (self.model.context_length, 1)]:
            with self.assertRaises(ValueError):
                self.pick(n, answer)


class CliTests(unittest.TestCase):
    def test_fixture_summary_cli_shape(self):
        summary = fixture_summary()
        self.assertEqual(summary["schema"], "vulcaris-long-context-fixtures-v1")
        self.assertEqual(summary["problems"], [])
        self.assertEqual(summary["case_count"], 24)
        self.assertEqual(len(summary["cases"]), 24)

    def test_config_resolution(self):
        configs = resolve_configs("full-8k,hybrid-16k")
        self.assertEqual([config.id for config in configs], ["full-8k", "hybrid-16k"])
        overridden = resolve_configs("ctx16384:reserve8.5")
        self.assertEqual(overridden[0].context_length, 16384)
        self.assertEqual(overridden[0].reserve_gb, 8.5)
        with self.assertRaises(ValueError):
            resolve_configs("not-a-config")


if __name__ == "__main__":
    unittest.main()
