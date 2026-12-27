"""Check the Louisiana focus rewards and their prerequisites in the loaded scripts."""

from pathlib import Path
import re
import unittest

from test_ming_inheritance import children, event, one, parse_file, walk


ROOT = Path(__file__).resolve().parents[1]
AFTERMATH = "FRL_civil_war_aftermath_idea5"
WAR = "TOD_NA_sixth_north_american_war"
OVER = "FRL_civil_war_over_flag"
REWARDS = {
    "FRL_NIRA": "FRL_NIRA_idea",
    "FRL_american_values1": "FRL_american_values_ideas",
    "FRL_home_of_the_brave": "FRL_home_of_the_brave_idea",
    "FRL_begin_reconstruction": "FRL_civil_reconstruction_idea",
    "FRL_empower_the_army": "FRL_empowered_army_idea",
    "FRL_gi_bill": "FRL_gi_bill_idea",
    "FRL_expand_air_corps_tactical_school": "FRL_ACTS",
    "FRL_woman_army_corps": "FRL_womens_army_corps_idea",
    "FRL_liberty_ships": "FRL_liberty_ships_idea",
    "FRL_new_ship_buildings": "FRL_maritime_industry_idea",
    "FRL_expand_waves": "FRL_waves_idea",
    "FRL_america_rules_the_waves": "FRL_Rules_the_waves_idea",
}


class LouisianaRewards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        trees = children(parse_file("common/national_focus/Louisiana.txt"), "focus_tree")
        cls.focuses = {one(focus, "id"): focus for tree in trees for focus in children(tree, "focus")}
        cls.ideas = one(one(parse_file("common/ideas/Louisiana_ideas.txt"), "ideas"), "country")

    def test_idea_references_resolve_including_swaps(self):
        compatibility = parse_file("common/ideas/TOD_missing_vanilla_ideas.txt")
        defined = {key for key, _ in self.ideas + one(one(compatibility, "ideas"), "country")}
        for focus, body in self.focuses.items():
            for _, key, idea in walk(body):
                if key in {"add_ideas", "remove_ideas", "has_idea", "add_idea", "remove_idea"}:
                    self.assertIn(idea, defined, focus)

    def test_rewards_have_effects_and_chinese_text(self):
        path = ROOT / "localisation/simp_chinese/TOD_Louisiana_l_simp_chinese.yml"
        entries = re.findall(r'^\s*(\w+):\d*\s*"([^"]*)"', path.read_text("utf-8-sig"), re.M)
        for focus, idea in REWARDS.items():
            self.assertEqual(one(one(self.focuses[focus], "completion_reward"), "add_ideas"), idea)
        for idea in [*REWARDS.values(), AFTERMATH]:
            with self.subTest(idea=idea):
                body = one(self.ideas, idea)
                self.assertTrue(any(key in {"modifier", "research_bonus", "equipment_bonus"}
                                    and value for key, value in body))
                for key in (idea, idea + "_desc"):
                    self.assertRegex(one(entries, key), r"[\u4e00-\u9fff]")

    def test_postwar_branches_share_a_real_aftermath(self):
        victory = self.focuses["FRL_victory_in_the_civil_war"]
        gates = one(one(victory, "available"), "OR")
        self.assertIn(("has_global_flag", OVER), gates)
        self.assertIn(("has_global_flag", "PSA_rockies_ceasefire"), gates)
        war = one(gates, "AND")
        self.assertIn(("has_country_flag", WAR), war)
        self.assertIn(("country_exists", "USA"), one(war, "NOT"))
        self.assertIn(("has_capitulated", "no"), war)
        self.assertIn(("is_subject", "no"), war)
        self.assertIn(("has_civil_war", "no"), war)
        # All three entry paths, including the legacy ceasefire, must open reconstruction.
        aftermath = one(victory, "completion_reward")
        self.assertEqual(one(aftermath, "set_global_flag"), OVER)
        self.assertEqual(one(aftermath, "add_ideas"), AFTERMATH)
        democracy = self.focuses["FRL_democracy_triumphs"]
        caesar = self.focuses["FRL_american_caesar"]
        eligibility = one(one(caesar, "available"), "OR")
        self.assertEqual(one(eligibility, "has_government"), "authoritarian_oligarchy")
        self.assertEqual(one(one(one(democracy, "available"), "NOT"), "has_government"),
                         one(eligibility, "has_government"))
        vote = event("events/FRL.txt", "frl.3")
        self.assertIn(one(eligibility, "has_country_flag"),
                      [v for _, k, v in walk(vote) if k == "set_country_flag"])
        self.assertFalse(any(k in {"load_focus_tree", "set_politics"} for _, k, _ in walk(vote)))
        self.assertIn(("focus", "FRL_american_caesar"), one(democracy, "mutually_exclusive"))
        self.assertIn(("focus", "FRL_democracy_triumphs"), one(caesar, "mutually_exclusive"))
        for endpoint in ("FRL_a_more_perfect_union", "FRL_american_stratocracy"):
            focus = self.focuses[endpoint]
            self.assertEqual(one(one(focus, "available"), "has_idea"), AFTERMATH)
            self.assertEqual(one(one(focus, "completion_reward"), "remove_ideas"), AFTERMATH)
        finished = self.focuses["FRL_reconstruction_finished"]
        self.assertEqual(one(one(finished, "completion_reward"), "remove_ideas"),
                         REWARDS["FRL_begin_reconstruction"])

    def test_postwar_reward_routes_have_selectable_prerequisites(self):
        reachable = set()
        for _ in range(len(self.focuses)):
            before = len(reachable)
            for name, focus in self.focuses.items():
                groups = children(focus, "prerequisite")
                if any(k == "always" and v == "no" for gate in children(focus, "available")
                       for _, k, v in walk(gate)):
                    continue
                if all(reachable.intersection(children(group, "focus")) for group in groups):
                    reachable.add(name)
            if len(reachable) == before:
                break
        expected = set(REWARDS) | {"FRL_a_more_perfect_union", "FRL_american_stratocracy"}
        self.assertEqual(expected - reachable, set())

    def test_service_plans_have_a_postwar_choice_and_mcnair_upgrade(self):
        army = {"FRL_chaffee_plan", "FRL_McNair_Plan", "FRL_Craig_plan"}
        air = {"FRL_expand_the_FRLAC", "FRL_create_the_FRLAF"}
        for group in (army, air):
            for name in group:
                body = self.focuses[name]
                self.assertEqual(one(one(body, "available"), "has_global_flag"), OVER)
                self.assertEqual(set(children(one(body, "mutually_exclusive"), "focus")), group - {name})
        production = one(self.focuses["FRL_production_priority"], "completion_reward")
        upgrade = one(production, "if")
        self.assertEqual(one(one(upgrade, "limit"), "has_idea"), "FRL_McNair_plan3")
        self.assertEqual(one(one(one(upgrade, "if"), "limit"), "has_completed_focus"),
                         "FRL_top_notch_artillery")
        next_focus = self.focuses["FRL_shock_and_awe"]
        required = set(children(one(one(next_focus, "available"), "OR"), "has_idea"))
        upgrades = [value for _, key, value in walk(upgrade) if key == "swap_ideas"]
        self.assertEqual({one(swap, "add_idea") for swap in upgrades}, required)
        for swap in upgrades:
            self.assertEqual(one(swap, "remove_idea"), "FRL_McNair_plan3")

    def test_cold_war_ends_when_usa_disappears(self):
        cold_war = one(self.ideas, "FRL_cold_war")
        self.assertEqual(one(one(cold_war, "available"), "country_exists"), "USA")
        self.assertEqual(one(one(one(cold_war, "cancel"), "NOT"), "country_exists"), "USA")
        self.assertEqual(one(one(cold_war, "targeted_modifier"), "tag"), "USA")
        for key in ("stability_weekly", "war_support_weekly"):
            self.assertLess(float(one(one(cold_war, "modifier"), key)), 0)

    def test_one_starting_tree_and_no_missing_event_rewards(self):
        main, legacy = children(parse_file("common/national_focus/Louisiana.txt"), "focus_tree")
        self.assertEqual(one(one(one(main, "country"), "modifier"), "tag"), "FRL")
        self.assertEqual(one(legacy, "country"), [("factor", "0")])
        for focus in children(main, "focus"):
            name = one(focus, "id")
            self.assertTrue(one(focus, "icon"), name)
            reward = one(focus, "completion_reward")
            self.assertTrue([k for k, v in reward if k != "log" and v], name)
            for _, key, value in walk(focus):
                if key == "country_event":
                    target = one(value, "id") if isinstance(value, list) else value
                    self.assertTrue(event("events/FRL.txt", target))
                if key == "country_exists":
                    self.assertNotIn(value, {"TEX", "PSA"}, name)
                self.assertNotEqual(value, "FOCUS_FILTER_FRLITICAL", name)

    def test_focus_and_event_text_is_available_in_the_country_file(self):
        path = ROOT / "localisation/simp_chinese/TOD_Louisiana_l_simp_chinese.yml"
        entries = re.findall(r'^[ \t]*([\w.]+):\d*\s*"([^"\n]*)"', path.read_text("utf-8-sig"), re.M)
        for name, focus in self.focuses.items():
            self.assertRegex(one(entries, name), r"[\u4e00-\u9fff]")
            description = one(entries, name + "_desc")
            self.assertRegex(description, r"[\u4e00-\u9fff]")
            self.assertLessEqual(len(description), 203)
            for _, key, value in walk(focus):
                if key == "custom_effect_tooltip" and value.startswith("FRL_"):
                    self.assertTrue(one(entries, value))
        for item in children(parse_file("events/FRL.txt"), "country_event"):
            labels = [one(item, "title"), one(item, "desc")]
            labels.extend(one(choice, "name") for choice in children(item, "option"))
            labels.extend(v for _, k, v in walk(item) if k == "custom_effect_tooltip")
            for label in labels:
                self.assertRegex(one(entries, label), r"[\u4e00-\u9fff]")

    def test_chaffee_competition_connects_both_tank_upgrades(self):
        reward = one(self.focuses["FRL_tank_competition"], "completion_reward")
        choice = event("events/FRL.txt", one(one(reward, "country_event"), "id"))
        previous = one(one(choice, "trigger"), "has_idea")
        self.assertEqual(previous, "FRL_Chaffee_plan3")
        armor = one(self.focuses["FRL_armored_cavalry"], "completion_reward")
        upgrades = [v for _, key, v in walk(armor) if key == "swap_ideas"]
        self.assertEqual(len(children(choice, "option")), 2)
        plans = []
        for option in children(choice, "option"):
            swap = one(option, "swap_ideas")
            self.assertEqual(one(swap, "remove_idea"), previous)
            selected = one(swap, "add_idea")
            final, = [one(u, "add_idea") for u in upgrades if one(u, "remove_idea") == selected]
            plans.append(one(one(self.ideas, selected), "modifier"))
            self.assertNotEqual(plans[-1], one(one(self.ideas, final), "modifier"))
        self.assertNotEqual(*plans)
