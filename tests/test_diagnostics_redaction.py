import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vulcaris.bench import _path_scrubber


class TestDiagnosticsRedaction(unittest.TestCase):
    def test_bundle_names_no_folder_user_or_computer(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "Users" / "mallory"
            vhome = home / "AppData" / "Roaming" / "Vulcaris"
            env = {"VULCARIS_HOME": str(vhome), "USERNAME": "mallory", "USER": "mallory",
                   "COMPUTERNAME": "MALLORY-PC"}
            with mock.patch.dict(os.environ, env), mock.patch.object(Path, "home", return_value=home):
                scrub = _path_scrubber()
                bundle = scrub({
                    "config": {"models_dir": str(vhome / "models"), "user_agent": "x"},
                    "status": {"active_model_id": "local:" + str(home / ".benchlm" / "models" / "q.gguf")},
                    "logs": [
                        "Launching " + str(vhome / "bin" / "llama-server.exe") + r" -m D:\Clients\Acme Corp\m.gguf -c 8",
                        "loading model 'E:\\Work\\Secret\\x.gguf'",
                        "/home/alice/models/y.gguf loaded on MALLORY-PC",
                        r"share \\nas\private\z.gguf",
                        "free space on C:\\",
                    ],
                })
        text = repr(bundle)
        for leaked in ("mallory", "MALLORY-PC", "Clients", "Acme", "Secret", "alice", "nas", "private", td):
            self.assertNotIn(leaked, text)
        self.assertEqual(bundle["config"]["models_dir"], str(Path("<vulcaris-home>") / "models"))
        self.assertIn("user_agent", bundle["config"])
        self.assertTrue(bundle["status"]["active_model_id"].startswith("local:~"))
        self.assertIn("<folder>/m.gguf -c 8", bundle["logs"][0])
        self.assertIn("<folder>/x.gguf", bundle["logs"][1])
        self.assertIn("<user>", bundle["logs"][2])
        self.assertTrue(bundle["logs"][4].endswith("C:\\"))


if __name__ == "__main__":
    unittest.main()
