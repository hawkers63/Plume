<div align="center">

<img src="icon/icon-96.png" alt="Plume icon" width="128">

# Plume

**French ↔ English conversation helper. Faithful. Private. Windows-native.**

A compact CustomTkinter desktop app: one faithful main translation plus five natural alternatives, each with a short English meaning check — built for real conversation, not lecture.

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2011-0078D6?logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![GUI](https://img.shields.io/badge/GUI-CustomTkinter-green.svg)](https://customtkinter.tomschimansky.com/)
[![License](https://img.shields.io/badge/License-Proprietary%20%2F%20All%20Rights%20Reserved-red)](LICENSE)
[![CI](https://github.com/hawkers63/Plume/actions/workflows/ci.yml/badge.svg)](https://github.com/hawkers63/Plume/actions/workflows/ci.yml)

**Conversation helper** · entry point `plume.py` · launcher `Plume.bat` · app icon `icon/icon-96.ico`

</div>

---

## Why Plume

Typing into a general chat box and hoping the French comes out right is slow and easy to send the wrong register. Plume keeps the **feel** of a careful bilingual exchange while the machine handles the bookkeeping: direction, form, gender agreement, placeholders, glossary, and copy helpers.

> **Not a game.** Plume is a conversation helper / translator. Some finishing touches (e.g. MMORPG chat slang) support gaming chat, but the product itself is not a game.

The hard rule underneath every release:

> **Faithful translation is sacred.** One primary rendering that preserves meaning, register, tone, punctuation and intent — it never adds facts, softens commitments, or invents context. Alternatives are genuinely distinct; finishing touches apply at copy time only and are never sent to the model.

| Pillar | What you get |
| --- | --- |
| **Faithfulness** | Main + five alternatives with English meaning checks; no silent rewriting |
| **Conversation craft** | tu/vous, Me/You gender agreement, situations, tones, writing profile, presets |
| **Privacy-aware** | Claude (cloud), Gemini (cloud) or Ollama (local); opt-in history; keys masked; no phrase logging |
| **Windows-native** | Dark CustomTkinter UI, British English throughout, optional tray / exe |

---

## Key features

| | |
| --- | --- |
| **Auto-detect or force direction** | English → French / French → English, or let Plume detect |
| **Main + five alternatives** | Distinct word choice / idiom / order; each with an English meaning check |
| **tu / vous & gender agreement** | Consistency indicator; separate Me / You (Feminine · Masculine · Avoid) |
| **Placeholders, Keep as-is, Glossary** | Names/links/markers survive; preferred renderings stay consistent |
| **Copy helpers** | Copy main · Use this · Use as input · Copy five · Copy all · Copy as HTML |
| **Finishing touches (copy-time only)** | Emotes, casual sign-offs, MMORPG chat terms — never sent to the model |
| **French slang… & Phrasebook** | Local reference insert / draft; phrasebook, optionally saved as a named book |
| **Situations, tones, presets** | Built-in and saved situations; register tones; conversation presets; writing profile |
| **History & export** | Optional local favourites, search, Anki/Markdown export, study sheet / diff |
| **Speak / Correct English** | Optional ElevenLabs Speak + Speak source (Stop / Normal·0.8×·0.75×); Correct English then translate |
| **Backends** | Claude (cloud), Gemini (cloud) or Ollama (local); optional Claude→Gemini / Claude→Ollama fallback |
| **One-click launch** | `Plume.bat`, or `python plume.py` / `py -3 plume.py` |
| **Optional exe** | `pyinstaller plume.spec` (Windows app icon: `icon/icon-96.ico`) |

Full capability detail lives in **What it does** below and in [`ROADMAP.md`](ROADMAP.md).

---

## Glimpse

Real CustomTkinter captures from a Windows session. More shots (Settings, Glossary, History) can join later under [`docs/screenshots/`](docs/screenshots/).

<div align="center">
  <img src="docs/screenshots/main-window.png" alt="Plume main translation window" width="48%">
  <img src="docs/screenshots/french-slang.png" alt="Plume French slang reference window" width="48%">
</div>

<p align="center"><em>Main window · French slang…</em></p>

---

## Quick start

**Prerequisites:** Windows 11 · **Python 3.10+** · one backend (Claude API key, Gemini API key, **or** a running Ollama model)

```powershell
cd C:\Plume
pip install -r requirements.txt
python plume.py
```

Or double-click **`Plume.bat`**. Optional frozen build (embeds `icon/icon-96.ico` as the Windows app icon):

```powershell
pip install pyinstaller pystray pillow python-docx
pyinstaller plume.spec
```

That installs `customtkinter>=5.2.0`. Optionally `pip install pystray Pillow` for tray / sign-in autostart / close-to-tray.

On first use of Claude, Plume shows a one-time privacy notice. Open **Settings** to enter your key or switch to Ollama.

### Usage

1. Launch with `python plume.py`, `py -3 plume.py`, or `Plume.bat`.
2. Type or paste a phrase; set direction, form, situation and tones as needed.
3. **Ctrl+Enter** to translate; **Ctrl+Shift+Enter** to Correct English then translate.
4. Copy main or promote an alternative with **Use this**; optional finishing touches apply at copy time only.
5. Open **History**, **Glossary**, **French slang…**, or **Settings** when needed.

---

## Project layout

| Path | Role |
| --- | --- |
| `plume.py` | Entry point and application |
| `Plume.bat` | Convenient Windows source launcher |
| `tests/` | Headless unit tests (`unittest`) |
| `plume.spec` | Optional PyInstaller build (uses `icon/icon-96.ico`) |
| `requirements.txt` | Runtime dependency (`customtkinter`) |
| `icon/icon-96.png` | README / UI-friendly icon (GitHub renders PNG) |
| `icon/icon-96.ico` | Windows app icon (exe, shortcuts, tray asset) |
| `plume_config.example.json` | Shape of local settings (do not commit live keys) |
| `docs/screenshots/` | README media (real UI captures + optional placeholders) |
| `.github/` | Issue / PR templates, Dependabot, Release Drafter config |
| `ROADMAP.md` | Product roadmap by version |
| `CONTRIBUTING.md` | Private team working agreements |
| `AGENTS.md` | Agent / steward notes |
| `LICENSE` / `COPYRIGHT` | Proprietary All Rights Reserved |

### Configuration & data (do not commit secrets)

| Path / setting | Purpose | Tracked in Git? |
| --- | --- | --- |
| `plume_config.json` | Live settings (may hold API keys) | No (gitignored) |
| `plume_history.json` | Optional local history | No |
| `%LOCALAPPDATA%\Plume` | Folder that holds both files, for source and exe runs | No |
| `notes/` | Design and concept notes | Yes (selective) |

---

## What it does

- **Auto-detect** the input language, or force **English → French** /
  **French → English** for short or ambiguous phrases (`non`, `merci`, names,
  quotations, mixed-language messages).
- One primary translation that preserves meaning, register, tone, punctuation
  and intent — it never adds facts, softens commitments, or invents context.
- Five genuinely distinct alternatives (different word choice, idiom or word
  order — not punctuation-only variants), each with its English meaning check.
- **tu / vous** consistency and a language-confidence indicator.
- **French gender agreement** for both people in the conversation: separate
  **Me** (speaker) and **You** (addressee) controls on the toolbar, each
  *Feminine* / *Masculine* / *Avoid where possible*. Woman-to-woman chat is the
  default (Feminine / Feminine); explicit gender in the source always wins, and
  French → English never invents gender in the English.
- Placeholder protection for names, links, dates and `[Name]` / `{amount}`
  style markers, so they survive translation unchanged. A **Keep as-is** list
  in Settings extends this to your own names or terms (up to 20, 40
  characters each), matched longest-first so e.g. "Marie-Claire" is not
  swallowed by "Marie".
- A **Glossary** (up to 20 pairs) for terms that *should* be translated,
  just consistently — e.g. always "délai" for "deadline", or a
  community/gaming term like Auridon ↔ Auridia — unlike Keep as-is,
  which never translates a term at all. A background-only prompt hint,
  same as tones/situation: the source text still wins, and preferred
  renderings adapt grammatically (French elisions included) rather than
  being forced verbatim. Editable either in Settings (one pair per line)
  or via the toolbar's **Glossary** button, a dedicated window with
  search, Add/Edit/Delete and a live preview — both edit the same list.
  **Add to glossary…** and **Keep as-is**, beneath the five alternatives,
  promote a name straight from a just-seen result — pre-filled from your
  input selection and the working translation where they're short enough
  to be one term — without re-typing anything into Settings by hand. The
  Glossary window's **"Also save the reverse pair"** checkbox (ticked by
  default for a name-shaped pair like Auridon/Auridia) writes both
  directions from one Add, so a gaming/community term only needs typing
  once.
- A local **fidelity check** runs on every result, with no extra API
  call: if a number, date, web address or a Keep-as-is term from the
  source doesn't turn up in any translation or alternative, a tentative
  advisory note says so (never a verdict that the translation is wrong)
  — useful for catching a dropped detail the model's own notes stayed
  silent about. The same check flags a Glossary preferred rendering that
  never shows up (elided forms like "d'Auridia" count as present).
- A copy button on every result, with a prominent **Copy main translation**;
  alternatives can be promoted with **Use this**, and the current result can
  be re-sent as new input with **Use as input**.
- Three optional, independent **finishing touches** appended only at copy
  time — never sent to the model, so the translation itself stays faithful:
  a 14-term **Emotes & Reactions** picker (`:)` `:p` `;)` `xD` `mdr` `ptdr`
  `jpp` `:D` `:/` `:'(` `:o` `^^` `<3` `xo`), an 11-term **Casual sign-off**
  picker (`tkt`, `grave`, `dsl`, `bof`, `nickel`, `tranquille`, `carrément`,
  `biz`, `a+`, `merci`, `trop bien`) captioned "Changes meaning" (it shifts
  register, not just tone), and a 20-term **MMORPG chat** picker (`dispo`,
  `rez`, `bj`, `osef`, `oklm`, `aïe`, `gg`, `gl`, `hf`, `afk`, `brb`, `sec`,
  `lag`, `gj`, `go`, `gn`, `cya`, `cyl`, `ttyl`, `ttys`) for online-gaming
  chat. All three pickers show an English gloss in brackets (e.g. ":)
  (smile)", "tkt (don't worry)"; the emote glosses are new in v1.67) — only
  the term itself is ever appended, never the gloss. A touch belongs to the
  result it was chosen for (v1.71): all three pickers return to None
  whenever a new translation appears, so nothing picked for one message
  rides along onto the next. The Casual sign-off applies to French
  translations only — its terms are all French — so choosing one while an
  English reading is on screen clears it again with a one-line note in the
  status bar; the emote and MMORPG pickers still apply to either language.
- A **French slang…** reference window: search a local, curated catalogue
  of French terms and phrases (bilingual, accent/case-insensitive) by
  category, insert one straight into the message at your caret, copy just
  the raw French, or build a separate, freely editable **local draft**
  (with its own reading-time metrics and plain/HTML copy) for a
  translation whose subtleties don't fit a one-click picker — e.g. `bof`
  conveying indifference rather than a flat "terrible", or `bonsoir`
  greeting or parting depending on context. Nothing here is sent to the
  model or changes the translation itself.
- A **Texting** chip strip under the message box (v1.61): one tap each
  for `stp`, `rdv`, `cad`, `bcp`, `pcq`, `pk` — the most common texting
  shorthand — inserted at the caret the same way French slang… does,
  without opening that dialog. These are in-sentence abbreviations, not
  copy-time suffixes (a suffix of "rdv" would read "On se voit demain
  rdv", which is wrong), so they're deliberately separate from the
  Casual sign-off picker's `tkt`/`dsl`/`a+`. **Shift-click** a chip
  (v1.66) to insert the full form instead — `s'il te plaît`,
  `rendez-vous`, `c'est-à-dire`, `beaucoup`, `parce que`, `pourquoi` —
  read from the same catalogue as French slang…; a grey "Shift: full
  form" hint sits at the end of the strip, and while the pointer is on a
  chip (v1.73) it names that chip instead — `stp (please)`,
  `rdv (appointment)`, `cad (that is)`, `bcp (a lot)`, `pcq (because)`,
  `pk (why)` — then reverts. It is a label only: never inserted, never
  copied. Both forms refuse while the direction is forced to English →
  French.
- A **Phrasebook** button beside French slang…: a second, free-form local
  reference — your own source → note pairs, added as you go, **Insert**ed
  into the message at the caret or **Delete**d. Capped at 30 entries (80
  characters each way); a duplicate phrase is refused rather than added
  twice. The working list is ephemeral by design (cleared on Clear) and
  never sent to the model, but it can optionally be named and saved —
  **Save as…**/**Update**/**Load**/**Delete book**, up to 8 books — so a
  phrasebook you use often (e.g. a guild's callouts) survives Clear and a
  restart in `plume_config.json`, still never sent to the model.
- **Copy source** and **Situation presets** (Close friend, Formal work
  email, Neighbour, Appointment, Dating/chat) for faster back-and-forth,
  plus up to 12 of your own **saved situations** (Save…/Delete beside the
  menu) for a shortcut the built-in list doesn't cover, e.g. "Guild raid
  chat" or "School gate".
- **Open file…** imports a `.txt`, `.md`, or (when `python-docx` is
  installed, v1.97) `.docx` file (up to 2 MiB; UTF-8 or UTF-16 for plain
  text/Markdown, and bounded document-order paragraphs and tables for Word)
  straight into the input box, asking before it replaces anything already
  there. Three more crash-safe ways in, none of them native Explorer
  drag-and-drop: `--import "path"` on the command line, an optional "Send to
  Plume" entry in Explorer's right-click menu (off by default, in Settings),
  and pasting a clipboard value that is itself a `.txt`/`.md`/`.docx` file
  path, which offers to open the file rather than inserting the path as text.
  Native Explorer drag-and-drop remains out of scope for this app's Tcl/Tk
  build (see `ROADMAP.md`'s v1.18/v1.28/v1.32 entries). Without
  `python-docx`, `.docx` import and export show a clear install message and
  the file dialogs stay unchanged. **Export…** writes the working result as a
  Markdown study sheet or (when `python-docx` is available, v1.97) a Word
  (`.docx`) document with headings, alternatives, and inline word-diff runs.
- Optional local history with favourites — including a one-click
  **☆ Favourite** on the main panel — per-entry **Copy** / **Reopen** /
  **Delete**, a **search box** (source text, translation and situation),
  "clear history" preserving favourited entries, and **Export
  favourites** to an Anki TSV deck, a tagged HTML-safe Anki `.txt`
  deck (v1.76), a Markdown study sheet (with direction and notes), or (when
  `python-docx` is available, v2.00) a Word (`.docx`) study book. The
  Phrasebook has its own **Export…** (TSV or Markdown). **Export
  visible** (v1.62) exports whatever the current search/favourites
  filter is showing instead, using the same two formats. **Export
  meaning checks** (v1.66, on its own second row of buttons) writes just
  your favourites' alternative translations and their English meaning
  checks — a two-column Anki TSV (front, back) or a Markdown list, with
  no main translation, source phrase or situation — and ignores the
  search box, so a filter can't quietly shrink a study deck. Markdown
  exports (v1.69) escape your phrases and the translations, so a pasted
  `#`, `*`, `[link](…)` or `<tag>` shows as the text you typed instead of
  becoming a heading, link or HTML (ordinary text is unchanged; the Anki
  TSV is untouched). Every export file is written atomically — a failed
  save leaves any existing file as it was.
- Optional ElevenLabs **Speak** buttons for pronunciation help, with a
  **Stop** button and a speech-rate menu — **Normal / 0.8× / 0.75×**,
  persisted across restarts — instead of a plain Slow toggle (a slower,
  lower-pitched playback rate — not studio-quality time-stretching, but
  a genuine aid for catching liaisons and elisions). Picking a slower
  rate says so on the status bar (v1.72: "Slower playback also lowers
  the voice's pitch."), until you type or choose Normal; a translation,
  correction, retry or replay already showing there keeps its line
  (v1.73), and the rate is saved either way. **Speak source**
  sits beside **Copy source** so you can hear the *other* person's
  original French at your chosen rate without copying it into the input
  or swapping direction. The last eight clips are kept **in memory
  only** (v1.64), so pressing Speak again or switching rate replays the
  same audio without a second ElevenLabs call; Clear, Reopen from
  History and closing the window discard them.
- **Correct English** (Ctrl+Shift+Enter) fixes spelling, grammar and
  necessary punctuation in a quickly-typed English draft — never
  paraphrasing, translating or changing register — then automatically
  translates the corrected text into French, so typos are never
  faithfully carried into the French output.
- Optional **sign-in autostart** and a **system tray icon** (needs
  `pystray` and `Pillow`): launch quietly at Windows sign-in, start
  minimised, and close-to-tray instead of quitting — a conversation
  helper that doesn't need to be relaunched and re-parked every session.
  The tray menu's **Show and paste clipboard** brings the window back
  and pastes what's on the clipboard in one click — it never translates
  automatically. While the window is minimised to the tray, a finished
  translation shows a plain "Translation ready." (or "…failed.") balloon
  — never the source text — so a request doesn't finish silently out of
  sight.
- Optional **restore hotkey** (Windows only, off by default in
  Settings): Ctrl+Shift+P brings a buried window back — deiconify, lift,
  focus — without pasting or translating anything. Runs on its own
  message-only window, never a subclass of the main Tk window, so it
  cannot crash the interpreter the way a foreign message on the main
  window once did (see ROADMAP v1.18/v1.50). If the chord is already
  claimed by another application, the checkbox turns itself back off
  with a one-line explanation rather than silently doing nothing.
- **Keyboard shortcuts** (v1.78): **F1** or **Ctrl+/** lists them. A tray
  item "Quick translate clipboard" and an opt-in Settings checkbox (quiet
  Quick translate while Plume is hidden) go with it.
- **Quick translate** (v1.60): **Ctrl+Shift+T** always works while Plume
  is focused — no Settings needed. An opt-in system-wide chord (same
  checkbox area, off by default) works from anywhere: it pastes the
  clipboard as the new source, runs the current Mode's translation, and
  copies the accepted result — one chord instead of switch-paste-
  translate-copy. Skips a file path (offers to open it, like Paste,
  rather than translating the path text) and never auto-copies a result
  for a message you've since typed past. If the source box holds an
  unsent draft (anything other than the clipboard text or the message
  you just translated) it asks before replacing it (v1.68), and answering
  No keeps the draft. The copy also stands down — leaving whatever you
  copied meanwhile alone — if the clipboard, the direction or Situation
  changed while the request ran, saying so in the status bar. Quick
  translating an incoming French message (v1.63) does not copy the
  English: it arms **Reply to this** instead (English → French pinned,
  the turn remembered, the source cleared, status "Ready to reply."), so
  the clipboard still holds what you copied. The copied result is always
  the bare translation: finishing touches start from None on every new
  result (v1.71), so one picked earlier cannot ride along. Uses its own isolated
  message-only window, the identical safe mechanism the restore hotkey
  already used, extended to support a second independent chord.
- **Conversation presets:** save the toolbar's direction, French form,
  Me/You gender agreement, situation and tones as a named preset (a
  "Presets…" menu plus Save/Delete beside the toolbar's You control) —
  switch between a few regular conversations in one click. A save is
  refused outright (with an explanation) on a duplicate name or past the
  12-preset cap, rather than silently discarding anything.
- **Register tones:** up to three background tones (Warm, Terse,
  Playful, Precise, Courteous, Direct, Reassuring) beneath Situation,
  the same non-authoritative background context, never overriding the
  source text's own meaning. Conflicting tones (e.g. Terse + Playful)
  resolve automatically, keeping whichever one you just chose.
- **Writing profile** (Mode / Strength / Role), beneath Tones: an
  optional second layer on top of presets. Strength (Source-led / Light /
  Balanced) and Role (General / Friend / Colleague / Customer) add a
  background register/relationship hint only once Strength is raised
  above Source-led — never assuming an identity or authority the source
  text doesn't establish. Mode (Translate / Correct English then
  translate) changes which pipeline Translate/Ctrl+Enter runs, but only
  on an explicit click — selecting a Mode, or applying a preset that
  restores one, never itself starts a request. Saved on conversation
  presets alongside direction, form, tones and situation.
- **Remember tones and profile**, beneath Writing profile: a one-click
  way to make your current Tones and Mode/Strength/Role the defaults a
  future launch starts with, instead of resetting to None/Translate/
  Source-led/General every time. Applying a conversation preset still
  overrides these menus without changing what Remember last saved.
- **Export** the current result to a Markdown study sheet (source,
  situation, all alternatives, a diff view), **Export diff…** for a
  standalone textual source/translation comparison, and **Copy as HTML**
  (Windows) for pasting formatted text into email or documents — all
  next to Favourite on the primary card. The study sheet escapes its
  text the same way as the History exports (v1.69), and both files are
  written atomically. All three (plus Favourite) use
  the exact text that produced the on-screen result, even if you've since
  edited the input box.
- The input pane shows a reading-time estimate alongside the character
  and word count, and the **translation result** shows the same estimate
  under the main card, always describing what Copy main translation
  would actually copy.
- **Copy five** and **Copy five as HTML**, above the alternatives list:
  numbered plain text of the five alternative translations only — no
  meaning checks, no finishing touch.
- **Copy all**, beside Copy five: the whole translation package in one
  clipboard write (plain text and, on Windows, HTML) — source, situation,
  language line, the main translation and all five alternatives with
  their meaning checks — for pasting the full exchange into an email,
  note or document in one click instead of copying each piece separately.
- Optional **French punctuation on copy** (Settings, off by default):
  when the working result is French, Copy main translation/Copy five/
  Copy as HTML/Copy all apply narrow no-break spaces before `; : ! ?`, turn
  `"..."` into `…`, and turn short "straight-quoted phrases" into
  guillemets. Copy-time only — the on-screen result, the exported study
  sheet/diff and Speak are never affected.
- **Lowercase translations** checkbox under the alternatives: lowercases
  the displayed and copied translation text (accents kept, `ß` never
  expanded to `ss`), off by default and remembered across restarts.
  Display/chat copies only — Export, Export diff, Favourite, History
  and "Use as input" always keep the original casing.

Keyboard and mouse highlights:

- **Ctrl+Enter** — translate the current input.
- **Ctrl+Shift+Enter** — correct the input's English, then translate it
  (disabled for a fixed French → English direction).
- **Paste** / **Clear** buttons, plus per-row **Use this**, **Copy** and
  **Speak**. **Undo Clear** (or Ctrl+Shift+Z) reverses the last Clear —
  input, result, phrasebook and reply-thread all come back — one level,
  in memory only, so a mis-click doesn't cost a re-typed message or
  another backend call.
- Use **Swap** to reverse a fixed direction before translating if
  auto-detection guesses wrong.
- **Reply** copies the main translation, swaps direction and clears the
  input in one click, ready for the incoming message — the previous
  result stays visible for reference. Situation is left untouched, since
  it describes the scene, not the last message. Reply also remembers
  that turn as background context ("Thread on") so a short incoming
  reply like "Oui, vers 19h" resolves against what was just discussed —
  one pair, in memory only, never persisted, ended by Clear or the **End thread** button
  (Use as input leaves it alone), and never able to override what the new
  source text says. **Ctrl+Shift+R** presses Reply; History has
  **Reopen and reply**.
- After translating an incoming French message, the same button becomes
  **"Reply to this"**: it does not copy the English onto the clipboard
  (you are not sending English), pins direction to English → French even
  from Auto-detect (so a short English draft can't bounce back into
  French), and still remembers the turn for "Thread on". Situation is
  never touched either way. Since v1.73 it also quotes the French you
  are answering — "In reply to: Tu es disponible demain soir ?", one
  line, trimmed to 80 characters — in the place of the grey caption
  under the buttons, because the box itself is now empty. The quote
  stays inside the window (never the title bar, the status bar, an
  advisory or Situation) and goes when your answer is translated, on
  Clear, Reopen, "Use as input" or an ordinary Reply; Undo Clear brings
  it back with the thread.
- Reply and "Reply to this" only clear the source box when it still holds
  the text you just translated (v1.63). If you have already started your
  answer, or pasted their next message, that text is kept and the caret
  moves to its end.
- Open **History** to revisit, favourite, copy, delete or reopen saved local
  translations when history is enabled.

---

## Chat capture (ESO)

Capture chat reads a message from the Elder Scrolls Online chat window with
Tesseract OCR, translates it French → English and, if you ask, suggests ten
ready-to-send French replies. It is manual by default (nothing watches the
screen unless you switch **Watch** on for the current session).

**Install Tesseract (with French data).** Plume does not ship Tesseract.
Install the Windows build from UB Mannheim (search for "Tesseract at UB
Mannheim"), and on the language page of its installer **tick French**
(`fra`). The default location is `C:\Program Files\Tesseract-OCR\tesseract.exe`;
if you installed elsewhere, set **Tesseract path** in Settings. Plume checks
the path and the French data before the first capture and says what is
missing. Pillow (`pip install pillow`) is also needed when running from
source.

**Buttons.** In the Translation panel's heading:

- **Capture chat**: Plume steps aside, takes one still picture of the whole
  screen and shows it dimmed, so chat cannot scroll or fade while you drag a
  box around the message. Enter reuses the last area; Esc or a right-click
  cancels (so does two minutes of inactivity). This is always available
  whenever you want to draw a new capture area.
- **Same area**: grabs the remembered area straight away, from a fresh still.
- **Watch** / **Stop watch**: optional per-session background monitor that
  checks the remembered chat area at a configurable interval (**10 seconds**
  to **10 minutes**, defaulting to **10 seconds** in Settings) and triggers
  the quiet auto-reply banner whenever a *new* French message arrives. Watch
  always starts **off** when Plume opens so it never spends tokens
  unexpectedly, skips OCR when the text mask has not changed (ignoring camera
  movement behind ESO's transparent chat box), deduplicates lines already on
  screen, ignores unsent `Say:` input-bar lines and your own replies/name,
  and can be switched off at any time from the heading button or tray menu.
  **Safety fuse (v1.88):** Watch stops itself after **20 replies** in a
  session or **30 minutes** with no new message (both adjustable in Settings,
  `0` = off), says why, and the status line shows a live counter such as
  "Watch: 4 replies this session". Optional extras, all off by default: a soft
  chime on a new message, and a global hotkey to toggle Watch (blank until you
  pick a `Ctrl+Shift+` letter; never P, R, T, Z or the Capture chord O).
  **Zone chat and garbled OCR (v1.91):** zone lines such as `[Name] zone: ...`
  are read as labelled messages (misreads like `once:` or a `|` bracket
  included), so ignoring your own name works there too. Before alerting,
  Watch drops OCR fragments and garbled lines (too short, symbols, mixed
  scripts, low Tesseract confidence, chat-window text, adverts) and needs
  real French evidence, not a lone "le" or a stray accent. **Chat colours
  read** in Settings: say, zone and French zone (`/frzone`, v2.02) text is pale and always
  read; **Gold links** optionally adds gold link text and **Group** (v2.02,
  provisional) light-blue group text. **Debug: log Watch decisions**
  (off by default) keeps a local `plume_watch_debug.log` beside the config
  file; it can contain chat text, so do not share it.
- **Quick-reply banner (v1.88):** hover to pause the countdown (it resumes
  about 2 seconds after the pointer leaves); it never takes focus. **Banner
  corner** in Settings: Bottom-right (default), Top-right, Top-centre or
  Bottom-centre, kept inside the work area of the monitor holding your chat.
- **Conversation flow (v1.89):** the banner offers **three reply choices**
  from the same single Claude call, labelled by style (for example
  Friendly / Brief / Busy; the first follows your reply tone). Choice 1 is
  copied as before; the small **1**, **2**, **3** buttons (or a click on a
  reply) copy another without taking focus from the game. When the message
  uses chat shorthand, one discreet line explains it, such as
  "tkt = t'inquiète (don't worry)": a built-in dictionary first, Claude only
  for anything else. **+ Phrasebook** (banner and replies window) saves the
  message and the chosen reply with their English meanings to the working
  Phrasebook, ready for its TSV/Anki export. Plume also keeps a short-term
  **thread memory** (the last 6 lines: their messages and the replies you
  copied or picked) and sends it along so answers to "Et toi ?" make sense
  and replies do not repeat. It lives in memory only and is cleared on exit,
  when Watch starts, by **New conversation** (banner and replies window) and
  after 10 idle minutes (Settings: **Remember recent chat**, **Forget
  after**).
- **Quick compose (v1.90):** pick a `Ctrl+Shift+` letter under **Quick compose
  hotkey** in Settings (blank = off; never O, P, R, T, Z, the Capture chord or
  the Watch chord), or use **Quick compose** in the tray menu. A small bar
  opens in the banner corner: type English, press **Enter**, and Plume copies
  natural ESO French (your reply tone and style, ASCII emoticons, at most 350
  characters, recent chat as context when thread memory is on), then closes
  the bar and returns focus to the window you were in. **Esc** cancels. A
  banner confirms with the French and its English check. It uses Claude (key
  and privacy notice needed); if that is missing or fails, a notice appears
  and the clipboard is not changed.
- **‘Say’ OCR & copy-time chat reply finishing touches (v2.01):** dark-outline
  halo filtering in the OCR colour key suppresses bright 3D scenery behind
  ESO's semi-transparent chat box, and deterministic post-OCR normalisation
  fixes common ESO ‘Say’ character slips (`bonjour |` → `bonjour !`, broken
  French elision apostrophes, NFC diacritics, and `says`/`dit` sender
  boundaries). `QuickReplyBanner` frames ‘Say’ messages clearly and keeps
  every reply strictly **one-click copy to clipboard** (retry-hardened; Plume
  never injects keystrokes into ESO). Two opt-in Settings switches under Chat
  capture — **Lowercase ESO chat replies (copy-time only)**
  (`capture_reply_lowercase`) and **Auto-append chat reply emoticon**
  (`capture_reply_emoticon`, e.g. `None`, `:)`, `:p`, `xD`, `o/`, `^_^`) — plus
  matching session-only pills on **Quick compose** apply strictly at copy time
  to ESO chat replies (never to main-window translations or LLM prompts),
  preserving `@Sender` and ASCII emoticon casing (for example,
  `c'est sympa de te revoir ici. xD`), avoiding duplicate trailing emoticons,
  and respecting ESO's 350-character limit.
- **+ Phrasebook (v1.90)** now saves straight into a saved book (default
  **ESO chat**, name set in Settings, created if missing), so entries survive
  Clear and exit. Phrasebook entries may be up to 350 characters.
- **Raw OCR ▸** (after a capture): what Tesseract read, with any changed or
  dropped words highlighted.
- **Suggest replies** (below the translation, a green button that Tab and
  Enter or Space also reach): ten short, clearly different French replies,
  each with its English meaning, a **Copy** button (French only) and an
  **Edit** button that puts the reply in the input box for the normal
  English → French check. **Quick pick:** one reply is always selected; Up and
  Down move, 1-9 and 0 (reply 10) jump, **Ctrl+C** copies the selected
  French only, Enter edits, Esc closes. Pick a tone (friendly, brief, helpful, polite
  decline, humorous) to reshape them. Replies use plain ASCII text emoticons
  (`:)`, `:p`, `xD`, `;)`) rather than Unicode emoji (which ESO renders as
  blank boxes), and are held to ESO's chat limit
  of about 350 characters and trimmed to whole words, with a warning, if
  longer. A Settings option runs this automatically after every capture
  (off by default).

**Optional hotkey & quiet auto-reply.** Settings can turn on a system-wide
chord, off by default, **Ctrl+Shift+O** unless you choose another Ctrl+Shift
letter. Two further opt-in Settings switches make in-game replies hands-free:

- **Capture hotkey reuses the remembered area straight away:** pressing the
  chord grabs the remembered chat box immediately (falling back to the
  selection overlay only when no area is saved yet).
- **Quiet auto-reply:** keeps Plume in the background (without stealing focus
  from ESO in Windowed Fullscreen or Windowed mode), checks locally whether
  the captured text looks like French, asks Claude for a concise English
  meaning plus three ready-to-send French replies (the first in your
  **Default reply tone**, all following your optional **General reply
  style**), copies the first to the clipboard, and shows a non-focus-stealing on-screen banner for 10 seconds
  (configurable 3–30 s) with a **10 replies** button if you want alternatives.
  Non-French lines show a brief notice and leave your clipboard untouched.

**Clean-up pass.** After reading, Plume can ask **Claude** to fix obvious OCR
misreads (a wrong letter or accent, a broken apostrophe, a stray symbol). It
always uses Claude, even when Ollama is the selected translator; with no
Claude key it is skipped, with a note in the Raw OCR panel, and the Tesseract
text is translated as read. It will never paraphrase, translate, complete
or reword anything, add or drop a negation (ne, pas, plus, jamais, rien) or
a number, change a sender name, or add lines; if the answer does that, it is
refused and the reading is used as it was.

**What is kept.** Nothing is saved: the still, the crop and the reading live
in memory and are dropped when the capture ends or you Clear. Only if you
turn on the debug option in Settings is each captured crop kept, under
`%LOCALAPPDATA%\Plume\notes\ocr_samples\captures`. Suggested replies are never
stored, and the remembered area is just four numbers in your config. The
thread memory (v1.89) is never written anywhere: it is in memory only and
goes when Plume closes.

---

## Backends

### Claude (cloud)

Uses the Messages endpoint at `https://api.anthropic.com/v1/messages` with the
`x-api-key`, `anthropic-version` and `content-type` headers. The default model
is `claude-sonnet-4-6`; you can change it in Settings (for example to
`claude-sonnet-5`). The key is read from the config file if you deliberately
enter it, otherwise from the `ANTHROPIC_API_KEY` environment variable.

Transient failures (rate limiting, a temporary 502/503/504, or a dropped
connection) are retried automatically with a short exponential backoff
before Plume shows an error — no action needed, and nothing is retried
for a rejected key, a missing model, or a certificate/TLS failure, and a
reply marked `x-should-retry: false` (v1.70) is not retried either. The
status bar shows retry progress ("Retrying (2 of 4)…") so a 429 doesn't
look like a hang; ElevenLabs Speak retries the same way ("Retrying speech
(2 of 4)…"). Clear, closing the window, or starting a new translation
stops an abandoned request from retrying or being delivered late. Speak
has its own cancel (v1.65): Clear, Reopen from History, closing the
window, or a newer Speak wakes a Speak that is waiting to retry, while a
translation starting never cancels a Speak (or the reverse).

Optional: **"If Claude is unavailable, retry once with Gemini"** (v2.04,
Settings, off by default) and **"If Claude is unavailable, retry once with
local Ollama"** (Settings, off by default) try the configured fallback a
single time after Claude exhausts its retries — never the other way round.
A short advisory says so on the result when it happens.

Optional: **"Stream main translation as it arrives (opt-in)"** (v1.98,
Settings, off by default) streams Claude (SSE), Gemini (SSE, v2.04) and
Ollama (NDJSON) main translations over standard-library `urllib`, showing a
live preview of the main translation while keeping strict final JSON
validation on delivery and allowing fast mid-generation cancellation via
**Cancel** / **Esc** (v1.99, keeping your draft intact) or **Clear**.

### Gemini (cloud, v2.04)

Uses Google's Gemini REST endpoint at
`https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent`
(or `:streamGenerateContent?alt=sse` when streaming is enabled), passing the
API key strictly in the `x-goog-api-key` header. The default model is
`gemini-2.5-flash` and can be changed in Settings. The key is read from the
config file if entered, otherwise from `GEMINI_API_KEY` (or `GOOGLE_API_KEY`).
Gemini can be selected directly from the toolbar or Settings, or enabled as an
opt-in one-shot fallback when Claude is unavailable.

### Ollama (local, privacy-first)

Talks to `http://localhost:11434` using `/api/chat` with `format: "json"`
(`stream: false` by default, or `stream: true` when opt-in streaming is
enabled). The Settings **Detect** button lists locally installed models
via `/api/tags`.

> **Note on local quality.** Local models vary a lot in French quality and in
> reliable JSON compliance. Plume validates strictly: if a local result fails
> validation it shows a retryable error rather than displaying fewer than five
> options or made-up fields. A capable multilingual model is recommended.

---

## Privacy

- **Claude** processes text in the cloud: what you submit is sent to Anthropic.
- **Gemini** processes text in the cloud: what you submit is sent to Google (with its own separate privacy acknowledgement).
- **Ollama** keeps everything on this machine, subject to your own Ollama setup.
- **ElevenLabs Speak** sends only the selected text to ElevenLabs when you use
  a Speak button and have configured an ElevenLabs key. Replaying a clip you
  have already heard sends nothing: the last eight are held in memory (never
  written to the history or config files) until you Clear, reopen a history
  entry or close Plume.
- API keys are stored only if you deliberately enter them; otherwise Plume
  prefers `ANTHROPIC_API_KEY` for Claude and `GEMINI_API_KEY` (or
  `GOOGLE_API_KEY`) for Gemini. Settings shows stored keys **masked**.
- Plume does **not** log source messages, translated messages, headers or keys.
- **Thread memory** (v1.89, on by default, Settings switch): the last few chat
  lines are sent to Claude again as context for reply suggestions, only after
  the Claude privacy notice is accepted. They are held in memory only, never
  written to the config or history files, and are cleared on exit, when Watch
  starts, by New conversation and after the idle gap.
- Local history is **off** by default. When enabled, it is stored only on this
  device in `plume_history.json`.
- The status line, window title and error messages never contain your phrase.

---

## Configuration

Settings are saved to `%LOCALAPPDATA%\Plume\plume_config.json` (generated from
defaults on first save), whether Plume runs **from source** or as the **frozen
executable**. See `plume_config.example.json` for the shape. Do **not** commit or
share your live file — it may contain an API key.

- Before v2.11, source runs kept `plume_config.json` and `plume_history.json`
  beside `plume.py`. The first start from source moves them across. A file
  already in the new folder is never replaced: the old one then stays where it
  is, and you can delete it once you no longer need it.
- Both copies share these files, so only one runs at a time. Starting the other
  shows the window that is already open.
- To try something without touching your real settings, set `PLUME_CONFIG_DIR`
  to another folder before you start Plume.

Saving is atomic (temp file → flush → replace). If an existing file is damaged,
an automatic save will **refuse to overwrite it**; use the Settings window's
recovery prompt to replace it deliberately.

Settings also controls placeholder protection (including the Keep as-is
term list), local history, maximum message length, optional ElevenLabs voice
configuration, whether Plume stays on top of other windows, and secret-free
**Export profile… / Import profile…** backup and restore (v2.00; v2.03 adds
a **Merge** vs **Replace** import preview dialogue with a full scrollable
skipped-duplicate list, keeping omitted or empty collections untouched in
Replace mode and always excluding API keys, privacy notices, local paths and
capture regions). An **About** panel at
the top of Settings shows the app name, current version and the copyright
notice.

---

## Building a Windows executable (optional)

```powershell
pip install pyinstaller pystray pillow python-docx
pyinstaller plume.spec
```

This produces `dist\Plume.exe`, bundling the CustomTkinter assets, `pystray`/Pillow
for tray support, `python-docx` (with its Word templates for `.docx` import and
export, v1.97), and both icons (`icon/icon-96.ico` as the Windows application icon;
`icon/icon-96.png` alongside for shortcuts / tray). Confirm on a real Windows
profile that configuration is written to `%LOCALAPPDATA%\Plume`.

---

## Tests

The deterministic logic (config safety, placeholder round trips, prompt
construction, the full response contract, privacy of diagnostics and the
stale-request guard) is covered by unit tests that run headless:

```powershell
python -m unittest discover -s tests -v
```

---

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| "No Claude API key is set" | Enter a key in Settings, or set `ANTHROPIC_API_KEY`. |
| "The Claude API rejected the request" | Wrong or expired key — check Settings. |
| "The requested model was not found" | Fix the model name in Settings. |
| "Could not reach Ollama … Is it running?" | Start the Ollama app; try **Detect**. |
| "No ElevenLabs API key is set" | Add an ElevenLabs key in Settings before using **Speak**. |
| "did not contain exactly five alternatives" | A model slip — press Translate again, or switch backend. |
| Result shows "Generated for an earlier message" | You edited the input while a translation was in flight; the result is kept but flagged. |

---

## Version-1 limitations (deliberately deferred)

- No speech input, messaging-service integration or live voice agent.
- No cloud sync; local history remains device-only and opt-in.
- French ↔ English only; other language pairs come later.
- Only *Neutral international French*; regional presets (France, Belgium,
  Quebec) come after native-speaker review.
- No dictionary-style word-by-word analysis — Plume is for fast conversation.

---

## Roadmap, contributing & licence

- Product roadmap: [`ROADMAP.md`](ROADMAP.md)
- How we test and open PRs: [`CONTRIBUTING.md`](CONTRIBUTING.md)
- Agent / steward notes: [`AGENTS.md`](AGENTS.md)
- Licence terms: [`LICENSE`](LICENSE)
- Copyright notice: [`COPYRIGHT`](COPYRIGHT)

---

*Plume — “feather” / “quill”. Built to help you chat, not to lecture you.*

---

## Copyright

Copyright (c) 2026 Mark Hawksworth. All rights reserved.

Plume may not be copied, modified, redistributed or used as the basis of
another product without Mark Hawksworth's express written permission.
See [`LICENSE`](LICENSE) and [`COPYRIGHT`](COPYRIGHT). Canonical repository:
https://github.com/hawkers63/Plume
