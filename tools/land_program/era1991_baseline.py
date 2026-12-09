"""Frozen capture of the land research contract before the 1991 land tree was restored.

Until ``tools/land_program/build_era1991.py`` generated them, the mod shipped
no ``common/technologies/infantry.txt``, ``armor.txt`` or ``artillery.txt``, so
the installed game's three files loaded and supplied the land research tree.
``era1991_baseline.json`` records what the 1991 starts depended on then. It was
captured from HOI4 1.19.5.0 and is a frozen input of the generator:

* every land equipment, land designer module and land sub-unit consumed by
  ``history/countries``, ``history/units``, ``common/ai_templates``,
  ``common/ai_equipment`` and ``ac_release_maintenance.txt``, and every other
  consumed item that one of the three installed files unlocked, with the
  technology that unlocked it. The unlock is resolved by
  ``tools/world_starts/technical.py`` (``Engine`` and ``Engine.unlock``), the
  resolver the start generators use: mod files first, same-named installed
  files as the fallback, earliest ``start_year`` then identifier on a tie;
* every technology behind those items, every technology the three installed
  files defined, and every land technology the consumers grant or test, with
  what each one enabled, its categories and where it sat in the research
  screen (folders, the technologies it leads to, its sub-technologies);
* the land technology identifiers that installed scripts which still load
  beside the mod name in a technology position;
* whether the loaded catalogue defines each equipment, module, sub-unit,
  modifier block and OOB that the archive technology files name.

Definitions used here:

* a land technology identifier is one defined by the three installed files or
  by the three quarantined archive files;
* land equipment has ``interface_category_land`` or
  ``interface_category_armor``; a land module has a ``tank_`` category; a land
  sub-unit declares a ``group`` (ships and air wings do not);
* sub-units are read from ``regiments`` and ``support`` blocks. Equipment and
  modules are matched as whole words, because their identifiers are not reused
  by other script namespaces;
* an installed file still loads unless its folder is a ``replace_path`` in
  ``descriptor.mod`` (the rule covers that folder, not its subfolders) or the
  mod has a file at the same relative path. Only loose ``common`` files are
  read; installed OOB files run only when a country history names them. The
  resolver applies the same rule to the installed catalogue folders it reads
  (``tools/world_starts/technical.py``: ``replaced_folders`` and
  ``installed_file_loads``), live and over the recorded facts alike.

Every row carries ``layer``: ``mod`` or ``installed``. Everything under
``installed`` and every row whose layer is ``installed`` was read from the
installed game. Only identifiers and hashes are stored, never script text.

``--check`` verifies the restoration invariant against the capture, with no
installed game:

* for every consumer file, the consumed items unlocked by the technologies
  that file grants are still unlocked by them, and each such technology is
  still defined;
* for every captured item that needs a technology, ``Engine.unlock`` still
  chooses the same one, so the start generators keep writing the same grants.

With ``--reference-game-root`` (or ``ULYSSES_GAME_ROOT``) it also says whether
the installed files the capture was read from are unchanged. A newer game
build does not fail the check; it means the capture describes an older build.

``--capture`` rewrites the capture. It needs the installed game and refuses to
run while the mod ships any of the three files, because the state it records
no longer exists in such a tree: recapture from a commit before the
restoration. These are offline checks, not the HOI4 engine.

A consumed mod definition may inherit from an installed one. The capture
records, under ``installed.inherited_definitions``, each installed definition
such an item inherits from and the installed files that definition is read
from.
"""
import argparse
from collections import Counter
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MOD = ROOT / 'mod/2985041246'
sys.path[:0] = [str(ROOT / 'tools/usea_expansion'), str(ROOT / 'tools/world_starts')]
from script import get
from technical import Engine, installed_file_loads, replaced_folders

BASELINE = HERE / 'era1991_baseline.json'
ARCHIVE = ROOT / 'inventory/inherited-legacy/common/technologies'
RESEARCH_CONTRACT = ROOT / 'tools/compatibility/research_contract.json'
TECH_DIR = 'common/technologies'
LAND_FILES = ('infantry.txt', 'armor.txt', 'artillery.txt')
LAND_INTERFACES = ('interface_category_land', 'interface_category_armor')
STATUS = 'Static inventory. HOI4 was not launched.'
RELEASE = 'common/scripted_effects/ac_release_maintenance.txt'
# Consumer area, folder below the mod root, file pattern.
CONSUMERS = (
    ('history/countries', 'history/countries', '*.txt'),
    ('history/units', 'history/units', '*.txt'),
    ('common/ai_templates', 'common/ai_templates', '*.txt'),
    ('common/ai_equipment', 'common/ai_equipment', '*.txt'),
    (RELEASE, 'common/scripted_effects', 'ac_release_maintenance.txt'),
)
SECTIONS = ('enable_equipments', 'enable_equipment_modules', 'enable_subunits')
# Statements of a technology definition that are engine keywords. Any other block
# is a modifier block keyed by a sub-unit or a sub-unit category, and any other
# scalar is a country modifier.
TECH_BLOCKS = frozenset(SECTIONS + (
    'enable_building', 'path', 'folder', 'categories', 'ai_will_do', 'allow', 'allow_branch', 'on_research_complete',
    'on_research_complete_limit', 'sub_technologies', 'xor', 'dependencies', 'ai_research_weights'))
TECH_SCALARS = frozenset(('research_cost', 'start_year', 'show_equipment_icon', 'show_effect_as_desc', 'desc',
                          'doctrine', 'sub_tech_index', 'xp_research_type', 'xp_boost_cost', 'xp_research_bonus',
                          'force_use_small_tech_layout'))
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\#[^\n]*|>=|<=|!=|[{}=<>]|[^\s{}=<>]+')
OPERATORS = ('=', '<', '>', '<=', '>=', '!=')
TRIGGERS = ('has_tech', 'can_research', 'is_researching_technology')


def read(path):
    return path.read_text(encoding='utf-8-sig', errors='replace')


def digest(path, portable=False):
    data = path.read_bytes()
    return hashlib.sha256(data.replace(b'\r\n', b'\n') if portable else data).hexdigest()


def unquote(value):
    return value[1:-1] if len(value) > 1 and value[0] == value[-1] == '"' else value


def lenient(text):
    """The node lists of ``script.parse``, for files with unbalanced braces.

    A stray closing brace is ignored and an unclosed block ends with the file,
    so one damaged file cannot hide the rest from a scan.
    """
    tokens = [token for token in TOKEN.findall(text) if not token.startswith('#')]
    root = []
    stack = [root]
    position = 0
    while position < len(tokens):
        key = tokens[position]
        position += 1
        if key == '}':
            if len(stack) > 1:
                stack.pop()
        elif key == '{':
            block = []
            stack[-1].append(['', None, block])
            stack.append(block)
        elif position + 1 < len(tokens) and tokens[position] in OPERATORS:
            operator, value = tokens[position], tokens[position + 1]
            position += 2
            if value == '{':
                value = []
                stack[-1].append([key, operator, value])
                stack.append(value)
            else:
                stack[-1].append([key, operator, value])
        else:
            stack[-1].append([key, None, None])
    return root


def statements(nodes, parent=''):
    """Every statement with the key of the block that holds it."""
    for key, operator, value in nodes:
        yield parent, key, operator, value
        if isinstance(value, list):
            yield from statements(value, key)


def tech_references(nodes, technology_file=False):
    """(position, identifier) for each statement that names a technology.

    Technology categories (``categories``, ``research_bonus``,
    ``add_tech_bonus = { category = ... }``, AI research weights) and AI roles
    share words with technologies and are not technology positions.
    """
    for parent, key, operator, value in statements(nodes):
        low, holder = key.lower(), parent.lower()
        if isinstance(value, list):
            if low == 'ai_strategy' and unquote(str(get(value, 'type', ''))) == 'research_tech':
                target = get(value, 'id')
                if isinstance(target, str):
                    yield 'ai_strategy research_tech', unquote(target)
        elif holder == 'set_technology':
            if operator == '=' and low != 'popup':
                yield 'set_technology', unquote(key)
        elif value is None:
            if technology_file and holder in ('xor', 'sub_technologies'):
                yield holder, unquote(key)
        elif low in TRIGGERS:
            yield low, unquote(value)
        elif holder == 'add_tech_bonus' and low == 'technology':
            yield 'add_tech_bonus', unquote(value)
        elif technology_file and low == 'leads_to_tech':
            yield 'leads_to_tech', unquote(value)
        elif technology_file and holder == 'dependencies':
            yield 'dependencies', unquote(key)


def technology_ids(path):
    """Identifiers a technology file defines, in file order."""
    found = []
    for key, _, value in lenient(read(path)):
        if key.lower() == 'technologies' and isinstance(value, list):
            found.extend(name for name, _, body in value if isinstance(body, list))
    return found


def archive_files():
    return {name: dict(path=(ARCHIVE / name).relative_to(ROOT).as_posix(), sha256=digest(ARCHIVE / name, True),
                       technology_ids=technology_ids(ARCHIVE / name)) for name in LAND_FILES}


def by_identifier(files):
    """{identifier: file name} from a ``{file name: {technology_ids: [...]}}`` map."""
    return {ident: name for name in LAND_FILES for ident in files[name]['technology_ids']}


def replace_paths(mod):
    """The descriptor's replaced folders, read by the resolver's own rule."""
    return replaced_folders(mod)


def still_loading(game, mod, top='common'):
    """Installed script files below ``top`` that load beside the mod."""
    replaced = replace_paths(mod)
    for path in sorted((game / top).rglob('*.txt')):
        if installed_file_loads(path.relative_to(game), mod, replaced):
            yield path


def mod_scripts(mod):
    """Every script file a mod loads from ``common``, ``events`` and ``history``."""
    for folder in ('common', 'events', 'history'):
        yield from sorted((mod / folder).rglob('*.txt'))


def script_references(paths, base, land):
    """{relative file: {identifier: {positions}}} for the land technologies script files name."""
    found = {}
    for path in paths:
        relative = path.relative_to(base).as_posix()
        for position, ident in tech_references(lenient(read(path)), relative.startswith(TECH_DIR + '/')):
            if ident in land:
                found.setdefault(relative, {}).setdefault(ident, set()).add(position)
    return found


def scan_consumers(mod):
    """What each consumer file names: words, sub-unit slots, technologies."""
    result = {}
    for area, folder, pattern in CONSUMERS:
        rows = []
        for path in sorted((mod / folder).glob(pattern)):
            nodes = lenient(read(path))
            words, subunits = set(), set()
            for parent, key, operator, value in statements(nodes):
                words.add(unquote(key))
                if isinstance(value, str):
                    words.add(unquote(value))
                if parent.lower() in ('regiments', 'support') and operator is not None:
                    subunits.add(unquote(key))
            granted, tested = set(), set()
            for position, ident in tech_references(nodes):
                (granted if position == 'set_technology' else tested).add(ident)
            rows.append(dict(file=path.name, words=words, subunits=subunits, granted=granted, tested=tested))
        if not rows:
            raise SystemExit('No consumer files for ' + area)
        result[area] = rows
    return result


def tally(consumers, field, wanted):
    """{identifier: {area: number of files naming it}} for the wanted identifiers."""
    counts = {}
    for area, rows in consumers.items():
        for row in rows:
            for ident in row[field] & wanted:
                counts.setdefault(ident, Counter())[area] += 1
    return {ident: dict(sorted(areas.items())) for ident, areas in counts.items()}


class RecordedEngine(Engine):
    """``Engine`` over the repository, plus the installed facts in the baseline.

    Used when no installed game is supplied. Mod catalogues are read as usual.
    The installed technologies recorded in the baseline are laid under them
    with the precedence ``Engine.catalog`` applies, so ``Engine.unlock`` picks
    unlocks exactly as it does with a reference root. A recorded technology
    is left out when its installed file no longer loads: the mod ships a file
    of that name, or ``descriptor.mod`` replaces its folder.
    """
    MISSING = ROOT / 'installed-game-not-supplied'

    def __init__(self, recorded):
        self.recorded = recorded
        super().__init__(self.MISSING)

    def read_defines(self):
        return {}

    def record(self, path):
        if path.is_relative_to(MOD):
            super().record(path)

    def catalog(self, relative, section, extra=None):
        result, files = super().catalog(relative, section, extra)
        if section == 'technologies':
            order = lambda path: (path.name.casefold(), path.name)
            for ident, row in self.recorded['technologies'].items():
                path = self.reference / str(row.get('file'))
                if row.get('layer') != 'installed' or not installed_file_loads(row['file'], replaced=self.replaced):
                    continue
                if ident in files and order(files[ident]) > order(path):
                    continue
                body = [['start_year', '=', row['start_year']]] if row['start_year'] is not None else []
                body += [['folder', '=', [['name', '=', name]]] for name in row['folders']]
                body += [['path', '=', [['leads_to_tech', '=', name]]] for name in row['leads_to']]
                body += [[part, '=', [[name, None, None] for name in row[part]]]
                         for part in ('sub_technologies', 'categories') + SECTIONS if row[part]]
                result[ident] = body
                files[ident] = path
        return result, files


def source(engine, path):
    mod = path.is_relative_to(MOD)
    return dict(layer='mod' if mod else 'installed', file=path.relative_to(MOD if mod else engine.reference).as_posix())


def listed(body, part):
    """Sorted bare names in every ``part = { ... }`` block of a definition."""
    return sorted({name for key, _, entries in body if key == part and isinstance(entries, list)
                   for name, _, _ in entries})


def tree_links(body):
    """Where a technology sits in the research screen: folders, children and sub-technologies."""
    blocks = lambda part: [entry for key, _, entry in body if key == part and isinstance(entry, list)]
    return dict(folders=[get(entry, 'name') for entry in blocks('folder')],
                leads_to=sorted({get(entry, 'leads_to_tech') for entry in blocks('path')
                                 if isinstance(get(entry, 'leads_to_tech'), str)}),
                sub_technologies=listed(body, 'sub_technologies'))


def technology_row(engine, ident):
    body = engine.tech[ident]
    return dict(**source(engine, engine.tech_files[ident]), start_year=get(body, 'start_year'), **tree_links(body),
                categories=listed(body, 'categories'), **{part: listed(body, part) for part in SECTIONS})


def describe_equipment(engine, ident):
    resolved = engine.resolve(ident, engine.equipment, engine.eq_files)
    archetype = resolved.get('archetype')
    return dict(definition=source(engine, engine.eq_files[ident]), interface_category=resolved.get('interface_category'),
                archetype=archetype if isinstance(archetype, str) else None,
                is_archetype=get(engine.equipment[ident], 'is_archetype') == 'yes')


def describe_module(engine, ident):
    resolved = engine.resolve(ident, engine.modules, engine.module_files)
    return dict(definition=source(engine, engine.module_files[ident]), category=resolved.get('category'))


def describe_subunit(engine, ident):
    resolved = engine.unit(ident)
    need = resolved.get('need')
    return dict(definition=source(engine, engine.unit_files[ident]), group=get(engine.units[ident], 'group'),
                active=resolved.get('active'), need=sorted(key for key, _, _ in need) if isinstance(need, list) else [])


def installed_parent(engine, definitions, files, ident):
    """The first definition a mod item inherits from that the mod does not define.

    Returns ``(identifier, installed files its resolution reads)``, or ``None`` when
    the item resolves inside the mod. The chain is the one ``Engine.resolve``
    follows: ``parent``, else ``archetype``. The identifier may be a designer
    role duplicate, which has no block of its own; its files are those of the
    duplicate declaration and of the numbered base it copies.
    """
    seen = set()
    while ident in definitions and files[ident].is_relative_to(MOD):
        if ident in seen:
            return None
        seen.add(ident)
        ident = get(definitions[ident], 'parent', get(definitions[ident], 'archetype'))
        if not isinstance(ident, str):
            return None
    kept, engine.used = engine.used, {}
    try:
        engine.resolve(ident, definitions, files)
        read_from = sorted(name.split('/', 1)[1] for name in engine.used if name.startswith('reference/'))
    finally:
        kept.update(engine.used)
        engine.used = kept
    return ident, read_from


KINDS = (
    # kind, engine catalogue, describer, land test, unlock map, why a row may have no technology
    ('equipment', 'equipment', describe_equipment, lambda row: row['interface_category'] in LAND_INTERFACES,
     'eq_unlocks', lambda row: 'archetype' if row['is_archetype'] else None),
    ('modules', 'modules', describe_module, lambda row: str(row['category']).startswith('tank_'),
     'module_unlocks', lambda row: None),
    ('subunits', 'units', describe_subunit, lambda row: bool(row['group']),
     'unit_unlocks', lambda row: 'active by default' if row['active'] == 'yes' else None),
)
ITEM_KINDS = tuple(kind for kind, *_ in KINDS)
# The engine's file map for each kind's definitions.
ITEM_FILES = dict(equipment='eq_files', modules='module_files', subunits='unit_files')


def installed_script_references(game, mod, land):
    """Land technologies named by installed scripts that still load.

    The three land technology files are left out: they are the definitions
    themselves and stop loading once the mod ships files of those names.
    """
    own = {game / TECH_DIR / name for name in LAND_FILES}
    found = script_references((path for path in still_loading(game, mod) if path not in own), game, land)
    return {relative: dict(sha256=digest(game / relative),
                           technologies={ident: sorted(idents[ident]) for ident in sorted(idents)})
            for relative, idents in sorted(found.items())}


def capture_installed(game, mod, archive):
    files = {}
    for name in LAND_FILES:
        path = game / TECH_DIR / name
        files[name] = dict(sha256=digest(path), technology_ids=technology_ids(path),
                           shadowed_by_mod=(mod / TECH_DIR / name).exists())
    land = set(by_identifier(files)) | set(by_identifier(archive))
    references = installed_script_references(game, mod, land)
    named = {ident for row in references.values() for ident in row['technologies']}
    version = json.loads(read(game / 'launcher-settings.json'))['rawVersion']
    return dict(note='Read from the installed game; comparable only with --reference-game-root.', version=version,
                land_files=files, definition_files={}, inherited_definitions={}, script_references=references,
                script_reference_ids_missing_from_archive=sorted(named - set(by_identifier(archive))))


def technology_bodies(path):
    """[(identifier, body)] for the technologies a file defines, in file order."""
    rows = []
    for key, _, value in lenient(read(path)):
        if key.lower() == 'technologies' and isinstance(value, list):
            rows.extend((ident, body) for ident, _, body in value if isinstance(body, list))
    return rows


def archive_catalogue(engine, game):
    """Whether the loaded 1.19 and mod catalogue defines what the archive technology files name."""
    categories = set()
    for folder in (game, MOD):
        for path in sorted((folder / 'common/unit_tags').glob('*.txt')):
            if folder == game and not installed_file_loads(path.relative_to(game)):
                continue
            for key, _, value in lenient(read(path)):
                if key == 'sub_unit_categories' and isinstance(value, list):
                    categories.update(name for name, _, _ in value)
    documented = set(re.findall(r'(?m)^\* \[(\w+)\]', read(game / 'documentation/modifiers_documentation.md')))
    layer = lambda files, ident: source(engine, files[ident])['layer'] if ident in files else None
    kinds = dict(enable_equipments=engine.eq_files, enable_equipment_modules=engine.module_files,
                 enable_subunits=engine.unit_files)
    found = dict({part: {} for part in SECTIONS}, blocks={}, modifiers={}, load_oob={})
    for name in LAND_FILES:
        for _, body in technology_bodies(ARCHIVE / name):
            for part in SECTIONS:
                found[part].update({token: layer(kinds[part], token) for token in listed(body, part)})
            for key, _, value in body:
                if isinstance(value, list) and key not in TECH_BLOCKS:
                    found['blocks'][key] = ('sub-unit' if key in engine.units else
                                            'sub-unit category' if key in categories else None)
                elif isinstance(value, str) and key not in TECH_SCALARS:
                    found['modifiers'][key] = key in documented
            for _, key, _, value in statements(body):
                if key == 'load_oob' and isinstance(value, str):
                    oob = unquote(value)
                    found['load_oob'][oob] = ('mod' if (MOD / 'history/units' / (oob + '.txt')).exists() else
                                              'installed' if (game / 'history/units' / (oob + '.txt')).exists() else None)
    return {key: dict(sorted(rows.items())) for key, rows in found.items()}


def capture(game):
    """Read the effective map from the repository and the installed game."""
    archive = archive_files()
    engine = Engine(game)
    installed = capture_installed(game, MOD, archive)
    in_installed, in_archive = by_identifier(installed['land_files']), by_identifier(archive)
    land = set(in_installed) | set(in_archive)
    land_file_technologies = {ident for ident, path in engine.tech_files.items()
                              if not path.is_relative_to(MOD) and path.name in LAND_FILES}
    consumers = scan_consumers(MOD)

    items, unknown = {}, {}
    for kind, catalogue, describe, is_land, unlocks, exempt in KINDS:
        known = getattr(engine, catalogue)
        mapping = getattr(engine, unlocks)
        field = 'subunits' if kind == 'subunits' else 'words'
        named = set().union(*(row[field] for rows in consumers.values() for row in rows))
        counts = tally(consumers, field, named if kind == 'subunits' else named & set(known))
        rows = {}
        for ident in sorted(counts):
            if ident not in known:
                unknown[ident] = counts[ident]
                continue
            row = describe(engine, ident)
            candidates = sorted(set(mapping.get(ident, [])))
            row['land'] = is_land(row)
            # Other items stay only when one of the three installed files unlocks them today.
            if not row['land'] and not land_file_technologies.intersection(candidates):
                continue
            technology = engine.unlock(ident, mapping) if candidates else None
            row.update(technology=technology, candidates=candidates,
                       technology_layer=source(engine, engine.tech_files[technology])['layer'] if technology else None)
            if technology is None:
                row['no_technology_reason'] = exempt(row) or 'no effective unlock'
            row['consumers'] = counts[ident]
            rows[ident] = row
            if row['definition']['layer'] == 'installed':
                installed['definition_files'][row['definition']['file']] = digest(game / row['definition']['file'])
            elif row['land']:
                inherited = installed_parent(engine, known, getattr(engine, ITEM_FILES[kind]), ident)
                if inherited:
                    installed['inherited_definitions'].setdefault(kind, {})[inherited[0]] = inherited[1]
        items[kind] = rows
    items['unknown_subunits'] = dict(sorted(unknown.items()))
    installed['definition_files'] = dict(sorted(installed['definition_files'].items()))
    installed['inherited_definitions'] = {kind: dict(sorted(rows.items())) for kind, rows in
                                          sorted(installed.get('inherited_definitions', {}).items())}

    granted = tally(consumers, 'granted', set().union(*(row['granted'] for rows in consumers.values() for row in rows)))
    tested = tally(consumers, 'tested', set().union(*(row['tested'] for rows in consumers.values() for row in rows)))
    scope = land_file_technologies | {ident for ident in engine.tech if ident in land}
    scope |= {ident for kind in ITEM_KINDS for row in items[kind].values() for ident in row['candidates']}
    scope |= {ident for ident in set(granted) | set(tested) if ident in land}
    technologies = {}
    for ident in sorted(scope):
        row = technology_row(engine, ident) if ident in engine.tech else dict(
            layer=None, file=None, start_year=None, folders=[], leads_to=[], sub_technologies=[], categories=[],
            **{part: [] for part in SECTIONS})
        row.update(installed_file=in_installed.get(ident), archive_file=in_archive.get(ident),
                   granted_by=granted.get(ident, {}), tested_by=tested.get(ident, {}))
        technologies[ident] = row

    layers = Counter(row['layer'] for row in technologies.values())
    summary = dict(
        archive_technologies={name: len(archive[name]['technology_ids']) for name in LAND_FILES},
        installed_technologies={name: len(installed['land_files'][name]['technology_ids']) for name in LAND_FILES},
        land_technology_ids=len(land),
        land_technology_ids_in_both=len(set(in_installed) & set(in_archive)),
        consumed_land_items={kind: sum(row['land'] for row in items[kind].values()) for kind in ITEM_KINDS},
        consumed_other_items_unlocked_by_the_installed_files={
            kind: sorted(ident for ident, row in items[kind].items() if not row['land']) for kind in ITEM_KINDS},
        consumed_items_without_technology=sorted(
            ident for kind in ITEM_KINDS for ident, row in items[kind].items()
            if row.get('no_technology_reason') == 'no effective unlock'),
        technologies=dict(total=len(technologies), mod=layers['mod'], installed=layers['installed'],
                          undefined=layers[None]),
        land_technologies_granted=sorted(ident for ident in granted if ident in land),
        land_technologies_granted_and_undefined=sorted(
            ident for ident in granted if ident in land and ident not in engine.tech),
        installed_scripts_naming_land_technologies=len(installed['script_references']),
    )
    return dict(
        schema=2, status=STATUS,
        capture='Pre-restoration capture: read while the installed infantry.txt, armor.txt and artillery.txt were '
                'the effective land technology files. Frozen input of tools/land_program/build_era1991.py.',
        source_layer='Technical identifiers and file hashes only: repository mod files, the quarantined archive '
                     'technology files (mod provenance) and read-only installed files. No script text is copied.',
        land_technology_definition='An identifier defined by the installed infantry.txt, armor.txt or artillery.txt, '
                                   'or by the three quarantined archive files of the same names.',
        resolver='tools/world_starts/technical.py Engine.unlock: mod files first, same-named installed files as '
                 'the fallback; earliest start_year, then identifier.',
        consumers={area: len(rows) for area, rows in consumers.items()},
        summary=summary, installed=installed, archive=archive, archive_catalogue=archive_catalogue(engine, game),
        items=items, technologies=technologies)


def render(value):
    return json.dumps(value, indent=2) + '\n'


def contract_findings(value):
    """Compare installed equipment and module unlocks with the research contract."""
    contract = json.loads(read(RESEARCH_CONTRACT))['fallback_files']
    findings, compared = [], 0
    for name in LAND_FILES:
        captured = contract.get(TECH_DIR + '/' + name)
        recorded = value['installed']['land_files'][name]
        if not captured or captured['sha256'] != recorded['sha256']:
            continue
        compared += 1
        if set(captured['technologies']) != set(recorded['technology_ids']):
            findings.append(name + ': technology identifiers differ from research_contract.json')
        for ident, row in captured['technologies'].items():
            mine = value['technologies'].get(ident)
            if not mine or mine['layer'] != 'installed' or mine['file'] != TECH_DIR + '/' + name:
                continue
            for part, theirs in (('enable_equipments', 'equipment'), ('enable_equipment_modules', 'modules')):
                if set(mine[part]) != set(row[theirs]):
                    findings.append(f'{ident}: {part} differs from research_contract.json')
    return compared, findings


def enabled(row_or_body):
    """(equipment and modules, sub-units) a recorded row or a live definition enables."""
    if isinstance(row_or_body, dict):
        parts = {part: row_or_body[part] for part in SECTIONS}
    else:
        parts = {part: listed(row_or_body, part) for part in SECTIONS}
    return set(parts['enable_equipments']) | set(parts['enable_equipment_modules']), set(parts['enable_subunits'])


def verify(frozen):
    """Failures of the restoration invariant, and what was compared.

    For every consumer file, the consumed items unlocked by the technologies
    that file grants must still be unlocked by them, and every such technology
    must still be defined. For every captured item that needs a technology,
    ``Engine.unlock`` must still choose the same one, so the start generators
    keep writing the same grants.
    """
    failures = []
    for name, row in archive_files().items():
        if row['sha256'] != frozen['archive'][name]['sha256']:
            failures.append('the archive %s changed since the capture' % name)
    engine = RecordedEngine(frozen)
    before = {ident: enabled(row) for ident, row in frozen['technologies'].items()}
    after = {ident: enabled(engine.tech[ident]) for ident in before if ident in engine.tech}
    consumers = scan_consumers(MOD)
    files = grants = 0
    for area, rows in consumers.items():
        for row in rows:
            granted = sorted(row['granted'] & set(before))
            if not granted:
                continue
            files += 1
            grants += len(granted)
            where = '%s/%s' % (area, row['file']) if area != RELEASE else area
            for ident in granted:
                if ident not in after:
                    failures.append('%s grants %s, which is no longer defined' % (where, ident))
            now = [after.get(ident, (set(), set())) for ident in granted]
            for ident in granted:
                lost = (before[ident][0] & row['words']) - set().union(*(pair[0] for pair in now))
                lost |= (before[ident][1] & row['subunits']) - set().union(*(pair[1] for pair in now))
                if lost:
                    failures.append('%s: %s no longer unlocks %s, and no other grant in the file does' % (
                        where, ident, ', '.join(sorted(lost))))
    selections = 0
    for kind, _, _, _, unlocks, _ in KINDS:
        mapping = getattr(engine, unlocks)
        for ident, row in frozen['items'][kind].items():
            if not row['technology'] or (kind == 'subunits' and row['active'] == 'yes'):
                continue
            selections += 1
            chosen = engine.unlock(ident, mapping) if mapping.get(ident) else None
            if chosen != row['technology']:
                failures.append('%s %s: the unlock chosen for the starts changed from %s to %s' % (
                    kind, ident, row['technology'], chosen))
    return failures, dict(files=files, grants=grants, selections=selections)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--reference-game-root', type=Path,
                        help='read-only installed game; defaults to ULYSSES_GAME_ROOT')
    parser.add_argument('--check', action='store_true', help='verify the restoration invariant against the capture')
    parser.add_argument('--capture', action='store_true',
                        help='write the capture; only on a tree that does not ship the three land files')
    args = parser.parse_args()
    game = args.reference_game_root or (Path(os.environ['ULYSSES_GAME_ROOT']) if os.environ.get('ULYSSES_GAME_ROOT') else None)
    if game and not (game / TECH_DIR).is_dir():
        raise SystemExit('not a HOI4 install: %s' % game)
    if args.capture == args.check:
        raise SystemExit('Choose one of --check or --capture.')
    if args.capture:
        shipped = [name for name in LAND_FILES if (MOD / TECH_DIR / name).exists()]
        if shipped:
            raise SystemExit('The mod ships %s, so the pre-restoration state is not in this tree. Recapture from a '
                             'commit before the restoration.' % ', '.join(shipped))
        if not game:
            raise SystemExit('--capture needs --reference-game-root (or ULYSSES_GAME_ROOT).')
        value = capture(game)
        compared, findings = contract_findings(value)
        if findings:
            raise SystemExit('era1991_baseline: ' + '\n  '.join(findings))
        BASELINE.write_text(render(value), encoding='utf-8', newline='\n')
        print('era1991_baseline: wrote %s (%d technologies; consumed land items %s; research_contract.json agreed '
              'for %d of %d files)' % (BASELINE.name, value['summary']['technologies']['total'],
                                       value['summary']['consumed_land_items'], compared, len(LAND_FILES)))
        return
    frozen = json.loads(read(BASELINE))
    failures, compared = verify(frozen)
    if failures:
        print('era1991_baseline: the restoration invariant does not hold')
        for line in failures[:60]:
            print('  ' + line)
        raise SystemExit(1)
    print('era1991_baseline: every captured unlock survives (%d consumer files, %d grants of captured technologies, '
          '%d unlock choices unchanged)' % (compared['files'], compared['grants'], compared['selections']))
    if not game:
        print('  skipped, needs --reference-game-root or ULYSSES_GAME_ROOT: comparing the capture with the installed '
              'files it was read from')
        return
    drift = [name for name in LAND_FILES
             if digest(game / TECH_DIR / name) != frozen['installed']['land_files'][name]['sha256']]
    drift += [relative for relative, sha in frozen['installed']['definition_files'].items()
              if not (game / relative).exists() or digest(game / relative) != sha]
    version = json.loads(read(game / 'launcher-settings.json'))['rawVersion']
    if drift:
        # A game patch does not break the mod-side invariant; it means the capture describes an older build.
        print('  note: %d installed files differ from the capture (%s, installed %s): %s' % (
            len(drift), frozen['installed']['version'], version, ', '.join(drift[:8])))
    else:
        print('  the installed files the capture was read from are unchanged (%s)' % version)


if __name__ == '__main__':
    main()
