# Changelog

All notable changes to Plume will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

© Mark Hawksworth. All rights reserved.

This file was started on 22 November 2026 from the git commit subjects on
`main`. It does not invent work. The version-by-version plan remains in
`ROADMAP.md`.

## [Unreleased]

## [2.11] - 2026-12-24

### Changed
- **One settings folder:** Plume run from source now keeps its settings, history,
  Watch log and debug captures in `%LOCALAPPDATA%\Plume`, like the packaged app,
  instead of beside `plume.py`. API keys no longer sit among the source files.
  - The first start from source moves an old `plume_config.json` and
    `plume_history.json` across. A file already in the new folder is never
    replaced, and the old one is then left for you to delete.
  - The source and packaged copies now share these files, so only one runs at a
    time. Starting the other shows the window that is already open.
- Bumped `APP_VERSION` from `"2.10"` to `"2.11"`.

### Added
- `PLUME_CONFIG_DIR` points Plume at another settings folder, so a test run never
  touches the real one. The full test suite uses it automatically.
- `tests/test_v211_shared_settings_folder.py` (11 deterministic offline tests).

## [2.10] - 2026-12-24

### Fixed
- **Terminal window left open after Windows sign-in:** when Plume ran from
  source, its sign-in entry used console `python.exe`, so a terminal window
  stayed open for as long as Plume sat in the tray. The entry and the Explorer
  **Send to** command now use `pythonw.exe` from the same folder. Saving
  Settings once refreshes an entry written by an earlier version.
- **`Plume.bat`:** starts Plume without a console and closes at once, no longer
  waits on `pause` after an error, and passes its arguments on, for example
  `--import "notes.docx"`. It always runs the `plume.py` beside it, and only
  uses a Python found on `PATH`.
- A missing CustomTkinter is reported in a message box when Plume has no
  console. At sign-in Plume just exits.
- **Tesseract checks (`plume_ocr.py`, `tools/ocr_poc.py`):** plain `tesseract`
  is found on `PATH`, and so is a blank setting when Tesseract is not in its
  standard folder. A slow check is reported as a timeout rather than a failed
  start. A path in quotation marks is accepted, and one with an embedded NUL no
  longer raises an unhandled error.
- Three tests that could not fail now check OCR name folding, future
  `Retry-After` dates and saved conversation presets.

### Added
- `tests/test_v210_launcher_and_tesseract_checks.py` (29 deterministic offline
  tests).

### Changed
- CI installs Pillow and `python-docx`, so the image and Word (.docx) tests run
  there too. It skipped 54 tests before.
- The build steps in `README.md` now install everything `plume.spec` needs.
- `tools/ocr_poc.py` now says that Plume imports it at run time.
- Bumped `APP_VERSION` from `"2.09"` to `"2.10"`.

## [2.09] - 2026-12-22

### Fixed
- **Word (.docx) study-book layout (`export_history_to_docx`):** three defects
  found by rendering a multi-page v2.08 study book in WordCraft 0.19.1:
  - entry headings stay with the start of their Source text. The
    `keep_with_next` chain now ends at Source, so long entries no longer
    strand a heading at the foot of a page or leave large gaps.
  - `Page X of Y` numbers use the same 9 pt muted style as their label.
  - wrapped lines in **Alternatives:** and **Notes:** align with the first
    line, including two-digit alternatives.

### Added
- `tests/test_v209_docx_study_book_fixes.py` (4 deterministic offline tests).

### Changed
- Bumped `APP_VERSION` from `"2.08"` to `"2.09"`.

## [2.08] - 2026-12-20

### Added
- **Word (.docx) study-book layout polish (`export_history_to_docx`):**
  upgraded History study-book exports for clean reading and printing in
  Microsoft Word and LibreOffice Writer:
  - balanced page margins (2.0 cm top/bottom, 2.2 cm left/right), `Calibri`
    10.5 pt `Normal` typography with 1.15 line spacing and widow/orphan
    control, plus document core properties (`title`, `author`).
  - first-page-suppressed running header showing the study-book title on
    continuation pages, and right-aligned OOXML `Page X of Y` (`PAGE` /
    `NUMPAGES`) footers across all pages.
  - anti-orphan `keep_with_next` guards on title, entry headings, timestamps,
    labels, and sub-section headers, paired with subtle OOXML bottom divider
    rules (`w:pBdr`) under the cover metadata banner and each entry heading.
  - real History schema fidelity: derives `source_language → target_language`
    directions when explicit `direction` is absent (`_docx_study_book_direction`),
    formats ISO-8601 entry timestamps (`_docx_format_study_timestamp`), renders
    numbered **Alternatives:** and bulleted **Notes:** with proper hanging
    indentation (replacing the literal two-space prefix), and shows a clean
    placeholder when exporting an empty list.
- `tests/test_v208_docx_study_book_polish.py` (8 deterministic offline tests)
  covering direction resolution, ISO timestamp formatting, page setup,
  typography, running headers, OOXML page-number fields, anti-orphan
  `keep_with_next` guards, bottom borders, hanging-indent Alternatives and
  Notes, empty-book output, minimal-stub safety, `APP_VERSION == "2.08"`,
  and the 12-constant `WATCH_GATE_*` freeze guard.

### Changed
- Bumped `APP_VERSION` from `"2.07"` to `"2.08"`.

## [2.07] - 2026-12-20

### Added
- **Pre-text transient stream-event retry (`_http_post_stream_core`):**
  transient in-stream `BackendError` events arriving inside an HTTP 200 SSE
  stream before any text has been emitted (already tagged `_transient` by
  `iter_anthropic_sse` and `iter_gemini_sse`) now retry through the existing
  retry waiter with reason `"stream_busy"` (`"temporary service error"`),
  honouring `x-should-retry: false`, `retry-after-ms`, and `Retry-After`
  without carrying response headers across attempts. Post-text stream errors
  never retry (preventing spliced replies), and non-transient / Ollama model
  errors remain terminal.
- `tests/test_v207_stream_event_retry.py` (10 deterministic offline tests)
  covering Claude and Gemini pre-text retries, post-text no-retry, terminal
  non-transient/Ollama errors, `x-should-retry: false` veto, per-attempt
  header isolation, `.transient` preservation on exhaustion, status
  formatting, `APP_VERSION == "2.07"`, and the 12-constant `WATCH_GATE_*`
  freeze guard.

### Changed
- Bumped `APP_VERSION` from `"2.06"` to `"2.07"`.

## [2.06] - 2026-12-20

### Added
- **Copy as Markdown in the Export diff menu:** added `DIFF_MENU_COPY_MD`
  (`"Copy as Markdown"`) alongside Save as Markdown… and Copy as HTML (retaining
  the fixed 96 px menu width), copying the exact output of
  `export_comparison_markdown()` for the accepted source and result (including
  word-level proofreading diffs when present) with `"Markdown copied."` /
  `"Clipboard busy. Please try again."` status feedback.
- **Starter-text export prompt in portable profiles:** `SettingsDialog._export_profile`
  now asks before including saved `starter_text` from personal writing styles
  (default **No** blanks starter text on the exported copy only while keeping
  local starters intact; **Cancel** writes nothing; no prompt appears when no
  style has starter text).
- `tests/test_v206_export_diff_and_starter_prompt.py` (10 deterministic offline
  tests) covering Yes/No/Cancel/no-starter profile export paths, Copy as
  Markdown parity, busy-clipboard reporting, `APP_VERSION == "2.06"`, and the
  12-constant `WATCH_GATE_*` freeze guard.

### Changed
- **Rich-clipboard busy feedback (`PlumeApp._copy_rich`):** when HTML clipboard
  copy fails and the plain-text fallback also fails, the status bar now reports
  `"Clipboard busy. Please try again."` instead of `"Copied as plain text."`.
- Bumped `APP_VERSION` from `"2.05"` to `"2.06"`.

## [2.05] - 2026-12-20

### Added
- **Unselected English previews on `QuickReplyBanner`:** unselected French
  reply choices now show a shortened English preview (`banner_choice_preview`)
  below each card so you can compare meanings before switching replies, while
  the selected card keeps its full English meaning and automatic copy.
- **Zone / `/frzone` reply starters on `QuickComposeBar`:** clicking
  **Reply…** on a `zone` or `frzone` chat banner adds three non-destructive
  editable starter buttons (**Ask for details**, **Still looking?**,
  **Thanks**) that fill an empty English draft without submitting or
  overwriting existing text (`channel` forwarded from
  `PlumeApp._open_quick_compose`).
- `tests/test_v205_reply_polish_and_tone_order.py` (18 deterministic offline
  tests) covering chat-scoped tone instructions, visible tone-slot order
  preservation, zone/frzone compose starters, unselected banner previews,
  `APP_VERSION == "2.05"`, and the explicit 12-constant `WATCH_GATE_*` freeze
  guard.

### Changed
- **Tone menu slot order (`PlumeApp._on_tone_change`):** editing an earlier
  tone slot still resolves hard conflicts in favour of the slot you just
  changed, then restores the visible menu order before evaluating soft
  tensions so an edit to the primary tone cannot demote it to the subtle
  accent.
- **Chat prompt fidelity (`build_tone_instruction`):** added `for_chat=False`;
  `build_reply_prompt`, `build_quick_reply_prompt`, and
  `build_quick_compose_prompt` now pass `for_chat=True` so chat prompts use
  `"Apply these constraints to each requested message."` instead of asking for
  `"all five alternatives"`. Translation prompts remain unchanged.
- Bumped `APP_VERSION` from `"2.04"` to `"2.05"`.

## [2.04] - 2026-12-17

### Added
- **Google Gemini API backend (`gemini`)** alongside Claude (`anthropic`) and
  Ollama (`ollama`), selectable directly from both the main toolbar and
  `SettingsDialog` (`BACKENDS = ("anthropic", "gemini", "ollama")`).
- Pure standard-library `urllib` Gemini client in `plume.py`: `call_gemini()`,
  `_gemini_text_from_response()`, `iter_gemini_sse()`, and
  `gemini_key_available()`, sending the API key strictly via the
  `x-goog-api-key` header (never in the URL), reading `gemini_api_key` or
  `GEMINI_API_KEY` / `GOOGLE_API_KEY`, defaulting to `gemini-2.5-flash`,
  supporting opt-in SSE streaming (`:streamGenerateContent?alt=sse`), filtering
  Gemini 2.5 `thought` parts, and using an independent `"gemini"` circuit
  breaker key.
- **Opt-in Claude-to-Gemini one-shot fallback (`fallback_to_gemini`)**: when
  Claude fails after retries and a Gemini API key is configured, Plume retries
  once with Gemini (chaining to local Ollama if `fallback_to_ollama` is also
  enabled and Gemini fails), resets the streaming preview extractor, and
  prepends `FALLBACK_GEMINI_NOTE`. Local Ollama never falls back to cloud
  providers, and cancelled requests never fall back.
- Dedicated Google privacy consent (`gemini_privacy_ack`) in `_CONSENT_KEYS`,
  `SettingsDialog`, and translate/correct privacy prompts, with both
  `gemini_api_key` and `gemini_privacy_ack` protected in
  `_PORTABLE_SECRET_KEYS`.
- `tests/test_v204_gemini_backend.py` (19 deterministic offline tests) covering
  three-backend selection, config/consent hardening, portable-profile secret
  protection, Gemini HTTP/SSE handling, fallback chains, `APP_VERSION == "2.04"`,
  and an explicit freeze guard confirming all 12 `WATCH_GATE_*` constants remain
  unchanged.

### Changed
- Bumped `APP_VERSION` from `"2.03"` to `"2.04"` and updated
  `plume_config.example.json` with `gemini_api_key`, `gemini_model`,
  `gemini_privacy_ack`, and `fallback_to_gemini`.
- Extended `normalise_backend()`, `_backend_label()`, `format_status()`, and
  `claude_only_snapshot()` for the three-backend model set.

## [2.03] - 2026-12-17

### Added
- Pure portable-profile import preview helpers in `plume.py`:
  `preview_portable_profile_import()`, `format_portable_profile_preview()`, and
  `format_portable_profile_skipped_duplicates()` sharing a single planner
  (`_plan_portable_profile_import`) with `merge_portable_profile()` so preview
  counts, cap trims, and skipped-duplicate labels stay in exact parity with the
  applied import without mutating config.
- `PortableProfileImportDialog` modal preview in `SettingsDialog._import_profile`
  offering a **Merge** (safe default) vs **Replace** mode switch, a Replace-mode
  warning banner (no extra acknowledgement tick-box required), a full scrollable
  list of every skipped duplicate grouped by section, and an always-visible note
  confirming that API keys, privacy notices, local paths and capture regions are
  never overwritten.
- `SettingsDialog._sync_portable_controls()` so all open Settings controls for
  portable collections and preferences stay synchronised immediately after an
  import.
- `tests/test_v203_portable_profile_import_ui.py` (12 tests) covering Merge and
  Replace preview accuracy, full skipped-duplicate listing, omitted/empty
  Replace-mode safeguards, `_PORTABLE_SECRET_KEYS` invariance, cap enforcement,
  malformed/oversized rejection, parity with `merge_portable_profile`, and
  `SettingsDialog._import_profile` wiring/cancellation safety.

### Changed
- In `mode="replace"`, collections omitted from an imported portable profile
  `.json` file or left empty now leave the corresponding local collection
  untouched as a safeguard.
- `APP_VERSION` is `2.03`. `DEFAULT_CONFIG`, `plume_config.example.json`,
  `_PORTABLE_SECRET_KEYS`, and all `WATCH_GATE_*` constants are unchanged.

## [2.02] - 2026-12-17

### Added
- `/frzone` channel recognition: `[Name] frzone:`, `[Name] zone - French:` and
  `[Zone - French] [Name]:` labels (with OCR misreads) parse as the new
  `frzone` channel in `tools/ocr_poc.py` and `plume.py` in lockstep, so
  `plume_ocr.py` normalisation, Watch and the banner handle them too.
- `QuickReplyBanner` framing for `/frzone` ("French zone chat" heading and
  "French zone \u2014 Name said:" caption), French-zone prompt guidance, and
  the opt-in copy-time `@Name` addressing now covers `/frzone` like `/zone`
  (clipboard only; 350-character cap kept).
- Opt-in **Group** chat colour in Settings: a narrow light-blue hue window
  (209 degrees, tolerance 5). Provisional: no local crop of coloured group
  text existed to measure it. /say, /zone and /frzone text stays pale and is
  always read, so they need no window.
- `tests/test_v202_chat_colours_and_channels.py` (21 tests), including a guard
  that locks all 12 `WATCH_GATE_*` constants.

### Changed
- `APP_VERSION` is `2.02`. `DEFAULT_CONFIG` and `plume_config.example.json`
  are unchanged; the v2.01 dark-outline halo filter is untouched.

## [2.01] - 2026-12-17

- **ESO ‘Say’ chat OCR accuracy pass:** refined `colour_key()` in `tools/ocr_poc.py` with fast dark-outline halo filtering (`KEY_OUTLINE_DARK_VALUE = 115`, `KEY_OUTLINE_REACH_PX = 5` via `BoxBlur(5) > 0`, pixel-identical to `MaxFilter(11)` and ~30× faster), suppressing bright pale 3D scenery shining through ESO's semi-transparent chat box while keeping white ‘Say’ text strokes, zone text, and coloured hue windows intact. Added deterministic post-OCR normalisation in `plume_ocr.py` (`normalise_say_ocr_line`, `normalise_say_ocr_text`) covering Unicode NFC diacritics, `says`/`dit` sender-label boundary cleanup (including missing space after `]` and OCR-misread `savs`/`5ays`/`say5`/`d1t`/`dlt` verbs in both `tools/ocr_poc.py` and `plume.py`), trailing exclamation-mark `|` → `!` fixes, broken French elision apostrophes (`C' est` → `C'est`, `|'aide` → `l'aide`), hallucinated interjection accents (`Àh` → `Ah`), and unambiguous digit-for-letter slips (`b0njour`, `c'e5t`, `merc1`). All `WATCH_GATE_*` thresholds and the French-evidence rule remain untouched.
- **Streamlined ‘Say’ chat instant-reply flow (clipboard-only):** `QuickReplyBanner` now shows channel-aware framing above the incoming message (`format_banner_incoming_caption`, e.g. `"Say chat — PlayerOne said:"`), makes even single-choice reply cards one-click re-copyable with a non-focus-stealing `"Copied to clipboard — paste in ESO (Ctrl+V)"` confirmation note, and routes plain-text clipboard writes through retry-hardened `copy_text_with_retry()` (reusing v1.95's retry cadence). Strictly clipboard-only — Plume never sends keystrokes or pastes into the ESO client.
- **Opt-in copy-time lowercase and pre-selected ASCII emoticon for ESO chat replies:** new Settings controls **Lowercase ESO chat replies (copy-time only)** (`capture_reply_lowercase`, default `false`) and **Auto-append chat reply emoticon** (`capture_reply_emoticon`, default `""` / `None`, backed by pure 7-bit ASCII `CHAT_REPLY_EMOTICON_CATALOGUE` including `:)`, `:D`, `;)`, `:p`, `xD`, `<3`, `^^`, `^_^`, `o/`, `B)`, `:/`, `:o`, `:|`, `:(`, `:'(`), plus session-only **`Aa` / `lower`** and **`emote`** toggle/cycle pills on **Quick compose**. Pure helpers (`lowercase_chat_reply`, `append_chat_reply_emoticon`, `reply_ends_with_emoticon`, `format_chat_reply_for_copy`) apply strictly at copy time on `QuickReplyBanner` and `QuickComposeBar` only (never to main-window translations, LLM prompts, Phrasebook, or thread memory), preserve exact casing on `@Sender` prefixes and ASCII emoticons (e.g. `"c'est sympa de te revoir ici. xD"`), skip double-appending when a reply already ends with an emoticon, and enforce ESO's 350-character limit on whole-word boundaries without truncating mid-emoticon. Both keys are included in secret-free portable profile export/import.
- New config keys: `capture_reply_lowercase` (`false`), `capture_reply_emoticon` (`""`). `APP_VERSION` 2.01. Tests: `tests/test_v201_say_ocr_and_reply_touches.py`.

## [2.00] - 2026-12-17

- **Secret-free portable profile backup and restore:** new **Export profile…** and **Import profile…** buttons in **Settings** (`export_portable_profile`, `parse_portable_profile`, `read_portable_profile_file`, `merge_portable_profile`, `format_portable_profile_summary`) export and merge/restore writing presets, conversation presets, saved situations, glossary terms, keep-as-is terms, phrasebook books, and safe non-secret preferences as a versioned UTF-8 JSON file (`plume_profile_version: 1`). Protected by both an explicit allowlist and a disjoint secret denylist (`_PORTABLE_SECRET_KEYS`), so API keys (`anthropic_api_key`, `elevenlabs_api_key`), privacy consent flags, local Tesseract paths, capture regions, and debug settings are **never** exported and **never** overwritten on import. Bounded to 2 MiB on import, normalised through all existing validators, and confirmed with an item-count summary before atomic save.
- **History & Favourites Word (`.docx`) study-book export:** `export_history_to_docx()` and `history_export_filetypes()` extend **History**'s **Export favourites** and **Export visible** dialogs with **Word study book (`*.docx`)** when `python-docx` is available (`DOCX_AVAILABLE`), writing headings, favourite stars, optional Situation, source, main translation, and alternatives with italic English meaning checks atomically via a temporary sibling file and `os.replace`. Existing `.tsv`, tagged Anki `.txt`, and `.md` exports remain unchanged, and without `python-docx` the dialog stays identical to earlier versions.
- No new config keys. `APP_VERSION` 2.00. Tests: `tests/test_v200_portable_profile_and_study_book.py`.

## [1.99] - 2026-12-17

- **Non-destructive translation cancel:** while a translation is running, the **Translate** slot switches to an active **Cancel** button (and **Esc** cancels from anywhere in the main window) without wiping your draft in the input box or Situation field. Cancelling bumps the request ID, aborts an active v1.98 stream on its next line (or wakes a retry backoff), restores any partial streaming preview to the previous translation (or placeholder), and returns the toolbar cleanly. Listed in the `F1` / `Ctrl+/` keyboard shortcuts dialog.
- **Opt-in zone chat `+ @Name` addressing (copy-time only):** new Settings switch **Prefix zone/group/guild replies with @Sender (copy-time only)** (`capture_zone_address_sender`, default `false`) and a session-only **`@Name` / `+ @Name`** toggle pill on **Quick compose** when replying to a parsed sender in zone, group, guild, or officer chat. `sanitise_chat_sender()` rejects garbled OCR tokens and control characters; `format_zone_addressed_reply()` avoids double-prefixing, trims cleanly on whole words within ESO's 350-character limit, and applies at copy time only (never sent to Claude and never written into Phrasebook or thread memory).
- **Release-exe CI build fix:** `.github/workflows/build-exe.yml` now installs `python-docx` alongside `pyinstaller`, `pystray`, and `Pillow` so automated GitHub release builds satisfy `plume.spec`'s strict `import docx` guard and bundle `.docx` support cleanly.
- New config key: `capture_zone_address_sender` (`false`). `APP_VERSION` 1.99. Tests: `tests/test_v199_cancel_and_zone_addressing.py`.

## [1.98] - 2026-12-17

- **Opt-in response streaming (Claude & Ollama):** new Settings switch **Stream main translation as it arrives (opt-in)** (`stream_responses`, default `false`). When enabled, main translations stream over pure-stdlib SSE (`iter_anthropic_sse`) for Claude and NDJSON (`iter_ollama_ndjson`) for Ollama via `_http_post_stream()`, leaving non-streaming behaviour completely unchanged when off.
- **Contract-preserving live preview:** `IncrementalMainTranslationExtractor` decodes `"main_translation"` incrementally in linear time (handling JSON escapes and UTF-16 surrogate pairs safely), holds back incomplete placeholder tokens (`⟦PH0…`) until complete, restores mapped placeholders, and previews live in the primary translation box (~12 Hz max) under the existing stale-request and work-changed guards. Copy/export controls remain locked and History untouched until full strict JSON validation (`parse_translation_result`) completes in `_deliver()`; if a stream fails or is superseded after showing partial text, the previous translation (or placeholder) is restored cleanly.
- **Pre-first-byte retry & fast mid-generation cancel:** transient HTTP/network failures retry only before the first text chunk is emitted (honouring `Retry-After` and `retry-after-ms`, and feeding `BACKEND_CIRCUIT`); once text has started arriving, a dropped stream fails cleanly rather than splicing two replies. Clicking **Clear** (or starting/reopening another item) checks `cancel_event` on every incoming line and closes the stream immediately without tripping the circuit breaker. Streams enforce per-line (`HTTP_MAX_STREAM_LINE_BYTES`, 128 KiB) and total (`HTTP_MAX_RESPONSE_BYTES`, 2 MiB) bounds; Ollama fallback resets the extractor before streaming.
- New config key: `stream_responses` (`false`). `APP_VERSION` 1.98. Tests: `tests/test_v198_streaming.py`.

## [1.97] - 2026-12-17

- **Optional Word (`.docx`) dependency:** `python-docx` is imported defensively behind `DOCX_AVAILABLE`. Plume runs unchanged without it, showing clear install instructions (`pip install python-docx`) if a `.docx` file is imported or exported, and keeping the Open and Export file dialogs unchanged. On Hawkeye, `python-docx` is installed and bundled in `plume.spec` (alongside its template XML files and the existing strict `pystray`/Pillow guard).
- **Word (`.docx`) import:** `read_docx_text()` refuses archives over 2 MiB before opening, checks uncompressed archive size against a 20 MiB zip-bomb guard, reads paragraphs and table cells in true document order joined with newlines (deduplicating merged cells), stops early once extracted text passes the character limit, normalises line endings, rejects NUL characters, validates with `validate_source_size()` without silent truncation, and reports clear errors for damaged or non-Word files. Routed through **Open file**, `--import`, Explorer **Send to Plume**, and pasted file paths; `*.docx` appears in the Open file dialog only when `DOCX_AVAILABLE`.
- **Word (`.docx`) export:** `export_result_to_docx()` writes a formatted Word study sheet with headings, optional Situation, source, an inline English proofreading diff when **Correct English then translate** made changes, main translation, the five alternatives with italic meaning checks, and a trailing inline diff paragraph using Word strikethrough and bold runs built from v1.95's `inline_diff_segments()`. Written atomically through a temporary sibling file and `os.replace`, leaving no partial file on failure. **Word document (`*.docx`)** appears in the Export translation dialog only when `DOCX_AVAILABLE`.
- No new config keys. `APP_VERSION` 1.97. Tests: `tests/test_v197_docx_import_export.py`.

## [1.96] - 2026-12-17

- **More dropped connections are retried:** a dropped keep-alive or proxy header (`BadStatusLine`, `ResponseNotReady`) is now retried like a timeout instead of surfacing as an unexpected error.
- **Retry-After:** decimal seconds ("1.5") and the `retry-after-ms` header are honoured, with up to 150 ms of jitter so two callers told the same delay do not retry together. Whole seconds are still waited exactly.
- **Ollama model list:** Detect models reads at most 512 KB and tries twice on a timeout, a dropped connection or a 408/429/5xx. Ollama not running is still reported at once.
- **Watch pauses during an outage:** after three failed Claude requests in a row (each already retried), Watch stops capturing and asking for 30 s, then 60 s, then 120 s while Claude keeps failing, and carries on by itself. The status bar says "Watch paused: Claude is not responding. Trying again in N s". A manual Translate or Quick compose is never held back, and any success clears the pause at once.
- **Retry progress:** Quick compose counts down a retry wait on its status line ("Retrying Claude API (2 of 4): HTTP 429 (rate limited), waiting 2 s…"), and Watch shows retry progress in the status bar.

## [1.95] - 2026-12-16

- **Proofreading diff:** after **Correct English then translate** changed your English, **Export diff** now starts with your corrections as a word diff (`~~recieve~~ **receive**`), then the usual line comparison of the corrected English with the translation. With no correction the file is exactly what it was before.
- **Export diff menu:** the button is now a small menu: **Save as Markdown…** or **Copy as HTML** (red strike-through and green additions, ready to paste into Word or Outlook, with a plain-text fallback).
- **Clipboard:** Copy as HTML now retries a busy clipboard up to three times (at most 30 ms in all), keeps paragraphs apart at blank lines, and the status bar says "Copied as HTML." or "Copied as plain text." (also for Copy five as HTML and Copy all).
- **Metrics:** the input line shows characters without spaces; under Auto-detect, French text now uses the French reading pace; the result card adds a speaking time and, for French results of 250 characters or more, an "N/350 ESO" figure.

## [1.94] - 2026-12-16

- **Style presets:** a **Style** dropdown on the remember row sets Mode, Strength, Role and Tones in one go. Five built-in styles (Source-led neutral, ESO friendly chat, Warm friend, Courteous colleague, Proofread & translate) and up to 16 of your own. Direction, Formality, Me/You gender and Situation are never touched, and nothing is translated until you click Translate.
- **Save, update, rename, delete:** **Save...** stores the current Mode, Strength, Role and Tones under a name. An existing name of yours is updated in place; a new name while one of your styles is selected offers to rename it. **Delete** removes your own styles; built-in names cannot be reused or deleted.
- **Optional starter text:** when saving, you can choose to keep the text in the input box (up to 300 characters) as that style's starter. It is off unless you say yes, because it is written to `plume_config.json`. Applying a style fills an empty input at once and asks before replacing a draft.
- **Config:** new key `user_writing_presets` (default empty); Settings keeps the live list when it is saved.

## [1.93] - 2026-12-16

- **Tone conflicts:** seven pairs now conflict (added Terse + Reassuring, Terse + Courteous, Playful + Direct). The choice you just made wins, as before; saved presets and defaults with a newly conflicting pair are tidied on load.
- **Clear tone notes:** picking a conflicting tone says which replaced which ("Terse replaced Reassuring (conflicting tones)."). Direct + Courteous and Warm + Precise are allowed but noted ("kept both").
- **Weighted tone prompt:** the first tone leads, the second adds nuance and the third is a subtle accent; the prompt explains how to blend soft tensions, adds one guardrail line per active tone, and asks for the same blend in the main translation and every alternative.
- **Local tone lint:** a fixed advisory when a Warm, Playful or Reassuring tone may have added reassurance, laughter or several exclamation marks the source lacks, and when Terse may have lost a negation. It never shows your text and never changes the result.

## [1.92] - 2026-12-16

- **Channel in the banner:** the quick-reply banner now says "French zone chat" (or group, guild, officer, yell chat) when the label names the channel, OCR misreads such as "7onc" included. Say chat keeps the usual heading.
- **Reply... button:** the banner opens Quick compose with a one-line "Replying (Zone) to: ..." strip. The English you type goes to Claude with the English of the message you are answering. Nothing is saved; it is dropped when the bar closes.
- **Tone pill on Quick compose:** click to cycle the reply tone for that message only; the saved Reply tone is unchanged.
- **Channel guidance:** quick replies and Quick compose add one line of guidance for zone, group, guild and officer chat (warm and clear for strangers, brief mid-fight, and so on).
- **Ignore my name while watching** now tolerates an OCR misread inside the name (0/o, 1/l/i, rn/m, a dropped or added letter in names of seven or more characters). Names must differ by two letters or more to stay visible; a single changed letter in a long name is indistinguishable from a misread.

## [1.91] - 2026-12-16

- **Zone chat labels:** Watch, Capture chat and the French check now read "[Name] zone: message" (and group, guild and officer channel words) as a sender label, so the name and channel word are taken out of the message, **Ignore my own name while watching** works for zone chat, and a zone message wrapped onto the next line is joined to its sender. Common OCR misreads are tolerated: the channel word read as "once", "7onc", "z0ne" or "one"; a closing "|" for "]"; a stray colon inside the name. The unsent "Zone:" input bar is still skipped, and the says / dit / whispers labels are unchanged.
- **Garbled-OCR gate in Watch:** each new message is checked locally before the French check, so one- and two-character fragments ("Le", "LA", "ù") and garbled lines no longer alert. A message is rejected for: fewer than 3 letters, or one or two words with no word of 3 letters (known short messages such as "ok", "oui", "cc", "slt", "ça va" and "wb" excepted); chat-window text ("Chat", "New Tab", tab numbers); a timestamp; mostly [link] text; guild-advert wording (3 or more advert words); more than 40% digits, symbols or non-Latin letters; Cyrillic letters inside a Latin word; 30% or more words with erratic case or digits fused into letters; under 40% known words (from 3 words); more than half its words below Tesseract confidence 40 (per word, from the same OCR pass). It then needs French evidence: two French signals (a French word other than a short function word, or an elision such as j', c', qu', n', d'), or one signal with at least half the words French. Short function words alone (le, la, sa, se, à) and a stray accent never count. The v1.86 check (French outweighs English) still runs last, and French chat shorthand ("slt", "cc", "mdr") now counts as French.
- **Quiet capture:** the same-area quiet reply also needs one message that passes the gate's quality rules (not Watch's stricter French-evidence rule), so a capture of OCR fragments spends no Claude call.
- **Chat colours:** Settings > **Chat colours read**, from one table (`CHAT_CHANNELS`). Say and Zone are white text and always read: measured zone text has saturation 46 of 255 at most, under the key's limit of 60, so zone needs no coloured window and the default key is unchanged. **Gold links** (off by default) adds a narrow 57° ± 3° hue window for gold link text (measured 56–60°; the bright yellow-green scenery measured 63–72° stays out). The chosen windows go to both the OCR colour key and Watch's camera-motion signature. No whisper, tell or mention handling.
- **Watch debug log (off by default):** Settings > **Debug: log Watch decisions** writes one line per message Watch judged: alert, accept, reject or skip, the reasons and the measures (letters, words, known-word share, symbol share, garbled-word share, French signals, confidence) to `plume_watch_debug.log` beside the config file (the Plume folder when run from source, `%LOCALAPPDATA%\Plume` for the exe). Local only and never sent; its header warns that it can contain chat text; capped at 256 KB with one `.1` copy; git-ignored.
- New config keys: `capture_chat_channels` (`["say", "zone"]`), `capture_watch_debug_log` (`false`). `APP_VERSION` 1.91. Tests: `tests/test_v191_channels_and_garbled.py`.

## [1.90] - 2026-12-16

- **Quick compose bar:** an optional global hotkey (`quick_compose_hotkey_chord`, blank/off by default; `Ctrl+Shift+<letter>`, never O, P, R, T or Z, nor the enabled Capture chord or the Watch chord) opens a compact, borderless, topmost one-line bar in the banner corner. Type English and press **Enter**: one Claude call writes natural ESO French (your reply tone and General reply style, ASCII emoticons only, ESO's 350-character limit, recent thread memory as context when allowed). The French is copied, added to thread memory and to Watch's own-reply guard, the bar closes and focus returns to the window that was in front (`GetForegroundWindow` / `SetForegroundWindow`, with a thread-input fallback). **Esc** cancels and restores focus; clicking away closes without taking focus back. A short non-focus-stealing banner confirms with the French and its English check. Needs the Claude privacy notice and a Claude key; otherwise (or if the call fails) a notice appears and the clipboard is left alone. Also in the tray menu (**Quick compose**).
- **+ Phrasebook saves into a named book:** the banner and replies-window button now save straight into the saved Phrasebook book named in Settings (default **ESO chat**, created if missing, written atomically), so entries survive Clear and exit. If eight books already exist it keeps the old working-list behaviour. The manual Add in the Phrasebook window still edits the working list.
- **Phrasebook entry limit 80 to 350 characters** (source and note) so a full ESO reply fits. Older books load unchanged; TSV, Markdown and Anki-style exports have no length cap; long entries wrap in the window (wrap width trimmed so they are not clipped).
- **Thread memory** stays on by default (unchanged).
- **Build:** `plume.spec` now stops with a clear error if `pystray` (or Pillow) cannot be imported at build time instead of silently skipping the tray, and names `pystray._win32` as a hidden import.
- **Hotkey warnings name their setting:** for example "Watch toggle hotkey Ctrl+Shift+Q is already in use by another application. Choose another in Settings."
- New config keys: `quick_compose_hotkey_chord` (blank), `phrasebook_save_book` ("ESO chat"). `APP_VERSION` 1.90. Tests: `tests/test_v190_quick_compose.py`.

## [1.89] - 2026-12-16

- **Short-term thread memory:** the last 6 chat lines (their incoming French messages and the reply you copied or picked) are sent as `recent_conversation` context with quick replies, Watch replies and the 10-reply window, so follow-ups such as "Et toi ?" make sense and your earlier replies are not repeated. Each line is capped at 160 characters and the whole context at 900. In process memory only, never written to disk or history; cleared on exit, when Watch starts, by **New conversation** (banner and replies window) and after an idle gap (Settings, default 10 minutes). A Settings switch turns it off, and it is used only after the Claude privacy notice is accepted.
- **Three banner reply choices from one Claude call:** labelled styles that follow your reply tone (for example Friendly / Brief / Busy). Choice 1 is copied automatically as before; the small **1**, **2**, **3** buttons (or a click on a reply) copy another with one click, and Watch's self-reply guard and the thread follow the pick. All three use ASCII emoticons only and fit ESO's 350-character limit. The banner still never takes focus (`WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST`) and keeps the hover pause, corner setting and **10 replies**; its countdown label now has a fixed width so "paused" never squeezes the header.
- **Shorthand gloss:** a discreet one-line gloss on the banner, such as "tkt = t'inquiète (don't worry)", when the message uses French chat shorthand. A built-in dictionary (tkt, mdr, dsl, bcp, jsp, dj, à+ and about 40 more) is checked locally first; Claude glosses only other items, in the same call, and only terms that really appear in the message are shown. No line when there is nothing to gloss.
- **+ Phrasebook:** on the banner and in the replies window, saves the incoming phrase (sender label dropped) and the chosen reply, each with its English meaning, to the working Phrasebook (and so its TSV export for Anki). The confirmation appears where you clicked; the banner never takes focus.
- **Response contract:** the quick-reply JSON now carries `replies` (up to three) and `gloss`; parsing is strict (sender labels, duplicates and over-long text handled per choice) and still accepts the v1.86 single-reply shape. Copying a reply in the 10-reply window also updates Watch's self-reply guard.
- New config keys: `thread_memory` (on), `thread_memory_idle_minutes` (10, `0` = never). `APP_VERSION` 1.89. Tests: `tests/test_v189_conversation_flow.py`.

## [1.88] - 2026-12-16

- **Reply-number labels:** in the 10-reply window only the selected row's number is green; the others are a calm neutral grey (`gray60` dark, `gray40` light). The green border/tint and green buttons are unchanged.
- **Banner hover pause:** hovering the quick-reply banner pauses its countdown ("paused"); it resumes about 2 s after the pointer leaves, with the time that was left. Hover never activates it (`WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST` unchanged).
- **Banner corner setting:** Bottom-right (default), Top-right, Top-centre, Bottom-centre, placed inside the work area of the monitor holding the remembered chat area.
- **Watch safety fuse:** optional auto-stop after N replies per session (default 20) and M minutes with no new message (default 30); `0` turns either off. On auto-stop the button returns to **Watch**, the status line and a short notice give the reason. A live "Watch: N replies this session" counter shows in the status bar and resets when Watch starts.
- **Optional Watch chime** (off by default, `winsound`) and **optional Watch toggle hotkey** (blank/off by default; `Ctrl+Shift+<letter>`, never P, R, T, Z or O). Watch still always starts off at launch.
- New config keys: `banner_corner`, `capture_watch_max_replies`, `capture_watch_idle_minutes`, `capture_watch_chime`, `capture_watch_hotkey_chord`. `APP_VERSION` 1.88. Tests: `tests/test_v188_banner_polish_watch_safety.py`.

## [1.87] - 2026-12-16

- **ESO-safe ASCII text emoticons in replies:** Suggested replies (both the 10-reply picker and quiet auto-reply) now instruct Claude to use plain ASCII text emoticons (`:)`, `:D`, `;)`, `:p`, `xD`) instead of Unicode graphical emoji, and `normalise_chat_emoticons` deterministically converts any stray Unicode smileys into ASCII emoticons while removing untranslatable pictographs so ESO never displays blank square boxes.
- **Opt-in background Watch chat monitor:** Added a per-session **Watch** / **Stop watch** toggle button in the Translation heading (and **Toggle chat watch** in the tray menu) that always starts **off** on launch so background monitoring never spends tokens unexpectedly.
  - Configurable **Watch chat interval** in Settings (`10 seconds`, `30 seconds`, `1 minute`, `2 minutes`, `5 minutes`, `10 minutes`; defaults to **10 seconds**) and optional **Ignore my own name** setting.
  - Fast HSV **text-mask change gate** (`plume_ocr.text_mask_signature`, `mask_signature_changed`, `capture_and_read_if_changed`) skips Tesseract completely when chat is unchanged or faded out, ignoring 3D camera motion behind ESO's semi-transparent chat box.
  - Message splitting, fuzzy deduplication (`select_new_watch_message`), unsent `Say:` input-bar skipping, self-sender / last-copied-reply filtering, and banner clipboard-cooldown protection ensure only genuinely new French messages trigger a reply and the 10-second non-focus-stealing banner.
- New config keys: `capture_watch_interval_seconds` (`10`) and `capture_watch_ignore_sender` (`""`). `APP_VERSION` 1.87. Tests: `tests/test_v187_watch_and_emoticons.py`.

## [1.86] - 2026-12-16

- **Direct same-area capture hotkey (opt-in):** a new Settings switch lets the system-wide capture chord (`Ctrl+Shift+O` by default) reuse the remembered chat area straight away instead of opening the drag overlay (falling back to the overlay only when no area is saved yet).
- **Quiet auto-reply & 10-second in-game banner (opt-in):** when paired with the same-area hotkey, Plume grabs only the remembered rectangle without stealing focus, runs a local standard-library French check (`looks_like_french`) before making any API call, asks Claude in one fast call for the English meaning plus one ready-to-send French reply (within ESO's 350-character limit), copies the French reply to the clipboard, and shows a borderless topmost `QuickReplyBanner` (`WS_EX_NOACTIVATE` on Windows) for 10 seconds (configurable 3–30 s) with a **10 replies** button for alternatives. Non-French chat leaves the clipboard untouched and makes no API call; the Claude privacy notice is still strictly required.
- **General reply style & default tone in Settings:** Settings now exposes **Default reply tone**, **Banner (s)**, and an optional **General reply style** instruction (up to 240 characters) applied to both single quiet replies and the 10-reply picker.
- New config keys: `capture_hotkey_same_area` (off), `capture_quiet_reply` (off), `reply_instruction` (`""`), and `capture_banner_seconds` (`10`). `APP_VERSION` 1.86. Tests: `tests/test_v186_quick_reply_banner.py`.

## [1.85] - 2026-12-15

- **Suggest replies now offers ten** replies (was five), asked for as clearly different in length, intent and register within the chosen tone. The window lists them in its scrolling body, numbered, each with the French, its English meaning, the character count, Copy and Edit; the Settings label now says "ten". The separate five-alternatives translation and Copy five are unchanged.
- **Green reply buttons**: Suggest replies (main window) and Suggest again (replies window) use one named green (`REPLY_GREEN` and friends), with a muted green when disabled and a hover shade, readable in light and dark.
- **Keyboard quick pick** in the replies window: one reply is always selected (the first by default); Up/Down move, 1-9 and 0 (reply 10) jump, Ctrl+C copies the selected French only (status shows "Copied"), Enter does Edit, Esc closes. Clicking a row selects it. Main-window Ctrl+C is untouched. The Suggest replies and Suggest again buttons now take Tab focus and fire on Enter or Space. Shortcuts help (F1 / Ctrl+/) lists the new keys.
- Tests: 1091 to 1110 (`tests/test_v185_ten_replies.py`; v1.84 tests updated for ten).

## [1.84] - 2026-12-15

- Capture chat now **freezes the screen**: the whole display is grabbed once when a capture starts and shown, darkened, under the selection overlay, so chat cannot scroll or fade while you drag. The selection is cropped from that still (no second grab). Same area takes its own fresh still. Enter, Esc, right-click and the two-minute timeout are unchanged; without Pillow's `ImageTk` the overlay falls back to the v1.83 translucent sheet. The still lives in memory only and is dropped when the capture ends.
- The OCR **clean-up always uses Claude**, even when Ollama is the selected translator, and never falls back to Ollama. With no Claude key it is skipped with a one-line note in the Raw OCR panel and the Tesseract text is translated as read. All v1.83 safety checks (negation, numbers, extra lines, growth, similarity) are unchanged. The privacy notice now applies to the clean-up whichever backend is selected.
- **Capture chat** and **Same area** moved into the Translation panel heading, right-aligned at their natural width, beside the Raw OCR button; "Remember tones and profile" has its row to itself. The window is no taller at 1000x600.
- Settings: the "Quick translate stays in the background…" label wraps instead of clipping; the clean-up label says it uses Claude.
- **Suggest replies** (button below the translation, enabled after a capture is translated; optional Settings switch to run it automatically, off by default): Claude writes five short French replies for ESO chat, each with its English meaning and length, in a Suggested replies window. A tone choice (Friendly, Brief, Helpful, Polite decline, Humorous; remembered) reshapes the five, on top of your saved tones, writing profile, formality and variant. **Copy** puts the French only on the clipboard; **Edit** drops the reply into the input box for the normal English → French check. Replies are held to ESO's chat limit of 350 characters (a community figure, not official): longer ones are cut back to whole words with a warning. Empty, duplicate and sender-label replies ("[Name] says:", @mentions) are dropped; the prompt forbids names that are not in the captured text. Always Claude (a clear message without a key); nothing is stored.
- README: new "Chat capture (ESO)" section (Tesseract with French data, the path setting, the buttons, the optional Ctrl+Shift+O hotkey, the clean-up pass and what it never changes, and that nothing is saved unless debug is on).
- New config keys `capture_auto_replies` (off) and `reply_tone` (Friendly). `APP_VERSION` 1.84. Tests: 1048 to 1091.

## [1.83] - 2026-12-15

- Capture chat: a **Capture chat** button (with **Same area** for the remembered rectangle) beside "Remember tones and profile", and an optional system-wide chord in Settings, off by default (Ctrl+Shift+O, or another Ctrl+Shift letter; Plume's own P, R, T and Z are refused). Plume steps aside, a full-screen translucent overlay lets you drag around the message (Enter reuses the last area; Esc or a right-click cancels; it cancels itself after two minutes), then the area is grabbed with Pillow and read by Tesseract on a worker thread, so the window never freezes.
- New module `plume_ocr.py` runs the configuration measured in v1.82, imported from `tools/ocr_poc.py` rather than copied (`tools/` is now a package): colour key with 3x upscale, `--psm 11`, `-l fra`; an argument list, no shell, no console window, a 15 s timeout, PNG on stdin and TSV on stdout. Clear messages when Pillow, `tesseract.exe` (path in Settings; default `C:\Program Files\Tesseract-OCR\tesseract.exe`) or `fra.traineddata` is missing. Lines that are clearly image noise (symbols only, or fragments above the sender label) are dropped; nothing else is rewritten.
- Optional model clean-up (Settings, on by default) on the selected backend, with its usual key handling, privacy notice and retry policy: obvious OCR misreads only, keeping sender names, numbers, negation and line breaks. An answer that gains or loses a negation word or number, adds lines, grows much longer or reads like a paraphrase is refused, as is an unusable answer, and the reading is translated as read; a backend failure leaves the reading in the box, untranslated.
- The French goes into the message box and translates French → English (the direction is pinned, as Correct English pins its own). A collapsible "Raw OCR" panel in the Translation heading shows what Tesseract read, with changed or dropped words highlighted and a one-line summary. An unsent draft is replaced only after a confirm; Clear drops the reading. The F1 list names the chord.
- No image is written to disk unless the debug setting is on (then `notes\ocr_samples\captures\`, git-ignored). The remembered area is kept in the config, and an open Settings dialog re-reads it at Save.
- Measurement rerun on 10 samples (5 new, all the white "says" channel, so no hue windows were added): `key-x3 --psm 11 -l fra` still meets the bar, 9 of 10 with no negation or number errors, mean 0.43 s per crop (max 0.57 s). The one miss read the message exactly but added noise lines from a bright background; the new noise tidy recovers it (10 of 10 as delivered). Fallback `grey-x3-thresh-inv --psm 11 -l fra+eng` passes 7 of 10 and misses the bar.
- `APP_VERSION` 1.83. Tests: 971 to 1048.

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
