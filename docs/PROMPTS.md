# BubuBook: Claude Code Prompts

Prompts for building BubuBook with Claude Code. They assume `PRD.md`, `BUBUBOOK_BUILD.md`, and `DECISIONS.md` are in the repo root.

Two ways to use this file:
1. **Manual**: copy one prompt at a time into Claude Code, replacing `{{N}}` with the phase number (0 to 7).
2. **Unattended**: run `./run_all.sh`. The script reads the blocks between the `BEGIN` and `END` markers below, so keep the markers intact.

These prompts are written for unattended runs: Claude Code never waits for an answer. Decisions come from `DECISIONS.md`, and every assumption is logged in `docs/ASSUMPTIONS.md`.

## 1. Kickoff (once, before Phase 0)

<!-- BEGIN kickoff -->
Read PRD.md, BUBUBOOK_BUILD.md, and DECISIONS.md in full.
PRD.md defines product behavior and wins on any conflict.
BUBUBOOK_BUILD.md defines the stack, data model, and phases.
DECISIONS.md holds the owner's answers to the open decisions.

Nobody is available to answer questions. Do not ask any. Do not write application code in this step.

Create docs/KICKOFF.md containing:
1. A short summary of the product in your own words.
2. Every ambiguity or contradiction you found between the files, and how you will resolve each one (the PRD wins).
3. The open decisions that DECISIONS.md leaves blank, and the safest default you will use for each.

Also create docs/ASSUMPTIONS.md with a heading and one line per assumption from point 3.

Commit both files with the message "docs: kickoff notes". Do not push.
<!-- END kickoff -->

## 2. Build a phase

<!-- BEGIN phase -->
Execute Phase {{N}} from BUBUBOOK_BUILD.md, and only that phase.

First read PRD.md, BUBUBOOK_BUILD.md, DECISIONS.md, docs/KICKOFF.md, docs/ASSUMPTIONS.md, and CLAUDE.md if it exists. You are on git branch phase-{{N}}, which already contains all earlier phases.

Nobody is available to answer questions. Do not ask any and do not stop to wait. When something is undecided, follow DECISIONS.md; if it is silent, take the safest reversible default and append one line to docs/ASSUMPTIONS.md describing it.

Rules:
- Follow the working rules and non-negotiable principles in the build spec.
- Write tests alongside the code.
- UI copy in Bahasa Indonesia; code, comments, and commits in English.
- Never invent statement formats, channel URLs or handles, or any content under Coach Ferra Trisiana's name.
- If DECISIONS.md does not name a license, do not add a LICENSE file.
- Do not read, print, or commit anything from data/ or samples/ beyond what a parser needs at runtime.
- Install dependencies only inside this project. Do not change global system configuration.
- Do not push, merge, rebase, or switch branches.
- Maintain scripts/verify.sh. It must run every lint and test command that exists so far (backend and frontend) and exit non-zero on any failure. Create it in Phase 0 and keep it current in later phases. It must not need network access or Docker.
- If a required tool is missing on this machine (for example Docker in Phase 7), do everything else, skip only the step that needs it, and record that in the report.

Before finishing, run scripts/verify.sh and fix what fails.

Write docs/reports/phase-{{N}}.md containing: what was built, each acceptance check from the spec with PASS or FAIL, a summary of the verify output, and anything skipped or uncertain.

Commit your work with conventional commit messages.
<!-- END phase -->

## 3. Review a phase

<!-- BEGIN review -->
You are a strict reviewer who did not write this code. Review Phase {{N}} of BubuBook on the current branch against PRD.md and BUBUBOOK_BUILD.md.

Look at the changes since the previous phase (git log and git diff against the parent of this branch) and at docs/reports/phase-{{N}}.md.

Check:
- every acceptance item for Phase {{N}}, verified by running the checks yourself, not by trusting the report;
- behavior that contradicts the PRD;
- missing or weak tests;
- anything that sends user data outside the machine, or logs raw statement contents;
- invented statement formats, channel URLs, or content attributed to Coach Ferra Trisiana;
- SQL or features that would break on PostgreSQL;
- money math: integer rupiah, split rounding, the 100% allocation rule.

Do not change any source code. Write docs/reviews/phase-{{N}}.md with findings grouped as CRITICAL, HIGH, MEDIUM, LOW, each with file, line, and a concrete suggested fix. End the file with one line: "VERDICT: PASS" if there are no CRITICAL or HIGH findings, otherwise "VERDICT: FIX".

Commit only that file with the message "docs: review phase {{N}}". Do not push.
<!-- END review -->

## 4. Fix review findings

<!-- BEGIN fix -->
Read docs/reviews/phase-{{N}}.md.

Fix every CRITICAL and HIGH finding. Fix MEDIUM findings only when the fix is small and safe. Leave LOW findings alone. Add or update tests for each fix. Stay within the scope of Phase {{N}}; do not start the next phase.

Nobody is available to answer questions. Do not ask any. Log any assumption in docs/ASSUMPTIONS.md.

Run scripts/verify.sh until it passes.

Append a section "Fixes applied" to docs/reviews/phase-{{N}}.md listing each finding with FIXED or DEFERRED and a reason for every deferral.

Commit with conventional commit messages. Do not push, merge, or switch branches.
<!-- END fix -->

## 5. Repair a failing verify run

<!-- BEGIN repair -->
scripts/verify.sh is failing on branch phase-{{N}}. The end of its output is below.

Find the root cause and fix it. Do not delete, skip, or weaken tests to make them pass. Do not start the next phase. Run scripts/verify.sh until it passes, then commit with a conventional commit message. Do not push.

Verify output:
{{VERIFY_LOG}}
<!-- END repair -->
