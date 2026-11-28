"""Run every world presentation check. Static source checks only; HOI4 is not launched."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHECKS = (
    ('country captions', ['build_countries.py', '--check']),
    ('strategic region captions', ['build_regions.py', '--check']),
    ('placeholder flag', ['build_flag.py', '--check']),
    ('in-place captions', ['apply_in_place.py', '--check']),
    ('text files', ['check_text.py']),
)


def main():
    failed = 0
    for label, command in CHECKS:
        result = subprocess.run([sys.executable, '-B', str(HERE / command[0]), *command[1:]],
                                cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
        status = 'PASS' if result.returncode == 0 else 'FAIL'
        failed += result.returncode != 0
        print('{}: {}'.format(label, status))
        if result.returncode:
            print((result.stdout + result.stderr).strip())
    raise SystemExit(1 if failed else 0)


if __name__ == '__main__':
    main()
