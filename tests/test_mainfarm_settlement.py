"""主线刷取失败结算（completed=0）与既有通关结算参数回归。"""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import activity_config as cfg
import mainfarm_routes as mf


class Flow:
    def __init__(self):
        self.calls = []

    def request(self, route, data, timeout=15):
        self.calls.append((route, data))
        if route == 'scene.copyHandler.createSinglePlayerCopy':
            return {'code': 200, 'drops': {'copyId': 123, 'newDrops': [
                {'monsterId': '9001', 'index': 0, 'exp': 12, 'spirit': 34,
                 'item': {'1001': [{'id': '1001', 'count': 2}]}}]}}
        return {'code': 200}


class MainfarmSettlementTests(unittest.TestCase):
    def setUp(self):
        self.scene = {'curRecord': {'p1': {
            'experience': 500, 'hpMax': 1, 'mpMax': 2, 'atk': 3,
            'phyDef': 4, 'reHP': 5, 'reMP': 6}}}
        self.row = {'id': '45', 'consumePointTicket': '0', 'name': '幕山'}

    def run_clear(self, **kwargs):
        flow = Flow()
        with patch.object(mf, 'dungeon_rows', return_value={45: self.row}), \
                patch('time.sleep'):
            result = mf.clear_stage(flow, self.scene, 45, **kwargs)
        return flow, result

    def test_failure_settlement_uses_completed_zero(self):
        flow, result = self.run_clear(failure_settlement=True)
        route, payload = flow.calls[-1]
        self.assertEqual(route, 'scene.copyHandler.syncDropInfoNew')
        self.assertEqual(payload['completed'], 0)
        self.assertNotIn('enterW', payload)
        self.assertEqual(payload['pickExp'], 12)
        self.assertEqual(payload['pickSp'], 34)
        self.assertEqual(len(payload['pickItems']), 1)
        self.assertEqual(result['completed'], 0)
        self.assertTrue(result['failureSettlement'])

    def test_default_success_and_enterw_unchanged(self):
        flow, result = self.run_clear()
        payload = flow.calls[-1][1]
        self.assertEqual(payload['completed'], 1)
        self.assertNotIn('enterW', payload)
        self.assertEqual(result['completed'], 1)
        self.assertFalse(result['failureSettlement'])

        flow, result = self.run_clear(enter_w=True)
        payload = flow.calls[-1][1]
        self.assertEqual(payload['completed'], 1 | 16777216)
        self.assertEqual(payload['enterW'], 1)


class MainlineConfigTests(unittest.TestCase):
    def test_dungeon_rows_read_latest_config(self):
        rows = mf.dungeon_rows()
        self.assertEqual(rows[66]['name'], '魔音幽谷')
        self.assertEqual(len(rows), len(cfg.rows('Dungeon.xml')))

    def test_mainline_levels_and_required_hidden_from_config(self):
        levels = mf.mainline_levels()
        self.assertEqual(levels[0], (66, '魔音幽谷'))
        self.assertEqual([mid for mid, _ in levels], list(range(66, 0, -1)))
        hidden = mf.required_hidden_map()
        self.assertEqual(hidden[9], 1001)
        self.assertEqual(hidden[65], 1051)
        self.assertNotIn(66, hidden)
        self.assertEqual([row['id'] for row in mf.hidden_choices(66)], ['1053'])

    def test_mainline_list_follows_config_table_changes(self):
        data = copy.deepcopy(cfg.load())
        data['tables']['Dungeon.xml'].append({
            'id': '67', 'name': '新主线', 'isHide': '0', 'difficult': '0',
            'fromId': '1053', 'prevId': '1053', 'consumePointTicket': '0'})
        with patch.object(cfg, 'load', return_value=data):
            self.assertEqual(mf.mainline_levels()[0], (67, '新主线'))
            self.assertEqual(mf.required_hidden_map().get(66), 1053)

    def test_clear_stage_accepts_66_from_latest_config(self):
        scene = {'curRecord': {'p1': {
            'experience': 500, 'hpMax': 1, 'mpMax': 2, 'atk': 3,
            'phyDef': 4, 'reHP': 5, 'reMP': 6}}}
        flow = Flow()
        with patch('time.sleep'):
            result = mf.clear_stage(flow, scene, 66, failure_settlement=True)
        self.assertEqual(flow.calls[0][1], {'mid': 66, 'costGem': 0})
        self.assertEqual(flow.calls[-1][1]['completed'], 0)
        self.assertEqual(result['mid'], 66)


if __name__ == '__main__':
    unittest.main()
