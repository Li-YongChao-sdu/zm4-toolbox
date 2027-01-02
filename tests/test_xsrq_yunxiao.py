"""凶兽入侵与云霄预热签到：配置、请求边界与重登核验回归。"""
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import activity_config as cfg
import xiongshou_activity as xs
import yunxiao_sign as yx


class Flow:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.disconnected = False

    def request(self, route, payload, timeout=15):
        self.calls.append((route, payload))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def disconnect(self):
        self.disconnected = True


class FakeApp:
    def __init__(self, connections):
        self.client = object()
        self.current_save = {'index': 3, 'name': '测试存档'}
        self.connections = list(connections)
        self.logs = []

    def _connect_and_enter(self, slot, expected_client=None):
        flow, entry, scene = self.connections.pop(0)
        return flow, entry, scene

    def _log(self, message):
        self.logs.append(message)


def base_scene():
    return {
        'user': {'gem': 15, 'usedGem': 53485, 'yxSign': {}},
        'curRecord': {
            '_id': 'save',
            'p1': {'experience': 7317367, 'hpMax': 6060, 'mpMax': 1115, 'atk': 699,
                   'phyDef': 108, 'reHP': 8, 'reMP': 6},
            'itemsBag': {'itemCount': 150, 'items': [{'id': 150100001, 'count': 7}]},
            'copyHistory': [{'id': 47, 'num': 1, 'level': 1}],
        },
    }


def activity_drop(monster='800901', index=52, instance='800901521973000070'):
    return {'monsterId': monster, 'index': index, 'da': 1, 'exp': 0, 'spirit': 0,
            'item': {'197300007': [instance]}}


class ConfigTests(unittest.TestCase):
    def test_new_config_dates_and_tables(self):
        self.assertEqual(cfg.load()['version'], 'cg1_20261228_1')
        deadlines = cfg.page_deadlines()
        self.assertEqual(deadlines['凶兽入侵'], datetime(2027, 1, 20, 23, 59, 59))
        self.assertEqual(deadlines['云霄预热签到'], datetime(2027, 1, 20, 23, 59, 59))
        self.assertTrue(cfg.is_open(560, datetime(2026, 12, 24, 19, 40)))
        self.assertTrue(cfg.is_open(1465, datetime(2026, 12, 24, 19, 40)))
        self.assertFalse(cfg.is_open(1465, datetime(2026, 12, 23, 0, 0, 0)))
        self.assertTrue(cfg.is_open(1465, datetime(2026, 12, 23, 0, 0, 1)))
        self.assertFalse(cfg.is_open(560, datetime(2027, 1, 21)))

    def test_xiongshou_config_from_tables(self):
        data = xs.config()
        self.assertEqual(data['version'], 'cg1_20261228_1')
        self.assertEqual(data['max'], 3)
        self.assertEqual(data['monsterIds'], {'800101', '800201', '800301', '800401', '800501',
                                              '800601', '800701', '800801', '800901'})
        self.assertEqual(len(data['choices']), 82)
        self.assertEqual(data['choices'][0]['chance'], 0.1)
        by_mid = {row['mid']: row for row in data['choices']}
        self.assertEqual(by_mid[47]['monsterId'], '800901')
        self.assertEqual(by_mid[17]['monsterId'], '800101')

    def test_yunxiao_config_from_tables(self):
        data = yx.config()
        self.assertEqual(data['version'], 'cg1_20261228_1')
        self.assertEqual(data['targetNum'], 10)
        self.assertEqual(data['buPropId'], 105200007)
        self.assertEqual(data['boxPropId'], 199400038)
        self.assertEqual(len(data['rows']), 28)
        self.assertEqual(data['rows'][0], {'id': 1, 'signTime': '2026/12/24',
                                           'propId': 150100001, 'num': 1, 'title': '12.24'})
        self.assertEqual(data['rows'][-1]['signTime'], '2027/01/20')

    def test_yunxiao_config_normalizes_january_dates(self):
        data = yx.config()
        by_date = {row['signTime']: row for row in data['rows']}
        self.assertIn('2027/01/01', by_date)
        self.assertEqual(by_date['2027/01/01']['id'], 9)
        self.assertEqual(by_date['2027/01/01']['propId'], 105300016)
        self.assertNotIn('2027/1/1', by_date)


class XiongshouTests(unittest.TestCase):
    def setUp(self):
        self.cfg = xs.config()
        self.scene = base_scene()
        self.entry = {'record': {'dungeonActivityCnt': 0}}

    def test_pick_dungeon_defaults_to_highest_enterable_mainline(self):
        slot3 = [{'id': 65, 'num': 1}, {'id': 1051, 'num': 1}]
        self.assertEqual(xs.default_dungeon(self.cfg, slot3)['mid'], 66)
        self.assertEqual(xs.default_dungeon(self.cfg, slot3)['name'], '魔音幽谷')
        slot1 = [{'id': 53, 'num': 1}, {'id': 1033, 'num': 1}]
        self.assertEqual(xs.default_dungeon(self.cfg, slot1)['mid'], 53)
        self.assertEqual(xs.default_dungeon(self.cfg, [])['mid'], 17)
        self.assertEqual(xs.pick_dungeon(self.cfg, None, slot1)['mid'], 53)
        self.assertEqual(xs.pick_dungeon(self.cfg, 47)['mid'], 47)
        with self.assertRaises(RuntimeError):
            xs.pick_dungeon(self.cfg, 999999)

    def test_find_activity_drop(self):
        drops = {'newDrops': [{'monsterId': '3876', 'index': 1, 'item': {'1': ['x']}},
                              activity_drop()]}
        self.assertEqual(xs.find_activity_drop(drops, self.cfg['monsterIds'])['monsterId'], '800901')
        with self.assertRaises(RuntimeError):
            xs.find_activity_drop({'newDrops': [{'monsterId': '3876'}]}, self.cfg['monsterIds'])
        with self.assertRaises(RuntimeError):
            xs.find_activity_drop({'newDrops': [activity_drop(), activity_drop(index=53)]},
                                  self.cfg['monsterIds'])

    def test_build_settlement_only_kills_activity_monster(self):
        drops = {'copyId': 29664, 'newDrops': [activity_drop()]}
        settlement = xs.build_settlement(self.scene, drops, drops['newDrops'][0], 47)
        payload = settlement['payload']
        self.assertEqual(payload['copyId'], 29664)
        self.assertEqual(payload['pickItems'], ['800901521973000070'])
        self.assertEqual(payload['mobIds'], ['800901'])
        self.assertEqual(payload['killMonsters'], ['800901_52'])
        self.assertEqual(payload['completed'], 0)
        self.assertEqual(payload['pickExp'], 0)
        self.assertEqual(payload['pickSp'], 0)
        self.assertEqual(payload['currentEXP'], 7317367)
        self.assertEqual(payload['propertyP1Str'], '6060;1115;699;108;8;6')
        self.assertEqual(settlement['counts'], {'197300007': 1})

    def test_build_settlement_rejects_missing_box(self):
        drop = {'monsterId': '800901', 'index': 1, 'item': {'150100001': ['x']}}
        with self.assertRaises(RuntimeError):
            xs.build_settlement(self.scene, {'copyId': 1}, drop, 47)

    def test_run_once_and_verify_after(self):
        created = {'code': 200, 'drops': {'copyId': 29664, 'newDrops': [activity_drop()]}}
        flow = Flow([created, {'code': 200}, {'code': 200}, {'code': 200, 'add': {}}])
        dungeon = next(row for row in self.cfg['choices'] if row['mid'] == 47)
        with patch.object(xs.time, 'sleep', lambda value: None):
            result = xs.run_once(flow, self.entry, self.scene, self.cfg, dungeon)
        self.assertEqual([route for route, _ in flow.calls],
                         ['scene.copyHandler.createSinglePlayerCopy', 'scene.copyHandler.bossDead',
                          'scene.copyHandler.finishDungeon', 'scene.copyHandler.syncDropInfoNew'])
        self.assertEqual(flow.calls[0][1], {'mid': 47, 'costGem': 0})
        after_scene = copy.deepcopy(self.scene)
        after_scene['curRecord']['itemsBag']['items'].append({'id': 197300007, 'count': 1})
        delta = xs.verify_after(result, {'record': {'dungeonActivityCnt': 1}}, after_scene)
        self.assertEqual(delta, {197300007: 1})

    def test_verify_after_stops_on_anomalies(self):
        created = {'code': 200, 'drops': {'copyId': 29664, 'newDrops': [activity_drop()]}}
        flow = Flow([created, {'code': 200}, {'code': 200}, {'code': 200, 'add': {}}])
        dungeon = next(row for row in self.cfg['choices'] if row['mid'] == 47)
        with patch.object(xs.time, 'sleep', lambda value: None):
            result = xs.run_once(flow, self.entry, self.scene, self.cfg, dungeon)
        after = copy.deepcopy(self.scene)
        after['curRecord']['itemsBag']['items'].append({'id': 197300007, 'count': 1})
        with self.assertRaises(RuntimeError):
            xs.verify_after(result, {'record': {'dungeonActivityCnt': 0}}, after)
        changed_points = copy.deepcopy(after)
        changed_points['user']['gem'] = 16
        with self.assertRaises(RuntimeError):
            xs.verify_after(result, {'record': {'dungeonActivityCnt': 1}}, changed_points)
        no_box = copy.deepcopy(self.scene)
        with self.assertRaises(RuntimeError):
            xs.verify_after(result, {'record': {'dungeonActivityCnt': 1}}, no_box)
        history_changed = copy.deepcopy(after)
        history_changed['curRecord']['copyHistory'][0]['num'] = 2
        with self.assertRaises(RuntimeError):
            xs.verify_after(result, {'record': {'dungeonActivityCnt': 1}}, history_changed)

    def test_missing_count_fails_closed(self):
        with self.assertRaises(RuntimeError):
            xs.activity_count({'record': {}})

    def test_run_until_daily_cap(self):
        created = {'code': 200, 'drops': {'copyId': 29664, 'newDrops': [activity_drop()]}}
        after_scene = copy.deepcopy(self.scene)
        after_scene['curRecord']['itemsBag']['items'].append({'id': 197300007, 'count': 1})
        flow1 = Flow([created, {'code': 200}, {'code': 200}, {'code': 200, 'add': {}}])
        flow2 = Flow([{'code': 200, 'time': 1798112397508}])
        app = FakeApp([(flow1, {'record': {'dungeonActivityCnt': 2}}, self.scene),
                       (flow2, {'record': {'dungeonActivityCnt': 3}}, after_scene)])
        with patch.object(xs.time, 'sleep', lambda value: None):
            summary = xs.run(app, app.client, 3)
        self.assertEqual(summary['runs'], 1)
        self.assertEqual(summary['boxes'], 1)
        self.assertEqual(summary['countBefore'], 2)
        self.assertEqual(summary['countAfter'], 3)
        self.assertTrue(any('第1次结算成功' in line for line in app.logs))

    def test_run_skips_when_cap_reached(self):
        flow = Flow([])
        app = FakeApp([(flow, {'record': {'dungeonActivityCnt': 3}}, self.scene)])
        summary = xs.run(app, app.client, 3)
        self.assertEqual(summary['runs'], 0)
        self.assertEqual(flow.calls, [])
        self.assertTrue(any('已达上限' in line for line in app.logs))


class YunxiaoSignTests(unittest.TestCase):
    def setUp(self):
        self.cfg = yx.config()
        self.scene = base_scene()
        self.today = '2026/12/24'

    def test_server_today_and_state(self):
        flow = Flow([{'code': 200, 'time': 1798112397508}])
        self.assertEqual(yx.server_today(flow), self.today)
        self.assertEqual(yx.yx_state({'user': {'yxSign': {}}}),
                         {'raw': {}, 'actId': None, 'days': 0, 'signDay': {}})
        state = yx.yx_state({'user': {'yxSign': {
            'actId': 1465, 'days': 1, 'signDay': {'2026/12/24': 1}}}})
        self.assertEqual(state['days'], 1)
        self.assertTrue(state['signDay']['2026/12/24'])

    def test_server_today_january_format(self):
        stamp = int(datetime(2027, 1, 1, 12, tzinfo=timezone(timedelta(hours=8))).timestamp() * 1000)
        self.assertEqual(yx.server_today(Flow([{'code': 200, 'time': stamp}])), '2027/01/01')

    def test_january_sign_accepts_unpadded_server_day_key(self):
        scene = copy.deepcopy(self.scene)
        scene['user']['yxSign'] = {'actId': 1465, 'days': 8,
                                   'signDay': {'2026/12/31': 1}}
        flow = Flow([{'code': 200,
                      'yxSign': {'actId': 1465, 'days': 9,
                                 'signDay': {'2027/1/1': 1}},
                      'give': [{'id': 105300016, 'count': 1}]}])
        result = yx.sign_session(flow, scene, self.cfg, '2027/01/01')
        self.assertEqual(flow.calls, [('scene.holidayHandler.yunXiaoSign',
                                       {'id': 9, 'signed': 0})])
        self.assertEqual(result['expected'], {105300016: 1})
        after = copy.deepcopy(scene)
        after['user']['yxSign'] = {'actId': 1465, 'days': 9,
                                   'signDay': {'2027/1/1': 1}}
        after['curRecord']['itemsBag']['items'].append({'id': 105300016, 'count': 1})
        self.assertEqual(yx.verify_sign(result, after), {105300016: 1})

    def test_sign_session_payload_and_reply(self):
        flow = Flow([{'code': 200,
                      'yxSign': {'actId': 1465, 'signDay': {'2026/12/24': 1}, 'days': 1},
                      'give': [{'id': 150100001, 'itemType': 'item', 'count': 1}]}])
        result = yx.sign_session(flow, self.scene, self.cfg, self.today)
        self.assertEqual(flow.calls, [('scene.holidayHandler.yunXiaoSign', {'id': 1, 'signed': 0})])
        self.assertEqual(result['expected'], {150100001: 1})
        self.assertEqual(result['daysAfter'], 1)
        after = copy.deepcopy(self.scene)
        after['user']['yxSign'] = {'actId': 1465, 'days': 1,
                                   'signDay': {'2026/12/24': 1}}
        after['curRecord']['itemsBag']['items'][0]['count'] = 8
        self.assertEqual(yx.verify_sign(result, after), {150100001: 1})

    def test_sign_session_stops_on_bad_replies(self):
        bad_reply = {'code': 200,
                     'yxSign': {'actId': 1465, 'signDay': {'2026/12/24': 1}, 'days': 1},
                     'give': [{'id': 150100001, 'count': 2}]}
        with self.assertRaises(RuntimeError):
            yx.sign_session(Flow([bad_reply]), self.scene, self.cfg, self.today)
        wrong_days = {'code': 200,
                      'yxSign': {'actId': 1465, 'signDay': {'2026/12/24': 1}, 'days': 2},
                      'give': [{'id': 150100001, 'count': 1}]}
        with self.assertRaises(RuntimeError):
            yx.sign_session(Flow([wrong_days]), self.scene, self.cfg, self.today)
        not_signed = {'code': 200, 'yxSign': {'actId': 1465, 'signDay': {}, 'days': 0},
                      'give': [{'id': 150100001, 'count': 1}]}
        with self.assertRaises(RuntimeError):
            yx.sign_session(Flow([not_signed]), self.scene, self.cfg, self.today)
        rejected = {'code': 500, 'error': '活动未开启'}
        with self.assertRaises(RuntimeError):
            yx.sign_session(Flow([rejected]), self.scene, self.cfg, self.today)

    def test_sign_session_stops_when_already_signed_or_bag_full(self):
        signed = copy.deepcopy(self.scene)
        signed['user']['yxSign'] = {'actId': 1465, 'days': 1,
                                    'signDay': {'2026/12/24': 1}}
        flow = Flow([])
        with self.assertRaises(RuntimeError):
            yx.sign_session(flow, signed, self.cfg, self.today)
        self.assertEqual(flow.calls, [])
        full = copy.deepcopy(self.scene)
        full['curRecord']['itemsBag'] = {'itemCount': 1, 'items': [{'id': 150100001, 'count': 7}]}
        flow = Flow([])
        with self.assertRaises(RuntimeError):
            yx.sign_session(flow, full, self.cfg, self.today)
        self.assertEqual(flow.calls, [])

    def test_verify_sign_stops_on_mismatch(self):
        result = {'date': self.today, 'expected': {150100001: 1},
                  'beforeCounts': {150100001: 7}, 'points': (15, 53485),
                  'daysAfter': 1}
        after = copy.deepcopy(self.scene)
        after['user']['yxSign'] = {'actId': 1465, 'days': 1, 'signDay': {'2026/12/24': 1}}
        after['curRecord']['itemsBag']['items'][0]['count'] = 8
        self.assertEqual(yx.verify_sign(result, after), {150100001: 1})
        bad = copy.deepcopy(after)
        bad['user']['gem'] = 16
        with self.assertRaises(RuntimeError):
            yx.verify_sign(result, bad)
        bad = copy.deepcopy(after)
        bad['curRecord']['itemsBag']['items'][0]['count'] = 7
        with self.assertRaises(RuntimeError):
            yx.verify_sign(result, bad)
        bad = copy.deepcopy(after)
        bad['user']['yxSign']['days'] = 2
        with self.assertRaises(RuntimeError):
            yx.verify_sign(result, bad)

    def test_run_signs_and_verifies(self):
        flow1 = Flow([{'code': 200, 'time': 1798112397508},
                      {'code': 200, 'time': 1798112397508},
                      {'code': 200,
                       'yxSign': {'actId': 1465, 'signDay': {'2026/12/24': 1}, 'days': 1},
                       'give': [{'id': 150100001, 'itemType': 'item', 'count': 1}]}])
        after = copy.deepcopy(self.scene)
        after['user']['yxSign'] = {'actId': 1465, 'days': 1, 'signDay': {'2026/12/24': 1}}
        after['curRecord']['itemsBag']['items'][0]['count'] = 8
        flow2 = Flow([{'code': 200, 'time': 1798112397508}])
        app = FakeApp([(flow1, {}, self.scene), (flow2, {}, after)])
        result = yx.run(app, app.client, 3)
        self.assertFalse(result['skipped'])
        self.assertEqual(result['days'], 1)
        self.assertEqual(result['items'], {150100001: 1})
        self.assertEqual(flow1.calls[-1], ('scene.holidayHandler.yunXiaoSign',
                                           {'id': 1, 'signed': 0}))

    def test_run_skips_already_signed(self):
        scene = copy.deepcopy(self.scene)
        scene['user']['yxSign'] = {'actId': 1465, 'days': 1,
                                   'signDay': {'2026/12/24': 1}}
        flow = Flow([{'code': 200, 'time': 1798112397508}])
        app = FakeApp([(flow, {}, scene)])
        result = yx.run(app, app.client, 3)
        self.assertTrue(result['skipped'])
        self.assertEqual(result['days'], 1)
        self.assertEqual(len(flow.calls), 1)


if __name__ == '__main__':
    unittest.main()
