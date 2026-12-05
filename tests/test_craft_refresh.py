"""Read-only material refresh regression; the real connection entry is mocked."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]/'app/src/main/python'
sys.path[:0] = [str(ROOT), str(ROOT/'mobile/server'), str(ROOT/'mobile/bridge')]
import zm4_server  # installs the same headless Tk used by Android
from zm4_toolbox import ToolBoxApp


class CraftMaterialRefreshTests(unittest.TestCase):
    def app(self, items):
        app = ToolBoxApp.__new__(ToolBoxApp)
        app._ensure_login = Mock(return_value=True)
        flow = Mock()
        scene = {'code':200, 'curRecord':{'itemsBag':{'items':items}}}
        app._connect_and_enter = Mock(return_value=(flow, {}, scene))
        app.var_craft_book = Mock()
        app.var_craft_book.get.return_value = 'selected-book'
        app._craft_book_ids = {'selected-book':123456}
        app.lbl_craft_mats = Mock()
        app._log = Mock()
        self.assertFalse(hasattr(app, 'flow'))
        return app, flow

    def test_selected_book_and_materials_from_current_save_snapshot(self):
        app, flow = self.app([{'id':123456,'count':2},
                             {'id':103000004,'count':150},
                             {'id':102000004,'count':70}])
        app._refresh_craft_mats()
        app._connect_and_enter.assert_called_once_with()
        self.assertEqual(app.lbl_craft_mats.config.call_args.kwargs['text'],
                         '制作书(123456): 2本 | 七彩晶: 150/120 | 玉荧草: 70/60')
        flow.disconnect.assert_called_once_with()
        flow.request.assert_not_called()  # no second enterScene or crafting mutation

    def test_dictionary_bag_and_split_stacks(self):
        app, flow = self.app({'a':{'itemId':'123456','num':'2'},
                             'b':{'id':123456,'count':3},
                             'c':{'id':103000004,'count':40},
                             'd':{'id':103000004,'count':80}})
        app._refresh_craft_mats()
        self.assertEqual(app.lbl_craft_mats.config.call_args.kwargs['text'],
                         '制作书(123456): 5本 | 七彩晶: 120/120 | 玉荧草: 0/60')
        flow.disconnect.assert_called_once_with()

    def test_no_login_does_not_open_game_connection(self):
        app, flow = self.app([])
        app._ensure_login.return_value = False
        app._refresh_craft_mats()
        app._connect_and_enter.assert_not_called()
        app.lbl_craft_mats.config.assert_not_called()

    def test_connection_failure_is_visible(self):
        app, flow = self.app([])
        app._connect_and_enter.side_effect = RuntimeError('offline fixture connection failure')
        app._refresh_craft_mats()
        self.assertEqual(app.lbl_craft_mats.config.call_args.kwargs['foreground'], 'red')
        self.assertIn('材料读取失败', app._log.call_args.args[0])
        flow.disconnect.assert_not_called()

    def test_malformed_material_quantity_still_disconnects(self):
        app, flow = self.app([{'id':123456,'count':'invalid'}])
        app._refresh_craft_mats()
        self.assertEqual(app.lbl_craft_mats.config.call_args.kwargs['foreground'], 'red')
        flow.disconnect.assert_called_once_with()
        flow.request.assert_not_called()


if __name__ == '__main__':
    unittest.main()
