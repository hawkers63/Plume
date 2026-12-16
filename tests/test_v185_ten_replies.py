# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
"""v1.85: ten replies, green buttons, keyboard quick pick. All Claude calls
are mocked; the dialog logic runs on fakes, so no window is needed."""
import json
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import plume  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def src():
    with open(os.path.join(ROOT, "plume.py"), encoding="utf-8") as fh:
        return fh.read()


def replies(n, length=10):
    return json.dumps({"replies": [
        {"french": "Reponse numero {} ".format(i) + "x" * length,
         "english": "Reply {}".format(i)} for i in range(n)]})


class TestTen(unittest.TestCase):
    def test_count_and_prompt(self):
        self.assertEqual(plume.REPLY_COUNT, 10)
        prompt = plume.build_reply_prompt(dict(plume.DEFAULT_CONFIG))
        self.assertIn("exactly 10 clearly different replies", prompt)
        self.assertIn("length, the intent and the register", prompt)
        self.assertNotIn("five", prompt.lower())

    def test_350_trim_still_applies(self):
        raw = json.dumps({"replies": [{"french": "mot " * 120, "english": "w"}]})
        out = plume.parse_reply_result(raw)["replies"][0]
        self.assertLessEqual(len(out["french"]), plume.ESO_CHAT_MAX_CHARS)
        self.assertTrue(out["trimmed"])

    def test_too_few_warns(self):
        out = plume.parse_reply_result(replies(7))
        self.assertIn("Only 7 of 10", out["warnings"][-1])

    def test_extras_ignored(self):
        self.assertEqual(len(plume.parse_reply_result(replies(14))["replies"]), 10)

    def test_settings_label(self):
        s = src()
        self.assertIn("Suggest ten replies automatically", s)
        self.assertNotIn("Suggest five replies", s)


class TestGreenButtons(unittest.TestCase):
    def test_style_enabled_and_disabled(self):
        btn = mock.Mock()
        plume.style_reply_button(btn, True)
        kw = btn.configure.call_args.kwargs
        self.assertEqual(kw["fg_color"], plume.REPLY_GREEN)
        self.assertEqual(kw["hover_color"], plume.REPLY_GREEN_HOVER)
        self.assertEqual(kw["state"], "normal")
        plume.style_reply_button(btn, False)
        kw = btn.configure.call_args.kwargs
        self.assertEqual(kw["fg_color"], plume.REPLY_GREEN_OFF)
        self.assertEqual(kw["state"], "disabled")

    def test_buttons_use_the_helper_not_grey(self):
        s = src()
        self.assertIn("style_reply_button(self.suggest_replies_btn, False)", s)
        self.assertIn("style_reply_button(self.again_btn, True)", s)
        self.assertNotIn("self.suggest_replies_btn.configure(", s)
        self.assertNotIn("self.again_btn.configure(", s)

    def test_keyboard_activation(self):
        canvas, fired = mock.Mock(), []
        btn = types.SimpleNamespace(
            _canvas=canvas, cget=lambda _k: "normal",
            invoke=lambda: fired.append(1), configure=mock.Mock())
        plume.make_keyboard_activatable(btn)
        bound = {c.args[0]: c.args[1] for c in canvas.bind.call_args_list}
        for seq in ("<Return>", "<space>"):
            self.assertEqual(bound[seq](), "break")
        self.assertEqual(len(fired), 2)
        canvas.configure.assert_called_with(takefocus=1)
        btn.cget = lambda _k: "disabled"
        bound["<space>"]()
        self.assertEqual(len(fired), 2)

    def test_main_button_is_made_keyboard_reachable(self):
        self.assertIn("make_keyboard_activatable(self.suggest_replies_btn)", src())


class FakeCard:
    def __init__(self):
        self.calls = []

    def configure(self, **kw):
        self.calls.append(kw)


def make_dialog(n=10):
    d = types.SimpleNamespace()
    d._replies = [{"french": "Fr{}".format(i), "english": "En", "trimmed": False}
                  for i in range(n)]
    d._cards = [(FakeCard(), "gray") for _ in range(n)]
    d._selected = 0
    d._scroll_to = lambda _c: None
    d.status = mock.Mock()
    d.destroy = mock.Mock()
    clip, edited = [], []
    d._app = types.SimpleNamespace(_copy=clip.append, _edit_reply=edited.append,
                                   _remember_turn=lambda **_kw: None)
    d.clip, d.edited = clip, edited
    for name in ("_select", "_move", "_copy", "_edit", "_copy_selected",
                 "_edit_selected"):
        setattr(d, name, types.MethodType(getattr(plume.RepliesDialog, name), d))
    return d


class TestKeys(unittest.TestCase):
    def test_all_keys_are_declared_and_bound(self):
        keys = plume.REPLY_WINDOW_KEYS
        for k in ("<Up>", "<Down>", "<Control-c>", "<Return>", "<Escape>",
                  "<Key-0>", "<Key-1>", "<Key-9>"):
            self.assertIn(k, keys)
        self.assertIn("for seq in REPLY_WINDOW_KEYS:", src())

    def test_bind_keys_registers_every_sequence(self):
        d = types.SimpleNamespace(bind=mock.Mock())
        for name in ("_move", "_select", "_copy_selected", "_edit_selected",
                     "destroy"):
            setattr(d, name, mock.Mock())
        plume.RepliesDialog._bind_keys(d)
        self.assertEqual([c.args[0] for c in d.bind.call_args_list],
                         list(plume.REPLY_WINDOW_KEYS))
        calls = {c.args[0]: c.args[1] for c in d.bind.call_args_list}
        self.assertEqual(calls["<Key-1>"](None), "break")
        d._select.assert_called_with(0)
        calls["<Key-0>"](None)
        d._select.assert_called_with(9)
        calls["<Key-9>"](None)
        d._select.assert_called_with(8)
        calls["<Down>"](None)
        d._move.assert_called_with(1)
        calls["<Escape>"](None)
        d.destroy.assert_called_once()

    def test_up_down_clamp_and_first_is_default(self):
        d = make_dialog()
        d._select(0)
        d._move(-1)
        self.assertEqual(d._selected, 0)
        d._move(1)
        d._move(1)
        self.assertEqual(d._selected, 2)
        d._select(9)
        d._move(1)
        self.assertEqual(d._selected, 9)
        d._select(10)
        self.assertEqual(d._selected, 9)

    def test_selection_is_highlighted(self):
        d = make_dialog()
        d._select(3)
        self.assertEqual(d._cards[3][0].calls[-1]["fg_color"],
                         plume.REPLY_SELECTED_FILL)
        self.assertEqual(d._cards[2][0].calls[-1]["border_width"], 0)

    def test_ctrl_c_copies_selected_french_only(self):
        d = make_dialog()
        d._select(4)
        d._copy_selected()
        self.assertEqual(d.clip, ["Fr4"])
        self.assertIn("Copied", d.status.configure.call_args.kwargs["text"])

    def test_enter_edits_selected(self):
        d = make_dialog()
        d._select(1)
        d._edit_selected()
        self.assertEqual(d.edited, ["Fr1"])

    def test_keys_do_nothing_with_no_replies(self):
        d = make_dialog(0)
        d._copy_selected()
        d._edit_selected()
        d._select(0)
        self.assertEqual((d.clip, d.edited), ([], []))

    def test_main_window_has_no_new_ctrl_c_binding(self):
        s = src()
        self.assertNotIn('self.bind("<Control-c>"', s)
        self.assertNotIn('self.bind("<Control-C>"', s)
        self.assertEqual(s.count('"<Control-c>"'), 2)  # constant + handler map

    def test_shortcuts_help_lists_the_window_keys(self):
        text = " ".join(k + a for k, a in plume.KEYBOARD_SHORTCUTS)
        for needle in ("Up / Down", "1-9, 0", "Ctrl+C", "Enter", "Esc"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
