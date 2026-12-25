"""Returning activity configuration and no-premium request boundary regressions."""
import copy
from datetime import datetime
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import activity_config as cfg
import fishing_activity as fish


class Flow:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def request(self, route, payload, timeout):
        self.calls.append((route, payload))
        return self.replies.pop(0)


class ReturningActivityTests(unittest.TestCase):
    def setUp(self):
        self.data = copy.deepcopy(cfg.load())
        self.scene = {'user': {'gem': 123, 'usedGem': 456}, 'curRecord': {'_id': 'test',
            'itemsBag': {'itemCount': 20, 'items': [{'id': 144100020, 'count': 2}]}}}
        self.config = cfg.fishing_config()
        self.state = {'code': 200, 'serverTime': 1796256000000,
                      'fish': {'activeId': 1463, 'cdTime': 0}}
        self.fish_reply = {'code': 200, 'index': 2,
            'useItems': [{'id': 144100020, 'count': 1}], 'addItem': {'id': 143200017, 'count': 1}}

    def test_returning_ids_and_deadlines(self):
        self.assertEqual(cfg.collect_config(2)['activeId'], '1464')
        self.assertEqual(self.config['activeId'], '1463')
        self.assertEqual(cfg.page_deadlines()['骑装加速养成'], datetime(2027, 1, 3, 23, 59, 59))
        self.assertEqual(cfg.page_deadlines()['深海垂钓'], datetime(2026, 12, 23, 23, 59, 59))
        self.assertTrue(cfg.is_open(1192, datetime(2026, 12, 3, 12)))
        self.assertFalse(cfg.is_open(1449, datetime(2026, 12, 3, 12)))

    def test_end_boundary_and_next_day(self):
        self.assertTrue(cfg.is_open(1463, datetime(2026, 12, 23, 23, 59, 59)))
        self.assertFalse(cfg.is_open(1463, datetime(2026, 12, 24)))

    def test_bundle_wins_over_old_cache(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cfg, 'BASE', Path(tmp)):
            root = Path(tmp)
            (root / 'activity_runtime_config.json').write_text(json.dumps(self.data), encoding='utf-8')
            old = copy.deepcopy(self.data)
            old['version'] = 'cg1_20261123_1'
            (root / 'super_gift_cache.json').write_text(json.dumps({'activityTables': old}), encoding='utf-8')
            self.assertEqual(cfg.load()['version'], self.data['version'])

    def test_new_valid_cache_wins_and_unknown_links_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cfg, 'BASE', Path(tmp)):
            root = Path(tmp)
            bundled = copy.deepcopy(self.data)
            bundled['version'] = 'cg1_20261130_1'
            (root / 'activity_runtime_config.json').write_text(json.dumps(bundled), encoding='utf-8')
            updated = copy.deepcopy(self.data)
            updated['version'] = 'cg1_20261207_1'
            (root / 'super_gift_cache.json').write_text(json.dumps({'activityTables': updated}), encoding='utf-8')
            self.assertEqual(cfg.load()['version'], 'cg1_20261207_1')
            updated['tables']['Fish.xml'][0]['activeId'] = '999999'
            with self.assertRaises(ValueError):
                cfg.validate(updated)

    def test_refreshed_cache_wins_same_version(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cfg, 'BASE', Path(tmp)):
            root = Path(tmp)
            (root / 'activity_runtime_config.json').write_text(json.dumps(self.data), encoding='utf-8')
            fresh = copy.deepcopy(self.data)
            fresh['sha256'] = 'republished-server-file'
            (root / 'super_gift_cache.json').write_text(json.dumps({'activityTables': fresh}), encoding='utf-8')
            self.assertEqual(cfg.load()['sha256'], 'republished-server-file')

    def test_only_exact_fishing_route_and_payload(self):
        flow = Flow([self.fish_reply])
        fish.fish_once(flow, self.scene, self.config, 2, self.state)
        self.assertEqual(flow.calls, [('scene.playerFourthHandler.fishing', {'index': 2})])

    def test_no_hook_no_request(self):
        self.scene['curRecord']['itemsBag']['items'] = []
        flow = Flow([])
        with self.assertRaises(RuntimeError): fish.fish_once(flow, self.scene, self.config, 2, self.state)
        self.assertEqual(flow.calls, [])

    def test_full_bag_no_new_stack_request(self):
        self.scene['curRecord']['itemsBag']['itemCount'] = 1
        flow = Flow([])
        with self.assertRaises(RuntimeError): fish.fish_once(flow, self.scene, self.config, 2, self.state)
        self.assertEqual(flow.calls, [])

    def test_cooldown_no_request(self):
        self.state['fish']['cdTime'] = self.state['serverTime'] + 1000
        flow = Flow([])
        with self.assertRaises(RuntimeError): fish.fish_once(flow, self.scene, self.config, 2, self.state)
        self.assertEqual(flow.calls, [])

    def test_expired_no_request(self):
        flow = Flow([])
        with patch.object(cfg, 'now', return_value=datetime(2026, 12, 24)):
            with self.assertRaises(RuntimeError): fish.fish_once(flow, self.scene, self.config, 2, self.state)
        self.assertEqual(flow.calls, [])

    def test_premium_change_stops(self):
        flow = Flow([dict(self.fish_reply, gem=122)])
        with self.assertRaises(RuntimeError): fish.fish_once(flow, self.scene, self.config, 2, self.state)
        self.assertEqual(len(flow.calls), 1)

    def test_server_season_mismatch_stops(self):
        flow = Flow([dict(self.state, fish={'activeId': 1428, 'cdTime': 0})])
        with self.assertRaises(RuntimeError): fish.state_request(flow, self.config, fish.points(self.scene))

    def test_unfinished_tasks_not_submitted(self):
        entry = {'record': {'activityTask': {'9001': {'status': 0}}}}
        flow = Flow([self.state])
        self.assertEqual(fish.claim_ready(flow, entry, self.scene, self.config), [])
        self.assertEqual(flow.calls, [('scene.playerFourthHandler.getFishInfo', {})])

    def test_completed_task_and_earned_progress_only(self):
        from datetime import timezone, timedelta
        day = (datetime.fromtimestamp(self.state['serverTime'] / 1000, timezone(timedelta(hours=8))).weekday() + 1) % 7
        key = 'test_%s_fishProgress' % day
        entry = {'record': {'activityTask': {'9001': {'status': 1}, '9002': {'status': 2}},
                            'everyWeekSetting': {key: 1}}}
        flow = Flow([{'code': 200, 'everyWeekSetting': {key: 2}}, self.state, {'code': 200}])
        fish.claim_ready(flow, entry, self.scene, self.config)
        self.assertEqual(flow.calls, [('scene.taskHandler.commitActivityTask', {'qId': 9001}),
            ('scene.playerFourthHandler.getFishInfo', {}),
            ('scene.playerFourthHandler.getFishProgressReward', {'progress': '2'})])

    def test_relogin_verifies_hook_and_reward(self):
        after = copy.deepcopy(self.scene)
        after['curRecord']['itemsBag']['items'] = [{'id': 144100020, 'count': 1}, {'id': 143200017, 'count': 1}]
        spec = json.loads(self.config['fish2'])
        fish.verify_catch(self.scene, after, spec, self.fish_reply)
        after['curRecord']['itemsBag']['items'][1]['count'] = 0
        with self.assertRaises(RuntimeError): fish.verify_catch(self.scene, after, spec, self.fish_reply)

    def test_weekly_config_dates_use_monday(self):
        import ast
        import datetime as dt
        path = Path(cfg.__file__).with_name('super_gift.py')
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_candidate_dates')
        namespace = {'datetime': dt, '_now': lambda: datetime(2026, 12, 3, 10)}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), namespace)
        dates = namespace['_candidate_dates']()
        self.assertEqual(dates[0], dt.date(2026, 11, 30))
        self.assertEqual(len(dates), 7)
        self.assertTrue(all(day.weekday() == 0 for day in dates))

    def test_existing_refresh_keeps_all_activity_tables(self):
        import ast
        from types import SimpleNamespace
        path = Path(cfg.__file__).with_name('super_gift.py')
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
        tree.body = [node for node in tree.body if not (
            isinstance(node, ast.ImportFrom) and node.module == 'tkinter' or
            isinstance(node, ast.Import) and any(alias.name == 'requests' for alias in node.names))]
        namespace = {'__file__': str(path)}
        exec(compile(tree, str(path), 'exec'), namespace)
        closed = []
        namespace['requests'] = SimpleNamespace(Session=lambda: SimpleNamespace(close=lambda: closed.append(True)))
        namespace['load_cache'] = lambda: None
        namespace['_candidate_configs'] = lambda session: iter([('cg1_20261207_1.swf', 'official-resource', b'configuration')])
        tables = {**self.data['tables'], 'Reward.xml': [], 'Argot.xml': [{'id': '1'}]}
        namespace['_swf_blocks'] = lambda data: iter((name, name.encode()) for name in tables)
        namespace['_records'] = lambda data: tables[data.decode()]
        namespace['_mall_xml'] = lambda data: b'mall'
        namespace['parse_gifts'] = lambda content: [{'id': 123, 'name': 'test'}]
        namespace['save_cache'] = lambda result: result
        result = namespace['refresh'](force=True)
        self.assertEqual(result['activityTables']['version'], 'cg1_20261207_1')
        self.assertEqual(set(result['activityTables']['tables']), set(self.data['tables']))
        self.assertEqual(closed, [True])

    def test_fishing_panel_builds_actions_without_login(self):
        from types import SimpleNamespace
        created = []
        class Widget:
            def __init__(self, *args, **kwargs):
                self.options = kwargs
                self.index = None
                created.append(self)
            def pack(self, **kwargs): pass
            def current(self, value=None):
                if value is not None: self.index = value
                return self.index
        fake = SimpleNamespace(ttk=SimpleNamespace(Label=Widget, Frame=Widget, Combobox=Widget, Button=Widget,
                                                 Checkbutton=Widget, Spinbox=Widget), StringVar=Widget, BooleanVar=Widget)
        app = SimpleNamespace(_limited_page=lambda *args, **kwargs: Widget(), _ensure_login=lambda: False)
        with patch.dict(sys.modules, {'tkinter': fake}):
            fish.build_tab(app)
        actions = [w for w in created if 'command' in w.options]
        self.assertEqual(len(actions), 6)
        visible = [w for w in actions if not w.daily_hidden]
        self.assertEqual(len(visible), 1)
        self.assertIs(visible[0], app.btn_fishing_claim)
        self.assertEqual(visible[0].daily_label, '领取已完成任务及进度鱼钩')
        self.assertTrue(callable(visible[0].daily_run))
        for action in actions:
            action.options['command']()  # Logged-out controls never create a session.

    def test_batch_fishing_stop_conditions(self):
        self.assertIsNone(fish.batch_stop_reason(self.scene, self.config, 2))
        self.scene['curRecord']['itemsBag']['items'] = []
        self.assertIn('鱼钩不足', fish.batch_stop_reason(self.scene, self.config, 2))
        self.scene['curRecord']['itemsBag']['items'] = [{'id': 144100020, 'count': 1}]
        self.scene['curRecord']['itemsBag']['itemCount'] = 1
        self.assertIn('背包不足', fish.batch_stop_reason(self.scene, self.config, 2))

    def test_my_daily_filters_out_fishing_and_read_only_buttons(self):
        import ast
        path = Path(cfg.__file__).with_name('my_daily.py')
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
        assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                          and any(isinstance(t, ast.Name) and t.id == 'PAGE_TASK_FILTERS' for t in node.targets))
        filters = ast.literal_eval(assignment.value)
        self.assertEqual(filters['深海垂钓'], ('领取已完成任务及进度鱼钩',))


    def test_unused_zero_cooldown_can_omit_end_timestamp(self):
        flow = Flow([dict(self.state, fish={'activeId': 1463, 'cd': 0})])
        state = fish.state_request(flow, self.config, fish.points(self.scene))
        self.assertEqual(state['fish']['cdTime'], 0)
        flow = Flow([dict(self.state, fish={'activeId': 1463, 'cd': 5})])
        with self.assertRaises(RuntimeError): fish.state_request(flow, self.config, fish.points(self.scene))


if __name__ == '__main__':
    unittest.main()
