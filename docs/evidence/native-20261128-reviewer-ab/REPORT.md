# Native `error.log` triage, 28 November 2026 (reviewer A/B run)

## Provenance

- **Who ran it.** The automated reviewer of PR #94 ran an unattended A/B. Nobody on this branch launched HOI4, and the repairs below were written from the log afterwards. Every claim about the engine in this file rests on that reviewer run.
- **Engine.** Hearts of Iron IV `Operation Postern v1.19.5.0.7c6c`, build time 5 November 2026. `system.log` reports checksum `f672` with the mods loaded and 36 active DLC; none was disabled.
- **Payload.** Commit `ef8f0a58` (`claude/first-playable-energy-oil`). The reviewer also loaded a one-file observer mod, `ulysses_ab`, which writes one `on_daily` line to `game.log` for three tags. No `error.log` entry names it.
- **Log.** `ab-probe-94/logs/error.log`, 31,924 lines, SHA-256 `c467f040e34c7b32e5534827593c4562a50940872abad9c8d1029b9975fd1b1e`. The log itself is not committed. The sibling runs `ab-probe-93` (commit `4af0f883`, the same payload without the oil define) and `ab-profile-94` give the same owner totals to within eleven unattributed entries, and the same 495 mod entries.
- **Session.** A new 1991 game as Belka, left alone from 1 January to 4 January 1991 (first dated entry `1991.01.01.12`, last `1991.01.04.18`). No crash folder or dump was written.

## What this run does and does not show

It is a four-day boot. It shows what the engine rejects while loading every file, while starting the 1991 bookmark, and in the first four days of AI activity. 30,371 of the 31,432 entries were written before the first game hour.

It does not exercise a focus completion, a decision taken by the player, an event chain, a war, a release, a save and reload, or any interface the reviewer did not open. A class that is absent from this log is not thereby working. Nothing here is a campaign test.

## How the table was made

```
python -B tools/native_logs/triage.py --log <native root>/ab-probe-94/logs/error.log \
  --mod-root mod/2985041246 --mod-commit ef8f0a58 \
  --reference <native root>/engine \
  --output-dir docs/evidence/native-20261128-reviewer-ab \
  --label "ab-probe-94 error.log; HOI4 1.19.5.0; payload ef8f0a58; reviewer A/B run of PR #94"
```

`--mod-commit` indexes the files the payload shipped, so later edits on a branch do not move an entry between owners. `--reference` is a read-only copy of the same 1.19.5.0 build. Add `--check` to compare instead of write. The tool reads; it starts nothing.

The three tables were written by the tool as it stood at commit `6471e5e9`. That version misread one header form, and the tables could not be regenerated after it was fixed: see "Parser defect found in review" below before using any total.

- `triage.tsv`: one row per owner, file and message shape, with the count, the split between load and dated entries, and the first example.
- `mod_lines.tsv`: every distinct mod-owned entry with its line number in the payload.
- `summary.json`: totals by owner, file and shape.

An entry belongs to the first game-relative path it names. `mod` means the payload ships a file at that path. `installed` means only the game does. `unattributed` entries name no file.

## Totals

These are the counts the tool produced on 28 November. Each is a lower bound; the next section says why and by how much.

| Owner | Entries counted (lower bound) |
| --- | ---: |
| mod | 495 |
| installed | 12,120 |
| names a file neither side ships | 8 |
| unattributed | 18,809 |
| **all** | **31,432** |

The log has 31,924 lines. The tool read 31,432 of them as the start of an entry and folded the other 492 into the entry above. Some of those 492 continue a message that spans lines. At least six are diagnostics of their own.

## Parser defect found in review

The engine writes two header forms: `[time][date]: message` and `[time][date][file:line]: message`. The tool that produced these tables recognised only the first. A diagnostic written in the second form did not start an entry. It was appended to the entry above it, it was not counted, and it could give that entry a file the entry itself does not name. The review of PR #94 found this at `triage.tsv` line 1081, where a `Duplicate idea` entry carries two `common/ideas/canada.txt` diagnostics.

`tools/native_logs/triage.py` now reads both forms, attributes a bracketed diagnostic to the file and line in its bracket, and writes the log's line count and continuation-line count to `summary.json`. `tools/native_logs/test_native_logs.py` holds a synthetic log with both forms.

**The three tables here were not regenerated, because the log no longer exists.** `ab-probe-94/logs/error.log` was not committed, and the native test root that held it was removed from the machine between 28 November and 8 December 2026. A search on 8 December found no copy: the root's folder names on every drive, the recycle bin of its drive, and the working folders of the automated reviewer and of this branch, compared by SHA-256. `triage.tsv`, `mod_lines.tsv` and `summary.json` are byte for byte the output of the earlier parser. `triage.py --check` cannot be run against them, and `summary.json` does not have the two new counts.

What the committed tables still show. This was measured on 8 December from the tables alone, by counting the tool's continuation mark followed by `[time][date][file:line]:` in the example column of `triage.tsv` and the message column of `mod_lines.tsv`, and by checking each bracketed path against the files the payload shipped (`git ls-tree ef8f0a58`). Examples are cut at 400 characters and shapes at 200, so each number is again a lower bound.

- **Entries: between 31,438 and 31,898.** The line count alone bounds it at 31,432 to 31,924. Six folded lines are visibly diagnostics of their own, and 26 are visibly not.
- **Six folded diagnostics are visible, in four entries.** All six read `Value does not belong to designated Script EnumType: mio_cat_eq_... not in script_enum_equipment_bonus_type`. They name `common/ideas/canada.txt:341` and `:356`, `common/ideas/japan.txt:4743` and `:4774`, `common/ideas/china.txt:2430` and `common/country_leader/taog_traits.txt:503`. The payload ships none of these four files. The same table attributes the three idea files to the installed game in other rows. `taog_traits.txt` has no row of its own, and without the engine copy it cannot be checked. The `japan.txt` example reaches the 400-character cut, so that entry may hold more. No entry of this class starts a row anywhere in `triage.tsv`: the earlier parser counted none of them.
- **Two entries have the wrong owner.** `Duplicate idea. opel is a duplicate.` and `missing static modifier definition: CHL_from_support_chile_static_modifier` name no file. They are listed as `installed` because of the diagnostic folded into them. Corrected for these and the six above, the totals are at least: installed 12,124 (12,123, with one more under "names a file neither side ships", if the game does not ship `taog_traits.txt`), unattributed 18,811, all 31,438. The mod total does not move.
- **No mod entry swallowed a diagnostic.** `mod_lines.tsv` lists all 353 distinct mod entries in full; none reaches its 600-character cut. 26 have a second line, and each is the second line of a two-line message (the division template and relative focus errors), not a header. A mod-file diagnostic folded into an installed or unattributed entry would not be in that list. None of the six visible ones is one.
- **The other 460 folded lines are not itemised.** The examples that show any are quoted multi-line errors in installed scripted effect and scripted trigger files (six groups, 91 entries). An example is only the first entry of its group, so how many of the 460 are further bracketed diagnostics cannot be recovered. One group to read with that in mind: the shape of the 118 `is not in script enum script_enum_equipment_bonus_type` entries reaches the 200-character cut, so anything folded into the other 117 would not show.

Every count in this document is therefore a lower bound for its class, and the one class known to be written with a file bracket was not counted at all. The repairs and decisions below were made from the source lines the entries name, not from the totals, and none of the six visible diagnostics names a mod file. Triage the next native log with the fixed tool. Its tables will not compare line for line with these.

## Repaired on `claude/first-playable-native-log-fixes`

Counts are entries in this log. "Should remove" is an inference from the files; no native run has confirmed any of it.

| Class | Entries | Repair | Why it is the same behaviour or the evident intent |
| --- | ---: | --- | --- |
| `invalid focus for ai strategy <Earth focus>` (unattributed) and everything naming `common/ai_strategy_plans/*` (installed) | 13,453 + 1,685 | `replace_path="common/ai_strategy_plans"` in the three descriptors | All 6,248 focus IDs in those entries occur in the 128 installed plan files and in none of the mod's AI files. No mod file names any of the 376 installed plans, and neither the trigger nor the effect documentation of the build has a way to address a plan by name. The mod's own plan files in that folder still load. |
| `has_war_with` / `has_opinion` / `is_major`: `Invalid Scope ... provided: State` | 63 | `common/decisions/OSE_decisions.txt`: the three AI weights of `ose_support_democratic_opposition_in_country` test `FROM = { owner = { ... } }` | The decision is `state_target = yes`, so `FROM` is the target state. Its own `complete_effect` already reaches the country through `FROM = { owner = { ... } }`. The weights were void; they now read the country they were written about. |
| `Missing icon shine for focus` on the regional foundation tree | 36 | `tools/institutions/build_art.py` binds `<icon>_shine` to the icon texture for the 36 focuses | The other generated trees already do this. No texture changes. |
| `Missing icon shine` on nine Belkan, one Gebet and one Osean focus; `Missing icon` on one Belkan focus | 13 | Four shines appended to `interface/ac_goals_shine.gfx` in that file's own form; `BLK_party_disagreements` names `GFX_goal_BLK_dlp_won_elections` | The icon token ended in `-convene_the_parliament`, which names no sprite; the part before the hyphen is the defined sprite. |
| `Missing icon` / `Missing icon shine` on `UST_democracy_in_authoritarianism` | 2 | Same hyphenated token; now `GFX_goal_UST_freedom_in_our_hearts` | As above. (The other 24 Ustio icon entries were already repaired on `claude/first-playable-presentation`.) |
| `Missing icon shine` on the twelve continuous focuses (unattributed) | 12 | New `interface/ac_expansion_continuous_shine.gfx` | Hand-maintained beside the generated icon file, because the generator is a shared art library whose source hash twelve other manifests record. |
| `Relative focus must be scripted before this` | 2 | `SAP_pre_belkan_war.txt` and `UST_shared.txt`: the anchor focus is moved above the focus positioned relative to it | Bytes of both blocks are unchanged. The engine ignored the relative position, so `sap_protecting_our_infantry` and `UST_they_are_coming` were drawn at absolute coordinates. |
| `Invalid focus scripted in trigger. has_completed_focus = <continuous focus>` | 48 | `tools/anea/build_system.py` and `tools/institutions/build.py` write only the in-progress half of the idle test for continuous focuses | A continuous focus is never completed, so `NOT = { has_completed_focus = X }` was always meant to be true for it. `has_shine_effect_on_focus` and `focus_progress` are kept. |
| `Invalid focus scripted in trigger` in `common/abilities/generic_leader_abilities.txt` | 24 | The twelve Earth-focus exclusions copied from the installed file are removed | Those focuses do not exist here, so the exclusions could never apply. `has_cheap_force_attack` and `has_cheap_last_stand` stay. |
| `Invalid name group 'GER'` / `'USA'` | 29 | `tools/world_legacy/build.py` drops `name_group = GER` (12) and `name_group = USA` (17) when it writes the Belkan and Osean histories | A country tag is not a ship name group, so the token was already dead. Receipt: `tools/history_data_cleanup_updates.json`. |
| `The division_names_group refers to the unknown tag` | 24 | New `common/units/names_divisions/ac_inherited_division_names.txt` defines the 22 groups the inherited templates name | Same form and wording as the existing `SAP_INF_01` and `PBL_*` compatibility groups: country name and branch, provisional gameplay labels, no lore claim. Templates are not edited. |
| `ac_release_snapshot_world: Invalid Scope ... provided: None` | 1 | `tools/release_foundations/author.py`: `on_startup` calls the snapshot inside `every_country` | See "One entry that matters more than its count" below. |
| `Tried to get dynamic token that does not exist: democratc` (unattributed) | 1 | `common/decisions/SAP_decisions.txt`: `popularity@democratic` | Spelling. |

That is 242 of the 495 mod entries, 13,466 unattributed entries and 1,685 installed entries: 15,393 in all. With the 24 Ustio icon entries already repaired on the base branch, the next log should be about 15,417 entries shorter, a little under half.

### One entry that matters more than its count

`on_startup` has no scope. The engine refused the scripted effect that records which release countries exist at the start (`provided: None`); the reading here is that an effect refused for its scope does not run. The same line then observed every existing release country, but none of the seven release tags owns a state in 1991, so nothing else took the snapshot at start. The next call is in country scope, from a release event or from `on_release_as_free`. In the second case the released country already exists when the snapshot is finally taken, so the snapshot would file it as present from the start and skip its foundation projects. That consequence is read from the script, not observed: the run released nobody. The snapshot now runs in country scope at start; its registry flag makes every call after the first a no-op. `tools/fato_south_belka/source_contract.py` admits exactly that byte transition of the generated on-action file.

## Mod entries left as they are

| Class | Entries | Why |
| --- | ---: | --- |
| `recruit_character should only happen in game/history files` in eight generated effect files | 164 | The regime and release effects recruit an office the first time it is needed. The 15 November ledger already records this as logged by design. Whether the engine performs a recruit outside a history file is not shown by a four-day boot. Moving the recruits into histories would put every dormant office in the politics view at start: an owner decision. |
| `Missing icon` / `Missing icon shine` in `BLK_election_tree.txt` | 34 | Seventeen focuses with `icon = placeholder`, mounted on no tree. Mounting or deleting the tree is already an open owner decision in `docs/NEXT_TASKS.md`. |
| `Invalid focus scripted in trigger` in `common/continuous_focus/generic.txt` | 10 | Three Earth-only continuous focuses (`DEN_*`, `ETH_*`) kept from the installed file. The generator already drops the Swiss ones; dropping these too removes three textures that the visual scrub and the art manifests name. Owner decision. |
| The same in `common/ideas/_economic.txt` and `common/technologies/support.txt` | 12 | Installed-file copies whose bytes are held by several source captures. Dead conditions on Polish, Spanish and Italian focuses; no effect here. |
| Osean `A-10 Thunderbolt II` variant: wrong category, thrust below weight, unbuildable | 3 | Needs a module choice. Not mechanical. |
| Second `recruit_character = OSE_hiroto_george` | 1 | `tools/world_legacy` compares Osea's politics and leaders with its frozen baseline node for node; the removal needs that projection extended. The engine ignores the duplicate. |
| `set_AI_strategies_on_every_possible_country_delayed` in `07_nsb_on_actions.txt` | 2 | Undefined effect in a preserved installed-file copy held by the air and naval captures. Recorded as untouched on 15 November. |
| `Unexpected token: base` in `history/units/OSE_navy_dlc.txt` | 1 | A stray `base = 4483` inside a task force, in a file held by three captures and the legacy intake. The task force keeps its `location`. |
| `map/buildings.txt error at line 60805: invalid arguments count` | 1 | The file has 60,804 lines and ends in a newline; the installed file does not. Probably the empty last line. Held by the release intake as a physical map input; not changed on an inference. |
| `Duplicate texture 'Concrete031_1K_Color.dds'` | 1 | Two map-object folders ship the same texture name. Asset question. |

## Unattributed and installed classes

No class was silenced without showing that the mod takes nothing from the files involved. Only `common/ai_strategy_plans` met that bar.

| Class | Entries | Decision |
| --- | ---: | --- |
| `Technology "fighter2" has invalid folder "air_techs_folder"` and three more | 3,848 | **The mod's own, not repaired here.** `fighter2`, `improved_small_airframe` and `rocket_engines` each carry a second `folder = { name = secret_weapons_folder ... }`, and `common/technology_tags/00_technology.txt` has that folder commented out. The engine names the technology's first folder in the message, and repeats the four lines (the fourth is `cv_fighter2`, a sub-technology of the first) 962 times. Deleting the three dead blocks is twelve lines. The three files are held by the air, land and naval source captures and by the world-start, replacement and research-font receipts, which demand an explicit recapture; `tools/land_program` is being replaced on another branch. Trialled and reverted. The land-tree branch, which recaptures those contracts anyway, is the place for it. A static guard pins the list at exactly these three. |
| `has_completed_focus = <Earth focus>` in installed scripted localisation, effects, ideas, triggers, name lists and more | 8,674 | Left. Installed Earth content that still loads. `FR_SCRIPTING_FULL_AUTOMATED.txt` alone is 3,084 entries, but it serves the installed French localisation, so blanking it would break the French interface. The Earth scripted effects (2,186), ideas (1,648) and triggers (823) call one another and are called by installed files that still load; blanking them needs a closure over every caller, which is the open "silence vanilla content" task in `docs/NEXT_TASKS.md`. |
| Installed `common/decisions/categories/*` | 836 | Left, close call. The mod defines all 112 categories its decisions use and names no installed-only category, so a `replace_path` would be safe for the mod. But nine installed `common/bop` files and the agency upgrades name those categories, and how the engine treats a balance of power whose category is gone cannot be told from files. Needs one native boot. |
| `has_game_rule: game rule ... does not exist` in installed files | 1,102 | Left. A consequence of the mod's own game rules replacing the installed ones; 880 of them are in the plan files and go with the first repair, the rest go with the two rows above. |
| `<TAG> - is missing a history file.` | 724 | Left. `#replace_path="common/country_tags"` is commented out in the descriptors on purpose: the Earth tags stay defined so that the installed files above still parse. |
| `<ac_ equipment> ... is not in script enum script_enum_equipment_bonus_type` | 118 | Left. The message says the enum is documentation. |
| `invalid database object for effect/trigger: <technology>` | 107 | Mostly installed files asking for technologies the mod replaced. Five are the mod's: the `add_tech_bonus` of the generic naval focus names five doctrine technologies that 1.17 removed, so that reward is void. Choosing its replacement is an owner decision. |
| `Failed to generate a name for a character of origins <country>` | 100 | Left. The engine could not name a generated character for 51 countries. Writing name lists is not mechanical. |
| `Incorrect usage of supply_factor modifier (use supply_consumption_factor instead)` | 42 | Left. The four ideas this run reported give `supply_factor = +0.05..0.15` as a bonus; a generated Usea Depth file uses it too. The suggested modifier is a consumption factor, where the same sign is a penalty. Value and sign are an owner decision. |
| `mio:` / `sp:` tokens that match nothing | 131 | Installed files naming organisations and projects the mod replaces. No mod file names them. |
| Installed `music/*.txt` song triggers | 16 | Left. Blanking them removes DLC music stations from the player. Owner decision. |
| `Country "BLK" does not have any equipment variant ...`, `Found no grid box for tech ifv1`, land technologies | 19 + 3 | Land programme; superseded on the land-tree branch. |
| `Found multiple potential grid boxes for tech ...` | 36 | Left. Industry and naval grid boxes in the research screen; needs the screen open to judge. |
| `<state> has too many buildings`, one province-building override | 7 | Left. Six states over their slot count. Which building goes is balance. |
| `Error loading flag for country SET` | 3 | Left. Art. |

## Unit ID `48100001`

No log in the run folder names it: not `error.log`, `game.log`, `setup.log`, `system.log` or `text.log`, in any of the three runs. The static scan on this branch finds no duplicate either. The 1.19.5 build did not report it, so there is nothing to repair. The open item in `docs/NEXT_TASKS.md` can close unless a later log shows it.

## Static guards

`tools/native_logs/test_native_logs.py` reproduces each repaired class from the files alone. Run against the payload commit it reports the same focuses, files and line numbers as the engine did; run against this branch it passes. It also pins the three technology folders, the unmounted placeholder tree and the duplicate recruit as recorded exceptions, so a new offender fails. It is wired into `tools/Test-UlyssesStatic.ps1` and `.github/workflows/static-validation.yml`.

## Verified and inferred

Verified from files and the reviewer's log: the counts as the earlier parser made them (lower bounds; see "Parser defect found in review"), the attribution of each class to its source lines, and that the static guards reproduce the log on the payload and pass on this branch.

Inferred, not run: that each repair removes its entries from the next log; that `replace_path` on the plan folder has no other effect; that the startup snapshot was skipped rather than run with a complaint; that the division templates loaded despite the name-group error. The next native boot should be read against this table.
