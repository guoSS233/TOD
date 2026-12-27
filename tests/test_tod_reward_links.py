"""Script-level checks for event cleanup, decision rewards and starting leaders."""

from itertools import product
import re
import unittest

from test_ming_inheritance import ROOT, children, event, one, parse_file, walk


def war_limit(entries, wars, modifiers, operator="AND"):
    """Evaluate only the predicates used by the ROC campaign cleanup."""
    checks = []
    for key, value in entries:
        if key in ("AND", "OR", "NOT"):
            checks.append(war_limit(value, wars, modifiers, key))
        elif key == "has_war_with":
            checks.append(value in wars)
        elif key == "has_dynamic_modifier":
            checks.append(value in modifiers)
        else:
            raise AssertionError(f"unsupported campaign condition: {key}")
    if operator == "NOT":
        return not any(checks)
    return any(checks) if operator == "OR" else all(checks)


def idea_group(filename, group="country"):
    return one(one(parse_file(f"common/ideas/{filename}.txt"), "ideas"), group)


class RewardLinkTests(unittest.TestCase):
    def test_roc_campaign_waits_for_both_wars_to_end(self):
        option = one(event("events/ROC.txt", "ROC_focus.20"), "option")
        modifier = "ROC_dynamic_modifiers_nanguozhengfa"
        branches = [branch for branch in children(option, "if")
                    if ("remove_dynamic_modifier", [("modifier", modifier)]) in branch]
        self.assertEqual(len(branches), 1)
        self.assertIn(("clr_country_flag", "ROC_decision_fangyu"), branches[0])
        limit = one(branches[0], "limit")
        for xbj, stg in product((False, True), repeat=2):
            wars = {tag for tag, active in (("XBJ", xbj), ("STG", stg)) if active}
            with self.subTest(wars=wars):
                self.assertEqual(war_limit(limit, wars, {modifier}), not wars)
        self.assertFalse(war_limit(limit, set(), set()))

    def test_roc_northern_expedition_retires_its_own_flag(self):
        start = event("events/ROC.txt", "ROC_focus.21")
        end = event("events/ROC.txt", "ROC_focus.22")
        flag = "FLAG_ROC_decision_beifa_unlocked"
        self.assertEqual(one(one(start, "option"), "set_country_flag"), flag)
        self.assertEqual(one(one(end, "trigger"), "has_country_flag"), flag)
        self.assertEqual(one(one(end, "option"), "clr_country_flag"), flag)
        cleared = [value for _, key, value in walk(end) if key == "clr_country_flag"]
        self.assertNotIn("FLAG_ROC_decision_gonggubianjie_unlocked", cleared)

    def test_stg_cabinet_rewards_resolve_to_localised_ministers(self):
        decisions = one(parse_file("common/decisions/STG.txt"), "STG_zhigaohuangquan")
        ideas = one(parse_file("common/ideas/STG_idea.txt"), "ideas")
        positions = one(parse_file("common/country_leader/position_traits.txt"), "leader_traits")
        traits = one(parse_file("common/country_leader/STG_traits.txt"), "leader_traits")
        sprites = one(parse_file("interface/STG_pictures.gfx"), "spriteTypes")
        loc = (ROOT / "localisation/simp_chinese/TOD_STG_l_simp_chinese.yml").read_text("utf-8-sig")
        names = dict(re.findall(r'(?m)^\s*(\w+):\d*\s*"([^"]+)"', loc))
        for decision, slot, trait in (
            ("STG_bixiadezhanzhengjingjixue", "TOD_economy_minister", "STG_jingwangjingjixue"),
            ("STG_zhongchengdeneige", "TOD_minister_head", "STG_shi_bixia"),
        ):
            with self.subTest(decision=decision):
                reward = one(one(one(decisions, decision), "complete_effect"), "add_ideas")
                minister = one(one(ideas, slot), reward)
                self.assertEqual(one(one(minister, "allowed"), "tag"), "STG")
                self.assertCountEqual(children(one(minister, "traits"), None), [slot, trait])
                one(positions, slot)
                one(traits, trait)
                self.assertEqual(names[reward], "朱镕坤")
                self.assertTrue(names[trait])
                images = [one(s, "texturefile") for s in children(sprites, "spriteType")
                          if one(s, "name") == "GFX_idea_" + reward]
                self.assertEqual(images, ["gfx/STG/ideas/STG_zhu_rongkun.png"])
                self.assertTrue((ROOT / images[0]).is_file())

    def test_hungary_agricultural_modernisation_cost_and_reward(self):
        tree = one(parse_file("common/national_focus/hungary.txt"), "focus_tree")
        focus, = [f for f in children(tree, "focus") if one(f, "id") == "HUN_nongyexiandaihua"]
        reward = one(focus, "completion_reward")
        stockpile = one(reward, "add_equipment_to_stockpile")
        self.assertEqual(one(stockpile, "type"), "motorized_equipment")
        self.assertEqual(one(stockpile, "amount"), "-1500")
        idea = one(reward, "add_ideas")
        self.assertEqual(idea, "HUN_nongyexiandahua")
        self.assertTrue(one(one(idea_group("hungary_ideas"), idea), "modifier"))

    def test_gos_research_requires_its_target_to_exist(self):
        military = one(parse_file("common/decisions/GOS_decisions.txt"), "GOS_decision_l_4_jsjy")
        for suffix, tag in (("ghj", "ROC"), ("xbj", "XBJ"), ("st", "STG")):
            with self.subTest(target=tag):
                decision = one(military, "GOS_decision_zzyj_" + suffix)
                self.assertEqual(one(one(decision, "visible"), "country_exists"), tag)
                self.assertEqual(one(one(decision, "targeted_modifier"), "tag"), tag)

    def test_trade_law_and_xbj_reward_use_exact_idea_keys(self):
        laws = idea_group("_economic", "trade_laws")
        one(laws, "limited_exports")
        for filename in ("GER - deguo.txt", "FIN - fenlan.txt"):
            with self.subTest(country=filename):
                history = parse_file("history/countries/" + filename)
                starting = [idea for block in children(history, "add_ideas")
                            for idea in children(block, None)]
                self.assertEqual([k for k in starting if k.lower() == "limited_exports"],
                                 ["limited_exports"])
        category = one(parse_file("common/decisions/XBJ_decisions.txt"), "XBJ_guangshi_jiaohua")
        reward = one(one(category, "XBJ_guangshi_jiaohua_3"), "complete_effect")
        idea = one(reward, "add_ideas")
        self.assertEqual(idea, "XBJ_Sanhuazhuyi")
        self.assertTrue(one(one(idea_group("XBJ_idea"), idea), "modifier"))

    def test_recruited_leaders_match_governments_and_keep_their_identity(self):
        for filename, leader in (
            ("BOL.txt", "BOL_Enrique_Baldivieso"),
            ("LAN - Lanxang.txt", "LAN_Ratsadanay"),
            ("URG - wulagui.txt", "URG_liqin"),
        ):
            tag = leader[:3]
            with self.subTest(tag=tag):
                history = parse_file("history/countries/" + filename)
                self.assertIn(leader, children(history, "recruit_character"))
                party = one(one(history, "set_politics"), "ruling_party")
                db = one(parse_file(f"common/characters/{tag}.txt"), "characters")
                character = one(db, leader)
                self.assertEqual(one(one(character, "country_leader"), "ideology"), party + "_subtype")
                self.assertEqual(one(character, "name"), leader)
                civilian = one(one(character, "portraits"), "civilian")
                image = one(civilian, "large")
                self.assertEqual(image, f"gfx/leaders/{tag}/{leader}.png")
                self.assertTrue((ROOT / image).is_file())

    def test_roc_defense_cannot_reopen_a_finished_campaign(self):
        decisions = parse_file("common/decisions/ROC.txt")
        for suffix in ("", "_1"):
            name = "ROC_decision_shusifangyu" + suffix
            item, = [v for _, k, v in walk(decisions) if k == name]
            expiry = one(item, "remove_effect")
            self.assertFalse(children(expiry, "set_country_flag"))
            grant = one(expiry, "if")
            self.assertEqual(one(grant, "set_country_flag"), "ROC_decision_fangyu")
            self.assertEqual(one(one(grant, "limit"), "has_dynamic_modifier"),
                             "ROC_dynamic_modifiers_nanguozhengfa")

    def test_mexican_fronts_are_exclusive_and_refund_preparations_after_peace(self):
        decisions = dict(one(parse_file("common/decisions/Mexico_decisions.txt"), "MES_push_fronts"))
        db = parse_file("common/ideas/Mexico_ideas.txt")
        spirits = [entry for ideas in children(db, "ideas")
                   for category in children(ideas, "country") for entry in category]
        self.assertEqual(len(decisions), 4)
        for name, decision in decisions.items():
            target = one(one(decision, "visible"), "country_exists")
            gate = one(decision, "available")
            self.assertEqual(one(gate, "has_war_with"), target)
            conflicts = [v for block in children(gate, "NOT") for v in children(block, "has_decision")]
            self.assertEqual(set(conflicts), set(decisions) - {name})
            payment = one(one(decision, "complete_effect"), "hidden_effect")
            resolution = one(decision, "remove_effect")
            success = one(resolution, "if")
            self.assertEqual(one(one(success, "limit"), "has_war_with"), target)
            bonus = one(success, "add_timed_idea")
            self.assertEqual(one(bonus, "days"), "80")
            idea = one(spirits, one(bonus, "idea"))
            self.assertEqual(one(one(idea, "targeted_modifier"), "tag"), target)
            self.assertEqual(one(one(one(idea, "cancel"), "NOT"), "has_war_with"), target)
            for key in ("add_political_power", "add_command_power"):
                self.assertEqual(one(payment, key), "-25")
                self.assertEqual(one(one(resolution, "else"), key), "25")

    def test_gps_marshal_reward_preserves_the_previous_range_effects(self):
        balance = one(parse_file("common/bop/GPS_bop.txt"), "GPS_power_balance")
        ranges = {one(r, "id"): r for side in children(balance, "side") for r in children(side, "range")}
        previous = one(ranges["GPS_left_high_control_range"], "modifier")
        final = one(ranges["GPS_left_total_control_range"], "on_activate")
        spirit = one(final, "add_ideas")
        self.assertEqual(one(one(idea_group("GPS_idea"), spirit), "modifier"), previous)
        self.assertEqual(one(one(final, "remove_power_balance"), "id"), "GPS_power_balance")
        loc = (ROOT / "localisation/simp_chinese/TOD_GPS_l_simp_chinese.yml").read_text("utf-8-sig")
        for key in (spirit, spirit + "_desc"):
            self.assertRegex(loc, rf'(?m)^{key}:0 "[^"]+"')

    def test_party_support_follows_the_affected_party(self):
        history = parse_file("history/countries/CHL - zhili.txt")
        support = dict(one(history, "set_popularities"))
        self.assertEqual(support[one(one(history, "set_politics"), "ruling_party")], "35")
        self.assertEqual(sum(map(int, support.values())), 100)
        tree = one(parse_file("common/national_focus/AUS_Austria.txt"), "focus_tree")
        focuses = {one(f, "id"): f for f in children(tree, "focus")}
        for focus, party in (("AUS_jidujiao", "conservative_democracy"),
                             ("AUS_laogonghui", "conservative_democracy"),
                             ("AUS_shehuiminzhu", "social_democrat")):
            effect = one(one(focuses[focus], "completion_reward"), "add_popularity")
            self.assertEqual(one(effect, "ideology"), party)
