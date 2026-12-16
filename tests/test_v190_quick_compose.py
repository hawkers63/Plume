# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.90: Quick-compose bar and Phrasebook follow-ups.

The optional Quick-compose hotkey, English to ESO French in one Claude call,
+ Phrasebook saving straight into a named book, the 350-character Phrasebook
entry limit, the build spec's pystray check and hotkey warnings that name
their setting.

Headless: no Tk window, screen, network or Tesseract. Invented names only.
"""
import json
import os
import pathlib
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "plume.py").read_text(encoding="utf-8")
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")


def _reply(french="Deux minutes, mon sac est plein :)",
           english="Give me two minutes, my bag is full."):
    return json.dumps({"french": french, "english": english})


# --- Config and chord rules --------------------------------------------------

class TestComposeChord(unittest.TestCase):
    def test_blank_by_default_and_for_junk(self):
        self.assertEqual(plume.DEFAULT_CONFIG["quick_compose_hotkey_chord"], "")
        for value in ("", None, 5, "Ctrl+K", "Alt+Shift+K", "Ctrl+Shift+1"):
            self.assertEqual(plume.coerce_quick_compose_chord(value), "", value)

    def test_picker_rules_match_the_watch_hotkey(self):
        self.assertEqual(plume.coerce_quick_compose_chord("ctrl+shift+k"),
                         "Ctrl+Shift+K")
        for letter in "OPRTZ":
            self.assertEqual(
                plume.coerce_quick_compose_chord("Ctrl+Shift+" + letter), "",
                letter)
        self.assertEqual(
            [c for c in plume.WATCH_HOTKEY_CHOICES if c != plume.WATCH_HOTKEY_OFF_LABEL],
            [c for c in plume.WATCH_HOTKEY_CHOICES[1:]])
        for choice in plume.WATCH_HOTKEY_CHOICES[1:]:
            self.assertEqual(plume.coerce_quick_compose_chord(choice), choice)

    def test_conflicts_with_capture_and_watch_chords(self):
        clash = plume.quick_compose_chord_conflict
        self.assertEqual(clash("", True, "Ctrl+Shift+O", ""), "")
        self.assertIn("Capture", clash("Ctrl+Shift+K", True, "Ctrl+Shift+K", ""))
        # A disabled Capture hotkey does not reserve its chord.
        self.assertEqual(clash("Ctrl+Shift+K", False, "Ctrl+Shift+K", ""), "")
        self.assertIn("Watch", clash("Ctrl+Shift+K", False, "Ctrl+Shift+O",
                                     "Ctrl+Shift+K"))
        self.assertEqual(clash("Ctrl+Shift+K", True, "Ctrl+Shift+O",
                               "Ctrl+Shift+L"), "")


class TestConfigV190(unittest.TestCase):
    def _load(self, raw):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.CONFIG_FILENAME)
            with mock.patch.object(plume, "config_path", return_value=path):
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(raw, fh)
                return plume.load_config()[0]

    def test_defaults_and_example_agree(self):
        example = json.loads(
            (ROOT / "plume_config.example.json").read_text(encoding="utf-8"))
        for key in ("quick_compose_hotkey_chord", "phrasebook_save_book"):
            self.assertEqual(example[key], plume.DEFAULT_CONFIG[key], key)
        self.assertEqual(plume.DEFAULT_CONFIG["phrasebook_save_book"], "ESO chat")

    def test_old_config_keeps_working(self):
        config = self._load({"backend": "anthropic"})
        self.assertEqual(config["quick_compose_hotkey_chord"], "")
        self.assertEqual(config["phrasebook_save_book"], "ESO chat")

    def test_values_are_validated_on_load(self):
        config = self._load({"quick_compose_hotkey_chord": "Ctrl+Shift+T",
                             "phrasebook_save_book": ["x"]})
        self.assertEqual(config["quick_compose_hotkey_chord"], "")
        self.assertEqual(config["phrasebook_save_book"], "ESO chat")
        config = self._load({"quick_compose_hotkey_chord": "ctrl+shift+k",
                             "phrasebook_save_book": "  Guild   chat "})
        self.assertEqual(config["quick_compose_hotkey_chord"], "Ctrl+Shift+K")
        self.assertEqual(config["phrasebook_save_book"], "Guild chat")

    def test_clashing_chord_is_cleared_on_load(self):
        config = self._load({"quick_compose_hotkey_chord": "Ctrl+Shift+K",
                             "capture_watch_hotkey_chord": "Ctrl+Shift+K"})
        self.assertEqual(config["quick_compose_hotkey_chord"], "")
        self.assertEqual(config["capture_watch_hotkey_chord"], "Ctrl+Shift+K")
        config = self._load({"quick_compose_hotkey_chord": "Ctrl+Shift+K",
                             "capture_hotkey": True,
                             "capture_hotkey_chord": "Ctrl+Shift+K"})
        self.assertEqual(config["quick_compose_hotkey_chord"], "")

    def test_book_name_coercion(self):
        coerce = plume.coerce_phrasebook_save_book
        self.assertEqual(coerce(""), "ESO chat")
        self.assertEqual(coerce(None), "ESO chat")
        self.assertEqual(coerce(plume.PHRASEBOOK_UNSAVED), "ESO chat")
        self.assertEqual(len(coerce("x" * 200)), plume.PHRASEBOOK_NAME_MAX)

    def test_thread_memory_stays_on_by_default(self):
        self.assertIs(plume.DEFAULT_CONFIG["thread_memory"], True)
        self.assertIs(self._load({})["thread_memory"], True)

    def test_app_version(self):
        version = tuple(int(p) for p in plume.APP_VERSION.split("."))
        self.assertGreaterEqual(version, (1, 90))


# --- Prompt, envelope and result ---------------------------------------------

class TestComposePrompt(unittest.TestCase):
    def test_prompt_carries_tone_style_limit_and_ascii_rule(self):
        snapshot = dict(plume.DEFAULT_CONFIG, reply_instruction="Keep it breezy")
        prompt = plume.build_quick_compose_prompt(snapshot, "Brief")
        self.assertIn("reply tone: brief", prompt.lower())
        self.assertIn("350", prompt)
        self.assertIn("Keep it breezy", prompt)
        self.assertIn("ASCII", prompt)
        self.assertIn("emoji", prompt)
        self.assertIn('"french"', prompt)
        self.assertNotIn("recent_conversation", prompt)

    def test_thread_clause_only_when_there_is_a_thread(self):
        thread = [{"from": "them", "text": "Tu viens ?"}]
        with_thread = plume.build_quick_compose_prompt(
            dict(plume.DEFAULT_CONFIG, _thread=thread))
        without = plume.build_quick_compose_prompt(dict(plume.DEFAULT_CONFIG))
        self.assertGreater(len(with_thread), len(without))

    def test_envelope_is_bounded_json(self):
        thread = [{"from": "them", "text": "Tu viens ?"}]
        text = plume.build_quick_compose_envelope('Say "hi"\n', thread)
        payload = json.loads(text.split("\n", 1)[1])
        self.assertEqual(payload["english"], 'Say "hi"\n')
        self.assertEqual(payload["recent_conversation"], thread)
        plain = plume.build_quick_compose_envelope("Hello")
        self.assertNotIn("recent_conversation", plain)


class TestComposeResult(unittest.TestCase):
    def test_good_result(self):
        result = plume.parse_quick_compose_result(_reply())
        self.assertEqual(result["french"], "Deux minutes, mon sac est plein :)")
        self.assertEqual(result["english"], "Give me two minutes, my bag is full.")
        self.assertFalse(result["trimmed"])

    def test_code_fence_one_line_and_ascii_emoticons(self):
        raw = "```json\n" + _reply("Salut\n☺  à tous", "Hi all") + "\n```"
        result = plume.parse_quick_compose_result(raw)
        self.assertNotIn("\n", result["french"])
        self.assertTrue(result["french"].isascii() or "à" in result["french"])
        self.assertNotIn("☺", result["french"])

    def test_long_reply_is_cut_to_the_eso_limit_at_a_word(self):
        long_french = " ".join(["mot{}".format(i) for i in range(120)])
        result = plume.parse_quick_compose_result(_reply(long_french))
        self.assertTrue(result["trimmed"])
        self.assertLessEqual(len(result["french"]), plume.ESO_CHAT_MAX_CHARS)

    def test_bad_results_raise_without_echoing_chat(self):
        for raw in ("", "not json", "[]", json.dumps({"french": "x"}),
                    json.dumps({"french": "", "english": "x"}),
                    _reply("[Mira] says: Salut", "Hi")):
            with self.assertRaises(plume.TranslationValidationError):
                plume.parse_quick_compose_result(raw)


class TestQuickComposeCall(unittest.TestCase):
    def test_no_key_raises_and_makes_no_call(self):
        snapshot = dict(plume.DEFAULT_CONFIG, anthropic_api_key="")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), \
                mock.patch.object(plume, "call_anthropic") as call:
            with self.assertRaises(plume.BackendError) as ctx:
                plume.quick_compose(snapshot, "Hello")
        self.assertIn("clipboard", str(ctx.exception))
        call.assert_not_called()

    def test_one_claude_call_pinned_to_claude(self):
        snapshot = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test",
                        backend="ollama", fallback_to_ollama=True,
                        _thread=[{"from": "them", "text": "Tu viens ?"}])
        with mock.patch.object(plume, "call_anthropic",
                               return_value=_reply()) as call:
            result = plume.quick_compose(snapshot, "  Give me two minutes ")
        call.assert_called_once()
        pinned, system, envelope = call.call_args[0]
        self.assertEqual(pinned["backend"], "anthropic")
        self.assertFalse(pinned["fallback_to_ollama"])
        self.assertIn("Give me two minutes", envelope)
        self.assertIn("Tu viens ?", envelope)
        self.assertEqual(result["french"], "Deux minutes, mon sac est plein :)")

    def test_empty_and_oversized_input_never_call_claude(self):
        snapshot = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test")
        with mock.patch.object(plume, "call_anthropic") as call:
            for text in ("", "   \n", "x" * (plume.QUICK_COMPOSE_MAX_INPUT_CHARS + 1)):
                with self.assertRaises(plume.TranslationValidationError):
                    plume.quick_compose(snapshot, text)
        call.assert_not_called()


# --- Phrasebook: named book and 350-character entries -------------------------

class TestPhrasebookLimit(unittest.TestCase):
    def test_limit_is_350(self):
        self.assertEqual(plume.PHRASEBOOK_MAX_SOURCE_CHARS, 350)
        self.assertEqual(plume.PHRASEBOOK_MAX_NOTE_CHARS, 350)
        ok = plume.normalise_phrasebook_entry("a" * 350, "b" * 350)
        self.assertEqual(len(ok["source"]), 350)
        self.assertIsNone(plume.normalise_phrasebook_entry("a" * 351, ""))
        self.assertIsNone(plume.normalise_phrasebook_entry("a", "b" * 351))

    def test_older_books_still_load(self):
        old = [{"id": "abc", "name": "Old book",
                "entries": [{"source": "Salut !", "note": "Hi!"},
                            {"source": "x" * 80, "note": "y" * 80}]}]
        books = plume.normalise_phrasebooks(old)
        self.assertEqual(books[0]["id"], "abc")
        self.assertEqual(len(books[0]["entries"]), 2)

    def test_long_entry_survives_save_and_reload(self):
        french = ("Salut " * 58).strip()[:350]
        english = ("Hello " * 58).strip()[:350]
        entries, shortened = plume.phrasebook_entries_from_chat(
            "", "", french, english)
        self.assertFalse(shortened)
        saved = plume.save_to_named_phrasebook([], "ESO chat", entries)
        books = saved[0]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.CONFIG_FILENAME)
            with mock.patch.object(plume, "config_path", return_value=path):
                plume.save_config(dict(plume.DEFAULT_CONFIG, phrasebooks=books))
                loaded = plume.load_config()[0]
        row = loaded["phrasebooks"][0]["entries"][0]
        self.assertEqual(row, {"source": french, "note": english})

    def test_exports_keep_long_entries_whole_on_one_line(self):
        entries = [{"source": "s" * 350, "note": "n" * 350}]
        tsv = plume.export_phrasebook_to_tsv(entries)
        self.assertEqual(tsv, "{}\t{}".format("s" * 350, "n" * 350))
        self.assertEqual(len(tsv.splitlines()), 1)
        md = plume.export_phrasebook_to_markdown(entries)
        self.assertIn("s" * 350, md)
        self.assertIn("n" * 350, md)

    def test_entries_over_the_limit_are_shortened_at_a_word(self):
        entries, shortened = plume.phrasebook_entries_from_chat(
            "", "", "mot " * 150, "word " * 150)
        self.assertTrue(shortened)
        self.assertLessEqual(len(entries[0]["source"]), 350)
        self.assertTrue(entries[0]["source"].endswith("…"))

    @GUI
    def test_dialog_wraps_long_lines(self):
        start = SRC.index("class PhrasebookDialog")
        body = SRC[start:SRC.index("class GlossaryDialog", start)]
        self.assertIn("wraplength=310", body)
        self.assertIn("PHRASEBOOK_MAX_SOURCE_CHARS", body)


class TestNamedBook(unittest.TestCase):
    ENTRIES = [{"source": "Salut !", "note": "Hi!"}]

    def test_created_when_missing(self):
        books, book, added, dupes, full = plume.save_to_named_phrasebook(
            [], "ESO chat", self.ENTRIES)
        self.assertEqual((added, dupes, full), (1, 0, 0))
        self.assertEqual(books, [book])
        self.assertEqual(book["name"], "ESO chat")
        self.assertTrue(book["id"])

    def test_existing_book_is_extended_without_touching_the_input(self):
        existing = [{"id": "k1", "name": "Eso Chat",
                     "entries": [{"source": "Oui", "note": "Yes"}]}]
        books, book, added, dupes, _ = plume.save_to_named_phrasebook(
            existing, "ESO chat", self.ENTRIES + [{"source": "oui", "note": ""}])
        self.assertEqual((added, dupes), (1, 1))
        self.assertEqual(book["id"], "k1")
        self.assertEqual(len(existing[0]["entries"]), 1)
        self.assertEqual(len(books), 1)

    def test_full_set_of_books_gives_none(self):
        books = [{"id": str(i), "name": "Book {}".format(i), "entries": []}
                 for i in range(plume.MAX_PHRASEBOOKS)]
        self.assertIsNone(plume.save_to_named_phrasebook(
            books, "ESO chat", self.ENTRIES))

    def test_save_message_names_the_book(self):
        self.assertEqual(
            plume.phrasebook_save_message(2, 0, 0, False, book="ESO chat"),
            "Saved 2 to Phrasebook “ESO chat”.")
        self.assertEqual(plume.phrasebook_save_message(1, 0, 0, True),
                         "Saved 1 to Phrasebook (shortened).")


# --- Hotkeys -----------------------------------------------------------------

class TestHotkeyWarnings(unittest.TestCase):
    def test_message_names_the_setting(self):
        self.assertEqual(
            plume.hotkey_in_use_message("Watch toggle hotkey",
                                        "Ctrl+Shift+Q", True),
            "Watch toggle hotkey Ctrl+Shift+Q is already in use by another "
            "application. Choose another in Settings.")
        self.assertIn("Turn it off in Settings",
                      plume.hotkey_in_use_message("Restore hotkey", "Ctrl+Shift+P"))
        self.assertTrue(plume.hotkey_in_use_message("", "Ctrl+Shift+K")
                        .startswith("Ctrl+Shift+K is already in use"))

    def test_every_hotkey_class_has_a_setting_name(self):
        names = {
            plume.RestoreHotkey(): "Restore hotkey",
            plume.QuickTranslateHotkey(): "Quick translate hotkey",
            plume.CaptureHotkey(): "Capture chat hotkey",
            plume.WatchHotkey("Ctrl+Shift+Q"): "Watch toggle hotkey",
            plume.QuickComposeHotkey("Ctrl+Shift+K"): "Quick compose hotkey",
        }
        for hotkey, name in names.items():
            self.assertEqual(hotkey.setting_name, name)
        ids = [h.hotkey_id for h in names]
        self.assertEqual(len(ids), len(set(ids)))
        classes = [h.window_class for h in names]
        self.assertEqual(len(classes), len(set(classes)))

    def test_failed_registration_reports_the_named_setting(self):
        # The only text a failed RegisterHotKey can produce comes from the
        # shared helper, fed by the instance's own name and chord.
        self.assertIn("hotkey_in_use_message(", SRC)
        start = SRC.index("if not user32.RegisterHotKey(")
        self.assertIn("self.setting_name", SRC[start:start + 400])

    def test_blank_compose_chord_never_starts(self):
        hotkey = plume.QuickComposeHotkey("")
        self.assertEqual(hotkey.chord, "")
        self.assertEqual(hotkey.start(), "")
        self.assertEqual(plume.QuickComposeHotkey("Ctrl+Shift+Z").chord, "")

    @GUI
    def test_compose_sync_clears_a_clashing_chord_with_a_named_advisory(self):
        app = types.SimpleNamespace(
            config_data={"quick_compose_hotkey_chord": "Ctrl+Shift+K",
                         "capture_hotkey": False,
                         "capture_watch_hotkey_chord": "Ctrl+Shift+K"},
            _compose_hotkey=plume.QuickComposeHotkey("Ctrl+Shift+K"),
            advisory=mock.Mock())
        plume.PlumeApp._sync_quick_compose_hotkey(app)
        self.assertEqual(app.config_data["quick_compose_hotkey_chord"], "")
        text = app.advisory.configure.call_args.kwargs["text"]
        self.assertTrue(text.startswith("Quick compose hotkey Ctrl+Shift+K"))
        self.assertIn("Choose another in Settings.", text)

    @GUI
    def test_compose_sync_reports_a_taken_chord(self):
        hotkey = mock.Mock(chord="Ctrl+Shift+K")
        hotkey.start.return_value = plume.hotkey_in_use_message(
            "Quick compose hotkey", "Ctrl+Shift+K", True)
        app = types.SimpleNamespace(
            config_data={"quick_compose_hotkey_chord": "Ctrl+Shift+K"},
            _compose_hotkey=hotkey, advisory=mock.Mock())
        plume.PlumeApp._sync_quick_compose_hotkey(app)
        self.assertEqual(app.config_data["quick_compose_hotkey_chord"], "")
        self.assertIn("Quick compose hotkey Ctrl+Shift+K is already in use",
                      app.advisory.configure.call_args.kwargs["text"])

    def test_app_wiring(self):
        self.assertIn("self._compose_hotkey.fired.is_set()", SRC)
        self.assertIn("self._compose_hotkey.stop()", SRC)
        self.assertIn('MenuItem("Quick compose", self._tray_quick_compose)', SRC)
        self.assertEqual(
            SRC.count("self._sync_quick_compose_hotkey()"), 2)


# --- Foreground helpers ------------------------------------------------------

class TestForegroundHelpers(unittest.TestCase):
    def test_safe_with_no_window(self):
        self.assertFalse(plume.set_foreground_window(0))
        self.assertIsNone(plume.window_centre(0))
        self.assertEqual(plume.top_level_hwnd(0), 0)

    def test_gone_window_is_refused(self):
        lib = mock.Mock()
        lib.IsWindow.return_value = 0
        with mock.patch.object(plume, "_foreground_user32", return_value=lib):
            self.assertFalse(plume.set_foreground_window(1234))
        lib.SetForegroundWindow.assert_not_called()

    def test_plain_success_needs_no_thread_attach(self):
        lib = mock.Mock()
        lib.IsWindow.return_value = 1
        lib.IsIconic.return_value = 0
        lib.GetForegroundWindow.return_value = 1234
        with mock.patch.object(plume, "_foreground_user32", return_value=lib):
            self.assertTrue(plume.set_foreground_window(1234))
        lib.AttachThreadInput.assert_not_called()

    def test_never_raises(self):
        lib = mock.Mock()
        lib.IsWindow.side_effect = OSError("boom")
        with mock.patch.object(plume, "_foreground_user32", return_value=lib):
            self.assertFalse(plume.set_foreground_window(1234))


# --- The app's Quick-compose flow ---------------------------------------------

@GUI
class TestComposeFlow(unittest.TestCase):
    def _app(self, **config):
        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test",
                   privacy_ack=True, thread_memory=True)
        cfg.update(config)
        bar = mock.Mock()
        app = types.SimpleNamespace(
            config_data=cfg, _compose_bar=bar, _compose_previous=4321,
            _compose_id=1, _compose_cancel=threading.Event(),
            _thread=plume.ConversationThread(), _watch_last_copied_reply="",
            _copy=mock.Mock(), _show_quick_reply_banner=mock.Mock(),
            _dismiss_quick_reply_banner=mock.Mock(),
            _show_window=mock.Mock(), _claude_privacy_ok=mock.Mock(),
            _capture_area=lambda: None, _current_tones=lambda: [],
            _current_writing_profile=lambda: {},
            _capture_post=lambda fn: fn(),
        )
        for name in ("_compose_close", "_compose_cancel_bar",
                     "_compose_delivered", "_compose_submit",
                     "_open_quick_compose", "_thread_context"):
            setattr(app, name, types.MethodType(getattr(plume.PlumeApp, name), app))
        return app, bar

    def test_success_copies_remembers_closes_restores_and_confirms(self):
        app, bar = self._app()
        data = plume.parse_quick_compose_result(_reply())
        with mock.patch.object(plume, "set_foreground_window") as restore:
            app._compose_delivered(1, ("ok", data))
        app._copy.assert_called_once_with("Deux minutes, mon sac est plein :)")
        self.assertEqual(app._watch_last_copied_reply,
                         "Deux minutes, mon sac est plein :)")
        self.assertEqual(app._thread.context(app.config_data),
                         [{"from": "you", "text": "Deux minutes, mon sac est plein :)"}])
        bar.close.assert_called_once()
        restore.assert_called_once_with(4321)
        self.assertIsNone(app._compose_bar)
        header = app._show_quick_reply_banner.call_args.args[0]
        kwargs = app._show_quick_reply_banner.call_args.kwargs
        self.assertEqual(header, plume.QUICK_COMPOSE_HEADER)
        self.assertEqual(kwargs["reply_french"], "Deux minutes, mon sac est plein :)")
        self.assertEqual(kwargs["reply_english"], "Give me two minutes, my bag is full.")
        self.assertEqual(len(kwargs["choices"]), 1)
        self.assertEqual(kwargs["warning"], "")

    def test_two_sent_messages_are_both_kept_in_the_thread(self):
        app, _ = self._app()
        for text in ("Premier", "Second"):
            app._compose_bar = mock.Mock()
            with mock.patch.object(plume, "set_foreground_window"):
                app._compose_delivered(1, ("ok", plume.parse_quick_compose_result(
                    _reply(text, "x"))))
        self.assertEqual([l["text"] for l in app._thread.context(app.config_data)],
                         ["Premier", "Second"])

    def test_failure_leaves_the_clipboard_alone_and_shows_a_notice(self):
        app, bar = self._app()
        with mock.patch.object(plume, "set_foreground_window") as restore:
            app._compose_delivered(1, ("error", "The request timed out."))
        app._copy.assert_not_called()
        self.assertEqual(app._watch_last_copied_reply, "")
        self.assertEqual(len(app._thread), 0)
        bar.close.assert_called_once()
        restore.assert_called_once_with(4321)
        kwargs = app._show_quick_reply_banner.call_args.kwargs
        self.assertIn("The request timed out.", kwargs["body_text"])
        self.assertIn("clipboard was not changed", kwargs["body_text"])

    def test_cancelled_result_is_dropped(self):
        app, bar = self._app()
        app._compose_cancel_bar(True)  # Esc while Claude is working
        app._compose_delivered(1, ("ok", plume.parse_quick_compose_result(_reply())))
        app._copy.assert_not_called()
        app._show_quick_reply_banner.assert_not_called()
        self.assertTrue(app._compose_cancel.is_set())

    def test_escape_restores_focus_and_click_away_does_not(self):
        app, bar = self._app()
        with mock.patch.object(plume, "set_foreground_window") as restore:
            app._compose_cancel_bar(True)
        restore.assert_called_once_with(4321)
        bar.close.assert_called_once()
        app, bar = self._app()
        with mock.patch.object(plume, "set_foreground_window") as restore:
            app._compose_cancel_bar(False)
        restore.assert_not_called()
        bar.close.assert_called_once()

    def test_no_previous_window_means_no_restore_call(self):
        app, _ = self._app()
        app._compose_previous = 0
        with mock.patch.object(plume, "set_foreground_window") as restore:
            app._compose_close(True)
        restore.assert_not_called()

    def test_submit_runs_one_claude_call_off_the_tk_thread(self):
        app, bar = self._app(reply_tone="Brief",
                             reply_instruction="Keep it breezy")
        app._thread.note(app.config_data, incoming="Tu viens ?")
        seen = {}

        def fake(snapshot, text, tone):
            seen.update(snapshot=snapshot, text=text, tone=tone,
                        thread=threading.current_thread())
            return plume.parse_quick_compose_result(_reply())

        with mock.patch.object(plume, "quick_compose", side_effect=fake), \
                mock.patch.object(plume, "set_foreground_window"):
            app._compose_submit("Give me two minutes")
            for thread in threading.enumerate():
                if thread is not threading.current_thread() and thread.daemon:
                    thread.join(2)
        bar.set_busy.assert_called_once()
        self.assertEqual(seen["text"], "Give me two minutes")
        self.assertEqual(seen["tone"], "Brief")
        self.assertEqual(seen["snapshot"]["backend"], "anthropic")
        self.assertEqual(seen["snapshot"]["_thread"],
                         [{"from": "them", "text": "Tu viens ?"}])
        self.assertIsNot(seen["thread"], threading.main_thread())
        app._copy.assert_called_once()

    def test_memory_off_or_no_privacy_ack_sends_no_thread(self):
        for extra in ({"thread_memory": False}, {"privacy_ack": False}):
            app, _ = self._app(**extra)
            self.assertEqual(app._thread_context(""), [])

    def test_open_without_privacy_ack_shows_a_notice_and_no_bar(self):
        app, _ = self._app(privacy_ack=False)
        app._compose_bar = None
        with mock.patch.object(plume, "QuickComposeBar") as bar_cls:
            app._open_quick_compose()
        bar_cls.assert_not_called()
        self.assertEqual(app._show_quick_reply_banner.call_args.args[0],
                         plume.QUICK_COMPOSE_PRIVACY_HEADER)
        app._copy.assert_not_called()

    def test_open_without_a_key_shows_a_notice_and_no_bar(self):
        app, _ = self._app(anthropic_api_key="")
        app._compose_bar = None
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), \
                mock.patch.object(plume, "QuickComposeBar") as bar_cls:
            app._open_quick_compose()
        bar_cls.assert_not_called()
        kwargs = app._show_quick_reply_banner.call_args.kwargs
        self.assertIn("clipboard", kwargs["body_text"])

    def test_open_records_the_foreground_window_first(self):
        app, _ = self._app()
        app._compose_bar = None
        order = []
        with mock.patch.object(plume, "get_foreground_window",
                               side_effect=lambda: order.append("fg") or 777), \
                mock.patch.object(plume, "window_centre", return_value=(10, 20)), \
                mock.patch.object(
                    plume, "QuickComposeBar",
                    side_effect=lambda *a, **k: order.append("bar") or mock.Mock()):
            app._open_quick_compose()
        self.assertEqual(order, ["fg", "bar"])
        self.assertEqual(app._compose_previous, 777)

    def test_hotkey_again_refocuses_the_open_bar(self):
        app, bar = self._app()
        bar.winfo_exists.return_value = True
        with mock.patch.object(plume, "QuickComposeBar") as bar_cls:
            app._open_quick_compose()
        bar.refocus.assert_called_once()
        bar_cls.assert_not_called()


@GUI
class TestPhrasebookSaveFromBanner(unittest.TestCase):
    def _app(self, books=None, **config):
        cfg = dict(plume.DEFAULT_CONFIG, phrasebooks=books or [], **config)
        app = types.SimpleNamespace(
            config_data=cfg, _phrasebook_entries=[], _phrasebook_dialog=None,
            _refresh_phrasebook_dialog=mock.Mock())
        app._save = types.MethodType(plume.PlumeApp._save_chat_to_phrasebook, app)
        return app

    REPLY = {"french": "Deux minutes, mon sac est plein :)",
             "english": "Give me two minutes, my bag is full."}

    def test_saves_into_the_named_book_and_keeps_the_working_list_clear(self):
        app = self._app(phrasebook_save_book="Guild chat")
        with mock.patch.object(plume, "save_config") as save:
            note = app._save("", "", self.REPLY)
        self.assertEqual(note, "Saved 1 to Phrasebook “Guild chat”.")
        save.assert_called_once()
        self.assertEqual(save.call_args.args[0]["phrasebooks"][0]["name"],
                         "Guild chat")
        self.assertEqual(app._phrasebook_entries, [])
        app._refresh_phrasebook_dialog.assert_called_once()

    def test_failed_write_changes_nothing(self):
        app = self._app()
        with mock.patch.object(plume, "save_config",
                               side_effect=plume.ConfigError("no")):
            note = app._save("", "", self.REPLY)
        self.assertEqual(note, "Could not save to the Phrasebook.")
        self.assertEqual(app.config_data["phrasebooks"], [])

    def test_full_book_shelf_falls_back_to_the_working_list(self):
        books = [{"id": str(i), "name": "Book {}".format(i), "entries": []}
                 for i in range(plume.MAX_PHRASEBOOKS)]
        app = self._app(books=books)
        with mock.patch.object(plume, "save_config") as save:
            note = app._save("", "", self.REPLY)
        save.assert_not_called()
        self.assertEqual(len(app._phrasebook_entries), 1)
        self.assertIn("no room for a new book", note)

    def test_survives_clear(self):
        src = SRC[SRC.index("        def _clear(self"):]
        src = src[:src.index("        def _undo_clear")]
        self.assertNotIn("config_data[\"phrasebooks\"]", src)
        self.assertIn("_phrasebook_entries", src)


# --- Thread memory -------------------------------------------------------------

class TestThreadAppend(unittest.TestCase):
    def test_replace_reply_false_appends(self):
        config = dict(plume.DEFAULT_CONFIG, privacy_ack=True)
        thread = plume.ConversationThread()
        thread.note(config, reply="Un")
        thread.note(config, reply="Deux", replace_reply=False)
        self.assertEqual([l["text"] for l in thread.context(config)],
                         ["Un", "Deux"])
        thread.note(config, reply="Trois")  # default still replaces
        self.assertEqual([l["text"] for l in thread.context(config)],
                         ["Un", "Trois"])


# --- Build spec ----------------------------------------------------------------

class TestBuildSpec(unittest.TestCase):
    SPEC = (ROOT / "plume.spec").read_text(encoding="utf-8")

    def test_pystray_is_required_not_silently_skipped(self):
        self.assertIn("import pystray", self.SPEC)
        self.assertIn("raise SystemExit", self.SPEC)
        self.assertIn("except ImportError as exc", self.SPEC)
        self.assertNotRegex(self.SPEC, r"except ImportError:\s*\n\s*pass")

    def test_pystray_win32_is_a_hidden_import(self):
        line = next(l for l in self.SPEC.splitlines()
                    if l.startswith("hiddenimports"))
        for name in ("customtkinter", "pystray", "pystray._win32", "PIL"):
            self.assertIn('"{}"'.format(name), line)

    def test_spec_stops_with_a_clear_error_when_pystray_is_missing(self):
        # Run only the import guard, with pystray made unimportable.
        guard = self.SPEC[self.SPEC.index("try:\n    import pystray"):
                          self.SPEC.index("hiddenimports")]
        with mock.patch.dict(sys.modules, {"pystray": None}):
            with self.assertRaises(SystemExit) as ctx:
                exec(compile(guard, "plume.spec", "exec"), {})
        self.assertIn("pystray", str(ctx.exception))
        self.assertIn("pip install", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
