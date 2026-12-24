# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""Unit tests for plume_ocr.py, Capture chat's local half (v1.83).

Nothing real is touched: no screen grab (a fake grab returns a synthetic
image), no Tesseract (a fake runner stands in for subprocess.run) and no
network. Chat lines and names are invented. Tests that need Pillow skip
when it is missing (CI installs only requirements.txt).

Run from the project root:

    python -m unittest discover -s tests -v
"""

import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import plume_ocr  # noqa: E402
from tools import ocr_poc  # noqa: E402

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - Pillow is optional
    Image = ImageDraw = None

needs_pillow = unittest.skipIf(Image is None, "Pillow is not installed")

TESSERACT = r"C:\Tools\Tesseract-OCR\tesseract.exe"


def tsv_for(lines):
    """Tesseract TSV for the given lines of words (level-5 rows only)."""
    rows = ["level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop"
            "\twidth\theight\tconf\ttext"]
    for line_no, line in enumerate(lines, start=1):
        for word_no, word in enumerate(line.split(), start=1):
            rows.append("5\t1\t1\t1\t{0}\t{1}\t0\t0\t10\t10\t91.5\t{2}".format(
                line_no, word_no, word))
    return "\n".join(rows) + "\n"


class FakeRunner:
    """Stands in for subprocess.run and records every call."""

    def __init__(self, stdout="", returncode=0, stderr="", exc=None):
        self.stdout, self.returncode, self.stderr, self.exc = (
            stdout, returncode, stderr, exc)
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        if self.exc is not None:
            raise self.exc
        return subprocess.CompletedProcess(
            args, self.returncode, self.stdout.encode("utf-8"),
            self.stderr.encode("utf-8"))


def chat_image(width=120, height=40):
    """A dark crop with a pale bar where the text would be."""
    img = Image.new("RGB", (width, height), (40, 50, 60))
    ImageDraw.Draw(img).rectangle((10, 12, 100, 26), fill=(235, 235, 235))
    return img


class TestRectangleMaths(unittest.TestCase):
    SCREEN = (1920, 1080)

    def test_drag_in_any_direction_gives_the_same_box(self):
        expected = (100, 200, 400, 260)
        for start, end in (((100, 200), (400, 260)), ((400, 260), (100, 200)),
                           ((100, 260), (400, 200)), ((400, 200), (100, 260))):
            self.assertEqual(
                plume_ocr.selection_to_bbox(start, end, self.SCREEN, self.SCREEN),
                expected)

    def test_drag_past_the_screen_edge_is_clamped(self):
        self.assertEqual(
            plume_ocr.selection_to_bbox((1800, 1000), (2500, 1300),
                                        self.SCREEN, self.SCREEN),
            (1800, 1000, 1920, 1080))
        self.assertEqual(
            plume_ocr.selection_to_bbox((-50, -20), (30, 40), self.SCREEN, self.SCREEN),
            (0, 0, 30, 40))

    def test_scaled_display_maps_outwards_to_physical_pixels(self):
        # 125% scaling for a process that is not DPI aware: Tk sees 1536x864.
        bbox = plume_ocr.selection_to_bbox((101, 41), (203, 83), (1536, 864), self.SCREEN)
        self.assertEqual(bbox, (126, 51, 254, 104))

    def test_a_click_is_not_a_selection(self):
        self.assertIsNone(plume_ocr.selection_to_bbox(
            (300, 300), (303, 340), self.SCREEN, self.SCREEN))
        self.assertIsNone(plume_ocr.selection_to_bbox(
            (300, 300), (300, 300), self.SCREEN, self.SCREEN))

    def test_minimum_size_is_measured_in_physical_pixels(self):
        # 7 overlay pixels at 125% become 9 physical pixels: big enough.
        self.assertIsNotNone(plume_ocr.selection_to_bbox(
            (100, 100), (107, 107), (1536, 864), self.SCREEN))

    def test_zero_sizes_give_none(self):
        self.assertIsNone(plume_ocr.selection_to_bbox((0, 0), (50, 50), (0, 864), self.SCREEN))
        self.assertIsNone(plume_ocr.selection_to_bbox((0, 0), (50, 50), self.SCREEN, (0, 0)))

    def test_unscale_rect_inverts_the_mapping(self):
        self.assertEqual(
            plume_ocr.unscale_rect((125, 50, 250, 100), (1536, 864), self.SCREEN),
            (100, 40, 200, 80))
        self.assertIsNone(plume_ocr.unscale_rect((0, 0, 10, 10), (0, 0), self.SCREEN))

    def test_rects_overlap(self):
        window = (100, 100, 500, 400)
        self.assertTrue(plume_ocr.rects_overlap(window, (450, 350, 700, 600)))
        self.assertFalse(plume_ocr.rects_overlap(window, (500, 100, 700, 400)))  # touching
        self.assertFalse(plume_ocr.rects_overlap(window, (0, 500, 90, 600)))

    def test_coerce_area_accepts_a_remembered_list(self):
        self.assertEqual(plume_ocr.coerce_area([10, 700, 600, 820]), (10, 700, 600, 820))
        self.assertEqual(plume_ocr.coerce_area((10, 700, 600, 820), self.SCREEN),
                         (10, 700, 600, 820))

    def test_coerce_area_refuses_junk(self):
        for value in (None, [], [1, 2, 3], [0, 0, 100, 100, 5], "0,0,100,100",
                      [0.0, 0, 100, 100], [True, 0, 100, 100], [-5, 0, 100, 100],
                      [0, 0, 5, 100], [50, 50, 40, 100]):
            self.assertIsNone(plume_ocr.coerce_area(value), value)

    def test_coerce_area_refuses_an_area_off_the_current_screen(self):
        self.assertIsNone(plume_ocr.coerce_area([1800, 900, 2400, 1000], self.SCREEN))


class TestPipelineReuse(unittest.TestCase):
    def test_settings_are_the_measured_primary(self):
        self.assertEqual(plume_ocr.OCR_PIPELINE, "key-x3")
        self.assertEqual(plume_ocr.OCR_PSM, 11)
        self.assertEqual(plume_ocr.OCR_LANG, "fra")
        self.assertIn(plume_ocr.OCR_PIPELINE, ocr_poc.PIPELINES)
        self.assertEqual(plume_ocr.DEFAULT_TESSERACT_PATH, ocr_poc.DEFAULT_TESSERACT_PATH)

    def test_preprocess_delegates_to_the_proof_of_concept(self):
        sentinel = object()
        with mock.patch.object(ocr_poc, "apply_pipeline", return_value=sentinel) as run:
            self.assertIs(plume_ocr.preprocess("image"), sentinel)
        run.assert_called_once_with("image", "key-x3")

    def test_no_preprocessing_step_is_copied(self):
        path = os.path.join(os.path.dirname(plume_ocr.__file__), "plume_ocr.py")
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        for name in ("def colour_key", "def upscale", "def parse_tsv",
                     "class Tesseract", ".convert(\"HSV\")"):
            self.assertNotIn(name, source)

    @needs_pillow
    def test_preprocess_matches_the_measured_pipeline(self):
        img = chat_image()
        self.assertEqual(plume_ocr.preprocess(img).tobytes(),
                         ocr_poc.apply_pipeline(img, "key-x3").tobytes())
        self.assertEqual(plume_ocr.preprocess(img).size, (360, 120))


class TestTesseractCall(unittest.TestCase):
    @needs_pillow
    def test_read_image_runs_one_quiet_bounded_call(self):
        runner = FakeRunner(stdout=tsv_for(["[Corwen] says: on se voit", "demain ?"]))
        reading = plume_ocr.read_image(chat_image(), TESSERACT, runner=runner)
        self.assertEqual(reading.text, "[Corwen] says: on se voit\ndemain ?")
        self.assertEqual(len(runner.calls), 1)
        args, kwargs = runner.calls[0]
        self.assertEqual(args, [TESSERACT, "stdin", "stdout", "-l", "fra", "--psm", "11", "tsv"])
        self.assertIs(kwargs["shell"], False)
        self.assertEqual(kwargs["timeout"], plume_ocr.OCR_TIMEOUT)
        self.assertTrue(kwargs["input"].startswith(b"\x89PNG"))
        if os.name == "nt":
            self.assertEqual(kwargs["creationflags"], ocr_poc.CREATE_NO_WINDOW)

    @needs_pillow
    def test_blank_path_uses_the_standard_install(self):
        runner = FakeRunner(stdout=tsv_for(["salut"]))
        with mock.patch("shutil.which", return_value=None):  # not on PATH
            plume_ocr.read_image(chat_image(), "  ", runner=runner)
        self.assertEqual(runner.calls[0][0][0], plume_ocr.DEFAULT_TESSERACT_PATH)

    @needs_pillow
    def test_timeout_is_a_clear_message(self):
        runner = FakeRunner(exc=subprocess.TimeoutExpired(cmd="tesseract", timeout=4))
        with self.assertRaises(plume_ocr.CaptureError) as caught:
            plume_ocr.read_image(chat_image(), TESSERACT, timeout=4, runner=runner)
        self.assertEqual(str(caught.exception),
                         "Tesseract took longer than 4 s. Try a smaller area.")
        self.assertEqual(runner.calls[0][1]["timeout"], 4)

    @needs_pillow
    def test_failed_run_is_a_fixed_message(self):
        for runner in (FakeRunner(returncode=1, stderr="Error opening data file"),
                       FakeRunner(exc=OSError(2, "No such file"))):
            with self.assertRaises(plume_ocr.CaptureError) as caught:
                plume_ocr.read_image(chat_image(), TESSERACT, runner=runner)
            self.assertEqual(str(caught.exception), plume_ocr.OCR_FAILED_MESSAGE)


class TestTesseractChecks(unittest.TestCase):
    def test_missing_program_names_the_path(self):
        runner = FakeRunner()
        message = plume_ocr.check_tesseract(TESSERACT, runner=runner, isfile=lambda p: False)
        self.assertEqual(message, plume_ocr.TESSERACT_MISSING_MESSAGE.format(path=TESSERACT))
        self.assertIn("Settings", message)
        self.assertEqual(runner.calls, [])

    def test_blank_path_checks_the_standard_install(self):
        seen = []
        with mock.patch("shutil.which", return_value=None):  # not on PATH
            message = plume_ocr.check_tesseract(
                "", runner=FakeRunner(), isfile=lambda p: seen.append(p) or False)
        self.assertEqual(seen, [plume_ocr.DEFAULT_TESSERACT_PATH])
        self.assertIn(plume_ocr.DEFAULT_TESSERACT_PATH, message)

    def test_missing_french_data(self):
        runner = FakeRunner(stdout="List of available languages (2):\neng\nosd\n")
        message = plume_ocr.check_tesseract(TESSERACT, runner=runner, isfile=lambda p: True)
        self.assertEqual(message, plume_ocr.FRENCH_DATA_MISSING_MESSAGE)
        self.assertIn("fra.traineddata", message)

    def test_french_installed(self):
        runner = FakeRunner(stdout="List of available languages (3):\neng\nfra\nosd\n")
        self.assertEqual(
            plume_ocr.check_tesseract(TESSERACT, runner=runner, isfile=lambda p: True), "")
        args, kwargs = runner.calls[0]
        self.assertEqual(args, [TESSERACT, "--list-langs"])
        self.assertIs(kwargs["shell"], False)
        self.assertEqual(kwargs["timeout"], plume_ocr.CHECK_TIMEOUT)

    def test_program_that_will_not_start(self):
        runner = FakeRunner(exc=OSError(13, "Access is denied"))
        self.assertEqual(
            plume_ocr.check_tesseract(TESSERACT, runner=runner, isfile=lambda p: True),
            plume_ocr.TESSERACT_START_FAILED_MESSAGE.format(path=TESSERACT))


class TestCaptureAndRead(unittest.TestCase):
    def setUp(self):
        self.ticks = iter([10.0, 10.75])

    def clock(self):
        return next(self.ticks)

    @needs_pillow
    def test_grabs_the_box_reads_and_tidies(self):
        grabbed = []

        def grab(bbox):
            grabbed.append(bbox)
            return chat_image()

        runner = FakeRunner(stdout=tsv_for(["+", "[Ysolde] says: merci pour l'aide !"]))
        reading = plume_ocr.capture_and_read(
            [5, 600, 400, 700], TESSERACT, grab=grab, runner=runner, clock=self.clock)
        self.assertEqual(grabbed, [(5, 600, 400, 700)])
        self.assertEqual(reading.raw_text, "+\n[Ysolde] says: merci pour l'aide !")
        self.assertEqual(reading.text, "[Ysolde] says: merci pour l'aide !")
        self.assertAlmostEqual(reading.seconds, 0.75)
        self.assertEqual(reading.saved_path, "")

    @needs_pillow
    def test_nothing_is_written_without_a_debug_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = os.getcwd()
            os.chdir(tmp)
            try:
                plume_ocr.capture_and_read(
                    (0, 0, 120, 40), TESSERACT, grab=lambda bbox: chat_image(),
                    runner=FakeRunner(stdout=tsv_for(["salut"])), clock=self.clock)
            finally:
                os.chdir(before)
            self.assertEqual(os.listdir(tmp), [])

    @needs_pillow
    def test_debug_folder_keeps_a_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = plume_ocr.debug_captures_dir(tmp)
            reading = plume_ocr.capture_and_read(
                (0, 0, 120, 40), TESSERACT, debug_dir=folder,
                grab=lambda bbox: chat_image(),
                runner=FakeRunner(stdout=tsv_for(["salut"])), clock=self.clock,
                now=datetime(2026, 12, 15, 21, 30, 5))
            self.assertEqual(reading.saved_path,
                             os.path.join(folder, "capture-20261215-213005.png"))
            self.assertTrue(os.path.isfile(reading.saved_path))

    def test_debug_folder_is_under_the_ignored_samples_folder(self):
        self.assertEqual(plume_ocr.debug_captures_dir("C:\\Plume"),
                         os.path.join("C:\\Plume", "notes", "ocr_samples", "captures"))

    @needs_pillow
    def test_debug_names_never_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            when = datetime(2026, 12, 15, 9, 0, 0)
            first = plume_ocr.save_debug_capture(chat_image(), tmp, when)
            second = plume_ocr.save_debug_capture(chat_image(), tmp, when)
            self.assertNotEqual(first, second)
            self.assertTrue(second.endswith("capture-20261215-090000-2.png"))

    def test_a_debug_save_failure_never_stops_the_capture(self):
        class Unsaveable:
            def save(self, *args, **kwargs):
                raise OSError("disk full")

        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(plume_ocr.save_debug_capture(Unsaveable(), tmp), "")

    def test_grab_failure_is_a_fixed_message(self):
        def grab(bbox):
            raise OSError("screen grab failed")

        with self.assertRaises(plume_ocr.CaptureError) as caught:
            plume_ocr.grab_area((0, 0, 10, 10), grab=grab)
        self.assertEqual(str(caught.exception), plume_ocr.GRAB_FAILED_MESSAGE)

    def test_missing_pillow_is_a_clear_message(self):
        with mock.patch.object(plume_ocr, "pillow_available", return_value=False):
            with self.assertRaises(plume_ocr.CaptureError) as caught:
                plume_ocr.grab_area((0, 0, 10, 10))
        self.assertIn("pip install Pillow", str(caught.exception))


class TestTidyReading(unittest.TestCase):
    def test_noise_above_the_sender_label_is_dropped(self):
        raw = "\u00e6\n+ y\n+\n{Corwen] says: on part au donjon\ndans cinq minutes"
        self.assertEqual(plume_ocr.tidy_reading(raw),
                         "{Corwen] says: on part au donjon\ndans cinq minutes")

    def test_symbol_lines_are_dropped_anywhere(self):
        raw = "[Ysolde] says: je ne peux pas\n|\nvenir ce soir\n\u2014 *"
        self.assertEqual(plume_ocr.tidy_reading(raw),
                         "[Ysolde] says: je ne peux pas\nvenir ce soir")

    def test_wrapped_punctuation_is_kept(self):
        raw = "[Brannoc] says: tu viens avec nous\n?"
        self.assertEqual(plume_ocr.tidy_reading(raw), raw)

    def test_without_a_label_short_lines_are_kept(self):
        raw = "on se retrouve \u00e0 20h30\ny\nil faut 3 potions"
        self.assertEqual(plume_ocr.tidy_reading(raw), raw)

    def test_words_accents_and_line_breaks_are_untouched(self):
        raw = "[Ma\u00eblis] says: d\u00e9j\u00e0 l\u00e0 ?\n\u00e7a marche"
        self.assertEqual(plume_ocr.tidy_reading(raw), raw)

    def test_not_text(self):
        self.assertEqual(plume_ocr.tidy_reading(None), "")


class TestCleanupChecks(unittest.TestCase):
    SOURCE = "[Corwen] says: je ne peux pas venir a 20h30\ndesole"

    def test_accent_fixes_are_acceptable(self):
        self.assertTrue(plume_ocr.cleanup_is_acceptable(
            self.SOURCE, "[Corwen] says: je ne peux pas venir \u00e0 20h30\nd\u00e9sol\u00e9"))

    def test_dropping_a_noise_line_is_acceptable(self):
        self.assertTrue(plume_ocr.cleanup_is_acceptable(
            "|\n" + self.SOURCE, self.SOURCE))

    def test_unchanged_is_acceptable(self):
        self.assertTrue(plume_ocr.cleanup_is_acceptable(self.SOURCE, self.SOURCE))

    def test_lost_negation_is_refused(self):
        self.assertFalse(plume_ocr.cleanup_is_acceptable(
            self.SOURCE, "[Corwen] says: je peux venir \u00e0 20h30\nd\u00e9sol\u00e9"))

    def test_added_negation_is_refused(self):
        self.assertFalse(plume_ocr.cleanup_is_acceptable(
            "[Corwen] says: je viens", "[Corwen] says: je ne viens pas"))

    def test_changed_number_is_refused(self):
        self.assertFalse(plume_ocr.cleanup_is_acceptable(
            self.SOURCE, "[Corwen] says: je ne peux pas venir \u00e0 21h30\nd\u00e9sol\u00e9"))

    def test_paraphrase_is_refused(self):
        self.assertFalse(plume_ocr.cleanup_is_acceptable(
            self.SOURCE,
            "[Corwen] says: malheureusement je ne peux pas \u00eatre l\u00e0 \u00e0 20h30"))

    def test_more_lines_or_much_longer_text_is_refused(self):
        self.assertFalse(plume_ocr.cleanup_is_acceptable(
            self.SOURCE, self.SOURCE + "\nmerci"))
        self.assertFalse(plume_ocr.cleanup_is_acceptable(
            "[Corwen] says: salut", "[Corwen] says: salut tout le monde, \u00e7a va ?"))

    def test_empty_is_refused(self):
        self.assertFalse(plume_ocr.cleanup_is_acceptable(self.SOURCE, "  "))
        self.assertFalse(plume_ocr.cleanup_is_acceptable("", "salut"))
        self.assertFalse(plume_ocr.cleanup_is_acceptable(self.SOURCE, None))

    def test_meaning_changes_lists_negation_and_numbers(self):
        self.assertEqual(plume_ocr.meaning_changes("je ne viens pas", "je viens"),
                         ["ne", "pas"])
        self.assertEqual(plume_ocr.meaning_changes("vers 20h30", "vers 21h30"),
                         ["20h30", "21h30"])
        self.assertEqual(plume_ocr.meaning_changes("salut", "salut !"), [])

    def test_changed_spans_point_at_changed_and_dropped_words(self):
        raw = "|\n[Corwen] says: venir a 20h30"
        used = "[Corwen] says: venir \u00e0 20h30"
        spans = plume_ocr.changed_spans(raw, used)
        self.assertEqual([raw[a:b] for a, b in spans], ["|", "a"])

    def test_changed_word_count(self):
        self.assertEqual(plume_ocr.changed_word_count("a b c", "a b c"), 0)
        self.assertEqual(plume_ocr.changed_word_count("a b c", "a x c"), 1)
        self.assertEqual(plume_ocr.changed_word_count("| a b", "a b"), 1)
        self.assertEqual(plume_ocr.changed_word_count("a b", "a b c d"), 2)


if __name__ == "__main__":
    unittest.main()
