"""Write the captions in in_place_text.json over their existing lines in replace/ files.

Only the value between the quotes of each listed key changes. Every other byte of the
inherited file, including its BOM, comments and line endings, is preserved. `--check`
fails when a listed key does not hold its listed value.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wp_common import LOC  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / 'in_place_text.json').read_text(encoding='utf-8'))


def apply(check):
    changed, problems = [], []
    for relative, wanted in DATA['files'].items():
        path = LOC / relative
        raw = path.read_bytes()
        text = raw.decode('utf-8')
        for key, value in wanted.items():
            if '"' in value or '\n' in value:
                raise ValueError('Unsupported character in caption for ' + key)
            pattern = re.compile(r'(?m)^([ \t]*' + re.escape(key) + r':\d*[ \t]*")(.*)("[ \t]*\r?)$')
            matches = pattern.findall(text)
            if len(matches) != 1:
                problems.append('{}: {} is defined {} times'.format(relative, key, len(matches)))
                continue
            if matches[0][1] != value:
                if check:
                    problems.append('{}: {} holds {!r}'.format(relative, key, matches[0][1]))
                else:
                    text = pattern.sub(lambda m: m.group(1) + value + m.group(3), text)
                    changed.append(key)
        if not check and text.encode('utf-8') != raw:
            path.write_bytes(text.encode('utf-8'))
    if problems:
        raise SystemExit('\n'.join(problems))
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    changed = apply(args.check)
    total = sum(len(v) for v in DATA['files'].values())
    print('in-place captions: {} keys in {} files'.format(total, len(DATA['files'])))
    print('rewritten: {}'.format(len(changed)) if changed else 'up to date')


if __name__ == '__main__':
    main()
