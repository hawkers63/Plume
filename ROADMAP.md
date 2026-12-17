# Plume — Roadmap

Plume is a Windows 11 desktop French ↔ English conversation helper: one faithful
main translation plus five natural, same-tone alternatives, each with an English
meaning check. This roadmap is organised by version. It records what has landed
and what is planned, so each release has a clear, single-purpose scope.

Working conventions: British English throughout; `urllib` only (no `requests`,
no SDK); atomic JSON config; strict validated response contract; stale-callback
protection; changes reviewed and pushed manually per `AGENTS.md` (no auto-push).

---

**Current version:** `v2.00` (Portable profile backup/restore and Word study-book export). `v1.99` (Streaming cancel, zone `+ @Name` addressing and release pipeline fix), `v1.98` (Opt-in response streaming and mid-generation cancel), `v1.97` (Optional Word (.docx) import and export), `v1.96` (Backend retries and Watch circuit cooldown), `v1.95` (Inline diffs, clipboard retry and metrics), `v1.94` (Writing style presets), `v1.93` (Three-tone blending and tone lint), `v1.92` (Zone chat reply flow), `v1.91` (Coloured chat channels and garbled-OCR rejection in Watch), `v1.90` (Quick-compose bar, + Phrasebook into a named book, 350-character Phrasebook entries), `v1.89` (Conversation flow: thread memory, three banner reply choices, shorthand gloss and + Phrasebook), `v1.88` (Banner polish and Watch safety), `v1.87` (ESO-safe ASCII emoticons and opt-in Watch chat), `v1.86` (Same-area capture hotkey, quiet auto-reply and banner), `v1.85` (Ten replies, quick pick and copy), `v1.84` (Capture fixes and five ready-to-send replies), `v1.83` (ESO chat capture to translation) and `v1.82` (OCR proof of concept) are pushed and tagged, as are `v1.81` (Reliability follow-ups) and `v1.80` (Bug-hunt fixes from notes_032). Every release from notes_031 is now built (audited against `plume.py` v1.73).

> **Archive:** Full release specs (`v1.1` through `v1.72`; the v1.73 section stays below in this file) and sequencing notes live verbatim in [`ROADMAP_ARCHIVE.md`](ROADMAP_ARCHIVE.md).

## Queued: notes_031 scoped into releases

notes_031 proposes six features with no release split. Audit against v1.73:
none of the six identifiers exist yet (`time_stretch_pcm16`, `export_history_to_anki_deck`,
`_http_post_raw`, `ShortcutsDialog`, `end_thread_btn`, `show_signoff_drawer`), so all
six are genuinely unbuilt; `IncompleteRead` is already caught (`_TRANSIENT_RESPONSE_ERRORS`),
and "Reply to this" already exists (v1.57). One release each, in this order
(lowest risk and most user-visible first, the largest last). Locked behaviour
(quote out of Situation, `pcm_to_wav_bytes` unchanged, headerless byte-locked
TSV, one retry loop honouring `x-should-retry: false`, `Ctrl+Shift+Enter`,
faithful translation) is never touched. Snippets in notes_031 are references,
not drop-ins; each release below lists the corrections they need.

- **v1.74 — Retries say what is happening.** *Built.* F5, trimmed. Add
  `format_retry_status()` and a 4-arg `on_retry_detail` (reason, wait) fed from the
  *existing* loop in `_http_post_json` (do **not** add `_http_post_raw` or a second
  loop); stale-ID guard in `_schedule_status()`; fast-fail on `ConnectionRefusedError`
  for Ollama; bounded TTS read (`ELEVENLABS_MAX_AUDIO_BYTES`, 10 MiB). Retry-After
  above `max_retry_wait` raises without calling `on_retry`. `status_owns_progress`
  already covers "Retrying". Tests: `TestAnkiTaggedExportAndRetryResilience`
  retry cases only.
- **v1.75 — End a reply thread in one click.** *Built.* F1. `End thread` button
  (`REPLY_THREAD_ENDED_STATUS`), `Ctrl+Shift+R` (no clash found with
  `Ctrl+Shift+Enter`/`T`/`Z`), `Reply to this` in `HistoryDialog`. Situation stays
  untouched. Settle README wording ("Clear" only) in this release.
- **v1.76 — Study decks.** *Built.* F3. New `export_history_to_anki_deck()` (`.txt`,
  `#separator:tab`, `#html:true`, tags column) with `html.escape`; its
  `QUOTE_NONE`/escapechar writer is private to the new function so
  `export_history_to_tsv()` stays byte-identical. Markdown `include_notes=False`;
  phrasebook `Export…`; extend `_write_history_export` for `*.txt`. Drop the
  stale "v1.69" docstring reference.
- **v1.77 — Tidier sign-offs.** *Built* (drawer holds the existing dropdowns; the pill UI in notes_031 was not built). F4. Collapsible "Sign-offs & tags" drawer
  (`show_signoff_drawer`, default False); add `bon courage`, `à toute`, `bisous`
  to `CASUAL_SIGNOFF_CATALOGUE`; disable texting chips in EN→FR with hint
  "French source only". Check 920×600 and 1000×600.
- **v1.78 — Windows ergonomics.** *Built* (read helper only; the write helper was not needed, the existing copy path is unchanged). F6. Restore-hotkey focus fix, `quick_translate_quiet`
  (default False), tray "Quick translate clipboard", `ShortcutsDialog` on `F1`/`Ctrl+/`.
  **Correction:** the snippet's clipboard helpers call `time.sleep` on the Tk thread;
  use `after()`-based retries instead.
- **v1.79 — Slower speech keeps its pitch.** *Built.* F2, last (largest, riskiest). Stdlib WSOLA
  `time_stretch_pcm16()` and `build_speech_wav_bytes()`, opt-in
  `preserve_speech_pitch` (default False), `Shift+Click` one-shot 0.75×, worker thread
  for fresh synthesis **and** cached replay (the snippet covers only cached).
  **Correction:** `pcm_to_wav_bytes` is locked, so the odd-byte/frame-alignment trim
  goes in `build_speech_wav_bytes`, not there. Update `speech_rate_note` (v1.72) so the
  pitch caveat disappears when preservation is on.

- **v2.00 — Portable profile backup/restore and Word study-book export.** *Built
  (notes_037 v2.00 scope).* Secret-free portable profile JSON export/import in
  Settings (`export_portable_profile`, `parse_portable_profile`,
  `read_portable_profile_file`, `merge_portable_profile`, dual allowlist +
  `_PORTABLE_SECRET_KEYS` denylist guaranteeing API keys, consent flags and
  local paths are never exported or overwritten); feature-gated atomic
  `export_history_to_docx` adding Word study book (`*.docx`) to History
  exports when `DOCX_AVAILABLE`.

- **v1.99 — Streaming cancel, zone `+ @Name` addressing and release pipeline fix.**
  *Built (notes_037 v1.99 scope).* Non-destructive **Cancel** button (sharing
  the Translate grid slot) and **Esc** shortcut aborting in-flight streams and
  retries while keeping the input draft intact; opt-in copy-time `@Sender`
  addressing (`capture_zone_address_sender`, default False) with `sanitise_chat_sender`,
  `format_zone_addressed_reply` (350-char whole-word trim, double-prefix guard)
  and a session-only `@Name` pill on Quick compose; `.github/workflows/build-exe.yml`
  updated to install `python-docx`.

- **v1.98 — Opt-in response streaming and mid-generation cancel.** *Built
  (notes_036 Proposal 6.3).* Opt-in `stream_responses` setting (default False);
  pure-stdlib `_http_post_stream` + `iter_anthropic_sse` / `iter_ollama_ndjson`
  with pre-first-byte retry, per-line cancel checks, 128 KiB line / 2 MiB total
  caps, and `BACKEND_CIRCUIT` parity; `IncrementalMainTranslationExtractor`
  with placeholder holdback and surrogate-pair safety for live `primary_text`
  preview (~12 Hz) while preserving strict final JSON contract validation and
  restoring prior text on failure.

- **v1.97 — Optional Word (.docx) import and export.** *Built (notes_036
  Proposal 2A and Proposal 5 .docx export; Explorer drag-and-drop dropped).*
  Defensive `python-docx` import (`DOCX_AVAILABLE`), bounded `read_docx_text`
  (2 MiB archive cap, 20 MiB uncompressed zip-bomb guard, early extraction stop,
  document-order paragraphs and tables, NUL rejection, no silent truncation),
  routed through Open file, `--import`, Send to and pasted paths; atomic
  `export_result_to_docx` with headings, alternatives and Word strikethrough +
  bold inline diffs built from v1.95's `inline_diff_segments` (including the
  proofreading diff when present); `python-docx` and its templates bundled in
  `plume.spec`.

- **v1.96 — Backend retries and Watch circuit cooldown.** *Built (notes_036
  Proposal 6 items 1-2; streaming is deferred).* BadStatusLine/ResponseNotReady
  retried; decimal Retry-After and retry-after-ms with small jitter; Ollama model
  list capped (512 KB) and retried; a per-backend circuit (3 failures, 30 s
  doubling to 120 s) that only Watch obeys; retry countdowns in Quick compose.

- **v1.95 — Inline diffs, clipboard retry and metrics.** *Built (notes_036
  Proposal 5, without the .docx export, which moves to v1.97).* Word-level
  `~~removed~~ / **added**` diffs (Markdown, HTML, plain), a proofreading diff of
  your English before and after Correct English, an Export diff menu with
  **Copy as HTML**, a bounded OpenClipboard retry, paragraph-aware HTML, and
  extra metrics (characters without spaces, speaking time, ESO N/350, French pace
  under Auto-detect).

- **v1.94 — Writing style presets.** *Built (notes_036 Proposal 3).*
  Five built-in styles plus up to 16 user styles (`user_writing_presets`): Mode,
  Strength, Role and Tones only. Save, update in place, rename, delete; opt-in
  starter text (300 characters) with a confirmation before it replaces a draft.

- **v1.93 — Three-tone blending and tone lint.** *Built (notes_036 Proposal 4).*
  Seven hard tone conflicts, two soft tensions, `resolve_tones_with_report`
  (`validate_tones` unchanged), clear conflict advisories, a weighted tone prompt
  with per-tone guardrails, and a local lint for added reassurance or laughter and
  lost negation under Terse.

- **v1.92 — Zone chat reply flow.** *Built (notes_036 Proposal 1, without "+ @Name").*
  Channel parsed from chat labels and shown in the banner heading; **Reply...**
  button opens Quick compose with a "Replying to:" strip and sends `replying_to`;
  session-only tone pill; channel guidance in the reply prompts; tolerant
  ignore-my-name.

- **v1.91 — Coloured chat channels and garbled-OCR rejection in Watch.** *Built.*
  Zone (and group, guild, officer) sender labels, tolerant of OCR misreads, so
  ignore-my-name and wrapped lines work for zone chat; a local quality gate before
  the French check (length, chat-window text, timestamps, links, adverts, symbols,
  mixed scripts, garbled words, known-word share, Tesseract word confidence, French
  evidence) so fragments no longer alert; Settings **Chat colours read** from one
  table: measured zone text is white, so the default key is unchanged, and an
  optional narrow **Gold links** window (57° ± 3°); opt-in local Watch debug log.
  **Not planned:** the whisper / mention-only Watch filter (notes_035): Mark does not
  monitor whispers, tells or mentions.
- **v1.90 — Quick-compose bar and Phrasebook follow-ups.** *Built.* Optional global
  hotkey (blank by default) or tray item opens a one-line bar: English in, ESO French
  copied, focus returned to the game; + Phrasebook saves into a named book (default
  "ESO chat"); Phrasebook entries up to 350 characters; `plume.spec` requires pystray;
  hotkey warnings name their setting.
- **v1.89 — Conversation flow.** *Built.* Last 6 chat lines (theirs and the reply you
  copied or picked) kept in memory only and sent as context with quick, Watch and
  10-reply suggestions (cleared on exit, Watch start, **New conversation** and after
  10 idle minutes; Settings switch). Three labelled banner choices from one Claude
  call (1 auto-copied; 1, 2, 3 copy with one click); one-line shorthand gloss (built-in
  dictionary first, Claude only for the rest); **+ Phrasebook** on the banner and in
  the replies window.
- **v1.88 — Banner polish and Watch safety.** *Built.* Neutral grey
  unselected reply numbers; banner hover pause (resumes ~2 s after leaving, never
  takes focus); Banner corner setting; Watch fuse (20 replies / 30 idle minutes,
  0 = off) with live counter; optional chime and optional Watch hotkey (both off).
- **v1.87 — ESO-safe ASCII emoticons and opt-in Watch chat.** *Built.* Reply prompts ask
  for ASCII emoticons; `normalise_chat_emoticons()` converts stray Unicode smileys and
  drops pictographs ESO cannot show. Watch / Stop watch beside Same area and in the
  tray (always off at launch), interval 10 s to 10 min (default 10 s), optional
  Ignore my own name; HSV text-mask check skips Tesseract and Claude when nothing
  changed. **Still out of scope:** a timed live ESO Watch cycle and coloured chat
  channels (`CHAT_HUE_WINDOWS` covers white `/say` only).
- **v1.86 — Same-area capture hotkey, quiet auto-reply and banner.** *Built.* Optional
  direct same-area capture on the hotkey; local `looks_like_french` check; one-call
  `suggest_quick_reply` (meaning, French reply, English check, 350-character limit);
  non-focus-stealing `QuickReplyBanner` (default 10 s); Default reply tone and General
  reply style settings.
- **v1.85 — Ten replies, quick pick and copy.** *Built.* Ten suggested replies in a
  scrolling list, green reply buttons, Up/Down/1-9/0 selection, Ctrl+C copies the
  selected French, Enter edits, Esc closes; keyboard-reachable Suggest replies.
- **v1.84 — Capture fixes and five ready-to-send replies.** *Built.* Frozen-screen
  capture (one whole-screen grab, shown dimmed under the overlay, selection cropped
  from it); clean-up always on Claude and skipped with a note when no key is set;
  Capture chat and Same area moved into the Translation heading; README "Chat
  capture (ESO)" section; Settings label wraps. Suggest replies: five French
  replies with English meanings, tone choice, Copy (French only) and Edit, held to
  ESO's 350-character chat limit, Claude only, optional auto-run (off). **Still out
  of scope:** coloured chat channels (need samples), the 20-message timed trial,
  packaging Tesseract.
- **v1.83 — ESO chat capture to translation (notes_033/034).** *Built.* New
  `plume_ocr.py` reuses the v1.82 pipeline from `tools/ocr_poc.py` (key-x3,
  `--psm 11`, `-l fra`). Capture chat button, Same area and an opt-in chord
  (default Ctrl+Shift+O, off); a translucent overlay (Esc cancels); grab and
  OCR on a worker; noise lines dropped; optional model clean-up held to
  "obvious misreads" by a negation, number, length and similarity check;
  French → English translation with a collapsible Raw OCR panel. Nothing is
  saved unless debug is on. Rerun on 10 samples: primary 9/10 (10/10 after
  the noise tidy), mean 0.43 s. Replies and tone options followed in v1.84.
- **v1.82 — OCR proof of concept (notes_033/034).** *Built.* Measurement only; the app
  is unchanged. `tools/ocr_poc.py` (standard library + Pillow) scores Tesseract on ESO
  chat crops over 12 preprocessing pipelines x `--psm` 6/7/11 x `fra`/`fra+eng`, with
  negation, number and accent checks, and writes local reports beside the samples.
  First run (5 samples): only the colour key + 3x + `--psm 11` met the bar; primary
  `key-x3 --psm 11 -l fra`, fallback `grey-x3-thresh-inv --psm 11 -l fra` (4/5).
  Next: the 20-message trial from notes_034, coloured channels included, before
  any capture UI.
- **v1.81 — Reliability follow-ups.** *Built.* One shared retry policy
  (`_http_retry_allowed`, `_make_retry_waiter`) for ElevenLabs and the JSON
  backends: `x-should-retry` honoured both ways, no retry on 4xx except
  408/429, `Retry-After`, bounded jittered backoff, Stop-cancellable.
  Single-instance guard per config file (named mutex; second launch shows the
  running window; `--allow-multiple` opts out) closes the M6 limitation.
  The optional SimpleQueue hand-off (M4) is still not built.
- **v1.80 — Bug-hunt fixes (notes_032).** *Built* in three commits. Critical C1–C3
  (genuine-boolean consent, fixed advisory and status wording, strict history
  mutations with backed-up repair); moderate M1–M7 (stale delivery, speech
  cancellation, temp-audio handling, shutdown races, placeholder integrity,
  shared atomic writer, null-safe history); N1 strict JSON; the "Copy main
  translation" clip at 1000x600. Not done: an inter-process lock for two
  simultaneous instances, and the optional SimpleQueue for worker callbacks.

Each release: smallest safe edit, headless tests in
`tests/test_translator_logic.py`, `python -m unittest discover -s tests -v`,
one commit `v1.NN - …`, a launch-and-screenshot check for UI changes.

## v1.73 — Reply says which message it answers

From notes_030, the second time the brief has asked for six
conversational features (reply context, slower speech, study decks,
texting shorthand, retries, paste-translate-copy). The note was written
against 1.72 and audits each one first: five were already in the window,
and several snippets carried over from notes_029 would have undone
behaviour that later versions locked on purpose (the quoted phrase
written into Situation, a different `pcm_to_wav_bytes`, Anki headers on
the byte-locked TSV, a second retry loop, Ctrl+Shift+Enter rebound).
None of that is touched. What the audit left open is three small things
in the window, and this release builds them.


- **Residuals.** The quote and its flag are in memory only and end with
  the window. The caption that explains the button is hidden while the
  quote shows. Three or more lines of the widest capitals, which French
  prose does not produce, still cost message-box height at the 1000×600
  floor, though Translate does not move. Measured on Linux with the
  bundled Roboto, not re-measured on Windows. The README's "ended by
  Clear or 'Use as input'" for the thread dates from v1.51 and is left as
  written; the code ends the pair only in Clear.

