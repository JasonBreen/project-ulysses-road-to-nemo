# HOI4 1.19 port log

Target: Hearts of Iron IV **1.19.3 "Operation Postern"** (local Steam install). Source: Project Ulysses open alpha v0.2 (April 2024), built for 1.13/1.14.

Policy decisions made during the port:

- **Original look wins.** Where the mod overrides a vanilla GUI with its own layout (main menu, scenario/country select, tech tree), the original Project Ulysses file is kept. Elements the 1.19 engine looks up but the old file lacks are added as **hidden stubs** (moved to `x = -20000`). Invisible `positionType` anchors keep their vanilla coordinates, because the engine moves windows to them.
- **No vanilla (WWII) visuals.** Anything the player sees should be Strangereal or mod art. Vanilla sprites still visible are listed under "Open items".
- **Vanilla mechanics are welcome.** Stale 1.14 copies of vanilla rules files are dropped, so 1.19 rules (traits, buildings, abilities) apply.

Migration scripts live in [`tools/port_1_19/`](../tools/port_1_19/). They are one-off and read HOI4 from `G:\steamlbirary\steamapps\common\Hearts of Iron IV`.

## Verified in game (2026-10-17)

Belka, 1 Jan 1991 bookmark: menu → scenario → country select → campaign start → ran to Feb 1992 at speed 5 with no crash. Checked the research panel (Experimental Facilities tab), tech tree tabs (infantry, armour), the government view, decisions, and the national focus tree with continuous focuses.

`error.log` comparison against the untouched v0.2 on 1.19:

| | v0.2 on 1.19 | after port |
|---|---:|---:|
| Total lines | 14,786 | 12,710 (including a year of runtime) |
| "will most likely crash the game" warnings | 24 | 2 |
| Errors attributed to mod files | 264 | 175 |
| Errors attributed to vanilla files | 5,484 | 3,312 |

## Changes

### Descriptors and fork identity
- `supported_version="1.19.*"`, version `0.3-dev`, name **Project Ulysses: Continuation**. The stale developer `path=` and the original team's `remote_file_id` are removed from the embedded descriptors.
- The main-menu version label is now localisation key `PU_MAIN_MENU_VERSION`: "CONTINUATION FORK v.0.3-dev ---------- ROAD TO ITHACA" (Aces font, original position).
- The welcome screen header is now `PU_WELCOME_HEADER`. A fork note crediting the original team is appended to the welcome text.

### Crash fixes
- **Main menu GPU crash (~20 s after the menu appears).** 1.15+ has a background manager that rotates menu backgrounds from `gfx/loadingscreens`, which the mod `replace_path`s. Fixes:
  - The original menu is restored with no `Background` element, as in v0.2.
  - `common/frontend/backgrounds/base_backgrounds.txt` lists only the mod's `load_1`–`load_7`.
  - `load_1`–`load_3` are re-encoded from 24-bit RGB (no D3D11 format exists for it) to 32-bit BGRA.
  - `load_N_small.dds` thumbnails are generated.
- **Undefined GUI types** (`mainmenu_dlc_ownership`, `owned_dlc_item`, `change_background`, `country_filter`, …) are added as hidden stubs. See `restore_original_gui.py`.
- **Tech tree tabs not switching.** `nsb_armour_folder` is defined in `technology_tags` again (with `available = { always = no }`). The 1.19 engine and scripts expect it, and the folder never shows.
- **New 1991 game crashed on its first daily tick (1.19.4.2, crash log 2026-11-06 16:10).** This is a static fix; it has not been confirmed in game.
  - The 1.19.4 vanilla `common/on_actions/14_sea_on_actions.txt` runs Earth-only China, Japan and Southeast Asia setup in `on_startup`.
  - Its "Great Wall" block adds province modifiers to hard-coded Earth province IDs. In the Strangereal map, states 328 and 607–610 exist but hold unrelated provinces, and provinces 11822, 11855 and 11886 do not exist (the map ends at 11351).
  - The mod now overrides the file with an empty `on_actions` block, like the older DLC files in that folder.
  - `tools/Test-VanillaStartupHazards.py` checks the override. With `--reference-game-root`, it also scans every vanilla on_actions file the mod still loads for province modifiers and for province IDs beyond the mod map, so a future patch that adds one fails the static suite.
- **Every vanilla `common/on_actions` file is now overridden (28 November 2026, static).** Seven files still loaded in full: `00`, `05_lar`, `10_toa`, `12_wuw`, `13_goe`, `15_mun` and `16_taog`.
  - The vanilla `00_on_actions.txt` `on_startup` builds the Kiel and Panama canals and a dam with `add_building_construction` on Earth state and province numbers (state 58 province 6389, state 685 province 7617, state 285 province 4864), then sets up Earth countries for about 3,400 lines. The earlier scan missed it because it only looked for province modifiers and province IDs beyond the mod map.
  - The five DLC country files are blank, like `14_sea_on_actions.txt`.
  - `00_on_actions.txt` and `05_lar_on_actions.txt` are trimmed to their general mechanics, copied from the vanilla file without event calls or Earth conditions: commander sickness, wounds, promotion and capture, the marine and paratrooper doctrine effects, compliance loss on a change of ruling party, operative capture and detection, and the weekly AI operation update. Everything else in them fired events that `replace_path="events"` had already removed, or tracked Earth achievements.
  - `tools/Test-VanillaStartupHazards.py` now fails if a trimmed file gains startup setup, an event call, a country tag or a numbered state, and with `--reference-game-root` it fails if the installed game has an on_actions file the mod does not override.
- **Descriptor drift.** `replace_path="common/ai_templates"` and `"common/ai_equipment"` were only in the embedded `descriptor.mod`. `ProjectUlysses.mod` and the wrapper `mod/2985041246.mod` now carry them too, and the same test requires all three descriptors to replace the same folders.
- **Dynamic civil-war tags.** `common/country_tags/zz_dynamic_countries.txt` maps D01–D50 onto `countries/D01.txt`–`D15.txt`, but `common/countries` is replaced and the mod shipped none of them (nor did the archive). The fifteen files now exist, each a single colour line. The Sapin and Ustio `start_civil_war` effects are the consumers. Not run in game.
- **Belkan War name.** `localisation/english/war_I_english.yml` (capital I, no BOM) could not load. It is now `war_l_english.yml` with a BOM. Whether the engine uses its `WAR_NAME_BLK_OSE` key has not been checked in game.
- **Music player:** `superevent_station` (from `music/superevent_music.txt`) had no `<station>_faceplate` / `_stations_entry` GUI. Added `interface/pu_superevent_music_station.gui`, hidden, with album art built from the mod's Belkan War superevent picture.

### Map: "Failed to load the map"
- All 326 strategic regions had empty `weather={}`. Each now gets the weather of the vanilla region with the closest mean latitude and the same land/sea type, measured on `provinces.bmp` (both maps are 5632×2048). Script: `gen_weather.py`.
- `rivers.bmp` header `biClrUsed`/`biClrImportant` changed from 256 to 0. The engine checks `GetColors() == 0` ("Palette in rivers.bmp is probably not correct").
- `map/buildings.txt` is migrated to 1.15+ spawn points by `migrate_map_buildings.py`:
  - `naval_base`, `rocket_site` and `nuclear_reactor` become `*_spawn`.
  - `naval_headquarters` and `naval_supply_hub` are added at naval bases.
  - `special_project_facility_spawn` goes on every land province.
  - `stronghold_network` goes on every state.
- Positions are added for state 367 (rocket site, which the mega gun emplacement also uses, and fuel silo) and for 26 states without a radar station.
- Six lake provinces are removed from state 541.

### Rules rebased on 1.19
- Removed the old-vanilla copies `common/country_leader/00_traits.txt` (the source of 147 `command_cap` errors) and `common/buildings/00_buildings.txt` (1.14 building syntax, missing all 1.15+ buildings).
- `generic_leader_abilities.txt` is now the 1.19 file plus the mod's `has_cheap_*` exclusions. In `cheap_leader_abilities.txt`, the removed `add_temporary_buff_to_units` became `unit_modifiers`.
- Air modifiers removed in 1.15+ (`air_<mission>_attack/defence/agility_factor`) are mapped to `air_superiority_efficiency`, `air_cas_efficiency`, `air_intercept_efficiency` and `air_strategic_bomber_bombing_factor`/`_defence_factor`. Changed files: `ideas/sapin.txt`, `ideas/gebet.txt`, `dynamic_modifiers/ac_dynamic_modifiers.txt`. Values that collided in the same block are summed.
- The anti-air construction in the Gebet focus no longer passes `province =`, because AA is a state building in 1.19.
- `technology_tags`: added the 1.15–1.19 categories referenced by vanilla doctrines, MIOs and special projects.

### Doctrines (1.17+ system)
- Removed the old `land_doctrine.txt` / `special_forces_doctrine.txt` techs and the `countrydoctrinetreeview.gui` override.
- Starting grand doctrines:

| Nation | Land | Naval | Air |
|---|---|---|---|
| Belka | Mobile Warfare | Fleet in Being | Strategic Destruction |
| FATO | Mobile Warfare | Base Strike | Operational Integrity |
| Gebet | Grand Battleplan | Fleet in Being | Battlefield Support |
| Osea | Superior Firepower | Base Strike | Operational Integrity |
| Ustio | Superior Firepower | Convoy Raiding | Operational Integrity |

### GUI, sprites, localisation
- Dropped stale 1.14 copies of vanilla views (diplomacy, politics, production, state, trade, division designer, unit view, in-game menu). 1.19 versions load instead; the mod made no visual changes to them.
- The `.gfx` overrides (`Technologies`, `countrytechtreeview`, `plane_modules_icons`, `subuniticons`) keep the mod sprites, with the 1.19 sprite names they lacked appended so lookups resolve.
- Partial localisation overrides (`core`, `equipment`, `research`, `unit`, `plane_designer`, `factions`, `parties`) moved to `localisation/english/replace/pu_*.yml`, so 1.19's new UI strings exist. Mod keys still win.

## Open items

1. **Vanilla visuals.** The static inventory and rebinding are in [VANILLA_VISUAL_SCRUB.md](VANILLA_VISUAL_SCRUB.md). Continuous-focus names, grand-doctrine aliases, the shared building strip, manufacturer and Earth idea icons, and the Earth technology-tab photographs are rebound to mod art or marked placeholders. Special-project icons and the appended `.gfx` texture paths were already mod art. 3D building meshes and unconfirmed subdoctrine sprite names remain open, and none of this was checked in HOI4.
2. **Vanilla-content noise.** ~3,300 errors from Earth-country focuses, events, decisions, scripted effects, special projects and MIOs that reference removed tags and equipment. Silence them with empty overrides, and replace special projects with Strangereal superweapon projects.
3. **Block/override vanilla AI templates and default.txt, fix doctrine keys.** Static work done (2026-11-05). This is not native acceptance. `descriptor.mod` `replace_path`s `common/ai_strategy`, `common/ai_templates`, and `common/ai_equipment`. It does not replace `common/doctrines`, and the mod still does not ship that folder, so vanilla 1.17+ grand doctrines load. `default.txt` is a 1991 weight file: infantry, mechanized, motorized, fighter/strike/naval air, and screen/submarine/convoy naval roles. It has no `armor` `role_ratio` and no `date < 1940` template block. The carrier naval-bomber ratio uses the installed id `cv_naval_bomber` (corrected 15 November 2026; `cv_nav_bomber` was a malformed token in the native log). `generic_planes.txt` and `generic_naval.txt` no longer contain WWII designer blocks. The existing 63 templates still use `role`, `available_for`, `upgrade_prio`, and `target_template`. `generic.txt` is a modern fallback. Service templates were added for BLK, OSE, SAP, FAT, EMM, EVA, and PLH. The Spayca AI target no longer asks for `light_armor` (`modern_armor` instead); the retained OOB was not edited. History `set_grand_doctrine` values use 1.17+ ids (`superior_firepower`, `mobile_warfare`, `grand_battleplan`, `fleet_in_being`, `trade_interdiction`, `base_strike`, `operational_integrity`, `strategic_destruction`, `battlefield_support`). Ustio's naval `new_convoy_raiding` is `trade_interdiction`. Native confirm is still required: those keys assign, the AI builds the modern templates, and a running session has no 1940 block. Subdoctrine bonuses that still name vanilla unit types are a separate open item.
4. **History data.** Mostly repaired on `claude/fill-open-gaps` (static checks in `tools/Test-HistoryDataCleanup.py`):
   - Invalid ship name groups (Sapin, FATO). Fixed with `common/units/names/00_SAP_names.txt` / `00_FAT_names.txt` using the starting-fleet names.
   - Equipment variants with icon `xxx` (Belka ADB-00; the Merlin Mark II variant already had a valid icon). Fixed; the FATO `large="xxx"` portrait and the Perbla/Spayca `division_names_group = xxx` references were fixed in the same pass.
   - The P-3 Orion has an invalid module layout. Still open: statically consistent with the installed large-airframe archetype; needs a native error log to identify the exact module.
   - Nordennavic popularities don't add to 100. Fixed (98 → 100 via neutrality 9).
   - DEL/SHI character conflict. Fixed: Shilage recruits its own generated government office instead of Delarus's leader.
   - Empty `UST_mercs_1` and missing `UST_moblise_militia_focus_oob`. Fixed in source as provisional gameplay: the decision and focus now load real infantry detachments from templates and equipment Ustio already has in 1991, with a capital fallback and a one-shot guard. Neither file is a country-history starting army. Native spawn is untested. The 15 unloaded legacy OOBs were not moved.
5. **Subdoctrine bonuses** target vanilla unit types (`super_heavy_artillery`, `support_ship`, …). Mod units need their own subdoctrine tuning.
6. **Two January 1991 bookmark files, not identical.** `common/bookmarks/blitzkrieg.txt` and `common/bookmarks/the_gathering_storm.txt` both set `date = 1991.1.1.12` and `default = yes`. `blitzkrieg.txt` lists BLK (bookmark `ideology = fascism`), OSE, UST, SAP, GEB, EMM and EVA. `the_gathering_storm.txt` lists only EMM and EVA. The original setup screen shows one default bookmark. Belka's country history still has `ruling_party = neutrality`. That disagreement was flagged and not changed.
7. Test-only `events/crowbuildingdebugevents.txt` references undefined `stonehenge`/`megalith` buildings.
8. Remaining crash warnings: `id 48100001 50 already exists` (a duplicate unit or ship id in history) and a parse quirk on `gfx/loadingscreens/load_7.dds`. Neither crashed in testing.

## 1.19.5.0 (28 November 2026)

The installed game updated to `v1.19.5.0.7c6c` on 27 November. Compared file by file against the 1.19.4.2 engine copy kept from the 8 November session, `common`, `interface`, `events`, `history` and `map` are byte-identical and `checksum_manifest.txt` is unchanged; only `hoi4.exe` and one English localisation file differ. No mod override needed re-porting. The mod has not yet been launched on this executable.

Later the same day the automated reviewer of PR #94 booted the mod on 1.19.5.0 from the prepared isolated copy (`G:\Project-Ulysses-Native-20261128-first-playable`), hands-off, to 4 January 1991, and posted its readings on that pull request. That run was not made by the port work and covers only the opening days.

## 1.20.1.0 (28 November 2026): not ported

Steam updated the installed game to `v1.20.1.0.0fd1` (checksum `724a`) at 16:15 on 28 November 2026. The mod targets `1.19.*` and has not been launched on, or checked against, this build. The 1.19.5.0 engine copy in the isolated native root is unchanged and is now the reference for the static gate (`-ReferenceGameRoot G:\Project-Ulysses-Native-20261128-first-playable\engine`); the Steam folder is no longer a valid 1.19 reference.

Static comparison of the script, interface, history, map and English localisation files (6,144 files in 1.19.5.0, 6,162 in 1.20.1.0):

- 18 files added, none removed, 141 changed. The additions are a Romanian content set: a focus tree, events, ideas, a scripted GUI with `interface/ROM_diplomacy.gui`, two AI strategy plans, and `common/on_actions/17_ttbe_on_actions.txt`.
- That new on_actions file has an `on_startup` block and the mod has no override for it, so `tools/Test-VanillaStartupHazards.py` fails against a 1.20.1.0 reference. This is the check working as intended.
- Changed files the mod also ships under the same name, and so would need comparing before a port: `common/game_rules/00_game_rules.txt`, `common/modifiers/00_static_modifiers.txt`, `common/ideas/_economic.txt`, `common/ideas/_manpower.txt`, `common/decisions/_generic_decisions.txt`, `common/on_actions/00_on_actions.txt`, `common/on_actions/06_bftb_on_actions.txt`, `common/technologies/MTG_naval_Support.txt`, `infantry.txt` and `artillery.txt`, `interface/frontendmainview.gui`, `interface/Technologies.gfx`, `interface/decisions.gfx`, and the two bookmark files. `common/defines/00_defines.lua` also changed.
- The installed `infantry.txt` gained one hidden technology, `TtbE_river_fleet_tech`.

What the executable itself changed is unknown. Whether to move the target to 1.20.1.0 or hold it at 1.19.5.0 is an owner decision; until then all static and native evidence is for 1.19.5.0.

The owner chose to port on 14 December 2026. The port continues in [PORT_1_20.md](PORT_1_20.md).
