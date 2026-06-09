# Contributing to skill-audit

Thanks for your interest! This is a small, focused skill. Contributions are
welcome — here's how to make one that lands.

## Scope

skill-audit stays **generic**. It audits any Claude Code skill library, so it
must not contain logic, paths, or assumptions specific to one user's repo.

- Improvements to the audit dimensions, the pre-scan heuristics, or the docs:
  welcome.
- Repo- or user-specific behavior: out of scope — that belongs in a local
  `LESSONS.local.md` (gitignored), not here.

## How to contribute

1. **Fork** the repo and create a branch off `main`.
2. Make your change. Keep `SKILL.md` under ~500 lines (the skill's own
   guidance); move large reference material into a companion file.
3. If you touch `scripts/scan_skills.py`, make sure it still runs:
   ```bash
   python scripts/scan_skills.py --path .   # scans this repo's own SKILL.md
   ```
   It must exit 0 and emit valid JSON. CI checks this on every PR.
4. **Open a pull request.** `main` is protected: all changes merge via PR, and
   PRs are squash-merged into a single commit.
5. Describe *what* and *why* in the PR (the template will prompt you).

## Lessons loop

If you're proposing a change that came out of a real audit run, note it in the
PR. Generic, broadly useful lessons may be folded into `SKILL.md` or
`LESSONS.md`; anything repo-specific should stay in your own
`LESSONS.local.md`.

## Style

- The pre-scan is intentionally **stdlib-only** (Python 3.8+). Don't add
  dependencies.
- Match the existing tone in `SKILL.md`: honest, evidence-based, no manufactured
  findings.
