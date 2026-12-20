# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.95: inline diffs, clipboard retry and metrics.

Word-level diffs (Markdown, HTML, plain), the proofreading diff of your
English before and after Correct English, Export diff as a two-action menu
with Copy as HTML, a bounded OpenClipboard retry, paragraph-aware HTML, and
extra metrics (characters without spaces, speaking time, ESO 350 fit, the
French pace under Auto-detect).

Headless: no network, no real clipboard, no Tk window.
"""
import json
import pathlib
import sys
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import plume  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "plume.py").read_text(encoding="utf-8")
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")

NOTE = ("Textual comparison across languages; not an assessment of translation "
        "accuracy. Line endings are normalised for display; a difference only "
        "in the final trailing newline is not shown.")
# v1.94's exact output, pinned so the default stays byte-for-byte the same.
GOLDEN_HELLO = (
    "# Translation comparison\n\n" + NOTE + "\n\n```diff\n--- Submitted source\n"
    "+++ Selected translation\n@@ -1,2 +1,2 @@\n-Hello\n-World\n+Bonjour\n"
    "+le monde\n```\n")
GOLDEN_SAME = "# Translation comparison\n\n" + NOTE + "\n\nNo textual differences.\n"
GOLDEN_FENCE = (
    "# Translation comparison\n\n" + NOTE + "\n\n`````diff\n--- Submitted source\n"
    "+++ Selected translation\n@@ -1 +1 @@\n-a ```b```\n+a ````c````\n`````\n")


def md(before, after):
    return plume.format_inline_word_diff_markdown(before, after)


class TestTokensAndSegments(unittest.TestCase):
    def test_elisions_and_contractions_stay_whole(self):
        tokens = plume._diff_tokens("l'ami d’abord aujourd'hui don't")
        for word in ("l'ami", "d’abord", "aujourd'hui", "don't"):
            self.assertIn(word, tokens)

    def test_punctuation_and_spaces_are_their_own_tokens(self):
        self.assertEqual(plume._diff_tokens("Hi,  you!?"),
                         ["Hi", ",", "  ", "you", "!", "?"])

    def test_line_endings_normalised(self):
        self.assertEqual(plume._diff_tokens("a\r\nb\rc"), ["a", "\n", "b", "\n", "c"])

    def test_junk_input(self):
        for junk in (None, 5, b"x"):
            self.assertEqual(plume._diff_tokens(junk), [])

    def test_identical_text_is_one_equal_segment(self):
        self.assertEqual(plume.inline_diff_segments("a b", "a b"),
                         [("equal", "a b", "a b")])

    def test_neighbouring_changes_fold_into_one(self):
        segs = plume.inline_diff_segments("a b c", "x y z")
        self.assertEqual(segs, [("change", "a b c", "x y z")])

    def test_unchanged_words_split_changes(self):
        segs = plume.inline_diff_segments("I recieve the mail tomorow",
                                          "I receive the mail tomorrow")
        self.assertEqual([tag for tag, _o, _n in segs],
                         ["equal", "change", "equal", "change"])

    def test_segments_rebuild_both_texts(self):
        before, after = "Hello there,\nmy freind!", "Hello, there\nmy friend!!"
        segs = plume.inline_diff_segments(before, after)
        self.assertEqual("".join(o for _t, o, _n in segs), before)
        self.assertEqual("".join(n for _t, _o, n in segs), after)

    def test_huge_input_is_one_change_not_a_slow_match(self):
        big = "word " * (plume.INLINE_DIFF_MAX_TOKENS + 10)
        start = time.perf_counter()
        segs = plume.inline_diff_segments(big, big + "x")
        self.assertLess(time.perf_counter() - start, 1.0)
        self.assertEqual(len(segs), 1)


class TestMarkdownInline(unittest.TestCase):
    def test_replaced_word(self):
        self.assertEqual(md("the quick brown fox", "the slow brown fox"),
                         "the ~~quick~~ **slow** brown fox")

    def test_proofreading_example(self):
        self.assertEqual(
            md("I recieve teh mail tomorow.", "I receive the mail tomorrow."),
            "I ~~recieve teh~~ **receive the** mail ~~tomorow~~ **tomorrow**.")

    def test_deleted_punctuation(self):
        self.assertEqual(md("Hello, world", "Hello world"), "Hello~~,~~ world")

    def test_inserted_word(self):
        self.assertEqual(md("see you", "see you soon"), "see you **soon**")

    def test_deleted_word_keeps_one_space(self):
        self.assertEqual(md("the very big dog", "the big dog"), "the ~~very~~ big dog")

    def test_contraction_shown_whole(self):
        self.assertEqual(md("dont worry", "don't worry"), "~~dont~~ **don't** worry")

    def test_identical_text_has_no_marks(self):
        self.assertEqual(md("same text", "same text"), "same text")

    def test_whitespace_only_change_is_not_marked(self):
        self.assertEqual(md("a  b", "a b"), "a b")

    def test_user_markup_is_escaped(self):
        out = md("Use *stars* and _lines_", "Use *stars* and _line_")
        self.assertIn("\\*stars\\*", out)
        self.assertNotIn("**stars", out)

    def test_marks_never_span_lines(self):
        out = md("one\ntwo", "uno\ndos")
        for line in out.split("\n"):
            self.assertEqual(line.count("~~") % 2, 0, line)
            self.assertEqual(line.count("**") % 2, 0, line)

    def test_line_starts_cannot_become_lists_or_headings(self):
        self.assertTrue(md("- item", "- items").startswith("\\-"))
        self.assertTrue(md("1. one", "1. uno").startswith("1\\."))
        self.assertIn("\\#", md("# tag", "# tags"))

    def test_lines_are_kept(self):
        self.assertEqual(md("line one\nline two", "line one\nline 2"),
                         "line one\nline ~~two~~ **2**")


class TestHtmlAndPlainInline(unittest.TestCase):
    def test_html_marks_and_escaping(self):
        out = plume.format_inline_word_diff_html("a <b> c", "a <i> c")
        self.assertTrue(out.startswith("<p>") and out.endswith("</p>"))
        # Only the letter changed: the brackets stay, escaped, outside the marks.
        self.assertIn("a &lt;<del style=", out)
        self.assertIn(">b</del> <ins style=", out)
        self.assertIn(">i</ins>&gt; c", out)
        self.assertNotIn("<b>", out)
        self.assertNotIn("<i>", out)

    def test_html_newlines_become_br(self):
        out = plume.format_inline_word_diff_html("one\ntwo", "one\n2")
        self.assertIn("<br>", out)
        self.assertNotIn("\n", out)

    def test_html_identical(self):
        self.assertEqual(plume.format_inline_word_diff_html("x & y", "x & y"),
                         "<p>x &amp; y</p>")

    def test_plain_uses_word_diff_convention(self):
        self.assertEqual(
            plume.format_inline_word_diff_plain("I recieve it", "I receive it"),
            "I [-recieve-] {+receive+} it")

    def test_plain_keeps_text_unescaped(self):
        self.assertEqual(plume.format_inline_word_diff_plain("*a* b", "*a* c"),
                         "*a* [-b-] {+c+}")


class TestProofreadingChanged(unittest.TestCase):
    def test_changes(self):
        self.assertTrue(plume.proofreading_changed("teh cat", "the cat"))
        self.assertTrue(plume.proofreading_changed("hi ,you", "hi, you"))

    def test_no_change(self):
        self.assertFalse(plume.proofreading_changed("the cat", "the cat"))
        self.assertFalse(plume.proofreading_changed("the  cat\n", "the cat"))

    def test_blank_before_means_no_correction(self):
        for blank in ("", "   ", None, 4):
            self.assertFalse(plume.proofreading_changed(blank, "the cat"))


class TestExportDiff(unittest.TestCase):
    def test_default_is_byte_identical_to_v194(self):
        self.assertEqual(plume.export_translation_diff("Hello\r\nWorld",
                                                       "Bonjour\nle monde"),
                         GOLDEN_HELLO)
        self.assertEqual(plume.export_translation_diff("same", "same"), GOLDEN_SAME)
        self.assertEqual(plume.export_translation_diff("a ```b```", "a ````c````"),
                         GOLDEN_FENCE)

    def test_unknown_style_is_unified(self):
        self.assertEqual(plume.export_translation_diff(
            "Hello\nWorld", "Bonjour\nle monde", style="fancy"), GOLDEN_HELLO)

    def test_inline_style(self):
        out = plume.export_translation_diff("teh cat", "the cat", style="inline")
        self.assertIn("## Word changes", out)
        self.assertIn("~~teh~~ **the** cat", out)
        self.assertNotIn("```diff", out)

    def test_both_style(self):
        out = plume.export_translation_diff("teh cat", "the cat", style="both")
        self.assertLess(out.index("## Word changes"), out.index("## Line changes"))
        self.assertIn("```diff", out)

    def test_no_differences_in_every_style(self):
        for style in plume.DIFF_STYLES:
            self.assertEqual(plume.export_translation_diff("x", "x", style=style),
                             GOLDEN_SAME)

    def test_custom_title_is_escaped(self):
        out = plume.export_translation_diff("a", "b", title="My *title*")
        self.assertTrue(out.startswith("# My \\*title\\*\n"))


class TestComparisonExport(unittest.TestCase):
    def test_without_correction_matches_the_default(self):
        self.assertEqual(plume.export_comparison_markdown(
            "Hello\nWorld", "Bonjour\nle monde", ""), GOLDEN_HELLO)
        self.assertEqual(plume.export_comparison_markdown(
            "Hello\nWorld", "Bonjour\nle monde", "Hello\n World "), GOLDEN_HELLO)

    def test_with_correction(self):
        out = plume.export_comparison_markdown(
            "I receive the mail.", "Je reçois le courrier.", "I recieve teh mail.")
        self.assertTrue(out.startswith("# Translation comparison\n\n"))
        self.assertLess(out.index("## English corrections"),
                        out.index("## Source and translation"))
        self.assertIn("~~recieve teh~~ **receive the**", out)
        self.assertIn("```diff", out)
        self.assertIn("+Je reçois le courrier.", out)
        self.assertIn("Removed words are struck through", out)

    def test_corrections_with_identical_translation_text(self):
        out = plume.export_comparison_markdown("same", "same", "sme")
        self.assertIn("## English corrections", out)
        self.assertTrue(out.endswith("No textual differences.\n"))


class TestComparisonClipboard(unittest.TestCase):
    def test_line_diff_html(self):
        out = plume.format_unified_diff_html("Hello <you>", "Bonjour <toi>")
        self.assertTrue(out.startswith("<pre"))
        self.assertIn("-Hello &lt;you&gt;", out)
        self.assertIn("#fee2e2", out)
        self.assertIn("#dcfce7", out)

    def test_line_diff_html_without_differences(self):
        self.assertEqual(plume.format_unified_diff_html("x", "x"),
                         "<p>No textual differences.</p>")

    def test_with_correction(self):
        fragment, plain = plume.build_comparison_clipboard(
            "I receive it.", "Je le reçois.", "I recieve it.")
        self.assertIn("English corrections", fragment)
        self.assertIn("<del", fragment)
        self.assertIn("Source and translation", fragment)
        self.assertTrue(plain.startswith("English corrections\nI [-recieve-] {+receive+} it."))
        self.assertIn("+++ Selected translation", plain)

    def test_without_correction(self):
        fragment, plain = plume.build_comparison_clipboard("Hi", "Salut", "")
        self.assertNotIn("English corrections", fragment)
        self.assertTrue(plain.startswith("Source and translation\n"))

    def test_plain_never_holds_a_null(self):
        _fragment, plain = plume.build_comparison_clipboard("a", "b", "c")
        self.assertNotIn("\x00", plain)


class _FakeUser32:
    def __init__(self, succeed_on):
        self.calls = 0
        self.succeed_on = succeed_on

    def OpenClipboard(self, _hwnd):  # noqa: N802 - Win32 name
        self.calls += 1
        return 1 if self.succeed_on and self.calls >= self.succeed_on else 0


class TestClipboardRetry(unittest.TestCase):
    def test_first_try(self):
        user32, sleeps = _FakeUser32(1), []
        self.assertTrue(plume._open_clipboard_with_retry(user32, 1, sleep=sleeps.append))
        self.assertEqual((user32.calls, sleeps), (1, []))

    def test_succeeds_on_the_third_try(self):
        user32, sleeps = _FakeUser32(3), []
        self.assertTrue(plume._open_clipboard_with_retry(user32, 1, sleep=sleeps.append))
        self.assertEqual(user32.calls, 3)
        self.assertEqual(sleeps, [plume.CLIPBOARD_OPEN_RETRY_DELAY] * 2)

    def test_gives_up_without_a_trailing_sleep(self):
        user32, sleeps = _FakeUser32(None), []
        self.assertFalse(plume._open_clipboard_with_retry(user32, 1, sleep=sleeps.append))
        self.assertEqual(user32.calls, plume.CLIPBOARD_OPEN_ATTEMPTS)
        self.assertEqual(len(sleeps), plume.CLIPBOARD_OPEN_ATTEMPTS - 1)

    def test_total_wait_is_bounded(self):
        self.assertLessEqual(
            (plume.CLIPBOARD_OPEN_ATTEMPTS - 1) * plume.CLIPBOARD_OPEN_RETRY_DELAY, 0.05)

    def test_at_least_one_attempt(self):
        user32 = _FakeUser32(1)
        self.assertTrue(plume._open_clipboard_with_retry(user32, 1, attempts=0,
                                                         sleep=lambda _s: None))

    def test_copy_uses_the_retry(self):
        body = SRC.split("def copy_html_to_windows_clipboard", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("_open_clipboard_with_retry(user32, hwnd)", body)
        self.assertNotIn("user32.OpenClipboard(hwnd)", body)

    def test_off_windows_or_without_a_window_still_false(self):
        self.assertFalse(plume.copy_html_to_windows_clipboard("<p>x</p>", "x", None))


class TestParagraphHtml(unittest.TestCase):
    def test_single_paragraph_matches_the_old_output(self):
        text = "Bonjour <toi>\net à demain"
        self.assertEqual(plume.format_plain_text_to_html(text),
                         "<p>{}</p>".format(plume.html.escape(text).replace("\n", "<br>")))

    def test_blank_lines_start_paragraphs(self):
        self.assertEqual(plume.format_plain_text_to_html("One\ntwo\n\n\nThree"),
                         "<p>One<br>two</p><p>Three</p>")

    def test_whitespace_only_blank_line_and_crlf(self):
        self.assertEqual(plume.format_plain_text_to_html("A\r\n \r\nB"),
                         "<p>A</p><p>B</p>")

    def test_empty(self):
        for value in ("", "\n\n", None):
            self.assertEqual(plume.format_plain_text_to_html(value), "<p></p>")


class TestMetrics(unittest.TestCase):
    def test_old_keys_unchanged(self):
        m = plume.text_metrics(" ".join(["word"] * 200))
        self.assertEqual((m["characters"], m["words"], m["reading_seconds"]),
                         (999, 200, 60))
        m = plume.text_metrics("Hello there, friend.")
        self.assertEqual((m["characters"], m["words"], m["reading_seconds"]), (20, 3, 1))

    def test_new_keys(self):
        m = plume.text_metrics("Hello there, friend.", plume.ENGLISH)
        self.assertEqual(m["characters_no_spaces"], 18)
        self.assertEqual(m["language_used"], plume.ENGLISH)
        self.assertTrue(m["eso_chat_fits"])
        self.assertEqual(m["speaking_seconds"], 1)

    def test_auto_detect_picks_the_french_pace(self):
        text = "Bonjour, je suis là et tu viens ce soir avec nous ? " * 20
        auto = plume.text_metrics(text, None)
        self.assertEqual(auto["language_used"], plume.FRENCH)
        self.assertEqual(auto["reading_seconds"],
                         plume.text_metrics(text, plume.FRENCH)["reading_seconds"])
        self.assertGreater(auto["reading_seconds"],
                           plume.text_metrics(text, plume.ENGLISH)["reading_seconds"])

    def test_explicit_language_wins(self):
        text = "Bonjour, je suis là et tu viens ce soir ?"
        self.assertEqual(plume.text_metrics(text, plume.ENGLISH)["language_used"],
                         plume.ENGLISH)

    def test_auto_detect_english_stays_english(self):
        self.assertEqual(plume.text_metrics("See you tonight at the dungeon",
                                            None)["language_used"], plume.ENGLISH)

    def test_long_unspaced_text_uses_the_character_pace(self):
        url = "https://example.com/" + "x" * 600
        m = plume.text_metrics(url, plume.ENGLISH)
        self.assertEqual(m["words"], 1)
        self.assertEqual(m["reading_seconds"],
                         int(round(len(url) / float(plume.CHARS_PER_MINUTE_EN) * 60)))

    def test_ordinary_prose_keeps_the_word_estimate(self):
        text = "The quick brown fox jumps over the lazy dog. " * 30
        m = plume.text_metrics(text, plume.ENGLISH)
        self.assertEqual(m["reading_seconds"],
                         int(round(m["words"] / float(plume.WORDS_PER_MINUTE_EN) * 60)))

    def test_speaking_is_slower_than_reading(self):
        m = plume.text_metrics("word " * 300, plume.ENGLISH)
        self.assertGreater(m["speaking_seconds"], m["reading_seconds"])

    def test_eso_fit_boundary(self):
        self.assertTrue(plume.text_metrics("x" * 350)["eso_chat_fits"])
        self.assertFalse(plume.text_metrics("x" * 351)["eso_chat_fits"])

    def test_junk_input(self):
        for junk in (None, 5, b"abc"):
            m = plume.text_metrics(junk)
            self.assertEqual((m["characters"], m["words"]), (0, 0))

    def test_detection_reads_only_a_sample(self):
        text = "Hello my friend " * 5000
        with mock.patch.object(plume, "looks_like_french", return_value=False) as seen:
            plume.text_metrics(text, None)
        self.assertLessEqual(len(seen.call_args[0][0]), plume.METRICS_DETECT_SAMPLE_CHARS)


class TestMetricsLabel(unittest.TestCase):
    def test_default_is_unchanged(self):
        m = plume.text_metrics(" ".join(["word"] * 200))
        self.assertEqual(plume.format_metrics_label(m),
                         "999 characters · 200 words · ~1 min to read")
        self.assertEqual(plume.format_metrics_label(plume.text_metrics("")),
                         "0 characters · 0 words · empty")

    def test_old_three_key_dicts_still_work_with_options(self):
        label = plume.format_metrics_label(
            {"characters": 10, "words": 2, "reading_seconds": 5},
            show_no_spaces=True, show_speaking=True, show_eso=True)
        self.assertEqual(label, "10 characters · 2 words · ~5 s to read")

    def test_without_spaces(self):
        label = plume.format_metrics_label(plume.text_metrics("a b c"),
                                           show_no_spaces=True)
        self.assertTrue(label.startswith("5 characters (3 without spaces) ·"))
        label = plume.format_metrics_label(plume.text_metrics("abc"),
                                           show_no_spaces=True)
        self.assertNotIn("without spaces", label)

    def test_speaking(self):
        label = plume.format_metrics_label(plume.text_metrics("word " * 300),
                                           show_speaking=True)
        self.assertTrue(label.endswith("~2 min to speak"))
        self.assertNotIn("speak", plume.format_metrics_label(
            plume.text_metrics(""), show_speaking=True))

    def test_eso_window(self):
        def label(n):
            return plume.format_metrics_label(plume.text_metrics("x" * n), show_eso=True)
        self.assertNotIn("ESO", label(249))
        self.assertTrue(label(250).endswith("250/350 ESO"))
        self.assertTrue(label(412).endswith("412/350 ESO"))
        self.assertTrue(label(999).endswith("999/350 ESO"))
        self.assertNotIn("ESO", label(1000))
        self.assertNotIn("ESO", plume.format_metrics_label(plume.text_metrics("x" * 300)))


@GUI
class TestAppWiring(unittest.TestCase):
    def _app(self, pre=""):
        app = types.SimpleNamespace(
            _current_main="Je reçois le courrier.", _current_result={"x": 1},
            _result_source_text="I receive the mail.", _pre_correction_text=pre,
            export_diff_var=mock.Mock(), _copy=mock.Mock(), advisory=mock.Mock(),
            winfo_id=lambda: 1234, _refresh_status=mock.Mock(),
            _export_current_diff=mock.Mock(), _copy_current_diff_as_html=mock.Mock(),
        )
        for name in ("_on_diff_menu", "_copy_rich"):
            setattr(app, name, types.MethodType(getattr(plume.PlumeApp, name), app))
        return app

    def test_menu_dispatches_and_resets(self):
        app = self._app()
        app._on_diff_menu(plume.DIFF_MENU_SAVE)
        app._export_current_diff.assert_called_once()
        app._on_diff_menu(plume.DIFF_MENU_COPY_HTML)
        app._copy_current_diff_as_html.assert_called_once()
        app.export_diff_var.set.assert_called_with(plume.DIFF_MENU_PLACEHOLDER)
        app._on_diff_menu("junk")
        self.assertEqual(app._export_current_diff.call_count, 1)

    def test_copy_rich_reports_html(self):
        app = self._app()
        with mock.patch.object(plume, "copy_html_to_windows_clipboard", return_value=True):
            app._copy_rich("<p>x</p>", "x")
        app._copy.assert_not_called()
        app._refresh_status.assert_called_with(state=plume.COPIED_HTML_STATUS)

    def test_copy_rich_falls_back_and_says_so(self):
        app = self._app()
        with mock.patch.object(plume, "copy_html_to_windows_clipboard", return_value=False):
            app._copy_rich("<p>x</p>", "x")
        app._copy.assert_called_once_with("x")
        app._refresh_status.assert_called_with(state=plume.COPIED_PLAIN_STATUS)

    def test_copy_diff_uses_the_proofreading_text(self):
        app = self._app(pre="I recieve teh mail.")
        app._copy_rich = mock.Mock()
        plume.PlumeApp._copy_current_diff_as_html(app)
        fragment, plain = app._copy_rich.call_args[0]
        self.assertIn("English corrections", fragment)
        self.assertIn("[-recieve teh-] {+receive the+}", plain)

    def test_copy_diff_needs_a_result(self):
        app = self._app()
        app._current_result = None
        app._copy_rich = mock.Mock()
        plume.PlumeApp._copy_current_diff_as_html(app)
        app._copy_rich.assert_not_called()

    def test_export_writes_the_comparison(self):
        app = self._app(pre="I recieve teh mail.")
        with mock.patch.object(plume.filedialog, "asksaveasfilename",
                               return_value="out.md"), \
                mock.patch.object(plume, "write_text_atomic") as write:
            plume.PlumeApp._export_current_diff(app)
        content = write.call_args[0][1]
        self.assertIn("## English corrections", content)

    def test_export_without_correction_is_the_old_file(self):
        app = self._app()
        with mock.patch.object(plume.filedialog, "asksaveasfilename",
                               return_value="out.md"), \
                mock.patch.object(plume, "write_text_atomic") as write:
            plume.PlumeApp._export_current_diff(app)
        self.assertEqual(write.call_args[0][1], plume.export_translation_diff(
            "I receive the mail.", "Je reçois le courrier."))


class TestProofreadingStateWiring(unittest.TestCase):
    """The pre-correction text rides with the result it produced."""

    def _body(self, name):
        return SRC.split("def {}(".format(name), 1)[1].split("\n        def ", 1)[0]

    def test_correction_hands_it_to_the_next_translate(self):
        body = self._body("_deliver_correction")
        self.assertIn("self._pending_pre_correction = (", body)
        self.assertLess(body.index("_pending_pre_correction"), body.index("self._translate()"))

    def test_translate_captures_and_clears_it_at_once(self):
        body = self._body("_translate")
        self.assertIn("pre_correction = self._pending_pre_correction\n"
                      "            self._pending_pre_correction = \"\"", body)
        self.assertLess(body.index("_pending_pre_correction = \"\""),
                        body.index("str(self.translate_btn.cget(\"state\"))"))
        self.assertIn("pre_correction=pre_correction", body)

    def test_deliver_keeps_it_with_the_result(self):
        body = self._body("_deliver")
        self.assertIn("self._pre_correction_text = (", body)
        self.assertLess(body.index("self._result_source_text = snap_text"),
                        body.index("self._pre_correction_text = ("))

    def test_cleared_with_the_result_and_on_history_reopen(self):
        self.assertIn('self._pre_correction_text = ""', self._body("_clear_results"))
        self.assertIn('self._pre_correction_text = ""  # history keeps no proofreading', SRC)

    def test_undo_clear_brings_it_back(self):
        self.assertIn('"pre_correction_text": getattr(self, "_pre_correction_text", "")', SRC)
        self.assertIn('self._pre_correction_text = snap.get("pre_correction_text", "")', SRC)


class TestLayoutWiring(unittest.TestCase):
    def test_export_diff_is_a_fixed_width_menu(self):
        row = SRC.split("self.export_diff_btn = ctk.CTkOptionMenu(", 1)[1][:500]
        actions = row.split("values=[", 1)[1].split("]", 1)[0]
        self.assertEqual(
            [item.strip() for item in actions.split(",") if item.strip()],
            ["DIFF_MENU_SAVE", "DIFF_MENU_COPY_HTML", "DIFF_MENU_COPY_MD"],
        )
        self.assertIn("dynamic_resizing=False", row)
        width = int(row.split("width=", 1)[1].split(",", 1)[0])
        self.assertLessEqual(width, 99)  # the row had 14 px spare at 1000 px

    def test_input_label_shows_characters_without_spaces(self):
        body = SRC.split("def _on_input_change(", 1)[1][:700]
        self.assertIn("show_no_spaces=True", body)
        self.assertIn("{DIR_FR_EN: FRENCH, DIR_EN_FR: ENGLISH}", body)

    def test_result_label_speaking_and_eso(self):
        self.assertIn("show_speaking=True, show_eso=french", SRC)


class TestVersion(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(plume.APP_VERSION, "2.07")


if __name__ == "__main__":
    unittest.main()
