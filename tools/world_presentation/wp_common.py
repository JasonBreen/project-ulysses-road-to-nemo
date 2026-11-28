"""Shared helpers for the world presentation text and flag generators.

Static source tooling only. Nothing here launches HOI4 or reads an installed game.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
MOD = ROOT / 'mod' / '2985041246'
LOC = MOD / 'localisation' / 'english'
REPLACE = LOC / 'replace'
BOM = b'\xef\xbb\xbf'
ENTRY = re.compile(r'^\s*([A-Za-z0-9_.\-]+):\d*\s*"(.*)"\s*(?:#.*)?$')


def entries(path):
    """Return the key -> value pairs of one localisation file, first definition winning."""
    found = {}
    for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
        match = ENTRY.match(line)
        if match and match.group(1) not in found:
            found[match.group(1)] = match.group(2)
    return found


def effective(skip=()):
    """Effective English captions: a replace/ definition beats any ordinary one.

    `skip` names files (relative to localisation/english, POSIX separators) to leave
    out, so a generator can read the captions that exist without its own output.
    """
    skip = set(skip)
    plain, override = {}, {}
    for path in sorted(LOC.glob('*.yml')):
        if path.name in skip:
            continue
        for key, value in entries(path).items():
            plain.setdefault(key, value)
    for path in sorted(REPLACE.glob('*.yml')):
        if 'replace/' + path.name in skip:
            continue
        override.update(entries(path))
    return {**plain, **override}


def render(rows, comments=()):
    """Serialise ordered (key, value) rows as a BOM-marked, LF-terminated l_english file."""
    lines = ['l_english:']
    lines += [' # ' + comment for comment in comments]
    for key, value in rows:
        if '\n' in value or '\r' in value:
            raise ValueError('Line break in caption for ' + key)
        lines.append(' {}:0 "{}"'.format(key, value))
    return BOM + ('\n'.join(lines) + '\n').encode('utf-8')


def write_or_check(outputs, check):
    """Write {repository-relative path: bytes}, or with check=True fail on any difference."""
    stale = []
    for relative, data in outputs.items():
        path = ROOT / relative
        current = path.read_bytes().replace(b'\r\n', b'\n') if path.is_file() else None
        if relative.endswith(('.tga', '.png', '.dds')):
            current = path.read_bytes() if path.is_file() else None
        if current != data:
            stale.append(relative)
            if not check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
    if check and stale:
        raise SystemExit('Out of date: ' + ', '.join(stale))
    return stale


def strip_comments(text):
    """Remove Clausewitz `#` comments that are not inside a quoted string."""
    cleaned = []
    for line in text.splitlines():
        quoted, kept = False, []
        for char in line:
            if char == '"':
                quoted = not quoted
            if char == '#' and not quoted:
                break
            kept.append(char)
        cleaned.append(''.join(kept))
    return '\n'.join(cleaned)
