"""Checking a performance-profile change before applying it, and restoring the setup it replaced."""
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from vulcaris import config_trial, corrections
from vulcaris.engine import BenchEngine
from vulcaris.sample_packs import instantiate_sample_space
from vulcaris.spaces import load_space
from vulcaris.server import create_server
from vulcaris.storage import BenchConfig
from tests.test_core import _mock_hw


def side(passed=True, kv="f16", rate=40.0, ttft=300.0, setup_ms=4000.0, vram=6.0, context=8192, **extra):
    return {"passed": passed, "checks": {"x": passed}, "answer": "{}", "backend_mode": "llama-server",
            "decode_tok_s": rate, "ttft_ms": ttft, "setup_ms": setup_ms, "peak_vram_gb": vram,
            "plan": {"kv_quant": kv, "recommended_context": context, "gpu_layers": 28}, **extra}


def trial(*checks, current="quality", proposed="balanced"):
    return {"current": current, "proposed": proposed,
            "checks": [{"id": str(i), "kind": "correction", "name": f"Check {i}", "before": b, "after": a}
                       for i, (b, a) in enumerate(checks)]}


class DecideTests(unittest.TestCase):
    def test_a_required_check_that_stops_passing_keeps_the_current_setup(self):
        result = config_trial.decide(trial((side(), side(kv="q8_0")), (side(), side(False, kv="q8_0"))))
        self.assertEqual(result["verdict"], "keep")
        self.assertEqual(result["headline"], "Keep Quality.")
        self.assertIn("Check 1 passed on Quality and failed on Balanced.", result["reasons"])

    def test_passing_everything_at_similar_speed_recommends_the_change_and_reports_memory(self):
        result = config_trial.decide(trial((side(), side(kv="q8_0", rate=38.5, vram=5.2))))
        self.assertEqual(result["verdict"], "apply")
        self.assertIn("Balanced used 0.8 GB less GPU memory.", result["notes"])
        self.assertIn("once", result["notes"][-1])

    def test_slower_generation_first_word_or_loading_keeps_the_current_setup(self):
        slower = config_trial.decide(trial((side(rate=40), side(kv="q8_0", rate=35))))
        self.assertEqual(slower["verdict"], "keep")
        self.assertIn("Generation fell from 40 to 35 tokens a second.", slower["reasons"])
        late = config_trial.decide(trial((side(ttft=300), side(kv="q8_0", ttft=500))))
        self.assertIn("The first word took 500 ms instead of 300 ms.", late["reasons"])
        # Small absolute changes stay within the existing thresholds.
        self.assertEqual(config_trial.decide(trial((side(ttft=100), side(kv="q8_0", ttft=150))))["verdict"], "apply")
        load = config_trial.decide(trial((side(setup_ms=4000), side(kv="q8_0", setup_ms=9000))))
        self.assertIn("Loading took 9 s instead of 4 s.", load["reasons"])

    def test_missing_or_unmatched_evidence_is_inconclusive(self):
        fallback = config_trial.decide(trial((side(), side(kv="f16"))))
        self.assertEqual(fallback["verdict"], "inconclusive")
        self.assertIn("could not use its 8-bit cache", fallback["reasons"][0])
        broken = config_trial.decide(trial((side(), {"error": "The model did not finish loading."})))
        self.assertEqual(broken["verdict"], "inconclusive")
        self.assertIn("Check 0 could not be scored on both setups.", broken["reasons"])
        # A reply that runs to the token limit is that setup's answer: it fails, it is not missing.
        cut = config_trial.decide(trial((side(), side(False, kv="q8_0", truncated=True, checks={}))))
        self.assertEqual(cut["verdict"], "keep")
        self.assertIn("ran to the token limit", cut["reasons"][0])
        unmeasured = config_trial.decide(trial((side(rate=None), side(kv="q8_0", rate=None))))
        self.assertIn("The generation rate was not measured on both setups.", unmeasured["reasons"])
        other_context = config_trial.decide(trial((side(), side(kv="q8_0", context=4096))))
        self.assertIn("different context windows", " ".join(other_context["reasons"]))
        self.assertEqual(config_trial.decide(trial())["verdict"], "inconclusive")

    def test_a_check_failing_on_both_does_not_decide_and_a_sample_only_check_says_so(self):
        result = config_trial.decide(trial((side(False), side(False, kv="q8_0"))))
        self.assertEqual(result["verdict"], "apply")
        self.assertIn("fails on both setups", " ".join(result["notes"]))
        sample = trial((side(), side(kv="q8_0")))
        sample["checks"][0]["kind"] = "sample"
        self.assertIn("Correct this answer", " ".join(config_trial.decide(sample)["notes"]))


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = patch.dict(os.environ, {"VULCARIS_HOME": str(self.root / "home")})
        self.env.start()
        self.checks = [{"id": "sample", "kind": "sample", "name": "Print shop sample"},
                       {"id": "a" * 32, "kind": "correction", "name": "“P-102”"}]

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def run_trial(self, run_check, restore=lambda: None, cancelled=lambda: False):
        return config_trial.run(model_id="m", model_name="Model", context_length=8192, reserve_gb=0,
                                current="quality", proposed="max_speed", checks=self.checks,
                                run_check=run_check, restore=restore, cancelled=cancelled)

    def test_runs_each_check_on_both_profiles_restores_and_saves_the_result(self):
        calls, restored = [], []
        result = self.run_trial(lambda check, kv: calls.append((check["id"], kv)) or side(kv=kv),
                                restore=lambda: restored.append(True))
        self.assertEqual(calls, [("sample", "f16"), ("sample", "q4_0"), ("a" * 32, "f16"), ("a" * 32, "q4_0")])
        self.assertEqual(restored, [True])
        self.assertEqual(result["decision"]["verdict"], "apply")
        self.assertEqual(config_trial.get(result["id"])["decision"], result["decision"])
        self.assertEqual(config_trial.latest()["id"], result["id"])

    def test_cancelling_or_a_failing_run_still_restores_the_current_setup(self):
        seen, restored = [], []
        result = self.run_trial(lambda check, kv: seen.append(kv) or side(kv=kv),
                                restore=lambda: restored.append(True), cancelled=lambda: len(seen) >= 1)
        self.assertEqual((result["status"], seen, restored), ("cancelled", ["f16"], [True]))
        self.assertNotIn("decision", result)

        def broken(check, kv):
            raise ValueError("The model did not finish loading.")

        def no_restore():
            raise ValueError("Out of memory")

        failed = self.run_trial(broken, restore=no_restore)
        self.assertFalse(failed["restored"])
        self.assertEqual(failed["restore_error"], "Out of memory")
        self.assertEqual(failed["decision"]["verdict"], "inconclusive")
        with self.assertRaises(ValueError):
            config_trial.run(model_id="m", model_name="M", context_length=8192, reserve_gb=0, current="quality",
                             proposed="quality", checks=[], run_check=None, restore=None)

    def test_apply_keeps_the_old_setup_only_when_it_can_and_refuses_stale_checks(self):
        good = self.run_trial(lambda check, kv: side(kv=kv))
        snapshot = {"chats": 3, "spaces": 1, "files": 5}
        with self.assertRaisesRegex(ValueError, "changed after this check"):
            config_trial.apply(good, "balanced", snapshot)
        with patch.object(config_trial, "enough_disk", return_value=False):
            with self.assertRaisesRegex(ValueError, "nothing changed"):
                config_trial.apply(good, "quality", snapshot)
        self.assertIsNone(config_trial.previous())
        bad = self.run_trial(lambda check, kv: side(passed=kv == "f16", kv=kv))
        with self.assertRaisesRegex(ValueError, "did not recommend"):
            config_trial.apply(bad, "quality", snapshot)
        record = config_trial.apply(bad, "quality", snapshot, override=True)
        self.assertTrue(record["overridden"])
        self.assertEqual(config_trial.previous()["runtime_profile"], "quality")
        self.assertEqual(config_trial.previous()["applied"], "max_speed")

    def test_revert_compares_the_known_tasks_files_and_a_missing_model(self):
        good = self.run_trial(lambda check, kv: side(kv=kv))
        snapshot = {"chats": 3, "spaces": 1, "files": 5}
        record = config_trial.apply(good, "quality", snapshot)
        results = [{"id": c["id"], "name": c["name"], "report": side()} for c in self.checks]
        outcome = config_trial.finish_revert(record, results, snapshot, model_missing=False)
        self.assertTrue(outcome["matches"])
        self.assertTrue(outcome["files_intact"])
        self.assertIn("Print shop sample passed, as before the change.", outcome["lines"])
        self.assertIn("3 saved chats, 1 Spaces and 5 Space files are still here.", outcome["lines"])
        self.assertIsNone(config_trial.previous())
        self.assertEqual(config_trial.last_revert()["reverted"], outcome)

        record = config_trial.apply(good, "quality", snapshot)
        changed = [{"id": "sample", "name": "Print shop sample", "report": side(False)}]
        outcome = config_trial.finish_revert(record, changed, {"chats": 2, "spaces": 1, "files": 5}, False)
        self.assertFalse(outcome["matches"])
        self.assertIn("failed after restoring, and passed before the change", outcome["lines"][0])
        self.assertFalse(outcome["files_intact"])
        record = config_trial.apply(good, "quality", snapshot)
        gone = config_trial.finish_revert(record, [], snapshot, model_missing=True)
        self.assertFalse(gone["matches"])
        self.assertIn("Model is no longer installed", " ".join(gone["lines"]))

    def test_inventory_counts_chats_spaces_and_their_files(self):
        spaces = self.root / "spaces"
        instantiate_sample_space("daily-sop", base_dir=spaces)
        chats = self.root / "chats"
        chats.mkdir()
        (chats / "chat_1.json").write_text("{}", encoding="utf-8")
        self.assertEqual(config_trial.inventory(chats, spaces), {"chats": 1, "spaces": 1, "files": 5})


class ServerTests(unittest.TestCase):
    def test_check_apply_and_revert_through_the_api(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"VULCARIS_HOME": str(Path(tmp) / "home")}):
            root = Path(tmp)
            spaces = root / "spaces"
            sid = instantiate_sample_space("daily-sop", base_dir=spaces)["space"]["id"]
            corrections.save({"question": "Can P-102 be released today?", "field": "P-102 verdict",
                              "expected": "HOLD", "wrong": "RELEASE", "rule": "same_text",
                              "files": ["02-Deposits-SOP.txt"], "approved": True,
                              "excerpt": {"source": "02-Deposits-SOP.txt", "page": 1,
                                          "text": "No rush order may start before the deposit clears."}},
                             space=load_space(sid, base_dir=spaces))
            (root / "llama-server.exe").write_bytes(b"engine")
            hw = replace(_mock_hw(16, 32), llama_server_path=str(root / "llama-server.exe"))
            engine = BenchEngine(hardware=hw, config=BenchConfig(models_dir=str(root)))
            server, _ = create_server(port=0, engine=engine, spaces_root=spaces, chats_root=root / "chats")
            base = f"http://127.0.0.1:{server.server_port}"
            threading.Thread(target=server.serve_forever, daemon=True).start()

            def call(path, body=None):
                req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                             headers={"Content-Type": "application/json", "Origin": base})
                try:
                    with urllib.request.urlopen(req, timeout=10) as r:
                        return r.status, json.load(r)
                except urllib.error.HTTPError as e:
                    return e.code, json.load(e)

            launched = []

            def launch(model_id, **kw):
                launched.append(kw.get("kv_quant") or kw.get("runtime_profile"))
                kv = kw.get("kv_quant") or {"quality": "f16", "balanced": "q8_0"}[kw["runtime_profile"]]
                engine.state.lifecycle = "ready"
                return {"lifecycle": "ready", "backend_mode": "llama-server", "gguf_path": None,
                        "active_plan": {"gpu_layers": 28, "moe_offload_pattern": None, "kv_quant": kv,
                                        "recommended_context": 8192}}

            def stream(body):
                text = body["messages"][0]["content"]
                answer = ({"P-102 verdict": "HOLD"} if "Can P-102 be released today?" in text else
                          {"P-101": "RELEASE", "P-102": "HOLD", "P-103": "HOLD", "notify_on_mismatch": "coordinator"})
                chunks = [{"choices": [{"delta": {"content": json.dumps(answer)}}]},
                          {"choices": [{"delta": {}, "finish_reason": "stop"}], "timings": {"predicted_per_second": 41.2}}]
                return iter([b"data: " + json.dumps(c).encode() + b"\n\n" for c in chunks] + [b"data: [DONE]\n\n"])

            model = SimpleNamespace(id="qwen2.5-coder-7b", name="Qwen 2.5 Coder 7B", local_path=str(root / "m.gguf"),
                                    context_length=32768, capabilities=[])

            def wait(done=lambda state: True):
                # A job starts in the background, so also wait for its result to appear.
                for _ in range(200):
                    state = call("/api/setup-check")[1]
                    if not state["job"]["running"] and done(state):
                        return state
                    time.sleep(0.05)
                self.fail("The setup check did not finish.")

            try:
                with (patch.object(engine, "stop"), patch.object(engine, "launch", side_effect=launch),
                      patch.object(engine, "resolve_model", return_value=model),
                      patch.object(engine, "stream_chat_completions", side_effect=stream)):
                    _, state = call("/api/setup-check")
                    self.assertEqual(state["checks"], ["Print shop sample", "“Can P-102 be released today?”"])
                    code, err = call("/api/setup-check", {"action": "start", "proposed": "quality",
                                                          "model_id": model.id})
                    self.assertEqual(code, 400)
                    code, _ = call("/api/setup-check", {"action": "start", "proposed": "balanced",
                                                        "model_id": model.id, "context_length": 8192})
                    self.assertEqual(code, 200)
                    state = wait()
                    trial = state["trial"]
                    self.assertIsNone(state["job"]["error"])
                    self.assertEqual(trial["decision"]["verdict"], "apply", trial["decision"])
                    self.assertEqual(trial["decision"]["after"]["decode_tok_s"], 41.2)
                    # Both checks on both caches, then the current setup again. Settings are unchanged.
                    self.assertEqual(launched, ["f16", "q8_0", "f16", "q8_0", "quality"])
                    self.assertEqual(engine.config.runtime_profile, "quality")
                    self.assertEqual(call("/api/evals")[1]["evals"], [])

                    code, _ = call("/api/setup-check", {"action": "apply", "trial_id": trial["id"]})
                    self.assertEqual(code, 200)
                    self.assertEqual(engine.config.runtime_profile, "balanced")
                    self.assertEqual(call("/api/setup-check")[1]["previous"]["runtime_profile"], "quality")
                    code, err = call("/api/setup-check", {"action": "apply", "trial_id": trial["id"]})
                    self.assertIn("changed after this check", err["error"])

                    launched.clear()
                    call("/api/setup-check", {"action": "revert"})
                    state = wait(lambda s: s.get("last_revert"))
                    self.assertEqual(engine.config.runtime_profile, "quality")
                    self.assertIsNone(state["previous"])
                    outcome = state["last_revert"]["reverted"]
                    self.assertTrue(outcome["matches"], outcome)
                    self.assertTrue(outcome["files_intact"])
                    self.assertEqual(launched, ["quality", "f16", "f16", "quality"])

                    with patch("vulcaris.server.AIRLOCK") as airlock:
                        airlock.ephemeral_mode = True
                        airlock.locked = False
                        code, err = call("/api/setup-check", {"action": "start", "proposed": "balanced",
                                                              "model_id": model.id})
                    self.assertIn("Private conversations save nothing", err["error"])
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
