#!/usr/bin/env python3
"""Static guards for script classes a native error.log blamed on the mod.

Source: docs/evidence/native-20261128-reviewer-ab (HOI4 1.19.5.0, payload
ef8f0a58, an unattended reviewer A/B run of four in-game days).  Each rule
below reproduces one message class of that log from the files alone: run
against the payload commit it reports the same focuses, files and lines the
engine did.  Passing here is a static result.  It is not a native result.

The first class also covers the triage tool that produced the evidence.
The installed-game half of each rule runs only with --reference-game-root
(or ULYSSES_GAME_ROOT) and reads that folder without changing it.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MOD = ROOT / "mod/2985041246"
GAME: Path | None = None
DESCRIPTORS = ("descriptor.mod", "ProjectUlysses.mod", "../2985041246.mod")

# Owner decisions recorded in the evidence report.  A rule compares against
# these exactly, so a new offender fails and a repaired one must be removed.
#
# The Belkan election tree is mounted on no focus tree and its seventeen
# focuses name the bare token "placeholder" as their icon.
UNMOUNTED_PLACEHOLDER_ICON_FILE = "BLK_election_tree.txt"
# Three inherited technologies keep a second folder block for a folder that
# common/technology_tags no longer defines.  The engine reports each of them
# (and the sub-technology of the first) once per country at load.  The files
# are held by the air, land and naval source captures; the removal needs an
# owner-approved recapture.
KNOWN_UNDEFINED_TECHNOLOGY_FOLDERS = {
    ("air_techs.txt", "fighter2", "secret_weapons_folder"),
    ("bba_air_techs.txt", "improved_small_airframe", "secret_weapons_folder"),
    ("electronic_mechanical_engineering.txt", "rocket_engines", "secret_weapons_folder"),
}
# One inherited duplicate recruit.  tools/world_legacy compares Osea's politics
# and leaders with its frozen baseline node for node, so dropping the second
# line needs that comparison's reviewed projection extended first.
KNOWN_DUPLICATE_RECRUITS = [("OSE - Osea.txt", "OSE_hiroto_george")]
# Copies of installed files that still test Earth national focuses.  The
# conditions are dead here; the files are held by source captures or by the
# shared art library's continuous-focus contract.
KNOWN_EARTH_FOCUS_COPIES = {
    "common/continuous_focus/generic.txt",
    "common/ideas/_economic.txt",
    "common/technologies/support.txt",
}
# Division name groups the inherited Belkan templates take from the installed
# game's common/units/names_divisions, which the mod does not replace.
INSTALLED_DIVISION_NAME_GROUPS = {"GER_Inf_01", "GER_Arm_01", "GER_Mnt_01", "GER_MOT_02", "GER_Cav_01"}
# Country-scope triggers the log rejected in state scope.
COUNTRY_ONLY_TRIGGERS = {
    "has_war_with",
    "has_opinion",
    "is_major",
    "has_government",
    "is_in_faction_with",
    "is_ai",
    "has_country_flag",
    "tag",
    "original_tag",
}
ENGINE_IDEOLOGY_GROUPS = {"democratic", "communism", "fascism", "neutrality"}

TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|#[^\n]*|[{}]|[<>=]+|[^\s{}=<>#"]+')


@functools.lru_cache(maxsize=None)
def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


@functools.lru_cache(maxsize=None)
def parse(text: str) -> list:
    """Parse Clausewitz script into [key, operator, value, line] rows (shared; do not mutate)."""

    tokens = []
    line = 1
    counted = 0
    for match in TOKEN.finditer(text):
        token = match.group(0)
        line += text.count("\n", counted, match.start())
        counted = match.start()
        if not token.startswith("#"):
            tokens.append((token, line))
    position = 0

    def block() -> list:
        nonlocal position
        rows = []
        while position < len(tokens):
            token, line = tokens[position]
            if token == "}":
                position += 1
                return rows
            if token == "{":
                position += 1
                rows.append(["", "=", block(), line])
                continue
            position += 1
            if position < len(tokens) and re.fullmatch(r"[<>=]+", tokens[position][0]):
                operator = tokens[position][0]
                position += 1
                if position < len(tokens) and tokens[position][0] == "{":
                    position += 1
                    rows.append([token, operator, block(), line])
                elif position < len(tokens):
                    rows.append([token, operator, tokens[position][0].strip('"'), line])
                    position += 1
            else:
                rows.append([token, "", None, line])
        return rows

    return block()


def walk(rows: list, path: tuple = ()):
    for key, operator, value, line in rows:
        yield key, value, line, path
        if isinstance(value, list):
            yield from walk(value, path + (key,))


def first(rows: list, key: str):
    for name, _, value, _ in rows:
        if name == key:
            return value
    return None


def sprites(root: Path) -> set[str]:
    found: set[str] = set()
    folder = root / "interface"
    if not folder.is_dir():
        return found
    for path in sorted(folder.rglob("*.gfx")):
        text = re.sub(r"#[^\n]*", "", read(path))
        found.update(re.findall(r'\bname\s*=\s*"?([A-Za-z0-9_.\-]+)"?', text))
    return found


def installed_roots(game: Path) -> list[Path]:
    roots = [game]
    for container in ("dlc", "integrated_dlc"):
        holder = game / container
        if holder.is_dir():
            roots.extend(sorted(path for path in holder.iterdir() if path.is_dir()))
    return roots


@functools.lru_cache(maxsize=None)
def focuses(mod: Path) -> tuple:
    """(folder, file name, focus id, rows, line) in the order the engine reads them."""

    found = []
    for folder in ("national_focus", "continuous_focus"):
        for path in sorted((mod / "common" / folder).glob("*.txt"), key=lambda item: item.name):
            for key, value, line, _ in walk(parse(read(path))):
                if key in ("focus", "shared_focus", "joint_focus") and isinstance(value, list):
                    ident = first(value, "id")
                    if isinstance(ident, str):
                        found.append((folder, path.name, ident, value, line))
    return tuple(found)


def top_level_keys(folder: Path) -> set[str]:
    keys: set[str] = set()
    if folder.is_dir():
        for path in sorted(folder.glob("*.txt")):
            keys.update(row[0] for row in parse(read(path)) if isinstance(row[2], list))
    return keys


class TriageTool(unittest.TestCase):
    """tools/native_logs/triage.py groups by owner and keeps evidence current."""

    def run_tool(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-B", str(HERE / "triage.py"), *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def test_owner_attribution_shapes_and_check_mode(self):
        with tempfile.TemporaryDirectory() as scratch:
            base = Path(scratch)
            mod = base / "mod"
            game = base / "game"
            for path in (
                mod / "common/decisions/OSE_decisions.txt",
                mod / "history/countries/OSE - Osea.txt",
                game / "common/decisions/OSE_decisions.txt",
                game / "common/ideas/italy.txt",
                game / "dlc/dlc001_pack/music/songs.txt",
            ):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("", encoding="utf-8")
            log = base / "error.log"
            log.write_text(
                "\n".join(
                    (
                        "[10:00:00][no_game_date]: common/decisions/OSE_decisions.txt:12: is_major: Invalid Scope, supported: Country, provided: State",
                        "[10:00:00][no_game_date]: common/decisions/OSE_decisions.txt:40: is_major: Invalid Scope, supported: Country, provided: State",
                        "[10:00:01][no_game_date]: 'history/countries/OSE - Osea.txt:7: create_equipment_variant': 'S Class' - Invalid name group 'USA'.",
                        "[10:00:01][no_game_date]: Trigger failed to validate: common/ideas/italy.txt:9: has_completed_focus",
                        '[10:00:02][no_game_date]: Error: "Unknown effect-type: one, near line: 3',
                        'Unknown effect-type: two, near line: 4" in file: "music/songs.txt" near line: 5',
                        "[10:00:03][no_game_date]: Trigger failed to validate: common/missing/nowhere.txt:1: tag",
                        "[10:00:04][1991.01.02.03]: invalid focus for ai strategy ITA_first",
                        "[10:00:04][1991.01.02.03]: invalid focus for ai strategy SOV_second",
                        "[10:00:05][1991.01.02.03]: ULYSSES_AB observer line",
                    )
                )
                + "\n",
                encoding="utf-8",
            )
            out = base / "out"
            arguments = (
                "--log", str(log), "--mod-root", str(mod), "--reference", str(game),
                "--output-dir", str(out), "--ignore", "ULYSSES_AB", "--label", "synthetic",
            )
            done = self.run_tool(*arguments)
            self.assertEqual(0, done.returncode, done.stdout + done.stderr)
            self.assertIn("9 entries, 1 ignored; mod=3, installed=2, unknown-file=1, unattributed=2", done.stdout)
            rows = [line.split("\t") for line in (out / "triage.tsv").read_text(encoding="utf-8").splitlines()[1:]]
            table = {(row[0], row[1], row[2]): row for row in rows}
            # The mod's copy wins when both sides ship the path; line numbers fold into one shape.
            scope = table[("mod", "common/decisions/ose_decisions.txt", "<file>:N: is_major: Invalid Scope, supported: Country, provided: State")]
            self.assertEqual(["2", "2", "0"], scope[3:6])
            # A path with spaces, a continuation line and a DLC-only path are all attributed.
            self.assertIn(("mod", "history/countries/ose - osea.txt", "<q>: <q> - Invalid name group <q>."), table)
            self.assertTrue(any(row[0] == "installed" and row[1] == "music/songs.txt" for row in rows))
            self.assertTrue(any(row[0] == "unknown-file" and row[1] == "common/missing/nowhere.txt" for row in rows))
            strategy = table[("unattributed", "", "invalid focus for ai strategy <id>")]
            self.assertEqual(["2", "0", "2"], strategy[3:6])
            lines = (out / "mod_lines.tsv").read_text(encoding="utf-8").splitlines()
            self.assertIn("common/decisions/ose_decisions.txt\t12\t1\t", lines[1])
            self.assertEqual(0, self.run_tool(*arguments, "--check").returncode)
            (out / "triage.tsv").write_text("stale\n", encoding="utf-8")
            stale = self.run_tool(*arguments, "--check")
            self.assertEqual(1, stale.returncode)
            self.assertIn("stale native log triage: triage.tsv", stale.stderr)

    def test_a_header_with_a_file_bracket_starts_its_own_entry(self):
        # The engine also writes [time][date][file:line]: message. Read as a continuation
        # line, such a diagnostic vanished into the entry above it and took that entry's owner.
        with tempfile.TemporaryDirectory() as scratch:
            base = Path(scratch)
            mod = base / "mod"
            game = base / "game"
            for path in (
                mod / "common/ideas/ac_ideas.txt",
                game / "common/ideas/ac_ideas.txt",
                game / "common/ideas/canada.txt",
            ):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("", encoding="utf-8")
            log = base / "error.log"
            log.write_text(
                "\n".join(
                    (
                        "[16:07:40][no_game_date]: Duplicate idea. opel is a duplicate.",
                        "[16:07:40][no_game_date][common/ideas/canada.txt:341]: Value does not belong to designated Script EnumType: one not in script_enum",
                        "[16:07:40][no_game_date][common/ideas/canada.txt:356]: Value does not belong to designated Script EnumType: one not in script_enum",
                        "[16:07:41][1991.01.02.03][common/ideas/ac_ideas.txt:12]: Value does not belong to designated Script EnumType: three not in script_enum",
                        '[16:07:42][no_game_date]: Error: "Unknown effect-type: one, near line: 3',
                        'Unknown effect-type: two, near line: 4" in file: "common/ideas/canada.txt" near line: 5',
                    )
                )
                + "\n",
                encoding="utf-8",
            )
            out = base / "out"
            done = self.run_tool(
                "--log", str(log), "--mod-root", str(mod), "--reference", str(game), "--output-dir", str(out)
            )
            self.assertEqual(0, done.returncode, done.stdout + done.stderr)
            self.assertIn("5 entries, 0 ignored; mod=1, installed=3, unknown-file=0, unattributed=1", done.stdout)
            rows = [line.split("\t") for line in (out / "triage.tsv").read_text(encoding="utf-8").splitlines()[1:]]
            table = {(row[0], row[1], row[2]): row for row in rows}
            # The entry above the bracketed headers keeps only its own line and names no file.
            duplicate = table[("unattributed", "", "Duplicate idea. opel is a duplicate.")]
            self.assertEqual(["1", "1", "0", "1"], duplicate[3:7])
            self.assertEqual("Duplicate idea. opel is a duplicate.", duplicate[7])
            # The same message on two lines of one installed file is one shape and two distinct
            # diagnostics; the example keeps the bracket, so the line is not lost.
            shape = "Value does not belong to designated Script EnumType: {} not in script_enum"
            installed = table[("installed", "common/ideas/canada.txt", shape.format("one"))]
            self.assertEqual(["2", "2", "0", "2"], installed[3:7])
            self.assertTrue(installed[7].startswith("[common/ideas/canada.txt:341]: Value does not belong"))
            # The mod's copy wins for a bracketed path as it does for a path in the message.
            owned = table[("mod", "common/ideas/ac_ideas.txt", shape.format("three"))]
            self.assertEqual(["1", "0", "1", "1"], owned[3:7])
            lines = (out / "mod_lines.tsv").read_text(encoding="utf-8").splitlines()
            self.assertEqual(
                ["common/ideas/ac_ideas.txt\t12\t1\t[common/ideas/ac_ideas.txt:12]: Value does not belong to"
                 " designated Script EnumType: three not in script_enum"],
                lines[1:],
            )
            # A line with no header is still a continuation, and the summary counts it.
            self.assertTrue(any(row[0] == "installed" and "⏎" in row[7] for row in rows))
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual((6, 5, 1), (summary["lines"], summary["entries"], summary["continuation_lines"]))


class InstalledPlans(unittest.TestCase):
    """'invalid focus for ai strategy <Earth focus>': 13,453 lines, plus 1,685 naming the files."""

    def test_every_descriptor_replaces_installed_ai_strategy_plans(self):
        for name in DESCRIPTORS:
            with self.subTest(descriptor=name):
                text = re.sub(r"#[^\n]*", "", read(MOD / name))
                self.assertRegex(text, r'(?m)^replace_path\s*=\s*"common/ai_strategy_plans"\s*$')
        self.assertTrue(list((MOD / "common/ai_strategy_plans").glob("*.txt")), "the mod's own plans must remain")

    def test_mod_names_no_installed_plan(self):
        game = GAME
        if not game:
            self.skipTest("needs --reference-game-root or ULYSSES_GAME_ROOT")
        installed = top_level_keys(game / "common/ai_strategy_plans") - top_level_keys(MOD / "common/ai_strategy_plans")
        self.assertTrue(installed, "not a HOI4 install: %s" % game)
        named = {}
        for folder in ("common", "events", "history", "interface"):
            for path in (MOD / folder).rglob("*"):
                if path.suffix.lower() in (".txt", ".gui") and path.is_file():
                    words = set(re.findall(r"[A-Za-z0-9_.\-]+", re.sub(r"#[^\n]*", "", read(path))))
                    for word in words & installed:
                        named.setdefault(word, path.relative_to(MOD).as_posix())
        self.assertEqual({}, named, "the mod relies on an installed AI plan that replace_path removes")


class FocusPresentation(unittest.TestCase):
    """'Missing icon for focus' / 'Missing icon shine for focus' / 'Relative focus must be scripted before this'."""

    def test_focus_icons_and_shines_are_defined(self):
        own = sprites(MOD)
        known = set(own)
        if GAME:
            for root in installed_roots(GAME):
                known |= sprites(root)
        missing_icon, missing_shine = [], []
        for folder, name, ident, rows, _ in focuses(MOD):
            icon = first(rows, "icon")
            if not isinstance(icon, str):
                continue
            if name == UNMOUNTED_PLACEHOLDER_ICON_FILE and icon == "placeholder":
                continue
            # Without the installed game only icons the mod defines can be judged.
            if icon not in known:
                if GAME or not icon.startswith("GFX_"):
                    missing_icon.append((name, ident, icon))
                continue
            if icon + "_shine" not in known and (GAME or icon in own):
                missing_shine.append((name, ident, icon))
        self.assertEqual([], missing_icon)
        self.assertEqual([], missing_shine)

    def test_unmounted_placeholder_tree_is_still_the_only_exception(self):
        text = re.sub(r"#[^\n]*", "", read(MOD / "common/national_focus/BLK.txt"))
        tree = read(MOD / "common/national_focus" / UNMOUNTED_PLACEHOLDER_ICON_FILE)
        root = re.search(r"\bid\s*=\s*(\w+)", tree).group(1)
        self.assertNotRegex(text, r"shared_focus\s*=\s*" + root + r"\b", "the tree is mounted now: give its focuses icons")

    def test_relative_positions_name_a_focus_scripted_earlier(self):
        seen: set[str] = set()
        late = []
        for folder, name, ident, rows, line in focuses(MOD):
            anchor = first(rows, "relative_position_id")
            if folder == "national_focus" and isinstance(anchor, str) and anchor not in seen:
                late.append((name, line, ident, anchor))
            seen.add(ident)
        self.assertEqual([], late)


class TriggerForms(unittest.TestCase):
    """'Invalid focus scripted in trigger', 'Invalid Scope ... provided: State', 'dynamic token that does not exist'."""

    def script_files(self):
        for folder in ("common", "events", "history"):
            for path in sorted((MOD / folder).rglob("*.txt")):
                yield path

    def test_continuous_focuses_stay_out_of_has_completed_focus(self):
        continuous = {ident for folder, _, ident, _, _ in focuses(MOD) if folder == "continuous_focus"}
        national = {ident for folder, _, ident, _, _ in focuses(MOD) if folder == "national_focus"}
        self.assertTrue(continuous)
        pattern = re.compile(r"has_completed_focus\s*=\s*([A-Za-z0-9_.\-]+)")
        offenders = []
        for path in self.script_files():
            if path.parent.name == "continuous_focus":
                continue
            text = re.sub(r"#[^\n]*", "", read(path))
            for ident in set(pattern.findall(text)) & (continuous - national):
                offenders.append((path.relative_to(MOD).as_posix(), ident))
        self.assertEqual([], offenders)

    def test_completed_focus_tests_name_a_mod_focus_except_in_the_recorded_copies(self):
        defined = {ident for _, _, ident, _, _ in focuses(MOD)}
        pattern = re.compile(r"has_completed_focus\s*=\s*([A-Za-z0-9_.\-]+)")
        files = set()
        for path in self.script_files():
            text = re.sub(r"#[^\n]*", "", read(path))
            if set(pattern.findall(text)) - defined:
                files.add(path.relative_to(MOD).as_posix())
        self.assertEqual(KNOWN_EARTH_FOCUS_COPIES, files)

    def test_state_targeted_decisions_weigh_the_owner_not_the_state(self):
        offenders = []
        for path in sorted((MOD / "common/decisions").glob("*.txt")):
            for key, value, line, _ in walk(parse(read(path))):
                if not isinstance(value, list) or first(value, "state_target") != "yes":
                    continue
                weights = first(value, "ai_will_do")
                if not isinstance(weights, list):
                    continue
                for inner, block, inner_line, _ in walk(weights):
                    if inner == "FROM" and isinstance(block, list):
                        wrong = sorted({row[0] for row in block} & COUNTRY_ONLY_TRIGGERS)
                        if wrong:
                            offenders.append((path.name, key, inner_line, wrong))
        self.assertEqual([], offenders)

    def test_startup_calls_scripted_effects_in_a_scope(self):
        # on_startup has no scope; the log rejected a scripted effect called there
        # ("Invalid Scope ... provided: None"), which leaves the effect unexecuted.
        effects = top_level_keys(MOD / "common/scripted_effects")
        self.assertTrue(effects)
        transparent = {"if", "else", "else_if", "hidden_effect"}

        def unscoped(rows):
            for key, _, value, line in rows:
                if key in effects:
                    yield key, line
                elif key in transparent and isinstance(value, list):
                    yield from unscoped(value)

        offenders = []
        for path in sorted((MOD / "common/on_actions").glob("*.txt")):
            for key, value, _, _ in walk(parse(read(path))):
                if key == "on_startup" and isinstance(value, list):
                    for row in value:
                        if row[0] == "effect" and isinstance(row[2], list):
                            offenders += [(path.name, name, line) for name, line in unscoped(row[2])]
        self.assertEqual([], offenders)

    def test_popularity_tokens_name_a_defined_ideology(self):
        groups = set(ENGINE_IDEOLOGY_GROUPS)
        for path in sorted((MOD / "common/ideologies").glob("*.txt")):
            ideologies = first(parse(read(path)), "ideologies")
            for row in ideologies or []:
                if isinstance(row[2], list):
                    groups.add(row[0])
                    types = first(row[2], "types")
                    groups.update(item[0] for item in types or [])
        offenders = []
        for path in self.script_files():
            for token in re.findall(r"\b(?:party_)?popularity@([A-Za-z0-9_]+)", re.sub(r"#[^\n]*", "", read(path))):
                if token not in groups:
                    offenders.append((path.relative_to(MOD).as_posix(), token))
        self.assertEqual([], offenders)


class StartingData(unittest.TestCase):
    """'Invalid name group', 'already assigned', 'division_names_group refers to the unknown tag', 'invalid folder'."""

    def test_country_histories_recruit_each_character_once_except_the_recorded_one(self):
        repeated = []
        for path in sorted((MOD / "history/countries").glob("*.txt")):
            names = [row[2] for row in parse(read(path)) if row[0] == "recruit_character" and isinstance(row[2], str)]
            repeated += [(path.name, name) for name in sorted(set(names)) if names.count(name) > 1]
        self.assertEqual(KNOWN_DUPLICATE_RECRUITS, repeated)

    def test_variant_name_groups_are_defined_ship_name_groups(self):
        defined = top_level_keys(MOD / "common/units/names_ships")
        if GAME:
            defined |= top_level_keys(GAME / "common/units/names_ships")
        unknown = []
        for path in sorted((MOD / "history/countries").glob("*.txt")):
            for key, value, line, _ in walk(parse(read(path))):
                if key == "create_equipment_variant" and isinstance(value, list):
                    group = first(value, "name_group")
                    # Without the installed game only a bare country tag can be judged.
                    if isinstance(group, str) and group not in defined and (GAME or re.fullmatch(r"[A-Z][A-Z0-9]{2}", group)):
                        unknown.append((path.name, line, group))
        self.assertEqual([], unknown)

    def test_division_name_groups_are_defined(self):
        defined = top_level_keys(MOD / "common/units/names_divisions")
        if GAME:
            installed = top_level_keys(GAME / "common/units/names_divisions")
            self.assertEqual(set(), INSTALLED_DIVISION_NAME_GROUPS - installed)
            defined |= installed
        else:
            defined |= INSTALLED_DIVISION_NAME_GROUPS
        unknown = {}
        folders = ("history/units", "common/national_focus", "common/decisions", "common/scripted_effects", "events")
        for folder in folders:
            for path in sorted((MOD / folder).glob("*.txt")):
                text = re.sub(r"#[^\n]*", "", read(path))
                for group in set(re.findall(r"\bdivision_names_group\s*=\s*([A-Za-z0-9_]+)", text)) - defined:
                    unknown.setdefault(group, path.relative_to(MOD).as_posix())
        self.assertEqual({}, unknown)

    def test_technology_folders_are_defined_except_the_recorded_three(self):
        folders: set[str] = set()
        for path in sorted((MOD / "common/technology_tags").glob("*.txt")):
            for row in first(parse(read(path)), "technology_folders") or []:
                folders.add(row[0])
        self.assertIn("air_techs_folder", folders)
        undefined = set()
        for path in sorted((MOD / "common/technologies").glob("*.txt")):
            for row in first(parse(read(path)), "technologies") or []:
                if not isinstance(row[2], list):
                    continue
                for key, _, value, _ in row[2]:
                    if key == "folder" and isinstance(value, list):
                        name = first(value, "name")
                        if isinstance(name, str) and name not in folders:
                            undefined.add((path.name, row[0], name))
        self.assertEqual(KNOWN_UNDEFINED_TECHNOLOGY_FOLDERS, undefined)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mod-root", type=Path, default=MOD)
    parser.add_argument("--reference-game-root", type=Path)
    options, remaining = parser.parse_known_args()
    MOD = options.mod_root.resolve()
    reference = options.reference_game_root or os.environ.get("ULYSSES_GAME_ROOT")
    GAME = Path(reference).resolve() if reference else None
    unittest.main(argv=[sys.argv[0], *remaining])
