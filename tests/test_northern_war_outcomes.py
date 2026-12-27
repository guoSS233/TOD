"""Exercise the conditions actually used by the Nordic and Eastern Wall scripts."""

import unittest

from test_ming_inheritance import children, event, one, parse_file, walk


TRIGGERS = dict(parse_file("common/scripted_triggers/TOD_northern_war.txt"))
ACTIONS = one(parse_file("common/on_actions/TOD_northern_war.txt"), "on_actions")
WINTER = "TOD_RUS_winter_war_started"
DONE = "TOD_RUS_northern_settlement_completed"
VICTOR = "TOD_nordic_unification_winner"


def rus(n):
    return event("events/Russia.txt", "TODRussia." + str(n))


def trigger(n):
    return one(rus(n), "trigger")


def matches(block, scope, facts, group="AND"):
    """Evaluate the small, side-effect-free subset used here. Fail on unknown conditions."""
    def check(key, value):
        if key in ("AND", "OR", "NOT"):
            return matches(value, scope, facts, key)
        if key in TRIGGERS:
            return matches(TRIGGERS[key], scope, facts) == (value == "yes")
        if key == "FROM":
            return matches(value, facts["winner"], facts)
        if key in ("FIN", "SWE", "NOR", "RUS", "CAU", "HUN") or key.isdigit():
            return matches(value, key, facts)
        if key == "any_state":
            return any(matches(value, state, facts) for state in facts["owners"])
        if key in ("owner", "controller"):
            return matches(value, facts[key + "s"][scope], facts)
        if key in ("is_owned_by", "is_controlled_by"):
            return facts["owners" if key == "is_owned_by" else "controllers"][scope] == value
        if key == "is_core_of":
            return scope in facts.get("cores", {}).get(value, ())
        if key == "tag":
            return scope == value
        if key == "has_country_flag":
            return value in facts.get(scope, ())
        if key == "has_global_flag":
            return value in facts.get("global", ())
        if key == "country_exists":
            return value in facts.get("alive", ())
        if key in ("has_war_with", "is_in_faction_with"):
            return {scope, value} in facts.get(key, ())
        if key in ("has_capitulated", "is_subject"):
            return (scope in facts.get(key, ())) == (value == "yes")
        if key in ("is_puppet_of", "is_subject_of"):
            return facts.get("masters", {}).get(scope) == value
        raise AssertionError((scope, key, value))

    values = [check(key, value) for key, value in block]
    if group == "OR":
        return any(values)
    if group == "NOT":
        return not any(values)
    return all(values)


class NorthernWarOutcomes(unittest.TestCase):
    def test_capitulation_is_credited_only_to_the_actual_opponent(self):
        settle = one(one(one(ACTIONS, "on_capitulation"), "effect"), "if")
        limit = one(settle, "limit")
        award = one(settle, "FROM")
        self.assertEqual(one(award, "set_country_flag"), VICTOR)
        for loser, victor, number in (("FIN", "SWE", 3), ("SWE", "FIN", 2)):
            self.assertTrue(matches(limit, loser, {"winner": victor}))
            for override in ({"winner": "RUS"}, {"winner": "GER"}, {"RUS": {WINTER}},
                             {"has_war_with": [{victor, "RUS"}]},
                             {"global": {one(settle, "set_global_flag")}}):
                self.assertFalse(matches(limit, loser, {"winner": victor, **override}))
            key = "Finland." + str(number)
            branch = "if" if matches(one(one(award, "if"), "limit"), victor, {}) else "else"
            self.assertEqual(one(one(one(award, branch), "country_event"), "id"), key)
            victory = event("events/FIN.txt", key)
            self.assertEqual(one(victory, "is_triggered_only"), "yes")
            self.assertFalse(matches(one(victory, "trigger"), victor, {}))
            self.assertTrue(matches(one(victory, "trigger"), victor, {victor: {VICTOR}}))

    def test_old_offensive_is_cleaned_on_peace_intervention_and_capitulation(self):
        entry = event("events/FIN.txt", "Finland.4")
        self.assertNotIn(("fire_only_once", "yes"), entry)  # A tied comparison may retry.
        self.assertIn(("TOD_nordic_offensive_active", "yes"), one(entry, "trigger"))
        for branch in ("if", "else_if"):
            self.assertEqual(one(one(one(entry, "option"), branch), "set_global_flag"),
                             "TOD_nordic_offensive_launched")
        war = {"alive": {"FIN", "SWE"}, "has_war_with": [{"FIN", "SWE"}]}
        active = TRIGGERS["TOD_nordic_offensive_active"]
        self.assertTrue(matches(active, "FIN", war))
        for change in ({"RUS": {WINTER}}, {"has_capitulated": {"FIN"}},
                       {"has_war_with": []}, {"alive": {"SWE"}}):
            self.assertFalse(matches(active, "FIN", {**war, **change}))
        for tag in ("FIN", "SWE"):
            daily = one(one(one(ACTIONS, "on_daily_" + tag), "effect"), "if")
            idea = tag + "_nordic_unification_offensive"
            self.assertIn(("TOD_nordic_offensive_active", "no"), one(daily, "limit"))
            self.assertEqual(one(daily, "remove_ideas"), idea)
            for n in (5, 13):
                self.assertIn(idea, [v for _, k, v in walk(rus(n)) if k == "remove_ideas"])

    def test_swedish_victory_wins_over_a_remaining_finnish_core(self):
        option = one(rus(5), "option")
        facts = {"alive": {"FIN", "SWE"}, "SWE": {VICTOR}, "cores": {"FIN": {"111", "146"}},
                 "owners": {"111": "SWE", "146": "FIN"}}
        targets = [one(b, "set_country_flag") for b in children(option, "else_if")
                   if matches(one(b, "limit"), "RUS", facts)]
        self.assertEqual(targets, ["TOD_RUS_northern_finished_winner_SWE"])

    def test_swedish_phase_and_early_settlement_cannot_race(self):
        facts = {"RUS": {WINTER}, "alive": {"SWE", "RUS"}, "cores": {"FIN": {"111"}},
                 "owners": {"111": "RUS"}}
        def eligible(**overrides):
            return tuple(matches(trigger(n), "RUS", {**facts, **overrides}) for n in (11, 14))
        self.assertEqual(eligible(), (True, False))
        self.assertEqual(eligible(alive={"FIN", "SWE", "RUS"}, masters={"FIN": "RUS"},
                                  owners={"111": "FIN"}), (True, False))
        self.assertEqual(eligible(alive={"RUS", "FIN", "SWE"}), (False, True))
        self.assertEqual(eligible(RUS={WINTER, "TOD_RUS_northern_phase_two_started"}), (False, True))
        self.assertEqual(eligible(RUS={WINTER, DONE}), (False, False))
        self.assertEqual(eligible(has_war_with=[{"RUS", "FIN"}]), (False, False))
        self.assertIn(("days", (">", "365")), one(trigger(13), "has_country_flag"))
        for n in (6, 7):
            self.assertIn(("has_country_flag", DONE), trigger(n))

    def test_limited_peace_respects_prewar_and_third_party_ownership(self):
        peace = one(rus(13), "option")
        russian = one(children(peace, "if")[0], "limit")
        nordic = one(peace, "else_if")
        facts = {"owners": {"111": "RUS", "146": "RUS", "195": "RUS", "213": "RUS", "216": "GER"},
                 "controllers": {"111": "RUS", "195": "SWE"}, "has_war_with": [{"RUS", "SWE"}]}
        self.assertFalse(matches(russian, "RUS", facts))
        self.assertTrue(matches(one(nordic, "limit"), "RUS", facts))
        grants = children(one(nordic, "event_target:TOD_RUS_nordic_winter_war_winner"), "if")
        self.assertEqual([one(b, "transfer_state") for b in grants
                          if matches(one(b, "limit"), "SWE", facts)], ["213"])
        facts["owners"].update({"111": "SWE", "146": "GER"})
        self.assertFalse(matches(russian, "RUS", facts))
        facts["owners"]["146"] = "SWE"
        self.assertTrue(matches(russian, "RUS", facts))
        facts["has_war_with"] = []
        self.assertFalse(matches(one(nordic, "limit"), "RUS", facts))

    def test_nordic_subjects_cannot_intervene_for_the_eastern_wall(self):
        for b in children(one(rus(15), "option"), "if"):
            limit = one(b, "limit")
            tag = one(limit, "country_exists")
            facts = {"alive": {tag}}
            self.assertTrue(matches(limit, "RUS", facts))
            self.assertFalse(matches(limit, "RUS", {**facts, "is_subject": {tag}}))
            self.assertFalse(matches(limit, "RUS", {**facts, "is_in_faction_with": [{tag, "RUS"}]}))

    def test_east_wall_requires_a_third_breakthrough_even_if_caucasus_is_neutral(self):
        limit = one(event("events/Hungary.txt", "TODhungary.36"), "trigger")
        facts = {"owners": {"217": "CAU"}, "has_war_with": [{"HUN", "RUS"}],
                 "controllers": {"195": "HUN", "252": "HUN", "217": "CAU", "239": "RUS"}}
        self.assertFalse(matches(limit, "HUN", facts))
        facts["controllers"]["239"] = "HUN"
        self.assertTrue(matches(limit, "HUN", facts))
        self.assertFalse(matches(limit, "HUN", {**facts, "is_subject": {"CAU"}}))
        self.assertFalse(matches(limit, "HUN", {**facts, "is_in_faction_with": [{"RUS", "CAU"}]}))
        facts["controllers"].update({"217": "HUN", "239": "RUS"})
        self.assertTrue(matches(limit, "HUN", facts))


if __name__ == "__main__":
    unittest.main()
