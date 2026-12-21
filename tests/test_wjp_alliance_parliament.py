"""Fixed-seat data, geometry, and native GUI binding checks; no HOI4 execution."""
from collections import Counter
import importlib.util
import json
import math
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from test_sichuan_red_opportunity import parse_clausewitz, parse_localization
from test_wjp_han_assembly_gui import one

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "scripts/generate_wjp_alliance_parliament.py"


class AllianceParliamentTests(unittest.TestCase):
    def generator(self):
        self.assertTrue(GENERATOR.exists(), "missing deterministic parliament generator")
        spec = importlib.util.spec_from_file_location("wjp_parliament", GENERATOR)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def tree(self, relative):
        path = ROOT / relative
        self.assertTrue(path.exists(), relative)
        return parse_clausewitz(path.read_text(encoding="utf-8-sig"), relative)

    def scripted_localization_key(self, definition, flags):
        def matches(trigger):
            for key, value in trigger:
                if key == "has_country_flag" and value not in flags:
                    return False
                if key == "NOT" and matches(value):
                    return False
                if key == "always" and value != "yes":
                    return False
                if key not in ("has_country_flag", "NOT", "always"):
                    raise AssertionError(f"unsupported scripted-localization trigger: {key}")
            return True

        for kind, text in definition:
            if kind == "text" and matches(one(text, "trigger")):
                return one(text, "localization_key")
        self.fail("no scripted-localization branch matched")

    @staticmethod
    def descendants(entries):
        for kind, value in entries:
            yield kind, value
            if isinstance(value, list):
                yield from AllianceParliamentTests.descendants(value)

    @staticmethod
    def named(entries, kind, name):
        found = [value for entry_kind, value in AllianceParliamentTests.descendants(entries)
                 if entry_kind == kind and one(value, "name") == name]
        if len(found) != 1:
            raise AssertionError(f"expected one {kind} named {name}, got {len(found)}")
        return found[0]

    @staticmethod
    def font_advances(path):
        result = {}
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            match = re.search(r"\bchar id=(\d+).*?\bxadvance=(-?\d+)", line)
            if match:
                result[int(match.group(1))] = int(match.group(2))
        if not result:
            raise AssertionError(f"no font advances in {path}")
        return result

    @staticmethod
    def measured_width(text, primary, fallback):
        text = re.sub(r"§(?:[A-Za-z]|!)", "", text)
        widths = [primary.get(ord(character), fallback.get(ord(character))) for character in text]
        missing = {character for character, width in zip(text, widths) if width is None}
        if missing:
            raise AssertionError(f"font metrics lack advances for {missing!r}")
        return sum(widths)

    @staticmethod
    def wrap_measured(text, maximum, primary, fallback):
        lines, line, width = [], "", 0
        for paragraph in text.split("\\n"):
            for character in paragraph:
                advance = primary.get(ord(character), fallback.get(ord(character)))
                if advance is None:
                    raise AssertionError(f"font metrics lack advance for {character!r}")
                if line and width + advance > maximum:
                    lines.append((line, width))
                    line, width = "", 0
                line += character
                width += advance
            if line:
                lines.append((line, width))
                line, width = "", 0
        return lines

    def test_five_contract_frames_keep_227_seats_and_exact_party_totals(self):
        generator = self.generator()
        data = generator.load_manifest()
        expected = {
            1: {"free_society": 124, "progressive_association": 64,
                "national_renewal_league": 23, "daido_association": 16},
            2: {"free_society": 122, "progressive_association": 66,
                "national_renewal_league": 23, "daido_association": 16},
            3: {"free_society": 119, "progressive_association": 67,
                "national_renewal_league": 24, "daido_association": 17},
            4: {"free_society": 123, "progressive_association": 65,
                "national_renewal_league": 23, "daido_association": 16},
            5: {"free_society": 117, "progressive_association": 70,
                "national_renewal_league": 23, "daido_association": 17},
        }
        declared = {int(frame): counts for frame, counts in data["seat_frames"].items()}
        self.assertEqual(declared, expected)
        for frame, counts in expected.items():
            seats = generator.seat_layout(data, frame=frame)
            self.assertEqual(Counter(seat["party"] for seat in seats), counts)
            self.assertEqual(len(seats), 227)
            layout_path = generator.ASSET_DIR / f"seat_layout_frame_{frame}.json"
            self.assertEqual(json.loads(layout_path.read_text(encoding="utf-8")), seats)

    def test_scripted_gui_binds_each_generated_frame_to_shared_frame_variable(self):
        generator = self.generator()
        gui = one(self.tree("common/scripted_guis/WJP_alliance_parliament.txt"), "scripted_gui")
        sprites = one(self.tree("interface/WJP_alliance_parliament.gfx"), "spriteTypes")
        page = one(gui, "WJP_alliance_parliament_page")
        chart_property = one(one(page, "properties"), "WJP_parliament_seat_chart")
        self.assertEqual(one(chart_property, "frame"), "WJP_parliament_seat_frame")
        sprite = next(sprite for kind, sprite in sprites
                      if kind == "spriteType" and one(sprite, "name") == "GFX_WJP_parliament_seat_chart")
        self.assertEqual(one(sprite, "noOfFrames"), "5")
        texture = one(sprite, "texturefile")
        self.assertEqual(texture, "gfx/interface/WJP/parliament/seat_chart_atlas.png")
        from PIL import Image
        with Image.open(ROOT / texture) as atlas:
            self.assertEqual(atlas.size, (5 * 460, 280))
        for frame in range(1, 6):
            with Image.open(generator.ASSET_DIR / f"seat_chart_frame_{frame}.png") as frame_image:
                self.assertEqual(frame_image.size, (460, 280))

    def test_dynamic_localization_covers_seats_largest_party_and_bill_states(self):
        generator = self.generator()
        data = generator.load_manifest()
        scripted = [value for kind, value in self.tree(
            "common/scripted_localisation/WJP_scripted_localisation.txt") if kind == "defined_text"]
        self.assertTrue(scripted)
        by_name = {one(value, "name"): value for value in scripted}
        self.assertIn("WJP_parliament_largest_party", by_name)
        largest = by_name["WJP_parliament_largest_party"]
        largest_triggers = [one(text, "trigger") for kind, text in largest if kind == "text"]
        self.assertEqual(len(largest_triggers), 5)
        self.assertEqual(one(largest_triggers[-1], "always"), "yes")
        for party in data["parties"]:
            for other in data["parties"]:
                if party["id"] == other["id"]:
                    continue
                expected_left = "WJP_parliament_" + party["id"] + "_seats"
                expected_right = "WJP_parliament_" + other["id"] + "_seats"
                found = any(
                    kind == "check_variable" and any(
                        name == expected_left and getattr(value, "value", value) == expected_right
                        for name, value in comparison)
                    for trigger in largest_triggers for kind, comparison in trigger
                )
                self.assertTrue(found, f"missing largest-party comparison {party['id']} > {other['id']}")

        for key, referenced_script in (
            ("WJP_parliament_largest", "WJP_parliament_largest_party"),
            ("WJP_parliament_plan_status", "WJP_parliament_selected_plan"),
            ("WJP_parliament_budget_status", "WJP_parliament_budget_backing"),
            ("WJP_parliament_submission_status", "WJP_parliament_submission_state"),
        ):
            for lang in ("simp_chinese", "english"):
                path = ROOT / f"localisation/{lang}/TOD_WJP_l_{lang}.yml"
                entries, duplicates = parse_localization(path.read_bytes().replace(b"l_english:", b"l_simp_chinese:"))
                self.assertEqual(duplicates, [])
                self.assertIn(f"[ROOT.{referenced_script}]", entries[key])

        selected = by_name["WJP_parliament_selected_plan"]
        selected_keys = {one(text, "localization_key") for kind, text in selected if kind == "text"}
        self.assertEqual(selected_keys, {"WJP_parliament_plan_none", "WJP_parliament_plan_minsei",
                                         "WJP_parliament_plan_kokumu"})
        backing = by_name["WJP_parliament_budget_backing"]
        backing_keys = {one(text, "localization_key") for kind, text in backing if kind == "text"}
        self.assertEqual(backing_keys, {
            "WJP_parliament_budget_none", "WJP_parliament_budget_minsei_unmatched",
            "WJP_parliament_budget_kokumu_unmatched", "WJP_parliament_budget_minsei_matches",
            "WJP_parliament_budget_kokumu_matches", "WJP_parliament_budget_minsei_mismatch",
            "WJP_parliament_budget_kokumu_mismatch",
        })
        submission = by_name["WJP_parliament_submission_state"]
        submission_keys = {one(text, "localization_key") for kind, text in submission if kind == "text"}
        self.assertEqual(submission_keys, {"WJP_parliament_bill_none", "WJP_parliament_bill_pending",
                                           "WJP_parliament_bill_passed", "WJP_parliament_bill_rejected"})

        for plan in (None, "minsei", "kokumu"):
            plan_flags = set() if plan is None else {f"WJP_economic_plan_{plan}"}
            expected_plan = "WJP_parliament_plan_none" if plan is None else f"WJP_parliament_plan_{plan}"
            self.assertEqual(self.scripted_localization_key(selected, plan_flags), expected_plan)
            for budget in (None, "minsei", "kokumu"):
                flags = set(plan_flags)
                if budget is not None:
                    flags.add(f"WJP_parliament_budget_{budget}")
                if budget is None:
                    expected_budget = "WJP_parliament_budget_none"
                elif plan is None:
                    expected_budget = f"WJP_parliament_budget_{budget}_unmatched"
                elif budget == plan:
                    expected_budget = f"WJP_parliament_budget_{budget}_matches"
                else:
                    expected_budget = f"WJP_parliament_budget_{budget}_mismatch"
                self.assertEqual(self.scripted_localization_key(backing, flags), expected_budget)
        self.assertEqual(self.scripted_localization_key(submission, set()), "WJP_parliament_bill_none")
        self.assertEqual(self.scripted_localization_key(
            submission, {"WJP_economic_bill_submitted"}), "WJP_parliament_bill_pending")
        self.assertEqual(self.scripted_localization_key(
            submission, {"WJP_parliament_bill_active"}), "WJP_parliament_bill_pending")
        self.assertEqual(self.scripted_localization_key(
            submission, {"WJP_parliament_bill_passed"}), "WJP_parliament_bill_passed")
        self.assertEqual(self.scripted_localization_key(
            submission, {"WJP_parliament_bill_rejected"}), "WJP_parliament_bill_rejected")

    def test_every_gui_text_and_tooltip_key_resolves_in_parliament_locales(self):
        gui = self.tree("interface/WJP_alliance_parliament.gui")
        references = {
            value
            for kind, value in self.descendants(gui)
            if kind in ("text", "pdx_tooltip") and isinstance(value, str)
        }
        for lang in ("simp_chinese", "english"):
            locales = {}
            for stem in ("TOD_WJP",):
                path = ROOT / f"localisation/{lang}/{stem}_l_{lang}.yml"
                entries, duplicates = parse_localization(path.read_bytes().replace(
                    b"l_english:", b"l_simp_chinese:"))
                self.assertEqual(duplicates, [], path.name)
                locales.update(entries)
            self.assertLessEqual(references, locales.keys(),
                                 f"unlocalized GUI keys ({lang}): {sorted(references - locales.keys())}")

            for party in ("free_society", "progressive_association",
                          "national_renewal_league", "daido_association"):
                wrapper = f"WJP_parliament_attitude_{party}_line"
                self.assertEqual(locales[wrapper], f"[ROOT.WJP_parliament_attitude_{party}]")

        backend = [value for kind, value in self.tree(
            "common/scripted_localisation/WJP_scripted_localisation.txt") if kind == "defined_text"]
        backend_names = {one(value, "name") for value in backend}
        self.assertTrue({
            f"WJP_parliament_attitude_{party}"
            for party in ("free_society", "progressive_association",
                          "national_renewal_league", "daido_association")
        } <= backend_names)

    def test_manual_submit_button_uses_shared_guard_and_submission_effect(self):
        page = one(self.tree("common/scripted_guis/WJP_alliance_parliament.txt"), "scripted_gui")
        parliament = one(page, "WJP_alliance_parliament_page")
        triggers = one(parliament, "triggers")
        enabled = one(triggers, "WJP_parliament_submit_button_click_enabled")
        self.assertEqual(one(enabled, "WJP_parliament_bill_can_submit"), "yes")
        effects = one(parliament, "effects")
        click_effect = one(effects, "WJP_parliament_submit_button_click")
        self.assertEqual(click_effect, [("WJP_economy_submit_bill_effect", "yes")])

        for lang in ("simp_chinese", "english"):
            path = ROOT / f"localisation/{lang}/TOD_WJP_l_{lang}.yml"
            entries, _ = parse_localization(path.read_bytes().replace(b"l_english:", b"l_simp_chinese:"))
            tooltip = entries["WJP_parliament_submit_tt"]
            if lang == "simp_chinese":
                self.assertIn("先选择经济法案和预算", tooltip)
                self.assertIn("提交草案", tooltip)
                self.assertIn("50天审议", tooltip)
            else:
                self.assertIn("Select an economic plan and budget", tooltip)
                self.assertIn("submits the draft", tooltip)
                self.assertIn("50-day review", tooltip)

    def test_preview_rejects_inline_variable_comparison_syntax(self):
        generator = self.generator()
        state = generator.preview_scenarios()["ready"]
        with self.assertRaisesRegex(ValueError, "unsupported check_variable"):
            generator._trigger_matches(
                "check_variable = { WJP_parliament_free_society_attitude >= 1 }", state)

    def test_preview_rejects_broken_actual_deadline_localization_wrapper(self):
        generator = self.generator()
        data = generator.load_manifest()
        ui_path = ROOT / "localisation/simp_chinese/TOD_WJP_l_simp_chinese.yml"
        backend_path = ROOT / "localisation/simp_chinese/TOD_WJP_l_simp_chinese.yml"
        broken_ui = generator._read_localization(ui_path)
        broken_ui["WJP_parliament_deadline_line"] = "[ROOT.WJP_parliament_missing_deadline]"
        backend = generator._read_localization(backend_path)
        with patch.object(generator, "_read_localization", side_effect=[broken_ui, backend]):
            with self.assertRaisesRegex(ValueError, "WJP_parliament_deadline_line"):
                generator.resolve_preview_state(data, "ready")

    def test_revised_bill_copy_and_countdown_use_the_shared_backend_contract(self):
        generator = self.generator()
        data = generator.load_manifest()
        expected_description = (
            "根据《西日本联盟宪章》，日本的民政法案的通过需要经过联盟议会的审议，"
            "而联盟议会的党派对于大太政官内阁的态度，将影响法案能否通过。"
        )
        for lang in ("simp_chinese", "english"):
            path = ROOT / f"localisation/{lang}/TOD_WJP_l_{lang}.yml"
            entries, duplicates = parse_localization(path.read_bytes().replace(
                b"l_english:", b"l_simp_chinese:"))
            self.assertEqual(duplicates, [])
            self.assertEqual(entries["WJP_parliament_title"],
                             "联盟议会法案通过问题" if lang == "simp_chinese" else "Alliance Parliament Bill Approval")
            if lang == "simp_chinese":
                description = entries["WJP_parliament_description"]
                self.assertEqual(description, expected_description)
                self.assertNotIn("\\n", description)
                self.assertEqual(entries["WJP_parliament_bill_title"], "本年度联盟经济预算案")
                self.assertIn("[ROOT.WJP_parliament_review_status]", entries["WJP_parliament_review_status_line"])
                self.assertIn("[ROOT.WJP_parliament_pass_status]", entries["WJP_parliament_pass_status_line"])
                self.assertNotIn("114席", " ".join(entries.values()))
                self.assertNotIn("过半门槛", " ".join(entries.values()))
            else:
                self.assertIn("[ROOT.WJP_parliament_review_status]", entries["WJP_parliament_review_status_line"])
                self.assertIn("[ROOT.WJP_parliament_pass_status]", entries["WJP_parliament_pass_status_line"])
                self.assertNotRegex(" ".join(entries.values()), r"114-seat|majority threshold")

        gui_script = [value for kind, value in self.tree(
            "common/scripted_localisation/WJP_scripted_localisation.txt") if kind == "defined_text"]
        by_name = {one(value, "name"): value for value in gui_script}
        self.assertIn("WJP_parliament_review_deadline", by_name)
        deadline = by_name["WJP_parliament_review_deadline"]
        active = next(text for kind, text in deadline if kind == "text" and
                      ("has_country_flag", "WJP_parliament_bill_active") in one(text, "trigger"))
        inactive = next(text for kind, text in deadline if kind == "text" and
                        ("always", "yes") in one(text, "trigger"))
        self.assertEqual(one(active, "localization_key"), "WJP_parliament_deadline_active")
        self.assertEqual(one(inactive, "localization_key"), "WJP_parliament_deadline_inactive")
        self.assertTrue(any(kind == "text" and one(text, "localization_key") ==
                            "WJP_parliament_deadline_resolved" for kind, text in deadline))
        for lang in ("simp_chinese", "english"):
            path = ROOT / f"localisation/{lang}/TOD_WJP_l_{lang}.yml"
            entries, _ = parse_localization(path.read_bytes().replace(b"l_english:", b"l_simp_chinese:"))
            self.assertTrue(entries["WJP_parliament_deadline_inactive"])
            if lang == "simp_chinese":
                self.assertIn("法案审议终结", entries["WJP_parliament_deadline_active"])
                self.assertIn("[?WJP_parliament_review_days|0]", entries["WJP_parliament_deadline_active"])
                scenarios = generator.preview_scenarios()
                self.assertEqual(set(scenarios), {
                    "preparing", "ready", "active_15_days", "passed", "passed_legacy", "rejected"})
                active_state = scenarios["active_15_days"]
                self.assertEqual(active_state["attitudes"], {
                    "free_society": 2, "progressive_association": -2,
                    "national_renewal_league": -1, "daido_association": 0,
                })
                self.assertEqual(active_state["deadline_days"], 15)
                self.assertTrue(scenarios["ready"]["can_submit"])
                self.assertFalse(any(state["can_submit"] for name, state in scenarios.items()
                                     if name != "ready"))
                self.assertEqual(scenarios["ready"]["seat_frame"], 5)
                self.assertEqual(active_state["seat_frame"], 5)
                self.assertEqual(scenarios["passed"]["seat_frame"], 4)
                self.assertEqual(scenarios["rejected"]["seat_frame"], 5)
                self.assertEqual(entries["WJP_parliament_deadline_inactive"], "提交后进入50天审议")
                self.assertEqual(entries["WJP_parliament_deadline_resolved"], "本次审议已结束")
                self.assertEqual(entries["WJP_parliament_deadline_active"],
                                 "法案审议终结：剩余[?WJP_parliament_review_days|0]天")
                ready = generator.resolve_preview_state(data, "ready")
                active = generator.resolve_preview_state(data, "active_15_days")
                passed = generator.resolve_preview_state(data, "passed")
                rejected = generator.resolve_preview_state(data, "rejected")
                self.assertEqual(ready["review_status"], "草案待提交")
                self.assertEqual(ready["deadline"], "提交后进入50天审议")
                self.assertEqual(active["review_status"], "正在审议")
                self.assertEqual(active["deadline"], "法案审议终结：剩余15天")
                self.assertEqual(passed["review_status"], "法案已通过")
                self.assertEqual(rejected["review_status"], "法案未通过")
                self.assertEqual(passed["deadline"], "本次审议已结束")
                self.assertEqual(rejected["deadline"], "本次审议已结束")

        backend_script = [value for kind, value in self.tree(
            "common/scripted_localisation/WJP_scripted_localisation.txt") if kind == "defined_text"]
        backend_names = {one(value, "name") for value in backend_script}
        self.assertTrue({"WJP_parliament_review_status", "WJP_parliament_pass_status"} <= backend_names)
        self.assertTrue({f"WJP_parliament_attitude_{party}" for party in (
            "free_society", "progressive_association", "national_renewal_league", "daido_association"
        )} <= backend_names)
        status_locales, status_duplicates = parse_localization((ROOT /
            "localisation/simp_chinese/TOD_WJP_l_simp_chinese.yml").read_bytes())
        self.assertEqual(status_duplicates, [])
        for key, color, label in (
            ("WJP_parliament_attitude_strong_support", "§G", "极为支持"),
            ("WJP_parliament_attitude_support", "§G", "较为支持"),
            ("WJP_parliament_attitude_neutral", "§Y", "中立"),
            ("WJP_parliament_attitude_oppose", "§R", "较为反对"),
            ("WJP_parliament_attitude_strong_oppose", "§R", "极为反对"),
        ):
            self.assertTrue(status_locales[key].startswith(color))
            self.assertIn(label, status_locales[key])

    def test_four_panel_bill_layout_keeps_entry_chart_and_manual_submission(self):
        gui = self.tree("interface/WJP_alliance_parliament.gui")
        page = self.named(gui, "containerWindowType", "WJP_parliament_page_window")
        page_pos, page_size = one(page, "position"), one(page, "size")
        self.assertEqual((int(one(page_pos, "x")), int(one(page_pos, "y"))), (196, 128))
        self.assertEqual((int(one(page_size, "width")), int(one(page_size, "height"))), (1144, 620))
        self.assertEqual(one(page, "clipping"), "no")
        self.assertEqual(one(one(page, "background"), "quadTextureSprite"), "GFX_welcome_bg")

        description_panel = self.named(page, "containerWindowType", "WJP_parliament_description_panel")
        self.assertEqual(one(one(description_panel, "background"), "quadTextureSprite"),
                         "GFX_BusinessHub_view_button_background_2")
        description_pos = one(description_panel, "position")
        description_size = one(description_panel, "size")
        self.assertEqual((int(one(description_pos, "x")), int(one(description_pos, "y"))), (22, 46))
        self.assertEqual((int(one(description_size, "width")), int(one(description_size, "height"))), (1100, 124))
        title = self.named(description_panel, "instantTextboxType", "WJP_parliament_title")
        generator = self.generator()
        layout = generator.load_preview_layout()
        header_safe = layout["safe_content"]["description_panel"]
        title_pos = one(title, "position")
        close = self.named(description_panel, "buttonType", "WJP_parliament_close_button")
        close_pos = one(close, "position")
        self.assertEqual((one(close_pos, "x"), one(close_pos, "y")), ("1040", "28"))
        description = self.named(description_panel, "instantTextboxType", "WJP_parliament_description")
        header_textboxes = (title, description)
        header_boxes = []
        for widget in header_textboxes:
            position = one(widget, "position")
            x, y = int(one(position, "x")), int(one(position, "y"))
            width, height = int(one(widget, "maxWidth")), int(one(widget, "maxHeight"))
            self.assertGreaterEqual(x, header_safe[0])
            self.assertGreaterEqual(y, header_safe[1])
            self.assertLessEqual(x + width, header_safe[2])
            self.assertLessEqual(y + height, header_safe[3])
            header_boxes.append((x, y, x + width, y + height))

        from PIL import Image
        close_texture = ROOT.parents[1] / "gfx/interface/closebutton.dds"
        with Image.open(close_texture) as image:
            close_width, close_height = image.size
        close_box = (int(one(close_pos, "x")), int(one(close_pos, "y")),
                     int(one(close_pos, "x")) + close_width,
                     int(one(close_pos, "y")) + close_height)
        self.assertGreaterEqual(close_box[0], header_safe[0])
        self.assertGreaterEqual(close_box[1], header_safe[1])
        self.assertLessEqual(close_box[2], header_safe[2])
        self.assertLessEqual(close_box[3], header_safe[3])
        for text_box in header_boxes:
            self.assertFalse(text_box[0] < close_box[2] and close_box[0] < text_box[2]
                             and text_box[1] < close_box[3] and close_box[1] < text_box[3],
                             "header text overlaps the close button hit area")

        panels = [self.named(page, "containerWindowType", f"WJP_parliament_{side}_panel")
                  for side in ("left", "center", "right", "history")]
        bounds = []
        expected_panel_boxes = ((22, 178, 228, 420), (258, 178, 400, 420),
                                (666, 178, 210, 420), (884, 178, 238, 420))
        for panel, expected_box in zip(panels, expected_panel_boxes):
            position, size = one(panel, "position"), one(panel, "size")
            x, y = int(one(position, "x")), int(one(position, "y"))
            width, height = int(one(size, "width")), int(one(size, "height"))
            self.assertEqual((x, y, width, height), expected_box)
            background = one(panel, "background")
            self.assertEqual(one(background, "quadTextureSprite"), "GFX_BusinessHub_view_button_background_2")
            bounds.append((x, x + width))
        self.assertEqual(bounds, sorted(bounds))
        self.assertTrue(all(left[1] <= right[0] for left, right in zip(bounds, bounds[1:])))
        self.assertEqual(bounds[0][0], 22)
        self.assertEqual(bounds[-1][1], 1122)

        history = panels[3]
        history_widgets = {
            "WJP_parliament_history_header": ("WJP_parliament_history_header", 28),
            "WJP_parliament_history_empty": ("WJP_parliament_history_empty", 68),
            "WJP_parliament_history_bill_title": ("WJP_parliament_history_bill_title", 68),
            "WJP_parliament_history_year_line": ("WJP_parliament_history_year_line", 116),
            "WJP_parliament_history_plan_line": ("WJP_parliament_history_plan_line", 146),
            "WJP_parliament_history_budget_line": ("WJP_parliament_history_budget_line", 196),
        }
        for name, (key, y) in history_widgets.items():
            widget = self.named(history, "instantTextboxType", name)
            self.assertEqual(one(widget, "text"), key)
            self.assertEqual(int(one(one(widget, "position"), "y")), y)
        history_position, history_size = one(history, "position"), one(history, "size")
        self.assertEqual((int(one(history_position, "x")), int(one(history_position, "y")),
                          int(one(history_size, "width")), int(one(history_size, "height"))),
                         (884, 178, 238, 420))

        chart = self.named(panels[1], "iconType", "WJP_parliament_seat_chart")
        chart_pos = one(chart, "position")
        self.assertEqual((int(one(chart_pos, "x")), int(one(chart_pos, "y"))), (30, 54))
        self.assertEqual(float(one(chart, "scale")), 0.74)
        self.assertEqual(one(chart, "spriteType"), "GFX_WJP_parliament_seat_chart")
        center_safe = layout["safe_content"]["center"]
        chart_width = round(generator.CHART_SIZE[0] * float(one(chart, "scale")))
        chart_height = round(generator.CHART_SIZE[1] * float(one(chart, "scale")))
        self.assertGreaterEqual(int(one(chart_pos, "x")), center_safe[0])
        self.assertGreaterEqual(int(one(chart_pos, "y")), center_safe[1])
        self.assertLessEqual(int(one(chart_pos, "x")) + chart_width, center_safe[2])
        self.assertLessEqual(int(one(chart_pos, "y")) + chart_height, center_safe[3])
        center_fields = (
            ("WJP_parliament_bill_title", 272),
            ("WJP_parliament_plan_status", 296),
            ("WJP_parliament_budget_status", 320),
            ("WJP_parliament_review_status_line", 344),
            ("WJP_parliament_deadline_line", 368),
        )
        center_widgets = {one(widget, "name"): widget for kind, widget in panels[1]
                          if kind == "instantTextboxType"}
        for name, y in center_fields:
            self.assertIn(name, center_widgets)
            self.assertEqual(int(one(one(center_widgets[name], "position"), "y")), y)
            self.assertEqual(one(center_widgets[name], "text"), name)
        self.assertNotIn("WJP_parliament_submission_status", center_widgets)

        for party in generator.load_manifest()["parties"]:
            stem = party["id"]
            swatch = self.named(panels[0], "iconType", f"WJP_parliament_swatch_{stem}")
            name = self.named(panels[0], "instantTextboxType", f"WJP_parliament_party_{stem}")
            swatch_position, name_position = one(swatch, "position"), one(name, "position")
            self.assertEqual(one(swatch_position, "y"), one(name_position, "y"))
            self.assertLessEqual(int(one(swatch_position, "x")) + 16, int(one(name_position, "x")))
            for widget in (f"WJP_parliament_party_{stem}", f"WJP_parliament_seats_{stem}",
                           f"WJP_parliament_{stem}_leader", f"WJP_parliament_attitude_{stem}"):
                target = self.named(panels[0], "instantTextboxType", widget)
                position = one(target, "position")
                self.assertLessEqual(int(one(position, "x")) + int(one(target, "maxWidth")),
                                     int(one(one(panels[0], "size"), "width")))
                self.assertLessEqual(int(one(position, "y")) + int(one(target, "maxHeight")),
                                     int(one(one(panels[0], "size"), "height")))

        for panel in panels:
            side = one(panel, "name").removeprefix("WJP_parliament_").removesuffix("_panel")
            safe_left, safe_top, safe_right, safe_bottom = layout["safe_content"][side]
            textboxes = [value for kind, value in panel if kind == "instantTextboxType"]
            for index, current in enumerate(textboxes):
                current_pos = one(current, "position")
                current_x, current_y = int(one(current_pos, "x")), int(one(current_pos, "y"))
                current_right = current_x + int(one(current, "maxWidth"))
                current_bottom = current_y + int(one(current, "maxHeight"))
                self.assertGreaterEqual(current_x, safe_left, one(current, "name"))
                self.assertGreaterEqual(current_y, safe_top, one(current, "name"))
                self.assertLessEqual(current_right, safe_right, one(current, "name"))
                self.assertLessEqual(current_bottom, safe_bottom, one(current, "name"))
                for following in textboxes[index + 1:]:
                    next_pos = one(following, "position")
                    next_x, next_y = int(one(next_pos, "x")), int(one(next_pos, "y"))
                    next_right = next_x + int(one(following, "maxWidth"))
                    next_bottom = next_y + int(one(following, "maxHeight"))
                    alternate_action_labels = {
                        one(current, "name"), one(following, "name")
                    } == {"WJP_parliament_submit_label", "WJP_parliament_action_status_label"}
                    alternate_history_labels = {
                        one(current, "name"), one(following, "name")
                    } == {"WJP_parliament_history_empty", "WJP_parliament_history_bill_title"}
                    overlaps = (not alternate_action_labels and not alternate_history_labels and
                                current_x < next_right and next_x < current_right and
                                current_y < next_bottom and next_y < current_bottom)
                    self.assertFalse(overlaps, f"overlapping text boxes: {one(current, 'name')} / {one(following, 'name')}")

        all_buttons = [value for kind, value in self.descendants(page) if kind == "buttonType"]
        self.assertEqual([one(button, "name") for button in all_buttons],
                         ["WJP_parliament_close_button", "WJP_parliament_submit_button"])
        submit = self.named(panels[2], "buttonType", "WJP_parliament_submit_button")
        submit_position = one(submit, "position")
        self.assertEqual((one(submit_position, "x"), one(submit_position, "y")), ("44", "348"))
        self.assertEqual(one(submit, "quadTextureSprite"), "GFX_button_123x34")
        right_safe = layout["safe_content"]["right"]
        submit_x, submit_y = int(one(submit_position, "x")), int(one(submit_position, "y"))
        self.assertGreaterEqual(submit_x, right_safe[0])
        self.assertGreaterEqual(submit_y, right_safe[1])
        self.assertLessEqual(submit_x + 123, right_safe[2])
        self.assertLessEqual(submit_y + 34, right_safe[3])
        submit_label = self.named(panels[2], "instantTextboxType", "WJP_parliament_submit_label")
        self.assertEqual(one(submit_label, "text"), "WJP_parliament_submit_button")
        self.assertEqual(one(submit_label, "alwaystransparent"), "yes")
        action_status = self.named(panels[2], "instantTextboxType", "WJP_parliament_action_status_label")
        self.assertEqual(one(action_status, "text"), "WJP_parliament_action_status_line")
        self.assertEqual(one(action_status, "maxHeight"), "100")
        self.assertEqual(one(one(action_status, "position"), "y"), "292")
        for lang in ("simp_chinese", "english"):
            locales, duplicates = parse_localization((ROOT /
                f"localisation/{lang}/TOD_WJP_l_{lang}.yml").read_bytes().replace(
                    b"l_english:", b"l_simp_chinese:"))
            self.assertEqual(duplicates, [])
            self.assertIn("[ROOT.WJP_parliament_action_status]", locales["WJP_parliament_action_status_line"])

        scripted_gui = one(self.tree("common/scripted_guis/WJP_alliance_parliament.txt"), "scripted_gui")
        page_binding = one(scripted_gui, "WJP_alliance_parliament_page")
        triggers = one(page_binding, "triggers")
        self.assertEqual(one(one(triggers, "WJP_parliament_submit_button_visible"),
                             "WJP_parliament_bill_can_submit"), "yes")
        self.assertEqual(one(one(triggers, "WJP_parliament_submit_label_visible"),
                             "WJP_parliament_bill_can_submit"), "yes")
        hidden_action = one(triggers, "WJP_parliament_action_status_label_visible")
        self.assertEqual(one(one(hidden_action, "NOT"), "WJP_parliament_bill_can_submit"), "yes")
        for name in ("WJP_parliament_history_bill_title", "WJP_parliament_history_year_line",
                     "WJP_parliament_history_plan_line", "WJP_parliament_history_budget_line"):
            self.assertEqual(one(one(triggers, name + "_visible"), "has_country_flag"),
                             "WJP_parliament_budget_archived")
        empty_trigger = one(triggers, "WJP_parliament_history_empty_visible")
        self.assertEqual(one(one(empty_trigger, "NOT"), "has_country_flag"),
                         "WJP_parliament_budget_archived")
        preview = generator.ASSET_DIR / "parliament_preview.png"
        self.assertTrue(preview.exists())
        for path in (preview, generator.ASSET_DIR / "parliament_preview_preparing.png",
                     generator.ASSET_DIR / "parliament_preview_active_15_days.png",
                     generator.ASSET_DIR / "parliament_preview_active.png",
                     generator.ASSET_DIR / "parliament_preview_passed.png",
                     generator.ASSET_DIR / "parliament_preview_passed_legacy.png",
                     generator.ASSET_DIR / "parliament_preview_rejected.png"):
            self.assertTrue(path.exists(), path.name)
            with Image.open(path) as image:
                self.assertEqual(image.size, (1144, 620))

    def test_tod_source_geometry_and_action_states_drive_the_production_previews(self):
        generator = self.generator()
        layout = generator.load_preview_layout()
        self.assertEqual(layout["page"], (1144, 620))
        self.assertEqual(layout["page_position"], (196, 128))
        self.assertEqual(layout["description_panel"], (22, 46, 1100, 124))
        self.assertEqual(layout["panels"], {
            "left": (22, 178, 228, 420),
            "center": (258, 178, 400, 420),
            "right": (666, 178, 210, 420),
            "history": (884, 178, 238, 420),
        })
        self.assertEqual(layout["native_borders"], {
            "description_panel": (25.5, 24.6),
            "left": (25.5, 24.6),
            "center": (25.5, 24.6),
            "right": (25.5, 24.6),
            "history": (25.5, 24.6),
        })
        self.assertEqual(layout["safe_content"], {
            "description_panel": (28, 28, 1072, 96),
            "left": (28, 28, 200, 392),
            "center": (28, 28, 372, 392),
            "right": (28, 28, 182, 392),
            "history": (28, 28, 210, 392),
        })

        data = generator.load_manifest()
        from test_wjp_parliament_legislation import LegislativeRuntime

        runtime = LegislativeRuntime()
        for name, scenario in generator.preview_scenarios().items():
            runtime.country.flags.clear()
            runtime.country.flags.update(scenario["flags"])
            with self.subTest(submit_guard=name):
                self.assertEqual(
                    runtime.condition([("WJP_parliament_bill_can_submit", "yes")]),
                    scenario["can_submit"],
                )

        preparing = generator.resolve_preview_state(data, "preparing")
        self.assertEqual(preparing["action_status"],
                         preparing["localization"]["WJP_parliament_action_focus_required"])
        active = generator.resolve_preview_state(data, "active_15_days")
        self.assertEqual(active["state"]["deadline_days"], 15)
        self.assertEqual(active["action_status"],
                         active["localization"]["WJP_parliament_action_active"])

    def test_archive_visibility_and_frozen_values_drive_bilingual_previews(self):
        generator = self.generator()
        data = generator.load_manifest()
        empty = generator.resolve_preview_state(data, "ready", "simp_chinese")
        dated = generator.resolve_preview_state(data, "passed", "simp_chinese")
        legacy = generator.resolve_preview_state(data, "passed_legacy", "simp_chinese")
        self.assertFalse(empty["archive_visible"])
        self.assertTrue(dated["archive_visible"])
        self.assertTrue(legacy["archive_visible"])
        self.assertEqual(generator._visible_text(dated["archive_values"]["year"]), "1936")
        self.assertIn("1936", dated["history_lines"]["year"])
        self.assertNotIn("1936", legacy["history_lines"]["year"])
        self.assertIn("年份未录", legacy["archive_values"]["year"])
        self.assertNotIn("未知", dated["archive_values"]["plan"])
        self.assertNotIn("未知", dated["archive_values"]["budget"])
        self.assertEqual(legacy["archive_values"]["plan"], dated["archive_values"]["plan"])
        self.assertEqual(legacy["archive_values"]["budget"], dated["archive_values"]["budget"])
        self.assertIn("国务派法案", dated["history_lines"]["plan"])
        self.assertIn("自由社扩张预算", dated["history_lines"]["budget"])
        english_legacy = generator.resolve_preview_state(data, "passed_legacy", "english")
        self.assertIn("Year not recorded", english_legacy["archive_values"]["year"])

        archive_script = ROOT / "common/scripted_localisation/WJP_scripted_localisation.txt"
        later_policy_state = dict(dated["state"])
        later_policy_state["flags"] = set(later_policy_state["flags"])
        later_policy_state["flags"].difference_update({
            "WJP_economic_plan_kokumu", "WJP_parliament_budget_kokumu"})
        later_policy_state["flags"].update({
            "WJP_economic_plan_minsei", "WJP_parliament_budget_minsei"})
        later_archive_values = {
            field: generator._replace_preview_variables(
                generator._localized_script_value(
                    archive_script, f"WJP_parliament_archive_{field}",
                    later_policy_state, dated["localization"]),
                later_policy_state)
            for field in ("year", "plan", "budget")
        }
        self.assertEqual(later_archive_values, dated["archive_values"])

        gui = self.tree("interface/WJP_alliance_parliament.gui")
        page = self.named(gui, "containerWindowType", "WJP_parliament_page_window")
        history = self.named(page, "containerWindowType", "WJP_parliament_history_panel")
        triggers = one(one(self.tree("common/scripted_guis/WJP_alliance_parliament.txt"),
                           "scripted_gui"), "WJP_alliance_parliament_page")
        triggers = one(triggers, "triggers")
        archived_flag = "WJP_parliament_budget_archived"
        empty_trigger = one(triggers, "WJP_parliament_history_empty_visible")
        self.assertEqual(one(one(empty_trigger, "NOT"), "has_country_flag"), archived_flag)
        for name in ("bill_title", "year_line", "plan_line", "budget_line"):
            self.assertEqual(one(one(triggers, f"WJP_parliament_history_{name}_visible"),
                                 "has_country_flag"), archived_flag)
        self.assertFalse(any(kind == "buttonType" for kind, _ in history))

        chart = generator.draw_chart(generator.seat_layout(data, 4),
                                     {party["id"]: tuple(party["rgb"])
                                      for party in data["parties"]})
        previews = {
            "empty": generator.make_preview(data, chart, "ready"),
            "dated": generator.make_preview(data, chart, "passed"),
            "legacy": generator.make_preview(data, chart, "passed_legacy"),
        }
        archive_box = (884, 178, 1122, 598)
        empty_crop = previews["empty"].crop(archive_box)
        self.assertNotEqual(empty_crop, previews["dated"].crop(archive_box))
        self.assertNotEqual(previews["dated"].crop(archive_box),
                            previews["legacy"].crop(archive_box))

        archive_gui = self.named(history, "instantTextboxType", "WJP_parliament_history_year_line")
        archive_font = self.font_advances(ROOT.parents[1] / "gfx/fonts/hoi_16mbs.fnt")
        fallback_font = self.font_advances(ROOT / "gfx/fonts/Arial_14s.fnt")
        archive_locales = {}
        for language in ("simp_chinese", "english"):
            archive_locales[language], duplicates = parse_localization((ROOT /
                f"localisation/{language}/TOD_WJP_l_{language}.yml").read_bytes().replace(
                    b"l_english:", b"l_simp_chinese:"))
            self.assertEqual(duplicates, [])
        for language in ("simp_chinese", "english"):
            for key, name in (("WJP_parliament_history_header", "WJP_parliament_history_header"),
                              ("WJP_parliament_history_empty", "WJP_parliament_history_empty")):
                widget = self.named(history, "instantTextboxType", name)
                self.assertLessEqual(
                    self.measured_width(archive_locales[language][key], archive_font, fallback_font),
                    int(one(widget, "maxWidth")), f"{language}/{key}")
        for language in ("simp_chinese", "english"):
            for scenario in ("passed", "passed_legacy"):
                resolved = generator.resolve_preview_state(data, scenario, language)
                self.assertTrue(resolved["archive_visible"])
                for field, name in (("title", "WJP_parliament_history_bill_title"),
                                    ("year", "WJP_parliament_history_year_line"),
                                    ("plan", "WJP_parliament_history_plan_line"),
                                    ("budget", "WJP_parliament_history_budget_line")):
                    widget = self.named(history, "instantTextboxType", name)
                    lines = self.wrap_measured(
                        resolved["history_lines"][field], int(one(widget, "maxWidth")),
                        archive_font, fallback_font)
                    self.assertLessEqual(len(lines) * 20, int(one(widget, "maxHeight")),
                                         f"{language}/{scenario}/{field}")
        self.assertGreaterEqual(int(one(archive_gui, "maxHeight")), 22)

        welcome = self.tree("interface/welcome.gfx")
        welcome_sprite = self.named(welcome, "corneredTileSpriteType", "GFX_welcome_bg")
        self.assertEqual(one(welcome_sprite, "size"), [("x", "180"), ("y", "180")])
        self.assertEqual(one(welcome_sprite, "borderSize"), [("x", "100"), ("y", "100")])
        self.assertEqual(one(welcome_sprite, "tilingCenter"), "yes")
        self.assertTrue((ROOT / one(welcome_sprite, "textureFile")).exists())

    def test_chinese_paragraph_and_panel_copy_fit_native_fallback_fonts(self):
        gui = self.tree("interface/WJP_alliance_parliament.gui")
        page = self.named(gui, "containerWindowType", "WJP_parliament_page_window")
        title = self.named(page, "instantTextboxType", "WJP_parliament_title")
        description = self.named(page, "instantTextboxType", "WJP_parliament_description")
        generator = self.generator()
        data = generator.load_manifest()
        locales, duplicates = parse_localization((ROOT /
            "localisation/simp_chinese/TOD_WJP_l_simp_chinese.yml").read_bytes())
        self.assertEqual(duplicates, [])
        game_font = self.font_advances(ROOT.parents[1] / "gfx/fonts/hoi_20bs.fnt")
        fallback_font = self.font_advances(ROOT / "gfx/fonts/Arial_14s.fnt")
        title_width = self.measured_width(locales["WJP_parliament_title"], game_font, fallback_font)
        self.assertLessEqual(title_width, int(one(title, "maxWidth")))

        paragraph = self.wrap_measured(
            locales["WJP_parliament_description"], int(one(description, "maxWidth")),
            self.font_advances(ROOT.parents[1] / "gfx/fonts/hoi_16mbs.fnt"), fallback_font)
        self.assertLessEqual(len(paragraph), 2)
        self.assertTrue(all(width <= int(one(description, "maxWidth")) for _, width in paragraph))
        self.assertLessEqual(2 * 20, int(one(description, "maxHeight")))

        english, duplicates = parse_localization((ROOT /
            "localisation/english/TOD_WJP_l_english.yml").read_bytes().replace(
                b"l_english:", b"l_simp_chinese:"))
        self.assertEqual(duplicates, [])
        english_title_width = self.measured_width(english["WJP_parliament_title"],
                                                  game_font, fallback_font)
        self.assertLessEqual(english_title_width, int(one(title, "maxWidth")))
        english_paragraph = self.wrap_measured(
            english["WJP_parliament_description"], int(one(description, "maxWidth")),
            self.font_advances(ROOT.parents[1] / "gfx/fonts/hoi_16mbs.fnt"), fallback_font)
        self.assertLessEqual(len(english_paragraph), 2)
        self.assertLessEqual(len(english_paragraph) * 20, int(one(description, "maxHeight")))

        right = self.named(page, "containerWindowType", "WJP_parliament_right_panel")
        rule = self.named(right, "instantTextboxType", "WJP_parliament_rule_summary")
        status = self.named(right, "instantTextboxType", "WJP_parliament_pass_status_line")
        rule_lines = self.wrap_measured(locales["WJP_parliament_rule_summary"],
                                        int(one(rule, "maxWidth")),
                                        self.font_advances(ROOT.parents[1] / "gfx/fonts/hoi_16mbs.fnt"), fallback_font)
        status_text = locales["WJP_parliament_pass_status_line"].replace(
            "[ROOT.WJP_parliament_pass_status]", "当前态度尚未达到通过条件")
        status_lines = self.wrap_measured(status_text, int(one(status, "maxWidth")),
                                          self.font_advances(ROOT.parents[1] / "gfx/fonts/hoi_16mbs.fnt"), fallback_font)
        self.assertLessEqual(len(rule_lines) * 20, int(one(rule, "maxHeight")))
        self.assertLessEqual(len(status_lines) * 20, int(one(status, "maxHeight")))

        right = self.named(page, "containerWindowType", "WJP_parliament_right_panel")
        speaker = self.named(right, "instantTextboxType", "WJP_parliament_speaker")
        action = self.named(right, "instantTextboxType", "WJP_parliament_action_status_label")
        right_font = self.font_advances(ROOT.parents[1] / "gfx/fonts/hoi_16mbs.fnt")
        for key, widget in (("WJP_parliament_speaker", speaker),
                            ("WJP_parliament_rule_summary", rule)):
            lines = self.wrap_measured(english[key], int(one(widget, "maxWidth")),
                                       right_font, fallback_font)
            self.assertLessEqual(len(lines) * 20, int(one(widget, "maxHeight")), key)
        for scenario in generator.preview_scenarios():
            resolved = generator.resolve_preview_state(data, scenario, "english")
            english_copy = resolved["localization"]
            pass_text = english_copy["WJP_parliament_pass_status_line"].replace(
                "[ROOT.WJP_parliament_pass_status]", resolved["pass_status"])
            action_text = english_copy["WJP_parliament_action_status_line"].replace(
                "[ROOT.WJP_parliament_action_status]", resolved["action_status"])
            for key, text, widget in (("pass status", pass_text, status),
                                      ("action status", action_text, action)):
                lines = self.wrap_measured(text, int(one(widget, "maxWidth")),
                                           right_font, fallback_font)
                self.assertLessEqual(len(lines) * 20, int(one(widget, "maxHeight")),
                                     f"{scenario} English {key}")

        left = self.named(page, "containerWindowType", "WJP_parliament_left_panel")
        for party in data["parties"]:
            widget = self.named(left, "instantTextboxType",
                                f"WJP_parliament_party_{party['id']}")
            self.assertLessEqual(
                self.measured_width(english[f"WJP_parliament_party_{party['id']}"],
                                    right_font, fallback_font),
                int(one(widget, "maxWidth")), party["id"])

        center = self.named(page, "containerWindowType", "WJP_parliament_center_panel")
        plan = self.named(center, "instantTextboxType", "WJP_parliament_plan_status")
        budget = self.named(center, "instantTextboxType", "WJP_parliament_budget_status")
        game_font = self.font_advances(ROOT.parents[1] / "gfx/fonts/hoi_16mbs.fnt")
        for key, widget, dynamic_values in (
            ("WJP_parliament_plan_status", plan,
             ("未选择经济方案", "民政派紧缩方案", "国务派法案")),
            ("WJP_parliament_budget_status", budget,
             ("尚无预算支持", "民政预算（未选方案）", "国务预算（未选方案）",
              "民政预算支持方案", "国务预算支持方案", "民政预算，与方案相左", "国务预算，与方案相左")),
        ):
            maximum = int(one(widget, "maxWidth"))
            for dynamic_value in dynamic_values:
                rendered = locales[key].replace(
                    "[ROOT.WJP_parliament_selected_plan]" if key.endswith("plan_status") else
                    "[ROOT.WJP_parliament_budget_backing]", dynamic_value)
                self.assertLessEqual(self.measured_width(rendered, game_font, fallback_font), maximum,
                                     f"{key} clips with {dynamic_value}")
            self.assertGreaterEqual(int(one(widget, "maxHeight")), 22)

        submit_label = self.named(self.named(page, "containerWindowType", "WJP_parliament_right_panel"),
                                  "instantTextboxType", "WJP_parliament_submit_label")
        for lang in ("simp_chinese", "english"):
            path = ROOT / f"localisation/{lang}/TOD_WJP_l_{lang}.yml"
            entries, _ = parse_localization(path.read_bytes().replace(b"l_english:", b"l_simp_chinese:"))
            self.assertLessEqual(self.measured_width(entries["WJP_parliament_submit_button"], game_font,
                                                     fallback_font),
                                 int(one(submit_label, "maxWidth")))

        attitudes, _ = parse_localization((ROOT /
            "localisation/simp_chinese/TOD_WJP_l_simp_chinese.yml").read_bytes())
        for party in ("free_society", "progressive_association",
                      "national_renewal_league", "daido_association"):
            widget = self.named(left, "instantTextboxType", f"WJP_parliament_attitude_{party}")
            maximum = int(one(widget, "maxWidth"))
            for key in ("strong_support", "support", "neutral", "oppose", "strong_oppose"):
                value = attitudes[f"WJP_parliament_attitude_{key}"]
                self.assertLessEqual(self.measured_width(value, game_font, fallback_font), maximum,
                                     f"attitude label clips: {party}/{key}")

    def test_exact_seat_counts_nonoverlap_and_single_source_localization(self):
        generator = self.generator()
        data = generator.load_manifest()
        seats = generator.seat_layout(data)
        self.assertEqual(Counter(s["party"] for s in seats),
                         {"free_society": 124, "progressive_association": 64,
                          "national_renewal_league": 23, "daido_association": 16})
        self.assertEqual(len(seats), 227)
        self.assertEqual(data["total_seats"] // 2 + 1, 114)
        ideologies = (ROOT / "common/ideologies/00_ideologies.txt").read_text(encoding="utf-8-sig")
        for party in data["parties"]:
            color = re.search(r'\b' + party["ideology"] + r'\s*=\s*\{.*?\bcolor\s*=\s*\{\s*(\d+)\s+(\d+)\s+(\d+)\s*\}', ideologies, re.S)
            self.assertIsNotNone(color, party["ideology"])
            self.assertEqual(party["rgb"], [int(v) for v in color.groups()])
        for index, seat in enumerate(seats):
            self.assertGreaterEqual(seat["x"] - generator.DOT_RADIUS, 0)
            self.assertLessEqual(seat["x"] + generator.DOT_RADIUS, generator.CHART_SIZE[0])
            self.assertGreaterEqual(seat["y"] - generator.DOT_RADIUS, 0)
            self.assertLessEqual(seat["y"] + generator.DOT_RADIUS, generator.CHART_SIZE[1])
            for other in seats[index + 1:]:
                self.assertGreater(math.hypot(seat["x"] - other["x"], seat["y"] - other["y"]), 2 * generator.DOT_RADIUS)
        generated = json.loads((generator.ASSET_DIR / "seat_layout.json").read_text(encoding="utf-8"))
        self.assertEqual(generated, seats)
        for lang in ("simp_chinese", "english"):
            path = ROOT / f"localisation/{lang}/TOD_WJP_l_{lang}.yml"
            entries, duplicates = parse_localization(path.read_bytes().replace(b"l_english:", b"l_simp_chinese:"))
            self.assertEqual(duplicates, [])
            self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))
            for party in data["parties"]:
                text = entries["WJP_parliament_party_" + party["id"]]
                self.assertEqual(text, party["names"][lang])
                value = entries["WJP_parliament_seats_" + party["id"]]
                self.assertIn(f'[?WJP_parliament_{party["id"]}_seats|0]', value)
                self.assertIn(f'[?WJP_parliament_{party["id"]}_percent|1]', value)
                leader = data["people"][party["id"] + "_leader"]["names"][lang]
                leader_key = "WJP_parliament_" + party["id"] + "_leader"
                self.assertEqual(entries[leader_key], (f"负责人：{leader}" if lang == "simp_chinese" else f"Leader: {leader}"))
                self.assertIn(leader, entries[leader_key + "_tt"])

    def test_wjp_human_entry_and_independent_page_toggle_close_bindings(self):
        guis = one(self.tree("common/scripted_guis/WJP_alliance_parliament.txt"), "scripted_gui")
        entry = one(guis, "WJP_alliance_parliament_entry")
        page = one(guis, "WJP_alliance_parliament_page")
        self.assertEqual(one(entry, "parent_window_token"), "politics_tab")
        # The 1144px page cannot be hosted to the right of a 550px politics parent.
        # Match SRC_unified_shell: only the entry belongs to the politics tab.
        self.assertNotIn("parent_window_token", dict(page))
        self.assertNotIn("parent_window_name", dict(page))
        for gui in (entry, page):
            self.assertEqual(one(gui, "context_type"), "player_context")
            visible = one(gui, "visible")
            self.assertEqual(one(visible, "tag"), "WJP")
            self.assertEqual(one(visible, "is_ai"), "no")
        flag = one(one(page, "visible"), "has_country_flag")
        click = one(one(entry, "effects"), "WJP_parliament_entry_button_click")
        branch = one(click, "if")
        self.assertEqual(one(one(one(branch, "limit"), "NOT"), "has_country_flag"), flag)
        actions = [key for key, _ in branch if key not in ("limit",)]
        self.assertEqual(actions[:3], ["WJP_parliament_initialize_effect",
                                       "WJP_parliament_bill_maintenance_effect", "set_country_flag"])
        self.assertEqual(one(branch, "set_country_flag"), flag)
        self.assertEqual(one(one(click, "else"), "clr_country_flag"), flag)
        close = one(one(page, "effects"), "WJP_parliament_close_button_click")
        self.assertEqual(one(close, "clr_country_flag"), flag)

    def test_texture_bindings_and_1366_pixel_page_bounds(self):
        sprites = one(self.tree("interface/WJP_alliance_parliament.gfx"), "spriteTypes")
        for _, sprite in sprites:
            texture = one(sprite, "texturefile")
            self.assertTrue((ROOT / texture).exists(), texture)
        gui = one(self.tree("interface/WJP_alliance_parliament.gui"), "guiTypes")
        entry = next(value for kind, value in gui if kind == "containerWindowType" and one(value, "name") == "WJP_parliament_entry_window")
        entry_pos, entry_size = one(entry, "position"), one(entry, "size")
        entry_x, entry_y = int(one(entry_pos, "x")), int(one(entry_pos, "y"))
        self.assertGreaterEqual(entry_x, 0)
        self.assertLessEqual(entry_x + int(one(entry_size, "width")), 550)
        entry_button = next(value for kind, value in entry if kind == "buttonType" and one(value, "name") == "WJP_parliament_entry_button")
        self.assertEqual(one(entry_button, "quadTextureSprite"), "GFX_button_123x34")
        entry_button_pos = one(entry_button, "position")
        self.assertLessEqual(entry_x + int(one(entry_button_pos, "x")) + 123, 460)
        self.assertLessEqual(entry_y + int(one(entry_button_pos, "y")) + 34, 44)
        page = next(value for _, value in gui if one(value, "name") == "WJP_parliament_page_window")
        pos, size = one(page, "position"), one(page, "size")
        self.assertLessEqual(int(one(pos, "x")) + int(one(size, "width")), 1366)
        self.assertLessEqual(int(one(pos, "y")) + int(one(size, "height")), 768)
        self.assertEqual(one(page, "clipping"), "no")
        self.assertEqual((int(one(pos, "x")), int(one(pos, "y"))), (196, 128))
        self.assertEqual((int(one(size, "width")), int(one(size, "height"))), (1144, 620))
        self.assertFalse(any(kind == "instantTextboxType" and
                             one(value, "name") == "WJP_parliament_majority"
                             for kind, value in self.descendants(page)))


if __name__ == "__main__":
    unittest.main()
