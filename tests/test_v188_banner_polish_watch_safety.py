# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.88: banner polish (hover pause, corner), Watch safety fuse, chime, hotkey.

Headless: no Tk window, screen, network or Tesseract. Invented names only.
"""
import json
import pathlib
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "plume.py").read_text(encoding="utf-8")
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")


class TestConfigV188(unittest.TestCase):
    def test_version(self):
        version = tuple(int(p) for p in plume.APP_VERSION.split("."))
        self.assertGreaterEqual(version, (1, 88))

    def test_defaults_are_safe(self):
        d = plume.DEFAULT_CONFIG
        self.assertEqual(d["banner_corner"], "Bottom-right")
        self.assertEqual(d["capture_watch_max_replies"], 20)
        self.assertEqual(d["capture_watch_idle_minutes"], 30)
        self.assertIs(d["capture_watch_chime"], False)
        self.assertEqual(d["capture_watch_hotkey_chord"], "")

    def test_example_json_matches_defaults(self):
        example = json.loads(
            (ROOT / "plume_config.example.json").read_text(encoding="utf-8"))
        for key in ("banner_corner", "capture_watch_max_replies",
                    "capture_watch_idle_minutes", "capture_watch_chime",
                    "capture_watch_hotkey_chord"):
            self.assertEqual(example[key], plume.DEFAULT_CONFIG[key], key)

    def test_corner_coercion(self):
        c = plume.coerce_banner_corner
        self.assertEqual(c("top-centre"), "Top-centre")
        self.assertEqual(c("Bottom-Center"), "Bottom-centre")
        self.assertEqual(c("Top-right"), "Top-right")
        for bad in (None, 3, "", "middle"):
            self.assertEqual(c(bad), "Bottom-right")

    def test_limit_coercion(self):
        self.assertEqual(plume.coerce_watch_max_replies("0"), 0)
        self.assertEqual(plume.coerce_watch_max_replies(5), 5)
        self.assertEqual(plume.coerce_watch_max_replies(-4), 0)
        self.assertEqual(plume.coerce_watch_max_replies(10 ** 6), 999)
        self.assertEqual(plume.coerce_watch_max_replies("abc"), 20)
        self.assertEqual(plume.coerce_watch_max_replies(True), 20)
        self.assertEqual(plume.coerce_watch_idle_minutes(None), 30)
        self.assertEqual(plume.coerce_watch_idle_minutes(" 15 "), 15)

    def test_hotkey_chord_rules(self):
        c = plume.coerce_watch_hotkey_chord
        self.assertEqual(c(""), "")
        self.assertEqual(c(None), "")
        self.assertEqual(c("ctrl+shift+w"), "Ctrl+Shift+W")
        for clash in ("Ctrl+Shift+O", "Ctrl+Shift+R", "Ctrl+Shift+T",
                      "Ctrl+Shift+Z", "Ctrl+Shift+P", "Ctrl+/", "nonsense"):
            self.assertEqual(c(clash), "", clash)
        for choice in plume.WATCH_HOTKEY_CHOICES[1:]:
            self.assertEqual(c(choice), choice)

    def _load(self, raw):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.CONFIG_FILENAME)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(raw, handle)
            with mock.patch.object(plume, "config_path", return_value=path):
                return plume.load_config()[0]

    def test_old_config_loads_with_new_defaults(self):
        cfg = self._load({"capture_watch_interval_seconds": 30})
        self.assertEqual(cfg["capture_watch_interval_seconds"], 30)
        self.assertEqual(cfg["banner_corner"], "Bottom-right")
        self.assertEqual(cfg["capture_watch_max_replies"], 20)
        self.assertEqual(cfg["capture_watch_idle_minutes"], 30)
        self.assertIs(cfg["capture_watch_chime"], False)
        self.assertEqual(cfg["capture_watch_hotkey_chord"], "")

    def test_bad_values_are_validated_on_load(self):
        cfg = self._load({
            "banner_corner": "Left", "capture_watch_max_replies": "lots",
            "capture_watch_idle_minutes": -3, "capture_watch_chime": "yes",
            "capture_watch_hotkey_chord": "Ctrl+Shift+O"})
        self.assertEqual(cfg["banner_corner"], "Bottom-right")
        self.assertEqual(cfg["capture_watch_max_replies"], 20)
        self.assertEqual(cfg["capture_watch_idle_minutes"], 0)
        self.assertIs(cfg["capture_watch_chime"], False)
        self.assertEqual(cfg["capture_watch_hotkey_chord"], "")

    def test_good_values_round_trip(self):
        cfg = self._load({
            "banner_corner": "Top-centre", "capture_watch_max_replies": 7,
            "capture_watch_idle_minutes": 0, "capture_watch_chime": True,
            "capture_watch_hotkey_chord": "Ctrl+Shift+W"})
        self.assertEqual(cfg["banner_corner"], "Top-centre")
        self.assertEqual(cfg["capture_watch_max_replies"], 7)
        self.assertEqual(cfg["capture_watch_idle_minutes"], 0)
        self.assertIs(cfg["capture_watch_chime"], True)
        self.assertEqual(cfg["capture_watch_hotkey_chord"], "Ctrl+Shift+W")


class TestBannerGeometryV188(unittest.TestCase):
    SCREEN = (1920, 1080)
    SIZE = (430, 200)

    def test_default_is_unchanged_bottom_right(self):
        self.assertEqual(plume.banner_geometry(self.SCREEN, self.SIZE),
                         (1470, 816))

    def test_four_corners_without_work_area(self):
        g = plume.banner_geometry
        self.assertEqual(g(self.SCREEN, self.SIZE, corner="Top-right")[1], 24)
        self.assertEqual(g(self.SCREEN, self.SIZE, corner="Top-right")[0], 1470)
        x, y = g(self.SCREEN, self.SIZE, corner="Top-centre")
        self.assertEqual((x, y), (745, 24))
        x, y = g(self.SCREEN, self.SIZE, corner="Bottom-centre")
        self.assertEqual((x, y), (745, 816))

    def test_work_area_on_second_monitor_is_respected(self):
        work = (1920, 0, 3840, 1040)  # taskbar takes the bottom 40 px
        x, y = plume.banner_geometry(
            self.SCREEN, self.SIZE, corner="Bottom-right", work_area=work)
        self.assertEqual((x, y), (3840 - 430 - 20, 1040 - 200 - 16))
        x, y = plume.banner_geometry(
            self.SCREEN, self.SIZE, corner="Top-centre", work_area=work)
        self.assertEqual((x, y), (1920 + (1920 - 430) // 2, 16))
        for corner in plume.BANNER_CORNERS:
            x, y = plume.banner_geometry(
                self.SCREEN, self.SIZE, corner=corner, work_area=work)
            self.assertTrue(1920 <= x and x + 430 <= 3840)
            self.assertTrue(0 <= y and y + 200 <= 1040)

    def test_tiny_screen_clamps(self):
        x, y = plume.banner_geometry((300, 150), self.SIZE, corner="Top-right")
        self.assertGreaterEqual(x, 12)
        self.assertGreaterEqual(y, 12)

    def test_unknown_corner_falls_back(self):
        self.assertEqual(
            plume.banner_geometry(self.SCREEN, self.SIZE, corner="nope"),
            plume.banner_geometry(self.SCREEN, self.SIZE))


class TestFuseV188(unittest.TestCase):
    def test_reply_limit(self):
        r = plume.watch_fuse_reason
        self.assertEqual(r(19, 20, 0, 30), "")
        self.assertIn("20 replies", r(20, 20, 0, 30))

    def test_idle_limit(self):
        r = plume.watch_fuse_reason
        self.assertEqual(r(0, 20, 29 * 60, 30), "")
        self.assertIn("30 minutes", r(0, 20, 30 * 60, 30))

    def test_zero_turns_each_limit_off(self):
        r = plume.watch_fuse_reason
        self.assertEqual(r(500, 0, 99999, 0), "")

    def test_counter_text(self):
        self.assertEqual(plume.format_watch_counter(0),
                         "Watch: 0 replies this session")
        self.assertEqual(plume.format_watch_counter(1),
                         "Watch: 1 reply this session")
        self.assertEqual(plume.format_watch_counter(4),
                         "Watch: 4 replies this session")


class TestChimeV188(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "winsound is Windows only")
    def test_chime_is_async_alias_sound(self):
        import winsound
        with mock.patch.object(winsound, "PlaySound") as play:
            self.assertTrue(plume.play_watch_chime())
        name, flags = play.call_args[0]
        self.assertEqual(name, "SystemAsterisk")
        self.assertTrue(flags & winsound.SND_ASYNC)
        self.assertTrue(flags & winsound.SND_ALIAS)

    def test_chime_never_raises(self):
        with mock.patch.object(plume.sys, "platform", "linux"):
            self.assertFalse(plume.play_watch_chime())


@GUI
class TestWatchFuseWiringV188(unittest.TestCase):
    def _app(self, **config):
        cfg = dict(plume.DEFAULT_CONFIG)
        cfg.update(config)
        app = types.SimpleNamespace(
            config_data=cfg, _watch_active=True, _watch_id=1,
            _watch_busy=False, _watch_after_id=None, _watch_seen=[],
            _watch_last_sig=None, _watch_last_copied_reply="",
            _watch_replies=0, _watch_last_new_ts=0.0,
            _quick_reply_banner=None,
            _capture_area=lambda: (0, 900, 450, 1050),
            _window_covers_area=lambda _a: False,
            _schedule_watch_tick=mock.Mock(),
            _refresh_capture_buttons=mock.Mock(),
            _refresh_status=mock.Mock(),
            _show_quick_reply_banner=mock.Mock(),
            _copy=mock.Mock(),
            _open_replies_from_quiet=mock.Mock(),
            after=mock.Mock(), after_cancel=mock.Mock(),
            _remember_turn=mock.Mock(),
        )
        for name in ("_watch_fuse_reason", "_watch_fuse_blown",
                     "_watch_state_text", "_stop_watch",
                     "_show_quick_replies"):
            setattr(app, name, types.MethodType(
                getattr(plume.PlumeApp, name), app))
        return app

    def _result(self):
        return {"incoming_english": "Are you around?",
                "reply_french": "Oui, je suis la :)",
                "reply_english": "Yes, I am here :)",
                "trimmed": False, "warnings": []}

    def test_reply_cap_stops_watch_and_explains(self):
        app = self._app(capture_watch_max_replies=2)
        app._watch_last_new_ts = plume.time.monotonic()
        app._watch_replies = 1
        plume.PlumeApp._watch_reply_delivered(
            app, 1, "[Maelis] Tu es la ?", ("ok", self._result()))
        self.assertFalse(app._watch_active)
        self.assertEqual(app._watch_replies, 2)
        warning = app._show_quick_reply_banner.call_args.kwargs["warning"]
        self.assertIn("2 replies", warning)
        app._schedule_watch_tick.assert_not_called()
        status = app._refresh_status.call_args.kwargs["state"]
        self.assertIn("2 replies", status)

    def test_below_cap_keeps_watching_and_updates_counter(self):
        app = self._app(capture_watch_max_replies=5)
        app._watch_last_new_ts = plume.time.monotonic()
        plume.PlumeApp._watch_reply_delivered(
            app, 1, "[Maelis] Salut", ("ok", self._result()))
        self.assertTrue(app._watch_active)
        self.assertEqual(app._watch_replies, 1)
        app._schedule_watch_tick.assert_called_once_with(1)

    def test_zero_cap_never_stops(self):
        app = self._app(capture_watch_max_replies=0)
        app._watch_last_new_ts = plume.time.monotonic()
        app._watch_replies = 500
        plume.PlumeApp._watch_reply_delivered(
            app, 1, "[Maelis] Salut", ("ok", self._result()))
        self.assertTrue(app._watch_active)

    def test_idle_timeout_stops_with_notice(self):
        app = self._app(capture_watch_idle_minutes=5)
        app._watch_last_new_ts = plume.time.monotonic() - 6 * 60
        plume.PlumeApp._watch_tick(app, 1)
        self.assertFalse(app._watch_active)
        header = app._show_quick_reply_banner.call_args.args[0]
        self.assertEqual(header, plume.WATCH_AUTO_STOP_HEADER)
        self.assertIn("5 minutes",
                      app._show_quick_reply_banner.call_args.kwargs["body_text"])

    def test_idle_zero_never_stops(self):
        app = self._app(capture_watch_idle_minutes=0)
        app._watch_last_new_ts = plume.time.monotonic() - 10 ** 6
        self.assertFalse(app._watch_fuse_blown())

    def test_counter_reset_and_status_wiring(self):
        self.assertIn("self._watch_replies = 0\n            "
                      "self._watch_last_new_ts = time.monotonic()", SRC)
        self.assertIn("format_watch_counter(self._watch_replies)", SRC)

    def test_new_message_refreshes_idle_clock_and_chimes_only_if_on(self):
        self.assertIn('if self.config_data.get("capture_watch_chime"):\n'
                      "                play_watch_chime()", SRC)


@GUI
class TestBannerHoverV188(unittest.TestCase):
    def _banner(self):
        b = types.SimpleNamespace(
            _after_id="a1", _resume_id=None, _leave_id=None, _hovering=False,
            _deadline=plume.time.monotonic() + 8.0, _remaining_ms=0,
            _time_label=mock.Mock(), _duration_text="10 s", _closed=False,
            after=mock.Mock(side_effect=lambda ms, fn: "t%d" % ms),
            after_cancel=mock.Mock(), dismiss=mock.Mock(),
        )
        for name in ("_arm", "_cancel_timer", "_on_enter", "_on_leave",
                     "_check_left", "_resume"):
            setattr(b, name, types.MethodType(
                getattr(plume.QuickReplyBanner, name), b))
        return b

    def test_enter_pauses_countdown(self):
        b = self._banner()
        b._on_enter()
        self.assertTrue(b._hovering)
        self.assertIsNone(b._after_id)
        b.after_cancel.assert_called_with("a1")
        self.assertGreaterEqual(b._remaining_ms, 7000)
        b._time_label.configure.assert_called_with(text="paused")

    def test_leave_resumes_after_about_two_seconds(self):
        b = self._banner()
        b._on_enter()
        b._on_leave()
        b.winfo_pointerxy = lambda: (5000, 5000)
        b.winfo_rootx = lambda: 100
        b.winfo_rooty = lambda: 100
        b.winfo_width = lambda: 400
        b.winfo_height = lambda: 200
        b._check_left()
        self.assertFalse(b._hovering)
        self.assertEqual(b.after.call_args.args[0], plume.BANNER_RESUME_MS)
        self.assertEqual(plume.BANNER_RESUME_MS, 2000)
        b._resume()
        self.assertEqual(b.after.call_args.args[0], b._remaining_ms)
        b._time_label.configure.assert_called_with(text="10 s")

    def test_pointer_still_inside_does_not_resume(self):
        b = self._banner()
        b._on_enter()
        b.winfo_pointerxy = lambda: (150, 150)
        b.winfo_rootx = lambda: 100
        b.winfo_rooty = lambda: 100
        b.winfo_width = lambda: 400
        b.winfo_height = lambda: 200
        b._check_left()
        self.assertTrue(b._hovering)
        self.assertIsNone(b._resume_id)

    def test_reenter_during_resume_delay_keeps_remaining(self):
        b = self._banner()
        b._on_enter()
        kept = b._remaining_ms
        b._hovering = False
        b._resume_id = "r1"
        b._on_enter()
        self.assertEqual(b._remaining_ms, kept)
        b.after_cancel.assert_called_with("r1")

    def test_banner_still_never_takes_focus(self):
        for flag in ("0x08000000", "0x00000080", "0x00000008"):
            self.assertIn(flag, SRC)
        self.assertIn(
            "new_style = style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST",
            SRC)
        for forbidden in ("focus_force", "grab_set", ".focus_set()"):
            start = SRC.index("class QuickReplyBanner")
            end = SRC.index("class PlumeApp", start)
            self.assertNotIn(forbidden, SRC[start:end])


@GUI
class TestRepliesNumberColoursV188(unittest.TestCase):
    def test_only_selected_number_is_green(self):
        numbers = [mock.Mock() for _ in range(3)]
        cards = [(mock.Mock(), ("#fff", "#000")) for _ in range(3)]
        d = types.SimpleNamespace(
            _cards=cards, _numbers=numbers, _selected=0,
            _scroll_to=mock.Mock())
        plume.RepliesDialog._select(d, 1)
        numbers[1].configure.assert_called_with(text_color=plume.REPLY_GREEN)
        for i in (0, 2):
            numbers[i].configure.assert_called_with(
                text_color=plume.REPLY_NUMBER_IDLE)

    def test_idle_grey_is_neutral_in_both_themes(self):
        light, dark = plume.REPLY_NUMBER_IDLE
        self.assertEqual(dark, "gray60")
        self.assertTrue(light.startswith("gray"))
        self.assertNotEqual(plume.REPLY_NUMBER_IDLE, plume.REPLY_GREEN)


class TestWatchHotkeyV188(unittest.TestCase):
    def test_blank_chord_never_registers(self):
        hk = plume.WatchHotkey("")
        self.assertEqual(hk.chord, "")
        self.assertEqual(hk.start(), "")

    def test_ids_and_classes_are_distinct(self):
        self.assertEqual(plume.WATCH_HOTKEY_ID, 4)
        self.assertNotIn(plume.WATCH_HOTKEY_ID, (
            plume.RESTORE_HOTKEY_ID, plume.QUICK_HOTKEY_ID,
            plume.CAPTURE_HOTKEY_ID))
        self.assertNotEqual(plume._WATCH_HOTKEY_CLASS, plume._CAPTURE_HOTKEY_CLASS)

    def test_clashing_chord_is_refused_at_construction(self):
        self.assertEqual(plume.WatchHotkey("Ctrl+Shift+O").chord, "")

    def test_app_wiring_and_off_at_launch(self):
        self.assertIn("self._watch_hotkey.fired.is_set()", SRC)
        self.assertIn("self._sync_watch_hotkey()", SRC)
        self.assertIn("self._watch_active = False", SRC)


if __name__ == "__main__":
    unittest.main()
