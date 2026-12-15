# Session handoff

Newest entry at the top. Keep only the last 5 entries here. Move older
entries to `docs/SESSION_HANDOFF_ARCHIVE.md`.

This file is the shared progress record for Claude Code, Grok Build CLI,
and Codex CLI. Update it at the end of every session.

© Mark Hawksworth. All rights reserved.

---

## 2026-12-14 — Brief: next / v1.74 prep (Eve) — Claude Code

- **Done:** audited notes_031 (file is `notes_031.txt`, not `notes_31`) against plume.py v1.73; scoped its six features into queued releases v1.74–v1.79 in `ROADMAP.md` (retries, End thread, study decks, sign-off drawer, Windows ergonomics, pitch-preserving slow speech), with corrections to the spec's snippets (no `_http_post_raw`/second retry loop; no `time.sleep` on Tk thread; `pcm_to_wav_bytes` stays locked).
- **v1.74 built** (plume.py, tests; 739 tests OK; 6 s launch smoke OK; no layout change). Retry-detail callback fed from the existing loop; TTS loop still announces before its budget check (left as is). v1.73 tag push failed: no GitHub credentials in this shell.
- **v1.75 built** (End thread button beside "Thread on", Ctrl+Shift+R, History "Reopen and reply", README fix; 744 tests OK; 6 s launch smoke OK). Not visually checked at 1000x600/920x600 with a live thread (needs an API result): the button is 24 px high in the thread row.
- **v1.76 built** (tagged Anki `.txt` deck, `include_notes` Markdown used by the History dialog, Phrasebook Export…; 750 tests OK; 6 s launch smoke OK). Phrasebook dialog button row widened by one 76 px button: not visually checked at its 460 px minimum. `.tsv` path unchanged.
- **v1.77 built** (drawer for sign-off + MMORPG pickers, `show_signoff_drawer` default False, 3 sign-offs, chips disabled in EN→FR; 754 tests OK; collapsed state screenshot-checked at 1180x760 default size; expanded state and the 1000x600/920x600 floors not re-measured). APP_VERSION was stale at 1.73 since v1.74; fixed to 1.77.
- **v1.78 built** (focus fix, `_clipboard_read_safe` via after(), `quick_translate_quiet` + Settings checkbox, tray item, ShortcutsDialog on F1/Ctrl+/; APP_VERSION 1.78; tests OK; F1 dialog screenshot-checked). Quiet mode reuses the existing hidden-window "Translation ready." tray notice; it is not hardware-tested with a real hidden window and global hotkey.
- **Next:** build v1.79. Untracked/backup/tooling files remain unstaged. README "Clear or 'Use as input'" wording is fixed in v1.75.
- **Files touched:** ROADMAP.md, docs/SESSION_HANDOFF.md.

## 2026-11-22 (Europe/London) — Grok Bot

- **Tool:** Grok Bot (Keeley)
- **Model:** Grok Bot
- **Branch / commit:** main @ f4164bb (2026-10-22, "v1.73 - Reply says which message it answers"); tag v1.72 is the newest tag (v1.73 may be untagged); working tree dirty

### Done this session

- Added the missing multi-CLI workflow files: CLAUDE.md (thin @AGENTS.md import), CHANGELOG.md (recent commits only), docs/SESSION_HANDOFF.md and docs/SESSION_HANDOFF_ARCHIVE.md. Existing AGENTS.md (2,996 bytes), ROADMAP.md (235,613 bytes) and README.md were left unchanged.

### In progress

- Nothing in progress. Current head is v1.73.

### Next steps

- Continue from ROADMAP.md for any work after v1.73.
- Check whether a v1.73 tag and GitHub Release are still needed (newest tag found locally was v1.72).

### Known issues / blockers

- Untracked: GROK_ACCESS.txt, .agents/, .grok/. Faithful translation remains the standing rule (see README.md / AGENTS.md).

### Files touched

- CLAUDE.md
- CHANGELOG.md
- docs/SESSION_HANDOFF.md
- docs/SESSION_HANDOFF_ARCHIVE.md
