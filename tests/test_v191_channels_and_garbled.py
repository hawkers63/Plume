# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""v1.91: Coloured chat channels and garbled-OCR rejection in Watch.

Zone (and other channel) sender labels, tolerant of OCR misreads; the
configurable chat-colour channels; the quality gate that rejects garbled
OCR before Watch alerts; and the opt-in Watch debug log.

Every fixture is invented. The shapes come from in-game samples (one- and
two-character fragments, a stray accent in an English advert, a Cyrillic
advert read as Latin letters, chat-window chrome), never their text or
names. Headless: no Tk window, screen, network or Tesseract, and nothing is
read from the notes folder. Colour tests use small generated Pillow images.
"""
import colorsys
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest
from datetime import datetime
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import plume  # noqa: E402
import plume_ocr  # noqa: E402
from tools import ocr_poc  # noqa: E402

try:
    from PIL import Image
except ImportError:  # pragma: no cover - Pillow is optional
    Image = None

needs_pillow = unittest.skipIf(Image is None, "Pillow is not installed")
GUI = unittest.skipUnless(plume.GUI_AVAILABLE, "needs the app classes")
SRC = (ROOT / "plume.py").read_text(encoding="utf-8")
TESSERACT = r"C:\Tools\Tesseract-OCR\tesseract.exe"

# The six false alerts were one or two characters long; "se" and "é" are
# the same shape. All must be rejected.
FRAGMENTS = ("Le", "LA", "LÉ", "SA", "ré", "ù", "se", "é")

# Genuine short and longer French zone messages: all must alert.
GENUINE_FRENCH = (
    "quelqu'un pour le dolmen ?",
    "merci !",
    "besoin d'aide svp",
    "Salut tout le monde, quelqu'un pour le donjon ce soir ?",
    "oui",
    "non merci",
    "Et toi, ça va ?",
    "ça va ?",
    "on y va ?",
    "tu es là ?",
    "slt",
    "cc",
    "dolmen svp",
    "Félicitations pour ton nouveau cheval !",
    "Vous savez où est le marchand de montures ?",
    "Je suis désolé, je dois partir maintenant.",
    "c'est bon pour moi",
)


def tsv_rows(lines):
    """Tesseract TSV (level-5 rows) for lines of (word, confidence) pairs."""
    rows = ["level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop"
            "\twidth\theight\tconf\ttext"]
    for line_no, line in enumerate(lines, start=1):
        for word_no, (word, conf) in enumerate(line, start=1):
            rows.append("5\t1\t1\t1\t{0}\t{1}\t0\t0\t10\t10\t{2}\t{3}".format(
                line_no, word_no, conf, word))
    return "\n".join(rows) + "\n"


class FakeRunner:
    """Stands in for subprocess.run."""

    def __init__(self, stdout=""):
        self.stdout = stdout

    def __call__(self, args, **kwargs):
        return subprocess.CompletedProcess(args, 0, self.stdout.encode("utf-8"), b"")


def hsv_rgb(hue_deg, sat, val):
    """RGB for a hue in degrees and a saturation and value out of 255."""
    red, green, blue = colorsys.hsv_to_rgb(hue_deg / 360.0, sat / 255.0, val / 255.0)
    return tuple(int(round(c * 255)) for c in (red, green, blue))


DARK = (24, 26, 30)
PALE_TEXT = (236, 233, 222)          # pale cream, like zone chat text
GOLD_TEXT = hsv_rgb(57, 115, 205)    # gold link text
SCENERY = hsv_rgb(67, 113, 206)      # bright yellow-green light shaft
SCENERY_EDGE = hsv_rgb(63, 115, 210)


def stripes(*colours, width=8, height=8):
    """A dark image with one solid stripe per colour, left to right."""
    img = Image.new("RGB", (width * len(colours), height), DARK)
    for index, colour in enumerate(colours):
        img.paste(colour, (index * width, 0, (index + 1) * width, height))
    return img


def kept(mask, stripe, width=8):
    """True when the middle of *stripe* is kept (black) in a colour-key mask."""
    return mask.getpixel((stripe * width + width // 2, 4)) == 0


# --- (a) Zone and other channel labels -------------------------------------

class TestChannelLabels(unittest.TestCase):
    def test_clean_zone_label_is_split_from_the_message(self):
        self.assertEqual(ocr_poc.split_sender_label("[Aaa Bbb] zone: +dolmen"),
                         ("[Aaa Bbb] zone: ", "+dolmen"))

    def test_misread_zone_words_are_still_labels(self):
        for word in ("zone", "Zone", "ZONE", "once", "7onc", "zonc", "2one", "z0ne", "one"):
            text = "[Aaa Bbb] {0}: -dolmen".format(word)
            self.assertEqual(ocr_poc.split_sender_label(text)[1], "-dolmen", text)

    def test_misread_brackets_and_colons_are_tolerated(self):
        for text in ("[Player One| zone: +dolmen", "|Player One] zone: +dolmen",
                     "lPlayer One] zone: +dolmen", "[Player One zone: +dolmen",
                     "[Play: One] zone: +dolmen", "[Player One] zone; +dolmen",
                     "[Player One] zone : +dolmen", "[Player One] zone:+dolmen"):
            self.assertEqual(ocr_poc.split_sender_label(text)[1], "+dolmen", text)

    def test_a_label_alone_leaves_an_empty_message(self):
        self.assertEqual(ocr_poc.split_sender_label("[Aaa Bbb] once:"),
                         ("[Aaa Bbb] once:", ""))

    def test_other_public_channel_words(self):
        for word in ("group", "groupe", "guild", "guilde", "guild2", "officer"):
            text = "[Aaa Bbb] {0}: on y va ?".format(word)
            self.assertEqual(ocr_poc.split_sender_label(text)[1], "on y va ?", text)

    def test_input_bar_and_plain_text_are_not_labels(self):
        for text in ("Zone: +dolmen", "zone: tu viens ?", "on se voit en zone : ok",
                     "il dit que oui", "salut : ça va ?", "on rentre :)"):
            self.assertEqual(ocr_poc.split_sender_label(text), ("", text), text)

    def test_says_and_bracket_labels_are_unchanged(self):
        self.assertEqual(ocr_poc.split_sender_label("[Aaa Bbb] says: salut"),
                         ("[Aaa Bbb] says: ", "salut"))
        self.assertEqual(ocr_poc.split_sender_label("[Zone] [Bob]: on y va ?")[1],
                         "on y va ?")
        self.assertEqual(ocr_poc.split_sender_label("[Bob] dit : salut")[1], "salut")

    def test_the_fallback_without_plume_ocr_knows_zone_too(self):
        with mock.patch.object(plume, "_plume_ocr", None):
            self.assertEqual(plume._split_one_sender_label("[Aaa Bbb] 7onc: +dolmen")[1],
                             "+dolmen")
            self.assertEqual(plume._split_one_sender_label("[Aaa Bbb| zone: +dolmen")[1],
                             "+dolmen")
            self.assertEqual(plume._split_one_sender_label("Zone: +dolmen")[0], "")

    def test_tidy_reading_treats_a_zone_line_as_the_first_label(self):
        # Above the first label, a line without two letters in a row is noise.
        self.assertEqual(plume_ocr.tidy_reading("0\n+ y\n[Aaa Bbb] zone: salut"),
                         "[Aaa Bbb] zone: salut")


class TestZoneMessages(unittest.TestCase):
    def test_zone_lines_become_separate_messages(self):
        ocr = "[Aaa Bbb] zone: +dolmen\n[Ccc-Ddd] zone: -dolmen"
        self.assertEqual(plume.split_chat_messages(ocr), [
            ("[Aaa Bbb] zone:", "+dolmen"), ("[Ccc-Ddd] zone:", "-dolmen")])

    def test_wrapped_zone_lines_join_their_sender(self):
        ocr = ("[Aaa Bbb] once:\ndolmen\n"
               "[Player One] 7onc: quelqu'un pour le\ndolmen de la côte ?")
        self.assertEqual(plume.split_chat_messages(ocr), [
            ("[Aaa Bbb] once:", "dolmen"),
            ("[Player One] 7onc:", "quelqu'un pour le dolmen de la côte ?")])

    def test_the_zone_input_bar_is_still_skipped(self):
        ocr = "[Aaa Bbb] zone: salut tout le monde\nZone: je tape encore"
        self.assertEqual(plume.split_chat_messages(ocr),
                         [("[Aaa Bbb] zone:", "salut tout le monde")])

    def test_my_own_zone_message_is_skipped(self):
        ocr = "[Player One] zone: Salut, quelqu'un pour le dolmen ?"
        chosen, seen = plume.select_new_watch_message(ocr, [], ignore_sender="Player One")
        self.assertIsNone(chosen)
        self.assertEqual(len(seen), 1)

    def test_my_own_zone_message_with_misread_label_is_skipped(self):
        ocr = "[Player One| 7onc: Salut, quelqu'un pour le dolmen ?"
        chosen, _seen = plume.select_new_watch_message(ocr, [], ignore_sender="player one")
        self.assertIsNone(chosen)

    def test_someone_elses_french_zone_message_alerts(self):
        ocr = ("[Player One] zone: +dolmen\n"
               "[Aaa Bbb] zone: quelqu'un pour le dolmen ?")
        chosen, _seen = plume.select_new_watch_message(ocr, [], ignore_sender="Player One")
        self.assertEqual(chosen, "[Aaa Bbb] zone: quelqu'un pour le dolmen ?")

    def test_dolmen_calls_do_not_alert(self):
        ocr = "[Aaa Bbb] zone: +dolmen\n[Ccc-Ddd] once:\ndolmen"
        chosen, seen = plume.select_new_watch_message(ocr, [])
        self.assertIsNone(chosen)
        # Watch dedups by message text (v1.87), so both calls count once.
        self.assertEqual(seen, ["dolmen"])


# --- (b) The quality gate ----------------------------------------------------

class TestGarbledFragments(unittest.TestCase):
    def test_each_fragment_is_too_short(self):
        for body in FRAGMENTS:
            verdict = plume.assess_watch_message(body)
            self.assertFalse(verdict.accepted, body)
            self.assertIn("too-short", verdict.reasons, body)

    def test_fragments_after_a_zone_label_never_alert(self):
        for body in FRAGMENTS:
            chosen, seen = plume.select_new_watch_message("[Aaa Bbb] zone: " + body, [])
            self.assertIsNone(chosen, body)
            self.assertEqual(len(seen), 1, body)  # remembered, not judged again

    def test_function_words_alone_are_not_french(self):
        for body in ("le la", "LE SA", "de la le", "se te à"):
            verdict = plume.assess_watch_message(body)
            self.assertFalse(verdict.accepted, body)
        self.assertIn("function-words-only",
                      plume.assess_watch_message("de la le").reasons)

    def test_a_short_word_pair_needs_a_longer_word(self):
        verdict = plume.assess_watch_message("le la")
        self.assertIn("no-long-word", verdict.reasons)


class TestGarbledLines(unittest.TestCase):
    def test_a_stray_accent_in_an_english_advert_is_rejected(self):
        body = "Ôld Crafting Guild near Ébonmere, Stonevale low dues"
        self.assertTrue(plume.looks_like_french(body))  # the v1.90 weakness
        verdict = plume.assess_watch_message(body)
        self.assertFalse(verdict.accepted)
        self.assertIn("stray-accent-only", verdict.reasons)
        self.assertIsNone(plume.select_new_watch_message(body, [])[0])

    def test_one_french_word_in_an_english_line_is_not_enough(self):
        verdict = plume.assess_watch_message(
            "Ôld Crafting Guild pour Ébonmere, Stonevale low dues")
        self.assertFalse(verdict.accepted)
        self.assertIn("thin-french", verdict.reasons)

    def test_a_cyrillic_advert_read_as_latin_is_rejected(self):
        for body in ("TOPMAX BEKTOP, 3PAMKE OBYTHBIX CEPOBUK,",
                     "KPACHBIN OT-MAPH, BEPXHIA, 5/1TOMBATHBI.",
                     "OPEMKA HAT. Hpemmonha 7 OK."):
            verdict = plume.assess_watch_message(body)
            self.assertFalse(verdict.accepted, body)
        self.assertIn("few-real-words", plume.assess_watch_message(
            "TOPMAX BEKTOP, 3PAMKE OBYTHBIX CEPOBUK,").reasons)

    def test_cyrillic_letters_mixed_into_latin_words_are_rejected(self):
        body = "Gr\u0443ppa n\u0430bor pour le donjon"
        verdict = plume.assess_watch_message(body)
        self.assertFalse(verdict.accepted)
        self.assertIn("mixed-script", verdict.reasons)

    def test_an_all_cyrillic_line_is_rejected(self):
        body = "\u0413\u0418\u041b\u042c\u0414\u0418\u042f \u041d\u0410\u0411\u041e\u0420"
        verdict = plume.assess_watch_message(body)
        self.assertFalse(verdict.accepted)
        self.assertIn("symbols", verdict.reasons)

    def test_erratic_case_gibberish_is_rejected(self):
        verdict = plume.assess_watch_message("HpEmMoNhA 7 OK.")
        self.assertFalse(verdict.accepted)
        self.assertIn("garbled-words", verdict.reasons)

    def test_symbol_runs_are_rejected(self):
        verdict = plume.assess_watch_message("|| ¤ ¤ ¦ 7# °°")
        self.assertFalse(verdict.accepted)
        self.assertIn("symbols", verdict.reasons)

    def test_chat_window_chrome_is_rejected(self):
        for body in ("Chat", "New Tab", "0", "12", "Chat New Tab", "0 0 0"):
            verdict = plume.assess_watch_message(body)
            self.assertFalse(verdict.accepted, body)
            self.assertIn("chrome", verdict.reasons, body)

    def test_timestamps_are_rejected(self):
        for body in ("[21:45]", "21:45", "09h30", "(8:05:12)"):
            verdict = plume.assess_watch_message(body)
            self.assertFalse(verdict.accepted, body)
            self.assertIn("timestamp", verdict.reasons, body)

    def test_mostly_link_text_is_rejected(self):
        verdict = plume.assess_watch_message("[Recipe: Ember Bread]")
        self.assertFalse(verdict.accepted)
        self.assertIn("link-text", verdict.reasons)
        # A link inside a real French message is fine.
        self.assertTrue(plume.assess_watch_message(
            "quelqu'un a besoin de [Pierre de feu] ?").accepted)

    def test_guild_adverts_are_rejected(self):
        for body in ("Recruiting! Crafting guild with weekly raffles, Discord nights, low dues",
                     "Guilde francophone recrute : trader, discord, tombola chaque semaine"):
            verdict = plume.assess_watch_message(body)
            self.assertFalse(verdict.accepted, body)
            self.assertIn("advert", verdict.reasons, body)


class TestGenuineFrench(unittest.TestCase):
    def test_genuine_french_messages_are_accepted(self):
        for body in GENUINE_FRENCH:
            verdict = plume.assess_watch_message(body)
            self.assertTrue(verdict.accepted, (body, verdict.reasons))

    def test_genuine_french_zone_messages_alert(self):
        for body in GENUINE_FRENCH:
            ocr = "[Aaa Bbb] zone: " + body
            chosen, _seen = plume.select_new_watch_message(ocr, [])
            self.assertEqual(chosen, ocr, body)

    def test_short_chat_words_pass_the_quality_rules(self):
        for body in ("wb", "ok", "gg"):
            verdict = plume.assess_watch_message(body)
            self.assertTrue(verdict.quality_ok, (body, verdict.reasons))
            self.assertFalse(verdict.accepted, body)  # not French on their own
            self.assertIn("no-french-words", verdict.reasons, body)

    def test_english_chat_is_not_french(self):
        for body in ("Anyone want to run a dungeon?", "LF healer for vet dungeon",
                     "Thanks for the help!", "+dolmen", "gg ty"):
            self.assertFalse(plume.assess_watch_message(body).accepted, body)

    def test_existing_watch_selection_still_works(self):
        tick = ("[Corwen] says: Anyone want to run a dungeon?\n"
                "[Lira] says: Salut, tu es dispo pour le boss ?")
        chosen, _seen = plume.select_new_watch_message(tick, [])
        self.assertEqual(chosen, "[Lira] says: Salut, tu es dispo pour le boss ?")

    def test_measures_are_reported(self):
        verdict = plume.assess_watch_message("besoin d'aide svp")
        for key in ("letters", "words", "real", "symbols", "noisy", "french",
                    "conf", "low_conf"):
            self.assertIn(key, verdict.measures, key)
        self.assertEqual(verdict.measures["words"], 3)
        self.assertEqual(verdict.measures["real"], 1.0)


class TestWordConfidence(unittest.TestCase):
    def test_mostly_low_confidence_words_are_rejected(self):
        verdict = plume.assess_watch_message("salut tout le monde",
                                             word_confs=(22, 18, 35, 12))
        self.assertFalse(verdict.accepted)
        self.assertIn("low-confidence", verdict.reasons)

    def test_confident_words_pass(self):
        verdict = plume.assess_watch_message("salut tout le monde",
                                             word_confs=(91, 88, 93, 90))
        self.assertTrue(verdict.accepted)
        self.assertEqual(verdict.measures["conf"], 90.5)

    def test_one_weak_word_among_good_ones_passes(self):
        self.assertTrue(plume.assess_watch_message(
            "salut tout le monde", word_confs=(91, 12, 93, 90)).accepted)

    def test_selection_uses_the_message_words_only(self):
        ocr = "[Aaa Bbb] zone: salut tout le monde"
        chosen, _ = plume.select_new_watch_message(
            ocr, [], line_confs=[(20, 15, 10, 92, 90, 91, 89)])
        self.assertEqual(chosen, ocr)
        chosen, _ = plume.select_new_watch_message(
            ocr, [], line_confs=[(95, 95, 95, 20, 10, 15, 12)])
        self.assertIsNone(chosen)

    def test_wrapped_lines_carry_their_confidences(self):
        ocr = "[Aaa Bbb] zone: salut tout\nle monde"
        chosen, _ = plume.select_new_watch_message(
            ocr, [], line_confs=[(90, 90, 90, 20, 10), (15, 12)])
        self.assertIsNone(chosen)

    def test_misaligned_confidences_are_ignored(self):
        ocr = "[Aaa Bbb] zone: salut tout le monde"
        chosen, _ = plume.select_new_watch_message(ocr, [], line_confs=[(10,)])
        self.assertEqual(chosen, ocr)

    def test_parse_tsv_keeps_word_confidences_per_line(self):
        reading = ocr_poc.parse_tsv(tsv_rows([
            [("Chat", 97)], [("[Aaa", 80), ("Bbb]", 60), ("zone:", 90), ("salut", 88)]]))
        self.assertEqual(reading.text, "Chat\n[Aaa Bbb] zone: salut")
        self.assertEqual(reading.line_confs, ((97.0,), (80.0, 60.0, 90.0, 88.0)))

    @needs_pillow
    def test_a_capture_keeps_confidences_in_step_with_the_tidied_text(self):
        runner = FakeRunner(tsv_rows([
            [("+", 30)], [("[Aaa", 80), ("Bbb]", 60), ("zone:", 90), ("salut", 88)]]))
        reading = plume_ocr.capture_and_read(
            (0, 0, 40, 8), TESSERACT, grab=lambda bbox: stripes(PALE_TEXT, DARK),
            runner=runner)
        self.assertEqual(reading.text, "[Aaa Bbb] zone: salut")
        self.assertEqual(reading.line_confs, ((80.0, 60.0, 90.0, 88.0),))

    def test_a_watch_read_keeps_confidences_in_step_too(self):
        fake = ocr_poc.OcrText(text="+\n[Aaa Bbb] zone: salut", mean_conf=70.0,
                               min_conf=30.0, words=5,
                               line_confs=((30.0,), (80.0, 60.0, 90.0, 88.0)))
        with mock.patch.object(plume_ocr, "read_image", return_value=fake):
            _sig, reading = plume_ocr.capture_and_read_if_changed(
                (0, 0, 100, 50), "t.exe", previous_sig=None,
                grab=mock.Mock(return_value="img"),
                signature_fn=lambda _img: (bytes([0] * 10), 10))
        self.assertEqual(reading.text, "[Aaa Bbb] zone: salut")
        self.assertEqual(reading.line_confs, ((80.0, 60.0, 90.0, 88.0),))


# --- (a) Coloured channels ---------------------------------------------------

class TestChatChannels(unittest.TestCase):
    def test_defaults_keep_todays_key(self):
        self.assertEqual(plume.DEFAULT_CONFIG["capture_chat_channels"], ["say", "zone"])
        self.assertEqual(plume.chat_hue_windows(["say", "zone"]), ())

    def test_one_table_of_narrow_windows(self):
        names = [name for name, _label, _window in plume.CHAT_CHANNELS]
        self.assertEqual(names[:2], ["say", "zone"])
        self.assertEqual(len(names), len(set(names)))
        for name, label, window in plume.CHAT_CHANNELS:
            self.assertTrue(label, name)
            if window is not None:
                centre, tolerance = window
                self.assertTrue(0 <= centre < 360, name)
                self.assertLessEqual(tolerance, 5, name)  # narrow: no scenery

    def test_no_whisper_tell_or_mention_channel(self):
        for name, label, _window in plume.CHAT_CHANNELS:
            for word in ("whisper", "tell", "mention"):
                self.assertNotIn(word, (name + label).lower())

    def test_white_channels_are_always_on(self):
        self.assertTrue(plume.chat_channel_always_on("say"))
        self.assertTrue(plume.chat_channel_always_on("zone"))
        self.assertFalse(plume.chat_channel_always_on("links"))

    def test_coerce_keeps_known_channels_in_table_order(self):
        self.assertEqual(plume.coerce_chat_channels(["links", "bogus", "ZONE"]),
                         ["say", "zone", "links"])
        self.assertEqual(plume.coerce_chat_channels([]), ["say", "zone"])
        for junk in (None, "zone", 5, {"say": True}):
            self.assertEqual(plume.coerce_chat_channels(junk), ["say", "zone"], junk)

    def test_the_gold_window_comes_from_the_table(self):
        self.assertEqual(plume.chat_hue_windows(["say", "zone", "links"]), ((57, 3),))

    def test_load_config_coerces_the_new_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.CONFIG_FILENAME)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"capture_chat_channels": ["links", "whisper"],
                           "capture_watch_debug_log": "yes"}, fh)
            with mock.patch.object(plume, "config_path", return_value=path):
                loaded = plume.load_config()[0]
        self.assertEqual(loaded["capture_chat_channels"], ["say", "zone", "links"])
        self.assertIs(loaded["capture_watch_debug_log"], False)

    @needs_pillow
    def test_white_text_is_kept_by_default(self):
        mask = ocr_poc.colour_key(stripes(PALE_TEXT, GOLD_TEXT),
                                  hue_windows=plume.chat_hue_windows(["say", "zone"]))
        self.assertTrue(kept(mask, 0))
        self.assertFalse(kept(mask, 1))

    @needs_pillow
    def test_the_gold_window_keeps_gold_text_when_enabled(self):
        windows = plume.chat_hue_windows(["say", "zone", "links"])
        mask = ocr_poc.colour_key(stripes(PALE_TEXT, GOLD_TEXT), hue_windows=windows)
        self.assertTrue(kept(mask, 0))
        self.assertTrue(kept(mask, 1))

    @needs_pillow
    def test_scenery_hues_are_not_keyed_in(self):
        windows = plume.chat_hue_windows(["say", "zone", "links"])
        mask = ocr_poc.colour_key(stripes(SCENERY, SCENERY_EDGE), hue_windows=windows)
        self.assertFalse(kept(mask, 0))
        self.assertFalse(kept(mask, 1))

    @needs_pillow
    def test_ocr_and_the_motion_guard_use_the_same_key(self):
        windows = plume.chat_hue_windows(["say", "zone", "links"])
        img = stripes(DARK, GOLD_TEXT, DARK)
        self.assertEqual(plume_ocr.preprocess(img, hue_windows=windows).tobytes(),
                         ocr_poc.apply_pipeline(img, "key-x3", hue_windows=windows).tobytes())
        self.assertEqual(plume_ocr.text_mask_signature(img)[1], 0)
        self.assertGreater(plume_ocr.text_mask_signature(img, hue_windows=windows)[1], 0)
        # Without windows the measured pipeline is exactly as before.
        self.assertEqual(plume_ocr.preprocess(img).tobytes(),
                         ocr_poc.apply_pipeline(img, "key-x3").tobytes())

    @needs_pillow
    def test_a_watch_read_passes_the_windows_to_both_paths(self):
        windows = ((57, 3),)
        img = stripes(DARK, GOLD_TEXT, DARK)
        fake = ocr_poc.OcrText(text="salut", mean_conf=90.0, min_conf=90.0, words=1)
        with mock.patch.object(plume_ocr, "read_image", return_value=fake) as read:
            sig, reading = plume_ocr.capture_and_read_if_changed(
                (0, 0, 24, 8), "t.exe", previous_sig=None,
                grab=mock.Mock(return_value=img), hue_windows=windows)
        self.assertEqual(sig, plume_ocr.text_mask_signature(img, hue_windows=windows))
        self.assertIsNotNone(reading)
        self.assertEqual(read.call_args.kwargs.get("hue_windows"), windows)

    @needs_pillow
    def test_a_manual_read_passes_the_windows(self):
        windows = ((57, 3),)
        fake = ocr_poc.OcrText(text="salut", mean_conf=90.0, min_conf=90.0, words=1)
        with mock.patch.object(plume_ocr, "read_image", return_value=fake) as read:
            plume_ocr.capture_and_read((0, 0, 24, 8), "t.exe",
                                       grab=lambda bbox: stripes(DARK, GOLD_TEXT, DARK),
                                       hue_windows=windows)
        self.assertEqual(read.call_args.kwargs.get("hue_windows"), windows)

    def test_every_capture_path_in_the_app_passes_the_windows(self):
        self.assertGreaterEqual(SRC.count(
            'chat_hue_windows(self.config_data.get("capture_chat_channels"))'), 3)
        self.assertGreaterEqual(SRC.count("hue_windows=hue_windows"), 3)

    def test_settings_offers_channel_checkboxes(self):
        for needle in ("self.chat_channel_vars", 'self._config["capture_chat_channels"]'):
            self.assertIn(needle, SRC, needle)


# --- (b) Debug log -----------------------------------------------------------

class TestWatchDebugLog(unittest.TestCase):
    def test_off_by_default_and_in_the_config_folder(self):
        self.assertIs(plume.DEFAULT_CONFIG["capture_watch_debug_log"], False)
        self.assertEqual(plume.watch_debug_log_path(),
                         os.path.join(plume.config_dir(), plume.WATCH_DEBUG_LOG_FILENAME))

    def test_the_log_file_is_git_ignored(self):
        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(plume.WATCH_DEBUG_LOG_FILENAME, ignored)

    def test_every_candidate_is_reported_in_order(self):
        records = []
        ocr = ("[Aaa Bbb] zone: Le\n[Ccc Ddd] zone: merci !\n"
               "[Player One] zone: +dolmen\n[Eee Fff] zone: wb")
        chosen, _seen = plume.select_new_watch_message(
            ocr, [], ignore_sender="Player One", on_verdict=records.append)
        self.assertEqual(chosen, "[Ccc Ddd] zone: merci !")
        self.assertEqual([(r.decision, r.body) for r in records], [
            ("reject", "Le"), ("alert", "merci !"), ("skip", "+dolmen"),
            ("reject", "wb")])
        self.assertEqual(records[2].reasons, ("own-name",))
        self.assertIn("too-short", records[0].reasons)

    def test_seen_messages_are_not_reported_again(self):
        records = []
        ocr = "[Aaa Bbb] zone: Le"
        _chosen, seen = plume.select_new_watch_message(ocr, [])
        plume.select_new_watch_message(ocr, seen, on_verdict=records.append)
        self.assertEqual(records, [])

    def test_a_log_line_has_decision_reasons_measures_and_text(self):
        records = []
        plume.select_new_watch_message("[Aaa Bbb] zone: Le", [], on_verdict=records.append)
        line = plume.format_watch_debug_line(records[0], now=datetime(2026, 12, 16, 21, 30, 5))
        self.assertTrue(line.startswith("2026-12-16 21:30:05"))
        self.assertIn("reject", line)
        self.assertIn("too-short", line)
        for key in ("letters=", "words=", "real=", "symbols=", "fr=", "conf="):
            self.assertIn(key, line, key)
        self.assertIn('"Le"', line)
        self.assertNotIn("\n", line)

    def test_append_writes_a_privacy_header_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.WATCH_DEBUG_LOG_FILENAME)
            plume.append_watch_debug_log(["line one"], path)
            plume.append_watch_debug_log(["line two"], path)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        self.assertEqual(text.count("can contain chat text"), 1)
        self.assertIn("never sent", text)
        self.assertTrue(text.rstrip().endswith("line two"))

    def test_the_log_is_capped_and_rotated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, plume.WATCH_DEBUG_LOG_FILENAME)
            for index in range(40):
                plume.append_watch_debug_log(["entry {0:03d} ".format(index) + "x" * 60],
                                             path, max_bytes=1200)
            size = os.path.getsize(path)
            with open(path + ".1", encoding="utf-8") as fh:
                rotated = fh.read()
            with open(path, encoding="utf-8") as fh:
                current = fh.read()
        self.assertLessEqual(size, 1200 + 200)
        self.assertIn("can contain chat text", rotated)
        self.assertIn("can contain chat text", current)
        self.assertIn("entry 039", current)

    def test_a_write_failure_is_silent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "missing", "folder", plume.WATCH_DEBUG_LOG_FILENAME)
            self.assertFalse(plume.append_watch_debug_log(["line"], path))

    def test_settings_offers_the_debug_log(self):
        for needle in ("self.watch_debug_log_var",
                       'self._config["capture_watch_debug_log"]'):
            self.assertIn(needle, SRC, needle)


@GUI
class TestWatchTickWiring(unittest.TestCase):
    def _fake_app(self, **cfg_overrides):
        cfg = dict(plume.DEFAULT_CONFIG)
        cfg.update(cfg_overrides)
        return types.SimpleNamespace(
            config_data=cfg, _watch_active=True, _watch_id=1, _watch_busy=True,
            _watch_last_sig=None, _watch_seen=[], _watch_last_copied_reply="",
            _schedule_watch_tick=mock.Mock())

    def _deliver(self, app, text, line_confs=()):
        reading = types.SimpleNamespace(text=text, line_confs=line_confs, mean_conf=80.0)
        with mock.patch.object(plume, "append_watch_debug_log") as log:
            plume.PlumeApp._watch_tick_delivered(app, 1, ("ok", "sig", reading))
        return log

    def test_the_tick_logs_each_candidate_when_enabled(self):
        app = self._fake_app(capture_watch_debug_log=True)
        log = self._deliver(app, "[Aaa Bbb] zone: LÉ")
        log.assert_called_once()
        lines, path = log.call_args[0]
        self.assertEqual(len(lines), 1)
        self.assertIn("too-short", lines[0])
        self.assertEqual(path, plume.watch_debug_log_path())
        self.assertFalse(app._watch_busy)
        app._schedule_watch_tick.assert_called_once_with(1)

    def test_the_tick_writes_nothing_when_disabled(self):
        app = self._fake_app()
        log = self._deliver(app, "[Aaa Bbb] zone: LÉ")
        log.assert_not_called()
        app._schedule_watch_tick.assert_called_once_with(1)

    def test_the_tick_passes_word_confidences_to_the_gate(self):
        app = self._fake_app()
        self._deliver(app, "[Aaa Bbb] zone: salut tout le monde",
                      line_confs=((95, 95, 95, 20, 10, 15, 12),))
        app._schedule_watch_tick.assert_called_once_with(1)  # rejected: no reply
        self.assertFalse(app._watch_busy)


@GUI
class TestQuietCapturePath(unittest.TestCase):
    def _fake_app(self):
        cfg = dict(plume.DEFAULT_CONFIG, anthropic_api_key="sk-test", privacy_ack=True)
        app = types.SimpleNamespace(
            config_data=cfg, _capture_id=1, _capture_busy=True, _capture_quiet=True,
            _capture_still=None, _capture_restore_window=False,
            _quick_reply_banner=None, _show_window=mock.Mock(),
            _refresh_capture_buttons=mock.Mock(), _refresh_status=mock.Mock(),
            _show_quick_reply_banner=mock.Mock(), _copy=mock.Mock())
        app._capture_end = lambda **kw: plume.PlumeApp._capture_end(app, **kw)
        return app

    def test_a_garbled_fragment_makes_no_claude_call(self):
        app = self._fake_app()
        reading = types.SimpleNamespace(raw_text="[Aaa Bbb] zone: LA",
                                        text="[Aaa Bbb] zone: LA")
        with mock.patch.object(plume, "suggest_quick_reply") as suggest:
            plume.PlumeApp._capture_delivered_quiet(app, 1, ("ok", reading))
        suggest.assert_not_called()
        app._copy.assert_not_called()
        self.assertEqual(app._show_quick_reply_banner.call_args[0][0],
                         plume.QUICK_REPLY_NO_FRENCH_HEADER)

    def test_the_quiet_check_accepts_a_real_zone_message(self):
        self.assertTrue(plume.reading_has_french_message(
            "Chat\n0\n[Aaa Bbb] zone: Et toi, ça va ?"))
        self.assertFalse(plume.reading_has_french_message(
            "Chat\n0\n[Aaa Bbb] zone: LÉ\n[Ccc Ddd] zone: +dolmen"))


# --- (d) Version and housekeeping -------------------------------------------

class TestVersionAndExample(unittest.TestCase):
    def test_version(self):
        self.assertEqual(plume.APP_VERSION, "2.01")

    def test_example_config_lists_the_new_keys(self):
        example = json.loads((ROOT / "plume_config.example.json").read_text(encoding="utf-8"))
        self.assertEqual(example["capture_chat_channels"], ["say", "zone"])
        self.assertIs(example["capture_watch_debug_log"], False)

    def test_this_file_reads_nothing_from_notes(self):
        source = pathlib.Path(__file__).read_text(encoding="utf-8")
        self.assertNotIn("ingame" + "_samples", source)
        self.assertNotIn("notes" + "\\\\", source)


if __name__ == "__main__":
    unittest.main()
