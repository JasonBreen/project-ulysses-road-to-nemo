"""Every land technology a script names must resolve to a definition.

A land technology identifier is one defined by the installed game's
``common/technologies/infantry.txt``, ``armor.txt`` or ``artillery.txt``, or by
the three quarantined archive files of the same names in
``inventory/inherited-legacy/common/technologies``. Those two sets are the
vanilla tree that loads today and the original mod's 1973-2004 tree that will
replace it. An identifier in neither set is outside this check.

A reference is one of these script positions, not a bare word:
``set_technology = { ID = 1 }``, ``has_tech = ID``, ``can_research = ID``,
``is_researching_technology = ID``, ``add_tech_bonus = { technology = ID }``,
``ai_strategy = { type = research_tech id = ID }`` and, inside technology
files, ``dependencies``, ``leads_to_tech``, ``xor`` and ``sub_technologies``.
Technology categories and AI roles reuse words such as ``infantry_weapons``
and ``marines``; they are not technology positions.

A reference resolves when the identifier is defined by a mod technology file,
or by one of the three installed files while the mod does not shadow it. The
mod-side check reads every ``*.txt`` under the mod's ``common``, ``events``
and ``history``, and the foundations in ``tools/land_program/land_content.py``.
It takes the installed identifiers from
``tools/land_program/era1991_baseline.json`` and always runs.

With ``--reference-game-root`` (or ``ULYSSES_GAME_ROOT``) the installed files
are read as well, without changing them: the recorded identifiers must match
them, and every land technology named by an installed ``common`` script that
still loads must resolve. An installed file still loads unless its folder is a
``replace_path`` in ``descriptor.mod`` (that folder only, not its subfolders)
or the mod has a file at the same relative path. Only loose files are read;
installed OOB files run only when a country history names them.

Unresolved identifiers are reported under the file that names them. These are
offline checks, not the HOI4 engine.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / 'mod/2985041246'
GAME = None
sys.path.insert(0, str(ROOT / 'tools/land_program'))
import era1991_baseline as baseline
import land_content
import technical

TECH_DIR = baseline.TECH_DIR
LAND_FILES = baseline.LAND_FILES
# Installed folders named in the plan for this check. All of installed
# ``common`` is scanned; these are reported by name.
NAMED_FOLDERS = ('scripted_effects', 'scripted_localisation', 'doctrines', 'factions', 'raids', 'on_actions')


def recorded_installed():
    """{file name: identifiers} for the three installed files, from the baseline."""
    files = json.loads(baseline.read(baseline.BASELINE))['installed']['land_files']
    return {name: list(files[name]['technology_ids']) for name in LAND_FILES}


def archive_ids():
    return {name: baseline.technology_ids(baseline.ARCHIVE / name) for name in LAND_FILES}


def land_ids(installed):
    return {ident for files in (installed, archive_ids()) for name in LAND_FILES for ident in files[name]}


def mod_definitions(mod):
    """{identifier: [mod technology files defining it]}."""
    found = {}
    for path in sorted((mod / TECH_DIR).glob('*.txt')):
        for ident in baseline.technology_ids(path):
            found.setdefault(ident, []).append(path.name)
    return found


def effective_definitions(mod, installed):
    """Identifiers with a definition that loads: mod files, then unshadowed installed files."""
    defined = set(mod_definitions(mod))
    if TECH_DIR not in baseline.replace_paths(mod):
        for name in LAND_FILES:
            if not (mod / TECH_DIR / name).exists():
                defined.update(installed[name])
    return defined


def foundations():
    """Technologies the 2006-2020 land programme builds on, by where land_content.py names them."""
    named = {'FAMILIES[%s].foundations' % family.id: set(family.foundations) for family in land_content.FAMILIES}
    named['AI_TARGET_TECHS'] = set(land_content.AI_TARGET_TECHS)
    return named


def unresolved(found, defined):
    return {relative: {ident: sorted(positions) for ident, positions in sorted(idents.items()) if ident not in defined}
            for relative, idents in sorted(found.items()) if set(idents) - defined}


def report(missing):
    lines = ['Unresolved land technology references, by referencing file:']
    for relative, idents in missing.items():
        lines.append('  ' + relative)
        lines.extend('    %s (%s)' % (ident, ', '.join(positions)) for ident, positions in idents.items())
    return '\n'.join(lines)


class Scanner(unittest.TestCase):
    SAMPLE = '''
    country_event = { option = { set_technology = { antiair_1 = 1 popup = no }
        add_tech_bonus = { bonus = 1 category = infantry_weapons technology = main_battle_tank_2 } } }
    available = { OR = { has_tech = mrap1 can_research = ifv2 } NOT = { is_researching_technology = imv2 } }
    ai_strategy = { type = research_tech id = spg_artillery_1 value = 5 }
    ai_strategy = { type = role_ratio id = marines value = 2 }
    research_bonus = { infantry_weapons = 0.1 }
    role = paratroopers
    } }
    has_tech = infantry_at
    '''
    TECHNOLOGY = '''
    technologies = { a = { path = { leads_to_tech = antiair_2 } dependencies = { antiair_3 = 1 }
        xor = { antiair_4 } sub_technologies = { antiair_5 } categories = { infantry_weapons } } }
    '''

    def test_only_technology_positions_are_references(self):
        found = sorted(baseline.tech_references(baseline.lenient(self.SAMPLE)))
        self.assertEqual([
            ('add_tech_bonus', 'main_battle_tank_2'), ('ai_strategy research_tech', 'spg_artillery_1'),
            ('can_research', 'ifv2'), ('has_tech', 'infantry_at'), ('has_tech', 'mrap1'),
            ('is_researching_technology', 'imv2'), ('set_technology', 'antiair_1')], found)

    def test_technology_file_links_are_references_only_in_technology_files(self):
        nodes = baseline.lenient(self.TECHNOLOGY)
        self.assertEqual([('dependencies', 'antiair_3'), ('leads_to_tech', 'antiair_2'),
                          ('sub_technologies', 'antiair_5'), ('xor', 'antiair_4')],
                         sorted(baseline.tech_references(nodes, True)))
        self.assertEqual([], list(baseline.tech_references(nodes)))
        self.assertEqual(['a'], [key for key, _, body in nodes[0][2] if isinstance(body, list)])

    def test_unbalanced_braces_do_not_hide_later_statements(self):
        self.assertIn(('has_tech', 'infantry_at'), list(baseline.tech_references(baseline.lenient(self.SAMPLE))))

    def test_an_undefined_identifier_is_reported_under_its_file(self):
        found = {'events/x.txt': {'antiair_1': {'set_technology'}, 'gw_artillery': {'has_tech'}}}
        missing = unresolved(found, {'gw_artillery'})
        self.assertEqual({'events/x.txt': {'antiair_1': ['set_technology']}}, missing)
        self.assertIn('events/x.txt\n    antiair_1 (set_technology)', report(missing))


class Repository(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.installed = recorded_installed()
        cls.land = land_ids(cls.installed)
        cls.defined = effective_definitions(MOD, cls.installed)
        cls.found = baseline.script_references(baseline.mod_scripts(MOD), MOD, cls.land)

    def test_archive_tree_is_the_expected_three_files(self):
        archive = archive_ids()
        self.assertEqual({'infantry.txt': 41, 'armor.txt': 38, 'artillery.txt': 32},
                         {name: len(ids) for name, ids in archive.items()})
        every = [ident for name in LAND_FILES for ident in archive[name]]
        self.assertEqual(len(every), len(set(every)), 'an archive identifier is defined twice')

    def test_baseline_shadowing_matches_the_mod(self):
        files = json.loads(baseline.read(baseline.BASELINE))['installed']['land_files']
        for name in LAND_FILES:
            with self.subTest(file=name):
                self.assertEqual((MOD / TECH_DIR / name).exists(), files[name]['shadowed_by_mod'])

    def test_scan_sees_the_reference_positions_in_use(self):
        positions = {position for idents in self.found.values() for seen in idents.values() for position in seen}
        self.assertLessEqual({'set_technology', 'has_tech', 'add_tech_bonus', 'dependencies'}, positions)
        self.assertGreater(len([name for name in self.found if name.startswith('history/countries/')]), 50)

    def test_mod_script_references_resolve(self):
        missing = unresolved(self.found, self.defined)
        self.assertEqual({}, missing, report(missing))

    def test_land_programme_foundations_resolve(self):
        # Every foundation must be defined, whether or not it is a land identifier.
        defined = self.defined
        missing = {where: sorted(idents - defined) for where, idents in foundations().items() if idents - defined}
        self.assertEqual({}, missing, 'tools/land_program/land_content.py names undefined technologies')


class OfflineResolver(unittest.TestCase):
    """Without the installed game the baseline must fail where a live run would.

    It may take recorded facts only for an installed file that still loads, and
    only when the parent missing from a mod definition is one the capture
    recorded as installed.
    """

    # The folder the resolver reads each kind's definitions from.
    FOLDERS = {'equipment': 'common/units/equipment', 'modules': 'common/units/equipment/modules',
               'subunits': 'common/units'}

    @classmethod
    def setUpClass(cls):
        cls.recorded = json.loads(baseline.read(baseline.BASELINE))

    def build(self, replaced=(), engine=None):
        """The offline baseline with extra replaced folders or a substituted engine class."""
        folders = baseline.replaced_folders(baseline.MOD) | set(replaced)
        carried = []
        with mock.patch.object(technical, 'replaced_folders', return_value=folders), \
                mock.patch.object(baseline, 'RecordedEngine', engine or baseline.RecordedEngine):
            return baseline.build(None, self.recorded, carried), carried

    def test_recorded_facts_reproduce_the_baseline(self):
        value, carried = self.build()
        self.assertEqual(baseline.render(self.recorded), baseline.render(value))
        self.assertTrue(carried, 'no mod definition inherits from an installed parent; the carry rule is untested')

    def test_replaced_technology_folder_drops_the_installed_tree(self):
        # replace_path="common/technologies" stops every installed technology file loading,
        # whether or not the mod ships a file of the same name.
        self.assertTrue(any(row['technology_layer'] == 'installed'
                            for kind in ('equipment', 'modules', 'subunits')
                            for row in self.recorded['items'][kind].values()))
        value, _ = self.build(replaced=[TECH_DIR])
        self.assertEqual(0, value['summary']['technologies']['installed'])
        layers = {row['technology_layer'] for kind in ('equipment', 'modules', 'subunits')
                  for row in value['items'][kind].values()}
        self.assertNotIn('installed', layers)

    def test_replaced_definition_folders_drop_installed_items(self):
        for kind in ('modules', 'subunits'):
            with self.subTest(kind=kind):
                self.assertTrue(any(row['definition']['layer'] == 'installed'
                                    for row in self.recorded['items'][kind].values()))
                value, _ = self.build(replaced=[self.FOLDERS[kind]])
                self.assertEqual({'mod'}, {row['definition']['layer'] for row in value['items'][kind].values()})

    def test_parent_in_a_replaced_folder_is_not_carried(self):
        # The carried definitions are mod equipment with an installed parent. Once the
        # equipment folder is replaced that parent cannot load, so nothing excuses it.
        with self.assertRaisesRegex(ValueError, 'does not record as an installed definition that still loads'):
            self.build(replaced=[self.FOLDERS['equipment']])

    def rewired(self, ident, parent):
        """An offline engine class in which one mod equipment definition names another parent."""
        class Rewired(baseline.RecordedEngine):
            def __init__(self, recorded):
                super().__init__(recorded)
                body = [node for node in self.equipment[ident] if node[0] not in ('parent', 'archetype')]
                self.equipment[ident] = [['parent', '=', parent]] + body
        return Rewired

    def test_every_carried_parent_is_a_recorded_installed_definition(self):
        recorded = self.recorded['installed']['inherited_definitions']['equipment']
        engine = baseline.RecordedEngine(self.recorded)
        _, carried = self.build()
        for ident in carried:
            with self.subTest(ident=ident), self.assertRaises(KeyError) as missing:
                engine.resolve(ident, engine.equipment, engine.eq_files)
            self.assertIn(missing.exception.args[0], recorded)
        for parent, files in recorded.items():
            self.assertNotIn(parent, engine.equipment, parent + ' is recorded as installed but the mod defines it')
            self.assertTrue(files and all(name.startswith(self.FOLDERS['equipment'] + '/') for name in files))

    def test_misspelt_parent_is_not_carried(self):
        # A self-contained mod definition rewired to a parent nobody defines used to keep its recorded facts.
        rows = self.recorded['items']['equipment']
        _, carried = self.build()
        ident = next(ident for ident in sorted(rows) if rows[ident]['definition']['layer'] == 'mod' and ident not in carried)
        with self.assertRaisesRegex(ValueError, ident + ' inherits from zz_nonexistent_parent'):
            self.build(engine=self.rewired(ident, 'zz_nonexistent_parent'))

    def test_carried_definition_with_a_misspelt_parent_is_not_carried(self):
        _, carried = self.build()
        with self.assertRaisesRegex(ValueError, carried[0] + ' inherits from zz_nonexistent_parent'):
            self.build(engine=self.rewired(carried[0], 'zz_nonexistent_parent'))

    def test_parent_the_mod_no_longer_defines_is_not_carried(self):
        # A deleted mod parent is missing from the catalogue too, but it was never an installed definition.
        engine = baseline.RecordedEngine(self.recorded)
        _, carried = self.build()
        child, parent = next((ident, name) for ident in carried
                             for name in [baseline.get(engine.equipment[ident], 'parent')] if name in engine.equipment)

        class Deleted(baseline.RecordedEngine):
            def __init__(self, recorded):
                super().__init__(recorded)
                del self.equipment[parent]

        with self.assertRaisesRegex(ValueError, child + ' inherits from ' + parent):
            self.build(engine=Deleted)

    def test_capture_finds_the_installed_parent_of_a_mod_definition(self):
        # The live half of the same rule, over stand-in installed files: a plain parent and a role duplicate.
        with tempfile.TemporaryDirectory() as folder:
            game = Path(folder)
            (game / self.FOLDERS['equipment']).mkdir(parents=True)
            (game / self.FOLDERS['equipment'] / 'zz_base.txt').write_text(
                'equipments = { zz_base = { is_archetype = yes } zz_base_1 = { archetype = zz_base } }\n', encoding='utf-8')
            (game / self.FOLDERS['equipment'] / 'zz_roles.txt').write_text(
                'duplicate_archetypes = { zz_role = { archetype = zz_base } }\n', encoding='utf-8')
            engine = technical.Engine.__new__(technical.Engine)
            engine.reference, engine.used, engine.replaced = game, {}, set()
            engine.equipment, engine.eq_files = engine.catalog(self.FOLDERS['equipment'], 'equipments', 'duplicate_archetypes')
            rows = self.recorded['items']['equipment']
            own = next(ident for ident in sorted(rows) if rows[ident]['definition']['layer'] == 'mod')
            keep = [node for node in engine.equipment[own] if node[0] not in ('parent', 'archetype')]
            for parent, files in (('zz_base_1', ['zz_base.txt']), ('zz_role_1', ['zz_base.txt', 'zz_roles.txt'])):
                with self.subTest(parent=parent):
                    engine.equipment[own] = [['parent', '=', parent]] + keep
                    self.assertEqual((parent, [self.FOLDERS['equipment'] + '/' + name for name in files]),
                                     baseline.installed_parent(engine, engine.equipment, engine.eq_files, own))
            engine.equipment[own] = keep
            self.assertIsNone(baseline.installed_parent(engine, engine.equipment, engine.eq_files, own))

    def test_live_catalogue_skips_a_replaced_installed_folder(self):
        # The same rule in the resolver every start generator uses, over a stand-in installed folder.
        with tempfile.TemporaryDirectory() as folder:
            game = Path(folder)
            (game / TECH_DIR).mkdir(parents=True)
            (game / TECH_DIR / 'zz_installed_only.txt').write_text(
                'technologies = { zz_installed_only_tech = { start_year = 1900 } }\n', encoding='utf-8')
            engine = technical.Engine.__new__(technical.Engine)
            engine.reference, engine.used, engine.replaced = game, {}, set()
            self.assertIn('zz_installed_only_tech', engine.catalog(TECH_DIR, 'technologies')[0])
            engine.replaced = {TECH_DIR}
            found, files = engine.catalog(TECH_DIR, 'technologies')
            self.assertNotIn('zz_installed_only_tech', found)
            self.assertTrue(found)
            self.assertTrue(all(path.is_relative_to(baseline.MOD) for path in files.values()))

    def test_definition_cycle_is_reported(self):
        rows = self.recorded['items']['equipment']
        ident = next(ident for ident in sorted(rows) if rows[ident]['definition']['layer'] == 'mod')

        class Cyclic(baseline.RecordedEngine):
            def __init__(self, recorded):
                super().__init__(recorded)
                body = [node for node in self.equipment[ident] if node[0] not in ('parent', 'archetype')]
                self.equipment[ident] = [['parent', '=', ident]] + body

        with self.assertRaisesRegex(ValueError, 'Cyclic primary definition: ' + ident):
            self.build(engine=Cyclic)


class InstalledGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = GAME or os.environ.get('ULYSSES_GAME_ROOT')
        if not root:
            raise unittest.SkipTest('needs --reference-game-root or ULYSSES_GAME_ROOT')
        cls.game = Path(root)
        if not (cls.game / TECH_DIR).is_dir():
            raise AssertionError('not a HOI4 install: %s' % cls.game)
        cls.installed = {name: baseline.technology_ids(cls.game / TECH_DIR / name) for name in LAND_FILES}
        cls.land = land_ids(cls.installed)
        cls.loading = list(baseline.still_loading(cls.game, MOD))
        cls.found = baseline.script_references(cls.loading, cls.game, cls.land)

    def test_recorded_identifiers_match_the_installed_files(self):
        files = json.loads(baseline.read(baseline.BASELINE))['installed']['land_files']
        for name in LAND_FILES:
            with self.subTest(file=name):
                self.assertEqual(self.installed[name], files[name]['technology_ids'],
                                 're-capture tools/land_program/era1991_baseline.json')
                self.assertEqual(baseline.digest(self.game / TECH_DIR / name), files[name]['sha256'])

    def test_named_folders_are_covered_by_the_loading_rule(self):
        # Each folder either still supplies files to the scan or is fully replaced or shadowed.
        replaced = baseline.replace_paths(MOD)
        for folder in NAMED_FOLDERS:
            with self.subTest(folder=folder):
                shipped = sorted((self.game / 'common' / folder).rglob('*.txt'))
                self.assertTrue(shipped, 'the installed game no longer ships common/' + folder)
                loading = [path for path in self.loading if path.is_relative_to(self.game / 'common' / folder)]
                skipped = [path for path in shipped if path not in loading]
                for path in skipped:
                    relative = path.relative_to(self.game)
                    self.assertTrue(relative.parent.as_posix() in replaced or (MOD / relative).exists(), relative)

    def test_installed_script_references_resolve(self):
        defined = effective_definitions(MOD, self.installed)
        missing = unresolved(self.found, defined)
        self.assertEqual({}, missing, report(missing))

    def test_report_installed_references(self):
        # Printed for the record; the anchors the restored tree will need come from this list.
        archive = {ident for ids in archive_ids().values() for ident in ids}
        own = {TECH_DIR + '/' + name for name in LAND_FILES}
        outside = {relative: idents for relative, idents in self.found.items() if relative not in own}
        named = {ident for idents in outside.values() for ident in idents}
        print('\nInstalled common scripts that still load: %d files; %d name a land technology.' % (
            len(self.loading), len(outside)))
        for folder in NAMED_FOLDERS:
            loading = [path for path in self.loading if path.is_relative_to(self.game / 'common' / folder)]
            naming = [relative for relative in outside if relative.startswith('common/%s/' % folder)]
            print('  common/%s: %d still load, %d name a land technology' % (folder, len(loading), len(naming)))
        print('Land technologies they name that the archive tree does not define (%d):' % len(named - archive))
        for ident in sorted(named - archive):
            print('  %s: %s' % (ident, ', '.join(sorted(relative for relative, idents in outside.items() if ident in idents))))
        self.assertTrue(outside)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mod-root', type=Path, default=MOD)
    parser.add_argument('--reference-game-root', type=Path)
    args, remaining = parser.parse_known_args()
    MOD = args.mod_root.resolve()
    GAME = args.reference_game_root
    unittest.main(argv=[sys.argv[0]] + remaining)
