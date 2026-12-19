import unittest

from tests.test_core import _mock_hw
from vulcaris.manifest import recommend_for_hardware
from vulcaris.models import load_catalog


class TestEverydayChatPrefersDirectAnswers(unittest.TestCase):
    def test_reasoning_model_is_marked(self) -> None:
        r1 = next(spec for spec in load_catalog() if spec.id == "deepseek-r1-distill-14b")
        self.assertIn("reasoning", r1.capabilities)

    def test_chat_skips_reasoning_model_that_coding_keeps(self) -> None:
        for vram in (12.0, 16.0):
            hw = _mock_hw(vram, 28.0)
            chat = recommend_for_hardware(hw, "chat")
            self.assertEqual(chat.model["id"], "gemma-3-12b-vision")
            self.assertEqual(chat.plan["tier_mode"], "gpu_only")
            self.assertEqual(recommend_for_hardware(hw, "coding").model["id"], "deepseek-r1-distill-14b")

    def test_fit_still_decides_first(self) -> None:
        # A direct model that would spill to system memory never beats a reasoning model that fits.
        hw = _mock_hw(12.0, 28.0)
        reasoning_only = [spec for spec in load_catalog() if spec.id in ("deepseek-r1-distill-14b", "qwen2.5-coder-32b")]
        self.assertEqual(recommend_for_hardware(hw, "chat", models=reasoning_only).model["id"], "deepseek-r1-distill-14b")


class TestSetupCountsTheLoadedModelAsFreeable(unittest.TestCase):
    def test_running_model_memory_is_reclaimed(self) -> None:
        from dataclasses import replace
        from types import SimpleNamespace
        from vulcaris.hardware import GPUDevice
        from vulcaris.optimize import recommendation
        hw = _mock_hw(16.0, 28.0)
        busy = replace(hw, gpus=[GPUDevice(0, "Test RTX GPU", 16.0, 4.0, "cuda")])
        loaded = SimpleNamespace(active_plan=SimpleNamespace(vram_allocated_gb=11.0, ram_allocated_gb=0.0),
                                 backend_mode="llama-server", lifecycle="ready")
        engine = SimpleNamespace(hardware=busy, state=loaded, all_models=load_catalog,
                                 config=SimpleNamespace(runtime_profile="balanced"))
        self.assertEqual(recommendation(engine, "vision").model["id"], "gemma-3-12b-vision")
        engine.state = SimpleNamespace(active_plan=None, backend_mode="idle", lifecycle="idle")
        self.assertNotEqual(recommendation(engine, "vision").model["id"], "gemma-3-12b-vision",
                            "memory used by another app is not reclaimed")


if __name__ == "__main__":
    unittest.main()
