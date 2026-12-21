"""Checks for the localisation defects found in the GitHub merge audit."""

from collections import Counter
from pathlib import Path
import re
import unittest

from test_ming_inheritance import children, event, one, parse_file, walk


ROOT = Path(__file__).resolve().parents[1]
KEY_VALUE = re.compile(r'^\s*([\w.]+):\d*\s*"(.*)"\s*$', re.MULTILINE)


def localisation(path):
    return KEY_VALUE.findall((ROOT / path).read_text(encoding="utf-8-sig"))


class LocalisationIntegrityTests(unittest.TestCase):
    def test_country_keys_have_one_chinese_home(self):
        folder = ROOT / "localisation/simp_chinese"
        owners = {}
        for tag in ("ROC", "GPS", "SRC"):
            path = folder / f"TOD_{tag}_l_simp_chinese.yml"
            data = path.read_bytes()
            self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
            self.assertFalse(b"\r\r\n" in data, path.name)
            for line in data.decode("utf-8-sig").splitlines():
                if not line.strip() or line.lstrip().startswith("#") or line == "l_simp_chinese:":
                    continue
                self.assertRegex(line, r'^\s*[\w.]+:\d*\s*"(?:[^"\\]|\\.)*"\s*(?:#.*)?$')
                key = line.split(":", 1)[0].strip()
                self.assertNotRegex(line, r"§[^a-zA-Z0-9!]")
                self.assertEqual(line.count("§"), 2 * line.count("§!"), key)
                self.assertNotIn(key, owners, key)
                owners[key] = path
        for path in folder.rglob("*.yml"):
            for key, _ in localisation(path):
                match = re.match(r"^(?:POLITICS_|loc_|idea_)?(GPS|ROC|SRC)(?:events\.|[_.]|$)", key)
                if match:
                    self.assertEqual(path.name, f"TOD_{match[1]}_l_simp_chinese.yml", key)
                if key in owners:
                    self.assertEqual(owners[key], path, key)

    def test_roc_decisions_and_shared_character_texts_resolve(self):
        values = dict(localisation("localisation/simp_chinese/TOD_ROC_l_simp_chinese.yml"))
        for category, decisions in parse_file("common/decisions/ROC.txt"):
            self.assertTrue(values.get(category), category)
            for key, block in decisions:
                if isinstance(block, list):
                    self.assertTrue(values.get(key), key)
                    self.assertTrue(values.get(key + "_desc"), key)
        self.assertEqual(values["ROC_idea_XiaMinghan"], "夏明翰")
        self.assertIn("夏明翰", values["ROC_idea_XiaMinghan_desc"])
        self.assertTrue(values["ROC_zhangxiaozhun_commander_desc"])
        for key in values:
            if key.startswith("ROC_idea_gonghejun") and not key.endswith("_desc"):
                self.assertTrue(values.get(key + "_desc"), key)
        src = dict(localisation("localisation/simp_chinese/TOD_SRC_l_simp_chinese.yml"))
        for key in ("SRC_guandongligongdaxue_finance_school", "SRC_northeast_finance_school_established"):
            self.assertTrue(src.get(key), key)
        for tag in ("SRC", "GPS"):
            people = one(parse_file(f"common/characters/{tag}.txt"), "characters")
            for person in ("chen_duxiu", "li_dazhao"):
                role = one(one(people, f"{tag}_{person}"), "country_leader")
                self.assertTrue(src.get(one(role, "desc")), person)

    def test_negotiation_replies_match_the_outcome_and_tooltips(self):
        values = dict(localisation("localisation/simp_chinese/TOD_ROC_l_simp_chinese.yml"))
        for body in children(parse_file("events/hetan.txt"), "country_event"):
            event_id = one(body, "id")
            if not event_id.startswith("ROC_SRC_hetan_event."):
                continue
            for field in ("title", "desc"):
                self.assertTrue(values.get(one(body, field)), event_id)
            for option in children(body, "option"):
                name = one(option, "name")
                self.assertTrue(name.startswith(event_id + "."), name)
                self.assertTrue(values.get(name), name)
                replies = {value for _, field, value in walk(option)
                           if field == "country_event" and isinstance(value, str)}
                if values[name] in ("同意", "拒绝"):
                    expected = "1000" if values[name] == "同意" else "1001"
                    self.assertEqual(replies, {"ROC_SRC_hetan_event." + expected}, name)
        for _, field, value in walk(parse_file("interface/hetan.gui")):
            if field == "pdx_tooltip":
                self.assertTrue(values.get(value), value)
        self.assertIn("未达成共识", values["ROC_SRC_hetan_event.1001.d"])

    def test_negotiation_outcomes_reach_both_countries(self):
        political_flags = {8: 1, 9: 2, 11: 3}
        for number in (8, 9, 10, 11):
            accept, reject = children(event("events/hetan.txt", f"ROC_SRC_hetan_event.{number}"), "option")
            for option, expected in ((accept, []), (reject, ["self", "ROC", "SRC"])):
                extra = [path[-1] if path else "self" for path, key, value in walk(option)
                         if key == "add_to_variable" and ("hetan_ROC_SRC_var_fenqi", "2") in value]
                # One local increment and one in each mutually exclusive partner branch.
                self.assertCountEqual(extra, expected, one(option, "name"))
            if number in political_flags:
                advantage = f"country_flag_ROC_SRC_hetan_zhengzhi_zhizheng_{political_flags[number]}"
                scopes = [path[-1] if path else "self" for path, key, value in walk(accept)
                          if key == "set_country_flag" and value == advantage]
                self.assertCountEqual(scopes, ["ROC", "SRC"] + (["self"] if number == 11 else []))

        for option in children(event("events/hetan.txt", "ROC_SRC_hetan_event.19"), "option"):
            if "ROC_SRC_hetan_jingji_1_lose_tooltip" in children(option, "custom_effect_tooltip"):
                self.assertIn("global_flag_ROC_SRC_hetan_jingji_suoyouzhi_lose", children(option, "set_global_flag"))
        for _, field, block in walk(parse_file("common/on_actions/hetan.txt")):
            if field in ("if", "else_if") and children(block, "add_ideas"):
                idea = one(block, "add_ideas")
                if idea.startswith("idea_ROC_SRC_hetan_"):
                    self.assertIn(("NOT", [("has_idea", idea)]), one(block, "limit"), idea)

    def test_northeast_decisions_stop_when_the_target_is_gone_or_at_war(self):
        category = one(parse_file("common/decisions/ROC.txt"), "ROC_focus_quanguogeming")
        for suffix, target in (("dongbei", "GPS"), ("hongjun", "SRC")):
            decision = one(category, "ROC_decision_geming_" + suffix)
            visible = one(decision, "visible")
            self.assertIn(("country_exists", target), visible)
            self.assertIn(("NOT", [("has_war_with", target)]), visible)
            cancel = one(one(decision, "cancel_trigger"), "OR")
            self.assertIn(("NOT", [("country_exists", target)]), cancel)
            self.assertIn(("has_war_with", target), cancel)

    def test_new_localisation_files_have_utf8_bom(self):
        for path in (
            "localisation/english/TOD_pandoushan_l_english.yml",
            "localisation/simp_chinese/TOD_dongbei_morale_l_simp_chinese.yml",
        ):
            with self.subTest(path=path):
                contents = (ROOT / path).read_bytes()
                self.assertTrue(contents.startswith(b"\xef\xbb\xbf"))
                contents.decode("utf-8-sig")

    def test_src_debug_cancel_and_description_are_distinct(self):
        debug = event("events/SRC_debug_test.txt", "SRC_debug.1")
        description = one(debug, "desc")
        options = children(debug, "option")
        self.assertEqual(description, "SRC_debug.1.d")
        self.assertEqual([one(option, "name") for option in options],
                         ["SRC_debug.1.a", "SRC_debug.1.b", "SRC_debug.1.cancel"])
        self.assertEqual(options[-1], [("name", "SRC_debug.1.cancel")])

        entries = localisation("localisation/simp_chinese/TOD_SRC_l_simp_chinese.yml")
        counts = Counter(key for key, _ in entries)
        values = dict(entries)
        for key in [description, *(one(option, "name") for option in options)]:
            self.assertEqual(counts[key], 1, key)
            self.assertTrue(values[key], key)
        self.assertEqual(values["SRC_debug.1.cancel"], "取消")
        self.assertNotEqual(values[description], values["SRC_debug.1.cancel"])

    def test_any_english_debug_mirror_uses_separate_keys(self):
        entries = [entry for path in (ROOT / "localisation/english").rglob("*.yml")
                   for entry in localisation(path) if entry[0].startswith("SRC_debug.1.")]
        if entries:
            keys = Counter(key for key, _ in entries)
            self.assertEqual(keys["SRC_debug.1.d"], 1)
            self.assertEqual(keys["SRC_debug.1.cancel"], 1)

    def test_roc_national_revolution_category_has_one_correct_label(self):
        key = "ROC_focus_quanguogeming"
        category = one(parse_file("common/decisions/ROC.txt"), key)
        self.assertTrue(children(category, "ROC_decision_geming_qisheng"))
        self.assertEqual([value for name, value in localisation(
            "localisation/simp_chinese/TOD_ROC_l_simp_chinese.yml") if name == key],
            ["全国革命"])

    def test_only_retained_economic_texts_have_localisation(self):
        script = parse_file("common/scripted_localisation/ROC_scripted_localisation.txt")
        definitions = [definition for definition in children(script, "defined_text")
                       if one(definition, "name").startswith("ROC_econ_gui_")]
        self.assertEqual({one(definition, "name") for definition in definitions}, {
            "ROC_econ_gui_minister", "ROC_econ_gui_route",
            "ROC_econ_gui_term_status", "ROC_econ_gui_head_status",
        })
        entries = localisation("localisation/simp_chinese/TOD_ROC_l_simp_chinese.yml")
        keys = {key for key, value in entries if value}
        for _, key, value in walk(script):
            if key == "localization_key":
                self.assertIn(value, keys)


if __name__ == "__main__":
    unittest.main()
