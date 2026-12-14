"""Static checks for vanilla scripts that would address Earth map objects.

The mod keeps loading every vanilla ``common/on_actions`` file it does not
override. A vanilla file that adds province modifiers or names province IDs
beyond the Strangereal map runs against the wrong provinces, or against
provinces that do not exist. The 1.19.4 ``14_sea_on_actions.txt`` did this in
``on_startup``, and a new 1991 game crashed on its first daily tick.

N006 reproduced another first-day crash when automatic vanilla events queried
Earth-only states (including SEA_japan_news_events.03's state995). The authored
event collection must replace the vanilla directory, rather than merge with it.

The same holds for the rest of the folder. The vanilla ``00_on_actions.txt``
builds the Kiel and Panama canals on Earth state and province numbers in
``on_startup``, and the DLC files set up Earth countries. Every vanilla file is
therefore overridden: blank where it is Earth-only, trimmed to the general
mechanics where it also carries them.

The mod-side check always runs. The scan of the installed game's files runs
only with ``--reference-game-root`` (or ``ULYSSES_GAME_ROOT``) and reads that
folder without changing it. These are offline checks, not the HOI4 engine.
"""
import argparse
import os
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod/2985041246"
GAME = None

# Vanilla on_actions the mod blanks because they are Earth-only.
BLANKED = (
    "10_toa_on_actions.txt",
    "12_wuw_on_actions.txt",
    "13_goe_on_actions.txt",
    "14_sea_on_actions.txt",
    "15_mun_on_actions.txt",
    "16_taog_on_actions.txt",
    "17_ttbe_on_actions.txt",
)
# Vanilla on_actions the mod cuts down to general mechanics (commander wounds,
# doctrine effects, operative handling). They must stay free of startup setup,
# event calls, country tags and numbered states.
TRIMMED = ("00_on_actions.txt", "05_lar_on_actions.txt")
DESCRIPTORS = ("descriptor.mod", "ProjectUlysses.mod", "../2985041246.mod")
PROVINCE_CONTEXT = re.compile(
    r"province\s*=\s*\{[^}]*\}|province\s*=\s*\d+|provinces\s*=\s*\{[^}]*\}|(?:prioritize_)?location\s*=\s*\d+"
)


def uncommented(path):
    return re.sub(r"#[^\n]*", "", path.read_text(encoding="utf-8-sig", errors="replace"))


def highest_province(mod):
    ids = []
    for line in (mod / "map/definition.csv").read_text(encoding="utf-8-sig", errors="replace").splitlines():
        field = line.split(";", 1)[0].strip()
        if field.isdigit():
            ids.append(int(field))
    return max(ids)


def hazards(path, limit):
    """Province modifiers and province IDs beyond the mod map in one vanilla file."""
    text = uncommented(path)
    beyond = sorted({int(n) for m in PROVINCE_CONTEXT.finditer(text) for n in re.findall(r"\d+", m[0]) if int(n) > limit})
    found = []
    if "add_province_modifier" in text:
        found.append("add_province_modifier")
    if beyond:
        found.append("province IDs beyond %d: %s" % (limit, ", ".join(map(str, beyond[:8]))))
    return found


def numbered_scopes(text):
    """Blocks keyed by a bare number, other than random_list weights: state scopes."""
    found, stack = [], []
    for key, brace in re.findall(r"([A-Za-z_0-9:.@]+)\s*=\s*\{|([{}])", text):
        if brace == "}":
            if stack:
                stack.pop()
            continue
        if key.isdigit() and (not stack or stack[-1] != "random_list"):
            found.append(key)
        stack.append(key if not brace else "")
    return found


class ModOverrides(unittest.TestCase):
    def test_authored_events_replace_earth_event_directory_in_every_descriptor(self):
        for path in (MOD / 'descriptor.mod', MOD / 'ProjectUlysses.mod',
                     MOD.parent / (MOD.name + '.mod')):
            with self.subTest(descriptor=path.name):
                self.assertRegex(uncommented(path), r'(?m)^replace_path\s*=\s*"events"\s*$')

    def test_every_descriptor_replaces_the_same_folders(self):
        # The launcher may read any of the three. A folder replaced in only one
        # of them merges vanilla content back in under the others.
        paths = {name: sorted(re.findall(r'(?m)^replace_path\s*=\s*"([^"]+)"\s*$', uncommented(MOD / name)))
                 for name in DESCRIPTORS}
        first = paths[DESCRIPTORS[0]]
        self.assertIn("common/ai_templates", first)
        self.assertIn("common/ai_equipment", first)
        for name in DESCRIPTORS[1:]:
            with self.subTest(descriptor=name):
                self.assertEqual(first, paths[name])

    def test_mod_event_calls_do_not_depend_on_removed_vanilla_definitions(self):
        # Consume quoted strings/comments before looking for syntax. Descriptions
        # and comments containing event-shaped examples are not event consumers.
        token = re.compile(r'"(?:\\.|[^"\\])*"|#[^\n]*|[A-Za-z_][A-Za-z0-9_.]*|[={}0-9]+')
        def code(path):
            return ' '.join(m[0] for m in token.finditer(path.read_text(encoding='utf-8-sig'))
                            if not m[0].startswith(('"', '#')))
        declarations = '\n'.join(code(p) for p in (MOD / 'events').glob('*.txt'))
        definitions = set(re.findall(r'\bid\s*=\s*([A-Za-z0-9_]+\.\d+)\b', declarations))
        self.assertTrue(definitions)
        unresolved = []
        for folder in ('common', 'events', 'history'):
            for path in (MOD / folder).rglob('*.txt'):
                for ident in re.findall(r'\b(?:country_event|news_event)\s*=\s*(?:\{\s*(?:id\s*=\s*)?)?([A-Za-z0-9_]+\.\d+)\b', code(path)):
                    if ident not in definitions:
                        unresolved.append((path.relative_to(MOD).as_posix(), ident))
        self.assertEqual([], unresolved)

    def test_earth_only_startup_files_are_blank(self):
        for name in BLANKED:
            with self.subTest(name=name):
                path = MOD / "common/on_actions" / name
                self.assertTrue(path.exists(), name + " must override the vanilla file")
                self.assertEqual("on_actions={}", re.sub(r"\s+", "", uncommented(path)))

    def test_trimmed_files_keep_only_general_mechanics(self):
        for name in TRIMMED:
            with self.subTest(name=name):
                path = MOD / "common/on_actions" / name
                self.assertTrue(path.exists(), name + " must override the vanilla file")
                text = uncommented(path)
                self.assertNotIn("on_startup", text)
                self.assertNotRegex(text, r"_event\s*=")
                self.assertEqual([], numbered_scopes(text))
                self.assertEqual([], PROVINCE_CONTEXT.findall(text))
                # ROOT, FROM, PREV, OWNER and the like are scopes, not tags. Any
                # other three-letter capital word would be a country tag.
                words = set(re.findall(r"\b[A-Z][A-Z0-9]{2}\b", text)) - {"NOT"}
                self.assertEqual(set(), words)

    def test_dynamic_civil_war_tags_have_definition_files(self):
        # common/countries is replaced, so the installed D01-D75 files do not load.
        targets = set(re.findall(r'(?m)^\s*D\d\d\s*=\s*"countries/([^"]+)"',
                                 uncommented(MOD / "common/country_tags/zz_dynamic_countries.txt")))
        self.assertTrue(targets)
        missing = sorted(name for name in targets if not (MOD / "common/countries" / name).exists())
        self.assertEqual([], missing)

    def test_province_limit_is_read_from_the_mod_map(self):
        self.assertEqual(11351, highest_province(MOD))


class InstalledGame(unittest.TestCase):
    def setUp(self):
        root = GAME or os.environ.get("ULYSSES_GAME_ROOT")
        if not root:
            self.skipTest("needs --reference-game-root or ULYSSES_GAME_ROOT")
        self.game = Path(root)
        self.folder = self.game / "common/on_actions"
        self.assertTrue(self.folder.is_dir(), "not a HOI4 install: %s" % self.game)
        self.limit = highest_province(MOD)

    def test_loaded_vanilla_on_actions_stay_off_earth_provinces(self):
        problems = {}
        for path in sorted(self.folder.glob("*.txt")):
            if (MOD / "common/on_actions" / path.name).exists():
                continue
            found = hazards(path, self.limit)
            if found:
                problems[path.name] = found
        self.assertEqual({}, problems, "override these vanilla files in mod/2985041246/common/on_actions")

    def test_every_vanilla_on_actions_file_is_overridden(self):
        # A game patch can add a file; it would load in full until it is reviewed.
        loose = sorted(path.name for path in self.folder.glob("*.txt")
                       if not (MOD / "common/on_actions" / path.name).exists())
        self.assertEqual([], loose, "review these and add an override in mod/2985041246/common/on_actions")

    def test_blanked_files_still_exist_in_the_game(self):
        # An override for a file the game no longer ships is dead weight.
        for name in BLANKED + TRIMMED:
            self.assertTrue((self.folder / name).exists(), name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mod-root", type=Path, default=MOD)
    parser.add_argument("--reference-game-root", type=Path)
    args, remaining = parser.parse_known_args()
    MOD = args.mod_root.resolve()
    GAME = args.reference_game_root
    unittest.main(argv=[sys.argv[0]] + remaining)
