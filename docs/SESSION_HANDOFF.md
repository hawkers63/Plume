# Session handoff

Newest entry at the top. Keep only the last 5 entries here. Move older
entries to `docs/SESSION_HANDOFF_ARCHIVE.md`.

This file is the shared progress record for Claude Code, Grok Build CLI,
and Codex CLI. Update it at the end of every session.

© Mark Hawksworth. All rights reserved.

---

## 2026-12-15 (Europe/London) — Claude Code (claude-opus-5-5), v1.83

- **Brief:** v1.83 ESO chat capture to translation, given in the session prompt (no written brief entry): rerun the 10-sample measurement, then capture (button, optional chord, translucent overlay, remembered area), Tesseract via subprocess, optional Claude clean-up, French → English with a raw OCR panel; mocked tests; housekeeping. Out of scope (v1.84): five replies, tone options, the 20-message trial, packaging Tesseract.
- **Measurement:** 10 samples, 72 configurations, 720 calls (about 8 min). msg06–msg10 are all the white "says" channel, so `CHAT_HUE_WINDOWS` stays empty; their ground truth matched the crops, so no truth edits (truth_as_supplied untouched). Primary `key-x3 --psm 11 -l fra` meets the bar: 9/10, no negation or number errors, mean 0.43 s (max 0.57 s). Its 8.7% mean CER is all msg07, which read the message exactly plus three noise lines from a bright background; `plume_ocr.tidy_reading` drops them (10/10 as delivered, no other sample changed). Fallback `grey-x3-thresh-inv --psm 11 -l fra+eng`: 7/10, numbers changed in 2, misses the bar. The v1.82 reports are kept in notes/ocr_samples/previous_reports/.
- **Done:** `plume_ocr.py` (new) imports ocr_poc's pipeline, Tesseract wrapper, TSV parser, label split and negation/number checks; `tools/__init__.py` makes `tools` a package for that import and for PyInstaller. plume.py: Capture chat and Same area on the Remember row (no added height); `CaptureOverlay` (alpha 0.35, topmost; Enter reuses the area, Esc or right-click cancels, cancels itself after 2 minutes); preflight in a worker (exe, `--list-langs`, cached per path); Plume minimised only when it could cover the area; grab and OCR on a worker under a capture id; `CaptureHotkey` (a third IsolatedHotkey, id 3, own class; Ctrl+Shift letters only, P/R/T/Z refused); optional clean-up `clean_up_ocr_text` (Correct English's request shape, masked tokens) held by `cleanup_is_acceptable` (no negation or number change, no extra lines, bounded growth, similarity ≥ 0.8); an unusable answer translates as read, a backend error stops with the reading in the box; French → English pinned; Raw OCR panel with changed words highlighted; draft confirm; Clear cancels. Six config keys (example config updated); Settings re-reads `capture_last_area` at Save; F1 list has the chord (dialog 360 px tall).
- **Tests:** 971 to 1048, all OK; no network, screen or Tesseract (50 in the new tests/test_plume_ocr.py, 27 in `TestChatCaptureV183`). Live, on a temp copy with its own config (backend faked offline, no API key): 6 s launch smoke OK; a real grab and real Tesseract on an invented on-screen chat line via Same area, overlay drag (generated Tk events), Enter, Esc, right-click, debug save and missing Tesseract, plus clean-up fix, paraphrase, unusable answer and backend failure, all as designed; Tesseract left no temp files. Hotkey harness: registered, an injected chord fired, stop/start, chord change and 5 quick cycles without a crash; Settings Save turned Ctrl+Shift+K on, a pressed chord opened the overlay, and off stopped the thread. Input box at 1000x600 and 1180x760 unchanged from v1.82 (40 and 200 px).
- **Not checked:** a real mouse drag and a real Esc keypress on the overlay (Mark declined that harness; generated Tk events were used); a real ESO window (borderless or windowed), chat fade, mixed DPI or a second monitor; the clean-up against live Claude; a frozen Plume.exe build (plume.spec unchanged; PyInstaller should follow the new package import, unverified).
- **Questions for Mark:** the overlay is live and translucent, as briefed; notes_033 suggested freezing the screen first so chat cannot scroll or fade mid-drag. Keep it or switch? Is Ctrl+Shift+O right as the default chord? With Ollama selected the clean-up runs on Ollama (no silent switch to Claude); is that what you want? Pre-existing: the Settings label "Quick translate stays in the background…" clips at the dialog edge.
- **Files:** plume_ocr.py, tools/__init__.py, tests/test_plume_ocr.py (new); plume.py, tests/test_translator_logic.py, plume_config.example.json, CHANGELOG.md, ROADMAP.md, docs/SESSION_HANDOFF.md. Local only: docs/SESSION_HANDOFF_ARCHIVE.md (v1.79 entry moved there) and notes/ocr_samples/. Commit "v1.83 - ESO chat capture to translation" on main; not pushed or tagged.
- **Next:** Mark to try Capture chat in ESO and approve the push; then v1.84.

---

## 2026-12-15 (Europe/London) — Claude Code (claude-opus-5-5), v1.82

- **Brief:** v1.82 OCR proof of concept for ESO chat, given in the session prompt (no written brief entry); plan in notes_033 and notes_034. Measurement release: plume.py behaviour unchanged.
- **Done:** `tools/ocr_poc.py` (standard library + Pillow; not imported by plume.py): finds Tesseract (`--tesseract`, PATH, default install), checks fra/eng with `--list-langs`, calls it with an argument list, no shell, CREATE_NO_WINDOW, a timeout, PNG on stdin and TSV on stdout; 12 pipelines x `--psm` 6/7/11 x `fra`/`fra+eng` (narrow with `--pipelines/--psm/--langs`); scores raw and normalised CER/WER, corrections, accents, negation, numbers, confidence and time; writes `ocr_report.md`/`.csv` into the samples folder only (console shows names and figures). Tests in `tests/test_ocr_poc.py` (mocked runner, synthetic images; image tests skip without Pillow, as in CI). `.gitignore` also covers the report names outside notes/. ROADMAP current-version line corrected (v1.80 and v1.81 are pushed and tagged). APP_VERSION 1.82.
- **Samples:** 5 crops in notes/ocr_samples, all white "says" text. The msgNN.txt files first held English translations; Mark added the French, then approved my corrections so each French line matches its crop exactly (one wording and accent fix, trailing punctuation in four files). His versions are in notes/ocr_samples/truth_as_supplied/. Text after a blank line in msgNN.txt is ignored, so his English notes stay.
- **Result (5 samples, 72 configurations, 360 calls, about 4 min):** only the colour key + 3x upscale + `--psm 11` met the bar (4 configurations). Primary `key-x3 --psm 11 -l fra`: 5/5 pass, each needing at most one small edit, mean CER 0.9%, no negation or number errors, mean 0.43-0.60 s per crop over two runs (max 0.74 s). `fra+eng` is as accurate but drops one accent and is about 50% slower. Fallback (another family) `grey-x3-thresh-inv --psm 11 -l fra`: 4/5; the orange-flower crop gives junk and a spurious number. Every pipeline that keeps the background (original, grey, upscale, autocontrast, inversion, Otsu) reads the scenery as text (mean CER 100-300%). The margin changed nothing: the crops are not tight.
- **Tests:** 862 to 971, all OK, no network; the new file also passes with Pillow hidden (87 OK, 15 skipped). 14 deliberate defects in a scratch copy were all caught; test phrases are invented, none from the samples. 6 s launch smoke OK (temp copy, temp config).
- **Open:** the 20-message trial (whispers, coloured channels, effects, numbers, negation). The colour key keeps only white or pale text, so coloured channels need `CHAT_HUE_WINDOWS`. My scoring choices for Mark to confirm: one small edit = one run of adjacent edits up to 3 characters; accent errors (counted in passing readings) rank before CER; the fallback must differ by more than a margin or upscale. Earlier open items unchanged (`changes_made` bool, Ctrl+Shift+T effect, second-launch raise).
- **Files:** tools/ocr_poc.py (new), tests/test_ocr_poc.py (new), plume.py (APP_VERSION only), tests/test_translator_logic.py (version test), .gitignore, CHANGELOG.md, ROADMAP.md, docs/SESSION_HANDOFF.md. Local only: docs/SESSION_HANDOFF_ARCHIVE.md and notes/ocr_samples/. Commit "v1.82 - OCR proof of concept" on main; not pushed or tagged.
- **Next:** Mark to approve the push; collect the 20-message set and rerun `python tools\ocr_poc.py`.

---

## 2026-12-15 (Europe/London) — Claude Code (claude-sonnet-5-5), v1.81

- **Brief:** v1.81 reliability follow-ups, given in the session prompt (no written brief entry). Scope: ElevenLabs retry, M6 two-instance protection, optional SimpleQueue.
- **Done:** (1) `call_elevenlabs_tts` and `_http_post_json` now share `_http_retry_allowed` (x-should-retry false stops, true retries unlisted 5xx, 4xx other than 408/429 never retried, 408 retried) and `_make_retry_waiter` (Retry-After, 30 s budget, jittered cap, `cancel_event.wait` so Stop wakes it, callbacks only for real retries; speech now also feeds `_on_retry_detail`). (2) `SingleInstance` (named mutex + auto-reset event, keyed on config path); `main()` signals the running instance, which shows itself from the existing 200 ms `_poll_restore_hotkey`; `--allow-multiple` / `PLUME_ALLOW_MULTIPLE=1` opts out. Chosen over a file lock because it also stops the stale-in-memory-state overwrite a lock around the writer cannot prevent, and reuses the existing poll (no WNDPROC subclassing). APP_VERSION 1.81.
- **Not done:** SimpleQueue (M4) skipped: not small (many `after()` call sites). `bool(data.get("changes_made"))` still unfixed.
- **Tests:** 847 to 862, all OK, no network. 6 s launch smoke OK (temp copy, temp config). Live: second launch exited rc 0 in 0.8 s with the first still running; `--allow-multiple` ran a third. Hotkey: production Plume not running; Plume held Ctrl+Shift+T (an outside RegisterHotKey got 1409, free again after exit). The keypress effect itself (quick translate firing) was not observed, so still pending. Second-launch window raise not visually checked with a hidden-to-tray window.
- **Files:** plume.py, tests/test_translator_logic.py, CHANGELOG.md, ROADMAP.md, docs/SESSION_HANDOFF.md. Not pushed or tagged.

---

## 2026-12-15 (Europe/London) — Codex, ESO chat feasibility

- On main, confirmed Tesseract lists French and English. Wrote the local plan in notes/01-Acrive/plume_notes_033.txt, also linked under notes/01_Active. Git ignores notes. Only this handoff is tracked for this task.
- Planning only. No application changes or live ESO or provider tests. Next proposed step is a timed trial on 20 real messages before building the five-reply view. Capture quality and speed remain unverified.

---

## 2026-12-15 (Europe/London) — Claude Code (claude-sonnet-5-5), v1.80

- **Branch / commits:** main, three commits on top of 01c44ec: `7416cd4` v1.80 (1/3) Critical, `bb5af2d` v1.80 (2/3) Moderate, and the commit titled "v1.80 (3/3) - Strict JSON and layout fix" (see `git log`). Not pushed, tagged or released; Quill pushes after Mark approves.
- **Done (notes_032, line numbers re-checked against HEAD; every finding reproduced):**
  - **C1** fixed: `privacy_ack`, `elevenlabs_privacy_ack`, `save_local_history` count only as JSON `true`; other types leave them off, `load_config` returns `CONSENT_INVALID_MESSAGE`, and `_is_existing_file_malformed` treats the file as damaged. Other booleans use their declared default.
  - **C2** fixed: `advisory_text_from_result` shows fixed messages for model prose and only exact-match trusted local notes; `format_status` shows fixed backend labels (no model name); Detect reports a count; fidelity notes are category messages. Model names are therefore gone from the status bar (deliberate).
  - **C3** fixed: starred rows without alternatives are kept; `load_history_strict` (raises on unreadable, skipped rows, missing, blank or duplicate raw ids) guards automatic saves, Favourite and History changes and the unforced `save_history`; `recover_history_entries` + `backup_history_file` give an explicit repair (offered on opening History and on a refused change); browsing ids are stable.
  - **M1** fixed: `_work_changed` (text, Situation, direction, edit revision) in `_deliver` and `_deliver_correction` after the id check; late warnings removed. The revision polls the Text modified flag synchronously (the queued event alone would have invalidated programmatic inserts, e.g. the correction's own text).
  - **M2** fixed: `_cancel_speech`; Stop, edits, accepted starts and `_render_result` use it. **M3** fixed: deferred replay "Audio is still closing. Try again.", `(OSError, RuntimeError)`, fd closed on failure, retry only while the path matches, success reported only when playback started, failed stretch routed through `_deliver_speech`.
  - **M4** fixed for worker `after()` registration and Detect ("Model selection kept."); the optional SimpleQueue was not built.
  - **M5** fixed: reserved marker syntax (`⟦ ⟧`, literal `PHn`) refused at input when protection is on; outer-first restore; per-output Counter check against the masked input; residue refused; distinctness re-checked after restoration. A literal "PH7" in a message is now refused with a generic message (trade-off).
  - **M6** partly fixed: shared `write_json_atomic` (unique temp, fsync, `allow_nan=False`), `ConfigWriteError`/`HistoryWriteError` so dialogs never offer force for a disk error. **Not fixed:** no inter-process lock, so two simultaneous instances can still lose an update (known limitation).
  - **M7** fixed. **N1** fixed (`strict_json_loads`/`strict_json_load`, also rejects `1e999`, RecursionError caught).
  - **Layout:** Speak/Stop/Use as input are 64/54/96 px, so "Copy main translation" is 173 px wide at 1000x600 (was 107, needing about 150). Before/after screenshots checked at 1000x600 and 1180x760.
- **Not reproducible:** none.
- **Tests:** 777 before, 847 after, all OK. No network calls. 6 s launch smoke OK; a Tk harness confirmed unchanged work delivers while an edit, an edit and undo, and a direction swap during a request are dropped.
- **Hotkey:** the global Ctrl+Shift+T check was not run: `Plume.exe` (two processes) was running, so it was left alone.
- **Known issues / waiting on Mark:** the Speak-pitch quality is still unheard; the notes_032 audit also flagged (not requested here) a second retry loop in `call_elevenlabs_tts` that does not honour `x-should-retry` and `bool(data.get("changes_made"))` in `parse_correction_result`; neither was changed.
- **Files touched:** plume.py, tests/test_translator_logic.py, CHANGELOG.md, ROADMAP.md, docs/SESSION_HANDOFF.md.
- **Next:** Mark to approve the push.
