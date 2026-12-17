"""热闹圣诞节：免费通关圣诞跑酷并自动送礼冲称号。"""
import threading
import tkinter as tk
from tkinter import ttk

from count_states import usage
from inventory_warehouse import read_bag

TITLE = '热闹圣诞节'
DUNGEON_ID = 1014
ACTIVITY_DUNGEON = 67
ACTIVITY_GIFT = 68
MAX_FREE = 3
REQUIRED_EMPTY_SLOTS = 5
TARGET_STARS = 100

# 来源于当前官方配置 cg1_20261214_1 的 PropGift.xml / TitleOpen.xml。
GIFT_ITEMS = (
    ('165200005', '红苹果'),
    ('143200003', '拨浪鼓'),
    ('143200004', '小人书'),
    ('143200005', '冰糖葫芦'),
    ('143300006', '布娃娃'),
    ('143200008', '遥控赛车'),
)
KIDS = ('小童', '书小呆', '胖小墩', '萌小妹', '酷小弟')
STAR_ITEMS = ('144000002', '144100006', '144200008', '144300012', '144400008')
STAR_NAMES = ('快乐小白星', '快乐小绿星', '快乐小蓝星', '快乐小紫星', '快乐小金星')
TITLE_IDS = ('500014001', '510014001', '520014001', '530014001', '540014001')
GAINS = (
    (3, 5, 1, 1, 1, 1),
    (3, 1, 5, 1, 1, 1),
    (3, 1, 1, 5, 1, 1),
    (3, 1, 1, 1, 5, 1),
    (3, 1, 1, 1, 1, 5),
)


def config():
    from activity_config import related_rows, require_open
    dungeon_act = require_open(ACTIVITY_DUNGEON)
    gift_act = require_open(ACTIVITY_GIFT)
    if (dungeon_act.get('name') != '圣诞节副本' or str(dungeon_act.get('dungeonId')) != str(DUNGEON_ID)
            or gift_act.get('name') != '圣诞节送礼' or str(gift_act.get('childId')) != '1;2;3;4;5'):
        raise RuntimeError('热闹圣诞节活动配置发生变化，已停止')
    row = next((r for r in related_rows('Dungeon.xml') if str(r.get('id')) == str(DUNGEON_ID)), None)
    if (not row or row.get('name') != '圣诞跑酷' or row.get('classType') != 'Run3'
            or int(row.get('dailyCountMax', -1)) != MAX_FREE
            or int(row.get('consumePointTicket', -1)) != 0
            or int(row.get('challengeAgainByTicket', -1)) != 1):
        raise RuntimeError('圣诞跑酷免费规则发生变化，已停止')
    return {'dungeon': row, 'activities': (dungeon_act, gift_act),
            'ticket': int(row.get('ticket') or 0)}


def _check_session(app, client, slot):
    if app.client is not client or (app.current_save or {}).get('index') != slot:
        raise RuntimeError('账号或存档已切换，停止热闹圣诞节操作')


def _read_metrics(scene):
    cur = scene.get('curRecord') or {}
    bag = read_bag(cur.get('itemsBag'))
    used = int(usage(scene).get(DUNGEON_ID, 0))
    gifts = [int(bag['counts'].get(int(iid), 0)) for iid, _ in GIFT_ITEMS]
    stars = [int(bag['counts'].get(int(iid), 0)) for iid in STAR_ITEMS]
    capacity = bag.get('capacity')
    free_slots = None if capacity is None else int(capacity) - int(bag.get('used', 0))
    return {'used': used, 'max_free': MAX_FREE, 'gifts': gifts, 'stars': stars,
            'capacity': capacity, 'bag_used': bag.get('used'), 'free_slots': free_slots}


def _points(scene):
    user = scene.get('user') or {}
    values = (user.get('gem'), user.get('usedGem'))
    if any(v is None for v in values):
        raise RuntimeError('未能确认点券数据，已停止')
    return values


def _request(flow, route, payload):
    reply = flow.request('scene.copyHandler.' + route, payload, timeout=20)
    if not isinstance(reply, dict) or reply.get('code') != 200 or reply.get('error'):
        error = reply.get('error', reply.get('code')) if isinstance(reply, dict) else '无有效回包'
        raise RuntimeError('%s失败：%s' % (route, error))
    return reply


def _clear_once(flow, scene):
    p1 = (scene.get('curRecord') or {}).get('p1') or {}
    created = _request(flow, 'createSinglePlayerCopy', {'mid': DUNGEON_ID, 'costGem': 0})
    drops = created.get('drops') or {}
    copy_id = drops.get('copyId')
    if not copy_id:
        raise RuntimeError('创建圣诞跑酷副本未返回 copyId，停止')
    picks, mobs, kills, counts = [], [], [], {}
    exp = spirit = 0
    for drop in drops.get('newDrops') or []:
        if not isinstance(drop, dict):
            continue
        monster = str(drop.get('monsterId', '0'))
        index = drop.get('index', 0)
        exp += int(drop.get('exp', 0) or 0)
        spirit += int(drop.get('spirit', 0) or 0)
        groups = dict(drop.get('item') or {})
        for iid, values in (drop.get('feather') or {}).items():
            values = values if isinstance(values, list) else [values]
            groups.setdefault(iid, []).extend(values)
        if groups:
            mobs.append(monster)
            kills.append('%s_%s' % (monster, index))
        for iid, values in groups.items():
            for value in values if isinstance(values, list) else [values]:
                picks.append(value)
                count = int(value.get('count', 1) or 1) if isinstance(value, dict) else 1
                counts[str(iid)] = counts.get(str(iid), 0) + count
    _request(flow, 'bossDead', None)
    _request(flow, 'finishDungeon', {'dungeonId': DUNGEON_ID})
    payload = {
        'copyId': copy_id, 'pickItems': picks, 'mobIds': mobs, 'killMonsters': kills,
        'completed': 1, 'currentEXP': p1.get('experience', 0), 'pickExp': exp, 'pickSp': spirit,
        'propertyP1Str': ';'.join(str(p1.get(k, 0)) for k in
                                  ('hpMax', 'mpMax', 'atk', 'phyDef', 'reHP', 'reMP')),
        'propertyP2Total': 0, 'hitCombo': 100,
    }
    _request(flow, 'syncDropInfoNew', payload)
    return counts


def run_dungeon(app, expected_client=None, expected_slot=None):
    client = app.client if expected_client is None else expected_client
    slot = app.current_save['index'] if expected_slot is None else expected_slot
    data = config()
    total = 0
    aggregate = {}
    used_before = used_after = None
    flow = None
    try:
        while True:
            _check_session(app, client, slot)
            flow, _, scene = app._connect_and_enter(slot, expected_client=client)
            _check_session(app, client, slot)
            metrics = _read_metrics(scene)
            before_bag = read_bag((scene.get('curRecord') or {}).get('itemsBag'))
            before_counts = before_bag['counts']
            used = metrics['used']
            if used_before is None:
                used_before = used
            if used >= MAX_FREE:
                used_after = used
                if total == 0:
                    app._log('[热闹圣诞节] 今日圣诞跑酷免费次数已用完（%d/%d），跳过，不购买额外次数' %
                             (used, MAX_FREE))
                break
            if total >= MAX_FREE:
                raise RuntimeError('今日挑战次数异常，已停止')
            if metrics['free_slots'] is None or metrics['free_slots'] < REQUIRED_EMPTY_SLOTS:
                raise RuntimeError('道具背包不足%d个空格，未开图，请先清理' % REQUIRED_EMPTY_SLOTS)
            before_points = _points(scene)
            app._log('[热闹圣诞节] 圣诞跑酷第%d次开始，今日已用 %d/%d%s' % (
                total + 1, used, MAX_FREE,
                ('；不购买额外次数（%d点券/次）' % data['ticket']) if data['ticket'] else ''))
            counts = _clear_once(flow, scene)
            flow.disconnect()
            flow = None
            _check_session(app, client, slot)
            flow, _, after = app._connect_and_enter(slot, expected_client=client)
            _check_session(app, client, slot)
            after_metrics = _read_metrics(after)
            if after_metrics['used'] != used + 1:
                raise RuntimeError('圣诞跑酷次数未增加1（%d→%d），停止' %
                                   (used, after_metrics['used']))
            if _points(after) != before_points:
                raise RuntimeError('点券或累计消费发生变化，停止')
            after_bag = read_bag((after.get('curRecord') or {}).get('itemsBag'))
            expected = {str(k): int(v) for k, v in counts.items()}
            delta = {iid: after_bag['counts'].get(int(iid), 0) - before_counts.get(int(iid), 0)
                     for iid in expected}
            if delta != expected:
                raise RuntimeError('掉落验收入包不一致：预期%s，实际%s' % (expected, delta))
            for iid, count in expected.items():
                aggregate[iid] = aggregate.get(iid, 0) + count
            total += 1
            used_after = after_metrics['used']
            flow.disconnect()
            flow = None
            names = {iid: name for iid, name in GIFT_ITEMS}
            drop_text = '、'.join('%s×%d' % (names.get(str(iid), iid), count)
                                  for iid, count in expected.items()) or '无道具掉落'
            app._log('[热闹圣诞节] 圣诞跑酷第%d次结算成功：%s；今日次数 %d/%d' %
                     (total, drop_text, used_after, MAX_FREE))
            if used_after >= MAX_FREE:
                break
        return {'runs': total, 'drops': aggregate, 'used_before': used_before,
                'used_after': used_after}
    finally:
        if flow:
            flow.disconnect()


def build_gift_plan(gift_counts, star_counts, target=TARGET_STARS):
    gifts = [int(x) for x in gift_counts]
    stars = [int(x) for x in star_counts]
    steps = []

    def add(kid, index):
        iid = GIFT_ITEMS[index][0]
        if gifts[index] <= 0:
            raise RuntimeError('礼物库存不足，计划错误')
        gifts[index] -= 1
        stars[kid] += GAINS[kid][index]
        steps.append({'kid': kid + 1, 'index': index, 'itemId': iid,
                      'starId': STAR_ITEMS[kid], 'gain': GAINS[kid][index]})

    # 先送每个小朋友最喜欢的玩具（每次5星）。
    for kid in range(5):
        index = kid + 1
        while gifts[index] > 0 and stars[kid] < target:
            add(kid, index)
    # 再用红苹果补缺口较大的小朋友（每次3星）。
    while gifts[0] > 0 and any(stars[k] + 3 <= target for k in range(5)):
        kid = max((k for k in range(5) if stars[k] < target), key=lambda k: target - stars[k])
        add(kid, 0)
    # 用其他玩具补缺口；对应喜欢的小朋友优先（5星），否则给缺口最大者（1星）。
    while True:
        candidates = [index for index in range(1, 6) if gifts[index] > 0]
        if not candidates:
            break
        favorite = next((index for index in candidates if stars[index - 1] < target), None)
        if favorite is not None:
            add(favorite - 1, favorite)
            continue
        kid = max(range(5), key=lambda k: (target - stars[k], k))
        if stars[kid] >= target:
            break
        add(kid, candidates[0])
    # 最后若仍有缺口，再用剩余红苹果补齐。
    while gifts[0] > 0 and any(stars[k] < target for k in range(5)):
        kid = max((k for k in range(5) if stars[k] < target), key=lambda k: target - stars[k])
        add(kid, 0)
    return steps, gifts, stars


def run_gift(app, expected_client=None, expected_slot=None):
    client = app.client if expected_client is None else expected_client
    slot = app.current_save['index'] if expected_slot is None else expected_slot
    config()
    flow = None
    try:
        _check_session(app, client, slot)
        flow, _, scene = app._connect_and_enter(slot, expected_client=client)
        _check_session(app, client, slot)
        before_points = _points(scene)
        metrics = _read_metrics(scene)
        plan, remaining, final_stars = build_gift_plan(metrics['gifts'], metrics['stars'])
        if not plan:
            if all(x >= TARGET_STARS for x in metrics['stars']):
                app._log('[热闹圣诞节] 五个小朋友均已达到100星，无需送礼')
            else:
                app._log('[热闹圣诞节] 没有可赠送的节日礼物，或对应小朋友已满100星')
            return {'sent': 0, 'stars': final_stars, 'gift_counts': remaining}
        sent_counts = [0] * len(GIFT_ITEMS)
        actual_stars = list(metrics['stars'])
        for number, step in enumerate(plan, 1):
            _check_session(app, client, slot)
            reply = flow.request('scene.playerThirdHandler.christmasGift',
                                 {'id': step['kid'], 'index': step['index']}, timeout=20)
            if not isinstance(reply, dict) or reply.get('code') != 200 or reply.get('error'):
                error = reply.get('error', reply.get('code')) if isinstance(reply, dict) else '无有效回包'
                raise RuntimeError('送礼失败（第%d次）：%s' % (number, error))
            add_item = str(reply.get('addItemId'))
            sub_item = str(reply.get('subItemId'))
            add_count = int(reply.get('addCount', 0) or 0)
            sub_count = int(reply.get('subCount', 0) or 0)
            if (str(reply.get('id')) != str(step['kid']) or add_item != step['starId']
                    or sub_item != step['itemId'] or add_count != step['gain'] or sub_count != 1):
                raise RuntimeError('送礼回包与配置不一致，已停止并请核对：%s' % reply)
            sent_counts[step['index']] += 1
            actual_stars[step['kid'] - 1] += add_count
            if number <= 5 or number % 10 == 0 or number == len(plan):
                app._log('[热闹圣诞节] %s 收下 %s，%s +%d（%d/%d）' % (
                    KIDS[step['kid'] - 1], GIFT_ITEMS[step['index']][1],
                    STAR_NAMES[step['kid'] - 1], add_count,
                    actual_stars[step['kid'] - 1], TARGET_STARS))
        flow.disconnect()
        flow = None
        _check_session(app, client, slot)
        flow, _, after = app._connect_and_enter(slot, expected_client=client)
        _check_session(app, client, slot)
        if _points(after) != before_points:
            raise RuntimeError('点券或累计消费发生变化，停止')
        after_metrics = _read_metrics(after)
        expected_gifts = [metrics['gifts'][i] - sent_counts[i] for i in range(len(GIFT_ITEMS))]
        if after_metrics['gifts'] != expected_gifts:
            raise RuntimeError('重登后礼物库存与预期不一致，请刷新核对')
        if after_metrics['stars'] != actual_stars:
            raise RuntimeError('重登后快乐星星数量与预期不一致，请刷新核对')
        log_stars = '；'.join('%s %s %d/%d' % (KIDS[i], STAR_NAMES[i], actual_stars[i], TARGET_STARS)
                             for i in range(5))
        app._log('[热闹圣诞节] 送礼完成，共送 %d 件，重登核对成功：%s' % (len(plan), log_stars))
        return {'sent': len(plan), 'stars': actual_stars, 'gift_counts': after_metrics['gifts'],
                'steps': len(plan)}
    finally:
        if flow:
            flow.disconnect()


def refresh(app, expected_client=None, expected_slot=None):
    client = app.client if expected_client is None else expected_client
    slot = app.current_save['index'] if expected_slot is None else expected_slot
    config()
    flow = None
    try:
        _check_session(app, client, slot)
        flow, _, scene = app._connect_and_enter(slot, expected_client=client)
        _check_session(app, client, slot)
        metrics = _read_metrics(scene)
        app._log('[热闹圣诞节] 今日跑酷 %d/%d；背包空格 %s；礼物 %s；星星 %s' % (
            metrics['used'], MAX_FREE, metrics['free_slots'],
            dict(zip([x[1] for x in GIFT_ITEMS], metrics['gifts'])),
            dict(zip(STAR_NAMES, metrics['stars']))))
        return metrics
    finally:
        if flow:
            flow.disconnect()


def _status_text(metrics):
    if metrics is None:
        return '今日圣诞跑酷：待刷新；礼物与称号星级：待刷新'
    gifts = '、'.join('%s×%d' % (name, count) for (_, name), count in zip(GIFT_ITEMS, metrics['gifts']))
    stars = '；'.join('%s(%s) %d/%d%s' % (
        KIDS[i], STAR_NAMES[i], metrics['stars'][i], TARGET_STARS,
        ' 已达标' if metrics['stars'][i] >= TARGET_STARS else '') for i in range(5))
    return ('今日圣诞跑酷：已用 %d/%d，剩余免费 %d 次；背包空格：%s（跑酷至少需%d格）\n'
            '礼物库存：%s\n称号星级：%s' % (
                metrics['used'], MAX_FREE, max(0, MAX_FREE - metrics['used']),
                '未知' if metrics['free_slots'] is None else metrics['free_slots'],
                REQUIRED_EMPTY_SLOTS, gifts, stars))


def _post_status(app, client, slot, metrics):
    def update():
        if app.client is client and (app.current_save or {}).get('index') == slot:
            status = getattr(app, 'lbl_xmas_status', None)
            if status is not None:
                status.config(text=_status_text(metrics))
            title = getattr(app, 'lbl_xmas_title', None)
            if title is not None:
                if metrics is None:
                    title.config(text='称号进度：待刷新')
                else:
                    title.config(text='称号进度：' + '；'.join(
                        '%s %s %d/%d' % (KIDS[i], STAR_NAMES[i], metrics['stars'][i], TARGET_STARS)
                        for i in range(5)))
    app.root.after(0, update)


def _launch(app, action, worker):
    if not app._ensure_login() or getattr(app, '_limited_activity_busy', False):
        return
    client, slot = app.client, app.current_save['index']
    app._limited_activity_busy = True
    buttons = [getattr(app, n) for n in ('btn_xmas_refresh', 'btn_xmas_dungeon', 'btn_xmas_gift')
               if getattr(app, n, None) is not None]
    for button in buttons:
        button.config(state='disabled')

    def run():
        metrics = None
        try:
            if action == 'refresh':
                metrics = worker(client, slot)
            else:
                worker(client, slot)
        except Exception as error:
            app._log('[热闹圣诞节] 未完成：%s' % error)
        finally:
            try:
                if action != 'refresh' or metrics is None:
                    metrics = refresh(app, client, slot)
            except Exception as error:
                app._log('[热闹圣诞节] 刷新进度失败：%s' % error)
            _post_status(app, client, slot, metrics)

            def done():
                app._limited_activity_busy = False
                for button in buttons:
                    button.config(state='normal')
            app.root.after(0, done)

    threading.Thread(target=run, daemon=True).start()


def start_dungeon(app):
    _launch(app, 'dungeon', lambda c, s: _dungeon_then_gift(app, c, s, False))


def _dungeon_then_gift(app, client, slot, auto_gift):
    result = run_dungeon(app, client, slot)
    if auto_gift:
        app._log('[热闹圣诞节] 已开启通关后自动送礼，开始送礼')
        result = dict(result or {})
        result['gift'] = run_gift(app, client, slot)
    return result


def build_tab(app):
    tab = app._limited_page(TITLE, padding=12)
    from activity_config import add_period_label
    add_period_label(app, tab, TITLE)
    ttk.Label(tab, text='热闹圣诞节：圣诞跑酷每天免费3次，每次通关掉落红苹果、拨浪鼓、小人书、冰糖葫芦、娃娃、遥控赛车等；'
                       '通关不购买200点券额外次数，开图前需至少5个空背包格。',
              wraplength=900, foreground='blue').pack(anchor='w', pady=(0, 4))
    ttk.Label(tab, text='送礼优先给每个小朋友对应的喜爱玩具（每次5星），其次用红苹果（每次3星），'
                       '再用其他玩具补齐（1星），每个小朋友最多补到100星；只消耗活动掉落礼物，不消耗点券。',
              wraplength=900, foreground='gray').pack(anchor='w', pady=(0, 6))

    action = ttk.Frame(tab)
    action.pack(fill='x', pady=4)
    app.btn_xmas_refresh = ttk.Button(action, text='刷新热闹圣诞节进度',
                                      command=lambda: _launch(app, 'refresh',
                                                              lambda c, s: refresh(app, c, s)))
    app.btn_xmas_refresh.pack(side='left', padx=4)
    app.var_xmas_auto_gift = tk.BooleanVar(value=False)

    def start_dungeon():
        auto_gift = bool(app.var_xmas_auto_gift.get())
        _launch(app, 'dungeon', lambda c, s: _dungeon_then_gift(app, c, s, auto_gift))

    app.btn_xmas_dungeon = ttk.Button(
        action, text='自动通关圣诞跑酷（剩余免费次数）', command=start_dungeon)
    app.btn_xmas_dungeon.pack(side='left', padx=4)
    app.btn_xmas_gift = ttk.Button(action, text='自动送礼冲称号',
                                   command=lambda: _launch(app, 'gift',
                                                           lambda c, s: run_gift(app, c, s)))
    app.btn_xmas_gift.pack(side='left', padx=4)
    ttk.Checkbutton(action, text='通关后自动送礼（默认关闭）',
                    variable=app.var_xmas_auto_gift).pack(side='left', padx=8)

    app.lbl_xmas_status = ttk.Label(tab, text=_status_text(None), justify='left',
                                    wraplength=900)
    app.lbl_xmas_status.pack(anchor='w', pady=(8, 3))
    app.lbl_xmas_title = ttk.Label(tab, text='称号进度：待刷新', justify='left',
                                   wraplength=900, foreground='darkgreen')
    app.lbl_xmas_title.pack(anchor='w', pady=(0, 4))
    ttk.Label(tab, text='称号需要对应快乐星星达到100；本页只负责跑酷和送礼，不自动使用额外道具或购买次数。',
              wraplength=900, foreground='gray').pack(anchor='w')
