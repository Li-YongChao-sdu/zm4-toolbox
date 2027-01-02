"""背包宝箱使用与所选道具出售的规则验证。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import inventory_warehouse as inv


def snapshot(counts, warehouse=None, gem=15, used_gem=53485, spirit=100):
    return {
        'backpack': {'counts': dict(counts)},
        'warehouse': {'counts': dict(warehouse or {})},
        'points': {'gem': gem, 'usedGem': used_gem},
        'spirit': spirit,
    }


class InventoryActionsTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            199000158: {'name': '摩愿防具', 'isSell': '0', 'price': '5',
                        'isUse': '2', 'describe': '打开后获得摩愿防具'},
            197300007: {'name': '凶兽宝箱', 'isSell': '0', 'price': '5',
                        'isUse': '1', 'describe': '打开后随机获得若干道具'},
            178200001: {'name': '血焰珠', 'isSell': '1', 'price': '5',
                        'isUse': '1', 'describe': '用于强化血焰系列宠物装备'},
            197000031: {'name': '摩多宝箱', 'isSell': '1', 'price': '5',
                        'isUse': '1', 'describe': '打开后随机获得青藤刺等'},
            106000001: {'name': '1级强化石', 'isSell': '0', 'price': '50',
                        'isUse': '0', 'describe': '用于强化装备'},
        }

    def test_is_openable_only_boxes(self):
        self.assertTrue(inv.is_openable(199000158, self.config))
        self.assertTrue(inv.is_openable(197300007, self.config))
        self.assertFalse(inv.is_openable(178200001, self.config))
        self.assertFalse(inv.is_openable(106000001, self.config))
        self.assertFalse(inv.is_openable(999999, self.config))

    def test_sell_plan_for_checks_config_and_bag(self):
        snap = snapshot({197000031: 38, 106000001: 17})
        self.assertEqual(inv.sell_plan_for(snap, self.config, 197000031), {197000031: 38})
        with self.assertRaises(RuntimeError):
            inv.sell_plan_for(snap, self.config, 106000001)
        with self.assertRaises(RuntimeError):
            inv.sell_plan_for(snap, self.config, 178200001)
        with self.assertRaises(RuntimeError):
            inv.sell_plan_for(snap, self.config, 197300007)

    def test_verify_sale(self):
        before = snapshot({197000031: 38, 106000001: 17}, {197300007: 1})
        after = snapshot({106000001: 17}, {197300007: 1}, spirit=180)
        inv.verify_sale(before, after, 197000031)
        with self.assertRaises(RuntimeError):
            inv.verify_sale(before, snapshot({197000031: 37, 106000001: 17}, {197300007: 1}), 197000031)
        with self.assertRaises(RuntimeError):
            inv.verify_sale(before, snapshot({106000001: 17}, {197300007: 2}), 197000031)
        with self.assertRaises(RuntimeError):
            inv.verify_sale(before, snapshot({106000001: 17}, {197300007: 1}, gem=16), 197000031)
        with self.assertRaises(RuntimeError):
            inv.verify_sale(before, snapshot({106000001: 17}, {197300007: 1}, spirit=90), 197000031)

    def test_verify_box_use(self):
        before = snapshot({199000158: 2, 106000001: 17}, {197300007: 1})
        after = snapshot({199000158: 1, 106000001: 17, 211007002: 1}, {197300007: 1})
        inv.verify_box_use(before, after, 199000158, 1)
        inv.verify_box_use(before, snapshot({199000158: 2, 106000001: 17}, {197300007: 1}), 199000158, 0)
        with self.assertRaises(RuntimeError):
            inv.verify_box_use(before, snapshot({199000158: 1, 106000001: 17}), 199000158, 2)
        with self.assertRaises(RuntimeError):
            inv.verify_box_use(before, snapshot({199000158: 1, 106000001: 16}), 199000158, 1)
        with self.assertRaises(RuntimeError):
            inv.verify_box_use(before, snapshot({199000158: 1, 106000001: 17}, {197300007: 1}, gem=16),
                               199000158, 1)

    def test_ui_wires_new_actions(self):
        source = (Path(inv.__file__)).read_text(encoding='utf-8-sig')
        self.assertIn('使用所选宝箱', source)
        self.assertIn('出售所选道具', source)
        self.assertIn("'use_box'", source)
        self.assertIn("'sell_selected'", source)
        self.assertIn("'scene.playerHandler.useItem'", source)
        self.assertIn("'scene.playerHandler.sellItem'", source)


if __name__ == '__main__':
    unittest.main()
