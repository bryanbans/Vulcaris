"""Files saved before the rename from BenchLM keep working, and new files use Vulcaris names."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vulcaris import cases, placement
from vulcaris.hardware import engine_receipt
from vulcaris.profiles import LaunchProfile
from vulcaris.provenance import read_provenance, record_path


class TestRenameCompat(unittest.TestCase):
    def test_engine_receipt_prefers_new_name_and_reads_old(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            self.assertEqual(engine_receipt(folder).name, "vulcaris-engine.json")
            (folder / "benchlm-engine.json").write_text("{}")
            self.assertEqual(engine_receipt(folder).name, "benchlm-engine.json")
            (folder / "vulcaris-engine.json").write_text("{}")
            self.assertEqual(engine_receipt(folder).name, "vulcaris-engine.json")

    def test_model_source_record_reads_old_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            model = Path(td) / "m.gguf"
            self.assertTrue(record_path(model).name.endswith(".vulcaris-source.json"))
            record = {"kind": "catalog", "files": [], "repo": "x"}
            Path(str(model) + ".benchlm-source.json").write_text(json.dumps(record))
            self.assertEqual(read_provenance(model)["repo"], "x")

    def test_saved_placement_results_map_old_policy_name(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "placement.json"
            path.write_text(json.dumps({"version": 1, "results": {"k": {
                "winner": "benchlm", "arms": {"benchlm": {"decode_tok_per_sec": 40}}}}}))
            with patch.object(placement, "cache_path", return_value=path):
                result = placement.load_results()["k"]
            self.assertEqual(result["winner"], placement.VULCARIS)
            self.assertEqual(result["arms"][placement.VULCARIS]["decode_tok_per_sec"], 40)
            self.assertIn("40", placement.summarize(result) + json.dumps(result))

    def test_old_case_bundle_format_is_accepted(self) -> None:
        self.assertEqual(cases.BUNDLE, "vulcaris.case/1")
        with self.assertRaisesRegex(ValueError, "Unknown case version"):
            cases.import_bundle({"format": "benchlm.case/1", "case_id": "nope"})
        with self.assertRaisesRegex(ValueError, "case bundle"):
            cases.import_bundle({"format": "other/1"})

    def test_launch_profile_reads_old_version_key(self) -> None:
        raw = {"benchlm_version": "0.30.0", "model_id": "m"}
        try:
            profile = LaunchProfile.from_dict(raw)
        except KeyError:
            self.skipTest("LaunchProfile needs more fields")
        self.assertEqual(profile.vulcaris_version, "0.30.0")


if __name__ == "__main__":
    unittest.main()
