#!/usr/bin/env python3
"""
scan_skills.py - deterministic pre-scan for the skill-audit skill.

Does ONLY the boring, repeatable, identical-every-time work:
  - locate SKILL.md files
  - parse their YAML frontmatter (which control fields are present + raw values)
  - measure body length (for the <500-line guidance)
  - grep the body for side-effect *signal* terms
  - note whether a scripts/ folder already exists

It emits FACTS and CANDIDATES, never verdicts. Every judgment call -- "is this
signal a real side effect?", "should this step become a script?", "is this
logic actually duplicated?" -- is deliberately left to the model running the
skill. The script exists so the model never burns tokens re-parsing files by
eye, not to make the calls for it.

Usage:
  python scan_skills.py                      # sweep ~/.claude/skills
  python scan_skills.py <folder-name>        # one skill folder under ~/.claude/skills
  python scan_skills.py --root DIR           # sweep a custom skills root
  python scan_skills.py --path FILE_OR_DIR   # scan a specific SKILL.md or skill folder

Output: JSON to stdout. Dependency-free (stdlib only) so it runs anywhere
Python 3.8+ runs, including a plain macOS box.
"""

import argparse
import json
import os
import re
import sys

# Frontmatter control fields the audit cares about. Presence + raw value only;
# semantics are interpreted by the model, not here.
CONTROL_FIELDS = ["name", "description", "disable-model-invocation",
                  "user-invocable", "allowed-tools"]

# Side-effect signal terms grouped by category. A hit is a CANDIDATE for the
# model to judge, not proof of a side effect. False positives are acceptable
# and expected -- the model filters them. Word-ish boundaries cut obvious noise.
SIDE_EFFECT_SIGNALS = {
    "deploy/release":   r"\b(deploy|deployment|release|publish|ship)\b",
    "vcs-write":        r"\b(git\s+(commit|push|merge|rebase)|commit|push|merge\b|force[- ]push)",
    "send-message":     r"\b(send|email|e-mail|slack|sms|notify|dm|message)\b",
    "fs-write":         r"\b(write_file|create_file|overwrite|append|prepend|delete|unlink|truncate|save)\b|\brm\s|\brm -rf|\bwrites?\s+to\b",
    "db-write":         r"\b(drop\s+table|delete\s+from|update\s+set|insert\s+into|migrate)\b",
    "http-write":       r"\b(POST|PUT|PATCH|DELETE)\b|requests\.(post|put|patch|delete)",
    "payments/keys":    r"\b(charge|payment|transfer\s+funds|rotate\s+key|revoke)\b",
}

MAX_SAMPLES_PER_SIGNAL = 4  # cap noisy output


def auto_detect_root():
    """Find the skills directory to audit across environments. Priority:
      1. a project-local .claude/skills under the current working directory --
         so the tool "just works" when you cd into any repo and run it;
      2. the user-global Claude Code root ~/.claude/skills;
      3. the claude.ai sandbox mount /mnt/skills/user.
    Return the first that holds >=1 SKILL.md, so the same script works on a
    cloned repo, on desktop (Claude Code), and on web without the user knowing
    the path. Anthropic's built-in skills under /mnt/skills/public are
    deliberately excluded -- those aren't the user's to audit."""
    candidates = [
        os.path.join(os.getcwd(), ".claude", "skills"),
        os.path.expanduser("~/.claude/skills"),
        "/mnt/skills/user",
    ]
    for root in candidates:
        if find_skill_files(root):
            return root
    return None


def find_skill_files(root):
    """Return list of SKILL.md paths under root (each immediate subfolder)."""
    out = []
    if not os.path.isdir(root):
        return out
    for entry in sorted(os.listdir(root)):
        cand = os.path.join(root, entry, "SKILL.md")
        if os.path.isfile(cand):
            out.append(cand)
    return out


def split_frontmatter(text):
    """Return (frontmatter_text, body_text). Frontmatter is the block between
    the first two '---' delimiter lines. If absent, frontmatter is ''."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return "", text
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            fm = "\n".join(lines[1:i])
            body = "\n".join(lines[i + 1:])
            return fm, body
    return "", text  # unterminated frontmatter -> treat as no frontmatter


def parse_control_fields(fm_text):
    """Extract presence + raw value for each control field. Only top-level keys
    (column 0) are considered, so nested YAML keys don't false-match."""
    found = {}
    for raw in fm_text.splitlines():
        if not raw or raw[0] in (" ", "\t", "#", "-"):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", raw)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if key in CONTROL_FIELDS and key not in found:
            # A leading > or | means a YAML block scalar; the real text lives on
            # the following indented lines (which this top-level parser skips).
            if val[:1] in (">", "|"):
                found[key] = "(folded/block value on following lines)"
            else:
                val = val.strip().strip('"').strip("'")
                found[key] = val if val != "" else "(present, empty value)"
    return found


def scan_body_for_signals(body):
    """Return {category: [{line, text}, ...]} of side-effect signal candidates."""
    results = {}
    lines = body.splitlines()
    for cat, pattern in SIDE_EFFECT_SIGNALS.items():
        rx = re.compile(pattern, re.IGNORECASE)
        hits = []
        for n, line in enumerate(lines, start=1):
            if rx.search(line):
                hits.append({"line": n, "text": line.strip()[:140]})
                if len(hits) >= MAX_SAMPLES_PER_SIGNAL:
                    break
        if hits:
            results[cat] = hits
    return results


def analyse_skill(skill_md_path):
    with open(skill_md_path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()

    fm_text, body = split_frontmatter(text)
    control = parse_control_fields(fm_text)
    signals = scan_body_for_signals(body)

    skill_dir = os.path.dirname(skill_md_path)
    has_scripts = os.path.isdir(os.path.join(skill_dir, "scripts"))
    script_files = []
    if has_scripts:
        for dirpath, _dirs, files in os.walk(os.path.join(skill_dir, "scripts")):
            for fn in files:
                rel = os.path.relpath(os.path.join(dirpath, fn), skill_dir)
                script_files.append(rel)

    body_lines = len(body.splitlines())

    return {
        "skill_path": skill_md_path,
        "skill_name": control.get("name", "(no name field!)"),
        "frontmatter_fields_present": sorted(control.keys()),
        "control_values": control,
        "invocation_flags": {
            # facts only -- the model interprets what these mean / should be
            "disable-model-invocation": control.get("disable-model-invocation", "(absent -> default: model CAN auto-invoke)"),
            "user-invocable": control.get("user-invocable", "(absent -> default: appears in /menu)"),
        },
        "body_line_count": body_lines,
        "body_exceeds_500_lines": body_lines > 500,
        "side_effect_signal_candidates": signals,
        "has_scripts_folder": has_scripts,
        "script_files": sorted(script_files),
    }


def main():
    ap = argparse.ArgumentParser(description="Deterministic pre-scan for skill-audit.")
    ap.add_argument("name", nargs="?", help="Skill folder name under the skills root.")
    ap.add_argument("--root", default=None,
                    help="Skills root to sweep. If omitted, auto-detects "
                         "./.claude/skills (current repo), then ~/.claude/skills "
                         "(Claude Code), then /mnt/skills/user (claude.ai).")
    ap.add_argument("--path", help="Scan a specific SKILL.md file or skill folder.")
    args = ap.parse_args()

    # Resolve the sweep root: explicit --root wins; otherwise auto-detect so the
    # same script works on desktop (Claude Code) and web (claude.ai sandbox).
    root = args.root or auto_detect_root()

    targets = []
    if args.path:
        p = args.path
        if os.path.isdir(p):
            p = os.path.join(p, "SKILL.md")
        if not os.path.isfile(p):
            print(json.dumps({"error": f"No SKILL.md found at {args.path}"}), file=sys.stderr)
            sys.exit(1)
        targets = [p]
    elif args.name:
        if not root:
            print(json.dumps({"error": "Could not locate a skills directory.",
                              "hint": "Pass --root (e.g. /mnt/skills/user) or --path."}), file=sys.stderr)
            sys.exit(1)
        p = os.path.join(root, args.name, "SKILL.md")
        if not os.path.isfile(p):
            print(json.dumps({"error": f"No SKILL.md found for '{args.name}' under {root}"}), file=sys.stderr)
            sys.exit(1)
        targets = [p]
    else:
        if not root:
            print(json.dumps({"error": "Could not auto-detect a skills directory.",
                              "hint": "Checked ./.claude/skills, ~/.claude/skills and /mnt/skills/user. Pass --root or --path."}), file=sys.stderr)
            sys.exit(1)
        targets = find_skill_files(root)
        if not targets:
            print(json.dumps({"error": f"No SKILL.md files found under {root}",
                              "hint": "Pass --root or --path for a non-standard location."}), file=sys.stderr)
            sys.exit(1)

    report = {
        "scan_root": args.path or root,
        "skills_found": len(targets),
        "skills": [analyse_skill(t) for t in targets],
        "_note": "FACTS and CANDIDATES only. All verdicts are the model's job.",
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
