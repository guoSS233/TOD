"""Static checks for display regressions and the WJP/EDO integration.

These contracts inspect game scripts; they do not simulate the HOI4 engine.
"""

from pathlib import Path
import re
import unittest

from test_wjp_first_stage import Runtime


ROOT = Path(__file__).resolve().parents[1]
ORGANIZATIONS = ROOT / "common/military_industrial_organization/organizations"
GENERIC_TEMPLATES = {
    "generic_tank_organization",
    "generic_escort_ship_organization",
    "generic_raider_ship_organization",
    "generic_general_aircraft_organization",
    "generic_artillery_organization",
    "generic_infantry_equipment_organization",
    "generic_motorized_mechanized_organization",
    "generic_armored_car_organization",
}
TOKEN = re.compile(r'#[^\r\n]*|"(?:\\.|[^"\\])*"|[{}=]|[^\s{}=#]+')


def read(path):
    return (ROOT / path).read_text(encoding="utf-8-sig")


def parse_entries(text):
    """Read nested assignments while tolerating bare items in script lists."""
    tokens = [t for t in TOKEN.findall(text) if not t.startswith("#")]

    def group(pos, nested=False):
        result = []
        while pos < len(tokens):
            if tokens[pos] == "}":
                if not nested:
                    raise ValueError("unexpected closing brace")
                return result, pos + 1
            key = tokens[pos]
            if key == "{":
                _, pos = group(pos + 1, True)
                continue
            if pos + 1 >= len(tokens) or tokens[pos + 1] != "=":
                pos += 1
                continue
            if pos + 2 >= len(tokens):
                raise ValueError(f"missing value for {key}")
            if tokens[pos + 2] == "{":
                value, pos = group(pos + 3, True)
            else:
                value, pos = tokens[pos + 2], pos + 3
            result.append((key, value))
        if nested:
            raise ValueError("unclosed brace")
        return result, pos

    entries, _ = group(0)
    return entries


def block(entries, key):
    values = [value for name, value in entries if name == key]
    if len(values) != 1 or not isinstance(values[0], list):
        raise AssertionError(f"expected one block for {key}")
    return values[0]


def evaluate_visible(entries, mio_id, original_tag="JAP", completed_focuses=()):
    """Evaluate just the visibility conditions exercised below, not the HOI4 engine."""
    for key, value in entries:
        if key == "NOT":
            if evaluate_visible(value, mio_id, original_tag, completed_focuses):
                return False
        elif key == "is_military_industrial_organization":
            if mio_id != value:
                return False
        elif key == "FROM":
            if not evaluate_visible(value, mio_id, original_tag, completed_focuses):
                return False
        elif key == "original_tag":
            if original_tag != value:
                return False
        elif key == "has_completed_focus":
            if value not in completed_focuses:
                return False
        elif key == "IF":
            condition = block(value, "limit")
            body = [(name, child) for name, child in value if name != "limit"]
            if (evaluate_visible(condition, mio_id, original_tag, completed_focuses)
                    and not evaluate_visible(body, mio_id, original_tag, completed_focuses)):
                return False
        else:
            raise AssertionError(f"unsupported visibility condition: {key}")
    return True


def localization(path, prefix=None):
    result = {}
    for line in read(path).splitlines():
        match = re.match(r'^\s*([\w.-]+):\d+\s+"(.*)"\s*$', line)
        if match:
            key, value = match.groups()
            if prefix is not None and not key.startswith(prefix):
                continue
            if key in result:
                raise AssertionError(f"duplicate localization key {key} in {path}")
            result[key] = value
    return result


class DisplayRegressionTests(unittest.TestCase):
    def test_politics_lists_only_tod_ideologies(self):
        self.assertIn(("replace_path", '"common/ideologies"'), parse_entries(read("descriptor.mod")))
        groups = []
        for path in (ROOT / "common/ideologies").glob("*.txt"):
            for key, entries in parse_entries(read(path)):
                if key == "ideologies":
                    groups.extend(entries)
        self.assertCountEqual([name for name, _ in groups], (
            "vanguard_socialism", "council_socialism", "moderate_socialism",
            "agroindustrial_socialism", "social_democrat", "liberal_democracy",
            "consociationalism", "conservative_democracy", "authoritarian_oligarchy",
            "leader_despotism", "sacred_revivalism", "national_corporatism",
        ))
        subtypes = [name for _, group in groups for name, _ in block(group, "types")]
        self.assertEqual(len(subtypes), len(set(subtypes)))
        self.assertIn("datonglism_subtype", subtypes)
        self.assertIn("HeZhong_Socialism_subtype", subtypes)
        for directory, field, valid in (
            ("history/countries", "ruling_party", dict(groups)),
            ("common/characters", "ideology", set(subtypes)),
        ):
            for path in (ROOT / directory).glob("*.txt"):
                code = re.sub(r"#[^\n]*", "", read(path))
                for token in re.findall(rf'\b{field}\s*=\s*"?([\w.]+)', code):
                    self.assertIn(token, valid, path.name)

    def test_vanilla_compatibility_does_not_require_extra_parties(self):
        vanilla = r"(?:democratic|fascism|communism|neutrality)"
        references = set()
        for directory in ("common/bop", "common/dynamic_modifiers"):
            for path in (ROOT / directory).glob("*.txt"):
                code = re.sub(r"#[^\n]*", "", read(path))
                self.assertNotRegex(code, rf"\b(?:ideology|has_government)\s*=\s*{vanilla}\b", path.name)
                references.update(re.findall(rf"\b({vanilla}_(?:drift|acceptance))\s*=", code))
        definitions = [key for path in (ROOT / "common/modifier_definitions").glob("*.txt")
                       for key, _ in parse_entries(read(path))]
        for key in references:
            self.assertEqual(definitions.count(key), 1, key)

    def test_russian_revanchism_applies_to_all_opponents(self):
        history = read("history/countries/RUS - eluosidiguo.txt")
        self.assertRegex(history, r"(?s)add_ideas\s*=\s*\{[^}]*\bRUS_fuchouzhuyi\b")
        self.assertRegex(history, r"(?s)add_ideas\s*=\s*\{[^}]*\bRUS_shuailuodezhongyangzhengfu\b")
        self.assertNotRegex(history, r"add_dynamic_modifier\s*=\s*\{\s*modifier\s*=\s*RUS_shuailuodezhongyangzhengfu\b")
        country = block(block(parse_entries(read("common/ideas/RUS_idea.txt")), "ideas"), "country")
        idea = block(country, "RUS_fuchouzhuyi")
        self.assertNotIn("targeted_modifier", dict(idea))
        self.assertCountEqual(
            [(key, float(value)) for key, value in block(idea, "modifier")],
            [("army_attack_factor", 0.05), ("army_defence_factor", 0.03),
             ("mobilization_speed", 0.20), ("surrender_limit", 0.10)],
        )

    def test_legacy_subtype_is_registered_once_outside_the_politics_tab(self):
        categories = block(parse_entries(read("common/idea_tags/00_idea.txt")), "idea_categories")
        owners = [
            (name, values)
            for name, values in categories
            if isinstance(values, list) and ("slot", "TOD_Subtype") in values
        ]
        self.assertEqual(len(owners), 1, "the legacy ideas need exactly one registered slot")
        name, category = owners[0]
        self.assertNotEqual(name, "government")
        self.assertIn(("politics_tab", "no"), category)

    def test_generic_templates_cannot_create_standalone_organizations(self):
        entries = parse_entries((ORGANIZATIONS / "00_generic_organization.txt").read_text(encoding="utf-8-sig"))
        for name in sorted(GENERIC_TEMPLATES):
            with self.subTest(organization=name):
                organization = block(entries, name)
                self.assertIn(("always", "no"), block(organization, "allowed"))
                visible = [value for key, value in organization if key == "visible"]
                self.assertFalse(any(isinstance(value, list) and ("always", "no") in value for value in visible))

    def test_named_includes_override_their_template_country_gate(self):
        named = []
        for path in ORGANIZATIONS.glob("*.txt"):
            if path.name == "00_generic_organization.txt":
                continue
            for name, organization in parse_entries(path.read_text(encoding="utf-8-sig")):
                if not isinstance(organization, list):
                    continue
                includes = [value for key, value in organization if key == "include"]
                if any(value in GENERIC_TEMPLATES for value in includes):
                    named.append(name)
                    with self.subTest(organization=name):
                        self.assertTrue(block(organization, "allowed"))
        self.assertGreater(len(named), 0, "expected named companies to exercise template inheritance")

    def test_existing_generic_instances_are_hidden_without_hiding_named_includes(self):
        entries = parse_entries((ORGANIZATIONS / "00_generic_organization.txt").read_text(encoding="utf-8-sig"))
        for name in sorted(GENERIC_TEMPLATES):
            with self.subTest(organization=name):
                visible = block(block(entries, name), "visible")
                self.assertFalse(evaluate_visible(visible, name))
                self.assertTrue(evaluate_visible(visible, "named_company_using_template"))

        edo = parse_entries((ORGANIZATIONS / "EDO_organization.txt").read_text(encoding="utf-8-sig"))
        child = block(edo, "EDO_tachikawa_organization")
        self.assertIn(("include", "generic_general_aircraft_organization"), child)
        self.assertFalse(any(key == "visible" for key, _ in child))
        inherited = block(block(entries, "generic_general_aircraft_organization"), "visible")
        self.assertTrue(evaluate_visible(inherited, "EDO_tachikawa_organization"))

    def test_named_includes_keep_their_own_visibility_conditions(self):
        entries = parse_entries((ORGANIZATIONS / "JAP_organization.txt").read_text(encoding="utf-8-sig"))
        child = block(entries, "JAP_maizuru_naval_arsenal_organization")
        self.assertIn(("include", "generic_escort_ship_organization"), child)
        visible = block(child, "visible")
        self.assertFalse(evaluate_visible(visible, "JAP_maizuru_naval_arsenal_organization", "ETH"))
        self.assertTrue(evaluate_visible(visible, "JAP_maizuru_naval_arsenal_organization", "ETH",
                                         {"ETH_invite_foreign_industrialists"}))
        self.assertTrue(evaluate_visible(visible, "JAP_maizuru_naval_arsenal_organization", "JAP"))

    def test_wjp_opening_retains_both_local_and_remote_content(self):
        path = "history/countries/WJP - xiribenlianmeng.txt"
        history = read(path)
        self.assertNotRegex(history, r"(?m)^(<<<<<<<|=======|>>>>>>>)")
        self.assertRegex(history, r"(?m)^capital\s*=\s*531\s*$")
        for token in (
            "WJP_depression_strike", "WJP_overseas_japanese_in_sanchen", "WJP_han_inclination_choshu",
            "WJP_difficult_civil_rights_movement", "WJP_hanbatsu_politics",
            "WJP_domain_soldier_system", "WJP_Mori_Motoaki_hog_con",
            "WJP_MORI_FAMILY_LEADER", "WJP_SHIMAZU_FAMILY_LEADER",
        ):
            with self.subTest(token=token):
                self.assertRegex(history, rf"(?m)^\s*(?:recruit_character\s*=\s*)?{token}\s*$")
        ideas = read("common/ideas/WJP_ideas.txt")
        self.assertNotRegex(ideas, r"(?m)^(<<<<<<<|=======|>>>>>>>)")
        for token in ("WJP_rice_unrest", "WJP_tunhuojuqi"):
            self.assertEqual(len(re.findall(rf"(?m)^\s*{token}\s*$", history)), 1, token)
        country = block(block(parse_entries(ideas), "ideas"), "country")
        self.assertEqual(block(country, "WJP_rice_unrest"), [("picture", "WJP_rice_unrest")])
        hoarding = block(country, "WJP_tunhuojuqi")
        self.assertIn(("picture", "great_depression"), hoarding)
        self.assertEqual({k: float(v) for k, v in block(hoarding, "modifier")}, {
            "consumer_goods_factor": 0.10, "production_speed_buildings_factor": -0.10,
        })
        for token in ("WJP_han_inclination_choshu", "WJP_Mori_Motoaki_hog_con"):
            self.assertRegex(ideas, rf"(?m)^\s*{token}\s*=\s*\{{")

    def test_wjp_first_stage_replaces_overlapping_startup_spirits(self):
        events = parse_entries(read("events/WJP_first_stage.txt"))
        replacements = (
            ("WJP_politics.2", "WJP_hanbatsu_politics", "WJP_han_politics"),
            ("WJP_politics.5", "WJP_difficult_civil_rights_movement", "WJP_liberal_movement"),
        )
        for event_id, old_idea, new_idea in replacements:
            with self.subTest(event=event_id):
                matches = [value for key, value in events
                           if key == "country_event" and ("id", event_id) in value]
                self.assertEqual(len(matches), 1)
                option = block(matches[0], "option")
                guarded = block(block(option, "hidden_effect"), "if")
                self.assertIn(("remove_ideas", old_idea), guarded)
                self.assertIn(("add_ideas", new_idea), guarded)
                self.assertLess(guarded.index(("remove_ideas", old_idea)),
                                guarded.index(("add_ideas", new_idea)))

    def test_wjp_transitions_work_with_or_without_remote_startup_spirits(self):
        for remote_present in (False, True):
            with self.subTest(remote_present=remote_present):
                runtime = Runtime()
                ideas = runtime.country.ideas
                ideas.add("WJP_overseas_japanese_in_sanchen")
                if remote_present:
                    ideas.update({"WJP_hanbatsu_politics", "WJP_difficult_civil_rights_movement"})
                for event_id in ("WJP_politics.2", "WJP_politics.5"):
                    runtime.country.queue.append((event_id, 0))
                    runtime.choose(event_id, f"{event_id}.a")
                self.assertTrue({"WJP_han_politics", "WJP_liberal_movement", "WJP_overseas_japanese_in_sanchen"} <= ideas)
                self.assertFalse({"WJP_hanbatsu_politics", "WJP_difficult_civil_rights_movement"} & ideas)

    def test_wjp_transition_tooltips_explain_replacement_in_both_languages(self):
        for language, phrase in (("english", "Replace"), ("simp_chinese", "替换")):
            path = f"localisation/{language}/TOD_WJP_l_{language}.yml"
            strings = localization(path)
            for event_id in ("WJP_politics.2.effect", "WJP_politics.5.effect"):
                with self.subTest(language=language, event=event_id):
                    self.assertIn(phrase, strings[event_id])

    def test_local_names_and_remote_edo_companies_have_one_localization_each(self):
        chinese_path = "localisation/simp_chinese/TOD_WJP_l_simp_chinese.yml"
        english_path = "localisation/english/TOD_Edo_Shogunate_l_english.yml"
        for path in (chinese_path, english_path):
            self.assertNotRegex(read(path), r"(?m)^(<<<<<<<|=======|>>>>>>>)")
        chinese = localization(chinese_path)
        english = localization(english_path)
        self.assertEqual(chinese["WJP_OZAKI_YUKIO"], "尾崎彦太郎")
        self.assertEqual(chinese["WJP_HIRANUMA_KIICHIRO"], "平沼骐一郎")
        self.assertEqual(chinese["WJP_ADACHI_KENZO"], "山道曩一")
        for token in ("POLITICS_WJP_OZAKI_YUKIO_DESC", "WJP_han_assembly_domain_budget", "WJP_new_year_old_troubles"):
            self.assertIn(token, chinese)
        for token in ("EDO_hitachi_organization", "EDO_tachikawa_organization", "EDO_kawasaki_industrial_concern"):
            self.assertIn(token, english)
        self.assertEqual(english["EDO_conservative_democracy"], "Japan")


if __name__ == "__main__":
    unittest.main()
