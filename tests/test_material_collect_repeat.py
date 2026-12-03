"""Stateful material claim/repeat tests: no GUI, real account or network."""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import material_collect as collect

ROWS = [dict(id=str(i), propType=t, name=name, propId=str(1000+i), collectPower='2', collectNum='3')
        for i, t, name in ((11, '2', '木'), (12, '3', '矿'), (13, '4', '布'))]


class Server:
    def __init__(self):
        self.slots = {'0': {'id': 11, 'num': 4, 'endTime': 900}}
        self.power = 50
        self.events = []
        self.claim_reply = None
        self.keep_after_claim = False
        self.fail_start = False
        self.power_after_claim = None

    def state(self):
        return {'code': 200, 'serverTime': 1000, 'collectPower': self.power,
                'collectInfo': {'maxSlot': 3, 'slots': copy.deepcopy(self.slots)}}

    def request(self, route, payload):
        self.events.append((route, copy.deepcopy(payload)))
        if route.endswith('collectData') and payload.get('q') == 1:
            self.assert_query(payload)
            return self.state()
        if route.endswith('endCollectData'):
            assert payload['isSubGem'] == 0 and payload['type'] == 2 and payload['num'] == 0
            if self.claim_reply is not None:
                return self.claim_reply
            task = self.slots[payload['index']]
            if not self.keep_after_claim:
                del self.slots[payload['index']]
            if self.power_after_claim is not None:
                self.power = self.power_after_claim
            return dict(self.state(), data=[{'id': 1000+task['id'], 'count': task['num']*3*2}])
        assert route.endswith('collectData') and payload['index'] == 1
        if self.fail_start:
            raise TimeoutError('模拟不明确的续采超时')
        assert self.power >= payload['num'] * 2
        self.power -= payload['num'] * 2
        slot = next(str(i) for i in range(3) if str(i) not in self.slots)
        self.slots[slot] = dict(id=payload['id'], num=payload['num'], endTime=999999)
        return self.state()

    def assert_query(self, payload):
        assert payload == {'q': 1, 'index': 1}

    def mutations(self):
        return [(r, p) for r, p in self.events if not p.get('q')]


class MaterialRepeatTests(unittest.TestCase):
    def setUp(self):
        self.server = Server()
        self.scene = {'user': {'gem': 100, 'usedGem': 200, 'vipLevel': 5},
                      'curRecord': {'itemsBag': {'itemCount': 10, 'items': []}}}

    def run_repeat(self):
        return collect.claim_and_repeat(self.server.request, ROWS, self.scene)

    def test_server_material_and_rounds_survive_claim_and_vip_double_yield(self):
        result = self.run_repeat()
        self.assertEqual(self.server.mutations(), [
            ('scene.copyHandler.endCollectData', {'type': 2, 'isSubGem': 0, 'index': '0', 'num': 0}),
            ('scene.copyHandler.collectData', {'id': 11, 'num': 4, 'index': 1})])
        self.assertEqual(result['started'][0]['num'], 4)
        self.assertEqual(self.server.power, 42)

    def test_unfinished_task_preserved(self):
        self.server.slots['0']['endTime'] = 1001
        result = self.run_repeat()
        self.assertEqual(self.server.mutations(), [])
        self.assertEqual(len(result['skipped']), 1)

    def test_no_server_task_does_not_invent_ui_default(self):
        self.server.slots = {}
        result = self.run_repeat()
        self.assertEqual(self.server.mutations(), [])
        self.assertEqual(result['started'], [])

    def test_insufficient_power_claims_only_never_reduces_rounds(self):
        self.server.power = 7
        result = self.run_repeat()
        self.assertEqual(len(result['claimed']), 1)
        self.assertEqual(result['started'], [])
        self.assertEqual(len(self.server.mutations()), 1)

    def test_power_reread_after_claim(self):
        self.server.power_after_claim = 2
        self.assertEqual(self.run_repeat()['started'], [])
        self.assertEqual(len(self.server.mutations()), 1)

    def test_full_bag_preserves_task(self):
        self.scene['curRecord']['itemsBag'] = {'itemCount': 1, 'items': [{'id': 999, 'count': 1}]}
        self.assertEqual(self.run_repeat()['claimed'], [])
        self.assertEqual(self.server.mutations(), [])

    def test_existing_reward_stack_can_receive_when_bag_full(self):
        self.scene['curRecord']['itemsBag'] = {'itemCount': 1, 'items': [{'id': 1011, 'count': 1}]}
        self.assertEqual(len(self.run_repeat()['started']), 1)

    def test_failed_claim_never_starts(self):
        self.server.claim_reply = {'code': 500, 'error': '拒绝领取'}
        with self.assertRaises(RuntimeError): self.run_repeat()
        self.assertEqual(len(self.server.mutations()), 1)

    def test_ambiguous_start_never_retried(self):
        self.server.fail_start = True
        with self.assertRaises(TimeoutError): self.run_repeat()
        starts = [p for r, p in self.server.mutations() if r.endswith('.collectData')]
        self.assertEqual(len(starts), 1)

    def test_claim_did_not_clear_task_stops(self):
        self.server.keep_after_claim = True
        with self.assertRaises(RuntimeError): self.run_repeat()
        self.assertEqual(len(self.server.mutations()), 1)

    def test_unknown_material_not_claimed(self):
        self.server.slots['0']['id'] = 99999
        self.assertEqual(self.run_repeat()['claimed'], [])
        self.assertEqual(self.server.mutations(), [])

    def test_multiple_completed_tasks_frozen_and_active_task_untouched(self):
        self.server.slots.update({'1': {'id': 12, 'num': 3, 'endTime': 800},
                                  '2': {'id': 13, 'num': 2, 'endTime': 1200}})
        result = self.run_repeat()
        self.assertEqual([(p['id'], p['num']) for p in result['started']], [(11, 4), (12, 3)])
        self.assertEqual(self.server.slots['2'], {'id': 13, 'num': 2, 'endTime': 1200})

    def test_query_without_power_retains_last_server_budget(self):
        original = self.server.request
        def request(route, payload):
            reply = original(route, payload)
            if not self.server.slots:
                reply.pop('collectPower', None)
            return reply
        result = collect.claim_and_repeat(request, ROWS, self.scene)
        self.assertEqual(len(result['started']), 1)

    def test_premium_change_stops_before_start(self):
        self.server.claim_reply = {'code': 200, 'gem': 99, 'data': [{'id': 1011, 'count': 12}]}
        with self.assertRaises(RuntimeError): self.run_repeat()
        self.assertEqual(len(self.server.mutations()), 1)

    def test_second_click_does_not_repeat_unfinished_new_task(self):
        self.run_repeat()
        self.server.events.clear()
        result = self.run_repeat()
        self.assertEqual(self.server.mutations(), [])
        self.assertEqual(result['started'], [])

    def test_invalid_rounds_rejected_before_claim(self):
        for value in (0, -1, True, 100, 'nan'):
            with self.subTest(value=value):
                self.server.slots['0']['num'] = value
                self.server.events.clear()
                with self.assertRaises(RuntimeError): self.run_repeat()
                self.assertEqual(self.server.mutations(), [])

    def test_missing_server_time_never_claims(self):
        with patch.object(self.server, 'state', return_value={'code': 200, 'collectInfo': {'slots': self.server.slots}}):
            with self.assertRaises(RuntimeError): self.run_repeat()
        self.assertEqual(self.server.mutations(), [])

    def test_ui_repeat_ignores_invalid_manual_settings_and_is_daily_task(self):
        from types import SimpleNamespace
        variables, widgets = [], []
        class Var:
            def __init__(self, value=None):
                self.value = value
                variables.append(self)
            def get(self): return self.value
            def set(self, value): self.value = value
        class Widget:
            def __init__(self, *args, **kwargs):
                self.options = kwargs
                widgets.append(self)
            def pack(self, **kwargs): pass
            def bind(self, *args): pass
            def add(self, *args, **kwargs): pass
            def config(self, **kwargs): self.options.update(kwargs)
            def __setitem__(self, key, value): self.options[key] = value
            def current(self, index):
                if self.options.get('textvariable'):
                    self.options['textvariable'].set(self.options['values'][index])
        class Thread:
            def __init__(self, target, daemon): self.target = target
            def start(self): self.target()
        fake_tk = SimpleNamespace(StringVar=Var, ttk=SimpleNamespace(Frame=Widget, Label=Widget, Combobox=Widget,
                                  Entry=Widget, Button=Widget), messagebox=SimpleNamespace(showwarning=lambda *args: self.fail('UI settings were used')))
        logs = []
        flow = SimpleNamespace(disconnect=lambda: None)
        client = object()
        app = SimpleNamespace(client=client, current_save={'index': 3}, daily_notebook=Widget(),
                              _ensure_login=lambda: True, _log=logs.append,
                              root=SimpleNamespace(after=lambda delay, callback: callback()))
        app._connect_and_enter = lambda slot, expected_client: (flow, {}, self.scene)
        result = {'claimed': [{}], 'started': [{}], 'skipped': []}
        with patch.dict(sys.modules, {'tkinter': fake_tk}), patch.object(collect.threading, 'Thread', Thread):
            collect.build_tab(app)
            for variable in variables:
                if variable.value in ('12', '1'):
                    variable.value = 'invalid-manual-input'
            with patch.object(collect, 'claim_and_repeat', return_value=result) as operation:
                app.btn_material_collect_repeat.daily_run()
                operation.assert_called_once()
        self.assertFalse(app._material_collect_busy)
        self.assertEqual(app.btn_material_collect_repeat.daily_label, '领取并继续同样采集')
        import ast
        source = ast.parse((Path(collect.__file__).parent / 'my_daily.py').read_text(encoding='utf-8-sig'))
        words = next(n for n in source.body if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == 'NON_TASK_WORDS' for t in n.targets))
        blocked = ast.literal_eval(words.value)
        self.assertFalse(any(word in app.btn_material_collect_repeat.daily_label for word in blocked))


    def test_power_never_provided_cannot_start(self):
        original = self.server.request
        def request(route, payload):
            reply = original(route, payload)
            reply.pop('collectPower', None)
            return reply
        result = collect.claim_and_repeat(request, ROWS, self.scene)
        self.assertEqual(len(result['claimed']), 1)
        self.assertEqual(result['started'], [])

    def test_scene_power_is_valid_fallback_when_query_omits_it(self):
        self.scene['curRecord']['collectPower'] = 50
        original = self.server.request
        def request(route, payload):
            reply = original(route, payload)
            reply.pop('collectPower', None)
            return reply
        result = collect.claim_and_repeat(request, ROWS, self.scene)
        self.assertEqual(len(result['started']), 1)


if __name__ == '__main__':
    unittest.main()
