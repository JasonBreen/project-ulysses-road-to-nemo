"""Read-only effective primary equipment, technology and unit definitions."""
from collections import Counter
import hashlib
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
MOD = ROOT / 'mod/2985041246'
sys.path.insert(0, str(ROOT / 'tools/usea_expansion'))
from script import parse, get


def replaced_folders(mod=MOD):
    """Folders descriptor.mod names in replace_path.

    The installed files directly in such a folder do not load beside the mod.
    The rule covers the folder itself, not its subfolders.
    """
    text = re.sub(r'#[^\n]*', '', (mod / 'descriptor.mod').read_text(encoding='utf-8-sig', errors='replace'))
    return set(re.findall(r'(?m)^\s*replace_path\s*=\s*"([^"]+)"', text))


def installed_file_loads(relative, mod=MOD, replaced=None):
    """Whether the installed file at this relative path still loads beside the mod."""
    relative = Path(relative)
    replaced = replaced_folders(mod) if replaced is None else replaced
    return relative.parent.as_posix() not in replaced and not (mod / relative).exists()


class Engine:
    def __init__(self, reference):
        self.reference = Path(reference); self.used = {}
        self.replaced = replaced_folders()
        self.equipment, self.eq_files = self.catalog('common/units/equipment', 'equipments', 'duplicate_archetypes')
        self.modules, self.module_files = self.catalog('common/units/equipment/modules', 'equipment_modules')
        self.units, self.unit_files = self.catalog('common/units', 'sub_units')
        self.tech, self.tech_files = self.catalog('common/technologies', 'technologies')
        self.eq_unlocks = {}; self.module_unlocks = {}; self.unit_unlocks = {}
        for ident, body in self.tech.items():
            for section, _, entries in body:
                target = {'enable_equipments': self.eq_unlocks, 'enable_equipment_modules': self.module_unlocks,
                          'enable_subunits': self.unit_unlocks}.get(section)
                if target is not None:
                    for name, _, _ in entries:
                        target.setdefault(name, []).append(ident)
        self.defines = self.read_defines()

    def record(self, path):
        layer = 'mod' if path.is_relative_to(MOD) else 'reference'
        base = MOD if layer == 'mod' else self.reference
        self.used[layer + '/' + path.relative_to(base).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()

    def catalog(self, relative, section, extra=None):
        # Installed files load unless descriptor.mod replaces their folder or the mod
        # ships a file of the same name.
        paths = {} if relative in self.replaced else {p.name: p for p in (self.reference / relative).glob('*.txt')}
        paths.update({p.name: p for p in (MOD / relative).glob('*.txt')})
        result = {}; files = {}
        for path in sorted(paths.values(), key=lambda p: (p.name.casefold(), p.name)):
            tree = parse(path.read_text(encoding='utf-8-sig'))
            entries = get(tree, section, []) + (get(tree, extra, []) if extra else [])
            for key, _, body in entries:
                if isinstance(body, list):
                    result[key] = body; files[key] = path
        return result, files

    def resolve(self, ident, definitions, files, chain=()):
        if ident in chain:
            raise ValueError('Cyclic primary definition: ' + ident)
        if ident not in definitions and definitions is self.equipment:
            # Designer role duplicates are declared by duplicate_archetypes;
            # concrete equipment inherits the matching numbered base airframe.
            for root, body in self.equipment.items():
                if ident.startswith(root + '_') and get(body, 'archetype'):
                    base = get(body, 'archetype') + ident[len(root):]
                    if base in definitions:
                        self.record(files[root])
                        return {**self.resolve(base, definitions, files, chain + (ident,)), 'archetype': root}
        body = definitions[ident]; self.record(files[ident])
        parent = get(body, 'parent', get(body, 'archetype'))
        values = self.resolve(parent, definitions, files, chain + (ident,)) if parent else {}
        for key, _, value in body:
            if value == 'inherit':
                if key not in values: raise ValueError('Unresolved inherited primary field: ' + ident + ':' + key)
                continue
            if key == 'module_slots':
                inherited = {k: v for k, _, v in values.get(key, [])}; resolved = {}
                for slot, _, definition in value:
                    if definition == 'inherit':
                        if slot not in inherited: raise ValueError('Unresolved inherited slot: ' + ident + ':' + slot)
                        definition = inherited[slot]
                    elif isinstance(definition, str):
                        if definition not in resolved and definition not in inherited:
                            raise ValueError('Unresolved aliased slot: ' + ident + ':' + slot)
                        definition = resolved.get(definition, inherited.get(definition))
                    resolved[slot] = definition
                values[key] = [[k, '=', v] for k, v in resolved.items()]
            else:
                values[key] = value
        return values

    def stats(self, ident, modules=()):
        body = self.resolve(ident, self.equipment, self.eq_files)
        values = {k: float(body.get(k, 0)) for k in ('build_cost_ic', 'fuel_consumption', 'manpower')}
        resources = {k: float(v) for k, _, v in body.get('resources', [])}; multipliers = Counter()
        for module in modules:
            if module == 'empty': continue
            part = self.resolve(module, self.modules, self.module_files)
            for key, _, value in part.get('add_stats', []):
                if key in values:
                    values[key] += float(value)
            for key, _, value in part.get('multiply_stats', []):
                if key in values:
                    multipliers[key] += float(value)
            for key, _, value in part.get('add_resources', []):
                resources[key] = resources.get(key, 0) + float(value)
            for key, _, value in part.get('build_cost_resources', []):
                resources[key] = resources.get(key, 0) + float(value)
        return {**{k: v * (1 + multipliers[k]) for k, v in values.items()}, 'resources': resources}

    def design_slots(self, ident, modules):
        body = self.resolve(ident, self.equipment, self.eq_files)
        slots = {k: v for k, _, v in body.get('module_slots', [])}; overrides = {}
        contracts = {}
        for slot, module in modules.items():
            if slot not in slots: raise ValueError(f'Undefined module slot: {ident}:{slot}')
            definition = self.resolve(module, self.modules, self.module_files)
            category = definition.get('category')
            allowed = {k for k, _, _ in get(slots[slot], 'allowed_module_categories', [])} | overrides.get(slot, set())
            # Some naval slots enumerate exact module IDs as well as categories.
            explicit = {k for k, _, _ in get(slots[slot], 'allowed_modules', [])}
            if category not in allowed and module not in explicit:
                raise ValueError(f'Incompatible module category: {ident}:{slot}:{module}:{category}')
            for target, _, categories in definition.get('allowed_module_categories', []):
                overrides.setdefault(target, set()).update(k for k, _, _ in categories)
            contracts[slot] = dict(module=module, category=category, allowed_categories=sorted(allowed))
        defaults = dict((k, v) for k, _, v in body.get('default_modules', []))
        missing = [slot for slot, values in slots.items() if get(values, 'required') == 'yes' and slot not in modules
                   and defaults.get(slot) in (None, 'empty')]
        if missing: raise ValueError('Missing required design slots: ' + str(missing))
        return contracts

    def unlock(self, ident, mapping):
        options = mapping.get(ident, [])
        if not options:
            if ident == 'convoy_1':
                return None
            raise ValueError('No effective primary technology unlock: ' + ident)
        def key(tech):
            year = get(self.tech[tech], 'start_year', '0')
            try:
                year = int(float(year))
            except ValueError:
                year = 0
            return year, tech
        selected = min(options, key=key); self.record(self.tech_files[selected])
        return selected

    def equipment_tech(self, ident):
        return self.unlock(ident, self.eq_unlocks)

    def module_tech(self, ident):
        return self.unlock(ident, self.module_unlocks)

    def unit(self, ident):
        return self.resolve(ident, self.units, self.unit_files)

    def read_defines(self):
        path = self.reference / 'common/defines/00_defines.lua'; self.record(path)
        raw = path.read_text(encoding='utf-8-sig'); result = {}
        for section, names in {'NCountry': ['BASE_FUEL_GAIN_PER_OIL', 'BASE_FUEL_GAIN', 'BASE_FUEL_CAPACITY'],
                               'NProduction': ['BASE_FACTORY_SPEED_MIL', 'BASE_FACTORY_SPEED_NAV'],
                               'NBuildings': ['INFRASTRUCTURE_RESOURCE_BONUS', 'SUPPLY_PORT_LEVEL_THROUGHPUT'],
                               'NAir': ['FUEL_COST_MULT'], 'NNavy': ['FUEL_COST_MULT', 'IN_COMBAT_FUEL_COST'],
                               'NMilitary': ['ARMY_FUEL_COST_MULT']}.items():
            region = raw.split(section + ' = {', 1)[1].split('\n}', 1)[0]
            for name in names:
                result[section + '.' + name] = float(re.search(r'^\s*' + name + r'\s*=\s*([\d.]+)', region, re.M)[1])
        for path in sorted((MOD / 'common/defines').glob('*.lua')):
            self.record(path); text = path.read_text(encoding='utf-8-sig')
            for name in result:
                matches = re.findall(r'NDefines\.' + re.escape(name) + r'\s*=\s*([\d.]+)', text)
                if matches:
                    result[name] = float(matches[-1])
        return result
