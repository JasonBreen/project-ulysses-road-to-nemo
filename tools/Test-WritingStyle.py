"""Static lint for player-facing English text (docs/WRITING_STYLE.md).

Flags source-layer meta, negative-definition legalese, mechanics narrated as
prose and unfinished placeholders. Existing debt is held in a per-file budget
(tools/writing_style_budget.json) that may only shrink: a file over its budget
fails, and a file under its budget fails until the budget is lowered with
--update. Static and offline; it never launches HOI4.

    python -B tools/Test-WritingStyle.py [--mod-root PATH] [--update] [--list FILE]
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUDGET = Path(__file__).resolve().parent / "writing_style_budget.json"
ENTRY = re.compile(r'^\s*([\w.\-]+):\d*\s*"(.*)"\s*(?:#.*)?$')

RULES = (
    ("source-layer label", re.compile(r"\b(?:provisional gameplay|mod provenance\s*[:.;)])", re.I)),
    ("not-official disclaimer", re.compile(r"\bnot an official (?:historical|canon)|\boriginal campaign (?:discussion|fiction)\b|\bthis (?:exchange|event|choice) is original\b", re.I)),
    ("negative definition", re.compile(r"\b(?:it|this|they|acceptance|refusal|the [a-z]+) (?:does|do) not (?:create|establish|imply|constitute|provide|grant)\b|\bit creates no\b", re.I)),
    ("bureaucratic filler", re.compile(r"\b(?:records? (?:a )?present (?:allied )?consent|receiving permission|present allied consent)\b", re.I)),
    ("mechanics as prose", re.compile(r"\b(?:applicable programme fee|committed at authori[sz]ation|without completion credit)\b", re.I)),
    ("cast roll-call", re.compile(r"(?:[A-Z][a-z]+ [A-Z][a-z]+, [a-z ]+ / ){2}[A-Z][a-z]+ [A-Z][a-z]+, [a-z ]+\.")),
    ("placeholder", re.compile(r"#\s*placeholder\s*#|\bTODO\b|\bTBD\b", re.I)),
)


def entries(path):
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        match = ENTRY.match(line)
        if match:
            yield match[1], match[2]


def findings(mod):
    found = {}
    for path in sorted((mod / "localisation/english").rglob("*.yml")):
        rel = path.relative_to(mod).as_posix()
        for key, value in entries(path):
            hits = [label for label, rule in RULES if rule.search(value)]
            if hits:
                found.setdefault(rel, []).append((key, hits))
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mod-root", type=Path, default=ROOT / "mod/2985041246")
    parser.add_argument("--update", action="store_true", help="lower budgets to the current counts (never raises one; creates the file if missing)")
    parser.add_argument("--list", metavar="FILE", help="print every finding in one localisation file")
    args = parser.parse_args()

    found = findings(args.mod_root)
    counts = {rel: len(rows) for rel, rows in found.items()}
    budget = json.loads(BUDGET.read_text(encoding="utf-8")) if BUDGET.exists() else {}

    if args.list:
        for key, hits in found.get(args.list, []):
            print("%s: %s" % (key, ", ".join(hits)))
        return 0

    over = {rel: (n, budget.get(rel, 0)) for rel, n in counts.items() if n > budget.get(rel, 0)}
    under = {rel: (counts.get(rel, 0), b) for rel, b in budget.items() if counts.get(rel, 0) < b}

    if args.update:
        if over and BUDGET.exists():
            for rel, (n, b) in sorted(over.items()):
                print("REFUSED: %s has %d findings, budget %d; budgets never rise" % (rel, n, b))
            return 1
        new = {rel: n for rel, n in sorted(counts.items()) if n}
        BUDGET.write_text(json.dumps(new, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("Writing-style budget updated: %d files, %d strings." % (len(new), sum(new.values())))
        return 0

    for rel, (n, b) in sorted(over.items()):
        print("FAIL: %s has %d flagged strings, budget %d" % (rel, n, b))
        for key, hits in found[rel][:12]:
            print("    %s: %s" % (key, ", ".join(hits)))
    for rel, (n, b) in sorted(under.items()):
        print("FAIL: %s improved to %d flagged strings; lower its budget from %d with --update" % (rel, n, b))
    total = sum(counts.values())
    print("Writing style: %d flagged strings in %d files; %d over budget, %d under budget." % (total, len(counts), len(over), len(under)))
    return 1 if over or under else 0


if __name__ == "__main__":
    sys.exit(main())
