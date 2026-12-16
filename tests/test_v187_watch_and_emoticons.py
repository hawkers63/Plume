# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.87 tests: ASCII text emoticon normalisation for ESO chat replies and
the opt-in Watch chat background monitor (text-mask gate, message diffing,
self-message / own-reply filtering, interval coercion, and Watch lifecycle).

Everything is mocked: no screen grab, no Tesseract, no network, no live
window. Names and phrases are invented. Run from the project root:

    python -m unittest discover -s tests -v
"""

import json
import os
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


class TestChatEmoticonsV187(unittest.TestCase):
    def test_converts_unicode_smileys_to_ascii_emoticons(self):
        self.assertEqual(
            plume.normalise_chat_emoticons("Bonne chance ! 😊"),
            "Bonne chance ! :)",
        )
        self.assertEqual(
            plume.normalise_chat_emoticons("Haha trop drôle 😂"),
            "Haha trop drôle xD",
        )
        self.assertEqual(
            plume.normalise_chat_emoticons("À plus 😉"),
            "À plus ;)",
        )
        self.assertEqual(
            plume.normalise_chat_emoticons("Petit malin 😛"),
            "Petit malin :p",
        )
        self.assertEqual(
            plume.normalise_chat_emoticons("Merci beaucoup ❤️"),
            "Merci beaucoup <3",
        )
        self.assertEqual(
            plume.normalise_chat_emoticons("Dommage 😢"),
            "Dommage :(",
        )

    def test_keeps_ascii_emoticons_and_french_accents_untouched(self):
        line = "Ça marche, à bientôt :) :p xD !"
        self.assertEqual(plume.normalise_chat_emoticons(line), line)
        guillemets = "« Très bien », dit-il — merci ! €10…"
        self.assertEqual(plume.normalise_chat_emoticons(guillemets), guillemets)

    def test_drops_untranslatable_pictographs_cleanly(self):
        self.assertEqual(
            plume.normalise_chat_emoticons("Bonnes courses ! 🛒✨"),
            "Bonnes courses !",
        )
        self.assertEqual(plume.normalise_chat_emoticons("🛒🎉"), "")

    def test_reply_parsers_apply_ascii_emoticon_normalisation(self):
        ten_raw = json.dumps({"replies": [
            {"french": "Super, merci 😊", "english": "Great, thanks 😊"},
            {"french": "Profite bien ! 🛒", "english": "Enjoy! 🛒"},
            {"french": "🛒", "english": "Cart"},
        ]})
        parsed_ten = plume.parse_reply_result(ten_raw)["replies"]
        self.assertEqual(
            [r["french"] for r in parsed_ten],
            ["Super, merci :)", "Profite bien !"],
        )
        self.assertEqual(parsed_ten[0]["english"], "Great, thanks :)")
        self.assertEqual(parsed_ten[1]["english"], "Enjoy!")

        one_raw = json.dumps({
            "incoming_english": "See you later!",
            "reply_french": "À tout à l'heure 😉 🛒",
            "reply_english": "See you soon 😉",
        })
        parsed_one = plume.parse_quick_reply_result(one_raw)
        self.assertEqual(parsed_one["reply_french"], "À tout à l'heure ;)")
        self.assertEqual(parsed_one["reply_english"], "See you soon ;)")

    def test_prompts_forbid_unicode_emoji_and_allow_ascii_emoticons(self):
        cfg = dict(plume.DEFAULT_CONFIG)
        for prompt in (
            plume.build_reply_prompt(cfg),
            plume.build_quick_reply_prompt(cfg),
        ):
            self.assertIn("Unicode graphical emoji", prompt)
            self.assertIn("ASCII text emoticons", prompt)
            self.assertIn(":p", prompt)
            self.assertIn("xD", prompt)


class TestWatchConfigV187(unittest.TestCase):
    def _roundtrip(self, raw):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.CONFIG_FILENAME)
            with mock.patch.object(plume, "config_path", return_value=path):
                config = dict(plume.DEFAULT_CONFIG)
                config.update(raw)
                plume.save_config(config)
                return plume.load_config()[0]

    def test_defaults_and_interval_coercion(self):
        self.assertEqual(
            plume.DEFAULT_CONFIG["capture_watch_interval_seconds"], 10
        )
        self.assertEqual(
            plume.DEFAULT_CONFIG["capture_watch_ignore_sender"], ""
        )
        for label, secs in plume.WATCH_INTERVAL_OPTIONS:
            self.assertEqual(plume.coerce_watch_interval_seconds(secs), secs)
            self.assertEqual(plume.coerce_watch_interval_seconds(label), secs)
            self.assertEqual(plume.watch_interval_label(secs), label)
        for bad in (0, -5, 45, 9999, True, False, None, "soon"):
            self.assertEqual(plume.coerce_watch_interval_seconds(bad), 10)

    def test_ignore_sender_coercion(self):
        self.assertEqual(
            plume.coerce_watch_ignore_sender("  @Taren  \n "), "@Taren"
        )
        self.assertLessEqual(
            len(plume.coerce_watch_ignore_sender("x" * 100)),
            plume.WATCH_IGNORE_SENDER_MAX_CHARS,
        )
        self.assertEqual(plume.coerce_watch_ignore_sender(None), "")

    def test_values_survive_save_and_load(self):
        cfg = self._roundtrip({
            "capture_watch_interval_seconds": 300,
            "capture_watch_ignore_sender": "Taren",
        })
        self.assertEqual(cfg["capture_watch_interval_seconds"], 300)
        self.assertEqual(cfg["capture_watch_ignore_sender"], "Taren")


class TestWatchMessageSelectionV187(unittest.TestCase):
    def test_splits_wrapped_eso_messages_and_skips_input_bar(self):
        ocr = (
            "[Corwen] says: Bonjour, tu veux faire\n"
            "un donjon ce soir ?\n"
            "[Lira] whispers: Merci pour ton aide !\n"
            "Say: Oui j'arrive tout de suite :)"
        )
        msgs = plume.split_chat_messages(ocr)
        self.assertEqual(msgs, [
            ("[Corwen] says:", "Bonjour, tu veux faire un donjon ce soir ?"),
            ("[Lira] whispers:", "Merci pour ton aide !"),
        ])

    def test_sender_ignore_matching(self):
        self.assertTrue(plume.sender_matches_ignore("[Taren] says:", "taren"))
        self.assertTrue(plume.sender_matches_ignore("[@Taren]:", "@Taren"))
        self.assertFalse(plume.sender_matches_ignore("[Corwen] says:", "Taren"))
        self.assertFalse(plume.sender_matches_ignore("[Corwen] says:", ""))

    def test_selects_newest_unseen_french_and_deduplicates_with_fuzzy_match(self):
        tick1 = (
            "[Corwen] says: Anyone want to run a dungeon?\n"
            "[Lira] says: Salut, tu es dispo pour le boss ?"
        )
        chosen, seen = plume.select_new_watch_message(tick1, [])
        self.assertEqual(
            chosen, "[Lira] says: Salut, tu es dispo pour le boss ?"
        )

        # Next tick: same line with tiny OCR slip (missing accent/punctuation)
        tick2 = (
            "[Corwen] says: Anyone want to run a dungeon?\n"
            "[Lira] says: Salut tu es dispo pour le boss"
        )
        chosen2, seen2 = plume.select_new_watch_message(tick2, seen)
        self.assertIsNone(chosen2)

        # Next tick: a genuinely new French line arrives below it
        tick3 = tick2 + "\n[Lira] says: On part dans cinq minutes !"
        chosen3, seen3 = plume.select_new_watch_message(tick3, seen2)
        self.assertEqual(
            chosen3, "[Lira] says: On part dans cinq minutes !"
        )

    def test_ignores_own_sender_and_last_copied_reply(self):
        ocr = (
            "[Taren] says: Oui j'arrive tout de suite :)\n"
            "[Maren] says: Pas de souci, bon jeu !"
        )
        chosen, _seen = plume.select_new_watch_message(
            ocr, [], ignore_sender="Maren",
            last_copied_reply="Oui j'arrive tout de suite :)",
        )
        self.assertIsNone(chosen)


class TestWatchMaskGateV187(unittest.TestCase):
    def test_mask_signature_changed_handles_blank_same_and_different(self):
        blank = (bytes([255] * 100), 0)
        frame_a = (bytes([0] * 10 + [255] * 90), 10)
        frame_a_tiny_noise = (bytes([0] * 10 + [220] + [255] * 89), 11)
        frame_b = (bytes([255] * 50 + [0] * 12 + [255] * 38), 12)

        self.assertFalse(plume_ocr.mask_signature_changed(None, blank))
        self.assertFalse(plume_ocr.mask_signature_changed(frame_a, blank))
        self.assertTrue(plume_ocr.mask_signature_changed(None, frame_a))
        self.assertFalse(
            plume_ocr.mask_signature_changed(frame_a, frame_a)
        )
        # 1% single-cell twinkle below 1.5% threshold does not trigger OCR
        self.assertFalse(
            plume_ocr.mask_signature_changed(frame_a, frame_a_tiny_noise)
        )
        self.assertTrue(
            plume_ocr.mask_signature_changed(frame_a, frame_b)
        )

    def test_capture_and_read_if_changed_skips_ocr_when_unchanged(self):
        sig_a = (bytes([0] * 10 + [255] * 90), 10)
        grab = mock.Mock(return_value="fake-img")
        with mock.patch.object(plume_ocr, "read_image") as read:
            sig, reading = plume_ocr.capture_and_read_if_changed(
                (0, 0, 100, 50), "t.exe", previous_sig=sig_a,
                grab=grab, signature_fn=lambda _img: sig_a,
            )
        self.assertEqual(sig, sig_a)
        self.assertIsNone(reading)
        read.assert_not_called()

    def test_capture_and_read_if_changed_runs_ocr_when_text_changes(self):
        sig_a = (bytes([0] * 10 + [255] * 90), 10)
        sig_b = (bytes([255] * 50 + [0] * 12 + [255] * 38), 12)
        grab = mock.Mock(return_value="fake-img")
        fake_ocr = types.SimpleNamespace(text="Salut !", mean_conf=92.0)
        with mock.patch.object(
            plume_ocr, "read_image", return_value=fake_ocr
        ) as read:
            sig, reading = plume_ocr.capture_and_read_if_changed(
                (0, 0, 100, 50), "t.exe", previous_sig=sig_a,
                grab=grab, signature_fn=lambda _img: sig_b,
            )
        self.assertEqual(sig, sig_b)
        self.assertIsNotNone(reading)
        self.assertEqual(reading.text, "Salut !")
        read.assert_called_once()


@unittest.skipUnless(getattr(plume, "PlumeApp", None), "GUI not available")
class TestWatchLifecycleV187(unittest.TestCase):
    def _fake_app(self, **cfg_overrides):
        cfg = dict(plume.DEFAULT_CONFIG)
        cfg.update(cfg_overrides)
        app = types.SimpleNamespace(
            config_data=cfg,
            _watch_active=True,
            _watch_id=1,
            _watch_after_id=None,
            _watch_busy=False,
            _watch_last_sig=None,
            _watch_seen=[],
            _watch_last_copied_reply="",
            _capture_busy=False,
            _quick_reply_banner=None,
            _capture_area=lambda: (0, 900, 450, 1050),
            _window_covers_area=lambda _a: False,
            _schedule_watch_tick=mock.Mock(),
            _watch_fuse_blown=lambda notice=False: False,
            _watch_fuse_reason=lambda: "",
            _watch_state_text=lambda: "watching",
            _watch_replies=0,
            _watch_last_new_ts=0.0,
            _stop_watch=mock.Mock(),
            _refresh_capture_buttons=mock.Mock(),
            _refresh_status=mock.Mock(),
            _show_quick_reply_banner=mock.Mock(),
            _copy=mock.Mock(),
            _current_tones=lambda: [],
            _current_writing_profile=lambda: {},
            _new_http_cancel=lambda: None,
            _capture_post=lambda fn: fn(),
            _open_replies_from_quiet=mock.Mock(),
            after=mock.Mock(return_value="after#watch"),
            after_cancel=mock.Mock(),
            _remember_turn=mock.Mock(),
        )
        app._show_quick_replies = types.MethodType(
            plume.PlumeApp._show_quick_replies, app)
        return app

    def test_tick_respects_banner_cooldown_and_window_overlap(self):
        app = self._fake_app()
        app._quick_reply_banner = object()  # banner currently open
        plume.PlumeApp._watch_tick(app, 1)
        self.assertFalse(app._watch_busy)
        app._schedule_watch_tick.assert_called_once_with(1)

        app2 = self._fake_app()
        app2._window_covers_area = lambda _a: True
        plume.PlumeApp._watch_tick(app2, 1)
        self.assertFalse(app2._watch_busy)
        app2._schedule_watch_tick.assert_called_once_with(1)

    def test_watch_reply_delivered_copies_sets_self_guard_and_reschedules(self):
        app = self._fake_app()
        result = {
            "incoming_english": "Are you free for a dungeon?",
            "reply_french": "Oui, j'arrive ! :)",
            "reply_english": "Yes, on my way! :)",
            "trimmed": False,
            "warnings": [],
        }
        plume.PlumeApp._watch_reply_delivered(
            app, 1, "[Corwen] says: Tu es dispo ?", ("ok", result)
        )
        app._copy.assert_called_once_with("Oui, j'arrive ! :)")
        self.assertEqual(app._watch_last_copied_reply, "Oui, j'arrive ! :)")
        app._show_quick_reply_banner.assert_called_once()
        app._schedule_watch_tick.assert_called_once_with(1)

    def test_stop_watch_cancels_timer_and_invalidates_stale_callbacks(self):
        app = self._fake_app()
        app._watch_after_id = "after#42"
        plume.PlumeApp._stop_watch(app)
        self.assertFalse(app._watch_active)
        self.assertEqual(app._watch_id, 2)
        app.after_cancel.assert_called_once_with("after#42")
        app._refresh_status.assert_called_with(state=plume.WATCH_STOPPED_STATUS)

        # Late reply with old wid=1 is ignored
        plume.PlumeApp._watch_reply_delivered(
            app, 1, "Salut", ("ok", {"reply_french": "Salut", "incoming_english": "Hi", "reply_english": "Hi"})
        )
        app._copy.assert_not_called()

    def test_watch_starts_off_on_launch_and_wires_controls(self):
        src = read_source("plume.py")
        self.assertIn("self._watch_active = False", src)
        for needle in (
            "self.capture_watch_btn",
            "self.watch_interval_var",
            "self.watch_ignore_entry",
            "Toggle chat watch",
            'self._config["capture_watch_interval_seconds"]',
            'self._config["capture_watch_ignore_sender"]',
        ):
            self.assertIn(needle, src, needle)


if __name__ == "__main__":
    unittest.main()
