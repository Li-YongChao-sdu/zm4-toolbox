import copy
import unittest
from unittest.mock import patch
import wanling_tickets as w


def scene(tickets=0, spirit=6000):
    return {'user': {'gem': 15, 'usedGem': 100}, 'curRecord': {
        'spirit': spirit, 'weekBuyGoodsNum': [],
        'itemsBag': {'itemCount': 20, 'items': [{'id': w.ITEM, 'count': tickets}] if tickets else []}}}


class Tickets(unittest.TestCase):
    def test_official_soul_goods(self):
        self.assertEqual(int(w.ticket_goods()['consumeSpirit']), 2000)

    def test_purchase_then_reconnect_verified(self):
        calls = []
        def request(route, payload):
            calls.append((route, payload))
            return {'code': 200, 'itemId': int(w.ITEM), 'spirit': 4000, 'gem': 15}
        before = w.buy_one(request, scene())
        w.verify_purchase(before, scene(1, 4000))
        self.assertEqual(calls, [('scene.itemHandler.generalShop', {'goodsId': 6066, 'num': 1})])

    def test_no_request_for_insufficient_soul_full_bag_quota_existing_ticket(self):
        cases = [scene(spirit=1999), scene(1), scene(), scene()]
        cases[2]['curRecord']['itemsBag'] = {'itemCount': 1, 'items': [{'id': '123', 'count': 1}]}
        cases[3]['curRecord']['weekBuyGoodsNum'] = [{'itemId': int(w.ITEM), 'num': 10}]
        for data in cases:
            with self.subTest(data=data), patch('wanling_tickets.ticket_goods'), patch('builtins.print'):
                def forbidden(*args): self.fail('unexpected purchase')
                with self.assertRaises(RuntimeError): w.buy_one(forbidden, data)

    def test_rejection_no_retry(self):
        calls = []
        def request(*args):
            calls.append(args)
            return {'code': 500, 'error': '限购'}
        with self.assertRaises(RuntimeError): w.buy_one(request, scene())
        self.assertEqual(len(calls), 1)

    def test_wrong_item_currency_and_reconnect_mismatch_stop(self):
        for reply in ({'code': 200, 'itemId': 123},
                      {'code': 200, 'itemId': w.ITEM, 'gem': 14},
                      {'code': 200, 'itemId': w.ITEM, 'spirit': 3000}):
            with self.subTest(reply=reply), self.assertRaises(RuntimeError):
                w.buy_one(lambda *a: reply, scene())
        before = w.snapshot(scene())
        for data in (scene(0, 4000), scene(1, 3999), scene(2, 4000)):
            with self.assertRaises(RuntimeError): w.verify_purchase(before, data)

    def test_changed_price_or_other_currency_refused(self):
        row = w.ticket_goods()
        for key, value in (('consumeSpirit', 2500), ('consumeYB', 1), ('petjjcMoney', 200), ('isClose', 1)):
            changed = dict(row, **{key: value})
            with patch('activity_config.load', return_value={'tables': {'Shop.xml': [changed]}}):
                with self.assertRaises(RuntimeError): w.ticket_goods()

    def test_identical_build_can_supplement_old_cache(self):
        data = copy.deepcopy(w.activity_config.load())
        data['tables'].pop('Shop.xml', None)
        with patch('activity_config.load', return_value=data):
            self.assertEqual(int(w.ticket_goods()['id']), 6066)
        data['sha256'] = 'different'
        with patch('activity_config.load', return_value=data):
            with self.assertRaises(RuntimeError): w.ticket_goods()


if __name__ == '__main__':
    unittest.main()
