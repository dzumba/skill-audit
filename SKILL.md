---
name: skill-audit
description: >-
  Audit Claude Code skills (SKILL.md files) across three dimensions —
  visibility/invocation safety, deterministic-vs-AI step boundaries, and
  composability — then propose concrete rewrites with a changelog. Use this
  whenever the user wants to audit, review, lint, harden, or clean up their
  skills: phrasings like "audit my skills", "review my SKILL.md", "are my
  skills set up right", "which of my skills should be locked down", "find
  steps I could turn into scripts", "any duplicated logic across my skills",
  or when they paste a SKILL.md and ask what to fix. Trigger even if they only
  say "look over my skills" without naming this audit. Proposes changes by
  default and does NOT edit files unless the user explicitly asks.
---

# skill-audit

Review one skill or a whole `~/.claude/skills/` library and produce an
honest, evidence-based audit across three dimensions, followed by concrete
rewrites and a changelog. This skill is **propose-only by default** — it reads
and recommends; it never edits a skill file unless the user explicitly says to
apply the changes. (That is itself a deliberate design choice: editing files is
a side effect, and by this skill's own visibility rule a side-effect skill
would need `disable-model-invocation: true`. Staying propose-only keeps the
audit safely default-invocable and keeps the user in the loop on every change.)

## Core principle: a clean result is a valid result

The biggest failure mode of an audit is manufacturing findings to look
thorough. Do not do this. If a skill is already set up correctly on a
dimension, say so plainly and move on. A library with two well-formed skills
should produce a short report with maybe one or two real changes — that is a
success, not a thin deliverable. Inventing a "side effect" that isn't there, or
flagging "duplication" between two unrelated skills, is worse than finding
nothing, because it erodes trust in the whole report and may push the user to
break a working skill.

## Step 0 — Load prior lessons first

Before auditing, read this skill's `LESSONS.md` (generic lessons from past runs,
shipped with the skill) and `LESSONS.local.md` if it exists (repo-/user-specific
notes, gitignored and never shipped). They prime the run with what earlier
audits learned — a recurring false-positive pattern to reject, a project
convention to respect, a step that previously went wrong. If neither file
exists, skip this step.

## Step 1 — Run the deterministic pre-scan (don't eyeball files)

Locating SKILL.md files, parsing frontmatter, counting lines, and grepping for
side-effect keywords are fixed, repeatable operations. Doing them by reading
each file in context wastes tokens and varies run to run. So run the bundled
script - same result every time, no token cost:

```bash
# auto-detects the skills root, in priority order:
#   1. ./.claude/skills  — a project-local skills folder in the current repo
#   2. ~/.claude/skills  — Claude Code, "desktop" (user-global)
#   3. /mnt/skills/user  — the claude.ai sandbox, "web"
# So `cd` into any repo and run it with no path. Pass --root to override.
python scripts/scan_skills.py

# one skill by folder name
python scripts/scan_skills.py <folder-name>

# explicit root, or a specific file/folder (overrides auto-detect)
python scripts/scan_skills.py --root /path/to/skills
python scripts/scan_skills.py --path /path/to/some/SKILL.md
```

The script works the same against a project-local `.claude/skills` in any repo,
on desktop (Claude Code, user-global skills on the local filesystem), and on web
(claude.ai mounts the user's installed skills at /mnt/skills/user). Discovery is
therefore trivial everywhere; the script's real value is the deterministic
parse, not finding the files.

Sizing note: the script's payoff scales with library size. For a very small
library (2-3 skills, already mounted and readable), reading each SKILL.md
directly is perfectly fine and the script is optional. For a larger library it
is preferred - cheaper, reproducible, and consistent with this skill's own rule
to script the deterministic parts. Either way, if code execution is unavailable,
fall back to reading the files directly; do not block the audit on the script.

The script emits **facts and candidates only** - frontmatter fields present,
raw invocation-flag values, body line count, side-effect *signal* hits with
line numbers, and whether a `scripts/` folder exists. It deliberately renders
**no verdicts**. Every signal it surfaces is a candidate for you to judge, and
false positives are expected: a security skill that merely *discusses* email or
payments will trip the "send-message" and "payments/keys" signals without
having any actual side effect. Reject that noise - that filtering is the
judgment the script can't do and you can.

Then read the body of each skill the scan flagged (and any the user names) so
you can do the parts that need judgment in Steps 2–4.

## Step 2 — Visibility / invocation safety

For each skill, decide whether its invocation settings match what it actually
does. The two control fields and their verified semantics (Claude Code docs,
as of early 2026 — re-verify if Claude Code's skill behavior has since changed):

- **`disable-model-invocation: true`** → only the user can invoke it (via
  `/skill-name`); the model will not auto-fire it. Use it for skills with real
  side effects or timing the user must control — deploy, commit, send-message,
  publish, anything you wouldn't want the model deciding to do on its own.
- **`user-invocable: false`** → hides the skill from the `/` menu so only the
  model auto-invokes it. Use it for pure background knowledge that isn't a
  meaningful command for a human to type (e.g. a "how our legacy billing works"
  context skill). Important caveat: this is a **UI-only** setting — it hides the
  menu entry but does **not** stop the model from auto-triggering. It is not a
  safety lock. Only `disable-model-invocation: true` restricts the model.
- **Default (neither field)** → both the user and the model can invoke. Correct
  for most ordinary command skills.

Judge each skill:
1. Does it have a genuine high-risk side effect (deploy / commit / push / send /
   delete / pay / rotate keys)? → recommend `disable-model-invocation: true`.
   A read-only skill (web fetches, inline output, no writes) does NOT qualify,
   no matter how many signal keywords the scan flagged. Treat a purely *local,
   reversible* file write (appending to a CHANGELOG, writing a draft the user
   reviews, editing a file tracked in git) as a gray, usually low-risk case:
   recommend it as optional manual-only at most, not a deploy-grade lock. Reserve
   `disable-model-invocation: true` for effects that are remote, irreversible, or
   visible to others (prod changes, pushes, sends, payments, key rotation).
2. Is it pure background knowledge a human would never `/run` as a command? →
   recommend `user-invocable: false`. An actionable command the user does invoke
   must NOT get this.
3. Never recommend `disable-model-invocation: true` on a knowledge skill that is
   meant to auto-load — it would defeat the skill's purpose.
4. If neither applies, state that visibility is already correct.

## Step 3 — Deterministic vs non-deterministic

Find any step where the model is interpreting something that is actually a
fixed, repeatable operation, and recommend extracting it into a script saved in
the skill's `scripts/` folder. Code gives the same result every time at no token
cost; the model is for steps that need judgment.

Good extraction candidates: calling a documented API and reading structured
fields, parsing/validating a known format, deterministic transforms, math,
table generation from fixed inputs. Keep the model for: ambiguity resolution,
synthesis, sentiment/qualitative reads, anything requiring weighing trade-offs.

Honesty rules for this step:
- Do not invent API endpoints, function names, library methods, or flags. If you
  propose a script, name only libraries/endpoints you can verify, and tell the
  user to confirm anything you're unsure of against current docs.
- If you cannot test the script in the current environment (no network, no
  inputs), say so and mark it untested — don't present it as proven working.
- Don't over-extract. A skill that is mostly judgment (e.g. a security or
  writing skill) may have little or nothing worth scripting; say that.

## Step 4 — Composability

Flag any skill whose logic duplicates logic another skill already has, and
suggest extracting the shared part into a callable script or a smaller
composable skill that both can use. This requires reading the candidate bodies
and judging real overlap — the pre-scan can't determine this for you.

Be honest about scope: duplication only exists when skills actually share logic.
Two skills in unrelated domains are not duplication. If the library is small or
the skills are unrelated, state that there's nothing to extract.

## Output format

Produce, in this order:

1. **One-line headline** — overall result (e.g. "3 skills scanned; 2 real
   changes worth making, the rest clean").
2. **Per-skill findings** — for each skill, the three dimensions, each as a
   short verdict. Mark clean dimensions clean. Cite specific line numbers /
   field names from the scan as evidence.
3. **Changelog table** — columns: Skill | Change | Why. Separate changes you
   recommend from optional/minor ones. If you have NOT applied anything, label
   the table "proposed — files not modified".
4. **Rewrites** — show the concrete rewritten frontmatter (and any new script)
   for each recommended change. For one-line frontmatter additions, show the
   before/after inline. For new scripts, either write the file or describe it
   clearly and offer to write it, depending on what the user asked for.

## Applying changes — git-aware, and only when asked

This skill is propose-only until the user says to apply (e.g. "delete that one",
"fix the frontmatter", "go"). When they do, the targets are skill files that are
almost always tracked in a git repo. Treat them that way:

- **Verify tracking from the repo root, never from the cwd.** Run git with an
  explicit directory so the working directory can't corrupt the path:
  `git -C <repo-root> ls-files <skills-path>` and
  `git -C <repo-root> status --short <skills-path>`. A path-scoped git command
  run from *inside* the skills folder silently doubles the path and returns
  nothing — do not read that empty result as "untracked".
- **Never assert a file is untracked without that check.** No output from a
  mis-scoped command is not evidence of anything.
- **Delete tracked files with `git rm`**, not `rm -rf`, so the deletion is staged
  cleanly. A plain `rm` is fine only for a genuinely untracked file/folder.
- **After applying anything, show `git status --short`** for the skills path so
  the user sees exactly what changed, and offer to commit — but do not commit
  (or push) unless asked. If the skills are not in a git repo at all, say so and
  skip the git steps.

## Step 5 — Reflect and record lessons (close the loop)

Run this only if the run hit friction: the user corrected you, the scan missed
something, or a judgment call turned out wrong. Do not manufacture lessons on a
clean run — an empty reflection is the correct and common outcome.

When there is something real to capture, propose each lesson as a one-liner and
let the user route it — never write silently:

- **Fold in (generic):** true for anyone using skill-audit → fold it into the
  relevant step in `SKILL.md` (preferred), or append a dated bullet to
  `LESSONS.md` if it's too small to restructure a step. This ships publicly, so
  keep it generic — no repo names, paths, or user specifics.
- **Keep local:** specific to this repo or user (a project convention, a path
  quirk) → append a dated bullet to `LESSONS.local.md` (gitignored, never
  shipped). Create the file if absent.
- **Discard:** a one-off that isn't really a lesson → drop it.

Keep both files short and curated. When a logged lesson graduates into a
`SKILL.md` step, remove it from the log. Never let repo- or user-specific detail
reach `LESSONS.md`.

## Scope and assumptions to state up front

- These control fields are **Claude Code features**. They take effect only when
  the skills run through Claude Code (`~/.claude/skills/`). If it's unclear where
  the user's skills run, say the recommendations assume that context.
- Plugin-packaged skills historically did not honor `disable-model-invocation`
  the way user skills do. If auditing plugin skills, flag this as worth
  verifying rather than asserting the flag will work.
- If anything about field behavior might have changed since this skill was
  written, note the uncertainty and suggest a quick re-check of the docs rather
  than stating stale behavior as current.
