"""Execute the WJP script subset and inspect GUI registration; not an engine test."""
from pathlib import Path
import itertools
import re
import unittest

from test_sichuan_red_opportunity import Comparison, parse_clausewitz

ROOT = Path(__file__).resolve().parents[1]
DOMAINS = ("tosa", "hizen", "buzen", "izumo", "harima")
PREFIX = "WJP_han_assembly_"


def read(path):
    return parse_clausewitz((ROOT / path).read_text(encoding="utf-8-sig"), path)


def one(block, key):
    values = [value for name, value in block if name == key]
    if len(values) != 1:
        raise AssertionError(f"Expected one {key}, found {len(values)}")
    return values[0]


class Country:
    """Small strict interpreter; unsupported commands fail instead of being ignored."""
    def __init__(self):
        self.variables = {}
        self.flags = set()
        self.ideas = set()
        self.leader = "previous"
        self.missions = set()
        self.activation_count = 0
        self.effects = dict(read("common/scripted_effects/WJP_scripted_effects.txt"))

    def number(self, value):
        try:
            return float(value)
        except ValueError:
            return self.variables.get(value, 0)

    def trigger(self, block):
        for key, value in block:
            if key == "NOT":
                result = not self.trigger(value)
            elif key == "OR":
                result = any(self.trigger([entry]) for entry in value)
            elif key == "has_country_flag":
                result = value in self.flags
            elif key == "has_idea":
                result = value in self.ideas
            elif key == "has_active_mission":
                result = value in self.missions
            elif key == "always":
                result = value == "yes"
            elif key == "check_variable":
                name, comparison = value[0]
                actual = self.variables.get(name, 0)
                if isinstance(comparison, Comparison):
                    expected = self.number(comparison.value)
                    result = {">": actual > expected, "<": actual < expected,
                              ">=": actual >= expected, "<=": actual <= expected,
                              "!=": actual != expected, "==": actual == expected}[comparison.operator]
                else:
                    result = actual == self.number(comparison)
            else:
                raise AssertionError(f"Unsupported trigger {key}")
            if not result:
                return False
        return True

    def execute(self, block):
        branch = False
        for key, value in block:
            if key == "if":
                branch = self.trigger(one(value, "limit"))
                if branch:
                    self.execute([(k, v) for k, v in value if k != "limit"])
            elif key == "else_if":
                if not branch and self.trigger(one(value, "limit")):
                    self.execute([(k, v) for k, v in value if k != "limit"])
                    branch = True
            elif key == "else":
                if not branch:
                    self.execute(value)
                branch = False
            elif key in self.effects:
                self.execute(self.effects[key])
            elif key in ("hidden_effect", "WJP"):
                self.execute(value)
            elif key in ("set_variable", "add_to_variable", "subtract_from_variable", "divide_variable"):
                name, operand = value[0]
                amount = self.number(operand)
                old = self.variables.get(name, 0)
                self.variables[name] = {"set_variable": lambda: amount,
                                        "add_to_variable": lambda: old + amount,
                                        "subtract_from_variable": lambda: old - amount,
                                        "divide_variable": lambda: old / amount}[key]()
            elif key == "clear_variable":
                self.variables.pop(value, None)
            elif key == "set_country_flag":
                self.flags.add(value)
            elif key == "add_ideas":
                self.ideas.add(value)
            elif key == "remove_ideas":
                self.ideas.discard(value)
            elif key == "promote_character":
                self.leader = value
            elif key == "activate_mission":
                self.missions.add(value)
                self.activation_count += 1
            elif key in ("add_command_power", "custom_effect_tooltip", "country_event"):
                pass
            else:
                raise AssertionError(f"Unsupported effect {key}")

    def run(self, suffix):
        self.execute(self.effects[PREFIX + suffix + "_effect"])


class HanAssemblyTests(unittest.TestCase):
    def setUp(self):
        self.country = Country()

    def counts(self):
        return tuple(self.country.variables.get("WJP_han_" + side + "_domain_count")
                     for side in ("choshu", "neutral", "satsuma"))

    def test_initial_support_and_saved_influence_survive_initialization(self):
        self.country.run("initialize")
        self.assertEqual(self.counts(), (3, 2, 2))
        self.country.variables["WJP_han_tosa_satsuma"] = 400
        self.country.run("initialize")
        self.assertEqual(self.country.variables["WJP_han_tosa_satsuma"], 400)
        self.assertEqual(self.counts(), (3, 1, 3))

    def test_refresh_exhaustive_votes_and_repeatability(self):
        self.assertIn(PREFIX + "refresh_effect", self.country.effects)
        for votes in itertools.product((-1, 0, 1), repeat=5):
            for domain, vote in zip(DOMAINS, votes):
                self.country.variables[f"WJP_han_{domain}_choshu"] = 10000 + max(vote, 0)
                self.country.variables[f"WJP_han_{domain}_satsuma"] = 10000 + max(-vote, 0)
            self.country.run("refresh")
            expected = (1 + votes.count(1), votes.count(0), 1 + votes.count(-1))
            self.assertEqual(self.counts(), expected)
            self.country.run("refresh")
            self.assertEqual(self.counts(), expected)

    def test_resolution_changes_only_inclination_and_preserves_country_leader(self):
        for incumbent in ("WJP_OZAKI_YUKIO", "WJP_MAKINO_NOBUAKI"):
            self.country = Country()
            self.country.leader = incumbent
            self.country.ideas = {"WJP_han_inclination_satsuma"}
            for side, expected_counts in (("choshu", (6, 0, 1)),
                                          ("satsuma", (1, 0, 6))):
                for domain in DOMAINS:
                    self.country.variables[f"WJP_han_{domain}_choshu"] = 5 if side == "choshu" else 0
                    self.country.variables[f"WJP_han_{domain}_satsuma"] = 5 if side == "satsuma" else 0
                self.country.run("resolve")
                self.assertEqual(self.country.leader, incumbent)
                self.assertEqual(self.country.ideas, {"WJP_han_inclination_" + side})
                self.assertEqual(self.counts(), expected_counts)

            for domain in DOMAINS:
                self.country.variables[f"WJP_han_{domain}_choshu"] = 5
                self.country.variables[f"WJP_han_{domain}_satsuma"] = 5
            previous_ideas = set(self.country.ideas)
            self.country.run("resolve")
            self.assertEqual(self.country.leader, incumbent)
            self.assertEqual(self.country.ideas, previous_ideas)
            self.assertEqual(self.counts(), (1, 5, 1))

    def test_every_influence_decision_refreshes_the_display(self):
        decisions = read("common/decisions/WJP.txt")
        checked = 0
        for category_name, category in decisions:
            if category_name != PREFIX + "legislative_category":
                continue
            for name, decision in category:
                if name == PREFIX + "leadership_resolution":
                    continue
                self.country.run("initialize")
                self.country.execute(one(decision, "complete_effect"))
                v = self.country.variables
                votes = [v[f"WJP_han_{d}_choshu"] - v[f"WJP_han_{d}_satsuma"] for d in DOMAINS]
                self.assertEqual(self.counts(), (1 + sum(x > 0 for x in votes),
                                                 sum(x == 0 for x in votes),
                                                 1 + sum(x < 0 for x in votes)), name)
                checked += 1
        self.assertEqual(checked, 8)

    def test_visible_automatic_mission_repeats_without_resetting_active_countdown(self):
        categories = dict(read("common/decisions/WJP.txt"))
        self.assertIn(PREFIX + "legislative_category", categories)
        mission = one(categories[PREFIX + "legislative_category"], PREFIX + "leadership_resolution")
        self.assertEqual(one(mission, "days_mission_timeout"), "60")
        self.assertEqual(one(mission, "selectable_mission"), "no")
        self.assertFalse(self.country.trigger(one(mission, "available")))
        self.country.leader = "WJP_OZAKI_YUKIO"
        self.country.run("initialize")
        for _ in range(3):
            self.country.run("maintain_mission")
            n = self.country.activation_count
            self.country.run("maintain_mission")
            self.assertEqual(self.country.activation_count, n)
            self.country.missions.remove(PREFIX + "leadership_resolution")
            self.country.execute(one(mission, "timeout_effect"))
            self.assertEqual(self.country.leader, "WJP_OZAKI_YUKIO")
            self.assertEqual(self.counts(), (3, 2, 2))
        self.assertIn(PREFIX + "leadership_resolution", self.country.missions)

    def test_gui_registration_localization_and_dynamic_support_description(self):
        decisions = dict(read("common/decisions/WJP.txt"))
        decision_ids = {
            "domain_budget": "satsuma",
            "central_reserve": "choshu",
            "ship_plan": "satsuma",
            "railway": "choshu",
            "mori_army_meeting": "choshu",
            "shimazu_navy_inspection": "satsuma",
            "audience_east_taikun": "satsuma",
            "audience_ming_envoy": "choshu",
            "leadership_resolution": None,
        }
        self.assertIn(PREFIX + "legislative_category", decisions)
        assembly_decisions = dict(decisions[PREFIX + "legislative_category"])
        self.assertEqual(set(assembly_decisions), {PREFIX + name for name in decision_ids})
        categories = dict(read("common/decisions/categories/WJP_han_assembly.txt"))
        visible_categories = []
        for name, category in categories.items():
            if name.endswith(("economic_category", "general_category")):
                self.assertEqual(one(one(category, "visible"), "always"), "no")
            elif name.endswith("legislative_category"):
                visible_categories.append(name)
        self.assertEqual(visible_categories, [PREFIX + "legislative_category"])
        binding = one(categories[PREFIX + "legislative_category"], "scripted_gui")
        guis = one(read("common/scripted_guis/WJP_han_assembly.txt"), "scripted_gui")
        gui = one(guis, binding)
        self.assertEqual(one(gui, "context_type"), "decision_category")
        window = one(read("interface/WJP_han_assembly.gui"), "guiTypes")
        window = one(window, "containerWindowType")
        self.assertEqual(one(window, "name"), one(gui, "window_name"))
        names = [one(v, "name") for k, v in window if k in ("iconType", "instantTextboxType")]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("WJP_han_gui_support_totals", names)
        self.assertFalse(any(name.startswith("support_") for name in names))
        widgets = {one(v, "text"): v for k, v in window if k == "instantTextboxType"}
        tooltip_pairs = {
            "WJP_han_gui_support_totals": "WJP_han_gui_support_totals_tt",
            "WJP_han_gui_domain_header": "WJP_han_gui_domain_header_tt",
            **{f"WJP_han_gui_{domain}": f"WJP_han_gui_{domain}_tt" for domain in DOMAINS},
        }
        for widget_key, tooltip_key in tooltip_pairs.items():
            self.assertEqual(one(widgets[widget_key], "pdx_tooltip"), tooltip_key)

        gfx_path = ROOT / "interface/WJP_han_assembly.gfx"
        gfx_text = gfx_path.read_text(encoding="utf-8-sig")
        sprite_blocks = re.findall(r'spriteType\s*=\s*\{[^{}]*\}', gfx_text)
        sprites = {one(block, "name"): block for source in sprite_blocks
                   for _, block in parse_clausewitz(source, str(gfx_path))}
        for name, texture in (("GFX_WJP_han_mori_portrait_hook", "gfx/interface/WJP/choshu_crest.png"),
                              ("GFX_WJP_han_shimazu_portrait_hook", "gfx/interface/WJP/satsuma_crest.png")):
            self.assertEqual(one(sprites[name], "texturefile"), texture)
            self.assertTrue((ROOT / texture).is_file(), texture)
        self.assertNotIn("GFX_WJP_han_panel_bar", re.findall(r'name\s*=\s*"([^"\n]+)"', gfx_text))
        for lang in ("english", "simp_chinese"):
            data = (ROOT / f"localisation/{lang}/TOD_WJP_l_{lang}.yml").read_bytes()
            self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
            text = "\n".join(data.decode("utf-8-sig").splitlines())
            keys = set(re.findall(r'^\s*([\w.]+):\d+', text, re.M))
            prediction_choshu = re.search(
                r'^\s*WJP_han_gui_prediction_choshu:0 "(.*)"$', text, re.M).group(1)
            prediction_satsuma = re.search(
                r'^\s*WJP_han_gui_prediction_satsuma:0 "(.*)"$', text, re.M).group(1)
            prediction_tie = re.search(
                r'^\s*WJP_han_gui_prediction_tie:0 "(.*)"$', text, re.M).group(1)
            support_tooltip = re.search(
                r'^\s*WJP_han_gui_support_totals_tt:0 "(.*)"$', text, re.M).group(1)
            if lang == "english":
                self.assertEqual(prediction_choshu, "§JMori family controls the Han Assembly§!")
                self.assertEqual(prediction_satsuma, "§SShimazu family controls the Han Assembly§!")
                self.assertEqual(prediction_tie, "Tie: retain the current Han Assembly inclination")
                self.assertIn("Equal total support retains the current Han Assembly inclination.",
                              support_tooltip)
                self.assertNotRegex(prediction_tie + support_tooltip, r"incumbent|current leader")
            else:
                self.assertEqual(prediction_choshu, "§J毛利家主导藩会§!")
                self.assertEqual(prediction_satsuma, "§S岛津家主导藩会§!")
                self.assertEqual(prediction_tie, "平手，维持当前藩会倾向")
                self.assertIn("双方支持数相同，则维持当前藩会倾向", support_tooltip)
                self.assertNotIn("现任领导人", prediction_tie + support_tooltip)
                self.assertNotIn("现任首脑", prediction_tie + support_tooltip)
            description = re.search(r'^\s*WJP_han_gui_support_totals:0 "(.*)"$', text, re.M).group(1)
            for side in ("choshu", "satsuma", "neutral"):
                self.assertIn(f"[?WJP_han_{side}_domain_count|0]", description)
            self.assertIn("\\n", description)
            for key in ("WJP_han_gui_support_totals", "WJP_han_gui_domain_header",
                        *(f"WJP_han_gui_{domain}" for domain in DOMAINS)):
                value = re.search(rf'^\s*{key}:0 "(.*)"$', text, re.M).group(1)
                self.assertNotIn("(", value, key)
                self.assertNotIn("（", value, key)
            support_tt = re.search(r'^\s*WJP_han_gui_support_totals_tt:0 "(.*)"$', text, re.M).group(1)
            self.assertRegex(support_tt, r"共7藩|7 in total")
            for domain in DOMAINS:
                detail_key = f"WJP_han_gui_{domain}_tt"
                detail = re.search(rf'^\s*{detail_key}:0 "(.*)"$', text, re.M).group(1)
                self.assertIn("[?WJP_han_" + domain + "_choshu|0]", detail)
                self.assertIn("[?WJP_han_" + domain + "_satsuma|0]", detail)
            current_support = re.search(r'^\s*WJP_han_assembly_current_support_tt:0 "(.*)"$', text, re.M).group(1)
            for domain in DOMAINS:
                self.assertIn(f"$WJP_han_gui_{domain}_tt$", current_support)
            title_files = [ROOT / f"localisation/{lang}/TOD_WJP_l_{lang}.yml"]
            if lang == "english":
                title_files.append(ROOT / "localisation/english/TOD_West_Japan_l_english.yml")
            for title_file in title_files:
                title_text = title_file.read_text(encoding="utf-8-sig")
                for name, side in decision_ids.items():
                    value = re.search(rf'^\s*{PREFIX + name}:0 "(.*)"$', title_text, re.M).group(1)
                    if side is None:
                        self.assertNotRegex(value, r"§[JS]")
                    else:
                        code = "J" if side == "choshu" else "S"
                        self.assertTrue(value.startswith("§" + code), (title_file, name))
                        self.assertTrue(value.endswith("§!"), (title_file, name))
            resolution_file = ROOT / f"localisation/{lang}/TOD_WJP_l_{lang}.yml"
            resolution_text = resolution_file.read_text(encoding="utf-8-sig")
            resolution_title = re.search(
                rf'^\s*{PREFIX}leadership_resolution:0 "(.*)"$', resolution_text, re.M).group(1)
            resolution_desc = re.search(
                rf'^\s*{PREFIX}leadership_resolution_desc:0 "(.*)"$', resolution_text, re.M).group(1)
            if lang == "english":
                self.assertEqual(resolution_title, "Han Assembly Predominance")
                self.assertNotRegex(resolution_desc, r"incumbent|current leader")
            else:
                self.assertEqual(resolution_title, "藩会主导权")
                self.assertNotIn("现任领导人", resolution_desc)
                self.assertNotIn("现任首脑", resolution_desc)
            for kind, element in window:
                if kind == "instantTextboxType":
                    self.assertIn(one(element, "text"), keys)


if __name__ == "__main__":
    unittest.main()
