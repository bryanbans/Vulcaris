import unittest
from unittest.mock import Mock, patch

from vulcaris.bench import run_benchmark


class LiveBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.engine = Mock()
        self.engine.state.lifecycle = "ready"
        self.engine.state.backend_mode = "llama-server"

    def test_loading_and_reported_count(self):
        self.engine.state.lifecycle = "loading"
        self.engine.stream_chat_completions.return_value = [
            b'data: {"choices":[{"delta":{"content":"hello"},"finish_reason":"stop"}]}',
            b'data: {"choices":[],"usage":{"completion_tokens":8}}',
            b'data: [DONE]']
        with patch("vulcaris.bench.time.sleep", side_effect=lambda _: setattr(self.engine.state, "lifecycle", "ready")) as wait:
            report = run_benchmark(self.engine, require_live=True)
            wait.assert_called_once()
        self.assertEqual([row["completion_tokens"] for row in report["runs"]], [8, 8])

    def test_no_error_or_partial_timings(self):
        for stream in [[b'data: {"id":"vulcaris-msg-12"}'], [b'data: {"error":"failed"}'],
                       [b'data: [DONE]'], [b'data: {"choices":[{"delta":{"content":"x"}}]}']]:
            self.engine.stream_chat_completions.return_value = stream
            with self.assertRaises(RuntimeError):
                run_benchmark(self.engine, require_live=True)

    def test_failed_launch_and_demo(self):
        self.engine.state.lifecycle = "error"
        self.engine.state.last_error = "Out of memory"
        with self.assertRaises(RuntimeError):
            run_benchmark(self.engine, require_live=True)
        self.engine.state.backend_mode = "demo"
        with self.assertRaises(RuntimeError):
            run_benchmark(self.engine, require_live=True)
        self.engine.stream_chat_completions.assert_not_called()
