#!/usr/bin/env python3
"""Offline regression checks for the HOI4 1.19 native-compatibility port."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/usea_expansion'))
from native_doctrines import normalize as normalize_doctrines, invalid_references
TECH_FOLDER_ROW_LIMIT = 40
# Modules defined only by the quarantined 1.14 module files (inventory/inherited-legacy/
# common/units/equipment/modules), i.e. absent from the installed 1.19 game and the mod.
ARCHIVE_ONLY_MODULES = frozenset("""
air_air_radar_0 air_air_radar_3 air_ground_radar_3 airframe_delta_wing airframe_flying_wing
airframe_mod_canards airframe_mod_continuous_curvature airframe_mod_dihedral_wings
airframe_mod_faceted_frame airframe_mod_folding_wings airframe_reverse_swept_wing
airframe_straight_wing airframe_swept_wing airframe_variable_swept_wing awacs_radar awacs_radar_2
awacs_radar_3 awacs_radar_4 awacs_radar_5 awacs_radar_6 awacs_radar_7 gun_pods_1_1x gun_pods_1_2x
gun_pods_2_1x gun_pods_2_2x hpaa_1_2x hpaa_2_2x hvaa_1_1x hvaa_2_1x lagm_1_1x lagm_2_1x napalm_bombs
qaam_1_1x qaam_2_1x saam_1_2x saam_2_2x sasm_1_1x sasm_2_1x stealth_coating_1_large
stealth_coating_1_medium stealth_coating_1_small tank_buster_3 tank_buster_4 tank_buster_5
tank_buster_6 titanium_armor_large titanium_armor_medium titanium_armor_small unguided_bomb
unguided_bomb_large
""".split())
# Vanilla category tokens the archive copied into enable_equipment_modules lists.
MISPLACED_CATEGORY_TOKENS = frozenset({"cat_ship_medium_battery", "ship_modules_tech"})
# Vanilla 1.19 infantry_folder ends at @1946 = row 20; compatibility nodes go below it.
VANILLA_INFANTRY_LAST_ROW = 20


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def braced_block(text: str, start: int) -> str:
    opening = text.find("{", start)
    depth = 0
    for index in range(opening, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return ""


def load_mapper():
    spec = importlib.util.spec_from_file_location("port_mapper", ROOT / "tools" / "Port-NativeEquipmentReferences.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def defined_technologies(mod_root: Path) -> set[str]:
    ids: set[str] = set()
    for path in (mod_root / "common" / "technologies").glob("*.txt"):
        ids.update(re.findall(r"(?m)^\t(\w+)\s*=\s*\{", read(path)))
    return ids


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mod-root", type=Path, default=ROOT / "mod" / "2985041246")
    args = parser.parse_args()
    mod_root = args.mod_root.resolve()

    # Native N003: only effect values are normalized, and repeated generation
    # preserves comments, quoted text, and already valid mixed-prefix IDs.
    sample = ('# set_grand_doctrine = mobile_warfare\n'
              'name = "set_grand_doctrine = fleet_in_being"\n'
              'set_grand_doctrine = mobile_warfare\n'
              'set_grand_doctrine = superior_firepower\n'
              'set_grand_doctrine = trade_interdiction\n')
    expected = sample.replace('\nset_grand_doctrine = mobile_warfare',
                              '\nset_grand_doctrine = new_mobile_warfare')
    expected = expected.replace('\nset_grand_doctrine = trade_interdiction',
                                '\nset_grand_doctrine = new_convoy_raiding')
    require(normalize_doctrines(sample) == expected, 'doctrine port altered unrelated text or a valid doctrine')
    require(normalize_doctrines(expected) == expected, 'doctrine port is not idempotent')
    require(normalize_doctrines('set_grand_doctrine = mobile_warfare_extra') ==
            'set_grand_doctrine = mobile_warfare_extra', 'doctrine port rewrote a token substring')
    doctrine_errors = invalid_references(mod_root)
    require(not doctrine_errors, '\n'.join(doctrine_errors))

    # The mapper must not rewrite IDs the active technology overrides still define.
    mapper = load_mapper()
    still_defined = sorted(set(mapper.REPLACEMENTS) & defined_technologies(mod_root) )
    require(not still_defined, f"mapper rewrites actively defined technologies: {still_defined}")
    require(mapper.REPLACEMENTS.get("antiair_1") == "interwar_antiair", "antiair_1 must map to the land anti-air technology")

    # Division-name groups used by Osea OOBs must be defined in the active payload.
    names = "".join(read(p) for p in (mod_root / "common" / "units" / "names_divisions").glob("*.txt"))
    defined_groups = set(re.findall(r"(?m)^(\w+)\s*=", names))
    used_groups: set[str] = set()
    for path in (mod_root / "history" / "units").glob("OSE_*.txt"):
        used_groups.update(re.findall(r"division_names_group\s*=\s*(\w+)", read(path)))
    missing = sorted(used_groups - defined_groups)
    require(not missing, f"Osea OOBs use undefined division-name groups: {missing}")

    # Compatibility technologies use folder grid rows, not research years.
    compat = read(mod_root / "common" / "technologies" / "ac_native_compatibility.txt")
    rows = [int(value) for value in re.findall(r"position\s*=\s*\{\s*x\s*=\s*-?\d+\s+y\s*=\s*(-?\d+)", compat)]
    require(len(rows) == 3, "expected three compatibility technology positions")
    require(all(VANILLA_INFANTRY_LAST_ROW < row <= TECH_FOLDER_ROW_LIMIT for row in rows), f"compatibility tech rows overlap the vanilla infantry tree or leave the folder: {rows}")

    # Sapin's IFV production idea must not list an equipment key twice.
    sapin = read(mod_root / "common" / "ideas" / "sapin.txt")
    idea = re.search(r"(?m)^\s*sap_concentrated_ifv_production\s*=\s*\{", sapin)
    require(idea is not None, "sap_concentrated_ifv_production is missing")
    idea_block = braced_block(sapin, idea.start())
    match = re.search(r"equipment_bonus\s*=\s*\{", idea_block)
    require(match is not None, "Sapin IFV equipment bonus is missing")
    bonus = braced_block(idea_block, match.start())
    keys = re.findall(r"(?m)^\s*(\w+)\s*=\s*\{", bonus)[1:]
    require(len(keys) == len(set(keys)), f"duplicate equipment bonus keys: {keys}")
    require("armored_car_equipment" in keys, "IMV production bonus must target armored_car_equipment")
    # The archive's mot_rockets key meant motorized rocket systems, not towed rockets.
    artillery = re.search(r"(?m)^\s*sap_concentrated_artillery_production\s*=\s*\{", sapin)
    require(artillery is not None, "sap_concentrated_artillery_production is missing")
    artillery_block = braced_block(sapin, artillery.start())
    require("motorized_rocket_equipment = {" in artillery_block and "rocket_artillery_equipment" not in artillery_block,
            "artillery production idea must target motorized_rocket_equipment")

    # Ustio's MANPATS rewards must stock equipment usable by anti-tank battalions.
    ustio = read(mod_root / "common" / "national_focus" / "UST_shared.txt")
    for focus_id in ("UST_import_MANPATS", "UST_to_arm_the_man"):
        start = re.search(rf"(?m)^shared_focus = \{{\s*\n\s*id = {focus_id}\b", ustio)
        require(start is not None, f"{focus_id} is missing")
        block = braced_block(ustio, start.start())
        require("type = anti_tank_equipment_1" in block, f"{focus_id} does not stock anti-tank equipment")
    arm_the_man = braced_block(ustio, re.search(r"(?m)^shared_focus = \{\s*\n\s*id = UST_to_arm_the_man\b", ustio).start())
    stock = re.findall(r"type\s*=\s*(\w+)", arm_the_man)
    require(stock.count("anti_tank_equipment_1") == 1 and "support_equipment" in stock,
            f"UST_to_arm_the_man must keep one anti-tank and one support-equipment reward: {stock}")

    # sap_protecting_our_infantry's bonus targets the mod-defined cat_imvs category; the
    # quarantined armor tree held its other members, so imv1 must carry it.
    tech_text = "".join(read(p) for p in (mod_root / "common" / "technologies").glob("*.txt"))
    if "category = cat_imvs" in read(mod_root / "common" / "national_focus" / "SAP_pre_belkan_war.txt"):
        require(re.search(r"(?m)^\s*cat_imvs\s*$", tech_text), "cat_imvs research bonus has no active technology")

    # Visible compatibility technologies need names and descriptions.
    localization = "".join(read(p) for p in (mod_root / "localisation").rglob("*.yml"))
    for tech in re.findall(r"(?m)^\t(\w+)\s*=\s*\{", compat):
        for key in (tech, f"{tech}_desc"):
            require(re.search(rf'(?m)^\s*{key}:\d+\s+"[^"]+"', localization), f"compatibility tech localization missing: {key}")

    # Script-created advisor roles cannot carry triggers or effects in 1.19, so
    # the focus-unlocked Crown Regents keep their hire guard in the database role.
    characters = re.sub(r"#[^\n]*", "", read(mod_root / "common" / "characters" / "SAP.txt"))
    regents = ("SAP_alphonso_espinal", "SAP_domingo_escalona", "SAP_ramira_arguijo", "SAP_raul_de_haro")
    for regent, focus in (("SAP_alphonso_espinal", "sap_regent_alphonso_espinal"), ("SAP_domingo_escalona", "sap_regent_domingo_escalona")):
        start = re.search(rf"(?m)^\t{regent}\s*=\s*\{{", characters)
        require(start is not None, f"{regent} character is missing")
        role = braced_block(characters, start.start())
        available = re.search(r"available\s*=\s*\{", role)
        require(available is not None, f"{regent} database role has no available guard")
        guard = braced_block(role, available.start())
        require(f"has_completed_focus = {focus}" in guard, f"{regent} role is not unlocked by {focus}")
        for other in regents:
            if other != regent:
                require(other in guard, f"{regent} role does not exclude {other}")
        require("on_add" in role, f"{regent} role lost its power-balance on_add")
    sapin_focus = read(mod_root / "common" / "national_focus" / "SAP_pre_belkan_war.txt")
    for regent in ("SAP_alphonso_espinal", "SAP_domingo_escalona"):
        require(f"character = {regent}" not in sapin_focus, f"{regent} is still added through an unguarded script role")

    # SAP_court_moderate_support: the else branch must be a sibling of its if.
    decisions = read(mod_root / "common" / "decisions" / "SAP_decisions.txt")
    decision = re.search(r"(?m)^\s*SAP_court_moderate_support\s*=\s*\{", decisions)
    require(decision is not None, "SAP_court_moderate_support is missing")
    complete = braced_block(decisions, decisions.find("complete_effect", decision.start()))
    depth = 0
    depths = {}
    for token in re.finditer(r"\{|\}|\b(if|else)\s*=", complete):
        if token.group(0) == "{":
            depth += 1
        elif token.group(0) == "}":
            depth -= 1
        else:
            depths.setdefault(token.group(1), depth)
    require(depths.get("if") is not None and depths.get("if") == depths.get("else"), "SAP_court_moderate_support else is nested inside its if")

    # infantry_weapons1 is a native 1.19 tech (infantry_equipment_1) and must keep its grants.
    require("infantry_weapons1" not in mapper.REPLACEMENTS, "mapper rewrites the native infantry_weapons1 technology")
    histories = {p.name: read(p) for p in (mod_root / "history" / "countries").glob("*.txt")}
    require(
        any(re.search(r"(?m)^\s*infantry_weapons1\s*=\s*1", text) for text in histories.values()),
        "no country history grants infantry_weapons1",
    )

    # Compatibility techs stay standalone so they never gate native research.
    require(not re.search(r"leads_to_tech", compat), "compatibility technologies must not lead into native technologies")

    # Airframe slot rules the blanket module mapping cannot see (plane_airframes.txt):
    # small/carrier airframes reject strat_weapon bomb bays, carrier small airframes
    # have two special slots, medium main slots reject CAS modules, large airframes
    # need the large flying-boat hull.
    for name, text in histories.items():
        code = re.sub(r"#[^\n]*", "", text)
        for match in re.finditer(r"create_equipment_variant\s*=\s*\{", code):
            block = braced_block(code, match.start())
            kind = re.search(r"\btype\s*=\s*(\w+)", block)
            kind = kind.group(1) if kind else ""
            design = re.search(r'name\s*=\s*"([^"]+)"', block)
            label = f"{name}: {design.group(1) if design else kind}"
            if re.match(r"(?:cv_)?small_plane_", kind):
                require("large_bomb_bay" not in block, f"{label} puts a strat_weapon bomb bay on a small airframe")
            if kind.startswith("cv_small_plane_airframe"):
                require(not re.search(r"special_type_slot_[3-9]", block), f"{label} uses a special slot carrier airframes lack")
            if kind.startswith("medium_plane_airframe"):
                require(not re.search(r"fixed_main_weapon_slot\s*=\s*tank_buster_", block), f"{label} puts a CAS module in a medium main slot")
            if kind.startswith("large_plane_"):
                require("flying_boat_medium" not in block, f"{label} uses the medium flying-boat hull on a large airframe")

    # infantry_manpats is the only active unlock of anti_tank_equipment_1 for starting AT companies.
    require(
        sum(len(re.findall(r"(?m)^\s*infantry_manpats\s*=\s*1", text)) for text in histories.values()) >= 18,
        "infantry_manpats starting grants were rewritten",
    )
    # 1.19 accepts air_ground_radar only in special slots; scout planes carry recon_camera as main module.
    for name, text in histories.items():
        require(not re.search(r"(?m)^\s*fixed_main_weapon_slot\s*=\s*air_ground_radar_\d", text),
                f"{name}: air_ground_radar module placed in fixed_main_weapon_slot")
    units_text = "".join(read(p) for p in (mod_root / "history" / "units").glob("*.txt"))
    require("mobile_anti_air_equipment_1" not in units_text, "OOB still forces archive-only mobile_anti_air_equipment_1")

    # The archive's own By Blood Alone aa_lmg grants unlock the light MG modules those
    # countries' designer aircraft use; only the separate antiair_1 grant maps to land AA.
    for tag in ("BLK", "FAT", "GEB", "OSE", "SAP", "UST"):
        history = next((text for name, text in histories.items() if name.startswith(f"{tag} ")), "")
        require(re.search(r"(?m)^\s*aa_lmg\s*=\s*1", history), f"{tag} lost its By Blood Alone aa_lmg grant")

    # ifv1/imv1 are the only unlocks for the custom ifv/imv battalions in starting OOBs
    # (set_oob in country history; event-loaded OOBs are outside this contract).
    for unit, tech in (("ifv", "ifv1"), ("imv", "imv1")):
        for name, history in histories.items():
            for oob in set(re.findall(r'(?m)^\s*set_oob\s*=\s*"?(\w+)"?', re.sub(r"#[^\n]*", "", history))):
                path = mod_root / "history" / "units" / f"{oob}.txt"
                if not path.exists() or not re.search(rf"(?m)^\s*{unit}\s*=\s*\{{", re.sub(r"#[^\n]*", "", read(path))):
                    continue
                require(re.search(rf"(?m)^\s*{tech}\s*=\s*1", history), f"{name[:3]} OOB {path.name} uses {unit} but history lacks {tech}")

    # BLK and OSE are mod-only tags, so their unit/ship name pools must stay active,
    # keyed only by 1.19 types (no pre-By Blood Alone aircraft archetypes).
    legacy_air_keys = ("fighter_equipment", "CAS_equipment", "nav_bomber_equipment", "cv_fighter_equipment",
                       "cv_CAS_equipment", "cv_nav_bomber_equipment", "heavy_fighter_equipment",
                       "tac_bomber_equipment", "strat_bomber_equipment")
    for tag in ("BLK", "OSE"):
        names_file = mod_root / "common" / "units" / "names" / f"00_{tag}_names.txt"
        require(names_file.exists(), f"{tag} unit name list is not active")
        names_text = re.sub(r"#[^\n]*", "", read(names_file))
        stale = [key for key in legacy_air_keys if re.search(rf"(?m)^\t{key}\s*=\s*\{{", names_text)]
        require(not stale, f"{tag} name list uses removed aircraft archetypes: {stale}")

    # Equipment variants keep their archive has_dlc wrappers and precede nothing unguarded:
    # a bare top-level block would load DLC-only and legacy designs in every configuration.
    for name, text in histories.items():
        code = re.sub(r"#[^\n]*", "", text)
        depth = 0
        for token in re.finditer(r"\{|\}|\bcreate_equipment_variant\s*=", code):
            if token.group(0) == "{":
                depth += 1
            elif token.group(0) == "}":
                depth -= 1
            else:
                require(depth > 0, f"{name}: create_equipment_variant outside its has_dlc wrapper")
        # Variant types are concrete equipment, never archetypes such as small_plane_cas_airframe.
        for archetype in ("medium_plane_scout_plane_airframe", "small_plane_cas_airframe", "small_plane_naval_bomber_airframe"):
            require(not re.search(rf"(?m)^\s*type\s*=\s*{archetype}\s*$", code), f"{name}: variant uses archetype {archetype} as its type")

    # Aircraft and naval designer families may be initialized independently.
    # Execute actual selected startup branches and OOB instant_effect blocks;
    # require the consumed type/research/named design before its own air, naval,
    # land-production or stockpile use, without gating unrelated declarations.
    from compatibility.variant_order import inspect_mod
    contract = json.loads((ROOT / "tools/compatibility/research_contract.json").read_text(encoding="utf-8"))
    chronology = inspect_mod(mod_root, contract)
    failures = sorted({(row["tag"], error) for row in chronology["cases"] for error in row["errors"]})
    require(not failures, f"selected startup consumer chronology failed: {failures[:12]} ({len(failures)} unique)")

    # This existing event-loaded OOB used to end inside its units block. Keep
    # the compatibility filename/caller and its one veteran formation intact;
    # a texture or starting-roster check cannot catch this later event payload.
    from usea_expansion.script import get, parse
    brothers = parse(read(mod_root / "history/units/UST_band_of_broders_units.txt"))
    template = get(brothers, "division_template")
    formations = [body for kind, _, body in get(brothers, "units", []) if kind == "division"]
    require(get(template, "name") == '"Band Of Brothers"', "Ustio veteran template identity changed")
    require(len(get(template, "regiments", [])) == 7 and all(kind == "infantry" for kind, _, _ in get(template, "regiments", [])), "Ustio veteran regiment payload changed")
    require(len(formations) == 1, "Ustio veteran event must retain its single authored formation")
    require(get(formations[0], "location") == "2930" and get(formations[0], "start_equipment_factor") == "1" and get(formations[0], "start_experience_factor") == "1", "Ustio veteran placement or experience/equipment changed")
    events = parse(read(mod_root / "events/Ustio.txt"))
    event = next(body for kind, _, body in events if kind == "country_event" and get(body, "id") == "ustio_na.3")
    require(any(get(body, "load_oob") == "UST_band_of_broders_units" for kind, _, body in event if kind == "option" and isinstance(body, list)), "Ustio veteran event lost its existing OOB binding")

    # Active technologies must not unlock modules (or categories) with no active definition.
    for path in (mod_root / "common" / "technologies").glob("*.txt"):
        code = re.sub(r"#[^\n]*", "", read(path))
        for block in re.findall(r"enable_equipment_modules\s*=\s*\{([^}]*)\}", code):
            stale = sorted(set(block.split()) & (ARCHIVE_ONLY_MODULES | MISPLACED_CATEGORY_TOKENS))
            require(not stale, f"{path.name} unlocks modules with no active definition: {stale}")

    referenced = set()
    for path in (mod_root / "history" / "units").glob("*.txt"):
        referenced.update(re.findall(r'\bversion_name\s*=\s*"([^"]+)"', read(path)))
    defined = set()
    # Some designs (e.g. BLK's "Placeholder Class" ships) are created by decisions.
    scripts = [read(p) for folder in ("common", "events", "history") for p in (mod_root / folder).rglob("*.txt")]
    for text in scripts:
        for match in re.finditer(r"create_equipment_variant\s*=\s*\{", text):
            variant = re.search(r'\bname\s*=\s*"([^"]+)"', braced_block(text, match.start()))
            if variant:
                defined.add(variant.group(1))
    missing_variants = sorted(referenced - defined)
    require(not missing_variants, f"OOBs reference undefined equipment variants: {missing_variants[:5]}")

    # Native N009: 1.19 naval dominance reads minimum_seazone_dominance from the terrain of
    # every sea zone. The archive terrain predates that key; a fleet exercise then raised
    # std::bad_optional_access. Static presence check only, not native acceptance.
    terrain = re.sub(r"#[^\n]*", "", read(mod_root / "common" / "terrain" / "00_terrain.txt"))
    sea_terrains = {}
    for match in re.finditer(r"(?m)^\t(\w+)\s*=\s*\{", terrain):
        block = braced_block(terrain, match.start())
        if re.search(r"\bis_water\s*=\s*yes", block) and (match.group(1) == "ocean" or re.search(r"\bnaval_terrain\s*=\s*yes", block)):
            sea_terrains[match.group(1)] = re.search(r"\bminimum_seazone_dominance\s*=\s*(\d+)", block)
    require({"ocean", "water_fjords", "water_shallow_sea", "water_deep_ocean"} <= set(sea_terrains), f"sea terrain categories changed: {sorted(sea_terrains)}")
    undefined_dominance = sorted(name for name, value in sea_terrains.items() if value is None or int(value.group(1)) <= 0)
    require(not undefined_dominance, f"sea terrains lack minimum_seazone_dominance: {undefined_dominance}")
    region_terrains: set[str] = set()
    for path in (mod_root / "map" / "strategicregions").glob("*.txt"):
        region_terrains.update(re.findall(r"\bnaval_terrain\s*=\s*(\w+)", read(path)))
    require(region_terrains <= set(sea_terrains), f"strategic regions use sea terrains without a dominance value: {sorted(region_terrains - set(sea_terrains))}")

    # Native N007 follow-up: the 8 November error.log rejected these forms in every owner that
    # wrote them, and each rejection voided the rest of the enclosing definition.
    #  - ">=" and "<=" are not script operators; check_variable takes var/value/compare.
    #  - "political_power" is not a trigger; the installed build defines has_political_power.
    #  - "any_faction_member" is not a trigger; any_allied_country excludes the scope itself.
    #  - an empty available_for/blocked_for list drops the role of an AI template entry.
    # Static form check only, not native acceptance.
    rejected = (
        (re.compile(r"[<>]="), "'>=' or '<=' operator"),
        (re.compile(r"(?<![\w.:@])political_power\s*[<>=]"), "bare political_power trigger"),
        (re.compile(r"\bany_faction_member\b"), "any_faction_member trigger"),
    )
    offenders: list[str] = []
    for folder in ("common", "events", "history"):
        for path in sorted((mod_root / folder).rglob("*.txt")):
            relative = path.relative_to(mod_root).as_posix()
            for number, line in enumerate(path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
                code = re.sub(r'"[^"\n]*"', '""', line).split("#", 1)[0]
                for pattern, label in rejected:
                    if pattern.search(code):
                        offenders.append(f"{relative}:{number}: {label}")
                if relative.startswith("common/ai_templates/") and re.search(r"\b(?:available_for|blocked_for)\s*=\s*\{\s*\}", code):
                    offenders.append(f"{relative}:{number}: empty AI template country list")
    require(not offenders, f"script forms the installed parser rejects ({len(offenders)}): {offenders[:8]}")

    # Native O001: 1.19 powers factories from NGame.ENERGY_RESOURCE, "coal" unless a mod
    # define says otherwise, and no Strangereal state has coal. The resource the mod names
    # must be one its own states carry, or every country starts in an energy deficit.
    # Static presence check only, not native acceptance.
    energy = None
    for path in sorted((mod_root / "common" / "defines").glob("*.lua")):
        for match in re.finditer(r'(?m)^\s*NDefines\.NGame\.ENERGY_RESOURCE\s*=\s*"(\w+)"', re.sub(r"--[^\n]*", "", read(path))):
            energy = match.group(1)
    require(energy is not None, "no mod define sets NGame.ENERGY_RESOURCE; the engine default is coal")
    deposits = 0
    owners_with: set[str] = set()
    owners: set[str] = set()
    for path in (mod_root / "history" / "states").glob("*.txt"):
        state = re.sub(r"#[^\n]*", "", read(path))
        owner = re.search(r"\bowner\s*=\s*(\w+)", state)
        if owner is None:
            continue
        owners.add(owner.group(1))
        amount = re.search(rf"\b{energy}\s*=\s*([0-9.]+)", state)
        if amount and float(amount.group(1)) > 0:
            deposits += 1
            owners_with.add(owner.group(1))
    require(deposits > 0, f"energy resource {energy!r} is on no state")
    # PLH is the one-state placeholder owner of state 171 and has no industry to power.
    without = sorted(owners - owners_with - {"PLH"})
    require(not without, f"start countries with no {energy} for energy: {without}")

    print(
        "Native compatibility contracts passed: mapper IDs, Osea division names, tech rows, Sapin bonus, "
        "MANPATS rewards, tech localization, regent guards, Sapin decision structure, infantry grants, "
        f"BLK/OSE name lists, variant DLC wrappers, and {len(chronology['cases'])} selected startup consumer cases."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
