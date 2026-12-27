"""Regression checks for vanilla callbacks whose targets TOD replaces."""

import unittest

from test_tod_display_regressions import block, parse_entries, read


class LegacyCallbackTests(unittest.TestCase):
    def test_italian_balance_keeps_ranges_and_visual_effects(self):
        source = read("common/bop/ITA_bop.txt")
        balance = block(parse_entries(source), "ITA_power_balance")
        self.assertNotIn("decision_category", dict(balance))
        self.assertNotRegex(source, r"\b(?:country_event|has_country_leader|promote_character)\s*=")
        sides = [side for key, side in balance if key == "side"]
        self.assertEqual(len(sides), 9)
        self.assertEqual(dict(block(balance, "range"))["id"], "ITA_balance_range")
        for side in sides:
            side_id = dict(side)["id"]
            ranges = [value for key, value in side if key == "range"]
            self.assertEqual(len(ranges), 4, side_id)
            if side_id == "ITA_grand_council_side":
                self.assertIn(("custom_effect_tooltip", "ITA_bop_cap_for_colonies_impact_tt"),
                              block(ranges[1], "on_activate"))
                self.assertIn(("stability_weekly", "-0.001"), block(ranges[2], "modifier"))
            else:
                for action in ("on_activate", "on_deactivate"):
                    gfx = block(block(ranges[-1], action), "set_power_balance_gfx")
                    self.assertIn(("side", side_id), gfx)

    def test_absent_focuses_do_not_remove_modifiers(self):
        modifiers = parse_entries(read("common/dynamic_modifiers/wuw_dynamic_modifiers.txt"))
        for name in ("AUS_austromarxism", "AUS_austrostalinism", "AUS_austrotrotskyism"):
            with self.subTest(modifier=name):
                self.assertEqual(block(block(modifiers, name), "remove_trigger"), [("always", "no")])
        for name, tag in (("COG_rwandan_separatism_modifier", "RWA"),
                          ("COG_burundian_separatism_modifier", "BRD")):
            with self.subTest(modifier=name):
                trigger = block(block(modifiers, name), "remove_trigger")
                self.assertEqual(trigger, [("ROOT", [("is_owned_and_controlled_by", tag)])])


if __name__ == "__main__":
    unittest.main()
