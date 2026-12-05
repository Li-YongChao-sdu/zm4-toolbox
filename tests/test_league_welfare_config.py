"""Bundled configuration and free-quota contract, no live game calls."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]/'app/src/main/python'
sys.path.insert(0,str(ROOT))
import league_welfare


class LeagueWelfareConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {}
        cls.names = {}
        for name in ('Union','BuffScene','Common'):
            p = next((ROOT/'output_cg1_20260921_1_2').glob('*___'+name+'.xml.json'))
            cls.names[name] = p.name
            cls.data[name] = json.loads(p.read_text(encoding='utf-8-sig'))

    def setUp(self):
        runtime = Path(__file__).parent/'runtime'
        runtime.mkdir(exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=runtime)
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)

    def write_tables(self, relative, overrides=None, only=None):
        root = self.base/relative
        root.mkdir(parents=True,exist_ok=True)
        for name in only or ('Union','BuffScene','Common'):
            data = (overrides or {}).get(name,self.data[name])
            (root/self.names[name]).write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')

    def file_patch(self):
        return patch.object(league_welfare,'__file__',str(self.base/'league_welfare.py'))

    def test_actual_bundled_tables_load_real_shapes_and_quota(self):
        unions,buffs,limit = league_welfare.config()
        self.assertIsInstance(unions,list)
        self.assertIsInstance(buffs,list)
        self.assertEqual(limit,1)  # real 026___Common RECORD.unionBuffDayNum == '1'
        union = next(row for row in unions if row['id']=='1')
        self.assertEqual(union['buffSceneId'],'10001;20001;32053;51017')
        self.assertEqual(next(row for row in buffs if row['id']=='32053')['attributes'],'dropProbability')

    def test_complete_legacy_tables_have_priority_even_with_zero_free_quota(self):
        self.write_tables('output_cg1_20260921_1_2')
        self.write_tables('config_review_20261012_2/decoded',{'Common':{'RECORD':{'unionBuffDayNum':'0'}}})
        with self.file_patch():
            self.assertEqual(league_welfare.config()[2],0)

    def test_incomplete_legacy_directory_falls_back_to_complete_bundle(self):
        self.write_tables('config_review_20261012_2/decoded',only=('Union',))
        self.write_tables('output_cg1_20260921_1_2')
        with self.file_patch():
            self.assertEqual(league_welfare.config()[2],1)

    def test_missing_common_quota_stops_before_any_server_request(self):
        self.write_tables('output_cg1_20260921_1_2',{'Common':{'RECORD':{}}})
        flow = Mock()
        with self.file_patch(), self.assertRaisesRegex(RuntimeError,'Common.unionBuffDayNum'):
            league_welfare.claim_free(flow)
        flow.request.assert_not_called()

    def test_wrong_common_shape_and_negative_quota_are_rejected(self):
        for record in ([], {'unionBuffDayNum':'-1'}, {'unionBuffDayNum':True}, {'unionBuffDayNum':'1.5'}):
            self.write_tables('output_cg1_20260921_1_2',{'Common':{'RECORD':record}})
            with self.file_patch(), self.subTest(record=record), self.assertRaises(RuntimeError):
                league_welfare.config()

    def flow(self, used):
        state = {'used':used,'contribution':400}
        calls = []
        def request(route,body,**kwargs):
            calls.append((route,body))
            if route=='league.leagueHandler.getLeagueInfo1':return {'code':200,'leagueInfo':{'level':1}}
            if route=='league.leagueHandler.getUserLeagueInfo':return {'code':200,'unionBuffDayNum':state['used'],'userInfo':{'totalContribution':state['contribution']}}
            if route=='scene.leagueHandler.getLeagueWelfare':
                state['used'] += 1
                return {'code':200,'unionBuffDayNum':state['used']}
            raise AssertionError('Unexpected resource-changing route: '+route)
        flow = Mock()
        flow.request.side_effect = request
        return flow,state,calls

    def test_reaching_free_limit_never_sends_claim_or_contribution_route(self):
        flow,state,calls = self.flow(1)
        with self.assertRaisesRegex(RuntimeError,'不消耗联盟贡献'):
            league_welfare.claim_free(flow)
        self.assertEqual(state['contribution'],400)
        self.assertEqual([route for route,_ in calls],['league.leagueHandler.getLeagueInfo1','league.leagueHandler.getUserLeagueInfo'])

    def test_free_claim_sends_only_configured_buff_and_no_payment_parameters(self):
        flow,state,calls = self.flow(0)
        before,reply = league_welfare.claim_free(flow)
        self.assertEqual(before['limit'],1)
        self.assertEqual(before['contribution'],400)
        self.assertEqual(calls[-1],('scene.leagueHandler.getLeagueWelfare',{'buffId':32053}))
        self.assertEqual(len(calls),3)
        self.assertEqual(state,{'used':1,'contribution':400})
        self.assertEqual(reply['code'],200)
        with self.assertRaisesRegex(RuntimeError,'不消耗联盟贡献'):
            league_welfare.claim_free(flow)
        self.assertEqual(sum(route=='scene.leagueHandler.getLeagueWelfare' for route,_ in calls),1)

    def test_missing_server_free_counter_does_not_claim(self):
        flow,state,calls = self.flow(None)
        with self.assertRaisesRegex(RuntimeError,'当天Buff次数'):
            league_welfare.claim_free(flow)
        self.assertFalse(any(route=='scene.leagueHandler.getLeagueWelfare' for route,_ in calls))


if __name__=='__main__':
    unittest.main()
