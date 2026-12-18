"""The world presentation checks read the payload named by --mod-root.

The files the checks read are copied to a scratch folder from the payload under test
(`--mod-root`, else the checkout's mod). Every check must pass on the copy. One file per
check is then damaged in the copy: each check must fail on the copy, naming its damaged
file, while it still passes on the payload the copy came from. A check that read the
checkout whatever it was told could do neither. The command lines are the ones
run_checks.py builds, so its forwarding of --mod-root is covered too.

Static only; HOI4 is not launched and nothing outside the scratch folder is written.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_checks  # noqa: E402

SOURCE = run_checks.ROOT / 'mod' / '2985041246'
FOLDERS = ('localisation/english', 'common/country_tags', 'history/countries', 'history/states',
           'map/strategicregions')
FILES = ('descriptor.mod', 'gfx/flags/SET.tga', 'gfx/flags/medium/SET.tga', 'gfx/flags/small/SET.tga')
LOC = 'localisation/english/'
COUNTRIES = LOC + 'ac_world_presentation_countries_l_english.yml'
REGIONS = LOC + 'replace/ac_world_presentation_regions_l_english.yml'
TEXT = LOC + 'replace/ac_world_presentation_text_l_english.yml'
FLAG = 'gfx/flags/small/SET.tga'
IN_PLACE = json.loads((HERE / 'in_place_text.json').read_text(encoding='utf-8'))['files']
IN_PLACE_FILE = sorted(IN_PLACE)[0]
IN_PLACE_KEY = sorted(IN_PLACE[IN_PLACE_FILE])[0]


def stale_caption(path):
    """Change the first caption of a generated localisation file."""
    raw = path.read_bytes()
    changed, count = re.subn(rb'(?m)^( [A-Za-z0-9_.\-]+:0 "[^"\r\n]*)(")', rb'\1 (scratch copy)\2', raw, count=1)
    assert count == 1, path
    path.write_bytes(changed)


def blank_caption(path, key):
    """Put the placeholder back into one caption that apply_in_place.py owns."""
    raw = path.read_bytes()
    pattern = re.compile(rb'(?m)^([ \t]*' + re.escape(key.encode('utf-8')) + rb':\d*[ \t]*")[^"\r\n]*(")')
    changed, count = pattern.subn(rb'\1xxx\2', raw, count=1)
    assert count == 1, (path, key)
    path.write_bytes(changed)


def flip_pixel(path):
    raw = bytearray(path.read_bytes())
    raw[18] ^= 0xFF  # the first pixel byte after the 18-byte TGA header
    path.write_bytes(bytes(raw))


def strip_bom(path):
    raw = path.read_bytes()
    assert raw.startswith(b'\xef\xbb\xbf'), path
    path.write_bytes(raw[3:])


# check label -> (file damaged in the copy, how, text the failing check must print).
# The five files are different and none is an input of another check's comparison.
DAMAGE = {
    'country captions': (COUNTRIES, stale_caption, 'Out of date: mod/2985041246/' + COUNTRIES),
    'strategic region captions': (REGIONS, stale_caption, 'Out of date: mod/2985041246/' + REGIONS),
    'placeholder flag': (FLAG, flip_pixel, 'Out of date: mod/2985041246/' + FLAG),
    'in-place captions': (LOC + IN_PLACE_FILE, lambda path: blank_caption(path, IN_PLACE_KEY),
                          "{}: {} holds 'xxx'".format(IN_PLACE_FILE, IN_PLACE_KEY)),
    'text files': (TEXT, strip_bom, 'missing UTF-8 BOM'),
}


def run_all(mod_root):
    """Run every check but this one on a payload, at the same time: {label: result}."""
    commands = {label: command for label, command in run_checks.commands(mod_root).items()
                if label != run_checks.SELF_TEST}
    with ThreadPoolExecutor(len(commands)) as pool:
        return dict(zip(commands, pool.map(run_checks.run, commands.values())))


def output(result):
    return (result.stdout + result.stderr).strip()


class PayloadSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.copy = Path(cls.scratch.name) / 'payload'
        for folder in FOLDERS:
            shutil.copytree(SOURCE / folder, cls.copy / folder)
        for name in FILES:
            (cls.copy / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / name, cls.copy / name)
        cls.clean = run_all(cls.copy)
        for relative, damage, _ in DAMAGE.values():
            damage(cls.copy / relative)
        cls.damaged = run_all(cls.copy)
        cls.source = run_all(SOURCE)

    def test_every_check_has_a_damage_case(self):
        labels = {label for label, _ in run_checks.CHECKS} - {run_checks.SELF_TEST}
        self.assertEqual(labels, set(DAMAGE), 'add a damage case for each new check')

    def test_every_command_names_the_payload(self):
        for label, command in run_checks.commands(self.copy).items():
            with self.subTest(check=label):
                self.assertEqual(['--mod-root', str(self.copy.resolve())], command[-2:])
        self.assertTrue(all('--mod-root' not in command for command in run_checks.commands().values()))

    def test_checks_pass_on_an_undamaged_copy(self):
        for label, result in self.clean.items():
            with self.subTest(check=label):
                self.assertEqual(0, result.returncode, output(result))

    def test_each_check_fails_on_its_damaged_file_in_the_copy(self):
        for label, result in self.damaged.items():
            with self.subTest(check=label):
                self.assertNotEqual(0, result.returncode, label + ' passed on a damaged copy: it did not read it')
                self.assertIn(DAMAGE[label][2], output(result))

    def test_the_payload_the_copy_came_from_still_passes(self):
        for label, result in self.source.items():
            with self.subTest(check=label):
                self.assertEqual(0, result.returncode, output(result))

    def test_a_folder_that_is_not_a_payload_is_refused(self):
        empty = Path(self.scratch.name) / 'not-a-payload'
        empty.mkdir()
        for label, command in run_checks.commands(empty).items():
            if label == run_checks.SELF_TEST:
                continue
            with self.subTest(check=label):
                result = run_checks.run(command)
                self.assertNotEqual(0, result.returncode)
                self.assertIn('--mod-root is not a mod payload', output(result))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--mod-root', type=Path, help='payload to copy (default: the checkout\'s mod/2985041246)')
    options, remaining = parser.parse_known_args()
    if options.mod_root:
        SOURCE = options.mod_root.resolve()
    unittest.main(argv=[sys.argv[0]] + remaining)
