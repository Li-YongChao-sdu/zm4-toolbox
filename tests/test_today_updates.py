"""2026-12-30 更新内容接入检查：噩梦魔音幽谷、对应日常/支线和元旦礼包。"""
import ast
from datetime import datetime
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import free_activity_gifts
import mainfarm_routes as mf
import zm4_toolbox


class NightmareMoyinTests(unittest.TestCase):
    def test_nightmare_levels_read_from_dungeon_table(self):
        rows = {
            66: {'id': '66', 'name': '魔音幽谷', 'difficult': '0', 'consumePower': '-1'},
            461: {'id': '461', 'name': '噩梦不周山-合体剑', 'difficult': '1', 'consumePower': '-1'},
            602: {'id': '602', 'name': '噩梦金蟾宝宫', 'difficult': '1', 'consumePower': '60'},
            603: {'id': '603', 'name': '噩梦魔音幽谷', 'difficult': '1', 'consumePower': '60'},
            515: {'id': '515', 'name': '噩梦血河池', 'difficult': '1', 'consumePower': '120'},
        }
        with patch.object(mf, 'dungeon_rows', return_value=rows):
            levels = mf.nightmare_levels()
        self.assertEqual(levels[0], (603, '噩梦魔音幽谷', 60))
        self.assertIn((602, '噩梦金蟾宝宫', 60), levels)
        self.assertIn((515, '噩梦血河池', 120), levels)
        self.assertNotIn(461, [mid for mid, _, _ in levels])
        self.assertNotIn(66, [mid for mid, _, _ in levels])

    def test_daily_task_dynamic_route_for_moyin(self):
        defs = {
            20056: {'dailyTaskType': '0', 'taskType': '0',
                    'dungeonId': '603', 'targetId': '603', 'targetNum': '1'},
            20052: {'dailyTaskType': '0', 'taskType': '0',
                    'dungeonId': '515', 'targetId': '516', 'targetNum': '1'},
            20054: {'dailyTaskType': '0', 'taskType': '9',
                    'dungeonId': '601', 'targetId': '-1', 'targetNum': '-1'},
        }
        routes = zm4_toolbox.daily_task_dynamic_routes(defs, {603, 515, 601})
        self.assertEqual(routes, {20056: ((603, True),)})

    def test_moyin_side_routes(self):
        rows = {
            66: {'id': '66', 'name': '魔音幽谷', 'consumePointTicket': '0',
                 'ticket': '', 'isHide': '0', 'difficult': '0', 'consumePower': '-1',
                 'fromId': '1051', 'prevId': '1051', 'specialDoor': '0'},
            1053: {'id': '1053', 'name': '魔音幽谷-BOSS', 'consumePointTicket': '0',
                   'ticket': '', 'isHide': '1', 'difficult': '0', 'consumePower': '-1',
                   'fromId': '66', 'prevId': '-1', 'specialDoor': '0', 'bossId': '4283'},
            603: {'id': '603', 'name': '噩梦魔音幽谷', 'consumePointTicket': '0',
                  'ticket': '', 'isHide': '1', 'difficult': '1', 'consumePower': '60',
                  'fromId': '603', 'prevId': '1053', 'specialDoor': '0', 'bossId': '90206'},
        }
        with patch.object(mf, 'dungeon_rows', return_value=rows):
            self.assertEqual(mf.side_clear_route(66, 1053, 4)['stages'],
                             [(66, True), (1053, False)])
            self.assertEqual(mf.boss_clear_route(603, 90206, 1)['stages'], [(603, False)])


class NightmarePowerTests(unittest.TestCase):
    def test_power_hint_uses_actual_stamina(self):
        class Label:
            def __init__(self):
                self.text = ""

            def config(self, **kwargs):
                self.text = kwargs.get("text", self.text)

        app = type("App", (), {})()
        app.lbl_nm_power = Label()
        app.lbl_nm_limit = Label()
        zm4_toolbox.ToolBoxApp._update_nm_power(app, 3000)
        self.assertEqual(app.lbl_nm_power.text, "当前体力: 3000")
        self.assertIn("60体力关可打 50 次", app.lbl_nm_limit.text)
        self.assertIn("120体力关可打 25 次", app.lbl_nm_limit.text)
        zm4_toolbox.ToolBoxApp._update_nm_power(app, 720)
        self.assertIn("60体力关可打 12 次", app.lbl_nm_limit.text)

    def test_nightmare_times_not_capped_at_ten(self):
        source = (ROOT / "zm4_toolbox.py").read_text(encoding="utf-8-sig")
        self.assertNotIn("60体力关: 最多10次", source)
        self.assertNotIn("120体力关: 最多5次", source)
        self.assertIn("ttk.Spinbox(setting_frame, from_=1, to=100, textvariable=self.var_nm_times", source)


class ChallengeXingtianTests(unittest.TestCase):
    def test_xingtian_tab_is_built_in_limited_events(self):
        tree = ast.parse((ROOT / 'zm4_toolbox.py').read_text(encoding='utf-8-sig'))
        app = next(n for n in tree.body
                   if isinstance(n, ast.ClassDef) and n.name == 'ToolBoxApp')
        method = next(n for n in app.body
                      if isinstance(n, ast.FunctionDef) and n.name == '_build_limited_events_tab')
        calls = [node for node in ast.walk(method)
                 if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Attribute)
                 and node.func.attr == '_build_xingtian_tab']
        self.assertTrue(calls, '挑战刑天页面必须挂到限时活动页')


class SuperGiftTabTests(unittest.TestCase):
    def test_super_gift_has_two_subtabs(self):
        source = (ROOT / "super_gift.py").read_text(encoding="utf-8-sig")
        self.assertIn("tabs.add(paid_page, text='灵魂超值礼包')", source)
        self.assertIn("tabs.add(free_page, text='免费节日礼包')", source)
        self.assertIn("build_panel(app, free_page, state", source)


class NewYearGiftTests(unittest.TestCase):
    def test_2027_new_year_gift_is_eligible(self):
        gift = {
            'id': '1471', 'name': '2027元旦礼包', 'type': '6',
            'shelfTime': '2017/8/29-00:00:00', 'underTime': '2027/1/1-23:59:59',
            'week': '0;1;2;3;4;5;6', 'isNeedCode': '-1', 'receiveNum': '1',
            'propId': '199000337',
        }
        rows = free_activity_gifts.eligible_gifts(
            [gift], now=datetime(2026, 12, 30, 12, 0), rewards={})
        self.assertEqual([row['id'] for row in rows], ['1471'])
        self.assertEqual(rows[0]['_expected_items'], {199000337: 1})


if __name__ == '__main__':
    unittest.main()
