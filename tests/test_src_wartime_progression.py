"""Narrow execution tests for SRC's war and postwar chapter gates.

The interpreter executes the actual timer, chapter and event scripts, but does
not replace HOI4 testing of country scopes, focuses or modifier effects.
"""

from pathlib import Path
import unittest

from test_sichuan_red_opportunity import Comparison, parse_clausewitz
from test_tod_display_regressions import localization, parse_entries


ROOT = Path(__file__).resolve().parents[1]


def read_script(path):
    return parse_clausewitz((ROOT / path).read_text(encoding="utf-8-sig"), path)


def one(entries, key):
    matches = [value for name, value in entries if name == key]
    if len(matches) != 1:
        raise AssertionError(f"expected one {key}, got {len(matches)}")
    return matches[0]


class ChapterRuntime:
    def __init__(self, *, war=False, gps_exists=True, focus=False):
        self.war = war
        self.gps_exists = gps_exists
        self.focus = focus
        self.flags = {"SRC_wartime_army_war_started"}
        self.ideas = set()
        self.variables = {
            "SRC_wartime_army_stage": 1,
            "SRC_wartime_army_war_days": 10,
            "SRC_wartime_army_command_stage": 55,
            "SRC_wartime_army_training_stage": 55,
            "SRC_wartime_army_political_stage": 55,
            "SRC_wartime_army_supply_stage": 75,
        }
        self.events = []
        self.triggers = dict(read_script("common/scripted_triggers/SRC_wartime_army.txt"))
        self.effects = dict(read_script("common/scripted_effects/SRC_scripted_effects.txt"))
        self.effects.update(dict(read_script("common/scripted_effects/SRC_scripted_effects.txt")))
        self.event_defs = {
            one(value, "id"): value for key, value in read_script("events/SRC_wartime_army.txt")
            if key == "country_event"
        }
        daily = one(one(one(read_script("common/on_actions/SRC_wartime_army.txt"),
                            "on_actions"), "on_daily"), "effect")
        self.daily = one(daily, "SRC")

    def number(self, value):
        try:
            return float(value)
        except ValueError:
            return self.variables.get(value, 0)

    def condition(self, entries):
        for key, value in entries:
            if key == "OR":
                result = any(self.condition([item]) for item in value)
            elif key == "AND":
                result = self.condition(value)
            elif key == "NOT":
                result = not self.condition(value)
            elif key == "exists":
                result = value == "yes"
            elif key == "tag":
                result = value == "SRC"
            elif key == "has_war_with":
                result = value == "GPS" and self.war
            elif key == "country_exists":
                result = value == "GPS" and self.gps_exists
            elif key == "has_completed_focus":
                result = value == "SRC_zhonghuagongnonghongjun" and self.focus
            elif key == "has_country_flag":
                result = value in self.flags
            elif key == "has_variable":
                result = value in self.variables
            elif key == "has_idea":
                result = value in self.ideas
            elif key == "check_variable":
                variable, comparison = value[0]
                actual = self.variables.get(variable, 0)
                if isinstance(comparison, Comparison):
                    expected = self.number(comparison.value)
                    result = {">": actual > expected, "<": actual < expected,
                              ">=": actual >= expected, "<=": actual <= expected,
                              "==": actual == expected, "!=": actual != expected}[comparison.operator]
                else:
                    result = actual == self.number(comparison)
            elif key in self.triggers:
                result = self.condition(self.triggers[key]) == (value == "yes")
            else:
                raise AssertionError(f"unsupported trigger {key}")
            if not result:
                return False
        return True

    def execute(self, entries):
        branch_taken = False
        for key, value in entries:
            if key in {"if", "else_if", "else"}:
                if key == "if":
                    branch_taken = False
                allowed = not branch_taken
                limits = [v for k, v in value if k == "limit"]
                if allowed and (not limits or self.condition(limits[0])):
                    self.execute([(k, v) for k, v in value if k != "limit"])
                    branch_taken = True
            elif key in {"set_country_flag", "clr_country_flag"}:
                if key == "set_country_flag":
                    self.flags.add(value)
                else:
                    self.flags.discard(value)
            elif key in {"set_variable", "add_to_variable", "subtract_from_variable", "divide_variable"}:
                name, amount = value[0]
                val = self.number(amount)
                if key == "set_variable":
                    self.variables[name] = val
                elif key == "add_to_variable":
                    self.variables[name] = self.variables.get(name, 0) + val
                elif key == "subtract_from_variable":
                    self.variables[name] = self.variables.get(name, 0) - val
                else:
                    self.variables[name] = self.variables.get(name, 0) / val
            elif key == "country_event":
                self.events.append(one(value, "id"))
            elif key in {"hidden_effect", "SRC"}:
                self.execute(value)
            elif key in {"custom_effect_tooltip", "add_to_array"}:
                continue
            elif key in {"SRC_wartime_army_ensure_v2", "SRC_wartime_army_refresh_spirit",
                         "SRC_wartime_army_finalize_completed_route"}:
                # These also manage unrelated national spirits; construction
                # values are supplied by the test and recalculated by the real chapter checker.
                continue
            elif key in self.effects:
                self.execute(self.effects[key])
            else:
                raise AssertionError(f"unsupported effect {key}")

    def tick(self):
        self.execute(self.daily)

    def choose(self, event_id, option_name):
        if not self.events or self.events.pop(0) != event_id:
            raise AssertionError(f"expected event {event_id}")
        options = [v for k, v in self.event_defs[event_id] if k == "option"]
        option = next(v for v in options if one(v, "name") == option_name)
        conditions = [v for k, v in option if k == "trigger"]
        if conditions and not self.condition(conditions[0]):
            raise AssertionError(f"option not available: {option_name}")
        self.execute([(k, v) for k, v in option if k not in {"name", "trigger"}])


class SRCWartimeProgressionTests(unittest.TestCase):
    def test_postwar_unlock_focus_does_not_depend_on_chapter_completion(self):
        tree = parse_entries((ROOT / "common/national_focus/dongbeihongjun.txt").read_text(encoding="utf-8-sig"))
        focuses = one(tree, "focus_tree")
        by_id = {one(value, "id"): value for key, value in focuses if key == "focus"}
        for focus_id in ("SRC_comrades_return", "SRC_dongbeigemingdahuizhaokai",
                         "SRC_zhonghuagongnonghongjun"):
            self.assertNotIn("SRC_wartime_army_ready_for_final_form", str(by_id[focus_id]))
            self.assertNotIn("SRC_wartime_army_summary_complete", str(by_id[focus_id]))
        self.assertIn(("has_completed_focus", "SRC_dongbeigemingdahuizhaokai"),
                      one(by_id["SRC_zhonghuagongnonghongjun"], "allow_branch"))

    def test_peace_without_postwar_unlock_does_not_advance_or_offer_measures(self):
        for gps_exists, focus in ((True, False), (True, True), (False, False)):
            with self.subTest(gps_exists=gps_exists, focus=focus):
                state = ChapterRuntime(war=False, gps_exists=gps_exists, focus=focus)
                state.tick()
                self.assertEqual(state.variables["SRC_wartime_army_war_days"], 10)
                self.assertFalse(state.condition(state.triggers["SRC_wartime_army_round_one_available"]))
                self.assertEqual(state.events, [])

    def test_early_victory_continues_all_chapters_without_skipping_thresholds(self):
        state = ChapterRuntime(war=False, gps_exists=False, focus=True)
        self.assertTrue(state.condition(state.triggers["SRC_wartime_army_round_one_available"]))
        state.flags.update({"SRC_wartime_army_retain_officers_done", "SRC_wartime_army_party_cells_done",
                            "SRC_wartime_army_supply_network_done"})
        schedule = (
            (30, "SRC_wartime_army.7", "SRC_wartime_army.7.a"),
            (70, "SRC_wartime_army.2", "SRC_wartime_army.2.a"),
            (110, "SRC_wartime_army.3", "SRC_wartime_army.3.a"),
            (150, "SRC_wartime_army.8", "SRC_wartime_army.8.a"),
        )
        additions = (
            {"SRC_unified_revolutionary_designations", "SRC_crash_military_training_courses", "SRC_wartime_armament_registry"},
            {"SRC_field_staff_office", "SRC_field_repair_workshops", "SRC_railway_priority_for_military_transport"},
            {"SRC_command_arrangement_commanders"},
            {"SRC_northeast_red_army_general_headquarters", "SRC_permanent_training_system"},
        )
        for stage, ((day, event, option), flags) in enumerate(zip(schedule, additions), 1):
            self.assertTrue(state.condition(state.triggers[f"SRC_wartime_army_round_{('one', 'two', 'three', 'four')[stage - 1]}_available"]))
            while state.variables["SRC_wartime_army_war_days"] < day:
                state.tick()
                if state.variables["SRC_wartime_army_war_days"] < day:
                    self.assertEqual(state.events, [])
            self.assertEqual(state.events, [event])
            state.choose(event, option)
            state.flags.update(flags)
        state.tick()
        self.assertEqual(state.events, ["SRC_wartime_army.5"])
        state.choose("SRC_wartime_army.5", "SRC_wartime_army.5.a")
        self.assertIn("SRC_wartime_army_summary_complete", state.flags)
        for _ in range(3):
            state.tick()
        self.assertEqual(state.events, [])

    def test_wartime_still_counts_and_offers_the_current_stage(self):
        state = ChapterRuntime(war=True)
        self.assertTrue(state.condition(state.triggers["SRC_wartime_army_round_one_available"]))
        state.tick()
        self.assertEqual(state.variables["SRC_wartime_army_war_days"], 11)

    def test_final_spirit_stops_the_timer(self):
        state = ChapterRuntime(war=True)
        state.ideas.add("SRC_party_led_army")
        state.tick()
        self.assertEqual(state.variables["SRC_wartime_army_war_days"], 10)
        self.assertEqual(state.events, [])

    def test_tooltips_describe_building_days_and_postwar_focus(self):
        chinese = localization("localisation/simp_chinese/TOD_SRC_l_simp_chinese.yml", "SRC_wartime_army_")
        english = localization("localisation/english/TOD_SRC_l_english.yml", "SRC_wartime_army_")
        self.assertIn("中华工农红军", chinese["SRC_wartime_army_help_tt"])
        self.assertIn("战后", chinese["SRC_wartime_army_help_tt"])
        self.assertIn("Red Army", english["SRC_wartime_army_help_tt"])
        for stage in ("one", "two", "three", "four", "five"):
            key = f"SRC_wartime_army_chapter_progress_{stage}"
            with self.subTest(stage=stage):
                self.assertIn("建军", chinese[key])
                self.assertIn("army-building", english[key].lower())


if __name__ == "__main__":
    unittest.main()
