# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""Unit tests for tools/ocr_poc.py, the ESO chat OCR proof of concept.

Tesseract is never run: every call goes through a fake runner. Images are
synthetic and made with Pillow; those tests are skipped when Pillow is not
installed (CI installs only requirements.txt). No network.

Run from the project root:

    python -m unittest discover -s tests -v
"""

import contextlib
import csv
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[1] / "tools" / "ocr_poc.py"
_spec = importlib.util.spec_from_file_location("ocr_poc", _TOOL)
ocr_poc = importlib.util.module_from_spec(_spec)
sys.modules["ocr_poc"] = ocr_poc  # dataclasses look the module up by name
_spec.loader.exec_module(ocr_poc)

try:
    from PIL import Image, ImageDraw
    HAVE_PIL = True
except ImportError:  # pragma: no cover - CI installs only requirements.txt
    HAVE_PIL = False

needs_pil = unittest.skipUnless(HAVE_PIL, "Pillow is not installed")

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TSV_HEADER = ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\t"
              "left\ttop\twidth\theight\tconf\ttext")


def tsv_for(text, conf=95.0, block=1):
    """Build Tesseract-style TSV for text (one TSV line per text line)."""
    rows = [TSV_HEADER,
            "1\t1\t0\t0\t0\t0\t0\t0\t300\t60\t-1\t",
            "2\t1\t{0}\t0\t0\t0\t0\t0\t300\t60\t-1\t".format(block),
            "3\t1\t{0}\t1\t0\t0\t0\t0\t300\t60\t-1\t".format(block)]
    for line_no, line in enumerate(text.split("\n"), 1):
        rows.append("4\t1\t{0}\t1\t{1}\t0\t0\t0\t300\t20\t-1\t".format(block, line_no))
        for word_no, word in enumerate(line.split(), 1):
            rows.append("5\t1\t{0}\t1\t{1}\t{2}\t0\t0\t10\t10\t{3}\t{4}".format(
                block, line_no, word_no, conf, word))
    return "\n".join(rows) + "\n"


class FakeRunner:
    """Stands in for subprocess.run and records every call."""

    def __init__(self, langs=("eng", "fra", "osd"), respond=None):
        self.langs = langs
        self.respond = respond or (lambda args, data: tsv_for("salut"))
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        if "--list-langs" in args:
            out = 'List of available languages in "C:/t/tessdata/" ({0}):\n{1}\n'.format(
                len(self.langs), "\n".join(self.langs))
            return subprocess.CompletedProcess(args, 0, out.encode(), b"")
        if "--version" in args:
            return subprocess.CompletedProcess(
                args, 0, b"tesseract v5.5.0.20241111\n leptonica-1.85.0\n", b"")
        reply = self.respond(args, kwargs.get("input"))
        if isinstance(reply, BaseException):
            raise reply
        return subprocess.CompletedProcess(args, 0, reply.encode("utf-8"), b"")

    def ocr_calls(self):
        return [c for c in self.calls if "stdin" in c[0]]


def run_main(argv, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ocr_poc.main(argv, **kwargs)
    return code, out.getvalue(), err.getvalue()


def make_result(sample, pipeline="grey", psm=6, lang="fra", truth="Je ne peux pas venir",
                text=None, seconds=0.5, error=""):
    """A matrix result scored the way run_matrix scores it."""
    text = truth if text is None else text
    score = None if error else ocr_poc.score_text(truth, text)
    return ocr_poc.Result(sample=sample, pipeline=pipeline, psm=psm, lang=lang,
                          text="" if error else text, mean_conf=None if error else 90.0,
                          min_conf=None if error else 80.0, prep_seconds=0.0,
                          ocr_seconds=seconds, score=score, error=error)


# ---------------------------------------------------------------------------
# Tesseract command line and runner
# ---------------------------------------------------------------------------

class TesseractArgumentTests(unittest.TestCase):
    def test_args_are_a_list_reading_stdin_and_writing_tsv_to_stdout(self):
        args = ocr_poc.build_tesseract_args("C:/t/tesseract.exe", "fra+eng", 7)
        self.assertEqual(args, ["C:/t/tesseract.exe", "stdin", "stdout",
                                "-l", "fra+eng", "--psm", "7", "tsv"])

    def test_ocr_call_uses_no_shell_a_timeout_and_png_on_stdin(self):
        runner = FakeRunner()
        tess = ocr_poc.Tesseract("C:/t/tesseract.exe", timeout=7.5, runner=runner)
        png = PNG_SIGNATURE + b"fake"
        tess.ocr_tsv(png, "fra", 6)
        args, kwargs = runner.calls[-1]
        self.assertIsInstance(args, list)
        self.assertFalse(kwargs.get("shell", False))
        self.assertEqual(kwargs["timeout"], 7.5)
        self.assertEqual(kwargs["input"], png)
        self.assertEqual(kwargs["stdout"], subprocess.PIPE)
        self.assertEqual(kwargs["stderr"], subprocess.PIPE)
        if os.name == "nt":
            self.assertTrue(kwargs["creationflags"] & 0x08000000)  # CREATE_NO_WINDOW
        else:
            self.assertEqual(kwargs.get("creationflags", 0), 0)

    def test_ocr_call_returns_decoded_tsv(self):
        runner = FakeRunner(respond=lambda a, d: tsv_for("là-bas"))
        tess = ocr_poc.Tesseract("t.exe", runner=runner)
        self.assertIn("là-bas", tess.ocr_tsv(PNG_SIGNATURE, "fra", 6))

    def test_timeout_raises_ocr_timeout(self):
        runner = FakeRunner(respond=lambda a, d: subprocess.TimeoutExpired(a, 3))
        tess = ocr_poc.Tesseract("t.exe", timeout=3, runner=runner)
        with self.assertRaises(ocr_poc.OcrTimeout):
            tess.ocr_tsv(PNG_SIGNATURE, "fra", 6)

    def test_non_zero_exit_raises_ocr_failed(self):
        def runner(args, **kwargs):
            return subprocess.CompletedProcess(args, 1, b"", b"Error opening data file\n")
        tess = ocr_poc.Tesseract("t.exe", runner=runner)
        with self.assertRaises(ocr_poc.OcrFailed) as ctx:
            tess.ocr_tsv(PNG_SIGNATURE, "fra", 6)
        self.assertIn("Error opening data file", str(ctx.exception))

    def test_missing_executable_raises_ocr_failed(self):
        def runner(args, **kwargs):
            raise FileNotFoundError(2, "The system cannot find the file specified")
        tess = ocr_poc.Tesseract("t.exe", runner=runner)
        with self.assertRaises(ocr_poc.OcrFailed):
            tess.ocr_tsv(PNG_SIGNATURE, "fra", 6)

    def test_list_languages_parses_the_list(self):
        tess = ocr_poc.Tesseract("t.exe", runner=FakeRunner(langs=("eng", "fra", "osd")))
        self.assertEqual(tess.list_languages(), {"eng", "fra", "osd"})

    def test_list_languages_call_has_no_stdin_and_no_shell(self):
        runner = FakeRunner()
        ocr_poc.Tesseract("t.exe", runner=runner).list_languages()
        args, kwargs = runner.calls[-1]
        self.assertEqual(args, ["t.exe", "--list-langs"])
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertFalse(kwargs.get("shell", False))
        self.assertIn("timeout", kwargs)

    def test_list_languages_reads_stderr_from_older_versions(self):
        def runner(args, **kwargs):
            return subprocess.CompletedProcess(
                args, 0, b"", b"List of available languages (2):\neng\nfra\n")
        self.assertEqual(ocr_poc.Tesseract("t.exe", runner=runner).list_languages(),
                         {"eng", "fra"})

    def test_parse_list_langs_skips_the_heading(self):
        text = 'List of available languages in "C:/x/" (3):\neng\nfra\nscript/Latin\n'
        self.assertEqual(ocr_poc.parse_list_langs(text), {"eng", "fra", "script/Latin"})

    def test_missing_languages_checks_each_component(self):
        self.assertEqual(ocr_poc.missing_languages(["fra", "fra+eng"], {"eng"}), ["fra"])
        self.assertEqual(ocr_poc.missing_languages(["fra+eng"], {"eng", "fra"}), [])
        self.assertEqual(ocr_poc.missing_languages(["fra+eng"], set()), ["fra", "eng"])

    def test_version_is_the_first_line(self):
        tess = ocr_poc.Tesseract("t.exe", runner=FakeRunner())
        self.assertEqual(tess.version(), "tesseract v5.5.0.20241111")


class FindTesseractTests(unittest.TestCase):
    def test_explicit_path_wins(self):
        found = ocr_poc.find_tesseract("D:/ocr/tesseract.exe", which=lambda n: "C:/bin/tesseract.exe",
                                       isfile=lambda p: True)
        self.assertEqual(found, "D:/ocr/tesseract.exe")

    def test_explicit_path_that_does_not_exist_is_an_error(self):
        with self.assertRaises(ocr_poc.TesseractNotFound) as ctx:
            ocr_poc.find_tesseract("D:/nope/tesseract.exe", which=lambda n: "C:/bin/t.exe",
                                   isfile=lambda p: False)
        self.assertIn("D:/nope/tesseract.exe", str(ctx.exception))

    def test_path_comes_before_the_default_location(self):
        found = ocr_poc.find_tesseract(None, which=lambda n: "C:/bin/tesseract.exe",
                                       isfile=lambda p: True)
        self.assertEqual(found, "C:/bin/tesseract.exe")

    def test_default_location_is_the_last_resort(self):
        default = ocr_poc.DEFAULT_TESSERACT_PATH
        found = ocr_poc.find_tesseract(None, which=lambda n: None, isfile=lambda p: p == default)
        self.assertEqual(found, default)

    def test_nothing_found_returns_none(self):
        self.assertIsNone(ocr_poc.find_tesseract(None, which=lambda n: None, isfile=lambda p: False))


# ---------------------------------------------------------------------------
# TSV parsing
# ---------------------------------------------------------------------------

class TsvParsingTests(unittest.TestCase):
    def test_words_rebuild_lines_in_reading_order(self):
        parsed = ocr_poc.parse_tsv(tsv_for("bon, on y va ?\nje prends mon cheval !"))
        self.assertEqual(parsed.text, "bon, on y va ?\nje prends mon cheval !")
        self.assertEqual(parsed.words, 10)  # "!" is its own TSV word

    def test_confidence_averages_word_rows_only(self):
        tsv = "\n".join([
            TSV_HEADER,
            "1\t1\t0\t0\t0\t0\t0\t0\t9\t9\t-1\t",
            "4\t1\t1\t1\t1\t0\t0\t0\t9\t9\t-1\t",
            "5\t1\t1\t1\t1\t1\t0\t0\t9\t9\t90.5\tsalut",
            "5\t1\t1\t1\t1\t2\t0\t0\t9\t9\t69.5\ttoi",
            "5\t1\t1\t1\t1\t3\t0\t0\t9\t9\t-1\t?",
        ])
        parsed = ocr_poc.parse_tsv(tsv)
        self.assertEqual(parsed.text, "salut toi ?")
        self.assertAlmostEqual(parsed.mean_conf, 80.0)
        self.assertAlmostEqual(parsed.min_conf, 69.5)

    def test_blank_word_rows_are_ignored(self):
        tsv = "\n".join([
            TSV_HEADER,
            "5\t1\t1\t1\t1\t1\t0\t0\t9\t9\t95\t ",
            "5\t1\t1\t1\t1\t2\t0\t0\t9\t9\t95\t",
            "5\t1\t1\t1\t1\t3\t0\t0\t9\t9\t60\torage",
        ])
        parsed = ocr_poc.parse_tsv(tsv)
        self.assertEqual(parsed.text, "orage")
        self.assertEqual(parsed.words, 1)
        self.assertAlmostEqual(parsed.mean_conf, 60.0)

    def test_empty_output_has_no_text_and_no_confidence(self):
        for tsv in ("", TSV_HEADER + "\n", TSV_HEADER + "\n1\t1\t0\t0\t0\t0\t0\t0\t9\t9\t-1\t\n"):
            parsed = ocr_poc.parse_tsv(tsv)
            self.assertEqual(parsed.text, "")
            self.assertIsNone(parsed.mean_conf)
            self.assertIsNone(parsed.min_conf)
            self.assertEqual(parsed.words, 0)

    def test_a_new_block_starts_a_new_line(self):
        tsv = tsv_for("première") + tsv_for("seconde", block=2).split("\n", 1)[1]
        self.assertEqual(ocr_poc.parse_tsv(tsv).text, "première\nseconde")

    def test_malformed_rows_are_skipped(self):
        tsv = TSV_HEADER + "\nnot\ta\trow\n5\t1\t1\t1\t1\t1\t0\t0\t9\t9\tabc\tmot\n"
        self.assertEqual(ocr_poc.parse_tsv(tsv).text, "")


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

class EditDistanceTests(unittest.TestCase):
    def test_levenshtein(self):
        self.assertEqual(ocr_poc.levenshtein("kitten", "sitting"), 3)
        self.assertEqual(ocr_poc.levenshtein("", "abc"), 3)
        self.assertEqual(ocr_poc.levenshtein("abc", ""), 3)
        self.assertEqual(ocr_poc.levenshtein(["je", "ne", "sais"], ["je", "sais"]), 1)

    def test_character_error_rate(self):
        self.assertEqual(ocr_poc.error_rate("salut", "salut"), 0.0)
        self.assertAlmostEqual(ocr_poc.error_rate("abcd", "abxd"), 0.25)
        self.assertEqual(ocr_poc.error_rate("", ""), 0.0)
        self.assertEqual(ocr_poc.error_rate("", "x"), 1.0)

    def test_word_error_rate(self):
        self.assertAlmostEqual(
            ocr_poc.error_rate("je ne peux pas".split(), "je peux pas".split()), 0.25)


class NormalisationTests(unittest.TestCase):
    def test_curly_and_straight_apostrophes_match(self):
        self.assertEqual(ocr_poc.normalise("l’épée"), ocr_poc.normalise("l'épée"))
        self.assertEqual(ocr_poc.normalise("l‘ami ʼ"), "l'ami '")

    def test_curly_double_quotes_become_straight(self):
        self.assertEqual(ocr_poc.normalise("“oui”"), '"oui"')

    def test_whitespace_collapses_and_trims(self):
        self.assertEqual(ocr_poc.normalise("  la  porte\n est\tlà  "), "la porte est là")

    def test_non_breaking_spaces_and_space_before_high_punctuation(self):
        self.assertEqual(ocr_poc.normalise("là\u00a0! quoi\u202f? hein :)"), "là! quoi? hein:)")
        self.assertEqual(ocr_poc.normalise("là !"), ocr_poc.normalise("là!"))

    def test_case_and_accents_are_kept(self):
        self.assertEqual(ocr_poc.normalise("Être"), "Être")

    def test_score_separates_raw_and_normalised_rates(self):
        score = ocr_poc.score_text("prête à l'attaque !", "prête  à l’attaque!")
        self.assertGreater(score.cer_raw, 0.0)
        self.assertGreater(score.wer_raw, 0.0)
        self.assertEqual(score.cer_norm, 0.0)
        self.assertEqual(score.wer_norm, 0.0)
        self.assertEqual(score.char_edits, 0)


class AccentTests(unittest.TestCase):
    def test_dropped_accents_are_counted(self):
        self.assertEqual(ocr_poc.accent_errors("être là", "etre la"), 2)

    def test_wrong_accent_is_counted(self):
        self.assertEqual(ocr_poc.accent_errors("é", "è"), 1)
        self.assertEqual(ocr_poc.accent_errors("ça", "ca"), 1)

    def test_case_change_alone_is_not_an_accent_error(self):
        self.assertEqual(ocr_poc.accent_errors("Être", "Être"), 0)
        self.assertEqual(ocr_poc.accent_errors("Être", "être"), 0)

    def test_unrelated_substitution_is_not_an_accent_error(self):
        self.assertEqual(ocr_poc.accent_errors("é", "x"), 0)

    def test_score_reports_accents_in_truth(self):
        score = ocr_poc.score_text("à bientôt, ça va", "a bientot, ça va")
        self.assertEqual(score.accent_errors, 2)
        self.assertEqual(score.accents_in_truth, 3)


class NegationTests(unittest.TestCase):
    def test_missed_pas(self):
        self.assertEqual(ocr_poc.negation_changes("Je ne peux pas venir", "Je ne peux venir"),
                         (["pas"], []))

    def test_added_negation(self):
        self.assertEqual(ocr_poc.negation_changes("Je peux venir", "Je ne peux pas venir"),
                         ([], ["ne", "pas"]))

    def test_elision_with_either_apostrophe_is_the_same(self):
        self.assertEqual(ocr_poc.negation_changes("Je n’ai rien vu", "Je n'ai rien vu"), ([], []))

    def test_missed_elided_ne(self):
        self.assertEqual(ocr_poc.negation_changes("Je n'ai rien vu", "Je ai rien vu"), (["n'"], []))

    def test_plus_jamais_and_rien(self):
        self.assertEqual(ocr_poc.negation_changes("il ne vient jamais plus", "il ne vient"),
                         (["jamais", "plus"], []))
        self.assertEqual(ocr_poc.negation_changes("Rien", "Bien"), (["rien"], []))

    def test_words_that_contain_the_tokens_do_not_count(self):
        self.assertEqual(ocr_poc.negation_changes("passe une neige", "passé plusieurs pastis"),
                         ([], []))

    def test_negation_error_fails_even_a_one_letter_misread(self):
        score = ocr_poc.score_text("Je ne viens plus ce soir", "Je ne viens pIus ce soir")
        self.assertTrue(score.small_edit)
        self.assertTrue(score.negation_error)
        self.assertFalse(score.passes)


class NumberTests(unittest.TestCase):
    def test_changed_time(self):
        self.assertEqual(ocr_poc.number_changes("rdv à 20h30", "rdv à 20h50"),
                         (["20h30"], ["20h50"]))

    def test_digit_read_from_a_letter_is_an_added_number(self):
        self.assertEqual(ocr_poc.number_changes("salut", "sa1ut"), ([], ["1"]))

    def test_same_numbers(self):
        self.assertEqual(ocr_poc.number_changes("3 potions à 1,5 or", "3 potions a 1,5 or"),
                         ([], []))

    def test_score_flags_number_error(self):
        score = ocr_poc.score_text("on part dans 10 minutes pour le donjon",
                                   "on part dans 16 minutes pour le donjon")
        self.assertTrue(score.small_edit)
        self.assertTrue(score.number_error)
        self.assertFalse(score.passes)


class SenderLabelTests(unittest.TestCase):
    def test_english_says_label(self):
        self.assertEqual(
            ocr_poc.split_sender_label("[Mira Of Testvale] says: salut, prête pour le raid ?"),
            ("[Mira Of Testvale] says: ", "salut, prête pour le raid ?"))

    def test_misread_brackets_and_colon(self):
        for text in ("|Mira Of Testvale] says; salut", "[Mira Of Testvale says: salut",
                     "lMira Of Testvale] says: salut", "(Mira Of Testvale) says salut"):
            self.assertEqual(ocr_poc.split_sender_label(text)[1], "salut", text)

    def test_channel_and_name_with_a_colon(self):
        self.assertEqual(ocr_poc.split_sender_label("[Zone] [Bob]: on y va ?")[1], "on y va ?")

    def test_french_interface_label(self):
        self.assertEqual(ocr_poc.split_sender_label("[Bob] dit : salut")[1], "salut")

    def test_wrapped_message_keeps_its_second_line(self):
        self.assertEqual(ocr_poc.split_sender_label("[Bob] says: on part !\ntout de suite")[1],
                         "on part !\ntout de suite")

    def test_text_without_a_label_is_unchanged(self):
        for text in ("il dit que oui", "on rentre :)", "salut : ça va ?", ""):
            self.assertEqual(ocr_poc.split_sender_label(text), ("", text), text)

    def test_score_strips_the_label_when_the_truth_has_none(self):
        score = ocr_poc.score_text("le pont est fermé.",
                                   "[Mira Of Testvale] says: le pont est fermé.")
        self.assertTrue(score.label_stripped)
        self.assertEqual(score.cer_raw, 0.0)

    def test_score_compares_the_label_when_the_truth_has_one(self):
        score = ocr_poc.score_text("[Bob] says: le pont", "[Bob] says: le pont")
        self.assertFalse(score.label_stripped)
        self.assertEqual(score.cer_raw, 0.0)
        score = ocr_poc.score_text("[Bob] says: le pont", "le pont")
        self.assertGreater(score.cer_raw, 0.0)


class PassRuleTests(unittest.TestCase):
    def test_one_wrong_letter_is_one_small_edit(self):
        score = ocr_poc.score_text("Salut tout le monde", "SaIut tout le monde")
        self.assertTrue(score.small_edit)
        self.assertTrue(score.passes)

    def test_one_word_needing_two_letters_is_one_small_edit(self):
        score = ocr_poc.score_text("tu veux venir", "tu veux vemr")
        self.assertEqual(score.char_edits, 2)
        self.assertTrue(score.small_edit)
        self.assertTrue(score.passes)

    def test_merged_words_are_one_small_edit(self):
        self.assertTrue(ocr_poc.score_text("le pont", "lepont").small_edit)

    def test_a_misread_mark_with_its_space_is_one_small_edit(self):
        score = ocr_poc.score_text("on y va ! tu viens avec nous", "on y va | tu viens avec nous")
        self.assertEqual((score.char_edits, score.word_edits, score.corrections), (2, 2, 1))
        self.assertTrue(score.small_edit)

    def test_two_separate_misreads_in_one_word_are_two_corrections(self):
        score = ocr_poc.score_text("fortement", "fcrtemeut")
        self.assertEqual(score.corrections, 2)
        self.assertFalse(score.small_edit)

    def test_one_run_of_four_edits_is_not_small(self):
        score = ocr_poc.score_text("je ne peux pas venir", "je ne peux venir")
        self.assertEqual(score.corrections, 1)
        self.assertFalse(score.small_edit)

    def test_two_wrong_words_in_a_short_message_fail(self):
        score = ocr_poc.score_text("le pont est de nouveau ouvert.", "Ie pont est cle nouveau ouvert.")
        self.assertFalse(score.small_edit)
        self.assertFalse(score.passes)

    def test_long_message_under_five_percent_passes_without_being_one_edit(self):
        truth = "on se retrouve devant la banque de Vivec pour le donjon de ce soir"
        hyp = truth.replace("retrouve", "retrouue").replace("banque", "bauque")
        score = ocr_poc.score_text(truth, hyp)
        self.assertLessEqual(score.cer_norm, 0.05)
        self.assertFalse(score.small_edit)
        self.assertTrue(score.passes)

    def test_empty_reading_fails(self):
        self.assertFalse(ocr_poc.score_text("le pont", "").passes)


# ---------------------------------------------------------------------------
# Samples, discovery and the command line
# ---------------------------------------------------------------------------

def write_sample(folder, name, truth, png=None):
    Path(folder, name + ".png").write_bytes(png if png is not None else PNG_SIGNATURE + b"x")
    if truth is not None:
        Path(folder, name + ".txt").write_text(truth, encoding="utf-8")


class SampleLoadingTests(unittest.TestCase):
    def test_pairs_png_and_truth_in_numeric_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_sample(tmp, "msg10", "dix")
            write_sample(tmp, "msg2", "deux")
            write_sample(tmp, "msg01", "un")
            Path(tmp, "notes.png").write_bytes(b"x")  # not a sample name
            samples, warnings = ocr_poc.load_samples(tmp)
        self.assertEqual([s.name for s in samples], ["msg01", "msg2", "msg10"])
        self.assertEqual([s.truth for s in samples], ["un", "deux", "dix"])
        self.assertEqual(warnings, [])

    def test_bom_and_trailing_newline_are_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_sample(tmp, "msg01", None)
            Path(tmp, "msg01.txt").write_bytes("\ufeffsalut, ça va ?\r\n".encode("utf-8"))
            samples, _ = ocr_poc.load_samples(tmp)
        self.assertEqual(samples[0].truth, "salut, ça va ?")

    def test_text_after_a_blank_line_is_a_note_not_truth(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_sample(tmp, "msg01", None)
            Path(tmp, "msg01.txt").write_bytes(
                b"bonne chance \xc3\xa0 tous !\r\n\r\nGood luck, everyone!\r\n")
            write_sample(tmp, "msg02", "on part !\ntout de suite")
            samples, _ = ocr_poc.load_samples(tmp)
        self.assertEqual(samples[0].truth, "bonne chance à tous !")
        self.assertEqual(samples[1].truth, "on part !\ntout de suite")

    def test_missing_empty_or_unreadable_truth_is_skipped_with_a_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_sample(tmp, "msg01", None)
            write_sample(tmp, "msg02", "  \n")
            write_sample(tmp, "msg03", None)
            Path(tmp, "msg03.txt").write_bytes(b"\xff\xfe\x00bad")
            write_sample(tmp, "msg04", "bon")
            samples, warnings = ocr_poc.load_samples(tmp)
        self.assertEqual([s.name for s in samples], ["msg04"])
        self.assertEqual(len(warnings), 3)
        self.assertTrue(any("msg01.txt" in w for w in warnings))

    def test_missing_folder_gives_no_samples(self):
        self.assertEqual(ocr_poc.load_samples(Path(tempfile.gettempdir(), "no-such-plume-dir")),
                         ([], []))


class CommandLineTests(unittest.TestCase):
    def test_defaults_cover_the_whole_matrix(self):
        args = ocr_poc.parse_args([])
        self.assertEqual(args.psm, [6, 7, 11])
        self.assertEqual(args.langs, ["fra", "fra+eng"])
        self.assertEqual(args.pipelines, list(ocr_poc.PIPELINES))
        self.assertEqual(Path(args.samples), ocr_poc.DEFAULT_SAMPLES_DIR)

    def test_every_requested_technique_is_in_some_pipeline(self):
        steps = {step for chain in ocr_poc.PIPELINES.values() for step in chain}
        self.assertTrue({"grey", "x2", "x3", "auto", "thresh", "otsu", "inv", "key",
                         "margin"} <= steps)
        self.assertEqual(ocr_poc.PIPELINES["original"], ())

    def test_options_narrow_the_matrix(self):
        args = ocr_poc.parse_args(["--pipelines", "grey,original", "--psm", "6",
                                   "--langs", "fra", "--timeout", "5"])
        self.assertEqual(args.pipelines, ["grey", "original"])
        self.assertEqual(args.psm, [6])
        self.assertEqual(args.langs, ["fra"])
        self.assertEqual(args.timeout, 5.0)

    def test_bad_options_are_usage_errors(self):
        for argv in (["--pipelines", "grey,sparkle"], ["--psm", "2"], ["--psm", "14"],
                     ["--psm", "six"], ["--langs", "fra;rm"], ["--timeout", "0"]):
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as ctx:
                ocr_poc.parse_args(argv)
            self.assertEqual(ctx.exception.code, 2, argv)

    def test_unknown_pipeline_message_lists_valid_names(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            ocr_poc.parse_args(["--pipelines", "sparkle"])
        self.assertIn("grey-x3", err.getvalue())

    def test_missing_samples_folder_prints_instructions(self):
        missing = Path(tempfile.gettempdir(), "plume-no-ocr-samples-here")
        code, out, err = run_main(["--samples", str(missing)], runner=FakeRunner())
        self.assertEqual(code, ocr_poc.EXIT_NO_SAMPLES)
        self.assertIn("msg01.png", out + err)
        self.assertIn("msg01.txt", out + err)

    def test_empty_samples_folder_prints_instructions(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run_main(["--samples", tmp], runner=FakeRunner())
            self.assertEqual(os.listdir(tmp), [])
        self.assertEqual(code, ocr_poc.EXIT_NO_SAMPLES)
        self.assertIn("msg01.png", out + err)

    def test_images_without_truth_print_instructions(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_sample(tmp, "msg01", None)
            code, out, err = run_main(["--samples", tmp], runner=FakeRunner())
        self.assertEqual(code, ocr_poc.EXIT_NO_SAMPLES)
        self.assertIn("msg01.txt", out + err)

    def test_missing_tesseract_exits_cleanly_with_advice(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_sample(tmp, "msg01", "salut")
            code, out, err = run_main(["--samples", tmp], runner=FakeRunner(),
                                      which=lambda n: None, isfile=lambda p: False)
        self.assertEqual(code, ocr_poc.EXIT_NO_TESSERACT)
        self.assertIn("--tesseract", out + err)
        self.assertIn(ocr_poc.DEFAULT_TESSERACT_PATH, out + err)

    def test_explicit_tesseract_that_is_missing_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_sample(tmp, "msg01", "salut")
            code, out, err = run_main(["--samples", tmp, "--tesseract", "D:/x/tesseract.exe"],
                                      runner=FakeRunner(), which=lambda n: None,
                                      isfile=lambda p: False)
        self.assertEqual(code, ocr_poc.EXIT_NO_TESSERACT)
        self.assertIn("D:/x/tesseract.exe", out + err)

    def test_missing_french_exits_cleanly_with_advice(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_sample(tmp, "msg01", "salut")
            code, out, err = run_main(["--samples", tmp, "--tesseract", "C:/t/tesseract.exe"],
                                      runner=FakeRunner(langs=("eng", "osd")),
                                      which=lambda n: None, isfile=lambda p: True)
        self.assertEqual(code, ocr_poc.EXIT_NO_TESSERACT)
        self.assertIn("fra", out + err)
        self.assertNotIn("Traceback", out + err)

    def test_tesseract_that_will_not_list_languages_exits_cleanly(self):
        def runner(args, **kwargs):
            raise subprocess.TimeoutExpired(args, 30)
        with tempfile.TemporaryDirectory() as tmp:
            write_sample(tmp, "msg01", "salut")
            code, out, err = run_main(["--samples", tmp, "--tesseract", "C:/t/tesseract.exe"],
                                      runner=runner, which=lambda n: None, isfile=lambda p: True)
        self.assertEqual(code, ocr_poc.EXIT_NO_TESSERACT)


# ---------------------------------------------------------------------------
# Image preprocessing (synthetic images)
# ---------------------------------------------------------------------------

@needs_pil
class PreprocessingTests(unittest.TestCase):
    def setUp(self):
        # White "text" bar on a dark background, plus one bright orange patch.
        self.img = Image.new("RGB", (40, 20), (30, 40, 30))
        draw = ImageDraw.Draw(self.img)
        draw.rectangle([5, 8, 25, 11], fill=(250, 250, 250))
        draw.rectangle([30, 2, 35, 6], fill=(240, 120, 20))

    def test_grey(self):
        self.assertEqual(ocr_poc.apply_pipeline(self.img, "grey").mode, "L")

    def test_lanczos_upscale(self):
        self.assertEqual(ocr_poc.apply_pipeline(self.img, "grey-x2").size, (80, 40))
        self.assertEqual(ocr_poc.apply_pipeline(self.img, "grey-x3").size, (120, 60))

    def test_inversion_gives_dark_text_on_a_pale_background(self):
        out = ocr_poc.apply_pipeline(self.img, "grey-x3-auto-inv")
        self.assertLess(out.getpixel((45, 28)), 60)     # text, now dark
        self.assertGreater(out.getpixel((3, 3)), 200)   # background, now pale

    def test_autocontrast_stretches_a_narrow_range(self):
        grey = Image.new("L", (10, 10), 100)
        grey.paste(140, (0, 0, 5, 10))
        lo, hi = ocr_poc.STEPS["auto"](grey).getextrema()
        self.assertEqual((lo, hi), (0, 255))

    def test_global_threshold_is_binary_and_keeps_white_text(self):
        out = ocr_poc.STEPS["thresh"](self.img.convert("L"))
        self.assertEqual(set(out.histogram()[1:255]), {0})
        self.assertEqual(out.getpixel((10, 9)), 255)
        self.assertEqual(out.getpixel((32, 4)), 0)       # orange is below the level

    def test_otsu_level_splits_a_bimodal_histogram(self):
        hist = [0] * 256
        hist[40], hist[210] = 900, 100
        level = ocr_poc.otsu_level(hist)
        self.assertTrue(40 <= level < 210, level)

    def test_otsu_level_of_an_empty_or_flat_histogram(self):
        self.assertEqual(ocr_poc.otsu_level([0] * 256), 127)
        flat = [0] * 256
        flat[90] = 50
        self.assertEqual(ocr_poc.otsu_level(flat), 127)

    def test_otsu_threshold_binarises(self):
        out = ocr_poc.STEPS["otsu"](self.img.convert("L"))
        self.assertEqual(out.getpixel((10, 9)), 255)
        self.assertEqual(out.getpixel((2, 2)), 0)

    def test_colour_key_keeps_pale_bright_text_only(self):
        out = ocr_poc.STEPS["key"](self.img)
        self.assertEqual(out.mode, "L")
        self.assertEqual(out.getpixel((10, 9)), 0)       # white text -> black
        self.assertEqual(out.getpixel((32, 4)), 255)     # bright orange dropped
        self.assertEqual(out.getpixel((2, 2)), 255)      # dark background dropped

    def test_colour_key_hue_window_keeps_a_coloured_channel(self):
        blue = Image.new("RGB", (4, 4), (90, 150, 250))  # ~218 degrees, saturated, bright
        self.assertEqual(ocr_poc.colour_key(blue).getpixel((1, 1)), 255)
        kept = ocr_poc.colour_key(blue, hue_windows=((218, 15),))
        self.assertEqual(kept.getpixel((1, 1)), 0)

    def test_margin_uses_the_background_colour(self):
        pale = Image.new("L", (10, 10), 250)
        out = ocr_poc.STEPS["margin"](pale)
        self.assertEqual(out.size, (10 + 2 * ocr_poc.MARGIN_PX, 10 + 2 * ocr_poc.MARGIN_PX))
        self.assertEqual(out.getpixel((0, 0)), 250)
        dark = ocr_poc.STEPS["margin"](self.img)
        self.assertLess(sum(dark.getpixel((0, 0))), 150)

    def test_every_pipeline_produces_a_png(self):
        for name in ocr_poc.PIPELINES:
            data = ocr_poc.png_bytes(ocr_poc.apply_pipeline(self.img, name))
            self.assertTrue(data.startswith(PNG_SIGNATURE), name)

    def test_unknown_pipeline_raises(self):
        with self.assertRaises(KeyError):
            ocr_poc.apply_pipeline(self.img, "sparkle")


# ---------------------------------------------------------------------------
# Ranking, recommendation and reports
# ---------------------------------------------------------------------------

class RankingTests(unittest.TestCase):
    def test_perfect_fast_configuration_ranks_first_and_meets_the_bar(self):
        results = [make_result("msg01", "grey", 6), make_result("msg02", "grey", 6),
                   make_result("msg01", "original", 6, text="Je ne peux venir"),
                   make_result("msg02", "original", 6)]
        ranked = ocr_poc.summarise(results)
        self.assertEqual((ranked[0].pipeline, ranked[0].passed), ("grey", 2))
        self.assertTrue(ranked[0].meets_bar)
        self.assertEqual(ranked[1].negation_errors, 1)
        self.assertFalse(ranked[1].meets_bar)

    def test_accent_errors_break_a_tie_before_cer(self):
        truth = "on se retrouve là ! on y va"
        results = [make_result("msg01", "key-x3", 11, "fra+eng", truth=truth,
                               text=truth.replace("là", "la")),
                   make_result("msg01", "key-x3", 11, "fra", truth=truth, seconds=0.6,
                               text=truth.replace("là !", "là |"))]
        ranked = ocr_poc.summarise(results)
        self.assertEqual([s.lang for s in ranked], ["fra", "fra+eng"])
        self.assertLess(ranked[1].mean_cer, ranked[0].mean_cer)  # CER alone would flip it

    def test_accent_errors_in_failed_readings_do_not_count(self):
        truth = "les écuries sont fermées ce soir !"
        junk = "Pa Ies ecu rics sont ferrnees ce s | 7 tt"
        results = [make_result("msg01", "grey-x3-thresh-inv", 11, truth=truth),
                   make_result("msg02", "grey-x3-thresh-inv", 11, truth=truth, text=junk),
                   make_result("msg01", "grey-x3-thresh-inv", 6, truth=truth),
                   make_result("msg02", "grey-x3-thresh-inv", 6, truth=truth, text=junk + " xx yy")]
        self.assertGreater(results[1].score.accent_errors, 0)
        ranked = ocr_poc.summarise(results)
        self.assertEqual([s.accent_errors for s in ranked], [0, 0])
        self.assertEqual(ranked[0].psm, 11)  # lower CER wins once accents tie

    def test_slow_configuration_misses_the_bar(self):
        ranked = ocr_poc.summarise([make_result("msg01", seconds=2.5)])
        self.assertFalse(ranked[0].meets_bar)
        self.assertEqual(ranked[0].passed, 1)

    def test_ninety_percent_of_samples_must_pass(self):
        results = [make_result("msg%02d" % i) for i in range(1, 10)]
        results.append(make_result("msg10", text="Je ne veux pas courir"))
        self.assertTrue(ocr_poc.summarise(results)[0].meets_bar)
        results[0] = make_result("msg01", text="Je ne veux pas courir")
        self.assertFalse(ocr_poc.summarise(results)[0].meets_bar)

    def test_errors_count_as_failures(self):
        ranked = ocr_poc.summarise([make_result("msg01", error="timeout")])
        self.assertEqual((ranked[0].passed, ranked[0].errors), (0, 1))
        self.assertEqual(ranked[0].mean_cer, 1.0)
        self.assertFalse(ranked[0].meets_bar)

    def test_fallback_rescues_the_samples_the_primary_misses(self):
        wrong = "Je ne peux pas courir"  # fails on CER, keeps the negation
        results = [
            make_result("msg01", "grey"), make_result("msg02", "grey"),
            make_result("msg03", "grey", text=wrong),
            make_result("msg01", "grey-x3-auto-inv", text=wrong),
            make_result("msg02", "grey-x3-auto-inv"), make_result("msg03", "grey-x3-auto-inv"),
            make_result("msg01", "key-x3"), make_result("msg02", "key-x3"),
            make_result("msg03", "key-x3", text=wrong),
        ]
        rec = ocr_poc.recommend(ocr_poc.summarise(results), results)
        self.assertEqual(rec.primary.pipeline, "grey")   # three-way tie, so by name
        # key-x3 removes background but misses msg03 too; grey-x3-auto-inv reads it.
        self.assertEqual(rec.fallback.pipeline, "grey-x3-auto-inv")
        self.assertIn("passes 1 of the 1 sample(s) the primary misses (msg03)",
                      rec.fallback_reason)

    def test_fallback_when_the_primary_passes_everything_suppresses_background(self):
        results = [make_result("msg01", "grey-x3-auto-inv"),
                   make_result("msg01", "grey-x2", seconds=0.6),
                   make_result("msg01", "key-x3-margin", seconds=0.9)]
        rec = ocr_poc.recommend(ocr_poc.summarise(results), results)
        self.assertEqual(rec.primary.pipeline, "grey-x3-auto-inv")
        self.assertEqual(rec.fallback.pipeline, "key-x3-margin")

    def test_fallback_comes_from_another_pipeline_family(self):
        results = [make_result("msg01", "key-x3-margin", seconds=0.4),
                   make_result("msg01", "key-x3", seconds=0.45),
                   make_result("msg01", "grey-x2-auto-inv", seconds=0.5),
                   make_result("msg01", "grey-x3-thresh-inv", seconds=0.9)]
        rec = ocr_poc.recommend(ocr_poc.summarise(results), results)
        self.assertEqual(rec.primary.pipeline, "key-x3-margin")
        # key-x3 is the same family (margin only); the threshold is a different way
        # of removing the background.
        self.assertEqual(rec.fallback.pipeline, "grey-x3-thresh-inv")

    def test_no_results_no_recommendation(self):
        rec = ocr_poc.recommend([], [])
        self.assertIsNone(rec.primary)
        self.assertIsNone(rec.fallback)

    def test_truth_that_matches_nothing_is_flagged(self):
        results = [make_result("msg01", truth="The bridge is closed.", text="le pont est fermé."),
                   make_result("msg02", truth="le pont", text="le pont")]
        warnings = ocr_poc.truth_mismatch_warnings(results)
        self.assertEqual(len(warnings), 1)
        self.assertIn("msg01", warnings[0])


class ReportTests(unittest.TestCase):
    def _write(self, folder):
        samples = [ocr_poc.Sample("msg01", Path(folder, "msg01.png"), "Je ne peux pas venir"),
                   ocr_poc.Sample("msg02", Path(folder, "msg02.png"), "Je ne peux pas venir")]
        results = [make_result("msg01", "grey", 6), make_result("msg02", "grey", 6),
                   make_result("msg01", "grey", 7, text="Je ne peux venir"),
                   make_result("msg02", "grey", 7, error="timeout")]
        summaries = ocr_poc.summarise(results)
        rec = ocr_poc.recommend(summaries, results)
        meta = {"tesseract": "C:/t/tesseract.exe", "version": "tesseract v5.5.0",
                "pipelines": ["grey"], "psms": [6, 7], "langs": ["fra"], "timeout": 30.0,
                "warnings": ["msg09.png: no msg09.txt ground truth; skipped."]}
        return ocr_poc.write_reports(folder, samples, results, summaries, rec, meta)

    def test_reports_are_written_into_the_samples_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            md_path, csv_path = self._write(tmp)
            self.assertEqual(Path(md_path), Path(tmp, "ocr_report.md"))
            self.assertEqual(Path(csv_path), Path(tmp, "ocr_report.csv"))
            self.assertEqual(sorted(os.listdir(tmp)), ["ocr_report.csv", "ocr_report.md"])
            md = Path(md_path).read_text(encoding="utf-8")
            with open(csv_path, encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
        for heading in ("## Recommendation", "## Ranking", "## Per pipeline", "## Per sample"):
            self.assertIn(heading, md)
        self.assertIn("grey --psm 6 -l fra", md)
        self.assertIn("msg09.png", md)
        self.assertIn("Je ne peux pas venir", md)        # truth quoted inside the folder
        self.assertEqual(len(rows), 4)
        by_psm = {(r["sample"], r["psm"]): r for r in rows}
        self.assertEqual(by_psm[("msg01", "7")]["negation_missed"], "pas")
        self.assertEqual(by_psm[("msg02", "7")]["error"], "timeout")
        self.assertEqual(by_psm[("msg01", "6")]["passes"], "yes")
        self.assertEqual(by_psm[("msg01", "6")]["ocr_text"], "Je ne peux pas venir")


@needs_pil
class EndToEndTests(unittest.TestCase):
    TRUTH = "Je ne peux pas venir à 20h30 !"

    def _samples(self, folder):
        for name in ("msg01", "msg02"):
            img = Image.new("RGB", (120, 30), (40, 50, 40))
            ImageDraw.Draw(img).rectangle([10, 12, 100, 16], fill=(250, 250, 250))
            img.save(Path(folder, name + ".png"))
            Path(folder, name + ".txt").write_text(self.TRUTH, encoding="utf-8")

    def _respond(self, args, data):
        self.assertTrue(data.startswith(PNG_SIGNATURE))
        psm = args[args.index("--psm") + 1]
        if psm == "6":
            return tsv_for("[Mira Of Testvale] says: " + self.TRUTH)
        if psm == "7":
            return tsv_for(self.TRUTH.replace(" pas", ""))
        return subprocess.TimeoutExpired(args, 30)

    def test_full_run_writes_reports_and_keeps_chat_off_the_console(self):
        runner = FakeRunner(respond=self._respond)
        with tempfile.TemporaryDirectory() as tmp:
            self._samples(tmp)
            code, out, err = run_main(
                ["--samples", tmp, "--tesseract", "C:/t/tesseract.exe",
                 "--pipelines", "original,grey-x3-auto-inv", "--langs", "fra"],
                runner=runner, which=lambda n: None, isfile=lambda p: True)
            files = sorted(os.listdir(tmp))
            md = Path(tmp, "ocr_report.md").read_text(encoding="utf-8")
            with open(Path(tmp, "ocr_report.csv"), encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(code, ocr_poc.EXIT_OK, out + err)
        self.assertEqual(files, ["msg01.png", "msg01.txt", "msg02.png", "msg02.txt",
                                 "ocr_report.csv", "ocr_report.md"])
        console = out + err
        for word in ("peux", "venir", "20h30", "Testvale"):
            self.assertNotIn(word, console)
        self.assertEqual(len(runner.ocr_calls()), 2 * 2 * 3)
        self.assertEqual(len(rows), 12)
        self.assertEqual({r["error"] for r in rows if r["psm"] == "11"}, {"timeout"})
        self.assertEqual({r["negation_missed"] for r in rows if r["psm"] == "7"}, {"pas"})
        self.assertEqual({r["label_stripped"] for r in rows if r["psm"] == "6"}, {"yes"})
        self.assertIn("--psm 6 -l fra", md.split("## Recommendation", 1)[1].split("##", 1)[0])
        self.assertIn("ocr_report.md", console)

    def test_unreadable_image_is_skipped(self):
        runner = FakeRunner(respond=lambda a, d: tsv_for(self.TRUTH))
        with tempfile.TemporaryDirectory() as tmp:
            self._samples(tmp)
            Path(tmp, "msg02.png").write_bytes(b"not a png")
            code, out, err = run_main(
                ["--samples", tmp, "--tesseract", "C:/t/tesseract.exe", "--pipelines", "grey",
                 "--psm", "6", "--langs", "fra"],
                runner=runner, which=lambda n: None, isfile=lambda p: True)
            md = Path(tmp, "ocr_report.md").read_text(encoding="utf-8")
        self.assertEqual(code, ocr_poc.EXIT_OK)
        self.assertEqual(len(runner.ocr_calls()), 1)
        self.assertIn("msg02.png", md)
        self.assertIn("msg02.png", out + err)


if __name__ == "__main__":
    unittest.main()
