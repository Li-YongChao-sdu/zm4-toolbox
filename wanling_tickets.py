"""万灵馆缺券时，仅购买已审核的斗宠商店灵魂商品；不重试交易。"""
import json
import activity_config

ITEM = '143300002'
GOODS = 6066
COST = 2000


def ticket_goods():
    data = activity_config.load()
    rows = data['tables'].get('Shop.xml')
    if rows is None:
        # Older refreshed caches may omit Shop. Supplement only the identical build.
        bundled = json.loads((activity_config.BASE / 'activity_runtime_config.json').read_text(encoding='utf-8-sig'))
        if not data.get('sha256') or any(data.get(k) != bundled.get(k) for k in ('version', 'sha256')):
            raise RuntimeError('商店配置不完整，请手动更新配置后再补券')
        rows = bundled['tables'].get('Shop.xml', [])
    row = next((r for r in rows if str(r.get('id')) == str(GOODS)), None)
    expected = {'type': 6, 'itemType': 1, 'itemId': int(ITEM), 'num': 1,
                'consumeSpirit': COST, 'weekPurchaseMaxNum': 10, 'isClose': 0}
    if row is None or any(int(row.get(k, -999)) != v for k, v in expected.items()):
        raise RuntimeError('灵魂挑战券商品配置发生变化，停止补券')
    other_costs = ('consumeYB', 'petjjcMoney', 'jjcMoney', 'yuanxiaoMoney', 'baoQuan',
                   'needDevote', 'integral', 'xinYuanBi', 'beiKe', 'bonusPoints',
                   'plantPoints', 'changeID', 'extGem', 'extNum')
    if any(int(row.get(k, 0)) > 0 for k in other_costs):
        raise RuntimeError('挑战券存在其他货币或道具费用，停止补券')
    if any(str(row.get(k, '-1')) not in ('-1', '0', '') for k in ('shelfTime', 'underTime', 'activeId')):
        raise RuntimeError('挑战券上架条件变化，停止补券')
    return row


def snapshot(scene):
    record = scene.get('curRecord') or {}
    user = scene.get('user') or {}
    values = {k: user.get(k) for k in ('gem', 'usedGem')}
    values['spirit'] = record.get('spirit')
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0 for v in values.values()):
        raise RuntimeError('灵魂或点券余额未知，停止补券')
    bag = record.get('itemsBag') or {}
    items = bag.get('items') or []
    if isinstance(items, dict):
        items = list(items.values())
    values['tickets'] = sum(int(i.get('num', i.get('count', 0))) for i in items if str(i.get('id')) == ITEM)
    values['free'] = int(bag.get('itemCount') or 0) - sum(int(i.get('num', i.get('count', 1))) > 0 for i in items)
    if int(bag.get('itemCount') or 0) <= 0:
        raise RuntimeError('背包容量未知，停止补券')
    return values


def buy_one(request, scene):
    ticket_goods()
    before = snapshot(scene)
    if before['tickets']:
        raise RuntimeError('仍有挑战券，无需补券')
    if before['spirit'] < COST or before['free'] < 1:
        raise RuntimeError('灵魂不足2000或背包已满，停止补券')
    weekly = (scene.get('curRecord') or {}).get('weekBuyGoodsNum', [])
    if not isinstance(weekly, list):
        raise RuntimeError('周限购数据格式未知，停止补券')
    used = sum(int(r['num']) for r in weekly if str(r.get('itemId')) == ITEM)
    if used < 0 or used >= 10:
        raise RuntimeError('挑战券本周灵魂购买额度不足，停止补券')
    reply = request('scene.itemHandler.generalShop', {'goodsId': GOODS, 'num': 1})
    if not isinstance(reply, dict) or reply.get('code') != 200 or reply.get('error') or str(reply.get('itemId')) != ITEM:
        raise RuntimeError('补券被拒绝或回包不完整，停止且不重试：' + str(reply))
    for owner in (reply, reply.get('user') or {}):
        for key in ('gem', 'usedGem'):
            if key in owner and owner[key] != before[key]:
                raise RuntimeError('补券点券核验异常，停止后续操作')
    if 'spirit' in reply and reply['spirit'] != before['spirit'] - COST:
        raise RuntimeError('补券灵魂扣除异常，停止后续操作')
    return before


def verify_purchase(before, scene):
    after = snapshot(scene)
    expected = dict(before, spirit=before['spirit'] - COST, tickets=before['tickets'] + 1)
    if any(after[k] != expected[k] for k in ('spirit', 'tickets', 'gem', 'usedGem')):
        raise RuntimeError('重登核验补券失败，停止挑战且不重试购买')
