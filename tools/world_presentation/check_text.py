"""Check the world presentation localisation files and report what is still unnamed.

File checks (always fatal): every ac_world_presentation_* file has a UTF-8 BOM, the
`l_english:` header, LF line endings, well-formed entries, no key twice and no empty
or "xxx" caption; a replacement file never disagrees with another replacement file;
the ordinary country file only adds keys nobody else defines; and the hand-written
text file replaces an existing caption only where text_overrides.json allows it.

`--report` also prints, as JSON, the focus and event localisation gaps counted the way
tools/Validate-UlyssesReferences.ps1 counts them (focus keys; event references by key,
file and line), but against effective captions, so a gap repaired by a replace/ file is
not reported as still empty.
"""
import argparse
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wp_common import BOM, LOC, MOD, REPLACE, effective, entries, strip_comments  # noqa: E402

HERE = Path(__file__).resolve().parent
OVERRIDES = json.loads((HERE / 'text_overrides.json').read_text(encoding='utf-8'))
LINE = re.compile(r'^ ([A-Za-z0-9_.\-]+):0 "(.*)"$')
UNRESOLVED = ('', 'xxx', 'placeholder')


def own_files():
    return sorted(LOC.glob('ac_world_presentation_*.yml')) + sorted(REPLACE.glob('ac_world_presentation_*.yml'))


def check_files():
    problems = []
    others = {path: entries(path) for path in sorted(LOC.glob('*.yml')) + sorted(REPLACE.glob('*.yml'))
              if not path.name.startswith('ac_world_presentation_')}
    allowed = OVERRIDES['replaced_developer_notes']
    seen_allowed = set()
    for path in own_files():
        raw = path.read_bytes()
        name = path.relative_to(LOC).as_posix()
        if not raw.startswith(BOM):
            problems.append(name + ': missing UTF-8 BOM')
        if b'\r' in raw:
            problems.append(name + ': carriage return found; LF line endings required')
        if not raw.endswith(b'\n'):
            problems.append(name + ': no final newline')
        lines = raw[len(BOM):].decode('utf-8').split('\n')
        if lines[0] != 'l_english:':
            problems.append(name + ': first line is not l_english:')
        keys = collections.Counter()
        for number, line in enumerate(lines[1:], 2):
            if not line.strip() or line.startswith(' #'):
                continue
            match = LINE.match(line)
            if not match:
                problems.append('{}:{}: malformed entry'.format(name, number))
                continue
            key, value = match.groups()
            keys[key] += 1
            if value.strip().lower() in UNRESOLVED or value == key:
                problems.append('{}:{}: {} has no real caption'.format(name, number, key))
            if '"' in value:
                problems.append('{}:{}: {} contains a double quote'.format(name, number, key))
            for other, found in others.items():
                if key not in found:
                    continue
                other_name = other.relative_to(LOC).as_posix()
                if name.startswith('replace/') and other_name.startswith('replace/'):
                    problems.append('{}: {} is also defined in {}'.format(name, key, other_name))
                elif not name.startswith('replace/'):
                    problems.append('{}: {} already exists in {}'.format(name, key, other_name))
                elif name == OVERRIDES['file'] and found[key].strip().lower() not in UNRESOLVED:
                    if key in allowed and allowed[key]['previous'] == found[key]:
                        seen_allowed.add(key)
                    else:
                        problems.append('{}: {} would replace existing text in {}: {!r}'.format(name, key, other_name, found[key][:60]))
        problems += ['{}: {} is defined {} times'.format(name, key, count) for key, count in keys.items() if count > 1]
    problems += ['text_overrides.json: {} is listed but not replaced'.format(key) for key in sorted(set(allowed) - seen_allowed)]
    return problems


def reference_gaps():
    """Mirror the reference validator's localisation categories against effective captions."""
    captions = effective()
    focus_ids = set()
    for path in sorted((MOD / 'common' / 'national_focus').glob('*.txt')):
        for line in path.read_text(encoding='utf-8-sig', errors='replace').splitlines():
            match = re.match(r'^\s*id\s*=\s*([A-Za-z0-9_]+)\s*$', re.sub(r'#.*$', '', line))
            if match:
                focus_ids.add(match.group(1))
    event_rows = set()
    for path in sorted((MOD / 'events').glob('*.txt')):
        for number, line in enumerate(path.read_text(encoding='utf-8-sig', errors='replace').splitlines(), 1):
            match = re.match(r'^\s*(?:title|desc|name|custom_effect_tooltip)\s*=\s*([A-Za-z0-9_.\-]+)', re.sub(r'#.*$', '', line))
            if match:
                event_rows.add((match.group(1), path.name, number))
    focus_keys = {key for ident in focus_ids for key in (ident, ident + '_desc')}
    tags = sorted(path.name[:3] for path in (MOD / 'history' / 'countries').glob('*.txt'))
    report = collections.OrderedDict()
    report['missing_focus_localisation'] = sorted(k for k in focus_keys if k not in captions)
    report['empty_focus_localisation'] = sorted(k for k in focus_keys if captions.get(k) == '')
    report['missing_event_localisation'] = sorted('{} ({}:{})'.format(*row) for row in event_rows if row[0] not in captions)
    report['empty_event_localisation'] = sorted('{} ({}:{})'.format(*row) for row in event_rows if captions.get(row[0]) == '')
    report['country_tags_without_name'] = [t for t in tags if t not in captions]
    report['effective_xxx_or_placeholder'] = sorted(k for k, v in captions.items() if v.strip().lower() in ('xxx', 'placeholder'))
    report['strategic_regions_without_caption'] = sorted(
        'STRATEGICREGION_{}'.format(n) for n in sorted(int(p.name.split('-')[0]) for p in (MOD / 'map' / 'strategicregions').glob('*.txt'))
        if captions.get('STRATEGICREGION_{}'.format(n)) in (None, '', 'STRATEGICREGION_{}'.format(n)))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', action='store_true')
    args = parser.parse_args()
    problems = check_files()
    if problems:
        raise SystemExit('\n'.join(problems))
    if args.report:
        report = reference_gaps()
        json.dump(collections.OrderedDict([('counts', {k: len(v) for k, v in report.items()}), ('keys', report)]),
                  sys.stdout, indent=1, ensure_ascii=False)
        return
    files = own_files()
    print('world presentation text: {} files, {} keys, format and ownership checks passed'.format(
        len(files), sum(len(entries(path)) for path in files)))


if __name__ == '__main__':
    main()
