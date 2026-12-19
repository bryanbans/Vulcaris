"""Model arena votes, the personal leaderboard and the opt-in nudge to Automatic."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from vulcaris import arena
from vulcaris.hardware import GPUDevice, HardwareProfile
from vulcaris.models import get_model
from vulcaris.routing import choose


def vote(base, a, b, winner, prompt="How many days are in May?", seconds=2.0, tokens=100):
    return arena.record({"prompt": prompt, "winner": winner,
                         "a": {"model_id": a, "seconds": seconds, "tokens": tokens},
                         "b": {"model_id": b, "seconds": seconds * 2, "tokens": tokens}}, base)


class ArenaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_votes_build_a_board_with_measured_speed(self):
        vote(self.base, "m1", "m2", "a")
        vote(self.base, "m2", "m1", "b")
        vote(self.base, "m1", "m2", "tie")
        vote(self.base, "m1", "m2", "bad", prompt="Write a Python function that sorts a list")
        board = arena.board(self.base)
        self.assertEqual(board["total"], 4)
        top = board["overall"][0]
        self.assertEqual(top["model_id"], "m1")
        self.assertEqual((top["wins"], top["ties"], top["both_bad"], top["comparisons"]), (2, 1, 1, 4))
        self.assertEqual(top["rate"], 0.625)
        self.assertEqual(set(board["by_task"]), {"everyday", "coding"})
        self.assertIsNotNone(top["tokens_per_second"])
        self.assertEqual(board["recent"][0]["task"], "coding")

    def test_bad_votes_are_refused(self):
        for payload in ({"prompt": "x", "winner": "c", "a": {"model_id": "m1"}, "b": {"model_id": "m2"}},
                        {"prompt": "x", "winner": "a", "a": {"model_id": "m1"}, "b": {"model_id": "m1"}},
                        {"prompt": " ", "winner": "a", "a": {"model_id": "m1"}, "b": {"model_id": "m2"}},
                        {"prompt": "x", "winner": "a", "a": {}, "b": {"model_id": "m2"}}):
            with self.assertRaises(ValueError):
                arena.record(payload, self.base)
        stored = vote(self.base, "m1", "m2", "a", seconds=float("nan"))
        self.assertIsNone(stored["a"]["seconds"])
        self.assertEqual(arena.writing_speed({"tokens": 100, "seconds": 3, "first_token_seconds": 1}), 50)
        self.assertIsNone(arena.writing_speed({"tokens": 2, "seconds": 0.2, "first_token_seconds": 0.1}))

    def test_favourite_needs_enough_clear_votes_and_consent(self):
        vote(self.base, "m1", "m2", "a")
        vote(self.base, "m1", "m2", "a")
        self.assertEqual(arena.preferences(self.base), {})
        arena.set_guide(True, self.base)
        self.assertEqual(arena.preferences(self.base), {}, "two votes are too few")
        vote(self.base, "m2", "m1", "b")
        self.assertEqual(arena.preferences(self.base)["everyday"]["model_id"], "m1")
        vote(self.base, "m1", "m2", "b")
        vote(self.base, "m1", "m2", "b")
        vote(self.base, "m1", "m2", "b")
        self.assertEqual(arena.preferences(self.base), {}, "a 50/50 split is no favourite")
        arena.clear(self.base)
        self.assertFalse(arena.board(self.base)["guide_automatic"])

    def test_delete_one_vote(self):
        first = vote(self.base, "m1", "m2", "a")
        vote(self.base, "m1", "m2", "b")
        self.assertTrue(arena.delete_vote(first["id"], self.base))
        self.assertFalse(arena.delete_vote(first["id"], self.base))
        self.assertEqual(arena.board(self.base)["total"], 1)

    def test_private_session_saves_no_vote(self):
        from vulcaris import server
        from vulcaris.airlock import AIRLOCK
        with mock.patch.object(arena, "_root", lambda base_dir=None: self.base), \
                mock.patch.object(AIRLOCK, "_ephemeral_mode", True):
            with self.assertRaises(ValueError):
                server.arena_action({"action": "vote", "prompt": "x", "winner": "a",
                                     "a": {"model_id": "m1"}, "b": {"model_id": "m2"}})
            with self.assertRaises(ValueError):
                server.arena_action({"action": "guide", "on": True})
            self.assertEqual(server.arena_action({"action": "board"})["total"], 0)
        self.assertEqual(list(self.base.iterdir()), [])


class ArenaRoutingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.hw = HardwareProfile("Windows", "CPU", 12, 64, 48, "Test GPU", 16, "cuda", 300, str(root),
                                  "llama-server", [GPUDevice(0, "Test GPU", 16, 15, "cuda")])

        def install(name):
            spec = get_model(name)
            (root / spec.default_filename).touch()
            return replace(spec, local_path=str(root / spec.default_filename), local_mmproj_path=None)
        self.small, self.large = install("qwen2.5-coder-7b"), install("qwen3-30b-a3b")
        self.models = [self.small, self.large]

    def pick(self, favourites, **request):
        roomy = replace(self.hw, gpus=[GPUDevice(0, "Test GPU", 48, 47, "cuda")], gpu_vram_gb=48)
        return choose(request, self.models, roomy, {}, {}, favourites)

    def test_favourite_guides_automatic_after_fit(self):
        plain = self.pick(None, prompt="How many days in May?")
        self.assertEqual(plain["model_id"], self.small.id)
        liked = {"everyday": {"model_id": self.large.id, "wins": 4, "ties": 1, "comparisons": 5, "rate": 0.9}}
        guided = self.pick(liked, prompt="How many days in May?")
        self.assertEqual(guided["model_id"], self.large.id)
        self.assertIn("arena favourite", guided["reason"])
        self.assertIn("4.5 of 5", guided["reason"])
        # Other modes and coding prompts ignore votes.
        self.assertEqual(self.pick(liked, mode="fastest", prompt="hi")["model_id"],
                         self.pick(None, mode="fastest", prompt="hi")["model_id"])
        self.assertEqual(self.pick(liked, prompt="Refactor this Python parser")["model_id"],
                         self.pick(None, prompt="Refactor this Python parser")["model_id"])

    def test_favourite_that_does_not_fit_loses(self):
        tight = replace(self.hw, gpus=[GPUDevice(0, "Test GPU", 8, 7, "cuda")], gpu_vram_gb=8)
        liked = {"everyday": {"model_id": self.large.id, "wins": 5, "ties": 0, "comparisons": 5, "rate": 1.0}}
        result = choose({"prompt": "hi"}, self.models, tight, {}, {}, liked)
        self.assertEqual(result["model_id"], self.small.id)


if __name__ == "__main__":
    unittest.main()
