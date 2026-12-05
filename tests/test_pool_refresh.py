"""Server refresh capability fallback; fake transports only, no network."""
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]/'app/src/main/python'
sys.path[:0] = [str(ROOT), str(ROOT/'mobile/server'), str(ROOT/'mobile/bridge')]
import zm4_server
import zm4_toolbox
from zm4_toolbox import ToolBoxApp


class PoolRefreshTests(unittest.TestCase):
    def setUp(self):
        self.enabled = patch.object(zm4_toolbox, 'KEEP_SESSION', True)
        self.enabled.start()
        self.addCleanup(self.enabled.stop)
        self.app = ToolBoxApp.__new__(ToolBoxApp)
        self.app._log = Mock()
        self.client = SimpleNamespace(uid='offline-user')

    def seed_pool(self, reply=None):
        flow = Mock()
        flow.request.return_value = reply
        self.app._session_pool = {
            'uid':self.client.uid, 'slot':3, 'flow':flow, 'handle':object(),
            'entry':{'record':{'fixture':True}}, 'last_used':time.monotonic(),
            'scene':{'code':200,'curRecord':{'stale':True}},
        }
        return flow, self.app._session_pool

    def test_exact_server_rejection_disables_future_refresh(self):
        flow, pool = self.seed_pool({'code':500, 'error':'存档已登陆,请先退出'})
        self.assertIsNone(self.app._take_pooled_session(self.client,3))
        self.assertIs(self.app.pool_refresh_supported,False)
        self.assertIsNone(self.app._session_pool)
        flow.request.assert_called_once_with('scene.playerHandler.enterScene',None,timeout=12)
        flow.disconnect.assert_called_once_with()
        next_flow, _ = self.seed_pool({'code':200,'curRecord':{'fresh':True}})
        self.assertIsNone(self.app._take_pooled_session(self.client,3))
        next_flow.request.assert_not_called()
        next_flow.disconnect.assert_called_once_with()
        self.app._log.assert_called_once()

    def test_normal_200_reuses_handle_with_fresh_scene(self):
        scene = {'code':200,'curRecord':{'fresh':True}}
        flow, pool = self.seed_pool(scene)
        result = self.app._take_pooled_session(self.client,3)
        self.assertIs(result[0],pool['handle'])
        self.assertIs(result[1],pool['entry'])
        self.assertIs(result[2],scene)
        self.assertNotIn('stale',result[2]['curRecord'])
        self.assertTrue(getattr(self.app,'pool_refresh_supported',True))
        flow.disconnect.assert_not_called()

    def test_account_change_closes_pool_without_refresh(self):
        flow, _ = self.seed_pool({'code':200,'curRecord':{'fresh':True}})
        self.assertIsNone(self.app._take_pooled_session(SimpleNamespace(uid='different-user'),3))
        self.assertIsNone(self.app._session_pool)
        flow.request.assert_not_called()
        flow.disconnect.assert_called_once_with()

    def test_slot_change_closes_pool_without_refresh(self):
        flow, _ = self.seed_pool({'code':200,'curRecord':{'fresh':True}})
        self.assertIsNone(self.app._take_pooled_session(self.client,5))
        self.assertIsNone(self.app._session_pool)
        flow.request.assert_not_called()
        flow.disconnect.assert_called_once_with()

    def test_network_exception_does_not_permanently_disable_refresh(self):
        flow, _ = self.seed_pool()
        flow.request.side_effect = TimeoutError('offline timeout')
        self.assertIsNone(self.app._take_pooled_session(self.client,3))
        self.assertTrue(getattr(self.app,'pool_refresh_supported',True))
        flow.disconnect.assert_called_once_with()
        next_flow, _ = self.seed_pool({'code':200,'curRecord':{'fresh':True}})
        self.assertIsNotNone(self.app._take_pooled_session(self.client,3))
        next_flow.request.assert_called_once()

    def test_other_business_errors_do_not_disable_refresh(self):
        for reply in ({'code':500,'error':'other error'},
                      {'code':500,'error':'存档已登录，请先退出'},
                      {'code':200,'error':'存档已登陆,请先退出'},
                      {'code':500,'error':'存档已登陆,请先退出 '},
                      {'code':500,'error':'存档已登陆,请先退出','curRecord':{'stale':True}}):
            if reply['code']==500 and reply['error']=='存档已登陆,请先退出':
                # Even a stale record in an error reply must never be accepted.
                continue
            with self.subTest(reply=reply):
                flow, _ = self.seed_pool(reply)
                self.assertIsNone(self.app._take_pooled_session(self.client,3))
                self.assertTrue(getattr(self.app,'pool_refresh_supported',True))
                flow.disconnect.assert_called_once_with()

    def test_exact_rejection_with_stale_record_is_not_success(self):
        flow, _ = self.seed_pool({'code':500,'error':'存档已登陆,请先退出','curRecord':{'stale':True}})
        self.assertIsNone(self.app._take_pooled_session(self.client,3))
        self.assertFalse(self.app.pool_refresh_supported)
        flow.disconnect.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
