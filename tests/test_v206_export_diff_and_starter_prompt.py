"""Deterministic offline tests for Plume v2.06 (Export diff Markdown copy,
busy-clipboard feedback, and starter-text export prompt).

Covers notes_040 Proposals C and E:
- Portable profile export prompts when any user writing style has starter_text:
  Yes preserves starters, No blanks them on the export copy only (local config
  stays intact), Cancel writes nothing, and no prompt appears when no starters exist.
- Export diff menu includes Copy as Markdown, copying the exact output of
  export_comparison_markdown() for the accepted result (both cross-language and
  proofreading diffs) and reporting a busy clipboard if copy fails.
- _copy_rich reports "Clipboard busy. Please try again." when both HTML and
  plain-text clipboard writes fail.
- Explicit freeze guard for all 12 WATCH_GATE_* constants and APP_VERSION == "2.06".
"""

import json
import os
import tempfile
import types
import unittest
from unittest import mock

import plume


class _FakeTextbox:
    def __init__(self, text=""):
        self._text = text

    def get(self, _start, _end):
        return self._text


class _FakeStatus:
    def __init__(self):
        self.text = ""

    def configure(self, **kwargs):
        if "text" in kwargs:
            self.text = kwargs["text"]


class TestStarterTextExportPrompt(unittest.TestCase):
    """Proposal C: ask before exporting saved starter_text in portable profiles."""

    def _make_dialog(self, presets):
        cfg = dict(plume.DEFAULT_CONFIG)
        cfg["user_writing_presets"] = [dict(p) for p in presets]
        dlg = types.SimpleNamespace(
            _config=cfg,
            keep_as_is_box=_FakeTextbox(""),
            glossary_box=_FakeTextbox(""),
            status_label=_FakeStatus(),
        )
        dlg._export_profile = types.MethodType(
            plume.SettingsDialog._export_profile, dlg
        )
        return dlg

    def _sample_preset(self, starter="Bonjour tout le monde !"):
        return {
            "id": "guild-welcome",
            "name": "Guild welcome",
            "mode": plume.WRITING_MODE_TRANSLATE,
            "strength": "Light",
            "role": "Friend",
            "tones": ["Warm", "Courteous", "Precise"],
            "starter_text": starter,
        }

    def test_no_prompt_when_no_style_has_starter_text(self):
        dlg = self._make_dialog([self._sample_preset(starter="")])
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "profile.json")
            with mock.patch.object(plume.filedialog, "asksaveasfilename", return_value=out), \
                 mock.patch.object(plume.messagebox, "askyesnocancel") as ask:
                dlg._export_profile()
            ask.assert_not_called()
            self.assertTrue(os.path.exists(out))

    def test_prompt_no_blanks_export_copy_only_and_keeps_local_starter(self):
        dlg = self._make_dialog([self._sample_preset(starter="Welcome to the guild!")])
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "profile.json")
            with mock.patch.object(plume.filedialog, "asksaveasfilename", return_value=out), \
                 mock.patch.object(plume.messagebox, "askyesnocancel", return_value=False) as ask:
                dlg._export_profile()
            ask.assert_called_once()
            self.assertEqual(ask.call_args.kwargs.get("default"), "no")
            with open(out, "r", encoding="utf-8") as fh:
                exported = json.load(fh)
            self.assertEqual(
                exported["settings"]["user_writing_presets"][0]["starter_text"],
                "",
            )
            # Local config must remain untouched.
            self.assertEqual(
                dlg._config["user_writing_presets"][0]["starter_text"],
                "Welcome to the guild!",
            )

    def test_prompt_yes_preserves_starter_text_in_export(self):
        dlg = self._make_dialog([self._sample_preset(starter="Welcome to the guild!")])
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "profile.json")
            with mock.patch.object(plume.filedialog, "asksaveasfilename", return_value=out), \
                 mock.patch.object(plume.messagebox, "askyesnocancel", return_value=True):
                dlg._export_profile()
            with open(out, "r", encoding="utf-8") as fh:
                exported = json.load(fh)
            self.assertEqual(
                exported["settings"]["user_writing_presets"][0]["starter_text"],
                "Welcome to the guild!",
            )

    def test_prompt_cancel_writes_nothing(self):
        dlg = self._make_dialog([self._sample_preset(starter="Welcome to the guild!")])
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "profile.json")
            with mock.patch.object(plume.filedialog, "asksaveasfilename", return_value=out), \
                 mock.patch.object(plume.messagebox, "askyesnocancel", return_value=None):
                dlg._export_profile()
            self.assertFalse(os.path.exists(out))
            self.assertEqual(dlg.status_label.text, "")


class TestExportDiffCopyMarkdownAndClipboardFeedback(unittest.TestCase):
    """Proposal E: Copy as Markdown in Export diff and busy-clipboard reporting."""

    def _make_app(self, *, copy_ok=True, pre_correction=""):
        class FakeVar:
            def __init__(self, v):
                self.value = v

            def set(self, v):
                self.value = v

            def get(self):
                return self.value

        copied = []
        statuses = []
        app = types.SimpleNamespace(
            export_diff_var=FakeVar(plume.DIFF_MENU_PLACEHOLDER),
            _current_main="Bonjour tout le monde.",
            _current_result={"main_translation": "Bonjour tout le monde."},
            _result_source_text="Hello everyone.",
            _pre_correction_text=pre_correction,
            _copied=copied,
            _statuses=statuses,
            _export_current_diff=mock.Mock(),
            _copy_current_diff_as_html=mock.Mock(),
            winfo_id=lambda: 0,
        )
        app._copy = lambda text: (copied.append(text), copy_ok)[1]
        app._refresh_status = lambda **kw: statuses.append(kw.get("state", ""))
        app._on_diff_menu = types.MethodType(plume.PlumeApp._on_diff_menu, app)
        app._copy_rich = types.MethodType(plume.PlumeApp._copy_rich, app)
        return app

    def test_copy_diff_as_markdown_matches_export_comparison_markdown(self):
        app = self._make_app(copy_ok=True, pre_correction="Helo everyone.")
        app._on_diff_menu(plume.DIFF_MENU_COPY_MD)
        expected = plume.export_comparison_markdown(
            "Hello everyone.", "Bonjour tout le monde.", "Helo everyone."
        )
        self.assertEqual(app._copied, [expected])
        self.assertIn("~~Helo~~", expected)
        self.assertIn("**Hello**", expected)
        self.assertEqual(app._statuses, [plume.COPIED_MD_STATUS])
        self.assertEqual(app.export_diff_var.get(), plume.DIFF_MENU_PLACEHOLDER)

    def test_copy_diff_as_markdown_reports_busy_clipboard(self):
        app = self._make_app(copy_ok=False)
        app._on_diff_menu(plume.DIFF_MENU_COPY_MD)
        self.assertEqual(app._statuses, [plume.CLIPBOARD_BUSY_STATUS])

    def test_copy_diff_as_markdown_noop_without_accepted_result(self):
        app = self._make_app(copy_ok=True)
        app._current_result = None
        app._on_diff_menu(plume.DIFF_MENU_COPY_MD)
        self.assertEqual(app._copied, [])
        self.assertEqual(app._statuses, [])

    def test_copy_rich_reports_html_plain_or_busy(self):
        app = self._make_app(copy_ok=True)
        with mock.patch.object(plume, "copy_html_to_windows_clipboard", return_value=True):
            app._copy_rich("<p>hi</p>", "hi")
        self.assertEqual(app._statuses[-1], plume.COPIED_HTML_STATUS)

        with mock.patch.object(plume, "copy_html_to_windows_clipboard", return_value=False):
            app._copy_rich("<p>hi</p>", "hi")
        self.assertEqual(app._statuses[-1], plume.COPIED_PLAIN_STATUS)

        app_busy = self._make_app(copy_ok=False)
        with mock.patch.object(plume, "copy_html_to_windows_clipboard", return_value=False):
            app_busy._copy_rich("<p>hi</p>", "hi")
        self.assertEqual(app_busy._statuses[-1], plume.CLIPBOARD_BUSY_STATUS)


class TestV206Invariants(unittest.TestCase):
    def test_app_version_is_206(self):
        self.assertEqual(plume.APP_VERSION, "2.07")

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
