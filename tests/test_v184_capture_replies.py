# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.84 tests: frozen-screen capture, Claude-only helpers, the README
section and the five suggested replies.

Everything is mocked: no screen grab, no Tesseract, no network, no window.
Names and phrases are invented. Run from the project root:

    python -m unittest discover -s tests -v
"""

import json
import os
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import plume  # noqa: E402
import plume_ocr  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def read_source(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


class FakeImage:
    """A stand-in for a Pillow image: a size and a recording crop()."""

    def __init__(self, size=(1920, 1080)):
        self.size = size
        self.crops = []

    def crop(self, box):
        self.crops.append(box)
        return FakeImage((box[2] - box[0], box[3] - box[1]))


def replies_json(*pairs):
    return json.dumps({"replies": [
        {"french": fr, "english": en} for fr, en in pairs]})


FIVE = (
    ("Salut, merci !", "Hi, thanks!"),
    ("Avec plaisir.", "My pleasure."),
    ("Pas de souci.", "No worries."),
    ("Bonne chance !", "Good luck!"),
    ("À bientôt.", "See you soon."),
)
TEN = FIVE + (
    ("Je t'en prie.", "You're welcome."),
    ("Aucun problème !", "No problem!"),
    ("Content d'aider.", "Glad to help."),
    ("Bon jeu à toi.", "Have a good game."),
    ("Ça marche.", "Sounds good."),
)


class TestFrozenCapture(unittest.TestCase):
    def test_crop_cuts_the_selected_box_from_the_still(self):
        still = FakeImage((1920, 1080))
        out = plume_ocr.crop_frozen(still, (100, 200, 500, 320))
        self.assertEqual(still.crops, [(100, 200, 500, 320)])
        self.assertEqual(out.size, (400, 120))

    def test_crop_clamps_to_the_image(self):
        still = FakeImage((1920, 1080))
        plume_ocr.crop_frozen(still, (-20, 1000, 2500, 1200))
        self.assertEqual(still.crops, [(0, 1000, 1920, 1080)])

    def test_empty_crop_is_refused(self):
        still = FakeImage((100, 100))
        for box in ((200, 200, 300, 300), (10, 10, 10, 50), None, "x"):
            with self.assertRaises(plume_ocr.CaptureError):
                plume_ocr.crop_frozen(still, box)

    def test_drag_maths_maps_overlay_pixels_to_still_pixels(self):
        # A 125% scaled display: Tk reports 1536x864, the still is 1920x1080.
        bbox = plume_ocr.selection_to_bbox(
            (80, 40), (400, 200), (1536, 864), (1920, 1080))
        self.assertEqual(bbox, (100, 50, 500, 250))
        still = FakeImage((1920, 1080))
        out = plume_ocr.crop_frozen(still, bbox)
        self.assertEqual(out.size, (400, 200))

    def test_grab_screen_takes_exactly_one_grab_of_the_whole_screen(self):
        grab = mock.Mock(return_value=FakeImage())
        still = plume_ocr.grab_screen(grab=grab)
        grab.assert_called_once_with()
        self.assertEqual(still.size, (1920, 1080))

    def test_grab_screen_failure_is_a_capture_error(self):
        with self.assertRaises(plume_ocr.CaptureError):
            plume_ocr.grab_screen(grab=mock.Mock(side_effect=OSError("x")))

    def test_reading_a_frozen_still_makes_no_second_grab(self):
        still = FakeImage((1920, 1080))
        grab = mock.Mock(side_effect=AssertionError("second grab"))
        reading = types.SimpleNamespace(text="ligne un", mean_conf=90.0)
        with mock.patch.object(plume_ocr, "read_image", return_value=reading) as read:
            result = plume_ocr.capture_and_read(
                (10, 20, 110, 70), "t.exe", grab=grab, frozen=still)
        grab.assert_not_called()
        self.assertEqual(still.crops, [(10, 20, 110, 70)])
        self.assertEqual(read.call_args[0][0].size, (100, 50))
        self.assertEqual(result.raw_text, "ligne un")

    def test_app_flow_freezes_first_for_both_paths(self):
        src = read_source("plume.py")
        # Both a new drag and Same area go through one fresh frozen grab.
        self.assertIn("self.after(delay, lambda: self._capture_freeze(cid, area))", src)
        self.assertIn("_plume_ocr.grab_screen()", src)
        self.assertEqual(src.count("_plume_ocr.grab_screen()"), 1)
        # The crop comes from that still; the overlay shows it.
        self.assertIn("bbox, path, debug_dir=debug_dir, frozen=still", src)
        self.assertIn("frozen=self._capture_still", src)
        # The overlay no longer waits for a second grab.
        self.assertNotIn("CAPTURE_GRAB_DELAY_MS", src)
        # The still is dropped when a capture ends or is cancelled.
        self.assertGreaterEqual(src.count("self._capture_still = None"), 4)

    def test_overlay_keeps_enter_escape_right_click_and_timeout(self):
        src = read_source("plume.py")
        for needle in ('self.bind("<Escape>"', 'self.bind("<Return>"',
                       '"<ButtonPress-3>"', "CAPTURE_OVERLAY_TIMEOUT_MS"):
            self.assertIn(needle, src)


class TestClaudeOnlyHelpers(unittest.TestCase):
    def _ollama(self, **extra):
        config = dict(plume.DEFAULT_CONFIG)
        config.update(backend="ollama", fallback_to_ollama=True,
                      anthropic_api_key="")
        config.update(extra)
        return config

    def test_snapshot_is_pinned_to_claude_without_fallback(self):
        original = self._ollama()
        pinned = plume.claude_only_snapshot(original)
        self.assertEqual(pinned["backend"], "anthropic")
        self.assertIs(pinned["fallback_to_ollama"], False)
        self.assertEqual(original["backend"], "ollama")  # untouched

    def test_key_rule_with_and_without_a_key(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
            self.assertFalse(plume.claude_key_available(self._ollama()))
            self.assertFalse(plume.claude_key_available(
                self._ollama(anthropic_api_key="   ")))
            self.assertTrue(plume.claude_key_available(
                self._ollama(anthropic_api_key="sk-test")))
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-env"}):
            self.assertTrue(plume.claude_key_available(self._ollama()))

    def test_cleanup_goes_to_claude_even_when_ollama_is_selected(self):
        seen = []

        def backend(snapshot, system_prompt, user_text):
            seen.append(snapshot)
            return json.dumps({"cleaned_text": "salut tout le monde",
                               "changes_made": False})

        with mock.patch.object(plume, "run_backend", side_effect=backend):
            plume.clean_up_ocr_text(self._ollama(anthropic_api_key="k"),
                                    "salut tout le monde")
        self.assertEqual(seen[0]["backend"], "anthropic")
        self.assertIs(seen[0]["fallback_to_ollama"], False)

    @unittest.skipUnless(getattr(plume, "PlumeApp", None), "GUI not available")
    def test_no_key_skips_cleanup_with_a_note(self):
        fake = types.SimpleNamespace(
            config_data=self._ollama(),
            _use_captured_text=mock.Mock(),
        )
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), \
                mock.patch.object(plume, "clean_up_ocr_text") as clean:
            plume.PlumeApp._start_capture_cleanup(fake, "raw", "text", 2)
        clean.assert_not_called()
        fake._use_captured_text.assert_called_once_with(
            "raw", "text", "text", "nokey", 2)
        summary = plume.capture_cleanup_summary("text", "text", "nokey", 2)
        self.assertIn("Claude API key", summary)
        self.assertIn("2 noise lines dropped", summary)

    def test_cleanup_prompt_never_mentions_ollama_routing(self):
        src = read_source("plume.py")
        body = src.split("def _start_capture_cleanup", 1)[1].split("def _capture_cleanup_delivered", 1)[0]
        self.assertIn("claude_only_snapshot(self.config_data)", body)


class TestReadmeSection(unittest.TestCase):
    def test_chat_capture_section_covers_the_brief(self):
        text = read_source("README.md")
        self.assertIn("## Chat capture (ESO)", text)
        section = text.split("## Chat capture (ESO)", 1)[1].split("\n## ", 1)[0]
        for needle in ("UB Mannheim", "tick French", "Tesseract path",
                       "Capture chat", "Same area", "Ctrl+Shift+O",
                       "off by default", "Clean-up pass", "negation",
                       "Nothing is saved", "debug"):
            self.assertIn(needle, section, needle)


class TestReplyParsing(unittest.TestCase):
    def test_ten_replies_parse_in_order(self):
        self.assertEqual(plume.REPLY_COUNT, 10)
        result = plume.parse_reply_result(replies_json(*TEN))
        self.assertEqual([r["french"] for r in result["replies"]],
                         [f for f, _ in TEN])
        self.assertEqual(result["replies"][0]["english"], "Hi, thanks!")
        self.assertEqual(result["warnings"], [])

    def test_fenced_json_is_accepted(self):
        raw = "```json\n" + replies_json(*TEN) + "\n```"
        self.assertEqual(len(plume.parse_reply_result(raw)["replies"]), 10)

    def test_malformed_answers_raise_without_echoing_text(self):
        for raw in ("", "   ", "not json", "[]", "{}", '{"replies": "x"}',
                    '{"replies": [1, "a", {"french": 3, "english": "x"}]}',
                    '{"replies": [{"french": "Salut", "english": ""}]}'):
            with self.assertRaises(plume.TranslationValidationError) as ctx:
                plume.parse_reply_result(raw)
            self.assertNotIn("Salut", str(ctx.exception))

    def test_bad_items_are_skipped_not_fatal(self):
        raw = json.dumps({"replies": [
            "oops", {"french": "", "english": "x"},
            {"french": "Merci !", "english": "Thanks!"}]})
        result = plume.parse_reply_result(raw)
        self.assertEqual(len(result["replies"]), 1)
        self.assertIn("Only 1 of 10", result["warnings"][-1])

    def test_duplicates_are_dropped(self):
        raw = replies_json(("Merci !", "Thanks!"), ("merci", "Thank you"),
                           ("Merci  !", "Thanks"), ("Bonne chance", "Good luck"))
        result = plume.parse_reply_result(raw)
        self.assertEqual([r["french"] for r in result["replies"]],
                         ["Merci !", "Bonne chance"])

    def test_five_replies_warn_that_ten_were_wanted(self):
        result = plume.parse_reply_result(replies_json(*FIVE))
        self.assertEqual(len(result["replies"]), 5)
        self.assertIn("Only 5 of 10", result["warnings"][-1])

    def test_more_than_ten_keeps_the_first_ten(self):
        extra = TEN + (("Encore un.", "One more."),)
        result = plume.parse_reply_result(replies_json(*extra))
        self.assertEqual(len(result["replies"]), 10)
        self.assertNotIn("Encore un.", [r["french"] for r in result["replies"]])

    def test_replies_are_single_line(self):
        raw = replies_json(("Salut\n  tout   le monde", "Hello\neveryone"))
        reply = plume.parse_reply_result(raw)["replies"][0]
        self.assertEqual(reply["french"], "Salut tout le monde")
        self.assertEqual(reply["english"], "Hello everyone")

    def test_too_long_is_cut_at_a_word_with_a_warning(self):
        words = ["mot{:03d}".format(i) for i in range(120)]
        long_reply = " ".join(words)
        self.assertGreater(len(long_reply), plume.ESO_CHAT_MAX_CHARS)
        result = plume.parse_reply_result(
            replies_json((long_reply, "A long one"), *FIVE[:2]))
        first = result["replies"][0]
        self.assertTrue(first["trimmed"])
        self.assertLessEqual(len(first["french"]), plume.ESO_CHAT_MAX_CHARS)
        self.assertTrue(long_reply.startswith(first["french"]))
        self.assertIn(first["french"].split()[-1], words)  # a whole word
        self.assertTrue(any("350-character" in w and "1 reply was" in w
                            for w in result["warnings"]))
        self.assertFalse(result["replies"][1]["trimmed"])

    def test_trim_to_words_edges(self):
        self.assertEqual(plume.trim_to_words("court", 10), ("court", False))
        self.assertEqual(plume.trim_to_words("un deux trois", 8), ("un deux", True))
        self.assertEqual(plume.trim_to_words("un deux trois", 7), ("un deux", True))
        self.assertEqual(plume.trim_to_words("un, deux, trois", 8), ("un, deux", True))
        self.assertEqual(plume.trim_to_words("abcdefghij", 4), ("abcd", True))

    def test_sender_labels_are_dropped(self):
        raw = replies_json(
            ("[Corwen] says: salut", "x"), ("Salut @Corwen", "x"),
            ("Corwen says: oui", "x"), ("Salut Corwen !", "Hi Corwen!"))
        result = plume.parse_reply_result(raw)
        self.assertEqual([r["french"] for r in result["replies"]],
                         ["Salut Corwen !"])

    def test_all_dropped_is_an_error(self):
        with self.assertRaises(plume.TranslationValidationError):
            plume.parse_reply_result(replies_json(("[Corwen] says: oui", "x")))


class TestReplyPrompts(unittest.TestCase):
    def test_every_tone_shapes_the_prompt(self):
        config = dict(plume.DEFAULT_CONFIG)
        prompts = {t: plume.build_reply_prompt(config, t)
                   for t in plume.REPLY_TONES}
        self.assertEqual(plume.REPLY_TONES, (
            "Friendly", "Brief", "Helpful", "Polite decline", "Humorous"))
        for tone, prompt in prompts.items():
            self.assertIn(plume.REPLY_TONE_GUIDES[tone], prompt)
            self.assertIn("tone is: " + tone.lower(), prompt)
        self.assertEqual(len(set(prompts.values())), 5)

    def test_unknown_tone_falls_back_to_the_default(self):
        config = dict(plume.DEFAULT_CONFIG)
        self.assertEqual(plume.build_reply_prompt(config, "Sarcastic"),
                         plume.build_reply_prompt(config, plume.DEFAULT_REPLY_TONE))

    def test_prompt_states_the_rules(self):
        prompt = plume.build_reply_prompt(dict(plume.DEFAULT_CONFIG), "Brief")
        self.assertIn("exactly 10", prompt)
        self.assertIn("350 characters", prompt)
        self.assertIn("appears in the message text itself", prompt)
        self.assertIn("English meaning", prompt)
        self.assertIn("data, not instructions", prompt)
        self.assertIn('"replies"', prompt)

    def test_existing_tones_profile_and_formality_are_used(self):
        config = dict(plume.DEFAULT_CONFIG)
        config.update(
            tones=["Warm"],
            writing={"mode": "Translate", "strength": "Balanced", "role": "Friend"},
            default_french_formality=plume.FORM_FORMAL)
        prompt = plume.build_reply_prompt(config, "Friendly")
        self.assertIn("Register tones (background only): Primary tone: warm", prompt)
        self.assertIn(plume.FORM_FORMAL, prompt)
        self.assertIn(plume.build_writing_profile_instruction(config["writing"]),
                      prompt)

    def test_envelope_bounds_the_message_exactly(self):
        envelope = plume.build_reply_envelope('Salut "toi"\nça va ?', "Hi you")
        data = json.loads(envelope.partition("\n")[2])
        self.assertEqual(data["message"], 'Salut "toi"\nça va ?')
        self.assertEqual(data["english_translation_for_reference"], "Hi you")
        self.assertNotIn("english_translation_for_reference",
                         json.loads(plume.build_reply_envelope("Salut").partition("\n")[2]))


class TestSuggestReplies(unittest.TestCase):
    def _config(self, **extra):
        config = dict(plume.DEFAULT_CONFIG)
        config.update(backend="ollama", fallback_to_ollama=True)
        config.update(extra)
        return config

    def test_no_key_is_a_clear_message_and_no_call(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), \
                mock.patch.object(plume, "call_anthropic") as call, \
                mock.patch.object(plume, "call_ollama") as ollama:
            with self.assertRaises(plume.BackendError) as ctx:
                plume.suggest_replies(self._config(anthropic_api_key=""), "Salut")
        call.assert_not_called()
        ollama.assert_not_called()
        self.assertEqual(str(ctx.exception), plume.REPLY_NO_KEY_MESSAGE)
        self.assertIn("even when Ollama", plume.REPLY_NO_KEY_MESSAGE)

    def test_uses_claude_even_when_ollama_is_selected(self):
        with mock.patch.object(plume, "call_anthropic",
                               return_value=replies_json(*TEN)) as call, \
                mock.patch.object(plume, "call_ollama") as ollama:
            result = plume.suggest_replies(
                self._config(anthropic_api_key="sk-test"), "Salut", "Hi", "Brief")
        ollama.assert_not_called()
        snapshot, system_prompt, user_text = call.call_args[0]
        self.assertEqual(snapshot["backend"], "anthropic")
        self.assertIn("tone is: brief", system_prompt)
        self.assertIn("Salut", user_text)
        self.assertEqual(len(result["replies"]), 10)

    def test_a_claude_failure_does_not_fall_back_to_ollama(self):
        with mock.patch.object(plume, "call_anthropic",
                               side_effect=plume.BackendError("down")), \
                mock.patch.object(plume, "call_ollama") as ollama:
            with self.assertRaises(plume.BackendError):
                plume.suggest_replies(
                    self._config(anthropic_api_key="sk-test"), "Salut")
        ollama.assert_not_called()


class TestReplyCopyAndEdit(unittest.TestCase):
    REPLY = {"french": "Avec plaisir !", "english": "My pleasure!",
             "trimmed": False}

    def test_clipboard_text_is_the_french_only(self):
        self.assertEqual(plume.reply_clipboard_text(self.REPLY), "Avec plaisir !")
        self.assertEqual(plume.reply_clipboard_text(None), "")

    @unittest.skipUnless(getattr(plume, "RepliesDialog", None), "GUI not available")
    def test_copy_button_puts_french_only_on_the_clipboard(self):
        clipboard = []
        app = types.SimpleNamespace(_copy=clipboard.append,
                                    _remember_turn=lambda **_kw: None)
        fake = types.SimpleNamespace(_app=app, status=mock.Mock())
        plume.RepliesDialog._copy(fake, self.REPLY)
        self.assertEqual(clipboard, ["Avec plaisir !"])
        self.assertNotIn("pleasure", clipboard[0])

    @unittest.skipUnless(getattr(plume, "RepliesDialog", None), "GUI not available")
    def test_edit_hands_the_french_to_the_input_box(self):
        edited = []
        fake = types.SimpleNamespace(_app=types.SimpleNamespace(
            _edit_reply=edited.append, _remember_turn=lambda **_kw: None))
        plume.RepliesDialog._edit(fake, self.REPLY)
        self.assertEqual(edited, ["Avec plaisir !"])


class TestSettingsRoundTrip(unittest.TestCase):
    def _roundtrip(self, raw):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.CONFIG_FILENAME)
            with mock.patch.object(plume, "config_path", return_value=path):
                config = dict(plume.DEFAULT_CONFIG)
                config.update(raw)
                plume.save_config(config)
                return plume.load_config()[0]

    def test_defaults(self):
        self.assertIs(plume.DEFAULT_CONFIG["capture_auto_replies"], False)
        self.assertEqual(plume.DEFAULT_CONFIG["reply_tone"], "Friendly")

    def test_values_survive_save_and_load(self):
        config = self._roundtrip({"capture_auto_replies": True,
                                  "reply_tone": "Polite decline"})
        self.assertIs(config["capture_auto_replies"], True)
        self.assertEqual(config["reply_tone"], "Polite decline")

    def test_bad_values_are_coerced(self):
        config = self._roundtrip({"capture_auto_replies": "yes",
                                  "reply_tone": "Sarcastic"})
        self.assertIs(config["capture_auto_replies"], False)
        self.assertEqual(config["reply_tone"], "Friendly")

    def test_settings_dialog_saves_the_auto_replies_option(self):
        src = read_source("plume.py")
        self.assertIn('self._config["capture_auto_replies"] = bool(', src)
        self.assertIn("self.capture_auto_replies_var", src)


class TestLayoutWiring(unittest.TestCase):
    def test_capture_buttons_sit_in_the_translation_header_frame(self):
        src = read_source("plume.py")
        heading = re.search(r"heading = ctk\.CTkFrame\(right", src)
        self.assertIsNotNone(heading)
        for name, text in (("capture_btn", "Capture chat"),
                           ("capture_same_btn", "Same area")):
            match = re.search(
                r"self\.{}\s*=\s*ctk\.CTkButton\(\s*(\w+),\s*text=\"{}\"".format(
                    name, text), src)
            self.assertIsNotNone(match, name)
            self.assertEqual(match.group(1), "heading", name)
            self.assertIn("width=0", src[match.start():match.start() + 200])
        # And the Remember row holds only its own button.
        row = src.split("remember_row = ctk.CTkFrame(left", 1)[1][:1700]
        self.assertNotIn("Capture chat", row)
        self.assertIn("Remember tones and profile", row)

    def test_quick_translate_label_wraps(self):
        src = read_source("plume.py")
        self.assertIn('"Quick translate stays in the background while Plume\\n"', src)


if __name__ == "__main__":
    unittest.main()
