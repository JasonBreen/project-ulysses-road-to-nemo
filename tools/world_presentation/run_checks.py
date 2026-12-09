"""Run every world presentation check. Static source checks only; HOI4 is not launched.

`--mod-root` names the mod payload to check and is passed to every check. Without it
the checkout's mod/2985041246 is checked.
"""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SELF_TEST = 'payload selection'
CHECKS = (
    ('country captions', ['build_countries.py', '--check']),
    ('strategic region captions', ['build_regions.py', '--check']),
    ('placeholder flag', ['build_flag.py', '--check']),
    ('in-place captions', ['apply_in_place.py', '--check']),
    ('text files', ['check_text.py']),
    # On a scratch copy: each check above reads the payload it is given, not the checkout.
    (SELF_TEST, ['test_mod_root.py']),
)


def commands(mod_root=None):
    """{label: command line} for every check, each told which payload to read."""
    selected = ['--mod-root', str(Path(mod_root).resolve())] if mod_root else []
    return {label: [sys.executable, '-B', str(HERE / command[0]), *command[1:], *selected]
            for label, command in CHECKS}


def run(command):
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--mod-root', type=Path,
                        help='mod payload to check (default: the checkout\'s mod/2985041246)')
    args = parser.parse_args()
    failed = 0
    for label, command in commands(args.mod_root).items():
        result = run(command)
        status = 'PASS' if result.returncode == 0 else 'FAIL'
        failed += result.returncode != 0
        print('{}: {}'.format(label, status))
        if result.returncode:
            print((result.stdout + result.stderr).strip())
    raise SystemExit(1 if failed else 0)


if __name__ == '__main__':
    main()
