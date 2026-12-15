# CLAUDE.md

@AGENTS.md

## Claude-only notes

Shared rules, stack, commands, and the session protocol live in `AGENTS.md`.
This file exists so Claude Code always loads that canonical file, including
in sessions that do not read `AGENTS.md` on their own.

- At the start of a session, read `docs/SESSION_HANDOFF.md` (newest entry
  first) and continue from there.
- Use `/memory` if you need to inspect or tidy Claude auto memory. Do not
  treat auto memory as the shared project record; other tools cannot see it.
- Keep this file short. Grok Build CLI also loads `CLAUDE.md` alongside
  `AGENTS.md`, so repeating the canonical rules here would load them twice
  in Grok.
