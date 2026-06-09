# skill-audit

A [Claude Code](https://docs.claude.com/en/docs/claude-code) skill that audits
your other skills (`SKILL.md` files) and proposes concrete, evidence-based
fixes — without touching anything unless you say so.

It reviews each skill across three dimensions:

1. **Visibility / invocation safety** — does the skill's `disable-model-invocation`
   / `user-invocable` configuration match what it actually does? Read-only
   command? Background knowledge? Real side effect that the model shouldn't fire
   on its own?
2. **Deterministic vs AI work** — are there fixed, repeatable steps the skill
   asks the model to do by hand that should be a script instead (cheaper, same
   result every time)?
3. **Composability** — does one skill duplicate logic another already has, and
   could the shared part be extracted?

Its guiding rule: **a clean result is a valid result.** It will not manufacture
findings to look thorough — if your skills are already well-formed, it says so.

## How it works

- A dependency-free Python pre-scan (`scripts/scan_skills.py`) does the boring,
  identical-every-time work: locate `SKILL.md` files, parse frontmatter, count
  body lines, grep for side-effect *signals*. It emits **facts and candidates
  only** — every verdict is left to the model.
- The model then reads the flagged skills and makes the judgment calls the
  script can't: rejecting false positives, weighing trade-offs, proposing
  rewrites.

The skill is **propose-only by default** — it never edits a skill file unless
you explicitly ask it to apply a change, and when it does, it is git-aware
(verifies tracking, deletes tracked files with `git rm`, offers to commit).

## Install

### As a git submodule (recommended)

From the repo whose skills you want to audit:

```bash
git submodule add https://github.com/fredericcerdan/skill-audit \
  .claude/skills/skill-audit
```

### Or just copy it in

```bash
git clone https://github.com/fredericcerdan/skill-audit \
  .claude/skills/skill-audit && rm -rf .claude/skills/skill-audit/.git
```

Either way it lands at `.claude/skills/skill-audit/` and Claude Code picks it up.

## Usage

In Claude Code, just ask — "audit my skills", "review my SKILL.md", "are my
skills set up right". Or run the pre-scan directly:

```bash
# auto-detects the skills root: ./.claude/skills, then ~/.claude/skills,
# then /mnt/skills/user (claude.ai). cd into any repo and run it with no args.
python scripts/scan_skills.py

python scripts/scan_skills.py <folder-name>        # one skill
python scripts/scan_skills.py --root /path/to/skills
python scripts/scan_skills.py --path /path/to/SKILL.md
```

The script needs only Python 3.8+ (stdlib only).

## Self-improvement loop

When an audit run hits real friction — a correction, a missed case — the skill
proposes a one-line lesson and asks where it belongs:

- **generic** lessons are folded into `SKILL.md` (or logged in `LESSONS.md`),
  ship with the skill, and prime future runs;
- **repo-/user-specific** notes go to `LESSONS.local.md`, which is gitignored
  and never published.

Nothing is written without your approval.

## License

MIT — see [LICENSE](LICENSE).
