"""凶兽入侵：在配置副本中寻找凶兽，仅拾取凶兽宝箱并采用失败结算。"""
import threading
import time
import tkinter as tk
from tkinter import ttk

from inventory_warehouse import read_bag

TITLE = '凶兽入侵'
ACTIVITY_ID = 560
BOX_ITEM_ID = 197300007
BOX_NAME = '凶兽宝箱'


def config(current=None):
    from activity_config import load, related_rows, require_open
    act = require_open(ACTIVITY_ID, current)
    if act.get('name') != TITLE:
        raise RuntimeError('凶兽入侵活动配置名称变化，已停止')
    if str(act.get('itemId')) != str(BOX_ITEM_ID):
        raise RuntimeError('凶兽入侵奖励道具配置变化，已停止')
    common = related_rows('Common.xml')
    row = next((row for row in common if isinstance(row, dict)
                and row.get('dungeonActivityMonsterIDs') is not None), None)
    if row is None:
        raise RuntimeError('最新配置缺少凶兽入侵怪物列表（Common.dungeonActivityMonsterIDs）')
    monster_ids = [part.strip() for part in str(row['dungeonActivityMonsterIDs']).split(';')
                   if part.strip()]
    try:
        max_count = int(row.get('dungeonActivityMax', 0) or 0)
    except (TypeError, ValueError):
        max_count = 0
    if not monster_ids or max_count <= 0:
        raise RuntimeError('凶兽入侵怪物或每日上限配置异常，已停止')
    dungeons = {str(item['id']): item for item in related_rows('Dungeon.xml')}
    choices = []
    for item in related_rows('DungeonActivity.xml'):
        if not isinstance(item, dict) or str(item.get('isDungeonActivity')) != '1':
            continue
        mid = str(item.get('id'))
        dungeon = dungeons.get(mid)
        if dungeon is None:
            continue
        if str(item.get('monsterID')) not in monster_ids:
            continue
        if str(dungeon.get('consumePointTicket')) != '0':
            continue
        if str(dungeon.get('ticket') or '').strip() not in ('', '0'):
            continue
        try:
            chance = float(item.get('dungeonActivityChance') or 0)
            role_level = int(item.get('rolelevel') or 0)
            mid_int = int(mid)
        except (TypeError, ValueError):
            continue
        if chance <= 0 or mid_int <= 0:
            continue
        choices.append({'mid': mid_int, 'name': str(item.get('name') or dungeon.get('name') or mid),
                        'monsterId': str(item['monsterID']), 'chance': chance,
                        'rolelevel': role_level,
                        'fromId': str(dungeon.get('fromId') or ''),
                        'prevId': str(dungeon.get('prevId') or '')})
    if not choices:
        raise RuntimeError('凶兽入侵没有可用的免费副本配置，已停止')
    choices.sort(key=lambda item: (-item['chance'], item['mid']))
    return {'activity': act, 'monsterIds': set(monster_ids), 'max': max_count,
            'choices': choices, 'version': load()['version']}


def default_dungeon(cfg, copy_history=None):
    """默认选择当前存档可进入的最高关主线副本（普通主线 ID<300）。"""
    cleared = set()
    for entry in copy_history or []:
        if isinstance(entry, dict):
            try:
                if int(entry.get('num', 0) or 0) > 0:
                    cleared.add(str(int(entry.get('id', 0))))
            except (TypeError, ValueError):
                continue
    mainline = [item for item in cfg['choices'] if item['mid'] < 300]
    if mainline:
        unlocked = [item for item in mainline
                    if str(item['mid']) in cleared
                    or item.get('fromId') in cleared
                    or item.get('prevId') in cleared
                    or item.get('fromId') in ('', '-1', '0')]
        if unlocked:
            return max(unlocked, key=lambda item: item['mid'])
        return min(mainline, key=lambda item: item['mid'])
    return max(cfg['choices'], key=lambda item: item['mid'])


def pick_dungeon(cfg, preferred_mid=None, copy_history=None):
    if preferred_mid is not None:
        row = next((item for item in cfg['choices'] if item['mid'] == int(preferred_mid)), None)
        if row is None:
            raise RuntimeError('所选副本不在本期凶兽入侵免费副本列表，请刷新配置')
        return row
    return default_dungeon(cfg, copy_history)


def activity_count(entry):
    record = (entry or {}).get('record')
    if not isinstance(record, dict) or 'dungeonActivityCnt' not in record:
        raise RuntimeError('未能读取今日凶兽入侵次数，停止执行')
    try:
        count = int(record.get('dungeonActivityCnt'))
    except (TypeError, ValueError):
        raise RuntimeError('今日凶兽入侵次数格式异常，停止执行')
    if count < 0:
        raise RuntimeError('今日凶兽入侵次数异常，停止执行')
    return count


def points(scene):
    user = (scene or {}).get('user') or {}
    values = (user.get('gem'), user.get('usedGem'))
    if any(value is None for value in values):
        raise RuntimeError('缺少点券数据，已停止')
    return values


def history_entry(scene, mid):
    history = (scene or {}).get('curRecord', {}).get('copyHistory')
    if not isinstance(history, list):
        return None
    for row in history:
        if isinstance(row, dict) and str(row.get('id')) == str(mid):
            return dict(row)
    return None


def _check_session(app, client, slot):
    if app.client is not client or (app.current_save or {}).get('index') != slot:
        raise RuntimeError('账号或存档已切换，停止凶兽入侵操作')


def _request(flow, route, payload):
    reply = flow.request('scene.copyHandler.' + route, payload, timeout=20)
    if not isinstance(reply, dict) or reply.get('code') != 200 or reply.get('error'):
        error = reply.get('error', reply.get('code')) if isinstance(reply, dict) else '无有效回包'
        raise RuntimeError('%s失败：%s' % (route, error))
    return reply


def find_activity_drop(drops, monster_ids):
    matches = [drop for drop in (drops.get('newDrops') or [])
               if isinstance(drop, dict) and str(drop.get('monsterId')) in monster_ids]
    if not matches:
        raise RuntimeError('副本掉落中没有凶兽，已放弃该副本（未结算）')
    if len(matches) > 1:
        raise RuntimeError('副本出现%d只凶兽，与配置不符，已停止' % len(matches))
    return matches[0]


def build_settlement(scene, drops, drop, mid):
    monster = str(drop.get('monsterId'))
    index = drop.get('index', 0)
    picks, counts = [], {}
    for item_id, values in (drop.get('item') or {}).items():
        values = values if isinstance(values, list) else [values]
        for value in values:
            picks.append(value)
            if isinstance(value, dict):
                count = int(value.get('count', 1) or 1)
            else:
                count = 1
            counts[str(item_id)] = counts.get(str(item_id), 0) + count
    if int(counts.get(str(BOX_ITEM_ID), 0)) < 1:
        raise RuntimeError('凶兽掉落不含凶兽宝箱，已停止')
    p1 = (scene.get('curRecord') or {}).get('p1') or {}
    payload = {
        'copyId': drops['copyId'], 'pickItems': picks, 'mobIds': [monster],
        'killMonsters': ['%s_%s' % (monster, index)], 'completed': 0,
        'currentEXP': p1.get('experience', 0),
        'pickExp': int(drop.get('exp', 0) or 0),
        'pickSp': int(drop.get('spirit', 0) or 0),
        'propertyP1Str': ';'.join(str(p1.get(key, 0)) for key in
                                  ('hpMax', 'mpMax', 'atk', 'phyDef', 'reHP', 'reMP')),
        'propertyP2Total': 0, 'hitCombo': 100,
    }
    return {'payload': payload, 'counts': counts, 'monsterId': monster, 'index': index}


def run_once(flow, entry, scene, cfg, dungeon):
    count_before = activity_count(entry)
    if count_before >= cfg['max']:
        raise RuntimeError('今日凶兽宝箱已达上限（%d/%d），无需继续' % (count_before, cfg['max']))
    bag = read_bag((scene.get('curRecord') or {}).get('itemsBag'))
    if bag['capacity'] is not None and bag['capacity'] - bag['used'] < 1:
        raise RuntimeError('道具背包不足1个空格，请先清理')
    baseline = points(scene)
    history_before = history_entry(scene, dungeon['mid'])
    created = _request(flow, 'createSinglePlayerCopy',
                       {'mid': int(dungeon['mid']), 'costGem': 0})
    drops = created.get('drops') or {}
    if not drops.get('copyId'):
        raise RuntimeError('创建副本未返回 copyId，已停止')
    drop = find_activity_drop(drops, cfg['monsterIds'])
    settlement = build_settlement(scene, drops, drop, dungeon['mid'])
    time.sleep(0.5)
    _request(flow, 'bossDead', None)
    _request(flow, 'finishDungeon', {'dungeonId': int(dungeon['mid'])})
    reply = _request(flow, 'syncDropInfoNew', settlement['payload'])
    return {'dungeon': dungeon, 'countBefore': count_before, 'points': baseline,
            'bag': bag, 'historyBefore': history_before, 'settlement': settlement,
            'reply': reply}


def verify_after(result, entry, scene):
    mid = result['dungeon']['mid']
    count_after = activity_count(entry)
    if count_after != result['countBefore'] + 1:
        raise RuntimeError('今日凶兽入侵次数未增加1（%d→%d），已停止' % (
            result['countBefore'], count_after))
    if points(scene) != result['points']:
        raise RuntimeError('点券或累计消费发生变化，已停止')
    after_bag = read_bag((scene.get('curRecord') or {}).get('itemsBag'))
    expected = {int(key): int(value) for key, value in result['settlement']['counts'].items()}
    delta = {iid: after_bag['counts'].get(iid, 0) - result['bag']['counts'].get(iid, 0)
             for iid in expected}
    if delta != expected:
        raise RuntimeError('凶兽宝箱入包数量与掉落不一致：预期%s，实际%s' % (expected, delta))
    if history_entry(scene, mid) != result['historyBefore']:
        raise RuntimeError('失败结算后副本%s通关次数发生变化，已停止' % mid)
    return delta


def run(app, expected_client=None, expected_slot=None, preferred_mid=None):
    client = app.client if expected_client is None else expected_client
    slot = app.current_save['index'] if expected_slot is None else expected_slot
    cfg = config()
    summary = {'runs': 0, 'boxes': 0, 'countBefore': None, 'countAfter': None,
               'mid': None, 'dungeons': []}
    flow = None
    try:
        while True:
            _check_session(app, client, slot)
            flow, entry, scene = app._connect_and_enter(slot, expected_client=client)
            _check_session(app, client, slot)
            count = activity_count(entry)
            if summary['countBefore'] is None:
                summary['countBefore'] = count
            summary['countAfter'] = count
            if count >= cfg['max']:
                if summary['runs'] == 0:
                    app._log('[凶兽入侵] 今日凶兽宝箱已达上限（%d/%d），跳过，不消耗点券' % (
                        count, cfg['max']))
                break
            if summary['runs'] >= cfg['max']:
                raise RuntimeError('今日次数异常，已停止')
            dungeon = pick_dungeon(cfg, preferred_mid,
                                   (scene.get('curRecord') or {}).get('copyHistory'))
            if summary['mid'] is None:
                summary['mid'] = dungeon['mid']
            app._log('[凶兽入侵] 今日进度 %d/%d，选择副本 %s（%s，凶兽 %s），免费创建' % (
                count, cfg['max'], dungeon['name'], dungeon['mid'], dungeon['monsterId']))
            result = run_once(flow, entry, scene, cfg, dungeon)
            flow.disconnect()
            flow = None
            _check_session(app, client, slot)
            flow, entry, scene = app._connect_and_enter(slot, expected_client=client)
            _check_session(app, client, slot)
            delta = verify_after(result, entry, scene)
            box_count = int(delta.get(int(BOX_ITEM_ID), 0))
            summary['runs'] += 1
            summary['boxes'] += box_count
            summary['countAfter'] = result['countBefore'] + 1
            if dungeon['mid'] not in summary['dungeons']:
                summary['dungeons'].append(dungeon['mid'])
            app._log('[凶兽入侵] 第%d次结算成功：%s×%d，重登核验通过；今日进度 %d/%d，'
                     '点券未变，副本通关次数未增加' % (
                         summary['runs'], BOX_NAME, box_count, summary['countAfter'], cfg['max']))
            flow.disconnect()
            flow = None
            if summary['countAfter'] >= cfg['max']:
                break
        return summary
    finally:
        if flow:
            flow.disconnect()


def refresh(app, expected_client=None, expected_slot=None):
    client = app.client if expected_client is None else expected_client
    slot = app.current_save['index'] if expected_slot is None else expected_slot
    cfg = config()
    flow = None
    try:
        _check_session(app, client, slot)
        flow, entry, scene = app._connect_and_enter(slot, expected_client=client)
        _check_session(app, client, slot)
        count = activity_count(entry)
        bag = read_bag((scene.get('curRecord') or {}).get('itemsBag'))
        metrics = {'count': count, 'max': cfg['max'],
                   'box': bag['counts'].get(BOX_ITEM_ID, 0),
                   'deadline': cfg['activity']['underTime'],
                   'choices': len(cfg['choices']), 'version': cfg['version']}
        app._log('[凶兽入侵] ' + _status_text(metrics))
        return metrics
    finally:
        if flow:
            flow.disconnect()


def _status_text(metrics):
    if metrics is None:
        return '今日凶兽宝箱进度：待刷新；请登录并选择存档后点击「刷新今日进度」'
    return ('今日凶兽宝箱：%d/%d；背包中凶兽宝箱：%d 个；活动截止：%s（北京时间）；'
            '可用免费副本：%d 个（配置%s）') % (
                metrics['count'], metrics['max'], metrics['box'], metrics['deadline'],
                metrics['choices'], metrics['version'])


def _post_status(app, client, slot, metrics):
    def update():
        if app.client is client and (app.current_save or {}).get('index') == slot:
            label = getattr(app, 'lbl_xsrq_status', None)
            if label is not None:
                label.config(text=_status_text(metrics))
    app.root.after(0, update)


def _selected_mid(app):
    choice = getattr(app, 'cmb_xsrq_dungeon', None)
    if choice is None:
        return None
    try:
        index = int(choice.current())
    except (TypeError, ValueError):
        return None
    mids = getattr(app, '_xsrq_mids', [])
    if 0 <= index < len(mids):
        return mids[index]
    return None


def _launch(app, action, worker):
    if not app._ensure_login() or getattr(app, '_limited_activity_busy', False):
        return
    client, slot = app.client, app.current_save['index']
    preferred_mid = _selected_mid(app) if action == 'run' else None
    app._limited_activity_busy = True
    buttons = [getattr(app, name) for name in ('btn_xsrq_refresh', 'btn_xsrq_run')
               if getattr(app, name, None) is not None]
    for button in buttons:
        button.config(state='disabled')

    def run_worker():
        metrics = None
        try:
            if action == 'refresh':
                metrics = worker(client, slot)
            else:
                worker(client, slot, preferred_mid)
        except Exception as error:
            app._log('[凶兽入侵] 未完成：%s' % error)
        finally:
            try:
                if action != 'refresh' or metrics is None:
                    metrics = refresh(app, client, slot)
            except Exception as error:
                app._log('[凶兽入侵] 刷新进度失败：%s' % error)
            _post_status(app, client, slot, metrics)

            def done():
                app._limited_activity_busy = False
                for button in buttons:
                    button.config(state='normal')
            app.root.after(0, done)

    threading.Thread(target=run_worker, daemon=True).start()


def build_tab(app):
    tab = app._limited_page(TITLE, padding=12)
    from activity_config import add_period_label
    add_period_label(app, tab, TITLE)
    try:
        cfg = config()
        labels = ['默认最高关主线（按存档进度自动选择）']
        labels += ['%s（ID %s，概率%g%%）' % (row['name'], row['mid'], row['chance'] * 100)
                   for row in cfg['choices']]
        mids = [None] + [row['mid'] for row in cfg['choices']]
        max_text = str(cfg['max'])
        hint = ('配置%s：每日上限 %d 个；默认自动选择当前存档可进入的最高关主线副本，'
                '当前共 %d 个可刷免费副本，概率为配置中的凶兽出现概率。') % (
                    cfg['version'], cfg['max'], len(cfg['choices']))
    except Exception as error:
        labels = ['默认最高关主线（配置不可用）']
        mids = [None]
        max_text = '3'
        hint = '凶兽入侵配置不可用：%s；请刷新配置。' % error
    app._xsrq_mids = mids
    ttk.Label(tab, text='凶兽入侵：活动期间在配置副本中会出现凶兽（混沌等），击败后掉落凶兽宝箱×1；'
                       '每日最多获得 %s 个（读取 Common.dungeonActivityMax）。' % max_text,
              wraplength=900, foreground='blue').pack(anchor='w', pady=(0, 4))
    ttk.Label(tab, text='本页仅免费创建副本（costGem=0），只击败凶兽并拾取凶兽宝箱，采用失败结算（completed=0），'
                       '不拾取普通怪物掉落、不增加副本通关次数、不消耗点券；达到每日上限自动停止。'
                       '开刷前请预留至少1个道具背包空格。',
              wraplength=900, foreground='gray').pack(anchor='w', pady=(0, 6))

    form = ttk.Frame(tab)
    form.pack(fill='x', pady=4)
    ttk.Label(form, text='副本：').pack(side='left')
    app.var_xsrq_dungeon = tk.StringVar(value=labels[0])
    app.cmb_xsrq_dungeon = ttk.Combobox(form, textvariable=app.var_xsrq_dungeon,
                                        values=labels, state='readonly', width=52)
    app.cmb_xsrq_dungeon.current(0)
    app.cmb_xsrq_dungeon.pack(side='left', padx=6)

    action = ttk.Frame(tab)
    action.pack(fill='x', pady=4)
    app.btn_xsrq_refresh = ttk.Button(
        action, text='刷新今日进度',
        command=lambda: _launch(app, 'refresh', lambda c, s: refresh(app, c, s)))
    app.btn_xsrq_refresh.pack(side='left', padx=4)
    app.btn_xsrq_run = ttk.Button(
        action, text='免费刷取剩余凶兽宝箱',
        command=lambda: _launch(app, 'run', lambda c, s, m: run(app, c, s, m)))
    app.btn_xsrq_run.pack(side='left', padx=4)

    app.lbl_xsrq_status = ttk.Label(tab, text=_status_text(None), justify='left',
                                    wraplength=900)
    app.lbl_xsrq_status.pack(anchor='w', pady=(8, 3))
    ttk.Label(tab, text=hint, wraplength=900, foreground='gray').pack(anchor='w')
