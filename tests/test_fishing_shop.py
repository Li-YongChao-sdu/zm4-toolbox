import copy
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fishing_activity as fish
from activity_config import fishing_config

def scene(coins=4, boxes=0):
    return {'user': {'gem':15,'usedGem':100}, 'curRecord': {'itemsBag': {'itemCount':20,
        'items':[{'id':143200015,'count':coins}]+([{'id':197100009,'count':boxes}] if boxes else [])}}}

class Flow:
    def __init__(self, reply=None):
        self.calls=[]
        self.reply=reply or {'code':200,'itemId':'197100009','addItem':{'id':'197100009','count':1}}
    def request(self, route, payload, **kw):
        self.calls.append((route,payload))
        return self.reply

class Shop(unittest.TestCase):
    def test_six_goods_and_prices(self):
        goods=fish.exchange_goods()
        self.assertEqual([int(g['id']) for g in goods],list(range(21001,21007)))
        self.assertEqual([int(g['purchaseNum']) for g in goods],[4,4,4,4,4,3])
    def test_same_live_exchange_and_reconnect_verification(self):
        flow=Flow(); before=scene()
        receipt=fish.exchange_once(flow,before,fishing_config(),21001,1)
        fish.verify_exchange(before,scene(0,1),receipt)
        self.assertEqual(flow.calls,[('scene.itemHandler.generalShop',{'goodsId':21001,'num':1})])
    def test_insufficient_coin_no_request(self):
        flow=Flow()
        with self.assertRaises(RuntimeError): fish.exchange_once(flow,scene(3),fishing_config(),21001,1)
        self.assertFalse(flow.calls)
    def test_invalid_quantity_no_request(self):
        for value in (0,-1,100,True,'abc','1.0','１'):
            flow=Flow()
            with self.assertRaises(RuntimeError): fish.exchange_once(flow,scene(),fishing_config(),21001,value)
            self.assertFalse(flow.calls)
    def test_full_bag_blocks_new_chest_but_allows_existing_stack(self):
        data=scene(); data['curRecord']['itemsBag']['itemCount']=1
        flow=Flow()
        with self.assertRaises(RuntimeError): fish.exchange_once(flow,data,fishing_config(),21001,1)
        self.assertFalse(flow.calls)
        data=scene(boxes=2); data['curRecord']['itemsBag']['itemCount']=2
        fish.exchange_once(Flow(),data,fishing_config(),21001,1)
    def test_batch_uses_exact_total(self):
        flow=Flow({'code':200,'itemId':197100009,'addItem':{'id':197100009,'count':2}})
        receipt=fish.exchange_once(flow,scene(8),fishing_config(),21001,2)
        self.assertEqual(receipt['cost'],8)
        fish.verify_exchange(scene(8),scene(0,2),receipt)
    def test_response_mismatch_and_premium_change_stop_no_retry(self):
        for reply in ({'code':500,'error':'不足'}, {'code':200,'gem':14},
                      {'code':200,'itemId':197100009,'addItem':{'id':197100009,'count':2}}):
            flow=Flow(reply)
            with self.assertRaises(RuntimeError): fish.exchange_once(flow,scene(),fishing_config(),21001,1)
            self.assertEqual(len(flow.calls),1)
    def test_reconnect_mismatch_refused(self):
        receipt={'coin':143200015,'cost':4,'reward':197100009,'quantity':1}
        for data in (scene(1,1),scene(0,0),scene(0,2)):
            with self.assertRaises(RuntimeError): fish.verify_exchange(scene(),data,receipt)
        data=scene(0,1); data['user']['gem']=14
        with self.assertRaises(RuntimeError): fish.verify_exchange(scene(),data,receipt)
    def test_changed_price_or_currency_refused(self):
        import activity_config
        data=copy.deepcopy(activity_config.load())
        for key,value in (('consumeYB',1),('purchaseNum',5),('changeID',123),('isClose',1)):
            changed=copy.deepcopy(data)
            row=next(r for r in changed['tables']['Shop.xml'] if r['id']=='21001')
            row[key]=str(value)
            with patch('activity_config.load',return_value=changed):
                with self.assertRaises(RuntimeError): fish.exchange_goods()
    def test_expired_no_request(self):
        flow=Flow()
        with patch('activity_config.require_open',side_effect=RuntimeError('已过期')):
            with self.assertRaises(RuntimeError): fish.exchange_once(flow,scene(),fishing_config(),21001,1)
        self.assertFalse(flow.calls)

if __name__=='__main__': unittest.main()
