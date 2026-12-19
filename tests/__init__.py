"""Test package. Every test run uses a throwaway Vulcaris home so no test can change a real profile."""

import atexit
import os
import shutil
import tempfile

if not os.environ.get("VULCARIS_TEST_HOME_ISOLATED"):
    _home = tempfile.mkdtemp(prefix="vulcaris-test-home-")
    os.environ["VULCARIS_HOME"] = _home
    os.environ["VULCARIS_TEST_HOME_ISOLATED"] = "1"
    atexit.register(shutil.rmtree, _home, ignore_errors=True)
