#!/usr/bin/env python3
# Copyright (c) 2026 Mark Hawksworth. All rights reserved.
# Not to be copied or altered without express permission. See LICENSE.
"""
Plume chat capture: a screen area to French text (v1.83).

Copyright (c) 2026 Mark Hawksworth. All rights reserved.

The local half of Capture chat: rectangle maths for the selection overlay,
a Pillow screen grab, and Tesseract OCR with the configuration that
tools/ocr_poc.py measured on real ESO chat (v1.82, v1.83): colour key plus
3x upscale ("key-x3"), --psm 11, -l fra. The pipeline, the Tesseract wrapper
and the TSV parser are imported from that tool rather than copied, so the
app runs exactly what was measured.

No network and no Tk here: plume.py owns the overlay window, the optional
model clean-up and the translation. Nothing in this module logs or prints
chat text, and no image is written to disk unless the caller passes a debug
folder.

Sections:
    1. Constants and messages.
    2. Selection rectangle maths.
    3. Tesseract checks.
    4. Grab, preprocess and read.
    5. Tidying a reading.
    6. Checking a model clean-up.
    7. Debug captures.
"""

from __future__ import annotations

import difflib
import math
import os
import re
import shutil
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime

from tools import ocr_poc as _poc

try:  # pragma: no cover - environment-dependent
    from PIL import ImageGrab
except Exception:  # pragma: no cover
    ImageGrab = None


# ---------------------------------------------------------------------------
# 1. Constants and messages
# ---------------------------------------------------------------------------

DEFAULT_TESSERACT_PATH = _poc.DEFAULT_TESSERACT_PATH
OCR_PIPELINE = "key-x3"
OCR_PSM = 11
OCR_LANG = "fra"
# A chat crop takes about half a second; a whole-screen selection a few.
OCR_TIMEOUT = 15.0
CHECK_TIMEOUT = 10.0
# Smaller than this, in physical pixels either way, is a click, not a box.
MIN_SELECTION_PX = 8
CAPTURE_DIM = 0.35  # how far the frozen still is darkened under the overlay
DEBUG_CAPTURES_SUBDIR = os.path.join("notes", "ocr_samples", "captures")

# Fixed messages: none of them ever carries chat text.
PILLOW_MISSING_MESSAGE = (
    "Capture chat needs Pillow. Install it with: pip install Pillow"
)
TESSERACT_MISSING_MESSAGE = (
    "Tesseract OCR was not found at {path}. Install Tesseract 5 with French "
    "language data, or set its path in Settings."
)
FRENCH_DATA_MISSING_MESSAGE = (
    "Tesseract is installed, but its French language data (fra.traineddata) "
    "is missing. Reinstall Tesseract with French selected, or add "
    "fra.traineddata to its tessdata folder."
)
TESSERACT_START_FAILED_MESSAGE = "Tesseract could not be started at {path}."
TESSERACT_CHECK_TIMEOUT_MESSAGE = (
    "Tesseract did not answer within {seconds:g} s. Try again in a moment."
)
OCR_TIMEOUT_MESSAGE = (
    "Tesseract took longer than {seconds:g} s. Try a smaller area."
)
OCR_FAILED_MESSAGE = "Tesseract could not read the capture."
GRAB_FAILED_MESSAGE = "The screen could not be captured."


class CaptureError(Exception):
    """A capture problem whose message is fit for the status bar or a dialog."""


# ---------------------------------------------------------------------------
# 2. Selection rectangle maths
# ---------------------------------------------------------------------------

def normalise_rect(x0, y0, x1, y1):
    """(left, top, right, bottom) from two drag corners given in any order."""
    left, right = sorted((int(round(x0)), int(round(x1))))
    top, bottom = sorted((int(round(y0)), int(round(y1))))
    return left, top, right, bottom


def clamp_rect(rect, width, height):
    """Keep a rectangle inside a width x height area."""
    left, top, right, bottom = rect
    return (min(max(left, 0), width), min(max(top, 0), height),
            min(max(right, 0), width), min(max(bottom, 0), height))


def scale_rect(rect, scale_x, scale_y):
    """Scale outwards, so a scaled box never loses an edge pixel."""
    left, top, right, bottom = rect
    return (math.floor(left * scale_x), math.floor(top * scale_y),
            math.ceil(right * scale_x), math.ceil(bottom * scale_y))


def rect_size(rect):
    left, top, right, bottom = rect
    return right - left, bottom - top


def rects_overlap(a, b):
    """True when two (left, top, right, bottom) boxes share any area."""
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def unscale_rect(rect, overlay_size, screen_size):
    """A screen-grab box mapped back to overlay coordinates, for drawing."""
    overlay_w, overlay_h = overlay_size
    screen_w, screen_h = screen_size
    if min(overlay_w, overlay_h, screen_w, screen_h) <= 0:
        return None
    return clamp_rect(scale_rect(rect, overlay_w / screen_w, overlay_h / screen_h),
                      overlay_w, overlay_h)


def selection_to_bbox(start, end, overlay_size, screen_size,
                      min_px=MIN_SELECTION_PX):
    """Map an overlay drag to the screen-grab box, in physical pixels.

    *start* and *end* are (x, y) in overlay coordinates; *overlay_size* is
    the overlay's (width, height) as Tk reports it and *screen_size* the
    size Pillow grabs. The two differ only when Windows scales the display
    for a process that is not DPI aware. Returns (left, top, right, bottom),
    or None when the selection is smaller than *min_px* either way.
    """
    overlay_w, overlay_h = overlay_size
    screen_w, screen_h = screen_size
    if min(overlay_w, overlay_h, screen_w, screen_h) <= 0:
        return None
    rect = clamp_rect(normalise_rect(start[0], start[1], end[0], end[1]),
                      overlay_w, overlay_h)
    rect = clamp_rect(scale_rect(rect, screen_w / overlay_w, screen_h / overlay_h),
                      screen_w, screen_h)
    width, height = rect_size(rect)
    if width < min_px or height < min_px:
        return None
    return rect


def coerce_area(value, screen_size=None, min_px=MIN_SELECTION_PX):
    """A remembered area as a (left, top, right, bottom) tuple, or None.

    Accepts four whole numbers with a positive size, such as a JSON list
    from the configuration. With *screen_size*, an area that no longer fits
    the screen (the display changed) is None too.
    """
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    if not all(isinstance(n, int) and not isinstance(n, bool) for n in value):
        return None
    left, top, right, bottom = value
    if left < 0 or top < 0 or right - left < min_px or bottom - top < min_px:
        return None
    if screen_size is not None:
        width, height = screen_size
        if right > width or bottom > height:
            return None
    return left, top, right, bottom


# ---------------------------------------------------------------------------
# 3. Tesseract checks
# ---------------------------------------------------------------------------

def resolve_tesseract_path(value, isfile=os.path.isfile):
    """The configured path, without the quotes Explorer's Copy as path adds.

    Blank or a bare "tesseract" means the one on PATH, then the standard
    install, as in find_tesseract (v2.10). plume.py stores the standard path
    for a blank setting, so PATH is also tried when nothing is there.
    """
    text = value.strip().strip('"').strip() if isinstance(value, str) else ""
    if (text.casefold() not in ("", "tesseract", "tesseract.exe")
            and (text != DEFAULT_TESSERACT_PATH or isfile(text))):
        return text
    on_path = shutil.which("tesseract")
    # Full paths only: on Windows, which() looks in the current folder first.
    if on_path and os.path.isabs(on_path):
        return on_path
    return DEFAULT_TESSERACT_PATH


def check_tesseract(path, runner=None, isfile=os.path.isfile):
    """"" when Tesseract at *path* can read French, else a message to show.

    Runs `tesseract --list-langs` (no shell, no console window, a timeout);
    *runner* stands in for subprocess.run in tests.
    """
    path = resolve_tesseract_path(path, isfile)
    # A path with an embedded NUL cannot exist, and isfile may raise on one.
    if "\x00" in path or not isfile(path):
        return TESSERACT_MISSING_MESSAGE.format(path=path.replace("\x00", ""))
    try:
        languages = _poc.Tesseract(path, timeout=CHECK_TIMEOUT,
                                   runner=runner).list_languages()
    except _poc.OcrTimeout:
        return TESSERACT_CHECK_TIMEOUT_MESSAGE.format(seconds=CHECK_TIMEOUT)
    except _poc.OcrError:
        return TESSERACT_START_FAILED_MESSAGE.format(path=path)
    if OCR_LANG not in languages:
        return FRENCH_DATA_MISSING_MESSAGE
    return ""


def pillow_available():
    return _poc.Image is not None and ImageGrab is not None


# ---------------------------------------------------------------------------
# 4. Grab, preprocess and read
# ---------------------------------------------------------------------------

@dataclass
class CaptureReading:
    raw_text: str        # what Tesseract returned, line breaks kept
    text: str            # raw_text less obvious noise lines (tidy_reading)
    mean_conf: float | None
    seconds: float
    saved_path: str = ""  # debug image, only when a debug folder was given
    # Word confidences, one tuple per line of text (v1.91); empty if unknown.
    line_confs: tuple = ()


def grab_area(bbox, grab=None):
    """Grab (left, top, right, bottom) of the primary display.

    *grab* stands in for PIL.ImageGrab.grab in tests.
    """
    if grab is None:
        if not pillow_available():
            raise CaptureError(PILLOW_MISSING_MESSAGE)
        grab = ImageGrab.grab
    try:
        return grab(bbox=tuple(bbox))
    except CaptureError:
        raise
    except Exception:
        raise CaptureError(GRAB_FAILED_MESSAGE) from None


def grab_screen(grab=None):
    """Grab the whole primary display once (the frozen still, v1.84).

    *grab* stands in for PIL.ImageGrab.grab in tests.
    """
    if grab is None:
        if not pillow_available():
            raise CaptureError(PILLOW_MISSING_MESSAGE)
        grab = ImageGrab.grab
    try:
        return grab()
    except CaptureError:
        raise
    except Exception:
        raise CaptureError(GRAB_FAILED_MESSAGE) from None


def crop_frozen(frozen, bbox):
    """The selected area cut from the frozen still: no second grab.

    The box is in the still's own pixels (physical, as the grab). It is
    clamped to the image; an empty result raises CaptureError.
    """
    try:
        width, height = frozen.size
        left, top, right, bottom = clamp_rect(
            tuple(int(v) for v in bbox), width, height)
    except (AttributeError, TypeError, ValueError):
        raise CaptureError(GRAB_FAILED_MESSAGE) from None
    if right - left < 1 or bottom - top < 1:
        raise CaptureError(GRAB_FAILED_MESSAGE)
    return frozen.crop((left, top, right, bottom))


def dim_frozen(frozen, size, strength=CAPTURE_DIM):
    """The still scaled to the overlay and darkened, for display only."""
    from PIL import Image  # only reached when Pillow is present
    shown = frozen.convert("RGB").resize(tuple(size))
    return Image.blend(shown, Image.new("RGB", shown.size, "black"), strength)


def preprocess(img, hue_windows=None):
    """The measured pipeline, run by tools/ocr_poc.py's own code.

    *hue_windows*: (centre, tolerance) hue windows of the coloured chat
    channels chosen in Settings (v1.91). None keeps the measured white/pale
    key exactly as it was.
    """
    if hue_windows:
        return _poc.apply_pipeline(img, OCR_PIPELINE, hue_windows=tuple(hue_windows))
    return _poc.apply_pipeline(img, OCR_PIPELINE)


def read_image(img, tesseract_path, timeout=OCR_TIMEOUT, runner=None,
               hue_windows=None):
    """OCR one image with the measured settings; returns an OcrText."""
    png = _poc.png_bytes(preprocess(img, hue_windows))
    tesseract = _poc.Tesseract(resolve_tesseract_path(tesseract_path),
                               timeout=timeout, runner=runner)
    try:
        tsv = tesseract.ocr_tsv(png, OCR_LANG, OCR_PSM)
    except _poc.OcrTimeout:
        raise CaptureError(OCR_TIMEOUT_MESSAGE.format(seconds=timeout)) from None
    except _poc.OcrError:
        raise CaptureError(OCR_FAILED_MESSAGE) from None
    return _poc.parse_tsv(tsv)


def capture_and_read(bbox, tesseract_path, timeout=OCR_TIMEOUT, debug_dir=None,
                     grab=None, runner=None, clock=time.perf_counter, now=None,
                     frozen=None, hue_windows=None):
    """Cut the area from the frozen still (or grab it when no still is
    given), optionally keep a debug copy, and read it.

    Meant for a worker thread: it blocks for the grab and the Tesseract
    call. Raises CaptureError with a fixed, user-facing message.
    """
    started = clock()
    img = crop_frozen(frozen, bbox) if frozen is not None else grab_area(bbox, grab)
    saved = save_debug_capture(img, debug_dir, now) if debug_dir else ""
    reading = read_image(img, tesseract_path, timeout, runner,
                         hue_windows=hue_windows)
    text, line_confs = _tidy_with_confidences(reading)
    return CaptureReading(raw_text=reading.text, text=text,
                          mean_conf=reading.mean_conf,
                          seconds=clock() - started, saved_path=saved,
                          line_confs=line_confs)


# --- Background watch text-mask change gate (v1.87) ------------------------

WATCH_SIGNATURE_GRID = (48, 24)
WATCH_MIN_TEXT_CELLS = 2
WATCH_DIFF_THRESHOLD = 0.015
WATCH_MIN_PIXEL_DELTA = 20


def text_mask_signature(img, grid=WATCH_SIGNATURE_GRID, hue_windows=None):
    """Compact signature of isolated chat-text pixels: (bytes, fg_cell_count).

    Uses the HSV colour key (black text on white) rather than raw RGB pixels
    so moving 3D scenery behind ESO's semi-transparent chat box does not
    trigger OCR. *hue_windows* must be the ones OCR uses (v1.91), so the
    camera-motion guard sees exactly the text Tesseract will read.
    """
    if hue_windows:
        mask = _poc.colour_key(img, hue_windows=tuple(hue_windows))
    else:
        mask = _poc.colour_key(img)
    small = mask.resize(tuple(grid))
    raw = small.tobytes()
    fg_cells = sum(1 for px in raw if px < 250)
    return raw, fg_cells


def mask_signature_changed(previous, current,
                           threshold=WATCH_DIFF_THRESHOLD,
                           min_delta=WATCH_MIN_PIXEL_DELTA,
                           min_text_cells=WATCH_MIN_TEXT_CELLS) -> bool:
    """True when *current* holds text and differs meaningfully from *previous*.

    Blank / faded-out frames (fg_cells < *min_text_cells*) return False so
    Tesseract is skipped when chat has faded away.
    """
    if current is None:
        return False
    curr_bytes, curr_fg = current
    if not curr_bytes or curr_fg < min_text_cells:
        return False
    if previous is None:
        return True
    prev_bytes, _ = previous
    if not prev_bytes or len(prev_bytes) != len(curr_bytes):
        return True
    changed = sum(
        1 for a, b in zip(prev_bytes, curr_bytes) if abs(a - b) >= min_delta
    )
    return (changed / len(curr_bytes)) >= threshold


def capture_and_read_if_changed(bbox, tesseract_path, previous_sig=None,
                                timeout=OCR_TIMEOUT, debug_dir=None,
                                grab=None, runner=None,
                                clock=time.perf_counter, now=None,
                                signature_fn=None, hue_windows=None):
    """Grab *bbox*, check its text-mask signature, and run OCR only if changed.

    Returns (signature, CaptureReading_or_None). Meant for a Watch-mode worker
    thread; raises CaptureError on grab or OCR failure. *hue_windows* (v1.91)
    goes to both the signature and the OCR, so they key the same text.
    """
    started = clock()
    img = grab_area(bbox, grab)
    sig = (
        signature_fn(img) if callable(signature_fn)
        else text_mask_signature(img, hue_windows=hue_windows)
    )
    if not mask_signature_changed(previous_sig, sig):
        return sig, None
    saved = save_debug_capture(img, debug_dir, now) if debug_dir else ""
    reading = read_image(img, tesseract_path, timeout, runner,
                         hue_windows=hue_windows)
    text, line_confs = _tidy_with_confidences(reading)
    return sig, CaptureReading(
        raw_text=reading.text,
        text=text,
        mean_conf=reading.mean_conf,
        seconds=clock() - started,
        saved_path=saved,
        line_confs=line_confs,
    )


# ---------------------------------------------------------------------------
# 5. Tidying a reading
# ---------------------------------------------------------------------------

_LETTER_RUN = re.compile(r"[^\W\d_]{2}")
_LETTER_OR_DIGIT = re.compile(r"[^\W_]")
# Punctuation that can end a wrapped French line on its own ("?" after a
# space), so a line holding only these is kept.
_SENTENCE_MARKS = frozenset(".,;:!?…'’\"«»()-")

# Deterministic post-OCR character-recognition normalisation for ESO 'Say'
# readings (v2.01). Strictly targets unmistakable ESO font / Tesseract -l fra
# confusions without touching valid words, numbers, negations or sender names.
_FRENCH_LETTER_CLASS = r"A-Za-zÀÂÆÇÉÈÊËÎÏÔŒÙÛÜŸàâæçéèêëîïôœùûüÿ"
# Sender-label boundary: normalise OCR-misread 'says' / 'dit' tokens and ensure
# a space between the closing bracket and verb ("[PlayerOne]savs:" ->
# "[PlayerOne] says:"). Bracket glyphs themselves are left intact.
_SAY_LABEL_VERB_RE = re.compile(
    r"^(.*?)([\]\)\}\|])?\s*([s5]a[yv][s5]?|d[i1l]t)(\s*[:;.,]?\s*)$",
    re.IGNORECASE,
)
# Trailing or sentence-ending exclamation mark misread as a pipe ('bonjour |').
_PIPE_BANG_RE = re.compile(
    r"(?<=[{}.,;?!»\)\"'])\s*\|(?=(?:\s|$))".format(_FRENCH_LETTER_CLASS)
)
# Broken French elision apostrophes: stray backtick/acute/prime or spurious
# space right after the apostrophe ("C' est" -> "C'est", "d' avoir" -> "d'avoir").
_ELISION_SPACE_RE = re.compile(
    r"(?<!\w)(c|d|j|l|m|n|s|t|qu|jusqu|lorsqu|puisqu|quelqu|aujourd)"
    r"(['’`´′])\s+(?=[{}])".format(_FRENCH_LETTER_CLASS),
    re.IGNORECASE,
)
_ELISION_MARK_RE = re.compile(
    r"(?<!\w)(c|d|j|l|m|n|s|t|qu|jusqu|lorsqu|puisqu|quelqu|aujourd)"
    r"[`´′](?=[{}])".format(_FRENCH_LETTER_CLASS),
    re.IGNORECASE,
)
# Leading pipe misread for 'l' before an elision apostrophe ("|'aide" -> "l'aide").
_PIPE_ELISION_RE = re.compile(
    r"(?<!\w)\|(['’])(?=[{}])".format(_FRENCH_LETTER_CLASS)
)
# Capital 'I' misread as '|' or '1' in "Il" before common French verbs.
_IL_OCR_RE = re.compile(
    r"(?<!\w)[|1]l(?=\s+(?:est|a|y|n['’]|ne|faut|va|peut|doit|veut|fait|"
    r"était|avait|sera|aurait)\b)",
    re.IGNORECASE,
)
# Hallucinated grave/circumflex on interjections ("Àh ok" -> "Ah ok").
_INTERJECTION_ACCENT_RE = re.compile(
    r"(?<!\w)([ÀÂàâ])h(?!\w)|(?<!\w)([Ôô])h(?!\w)"
)
# Fused leading symbol-junk prefix glued directly onto a letter ("-_et" -> "et").
_FUSED_NOISE_PREFIX_RE = re.compile(
    r"^[-_~=]{{2,}}(?=[{}])".format(_FRENCH_LETTER_CLASS)
)
# Unambiguous digit-for-letter substitutions inside common French chat words
# (zero-ambiguity table: never touches coordinates, times or ESO item codes).
_FRENCH_DIGIT_CONFUSIONS = {
    "b0njour": "bonjour",
    "b0nsoir": "bonsoir",
    "d0njon": "donjon",
    "p0ur": "pour",
    "v0us": "vous",
    "n0us": "nous",
    "t0ut": "tout",
    "m0i": "moi",
    "t0i": "toi",
    "s0ir": "soir",
    "c'e5t": "c'est",
    "c’e5t": "c’est",
    "pa5": "pas",
    "plu5": "plus",
    "mai5": "mais",
    "dan5": "dans",
    "trè5": "très",
    "5alut": "salut",
    "5vp": "svp",
    "merc1": "merci",
    "r1en": "rien",
    "b1en": "bien",
    "qu1": "qui",
    "ou1": "oui",
    "v1ens": "viens",
}
_FRENCH_DIGIT_WORD_RE = re.compile(
    r"(?<!\w)("
    + "|".join(re.escape(k) for k in sorted(_FRENCH_DIGIT_CONFUSIONS, key=len, reverse=True))
    + r")(?!\w)",
    re.IGNORECASE,
)


def _match_case(template: str, replacement: str) -> str:
    """Apply *template*'s capitalisation style (UPPER, Title, lower) to *replacement*."""
    letters = [ch for ch in template if ch.isalpha()]
    if letters and all(ch.isupper() for ch in letters):
        return replacement.upper()
    if template and template[0].isupper():
        return replacement[0].upper() + replacement[1:]
    return replacement


def _normalise_say_label(label: str) -> str:
    """Normalise OCR-misread 'says'/'dit' verbs and bracket spacing in *label*."""
    match = _SAY_LABEL_VERB_RE.match(label)
    if not match:
        return label
    head, bracket, verb, tail = match.groups()
    lowered = verb.casefold()
    if lowered in ("says", "dit"):
        # Clean verb already; only fix missing space after closing bracket.
        if bracket and not re.search(r"[\]\)\}\|]\s+", label):
            return "{}{} {}{}".format(head, bracket, verb, tail)
        return label
    canonical = "dit" if lowered.startswith("d") else "says"
    if bracket:
        return "{}{} {}{}".format(head, bracket, canonical, tail)
    # No closing bracket: keep a single space between name and verb.
    return "{} {}{}".format(head.rstrip(), canonical, tail)


def _normalise_say_body(body: str) -> str:
    """Deterministic ESO font & French diacritic clean-up for a message body."""
    if not body:
        return body
    out = _FUSED_NOISE_PREFIX_RE.sub("", body)

    def _pipe_to_bang(match):
        raw = match.group(0)
        return raw[:-1] + "!"

    out = _PIPE_BANG_RE.sub(_pipe_to_bang, out)
    out = _PIPE_ELISION_RE.sub(r"l\1", out)
    out = _ELISION_MARK_RE.sub(r"\1'", out)
    out = _ELISION_SPACE_RE.sub(
        lambda m: "{}{}".format(
            m.group(1),
            m.group(2) if m.group(2) in ("'", "’") else "'",
        ),
        out,
    )
    out = _IL_OCR_RE.sub(
        lambda m: "IL" if m.group(0)[-1].isupper() else "Il", out
    )

    def _fix_interjection(match):
        if match.group(1):
            return ("A" if match.group(1).isupper() else "a") + "h"
        return ("O" if match.group(2).isupper() else "o") + "h"

    out = _INTERJECTION_ACCENT_RE.sub(_fix_interjection, out)
    out = _FRENCH_DIGIT_WORD_RE.sub(
        lambda m: _match_case(
            m.group(0), _FRENCH_DIGIT_CONFUSIONS[m.group(0).casefold()]
        ),
        out,
    )
    return out


def normalise_say_ocr_line(line: str) -> str:
    """Apply deterministic ESO 'Say' post-OCR normalisation to one line (v2.01).

    Normalises Unicode to NFC, cleans OCR-misread 'says'/'dit' sender-label
    boundaries without touching sender names or brackets, and fixes common
    ESO font confusions in the message body (e.g. 'bonjour |' -> 'bonjour !',
    "C' est" -> "C'est", 'Àh' -> 'Ah', 'b0njour' -> 'bonjour').
    """
    if not isinstance(line, str) or not line:
        return ""
    nfc = unicodedata.normalize("NFC", line)
    label, body = _poc.split_sender_label(nfc)
    if label:
        return _normalise_say_label(label) + _normalise_say_body(body)
    return _normalise_say_body(nfc)


def normalise_say_ocr_text(text: str) -> str:
    """Apply deterministic ESO 'Say' post-OCR normalisation to every line."""
    if not isinstance(text, str) or not text:
        return ""
    return "\n".join(normalise_say_ocr_line(line) for line in text.splitlines())


def _is_symbol_noise(line):
    stripped = "".join(line.split())
    if not stripped or _LETTER_OR_DIGIT.search(stripped):
        return False
    return any(ch not in _SENTENCE_MARKS for ch in stripped)


def tidy_reading(text):
    """Drop lines that are clearly image noise and normalise obvious OCR slips.

    A line of symbols with no letter or digit ("+", "|") is noise, unless
    it is only sentence punctuation such as a wrapped "?". Above the first
    line that starts with a sender label such as "[Name] says:", a line
    without two letters in a row ("+ y") is noise too: busy backgrounds
    above a message leave fragments like these. Kept lines pass through
    deterministic post-OCR normalisation (v2.01: NFC diacritics, 'says'/'dit'
    boundary cleanup, and unmistakable ESO font confusions); valid words,
    accents, names and line breaks stay intact.
    """
    if not isinstance(text, str):
        return ""
    lines = [line.rstrip() for line in text.splitlines()]
    return "\n".join(
        normalise_say_ocr_line(lines[index]) for index in _tidy_kept(lines)
    )


def _tidy_kept(lines):
    """Indices of the lines tidy_reading keeps."""
    labelled = [i for i, line in enumerate(lines)
                if _poc.split_sender_label(line)[0]]
    first_label = labelled[0] if labelled else 0
    kept = []
    for index, line in enumerate(lines):
        if not line.strip() or _is_symbol_noise(line):
            continue
        if index < first_label and not _LETTER_RUN.search(line):
            continue
        kept.append(index)
    return kept


def _tidy_with_confidences(reading):
    """(tidied text, word confidences of each kept line) for a reading (v1.91).

    The confidences stay in step with the kept lines. A reading without them,
    or with a different number of lines, gives none.
    """
    text = getattr(reading, "text", "")
    if not isinstance(text, str):
        return "", ()
    lines = [line.rstrip() for line in text.splitlines()]
    kept = _tidy_kept(lines)
    confs = tuple(getattr(reading, "line_confs", None) or ())
    aligned = bool(confs) and len(confs) == len(lines)
    return ("\n".join(normalise_say_ocr_line(lines[index]) for index in kept),
            tuple(confs[index] for index in kept) if aligned else ())


# ---------------------------------------------------------------------------
# 6. Checking a model clean-up
# ---------------------------------------------------------------------------

# How alike the cleaned text must stay (difflib ratio on normalised text):
# fixing a few letters or dropping a noise line keeps it well above this,
# while a paraphrase falls below.
CLEANUP_MIN_SIMILARITY = 0.8
CLEANUP_MAX_GROWTH = 1.15  # times the source length, plus a few characters
_WORDS = re.compile(r"\S+")


def meaning_changes(before, after):
    """Negation words and numbers gained or lost between two texts.

    The same checks tools/ocr_poc.py scores readings with (ne, n', pas,
    plus, jamais, rien; numbers such as 20h30 or 1,5). Returns a list of
    the changed items; empty when both texts agree.
    """
    negation_missed, negation_added = _poc.negation_changes(before, after)
    numbers_missed, numbers_added = _poc.number_changes(before, after)
    return negation_missed + negation_added + numbers_missed + numbers_added


def cleanup_is_acceptable(source, cleaned):
    """True when a model clean-up stayed a light touch-up of *source*.

    The prompt asks for obvious misreads only; this holds the model to it.
    Rejected: empty text, more lines than the source, much longer text, any
    negation word or number gained or lost, or text too unlike the source
    (a paraphrase or invented words).
    """
    if not isinstance(cleaned, str) or not cleaned.strip():
        return False
    if not isinstance(source, str) or not source.strip():
        return False
    source_lines = [line for line in source.splitlines() if line.strip()]
    cleaned_lines = [line for line in cleaned.splitlines() if line.strip()]
    if len(cleaned_lines) > len(source_lines):
        return False
    if len(cleaned.strip()) > len(source.strip()) * CLEANUP_MAX_GROWTH + 6:
        return False
    if meaning_changes(source, cleaned):
        return False
    ratio = difflib.SequenceMatcher(
        None, _poc.normalise(source), _poc.normalise(cleaned), autojunk=False,
    ).ratio()
    return ratio >= CLEANUP_MIN_SIMILARITY


def changed_spans(raw, cleaned):
    """(start, end) offsets of the words in *raw* that the clean-up changed
    or dropped, for highlighting the raw OCR text."""
    tokens = [(m.start(), m.end(), m.group()) for m in _WORDS.finditer(raw or "")]
    matcher = difflib.SequenceMatcher(
        None, [t[2] for t in tokens], _WORDS.findall(cleaned or ""), autojunk=False)
    spans = []
    for tag, i1, i2, _j1, _j2 in matcher.get_opcodes():
        if tag in ("replace", "delete"):
            spans.extend((tokens[k][0], tokens[k][1]) for k in range(i1, i2))
    return spans


def changed_word_count(raw, cleaned):
    """Words changed, dropped or added between *raw* and *cleaned*."""
    matcher = difflib.SequenceMatcher(
        None, _WORDS.findall(raw or ""), _WORDS.findall(cleaned or ""), autojunk=False)
    count = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal":
            count += max(i2 - i1, j2 - j1)
    return count


# ---------------------------------------------------------------------------
# 7. Debug captures
# ---------------------------------------------------------------------------

def debug_captures_dir(base_dir):
    """Where debug captures go: notes/ocr_samples/captures under *base_dir*."""
    return os.path.join(base_dir, DEBUG_CAPTURES_SUBDIR)


def save_debug_capture(img, folder, now=None):
    """Write the grabbed image as a PNG; returns its path, or "" on failure.

    Only ever called when the debug setting is on. A failure never stops
    the capture itself.
    """
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "capture-{}.png".format(stamp))
        suffix = 2
        while os.path.exists(path):
            path = os.path.join(folder, "capture-{}-{}.png".format(stamp, suffix))
            suffix += 1
        img.save(path, format="PNG")
    except Exception:
        return ""
    return path
