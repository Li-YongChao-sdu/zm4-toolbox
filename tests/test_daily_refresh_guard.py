"""日常任务失败后的刷新不得在队列执行期间另开同存档连接。"""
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


class Loop:
    def __init__(self):
        self.callbacks = []

    def after(self, delay, callback):
        self.callbacks.append(callback)

    def drain(self):
        for _ in range(100):
            if not self.callbacks:
                return
            self.callbacks.pop(0)()
        raise AssertionError('ui loop did not settle')


class Widget:
    def config(self, **kwargs):
        pass


class RefreshGuardTests(unittest.TestCase):
    def test_check_is_deferred_while_queue_active(self):
        env = load_methods({'_do_daily_task_check', '_request_daily_task_refresh'})
        app = types.SimpleNamespace(_quick_active=True, _daily_task_refresh_pending=False)
        app._do_daily_task_check = types.MethodType(env['_do_daily_task_check'], app)
        app._do_daily_task_check()
        self.assertTrue(app._daily_task_refresh_pending)

    def test_request_runs_immediately_when_idle(self):
        env = load_methods({'_do_daily_task_check', '_request_daily_task_refresh'})
        loop = Loop()
        app = types.SimpleNamespace(_quick_active=False, root=loop)
        app._do_daily_task_check = lambda: None
        app._request_daily_task_refresh = types.MethodType(env['_request_daily_task_refresh'], app)
        app._request_daily_task_refresh()
        self.assertFalse(getattr(app, '_daily_task_refresh_pending', False))
        self.assertEqual(len(loop.callbacks), 1)
        loop.drain()

    def test_queue_end_runs_deferred_daily_refresh(self):
        env = load_methods({'_quick_next'})
        loop = Loop()
        calls = []
        app = types.SimpleNamespace(
            root=loop, _quick_stopping=False, _quick_active=True, _quick_queue=[],
            _quick_tag=lambda: '[test]', _log=lambda text: None,
            lbl_quick_status=Widget(), btn_quick_run=Widget(), btn_quick_stop=Widget(),
            _quick_restore_msgbox=lambda: None, _quick_report=lambda: None,
            _count_refresh_pending=None, _daily_task_refresh_pending=True,
            _quick_quit_after=False,
            _do_daily_task_check=lambda: calls.append('daily'),
            _refresh_finished_counts=lambda *args: calls.append(('counts', args)),
        )
        app._quick_next = types.MethodType(env['_quick_next'], app)
        app._quick_next()
        loop.drain()
        self.assertEqual(calls, ['daily'])
        self.assertFalse(app._daily_task_refresh_pending)
        self.assertFalse(app._quick_active)

    def test_count_refresh_already_covers_daily_refresh(self):
        env = load_methods({'_quick_next'})
        loop = Loop()
        calls = []
        app = types.SimpleNamespace(
            root=loop, _quick_stopping=False, _quick_active=True, _quick_queue=[],
            _quick_tag=lambda: '[test]', _log=lambda text: None,
            lbl_quick_status=Widget(), btn_quick_run=Widget(), btn_quick_stop=Widget(),
            _quick_restore_msgbox=lambda: None, _quick_report=lambda: None,
            _count_refresh_pending=('slot', 'client'),
            _daily_task_refresh_pending=True, _quick_quit_after=False,
            _do_daily_task_check=lambda: calls.append('daily'),
            _refresh_finished_counts=lambda *args: calls.append(('counts', args)),
        )
        app._quick_next = types.MethodType(env['_quick_next'], app)
        app._quick_next()
        loop.drain()
        self.assertEqual(calls, [('counts', ('slot', 'client'))])
        self.assertFalse(app._daily_task_refresh_pending)


if __name__ == '__main__':
    unittest.main()
