# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.92: zone chat reply flow.

Channel parsing from chat labels (OCR misreads included), the channel in the
banner header, a tolerant ignore-my-name match, channel guidance in the reply
prompts, the banner's Reply... hand-off to Quick compose with a "Replying to:"
strip, and a session-only tone pill.

Headless: no network or Tesseract. Invented names only.
"""
import json
import pathlib
import sys
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")


class TestParseChatLabel(unittest.TestCase):
    def test_each_channel(self):
        cases = {
            "[Brindle] zone: ": "zone", "[Brindle] groupe: ": "group",
            "[Brindle] group: ": "group", "[Brindle] guild: ": "guild",
            "[Brindle] guilde 2: ": "guild", "[Brindle] officer: ": "officer",
            "[Brindle] officier 3: ": "officer", "[Brindle] says: ": "say",
            "[Brindle] dit: ": "say", "[Brindle] yells: ": "yell",
            "[Brindle] crie: ": "yell",
        }
        for label, channel in cases.items():
            with self.subTest(label=label):
                got = plume.parse_chat_label(label)
                self.assertEqual((got.sender, got.channel), ("Brindle", channel))

    def test_ocr_misreads_of_zone(self):
        for word in ("once", "7onc", "z0ne", "one", "zonc", "Zone"):
            with self.subTest(word=word):
                got = plume.parse_chat_label("[Brindle] {}:".format(word))
                self.assertEqual(got.channel, "zone")
                self.assertEqual(got.sender, "Brindle")

    def test_zone_then_name_brackets(self):
        got = plume.parse_chat_label("[Zone] [Brindle]:")
        self.assertEqual((got.sender, got.channel), ("Brindle", "zone"))

    def test_spaced_name(self):
        got = plume.parse_chat_label("[Sir Brindle] guild 2:")
        self.assertEqual((got.sender, got.channel), ("Sir Brindle", "guild"))

    def test_name_only_has_no_channel(self):
        got = plume.parse_chat_label("[Brindle]:")
        self.assertEqual((got.sender, got.channel), ("Brindle", ""))

    def test_unknown_channel_word(self):
        self.assertEqual(plume.parse_chat_label("[Brindle] trade:").channel, "")

    def test_never_raises_on_junk(self):
        for junk in (None, 5, "", "   ", "[[[", "]]]", ":::", "x" * 500, b"ab"):
            with self.subTest(junk=repr(junk)[:20]):
                got = plume.parse_chat_label(junk)
                self.assertIsInstance(got, plume.ChatLabel)

    def test_raw_is_kept_trimmed(self):
        self.assertEqual(plume.parse_chat_label("  [A] zone:  ").raw, "[A] zone:")

    def test_chat_channel_of_uses_the_first_line(self):
        self.assertEqual(plume.chat_channel_of("[Brindle] zone: salut"), "zone")
        self.assertEqual(plume.chat_channel_of("[Brindle] 7onc: salut\nsuite"),
                         "zone")
        self.assertEqual(plume.chat_channel_of("[Brindle] says: salut"), "say")

    def test_chat_channel_of_unlabelled_or_junk(self):
        for text in ("Salut tout le monde", "", None, 3, "\n\n"):
            with self.subTest(text=text):
                self.assertEqual(plume.chat_channel_of(text), "")

    def test_ocr_poc_and_fallback_labels_agree(self):
        for text in ("[Brindle] zone: salut", "[Brindle] guilde: salut",
                     "[Brindle] says: salut"):
            label, _body = plume._split_one_sender_label(text)
            self.assertTrue(label, text)
            self.assertTrue(plume.chat_channel_of(text), text)


class TestBannerHeader(unittest.TestCase):
    def test_named_channels(self):
        for channel in ("zone", "group", "guild", "officer", "yell"):
            with self.subTest(channel=channel):
                header = plume.quick_reply_banner_header(channel)
                self.assertIn(channel, header)
                self.assertTrue(header.startswith("French "))
                self.assertIn("reply copied to clipboard", header)

    def test_zone_wording(self):
        self.assertEqual(plume.quick_reply_banner_header("zone"),
                         "French zone chat — reply copied to clipboard")

    def test_generic_for_say_unknown_and_junk(self):
        for value in ("say", "", "trade", None, 4, "   "):
            with self.subTest(value=value):
                self.assertEqual(plume.quick_reply_banner_header(value),
                                 plume.QUICK_REPLY_BANNER_HEADER)

    def test_case_and_spacing_tolerated(self):
        self.assertEqual(plume.quick_reply_banner_header(" Zone "),
                         plume.quick_reply_banner_header("zone"))


class TestIgnoreMyName(unittest.TestCase):
    def test_exact_name_still_matches(self):
        self.assertTrue(plume.sender_matches_ignore("[Thorvald] zone: ", "Thorvald"))

    def test_empty_inputs(self):
        self.assertFalse(plume.sender_matches_ignore("[Thorvald] zone: ", ""))
        self.assertFalse(plume.sender_matches_ignore("", "Thorvald"))
        self.assertFalse(plume.sender_matches_ignore(None, "Thorvald"))

    def test_confusable_misreads(self):
        for label in ("[Th0rvald] zone: ", "[Thorva1d] zone: ",
                      "[Thorvaid] zone: "):
            with self.subTest(label=label):
                self.assertTrue(plume.sender_matches_ignore(label, "Thorvald"))

    def test_rn_and_m(self):
        self.assertTrue(plume.sender_matches_ignore("[Marnie] zone: ", "Mamie"))
        self.assertTrue(plume.sender_matches_ignore("[Mamie] zone: ", "Marnie"))

    def test_five_letter_names_fold_only(self):
        self.assertTrue(plume.sender_matches_ignore("[Aldr1c] zone: ", "Aldric"))
        self.assertTrue(plume.sender_matches_ignore("[Br0ok] zone: ", "Brook"))

    def test_one_dropped_character_in_a_long_name(self):
        self.assertTrue(plume.sender_matches_ignore("[Thorvld] zone: ", "Thorvald"))
        self.assertTrue(plume.sender_matches_ignore("[Thorvaldd] zone: ", "Thorvald"))

    def test_short_names_need_no_fuzzy(self):
        self.assertFalse(plume.sender_matches_ignore("[Bom] zone: ", "Bob"))
        self.assertFalse(plume.sender_matches_ignore("[Aldo] zone: ", "Alda"))

    def test_similar_other_players_are_not_ignored(self):
        # A single changed letter in a 7+ letter name cannot be told from an
        # OCR slip (documented limit); two or more differences, any change in
        # a 5-6 letter name, and different lengths are never ignored.
        pairs = (("Aldrin", "Aldric"), ("Marcelle", "Marcelline"),
                 ("Mirabelle", "Marcelline"), ("Elowen", "Eliwen"),
                 ("Thorvald", "Thorwild"), ("Brindle", "Brandal"))
        for other, mine in pairs:
            with self.subTest(other=other, mine=mine):
                label = "[{}] zone: ".format(other)
                self.assertFalse(plume.sender_matches_ignore(label, mine))

    def test_name_in_the_message_does_not_count(self):
        # Only the label is compared, never the message body.
        self.assertFalse(plume.sender_matches_ignore("[Brindle] zone: ", "Thorvald"))

    def test_fuzzy_needs_a_parsed_sender(self):
        self.assertFalse(plume.sender_matches_ignore("zone: ", "Thorvald"))

    def test_unrelated_labels(self):
        for label in ("[Quillon] zone: ", "[Zephyrine] says: ", "[Obadiah] guild: "):
            self.assertFalse(plume.sender_matches_ignore(label, "Thorvald"))

    def test_fold_helper(self):
        for text, expected in (
                ("Th0rn!e", "thome"),  # 0/o and rn/m; other marks are dropped
                ("T-h o", "tho"),
                ("Cr1ck", "crlck"), ("Crick", "crlck"), ("Cr|ck", "crlck"),
                ("5avvy", "sawy")):
            with self.subTest(text=text):
                self.assertEqual(plume._fold_ocr_confusables(text), expected)

    def test_watch_selection_skips_own_misread_name_only(self):
        text = ("[Th0rvald] zone: salut tout le monde comment ca va\n"
                "[Zephyrine] zone: bonjour tout le monde je cherche un groupe")
        chosen = plume.select_new_watch_message(
            text, [], ignore_sender="Thorvald")
        self.assertIn("cherche un groupe", chosen[0])
        self.assertIn("Zephyrine", chosen[0])

    def test_watch_selection_keeps_a_similar_player(self):
        text = "[Thorwild] zone: bonjour tout le monde je cherche un groupe"
        chosen = plume.select_new_watch_message(
            text, [], ignore_sender="Thorvald")
        self.assertIn("Thorwild", chosen[0])


class TestChannelGuidance(unittest.TestCase):
    def cfg(self):
        return dict(plume.DEFAULT_CONFIG)

    def test_guidance_for_the_four_social_channels(self):
        for channel in ("zone", "group", "guild", "officer"):
            with self.subTest(channel=channel):
                self.assertTrue(plume.channel_prompt_guidance(channel))

    def test_no_guidance_for_say_yell_unknown(self):
        for channel in ("say", "yell", "", "trade", None, 7):
            with self.subTest(channel=channel):
                self.assertEqual(plume.channel_prompt_guidance(channel), "")

    def test_reply_prompt_carries_guidance(self):
        prompt = plume.build_quick_reply_prompt(self.cfg(), "Friendly", channel="zone")
        self.assertIn("Zone chat", prompt)

    def test_reply_prompt_unchanged_without_channel(self):
        base = plume.build_quick_reply_prompt(self.cfg(), "Friendly")
        self.assertEqual(base, plume.build_quick_reply_prompt(
            self.cfg(), "Friendly", channel=""))
        self.assertEqual(base, plume.build_quick_reply_prompt(
            self.cfg(), "Friendly", channel="say"))
        self.assertNotIn("Channel context", base)

    def test_guidance_sits_before_the_json_shape(self):
        prompt = plume.build_quick_reply_prompt(self.cfg(), "Brief", channel="guild")
        self.assertLess(prompt.index("Channel context"),
                        prompt.index("Return only one valid JSON"))

    def test_compose_prompt_carries_guidance(self):
        prompt = plume.build_quick_compose_prompt(self.cfg(), "Brief", channel="group")
        self.assertIn("Group chat", prompt)
        self.assertNotIn("Channel context",
                         plume.build_quick_compose_prompt(self.cfg(), "Brief"))

    def test_guidance_never_overrides_length_or_json_rules(self):
        for channel in ("zone", "group", "guild", "officer"):
            text = plume.channel_prompt_guidance(channel)
            self.assertNotIn("ignore", text.casefold())
            self.assertLess(len(text), 200)

    def test_suggest_quick_reply_derives_the_channel_from_the_label(self):
        seen = {}

        def fake(snapshot, system, user, *a, **k):
            seen["system"] = system
            return json.dumps({
                "incoming_english": "Hello", "gloss": [],
                "replies": [{"french": "Salut !", "english": "Hi!"}] * 3})

        cfg = dict(self.cfg(), anthropic_api_key="sk-test", privacy_ack=True)
        with mock.patch.object(plume, "call_anthropic", side_effect=fake):
            plume.suggest_quick_reply(cfg, "[Brindle] zone: Salut tout le monde")
        self.assertIn("Zone chat", seen["system"])
        with mock.patch.object(plume, "call_anthropic", side_effect=fake):
            plume.suggest_quick_reply(cfg, "[Brindle] says: Salut tout le monde")
        self.assertNotIn("Channel context", seen["system"])


class TestComposeEnvelopeAndStrip(unittest.TestCase):
    def test_envelope_without_context_is_unchanged(self):
        self.assertEqual(
            plume.build_quick_compose_envelope("Hello"),
            plume.build_quick_compose_envelope("Hello", replying_to=""))
        self.assertNotIn("replying_to", plume.build_quick_compose_envelope("Hello"))

    def test_envelope_adds_replying_to(self):
        env = plume.build_quick_compose_envelope(
            "Yes please", replying_to="Do you want to group up?")
        payload = json.loads(env.split("object:\n", 1)[1])
        self.assertEqual(payload["replying_to"], "Do you want to group up?")
        self.assertEqual(payload["english"], "Yes please")

    def test_envelope_collapses_whitespace_in_replying_to(self):
        env = plume.build_quick_compose_envelope("Yes", replying_to="a\n\nb   c")
        payload = json.loads(env.split("object:\n", 1)[1])
        self.assertNotIn("\n", payload["replying_to"])

    def test_envelope_stays_json_with_quotes(self):
        env = plume.build_quick_compose_envelope('He said "hi"', replying_to='"x"')
        json.loads(env.split("object:\n", 1)[1])

    def test_strip_wording(self):
        self.assertEqual(
            plume.format_compose_context_reminder("Anyone for a dungeon?", "zone"),
            "Replying (Zone) to: Anyone for a dungeon?")
        self.assertEqual(
            plume.format_compose_context_reminder("Anyone?"), "Replying to: Anyone?")

    def test_strip_is_capped_at_88_characters_of_text(self):
        strip = plume.format_compose_context_reminder("word " * 100, "", 88)
        self.assertLessEqual(len(strip), len("Replying to: ") + 88)

    def test_strip_empty_without_text(self):
        for text in ("", "   ", None, 4):
            self.assertEqual(plume.format_compose_context_reminder(text, "zone"), "")

    def test_strip_ignores_a_non_string_channel(self):
        self.assertEqual(plume.format_compose_context_reminder("Hi", 5),
                         "Replying to: Hi")

    def test_quick_compose_passes_context_and_channel(self):
        seen = {}

        def fake(snapshot, system, user, *a, **k):
            seen.update(system=system, user=user)
            return json.dumps({"french": "Oui, avec plaisir !", "english": "Yes!"})

        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test", privacy_ack=True)
        with mock.patch.object(plume, "call_anthropic", side_effect=fake):
            result = plume.quick_compose(
                cfg, "Yes please", "Friendly",
                replying_to="Want to group up?", channel="zone")
        self.assertEqual(result["french"], "Oui, avec plaisir !")
        self.assertIn("Want to group up?", seen["user"])
        self.assertIn("Zone chat", seen["system"])

    def test_quick_compose_defaults_send_no_context(self):
        seen = {}

        def fake(snapshot, system, user, *a, **k):
            seen.update(system=system, user=user)
            return json.dumps({"french": "Oui !", "english": "Yes!"})

        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test", privacy_ack=True)
        with mock.patch.object(plume, "call_anthropic", side_effect=fake):
            plume.quick_compose(cfg, "Yes")
        self.assertNotIn("replying_to", seen["user"])
        self.assertNotIn("Channel context", seen["system"])


def _reply(french="Oui, avec plaisir !", english="Yes, gladly!"):
    return json.dumps({"french": french, "english": english})


@GUI
class TestAppWiring(unittest.TestCase):
    def _app(self):
        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test",
                   privacy_ack=True, thread_memory=True, reply_tone="Brief")
        bar = mock.Mock()
        bar.tone = "Helpful"
        app = types.SimpleNamespace(
            config_data=cfg, _compose_bar=None, _compose_previous=0,
            _compose_id=0, _compose_cancel=threading.Event(),
            _compose_context=None,
            _thread=plume.ConversationThread(), _watch_last_copied_reply="",
            _copy=mock.Mock(), _show_quick_reply_banner=mock.Mock(),
            _dismiss_quick_reply_banner=mock.Mock(),
            _show_window=mock.Mock(), _claude_privacy_ok=mock.Mock(),
            _capture_area=lambda: None, _current_tones=lambda: [],
            _current_writing_profile=lambda: {},
            _capture_post=lambda fn: fn(), _remember_turn=mock.Mock(), _compose_delivered=mock.Mock(),
            _open_replies_from_quiet=mock.Mock(),
            _save_chat_to_phrasebook=mock.Mock(), _quick_reply_pick=mock.Mock(),
            _new_conversation=mock.Mock(),
        )
        for name in ("_compose_close", "_compose_cancel_bar", "_compose_submit",
                     "_open_quick_compose", "_thread_context",
                     "_show_quick_replies"):
            setattr(app, name, types.MethodType(getattr(plume.PlumeApp, name), app))
        return app, bar

    def _data(self):
        return {"incoming_english": "Anyone for a dungeon?", "gloss": [],
                "choices": [{"style": "Friendly", "french": "Oui !",
                             "english": "Yes!", "trimmed": False}]}

    def test_banner_header_names_the_channel_and_offers_reply(self):
        app, _bar = self._app()
        app._show_quick_replies("[Brindle] zone: Salut", self._data())
        args, kwargs = app._show_quick_reply_banner.call_args
        self.assertEqual(args[0], "French zone chat — reply copied to clipboard")
        self.assertTrue(callable(kwargs["on_compose"]))

    def test_banner_header_generic_for_say(self):
        app, _bar = self._app()
        app._show_quick_replies("[Brindle] says: Salut", self._data())
        self.assertEqual(app._show_quick_reply_banner.call_args[0][0],
                         plume.QUICK_REPLY_BANNER_HEADER)

    def test_reply_button_opens_compose_with_the_context(self):
        app, _bar = self._app()
        app._show_quick_replies("[Brindle] zone: Salut", self._data())
        on_compose = app._show_quick_reply_banner.call_args[1]["on_compose"]
        with mock.patch.object(plume, "QuickComposeBar") as bar_cls, \
                mock.patch.object(plume, "get_foreground_window", return_value=0), \
                mock.patch.object(plume, "window_centre", return_value=None):
            on_compose()
        kwargs = bar_cls.call_args[1]
        self.assertEqual(kwargs["context_text"],
                         "Replying (Zone) to: Anyone for a dungeon?")
        self.assertEqual(kwargs["initial_tone"], "Brief")
        self.assertEqual(app._compose_context["channel"], "zone")
        app._dismiss_quick_reply_banner.assert_called()

    def test_hotkey_compose_has_no_context(self):
        app, _bar = self._app()
        with mock.patch.object(plume, "QuickComposeBar") as bar_cls, \
                mock.patch.object(plume, "get_foreground_window", return_value=0), \
                mock.patch.object(plume, "window_centre", return_value=None):
            app._open_quick_compose()
        self.assertEqual(bar_cls.call_args[1]["context_text"], "")
        self.assertIsNone(app._compose_context)

    def test_junk_context_is_ignored(self):
        app, _bar = self._app()
        with mock.patch.object(plume, "QuickComposeBar") as bar_cls, \
                mock.patch.object(plume, "get_foreground_window", return_value=0), \
                mock.patch.object(plume, "window_centre", return_value=None):
            app._open_quick_compose("not a dict")
        self.assertEqual(bar_cls.call_args[1]["context_text"], "")

    def test_submit_sends_context_channel_and_the_pill_tone(self):
        app, bar = self._app()
        app._compose_bar = bar
        app._compose_context = {"english": "Anyone for a dungeon?",
                                "channel": "zone"}
        seen = {}

        def fake(snapshot, text, tone, **extra):
            seen.update(tone=tone, extra=extra)
            return plume.parse_quick_compose_result(_reply())

        with mock.patch.object(plume, "quick_compose", side_effect=fake), \
                mock.patch.object(plume, "set_foreground_window"):
            app._compose_submit("Yes please")
            for thread in threading.enumerate():
                if thread is not threading.current_thread() and thread.daemon:
                    thread.join(2)
        self.assertEqual(seen["tone"], "Helpful")
        self.assertEqual(seen["extra"], {"replying_to": "Anyone for a dungeon?",
                                         "channel": "zone"})

    def test_pill_does_not_change_the_saved_tone(self):
        app, bar = self._app()
        app._compose_bar = bar
        with mock.patch.object(plume, "quick_compose",
                               return_value=plume.parse_quick_compose_result(_reply())), \
                mock.patch.object(plume, "set_foreground_window"):
            app._compose_submit("Yes")
            for thread in threading.enumerate():
                if thread is not threading.current_thread() and thread.daemon:
                    thread.join(2)
        self.assertEqual(app.config_data["reply_tone"], "Brief")

    def test_context_is_dropped_when_the_bar_closes(self):
        app, bar = self._app()
        app._compose_bar = bar
        app._compose_context = {"english": "x", "channel": "zone"}
        with mock.patch.object(plume, "set_foreground_window"):
            app._compose_close(False)
        self.assertIsNone(app._compose_context)

    def test_context_is_never_in_the_config_or_saved(self):
        app, _bar = self._app()
        app._show_quick_replies("[Brindle] zone: Salut", self._data())
        self.assertNotIn("_compose_context", app.config_data)
        self.assertNotIn("Anyone for a dungeon?", json.dumps(
            {k: v for k, v in app.config_data.items() if isinstance(v, (str, list, dict, int, bool, float, type(None)))}))


@GUI
class TestWidgets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            cls.root = tk.Tk()
            cls.root.withdraw()
        except Exception as exc:  # pragma: no cover - no display
            raise unittest.SkipTest("no Tk display: {}".format(exc))

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:  # pragma: no cover
            pass

    def _bar(self, **kwargs):
        with mock.patch.object(plume, "set_foreground_window"):
            bar = plume.QuickComposeBar(self.root, **kwargs)
        self.addCleanup(bar.close)
        return bar

    def test_bar_without_context_has_no_strip(self):
        self.assertIsNone(self._bar().context_label)

    def test_bar_with_context_shows_the_strip(self):
        bar = self._bar(context_text="Replying to: Hello")
        self.assertEqual(bar.context_label.cget("text"), "Replying to: Hello")

    def test_tone_pill_starts_at_the_given_tone(self):
        self.assertEqual(self._bar(initial_tone="Brief").tone, "Brief")
        self.assertEqual(self._bar(initial_tone="nonsense").tone,
                         plume.DEFAULT_REPLY_TONE)
        self.assertEqual(self._bar(initial_tone=None).tone, plume.DEFAULT_REPLY_TONE)

    def test_tone_pill_cycles_through_every_tone_and_wraps(self):
        bar = self._bar()
        seen = [bar.tone]
        for _ in plume.REPLY_TONES:
            bar.cycle_tone()
            seen.append(bar.tone)
        self.assertEqual(seen[0], seen[-1])
        self.assertEqual(set(seen), set(plume.REPLY_TONES))
        self.assertEqual(bar.tone_button.cget("text"), bar.tone)

    def test_submit_still_calls_on_submit_with_text_only(self):
        got = []
        bar = self._bar(on_submit=got.append)
        bar.entry.insert(0, "Hello there")
        bar._submit()
        self.assertEqual(got, ["Hello there"])

    def test_banner_reply_button_present_only_with_a_callback(self):
        def texts(banner):
            found = []

            def walk(widget):
                for child in widget.winfo_children():
                    try:
                        found.append(child.cget("text"))
                    except Exception:
                        pass
                    walk(child)
            walk(banner)
            return found

        choices = [{"style": "Friendly", "french": "Oui !", "english": "Yes!",
                    "trimmed": False}]
        with_cb = plume.QuickReplyBanner(
            self.root, "H", incoming_english="Hi", reply_french="Oui !",
            reply_english="Yes!", choices=choices, on_compose=lambda: None)
        self.addCleanup(with_cb.dismiss)
        without = plume.QuickReplyBanner(
            self.root, "H", incoming_english="Hi", reply_french="Oui !",
            reply_english="Yes!", choices=choices)
        self.addCleanup(without.dismiss)
        self.assertIn("Reply…", texts(with_cb))
        self.assertNotIn("Reply…", texts(without))

    def test_banner_reply_button_calls_back_once(self):
        calls = []
        choices = [{"style": "Friendly", "french": "Oui !", "english": "Yes!",
                    "trimmed": False}]
        banner = plume.QuickReplyBanner(
            self.root, "H", incoming_english="Hi", reply_french="Oui !",
            reply_english="Yes!", choices=choices,
            on_compose=lambda: calls.append(1))
        self.addCleanup(banner.dismiss)
        banner._compose()
        self.assertEqual(calls, [1])

    def test_banner_all_buttons_fit_on_screen(self):
        choices = [{"style": "Friendly", "french": "Oui !", "english": "Yes!",
                    "trimmed": False}]
        banner = plume.QuickReplyBanner(
            self.root, "French zone chat — reply copied to clipboard",
            incoming_english="Hi", reply_french="Oui !", reply_english="Yes!",
            choices=choices, on_more=lambda: None, on_phrasebook=lambda i: "",
            on_new_conversation=lambda: "", on_compose=lambda: None)
        self.addCleanup(banner.dismiss)
        banner.update_idletasks()
        self.assertLessEqual(banner.winfo_reqwidth(), 640)


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "2.10")


if __name__ == "__main__":
    unittest.main()
