"""神秘商店：新配置道具识别与购买边界回归。"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import activity_config as cfg
import daily_secret_shop as shop


class Flow:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def request(self, route, payload, timeout=15):
        self.calls.append((route, payload))
        return self.replies.pop(0)


class SecretShopTests(unittest.TestCase):
    def test_latest_config_contains_new_shop_items_and_vip(self):
        rows = {str(row['id']): row for row in cfg.related_rows('ShopItem.xml')}
        expected = {
            '1046': ('空谷枝', '102000017', '75000'),
            '2046': ('空谷枝', '102000017', '150000'),
            '3068': ('空谷枝', '102000017', '300000'),
            '1047': ('碧潮石', '103000017', '75000'),
            '2047': ('碧潮石', '103000017', '150000'),
            '3069': ('碧潮石', '103000017', '300000'),
            '1048': ('幽弦绢', '104000017', '75000'),
            '2048': ('幽弦绢', '104000017', '150000'),
            '3070': ('幽弦绢', '104000017', '300000'),
        }
        for goods_id, (name, item_id, spirit) in expected.items():
            row = rows.get(goods_id)
            self.assertIsNotNone(row, goods_id)
            self.assertEqual((row.get('name'), row.get('itemId'), row.get('consumeSpirit')),
                             (name, item_id, spirit))
            self.assertEqual(str(row.get('consumePointTicket')), '-1')
        vips = {str(row['id']): int(row.get('stallNum', 0)) for row in cfg.related_rows('VIP.xml')}
        self.assertEqual(vips['0'], 0)
        self.assertEqual(vips['1'], 5)

    def test_buy_recognizes_new_items_from_latest_config(self):
        scene = {'user': {'vipLevel': 0, 'gem': 15},
                 'curRecord': {'spirit': 400000, 'vipInfo': {'secretStallNum': 0}}}
        state1 = {'code': 200, 'spirit': 400000, 'secretStallNum': 4, 'vipSecretStallNum': 0,
                  'stallData': [{'stallId': 1, 'goodsId': 1046}, {'stallId': 3, 'goodsId': 3068}]}
        buy1 = {'code': 200, 'spirit': 100000, 'secretStallNum': 3, 'gem': 15}
        state2 = {'code': 200, 'spirit': 100000, 'secretStallNum': 3, 'vipSecretStallNum': 0,
                  'stallData': [{'stallId': 1, 'goodsId': 1046}]}
        buy2 = {'code': 200, 'spirit': 25000, 'secretStallNum': 2, 'gem': 15}
        flow = Flow([state1, buy1, state2, buy2])
        logs = []
        with patch.object(shop.time, 'sleep', lambda value: None):
            bought = shop.buy(flow, scene, 2, logs.append)
        self.assertEqual(bought, 2)
        self.assertEqual([route for route, _ in flow.calls],
                         ['scene.itemHandler.enterSecretShop', 'scene.itemHandler.secretShop',
                          'scene.itemHandler.enterSecretShop', 'scene.itemHandler.secretShop'])
        self.assertEqual(flow.calls[1][1], {'stallId': 3, 'type': 1})
        self.assertEqual(flow.calls[3][1], {'stallId': 1, 'type': 1})
        self.assertTrue(any('第1次：格位3，空谷枝，消耗300000灵魂' in line for line in logs))
        self.assertTrue(any('第2次：格位1，空谷枝，消耗75000灵魂' in line for line in logs))
        self.assertFalse(any('缺少价格配置' in line for line in logs))


if __name__ == '__main__':
    unittest.main()
