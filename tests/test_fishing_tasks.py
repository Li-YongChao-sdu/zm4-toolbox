import copy
import unittest
from unittest.mock import patch
import fishing_tasks as ft


def scene():
    return {'user': {'gem': 15, 'usedGem': 100}, 'curRecord': {
        '_id': 'test', 'spirit': 6000, 'collectPower': 100,
        'itemsBag': {'itemCount': 20, 'items': []}}}


class Flow:
    def __init__(self): self.closed = False
    def disconnect(self): self.closed = True


class FishingTasks(unittest.TestCase):
    def setUp(self):
        self.data = scene()
        self.statuses = {str(i): {'status': 0} for i in ft.NAMES}
        self.flows = []
        self.calls = []
    def connect(self):
        flow = Flow()
        self.flows.append(flow)
        return flow, {'activityTask': copy.deepcopy(self.statuses)}, copy.deepcopy(self.data)
    def action(self, key):
        def act(run):
            self.calls.append(key)
            self.statuses[str(key)]['status'] = 1
        return act
    def claim(self, run, *args):
        for value in self.statuses.values():
            if value['status'] == 1: value['status'] = 2
    def run_all(self):
        from contextlib import ExitStack
        with ExitStack() as stack:
            for key, name in ((9001, 'theme'), (9002, 'wanted'), (9003, 'collect'), (9004, 'ice'), (9005, 'pet'), (9006, 'arena')):
                stack.enter_context(patch.object(ft.TaskRun, name, self.action(key)))
            stack.enter_context(patch.object(ft, 'claim_ready', self.claim))
            return ft.complete_tasks(self.connect, {})
    def test_six_actions_then_claim_and_close_connections(self):
        result = self.run_all()
        self.assertTrue(result['allClaimed'])
        self.assertEqual(self.calls, [9001, 9002, 9004, 9005, 9006, 9003])
        self.assertTrue(all(f.closed for f in self.flows))
    def test_completed_tasks_not_replayed(self):
        self.statuses['9005']['status'] = 2
        self.run_all()
        self.assertNotIn(9005, self.calls)
    def test_all_claimed_no_battle_or_purchase(self):
        for v in self.statuses.values(): v['status'] = 2
        self.assertTrue(self.run_all()['allClaimed'])
        self.assertEqual(self.calls, [])
    def test_bag_full_no_actions(self):
        self.data['curRecord']['itemsBag']['itemCount'] = 2
        with self.assertRaises(RuntimeError): self.run_all()
        self.assertEqual(self.calls, [])
    def test_point_change_aborts(self):
        for value in self.statuses.values(): value['status'] = 2
        original = self.connect
        def changed():
            if self.flows: self.data['user']['gem'] -= 1
            return original()
        with patch.object(ft, 'claim_ready', self.claim), self.assertRaises(RuntimeError):
            ft.complete_tasks(changed, {})
        self.assertTrue(all(f.closed for f in self.flows))
    def test_unavailable_continues_and_reports(self):
        def unavailable(run): raise ft.Unavailable('无免费次数')
        with patch.object(ft.TaskRun, 'theme', unavailable), patch.object(ft.TaskRun, 'wanted', self.action(9002)), \
             patch.object(ft.TaskRun, 'ice', self.action(9004)), patch.object(ft.TaskRun, 'pet', self.action(9005)), \
             patch.object(ft.TaskRun, 'arena', self.action(9006)), patch.object(ft.TaskRun, 'collect', self.action(9003)), \
             patch.object(ft, 'claim_ready', self.claim):
            result = ft.complete_tasks(self.connect, {})
        self.assertFalse(result['allClaimed'])
        self.assertEqual(result['skipped'][9001], '无免费次数')
        self.assertEqual(result['tasks'][9006], 2)
    def test_ambiguous_request_aborts_without_retry(self):
        with patch.object(ft.TaskRun, 'theme', side_effect=TimeoutError('timeout')) as act:
            with self.assertRaises(TimeoutError): ft.complete_tasks(self.connect, {})
            self.assertEqual(act.call_count, 1)
        self.assertTrue(all(f.closed for f in self.flows))
    def test_expired_no_connection(self):
        with patch.object(ft.activity_config, 'require_open', side_effect=RuntimeError('已过期')):
            with self.assertRaises(RuntimeError): ft.complete_tasks(self.connect, {})
        self.assertEqual(self.flows, [])
    def test_only_connection_timeout_may_retry(self):
        attempts = []
        def connect():
            attempts.append(1)
            if len(attempts) == 1: raise TimeoutError('auth timeout')
            return self.connect()
        run = ft.TaskRun(connect, {}, {}, True, lambda _: None)
        with patch('fishing_tasks.time.sleep'): run.refresh()
        self.assertEqual(len(attempts), 2)
        run.flow.disconnect()
        def changed(): raise RuntimeError('账号或存档已改变')
        run = ft.TaskRun(changed, {}, {}, True, lambda _: None)
        with self.assertRaises(RuntimeError): run.refresh()
    def test_pet_missing_ticket_checkbox_off(self):
        run = ft.TaskRun(self.connect, {}, {}, False, lambda _: None)
        run.scene = self.data
        with self.assertRaises(ft.Unavailable): run.pet()
    def test_request_distinguishes_business_rejection_from_ambiguous_reply(self):
        from types import SimpleNamespace
        run = ft.TaskRun(None, {'activeId': 1463}, {}, True, lambda _: None)
        run.baseline = {'gem': 15, 'usedGem': 100}
        for reply, error in (({'code': 500, 'error': '等级不足'}, ft.Unavailable),
                             (None, RuntimeError), ({'code': 200, 'gem': 14}, RuntimeError)):
            run.flow = SimpleNamespace(request=lambda *a, **k: reply)
            with self.assertRaises(error): run.request('scene.test', {})
    def test_existing_ticket_full_wanling_flow(self):
        run = ft.TaskRun(self.connect, {}, {}, True, lambda _: None)
        run.scene = scene()
        run.scene['curRecord']['itemsBag']['items'] = [{'id': '143300002', 'count': 1}]
        routes = []
        run.request = lambda route, payload: routes.append((route, payload))
        run.refresh = lambda: setattr(run, 'scene', scene())
        with patch('fishing_tasks.time.sleep'): run.pet()
        self.assertEqual([r.split('.')[-1] for r,p in routes], ['createSinglePlayerCopy', 'bossDead', 'finishDungeon', 'petTrainReward'])
        self.assertEqual(routes[0][1]['costGem'], 0)
    def test_page_builds_before_pet_page_and_hides_complete_from_daily(self):
        import tkinter as tk
        from tkinter import ttk
        from types import SimpleNamespace
        from fishing_activity import build_tab
        root = tk.Tk()
        root.withdraw()
        try:
            page = ttk.Frame(root)
            app = SimpleNamespace(_limited_page=lambda *a, **k: page)
            build_tab(app)
            self.assertTrue(app.var_pet_wan_soul_buy.get())
            def widgets(parent):
                for child in parent.winfo_children():
                    yield child
                    yield from widgets(child)
            buttons = {str(w.cget('text')): w for w in widgets(page) if isinstance(w, ttk.Button)}
            self.assertIn('一键完成六项任务并领取鱼钩', buttons)
            self.assertTrue(buttons['一键完成六项任务并领取鱼钩'].daily_hidden)
            self.assertFalse(buttons['领取已完成任务/进度鱼钩'].daily_hidden)
        finally:
            root.destroy()


if __name__ == '__main__': unittest.main()
