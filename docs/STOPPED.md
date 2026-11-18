# Run stopped before kickoff

**Reason:** `docs/PRD.md` and `docs/BUBUBOOK_BUILD.md` do not exist.

The `docs/` folder contained only `DECISIONS.md`, `PROMPTS.md`, `run_all.sh`, and
the design zip. The two spec files are not in the repo root, not inside the zip,
and not in Downloads, Documents, Desktop, or elsewhere under the user profile
(searched by file name).

## Why this is a hard stop

- The kickoff prompt starts with "Read PRD.md, BUBUBOOK_BUILD.md, and DECISIONS.md in full".
- Every phase prompt is "Execute Phase N from BUBUBOOK_BUILD.md". The phases, the
  stack, the data model, and the acceptance checks are defined only in that file.
- Every review prompt checks the work against those two files.

Building anyway would mean inventing the product behavior, the data model, and
all eight phases, then reviewing the result against the invented spec. The
output would look finished but would not be the product that was specified, and
nobody was available to confirm a guess.

## What was done

- Design zip extracted to `docs/design-reference/` (zip kept, nothing executed).
- `docs/DESIGN_NOTES.md` written (screens, palette, typography, spacing,
  components, Bubu artwork). The PRD screen mapping column is left as TBD.
- `docs/ASSUMPTIONS.md` started.
- `git init` and one commit of the docs on the default branch.

## What was not done

- Kickoff (`docs/KICKOFF.md`) was not written.
- No phase branch, no application code, no `scripts/verify.sh`, no reviews, no tags.

## To resume

1. Put `PRD.md` and `BUBUBOOK_BUILD.md` in `docs/`.
2. Re-run the orchestrator prompt. It can skip the extraction, but should fill
   the "PRD screen" column in `docs/DESIGN_NOTES.md` before the kickoff.
