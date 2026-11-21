"""Run the shipped Governor's Office wartime reward and victory scripts."""
import unittest

from test_gps_full_content import parse_audit_script
from test_gps_governance_runtime import GPSState
from test_roc_allied_parties import ROOT, named_event, one, read_script
from test_sichuan_red_opportunity import parse_clausewitz


class VictoryState(GPSState):
    def __init__(self, src_exists):
        super().__init__()
        self.foreign = {"SRC": {"exists": src_exists}}
        self.dynamic_modifiers = set()
        self.research_slots = 3
        history = ROOT / "history/countries/GPS - guandongsi.txt"
        rows = history.read_text(encoding="utf-8-sig").splitlines()
        opening_effects = "\n".join(
            row for row in rows if row.startswith(("add_to_variable", "add_dynamic_modifier"))
        )
        self.run(parse_clausewitz(opening_effects, str(history)))

    def run(self, block):
        chunk = []
        for key, value in block:
            if key not in ("add_dynamic_modifier", "add_research_slot", "mark_focus_tree_layout_dirty"):
                chunk.append((key, value))
                continue
            super().run(chunk)
            chunk = []
            if key == "add_dynamic_modifier":
                self.dynamic_modifiers.add(one(value, "modifier"))
            elif key == "add_research_slot":
                self.research_slots += int(value)
        super().run(chunk)


class GpsVictoryRewards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        focus_tree = one(read_script("common/national_focus/GPS.txt"), "focus_tree")
        cls.focuses = {one(block, "id"): block for key, block in focus_tree if key == "focus"}
        event = named_event(read_script("events/GPS.txt"), "GPSevents.21")
        cls.victory_option = [(key, value) for key, value in one(event, "option") if key != "name"]
        cls.dynamic_modifiers = dict(read_script("common/dynamic_modifiers/TOD_GPS_modifiers.txt"))
        ideas = parse_audit_script(ROOT / "common/ideas/GPS_idea.txt")
        cls.ideas = dict(one(one(ideas, "ideas"), "country"))
        actions = one(read_script("common/on_actions/GPS_on_actions.txt"), "on_actions")
        cls.daily = one(one(actions, "on_daily"), "effect")

    def complete(self, state, focus):
        state.focuses.add(focus)
        state.run(one(self.focuses[focus], "completion_reward"))

    def consumer_goods_factor(self, state):
        modifiers = [self.dynamic_modifiers[name] for name in state.dynamic_modifiers]
        modifiers.extend(dict(self.ideas.get(name, [])).get("modifier", []) for name in state.ideas)
        return sum(state.number(value) for modifier in modifiers for key, value in modifier
                   if key == "consumer_goods_factor")

    def test_consumer_goods_steps_complete_before_the_starting_modifier_is_retired(self):
        state = VictoryState(src_exists=True)
        self.assertIn("GPS_fengyupiaodang", state.dynamic_modifiers)
        final = self.focuses["GPS_junlingzaitonghe"]
        self.assertIn(("focus", "GPS_qianghuazhihuiquan"), one(final, "prerequisite"))
        self.complete(state, "GPS_qianghuazhihuiquan")
        self.assertFalse(state.passes(one(final, "available")))
        self.complete(state, "GPS_yazhidifangshantou")
        self.assertAlmostEqual(state.vars["GPS_diguogongyexinzang_xiaofeiping"], .15)
        self.assertFalse(state.passes(one(final, "available")))
        self.complete(state, "GPS_fenhuadangdijiangling")
        self.assertAlmostEqual(state.vars["GPS_diguogongyexinzang_xiaofeiping"], .05)
        self.assertTrue(state.passes(one(final, "available")))
        self.complete(state, "GPS_junlingzaitonghe")
        self.assertNotIn("GPS_fengyupiaodang", state.dynamic_modifiers)
        self.assertIn("GPS_kaifuyitongsansi", state.dynamic_modifiers)

    def test_retired_modifier_is_not_restored_or_written_by_legacy_late_steps(self):
        state = VictoryState(src_exists=True)
        self.complete(state, "GPS_junlingzaitonghe")
        original = state.vars["GPS_diguogongyexinzang_xiaofeiping"]
        for focus in ("GPS_yazhidifangshantou", "GPS_fenhuadangdijiangling"):
            self.complete(state, focus)
        self.assertNotIn("GPS_fengyupiaodang", state.dynamic_modifiers)
        self.assertEqual(state.vars["GPS_diguogongyexinzang_xiaofeiping"], original)
        self.assertEqual(state.events, ["GPSevents.23", "GPSevents.24"])

    def test_both_routes_deliver_once_whether_src_falls_before_or_after_the_focus(self):
        for focus in ("GPS_zhuijiaochifei", "GPS_fangshouyibo"):
            for src_exists in (False, True):
                with self.subTest(focus=focus, src_exists=src_exists):
                    state = VictoryState(src_exists)
                    self.complete(state, focus)
                    state.effect("GPS_deliver_victory_rewards")
                    self.assertEqual(state.research_slots, 3 if src_exists else 4)
                    self.assertEqual(f"{focus}_victory_pending" in state.flags, src_exists)
                    state.foreign["SRC"]["exists"] = False
                    state.run(self.victory_option)
                    state.run(self.victory_option)
                    self.assertEqual(state.research_slots, 4)
                    self.assertNotIn(f"{focus}_victory_pending", state.flags)
                    committee_route = focus == "GPS_fangshouyibo"
                    self.assertEqual("GPS_junzhengtuanjie" in state.ideas, committee_route)
                    self.assertEqual("GPS_fengyupiaodang" in state.dynamic_modifiers, not committee_route)
                    self.complete(state, "GPS_zunzhongzhishifenzi")
                    self.assertEqual(state.research_slots, 5)

    def test_both_wartime_routes_can_reach_the_same_permanent_consumer_goods_factor(self):
        routes = (
            ("GPS_junlingzaitonghe", "GPS_jiesangongxie"),
            ("GPS_jiakongtangdudu", "GPS_fangshouyibo"),
        )
        for route in routes:
            with self.subTest(route=route):
                state = VictoryState(src_exists=False)
                for focus in route:
                    self.complete(state, focus)
                self.assertAlmostEqual(self.consumer_goods_factor(state), -.10)
                for focus in ("GPS_xingchengtongzhijingji", "GPS_channengdiyi", "GPS_zhongquanchuji"):
                    self.complete(state, focus)
                state.run(self.daily)
                self.assertAlmostEqual(self.consumer_goods_factor(state), -.25)

    def test_daily_migration_updates_only_exact_consumer_goods_rewards_from_completed_foci(self):
        cases = (
            ("GPS_jiesangongxie", "GPS_kaifuyitongsansi_xiaofeiping", -.15, -.10),
            ("GPS_zhongquanchuji", "GPS_junshiguanli_xiaofeiping", -.10, -.05),
        )
        for focus, variable, legacy, current in cases:
            for completed, amount, expected in ((True, legacy, current), (False, legacy, legacy),
                                                (True, current, current), (True, -.23, -.23)):
                with self.subTest(focus=focus, completed=completed, amount=amount):
                    state = VictoryState(src_exists=False)
                    if completed:
                        state.focuses.add(focus)
                    state.vars[variable] = amount
                    state.run(self.daily)
                    state.run(self.daily)
                    self.assertAlmostEqual(state.vars[variable], expected)
                    self.assertAlmostEqual(self.consumer_goods_factor(state), .25)

    def test_legacy_completed_focus_without_pending_receipt_does_not_award_a_slot(self):
        for focus in ("GPS_zhuijiaochifei", "GPS_fangshouyibo"):
            state = VictoryState(src_exists=False)
            state.focuses.add(focus)
            state.run(self.victory_option)
            self.assertEqual(state.research_slots, 3)
            self.assertIn("GPS_fengyupiaodang", state.dynamic_modifiers)
            self.assertNotIn("GPS_junzhengtuanjie", state.ideas)

    def test_postwar_research_slot_focus_has_a_free_position(self):
        identifier = "GPS_zunzhongzhishifenzi"
        research = self.focuses[identifier]
        position = (one(research, "x"), one(research, "y"))
        for other_id, other in self.focuses.items():
            if other_id != identifier:
                self.assertNotEqual((one(other, "x"), one(other, "y")), position, other_id)


if __name__ == "__main__":
    unittest.main()
