"""Runtime checks for WJP parliament attitudes and the native bill deadline."""

from __future__ import annotations

import itertools
import unittest
from pathlib import Path

from test_sichuan_red_opportunity import parse_localization
from test_wjp_first_stage import Runtime, blocks, first, read_script


ROOT = Path(__file__).resolve().parents[1]
EFFECTS = ROOT / "common/scripted_effects/WJP_scripted_effects.txt"
TRIGGERS = ROOT / "common/scripted_triggers/WJP_parliament_legislation.txt"
DECISIONS = ROOT / "common/decisions/WJP.txt"
CATEGORY = ROOT / "common/decisions/categories/WJP_parliament_legislation.txt"
EVENTS = ROOT / "events/WJP_parliament_legislation.txt"
GUI = ROOT / "common/scripted_guis/WJP_alliance_parliament.txt"
SCRIPTED_LOCALISATION = ROOT / "common/scripted_localisation/WJP_scripted_localisation.txt"
PARTIES = (
    "free_society",
    "progressive_association",
    "national_renewal_league",
    "daido_association",
)
ATTITUDE_NAMES = tuple(f"WJP_parliament_{party}_attitude" for party in PARTIES)
MISSION = "WJP_parliament_bill_deliberation"
TIMEOUT_VALUE = f"days_mission_timeout@{MISSION}"


def read_tree(path: Path):
    return read_script(path)


class LegislativeRuntime(Runtime):
    """Run the production scripted effects with the existing strict interpreter."""

    def __init__(self):
        super().__init__()
        self.triggers = {}
        self.mission = None
        for path in (EFFECTS,):
            if path.exists():
                for name, body in read_tree(path):
                    if isinstance(body, list):
                        self.effects[name] = body
        if TRIGGERS.exists():
            self.triggers = {
                name: body for name, body in read_tree(TRIGGERS)
                if isinstance(body, list)
            }
        if EVENTS.exists():
            for name, body in read_tree(EVENTS):
                if name == "country_event" and isinstance(body, list):
                    self.events[first(body, "id")] = body
        if CATEGORY.exists():
            self.category = next(
                body for name, body in read_tree(CATEGORY)
                if name == "WJP_parliament_legislation_category"
            )
        if DECISIONS.exists():
            definitions = next(
                body for name, body in read_tree(DECISIONS)
                if name == "WJP_parliament_legislation_category"
            )
            self.mission = next(
                body for name, body in definitions
                if name == MISSION
            )

    def condition(self, entries):
        for key, value in entries:
            if key in self.triggers:
                result = self.condition(self.triggers[key])
            else:
                result = super().condition([(key, value)])
            if not result:
                return False
        return True

    def initialize_active_mission_clock(self):
        if MISSION in self.country.active_missions and TIMEOUT_VALUE not in self.country.variables:
            self.country.variables[TIMEOUT_VALUE] = float(first(self.mission, "days_mission_timeout"))

    def execute_effect(self, name):
        if (
            name in ("WJP_parliament_begin_deliberation_effect", "WJP_parliament_bill_maintenance_effect")
            and MISSION not in self.country.active_missions
            and TIMEOUT_VALUE not in self.country.variables
            and "WJP_economic_bill_submitted" in self.country.flags
            and "WJP_parliament_bill_resolved" not in self.country.flags
        ):
            self.country.variables[TIMEOUT_VALUE] = float(first(self.mission, "days_mission_timeout"))
        super().execute_effect(name)
        self.initialize_active_mission_clock()

    def maintenance(self):
        self.execute_effect("WJP_parliament_bill_maintenance_effect")
        self.initialize_active_mission_clock()

    def tick_day(self):
        if MISSION not in self.country.active_missions:
            return
        self.initialize_active_mission_clock()
        remaining = self.country.variables[TIMEOUT_VALUE] - 1
        self.country.variables[TIMEOUT_VALUE] = remaining
        if remaining > 0:
            return
        self.country.active_missions.remove(MISSION)
        self.country.variables[TIMEOUT_VALUE] = 0
        timeout = first(self.mission, "timeout_effect")
        self.execute_entries(timeout)


class WJPParliamentLegislationTests(unittest.TestCase):
    def test_inclusive_checks_use_native_structured_comparison_syntax(self):
        for path in (EFFECTS, TRIGGERS, ROOT / "common/scripted_localisation/WJP_scripted_localisation.txt"):
            with self.subTest(path=path):
                self.assertNotRegex(path.read_text(encoding="utf-8-sig"), r">=|<=")

    def test_submit_availability_trigger_is_shared_and_authoritative(self):
        runtime = LegislativeRuntime()
        self.assertIn("WJP_parliament_bill_can_submit", runtime.triggers)

        state = runtime.country
        state.flags.update({"WJP_economy_plan_selected", "WJP_economy_budget_selected"})
        self.assertTrue(runtime.condition([("WJP_parliament_bill_can_submit", "yes")]))
        for blocked_flag in (
            "WJP_economic_bill_submitted",
            "WJP_parliament_bill_resolved",
            "WJP_parliament_bill_active",
        ):
            with self.subTest(blocked_flag=blocked_flag):
                state.flags.add(blocked_flag)
                self.assertFalse(runtime.condition([("WJP_parliament_bill_can_submit", "yes")]))
                state.flags.remove(blocked_flag)

        state.flags.remove("WJP_economy_budget_selected")
        self.assertFalse(runtime.condition([("WJP_parliament_bill_can_submit", "yes")]))

    def test_submit_button_and_label_visibility_share_the_ready_guard(self):
        scripted_gui = first(read_tree(GUI), "scripted_gui")
        page = first(scripted_gui, "WJP_alliance_parliament_page")
        triggers = dict(first(page, "triggers"))
        expected = [("WJP_parliament_bill_can_submit", "yes")]
        for name in (
            "WJP_parliament_submit_button_visible",
            "WJP_parliament_submit_label_visible",
            "WJP_parliament_submit_button_click_enabled",
        ):
            with self.subTest(trigger=name):
                self.assertEqual(triggers[name], expected)
        status_hidden_when_ready = [("NOT", expected)]
        self.assertEqual(triggers["WJP_parliament_action_status_label_visible"], status_hidden_when_ready)

        runtime = LegislativeRuntime()
        state = runtime.country
        state.flags.update({"WJP_economy_plan_selected", "WJP_economy_budget_selected"})
        self.assertTrue(runtime.condition(triggers["WJP_parliament_submit_button_visible"]))
        self.assertTrue(runtime.condition(triggers["WJP_parliament_submit_label_visible"]))
        self.assertFalse(runtime.condition(triggers["WJP_parliament_action_status_label_visible"]))
        state.flags.update({"WJP_economic_bill_submitted", "WJP_parliament_bill_active"})
        self.assertFalse(runtime.condition(triggers["WJP_parliament_submit_button_visible"]))
        self.assertFalse(runtime.condition(triggers["WJP_parliament_submit_label_visible"]))
        self.assertTrue(runtime.condition(triggers["WJP_parliament_action_status_label_visible"]))

    def test_action_status_guides_each_preparation_step_and_terminal_state(self):
        definitions = read_tree(SCRIPTED_LOCALISATION)
        definition = next(
            value for kind, value in definitions
            if kind == "defined_text" and first(value, "name") == "WJP_parliament_action_status"
        )

        cases = (
            (set(), "WJP_parliament_action_focus_required"),
            ({"WJP_economic_chain_started"}, "WJP_parliament_action_report_required"),
            ({"WJP_economic_chain_started", "WJP_economy_report_advanced"}, "WJP_parliament_action_plan_required"),
            ({"WJP_economy_plan_selected"}, "WJP_parliament_action_riot_required"),
            ({"WJP_economy_plan_selected", "WJP_economy_riot_applied"}, "WJP_parliament_action_budget_required"),
            ({"WJP_economy_plan_selected", "WJP_economy_budget_selected"}, "WJP_parliament_action_ready"),
            ({"WJP_economic_bill_submitted"}, "WJP_parliament_action_pending"),
            ({"WJP_economic_bill_submitted", "WJP_parliament_bill_active"}, "WJP_parliament_action_active"),
            ({"WJP_parliament_bill_passed"}, "WJP_parliament_action_passed"),
            ({"WJP_parliament_bill_rejected"}, "WJP_parliament_action_rejected"),
            ({"WJP_parliament_bill_resolved"}, "WJP_parliament_action_review_ended"),
        )
        for flags, expected_key in cases:
            with self.subTest(flags=flags):
                runtime = LegislativeRuntime()
                runtime.country.flags.update(flags)
                actual_key = next(
                    first(branch, "localization_key")
                    for kind, branch in definition
                    if kind == "text" and runtime.condition(first(branch, "trigger"))
                )
                self.assertEqual(actual_key, expected_key)

    def test_active_fifteen_day_review_keeps_waiting_without_resubmission(self):
        runtime = LegislativeRuntime()
        state = runtime.country
        state.flags.update({
            "WJP_economic_bill_submitted",
            "WJP_parliament_attitudes_initialized",
            "WJP_parliament_deliberation_started",
            "WJP_parliament_bill_active",
        })
        state.active_missions.add(MISSION)
        state.variables[TIMEOUT_VALUE] = 15

        scripted = read_tree(SCRIPTED_LOCALISATION)
        definition = next(
            value for kind, value in scripted
            if kind == "defined_text" and first(value, "name") == "WJP_parliament_action_status"
        )
        active_key = next(
            first(branch, "localization_key")
            for kind, branch in definition
            if kind == "text" and runtime.condition(first(branch, "trigger"))
        )
        self.assertEqual(active_key, "WJP_parliament_action_active")
        self.assertFalse(runtime.condition([("WJP_parliament_bill_can_submit", "yes")]))

        runtime.maintenance()
        self.assertEqual(state.variables[TIMEOUT_VALUE], 15)
        self.assertIn(MISSION, state.active_missions)
        snapshot = (set(state.flags), set(state.active_missions), dict(state.variables), list(state.queue))
        runtime.execute_effect("WJP_economy_submit_bill_effect")
        self.assertEqual((set(state.flags), set(state.active_missions), dict(state.variables), list(state.queue)), snapshot)

    def test_manual_submit_starts_review_once_and_makes_queued_popup_stale(self):
        runtime = LegislativeRuntime()
        state = runtime.country
        state.flags.update({"WJP_economy_plan_selected", "WJP_economy_budget_selected"})

        runtime.execute_effect("WJP_economy_submit_bill_effect")

        self.assertIn("WJP_economic_bill_submitted", state.flags)
        self.assertIn("WJP_economy_submission_started", state.flags)
        self.assertIn("WJP_parliament_deliberation_started", state.flags)
        self.assertIn(MISSION, state.active_missions)
        self.assertEqual(state.variables[TIMEOUT_VALUE], 50)
        self.assertEqual(state.queue, [("WJP_parliament.1", 12), ("WJP_parliament.2", 30)])
        popup = runtime.events["WJP_economy.5"]
        self.assertFalse(runtime.condition(blocks(popup, "trigger")[0]))

        snapshot = (set(state.flags), set(state.active_missions), dict(state.variables), list(state.queue))
        runtime.execute_effect("WJP_economy_submit_bill_effect")
        self.assertEqual((set(state.flags), set(state.active_missions), dict(state.variables), list(state.queue)), snapshot)

    def test_submit_helper_requires_prerequisites_and_rejects_terminal_bills(self):
        runtime = LegislativeRuntime()
        runtime.execute_effect("WJP_economy_submit_bill_effect")
        self.assertNotIn("WJP_economic_bill_submitted", runtime.country.flags)
        self.assertNotIn(MISSION, runtime.country.active_missions)

        for outcome in ("WJP_parliament_bill_passed", "WJP_parliament_bill_rejected"):
            with self.subTest(outcome=outcome):
                runtime = LegislativeRuntime()
                state = runtime.country
                state.flags.update({
                    "WJP_economy_plan_selected",
                    "WJP_economy_budget_selected",
                    "WJP_economic_bill_submitted",
                    "WJP_parliament_bill_resolved",
                    outcome,
                })
                runtime.execute_effect("WJP_economy_submit_bill_effect")
                self.assertNotIn(MISSION, state.active_missions)
                self.assertEqual(state.queue, [])

    def test_pass_trigger_matches_all_625_attitude_tuples(self):
        runtime = LegislativeRuntime()
        self.assertIn("WJP_parliament_bill_can_pass", runtime.triggers)
        passing = 0
        for attitudes in itertools.product(range(-2, 3), repeat=4):
            with self.subTest(attitudes=attitudes):
                for name, value in zip(ATTITUDE_NAMES, attitudes):
                    runtime.country.variables[name] = value
                expected = sum(value >= 1 for value in attitudes) >= 2 and -2 not in attitudes
                actual = runtime.condition([("WJP_parliament_bill_can_pass", "yes")])
                self.assertEqual(actual, expected)
                passing += actual
        self.assertEqual(passing, 176)

    def test_initial_attitudes_are_exact_and_refresh_clamps_live_counters(self):
        runtime = LegislativeRuntime()
        runtime.execute_effect("WJP_parliament_attitudes_initialize_effect")
        state = runtime.country
        self.assertEqual([state.variables[name] for name in ATTITUDE_NAMES], [2, -2, -1, 0])
        self.assertIn("WJP_parliament_attitudes_initialized", state.flags)

        state.variables[ATTITUDE_NAMES[0]] = 8
        state.variables[ATTITUDE_NAMES[1]] = -8
        state.variables[ATTITUDE_NAMES[2]] = 1
        state.variables[ATTITUDE_NAMES[3]] = -2
        runtime.execute_effect("WJP_parliament_attitudes_refresh_effect")
        self.assertEqual([state.variables[name] for name in ATTITUDE_NAMES], [2, -2, 1, -2])
        self.assertEqual(state.variables["WJP_parliament_supporting_parties"], 2)
        self.assertEqual(state.variables["WJP_parliament_extreme_opponents"], 2)

        state.variables[ATTITUDE_NAMES[0]] = -1
        runtime.execute_effect("WJP_parliament_attitudes_initialize_effect")
        self.assertEqual(state.variables[ATTITUDE_NAMES[0]], -1, "seeding must not overwrite saved attitudes")

    def test_bill_waits_for_native_day_50_even_when_conditions_are_met_early(self):
        runtime = LegislativeRuntime()
        state = runtime.country
        state.flags.add("WJP_economic_bill_submitted")
        runtime.execute_effect("WJP_parliament_begin_deliberation_effect")
        self.assertIn(MISSION, state.active_missions)
        self.assertEqual(float(first(runtime.mission, "days_mission_timeout")), 50)
        self.assertEqual(state.variables["WJP_parliament_review_days"], 50)

        for name, value in zip(ATTITUDE_NAMES, (1, 1, 0, 0)):
            state.variables[name] = value
        runtime.execute_effect("WJP_parliament_attitudes_refresh_effect")
        self.assertTrue(runtime.condition([("WJP_parliament_bill_can_pass", "yes")]))
        for _ in range(49):
            runtime.tick_day()
        runtime.maintenance()
        self.assertIn(MISSION, state.active_missions)
        self.assertNotIn("WJP_parliament_bill_resolved", state.flags)
        self.assertEqual(state.variables["WJP_parliament_review_days"], 1)

        runtime.tick_day()
        self.assertNotIn(MISSION, state.active_missions)
        self.assertIn("WJP_parliament_bill_passed", state.flags)
        self.assertNotIn("WJP_parliament_bill_rejected", state.flags)

    def test_pending_save_migration_starts_one_fresh_term_and_active_term_keeps_deadline(self):
        pending = LegislativeRuntime()
        pending.country.flags.add("WJP_economic_bill_submitted")
        pending.maintenance()
        self.assertIn(MISSION, pending.country.active_missions)
        self.assertEqual(pending.country.variables[TIMEOUT_VALUE], 50)
        pending.maintenance()
        self.assertEqual(pending.country.variables[TIMEOUT_VALUE], 50)
        self.assertEqual(pending.country.variables["WJP_parliament_review_days"], 50)
        self.assertEqual([event for event, _days in pending.country.queue], ["WJP_parliament.1", "WJP_parliament.2"])

        active = LegislativeRuntime()
        active.country.flags.update({
            "WJP_economic_bill_submitted",
            "WJP_parliament_deliberation_started",
            "WJP_parliament_bill_active",
            "WJP_parliament_deliberation_events_queued",
        })
        active.country.active_missions.add(MISSION)
        active.country.variables[TIMEOUT_VALUE] = 23
        active.maintenance()
        active.maintenance()
        self.assertIn(MISSION, active.country.active_missions)
        self.assertEqual(active.country.variables[TIMEOUT_VALUE], 23)
        self.assertEqual(active.country.variables["WJP_parliament_review_days"], 23)
        self.assertEqual(active.country.queue, [])

    def test_native_mission_is_hidden_from_selection_and_times_out_only_once(self):
        mission = LegislativeRuntime().mission
        self.assertEqual(first(mission, "days_mission_timeout"), "50")
        self.assertEqual(first(mission, "activation"), [("always", "no")])
        unavailable = first(first(mission, "available"), "custom_trigger_tooltip")
        self.assertEqual(first(unavailable, "tooltip"), "WJP_parliament_bill_deliberation_unavailable_tt")
        self.assertEqual(first(unavailable, "hidden_trigger"), [("always", "no")])
        self.assertEqual(first(mission, "selectable_mission"), "no")
        timeout = first(mission, "timeout_effect")
        self.assertEqual(first(timeout, "custom_effect_tooltip"), "WJP_parliament_bill_deliberation_result_tt")
        self.assertNotIn(("WJP_parliament_bill_resolve_timeout_effect", "yes"), timeout)
        self.assertIn(("WJP_parliament_bill_resolve_timeout_effect", "yes"), first(timeout, "hidden_effect"))
        for event_id in ("WJP_parliament.1", "WJP_parliament.2"):
            event = LegislativeRuntime().events[event_id]
            self.assertEqual(first(event, "timeout_days"), "7")
            for option in blocks(event, "option"):
                self.assertIn("custom_effect_tooltip", {key for key, _ in option})
                self.assertEqual(
                    {key for key, _ in option},
                    {"name", "custom_effect_tooltip", "hidden_effect"},
                )

        runtime = LegislativeRuntime()
        runtime.country.flags.add("WJP_economic_bill_submitted")
        runtime.execute_effect("WJP_parliament_begin_deliberation_effect")
        initial_queue = list(runtime.country.queue)
        runtime.execute_effect("WJP_parliament_begin_deliberation_effect")
        runtime.maintenance()
        self.assertEqual(runtime.country.queue, initial_queue)
        self.assertEqual(initial_queue, [("WJP_parliament.1", 12), ("WJP_parliament.2", 30)])

    def test_resolved_bill_does_not_restart_and_timeout_is_idempotent(self):
        runtime = LegislativeRuntime()
        state = runtime.country
        state.flags.update({
            "WJP_economic_bill_submitted",
            "WJP_parliament_deliberation_started",
            "WJP_parliament_bill_resolved",
            "WJP_parliament_bill_rejected",
        })
        runtime.maintenance()
        self.assertNotIn(MISSION, state.active_missions)
        self.assertEqual(state.queue, [])
        self.assertEqual(state.variables["WJP_parliament_review_days"], 0)

        runtime = LegislativeRuntime()
        runtime.country.flags.add("WJP_economic_bill_submitted")
        runtime.execute_effect("WJP_parliament_begin_deliberation_effect")
        for name, value in zip(ATTITUDE_NAMES, (2, -2, 1, 0)):
            runtime.country.variables[name] = value
        runtime.execute_effect("WJP_parliament_attitudes_refresh_effect")
        for _ in range(50):
            runtime.tick_day()
        self.assertIn("WJP_parliament_bill_rejected", runtime.country.flags)
        self.assertNotIn("WJP_parliament_bill_passed", runtime.country.flags)
        before_queue = list(runtime.country.queue)
        runtime.execute_effect("WJP_parliament_bill_resolve_timeout_effect")
        runtime.execute_effect("WJP_parliament_bill_resolve_timeout_effect")
        self.assertEqual(runtime.country.queue, before_queue)
        self.assertEqual(sum(event == "WJP_parliament.101" for event, _ in before_queue), 1)

    def test_event_choices_apply_only_guarded_attitude_changes_including_aligned_budgets(self):
        minsei = LegislativeRuntime()
        state = minsei.country
        state.flags.update({"WJP_economic_bill_submitted", "WJP_economic_plan_minsei", "WJP_parliament_budget_minsei"})
        minsei.execute_effect("WJP_parliament_begin_deliberation_effect")
        minsei.choose("WJP_parliament.1", "WJP_parliament.1.a")
        self.assertEqual(state.variables[ATTITUDE_NAMES[0]], 1)
        self.assertEqual(state.variables[ATTITUDE_NAMES[1]], 1)
        self.assertEqual(state.variables[ATTITUDE_NAMES[2]], -1)
        self.assertEqual(state.variables[ATTITUDE_NAMES[3]], 0)
        once = [state.variables[name] for name in ATTITUDE_NAMES]
        minsei.execute_effect("WJP_parliament_event_1_publish_answers_effect")
        self.assertEqual([state.variables[name] for name in ATTITUDE_NAMES], once)

        unmatched = LegislativeRuntime()
        state = unmatched.country
        state.flags.update({"WJP_economic_bill_submitted", "WJP_economic_plan_minsei", "WJP_parliament_budget_kokumu"})
        unmatched.execute_effect("WJP_parliament_begin_deliberation_effect")
        unmatched.choose("WJP_parliament.1", "WJP_parliament.1.a")
        self.assertEqual(state.variables[ATTITUDE_NAMES[0]], 1)
        self.assertEqual(state.variables[ATTITUDE_NAMES[1]], -1)

        kokumu = LegislativeRuntime()
        state = kokumu.country
        state.flags.update({"WJP_economic_bill_submitted", "WJP_economic_plan_kokumu", "WJP_parliament_budget_kokumu"})
        kokumu.execute_effect("WJP_parliament_begin_deliberation_effect")
        state.queue.pop(0)  # Event one is scheduled earlier than the day-30 event.
        kokumu.choose("WJP_parliament.2", "WJP_parliament.2.b")
        self.assertEqual(state.variables[ATTITUDE_NAMES[2]], 1)
        self.assertEqual([state.variables[name] for name in ATTITUDE_NAMES[:2]], [2, -2])
        self.assertEqual(state.variables[ATTITUDE_NAMES[3]], 0)

    def test_remaining_event_options_only_change_the_named_party_attitude(self):
        scenarios = (
            ("WJP_parliament.1", "WJP_parliament.1.b", None),
            ("WJP_parliament.2", "WJP_parliament.2.a", 3),
            ("WJP_parliament.2", "WJP_parliament.2.c", None),
        )
        for event_id, option_name, changed_party in scenarios:
            with self.subTest(event=event_id, option=option_name):
                runtime = LegislativeRuntime()
                state = runtime.country
                state.flags.add("WJP_economic_bill_submitted")
                runtime.execute_effect("WJP_parliament_begin_deliberation_effect")
                if event_id == "WJP_parliament.2":
                    state.queue.pop(0)
                before = [state.variables[name] for name in ATTITUDE_NAMES]
                runtime.choose(event_id, option_name)
                expected = list(before)
                if changed_party is not None:
                    expected[changed_party] += 1
                self.assertEqual([state.variables[name] for name in ATTITUDE_NAMES], expected)

    def test_queued_midreview_events_are_stale_after_resolution(self):
        runtime = LegislativeRuntime()
        state = runtime.country
        state.flags.add("WJP_economic_bill_submitted")
        runtime.execute_effect("WJP_parliament_begin_deliberation_effect")
        for name, value in zip(ATTITUDE_NAMES, (2, -2, -1, 0)):
            state.variables[name] = value
        runtime.execute_effect("WJP_parliament_attitudes_refresh_effect")
        for _ in range(50):
            runtime.tick_day()

        before = [state.variables[name] for name in ATTITUDE_NAMES]
        for event_id in ("WJP_parliament.1", "WJP_parliament.2"):
            event = runtime.events[event_id]
            self.assertFalse(runtime.condition(blocks(event, "trigger")[0]))
        runtime.execute_effect("WJP_parliament_event_1_publish_answers_effect")
        runtime.execute_effect("WJP_parliament_event_2_social_safeguards_effect")
        self.assertEqual([state.variables[name] for name in ATTITUDE_NAMES], before)
        self.assertEqual(sum(event == "WJP_parliament.101" for event, _ in state.queue), 1)

    def test_startup_and_daily_maintenance_hooks_are_added_without_replacing_existing_hooks(self):
        tree = read_tree(ROOT / "common/on_actions/WJP.txt")
        actions = blocks(tree, "on_actions")[0]
        for action_name in ("on_startup", "on_daily"):
            action = blocks(actions, action_name)[0]
            country = blocks(blocks(action, "effect")[0], "WJP")[0]
            self.assertIn(("WJP_parliament_bill_maintenance_effect", "yes"), country)
        daily = blocks(actions, "on_daily")[0]
        country = blocks(blocks(daily, "effect")[0], "WJP")[0]
        self.assertIn(("WJP_han_assembly_maintain_mission_effect", "yes"), country)

        first_stage = read_tree(ROOT / "common/scripted_effects/WJP_scripted_effects.txt")
        submit = next(body for name, body in first_stage if name == "WJP_economy_submit_bill_effect")
        submit_limit = first(blocks(submit, "if")[0], "limit")
        self.assertEqual(submit_limit, [("WJP_parliament_bill_can_submit", "yes")])
        self.assertIn(("WJP_parliament_begin_deliberation_effect", "yes"), list(_descendants(submit)))
        popup = LegislativeRuntime().events["WJP_economy.5"]
        self.assertIn(("WJP_parliament_bill_can_submit", "yes"), first(popup, "trigger"))

    def test_shared_scripted_localization_and_translations_exist(self):
        scripted = read_tree(ROOT / "common/scripted_localisation/WJP_scripted_localisation.txt")
        definitions = {first(value, "name"): value for kind, value in scripted if kind == "defined_text"}
        names = set(definitions)
        self.assertTrue({
            *(f"WJP_parliament_attitude_{party}" for party in PARTIES),
            "WJP_parliament_review_status",
            "WJP_parliament_pass_status",
        } <= names)
        review_keys = {
            first(text, "localization_key")
            for kind, text in definitions["WJP_parliament_review_status"]
            if kind == "text"
        }
        self.assertEqual(review_keys, {
            "WJP_parliament_review_none", "WJP_parliament_review_active",
            "WJP_parliament_review_passed", "WJP_parliament_review_rejected",
            "WJP_parliament_review_ready",
        })
        references = {"WJP_parliament_legislation_category", MISSION, MISSION + "_desc"}
        references.update(
            first(text, "localization_key")
            for name, definition in definitions.items()
            if name.startswith("WJP_parliament_attitude_") or name in {"WJP_parliament_review_status", "WJP_parliament_action_status", "WJP_parliament_pass_status"}
            for kind, text in definition if kind == "text"
        )
        for event in blocks(read_tree(EVENTS), "country_event"):
            references.update(
                value for key, value in _descendants(event)
                if key in {"title", "desc", "name", "custom_effect_tooltip"}
                and isinstance(value, str)
            )
        mission = LegislativeRuntime().mission
        references.add(first(first(mission, "timeout_effect"), "custom_effect_tooltip"))
        unavailable = first(first(mission, "available"), "custom_trigger_tooltip")
        references.add(first(unavailable, "tooltip"))
        for language in ("simp_chinese", "english"):
            locale_path = ROOT / f"localisation/{language}/TOD_WJP_l_{language}.yml"
            locale_data = locale_path.read_bytes()
            if language == "english":
                locale_data = locale_data.replace(b"l_english:", b"l_simp_chinese:", 1)
            entries, duplicates = parse_localization(locale_data)
            self.assertEqual(duplicates, [])
            self.assertTrue(locale_path.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertLessEqual(references, entries.keys(), sorted(references - entries.keys()))
            if language == "simp_chinese":
                for key in ("WJP_parliament.1.d", "WJP_parliament.2.d",
                            "WJP_parliament.100.d", "WJP_parliament.101.d"):
                    self.assertGreaterEqual(len(entries[key]), 70)
                    self.assertLessEqual(len(entries[key]), 120)
            for key in (
                "WJP_parliament_attitude_strong_support",
                "WJP_parliament_attitude_support",
                "WJP_parliament_attitude_neutral",
                "WJP_parliament_attitude_oppose",
                "WJP_parliament_attitude_strong_oppose",
                "WJP_parliament_pass_rule_tt",
            ):
                self.assertIn(key, entries)

    def test_attitude_localization_maps_all_five_values_and_event_tooltips_state_actual_changes(self):
        definitions = read_tree(ROOT / "common/scripted_localisation/WJP_scripted_localisation.txt")
        attitude_defs = {
            first(value, "name"): value for kind, value in definitions
            if kind == "defined_text" and first(value, "name", "").startswith("WJP_parliament_attitude_")
        }
        expected = {
            -2: "WJP_parliament_attitude_strong_oppose",
            -1: "WJP_parliament_attitude_oppose",
            0: "WJP_parliament_attitude_neutral",
            1: "WJP_parliament_attitude_support",
            2: "WJP_parliament_attitude_strong_support",
        }
        for party in PARTIES:
            definition = attitude_defs[f"WJP_parliament_attitude_{party}"]
            for attitude, key in expected.items():
                runtime = LegislativeRuntime()
                runtime.country.variables[f"WJP_parliament_{party}_attitude"] = attitude
                branch = next(
                    text for kind, text in definition
                    if kind == "text" and runtime.condition(first(text, "trigger"))
                )
                self.assertEqual(first(branch, "localization_key"), key)

        for language in ("simp_chinese", "english"):
            path = ROOT / f"localisation/{language}/TOD_WJP_l_{language}.yml"
            content = path.read_bytes()
            if language == "english":
                content = content.replace(b"l_english:", b"l_simp_chinese:", 1)
            entries, _ = parse_localization(content)
            self.assertIn("+1", entries["WJP_parliament.1.a_tt"])
            self.assertIn("-1", entries["WJP_parliament.1.a_tt"])
            self.assertIn("+2", entries["WJP_parliament.1.a_tt"])
            self.assertIn("+1", entries["WJP_parliament.2.b_tt"])
            self.assertIn("§G", entries["WJP_parliament_attitude_support"])
            self.assertIn("§Y", entries["WJP_parliament_attitude_neutral"])
            self.assertIn("§R", entries["WJP_parliament_attitude_oppose"])

    def test_review_status_shows_ready_only_when_the_shared_submit_guard_passes(self):
        scripted = read_tree(ROOT / "common/scripted_localisation/WJP_scripted_localisation.txt")
        definition = next(
            value for kind, value in scripted
            if kind == "defined_text" and first(value, "name") == "WJP_parliament_review_status"
        )
        runtime = LegislativeRuntime()
        state = runtime.country

        def selected_key():
            return next(
                first(branch, "localization_key")
                for kind, branch in definition
                if kind == "text" and runtime.condition(first(branch, "trigger"))
            )

        self.assertEqual(selected_key(), "WJP_parliament_review_none")
        state.flags.update({"WJP_economy_plan_selected", "WJP_economy_budget_selected"})
        self.assertEqual(selected_key(), "WJP_parliament_review_ready")
        state.flags.add("WJP_economic_bill_submitted")
        state.flags.add("WJP_parliament_bill_active")
        self.assertEqual(selected_key(), "WJP_parliament_review_active")

        for language, expected_ready, expected_none in (
            ("english", "Draft ready for submission", "Draft preparation"),
            ("simp_chinese", "草案待提交", "草案筹备中"),
        ):
            path = ROOT / f"localisation/{language}/TOD_WJP_l_{language}.yml"
            data = path.read_bytes()
            if language == "english":
                data = data.replace(b"l_english:", b"l_simp_chinese:", 1)
            entries, duplicates = parse_localization(data)
            self.assertEqual(duplicates, [])
            self.assertEqual(entries["WJP_parliament_review_ready"], expected_ready)
            self.assertEqual(entries["WJP_parliament_review_none"], expected_none)

    def test_mission_token_is_registered_for_synchronized_dynamic_tokens(self):
        path = ROOT / "common/synchronized_dynamic_tokens/WJP_parliament.txt"
        self.assertEqual(path.read_text(encoding="utf-8-sig").splitlines(), [MISSION])

    def test_maintenance_repairs_missing_mission_without_resetting_attitudes_or_queued_events(self):
        runtime = LegislativeRuntime()
        state = runtime.country
        state.flags.update({
            "WJP_economic_bill_submitted",
            "WJP_parliament_attitudes_initialized",
            "WJP_parliament_deliberation_started",
            "WJP_parliament_bill_active",
            "WJP_parliament_deliberation_events_queued",
        })
        saved_attitudes = (1, -1, 2, 0)
        for name, value in zip(ATTITUDE_NAMES, saved_attitudes):
            state.variables[name] = value
        state.queue[:] = [("WJP_parliament.1", 8), ("WJP_parliament.2", 26)]
        queued_events = list(state.queue)

        runtime.maintenance()
        self.assertIn(MISSION, state.active_missions)
        self.assertEqual(state.variables[TIMEOUT_VALUE], 50)
        self.assertEqual(tuple(state.variables[name] for name in ATTITUDE_NAMES), saved_attitudes)
        self.assertEqual(state.queue, queued_events)

        runtime.maintenance()
        self.assertEqual(state.variables[TIMEOUT_VALUE], 50)
        self.assertEqual(state.queue, queued_events)


def _descendants(entries):
    for key, value in entries:
        yield key, value
        if isinstance(value, list):
            yield from _descendants(value)


if __name__ == "__main__":
    unittest.main()
