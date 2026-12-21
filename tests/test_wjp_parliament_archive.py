"""Regression checks for the passed WJP budget archive and party decisions."""

from __future__ import annotations

import unittest
from pathlib import Path

from test_sichuan_red_opportunity import parse_localization
from test_wjp_first_stage import first, read_script
from test_wjp_parliament_legislation import (
    ATTITUDE_NAMES,
    PARTIES,
    LegislativeRuntime,
    MISSION,
    TIMEOUT_VALUE,
)


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_EFFECTS = ROOT / "common/scripted_effects/WJP_scripted_effects.txt"
ARCHIVE_LOCALISATION = ROOT / "common/scripted_localisation/WJP_scripted_localisation.txt"
DECISIONS = ROOT / "common/decisions/WJP.txt"
CATEGORY = ROOT / "common/decisions/categories/WJP_parliament_legislation.txt"
ARCHIVE_LOC_KEYS = {
    "WJP_parliament_history_header",
    "WJP_parliament_history_empty",
    "WJP_parliament_history_bill_title",
    "WJP_parliament_history_year_line",
    "WJP_parliament_history_plan_line",
    "WJP_parliament_history_budget_line",
}
PARTY_IDS = {
    "free_society": "WJP_parliament_improve_free_society",
    "progressive_association": "WJP_parliament_improve_progressive_association",
    "national_renewal_league": "WJP_parliament_improve_national_renewal_league",
    "daido_association": "WJP_parliament_improve_daido_association",
}
PARTY_TITLES_ZH = {
    "WJP_parliament_improve_free_society": "改善同自由社的关系",
    "WJP_parliament_improve_progressive_association": "改善同进步会的关系",
    "WJP_parliament_improve_national_renewal_league": "改善同国民革新同盟的关系",
    "WJP_parliament_improve_daido_association": "改善同大同会的关系",
}
ARCHIVE_VARIABLES = (
    "WJP_parliament_budget_archive_year",
    "WJP_parliament_budget_archive_plan",
    "WJP_parliament_budget_archive_budget",
)


def definitions(path: Path):
    return {name: body for name, body in read_script(path) if isinstance(body, list)}


def defined_texts(path: Path):
    return {
        first(body, "name"): body
        for kind, body in read_script(path)
        if kind == "defined_text"
    }


class WJPParliamentArchiveTests(unittest.TestCase):
    def test_live_pass_archives_the_current_year_and_freezes_the_selected_policy(self):
        runtime = LegislativeRuntime()
        state = runtime.country
        state.flags.update({
            "WJP_parliament_bill_active",
            "WJP_economic_plan_minsei",
            "WJP_parliament_budget_kokumu",
        })
        for name, value in zip(ATTITUDE_NAMES, (1, 1, 0, 0)):
            state.variables[name] = value
        runtime.global_year = 1936

        runtime.execute_effect("WJP_parliament_bill_resolve_timeout_effect")

        self.assertIn("WJP_parliament_bill_passed", state.flags)
        self.assertIn("WJP_parliament_budget_archived", state.flags)
        self.assertEqual(
            tuple(state.variables[name] for name in ARCHIVE_VARIABLES),
            (1936, 1, 2),
        )

        runtime.global_year = 1937
        runtime.execute_effect("WJP_parliament_bill_maintenance_effect")
        runtime.execute_effect("WJP_parliament_budget_archive_passed_effect")
        self.assertEqual(
            tuple(state.variables[name] for name in ARCHIVE_VARIABLES),
            (1936, 1, 2),
            "maintenance and duplicate archive calls must preserve the first snapshot",
        )

    def test_legacy_passed_save_gets_unknown_year_and_current_known_policy_once(self):
        runtime = LegislativeRuntime()
        state = runtime.country
        state.flags.update({
            "WJP_parliament_bill_passed",
            "WJP_economic_plan_kokumu",
            "WJP_parliament_budget_minsei",
        })
        runtime.global_year = 1937

        runtime.execute_effect("WJP_parliament_bill_maintenance_effect")

        self.assertIn("WJP_parliament_budget_archived", state.flags)
        self.assertEqual(
            tuple(state.variables[name] for name in ARCHIVE_VARIABLES),
            (0, 2, 1),
            "legacy saves must not use the year on which they are loaded",
        )
        state.flags.difference_update({"WJP_economic_plan_kokumu", "WJP_parliament_budget_minsei"})
        state.flags.update({"WJP_economic_plan_minsei", "WJP_parliament_budget_kokumu"})
        runtime.global_year = 1940
        runtime.execute_effect("WJP_parliament_bill_maintenance_effect")
        self.assertEqual(
            tuple(state.variables[name] for name in ARCHIVE_VARIABLES),
            (0, 2, 1),
            "migration must not replace the archived year or policy",
        )

    def test_legacy_passed_save_without_known_policy_uses_unknown_values(self):
        runtime = LegislativeRuntime()
        runtime.country.flags.add("WJP_parliament_bill_passed")

        runtime.execute_effect("WJP_parliament_bill_maintenance_effect")

        self.assertIn("WJP_parliament_budget_archived", runtime.country.flags)
        self.assertEqual(
            tuple(runtime.country.variables[name] for name in ARCHIVE_VARIABLES),
            (0, 0, 0),
        )

    def test_pending_and_rejected_bills_never_create_an_archive(self):
        for state_flags in (
            {"WJP_economic_bill_submitted"},
            {"WJP_parliament_bill_rejected", "WJP_economic_bill_submitted"},
        ):
            with self.subTest(state_flags=state_flags):
                runtime = LegislativeRuntime()
                runtime.country.flags.update(state_flags)
                runtime.execute_effect("WJP_parliament_bill_maintenance_effect")
                runtime.execute_effect("WJP_parliament_budget_archive_passed_effect")
                self.assertNotIn("WJP_parliament_budget_archived", runtime.country.flags)
                self.assertTrue(all(name not in runtime.country.variables for name in ARCHIVE_VARIABLES))

    def test_archive_defined_text_covers_unknown_year_and_both_policy_values(self):
        runtime = LegislativeRuntime()
        scripted = defined_texts(ARCHIVE_LOCALISATION)
        expected = {
            "WJP_parliament_archive_year": {0: "WJP_parliament_archive_year_unknown", 1936: "WJP_parliament_archive_year_value"},
            "WJP_parliament_archive_plan": {
                0: "WJP_parliament_archive_unknown",
                1: "WJP_parliament_archive_plan_minsei",
                2: "WJP_parliament_archive_plan_kokumu",
            },
            "WJP_parliament_archive_budget": {
                0: "WJP_parliament_archive_unknown",
                1: "WJP_parliament_archive_budget_minsei",
                2: "WJP_parliament_archive_budget_kokumu",
            },
        }
        for name, values in expected.items():
            definition = scripted[name]
            for value, key in values.items():
                variable = ARCHIVE_VARIABLES[
                    {"year": 0, "plan": 1, "budget": 2}[name.rsplit("_", 1)[-1]]
                ]
                runtime.country.variables[variable] = value
                branch = next(
                    body for kind, body in definition
                    if kind == "text" and runtime.condition(first(body, "trigger", []))
                )
                self.assertEqual(first(branch, "localization_key"), key, (name, value))

    def test_archive_locales_are_bilingual_complete_and_self_contained(self):
        expected_calls = {
            "WJP_parliament_history_year_line": "[WJP_parliament_archive_year]",
            "WJP_parliament_history_plan_line": "[WJP_parliament_archive_plan]",
            "WJP_parliament_history_budget_line": "[WJP_parliament_archive_budget]",
        }
        for language in ("simp_chinese", "english"):
            with self.subTest(language=language):
                path = ROOT / f"localisation/{language}/TOD_WJP_l_{language}.yml"
                data = path.read_bytes()
                self.assertTrue(data.startswith(b"\xef\xbb\xbf"), "HOI4 localization needs a UTF-8 BOM")
                if language == "english":
                    data = data.replace(b"l_english:", b"l_simp_chinese:", 1)
                entries, duplicates = parse_localization(data)
                self.assertEqual(duplicates, [])
                self.assertLessEqual(ARCHIVE_LOC_KEYS, entries.keys())
                for key, value in expected_calls.items():
                    self.assertIn(value, entries[key])
                self.assertIn("WJP_parliament_archive_year_unknown", entries)
                self.assertIn("WJP_parliament_archive_year_value", entries)
                self.assertIn("WJP_parliament_archive_plan_minsei", entries)
                self.assertIn("WJP_parliament_archive_plan_kokumu", entries)
                self.assertIn("WJP_parliament_archive_budget_minsei", entries)
                self.assertIn("WJP_parliament_archive_budget_kokumu", entries)
                self.assertIn("WJP_parliament_archive_unknown", entries)

    def test_relationship_category_and_decisions_wait_for_economic_agenda(self):
        runtime = LegislativeRuntime()
        state = runtime.country
        category = definitions(CATEGORY)["WJP_parliament_legislation_category"]
        self.assertFalse(runtime.condition(first(category, "visible")))
        state.flags.add("WJP_parliament_attitudes_initialized")
        self.assertFalse(runtime.condition(first(category, "visible")))

        decisions = definitions(DECISIONS)["WJP_parliament_legislation_category"]
        self.assertEqual(
            {name for name, _body in decisions},
            {"WJP_parliament_bill_deliberation", *PARTY_IDS.values()},
        )
        party_decisions = dict(decisions)
        for decision_id in PARTY_IDS.values():
            self.assertFalse(runtime.condition(first(party_decisions[decision_id], "visible")))

        runtime.execute_effect("WJP_economic_chain_start_effect")
        self.assertIn("WJP_economic_chain_started", state.flags)
        self.assertTrue(runtime.condition(first(category, "visible")))
        for decision_id in PARTY_IDS.values():
            self.assertTrue(runtime.condition(first(party_decisions[decision_id], "visible")))
        self.assertNotIn("WJP_parliament_bill_active", state.flags)

    def test_relationship_decisions_have_the_requested_cost_cooldown_and_cap_guard(self):
        decision_group = definitions(DECISIONS)["WJP_parliament_legislation_category"]
        decisions = dict(decision_group)
        self.assertEqual(set(PARTY_IDS.values()), set(decisions) - {"WJP_parliament_bill_deliberation"})

        for party, decision_id in PARTY_IDS.items():
            runtime = LegislativeRuntime()
            decision = decisions[decision_id]
            with self.subTest(party=party):
                self.assertEqual(first(decision, "cost"), "25")
                self.assertEqual(first(decision, "days_re_enable"), "15")
                self.assertEqual(first(decision, "fire_only_once"), "no")
                self.assertEqual(first(first(decision, "ai_will_do"), "factor"), "0")
                available = first(decision, "available")
                self.assertEqual({key for key, _value in available}, {"custom_trigger_tooltip"})
                tooltip_block = first(available, "custom_trigger_tooltip")
                tooltip_key = first(tooltip_block, "tooltip")
                self.assertEqual(tooltip_key, f"{decision_id}_available_tt")
                hidden_trigger = first(tooltip_block, "hidden_trigger")
                self.assertEqual({key for key, _value in tooltip_block}, {"tooltip", "hidden_trigger"})
                self.assertIn("WJP_parliament_attitudes_initialized", str(hidden_trigger))
                self.assertIn("WJP_economic_chain_started", str(hidden_trigger))
                self.assertIn(f"WJP_parliament_{party}_attitude", str(hidden_trigger))
                self.assertFalse(runtime.condition(hidden_trigger), "uninitialized attitudes must disable the decision")
                runtime.country.flags.add("WJP_parliament_attitudes_initialized")
                runtime.country.variables[f"WJP_parliament_{party}_attitude"] = 0
                self.assertFalse(
                    runtime.condition(hidden_trigger),
                    "initialized attitudes must not enable the decision before the economic agenda",
                )
                runtime.execute_effect("WJP_economic_chain_start_effect")
                self.assertTrue(runtime.condition(hidden_trigger), "starting the economic agenda enables the decision")
                for attitude in range(-2, 3):
                    runtime.country.variables[f"WJP_parliament_{party}_attitude"] = attitude
                    self.assertEqual(
                        runtime.condition(hidden_trigger),
                        attitude < 2,
                        (party, attitude),
                    )

    def test_relationship_decisions_improve_only_their_party_with_bounded_refresh(self):
        decision_group = dict(definitions(DECISIONS)["WJP_parliament_legislation_category"])
        for party, decision_id in PARTY_IDS.items():
            for attitude in range(-2, 3):
                with self.subTest(party=party, attitude=attitude):
                    runtime = LegislativeRuntime()
                    state = runtime.country
                    state.flags.add("WJP_parliament_attitudes_initialized")
                    state.flags.update({
                        "WJP_economic_chain_started",
                        "WJP_parliament_bill_active",
                        "WJP_economic_bill_submitted",
                    })
                    state.active_missions.add(MISSION)
                    state.variables[TIMEOUT_VALUE] = 15
                    state.variables["WJP_parliament_free_society_seats"] = 124
                    state.variables["WJP_parliament_progressive_association_seats"] = 64
                    state.variables["WJP_parliament_national_renewal_league_seats"] = 23
                    state.variables["WJP_parliament_daido_association_seats"] = 16
                    original = {name: 0 for name in ATTITUDE_NAMES}
                    original[f"WJP_parliament_{party}_attitude"] = attitude
                    state.variables.update(original)
                    runtime.execute_effect("WJP_parliament_attitudes_refresh_effect")

                    runtime.execute_entries(first(decision_group[decision_id], "complete_effect"))

                    self.assertEqual(
                        state.variables[f"WJP_parliament_{party}_attitude"],
                        min(2, attitude + 1),
                    )
                    for other in PARTIES:
                        if other != party:
                            self.assertEqual(state.variables[f"WJP_parliament_{other}_attitude"], 0)
                    self.assertEqual(state.variables["WJP_parliament_supporting_parties"], int(min(2, attitude + 1) >= 1))
                    self.assertEqual(state.variables["WJP_parliament_extreme_opponents"], int(min(2, attitude + 1) <= -2))
                    self.assertEqual(state.variables[TIMEOUT_VALUE], 15)
                    self.assertIn(MISSION, state.active_missions)
                    self.assertEqual(
                        [state.variables[f"WJP_parliament_{name}_seats"] for name in PARTIES],
                        [124, 64, 23, 16],
                    )
                    self.assertNotIn("WJP_parliament_bill_resolved", state.flags)

    def test_decision_copy_and_category_name_are_localized_without_exposing_script_symbols(self):
        decision_group = dict(definitions(DECISIONS)["WJP_parliament_legislation_category"])
        for language in ("simp_chinese", "english"):
            with self.subTest(language=language):
                path = ROOT / f"localisation/{language}/TOD_WJP_l_{language}.yml"
                data = path.read_bytes()
                if language == "english":
                    data = data.replace(b"l_english:", b"l_simp_chinese:", 1)
                entries, duplicates = parse_localization(data)
                self.assertEqual(duplicates, [])
                self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))
                self.assertIn("WJP_parliament_legislation_category", entries)
                if language == "simp_chinese":
                    self.assertEqual(entries["WJP_parliament_legislation_category"], "联盟议会法案通过问题")
                for party, decision_id in PARTY_IDS.items():
                    title = decision_id
                    complete = first(decision_group[decision_id], "complete_effect")
                    tooltip = first(complete, "custom_effect_tooltip")
                    availability = first(decision_group[decision_id], "available")
                    availability_tooltip = first(first(availability, "custom_trigger_tooltip"), "tooltip")
                    hidden = first(complete, "hidden_effect")
                    self.assertIn(tooltip, entries)
                    self.assertIn(availability_tooltip, entries)
                    self.assertNotIn("WJP_parliament_", entries[title])
                    self.assertNotIn("WJP_parliament_", entries[tooltip])
                    self.assertNotIn("WJP_parliament_", entries[availability_tooltip])
                    self.assertIn("WJP_parliament_attitude_" + party, entries[f"{decision_id}_desc"])
                    if language == "simp_chinese":
                        self.assertEqual(entries[title], PARTY_TITLES_ZH[decision_id])
                    self.assertEqual(
                        {key for key, _value in complete},
                        {"custom_effect_tooltip", "hidden_effect"},
                    )
                    guarded_effect = first(hidden, "if")
                    guard = first(guarded_effect, "limit")
                    self.assertIn(("has_country_flag", "WJP_parliament_attitudes_initialized"), guard)
                    self.assertIn(("has_country_flag", "WJP_economic_chain_started"), guard)
                    self.assertEqual(
                        first(first(guard, "check_variable"), "compare"),
                        "less_than",
                    )
                    self.assertIn(
                        ("var", f"WJP_parliament_{party}_attitude"),
                        first(guard, "check_variable"),
                    )
                    self.assertEqual(
                        first(first(guarded_effect, "add_to_variable"), "var"),
                        f"WJP_parliament_{party}_attitude",
                    )
                    self.assertIn(("WJP_parliament_attitudes_refresh_effect", "yes"), guarded_effect)
                    self.assertNotIn("WJP_parliament_", entries[f"{decision_id}_desc"].replace(
                        f"[WJP_parliament_attitude_{party}]", ""
                    ))


if __name__ == "__main__":
    unittest.main()
