#!/usr/bin/env python3
"""Group a native HOI4 error.log by the party that owns each line.

The tool is read-only towards the log, the mod root and the reference game
root.  It never launches anything.

An entry starts at a header line and runs to the next one.  The engine writes
two header forms, and both start a new entry:

* ``[time][game date]: message``
* ``[time][game date][file:line]: message``, where the third bracket is the
  script file and line the diagnostic is about.

A line that is neither is a continuation of the entry above it (some messages
span lines); ``summary.json`` counts those lines so they can be reviewed.

Every entry is attributed to the file in its header's third bracket or, when
there is none, to the first game-relative file path its message names:

* ``mod``          the mod ships a file at that path (the mod's copy is the one
                   the engine loaded, whether or not the game ships one too);
* ``installed``    only the installed game (base, ``dlc/*`` or
                   ``integrated_dlc/*``) ships that path;
* ``unknown-file`` a path is named but neither side ships it;
* ``unattributed`` the entry names no file at all.

Outputs, written to ``--output-dir``:

* ``triage.tsv``     one row per (owner, file, message shape) with a count,
                     load/runtime split and the first example;
* ``mod_lines.tsv``  every distinct mod-owned entry with its line number;
* ``summary.json``   totals by owner, by file and by shape, with the log's
                     line and continuation-line counts.

``--check`` regenerates the three files in memory and fails when the committed
copies differ, so committed evidence cannot drift from the tool.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT_DIRECTORIES = (
    "common",
    "country_metadata",
    "events",
    "gfx",
    "history",
    "interface",
    "localisation",
    "map",
    "music",
    "portraits",
    "script",
    "sound",
    "tutorial",
)
EXTENSIONS = (
    "anim",
    "asset",
    "bmp",
    "csv",
    "dds",
    "fnt",
    "fxh",
    "gfx",
    "gui",
    "jpg",
    "json",
    "lua",
    "map",
    "mesh",
    "ogg",
    "png",
    "shader",
    "tga",
    "txt",
    "wav",
    "yml",
)
ENTRY = re.compile(r"^\[(\d\d:\d\d:\d\d)\]\[([^\]]*)\](?:\[([^\]]*)\])?: ?(.*)$")
PATH = re.compile(
    r"(?<![A-Za-z0-9_])((?:"
    + "|".join(ROOT_DIRECTORIES)
    + r")/[^\"'`:*?<>|\r\n\t]*?\.(?:"
    + "|".join(EXTENSIONS)
    + r"))(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
LINE_AFTER_PATH = re.compile(r"^\s*(?::|\"?\s*(?:near )?line\s*:?)\s*(\d+)", re.IGNORECASE)
QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'|`[^`]*`")
NUMBER = re.compile(r"(?<![A-Za-z_])\d+(?:\.\d+)?(?![A-Za-z_])")
ASSIGNED_TOKEN = re.compile(r"(=\s*)[A-Za-z0-9_.:@-]+")
PREFIXED_TOKEN = re.compile(r"\b(mio|sp|var|tag):[A-Za-z0-9_]+")
TAG_TOKEN = re.compile(r"(?<![A-Za-z0-9_])[A-Z][A-Z0-9]{2}_[A-Za-z0-9_-]+")
KEYWORD_TOKEN = re.compile(
    r"\b(focus:|ai strategy|relative_focus_id:|unlock_decision_tooltip|add_days_mission_timeout"
    r"|effect/trigger:)(\s+)[A-Za-z0-9_.-]+"
)
# Whole-message shapes whose variable part is a bare word the generic rules
# above cannot recognise.  Each keeps the sentence and drops the identifier.
KNOWN_SHAPES = (
    (re.compile(r"^[A-Z][A-Z0-9]{2} - is missing a history file\.$"), "<TAG> - is missing a history file."),
    (
        re.compile(r"^Failed to generate a name for a character of origins .* and for country .*$"),
        "Failed to generate a name for a character of origins <country> and for country <country>",
    ),
    (re.compile(r"^[A-Za-z0-9_]+ (is an equipment type or equipment category but is not in script enum)"), r"<id> \1"),
    (re.compile(r"^(Token) [A-Za-z0-9_]+ (is a dynamic token)"), r"\1 <id> \2"),
    (re.compile(r"^(alias is already existing tag|Duplicate Country Tag -) [A-Z][A-Z0-9]{2}$"), r"\1 <TAG>"),
    (re.compile(r"(pol_idea) .*$"), r"\1 <idea>: <value>"),
)
OWNERS = ("mod", "installed", "unknown-file", "unattributed")
NO_DATE = "no_game_date"


def normalise(path: str) -> str:
    return path.replace("\\", "/").strip().lower()


def index_tree(root: Path, prefix_roots: tuple[str, ...] = ()) -> set[str]:
    """Return lower-case game-relative paths below ``root``.

    ``prefix_roots`` names container folders (``dlc``, ``integrated_dlc``)
    whose children each act as a second game root.
    """

    found: set[str] = set()
    if not root.is_dir():
        return found
    wanted = {name.lower() for name in ROOT_DIRECTORIES}

    def walk(base: Path) -> None:
        for top in sorted(base.iterdir()) if base.is_dir() else ():
            if not top.is_dir() or top.name.lower() not in wanted:
                continue
            for directory, _, files in os.walk(top):
                relative = normalise(os.path.relpath(directory, base))
                for name in files:
                    found.add(f"{relative}/{name.lower()}")

    walk(root)
    for container in prefix_roots:
        holder = root / container
        if holder.is_dir():
            for child in sorted(holder.iterdir()):
                walk(child)
    return found


def index_commit(mod_root: Path, commit: str) -> set[str]:
    """Return the paths the mod shipped at ``commit`` (the payload under test)."""

    # Without --full-name, ls-tree prints paths relative to the directory it
    # runs in, which is the mod root: exactly the game-relative form.
    listing = subprocess.run(
        ["git", "-C", str(mod_root), "ls-tree", "-r", "--name-only", "-z", commit, "--", "."],
        check=True,
        capture_output=True,
    ).stdout.decode("utf-8", errors="replace")
    wanted = {name.lower() for name in ROOT_DIRECTORIES}
    found: set[str] = set()
    for name in listing.split(chr(0)):
        relative = normalise(name)
        if relative and relative.split("/", 1)[0] in wanted:
            found.add(relative)
    return found


def read_entries(log: Path) -> tuple[list[dict[str, str]], int, int]:
    """Return (entries, lines read, lines folded into the entry above them)."""

    entries: list[dict[str, str]] = []
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    continued = 0
    for raw in lines:
        match = ENTRY.match(raw)
        if match:
            entries.append(
                {
                    "time": match.group(1),
                    "date": match.group(2),
                    "source": (match.group(3) or "").strip(),
                    "message": match.group(4),
                }
            )
        elif entries:
            entries[-1]["message"] += " \u23ce " + raw.strip()
            continued += 1
        elif raw.strip():
            entries.append({"time": "", "date": NO_DATE, "source": "", "message": raw.strip()})
    return entries, len(lines), continued


def text_of(entry: dict[str, str]) -> str:
    """The entry as evidence quotes it: the header's file bracket, when present, then the message."""

    return f"[{entry['source']}]: {entry['message']}" if entry["source"] else entry["message"]


def location(entry: dict[str, str]) -> tuple[str, str]:
    """Return (path, line) the entry is about: its header's file bracket, else the first path in its message."""

    source = PATH.search(entry["source"])
    if source:
        line = LINE_AFTER_PATH.match(entry["source"][source.end():])
        return source.group(1).strip(), line.group(1) if line else ""
    return first_path(entry["message"])


def first_path(message: str) -> tuple[str, str]:
    """Return (path as written, line number or '') for the first path named."""

    match = PATH.search(message)
    if not match:
        return "", ""
    line = LINE_AFTER_PATH.match(message[match.end():])
    return match.group(1).strip(), line.group(1) if line else ""


def shape_of(message: str, path: str) -> str:
    shape = clean(message)
    for pattern, replacement in KNOWN_SHAPES:
        shape = pattern.sub(replacement, shape)
    if path:
        shape = shape.replace(path, "<file>")
    shape = PATH.sub("<file>", shape)
    shape = QUOTED.sub("<q>", shape)
    shape = PREFIXED_TOKEN.sub(lambda found: found.group(1) + ":<id>", shape)
    shape = ASSIGNED_TOKEN.sub(lambda found: found.group(1) + "<id>", shape)
    shape = KEYWORD_TOKEN.sub(lambda found: found.group(1) + found.group(2) + "<id>", shape)
    shape = TAG_TOKEN.sub("<TAG_id>", shape)
    shape = NUMBER.sub("N", shape)
    shape = re.sub(r"\s+", " ", shape).strip()
    return shape[:200]


def triage(
    log: Path,
    mod_root: Path,
    reference: Path | None,
    ignore: list[re.Pattern[str]],
    mod_commit: str = "",
) -> dict[str, object]:
    mod_files = index_commit(mod_root, mod_commit) if mod_commit else index_tree(mod_root)
    installed_files = index_tree(reference, ("dlc", "integrated_dlc")) if reference else set()
    entries, lines, continued = read_entries(log)
    groups: dict[tuple[str, str, str], dict[str, object]] = {}
    mod_lines: collections.Counter[tuple[str, int, str]] = collections.Counter()
    owner_totals: collections.Counter[str] = collections.Counter()
    file_totals: collections.Counter[tuple[str, str]] = collections.Counter()
    ignored = 0
    for entry in entries:
        message = text_of(entry)
        if any(pattern.search(message) for pattern in ignore):
            ignored += 1
            continue
        path, line = location(entry)
        key = normalise(path)
        if not path:
            owner = "unattributed"
        elif key in mod_files:
            owner = "mod"
        elif key in installed_files:
            owner = "installed"
        else:
            owner = "unknown-file"
        shape = shape_of(entry["message"], path)
        group = groups.setdefault(
            (owner, key, shape),
            {"count": 0, "load": 0, "runtime": 0, "example": message, "distinct": set()},
        )
        group["count"] += 1
        group["load" if entry["date"] == NO_DATE else "runtime"] += 1
        group["distinct"].add(message)
        owner_totals[owner] += 1
        file_totals[(owner, key)] += 1
        if owner == "mod":
            mod_lines[(key, int(line) if line else 0, message)] += 1
    return {
        "entries": len(entries),
        "lines": lines,
        "continuation_lines": continued,
        "ignored": ignored,
        "groups": groups,
        "mod_lines": mod_lines,
        "owner_totals": owner_totals,
        "file_totals": file_totals,
        "reference_used": reference is not None,
        "mod_commit": mod_commit,
        "mod_files": len(mod_files),
    }


def clean(value: str) -> str:
    """Keep one entry on one row: the log carries colour codes and stray tabs."""

    return "".join(char if char >= " " else " " for char in value)


def render(result: dict[str, object], label: str) -> dict[str, str]:
    groups = result["groups"]
    rows = sorted(
        groups.items(),
        key=lambda item: (OWNERS.index(item[0][0]), -item[1]["count"], item[0][1], item[0][2]),
    )
    triage_lines = ["owner\tfile\tshape\tcount\tload\truntime\tdistinct\tfirst_example"]
    for (owner, path, shape), group in rows:
        triage_lines.append(
            "\t".join(
                (
                    owner,
                    path,
                    clean(shape),
                    str(group["count"]),
                    str(group["load"]),
                    str(group["runtime"]),
                    str(len(group["distinct"])),
                    clean(group["example"])[:400],
                )
            )
        )
    mod_rows = sorted(result["mod_lines"].items(), key=lambda item: (item[0][0], item[0][1], item[0][2]))
    mod_text = ["file\tline\tcount\tmessage"]
    for (path, line, message), count in mod_rows:
        mod_text.append("\t".join((path, str(line) if line else "", str(count), clean(message)[:600])))

    shape_totals: dict[str, collections.Counter[str]] = {owner: collections.Counter() for owner in OWNERS}
    for (owner, _, shape), group in groups.items():
        shape_totals[owner][shape] += group["count"]
    owner_totals = result["owner_totals"]
    file_totals = result["file_totals"]
    summary = {
        "label": label,
        "lines": result["lines"],
        "entries": result["entries"],
        "continuation_lines": result["continuation_lines"],
        "ignored_entries": result["ignored"],
        "reference_game_root_used": result["reference_used"],
        "mod_file_index": result["mod_commit"] or "working tree",
        "mod_files_indexed": result["mod_files"],
        "owners": {owner: owner_totals.get(owner, 0) for owner in OWNERS},
        "groups": len(groups),
        "files": {
            owner: [
                {"file": path, "count": count}
                for (file_owner, path), count in sorted(file_totals.items(), key=lambda item: (-item[1], item[0][1]))
                if file_owner == owner
            ][:60]
            for owner in OWNERS
            if owner != "unattributed"
        },
        "top_shapes": {
            owner: [
                {"shape": shape, "count": count}
                for shape, count in sorted(shape_totals[owner].items(), key=lambda item: (-item[1], item[0]))[:40]
            ]
            for owner in OWNERS
        },
    }
    return {
        "triage.tsv": "\n".join(triage_lines) + "\n",
        "mod_lines.tsv": "\n".join(mod_text) + "\n",
        "summary.json": json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--log", type=Path, required=True, help="error.log to read (never modified)")
    parser.add_argument("--mod-root", type=Path, required=True, help="mod payload root, e.g. mod/2985041246")
    parser.add_argument(
        "--mod-commit",
        default="",
        help="index the mod's files as of this commit (the payload that produced the log) instead of the working tree",
    )
    parser.add_argument("--reference", type=Path, help="read-only installed game root of the same build")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--label", default="", help="free text recorded in summary.json")
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        help="regular expression; matching entries are counted as ignored and left out",
    )
    parser.add_argument("--check", action="store_true", help="fail if the committed outputs differ")
    arguments = parser.parse_args()

    if not arguments.log.is_file():
        print(f"ERROR: log not found: {arguments.log}", file=sys.stderr)
        return 2
    if not arguments.mod_root.is_dir():
        print(f"ERROR: mod root not found: {arguments.mod_root}", file=sys.stderr)
        return 2
    if arguments.reference and not arguments.reference.is_dir():
        print(f"ERROR: reference game root not found: {arguments.reference}", file=sys.stderr)
        return 2

    ignore = [re.compile(pattern) for pattern in arguments.ignore]
    result = triage(arguments.log, arguments.mod_root, arguments.reference, ignore, arguments.mod_commit)
    outputs = render(result, arguments.label)
    if arguments.check:
        stale = []
        for name, text in outputs.items():
            target = arguments.output_dir / name
            if not target.is_file() or target.read_text(encoding="utf-8") != text:
                stale.append(name)
        if stale:
            print("ERROR: stale native log triage: " + ", ".join(stale), file=sys.stderr)
            return 1
    else:
        arguments.output_dir.mkdir(parents=True, exist_ok=True)
        for name, text in outputs.items():
            (arguments.output_dir / name).write_text(text, encoding="utf-8", newline="\n")
    totals = result["owner_totals"]
    print(
        "native log triage: {} entries, {} ignored; ".format(result["entries"], result["ignored"])
        + ", ".join(f"{owner}={totals.get(owner, 0)}" for owner in OWNERS)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
