"""Give every unnamed strategic region a provisional caption from existing state captions.

Reads map/strategicregions and history/states without changing them and writes one
English replacement file. `--check` fails when the committed file is out of date.
`--report` prints the derivation of every caption as JSON.
"""
import argparse
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wp_common import ROOT, MOD, REPLACE, effective, entries, render, strip_comments, write_or_check  # noqa: E402

HERE = Path(__file__).resolve().parent
RULES = json.loads((HERE / 'region_rules.json').read_text(encoding='utf-8'))
OUTPUT = RULES['output']
OUTPUT_NAME = 'replace/' + Path(OUTPUT).name
NUMBERED_ZONE = re.compile(r'^(Sea )?Zone \d+$')
UNRESOLVED = re.compile(r'^(|X+|STATE_\d+)$', re.IGNORECASE)


def _block(text, name):
    match = re.search(r'\b' + name + r'\s*=\s*\{([^}]*)\}', text)
    return match.group(1) if match else ''


def states():
    found = {}
    for path in sorted((MOD / 'history' / 'states').glob('*.txt')):
        text = strip_comments(path.read_text(encoding='utf-8-sig', errors='replace'))
        state_id = int(re.search(r'\bid\s*=\s*(\d+)', text).group(1))
        key = re.search(r'\bname\s*=\s*"?([A-Za-z0-9_]+)"?', text).group(1)
        owner = re.search(r'\bowner\s*=\s*([A-Z0-9]{3})\b', text)
        found[state_id] = dict(key=key, owner=owner.group(1) if owner else None,
                               provinces=[int(p) for p in _block(text, 'provinces').split()])
    return found


def regions():
    found = {}
    for path in sorted((MOD / 'map' / 'strategicregions').glob('*.txt')):
        text = strip_comments(path.read_text(encoding='utf-8-sig', errors='replace'))
        region_id = int(re.search(r'\bid\s*=\s*(\d+)', text).group(1))
        key = re.search(r'\bname\s*=\s*"?([A-Za-z0-9_]+)"?', text).group(1)
        stem = path.stem.split('-', 1)[1].strip() if '-' in path.stem else path.stem.strip()
        if region_id in found:
            raise ValueError('Duplicate strategic region id {}'.format(region_id))
        found[region_id] = dict(key=key, file=path.name, stem=stem,
                                provinces=[int(p) for p in _block(text, 'provinces').split()])
    return found


def derive():
    """Return ordered rows describing each region in scope and its derived caption."""
    captions = effective(skip=[OUTPUT_NAME])
    state_data = states()
    province_state = {p: sid for sid, row in state_data.items() for p in row['provinces']}
    skipped = {int(k): v for k, v in RULES['skipped_state_captions']['states'].items()}
    for state_id, expected in skipped.items():
        actual = captions.get(state_data[state_id]['key'])
        if actual != expected:
            raise ValueError('State {} caption changed from {!r} to {!r}; review region_rules.json'.format(state_id, expected, actual))
    catch_all = {int(k) for k in RULES['catch_all_regions']}
    rows = []
    for region_id, region in sorted(regions().items()):
        current = captions.get(region['key'])
        if current not in (None, '', region['key']):
            continue
        counts = collections.Counter(province_state[p] for p in region['provinces'] if p in province_state)
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        row = dict(region=region_id, key=region['key'], file=region['file'], previous=current,
                   provinces=len(region['provinces']), state_provinces=sum(counts.values()))
        usable = [(sid, n) for sid, n in ranked
                  if sid not in skipped and not UNRESOLVED.match(captions.get(state_data[sid]['key'], ''))]
        if region_id in catch_all:
            row.update(rule='catch_all', value='Region {}'.format(region_id))
        elif region['stem'] not in RULES['descriptive_file_name_exclusions'] and not NUMBERED_ZONE.match(region['stem']):
            row.update(rule='inherited_file_name', value=region['stem'])
        elif usable:
            state_id, size = usable[0]
            row.update(rule='largest_state', state=state_id, state_key=state_data[state_id]['key'],
                       state_provinces_in_region=size, owner=state_data[state_id]['owner'],
                       value=captions[state_data[state_id]['key']])
            passed = [sid for sid, _ in ranked[:ranked.index((state_id, size))]]
            if passed:
                row['passed_over_states'] = passed
        elif ranked:
            owners = collections.Counter()
            for sid, n in ranked:
                owners[state_data[sid]['owner']] += n
            owner = sorted(owners.items(), key=lambda item: (-item[1], item[0]))[0][0]
            if owner not in captions:
                raise ValueError('Owner {} of region {} has no country name'.format(owner, region_id))
            row.update(rule='owner_fallback', owner=owner, passed_over_states=[sid for sid, _ in ranked],
                       value='{} Region {}'.format(captions[owner], region_id))
        else:
            row.update(rule='sea_zone', value='Sea Zone {}'.format(region_id))
        rows.append(row)
    in_scope = {row['key'] for row in rows}
    existing = collections.Counter(v for k, v in captions.items() if k.startswith('STRATEGICREGION_') and k not in in_scope)
    labels = collections.Counter(row['value'] for row in rows)
    clashes = sorted(v for v, n in labels.items() if n > 1 or existing[v])
    if clashes:
        raise ValueError('Region captions are not unique: ' + ', '.join(clashes))
    for path in sorted(REPLACE.glob('*.yml')):
        if 'replace/' + path.name != OUTPUT_NAME and in_scope & set(entries(path)):
            raise ValueError('Another replacement file already owns region keys: ' + path.name)
    return rows


def build():
    rows = derive()
    comments = ['Provisional gameplay captions for strategic regions that had no English name.',
                'Generated by tools/world_presentation/build_regions.py from existing state captions; not canonical geography.']
    return {OUTPUT: render([(row['key'], row['value']) for row in rows], comments)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--report', action='store_true')
    args = parser.parse_args()
    if args.report:
        json.dump(derive(), sys.stdout, indent=1, ensure_ascii=False)
        return
    stale = write_or_check(build(), args.check)
    rows = derive()
    rules = collections.Counter(row['rule'] for row in rows)
    print('strategic region captions: {} ({})'.format(len(rows), ', '.join('{} {}'.format(n, r) for r, n in sorted(rules.items()))))
    print('written: ' + ', '.join(stale) if stale else 'up to date')


if __name__ == '__main__':
    main()
