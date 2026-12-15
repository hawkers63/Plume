# Changelog

All notable changes to Plume will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

© Mark Hawksworth. All rights reserved.

This file was started on 22 November 2026 from the git commit subjects on
`main`. It does not invent work. The version-by-version plan remains in
`ROADMAP.md`.

## [Unreleased]

## [1.82] - 2026-12-15

- OCR proof of concept for ESO chat, a measurement tool outside the app: `tools/ocr_poc.py` (standard library and Pillow; Plume does not import it) runs chat crops through 12 preprocessing pipelines (greyscale, 2x and 3x Lanczos upscale, autocontrast, global and Otsu thresholds, inversion, a brightness and hue colour key, a margin) with Tesseract `--psm` 6, 7 and 11 in `fra` and `fra+eng`. Each reading is scored against a typed ground truth: raw and normalised CER and WER, corrections needed, accent errors, missed or added negation (ne, n', pas, plus, jamais, rien), changed numbers, mean TSV confidence and time per crop. `ocr_report.md` and `ocr_report.csv` go into the git-ignored samples folder, with a ranking and a primary and fallback recommendation; chat text never reaches the console. Tesseract runs from an argument list with no shell and no console window, under a timeout, with PNG on stdin and TSV on stdout.
- First measurement (5 samples): only the colour key with 3x upscale and `--psm 11` met the bar. `key-x3 --psm 11 -l fra` read all five with at most one small edit each and no negation or number errors, in about 0.4–0.6 s per crop. Pipelines that keep the background read the scenery as text.
- No change to the app's behaviour. `APP_VERSION` 1.82.
- Tests: 862 to 971.

## [1.81] - 2026-12-15

- ElevenLabs speech and the Claude/Ollama backends now share one retry policy and one backoff waiter. `x-should-retry: false` stops at once; `true` allows a retry of an unlisted 5xx; a 4xx other than 408/429 is never retried; `Retry-After` is honoured (a wait over the 30 s budget is refused, not shortened); backoff is bounded with jitter; Stop wakes a backoff wait. 408 is now retried. Speech retry progress reaches the status bar and is announced only for a retry that will happen.
- One Plume per configuration file: a second launch asks the running window to show itself and exits, so two instances can no longer overwrite each other's config or history. Opt out with `--allow-multiple` or `PLUME_ALLOW_MULTIPLE=1`. Windows named mutex; never blocks a start if unavailable.
- Tests: 847 to 862.

## [1.80] - 2026-12-15

- Bug-hunt fixes from the v1.79 audit (notes_032). Critical: consent and history storage load as on only from a genuine JSON `true` (anything else leaves them off and the file counts as damaged); model prose and configured model names no longer reach advisories or the status line (fixed messages and category notes instead); starred history rows survive missing alternatives, and every automatic save, Favourite and History change reads the file strictly, refuses ambiguous files and offers a backed-up repair.
- Moderate: results for work that changed while a request was running (text, Situation, direction, or an edit and its undo) are dropped, success or failure; Stop and edits cancel pending speech; no overwritten or leaked temporary audio file, and failed playback is reported; dialog callbacks survive window shutdown, and Detect keeps a model you edited; protected-item markers are reserved, restored outer-first and checked per output; one shared atomic JSON writer (unique temp file, fsync, no NaN) with write failures kept apart from damage; a null in a history entry no longer breaks reopening.
- Minor: model replies, config and history files share one strict JSON decoder (no NaN, Infinity or repeated fields; deep nesting is handled). "Copy main translation" is no longer clipped at 1000x600 because Speak, Stop and Use as input are sized to their labels.
- Known limitation: two Plume instances can still lose each other's update (no inter-process lock); each write is atomic and uses its own temporary file. Closed in 1.81.

## [1.79] - 2026-12-15

- Slower speech keeps its pitch: opt-in Settings checkbox "Preserve voice pitch during slow playback" (`preserve_speech_pitch`, off by default) time-stretches the audio with a pure standard-library WSOLA stretcher (`time_stretch_pcm16`, `build_speech_wav_bytes`) and keeps the 16,000 Hz frame rate. Off, playback is exactly as in v1.78. Shift+Click on Speak, Speak source or an alternative's Speak plays that phrase once at 0.75× without changing the saved rate. Stretching runs on a worker thread for fresh and cached audio; the pitch note is hidden when preservation is on. Phrasebook footnote now wraps inside its 460 px minimum width.

## [1.78] - 2026-12-15

- Windows ergonomics: Ctrl+Shift+T from Plume's own dialogs is no longer dropped, a busy clipboard is retried without freezing the window and reports "Clipboard is empty or busy.", opt-in quiet Quick translate (Settings) for a hidden window, a tray "Quick translate clipboard" item, and an F1 / Ctrl+/ keyboard shortcut list.

## [1.77] - 2026-12-15

- Sign-offs & tags drawer (closed by default, remembered), three new sign-offs (bon courage, à toute, bisous), texting chips greyed out with "French source only" in English → French. `APP_VERSION` now reads 1.77 (it had stayed at 1.73 through v1.74–v1.76).

## [1.76] - 2026-12-15

- Study decks: new tagged, HTML-safe Anki `.txt` export (the `.tsv` export is unchanged), Markdown history exports now include direction and saved notes, and the Phrasebook has an Export… button (TSV or Markdown).

## [1.75] - 2026-12-14

- End thread button, Ctrl+Shift+R for Reply, and Reopen and reply in History. README now says Use as input leaves the thread alone.

## [1.74] - 2026-12-14

- Retries say what is happening (reason and wait), over-budget Retry-After no longer announces a retry, stale retry lines are dropped, Ollama connection refused fails at once, ElevenLabs audio is capped at 10 MiB.

## [1.73] - 2026-10-22

- Reply says which message it answers (`f4164bb`).

## [1.72] - 2026-10-13

- Slower speech says it lowers the pitch (`2c7bd17`).

## [1.71] - 2026-10-13

- Touches stay with the result they were chosen for (`98a74b0`).

## [1.70] - 2026-10-13

- Honour `x-should-retry: false` (`dbeb7d4`).

## [1.69] - 2026-10-13

- Exports write atomically and Markdown shows text as text (`a4f6a83`).

## [1.68] - 2026-10-13

- Quick translate protects drafts and the clipboard (`c6c63bf`).

Earlier releases are listed in `ROADMAP.md`.
