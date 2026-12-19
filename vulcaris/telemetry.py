"""Volatile, metadata-only API activity. All labels come from Vulcaris."""
from collections import Counter, deque
from contextvars import ContextVar
from statistics import median
import json
import math
import socket
import threading
import time

from vulcaris.profiles import now_utc_iso

API_PATHS = {
    "/v1/chat/completions": "openai",
    "/v1/responses": "responses",
    "/v1/responses/input_tokens": "responses",
    "/v1/messages": "anthropic",
    "/v1/messages/count_tokens": "anthropic",
}
current_request = ContextVar("api_activity_request", default=None)


class ApiActivity:
    def __init__(self):
        self.rows = deque(maxlen=50)
        self.lock = threading.Lock()
        self.generation = 0
        self.active = 0
        self.sequence = 0

    def begin(self):
        with self.lock:
            self.active += 1
            return self.generation

    def finish(self, generation, row):
        with self.lock:
            self.active -= 1
            if self.generation == generation:
                self.sequence += 1
                self.rows.appendleft({**row, "id": self.sequence})

    def clear(self):
        with self.lock:
            self.rows.clear()
            self.generation += 1

    def snapshot(self, include_rows=False):
        with self.lock:
            rows = list(self.rows)
            active = self.active
        summary = {
            "requests": len(rows),
            "active": active,
            "outcomes": dict(Counter(row["outcome"] for row in rows)),
            "protocols": dict(Counter(row["protocol"] for row in rows)),
            "tool_calls": sum(row["tool_calls"] for row in rows),
            "declared_tools": sum(row["declared_tools"] for row in rows),
        }
        for key in ("ttft_ms", "generation_tok_s", "prompt_tok_s"):
            values = [row[key] for row in rows if row.get(key) is not None and row["outcome"] == "ok"]
            summary["median_" + key] = round(median(values), 1) if values else None
        if include_rows:
            summary["recent"] = rows
        return summary


def client_label(user_agent, desktop):
    if desktop:
        return "Desktop UI"
    agent = user_agent.lower()
    for marker, label in (("vulcaris-terminal", "Vulcaris Terminal"), ("codex", "Codex CLI"), ("claude-code", "Claude Code"),
                          ("claude-cli", "Claude Code"), ("continue", "Continue"),
                          ("cline", "Cline"), ("aider", "Aider")):
        if marker in agent:
            return label
    return "External client"


def input_chars(value):
    stack = [value]
    size = 0
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, dict) and item.get("type") not in ("image", "image_url", "input_image"):
            stack.extend(item.values())
        elif isinstance(item, str):
            size += len(item)
    return size


class RequestMetrics:
    def __init__(self):
        self.started = time.perf_counter()
        self.timestamp = now_utc_iso()
        self.first = None
        self.last = None
        self.chars = 0
        self.first_chars = 0
        self.calls = set()
        self.rate = None
        self.prompt_rate = None
        self.draft = None
        self.recovered_calls = 0
        self.input_tokens = None
        self.error = False
        self.complete = False
        self.demo = False
        self.upstream = None
        self.abandoned = threading.Event()
        self._upstream_lock = threading.Lock()

    def attach_upstream(self, sock):
        """Remember the engine connection so a departed client can release it."""
        with self._upstream_lock:
            self.upstream = sock
            gone = self.abandoned.is_set()
        if gone:
            self.abandon()

    def abandon(self):
        """The client left. Close the engine connection so llama.cpp drops the work."""
        self.abandoned.set()
        with self._upstream_lock:
            sock, self.upstream = self.upstream, None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()

    def observe_upstream(self, data):
        timings = data.get("timings") or {}
        rate = timings.get("predicted_per_second")
        if isinstance(rate, (int, float)) and math.isfinite(rate) and rate > 0:
            self.rate = rate
        drafted, accepted = timings.get("draft_n"), timings.get("draft_n_accepted")
        if type(drafted) is int and type(accepted) is int and drafted > 0:
            self.draft = (drafted, accepted)
        prompt_rate = timings.get("prompt_per_second")
        if isinstance(prompt_rate, (int, float)) and math.isfinite(prompt_rate) and prompt_rate > 0:
            self.prompt_rate = prompt_rate
        usage = data.get("usage") or {}
        tokens = usage.get("prompt_tokens", usage.get("input_tokens", timings.get("prompt_n")))
        if type(tokens) is int and tokens > 0:
            self.input_tokens = tokens

    def observe(self, data):
        if data.get("error") or data.get("type") == "error":
            self.error = True
        count = data.get("input_tokens")
        if type(count) is int and count >= 0:
            self.input_tokens = count
        before = len(self.calls)
        size = 0
        for choice in data.get("choices") or []:
            self.complete |= bool(choice.get("finish_reason"))
            message = choice.get("delta") or choice.get("message") or {}
            size += input_chars(message.get("content")) + input_chars(message.get("reasoning_content"))
            for index, tool in enumerate(message.get("tool_calls") or []):
                self.calls.add((choice.get("index", 0), tool.get("index", index)))
                size += input_chars(tool.get("function"))
        blocks = data.get("content") or []
        if data.get("type") == "content_block_start":
            blocks = [data["content_block"]]
        for index, block in enumerate(blocks):
            if block.get("type") == "tool_use":
                self.calls.add(data.get("index", index))
                size += input_chars(block.get("input"))
            size += input_chars(block.get("text"))
        if data.get("type") == "content_block_delta":
            delta = data["delta"]
            size += input_chars(delta.get("text")) + input_chars(delta.get("partial_json"))
        self.complete |= data.get("type") == "message_stop"
        event_type = data.get("type")
        if event_type in ("response.completed", "response.incomplete", "response.failed"):
            self.complete = True
            self.error |= event_type == "response.failed"
            self.observe_upstream(data.get("response") or {})
        if event_type in ("response.output_text.delta", "response.function_call_arguments.delta"):
            size += input_chars(data.get("delta"))
        if event_type == "response.output_item.added" and (data.get("item") or {}).get("type") == "function_call":
            self.calls.add(data.get("output_index", 0))
        if data.get("object") == "response":
            self.observe_upstream(data)
            for index, item in enumerate(data.get("output") or []):
                if item.get("type") == "function_call":
                    self.calls.add(index)
        if size or len(self.calls) > before:
            self.chars += size
            self.last = time.perf_counter()
            if self.first is None:
                self.first = self.last
                self.first_chars = size

    def observe_sse(self, chunk):
        for line in chunk.splitlines():
            if not line.startswith(b"data:"):
                continue
            if line[5:].strip() == b"[DONE]":
                self.complete = True
                continue
            try:
                event = json.loads(line[5:])
                if isinstance(event, dict):
                    self.observe(event)
            except (ValueError, TypeError, KeyError, AttributeError):
                continue

    def row(self, path, payload, model, client, stream, outcome, elapsed, vram):
        rate = self.rate
        if not rate and stream and self.first is not None and self.last > self.first:
            interval = self.last - self.first
            if interval >= 0.1 and self.chars > self.first_chars:
                rate = (self.chars - self.first_chars) / 4 / interval
        real = not self.demo and outcome == "ok"
        messages = payload.get("messages", payload.get("input"))
        tools = payload.get("tools")
        estimate = input_chars([messages, tools, payload.get("system", payload.get("instructions"))])
        return {
            "timestamp": self.timestamp,
            "endpoint": path,
            "protocol": API_PATHS[path],
            "client": client,
            "model": model,
            "stream": stream,
            "demo": self.demo,
            "input_tokens": self.input_tokens if self.input_tokens is not None else (estimate + 3) // 4,
            "input_tokens_estimated": self.input_tokens is None or path.endswith("/count_tokens"),
            "messages": len(messages) if isinstance(messages, list) else 0,
            "declared_tools": len(tools) if isinstance(tools, list) else 0,
            "tool_calls": len(self.calls),
            "ttft_ms": round((self.first - self.started) * 1000, 1)
            if real and stream and self.first is not None else None,
            "generation_tok_s": round(rate, 1) if real and rate is not None else None,
            "generation_estimated": self.rate is None,
            "prompt_tok_s": round(self.prompt_rate, 1) if real and self.prompt_rate is not None else None,
            "recovered_tool_calls": self.recovered_calls,
            "draft_tokens": self.draft[0] if real and self.draft else None,
            "draft_accepted": self.draft[1] if real and self.draft else None,
            "elapsed_ms": round(elapsed * 1000, 1),
            "outcome": outcome,
            "vram_free_gib": vram,
        }

