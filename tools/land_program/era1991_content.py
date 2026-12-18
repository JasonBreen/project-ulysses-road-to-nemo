"""Decisions for restoring the archive land tree; everything else is a mechanical rule.

Source layer: the technology identifiers, tree shape, costs and modifiers are
the April 5, 2024 archive (mod provenance). Every value written in this file is
provisional gameplay: a year, a name or a carried-over unlock chosen so the
restored tree loads on HOI4 1.19 and the 1991 starts keep what they have. None
of it is official ACE COMBAT material.
"""

# Archive nodes that sit in a folder but carry no start_year. They share the
# first artillery row with antiair_1, the only dated node on that row (1985).
START_YEARS = {
    'gw_artillery': '1985',
    'spg_artillery_1': '1985',
    'motorized_rocket_unit': '1985',
}

# Defined today by common/technologies/ac_native_compatibility.txt, which the
# 1.19 port wrote because the archive unlocks named removed equipment. They move
# to the archive's place in the tree (file, folder position, parent paths,
# research cost) and keep what the port gave them: its unlocks, its categories,
# its 1991 start year and its display names. The port year also keeps
# mechanised_infantry (1985) the earliest unlock of mechanized_equipment_1; the
# archive year of ifv1 (1981) would move that choice to ifv1.
PORT_NODES = ('ifv1', 'imv1', 'infantry_manpats')

# Installed identifiers that are not archive technologies but must stay defined.
# The generator derives the list (granted by a start, or named by an installed
# script that still loads or by land_content.py) and fails if it differs, so a
# new dependency is reviewed here instead of appearing silently.
ANCHORS = {
    # Granted by country histories: hidden, and they keep what the starts consume.
    'granted': ('antitank3', 'armored_car1', 'armored_car2', 'artillery1', 'basic_medium_art', 'interwar_antiair',
                'interwar_antitank', 'rocket_artillery'),
    # Only named: hidden and empty, so the name resolves and nothing is unlocked.
    # artillery2 is not here: its only user was the tracked-artillery bridge in
    # land_content.py, which now stands on the archive's artillery_tech_2.
    'named': ('advanced_medium_tank', 'amphibious_mechanized_infantry', 'amphibious_tank', 'antiair2',
              'basic_heavy_tank', 'basic_medium_tank', 'basic_medium_td', 'gwtank', 'improved_medium_tank',
              'rangers_tech', 'tech_trucks'),
}

# The 1.19 port wrote the technology on the left into country histories where
# the archive had the node on the right. The histories are unchanged, so a new
# game grants the visible node to every holder of the stand-in (generated
# common/on_actions/ac_land_era1991.txt). Each visible node unlocks nothing its
# stand-in does not already give the starts; antiair_1 also carries the
# anti-air building allowance the installed interwar_antiair used to give.
START_BRIDGES = (
    ('interwar_antiair', 'antiair_1'),
    ('basic_medium_art', 'spg_artillery_1'),
    ('main_battle_tank', 'main_battle_tank_0'),
)

# The sixteen archive nodes with a blank or missing name. Neutral functional
# names from the node's family, effect and place in its line; provisional
# gameplay names, not archive text. ETH_improved_irregular_infantry_tech is a
# hidden country node and is left unnamed.
PROVISIONAL_NAMES = {
    'antiair_4': 'Anti-Aircraft Artillery IV',
    'artillery_tech_1': 'Artillery Development I',
    'artillery_tech_3': 'Artillery Development III',
    'artillery_tech_5': 'Artillery Development V',
    'artillery_terrain_2': 'Artillery Terrain Training II',
    'artillery_brk_2': 'Artillery Breakthrough Support II',
    'artillery_def_2': 'Artillery Defensive Fire II',
    'spg_artillery_2': 'Self-Propelled Artillery II',
    'spg_artillery_4': 'Self-Propelled Artillery IV',
    'motorized_rocket_unit_ha_1': 'Rocket Artillery Hard-Target Rounds I',
    'motorized_rocket_unit_ha_2': 'Rocket Artillery Hard-Target Rounds II',
    'motorized_rocket_unit_terrain_1': 'Rocket Artillery Terrain Training I',
    'motorized_rocket_unit_0_5': 'Rocket Artillery Development I',
    'motorized_rocket_unit_brk_1': 'Rocket Artillery Breakthrough Support I',
    'motorized_rocket_unit_3': 'Rocket Artillery III',
}
UNNAMED_HIDDEN = ('ETH_improved_irregular_infantry_tech',)

# Placeholder text the archive left in description keys.
PLACEHOLDER_DESCRIPTIONS = ('', 'xxx')

# Plain words for the description sentences.
STAT_WORDS = {
    'soft_attack': 'soft attack', 'hard_attack': 'hard attack', 'air_attack': 'air attack', 'defense': 'defence',
    'breakthrough': 'breakthrough', 'max_organisation': 'organisation', 'max_strength': 'strength',
    'armor_value': 'armour', 'maximum_speed': 'speed', 'recon': 'reconnaissance', 'ap_attack': 'piercing',
    'reliability': 'reliability', 'suppression': 'suppression', 'supply_consumption': 'supply use',
    'default_morale': 'recovery rate', 'entrenchment': 'entrenchment', 'initiative': 'initiative',
    'casualty_trickleback': 'trickleback', 'experience_loss_factor': 'experience loss',
    'equipment_capture_factor': 'equipment capture', 'fuel_consumption': 'fuel use',
    'acclimatization_hot_climate_gain_factor': 'hot-climate acclimatisation',
    'acclimatization_cold_climate_gain_factor': 'cold-climate acclimatisation',
}
MODIFIER_WORDS = {
    'land_night_attack': 'night attack', 'special_forces_cap': 'the special forces limit',
    'special_forces_no_supply_grace': 'special forces endurance without supply',
    'special_forces_out_of_supply_factor': 'special forces out-of-supply penalties',
    'special_forces_training_time_factor': 'special forces training time',
}
