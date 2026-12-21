import unittest
from test_wjp_first_stage import Runtime, ROOT, read_script, blocks, first
ACTS = ('simple_insurance','national_social_health','workplace_safety')
class Settlement(unittest.TestCase):
 def select(self,r,name):
  definitions=read_script(ROOT/'common/scripted_localisation/WJP_scripted_localisation.txt')
  body=next(v for k,v in definitions if k=='defined_text' and first(v,'name')==name)
  return next(first(t,'localization_key') for t in blocks(body,'text') if r.condition(first(t,'trigger')))
 def test_32_combinations_and_freeze(self):
  for plan in (1,2):
   for budget in (1,2):
    for mask in range(8):
     with self.subTest(plan=plan,budget=budget,mask=mask):
      r=Runtime(); c=r.country; c.flags.update(('WJP_parliament_bill_passed',f'WJP_economic_plan_{("minsei","kokumu")[plan-1]}',f'WJP_parliament_budget_{("minsei","kokumu")[budget-1]}'))
      for i,a in enumerate(ACTS):
       if mask & (1<<i): r.execute_effect(f'WJP_record_{a}_act_passed_effect')
      r.execute_effect('WJP_parliament_budget_archive_passed_effect')
      for a in ACTS: c.flags.symmetric_difference_update({f'WJP_{a}_act_passed'})
      r.execute_effect('WJP_parliament_budget_archive_passed_effect')
      self.assertEqual(self.select(r,'WJP_settlement_plan'),f'WJP_settlement_plan_{plan}')
      self.assertEqual(self.select(r,'WJP_settlement_budget'),f'WJP_settlement_budget_{budget}')
      self.assertEqual(self.select(r,'WJP_settlement_social'),f'WJP_settlement_social_{mask}')
 def test_unknown_migration_and_guard(self):
  r=Runtime(); c=r.country; r.execute_effect('WJP_parliament_budget_archive_migrate_effect'); self.assertNotIn('WJP_parliament_social_archived',c.flags)
  c.flags.update(('WJP_parliament_bill_passed','WJP_parliament_budget_archived','WJP_simple_insurance_act_passed')); r.execute_effect('WJP_parliament_budget_archive_migrate_effect')
  self.assertEqual(self.select(r,'WJP_settlement_social'),'WJP_settlement_social_1'); self.assertEqual(self.select(r,'WJP_settlement_plan'),'WJP_settlement_unknown'); self.assertEqual(self.select(r,'WJP_settlement_budget'),'WJP_settlement_unknown')
  for a in ACTS:
   r=Runtime(); r.country.tag='USA'; r.execute_effect(f'WJP_record_{a}_act_passed_effect'); self.assertFalse(r.country.flags)
   r.country.tag='WJP'; r.execute_effect(f'WJP_record_{a}_act_passed_effect'); r.execute_effect(f'WJP_record_{a}_act_passed_effect'); self.assertEqual(r.country.flags,{f'WJP_{a}_act_passed'}); self.assertEqual((r.country.pp,r.country.stability,r.country.war_support),(0,0,0))
 def test_resolution_and_repeat(self):
  for attitude,event in ((2,'WJP_parliament.100'),(-2,'WJP_parliament.101')):
   r=Runtime(); c=r.country; c.flags.add('WJP_parliament_bill_active')
   for party in ('free_society','progressive_association','national_renewal_league','daido_association'): c.variables[f'WJP_parliament_{party}_attitude']=attitude
   r.execute_effect('WJP_parliament_bill_resolve_timeout_effect'); self.assertEqual(c.queue,[(event,1)])
   self.assertEqual('WJP_parliament_social_archived' in c.flags,attitude==2)
   before=(set(c.flags),dict(c.variables),list(c.queue),c.pp,c.stability,c.war_support)
   r.execute_effect('WJP_parliament_bill_resolve_timeout_effect'); self.assertEqual(before,(set(c.flags),dict(c.variables),list(c.queue),c.pp,c.stability,c.war_support))
   if attitude==2: r.choose(event,'WJP_parliament.100.a'); self.assertFalse(c.queue)
if __name__ == '__main__': unittest.main()
