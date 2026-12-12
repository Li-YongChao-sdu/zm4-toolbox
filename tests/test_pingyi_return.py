import sys, copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from unittest.mock import patch
from datetime import datetime
import activity_config as cfg

class Pingyi(unittest.TestCase):
    def test_returning_modes_and_shared_free_rules(self):
        data=cfg.pingyi_config()
        self.assertEqual(data['modes'],{'普通':2064,'精英':2065,'噩梦':2066,'地狱':2121})
        self.assertEqual(data['version'],'cg1_20261207_1')
        self.assertEqual(data['deadline'],'2026/12/20-23:59:59')
    def test_deadline_is_from_activity_table(self):
        data=copy.deepcopy(cfg.load())
        for r in data['tables']['Activity.xml']:
            if r['id'] in ('250','251','252','1058'):r['underTime']='2027/01/03-23:59:59'
        with patch.object(cfg,'load',return_value=data):
            self.assertEqual(cfg.page_deadlines()['挑战屏翳'],datetime(2027,1,3,23,59,59))
            self.assertEqual(cfg.pingyi_config()['deadline'],'2027/01/03-23:59:59')
    def test_expiry_boundary(self):
        self.assertTrue(cfg.is_open(1058,datetime(2026,12,10,12)))
        self.assertTrue(cfg.is_open(1058,datetime(2026,12,20,23,59,59)))
        self.assertFalse(cfg.is_open(1058,datetime(2026,12,21)))
    def test_changed_rules_fail_closed(self):
        for key,value in (('consumePointTicket','200'),('dailyCountMax','2'),('shareDungeonID','2121'),('classType','unknown')):
            data=copy.deepcopy(cfg.load())
            next(r for r in data['tables']['Dungeon.xml'] if r['id']=='2121')[key]=value
            with patch.object(cfg,'load',return_value=data):
                with self.assertRaises(RuntimeError):cfg.pingyi_config()
    def test_activity_to_dungeon_mapping_must_match(self):
        data=copy.deepcopy(cfg.load())
        next(r for r in data['tables']['Activity.xml'] if r['id']=='1058')['dungeonId']='9999'
        with patch.object(cfg,'load',return_value=data):
            with self.assertRaises(RuntimeError):cfg.pingyi_config()
    def test_existing_clear_stage_critical_config_matches_official(self):
        from mainfarm_routes import dungeon_rows
        latest={int(r['id']):r for r in cfg.load()['tables']['Dungeon.xml']}
        for mid in (2064,2065,2066,2121):
            for key in ('classType','dailyCountMax','shareDungeonID','consumePointTicket','dropId'):
                self.assertEqual(dungeon_rows()[mid][key],latest[mid][key])
    def test_no_old_screen_date_in_page_builder(self):
        import ast
        p=Path(cfg.__file__).with_name('zm4_toolbox.py')
        tree=ast.parse(p.read_text(encoding='utf-8-sig'))
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ToolBoxApp')
        node=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_build_limited_events_tab')
        self.assertNotIn('"挑战屏翳"] = datetime',ast.get_source_segment(p.read_text(encoding='utf-8-sig'),node))

if __name__=='__main__':unittest.main()
