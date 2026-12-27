"""地藏/虚空藏：一键运行与我的日常队列无人值守时不弹确认框。"""
import ast
from pathlib import Path
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_special_run(messagebox):
    tree = ast.parse((ROOT / 'zm4_toolbox.py').read_text(encoding='utf-8-sig'))
    app = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ToolBoxApp')
    funcs = [n for n in app.body if isinstance(n, ast.FunctionDef) and n.name == '_do_special_run']
    started = []

    class FakeThread:
        def __init__(self, target=None, args=(), daemon=None):
            started.append((target, args, daemon))

        def start(self):
            pass

    env = {'threading': types.SimpleNamespace(Thread=FakeThread), 'messagebox': messagebox}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(ROOT / 'zm4_toolbox.py'), 'exec'), env)
    return env['_do_special_run'], started


class Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class Button:
    def __init__(self):
        self.states = []

    def config(self, **kwargs):
        self.states.append(kwargs.get('state'))


class SpecialQuickTests(unittest.TestCase):
    def app(self, quick):
        return types.SimpleNamespace(
            _quick_active=quick,
            _ensure_login=lambda: True,
            _log=lambda message: self.logs.append(message),
            logs=self.logs,
            _set_special_run_state=lambda state: self.states.append(state),
            btn_special_check=Button(),
            special_groups={'dizang': {
                'options': [{'id': 6021, 'name': '地藏冥殿', 'boss': '宝珠地藏',
                             'daily_max': 3, 'shared_ids': [6021, 6022, 6023, 6024, 6025]}],
                'boss_var': Var('宝珠地藏'), 'count_var': Var('1')}},
            _special_run_worker=lambda tasks: None,
        )

    def setUp(self):
        self.logs = []
        self.states = []

    def test_queue_skips_confirmation(self):
        def askyesno(*args, **kwargs):
            raise AssertionError('队列执行不应弹出确认框')

        func, started = load_special_run(types.SimpleNamespace(
            askyesno=askyesno, showwarning=lambda *a, **k: None))
        app = self.app(True)
        func(app, 'dizang')
        self.assertEqual(len(started), 1)
        self.assertEqual(started[0][0], app._special_run_worker)
        self.assertTrue(any('跳过确认：地藏冥殿（宝珠地藏）：1次' in line for line in self.logs))
        self.assertIn('disabled', self.states)

    def test_manual_click_still_confirms(self):
        calls = []

        def askyesno(*args, **kwargs):
            calls.append(args)
            return False

        func, started = load_special_run(types.SimpleNamespace(
            askyesno=askyesno, showwarning=lambda *a, **k: None))
        func(self.app(False), 'dizang')
        self.assertEqual(len(calls), 1)
        self.assertEqual(started, [])
        self.assertFalse(any('跳过确认' in line for line in self.logs))


if __name__ == '__main__':
    unittest.main()
