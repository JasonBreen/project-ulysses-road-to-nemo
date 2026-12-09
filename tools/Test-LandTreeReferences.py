"""Every land technology a script names must resolve to a definition.

A land technology identifier is one defined by the installed game's
``common/technologies/infantry.txt``, ``armor.txt`` or ``artillery.txt``, or by
the three quarantined archive files of the same names in
``inventory/inherited-legacy/common/technologies``. Those two sets are the
vanilla tree that loaded until the mod shipped its own three files, and the
original mod's 1973-2004 tree that ``tools/land_program/build_era1991.py`` now
generates in their place. An identifier in neither set is outside this check.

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
It takes the installed identifiers from the frozen capture
``tools/land_program/era1991_baseline.json`` and always runs.

The restored tree has further checks here, all offline: the mod ships a file
for every installed technology file, so none of them loads; visible archive
nodes are dated 1973 to 2005; every link between technologies names a defined
technology; the hidden anchors are in no folder and cannot be researched; the
three nodes that moved out of ``ac_native_compatibility.txt`` are defined once;
every folder root has its gridbox in the research screen; and no contract
still cites an installed technology file that the mod ships.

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
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / 'mod/2985041246'
GAME = None
sys.path.insert(0, str(ROOT / 'tools/land_program'))
import era1991_baseline as baseline
import era1991_content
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
        cls.bodies = {path.name: dict(baseline.technology_bodies(path)) for path in sorted((MOD / TECH_DIR).glob('*.txt'))}

    def test_archive_tree_is_the_expected_three_files(self):
        archive = archive_ids()
        self.assertEqual({'infantry.txt': 41, 'armor.txt': 38, 'artillery.txt': 32},
                         {name: len(ids) for name, ids in archive.items()})
        every = [ident for name in LAND_FILES for ident in archive[name]]
        self.assertEqual(len(every), len(set(every)), 'an archive identifier is defined twice')

    def test_mod_ships_every_installed_technology_file(self):
        # The installed names come from the contract that records every loose installed
        # technology file, and from the capture; the installed run below reads the folder.
        contract = json.loads(baseline.read(baseline.RESEARCH_CONTRACT))['fallback_files']
        names = {Path(relative).name for relative in contract} | set(LAND_FILES)
        self.assertEqual(13, len(names))
        self.assertEqual([], sorted(name for name in names if not (MOD / TECH_DIR / name).exists()))

    def test_every_archive_technology_is_generated_in_its_file(self):
        for name, idents in archive_ids().items():
            with self.subTest(file=name):
                self.assertEqual([], sorted(set(idents) - set(self.bodies[name])))

    def test_visible_archive_nodes_are_dated_1973_to_2005(self):
        archive = {ident for idents in archive_ids().values() for ident in idents}
        checked = 0
        for name in LAND_FILES:
            links = {ident: baseline.tree_links(body) for ident, body in self.bodies[name].items()}
            visible = {ident for ident, row in links.items() if row['folders']}
            visible |= {child for ident in list(visible) for child in links[ident]['sub_technologies']}
            for ident in sorted(visible & archive):
                with self.subTest(technology=ident):
                    year = baseline.get(self.bodies[name][ident], 'start_year')
                    self.assertIsNotNone(year, 'no start_year')
                    self.assertTrue(1973 <= int(year) <= 2005, year)
                    checked += 1
        self.assertEqual(101, checked)

    def test_dependency_graph_is_closed(self):
        # Every link out of the three generated files must name a defined technology, and so
        # must every link from another mod technology file to a land identifier. Links
        # between non-land technologies in other files are outside this check.
        defined = {ident for bodies in self.bodies.values() for ident in bodies}
        missing = {}
        for name, bodies in self.bodies.items():
            for ident, body in bodies.items():
                links = baseline.tree_links(body)
                named = set(links['leads_to'] + links['sub_technologies'] + baseline.listed(body, 'dependencies')
                            + baseline.listed(body, 'xor'))
                gone = sorted(target for target in named - defined if name in LAND_FILES or target in self.land)
                if gone:
                    missing['%s: %s' % (name, ident)] = gone
        self.assertEqual({}, missing, 'technologies link to undefined technologies')

    def test_hidden_anchors_are_hidden_and_never_researchable(self):
        anchors = era1991_content.ANCHORS
        self.assertEqual((8, 11), (len(anchors['granted']), len(anchors['named'])))
        archive = {ident for idents in archive_ids().values() for ident in idents}
        for kind in ('granted', 'named'):
            for ident in anchors[kind]:
                with self.subTest(anchor=ident):
                    homes = [name for name, bodies in self.bodies.items() if ident in bodies]
                    self.assertEqual(1, len(homes), homes)
                    self.assertIn(homes[0], LAND_FILES)
                    self.assertNotIn(ident, archive)
                    body = self.bodies[homes[0]][ident]
                    self.assertEqual([], baseline.tree_links(body)['folders'])
                    self.assertEqual('no', baseline.get(baseline.get(body, 'allow', []), 'always'))
                    enabled = [token for part in baseline.SECTIONS for token in baseline.listed(body, part)]
                    if kind == 'named':
                        self.assertEqual([], enabled, 'a named anchor must enable nothing')

    def test_moved_nodes_are_defined_once_at_their_archive_place(self):
        for ident, name in (('ifv1', 'armor.txt'), ('imv1', 'armor.txt'), ('infantry_manpats', 'infantry.txt')):
            with self.subTest(technology=ident):
                self.assertEqual([name], [home for home, bodies in self.bodies.items() if ident in bodies])
        self.assertEqual({}, self.bodies['ac_native_compatibility.txt'])

    def test_every_folder_root_has_its_gridbox_and_templates(self):
        import build_era1991
        definitions = {ident: baseline.tree_links(body) for bodies in self.bodies.values() for ident, body in bodies.items()}
        boxes, shipped = build_era1991.grids(), build_era1991.templates()
        problems = []
        for folder in build_era1991.LAND_FOLDERS:
            found = build_era1991.roots(definitions, folder)
            self.assertTrue(found, folder)
            problems += ['%s: %s has no %s_tree gridbox' % (folder, ident, ident)
                         for ident in found if ident + '_tree' not in boxes.get(folder, [])]
            problems += ['%s: no %s template' % (folder, name)
                         for name in ('techtree_%s_item' % folder, 'techtree_%s_small_item' % folder) if name not in shipped]
        self.assertEqual([], problems)

    def test_no_contract_cites_an_installed_technology_file_the_mod_ships(self):
        # A contract that still says reference/common/technologies/X for a file the mod ships
        # describes a fallback that no longer loads. Two tools record an installed file on
        # purpose, beside the mod's own; those citations are evidence, not fallbacks. One
        # contract is left as captured: tools/world_starts/legacy_inputs.json pins the hash of
        # tools/world_legacy/primary_contract.json as a component input, and the only way to
        # move that pin is a legacy intake recapture, which also rebases three history
        # receipts and their snapshot texts. Its own checks pass unchanged; its source list
        # still names the three installed land files it was read against.
        legacy = 'tools/world_legacy/primary_contract.json is pinned by tools/world_starts/legacy_inputs.json'
        deliberate = {
            ('tools/world_legacy/primary_contract.json', 'armor.txt'): legacy,
            ('tools/world_legacy/primary_contract.json', 'artillery.txt'): legacy,
            ('tools/world_legacy/primary_contract.json', 'infantry.txt'): legacy,
            ('tools/land_program/primary_contract.json', 'support.txt'):
                'tools/land_program/audit.py PRIMARY_NOTES records the installed file as a syntax reference',
            ('tools/world_starts/foundation.json', 'NSB_armor.txt'):
                'tools/world_starts/placement.py records the installed file beside the blanked mod file',
            ('tools/world_starts/legacy_foundation.json', 'NSB_armor.txt'): 'copied from foundation.json',
            ('tools/world_starts/sustainment.json', 'NSB_armor.txt'): 'copied from foundation.json',
        }
        stale, seen = [], set()
        for path in sorted((ROOT / 'tools').rglob('*.json')):
            relative = path.relative_to(ROOT).as_posix()
            for name in set(re.findall(r'reference/common/technologies/([A-Za-z0-9_]+\.txt)', baseline.read(path))):
                if (MOD / TECH_DIR / name).exists():
                    seen.add((relative, name))
                    if (relative, name) not in deliberate:
                        stale.append('%s cites reference/common/technologies/%s' % (relative, name))
        self.assertEqual([], stale)
        self.assertEqual(set(deliberate), seen, 'a listed exception no longer exists; remove it')

    def test_every_contract_that_reads_the_generated_files_has_a_refresh_receipt(self):
        receipt = json.loads(baseline.read(ROOT / 'tools/land_program/era1991_contract_refresh.json'))
        listed = set(receipt['contracts'])
        self.assertEqual([], sorted(relative for relative in listed if not (ROOT / relative).exists()))
        reading = set()
        for path in sorted((ROOT / 'tools').rglob('*.json')):
            relative = path.relative_to(ROOT).as_posix()
            if relative.startswith('tools/land_program/era1991_'):
                continue
            if re.search(r'"mod/common/technologies/(?:infantry|armor|artillery)\.txt"', baseline.read(path)):
                reading.add(relative)
        self.assertTrue(reading)
        self.assertEqual([], sorted(reading - listed), 'a contract records the generated land files without a receipt')
        for relative, row in receipt['contracts'].items():
            with self.subTest(contract=relative):
                self.assertNotEqual(row['old_sha256'], row['new_sha256'])
                self.assertTrue(row['tool'].startswith('python -B tools/') and row['changes'])
        self.assertFalse(listed & set(receipt['left_as_captured']))

    def test_scan_sees_the_reference_positions_in_use(self):
        positions = {position for idents in self.found.values() for seen in idents.values() for position in seen}
        self.assertLessEqual({'set_technology', 'has_tech', 'add_tech_bonus', 'dependencies', 'leads_to_tech'}, positions)
        self.assertGreater(len([name for name in self.found if name.startswith('history/countries/')]), 50)

    def test_mod_script_references_resolve(self):
        missing = unresolved(self.found, self.defined)
        self.assertEqual({}, missing, report(missing))

    def test_land_programme_foundations_resolve(self):
        # Every foundation must be defined, whether or not it is a land identifier, and a
        # foundation must be researchable: a hidden anchor would close the bridge for good.
        defined = self.defined
        missing = {where: sorted(idents - defined) for where, idents in foundations().items() if idents - defined}
        self.assertEqual({}, missing, 'tools/land_program/land_content.py names undefined technologies')
        anchors = set(era1991_content.ANCHORS['granted']) | set(era1991_content.ANCHORS['named'])
        closed = {where: sorted(idents & anchors) for where, idents in foundations().items() if idents & anchors}
        self.assertEqual({}, closed, 'a land programme foundation is a hidden anchor')


class Generator(unittest.TestCase):
    """What ``build_era1991.py`` says about a node, and when it calls an output stale."""

    @classmethod
    def setUpClass(cls):
        import build_era1991
        cls.build = build_era1991
        cls.loc = {'zz_unit': ('zz_l_english.yml', 1, 'Stand-In Unit')}

    def describe(self, *stats):
        return self.build.sentence('zz_node', [['zz_unit', '=', [list(stat) for stat in stats]]], self.loc)

    def test_a_lowered_stat_is_not_described_as_improved(self):
        self.assertEqual('Raises the soft attack and breakthrough and lowers the reliability and speed of Stand-In Unit.',
                         self.describe(('reliability', '=', '-0.05'), ('soft_attack', '=', '0.05'),
                                       ('maximum_speed', '=', '-0.1'), ('breakthrough', '=', '0.05')))
        self.assertEqual('Lowers the supply use of Stand-In Unit.', self.describe(('supply_consumption', '=', '-0.1')))
        self.assertEqual('Raises the armour of Stand-In Unit.', self.describe(('armor_value', '=', '0.1')))

    def test_terrain_and_unnamed_stats_follow_their_signs(self):
        terrain = lambda amount: ('forest', '=', [['attack', '=', amount]])
        self.assertEqual('Raises the speed and terrain handling of Stand-In Unit.',
                         self.describe(('maximum_speed', '=', '0.1'), terrain('0.05')))
        self.assertEqual('Raises the speed and lowers the terrain handling of Stand-In Unit.',
                         self.describe(('maximum_speed', '=', '0.1'), terrain('-0.05')))
        self.assertEqual('Lowers the performance of Stand-In Unit.', self.describe(('zz_unnamed_stat', '=', '-1')))
        self.assertEqual('Changes the performance of Stand-In Unit.',
                         self.describe(('zz_unnamed_stat', '=', '-1'), ('soft_attack', '=', '1')))
        # A stat written without "=" has no amount to read, so nothing is called a rise.
        self.assertEqual('Changes the performance of Stand-In Unit.',
                         self.describe(('soft_attack', '=', '0.05'), ('hard_attack', None, None), ('0.05', None, None)))
        # Raised for one unit and lowered for another is neither.
        self.assertEqual('Changes the speed of Stand-In Unit.', self.build.sentence('zz_node', [
            ['zz_unit', '=', [['maximum_speed', '=', '0.1']]], ['zz_unit', '=', [['maximum_speed', '=', '-0.1']]]], self.loc))

    def test_shipped_descriptions_match_the_signs_in_the_shipped_technologies(self):
        # Read from the files on disk, not from the generator: a stat a description says is
        # raised is above zero wherever the technology sets it, and one it says is lowered is below.
        words = {word: stat for stat, word in era1991_content.STAT_WORDS.items()}
        loc = self.build.localisation()
        raised = lowered = 0
        for name in LAND_FILES:
            for ident, body in baseline.technology_bodies(MOD / TECH_DIR / name):
                text = loc.get(ident + '_desc', ('', 0, ''))[2]
                signs = {}
                for key, _, value in body:
                    if isinstance(value, list) and key not in baseline.TECH_BLOCKS:
                        for stat, _, amount in value:
                            if isinstance(amount, str):
                                signs.setdefault(stat, set()).add(float(amount) > 0)
                self.assertNotRegex(text, r'(?i)\bimproves the\b', ident)
                for verb, listed in re.findall(r'(?i)\b(raises|lowers) the (.*?)(?= and (?:lowers|changes) the | of )', text):
                    for word in re.split(r', | and ', listed):
                        if word in words:
                            self.assertEqual({verb.lower() == 'raises'}, signs.get(words[word]), '%s: %s' % (ident, text))
                            raised += verb.lower() == 'raises'
                            lowered += verb.lower() == 'lowers'
        self.assertGreater(raised, 30)
        self.assertGreaterEqual(lowered, 3)

    def test_line_endings_alone_do_not_make_an_output_stale(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'tools') as folder:
            path = Path(folder) / 'zz_l_english.yml'
            path.write_bytes(b'l_english:\r\n key:0 "value"\r\n')
            stale = lambda data: self.build.stale_targets([(path, data)])
            self.assertEqual([], stale(b'l_english:\r\n key:0 "value"\r\n'))
            self.assertEqual([], stale(b'l_english:\n key:0 "value"\n'))
            self.assertEqual([path.relative_to(ROOT).as_posix()], stale(b'l_english:\n key:0 "other"\n'))
            self.assertEqual([(Path(folder) / 'missing.yml').relative_to(ROOT).as_posix()],
                             self.build.stale_targets([(Path(folder) / 'missing.yml', b'')]))


class OfflineResolver(unittest.TestCase):
    """The resolver applies the descriptor loading rule to the installed files it reads.

    An installed file loads unless the mod ships a file of the same name or
    ``descriptor.mod`` replaces its folder, live and over the recorded capture alike.
    This tree ships every installed technology file, so the recorded case uses a
    stand-in technology in a file the mod does not ship.
    """

    STAND_IN = dict(layer='installed', file=TECH_DIR + '/zz_installed_only.txt', start_year=1900, folders=[],
                    leads_to=[], sub_technologies=[], categories=[], enable_equipments=['zz_installed_only_item'],
                    enable_equipment_modules=[], enable_subunits=[])
    # The folder the resolver reads each kind's definitions from.
    FOLDERS = {'equipment': 'common/units/equipment', 'modules': 'common/units/equipment/modules',
               'subunits': 'common/units'}

    def recorded_engine(self, replaced=()):
        """The offline engine over one recorded installed technology, with extra replaced folders."""
        folders = baseline.replaced_folders(baseline.MOD) | set(replaced)
        with mock.patch.object(technical, 'replaced_folders', return_value=folders):
            return baseline.RecordedEngine(dict(technologies={'zz_installed_only_tech': dict(self.STAND_IN)}))

    def test_recorded_installed_technology_loads_beside_the_mod(self):
        engine = self.recorded_engine()
        self.assertIn('zz_installed_only_tech', engine.tech)
        self.assertEqual(['zz_installed_only_tech'], engine.eq_unlocks.get('zz_installed_only_item'))

    def test_replaced_technology_folder_drops_the_recorded_installed_technology(self):
        # replace_path="common/technologies" stops every installed technology file loading,
        # whether or not the mod ships a file of the same name.
        engine = self.recorded_engine(replaced=[TECH_DIR])
        self.assertNotIn('zz_installed_only_tech', engine.tech)
        self.assertNotIn('zz_installed_only_item', engine.eq_unlocks)
        self.assertTrue(engine.tech)
        self.assertTrue(all(path.is_relative_to(baseline.MOD) for path in engine.tech_files.values()))

    def test_capture_still_verifies_under_the_loading_rule(self):
        failures, compared = baseline.verify(json.loads(baseline.read(baseline.BASELINE)))
        self.assertEqual([], failures)
        self.assertGreater(compared['selections'], 0)

    def test_recorded_inherited_definitions_are_the_parents_the_mod_lacks(self):
        # The capture names the installed definitions that consumed mod equipment inherits from.
        frozen = json.loads(baseline.read(baseline.BASELINE))
        recorded = frozen['installed']['inherited_definitions']['equipment']
        engine = baseline.RecordedEngine(frozen)
        stopped = set()
        for ident, row in frozen['items']['equipment'].items():
            if row['definition']['layer'] == 'mod' and ident in engine.equipment:
                try:
                    engine.resolve(ident, engine.equipment, engine.eq_files)
                except KeyError as missing:
                    stopped.add(missing.args[0])
        self.assertEqual(set(recorded), stopped)
        for parent, files in recorded.items():
            self.assertNotIn(parent, engine.equipment, parent + ' is recorded as installed but the mod defines it')
            self.assertTrue(files and all(name.startswith(self.FOLDERS['equipment'] + '/') for name in files))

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
            rows = json.loads(baseline.read(baseline.BASELINE))['items']['equipment']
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

    def test_captured_identifiers_match_the_installed_files(self):
        # The capture is frozen, so it can only be compared with the build it was read from.
        # On another build this is skipped; the tests below still read that build and require
        # every land technology its loaded scripts name to be defined.
        captured = json.loads(baseline.read(baseline.BASELINE))['installed']
        version = json.loads(baseline.read(self.game / 'launcher-settings.json'))['rawVersion']
        if version != captured['version']:
            self.skipTest('the installed game is %s; the capture was read from %s' % (version, captured['version']))
        files = captured['land_files']
        for name in LAND_FILES:
            with self.subTest(file=name):
                self.assertEqual(self.installed[name], files[name]['technology_ids'],
                                 'the installed file changed since the capture; review the anchors')

    def test_no_installed_technology_file_still_loads(self):
        loose = sorted(path.name for path in (self.game / TECH_DIR).glob('*.txt') if not (MOD / TECH_DIR / path.name).exists())
        self.assertEqual([], loose, 'ship a mod file of the same name, or the installed one loads in full')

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
        # Printed for the record: what the loaded installed scripts name, and how it is defined.
        archive = {ident for ids in archive_ids().values() for ident in ids}
        named = {ident for idents in self.found.values() for ident in idents}
        print('\nInstalled common scripts that still load: %d files; %d name a land technology.' % (
            len(self.loading), len(self.found)))
        for folder in NAMED_FOLDERS:
            loading = [path for path in self.loading if path.is_relative_to(self.game / 'common' / folder)]
            naming = [relative for relative in self.found if relative.startswith('common/%s/' % folder)]
            print('  common/%s: %d still load, %d name a land technology' % (folder, len(loading), len(naming)))
        print('They name %d archive technologies and %d hidden anchors: %s' % (
            len(named & archive), len(named - archive), ', '.join(sorted(named - archive))))
        self.assertTrue(self.found)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mod-root', type=Path, default=MOD)
    parser.add_argument('--reference-game-root', type=Path)
    args, remaining = parser.parse_known_args()
    MOD = args.mod_root.resolve()
    GAME = args.reference_game_root
    unittest.main(argv=[sys.argv[0]] + remaining)
