# BubuBook Assumptions

One line per assumption. Written by the orchestrator before kickoff; the kickoff
step has not run (see `docs/STOPPED.md`), so the DECISIONS.md defaults are not
listed here yet.

- The project folder was not a git repository, so the orchestrator ran `git init` and committed the docs as the starting point.
- Design reference: the zip was found in `docs/` and extracted to `docs/design-reference/`; `app.js` inside it was read, never executed.
- Mascot artwork: the Bubu WebP files in the design reference replace the "placeholder SVGs" default of DECISIONS.md item 6.
- Mood artwork: the design has no "sedih" image; until the PRD says otherwise, "sedih" renders `bubu-lapar.webp`.
- Fonts: the prototype loads Plus Jakarta Sans from Google Fonts; the app should bundle it locally or use the system fallback, since the build must not need network access.
- No PRD screen mapping was possible in `docs/DESIGN_NOTES.md` because `docs/PRD.md` is missing.
