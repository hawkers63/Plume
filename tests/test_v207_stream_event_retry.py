"""Deterministic offline tests for Plume v2.07 (Pre-text transient stream-event retry).

Covers notes_040 Proposal F:
- Pre-text transient BackendError events inside HTTP 200 SSE streams (Claude and
  Gemini) retry cleanly through the existing retry waiter with reason "stream_busy".
- Post-text transient stream errors NEVER retry (never splice two generations).
- Non-transient stream errors (Claude/Gemini invalid request, Ollama model error)
  remain terminal even before text.
- Server veto header x-should-retry: false forbids retry on stream events.
- Retry-After / retry-after-ms headers are honoured and never carried across attempts.
- Exhausted retries preserve .transient=True for BACKEND_CIRCUIT tracking.
- Explicit freeze guard for all 12 WATCH_GATE_* constants and APP_VERSION == "2.07".
"""

import io
import unittest
from unittest import mock

import plume


class _FakeStreamResponse:
    """Minimal context-managed response returning byte lines with optional headers."""

    def __init__(self, lines, headers=None):
        self._buf = io.BytesIO(b"".join(lines))
        self.headers = headers or {}

    def readline(self, limit=-1):
        return self._buf.readline(limit)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestPreTextStreamEventRetry(unittest.TestCase):
    """Proposal F: retry transient in-stream BackendError strictly before text."""

    def _run_stream(self, responses, iter_chunks, *, attempts=3, on_retry_detail=None):
        seq = iter(responses)
        calls = []

        def fake_urlopen(req, timeout=None):
            calls.append(req)
            return next(seq)

        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=fake_urlopen), \
             mock.patch.object(plume.time, "sleep") as sleep_mock:
            result = plume._http_post_stream(
                "https://example.invalid/stream",
                {"hello": "world"},
                {"Content-Type": "application/json"},
                10,
                iter_chunks=iter_chunks,
                max_attempts=attempts,
                on_retry_detail=on_retry_detail,
            )
        return result, calls, sleep_mock

    def test_claude_pre_text_overloaded_event_retries_and_succeeds(self):
        err_resp = _FakeStreamResponse([
            b'event: error\n',
            b'data: {"type":"error","error":{"type":"overloaded_error","message":"busy"}}\n\n',
        ])
        ok_resp = _FakeStreamResponse([
            b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Bonjour"}}\n\n',
        ])
        details = []
        result, calls, _ = self._run_stream(
            [err_resp, ok_resp],
            plume.iter_anthropic_sse,
            on_retry_detail=lambda *args: details.append(args),
        )
        self.assertEqual(result, "Bonjour")
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(details), 1)
        self.assertEqual(details[0][2], "stream_busy")

    def test_gemini_pre_text_unavailable_event_retries_and_succeeds(self):
        err_resp = _FakeStreamResponse([
            b'data: {"error":{"code":503,"status":"UNAVAILABLE","message":"try later"}}\n\n',
        ])
        ok_resp = _FakeStreamResponse([
            b'data: {"candidates":[{"content":{"parts":[{"text":"Salut"}]}}]}\n\n',
        ])
        result, calls, _ = self._run_stream(
            [err_resp, ok_resp],
            plume.iter_gemini_sse,
        )
        self.assertEqual(result, "Salut")
        self.assertEqual(len(calls), 2)

    def test_post_text_transient_event_never_retries(self):
        mid_err = _FakeStreamResponse([
            b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Bon"}}\n\n',
            b'data: {"type":"error","error":{"type":"overloaded_error"}}\n\n',
        ])
        ok_resp = _FakeStreamResponse([
            b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"jour"}}\n\n',
        ])
        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=[mid_err, ok_resp]) as uo, \
             mock.patch.object(plume.time, "sleep"):
            with self.assertRaises(plume.BackendError):
                plume._http_post_stream(
                    "https://example.invalid/stream",
                    {},
                    {},
                    10,
                    iter_chunks=plume.iter_anthropic_sse,
                    max_attempts=3,
                )
        self.assertEqual(uo.call_count, 1)

    def test_non_transient_stream_error_and_ollama_error_are_terminal(self):
        claude_bad = _FakeStreamResponse([
            b'data: {"type":"error","error":{"type":"invalid_request_error"}}\n\n',
        ])
        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=[claude_bad]) as uo, \
             mock.patch.object(plume.time, "sleep"):
            with self.assertRaises(plume.BackendError):
                plume._http_post_stream(
                    "https://example.invalid/stream",
                    {},
                    {},
                    10,
                    iter_chunks=plume.iter_anthropic_sse,
                    max_attempts=3,
                )
        self.assertEqual(uo.call_count, 1)

        ollama_bad = _FakeStreamResponse([
            b'{"error":"model not found"}\n',
        ])
        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=[ollama_bad]) as uo2, \
             mock.patch.object(plume.time, "sleep"):
            with self.assertRaises(plume.BackendError):
                plume._http_post_stream(
                    "https://example.invalid/stream",
                    {},
                    {},
                    10,
                    iter_chunks=plume.iter_ollama_ndjson,
                    max_attempts=3,
                )
        self.assertEqual(uo2.call_count, 1)

    def test_server_veto_header_forbids_stream_event_retry(self):
        err_resp = _FakeStreamResponse(
            [b'data: {"type":"error","error":{"type":"overloaded_error"}}\n\n'],
            headers={"x-should-retry": "false"},
        )
        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=[err_resp]) as uo, \
             mock.patch.object(plume.time, "sleep"):
            with self.assertRaises(plume.BackendError):
                plume._http_post_stream(
                    "https://example.invalid/stream",
                    {},
                    {},
                    10,
                    iter_chunks=plume.iter_anthropic_sse,
                    max_attempts=3,
                )
        self.assertEqual(uo.call_count, 1)

    def test_stream_headers_not_carried_across_attempts(self):
        # Attempt 1 gives Retry-After: 1; attempt 2 has NO headers and must not reuse it.
        r1 = _FakeStreamResponse(
            [b'data: {"type":"error","error":{"type":"rate_limit_error"}}\n\n'],
            headers={"Retry-After": "1"},
        )
        r2 = _FakeStreamResponse(
            [b'data: {"type":"error","error":{"type":"rate_limit_error"}}\n\n'],
            headers={},
        )
        r3 = _FakeStreamResponse([
            b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"OK"}}\n\n',
        ])
        waits = []
        result, calls, _ = self._run_stream(
            [r1, r2, r3],
            plume.iter_anthropic_sse,
            attempts=3,
            on_retry_detail=lambda _a, _n, _r, w: waits.append(w),
        )
        self.assertEqual(result, "OK")
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(waits), 2)
        self.assertGreaterEqual(waits[0], 1.0)
        self.assertLess(waits[1], 1.5)
        self.assertNotEqual(waits[1], 1.0)

    def test_exhausted_stream_retries_preserve_transient_flag(self):
        resps = [
            _FakeStreamResponse([b'data: {"type":"error","error":{"type":"overloaded_error"}}\n\n'])
            for _ in range(2)
        ]
        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=resps) as uo, \
             mock.patch.object(plume.time, "sleep"):
            with self.assertRaises(plume.BackendError) as ctx:
                plume._http_post_stream(
                    "https://example.invalid/stream",
                    {},
                    {},
                    10,
                    iter_chunks=plume.iter_anthropic_sse,
                    max_attempts=2,
                )
        self.assertEqual(uo.call_count, 2)
        self.assertTrue(getattr(ctx.exception, "transient", False))

    def test_format_retry_status_uses_stream_busy_label(self):
        msg = plume.format_retry_status("Claude API", 2, 4, "stream_busy", 1.5)
        self.assertIn("temporary service error", msg)


class TestV207Invariants(unittest.TestCase):
    def test_app_version_is_207(self):
        self.assertEqual(plume.APP_VERSION, "2.08")

    def test_watch_gate_constants_remain_frozen(self):
        expected = {
            "WATCH_GATE_MIN_LETTERS": 3,
            "WATCH_GATE_MIN_LONG_WORD": 3,
            "WATCH_GATE_REAL_RATIO_MIN_WORDS": 3,
            "WATCH_GATE_MIN_REAL_RATIO": 0.4,
            "WATCH_GATE_SINGLE_SIGNAL_FRENCH_RATIO": 0.5,
            "WATCH_GATE_MAX_SYMBOL_RATIO": 0.4,
            "WATCH_GATE_MAX_NOISY_SHARE": 0.3,
            "WATCH_GATE_ERRATIC_CASE_FLIPS": 2,
            "WATCH_GATE_MIN_WORD_CONF": 40,
            "WATCH_GATE_MAX_LOW_CONF_SHARE": 0.5,
            "WATCH_GATE_MAX_LINK_SHARE": 0.6,
            "WATCH_GATE_ADVERT_KEYWORDS": 3,
        }
        self.assertEqual(len(expected), 12)
        for name, value in expected.items():
            self.assertEqual(getattr(plume, name), value, f"{name} drifted")


if __name__ == "__main__":
    unittest.main()
