import sys,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from unittest.mock import patch
from datetime import datetime
import activity_config as cfg

class Returns(unittest.TestCase):
    def setUp(self):self.data=copy.deepcopy(cfg.load())
    def extend(self,ids):
        for r in self.data['tables']['Activity.xml']:
            if int(r['id']) in ids:r['underTime']='2026/12/20-23:59:59'
    def test_old_pages_read_latest_deadlines(self):
        self.extend({44,1450,261194})
        with patch.object(cfg,'load',return_value=self.data):
            ends=cfg.page_deadlines()
            for name in ('万圣节','九转炼丹','喂狗粮'):self.assertEqual(ends[name],datetime(2026,12,20,23,59,59))
    def test_past_events_stay_closed(self):
        for name in ('万圣节','九转炼丹','喂狗粮'):
            self.assertFalse(cfg.page_is_open(name,datetime(2026,12,10)))
    def test_halloween_run_not_blocked_by_old_constant(self):
        from halloween_activity import clear_once
        self.extend({44})
        with patch.object(cfg,'load',return_value=self.data):
            with self.assertRaisesRegex(RuntimeError,'免费次数已用完'):
                clear_once(None,{'curRecord':{'copyHistory':[{'id':2035,'num':2}]}},lambda *a:None)
    def test_feed_runtime_check_follows_latest_table(self):
        from feed_dog import FeedDogPage
        self.extend({261194})
        with patch.object(cfg,'load',return_value=self.data):self.assertFalse(FeedDogPage._feed_dog_expired(None))
    def test_new_unknown_activity_does_not_add_page(self):
        self.data['tables']['Activity.xml'].append({'id':'999999','name':'新玩法','underTime':'2026/12/20-23:59:59'})
        with patch.object(cfg,'load',return_value=self.data):self.assertNotIn('新玩法',cfg.page_deadlines())
    def test_moyuan_date_uses_latest_link_and_is_not_cached(self):
        import moyuan_weekly as m
        period=m.load_config()['actId']
        link=next(r for r in self.data['tables']['ZhuXie.xml'] if int(r['ZhuXieNum'])==period)
        aid=int(link['activityId']);self.extend({aid})
        with patch.object(cfg,'load',return_value=self.data):self.assertEqual(m.activity_deadline(),datetime(2026,12,20,23,59,59))
    def test_supported_pages_missing_rows_fail_closed(self):
        self.data['tables']['Activity.xml']=[r for r in self.data['tables']['Activity.xml'] if int(r['id'])!=44]
        with patch.object(cfg,'load',return_value=self.data):
            self.assertEqual(cfg.page_deadlines()['万圣节'],datetime.min)
            self.assertFalse(cfg.page_is_open('万圣节'))

if __name__=='__main__':unittest.main()
