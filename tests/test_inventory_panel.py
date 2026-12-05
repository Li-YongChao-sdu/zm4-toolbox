"""Exercise the complete local warehouse refresh callback without any network."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]/'app/src/main/python'
sys.path[:0] = [str(ROOT), str(ROOT/'mobile/bridge')]
import fake_tk
import inventory_warehouse


class WarehousePanelTests(unittest.TestCase):
    def make_panel(self):
        class FakeFlow:
            def __init__(self):self.requests=[];self.closed=False
            def request(self, route, payload, **kwargs):
                self.requests.append((route,payload))
                self_test.assertEqual(route,'scene.playerSecondHandler.getWareHouseInfo')
                return {'code':200,'itemWareHouse':{'itemCount':20,'items':[]}}
            def disconnect(self):self.closed=True

        class App:
            def __init__(self):
                self.client=SimpleNamespace(uid='offline-client')
                self.current_save={'index':3}
                self.root=SimpleNamespace(after=lambda _delay, fn:fn())
                self.logs=[];self.connections=[];self.flow=FakeFlow()
            def _ensure_login(self):return True
            def _log(self,message,*args):self.logs.append(message)
            def _connect_and_enter(self,save_index=None,expected_client=None):
                self.connections.append((self,save_index,expected_client))
                if expected_client is not None and self.client is not expected_client:
                    raise RuntimeError('账号已切换，停止本次操作')
                return self.flow,{}, {'code':200,'curRecord':{'itemsBag':{'itemCount':20,'items':[]}},'user':{'gem':15,'usedGem':0}}

        self_test=self
        app=App()
        parent=fake_tk.Frame()
        inventory_warehouse.build_panel(app,parent)
        pending=[parent]
        while pending:
            node=pending.pop()
            if isinstance(node,fake_tk.Button) and node._text=='刷新背包/仓库':
                return app,node
            pending.extend(node._children)
        self.fail('Refresh button missing')

    def run_refresh(self, app, button, before_worker=None):
        class InlineThread:
            def __init__(self, target, **kwargs):self.target=target
            def start(self):
                if before_worker:before_worker()
                self.target()
        with patch.object(inventory_warehouse,'prop_config',return_value={}),patch.object(inventory_warehouse.threading,'Thread',InlineThread):
            button.invoke()

    def test_refresh_uses_bound_app_and_frozen_client_with_selected_slot(self):
        with patch.dict(sys.modules,{}):
            fake_tk.install()
            app,button=self.make_panel()
            client=app.client
            self.run_refresh(app,button)
        self.assertEqual(len(app.connections),1)
        owner,slot,expected=app.connections[0]
        self.assertIs(owner,app);self.assertEqual(slot,3);self.assertIs(expected,client)
        self.assertTrue(app.flow.closed)
        self.assertEqual(len(app.flow.requests),1)
        self.assertTrue(any('背包与仓库已读取' in message for message in app.logs),app.logs)
        self.assertFalse(any('AttributeError' in message for message in app.logs))

    def test_account_change_stops_before_reading_the_new_account(self):
        fake_tk.install()
        app,button=self.make_panel()
        original=app.client
        self.run_refresh(app,button,lambda:setattr(app,'client',SimpleNamespace(uid='another-offline-client')))
        self.assertIs(app.connections[0][2],original)
        self.assertEqual(app.flow.requests,[])
        self.assertTrue(any('账号已切换' in message for message in app.logs),app.logs)
        self.assertFalse(any('背包与仓库已读取' in message for message in app.logs))


if __name__=='__main__':unittest.main()
