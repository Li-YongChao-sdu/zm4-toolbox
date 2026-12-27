"""装备/魂器独立背包读取回归测试。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import activity_config as cfg
import inventory_warehouse as inv


class Flow:
    def __init__(self, reply):
        self.reply = reply

    def request(self, route, payload, timeout=20):
        return self.reply


class IndependentBagTests(unittest.TestCase):
    def test_read_independent_bag_capacity(self):
        bag = inv.read_independent_bag({
            'itemCount': 3, 'freeCount': 1,
            'items': [{'id': 230001005, 'entityId': 'a', 'level': 21},
                      {'id': 230001006, 'entityId': 'b', 'level': 30}]})
        self.assertTrue(bag['available'])
        self.assertEqual((bag['used'], bag['capacity'], bag['free']), (2, 3, 1))
        self.assertEqual(bag['items'][0]['entityId'], 'a')
        missing = inv.read_independent_bag(None)
        self.assertFalse(missing['available'])
        self.assertEqual(missing['items'], [])

    def test_inspect_inventory_includes_equipment_and_soul(self):
        scene = {
            'user': {'gem': 15, 'usedGem': 53485},
            'curRecord': {
                'itemsBag': {'itemCount': 10, 'items': [{'id': 150100001, 'count': 2}]},
                'equipsBag': {'itemCount': 5, 'freeCount': 4,
                              'items': [{'id': 230001005, 'entityId': 'eq1', 'level': 21}]},
            },
        }
        flow = Flow({'code': 200, 'itemWareHouse': {'itemCount': 8, 'items': []}})
        soul_bag = {'itemCount': 6, 'freeCount': 5,
                    'items': [{'id': 730000004, 'entityId': 's1', 'level': 12}]}
        snapshot = inv.inspect_inventory(flow, scene, soul_bag)
        self.assertEqual(snapshot['backpack']['counts'], {150100001: 2})
        self.assertTrue(snapshot['equipment']['available'])
        self.assertEqual(snapshot['equipment']['items'][0]['entityId'], 'eq1')
        self.assertTrue(snapshot['soul']['available'])
        self.assertEqual(snapshot['soul']['items'][0]['entityId'], 's1')
        self.assertEqual(snapshot['points'], {'gem': 15, 'usedGem': 53485})
        no_soul = inv.inspect_inventory(flow, scene)
        self.assertFalse(no_soul['soul']['available'])

    def test_format_stats(self):
        text = inv.format_stats({'atk': 437.5, 'dodge': 0.093, 'hpMax': 0, 'level': 21})
        self.assertIn('攻击:437.5', text)
        self.assertIn('闪避:0.093', text)
        self.assertNotIn('生命', text)
        self.assertEqual(inv.format_stats({}), '-')

    def test_equipment_names_include_magicweapon(self):
        names = cfg.equipment_names()
        self.assertEqual(names['469000003'], '摩多魂幡')
        self.assertEqual(names['225000004'], '浮行珠')
        self.assertEqual(names['230007001'], '多智火尖枪')


if __name__ == '__main__':
    unittest.main()
