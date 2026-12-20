"""Deterministic offline tests for Plume v2.04 (Gemini API backend & Claude fallback).

Covers:
- Three-backend selection (anthropic, gemini, ollama), normalise_backend,
  _backend_label and fixed-label format_status (never echoing model strings).
- Config defaults, plume_config.example.json parity, load_config coercion,
  strict JSON-boolean consent for gemini_privacy_ack, and _PORTABLE_SECRET_KEYS
  invariance in both Merge and Replace portable-profile modes.
- call_gemini (non-streaming and SSE streaming), x-goog-api-key header (never
  in URL), models/ prefix normalisation, thought-part filtering, MAX_TOKENS and
  safety/error handling.
- run_backend & translate fallback matrix: Claude -> Gemini one-shot fallback,
  Claude -> Gemini -> Ollama chain, cancellation guard, Ollama local-only
  privacy guard, stream extractor reset, and FALLBACK_GEMINI_NOTE advisory.
- Explicit freeze guard for all 12 WATCH_GATE_* constants and APP_VERSION 2.04.
"""

from __future__ import annotations

import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import plume


ROOT = pathlib.Path(__file__).resolve().parent.parent


def _valid_translation_json(main="Bonjour tout le monde.") -> str:
    return json.dumps(
        {
            "source_language": "English",
            "target_language": "French",
            "language_confidence": "high",
            "main_translation": main,
            "variations": [
                {"translation": "Salut tout le monde.", "english_meaning_check": "Hi everyone."},
                {"translation": "Bonjour a tous.", "english_meaning_check": "Hello to all."},
                {"translation": "Coucou tout le monde.", "english_meaning_check": "Hey everyone."},
                {"translation": "Salut la compagnie.", "english_meaning_check": "Hi folks."},
                {"translation": "Bonjour a tout le monde.", "english_meaning_check": "Hello everybody."},
            ],
            "notes": [],
        }
    )


class TestGeminiBackendConfigAndLabels(unittest.TestCase):
    def test_backends_tuple_and_normalise_backend(self):
        self.assertEqual(plume.BACKENDS, ("anthropic", "gemini", "ollama"))
        self.assertEqual(plume.normalise_backend("gemini"), "gemini")
        self.assertEqual(plume.normalise_backend("  GEMINI "), "gemini")
        self.assertEqual(plume.normalise_backend("ollama"), "ollama")
        self.assertEqual(plume.normalise_backend("anthropic"), "anthropic")
        self.assertEqual(plume.normalise_backend("gemini-typo"), "anthropic")
        self.assertEqual(plume.normalise_backend(None), "anthropic")

    def test_backend_label_and_format_status_fixed_labels(self):
        self.assertEqual(plume._backend_label({"backend": "gemini"}), "Gemini API")
        self.assertEqual(plume._backend_label({"backend": "anthropic"}), "Claude API")
        self.assertEqual(plume._backend_label({"backend": "ollama"}), "Ollama")

        cfg = dict(
            plume.DEFAULT_CONFIG,
            backend="gemini",
            gemini_model="AIza-secret-pasted-into-model-field",
        )
        line = plume.format_status(cfg, 42)
        self.assertIn("Backend: Gemini", line)
        self.assertIn("Google", line)
        self.assertNotIn("AIza-secret-pasted-into-model-field", line)

    def test_default_config_and_example_json_parity(self):
        self.assertEqual(plume.DEFAULT_CONFIG["gemini_api_key"], "")
        self.assertEqual(
            plume.DEFAULT_CONFIG["gemini_model"], plume.DEFAULT_GEMINI_MODEL
        )
        self.assertIs(plume.DEFAULT_CONFIG["gemini_privacy_ack"], False)
        self.assertIs(plume.DEFAULT_CONFIG["fallback_to_gemini"], False)

        example = json.loads(
            (ROOT / "plume_config.example.json").read_text(encoding="utf-8")
        )
        self.assertEqual(set(example), set(plume.DEFAULT_CONFIG))
        self.assertEqual(example["gemini_model"], plume.DEFAULT_GEMINI_MODEL)
        self.assertIs(example["gemini_privacy_ack"], False)
        self.assertIs(example["fallback_to_gemini"], False)

    def test_load_config_coercion_and_consent_hardening(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "plume_config.json")
            with mock.patch.object(plume, "config_path", return_value=cfg_path):
                # Valid gemini config
                with open(cfg_path, "w", encoding="utf-8") as fh:
                    json.dump(
                        {
                            "backend": "GEMINI",
                            "gemini_model": "  ",
                            "fallback_to_gemini": "yes",
                            "gemini_privacy_ack": True,
                        },
                        fh,
                    )
                cfg, err = plume.load_config()
                self.assertIsNone(err)
                self.assertEqual(cfg["backend"], "gemini")
                self.assertEqual(cfg["gemini_model"], plume.DEFAULT_GEMINI_MODEL)
                self.assertIs(cfg["fallback_to_gemini"], False)
                self.assertIs(cfg["gemini_privacy_ack"], True)

                # Non-boolean gemini_privacy_ack trips strict consent guard
                with open(cfg_path, "w", encoding="utf-8") as fh:
                    json.dump(
                        {"privacy_ack": True, "gemini_privacy_ack": "true"},
                        fh,
                    )
                cfg2, err2 = plume.load_config()
                self.assertEqual(err2, plume.CONSENT_INVALID_MESSAGE)
                self.assertIs(cfg2["gemini_privacy_ack"], False)
                self.assertIs(cfg2["privacy_ack"], False)

    def test_portable_profile_protects_gemini_secrets(self):
        self.assertIn("gemini_api_key", plume._PORTABLE_SECRET_KEYS)
        self.assertIn("gemini_privacy_ack", plume._PORTABLE_SECRET_KEYS)
        local = dict(
            plume.DEFAULT_CONFIG,
            gemini_api_key="AIza-local-secret",
            gemini_privacy_ack=True,
        )
        exported = plume.export_portable_profile(local)
        self.assertNotIn("gemini_api_key", exported["settings"])
        self.assertNotIn("gemini_privacy_ack", exported["settings"])

        incoming = {
            "gemini_api_key": "AIza-injected",
            "gemini_privacy_ack": False,
            "keep_as_is_terms": ["Tamriel"],
        }
        for mode in ("merge", "replace"):
            updated, _ = plume.merge_portable_profile(local, incoming, mode=mode)
            self.assertEqual(updated["gemini_api_key"], "AIza-local-secret")
            self.assertIs(updated["gemini_privacy_ack"], True)

    def test_gemini_key_available_and_claude_only_snapshot(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(plume.gemini_key_available({}))
            self.assertTrue(plume.gemini_key_available({"gemini_api_key": "AIza-1"}))
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "env-gem"}, clear=True):
            self.assertTrue(plume.gemini_key_available({}))
        with mock.patch.dict(os.environ, {"GOOGLE_API_KEY": "env-goog"}, clear=True):
            self.assertTrue(plume.gemini_key_available({}))

        pinned = plume.claude_only_snapshot(
            {
                "backend": "gemini",
                "fallback_to_gemini": True,
                "fallback_to_ollama": True,
            }
        )
        self.assertEqual(pinned["backend"], "anthropic")
        self.assertIs(pinned["fallback_to_gemini"], False)
        self.assertIs(pinned["fallback_to_ollama"], False)


class TestGeminiHttpAndStreaming(unittest.TestCase):
    def test_call_gemini_missing_key_raises_helpful_error(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(plume.BackendError) as ctx:
                plume.call_gemini({"gemini_api_key": ""}, "sys", "user")
        self.assertIn("GEMINI_API_KEY", str(ctx.exception))

    def test_call_gemini_non_streaming_uses_header_and_strips_models_prefix(self):
        captured = {}

        def fake_post(url, payload, headers, timeout, **kwargs):
            captured["url"] = url
            captured["payload"] = payload
            captured["headers"] = headers
            captured["kwargs"] = kwargs
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "internal chain of thought", "thought": True},
                                {"text": '{"ok": true}'},
                            ]
                        },
                        "finishReason": "STOP",
                    }
                ]
            }

        cfg = dict(
            plume.DEFAULT_CONFIG,
            backend="gemini",
            gemini_api_key="AIza-test-secret",
            gemini_model="models/gemini-2.5-flash",
        )
        with mock.patch.object(plume, "_http_post_json", side_effect=fake_post):
            out = plume.call_gemini(cfg, "SYSTEM_PROMPT", "USER_ENVELOPE")

        self.assertEqual(out, '{"ok": true}')
        self.assertEqual(
            captured["url"],
            f"{plume.GEMINI_BASE_URL}/gemini-2.5-flash:generateContent",
        )
        self.assertNotIn("AIza-test-secret", captured["url"])
        self.assertEqual(captured["headers"]["x-goog-api-key"], "AIza-test-secret")
        self.assertEqual(
            captured["payload"]["system_instruction"]["parts"][0]["text"],
            "SYSTEM_PROMPT",
        )
        self.assertEqual(
            captured["payload"]["contents"][0]["parts"][0]["text"],
            "USER_ENVELOPE",
        )
        self.assertEqual(
            captured["payload"]["generationConfig"]["responseMimeType"],
            "application/json",
        )
        self.assertEqual(captured["kwargs"]["circuit_key"], "gemini")

    def test_gemini_text_from_response_error_and_finish_reasons(self):
        with self.assertRaises(plume.BackendError):
            plume._gemini_text_from_response("not-a-dict")
        with self.assertRaises(plume.BackendError):
            plume._gemini_text_from_response({"error": {"message": "bad model"}})
        with self.assertRaises(plume.BackendError) as ctx_block:
            plume._gemini_text_from_response(
                {"candidates": [], "promptFeedback": {"blockReason": "SAFETY"}}
            )
        self.assertIn("declined", str(ctx_block.exception))
        with self.assertRaises(plume.BackendError) as ctx_len:
            plume._gemini_text_from_response(
                {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": []}}]}
            )
        self.assertIn("length limit", str(ctx_len.exception))
        with self.assertRaises(plume.BackendError):
            plume._gemini_text_from_response(
                {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "  "}]}}]}
            )

    def test_iter_gemini_sse_yields_non_thought_chunks_and_detects_errors(self):
        lines = [
            b": keep-alive\n",
            b'data: {"candidates":[{"content":{"parts":[{"text":"hmm","thought":true},{"text":"Bon"}]}}]}\n',
            b"\n",
            b'data: {"candidates":[{"content":{"parts":[{"text":"jour"}]},"finishReason":"STOP"}]}\n',
            b"data: [DONE]\n",
        ]
        self.assertEqual(list(plume.iter_gemini_sse(lines)), ["Bon", "jour"])

        err_lines = [
            b'data: {"error":{"code":429,"status":"RESOURCE_EXHAUSTED"}}\n',
        ]
        with self.assertRaises(plume.BackendError) as ctx:
            list(plume.iter_gemini_sse(err_lines))
        self.assertTrue(getattr(ctx.exception, "transient", False))

        max_tok_lines = [
            b'data: {"candidates":[{"content":{"parts":[{"text":"partial"}]},"finishReason":"MAX_TOKENS"}]}\n',
        ]
        with self.assertRaises(plume.BackendError) as ctx_max:
            list(plume.iter_gemini_sse(max_tok_lines))
        self.assertIn("length limit", str(ctx_max.exception))

    def test_call_gemini_streaming_url_and_translate_live_preview(self):
        raw_json = _valid_translation_json("Salut les amis !")
        previews = []
        captured_url = []

        def fake_stream(url, payload, headers, timeout, **kwargs):
            captured_url.append(url)
            on_chunk = kwargs["on_text_chunk"]
            for i in range(0, len(raw_json), 12):
                on_chunk(raw_json[i : i + 12])
            return raw_json

        cfg = dict(
            plume.DEFAULT_CONFIG,
            backend="gemini",
            gemini_api_key="AIza-stream",
            stream_responses=True,
            _on_main_preview=previews.append,
        )
        with mock.patch.object(plume, "_http_post_stream", side_effect=fake_stream):
            result = plume.translate(cfg, "Hi friends!")

        self.assertEqual(
            captured_url[0],
            f"{plume.GEMINI_BASE_URL}/{plume.DEFAULT_GEMINI_MODEL}:streamGenerateContent?alt=sse",
        )
        self.assertEqual(result["main_translation"], "Salut les amis !")
        self.assertTrue(previews)
        self.assertEqual(previews[-1], "Salut les amis !")


class TestGeminiDispatchAndFallback(unittest.TestCase):
    def test_run_backend_dispatches_to_gemini_directly(self):
        snapshot = dict(plume.DEFAULT_CONFIG, backend="gemini", gemini_api_key="AIza-1")
        with mock.patch.object(plume, "call_gemini", return_value="OK") as gem, \
             mock.patch.object(plume, "call_anthropic") as ant, \
             mock.patch.object(plume, "call_ollama") as oll:
            out = plume.run_backend(snapshot, "sys", "user")
        self.assertEqual(out, "OK")
        gem.assert_called_once()
        ant.assert_not_called()
        oll.assert_not_called()

    def test_claude_falls_back_to_gemini_and_appends_gemini_note(self):
        reset_called = []
        snapshot = dict(
            plume.DEFAULT_CONFIG,
            backend="anthropic",
            anthropic_api_key="sk-ant-1",
            gemini_api_key="AIza-1",
            fallback_to_gemini=True,
            _on_stream_reset=lambda: reset_called.append(True),
        )
        with mock.patch.object(
            plume, "call_anthropic", side_effect=plume.BackendError("Claude 529")
        ), mock.patch.object(
            plume, "call_gemini", return_value=_valid_translation_json("Bonjour.")
        ) as gem, mock.patch.object(plume, "call_ollama") as oll:
            result = plume.translate(snapshot, "Hello.")

        gem.assert_called_once()
        oll.assert_not_called()
        self.assertTrue(snapshot.get("_used_fallback"))
        self.assertEqual(snapshot.get("_fallback_backend"), "gemini")
        self.assertIn(plume.FALLBACK_GEMINI_NOTE, result["notes"])
        self.assertNotIn(plume.FALLBACK_NOTE, result["notes"])
        self.assertIn(plume.FALLBACK_GEMINI_NOTE, plume.TRUSTED_LOCAL_ADVISORIES)
        self.assertTrue(reset_called)

    def test_claude_fallback_skips_gemini_without_key_and_tries_ollama(self):
        snapshot = dict(
            plume.DEFAULT_CONFIG,
            backend="anthropic",
            gemini_api_key="",
            fallback_to_gemini=True,
            fallback_to_ollama=True,
            ollama_model="llama3.1:8b",
        )
        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(
                 plume, "call_anthropic", side_effect=plume.BackendError("down")
             ), \
             mock.patch.object(plume, "call_gemini") as gem, \
             mock.patch.object(plume, "call_ollama", return_value="OLLAMA_OK") as oll:
            out = plume.run_backend(snapshot, "sys", "user")

        self.assertEqual(out, "OLLAMA_OK")
        gem.assert_not_called()
        oll.assert_called_once()
        self.assertEqual(snapshot.get("_fallback_backend"), "ollama")

    def test_claude_fallback_chains_gemini_then_ollama_when_both_enabled(self):
        snapshot = dict(
            plume.DEFAULT_CONFIG,
            backend="anthropic",
            gemini_api_key="AIza-1",
            fallback_to_gemini=True,
            fallback_to_ollama=True,
            ollama_model="llama3.1:8b",
        )
        with mock.patch.object(
            plume, "call_anthropic", side_effect=plume.BackendError("claude down")
        ), mock.patch.object(
            plume, "call_gemini", side_effect=plume.BackendError("gemini down")
        ) as gem, mock.patch.object(
            plume, "call_ollama", return_value="OLLAMA_RESCUE"
        ) as oll:
            out = plume.run_backend(snapshot, "sys", "user")

        self.assertEqual(out, "OLLAMA_RESCUE")
        gem.assert_called_once()
        oll.assert_called_once()
        self.assertEqual(snapshot.get("_fallback_backend"), "ollama")

    def test_cancelled_request_never_falls_back_to_gemini(self):
        snapshot = dict(
            plume.DEFAULT_CONFIG,
            backend="anthropic",
            gemini_api_key="AIza-1",
            fallback_to_gemini=True,
        )
        with mock.patch.object(
            plume, "call_anthropic",
            side_effect=plume.BackendError("The request was cancelled."),
        ), mock.patch.object(plume, "call_gemini") as gem:
            with self.assertRaises(plume.BackendError):
                plume.run_backend(snapshot, "sys", "user")
        gem.assert_not_called()

    def test_ollama_and_gemini_never_silently_fallback_to_claude(self):
        oll_snap = dict(
            plume.DEFAULT_CONFIG,
            backend="ollama",
            gemini_api_key="AIza-1",
            fallback_to_gemini=True,
        )
        with mock.patch.object(
            plume, "call_ollama", side_effect=plume.BackendError("down")
        ), mock.patch.object(plume, "call_gemini") as gem, \
             mock.patch.object(plume, "call_anthropic") as ant:
            with self.assertRaises(plume.BackendError):
                plume.run_backend(oll_snap, "sys", "user")
        gem.assert_not_called()
        ant.assert_not_called()

        gem_snap = dict(
            plume.DEFAULT_CONFIG,
            backend="gemini",
            anthropic_api_key="sk-ant-1",
            fallback_to_ollama=True,
            ollama_model="llama3.1:8b",
        )
        with mock.patch.object(
            plume, "call_gemini", side_effect=plume.BackendError("down")
        ), mock.patch.object(plume, "call_anthropic") as ant, \
             mock.patch.object(plume, "call_ollama") as oll:
            with self.assertRaises(plume.BackendError):
                plume.run_backend(gem_snap, "sys", "user")
        ant.assert_not_called()
        oll.assert_not_called()


class TestV204Invariants(unittest.TestCase):
    def test_app_version_is_204(self):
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
