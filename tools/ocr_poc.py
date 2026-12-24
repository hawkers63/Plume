#!/usr/bin/env python3
# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""
Plume OCR proof of concept: how well does Tesseract read ESO chat?

Copyright (c) 2026 Mark Hawksworth. All rights reserved.

A measurement tool that the app also relies on: plume_ocr.py imports its
pipelines, Tesseract wrapper and TSV parser, so it must ship with Plume. It runs
real chat crops through a matrix of Pillow preprocessing pipelines, Tesseract
page segmentation modes and languages, scores every reading against a
hand-typed ground truth, and writes ocr_report.md and ocr_report.csv into the
samples folder.

Samples (default notes/ocr_samples/, git-ignored): msgNN.png, one chat message
per crop, each with msgNN.txt (UTF-8) holding the exact French text. Anything
after a blank line in msgNN.txt, such as an English translation, is ignored.

Privacy: chat text is written only into the samples folder (the two reports).
The console shows file names and figures, never chat text.

Standard library and Pillow only. Tesseract is called with subprocess: an
argument list, no shell, no console window, a timeout, PNG bytes on stdin and
TSV on stdout.

Usage:
    python tools/ocr_poc.py [--samples DIR] [--tesseract PATH]
        [--pipelines a,b] [--psm 6,7,11] [--langs fra,fra+eng] [--timeout S]

Exit status: 0 report written; 1 no usable samples, or no report; 2 usage
error; 3 Tesseract or its language data missing; 4 Pillow missing.

Sections:
    1. Constants and settings.
    2. Finding and calling Tesseract.
    3. TSV parsing.
    4. Image preprocessing pipelines.
    5. Scoring against the ground truth.
    6. Samples and the measurement matrix.
    7. Ranking and recommendation.
    8. Reports.
    9. Command line.
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat
except ImportError:  # pragma: no cover - only the image steps need Pillow
    Image = ImageChops = ImageFilter = ImageOps = ImageStat = None


# ---------------------------------------------------------------------------
# 1. Constants and settings
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SAMPLES_DIR = REPO_ROOT / "notes" / "ocr_samples"
DEFAULT_TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
DEFAULT_PSMS = (6, 7, 11)
DEFAULT_LANGS = ("fra", "fra+eng")
DEFAULT_TIMEOUT = 30.0
# Tesseract's page segmentation modes, less 0 (orientation only) and 2 (not
# implemented).
VALID_PSMS = (1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13)
REPORT_MD = "ocr_report.md"
REPORT_CSV = "ocr_report.csv"

# Success bar for one configuration (pipeline + PSM + language).
TARGET_PASS_SHARE = 0.9
TARGET_CER = 0.05
TARGET_SECONDS = 2.0
# "One small edit": a single character, or one word needing at most this many.
SMALL_EDIT_MAX_CHARS = 3
# A sample whose best reading is further than this from its ground truth
# probably has the wrong ground truth.
MISMATCH_CER = 0.5
TRIAL_SAMPLES = 20  # notes_034 asks for 20 representative messages

# Preprocessing settings. ESO chat text is near-white with a dark outline;
# backgrounds are mostly darker or strongly coloured.
GLOBAL_THRESHOLD = 170
KEY_MIN_VALUE = 170       # HSV value (brightness), 0-255
KEY_MAX_SATURATION = 60   # HSV saturation, 0-255: white and pale grey text
# v2.01: ESO chat glyphs sit against a dark outline/shadow (value <= 115),
# whereas bright 3D scenery shining through the semi-transparent chat box
# does not. Keeping bright pixels within a short reach of a dark pixel cuts
# background leaks without dropping text strokes. BoxBlur(5) > 0 is
# mathematically identical to MaxFilter(11) (~1.7 px at 1x) and ~30x faster.
KEY_OUTLINE_DARK_VALUE = 115
KEY_OUTLINE_REACH_PX = 5
# Extra (centre, tolerance) hue windows in degrees for coloured chat channels,
# such as ((210, 15),) for a blue group channel. Empty: white text only.
# Plume passes the channels chosen in its Settings instead (plume.CHAT_CHANNELS,
# v1.91). Keep windows narrow and measured on real crops: scenery leaks in.
CHAT_HUE_WINDOWS = ()
MARGIN_PX = 10
AUTOCONTRAST_CUTOFF = 1   # per cent clipped at each end

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

EXIT_OK = 0
EXIT_NO_SAMPLES = 1
EXIT_USAGE = 2
EXIT_NO_TESSERACT = 3
EXIT_NO_PILLOW = 4


# ---------------------------------------------------------------------------
# 2. Finding and calling Tesseract
# ---------------------------------------------------------------------------

class OcrError(Exception):
    """A Tesseract problem."""


class TesseractNotFound(OcrError):
    """The path given with --tesseract does not exist."""


class OcrTimeout(OcrError):
    """Tesseract did not finish within the timeout."""


class OcrFailed(OcrError):
    """Tesseract could not start or exited with an error."""


def find_tesseract(explicit=None, which=shutil.which, isfile=os.path.isfile):
    """Return Tesseract's path: --tesseract, then PATH, then the default install.

    An explicit path that does not exist is an error rather than a silent
    fall-back. Returns None when nothing is found.
    """
    if explicit:
        if isfile(explicit):
            return explicit
        raise TesseractNotFound("Tesseract was not found at {0} (given with --tesseract).".format(
            explicit))
    on_path = which("tesseract")
    if on_path:
        return on_path
    if isfile(DEFAULT_TESSERACT_PATH):
        return DEFAULT_TESSERACT_PATH
    return None


def build_tesseract_args(exe, lang, psm):
    """Argument list for one OCR call: PNG on stdin, TSV on stdout."""
    return [exe, "stdin", "stdout", "-l", lang, "--psm", str(psm), "tsv"]


def parse_list_langs(text):
    """Language codes from `tesseract --list-langs` output."""
    langs = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or " " in line or line.lower().startswith("list of available"):
            continue
        langs.add(line)
    return langs


def missing_languages(langs, available):
    """Codes needed by langs (such as "fra+eng") that are not installed."""
    missing = []
    for spec in langs:
        for code in spec.split("+"):
            if code not in available and code not in missing:
                missing.append(code)
    return missing


def _decode(data):
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return data or ""


def _first_line(text, limit=200):
    for line in text.splitlines():
        if line.strip():
            return line.strip()[:limit]
    return ""


class Tesseract:
    """Runs tesseract.exe. `runner` stands in for subprocess.run in tests."""

    def __init__(self, exe, timeout=DEFAULT_TIMEOUT, runner=None):
        self.exe = exe
        self.timeout = timeout
        self._runner = runner or subprocess.run

    def _run(self, args, data=None):
        kwargs = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
                  "timeout": self.timeout, "shell": False, "check": False}
        if os.name == "nt":
            kwargs["creationflags"] = CREATE_NO_WINDOW
        if data is None:
            kwargs["stdin"] = subprocess.DEVNULL
        else:
            kwargs["input"] = data
        try:
            proc = self._runner(args, **kwargs)
        except subprocess.TimeoutExpired:
            raise OcrTimeout("Tesseract took longer than {0:g} s.".format(self.timeout)) from None
        except OSError as exc:
            raise OcrFailed("Tesseract could not be started ({0}).".format(
                exc.strerror or exc)) from None
        except ValueError as exc:  # an embedded NUL in the path (v2.10)
            raise OcrFailed("Tesseract could not be started ({0}).".format(exc)) from None
        out, err = _decode(proc.stdout), _decode(proc.stderr)
        if proc.returncode != 0:
            raise OcrFailed("Tesseract exited with code {0}: {1}".format(
                proc.returncode, _first_line(err) or "no message"))
        return out, err

    def list_languages(self):
        out, err = self._run([self.exe, "--list-langs"])
        return parse_list_langs(out + "\n" + err)  # older versions print to stderr

    def version(self):
        try:
            out, err = self._run([self.exe, "--version"])
        except OcrError:
            return "unknown version"
        return _first_line(out) or _first_line(err) or "unknown version"

    def ocr_tsv(self, png, lang, psm):
        """OCR one PNG image; returns Tesseract's TSV text."""
        out, _ = self._run(build_tesseract_args(self.exe, lang, psm), png)
        return out


# ---------------------------------------------------------------------------
# 3. TSV parsing
# ---------------------------------------------------------------------------

@dataclass
class OcrText:
    text: str
    mean_conf: float | None
    min_conf: float | None
    words: int
    # One tuple of word confidences per line of text, in word order (v1.91).
    line_confs: tuple = ()


def parse_tsv(tsv):
    """Rebuild the text from Tesseract TSV word rows (level 5).

    Words on one TSV line are joined with spaces and lines with newlines.
    Confidence is averaged over the words; layout rows carry -1 and are
    ignored, as are blank words and malformed rows. Each line's word
    confidences are kept too, in step with the text's lines.
    """
    lines, words, confs = [], [], []
    line_confs, word_confs = [], []
    current = None
    count = 0
    for row in tsv.splitlines():
        cols = row.split("\t")
        if len(cols) < 12 or cols[0] != "5":
            continue
        word = "\t".join(cols[11:]).strip()
        if not word:
            continue
        try:
            conf = float(cols[10])
            key = tuple(int(c) for c in cols[1:5])  # page, block, paragraph, line
        except ValueError:
            continue
        if key != current:
            if words:
                lines.append(" ".join(words))
                line_confs.append(tuple(word_confs))
            current, words, word_confs = key, [], []
        words.append(word)
        word_confs.append(conf)
        count += 1
        if conf >= 0:
            confs.append(conf)
    if words:
        lines.append(" ".join(words))
        line_confs.append(tuple(word_confs))
    return OcrText(text="\n".join(lines),
                   mean_conf=statistics.fmean(confs) if confs else None,
                   min_conf=min(confs) if confs else None,
                   words=count, line_confs=tuple(line_confs))


# ---------------------------------------------------------------------------
# 4. Image preprocessing pipelines (Pillow only, no numpy)
# ---------------------------------------------------------------------------

def _lut(keep):
    """A 256-entry lookup table: 255 where keep(value) is true, else 0."""
    return [255 if keep(v) else 0 for v in range(256)]


def to_grey(img):
    return img.convert("L")


def upscale(img, factor):
    resample = getattr(Image, "Resampling", Image).LANCZOS
    width, height = img.size
    return img.resize((width * factor, height * factor), resample)


def autocontrast(img):
    return ImageOps.autocontrast(img, cutoff=AUTOCONTRAST_CUTOFF)


def threshold(img, level):
    """Binarise: pixels brighter than level become 255, the rest 0."""
    return img.convert("L").point(_lut(lambda v: v > level))


def global_threshold(img):
    return threshold(img, GLOBAL_THRESHOLD)


def otsu_level(histogram):
    """Otsu's threshold from a 256-bin histogram (127 if it cannot split)."""
    total = sum(histogram)
    weighted_total = sum(i * n for i, n in enumerate(histogram))
    best_level, best_variance = 127, -1.0
    weight_low = weighted_low = 0
    for level, count in enumerate(histogram[:256]):
        weight_low += count
        if weight_low == 0:
            continue
        weight_high = total - weight_low
        if weight_high == 0:
            break
        weighted_low += level * count
        mean_low = weighted_low / weight_low
        mean_high = (weighted_total - weighted_low) / weight_high
        variance = weight_low * weight_high * (mean_low - mean_high) ** 2
        if variance > best_variance:
            best_level, best_variance = level, variance
    return best_level


def otsu_threshold(img):
    grey = img.convert("L")
    return threshold(grey, otsu_level(grey.histogram()))


def invert(img):
    return ImageOps.invert(img)


def colour_key(img, min_value=KEY_MIN_VALUE, max_saturation=KEY_MAX_SATURATION,
               hue_windows=CHAT_HUE_WINDOWS,
               outline_dark_value=KEY_OUTLINE_DARK_VALUE,
               outline_reach=KEY_OUTLINE_REACH_PX):
    """Keep chat-coloured pixels as black text on white; drop everything else.

    A pixel is kept when it is bright (HSV value >= min_value) and either
    pale (saturation <= max_saturation, white text) or inside one of the
    (centre, tolerance) hue windows in degrees (coloured channels). When the
    crop also contains dark chat backdrop/outline pixels (value <=
    outline_dark_value), bright pixels far from any dark outline (e.g. pale
    3D scenery behind ESO's semi-transparent chat box) are suppressed (v2.01).
    """
    hue, saturation, value = img.convert("RGB").convert("HSV").split()
    bright = value.point(_lut(lambda v: v >= min_value))
    keep = ImageChops.multiply(bright, saturation.point(_lut(lambda s: s <= max_saturation)))
    for centre, tolerance in hue_windows:
        centre_255 = (centre % 360) * 256 / 360
        tolerance_255 = tolerance * 256 / 360
        in_window = hue.point(_lut(
            lambda h: min(abs(h - centre_255), 256 - abs(h - centre_255)) <= tolerance_255))
        keep = ImageChops.lighter(keep, ImageChops.multiply(bright, in_window))
    if (outline_dark_value is not None and outline_reach
            and outline_reach > 0 and ImageFilter is not None):
        dark = value.point(_lut(lambda v: v <= outline_dark_value))
        if dark.getbbox() is not None:
            near_dark = dark.filter(
                ImageFilter.BoxBlur(outline_reach)
            ).point(_lut(lambda v: v > 0))
            keep = ImageChops.multiply(keep, near_dark)
    return ImageOps.invert(keep)


def add_margin(img, px=MARGIN_PX):
    """Pad the crop with its own mean edge colour, so text never touches the border."""
    width, height = img.size
    strips = (img.crop((0, 0, width, 1)), img.crop((0, height - 1, width, height)),
              img.crop((0, 0, 1, height)), img.crop((width - 1, 0, width, height)))
    totals = [0.0] * len(img.getbands())
    pixels = 0
    for strip in strips:
        n = strip.size[0] * strip.size[1]
        for band, mean in enumerate(ImageStat.Stat(strip).mean):
            totals[band] += mean * n
        pixels += n
    fill = tuple(int(round(t / pixels)) for t in totals)
    return ImageOps.expand(img, border=px, fill=fill[0] if len(fill) == 1 else fill)


STEPS = {
    "grey": to_grey,
    "x2": lambda img: upscale(img, 2),
    "x3": lambda img: upscale(img, 3),
    "auto": autocontrast,
    "thresh": global_threshold,
    "otsu": otsu_threshold,
    "inv": invert,
    "key": colour_key,
    "margin": add_margin,
}

STEP_NOTES = {
    "grey": "greyscale",
    "x2": "2x Lanczos upscale",
    "x3": "3x Lanczos upscale",
    "auto": "autocontrast ({0}% clipped each end)".format(AUTOCONTRAST_CUTOFF),
    "thresh": "global threshold at {0}".format(GLOBAL_THRESHOLD),
    "otsu": "Otsu threshold (from the histogram)",
    "inv": "invert to dark text on a pale background",
    "key": "colour key (brightness >= {0}, saturation <= {1}; dark text on white)".format(
        KEY_MIN_VALUE, KEY_MAX_SATURATION),
    "margin": "{0} px margin in the edge colour".format(MARGIN_PX),
}

# Steps that remove background detail rather than just enhancing it.
BACKGROUND_SUPPRESSING = frozenset({"thresh", "otsu", "key"})

PIPELINES = {
    "original": (),
    "grey": ("grey",),
    "grey-x2": ("grey", "x2"),
    "grey-x3": ("grey", "x3"),
    "grey-x3-auto": ("grey", "x3", "auto"),
    "grey-x2-auto-inv": ("grey", "x2", "auto", "inv"),
    "grey-x3-auto-inv": ("grey", "x3", "auto", "inv"),
    "grey-x3-auto-inv-margin": ("grey", "x3", "auto", "inv", "margin"),
    "grey-x3-thresh-inv": ("grey", "x3", "thresh", "inv"),
    "grey-x3-otsu-inv": ("grey", "x3", "otsu", "inv"),
    "key-x3": ("x3", "key"),
    "key-x3-margin": ("x3", "key", "margin"),
}


def apply_pipeline(img, name, hue_windows=None):
    """Run the named pipeline's steps in order (KeyError for an unknown name).

    *hue_windows*, when given, replaces CHAT_HUE_WINDOWS in the colour key
    step: the coloured chat channels chosen in Plume's Settings (v1.91).
    """
    for step in PIPELINES[name]:
        if step == "key" and hue_windows is not None:
            img = colour_key(img, hue_windows=tuple(hue_windows))
        else:
            img = STEPS[step](img)
    return img


def png_bytes(img):
    buffer = io.BytesIO()
    img.save(buffer, format="PNG", compress_level=1)  # no DPI tag: Tesseract estimates it
    return buffer.getvalue()


def is_background_suppressing(pipeline):
    return any(step in BACKGROUND_SUPPRESSING for step in PIPELINES.get(pipeline, ()))


def pipeline_family(pipeline):
    """The pipeline's approach: its steps without the margin, any upscale as one."""
    steps = PIPELINES.get(pipeline, (pipeline,))
    return tuple("up" if step in ("x2", "x3") else step for step in steps if step != "margin")


# ---------------------------------------------------------------------------
# 5. Scoring against the ground truth
# ---------------------------------------------------------------------------

_TYPOGRAPHY = str.maketrans({
    "\u2019": "'", "\u2018": "'", "\u02bc": "'", "\u0060": "'", "\u00b4": "'", "\u2032": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"',
})
_SPACE_RUN = re.compile(r"\s+")
_SPACE_BEFORE_HIGH_PUNCTUATION = re.compile(r" (?=[!?;:])")


def normalise(text):
    """Text for the normalised scores.

    Unicode NFC; curly apostrophes and double quotes made straight; every
    run of whitespace (newlines and non-breaking spaces included) made one
    space; ends trimmed; the French space before ! ? ; : removed. Case and
    accents are kept.
    """
    text = unicodedata.normalize("NFC", text).translate(_TYPOGRAPHY)
    text = _SPACE_RUN.sub(" ", text).strip()
    return _SPACE_BEFORE_HIGH_PUNCTUATION.sub("", text)


def levenshtein(a, b):
    """Edit distance between two strings or two lists of words."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def _rate(edits, length, has_output):
    if length:
        return edits / length
    return 1.0 if has_output else 0.0


def error_rate(reference, hypothesis):
    """Edits per reference unit: CER for strings, WER for word lists."""
    return _rate(levenshtein(reference, hypothesis), len(reference), bool(hypothesis))


def _alignment(reference, hypothesis):
    """Character pairs of a minimal edit alignment (None marks a gap)."""
    n, m = len(reference), len(hypothesis)
    table = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        table[i][0] = i
    for j in range(m + 1):
        table[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            table[i][j] = min(table[i - 1][j] + 1, table[i][j - 1] + 1,
                              table[i - 1][j - 1] + (reference[i - 1] != hypothesis[j - 1]))
    pairs = []
    i, j = n, m
    while i or j:
        if i and j and table[i][j] == table[i - 1][j - 1] + (reference[i - 1] != hypothesis[j - 1]):
            pairs.append((reference[i - 1], hypothesis[j - 1]))
            i, j = i - 1, j - 1
        elif i and table[i][j] == table[i - 1][j] + 1:
            pairs.append((reference[i - 1], None))
            i -= 1
        else:
            pairs.append((None, hypothesis[j - 1]))
            j -= 1
    pairs.reverse()
    return pairs


def _base_and_marks(char):
    decomposed = unicodedata.normalize("NFD", char)
    base = "".join(c for c in decomposed if not unicodedata.combining(c))
    marks = "".join(c for c in decomposed if unicodedata.combining(c))
    return base.casefold(), marks


def accent_errors(truth, text):
    """Letters read with a missing, extra or wrong accent (é as e, è or ê)."""
    count = 0
    for expected, got in _alignment(truth, text):
        if expected is None or got is None or expected == got:
            continue
        expected_base, expected_marks = _base_and_marks(expected)
        got_base, got_marks = _base_and_marks(got)
        if expected_base == got_base and expected_marks != got_marks:
            count += 1
    return count


def accented_letters(text):
    return sum(1 for c in text if _base_and_marks(c)[1])


_NEGATION = re.compile(r"(?<!\w)(?:(ne|pas|plus|jamais|rien)(?!\w)|n\s*')")


def _negations(text):
    return Counter(m.group(1) or "n'" for m in _NEGATION.finditer(normalise(text).casefold()))


def negation_changes(truth, text):
    """(missed, added) negation words: ne, n', pas, plus, jamais, rien."""
    expected, got = _negations(truth), _negations(text)
    return sorted((expected - got).elements()), sorted((got - expected).elements())


_NUMBER = re.compile(r"\d+(?:[.,:h]\d+)*")


def number_changes(truth, text):
    """(missed, added) numbers, such as 20h30, 12:45, 1,5 or 3."""
    expected = Counter(_NUMBER.findall(normalise(truth)))
    got = Counter(_NUMBER.findall(normalise(text)))
    return sorted((expected - got).elements()), sorted((got - expected).elements())


_OPEN = r"[\[\(\{\|]"
_CLOSE = r"[\]\)\}\|]"
_NAME = r"[^\n\[\]\(\)\{\}\|:]{1,48}?"
_VERB = r"(?:says?|dit|whispers|chuchote|yells|crie)\b"
# v2.01: common ESO font misreads of 'says' / 'dit' (colon required, like
# _CHANNEL, so ordinary body words are never split as sender labels).
_SAY_OCR_VERB = r"(?:[s5]a[yv][s5]?|d[i1l]t)"
# v1.91: a channel word after the name, as in "[Name] zone: ". Tesseract
# misreads "zone" ("once", "7onc", "z0ne"), so a short pattern stands in for
# it; the name may hold a misread colon ("[Aaa: Bbb]"). The colon after the
# channel word is required, though it may be read as ";", "." or ",".
_CHANNEL_NAME = r"[^\n\[\]\(\)\{\}\|]{1,48}?"
# v2.02: "/frzone" reads as "[Name] frzone:" or "[Name] zone - French:".
_FRZONE = (r"fr[z27]?[o0]n[ce]{1,2}|"
           r"[z27sil]?[o0]n[ce]{1,2}\s*[-\u2013\u2014]\s*fr\w{0,9}")
_CHANNEL = (r"(?:" + _FRZONE + r"|[z27sil]?[o0]n[ce]{1,2}|groupe?|party|guilde?\s*\d?|"
            r"officer\s*\d?|officier\s*\d?)")
_LABELS = (
    # "[Name] says: ", tolerant of a misread or missing bracket or colon.
    re.compile(r"^\s*(?:{o}{n}{c}?|{n}{c})\s*{v}\s*[:;.,]?\s*".format(
        o=_OPEN, n=_NAME, c=_CLOSE, v=_VERB), re.IGNORECASE),
    # "[Name] savs: " / "[Name] d1t: " and "[Name] zone: " (colon required).
    re.compile(r"^\s*(?:{o}{n}{c}?|{n}{c})\s*(?:{ch}|{sv})\s*[:;.,]\s*".format(
        o=_OPEN, n=_CHANNEL_NAME, c=_CLOSE, ch=_CHANNEL, sv=_SAY_OCR_VERB), re.IGNORECASE),
    # "[Zone] [Name]: " and "[Name]: ".
    re.compile(r"^\s*(?:{o}{n}{c}\s*){{1,2}}[:;]\s*".format(o=_OPEN, n=_NAME, c=_CLOSE)),
)


def split_sender_label(text):
    """Split a leading chat label such as "[Name] says: " from the message.

    Returns (label, message); label is "" when there is none.
    """
    for pattern in _LABELS:
        match = pattern.match(text)
        if match:
            return match.group(0), text[match.end():]
    return "", text


def correction_count(truth, text):
    """How many separate corrections the reading needs: runs of adjacent edits
    in a minimal alignment, so "merci |" for "merci!" is one correction."""
    runs, in_run = 0, False
    for expected, got in _alignment(truth, text):
        edited = expected != got
        if edited and not in_run:
            runs += 1
        in_run = edited
    return runs


def is_small_edit(char_edits, corrections):
    """At most one small correction: one run of up to three edited characters."""
    return corrections == 0 or (corrections == 1 and char_edits <= SMALL_EDIT_MAX_CHARS)


@dataclass
class Score:
    cer_raw: float
    cer_norm: float
    wer_raw: float
    wer_norm: float
    char_edits: int          # normalised
    word_edits: int          # normalised
    corrections: int         # separate runs of edits (normalised)
    accent_errors: int
    accents_in_truth: int
    negation_missed: list
    negation_added: list
    numbers_missed: list
    numbers_added: list
    label_stripped: bool

    @property
    def negation_error(self):
        return bool(self.negation_missed or self.negation_added)

    @property
    def number_error(self):
        return bool(self.numbers_missed or self.numbers_added)

    @property
    def small_edit(self):
        return is_small_edit(self.char_edits, self.corrections)

    @property
    def passes(self):
        close = self.cer_norm <= TARGET_CER or self.small_edit
        return close and not self.negation_error and not self.number_error


def score_text(truth, text):
    """Score one OCR reading against the ground truth.

    When the ground truth has no "[Name] says:" label, a label at the start
    of the reading is removed before scoring; when it has one, both are
    compared whole.
    """
    label_stripped = False
    if not split_sender_label(truth)[0]:
        label, message = split_sender_label(text)
        if label:
            text, label_stripped = message, True
    truth_raw, text_raw = truth.strip(), text.strip()
    truth_norm, text_norm = normalise(truth_raw), normalise(text_raw)
    char_edits = levenshtein(truth_norm, text_norm)
    word_edits = levenshtein(truth_norm.split(), text_norm.split())
    negation_missed, negation_added = negation_changes(truth_norm, text_norm)
    numbers_missed, numbers_added = number_changes(truth_norm, text_norm)
    return Score(
        cer_raw=error_rate(truth_raw, text_raw),
        cer_norm=_rate(char_edits, len(truth_norm), bool(text_norm)),
        wer_raw=error_rate(truth_raw.split(), text_raw.split()),
        wer_norm=_rate(word_edits, len(truth_norm.split()), bool(text_norm)),
        char_edits=char_edits,
        word_edits=word_edits,
        corrections=correction_count(truth_norm, text_norm),
        accent_errors=accent_errors(truth_norm, text_norm),
        accents_in_truth=accented_letters(truth_norm),
        negation_missed=negation_missed,
        negation_added=negation_added,
        numbers_missed=numbers_missed,
        numbers_added=numbers_added,
        label_stripped=label_stripped,
    )


# ---------------------------------------------------------------------------
# 6. Samples and the measurement matrix
# ---------------------------------------------------------------------------

@dataclass
class Sample:
    name: str
    image_path: Path
    truth: str


_SAMPLE_NAME = re.compile(r"^msg(\d+)\.png$", re.IGNORECASE)
_BLANK_LINE = re.compile(r"\n[ \t\r]*\n")


def load_samples(folder):
    """(samples, warnings) for msgNN.png crops that have a msgNN.txt truth."""
    folder = Path(folder)
    if not folder.is_dir():
        return [], []
    found = []
    for path in folder.iterdir():
        match = _SAMPLE_NAME.match(path.name)
        if match and path.is_file():
            found.append((int(match.group(1)), path.name.lower(), path))
    samples, warnings = [], []
    for _, _, image_path in sorted(found):
        truth_path = image_path.with_suffix(".txt")
        if not truth_path.is_file():
            warnings.append("{0}: no {1} ground truth; skipped.".format(
                image_path.name, truth_path.name))
            continue
        try:
            # Only the first block is the truth: text after a blank line is a
            # note, such as an English translation.
            text = truth_path.read_text(encoding="utf-8-sig").strip()
            truth = _BLANK_LINE.split(text, 1)[0].strip()
        except (OSError, UnicodeDecodeError):
            warnings.append("{0}: not readable as UTF-8 text; skipped.".format(truth_path.name))
            continue
        if not truth:
            warnings.append("{0} is empty; skipped.".format(truth_path.name))
            continue
        samples.append(Sample(image_path.stem, image_path, truth))
    return samples, warnings


@dataclass
class Result:
    sample: str
    pipeline: str
    psm: int
    lang: str
    text: str = ""
    mean_conf: float | None = None
    min_conf: float | None = None
    prep_seconds: float = 0.0
    ocr_seconds: float = 0.0
    score: Score | None = None
    error: str = ""

    @property
    def config(self):
        return (self.pipeline, self.psm, self.lang)

    @property
    def seconds(self):
        return self.prep_seconds + self.ocr_seconds

    @property
    def passes(self):
        return self.score is not None and self.score.passes

    @property
    def cer(self):
        return self.score.cer_norm if self.score is not None else 1.0


def run_matrix(samples, tesseract, pipelines, psms, langs, clock=time.perf_counter,
               progress=None, warnings=None):
    """OCR every sample with every pipeline, language and PSM; one Result per call.

    Each pipeline runs once per sample; its time (with PNG encoding) is
    added to every call that uses it. A timeout or failure is recorded on
    its Result and the matrix carries on. progress gets one line per
    sample: names and figures only, never chat text.
    """
    results = []
    for sample in samples:
        started = clock()
        try:
            with Image.open(sample.image_path) as opened:
                opened.load()
                base = opened.copy() if opened.mode in ("RGB", "L") else opened.convert("RGB")
        except (OSError, ValueError):
            message = "{0}: could not be read as an image; skipped.".format(
                sample.image_path.name)
            if warnings is not None:
                warnings.append(message)
            if progress:
                progress(message)
            continue
        calls = 0
        for pipeline in pipelines:
            prep_started = clock()
            data = png_bytes(apply_pipeline(base, pipeline))
            prep_seconds = clock() - prep_started
            for lang in langs:
                for psm in psms:
                    result = Result(sample.name, pipeline, psm, lang, prep_seconds=prep_seconds)
                    ocr_started = clock()
                    try:
                        tsv = tesseract.ocr_tsv(data, lang, psm)
                        parsed = parse_tsv(tsv)
                    except OcrTimeout:
                        result.error = "timeout"
                    except OcrFailed as exc:
                        result.error = "failed: {0}".format(exc)
                    result.ocr_seconds = clock() - ocr_started
                    if not result.error:
                        result.text = parsed.text
                        result.mean_conf, result.min_conf = parsed.mean_conf, parsed.min_conf
                        result.score = score_text(sample.truth, parsed.text)
                    results.append(result)
                    calls += 1
        if progress:
            progress("{0}: {1} OCR calls in {2:.1f} s".format(sample.name, calls, clock() - started))
    return results


# ---------------------------------------------------------------------------
# 7. Ranking and recommendation
# ---------------------------------------------------------------------------

@dataclass
class ConfigSummary:
    pipeline: str
    psm: int
    lang: str
    samples: int
    passed: int
    small_edits: int
    mean_cer: float
    median_cer: float
    mean_wer: float
    negation_errors: int     # samples with a missed or added negation word
    number_errors: int       # samples with a changed number
    accent_errors: int       # letters, in readings that pass
    mean_conf: float | None
    mean_seconds: float
    max_seconds: float
    errors: int              # failed or timed-out calls

    @property
    def config(self):
        return (self.pipeline, self.psm, self.lang)

    @property
    def label(self):
        return "{0} --psm {1} -l {2}".format(self.pipeline, self.psm, self.lang)

    @property
    def pass_share(self):
        return self.passed / self.samples if self.samples else 0.0

    @property
    def meets_bar(self):
        return not bar_shortfalls(self)


def bar_shortfalls(summary):
    """The parts of the success bar a configuration misses (empty: met)."""
    gaps = []
    if not summary.samples or summary.pass_share < TARGET_PASS_SHARE:
        gaps.append("{0} of {1} samples pass; {2:.0%} needed".format(
            summary.passed, summary.samples, TARGET_PASS_SHARE))
    if summary.negation_errors:
        gaps.append("negation changed in {0} sample(s)".format(summary.negation_errors))
    if summary.number_errors:
        gaps.append("numbers changed in {0} sample(s)".format(summary.number_errors))
    if summary.errors:
        gaps.append("{0} call(s) failed or timed out".format(summary.errors))
    if summary.mean_seconds > TARGET_SECONDS:
        gaps.append("mean {0:.2f} s per crop; {1:g} s allowed".format(
            summary.mean_seconds, TARGET_SECONDS))
    return gaps


def _rank_key(summary):
    # Safety first, then the reader's effort; accents before CER because a
    # lost accent can change French meaning (a/à) where a misread "!" does not.
    return (not summary.meets_bar, -summary.passed,
            summary.negation_errors + summary.number_errors, summary.errors,
            -summary.small_edits, summary.accent_errors, summary.mean_cer,
            summary.mean_seconds, summary.pipeline, summary.psm, summary.lang)


def summarise(results):
    """One ConfigSummary per pipeline + PSM + language, best first."""
    groups = defaultdict(list)
    for result in results:
        groups[result.config].append(result)
    summaries = []
    for (pipeline, psm, lang), group in groups.items():
        scored = [r.score for r in group if r.score is not None]
        confs = [r.mean_conf for r in group if r.mean_conf is not None]
        seconds = [r.seconds for r in group]
        cers = [r.cer for r in group]
        summaries.append(ConfigSummary(
            pipeline=pipeline, psm=psm, lang=lang, samples=len(group),
            passed=sum(1 for r in group if r.passes),
            small_edits=sum(1 for s in scored if s.small_edit),
            mean_cer=statistics.fmean(cers), median_cer=statistics.median(cers),
            mean_wer=statistics.fmean(r.score.wer_norm if r.score else 1.0 for r in group),
            negation_errors=sum(1 for s in scored if s.negation_error),
            number_errors=sum(1 for s in scored if s.number_error),
            accent_errors=sum(s.accent_errors for s in scored if s.passes),
            mean_conf=statistics.fmean(confs) if confs else None,
            mean_seconds=statistics.fmean(seconds), max_seconds=max(seconds),
            errors=sum(1 for r in group if r.error)))
    summaries.sort(key=_rank_key)
    return summaries


@dataclass
class Recommendation:
    primary: ConfigSummary | None
    fallback: ConfigSummary | None
    fallback_reason: str = ""


def recommend(summaries, results):
    """Primary: the top-ranked configuration. Fallback for busy backgrounds:
    a pipeline of another family (not just a margin or upscale variant) that
    passes the most samples the primary misses; if it misses none (or nothing
    rescues them), the best-ranked such pipeline that suppresses the
    background (colour key or threshold)."""
    if not summaries:
        return Recommendation(None, None, "")
    primary = summaries[0]
    passed = defaultdict(set)
    for result in results:
        if result.passes:
            passed[result.config].add(result.sample)
    missed = []
    for result in results:
        if result.config == primary.config and not result.passes and result.sample not in missed:
            missed.append(result.sample)
    family = pipeline_family(primary.pipeline)
    others = [s for s in summaries if pipeline_family(s.pipeline) != family]
    best, rescued = None, set()
    for summary in others:  # best-ranked first, so ties go to the better one
        got = passed[summary.config] & set(missed)
        if len(got) > len(rescued):
            best, rescued = summary, got
    if best is not None:
        return Recommendation(primary, best, "it passes {0} of the {1} sample(s) the primary "
                              "misses ({2})".format(len(rescued), len(missed),
                                                    ", ".join(sorted(rescued))))
    suppressing = [s for s in others if is_background_suppressing(s.pipeline)]
    pool = suppressing or others
    if not pool:
        return Recommendation(primary, None, "no other pipeline was measured")
    reason = ("it is the best-ranked pipeline that removes background detail (colour key or "
              "threshold)" if suppressing else "it is the best-ranked other pipeline")
    if missed:
        reason += "; nothing measured passes the sample(s) the primary misses ({0})".format(
            ", ".join(missed))
    return Recommendation(primary, pool[0], reason)


def truth_mismatch_warnings(results, limit=MISMATCH_CER):
    """Samples whose best reading is still far from the ground truth."""
    best = {}
    for result in results:
        best.setdefault(result.sample, None)
        if result.score is not None:
            current = best[result.sample]
            best[result.sample] = result.cer if current is None else min(current, result.cer)
    warnings = []
    for name, cer in best.items():
        if cer is None:
            warnings.append("{0}: every OCR call failed.".format(name))
        elif cer > limit:
            warnings.append("{0}: even the best reading differs from {0}.txt by {1:.0%} "
                            "(normalised CER). Check that {0}.txt holds the exact French "
                            "text shown in {0}.png.".format(name, cer))
    return warnings


# ---------------------------------------------------------------------------
# 8. Reports
# ---------------------------------------------------------------------------

CSV_FIELDS = (
    "sample", "pipeline", "psm", "lang", "passes", "small_edit", "cer_raw", "cer_norm",
    "wer_raw", "wer_norm", "char_edits", "word_edits", "corrections", "accent_errors",
    "accents_in_truth", "negation_missed", "negation_added", "numbers_missed", "numbers_added",
    "label_stripped", "mean_conf", "min_conf", "prep_s", "ocr_s", "total_s", "error", "ocr_text",
)


def _yes(flag):
    return "yes" if flag else "no"


def _pct(value):
    return "{0:.1f}%".format(value * 100)


def _num(value, places=1):
    return "" if value is None else "{0:.{1}f}".format(value, places)


def _csv_row(result):
    score = result.score
    row = {"sample": result.sample, "pipeline": result.pipeline, "psm": result.psm,
           "lang": result.lang, "passes": _yes(result.passes),
           "mean_conf": _num(result.mean_conf), "min_conf": _num(result.min_conf),
           "prep_s": _num(result.prep_seconds, 3), "ocr_s": _num(result.ocr_seconds, 3),
           "total_s": _num(result.seconds, 3), "error": result.error, "ocr_text": result.text}
    if score is not None:
        row.update({
            "small_edit": _yes(score.small_edit),
            "cer_raw": _num(score.cer_raw, 4), "cer_norm": _num(score.cer_norm, 4),
            "wer_raw": _num(score.wer_raw, 4), "wer_norm": _num(score.wer_norm, 4),
            "char_edits": score.char_edits, "word_edits": score.word_edits,
            "corrections": score.corrections,
            "accent_errors": score.accent_errors, "accents_in_truth": score.accents_in_truth,
            "negation_missed": " ".join(score.negation_missed),
            "negation_added": " ".join(score.negation_added),
            "numbers_missed": " ".join(score.numbers_missed),
            "numbers_added": " ".join(score.numbers_added),
            "label_stripped": _yes(score.label_stripped)})
    return row


def _quoted(text):
    """Chat text as an indented Markdown code block."""
    lines = text.splitlines() or ["(nothing read)"]
    return ["    " + line for line in lines]


def _describe(summary):
    words = "passes {0} of {1} samples ({2} with at most one small edit), mean CER {3}".format(
        summary.passed, summary.samples, summary.small_edits, _pct(summary.mean_cer))
    if summary.negation_errors or summary.number_errors:
        words += ", negation changed in {0} and numbers in {1}".format(
            summary.negation_errors, summary.number_errors)
    else:
        words += ", no negation or number errors"
    return words + ", mean {0:.2f} s per crop (max {1:.2f} s)".format(
        summary.mean_seconds, summary.max_seconds)


def render_markdown(samples, results, summaries, recommendation, meta):
    lines = []
    add = lines.append
    pipelines, psms, langs = meta.get("pipelines", []), meta.get("psms", []), meta.get("langs", [])
    add("# Plume OCR proof of concept: report")
    add("")
    add("Generated {0} by `tools/ocr_poc.py`. This report quotes chat text: keep it in the "
        "samples folder and never commit it.".format(
            meta.get("generated") or datetime.now().strftime("%Y-%m-%d %H:%M")))
    add("")
    add("- Tesseract: {0} (`{1}`)".format(meta.get("version", "unknown version"),
                                         meta.get("tesseract", "?")))
    add("- Samples: {0} ({1})".format(len(samples), ", ".join(s.name for s in samples)))
    add("- Matrix: {0} pipelines x {1} page segmentation modes ({2}) x {3} languages ({4}) = "
        "{5} configurations, {6} OCR calls; timeout {7:g} s per call.".format(
            len(pipelines), len(psms), ", ".join(str(p) for p in psms), len(langs),
            ", ".join(langs), len(summaries), len(results), meta.get("timeout", DEFAULT_TIMEOUT)))
    add("- Success bar: at least {0:.0%} of samples pass (normalised CER at most {1:.0%}, or at "
        "most one small edit), no negation or number errors, no failed calls, and a mean of at "
        "most {2:g} s per crop (preprocessing plus Tesseract).".format(
            TARGET_PASS_SHARE, TARGET_CER, TARGET_SECONDS))
    add("")
    warnings = meta.get("warnings") or []
    if warnings:
        add("## Warnings")
        add("")
        lines.extend("- " + w for w in warnings)
        add("")

    add("## Recommendation")
    add("")
    primary, fallback = recommendation.primary, recommendation.fallback
    if primary is None:
        add("No configuration was measured.")
    else:
        add("- **Primary:** `{0}`: {1}.".format(primary.label, _describe(primary)))
        if fallback is not None:
            add("- **Fallback for busy backgrounds:** `{0}`: {1}; {2}. Chosen because {3}.".format(
                fallback.label, _describe(fallback),
                "meets the bar" if fallback.meets_bar else "does not meet the bar",
                recommendation.fallback_reason))
        else:
            add("- **Fallback for busy backgrounds:** none ({0}).".format(
                recommendation.fallback_reason))
        gaps = bar_shortfalls(primary)
        add("- **Success bar:** {0}.".format("met" if not gaps else "not met: " + "; ".join(gaps)))
        meeting = [s.label for s in summaries if s.meets_bar]
        add("- **Configurations meeting the bar:** {0} of {1}{2}".format(
            len(meeting), len(summaries),
            ": " + ", ".join("`{0}`".format(m) for m in meeting) + "." if meeting else "."))
    add("")

    add("## Ranking")
    add("")
    add("Every configuration, best first: meets the bar, then samples passed, negation and number "
        "errors, failed calls, samples needing at most one small edit, accent errors, mean CER "
        "and time. CER and WER are normalised.")
    add("")
    add("| # | Configuration | Pass | <=1 edit | Mean CER | Median CER | Mean WER | Negation | "
        "Numbers | Accents (passing) | Mean conf. | Mean s | Max s | Bar |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for rank, s in enumerate(summaries, 1):
        add("| {0} | `{1}` | {2}/{3} | {4} | {5} | {6} | {7} | {8} | {9} | {10} | {11} | {12:.2f} "
            "| {13:.2f} | {14} |".format(
                rank, s.label, s.passed, s.samples, s.small_edits, _pct(s.mean_cer),
                _pct(s.median_cer), _pct(s.mean_wer), s.negation_errors, s.number_errors,
                s.accent_errors, _num(s.mean_conf) or "-", s.mean_seconds, s.max_seconds,
                "met" if s.meets_bar else "-"))
    add("")

    add("## Per pipeline")
    add("")
    add("All page segmentation modes and languages together.")
    add("")
    add("| Pipeline | Steps | Calls passing | Mean CER | Mean s | Best configuration |")
    add("|---|---|---|---|---|---|")
    for name in pipelines:
        group = [r for r in results if r.pipeline == name]
        if not group:
            continue
        best = next((s for s in summaries if s.pipeline == name), None)
        steps = ", ".join(STEP_NOTES[step] for step in PIPELINES.get(name, ())) or "none"
        add("| `{0}` | {1} | {2}/{3} | {4} | {5:.2f} | `{6}` ({7}/{8}) |".format(
            name, steps, sum(1 for r in group if r.passes), len(group),
            _pct(statistics.fmean(r.cer for r in group)),
            statistics.fmean(r.seconds for r in group),
            best.label if best else "-", best.passed if best else 0,
            best.samples if best else 0))
    add("")

    add("## Per sample")
    add("")
    for sample in samples:
        group = [r for r in results if r.sample == sample.name]
        add("### {0}".format(sample.name))
        add("")
        if not group:
            add("Not measured.")
            add("")
            continue
        add("Ground truth:")
        add("")
        lines.extend(_quoted(sample.truth))
        add("")
        best = min(group, key=lambda r: (not r.passes, r.cer, r.seconds))
        add("- Configurations passing: {0} of {1}.".format(
            sum(1 for r in group if r.passes), len(group)))
        add("- Best: `{0} --psm {1} -l {2}`, CER {3}{4}.".format(
            best.pipeline, best.psm, best.lang, _pct(best.cer),
            ", " + best.error if best.error else ""))
        chosen = None
        if primary is not None:
            chosen = next((r for r in group if r.config == primary.config), None)
        if chosen is not None:
            add("- Primary: CER {0}, {1}{2}{3}.".format(
                _pct(chosen.cer), "passes" if chosen.passes else "fails",
                ", label removed" if chosen.score and chosen.score.label_stripped else "",
                ", " + chosen.error if chosen.error else ""))
            add("")
            add("Primary reading:")
            add("")
            lines.extend(_quoted(chosen.text))
        if best is not chosen and best.text != (chosen.text if chosen else None):
            add("")
            add("Best reading:")
            add("")
            lines.extend(_quoted(best.text))
        add("")

    add("## Definitions")
    add("")
    add("- **CER / WER:** character / word edits (Levenshtein) divided by the ground truth's "
        "length. Raw compares the text as read; normalised first applies Unicode NFC, straight "
        "apostrophes and quotes, single spaces (newlines and non-breaking spaces included) and "
        "removes the space before ! ? ; : (case and accents are kept).")
    add("- **Sender label:** when the ground truth has no `[Name] says:` label, a label at the "
        "start of the reading is removed before scoring.")
    add("- **Pass:** normalised CER at most {0:.0%} or at most one small edit (one run of "
        "adjacent edits, up to {1} characters), with no negation or number change.".format(
            TARGET_CER, SMALL_EDIT_MAX_CHARS))
    add("- **Negation:** missed or added ne, n', pas, plus, jamais or rien. **Numbers:** missed or "
        "added digit groups such as 20h30 or 1,5. **Accents:** letters read with a missing, "
        "extra or wrong accent; the summaries count them only in readings that pass, as a "
        "failed reading is retyped anyway.")
    add("- **Confidence:** Tesseract's mean word confidence from the TSV. **Time:** pipeline and "
        "PNG encoding plus the Tesseract call, per crop.")
    add("- **Fallback:** a pipeline of another family (not only a margin or upscale variant of "
        "the primary) that passes the most samples the primary misses; if there are none, the "
        "best-ranked such pipeline that removes background detail.")
    add("")
    return "\n".join(lines)


def write_reports(folder, samples, results, summaries, recommendation, meta):
    """Write ocr_report.md and ocr_report.csv into folder; returns both paths."""
    folder = Path(folder)
    md_path, csv_path = folder / REPORT_MD, folder / REPORT_CSV
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for result in results:
            writer.writerow(_csv_row(result))
    md_path.write_text(render_markdown(samples, results, summaries, recommendation, meta),
                       encoding="utf-8")
    return md_path, csv_path


# ---------------------------------------------------------------------------
# 9. Command line
# ---------------------------------------------------------------------------

SAMPLES_HELP = """\
No usable OCR samples in {folder}

To add samples:
  1. In ESO, crop one chat message (with any wrapped lines) from a screenshot
     and save it as a PNG named msg01.png, msg02.png, and so on.
  2. Beside each one, save msg01.txt, msg02.txt, ... (UTF-8) holding the exact
     French text of that message, as you would type it, punctuation and
     accents included. Leave out the "[Name] says:" label: it is removed
     from what Tesseract reads. A note after a blank line is ignored.
  3. Aim for 20 varied messages: whispers, bright spell effects, fading text,
     coloured names, wrapped lines, slang, accents, times, numbers and
     negation (ne ... pas).
  4. Run again: python tools/ocr_poc.py
Keep samples in a git-ignored folder (notes/ is ignored): the reports quote chat text."""

NOT_FOUND_HELP = (
    "Install Tesseract 5 for Windows (the UB Mannheim build) with the French and "
    "English language data, or pass --tesseract \"C:\\path\\to\\tesseract.exe\".")


def _error(message):
    print(message, file=sys.stderr)


def _unique_csv(value):
    items = []
    for item in value.split(","):
        item = item.strip()
        if item and item not in items:
            items.append(item)
    if not items:
        raise argparse.ArgumentTypeError("give at least one value")
    return items


def _pipeline_list(value):
    names = _unique_csv(value)
    unknown = [n for n in names if n not in PIPELINES]
    if unknown:
        raise argparse.ArgumentTypeError("unknown pipeline(s): {0}. Choose from: {1}".format(
            ", ".join(unknown), ", ".join(PIPELINES)))
    return names


def _psm_list(value):
    modes = []
    for item in _unique_csv(value):
        try:
            mode = int(item)
        except ValueError:
            raise argparse.ArgumentTypeError(
                "page segmentation modes are numbers, such as 6,7,11") from None
        if mode not in VALID_PSMS:
            raise argparse.ArgumentTypeError("--psm {0} cannot be used; choose from {1}".format(
                mode, ",".join(str(m) for m in VALID_PSMS)))
        modes.append(mode)
    return modes


_LANG_SPEC = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\+[A-Za-z][A-Za-z0-9_]*)*$")


def _lang_list(value):
    langs = _unique_csv(value)
    bad = [lang for lang in langs if not _LANG_SPEC.match(lang)]
    if bad:
        raise argparse.ArgumentTypeError(
            "not a Tesseract language: {0} (use codes such as fra or fra+eng)".format(
                ", ".join(bad)))
    return langs


def _timeout(value):
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("the timeout is a number of seconds") from None
    if not seconds > 0:
        raise argparse.ArgumentTypeError("the timeout must be more than 0 seconds")
    return seconds


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="ocr_poc.py",
        description="Measure how well Tesseract reads ESO chat crops, and how much image "
                    "preprocessing it needs. Writes ocr_report.md and ocr_report.csv into "
                    "the samples folder.",
        epilog="Pipelines: " + "; ".join(
            "{0} ({1})".format(name, " + ".join(steps) or "unchanged")
            for name, steps in PIPELINES.items()))
    parser.add_argument("--samples", type=Path, default=DEFAULT_SAMPLES_DIR,
                        help="folder of msgNN.png crops with msgNN.txt ground truth "
                             "(default: notes/ocr_samples)")
    parser.add_argument("--tesseract", default=None,
                        help="path to tesseract.exe (default: PATH, then the standard install)")
    parser.add_argument("--pipelines", type=_pipeline_list, default=list(PIPELINES),
                        help="comma-separated pipeline names (default: all)")
    parser.add_argument("--psm", type=_psm_list, default=list(DEFAULT_PSMS),
                        help="comma-separated page segmentation modes (default: 6,7,11)")
    parser.add_argument("--langs", type=_lang_list, default=list(DEFAULT_LANGS),
                        help="comma-separated languages (default: fra,fra+eng)")
    parser.add_argument("--timeout", type=_timeout, default=DEFAULT_TIMEOUT,
                        help="seconds allowed per Tesseract call (default: 30)")
    return parser.parse_args(argv)


def main(argv=None, *, runner=None, which=None, isfile=None):
    """Run the proof of concept. runner, which and isfile are for tests."""
    args = parse_args(argv)
    folder = Path(args.samples)
    samples, warnings = load_samples(folder)
    if not samples:
        for warning in warnings:
            print("Note: " + warning)
        print(SAMPLES_HELP.format(folder=folder))
        return EXIT_NO_SAMPLES

    try:
        exe = find_tesseract(args.tesseract, which=which or shutil.which,
                             isfile=isfile or os.path.isfile)
    except TesseractNotFound as exc:
        _error("{0}\n{1}".format(exc, NOT_FOUND_HELP))
        return EXIT_NO_TESSERACT
    if exe is None:
        _error("Tesseract was not found on PATH or at {0}.\n{1}".format(
            DEFAULT_TESSERACT_PATH, NOT_FOUND_HELP))
        return EXIT_NO_TESSERACT
    tesseract = Tesseract(exe, timeout=args.timeout, runner=runner)
    try:
        available = tesseract.list_languages()
    except OcrError as exc:
        _error("Could not list the languages of {0}: {1}".format(exe, exc))
        return EXIT_NO_TESSERACT
    missing = missing_languages(args.langs, available)
    if missing:
        installed = sorted(available)
        shown = ", ".join(installed[:12]) + (", ..." if len(installed) > 12 else "")
        _error("Tesseract at {0} has no language data for: {1}. Installed: {2}.\n"
               "Add the missing .traineddata files to its tessdata folder (or rerun its "
               "installer and tick the languages), or narrow the run with --langs.".format(
                   exe, ", ".join(missing), shown or "none"))
        return EXIT_NO_TESSERACT
    if Image is None:
        _error("Pillow is needed to prepare the images and is not installed for {0}.".format(
            sys.executable))
        return EXIT_NO_PILLOW

    version = tesseract.version()
    configs = len(args.pipelines) * len(args.psm) * len(args.langs)
    print("Plume OCR proof of concept")
    print("Tesseract: {0} ({1})".format(version, exe))
    print("Samples: {0} in {1}".format(len(samples), folder))
    print("Matrix: {0} pipelines x {1} PSM x {2} languages = {3} configurations, "
          "{4} OCR calls".format(len(args.pipelines), len(args.psm), len(args.langs), configs,
                                 configs * len(samples)))
    for warning in warnings:
        print("Note: " + warning)

    results = run_matrix(samples, tesseract, args.pipelines, args.psm, args.langs,
                         progress=print, warnings=warnings)
    if not results:
        _error("No sample image could be read, so no report was written.")
        return EXIT_NO_SAMPLES
    summaries = summarise(results)
    recommendation = recommend(summaries, results)
    measured_names = {r.sample for r in results}
    measured = [s for s in samples if s.name in measured_names]
    warnings.extend(truth_mismatch_warnings(results))
    if len(measured) < TRIAL_SAMPLES:
        warnings.insert(0, "Only {0} sample(s) measured: the trial in notes_034 asks for {1} "
                           "representative messages. Below 10 samples, the {2:.0%} bar means "
                           "every sample must pass.".format(len(measured), TRIAL_SAMPLES,
                                                            TARGET_PASS_SHARE))
    meta = {"generated": datetime.now().strftime("%Y-%m-%d %H:%M"), "tesseract": exe,
            "version": version, "pipelines": args.pipelines, "psms": args.psm,
            "langs": args.langs, "timeout": args.timeout, "warnings": warnings}
    try:
        md_path, csv_path = write_reports(folder, measured, results, summaries, recommendation,
                                          meta)
    except OSError as exc:
        _error("Could not write the reports into {0}: {1}".format(folder, exc.strerror or exc))
        return EXIT_NO_SAMPLES

    print("")
    print("Top configurations (of {0}):".format(len(summaries)))
    for rank, s in enumerate(summaries[:5], 1):
        print("  {0}. {1:<36} pass {2}/{3}  CER {4:>6}  negation {5}  numbers {6}  "
              "{7:.2f} s  bar {8}".format(rank, s.label, s.passed, s.samples, _pct(s.mean_cer),
                                         s.negation_errors, s.number_errors, s.mean_seconds,
                                         "met" if s.meets_bar else "not met"))
    primary, fallback = recommendation.primary, recommendation.fallback
    print("Primary:  " + primary.label)
    print("Fallback: " + (fallback.label if fallback else "none") + " (busy backgrounds)")
    gaps = bar_shortfalls(primary)
    print("Success bar: " + ("met" if not gaps else "not met - " + "; ".join(gaps)))
    for warning in warnings:
        print("Warning: " + warning)
    print("Report: {0}".format(md_path))
    print("CSV:    {0}".format(csv_path))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
