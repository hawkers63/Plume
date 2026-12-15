# Changelog

All notable changes to Plume will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

© Mark Hawksworth. All rights reserved.

This file was started on 22 November 2026 from the git commit subjects on
`main`. It does not invent work. The version-by-version plan remains in
`ROADMAP.md`.

## [Unreleased]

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
