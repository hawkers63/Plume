# Session handoff

Newest entry at the top. Keep only the last 5 entries here. Move older
entries to `docs/SESSION_HANDOFF_ARCHIVE.md`.

This file is the shared progress record for Claude Code, Grok Build CLI,
and Codex CLI. Update it at the end of every session.

© Mark Hawksworth. All rights reserved.

---

## 2026-12-16 (Europe/London) — Claude Code (claude-opus-5-5), v1.89

- **Brief:** v1.89 Conversation flow (pasted brief, from notes_035 2A/2C): short-term thread memory, three banner reply choices from one Claude call, shorthand gloss, + Phrasebook; strict, backwards-tolerant contract. Commit locally on `main` only; no push, tag or release. Out of scope: v1.90 quick-compose bar, v1.91 coloured channels and whisper filter.
- **Done:** (1) `ConversationThread`: last 6 lines (their messages and the reply you copied or picked; 160 characters a line, 900 in all), memory only, sent as `recent_conversation` with quiet, Watch and 10-reply suggestions (prompt clause only when there is a thread). Cleared on exit, Watch start, **New conversation** (banner and replies window), the idle gap (`thread_memory_idle_minutes`, default 10, 0 = never) and when switched off; needs `privacy_ack`. A later pick replaces the reply noted for that message. (2) One call returns `replies` (3) and `gloss`; `quick_reply_styles(tone)` labels (Friendly / Brief / Busy; Decline for Polite decline); per-choice validation, v1.86 shape still accepted. Banner: selected choice with its English, the others previewed; 1/2/3 buttons or a click copy (Watch self-reply guard follows; Copy in the 10-reply window now sets it too); re-placed in its corner after a change. (3) `CHAT_SHORTHAND_GLOSSES` (47 terms), `detect_chat_shorthand`; Claude glosses only the rest, kept only if the term is in the message; one line of at most 64 characters. (4) `+ Phrasebook` adds message and reply (sender label dropped, cut at a word to 80 characters) to the working Phrasebook; confirmation on the banner or status line. Countdown label fixed width ("paused" no longer squeezes the header). Settings row: Remember recent chat (memory only) + Forget after. `APP_VERSION` 1.89; example config keys.
- **Tests:** 1193 to 1255, all OK (`tests/test_v189_conversation_flow.py`, 62 tests). v1.84-v1.88 test stand-ins gained `_remember_turn` / `_show_quick_replies`; the v1.88 version test now checks "at least 1.88"; `test_app_version` 1.89.
- **Checked live (Tk, Windows 11, 1920x1080, generated events only, throwaway config):** the three-choice banner with gloss in all four corners (dark), light Bottom-right, and a worst-case long banner (Bottom-centre, Top-right): inside the work area and unclipped before and after picks and confirmations; the focus holder stayed foreground in all 28 checks; ex-style flags present; every button `takefocus=0`; 1/2/3 and click-on-text picks; hover pause still bound after redraw; + Phrasebook and New conversation confirm on the banner. Notice and single-reply banners unchanged. Replies window bottom row fits at 640x560 and 520x380; Settings row fits the 560 px dialog. 146/146 checks passed.
- **Not checked:** live Claude (quality of the three styles and of Claude's glosses, whether it keeps the style order), a real ESO session or Watch cycle, real mouse hover and clicks, a second monitor or other DPI scaling, a frozen `Plume.exe` (not rebuilt).
- **Questions for Mark:** + Phrasebook adds to the working list (lost on Clear or exit unless saved as a book): auto-save to a named book instead? Long lines are cut to the Phrasebook's 80-character limit: raise it? Thread memory is on by default: keep?
- **Files:** plume.py, plume_config.example.json, tests/test_v189_conversation_flow.py (new), tests/test_translator_logic.py, tests/test_v184_capture_replies.py, tests/test_v185_ten_replies.py, tests/test_v186_quick_reply_banner.py, tests/test_v187_watch_and_emoticons.py, tests/test_v188_banner_polish_watch_safety.py, CHANGELOG.md, README.md, ROADMAP.md, docs/SESSION_HANDOFF.md. Local only: docs/SESSION_HANDOFF_ARCHIVE.md (v1.84 entry moved there).
- **Branch:** `main`, one local commit, not pushed or tagged.

---

## 2026-12-16 (Europe/London) — Claude Code, v1.88

- **Brief:** v1.88 Banner polish and Watch safety (pasted brief, from notes_035). Commit locally on `main` only; no push, tag or release (Quill handles GitHub).
- **Done:** (1) Reply numbers neutral grey (`REPLY_NUMBER_IDLE`), selected number green. (2) `QuickReplyBanner` hover pause, resume `BANNER_RESUME_MS` (2 s) after the pointer leaves, remaining time kept; Enter/Leave only, no focus. (3) `banner_corner` setting; `banner_geometry(corner, work_area)` and `_monitor_work_area(point)` (monitor of the remembered chat area). (4) Watch fuse (`capture_watch_max_replies` 20, `capture_watch_idle_minutes` 30, 0 = off), auto-stop reason in status line and notice, live counter in `_refresh_status`. (5) `capture_watch_chime` (winsound SystemAsterisk, async). (6) `capture_watch_hotkey_chord` + `WatchHotkey` (id 4), blank by default, refuses O/P/R/T/Z and the enabled Capture chord. `APP_VERSION` 1.88. New keys in `plume_config.example.json`.
- **Tests:** 1155 to 1193, all OK (`tests/test_v188_banner_polish_watch_safety.py`, 38 tests; v1.87 test stub and `test_app_version` updated).
- **Checked live (Tk, Windows 11):** all four corners placed inside the work area; focus-holder window stayed foreground throughout banner show, hover and leave; ex-style flags confirmed; hover held a 3 s banner alive for 4.5 s then closed ~4.6 s after leave; reply numbers grey/green in dark and light (screenshot checked).
- **Not checked:** second monitor with a real offset, real mouse hover, live ESO Watch cycle, a real Watch hotkey press, chime audibly, frozen `Plume.exe` rebuild (not touched).
- **Files:** plume.py, plume_config.example.json, tests/test_v188_banner_polish_watch_safety.py, tests/test_v187_watch_and_emoticons.py, tests/test_translator_logic.py, CHANGELOG.md, README.md, ROADMAP.md, docs/SESSION_HANDOFF.md.
- **Branch:** `main`, one local commit, not pushed.

---

## 2026-12-16 (Europe/London) — Antigravity (Gemini), v1.87

- **Brief:** Push/release v1.86 on GitHub, then build v1.87: ESO-safe ASCII text emoticons in replies (`:)`, `:p`, `xD`, `;)`) and the opt-in background **Watch chat** monitor with configurable interval (default 10 seconds, switchable off per session to protect tokens).
- **Done:** (1) Pushed `main` (`64c75bb`), created tag `v1.86`, and published GitHub Release `Plume v1.86` (triggers `build-exe.yml`). (2) `normalise_chat_emoticons()` converts Unicode smiley emoji to plain ASCII emoticons and drops untranslatable pictographs (such as shopping carts) while leaving existing ASCII emoticons and French accents untouched; wired into `parse_reply_result` and `parse_quick_reply_result`, and both prompts explicitly ask for ASCII text emoticons instead of Unicode emoji. (3) `plume_ocr.text_mask_signature`, `mask_signature_changed`, and `capture_and_read_if_changed` add a fast HSV text-mask change gate so Watch skips Tesseract when chat is unchanged or faded out (ignoring 3D camera movement behind transparent chat). (4) Opt-in per-session **Watch** / **Stop watch** button in the Translation heading (plus **Toggle chat watch** in the tray menu), always **off** on launch; Settings adds **Watch chat interval** (`10 seconds` to `10 minutes`, default `10 seconds`) and optional **Ignore my own name**. Pure helpers `split_chat_messages`, `sender_matches_ignore`, and `select_new_watch_message` join wrapped lines, skip unsent `Say:` input-bar lines, fuzzy-deduplicate seen lines, and ignore own-sender messages and the last copied reply; Watch also skips ticks during banner clipboard cooldown or when Plume covers the area. `APP_VERSION` 1.87.
- **Tests:** 1136 to 1155, all OK (`python -m unittest discover -s tests`; new `tests/test_v187_watch_and_emoticons.py`, 19 tests; `test_app_version` updated). No network, screen or Tesseract in unit tests.
- **Checked live (local Pillow + Tk on Windows 11, temp config):** Pillow text-mask gate ignored background colour changes behind white text (124 == 124), triggered on a new white line (124 -> 272), and skipped blank frames (0). Full `PlumeApp` at `1000x600` with `Raw OCR ▸`, `Capture chat`, `Same area`, and `Watch` / `Stop watch` all visible fit inside `hdr_w=435` (`watch_right=435`, `stop_right=435`, `fits=True`). `SettingsDialog` saved and reloaded `capture_watch_interval_seconds` and `capture_watch_ignore_sender`.
- **Not checked:** live ESO timed Watch cycle across multiple intervals, coloured chat channels (`CHAT_HUE_WINDOWS`), frozen `Plume.exe` rebuild.
- **Files:** plume.py, plume_ocr.py, plume_config.example.json, tests/test_v187_watch_and_emoticons.py (new), tests/test_translator_logic.py, README.md, CHANGELOG.md, docs/SESSION_HANDOFF.md. Local only: docs/SESSION_HANDOFF_ARCHIVE.md (v1.82 entry moved there). Committed on `main`; not pushed or tagged.
- **Next:** Mark to test ASCII emoticons and Watch chat in live ESO and approve pushing / tagging v1.87.

---

## 2026-12-16 (Europe/London) — Antigravity (Gemini), v1.86

- **Brief:** Stage 1 hands-free ESO chat capture & quiet auto-reply (approved implementation plan in conversation; no prior written brief in this file).
- **Done:** (1) Four opt-in config keys (`capture_hotkey_same_area`, `capture_quiet_reply`, `reply_instruction`, `capture_banner_seconds`) with coercion (`coerce_reply_instruction`, `coerce_capture_banner_seconds`), `plume_config.example.json` parity, and Settings controls (including `Default reply tone`, `Banner (s)`, and optional `General reply style`). (2) Pure standard-library `looks_like_french()` heuristic (strips ESO sender labels first, balances French diacritics/elisions/words against English stopwords so English chat/noise never calls Claude or touches the clipboard). (3) Fast single-call Claude auto-reply (`build_quick_reply_prompt`, `build_quick_reply_envelope`, `parse_quick_reply_result`, `suggest_quick_reply`) returning `incoming_english` + one 350-char-bounded `reply_french` + `reply_english`; custom `reply_instruction` also wired into `build_reply_prompt` for the 10-reply picker. (4) Quiet capture dispatch (`_handle_capture_hotkey`, `_capture_hide_window_quiet`, `_capture_delivered_quiet`, `_capture_quiet_reply_delivered`) that grabs only the remembered rectangle directly without stealing focus, respects `privacy_ack`, copies French only to the clipboard, and displays a borderless topmost `QuickReplyBanner` (`WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST` on Windows) in the bottom-right corner for 10 s (configurable 3–30 s) with a **10 replies** button. `APP_VERSION` 1.86.
- **Tests:** 1110 to 1136, all OK (`python -m unittest discover -s tests -v`; new `tests/test_v186_quick_reply_banner.py`, 26 tests; `test_app_version` updated). No network, screen or Tesseract in unit tests.
- **Checked live (local Tk on Windows 11, temp config):** `QuickReplyBanner` in Dark, Light and Notice modes — `GetForegroundWindow()` unchanged before/after showing, `WS_EX_NOACTIVATE`, `WS_EX_TOPMOST`, `WS_EX_TOOLWINDOW` and `IsWindowVisible` all verified True, bottom-right placement `430x258+1470+758`, clean `dismiss()`. `SettingsDialog` opened and saved all new v1.86 fields while preserving `capture_last_area`.
- **Not checked:** live ESO Windowed Fullscreen session, live Claude single-reply quality/latency, frozen `Plume.exe` rebuild, Stage 2 periodic 10-second background watcher (deferred to v1.87).
- **Files:** plume.py, plume_config.example.json, tests/test_v186_quick_reply_banner.py (new), tests/test_translator_logic.py, README.md, CHANGELOG.md, docs/SESSION_HANDOFF.md. Local only: docs/SESSION_HANDOFF_ARCHIVE.md (v1.81 entry moved there). Committed on `main`; not pushed or tagged.
- **Next:** Mark to test quiet same-area capture + banner in live ESO, approve push, and decide when to proceed with Stage 2 (v1.87 10-second Watch mode).

---

## 2026-12-15 (Europe/London) — Claude Code (claude-sonnet-5-5), v1.85

- **Brief:** Ten replies, quick pick and copy (Eve, pasted into the session; no written brief was in this file).
- **Done:** REPLY_COUNT 10 (prompt asks for clearly different length/intent/register, warning, Settings label, docs). Replies window: numbered rows in the existing scrolling body, selection highlight, Up/Down, 1-9/0, Ctrl+C (French only, "Copied" status), Enter = Edit, Esc, click-to-select, hint line. Reply buttons green via `style_reply_button` (one named colour set, muted disabled state). `make_keyboard_activatable` gives Suggest replies / Suggest again Tab focus and Enter/Space. Shortcuts help extended. No main-window Ctrl+C binding added.
- **Tests:** 1091 to 1110, all OK, nothing live. New `tests/test_v185_ten_replies.py`; v1.84 tests updated for ten.
- **Checked by hand:** a real Tk replies window at 520x380 (its minimum) with ten rows: scrolls, selected row highlighted, generated key events 0, Up, 3, Ctrl+C, Enter, Esc all behaved (clipboard got the French only). Dark theme only.
- **Not checked:** light theme visually; a full-app launch with a real Tab/Space press on the main button; live Claude returning ten replies (quality, 350-char breaches); frozen Plume.exe build (not rebuilt).
- **Questions for Mark:** none blocking. Number labels are the same green as the buttons; say if you want them neutral.
- **Files:** plume.py, tests/test_v185_ten_replies.py, tests/test_v184_capture_replies.py, README.md, CHANGELOG.md, ROADMAP.md, docs/SESSION_HANDOFF.md. Committed on main; not pushed or tagged.

---
