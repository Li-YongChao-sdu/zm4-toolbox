"""节日双倍BUFF：时段选择、领取协议与重登核验回归。"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import activity_config as cfg
import festival_buff as fb


class Flow:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def request(self, route, payload, timeout=15):
        self.calls.append((route, payload))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def disconnect(self):
        pass


class FakeApp:
    def __init__(self, connections):
        self.client = object()
        self.current_save = {'index': 5, 'name': '测试存档'}
        self.connections = list(connections)
        self.logs = []

    def _connect_and_enter(self, slot, expected_client=None):
        flow, scene = self.connections.pop(0)
        return flow, {}, scene

    def _log(self, message):
        self.logs.append(message)


def stamp(dt):
    return int(dt.replace(tzinfo=timezone(timedelta(hours=8))).timestamp() * 1000)


def scene(gift_list=None, gem=1, used_gem=2):
    return {'user': {'gem': gem, 'usedGem': used_gem},
            'curRecord': {'giftList': list(gift_list or [])}}


ROW = {'id': 1473, 'name': '元旦1月2号buff', 'buffSceneId': [32002, 42002, 72002]}
BUFF_REPLY = {'code': 200, 'activeId': 1473, 'propId': 0,
              'buffs': [{'buffId': 32002, 'endTime': 10894534},
                        {'buffId': 42002, 'endTime': 10894534},
                        {'buffId': 72002, 'endTime': 10894534},
                        {'buffId': 32039, 'endTime': -1}]}


class FestivalBuffConfigTests(unittest.TestCase):
    def test_active_windows(self):
        active = fb.active_buffs(datetime(2027, 1, 2, 13, 58, 25))
        self.assertEqual([row['id'] for row in active], [1473])
        self.assertEqual(active[0]['buffSceneId'], [32002, 42002, 72002])
        self.assertEqual(fb.window_text(active[0]), '13:00–17:00')
        self.assertEqual(fb.active_buffs(datetime(2027, 1, 2, 17, 1)), [])
        self.assertEqual([row['id'] for row in fb.active_buffs(datetime(2027, 1, 1, 14, 0))], [1472])
        self.assertEqual(fb.active_buffs(datetime(2026, 6, 1, 14, 0)), [])
        self.assertEqual([row['id'] for row in fb.active_buffs(datetime(2027, 1, 3, 14, 0))], [1474])

    def test_claimed_ids_formats(self):
        self.assertEqual(fb.claimed_ids(scene([1472, 1473])), {'1472', '1473'})
        self.assertEqual(fb.claimed_ids({'curRecord': {'giftList': {'1473': 1}}}), {'1473'})
        self.assertEqual(fb.claimed_ids({'curRecord': {'giftList': ['1473']}}), {'1473'})
        self.assertEqual(fb.claimed_ids({}), set())

    def test_limited_page_mapping(self):
        self.assertIn('节日双倍BUFF', cfg.page_activity_ids())
        self.assertIn(1473, cfg.page_activity_ids()['节日双倍BUFF'])


class FestivalBuffClaimTests(unittest.TestCase):
    def test_claim_active_payload_and_buffs(self):
        flow = Flow([BUFF_REPLY])
        result = fb.claim_active(flow, scene(), ROW)
        self.assertEqual(flow.calls, [('scene.playerHandler.rewardGiftByFree', {'activeId': 1473})])
        self.assertFalse(result['already'])
        self.assertEqual(result['buffs'], [32002, 42002, 72002])

    def test_claim_active_rejects_missing_buffs_or_wrong_id(self):
        missing = {'code': 200, 'activeId': 1473, 'buffs': [{'buffId': 32002}]}
        with self.assertRaises(RuntimeError):
            fb.claim_active(Flow([missing]), scene(), ROW)
        wrong = {'code': 200, 'activeId': 1472, 'buffs': BUFF_REPLY['buffs']}
        with self.assertRaises(RuntimeError):
            fb.claim_active(Flow([wrong]), scene(), ROW)
        duplicate = {'code': 500, 'error': '不能重复领取'}
        result = fb.claim_active(Flow([duplicate]), scene(), ROW)
        self.assertTrue(result['already'])

    def test_run_claims_and_verifies(self):
        flow1 = Flow([{'code': 200, 'time': stamp(datetime(2027, 1, 2, 13, 58, 25))}, BUFF_REPLY])
        flow2 = Flow([])
        app = FakeApp([(flow1, scene()), (flow2, scene([1473]))])
        result = fb.run(app, app.client, 5)
        self.assertFalse(result['skipped'])
        self.assertEqual(result['ids'], [1473])
        self.assertEqual(result['buffs'], [32002, 42002, 72002])
        self.assertEqual(flow1.calls, [
            ('scene.playerSecondHandler.getCurDateTime', {}),
            ('scene.playerHandler.rewardGiftByFree', {'activeId': 1473})])
        self.assertTrue(any('领取成功' in line for line in app.logs))

    def test_run_skips_outside_window_without_claim(self):
        flow = Flow([{'code': 200, 'time': stamp(datetime(2027, 1, 2, 17, 1))}])
        app = FakeApp([(flow, scene())])
        result = fb.run(app, app.client, 5)
        self.assertTrue(result['skipped'])
        self.assertEqual(result['reason'], 'outside')
        self.assertEqual(flow.calls, [('scene.playerSecondHandler.getCurDateTime', {})])

    def test_run_skips_already_claimed_without_claim(self):
        flow = Flow([{'code': 200, 'time': stamp(datetime(2027, 1, 2, 13, 58, 25))}])
        app = FakeApp([(flow, scene([1473]))])
        result = fb.run(app, app.client, 5)
        self.assertTrue(result['skipped'])
        self.assertEqual(result['reason'], 'claimed')
        self.assertEqual(len(flow.calls), 1)

    def test_run_fails_if_verify_missing(self):
        flow1 = Flow([{'code': 200, 'time': stamp(datetime(2027, 1, 2, 13, 58, 25))}, BUFF_REPLY])
        flow2 = Flow([])
        app = FakeApp([(flow1, scene()), (flow2, scene([]))])
        with self.assertRaises(RuntimeError):
            fb.run(app, app.client, 5)


if __name__ == '__main__':
    unittest.main()
