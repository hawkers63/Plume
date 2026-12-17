# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.98: opt-in response streaming and mid-generation cancellation.

Pure-stdlib SSE (Claude) and NDJSON (Ollama) streaming transport
(_http_post_stream, iter_anthropic_sse, iter_ollama_ndjson), pre-first-byte
retry invariant, mid-stream cancel and byte bounds, IncrementalMainTranslation-
Extractor (with placeholder holdback and surrogate-pair safety), contract-
preserving end-to-end streaming in translate(), and Settings/App wiring.

Headless: no network, temp folders only, invented text only.
"""

import http.client
import io
import json
import os
import pathlib
import ssl
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
from email.message import Message
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")


def _valid_translation_json(
    main="Bonjour, comment allez-vous ?",
    detected="English",
    target="French",
    suffix="",
):
    return json.dumps({
        "source_language": detected,
        "target_language": target,
        "main_translation": main,
        "variations": [
            {"translation": "Salut, ça va{} ?".format(suffix), "english_meaning_check": "Hi, how are you{}?".format(suffix)},
            {"translation": "Bonjour, vous allez bien{} ?".format(suffix), "english_meaning_check": "Hello, are you well{}?".format(suffix)},
            {"translation": "Coucou, tout va bien{} ?".format(suffix), "english_meaning_check": "Hey, is all well{}?".format(suffix)},
            {"translation": "Bonjour, comment vas-tu{} ?".format(suffix), "english_meaning_check": "Hello, how are you (tu){}?".format(suffix)},
            {"translation": "Salut, la forme{} ?".format(suffix), "english_meaning_check": "Hi, feeling good{}?".format(suffix)},
        ],
        "notes": [],
    }, ensure_ascii=False)


def _anthropic_sse_lines(chunks):
    lines = [
        b"event: message_start\n",
        b'data: {"type":"message_start","message":{"id":"msg_1"}}\n',
        b"\n",
        b": keepalive ping\n",
    ]
    for text in chunks:
        payload = json.dumps({
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "text_delta", "text": text},
        }).encode("utf-8")
        lines.append(b"event: content_block_delta\n")
        lines.append(b"data: " + payload + b"\n")
        lines.append(b"\n")
    lines.append(b"event: message_stop\n")
    lines.append(b'data: {"type":"message_stop"}\n')
    lines.append(b"\n")
    return lines


def _ollama_ndjson_lines(chunks):
    lines = []
    for text in chunks:
        lines.append(
            (json.dumps({"message": {"role": "assistant", "content": text}, "done": False}) + "\n").encode("utf-8")
        )
    lines.append((json.dumps({"message": {"role": "assistant", "content": ""}, "done": True}) + "\n").encode("utf-8"))
    return lines


class _FakeStreamResponse:
    """Line-by-line readable HTTP response stub with close tracking."""

    def __init__(self, lines, *, raise_after=None, exc=None):
        self._lines = list(lines)
        self._index = 0
        self._raise_after = raise_after
        self._exc = exc
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def close(self):
        self.closed = True

    def readline(self, limit=-1):
        if self._raise_after is not None and self._index >= self._raise_after:
            raise self._exc
        if self._index >= len(self._lines):
            return b""
        line = self._lines[self._index]
        self._index += 1
        if limit is not None and limit > 0 and len(line) > limit:
            return line[:limit]
        return line


def _http_error(code, headers=None):
    hdrs = Message()
    for key, value in (headers or {}).items():
        hdrs[key] = value
    return urllib.error.HTTPError("https://example.invalid", code, "err", hdrs, io.BytesIO(b""))


# --- 1. Configuration & defaults -------------------------------------------

class TestStreamingConfig(unittest.TestCase):
    def test_stream_responses_defaults_false_in_config_and_example(self):
        self.assertIs(plume.DEFAULT_CONFIG["stream_responses"], False)
        example = json.loads((ROOT / "plume_config.example.json").read_text(encoding="utf-8"))
        self.assertIn("stream_responses", example)
        self.assertIs(example["stream_responses"], False)

    def test_load_config_coerces_stream_responses(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(plume, "config_dir", return_value=tmp):
                cfg = dict(plume.DEFAULT_CONFIG, stream_responses=True)
                plume.save_config(cfg)
                loaded, err = plume.load_config()
                self.assertIsNone(err)
                self.assertIs(loaded["stream_responses"], True)

                # Non-boolean value coerces back to False default.
                raw = dict(plume.DEFAULT_CONFIG, stream_responses="yes")
                with open(plume.config_path(), "w", encoding="utf-8") as fh:
                    json.dump(raw, fh)
                loaded2, _ = plume.load_config()
                self.assertIs(loaded2["stream_responses"], False)


# --- 2. SSE and NDJSON protocol parsers ------------------------------------

class TestStreamParsers(unittest.TestCase):
    def test_iter_anthropic_sse_extracts_text_deltas_and_ignores_pings(self):
        lines = _anthropic_sse_lines(["Bon", "jour ", "l'ami !"])
        got = list(plume.iter_anthropic_sse(lines))
        self.assertEqual(got, ["Bon", "jour ", "l'ami !"])

    def test_iter_anthropic_sse_raises_on_max_tokens(self):
        lines = [
            b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"hi"}}\n',
            b'data: {"type":"message_delta","delta":{"stop_reason":"max_tokens"}}\n',
        ]
        with self.assertRaises(plume.BackendError) as ctx:
            list(plume.iter_anthropic_sse(lines))
        self.assertIn("length limit", str(ctx.exception))

    def test_iter_anthropic_sse_marks_overloaded_error_transient(self):
        lines = [
            b'event: error\n',
            b'data: {"type":"error","error":{"type":"overloaded_error","message":"secret-detail"}}\n',
        ]
        with self.assertRaises(plume.BackendError) as ctx:
            list(plume.iter_anthropic_sse(lines))
        self.assertTrue(getattr(ctx.exception, "transient", False))
        self.assertNotIn("secret-detail", str(ctx.exception))

    def test_iter_anthropic_sse_rejects_bad_utf8_and_malformed_json(self):
        with self.assertRaises(plume.BackendError):
            list(plume.iter_anthropic_sse([b"data: \xff\xfe\n"]))
        with self.assertRaises(plume.BackendError):
            list(plume.iter_anthropic_sse([b"data: {not-json}\n"]))

    def test_iter_ollama_ndjson_extracts_chunks_and_stops_on_done(self):
        lines = _ollama_ndjson_lines(["Sa", "lut", " !"]) + [
            b'{"message":{"content":"SHOULD NOT BE READ"},"done":false}\n'
        ]
        got = list(plume.iter_ollama_ndjson(lines))
        self.assertEqual(got, ["Sa", "lut", " !"])

    def test_iter_ollama_ndjson_raises_on_error_without_echoing_detail(self):
        lines = [b'{"error":"internal prompt echo xyz"}\n']
        with self.assertRaises(plume.BackendError) as ctx:
            list(plume.iter_ollama_ndjson(lines))
        self.assertNotIn("xyz", str(ctx.exception))
        self.assertIn("Ollama reported an error", str(ctx.exception))

    def test_iter_ollama_ndjson_rejects_bad_utf8_and_malformed_json(self):
        with self.assertRaises(plume.BackendError):
            list(plume.iter_ollama_ndjson([b"\xff\xff\n"]))
        with self.assertRaises(plume.BackendError):
            list(plume.iter_ollama_ndjson([b"{broken\n"]))


# --- 3. _http_post_stream transport & invariants ---------------------------

class TestHttpPostStream(unittest.TestCase):
    def setUp(self):
        plume.BACKEND_CIRCUIT.reset()

    def tearDown(self):
        plume.BACKEND_CIRCUIT.reset()

    def test_retries_before_first_byte_and_succeeds(self):
        lines = _anthropic_sse_lines(["Hello", " world"])
        responses = [
            _http_error(429, {"retry-after-ms": "10"}),
            http.client.BadStatusLine("dropped"),
            _FakeStreamResponse(lines),
        ]
        calls = []

        def fake_urlopen(_req, timeout=None):
            calls.append(timeout)
            nxt = responses.pop(0)
            if isinstance(nxt, Exception):
                raise nxt
            return nxt

        seen_chunks = []
        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=fake_urlopen), \
                mock.patch.object(plume.time, "sleep"):
            out = plume._http_post_stream(
                "https://example.invalid",
                {"stream": True},
                {"content-type": "application/json"},
                30,
                iter_chunks=plume.iter_anthropic_sse,
                service_name="Claude API",
                on_text_chunk=seen_chunks.append,
                circuit_key="anthropic",
            )
        self.assertEqual(out, "Hello world")
        self.assertEqual(seen_chunks, ["Hello", " world"])
        self.assertEqual(len(calls), 3)
        self.assertEqual(plume.BACKEND_CIRCUIT.remaining_cooldown("anthropic"), 0.0)

    def test_does_not_retry_after_first_chunk_emitted(self):
        lines = _anthropic_sse_lines(["First", "Second"])
        # Fail after the first text delta has already been yielded (index 7).
        broken = _FakeStreamResponse(
            lines,
            raise_after=7,
            exc=http.client.IncompleteRead(b"partial"),
        )
        attempts = []

        def fake_urlopen(_req, timeout=None):
            attempts.append(1)
            return broken

        seen = []
        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=fake_urlopen):
            with self.assertRaises(plume.BackendError) as ctx:
                plume._http_post_stream(
                    "https://example.invalid",
                    {"stream": True},
                    {},
                    30,
                    iter_chunks=plume.iter_anthropic_sse,
                    max_attempts=4,
                    on_text_chunk=seen.append,
                    circuit_key="anthropic",
                )
        self.assertEqual(len(attempts), 1)  # NEVER retried mid-stream
        self.assertEqual(seen, ["First"])
        self.assertTrue(broken.closed)
        self.assertTrue(getattr(ctx.exception, "transient", False))

    def test_mid_stream_cancel_aborts_immediately_and_closes_response(self):
        cancel = threading.Event()
        lines = _anthropic_sse_lines(["One", "Two", "Three", "Four"])
        resp = _FakeStreamResponse(lines)
        seen = []

        def on_chunk(piece):
            seen.append(piece)
            if piece == "One":
                cancel.set()

        with mock.patch.object(plume.urllib.request, "urlopen", return_value=resp):
            with self.assertRaises(plume.BackendError) as ctx:
                plume._http_post_stream(
                    "https://example.invalid",
                    {"stream": True},
                    {},
                    30,
                    iter_chunks=plume.iter_anthropic_sse,
                    cancel_event=cancel,
                    on_text_chunk=on_chunk,
                    circuit_key="anthropic",
                )
        self.assertIn("cancelled", str(ctx.exception).lower())
        self.assertEqual(seen, ["One"])
        self.assertTrue(resp.closed)
        self.assertFalse(getattr(ctx.exception, "transient", False))
        # Cancel must never count toward the circuit breaker.
        self.assertEqual(plume.BACKEND_CIRCUIT.remaining_cooldown("anthropic"), 0.0)

    def test_stream_line_size_cap_enforced(self):
        huge_line = b"data: " + (b"a" * (plume.HTTP_MAX_STREAM_LINE_BYTES + 20)) + b"\n"
        resp = _FakeStreamResponse([huge_line])
        with mock.patch.object(plume.urllib.request, "urlopen", return_value=resp):
            with self.assertRaises(plume.BackendError) as ctx:
                plume._http_post_stream(
                    "https://example.invalid",
                    {},
                    {},
                    30,
                    iter_chunks=plume.iter_anthropic_sse,
                )
        self.assertIn("size limit", str(ctx.exception))
        self.assertTrue(resp.closed)

    def test_stream_total_bytes_cap_enforced(self):
        line = b": " + (b"x" * 1024) + b"\n"
        resp = _FakeStreamResponse([line] * 5)
        with mock.patch.object(plume.urllib.request, "urlopen", return_value=resp), \
                mock.patch.object(plume, "HTTP_MAX_RESPONSE_BYTES", 2048):
            with self.assertRaises(plume.BackendError) as ctx:
                plume._http_post_stream(
                    "https://example.invalid",
                    {},
                    {},
                    30,
                    iter_chunks=plume.iter_anthropic_sse,
                )
        self.assertIn("size limit", str(ctx.exception))

    def test_ssl_and_4xx_never_retry_and_never_trip_circuit(self):
        with mock.patch.object(
            plume.urllib.request, "urlopen", side_effect=ssl.SSLError("bad cert")
        ):
            with self.assertRaises(plume.BackendError) as ctx:
                plume._http_post_stream(
                    "https://example.invalid", {}, {}, 30,
                    iter_chunks=plume.iter_anthropic_sse,
                    max_attempts=3, circuit_key="anthropic",
                )
        self.assertFalse(getattr(ctx.exception, "transient", False))

        with mock.patch.object(
            plume.urllib.request, "urlopen", side_effect=_http_error(401)
        ) as u:
            with self.assertRaises(plume.BackendError) as ctx2:
                plume._http_post_stream(
                    "https://example.invalid", {}, {}, 30,
                    iter_chunks=plume.iter_anthropic_sse,
                    max_attempts=3, circuit_key="anthropic",
                )
        self.assertEqual(u.call_count, 1)
        self.assertFalse(getattr(ctx2.exception, "transient", False))


# --- 4. IncrementalMainTranslationExtractor --------------------------------

class TestIncrementalMainTranslationExtractor(unittest.TestCase):
    def test_extracts_across_split_key_and_escapes(self):
        ext = plume.IncrementalMainTranslationExtractor()
        chunks = [
            '{"detected_source_language": "English", "main_',
            'translation": "Caf\\u00e9 \\"cr\\u00e8me\\"\\nLine ',
            'two", "variations": [{"translation": "ignored"}]}',
        ]
        previews = [ext.feed(c) for c in chunks]
        self.assertEqual(previews[0], "")
        self.assertEqual(previews[1], 'Café "crème"\nLine ')
        self.assertEqual(previews[2], 'Café "crème"\nLine two')
        # Subsequent chunks after closing quote must not alter the preview.
        self.assertEqual(ext.feed(' "extra": "text"'), 'Café "crème"\nLine two')

    def test_holds_back_incomplete_placeholder_then_restores(self):
        mapping = {"\u27e6PH0\u27e7": "https://example.test/abc"}
        ext = plume.IncrementalMainTranslationExtractor(mapping)
        self.assertEqual(ext.feed('{"main_translation": "Visitez \u27e6PH'), "Visitez ")
        self.assertEqual(ext.feed("0"), "Visitez ")
        self.assertEqual(
            ext.feed('\u27e7 merci"}'),
            "Visitez https://example.test/abc merci",
        )

    def test_decodes_utf16_surrogate_pair_and_drops_orphan_surrogate(self):
        ext = plume.IncrementalMainTranslationExtractor()
        # Surrogate pair split across two chunks: \uD83D + \uDE00 -> 😀
        self.assertEqual(ext.feed('{"main_translation": "Hi \\uD83D'), "Hi ")
        self.assertEqual(ext.feed('\\uDE00!"}'), "Hi \U0001f600!")

        # Orphan high surrogate followed by ordinary letter never emits surrogate.
        ext2 = plume.IncrementalMainTranslationExtractor()
        got = ext2.feed('{"main_translation": "A\\uD83DB"}')
        self.assertEqual(got, "AB")
        got.encode("utf-8")  # must be valid UTF-8 with no lone surrogate

    def test_reset_clears_state_for_fallback_stream(self):
        ext = plume.IncrementalMainTranslationExtractor()
        self.assertEqual(ext.feed('{"main_translation": "Partial'), "Partial")
        ext.reset()
        self.assertEqual(ext.preview(), "")
        self.assertEqual(ext.feed('{"main_translation": "Fresh"}'), "Fresh")


# --- 5. End-to-end backend & translate() streaming -------------------------

class TestStreamingDispatchAndTranslate(unittest.TestCase):
    def setUp(self):
        plume.BACKEND_CIRCUIT.reset()

    def tearDown(self):
        plume.BACKEND_CIRCUIT.reset()

    def test_default_stream_responses_false_uses_http_post_json(self):
        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test")
        fake_json = {"content": [{"type": "text", "text": _valid_translation_json()}]}
        with mock.patch.object(plume, "_http_post_json", return_value=fake_json) as pj, \
                mock.patch.object(plume, "_http_post_stream") as ps:
            out = plume.call_anthropic(cfg, "sys", "usr")
        pj.assert_called_once()
        ps.assert_not_called()
        self.assertIn("Bonjour", out)

    def test_call_anthropic_streams_when_enabled_with_callback(self):
        body = _valid_translation_json("Bonjour depuis Claude.")
        sse = _anthropic_sse_lines([body[:40], body[40:90], body[90:]])
        seen_payloads = []

        def fake_urlopen(req, timeout=None):
            seen_payloads.append(json.loads(req.data.decode("utf-8")))
            return _FakeStreamResponse(sse)

        chunks = []
        cfg = dict(
            plume.DEFAULT_CONFIG,
            anthropic_api_key="sk-test",
            stream_responses=True,
            _on_text_chunk=chunks.append,
        )
        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=fake_urlopen):
            raw = plume.call_anthropic(cfg, "sys", "usr")
        self.assertTrue(seen_payloads[0]["stream"])
        self.assertEqual(len(chunks), 3)
        self.assertEqual(raw, body)

    def test_call_ollama_streams_when_enabled_with_callback(self):
        body = _valid_translation_json("Bonjour depuis Ollama.")
        ndjson = _ollama_ndjson_lines([body[:35], body[35:]])
        seen_payloads = []

        def fake_urlopen(req, timeout=None):
            seen_payloads.append(json.loads(req.data.decode("utf-8")))
            return _FakeStreamResponse(ndjson)

        chunks = []
        cfg = dict(
            plume.DEFAULT_CONFIG,
            backend="ollama",
            ollama_model="llama3.1:8b",
            stream_responses=True,
            _on_text_chunk=chunks.append,
        )
        with mock.patch.object(plume.urllib.request, "urlopen", side_effect=fake_urlopen):
            raw = plume.call_ollama(cfg, "sys", "usr")
        self.assertTrue(seen_payloads[0]["stream"])
        self.assertEqual(len(chunks), 2)
        self.assertEqual(raw, body)

    def test_translate_streams_restored_previews_and_enforces_strict_contract(self):
        body = _valid_translation_json(
            "Bonjour \u27e6PH0\u27e7 !", suffix=" \u27e6PH0\u27e7"
        )
        # Split right through the placeholder token to verify holdback + restore.
        split_at = body.index("\u27e6PH0") + 3
        sse = _anthropic_sse_lines([body[:split_at], body[split_at:]])
        previews = []
        cfg = dict(
            plume.DEFAULT_CONFIG,
            anthropic_api_key="sk-test",
            stream_responses=True,
            keep_as_is_terms=["Aaa Bbb"],
            _on_main_preview=previews.append,
        )
        with mock.patch.object(
            plume.urllib.request, "urlopen", return_value=_FakeStreamResponse(sse)
        ):
            result = plume.translate(cfg, "Hello Aaa Bbb!")
        self.assertEqual(result["main_translation"], "Bonjour Aaa Bbb !")
        self.assertTrue(previews)
        # No raw placeholder marker ever leaked into a preview.
        for p in previews:
            self.assertNotIn("\u27e6", p)
            self.assertNotIn("PH0", p)
        self.assertEqual(previews[-1], "Bonjour Aaa Bbb !")

    def test_translate_still_rejects_invalid_json_contract_after_preview(self):
        # Streams a valid main_translation prefix, but only 1 variation -> invalid!
        bad_json = json.dumps({
            "detected_source_language": "English",
            "main_translation": "Bonjour",
            "variations": [{"translation": "Salut", "english_meaning_check": "Hi"}],
        })
        sse = _anthropic_sse_lines([bad_json[:50], bad_json[50:]])
        previews = []
        cfg = dict(
            plume.DEFAULT_CONFIG,
            anthropic_api_key="sk-test",
            stream_responses=True,
            _on_main_preview=previews.append,
        )
        with mock.patch.object(
            plume.urllib.request, "urlopen", return_value=_FakeStreamResponse(sse)
        ):
            with self.assertRaises(plume.TranslationValidationError):
                plume.translate(cfg, "Hello")
        self.assertIn("Bonjour", previews)

    def test_fallback_to_ollama_resets_stream_extractor(self):
        claude_partial = _anthropic_sse_lines(['{"main_translation": "Aborted'])
        claude_resp = _FakeStreamResponse(
            claude_partial,
            raise_after=7,
            exc=http.client.IncompleteRead(b"cut"),
        )
        ollama_body = _valid_translation_json("Réponse locale propre.")
        ollama_resp = _FakeStreamResponse(_ollama_ndjson_lines([ollama_body]))
        resps = [claude_resp, ollama_resp]

        previews = []
        cfg = dict(
            plume.DEFAULT_CONFIG,
            anthropic_api_key="sk-test",
            fallback_to_ollama=True,
            ollama_model="llama3.1:8b",
            stream_responses=True,
            _on_main_preview=previews.append,
        )
        with mock.patch.object(
            plume.urllib.request, "urlopen", side_effect=lambda _r, timeout=None: resps.pop(0)
        ):
            result = plume.translate(cfg, "Clean local answer.")
        self.assertEqual(result["main_translation"], "Réponse locale propre.")
        self.assertIn(plume.FALLBACK_NOTE, result["notes"])
        self.assertEqual(previews[-1], "Réponse locale propre.")


# --- 6. App preview guards & version ---------------------------------------

@GUI
class TestAppStreamingGuards(unittest.TestCase):
    def _fake_app(self):
        shown = []
        app = types.SimpleNamespace(
            _request_id=5,
            _stream_preview_rid=None,
            _current_main="Previous translation",
            _quick_quiet_run=False,
            winfo_exists=lambda: True,
            _work_changed=lambda *_a: False,
            _set_primary_text=shown.append,
            _clear_quick_followup=mock.Mock(),
            _refresh_status=mock.Mock(),
            _notify_tray=mock.Mock(),
            _show_window=mock.Mock(),
            translate_btn=types.SimpleNamespace(configure=mock.Mock()),
            correct_btn=types.SimpleNamespace(configure=mock.Mock()),
            reply_btn=types.SimpleNamespace(configure=mock.Mock()),
            use_as_input_btn=types.SimpleNamespace(configure=mock.Mock()),
            advisory=types.SimpleNamespace(configure=mock.Mock(), grid=mock.Mock()),
        )
        app._restore_stream_preview_if_needed = (
            lambda rid: plume.PlumeApp._restore_stream_preview_if_needed(app, rid)
        )
        return app, shown

    def test_apply_stream_preview_honours_stale_and_work_changed_guards(self):
        app, shown = self._fake_app()
        # Stale rid ignored.
        plume.PlumeApp._apply_stream_preview(app, 4, "hi", "", "Auto-detect", 1, "Stale")
        self.assertEqual(shown, [])

        # Current rid updates primary_text without mutating _current_main.
        plume.PlumeApp._apply_stream_preview(app, 5, "hi", "", "Auto-detect", 1, "En cours")
        self.assertEqual(shown, ["En cours"])
        self.assertEqual(app._current_main, "Previous translation")
        self.assertEqual(app._stream_preview_rid, 5)

        # Work changed ignored.
        app._work_changed = lambda *_a: True
        plume.PlumeApp._apply_stream_preview(app, 5, "hi", "", "Auto-detect", 1, "Ignored")
        self.assertEqual(shown, ["En cours"])

    def test_deliver_error_restores_previous_translation_after_partial_preview(self):
        app, shown = self._fake_app()
        plume.PlumeApp._apply_stream_preview(app, 5, "hi", "", "Auto-detect", 1, "Partial...")
        plume.PlumeApp._deliver(app, 5, "hi", "", ("error", "Stream dropped"))
        self.assertEqual(shown, ["Partial...", "Previous translation"])
        self.assertIsNone(app._stream_preview_rid)


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "1.98")


if __name__ == "__main__":
    unittest.main()
