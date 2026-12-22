"""Exercise the WJP fiscal branches against the real focus, vote and decision scripts."""

from itertools import product
import unittest

from test_wjp_first_stage import ROOT, blocks, first, parse_localization, read_script
from test_wjp_stage_one_doc import DocumentRuntime, EXPECTED_TEXT, PARTIES


EXPANSION = (
    "fiscal_expansion", "agricultural_council", "financial_relief", "farm_price_coordination",
    "rural_irrigation", "yen_exchange", "curb_farm_extortion", "simple_insurance",
    "private_mutual_aid", "new_infrastructure", "public_healthcare",
)
AUSTERITY = (
    "fiscal_austerity", "halt_blind_construction", "bank_holiday", "sell_state_assets",
    "reduce_staff", "relax_grain_prices", "abandon_zombies", "precious_metals",
    "reduce_official_pay", "grain_exports", "promote_trade",
)


class FiscalRuntime(DocumentRuntime):
    def __init__(self):
        super().__init__()
        self.modifiers = set()
        self.has_site = True
        self.construction = []
        self.slots = 0

    def condition(self, entries):
        # The simulated country either has a qualifying project site or has lost it.
        return all(self.has_site if key in ("capital_scope", "any_owned_state")
                   else super(FiscalRuntime, self).condition([(key, value)]) for key, value in entries)

    def execute_entries(self, entries, excluded=()):
        normal = []
        for key, value in entries:
            if key in excluded:
                continue
            if key == "add_dynamic_modifier":
                self.modifiers.add(first(value, "modifier"))
            elif key in ("capital_scope", "random_owned_controlled_state", "every_owned_state"):
                self.slots += int(first(value, "add_extra_state_shared_building_slots", 0))
                for building in blocks(value, "add_building_construction"):
                    self.construction.append((first(building, "type"), first(building, "level"),
                                              first(building, "instant_build")))
            else:
                normal.append((key, value))
        return super().execute_entries(normal, excluded)


class FiscalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = first(read_script(ROOT / "common/national_focus/WJP.txt"), "focus_tree")
        cls.focus = {first(f, "id"): f for f in blocks(tree, "focus")}
        cls.projects = dict(first(read_script(ROOT / "common/decisions/WJP.txt"), "WJP_fiscal_projects"))
        cls.programs = dict(read_script(ROOT / "common/dynamic_modifiers/WJP_dynamic_modifiers.txt"))
        cls.loc, duplicates = parse_localization(
            (ROOT / "localisation/simp_chinese/TOD_WJP_l_simp_chinese.yml").read_bytes())
        assert not duplicates, duplicates

    def allowed(self, r, name):
        available = first(self.focus["WJP_" + name], "available")
        return r.condition(first(first(available, "custom_trigger_tooltip"), "hidden_trigger"))

    def complete(self, r, name):
        key = "WJP_" + name
        f = self.focus[key]
        self.assertNotIn(key, r.country.completed_focuses)
        for parent in blocks(f, "prerequisite"):
            self.assertTrue(any(v in r.country.completed_focuses for k, v in parent if k == "focus"), name)
        if first(f, "available"):
            self.assertTrue(self.allowed(r, name), name)
        r.country.completed_focuses.add(key)
        r.execute_entries(first(f, "completion_reward"))

    def settled(self, budget, plan="minsei"):
        r = FiscalRuntime()
        c = r.country
        c.flags.update(("WJP_parliament_bill_passed", "WJP_parliament_budget_" + budget,
                        "WJP_economic_plan_" + plan))
        c.completed_focuses.add("WJP_waiting_for_godot")
        r.execute_effect("WJP_parliament_bill_maintenance_effect")
        self.assertIn("WJP_okubo_mandate", c.completed_focuses)
        self.complete(r, "overcome_depression")
        return r

    def test_layout_prerequisites_and_chinese(self):
        expected = {"WJP_" + n for n in EXPANSION + AUSTERITY + ("okubo_mandate", "overcome_depression")}
        self.assertEqual(set(self.focus) - set(EXPECTED_TEXT), expected)
        positions = [(int(first(f, "x")), int(first(f, "y"))) for f in self.focus.values()]
        self.assertEqual(len(positions), len(set(positions)))
        for x, y in positions:
            self.assertNotIn((x + 1, y), positions)
        for key in expected:
            f = self.focus[key]
            self.assertTrue(self.loc[key] and self.loc[key + "_reward_tt"])
            self.assertTrue(0 < len(self.loc[key + "_desc"]) <= 203)
            for block in blocks(f, "prerequisite"):
                for _, parent in block:
                    self.assertLess(int(first(self.focus[parent], "y")), int(first(f, "y")))
        for a, b in (("expansion", "austerity"), ("austerity", "expansion")):
            other = first(self.focus["WJP_fiscal_" + a], "mutually_exclusive")
            self.assertEqual(first(other, "focus"), "WJP_fiscal_" + b)
        for name, days in (("rural_irrigation", 7), ("new_infrastructure", 21)):
            self.assertEqual(int(first(self.focus["WJP_" + name], "cost")) * 7, days)
        for spirit, name in (("WJP_rice_unrest", "米骚动的阴影"), ("WJP_tunhuojuqi", "囤货居奇")):
            self.assertEqual(self.loc[spirit], name)
            self.assertTrue(self.loc[spirit + "_desc"].strip())

    def test_vote_waits_for_confirmation_and_rejection_grants_nothing(self):
        for attitude in (-2, 2):
            r = FiscalRuntime()
            c = r.country
            c.completed_focuses.add("WJP_waiting_for_godot")
            c.flags.update(("WJP_parliament_bill_active", "WJP_parliament_budget_kokumu"))
            for party in PARTIES:
                c.variables["WJP_parliament_" + party + "_attitude"] = attitude
            r.execute_effect("WJP_parliament_bill_resolve_timeout_effect")
            r.execute_effect("WJP_parliament_bill_maintenance_effect")
            self.assertNotIn("WJP_okubo_mandate", c.completed_focuses)
            self.assertFalse(self.allowed(r, "okubo_mandate"))
            event = "WJP_parliament.100" if attitude > 0 else "WJP_parliament.101"
            r.choose(event, event + ".a")
            self.assertEqual("WJP_okubo_mandate" in c.completed_focuses, attitude > 0)
            self.assertNotIn("WJP_okubo_settlement_pending", c.flags)
            self.assertEqual(self.allowed(r, "fiscal_expansion"), attitude > 0)
            before = set(c.completed_focuses), c.pp
            r.execute_effect("WJP_parliament_bill_maintenance_effect")
            self.assertEqual(before, (c.completed_focuses, c.pp))

    def test_vote_uses_frozen_budget_independently_of_plan(self):
        for budget, plan in product(("kokumu", "minsei"), repeat=2):
            r = self.settled(budget, plan)
            r.country.flags.discard("WJP_parliament_budget_" + budget)
            r.country.flags.add("WJP_parliament_budget_" + ("kokumu" if budget == "minsei" else "minsei"))
            self.assertEqual(self.allowed(r, "fiscal_expansion"), budget == "kokumu")
            self.assertEqual(self.allowed(r, "fiscal_austerity"), budget == "minsei")
        for saved in (False, True):
            r = FiscalRuntime()
            r.country.flags.update(("WJP_parliament_bill_passed", "WJP_parliament_budget_kokumu",
                                    "WJP_parliament_budget_minsei"))
            if saved:
                r.country.flags.add("WJP_parliament_budget_archived")
            r.execute_effect("WJP_parliament_budget_archive_migrate_effect")
            self.assertFalse(self.allowed(r, "fiscal_expansion"))
            self.assertFalse(self.allowed(r, "fiscal_austerity"))
            r.country.flags.remove("WJP_parliament_budget_minsei")
            self.assertTrue(self.allowed(r, "fiscal_expansion"))

    def test_expansion_modifiers_are_order_independent(self):
        for mutual_first in (False, True):
            r = self.settled("kokumu")
            order = list(EXPANSION)
            if mutual_first:
                order = [EXPANSION[i] for i in (0, 2, 5, 8, 1, 3, 4, 6, 7, 9, 10)]
            for name in order:
                self.complete(r, name)
                if name == "yen_exchange":
                    self.assertEqual(r.country.variables["WJP_fiscal_trade"], -0.10)
            self.assertEqual(r.modifiers, {"WJP_expansion_program"})
            body = self.programs["WJP_expansion_program"]
            for k, v in {"production_factory_max_efficiency_factor": .10,
                         "production_factory_efficiency_gain_factor": .05, "monthly_population": .20,
                         "production_speed_buildings_factor": .10, "stability_factor": .05,
                         "trade_opinion_factor": 0}.items():
                self.assertEqual(r.country.variables[first(body, k)], v)
            self.assertEqual(r.country.stability, .05)
            self.assertEqual(r.construction, [("infrastructure", "1", "yes")])
        reward = first(self.focus["WJP_rural_irrigation"], "completion_reward")
        limit = first(first(first(reward, "hidden_effect"), "every_owned_state"), "limit")
        self.assertEqual(first(limit, "is_controlled_by"), "ROOT")
        self.assertEqual(first(limit, "infrastructure").operator, "<")
        self.assertEqual(str(first(limit, "infrastructure").value), "5")

    def test_depression_stages_are_exclusive_in_either_order(self):
        for budget, route in (("minsei", AUSTERITY), ("kokumu", EXPANSION)):
            for start in ("strike", "stable", "recovery", "stable_recovery", None):
                r = self.settled(budget)
                if start:
                    r.country.ideas.add("WJP_depression_" + start)
                for name in route:
                    self.complete(r, name)
                    if name in ("abandon_zombies", "farm_price_coordination"):
                        self.assertEqual(r.country.ideas, {"WJP_depression_prices"} if start else set())
                for focus in ("support_domain_troops", "central_relief_grain"):
                    r.execute_effect("WJP_" + focus + "_reward_effect")
                self.assertEqual(r.country.ideas, {"WJP_depression_restructured"} if start else set())
                if budget == "minsei":
                    self.assertEqual(r.modifiers, {"WJP_austerity_program"})
                    self.assertEqual(float(first(self.programs["WJP_austerity_program"], "consumer_goods_factor")), -.05)
                    self.assertFalse(r.construction)
                    self.assertEqual(r.country.variables["WJP_fiscal_administration"], .10)

    def test_projects_are_delayed_once_only_and_refund_without_site(self):
        for budget, route, decision, unlock, building in (
            ("kokumu", EXPANSION, "capital_works", "new_infrastructure", "industrial_complex"),
            ("minsei", AUSTERITY, "ship_orders", "promote_trade", "dockyard"),
        ):
            r = self.settled(budget)
            project = self.projects["WJP_" + decision]
            self.assertIsNone(first(project, "complete_effect"))
            self.assertEqual(first(project, "days_remove"), "35")
            for name in route:
                self.complete(r, name)
                for key, d in self.projects.items():
                    self.assertEqual(r.condition(first(d, "visible")), key == "WJP_" + decision and
                                     "WJP_" + unlock in r.country.completed_focuses)
            before = list(r.construction)
            r.has_site = False
            pp = r.country.pp
            end = first(project, "remove_effect")
            r.execute_entries(end)
            self.assertEqual(r.country.pp, pp + int(first(project, "cost")))
            self.assertEqual(r.construction, before)
            r.has_site = True
            r.execute_entries(end)
            r.execute_entries(end)
            self.assertEqual(r.construction, before + [(building, "1", "yes")])
            self.assertEqual(r.slots, 1)
            self.assertFalse(r.condition(first(project, "visible")))
            self.assertEqual(r.country.pp, pp + int(first(project, "cost")))


if __name__ == "__main__":
    unittest.main()
