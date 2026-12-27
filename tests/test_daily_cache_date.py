"""跨天缓存失效：福禄寿次数、生存大冒险题目数据与“我的日常”队列。"""
import ast
from pathlib import Path
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_methods(names):
    tree = ast.parse((ROOT / 'zm4_toolbox.py').read_text(encoding='utf-8-sig'))
    app = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ToolBoxApp')
    funcs = [n for n in app.body if isinstance(n, ast.FunctionDef) and n.name in names]
    env = {}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(ROOT / 'zm4_toolbox.py'), 'exec'), env)
    return env


class Widget:
    def __init__(self):
        self.states = []
        self.texts = []

    def config(self, **kwargs):
        if 'state' in kwargs:
            self.states.append(kwargs['state'])
        if 'text' in kwargs:
            self.texts.append(kwargs['text'])


class Button(Widget):
    def __init__(self, disabled=False, callback=lambda: None):
        super().__init__()
        self.disabled = disabled
        self.callback = callback

    def instate(self, states):
        return self.disabled if 'disabled' in states else not self.disabled

    def invoke(self):
        self.callback()


class Loop:
    def __init__(self):
        self.callbacks = []

    def after(self, delay, callback):
        self.callbacks.append(callback)

    def drain(self):
        for _ in range(1000):
            if not self.callbacks:
                return
            self.callbacks.pop(0)()
        raise AssertionError('Queue did not finish')


class FulushouTests(unittest.TestCase):
    def make_app(self, today='2026-12-27'):
        env = load_methods({'_fulushou_done_today', '_fulushou_needs_refresh',
                            '_show_fulushou_counts'})
        app = types.SimpleNamespace(
            fls_status={mid: Widget() for mid in (2003, 2020, 2046)},
            fls_buttons={mid: Button() for mid in (2003, 2020, 2046)},
            _fulushou_counts_cache={2003: 1, 2020: 1, 2046: 1},
            _fulushou_counts_date='2026-12-26',
            _fulushou_refreshing=True,
            _fulushou_done=True,
            _today_key=lambda: today,
        )
        for name, func in env.items():
            if callable(func):
                setattr(app, name, types.MethodType(func, app))
        return app

    def test_yesterday_counts_do_not_mark_done(self):
        app = self.make_app()
        self.assertFalse(app._fulushou_done_today(2003))
        self.assertTrue(app._fulushou_needs_refresh())

    def test_refresh_resets_date_and_buttons(self):
        app = self.make_app()
        app._show_fulushou_counts({2003: 0, 2020: 1, 2046: 0})
        self.assertFalse(app._fulushou_done_today(2003))
        self.assertFalse(app._fulushou_needs_refresh())
        self.assertFalse(app._fulushou_done)
        self.assertEqual(app.fls_buttons[2003].states[-1], 'normal')
        self.assertEqual(app.fls_buttons[2020].states[-1], 'disabled')
        self.assertTrue(app._fulushou_done_today(2020))


class SurvivalTests(unittest.TestCase):
    def make_app(self, data, today='2026-12-27'):
        env = load_methods({'_survival_answers_done', '_survival_needs_prepare',
                            '_prepare_survival_answer'})
        app = types.SimpleNamespace(
            client=object(),
            current_save={},
            _survival_loading=False,
            _survival_data=data,
            _survival_state_date=data.get('date') if isinstance(data, dict) else None,
            _survival_finished_today=False,
            _today_key=lambda: today,
            logs=[],
            loaded=[],
        )
        app._log = app.logs.append
        app._load_survival = lambda: app.loaded.append(True)
        for name, func in env.items():
            if callable(func):
                setattr(app, name, types.MethodType(func, app))
        return app

    def test_yesterday_finished_data_is_stale(self):
        app = self.make_app({'date': '2026-12-26', 'qids': ['1'], 'cur_q': 1})
        self.assertFalse(app._survival_answers_done())
        self.assertTrue(app._survival_needs_prepare())

    def test_today_finished_data_is_done(self):
        app = self.make_app({'date': '2026-12-27', 'qids': ['1'], 'cur_q': 1})
        self.assertTrue(app._survival_answers_done())
        self.assertFalse(app._survival_needs_prepare())

    def test_prepare_reloads_stale_data(self):
        app = self.make_app({'date': '2026-12-26', 'qids': ['1'], 'cur_q': 1})
        app._prepare_survival_answer()
        self.assertIsNone(app._survival_data)
        self.assertEqual(app.loaded, [True])
        self.assertTrue(any('自动加载今日题目' in line for line in app.logs))

    def test_prepare_does_not_reload_today_data(self):
        app = self.make_app({'date': '2026-12-27', 'qids': ['1'], 'cur_q': 0})
        app._prepare_survival_answer()
        self.assertEqual(app.loaded, [])
        self.assertIsNotNone(app._survival_data)


class QueuePrepareTests(unittest.TestCase):
    def execute(self, button):
        env = load_methods({'_quick_next', '_quick_after_prepare', '_quick_wait'})
        app = types.SimpleNamespace(
            root=Loop(), _quick_stopping=False, _quick_active=True,
            _quick_queue=[], QUICK_PREPARE={},
            btn_quick_run=Button(), btn_quick_stop=Button(),
            lbl_quick_status=Button(),
            _count_refresh_pending=None,
        )
        started, finished, called, reports, logs = [], [], [], [], []
        app._log = logs.append
        app._quick_tag = lambda: '[test]'
        app._quick_begin_item = started.append
        app._quick_end_item = lambda label, *args: finished.append(label)
        app._quick_restore_msgbox = lambda: None
        app._quick_report = lambda: reports.append(True)
        for name, func in env.items():
            if callable(func):
                setattr(app, name, types.MethodType(func, app))
        task = types.SimpleNamespace(key='favorite', label='测试按钮',
                                     run=button.invoke, button=button)
        app._quick_queue.append(task)
        app._quick_next()
        app.root.drain()
        return app, started, finished, called, reports, logs

    def test_normal_button_done_is_skipped(self):
        button = Button()
        button.daily_is_done = lambda: True
        button.invoke = lambda: (_ for _ in ()).throw(AssertionError('不应执行已完成任务'))
        app, started, finished, called, reports, logs = self.execute(button)
        self.assertEqual(started, ['测试按钮'])
        self.assertEqual(finished, ['测试按钮'])
        self.assertTrue(any('跳过 测试按钮：今日已完成' in line for line in logs))

    def test_normal_button_needing_prepare_prepares_first(self):
        order = []
        button = Button()
        button.daily_is_done = lambda: False
        button.daily_needs_prepare = lambda: True

        def prepare():
            order.append('prepare')
            button.daily_needs_prepare = lambda: False

        def invoke():
            order.append('run')

        button.daily_prepare = prepare
        button.invoke = invoke
        app, started, finished, called, reports, logs = self.execute(button)
        self.assertEqual(order, ['prepare', 'run'])


if __name__ == '__main__':
    unittest.main()
