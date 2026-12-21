"""Behavior checks for the bounded WJP focus, event, and parliament scripts.

The interpreter below intentionally implements only the Paradox script subset
used by this feature. It executes the real effect and option blocks so that
seat arithmetic, guards, queues, and migration behavior are exercised together.
"""

from __future__ import annotations

import itertools
import unittest
from collections import defaultdict
from pathlib import Path

from test_sichuan_red_opportunity import (
    Comparison,
    descendant_entries,
    parse_clausewitz,
    parse_localization,
)


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "common" / "scripted_effects" / "WJP_scripted_effects.txt"
EVENTS = ROOT / "events" / "WJP_first_stage.txt"
IDEAS = ROOT / "common" / "ideas" / "WJP_first_stage.txt"


def blocks(entries, key):
    return [value for name, value in entries if name == key and isinstance(value, list)]


def first(entries, key, default=None):
    for name, value in entries:
        if name == key:
            return value
    return default


def read_script(path: Path):
    return parse_clausewitz(path.read_text(encoding="utf-8-sig"), path.as_posix())


class Country:
    def __init__(self):
        self.tag = "WJP"
        self.flags = set()
        self.variables = defaultdict(float)
        self.ideas = set()
        self.completed_focuses = set()
        self.active_missions = set()
        self.pp = 0.0
        self.stability = 0.0
        self.war_support = 0.0
        self.queue = []
        self.fired_once = set()


class Runtime:
    def __init__(self):
        self.country = Country()
        self.global_year = 1936
        self.effects = {}
        self.events = {}
        self.triggers = {}
        for path in (BACKEND, ROOT / "common" / "scripted_effects" / "WJP_han_assembly.txt",
                     ROOT / "common" / "scripted_effects" / "WJP_parliament_legislation.txt",
                     ROOT / "common" / "scripted_effects" / "WJP_parliament_archive.txt"):
            if path.exists():
                for name, body in read_script(path):
                    if isinstance(body, list):
                        self.effects[name] = body
        for path in (EVENTS, ROOT / "events" / "WJP_parliament_legislation.txt"):
            if path.exists():
                for name, body in read_script(path):
                    if name == "country_event" and isinstance(body, list):
                        self.events[first(body, "id")] = body
        trigger_path = ROOT / "common" / "scripted_triggers" / "WJP_parliament_legislation.txt"
        if trigger_path.exists():
            self.triggers = {
                name: body for name, body in read_script(trigger_path)
                if isinstance(body, list)
            }

    @staticmethod
    def number(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    def value(self, operand):
        if operand == "global.year":
            return self.global_year
        return self.country.variables[operand] if operand in self.country.variables else self.number(operand)

    def condition(self, entries):
        for key, value in entries:
            if key in self.triggers:
                result = self.condition(self.triggers[key])
            elif key == "has_country_flag":
                result = value in self.country.flags
            elif key == "has_completed_focus":
                result = value in self.country.completed_focuses
            elif key == "has_idea":
                result = value in self.country.ideas
            elif key == "has_active_mission":
                result = value in self.country.active_missions
            elif key == "tag":
                result = value == self.country.tag
            elif key == "always":
                result = value == "yes"
            elif key == "check_variable":
                variable = first(value, "var")
                if variable is not None:
                    left = self.country.variables[variable]
                    other = first(value, "value")
                    right = self.country.variables[other] if other in self.country.variables else self.number(other)
                    compare = first(value, "compare", "equals")
                    result = {
                        "less_than": left < right,
                        "less_than_or_equals": left <= right,
                        "greater_than": left > right,
                        "greater_than_or_equals": left >= right,
                        "equals": left == right,
                        "not_equals": left != right,
                    }[compare]
                else:
                    variable, comparison = value[0]
                    left = self.country.variables[variable]
                    if isinstance(comparison, Comparison):
                        if comparison.operator in (">=", "<="):
                            raise AssertionError(
                                f"unsupported inline inclusive check_variable comparison: {comparison.operator}"
                            )
                        other = comparison.value
                        right = self.country.variables[other] if other in self.country.variables else self.number(other)
                        result = {
                            ">": left > right, "<": left < right,
                            "!=": left != right, "==": left == right,
                        }[comparison.operator]
                    else:
                        right = self.country.variables[comparison] if comparison in self.country.variables else self.number(comparison)
                        result = left == right
            elif key == "NOT":
                result = not self.condition(value)
            elif key == "AND":
                result = self.condition(value)
            elif key == "OR":
                result = any(self.condition([item]) for item in value)
            else:
                raise AssertionError(f"Unsupported trigger in test interpreter: {key} = {value!r}")
            if not result:
                return False
        return True

    def execute_effect(self, name):
        if name not in self.effects:
            raise AssertionError(f"Unknown scripted effect {name}")
        self.execute_entries(self.effects[name])

    def execute_entries(self, entries, excluded=()):
        index = 0
        while index < len(entries):
            key, value = entries[index]
            index += 1
            if key in excluded:
                continue
            if key == "if":
                branches = [("if", value)]
                while index < len(entries) and entries[index][0] in ("else_if", "else"):
                    branches.append(entries[index])
                    index += 1
                branch_taken = False
                for branch_key, branch in branches:
                    if branch_key == "else":
                        if not branch_taken:
                            self.execute_entries(branch)
                            branch_taken = True
                        break
                    limit = next((block for name, block in branch if name == "limit"), [])
                    if not branch_taken and self.condition(limit):
                        self.execute_entries([(name, item) for name, item in branch if name != "limit"])
                        branch_taken = True
                continue
            if key in self.effects and value == "yes":
                self.execute_effect(key)
            elif key == "complete_national_focus":
                self.country.completed_focuses.add(value)
            elif key == "set_country_flag":
                self.country.flags.add(value)
            elif key == "clr_country_flag":
                self.country.flags.discard(value)
            elif key in ("set_variable", "add_to_variable", "subtract_from_variable", "multiply_variable", "divide_variable"):
                fields = value
                variable = first(fields, "var")
                if variable is None:
                    variable = next((name for name, _ in fields if name not in ("value", "days")), None)
                    operand = first(fields, variable, 0)
                else:
                    operand = first(fields, "value", 0)
                operand_value = self.value(operand)
                current = self.country.variables[variable]
                if key == "set_variable":
                    self.country.variables[variable] = operand_value
                elif key == "add_to_variable":
                    self.country.variables[variable] = current + operand_value
                elif key == "subtract_from_variable":
                    self.country.variables[variable] = current - operand_value
                elif key == "multiply_variable":
                    self.country.variables[variable] = current * operand_value
                elif operand_value != 0:
                    self.country.variables[variable] = current / operand_value
            elif key == "add_ideas":
                self.country.ideas.add(value)
            elif key == "remove_ideas":
                self.country.ideas.discard(value)
            elif key == "add_political_power":
                self.country.pp += self.number(value)
            elif key == "add_stability":
                self.country.stability += self.number(value)
            elif key == "add_war_support":
                self.country.war_support += self.number(value)
            elif key == "country_event":
                self.country.queue.append((first(value, "id"), int(self.number(first(value, "days", 0)))))
            elif key == "activate_mission":
                self.country.active_missions.add(value)
            elif key == "log" or key == "custom_effect_tooltip":
                continue
            elif key == "hidden_effect":
                self.execute_entries(value)
            elif key == "WJP":
                self.execute_entries(value)
            elif key == "tag":
                continue
            else:
                raise AssertionError(f"Unsupported effect in test interpreter: {key} = {value!r}")

    def choose(self, expected_event, option_name):
        self.assert_next_event(expected_event)
        event_id, _days = self.country.queue.pop(0)
        event = self.events[event_id]
        trigger = blocks(event, "trigger")
        if trigger and not self.condition(trigger[0]):
            raise AssertionError(f"Event trigger failed for {event_id}")
        if first(event, "fire_only_once") == "yes":
            if event_id in self.country.fired_once:
                return
            self.country.fired_once.add(event_id)
        immediate = blocks(event, "immediate")
        if immediate:
            self.execute_entries(immediate[0])
        options = blocks(event, "option")
        option = next((item for item in options if first(item, "name") == option_name), None)
        if option is None:
            raise AssertionError(f"Option {option_name} not found in {event_id}")
        option_trigger = blocks(option, "trigger")
        if option_trigger and not self.condition(option_trigger[0]):
            raise AssertionError(f"Option trigger failed for {event_id}: {option_name}")
        self.execute_entries([(key, value) for key, value in option if key not in ("name", "trigger")])

    def assert_next_event(self, event_id):
        if not self.country.queue:
            raise AssertionError(f"Expected queued event {event_id}, found an empty queue")
        self.assert_event_id(event_id, self.country.queue[0][0])

    @staticmethod
    def assert_event_id(expected, actual):
        if expected != actual:
            raise AssertionError(f"Expected event {expected}, found {actual}")


class WJPFirstStageTests(unittest.TestCase):
    def test_runtime_accepts_native_variable_comparison_blocks(self):
        runtime = Runtime()
        runtime.country.variables["WJP_test_value"] = 2

        self.assertTrue(runtime.condition([("check_variable", [
            ("var", "WJP_test_value"),
            ("value", "2"),
            ("compare", "greater_than_or_equals"),
        ])]))

    def test_runtime_rejects_inline_inclusive_variable_comparisons(self):
        runtime = Runtime()
        runtime.country.variables["WJP_test_value"] = 2

        with self.assertRaisesRegex(AssertionError, "unsupported inline inclusive"):
            runtime.condition([("check_variable", [
                ("WJP_test_value", Comparison(">=", "1")),
            ])])

    def test_all_plan_and_budget_choices_preserve_seat_totals_and_submission_state(self):
        plans = (
            ("minsei", "WJP_economy.2.minsei"),
            ("kokumu", "WJP_economy.2.kokumu"),
        )
        budgets = (
            ("minsei", "WJP_economy.4.minsei"),
            ("kokumu", "WJP_economy.4.kokumu"),
        )
        for plan, plan_option in plans:
            for budget, budget_option in budgets:
                with self.subTest(plan=plan, budget=budget):
                    runtime = Runtime()
                    state = runtime.country
                    runtime.execute_effect("WJP_parliament_initialize_effect")
                    self.assertEqual([state.variables[f"WJP_parliament_{party}_seats"] for party in (
                        "free_society", "progressive_association", "national_renewal_league", "daido_association"
                    )], [124, 64, 23, 16])
                    self.assertEqual(sum(state.variables[f"WJP_parliament_{party}_seats"] for party in (
                        "free_society", "progressive_association", "national_renewal_league", "daido_association"
                    )), 227)

                    runtime.execute_effect("WJP_economic_chain_start_effect")
                    path = ["WJP_economy.1", "WJP_economy.2", "WJP_economy.3", "WJP_economy.4", "WJP_economy.5"]
                    runtime.assert_next_event(path[0])
                    runtime.choose(path[0], "WJP_economy.1.a")
                    self.assertEqual(state.variables["WJP_parliament_seat_frame"], 2)
                    self.assertEqual([state.variables[f"WJP_parliament_{party}_seats"] for party in (
                        "free_society", "progressive_association", "national_renewal_league", "daido_association"
                    )], [122, 66, 23, 16])
                    runtime.choose(path[1], plan_option)
                    self.assertIn(f"WJP_economic_plan_{plan}", state.flags)
                    runtime.choose(path[2], "WJP_economy.3.a")
                    self.assertEqual(state.variables["WJP_parliament_seat_frame"], 3)
                    riot_seats = [state.variables[f"WJP_parliament_{party}_seats"] for party in (
                        "free_society", "progressive_association", "national_renewal_league", "daido_association"
                    )]
                    self.assertEqual(riot_seats, [119, 67, 24, 17])
                    self.assertEqual(sum(riot_seats), 227)
                    self.assertAlmostEqual(state.stability, -0.05)
                    runtime.choose(path[3], budget_option)
                    self.assertIn(f"WJP_parliament_budget_{budget}", state.flags)
                    self.assertEqual(state.variables["WJP_parliament_seat_frame"], 5 if budget == "minsei" else 4)
                    runtime.choose(path[4], "WJP_economy.5.a")
                    self.assertIn("WJP_economic_bill_submitted", state.flags)
                    self.assertNotIn("WJP_economic_bill_passed", state.flags)
                    self.assertNotIn("WJP_economic_bill_rejected", state.flags)
                    self.assertEqual(state.queue, [("WJP_parliament.1", 12), ("WJP_parliament.2", 30)])
                    seats = [state.variables[f"WJP_parliament_{party}_seats"] for party in (
                        "free_society", "progressive_association", "national_renewal_league", "daido_association"
                    )]
                    self.assertEqual(seats, [117, 70, 23, 17] if budget == "minsei" else [123, 65, 23, 16])
                    self.assertEqual(sum(seats), 227)
                    self.assertEqual(state.flags & {"WJP_economic_plan_minsei", "WJP_economic_plan_kokumu"}, {f"WJP_economic_plan_{plan}"})
                    self.assertEqual(state.flags & {"WJP_parliament_budget_minsei", "WJP_parliament_budget_kokumu"}, {f"WJP_parliament_budget_{budget}"})

                    snapshot = (dict(state.variables), set(state.flags), list(state.queue))
                    runtime.execute_effect("WJP_economic_chain_start_effect")
                    runtime.execute_effect("WJP_economic_chain_start_effect")
                    self.assertEqual((dict(state.variables), set(state.flags), list(state.queue)), snapshot)

    def test_percentages_are_derived_from_live_seats_in_percentage_points(self):
        runtime = Runtime()
        runtime.execute_effect("WJP_parliament_initialize_effect")
        state = runtime.country
        expected = [54.63, 28.19, 10.13, 7.05]
        actual = [state.variables[f"WJP_parliament_{party}_percent"] for party in (
            "free_society", "progressive_association", "national_renewal_league", "daido_association"
        )]
        self.assertEqual([round(value, 2) for value in actual], expected)
        state.variables["WJP_parliament_free_society_seats"] = 123
        runtime.execute_effect("WJP_parliament_refresh_effect")
        self.assertAlmostEqual(state.variables["WJP_parliament_free_society_percent"], 54.19, places=2)

    def test_completed_focus_migration_and_replay_preserve_old_han_and_parliament_state(self):
        runtime = Runtime()
        state = runtime.country
        state.completed_focuses.update({
            "WJP_new_year_old_troubles", "WJP_han_assembly_election", "WJP_balance_bureaucratic_factions",
            "WJP_contact_financial_world", "WJP_closest_alliance_council", "WJP_set_sail",
        })
        state.flags.update({"WJP_han_assembly_initialized", "WJP_parliament_initialized"})
        state.variables.update({
            "WJP_han_tosa_choshu": 17,
            "WJP_parliament_free_society_seats": 120,
            "WJP_parliament_progressive_association_seats": 68,
            "WJP_parliament_national_renewal_league_seats": 23,
            "WJP_parliament_daido_association_seats": 16,
        })
        runtime.execute_effect("WJP_first_stage_save_migration_effect")
        once = (state.pp, state.war_support, set(state.flags), dict(state.variables), list(state.queue), set(state.ideas))
        runtime.execute_effect("WJP_first_stage_save_migration_effect")
        twice = (state.pp, state.war_support, set(state.flags), dict(state.variables), list(state.queue), set(state.ideas))
        self.assertEqual(twice, once)
        self.assertEqual(state.pp, 100)
        self.assertEqual(state.war_support, 0.05)
        self.assertEqual(state.variables["WJP_han_tosa_choshu"], 17)
        self.assertEqual(state.variables["WJP_parliament_free_society_seats"], 120)
        self.assertEqual(state.queue.count(("WJP_economy.1", 1)), 1)

    def test_han_focus_unlocks_fresh_assembly_without_a_startup_reset(self):
        runtime = Runtime()
        runtime.execute_effect("WJP_first_stage_reward_han_effect")
        state = runtime.country
        self.assertIn("WJP_han_assembly_initialized", state.flags)
        self.assertEqual(state.variables["WJP_han_tosa_choshu"], 0)
        self.assertEqual(state.variables["WJP_han_hizen_choshu"], 1)
        state.variables["WJP_han_tosa_choshu"] = 19
        runtime.execute_effect("WJP_first_stage_reward_han_effect")
        self.assertEqual(state.variables["WJP_han_tosa_choshu"], 19)

    def test_ideas_use_the_source_modifiers_without_stacking_old_spirits(self):
        roots = read_script(IDEAS)
        country = blocks(roots, "ideas")[0]
        country = blocks(country, "country")[0]

        def modifier(idea_name):
            idea = blocks(country, idea_name)[0]
            return blocks(idea, "modifier")[0]

        expected = {
            "WJP_model_regime": {"consumer_goods_factor": 0.10, "political_power_gain": -0.5},
            "WJP_han_politics": {"political_power_factor": 0.07},
            "WJP_liberal_movement": {"stability_factor": -0.02},
            "WJP_depression_recovery": {
                "production_factory_max_efficiency_factor": -0.28,
                "production_speed_buildings_factor": -0.10,
                "stability_factor": -0.10,
            },
        }
        for idea, wanted in expected.items():
            with self.subTest(idea=idea):
                parsed = modifier(idea)
                actual = {key: float(value) for key, value in parsed if key in wanted}
                self.assertEqual(actual, wanted)

    def test_focus_rewards_are_guarded_and_old_startup_event_is_not_scheduled(self):
        runtime = Runtime()
        state = runtime.country
        runtime.execute_effect("WJP_first_stage_reward_year_effect")
        first = (state.pp, list(state.queue))
        runtime.execute_effect("WJP_first_stage_reward_year_effect")
        self.assertEqual((state.pp, list(state.queue)), first)
        self.assertEqual(state.pp, 100)
        actions = read_script(ROOT / "common" / "on_actions" / "WJP.txt")
        startup = blocks(blocks(actions, "on_actions")[0], "on_startup")[0]
        serialized = str(startup)
        self.assertNotIn("WJPevent.1", serialized)
        self.assertIn("WJPevent.101", (ROOT / "common" / "on_actions" / "WJP.txt").read_text(encoding="utf-8-sig"))

    def test_introductory_choices_apply_modifiers_once_and_preserve_other_spirits(self):
        runtime = Runtime()
        state = runtime.country
        state.ideas.update({"WJP_slave_of_dragon", "WJP_depression_strike", "WJP_overseas_japanese_in_sanchen"})

        runtime.execute_effect("WJP_first_stage_reward_year_effect")
        runtime.choose("WJP_politics.1", "WJP_politics.1.a")
        self.assertEqual(state.stability, 0.05)
        self.assertNotIn("WJP_slave_of_dragon", state.ideas)
        self.assertIn("WJP_model_regime", state.ideas)
        state.queue.append(("WJP_politics.1", 0))
        runtime.choose("WJP_politics.1", "WJP_politics.1.a")
        self.assertEqual(state.stability, 0.05)

        runtime.execute_effect("WJP_first_stage_reward_han_effect")
        runtime.choose("WJP_politics.2", "WJP_politics.2.a")
        self.assertIn("WJP_han_politics", state.ideas)
        self.assertEqual(state.variables["WJP_han_tosa_choshu"], 0)

        runtime.execute_effect("WJP_first_stage_reward_bureaucrats_effect")
        runtime.choose("WJP_politics.3", "WJP_politics.3.a")
        self.assertEqual(state.war_support, 0.05)

        runtime.execute_effect("WJP_first_stage_reward_finance_effect")
        runtime.choose("WJP_politics.4", "WJP_politics.4.a")
        self.assertNotIn("WJP_depression_strike", state.ideas)
        self.assertIn("WJP_depression_recovery", state.ideas)
        self.assertIn("WJP_overseas_japanese_in_sanchen", state.ideas)
        self.assertFalse({"WJP_rice_unrest", "WJP_tunhuojuqi"} & state.ideas)

        runtime.execute_effect("WJP_first_stage_reward_parties_effect")
        runtime.choose("WJP_politics.5", "WJP_politics.5.a")
        self.assertIn("WJP_liberal_movement", state.ideas)

    def test_visible_options_and_focus_rewards_show_only_localized_outcomes(self):
        events = read_script(EVENTS)
        for event in blocks(events, "country_event"):
            event_id = first(event, "id")
            for option in blocks(event, "option"):
                direct_keys = {key for key, _value in option}
                if "hidden_effect" not in direct_keys:
                    continue
                self.assertIn("custom_effect_tooltip", direct_keys, event_id)
                self.assertLessEqual(
                    direct_keys,
                    {"name", "trigger", "custom_effect_tooltip", "hidden_effect"},
                    f"visible option internals leaked for {event_id}: {direct_keys}",
                )

        focus_tree = blocks(read_script(ROOT / "common" / "national_focus" / "WJP.txt"), "focus_tree")[0]
        for focus in blocks(focus_tree, "focus"):
            reward = blocks(focus, "completion_reward")[0]
            direct_keys = {key for key, _value in reward}
            self.assertEqual(direct_keys, {"custom_effect_tooltip", "hidden_effect"}, first(focus, "id"))

    def test_source_localization_preserves_election_and_spirit_details(self):
        chinese = parse_localization((ROOT / "localisation/simp_chinese/TOD_WJP_l_simp_chinese.yml").read_bytes())[0]
        english_data = (ROOT / "localisation/english/TOD_WJP_l_english.yml").read_bytes()
        english = parse_localization(english_data.replace(b"l_english:", b"l_simp_chinese:", 1))[0]
        self.assertEqual(chinese["WJP_politics.2.t"], "“政治四天王”之藩阀")
        self.assertIn("联盟议会每年召开一次联盟议会选举", chinese["WJP_economy.4.d"])
        self.assertIn("今年，自由社也赢得了多数议席", chinese["WJP_economy.4.d"])
        self.assertIn("holds an election each year", english["WJP_economy.4.d"])
        self.assertIn("it has won a majority again this year", english["WJP_economy.4.d"])
        self.assertIn("消费品§R+10%§!", chinese["WJP_politics.1.effect"])
        self.assertIn("每日政治点数获取§R-0.5§!", chinese["WJP_politics.1.effect"])
        self.assertIn("Consumer Goods: §R+10%§!", english["WJP_politics.1.effect"])
        self.assertIn("Daily Political Power: §R-0.5§!", english["WJP_politics.1.effect"])
        self.assertIn("国务派法案将获得自由社扩张预算支持", chinese["WJP_economy.4.kokumu.effect"])
        self.assertIn("民政派法案将获得进步会紧缩预算支持", chinese["WJP_economy.4.minsei.effect"])
        self.assertIn("50天", chinese["WJP_economy.5.effect"])
        self.assertIn("党派态度", chinese["WJP_economy.5.effect"])
        self.assertIn("The Kokumu economic plan receives budget backing", english["WJP_economy.4.kokumu.effect"])
        self.assertIn("The Minsei economic plan receives budget backing", english["WJP_economy.4.minsei.effect"])
        self.assertIn("50-day review", english["WJP_economy.5.effect"])
        self.assertIn("party attitudes", english["WJP_economy.5.effect"])

    def test_startup_and_daily_actions_migrate_old_focuses_without_unlocking_han_early(self):
        tree = read_script(ROOT / "common" / "on_actions" / "WJP.txt")
        actions = blocks(tree, "on_actions")[0]
        startup = blocks(actions, "on_startup")[0]
        daily = blocks(actions, "on_daily")[0]
        startup_country = blocks(blocks(startup, "effect")[0], "WJP")[0]
        daily_country = blocks(blocks(daily, "effect")[0], "WJP")[0]
        self.assertIn(("WJP_first_stage_save_migration_effect", "yes"), startup_country)
        self.assertIn(("WJP_first_stage_save_migration_effect", "yes"), daily_country)
        self.assertNotIn(("WJP_han_assembly_initialize_effect", "yes"), startup_country)

        new_game = Runtime()
        new_game.execute_entries(startup_country)
        self.assertIn("WJP_parliament_initialized", new_game.country.flags)
        self.assertNotIn("WJP_han_assembly_initialized", new_game.country.flags)

        old_save = Runtime()
        old_save.country.completed_focuses.add("WJP_new_year_old_troubles")
        old_save.execute_entries(daily_country)
        once = (old_save.country.pp, set(old_save.country.flags), list(old_save.country.queue))
        old_save.execute_entries(daily_country)
        self.assertEqual((old_save.country.pp, set(old_save.country.flags), list(old_save.country.queue)), once)
        self.assertEqual(old_save.country.pp, 100)

    def test_focus_geometry_event_references_and_both_locales_remain_complete(self):
        focus_tree = blocks(read_script(ROOT / "common" / "national_focus" / "WJP.txt"), "focus_tree")[0]
        focus_defs = blocks(focus_tree, "focus")
        expected_geometry = {
            "WJP_new_year_old_troubles": (1, 0, 0),
            "WJP_han_assembly_election": (5, -2, 1),
            "WJP_balance_bureaucratic_factions": (4, 2, 1),
            "WJP_contact_financial_world": (1, -1, 2),
            "WJP_closest_alliance_council": (1, 1, 2),
            "WJP_set_sail": (1, 0, 3),
        }
        # This compatibility test owns the original module; the document suite
        # checks the original fourteen titles alongside the fiscal branches.
        self.assertLessEqual(set(expected_geometry), {first(focus, "id") for focus in focus_defs})
        focus_defs = [focus for focus in focus_defs if first(focus, "id") in expected_geometry]
        self.assertEqual(len(focus_defs), len(expected_geometry))
        references = set()
        for focus in focus_defs:
            focus_id = first(focus, "id")
            self.assertEqual((int(first(focus, "cost")), int(first(focus, "x")), int(first(focus, "y"))),
                             (expected_geometry[focus_id][0], expected_geometry[focus_id][1] + 8,
                              expected_geometry[focus_id][2]))
            references.update({focus_id, focus_id + "_desc"})
            references.update(value for key, value in focus if key == "custom_effect_tooltip")

        events = read_script(EVENTS)
        for event in blocks(events, "country_event"):
            for key, value in descendant_entries(event):
                if key in {"title", "desc", "name", "custom_effect_tooltip"} and isinstance(value, str):
                    references.add(value)

        ideas = blocks(blocks(read_script(IDEAS), "ideas")[0], "country")[0]
        original_ideas = {"WJP_model_regime", "WJP_han_politics", "WJP_liberal_movement", "WJP_depression_recovery"}
        self.assertLessEqual(original_ideas, {name for name, _idea in ideas})
        for idea_name in original_ideas:
            references.update({idea_name, idea_name + "_desc"})

        for language in ("simp_chinese", "english"):
            path = ROOT / f"localisation/{language}/TOD_WJP_l_{language}.yml"
            data = path.read_bytes()
            self.assertTrue(data.startswith(bytes([239, 187, 191])))
            if language == "english":
                data = data.replace(b"l_english:", b"l_simp_chinese:", 1)
            locale, duplicates = parse_localization(data)
            self.assertEqual(duplicates, [])
            self.assertLessEqual(references, locale.keys(), sorted(references - locale.keys()))

        chinese = parse_localization((ROOT / "localisation/simp_chinese/TOD_WJP_l_simp_chinese.yml").read_bytes())[0]
        self.assertEqual(chinese["WJP_balance_bureaucratic_factions"], "平衡官僚派阀")
        self.assertEqual(chinese["WJP_closest_alliance_council"], "以及最棘手的联盟议会")
        for path in (ROOT / "localisation/english/TOD_WJP_l_english.yml",):
            english_text = path.read_text(encoding="utf-8-sig")
            self.assertRegex(english_text, r'WJP_closest_alliance_council:0 "The Most Troublesome Alliance Council"')


if __name__ == "__main__":
    unittest.main()
