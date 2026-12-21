"""Country colours and portraits loaded from TOD's 1936 setup."""

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import re
import struct
import unittest

from test_roc_postwar_tree import named_scopes, one_scope, scalar
from test_ming_inheritance import children, one, parse_file, walk


ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("BLT", "NOR", "DEN", "BLR", "ROM")


def read(path):
    return (ROOT / path).read_text(encoding="utf-8-sig")


def portrait(tag, character):
    body = one_scope(read(f"common/characters/{tag}.txt"), character)
    civilian = one_scope(one_scope(body, "portraits"), "civilian")
    return scalar(civilian, "large").strip('"')


class CountryDisplayTests(unittest.TestCase):
    def test_baku_has_one_map_colour_and_matching_ui_and_fallback(self):
        colours = one_scope(read("common/countries/colors.txt"), "AZR")
        for key in ("color", "color_ui"):
            values = re.findall(rf"(?m)^\s*{key}\s*=\s*rgb\s*\{{([^}}]*)\}}", colours)
            self.assertEqual([v.split() for v in values], [["255", "55", "55"]])
        tag_file = read("common/country_tags/00_countries.txt")
        country = scalar(tag_file, "AZR").strip('"')
        self.assertEqual(one_scope(read("common/" + country), "color").split(), ["255", "55", "55"])

    def test_countries_recruit_their_own_leaders_and_use_historical_portraits(self):
        expected = {
            "RIN_guominyihui": "RIN/RIN_guominyihui.png",
            "BLT_Bermondt_Avalov": "BLT/Portrait_BLT_Bermondt_Avalov.png",
            "BLR_Provisional_Committee": "Europe/Portrait_Europe_Generic_1.dds",
            "ROM_Constantin_Argetoianu": "Europe/Portrait_Europe_Generic_1.dds",
            "NOR_Johan_Nygaardsvold": "NOR/NOR_Johan_Nygaardsvold.png",
            "DEN_Thorvald_Stauning": "DEN/DEN_Thorvald_Stauning.png",
        }
        hashes = set()
        for character, image in expected.items():
            tag = character[:3]
            ref = portrait(tag, character)
            self.assertEqual(ref, "gfx/leaders/" + image)
            if image.endswith(".png"):
                digest = sha256((ROOT / ref).read_bytes()).digest()
                self.assertNotIn(digest, hashes, character)
                hashes.add(digest)
            histories = list((ROOT / "history/countries").glob(f"{tag}*.txt"))
            self.assertTrue(histories, tag)
            for path in histories:
                setup = read(path)
                self.assertIn(character, re.findall(r"(?m)^\s*recruit_character\s*=\s*(\w+)", setup))
                self.assertFalse(named_scopes(setup, "create_country_leader"), path)

    def test_selection_leader_matches_initial_government(self):
        leaders = {
            "BLT": "BLT_Bermondt_Avalov",
            "BLR": "BLR_Provisional_Committee",
            "ROM": "ROM_Constantin_Argetoianu",
            "NOR": "NOR_Johan_Nygaardsvold",
            "DEN": "DEN_Thorvald_Stauning",
            "RIN": "RIN_guominyihui",
            "AZR": "AZR_Sverdlov",
        }
        for tag, leader in leaders.items():
            db = one(parse_file(f"common/characters/{tag}.txt"), "characters")
            roles = [one(role, "ideology") for role in children(one(db, leader), "country_leader")]
            histories = list((ROOT / "history/countries").glob(f"{tag}*.txt"))
            self.assertTrue(histories, tag)
            for path in histories:
                with self.subTest(path=path.name):
                    history = parse_file(path)
                    ideology = one(one(history, "set_politics"), "ruling_party") + "_subtype"
                    self.assertIn(ideology, roles)
                    effects = [(k, v) for _, k, v in walk(history)]
                    keys = [k for k, _ in effects]
                    self.assertLess(effects.index(("recruit_character", leader)), keys.index("set_politics"))
                    self.assertLess(keys.index("set_politics"), keys.index("promote_character"))
                    if len(roles) == 1:
                        self.assertEqual(one(history, "promote_character"), leader)
                    else:
                        promoted = one(one(history, leader), "promote_character")
                        self.assertEqual(one(promoted, "ideology"), ideology)

    def test_wallachia_keeps_all_parties_and_their_candidates(self):
        history = parse_file("history/countries/ROM.txt")
        recruits = children(history, "recruit_character")
        self.assertEqual(len(set(recruits)), 9)
        self.assertNotIn("ROM_Carol_II", recruits)
        db = one(parse_file("common/characters/ROM.txt"), "characters")
        roles = [one(r, "ideology") for name in recruits for r in children(one(db, name), "country_leader")]
        self.assertEqual(len(roles), 12)
        self.assertEqual(len(set(roles)), 12)
        self.assertIn("consociationalism_subtype", roles)

    def test_all_character_names_resolve_once_in_loadable_chinese_files(self):
        strings = defaultdict(list)
        for path in (ROOT / "localisation/simp_chinese").rglob("*.yml"):
            self.assertTrue(path.name.endswith("_l_simp_chinese.yml"), path)
            self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbfl_simp_chinese:"), path)
            for key, value in re.findall(r'(?m)^[ \t]*([^\s#:"]+):[ \t]*\d*[ \t]*"([^\n]*)"', read(path)):
                strings[key].append(value)
        pinyin = {"TAC_HAO_YU": "Hao Yu", "TAC_QIAO_BIN": "Qiao Bin", "TAC_YAN_JIAN": "Yan Jian"}
        def display(name):
            seen = set()
            while not re.search(r"[\u3400-\u9fff]", name):
                self.assertNotIn(name, seen)
                seen.add(name)
                self.assertEqual(len(strings[name]), 1, name)
                value = strings[name][0]
                if name in pinyin:
                    self.assertEqual(value, pinyin[name])
                    return value
                if not re.fullmatch(r"\$\w+\$", value):
                    self.assertRegex(value, r"[\u3400-\u9fff]", name)
                    return value
                name = value[1:-1]
            return name

        defined = set()
        for path in (ROOT / "common/characters").glob("*.txt"):
            for db in children(parse_file(path), "characters"):
                for token, character in db:
                    if not token or not isinstance(character, list):
                        continue
                    self.assertNotIn(token, defined)
                    defined.add(token)
                    name = next(iter(children(character, "name")), token)
                    label = display(name)
                    for advisor in children(character, "advisor"):
                        for key in children(advisor, "idea_token"):
                            self.assertEqual(display(key), label, (token, key))
        self.assertTrue(set(pinyin).issubset(defined))
        for path in (ROOT / "history/countries").glob("*.txt"):
            for _, k, v in walk(parse_file(path)):
                if k == "recruit_character" and isinstance(v, str):
                    self.assertIn(v, defined, (path.name, v))

    def test_restored_biographies_and_interface_text(self):
        text = "\n".join(read(p) for p in (ROOT / "localisation/simp_chinese").rglob("*.yml"))
        strings = dict(re.findall(r'(?m)^[ \t]*([\w.]+):\d*[ \t]*"(.*)"', text))
        for tag, leader in (
            ("BLT", "BLT_Bermondt_Avalov"), ("BLR", "BLR_Provisional_Committee"),
            ("STG", "STG_yi_xinhui"), ("YZR", "YZR_song_ziwen"),
        ):
            db = one(parse_file(f"common/characters/{tag}.txt"), "characters")
            key = one(one(one(db, leader), "country_leader"), "desc")
            value = strings[key]
            if re.fullmatch(r"\$\w+\$", value):
                value = strings[value[1:-1]]
            if tag == "BLR":
                self.assertEqual(strings[leader], "白俄罗斯-立陶宛临时委员会")
                self.assertIn("临时委员会", value)
            else:
                self.assertIn(strings[leader].split("·")[-1], value, leader)
        for key in ("MNG_party_up_btn_tt", "MNG_zaisiyurong_xiaoguo", "army_chief",
                    "mobilization_laws", "limited_conscription", "civilian_economy",
                    "PRU_Dolores_Cacuango", "UKR_jifaqianneng_desc", "SIB_Andrei_Stepanovich_Bakic",
                    "MNG_damingjungguan", "STG_xinshumiyuan_desc", "POLITICS_PEOPLES_CONGRESS_NAME"):
            self.assertRegex(strings[key], r"[\u3400-\u9fff]", key)

    def test_red_army_historical_recruits_have_names_and_army_portraits(self):
        recruits = children(parse_file("history/countries/SRC - hongjun.txt"), "recruit_character")
        db = one(parse_file("common/characters/SRC.txt"), "characters")
        labels = read("localisation/simp_chinese/TOD_SRC_l_simp_chinese.yml")
        for token, name, plan, supply in (("SRC_dong_zhentang", "董振堂", "3", "2"),
                                          ("SRC_zhao_shangzhi", "赵尚志", "2", "1")):
            self.assertEqual(recruits.count(token), 1)
            person = one(db, token)
            self.assertEqual(one(person, "name"), token)
            role = one(person, "corps_commander")
            self.assertEqual(one(role, "planning_skill"), plan)
            self.assertEqual(one(role, "logistics_skill"), supply)
            self.assertRegex(labels, rf'(?m)^\s*{token}:\d*\s*"{name}"')
            ref = one(one(one(person, "portraits"), "army"), "large")
            self.assertEqual(ref, f"gfx/leaders/SRC/{token}.png")
            data = (ROOT / ref).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", data[16:24]), (156, 210))

    def test_legacy_officers_and_emergency_leaders_keep_their_names(self):
        sources = [ROOT / "events/Turkey.txt"]
        for tag in ("FRL", "USA", "GRE", "HDF", "LAB", "MES", "SAX"):
            sources.extend((ROOT / "history/countries").glob(tag + "*.txt"))
        labels = read("localisation/simp_chinese/TOD_TUR_l_simp_chinese.yml")
        definitions = {"create_country_leader", "create_navy_leader", "create_corps_commander",
                       "create_field_marshal"}
        for source in sources:
            for path, k, name in walk(parse_file(source)):
                if k != "name" or not path or path[-1] not in definitions:
                    continue
                if source.name == "Turkey.txt" and not re.search(r"[\u3400-\u9fff]", name):
                    self.assertRegex(labels, rf'(?m)^\s*{re.escape(name)}:\d*\s*"[^"]*[\u3400-\u9fff]')
                else:
                    self.assertRegex(name, r"[\u3400-\u9fff]", source)

    def test_baltic_successors_do_not_reuse_the_governor(self):
        history = read("history/countries/BLT.txt")
        self.assertEqual(scalar(history, "promote_character"), "BLT_Bermondt_Avalov")
        leaders = re.findall(r"(?m)^\s*recruit_character\s*=\s*(BLT_\w+)", history)
        self.assertEqual(len({portrait("BLT", key) for key in leaders}), 3)

    def test_existing_portraits_and_advisor_icons(self):
        for tag in ("FCG", "FEA", "FWA", "MEX", "MOR", "SAR"):
            data = read(f"common/characters/{tag}.txt")
            image = scalar(one_scope(data, "civilian"), "large").strip('"')
            self.assertTrue((ROOT / image).is_file(), image)
        frl = read("common/characters/FRL-luyisianna.txt")
        for name in ("george_marshall", "Henry_Arnold"):
            self.assertEqual(scalar(one_scope(frl, "FRL_" + name), "small").strip('"'),
                             "GFX_idea_" + name.lower())
        self.assertEqual(portrait("GER", "GER_Heinrich_Brandler"),
                         "gfx/leaders/Europe/portrait_europe_generic_6.dds")
        history = read("history/countries/GER - deguo.txt")
        self.assertIn("GFX_portrait_GER_heinrich_brandler", one_scope(history, "GER_Heinrich_Brandler"))

    def test_scandinavian_histories_select_their_own_leaders(self):
        for tag, leader, desc, display_name, loc in (
            ("NOR", "NOR_Johan_Nygaardsvold", "NOR_Johan_Nygaardsvold_desc", "约翰·尼高斯沃尔", "NOR"),
            ("DEN", "DEN_Thorvald_Stauning", "POLITICS_THORVALD_STAUNING_DESC", "索瓦尔德·斯陶宁", "DEN_Denmark"),
        ):
            character = one_scope(read(f"common/characters/{tag}.txt"), leader)
            self.assertEqual(scalar(character, "name"), leader)
            strings = read(f"localisation/simp_chinese/TOD_{loc}_l_simp_chinese.yml")
            self.assertRegex(strings, rf'(?m)^{leader}:\d*\s*"{display_name}"')
            self.assertRegex(strings, rf'(?m)^{desc}:\d*\s*"{display_name}')
            self.assertEqual(scalar(one_scope(character, "country_leader"), "desc").strip('"'), desc)
            for path in (ROOT / "history/countries").glob(f"{tag}*.txt"):
                setup = read(path)
                self.assertEqual(scalar(setup, "recruit_character"), leader)
                self.assertEqual(scalar(setup, "promote_character"), leader)
                self.assertLess(setup.index("recruit_character"), setup.index("promote_character"))

    def test_leader_names_and_descriptions_have_one_chinese_source(self):
        keys = Counter()
        for path in (ROOT / "localisation/simp_chinese").rglob("*.yml"):
            keys.update(re.findall(r"(?m)^\s*([\w.]+):\d*\s*\"[^\"\n]+", read(path)))
        for tag in (*TARGETS, "AZR", "RIN"):
            sources = [read(f"common/characters/{tag}.txt")]
            sources.extend(read(p) for p in (ROOT / "history/countries").glob(f"{tag}*.txt"))
            for source in sources:
                for key in re.findall(r'(?m)^\s*(?:name|desc)\s*=\s*"?(\w+)"?\s*$', source):
                    self.assertEqual(keys[key], 1, key)
