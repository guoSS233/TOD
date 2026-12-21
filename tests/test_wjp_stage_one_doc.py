"""Document installation checks; fixtures transcribed from the supplied DOCX.

Execute the production Clausewitz blocks through the shared bounded runtime.
"""
import itertools
import re
import unittest
from pathlib import Path
from test_wjp_first_stage import Runtime, ROOT, blocks, first, read_script
from test_sichuan_red_opportunity import descendant_entries, parse_localization, parse_clausewitz

EXPECTED_TEXT = {'WJP_new_year_old_troubles': ('新一年，老麻烦',
                               '联盟建国六十五载，政治上麻烦的问题无非是在党人、藩阀、财界、官僚四者中周旋并往复循环，在一个被四种政治势力撕扯的国家，达成某种各方势力的平衡状态绝非易事，唯有妥善处理，才能行稳致远。'),
 'WJP_han_assembly_election': ('藩会的选举',
                               '所谓的藩会，是在《联盟宪章》中确立下来的协调各藩问题的议院，其前身“强藩会议”自联盟建国前便存在，是联盟历史最为悠久的议院，代表了日本的“政治四天王”之一的藩阀的利益，大久保内阁若要在四天王中先选择其一处理，非藩会莫属。'),
 'WJP_balance_bureaucratic_factions': ('平衡官僚派阀',
                                       '官僚们盘踞在省部中，与藩阀和联盟议会联系较深，为“政治四天王”之二，他们是联盟的行政基石，并且目前联盟深陷“钱荒”难以脱身，保证官僚派系的平衡，是保证内阁平稳度过的关键一招。'),
 'WJP_contact_financial_world': ('联络财界',
                                 '财界，是联盟建立后发展起来的资本主义工商业代表势力，对经济发展有着重大意义，乃“政治四天王”之三，目前联盟深陷“钱荒”，政府的财政支出也需要财界的协力，若无财界，一切经济发展都是空话。'),
 'WJP_closest_alliance_council': ('以及最棘手的联盟议会',
                                  '联盟议会，为民请命之民党人士之阵地，其背后也代表了作为“联盟四天王”之四的党人。他们手上握着联盟立法之大权，且对有司专制之政府态度较为恶劣，解决他们，要动点脑子。'),
 'WJP_set_sail': ('扬帆，启航！', '一切准备就绪，现在，走进联盟的政治生活，在各方势力的纠缠中找出联盟的出路。'),
 'WJP_waiting_for_godot': ('等待戈多', '联盟议会开始审议法案，并非意味着高枕无忧，等待期间，还有很多的事情要做，我们不能轻易闲下来。'),
 'WJP_art_of_politics': ('政治的艺术', '政治者，无非各派系势力平衡罢了，其精髓在于各派的妥协与平衡。不同的策略选择，将会有利于联盟的法案通过。'),
 'WJP_broad_support': ('支持者越多越好', '联盟数十年的政治运行证明了，单一依靠某一政党会派进行执政是极为不妥的，唯有争取尽可能多的支持者，才能解决联盟如今的问题。'),
 'WJP_free_society_strategy': ('自由社更可靠',
                               '如今的联盟议会，作为保守主义代表的自由社掌控着多数的席位，其对于大太政官政府的态度更为宽容，所以，保证单一依靠自由社，才是正确的策略。'),
 'WJP_hiroshima_aftermath': ('广岛事件善后',
                             '广岛抢米烧打事件是今年以来联盟因财荒引发的最大的恶性社会事件，而对广岛事件的善后处理，也极为考验本届大太政官政府的执政能力，若处理不妥，必然会对政府造成极为恶劣的社会影响。'),
 'WJP_support_domain_troops': ('支援地方藩兵',
                               '地方藩兵作为各藩维稳镇爆的第一线，其在广岛事件中是地方警察系统瘫痪后出动面对民众的第一响应势力，支援地方藩兵意义重大，非立刻支援不可。'),
 'WJP_central_relief_grain': ('调用中央赈济粮',
                              '广岛事件就本质而言，是由于财荒之下的国家赈济系统失控与居民收入过低导致的，若要善后，非中央出血不可，唯有调动中央赈济粮，保证均输平准，才能安抚愤怒的民众。'),
 'WJP_steady_improvement': ('稳中向好', '虽然谈不上从根本上解决，但目前而言广岛事件已经平稳，联盟目前已然稳中向好。')}
ORIGINAL_FOCUSES = [[('id', 'WJP_new_year_old_troubles'),
  ('icon', 'GFX_goal_generic_national_unity'),
  ('cost', '1'),
  ('x', '0'),
  ('y', '0'),
  ('completion_reward',
   [('custom_effect_tooltip', 'WJP_first_stage_year_reward_tt'),
    ('hidden_effect', [('WJP_first_stage_reward_year_effect', 'yes')])])],
 [('id', 'WJP_han_assembly_election'),
  ('icon', 'GFX_goal_generic_political_pressure'),
  ('prerequisite', [('focus', 'WJP_new_year_old_troubles')]),
  ('cost', '5'),
  ('x', '-2'),
  ('y', '1'),
  ('completion_reward',
   [('custom_effect_tooltip', 'WJP_first_stage_han_reward_tt'),
    ('hidden_effect', [('WJP_first_stage_reward_han_effect', 'yes')])])],
 [('id', 'WJP_balance_bureaucratic_factions'),
  ('icon', 'GFX_focus_generic_military_academy'),
  ('prerequisite', [('focus', 'WJP_new_year_old_troubles')]),
  ('cost', '4'),
  ('x', '2'),
  ('y', '1'),
  ('completion_reward',
   [('custom_effect_tooltip', 'WJP_first_stage_bureaucrats_reward_tt'),
    ('hidden_effect', [('WJP_first_stage_reward_bureaucrats_effect', 'yes')])])],
 [('id', 'WJP_contact_financial_world'),
  ('icon', 'GFX_goal_generic_construct_civ_factory'),
  ('prerequisite', [('focus', 'WJP_han_assembly_election')]),
  ('prerequisite', [('focus', 'WJP_balance_bureaucratic_factions')]),
  ('cost', '1'),
  ('x', '-1'),
  ('y', '2'),
  ('completion_reward',
   [('custom_effect_tooltip', 'WJP_first_stage_finance_reward_tt'),
    ('hidden_effect', [('WJP_first_stage_reward_finance_effect', 'yes')])])],
 [('id', 'WJP_closest_alliance_council'),
  ('icon', 'GFX_goal_generic_positive_trade_relations'),
  ('prerequisite', [('focus', 'WJP_han_assembly_election')]),
  ('prerequisite', [('focus', 'WJP_balance_bureaucratic_factions')]),
  ('cost', '1'),
  ('x', '1'),
  ('y', '2'),
  ('completion_reward',
   [('custom_effect_tooltip', 'WJP_first_stage_parties_reward_tt'),
    ('hidden_effect', [('WJP_first_stage_reward_parties_effect', 'yes')])])],
 [('id', 'WJP_set_sail'),
  ('icon', 'GFX_goal_generic_build_navy'),
  ('prerequisite', [('focus', 'WJP_contact_financial_world')]),
  ('prerequisite', [('focus', 'WJP_closest_alliance_council')]),
  ('cost', '1'),
  ('x', '0'),
  ('y', '3'),
  ('completion_reward',
   [('custom_effect_tooltip', 'WJP_first_stage_set_sail_reward_tt'),
    ('hidden_effect', [('WJP_first_stage_reward_set_sail_effect', 'yes')])])]]

class DocumentRuntime(Runtime):
    def execute_entries(self, entries, excluded=()):
        # swap_ideas is the only additional engine command used by this feature.
        expanded = []
        for key, value in entries:
            if key == 'swap_ideas' and key not in excluded:
                expanded.extend([('remove_ideas', first(value, 'remove_idea')),
                                 ('add_ideas', first(value, 'add_idea'))])
            else:
                expanded.append((key, value))
        return super().execute_entries(expanded, excluded)


PARTIES = ('free_society', 'progressive_association', 'national_renewal_league', 'daido_association')
# Relative deltas; tuples denote the source's explicit absolute target.
CHANGES = {
    'broad_support': ((0,), 1, 1, 1),
    'free_society_strategy': (1, -1, -1, (-2,)),
    'hiroshima_aftermath': (0, 1, 0, 1),
    'support_domain_troops': (-1, -1, 0, 0),
    'central_relief_grain': (0, 0, 1, 1),
    'steady_improvement': (-1, -1, 1, 1),
}


def snapshot(state):
    return (state.pp, state.stability, state.war_support, set(state.flags),
            dict(state.variables), set(state.ideas), list(state.queue))


class StageOneDocumentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = blocks(read_script(ROOT / 'common/national_focus/WJP.txt'), 'focus_tree')[0]
        cls.focuses = {first(f, 'id'): f for f in blocks(tree, 'focus')}
        cls.loc, cls.duplicates = parse_localization(
            (ROOT / 'localisation/simp_chinese/TOD_WJP_l_simp_chinese.yml').read_bytes())

    def reward(self, runtime, short):
        runtime.execute_entries(blocks(self.focuses['WJP_' + short], 'completion_reward')[0])

    def test_fourteen_titles_and_descriptions_match_source(self):
        self.assertEqual(len(EXPECTED_TEXT), 14)
        self.assertEqual(len(self.focuses), len(EXPECTED_TEXT) + 24)
        self.assertFalse(self.duplicates)
        for key, (title, desc) in EXPECTED_TEXT.items():
            with self.subTest(key=key):
                self.assertEqual(self.loc[key], title)
                self.assertEqual(self.loc[key + '_desc'], desc)
                self.assertLessEqual(len(desc), 203)

    def test_original_six_focus_blocks_unchanged(self):
        for old in ORIGINAL_FOCUSES:
            current = [(key, str(int(value) - 8) if key == 'x' else value)
                       for key, value in self.focuses[first(old, 'id')]]
            self.assertEqual(current, old)

    def test_new_geometry_dependencies_and_strategy_exclusion(self):
        layout = {
            'waiting_for_godot': (0,4,[['set_sail']]),
            'art_of_politics': (-4,5,[['waiting_for_godot']]),
            'broad_support': (-6,6,[['art_of_politics']]),
            'free_society_strategy': (-2,6,[['art_of_politics']]),
            'hiroshima_aftermath': (4,5,[['waiting_for_godot']]),
            'support_domain_troops': (2,6,[['hiroshima_aftermath']]),
            'central_relief_grain': (6,6,[['hiroshima_aftermath']]),
            'steady_improvement': (4,7,[['support_domain_troops'],['central_relief_grain']]),
        }
        tree = blocks(read_script(ROOT / 'common/national_focus/WJP.txt'), 'focus_tree')[0]
        root_id = 'WJP_new_year_old_troubles'
        self.assertEqual(blocks(tree, 'initial_show_position'), [[('focus', root_id)]])
        root_x = int(first(self.focuses[root_id], 'x'))
        self.assertEqual(root_x, 8)
        self.assertTrue(all(int(first(f, 'x')) >= 0 for f in self.focuses.values()))
        for short, (x,y,parents) in layout.items():
            f=self.focuses['WJP_'+short]
            self.assertEqual((int(first(f,'x')) - root_x,int(first(f,'y')),int(first(f,'cost'))),(x,y,2 if short == 'central_relief_grain' else 1))
            self.assertEqual([[v for k,v in b if k=='focus'] for b in blocks(f,'prerequisite')],
                             [['WJP_'+s for s in row] for row in parents])
            excluded=blocks(f,'mutually_exclusive')
            if short in ('broad_support','free_society_strategy'):
                other='free_society_strategy' if short=='broad_support' else 'broad_support'
                self.assertEqual(excluded,[[('focus','WJP_'+other)]])
            else:
                self.assertFalse(excluded)
        selected = [name for name in layout if name != 'free_society_strategy']
        self.assertEqual(sum(int(first(self.focuses['WJP_'+name], 'cost')) for name in selected) * 7, 56)

    def test_waiting_uses_review_history_and_aftermath_uses_actual_riot(self):
        r=DocumentRuntime()
        def available(short):
            block=blocks(self.focuses['WJP_'+short],'available')[0]
            tooltip=blocks(block,'custom_trigger_tooltip')[0]
            return r.condition(blocks(tooltip,'hidden_trigger')[0])
        self.assertFalse(available('waiting_for_godot'))
        r.country.flags.add('WJP_parliament_deliberation_started')
        self.assertFalse(available('waiting_for_godot'))
        r.country.flags.add('WJP_parliament_bill_resolved')
        self.assertFalse(available('waiting_for_godot'))
        r.country.flags.add('WJP_economy_riot_started')
        self.assertFalse(available('hiroshima_aftermath'))
        r.country.flags.add('WJP_economy_riot_applied')
        self.assertTrue(available('hiroshima_aftermath'))
        # The riot branch opens directly after waiting.
        self.assertEqual(len(blocks(self.focuses['WJP_hiroshima_aftermath'],'prerequisite')),1)

    def test_submission_completes_waiting_and_migration_is_idempotent(self):
        r = DocumentRuntime(); state = r.country
        r.execute_effect('WJP_complete_waiting_for_godot_effect')
        self.assertNotIn('WJP_waiting_for_godot', state.completed_focuses)
        state.flags.add('WJP_parliament_deliberation_started')
        r.execute_effect('WJP_complete_waiting_for_godot_effect')
        self.assertNotIn('WJP_waiting_for_godot', state.completed_focuses)
        state.flags.clear(); state.flags.update({'WJP_economy_plan_selected', 'WJP_economy_budget_selected'}); state.completed_focuses.add('WJP_set_sail')
        option = blocks(r.events['WJP_economy.5'], 'option')[0]
        r.execute_entries(blocks(option, 'hidden_effect')[0])
        self.assertIn('WJP_waiting_for_godot', state.completed_focuses)
        self.assertIn('WJP_parliament_deliberation_started', state.flags)
        before = snapshot(state), set(state.active_missions)
        r.execute_effect('WJP_complete_waiting_for_godot_effect')
        r.execute_entries(blocks(option, 'hidden_effect')[0])
        self.assertEqual(before, (snapshot(state), set(state.active_missions)))
        old = DocumentRuntime(); old.country.completed_focuses.add('WJP_set_sail')
        old.country.flags.add('WJP_parliament_deliberation_started')
        old.execute_effect('WJP_first_stage_save_migration_effect')
        self.assertIn('WJP_waiting_for_godot', old.country.completed_focuses)

    def test_all_attitude_changes_bounds_refresh_and_idempotence(self):
        for short, deltas in CHANGES.items():
            for start in itertools.product(range(-2,3), repeat=4):
                r=DocumentRuntime(); s=r.country
                s.flags.add('WJP_parliament_attitudes_initialized')
                for party,n in zip(PARTIES,start):
                    s.variables['WJP_parliament_'+party+'_attitude']=n
                s.variables['WJP_parliament_free_society_seats']=119
                self.reward(r,short)
                expected=[d[0] if isinstance(d,tuple) else max(-2,min(2,n+d))
                          for n,d in zip(start,deltas)]
                actual=[s.variables['WJP_parliament_'+p+'_attitude'] for p in PARTIES]
                self.assertEqual(actual,expected,(short,start))
                self.assertEqual(s.variables['WJP_parliament_supporting_parties'],sum(n>=1 for n in expected))
                self.assertEqual(s.variables['WJP_parliament_extreme_opponents'],sum(n<=-2 for n in expected))
                self.assertEqual(s.variables['WJP_parliament_free_society_seats'],119)
                once=snapshot(s);self.reward(r,short);self.assertEqual(snapshot(s),once)
                self.assertEqual((s.pp,s.stability),(0,0.05 if short=='hiroshima_aftermath' else 0))

    def test_initialization_and_strategies_cannot_both_reward(self):
        for short in CHANGES:
            r=DocumentRuntime();self.reward(r,short)
            initial = (2, -2, -1, 0)
            expected = [d[0] if isinstance(d, tuple) else max(-2, min(2, n+d))
                        for n, d in zip(initial, CHANGES[short])]
            self.assertEqual([r.country.variables['WJP_parliament_'+p+'_attitude'] for p in PARTIES], expected)
            self.assertIn('WJP_parliament_attitudes_initialized',r.country.flags)
        for first_strategy, second in [('broad_support','free_society_strategy'),('free_society_strategy','broad_support')]:
            r=DocumentRuntime();self.reward(r,first_strategy);once=snapshot(r.country)
            self.reward(r,second);self.assertEqual(snapshot(r.country),once)

    def test_political_power_and_waiting_have_exact_once_rewards(self):
        r=DocumentRuntime();before=snapshot(r.country)
        self.reward(r,'waiting_for_godot');self.assertEqual(snapshot(r.country),before)
        self.reward(r,'art_of_politics');self.assertEqual(r.country.pp,100)
        once=snapshot(r.country);self.reward(r,'art_of_politics');self.assertEqual(snapshot(r.country),once)

    def test_relief_modifiers_both_orders_both_initial_ideas_and_absence(self):
        country = blocks(blocks(read_script(ROOT/'common/ideas/WJP_first_stage.txt'),'ideas')[0],'country')[0]
        ideas = dict(country)
        # The old file also contains minister value lists outside this parser's
        # subset. Parse the complete relevant idea block, without altering it.
        original = (ROOT/'common/ideas/WJP_ideas.txt').read_text(encoding='utf-8-sig')
        strike = re.search(r'^\t\tWJP_depression_strike = \{.*?^\t\t\}', original, re.M | re.S).group()
        ideas.update(dict(parse_clausewitz(strike, 'WJP_depression_strike')))
        family={'WJP_depression_strike','WJP_depression_recovery','WJP_depression_stable','WJP_depression_stable_recovery'}
        def modifiers(s):
            active=s.ideas & family;self.assertLessEqual(len(active),1)
            return {k:float(v) for k,v in blocks(ideas[next(iter(active))],'modifier')[0]} if active else None
        for initial in (None,'WJP_depression_strike','WJP_depression_recovery'):
            for order in itertools.permutations(('support_domain_troops','central_relief_grain')):
                r=DocumentRuntime();s=r.country;s.ideas.add('unrelated_spirit')
                if initial:s.ideas.add(initial)
                for short in order:
                    self.reward(r,short)
                    actual=modifiers(s)
                    if initial is None:
                        self.assertIsNone(actual)
                    else:
                        stable='WJP_support_domain_troops_rewarded' in s.flags
                        grain='WJP_central_relief_grain_rewarded' in s.flags
                        self.assertEqual(actual,{'production_factory_max_efficiency_factor': -0.28 if grain or initial.endswith('recovery') else -0.30,
                                                 'production_speed_buildings_factor':-0.10,'stability_factor':-0.09 if stable else -0.10})
                    self.assertIn('unrelated_spirit',s.ideas)
                once=snapshot(s)
                for short in order:self.reward(r,short)
                self.assertEqual(snapshot(s),once)

    def test_new_references_are_localized_and_icons_resolve(self):
        r=DocumentRuntime()
        for key,f in self.focuses.items():
            for name,value in descendant_entries(f):
                if name in ('custom_effect_tooltip','tooltip'):
                    self.assertIn(value,self.loc)
            if first(f, 'icon'):
                icon=first(f,'icon')
                candidates=list((ROOT/'interface').glob('*.gfx'))+list((ROOT.parents[1]/'interface').glob('*.gfx'))
                self.assertTrue(any('"'+icon+'"' in p.read_text(encoding='utf-8-sig',errors='replace') for p in candidates),icon)
        for name,body in r.effects.items():
            if name.startswith('WJP_') and name.endswith('_reward_effect') and name[4:-14] in CHANGES:
                for command,value in descendant_entries(body):
                    if command=='set_country_flag':self.assertIn(value,self.loc)
        for idea in ('WJP_depression_stable','WJP_depression_stable_recovery'):
            self.assertIn(idea,self.loc)
            self.assertIn(idea+'_desc',self.loc)


if __name__ == '__main__':
    unittest.main()
