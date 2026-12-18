"""Write docs/LAND_TREE_1991.md, the ledger of the quarantined 1973-2004 land tree.

One row per technology in the three archive files under
``inventory/inherited-legacy/common/technologies``, with the name the mod's
English localisation gives it today and whether ``interface/ac_tech_icons.gfx``
binds ``GFX_<id>_medium``. Names are copied, never written here: a blank or
missing name is reported as needed.

Everything is read from the repository. The installed identifiers come from
``era1991_baseline.json``, so no installed game is needed. ``--check`` fails
when the committed document differs. Offline inventory, not the HOI4 engine.
"""
import argparse
from collections import Counter
import json
import re

import era1991_baseline as baseline
from script import get

ROOT, MOD, LAND_FILES = baseline.ROOT, baseline.MOD, baseline.LAND_FILES
OUTPUT = ROOT / 'docs/LAND_TREE_1991.md'
ICONS = MOD / 'interface/ac_tech_icons.gfx'
ENGLISH = MOD / 'localisation/english'
NEEDED = 'name needed (provisional)'
HISTORIES = 'history/countries'
# Introduced by the 1.19 port: installed identifiers the archive tree never had.
PORT_INTRODUCED = ('interwar_antiair', 'basic_medium_art', 'armored_car1', 'armored_car2', 'antitank3',
                   'artillery1', 'artillery2', 'rocket_artillery', 'interwar_antitank')
# Real-world product, programme and weapon names. In-setting Cold War wording
# and generic abbreviations (APC, IFV, IMV, MBT, MLRS, MANPATS) are not listed.
REAL_WORLD = (
    ('AHEAD', 'product name of an air-burst anti-aircraft ammunition'),
    ('MRAP', 'programme name: Mine-Resistant Ambush Protected vehicles'),
    ('RPG-7', 'designation of a real anti-tank rocket launcher'),
)
ENTRY = re.compile(r'^\s*([A-Za-z0-9_.\-]+):\d*\s*"(.*)"\s*(?:#.*)?$')


def localisation():
    """{key: (file below localisation/english, line, text)}; the replace folder wins, then the last entry."""
    found = {}
    paths = sorted(ENGLISH.rglob('*_l_english.yml'), key=lambda path: (path.parent.name == 'replace', path.as_posix()))
    for path in paths:
        for number, line in enumerate(baseline.read(path).splitlines(), 1):
            match = ENTRY.match(line)
            if match:
                found[match[1]] = (path.relative_to(ENGLISH).as_posix(), number, match[2])
    return found


def bodies(path):
    """[(identifier, body)] for the technologies a file defines, in file order."""
    rows = []
    for key, _, value in baseline.lenient(baseline.read(path)):
        if key.lower() == 'technologies' and isinstance(value, list):
            rows.extend((ident, body) for ident, _, body in value if isinstance(body, list))
    return rows


def listed(body, section):
    return [name for key, _, entries in body if key == section and isinstance(entries, list) for name, _, _ in entries]


def where(entry):
    return '%s:%d' % entry[:2]


def code(text):
    return '`%s`' % text


def equipment_name(body, loc):
    """(equipment key, entry) for the first enabled equipment that has a name."""
    for equipment in listed(body, 'enable_equipments'):
        entry = loc.get(equipment)
        if entry and entry[2].strip():
            return equipment, entry
    return None, None


def name_of(ident, body, loc, port_file=None):
    """(display name, where it comes from, kind) without inventing anything.

    ``port_file`` is the mod technology file that defines the identifier today,
    outside the archive. Its localisation key was written for that definition,
    so the row also says how the archive node itself is named.
    """
    own = loc.get(ident)
    equipment, entry = equipment_name(body, loc)
    if own and own[2].strip():
        origin = 'technology key, ' + where(own)
        if port_file:
            origin += '; written for the current definition in %s (provisional gameplay), not archive text. ' % code(port_file)
            origin += ('The archive node has no key of its own and is named by equipment key %s: "%s", %s' % (
                code(equipment), entry[2], where(entry)) if equipment else 'The archive node has no name of its own')
        return own[2], origin, 'own'
    if own:
        return NEEDED, 'technology key is blank, ' + where(own), 'needed'
    if equipment:
        return entry[2], 'equipment key %s, %s' % (code(equipment), where(entry)), 'equipment'
    return NEEDED, 'no key in the mod localisation', 'needed'


def grids():
    """{folder: [gridbox names]} from the research screen the mod ships."""
    found = {}

    def visit(nodes):
        for key, _, value in nodes:
            if isinstance(value, list):
                name = get(value, 'name')
                if key.lower() == 'containerwindowtype' and isinstance(name, str) and baseline.unquote(name).endswith('_folder'):
                    found[baseline.unquote(name)] = [
                        baseline.unquote(str(get(block, 'name'))) for _, inner, _, block in baseline.statements(value)
                        if inner.lower() == 'gridboxtype' and isinstance(block, list)]
                visit(value)
    visit(baseline.lenient(baseline.read(MOD / 'interface/countrytechtreeview.gui')))
    return found


def roots(definitions, folder):
    """Technologies in a folder that nothing else in that folder leads to or holds as a sub-technology."""
    inside = {ident: row for ident, row in definitions.items() if folder in row['folders']}
    reached = {target for row in inside.values() for target in row['leads_to'] + row['sub_technologies']}
    return sorted(ident for ident in inside if ident not in reached)


def table(header, rows):
    lines = ['| ' + ' | '.join(header) + ' |', '|' + '---|' * len(header)]
    lines.extend('| ' + ' | '.join(str(cell).replace('|', '\\|') for cell in row) + ' |' for row in rows)
    return lines


def render():
    recorded = json.loads(baseline.read(baseline.BASELINE))
    technologies = recorded['technologies']
    installed = baseline.by_identifier(recorded['installed']['land_files'])
    loc = localisation()
    archive = {name: bodies(baseline.ARCHIVE / name) for name in LAND_FILES}
    in_archive = {ident: name for name in LAND_FILES for ident, _ in archive[name]}
    parent = {child: ident for name in LAND_FILES for ident, body in archive[name]
              for child in listed(body, 'sub_technologies')}
    sprites = set(re.findall(r'\bname\s*=\s*"?([A-Za-z0-9_]+)"?', baseline.read(ICONS)))
    elsewhere = {}
    for path in sorted((MOD / 'interface').glob('*.gfx')):
        if path != ICONS:
            for sprite in re.findall(r'\bname\s*=\s*"?([A-Za-z0-9_]+)"?', baseline.read(path)):
                elsewhere.setdefault(sprite, path.name)
    consumers = baseline.scan_consumers(MOD)
    histories = Counter(ident for row in consumers[HISTORIES] for ident in row['granted'])
    history_files = len(consumers[HISTORIES])
    land = set(installed) | set(in_archive)
    named = baseline.script_references(baseline.mod_scripts(MOD), MOD, land)
    mod_defined, mod_links = {}, {}
    for path in sorted((MOD / baseline.TECH_DIR).glob('*.txt')):
        for ident, body in bodies(path):
            mod_defined.setdefault(ident, path.name)
            mod_links[ident] = dict(baseline.tree_links(body), start_year=get(body, 'start_year'),
                                    origin='mod %s' % code(path.name))

    out = ['# Land tree ledger, 1973-2004 archive nodes', '',
           'Status: ' + baseline.STATUS, '',
           'This ledger lists the original mod\'s land research tree: the three files that commit `ee82591b` moved '
           'to `inventory/inherited-legacy/common/technologies/`. They are quarantined and do not load. The mod '
           'ships no `common/technologies/infantry.txt`, `armor.txt` or `artillery.txt`, so the installed game\'s '
           'files of those names load in their place. The approved plan is to restore the archive tree through a '
           'generator and keep its identifiers. This document is the inventory for that step; it changes nothing.', '',
           '- Source layer for every row: **mod provenance** (the April 5, 2024 archive as kept in this repository). '
           'Nothing here is official ACE COMBAT material, and no name was written for this ledger.',
           '- Citation: the archive file named above each table, and the localisation file and line in each row.',
           '- Start years, folders and unlocks are provisional gameplay values inherited from the archive.',
           '- Cold War wording in archive names is in-setting and is not flagged.',
           '- Generated by `tools/land_program/era1991_ledger.py`; do not edit by hand. Installed-game facts come '
           'from `tools/land_program/era1991_baseline.json` (installed version %s).' % recorded['installed']['version'], '']

    summary, tables, findings = [], [], []
    for name in LAND_FILES:
        counts = Counter()
        rows = []
        for ident, body in archive[name]:
            display, origin, kind = name_of(ident, body, loc, mod_defined.get(ident))
            folders = baseline.tree_links(body)['folders']
            placed = ', '.join(folders) or ('none (sub-technology of %s)' % code(parent[ident]) if ident in parent
                                            else 'none (hidden)')
            sprite = 'GFX_%s_medium' % ident
            bound = sprite in sprites
            counts.update([kind, 'icon' if bound else 'no icon',
                           'in a folder' if folders else 'sub' if ident in parent else 'hidden'])
            if not bound and sprite in elsewhere:
                counts['icon elsewhere'] += 1
            rows.append((code(ident), get(body, 'start_year') or 'not set', placed,
                         display if kind == 'needed' else code(display) if '$' in display else display, origin,
                         'mod provenance', 'yes' if bound else 'no'))
            texts = [(ident, loc.get(ident))] + [(key, loc.get(key)) for equipment in listed(body, 'enable_equipments')
                                                 for key in (equipment, equipment + '_short', equipment + '_desc')]
            texts.append((ident + '_desc', loc.get(ident + '_desc')))
            for term, meaning in REAL_WORLD:
                for key, entry in texts:
                    if entry and re.search(r'(?<![A-Za-z0-9])%s(?![A-Za-z0-9])' % re.escape(term), entry[2]):
                        findings.append((term, meaning, code(ident), code(key), where(entry)))
        summary.append((code(name), len(rows), counts['own'], counts['equipment'], counts['needed'], counts['sub'],
                        counts['hidden'], counts['icon'], counts['no icon'], counts['icon elsewhere']))
        tables.append((name, rows))

    out += ['## Counts', '']
    out += table(('Archive file', 'Technologies', 'Named by own key', 'Named by equipment key', 'Name needed',
                  'Sub-technology', 'No folder (hidden)', 'Icon bound', 'Icon not bound',
                  'Of those, sprite in another mod .gfx'), summary)
    out += ['',
            'A technology without its own localisation key is shown under the name of the first equipment it enables. '
            'That is inferred from the installed files, which name `infantry_weapons1` only through '
            '`infantry_equipment_1`; it was not observed in the running game. Whether each of those equipment '
            'identifiers is still defined is not checked here.',
            '',
            'Icon bound means `interface/ac_tech_icons.gfx` defines `GFX_<id>_medium`. Whether the texture file '
            'exists is not checked here.', '']
    for name, rows in tables:
        out += ['## `%s`' % name, '',
                'Source: `inventory/inherited-legacy/common/technologies/%s`. Status: quarantined, not loaded. '
                'Localisation paths are below `mod/2985041246/localisation/english/`.' % name, '']
        out += table(('ID', 'Start year', 'Folder', 'Current archive display name', 'Name source', 'Source layer',
                      'Icon binding'), rows)
        out.append('')

    out += ['## Real-world product and programme names (for issue #5)', '',
            'Only real-world product, programme and weapon names are listed. Generic abbreviations (APC, IFV, IMV, '
            'MBT, MANPATS, Triple-A) and Cold War terms are left out. `MLRS` is used as a generic term for rocket '
            'artillery, but it is also the name of a real programme; it is noted here and not listed.', '']
    out += table(('Term', 'What it is', 'Archive node', 'Localisation key', 'Where'), sorted(set(findings)))
    out.append('')

    out += ['## Port-introduced identifiers', '',
            'These installed identifiers came in with the 1.19 port. The archive tree does not define them, so they '
            'stop resolving when the archive files shadow the installed ones. Counts are of the %d files in '
            '`history/countries`.' % history_files, '']
    rows = []
    for ident in PORT_INTRODUCED:
        if ident not in installed or ident in in_archive:
            raise SystemExit('Not a port-introduced identifier: ' + ident)
        row = technologies[ident]
        others = sorted(relative for relative, idents in named.items()
                        if ident in idents and not relative.startswith(HISTORIES + '/'))
        enables = [code(item) for part in baseline.SECTIONS for item in row[part]]
        rows.append((code(ident), code(installed[ident]), row['start_year'] or 'not set', histories[ident],
                     ', '.join(code(relative) for relative in others) or 'none', ', '.join(enables) or 'nothing'))
    out += table(('ID', 'Installed file', 'Start year', 'History files granting', 'Other mod scripts naming it',
                  'Enables today'), rows)
    out.append('')

    out += ['## Installed land identifiers granted by histories', '',
            'Every identifier that the three installed files define and at least one `history/countries` file '
            'grants with `set_technology`.', '']
    rows = [(code(ident), code(installed[ident]), histories[ident],
             code(in_archive[ident]) if ident in in_archive else 'not defined')
            for ident in sorted(histories, key=lambda ident: (-histories[ident], ident)) if ident in installed]
    out += table(('ID', 'Installed file', 'History files granting', 'Archive tree'), rows)
    also = sorted(ident for ident in histories if ident in in_archive and ident not in installed)
    out += ['',
            'Histories also grant %d archive identifiers that the installed files do not define: %s. '
            'A mod file defines them today.' % (len(also), ', '.join(
                '%s (%d files, %s)' % (code(ident), histories[ident], code(mod_defined.get(ident, 'undefined')))
                for ident in also)), '']

    missing = recorded['installed']['script_reference_ids_missing_from_archive']
    references = recorded['installed']['script_references']
    out += ['## Installed scripts that still load', '',
            '%d installed `common` scripts that still load beside the mod name a land technology. They name %d '
            'identifiers the archive tree does not define. These need a definition once the installed files are '
            'shadowed, or the scripts will name an unknown technology.' % (len(references), len(missing)), '']
    out += table(('ID', 'Installed scripts naming it'),
                 [(code(ident), ', '.join(code(relative) for relative, row in references.items()
                                           if ident in row['technologies'])) for ident in missing])
    out.append('')

    # Research-screen roots, today and with the archive files in place of the installed three.
    today = dict(mod_links)
    today.update({ident: dict(row, origin='installed %s' % code(row['file'].rsplit('/', 1)[1]))
                  for ident, row in technologies.items() if row['layer'] == 'installed'})
    restored = dict(mod_links)
    restored.update({ident: dict(baseline.tree_links(body), start_year=get(body, 'start_year'),
                                 origin='archive %s' % code(name))
                     for name in LAND_FILES for ident, body in archive[name]})
    boxes = grids()
    out += ['## Research-screen roots and grids', '',
            'The research screen draws a tree from each root through a gridbox named `<root>_tree` in that folder of '
            '`interface/countrytechtreeview.gui`. A root is taken here to be a technology in the folder that no other '
            'technology in the same folder leads to or holds as a sub-technology. That rule is inferred from the '
            'shipped files, not observed in the game; `allow` conditions are not evaluated.', '']
    for title, definitions in (('Today, with the installed three files loading', today),
                               ('With the archive files in their place', restored)):
        rows, spare = [], []
        for folder in ('infantry_folder', 'support_folder', 'armour_folder', 'artillery_folder'):
            found = roots(definitions, folder)
            rows.extend((folder, code(ident), definitions[ident]['origin'], definitions[ident]['start_year'] or 'not set',
                         'yes' if ident + '_tree' in boxes.get(folder, []) else 'no') for ident in found)
            unused = [box for box in boxes.get(folder, []) if box[:-len('_tree')] not in found]
            spare.append('%s: %s' % (folder, ', '.join(code(box) for box in unused) or 'none'))
        out += ['### ' + title, '']
        out += table(('Folder', 'Root', 'Defined by', 'Start year', 'Gridbox in that folder'), rows)
        out += ['', 'Gridboxes with no root: ' + '; '.join(spare) + '.', '']

    twice = sorted(ident for ident in in_archive if ident in mod_defined)
    out += ['## Notes for the generator step', '',
            '- %d archive identifiers are also defined by the installed files and %d are not.' % (
                len(set(in_archive) & set(installed)), len(set(in_archive) - set(installed))),
            '- The mod already defines %d archive identifiers outside the three files: %s. Restoring the archive '
            'files unchanged would define them twice.' % (len(twice), ', '.join(
                '%s in %s' % (code(ident), code(mod_defined[ident])) for ident in twice)),
            '- Sub-units named in `regiments` or `support` blocks that no loaded file defines: %s.' % (', '.join(
                '%s (%s)' % (code(ident), ', '.join('%d in %s' % (count, code(area)) for area, count in areas.items()))
                for ident, areas in recorded['items']['unknown_subunits'].items()) or 'none'),
            '', '## Reproduce', '', '```powershell',
            'python -B tools/land_program/era1991_baseline.py --check',
            'python -B tools/land_program/era1991_ledger.py --check',
            'python -B tools/Test-LandTreeReferences.py', '```', '',
            'Add `--reference-game-root <installed-game>` to the first and third command to verify the installed '
            'facts as well. ' + baseline.STATUS, '']
    return '\n'.join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--check', action='store_true', help='fail when the committed document differs')
    args = parser.parse_args()
    text = render()
    if not args.check:
        OUTPUT.write_text(text, encoding='utf-8', newline='\n')
        print('era1991_ledger: wrote ' + OUTPUT.relative_to(ROOT).as_posix())
    elif not OUTPUT.exists() or OUTPUT.read_bytes().decode('utf-8').replace('\r\n', '\n') != text:
        raise SystemExit('era1991_ledger: %s is stale; run tools/land_program/era1991_ledger.py' % OUTPUT.name)
    else:
        print('era1991_ledger: %s matches the repository' % OUTPUT.name)


if __name__ == '__main__':
    main()
