# -*- coding: utf-8 -*-
"""节日双倍BUFF：读取最新 Activity.xml 的 type=1/buff 活动，按时段领取并重登核对。"""
import threading
from datetime import datetime, timezone, timedelta
import tkinter as tk
from tkinter import ttk

TITLE = '节日双倍BUFF'
ROUTE = 'scene.playerHandler.rewardGiftByFree'
FORMAT = '%Y/%m/%d-%H:%M:%S'
BEIJING = timezone(timedelta(hours=8))


def _parse_time(value):
    try:
        return datetime.strptime(str(value).strip(), FORMAT)
    except (TypeError, ValueError):
        return None


def _buff_ids(raw):
    result = []
    for part in str(raw or '').split(';'):
        part = part.strip()
        if not part or part == '-1':
            continue
        try:
            value = int(part)
        except ValueError:
            raise RuntimeError('节日双倍BUFF场景ID配置异常：%s' % raw)
        if value <= 0:
            raise RuntimeError('节日双倍BUFF场景ID配置异常：%s' % raw)
        if value not in result:
            result.append(value)
    return result


def _normalize_now(value):
    if value is None:
        return datetime.now(BEIJING).replace(tzinfo=None)
    if value.tzinfo is not None:
        return value.astimezone(BEIJING).replace(tzinfo=None)
    return value


def _week_open(row, current):
    return str((current.weekday() + 1) % 7) in str(row.get('week') or '').split(';')


def buff_config():
    from activity_config import load, related_rows
    result = []
    for row in related_rows('Activity.xml'):
        if not isinstance(row, dict):
            continue
        if str(row.get('type')) != '1' or str(row.get('itemType')) != 'buff':
            continue
        scenes = _buff_ids(row.get('buffSceneId'))
        if not scenes:
            continue
        start = _parse_time(row.get('shelfTime'))
        end = _parse_time(row.get('underTime'))
        if start is None or end is None:
            continue
        # 历史配置里出现过 shelfTime 年份写成前一年、月日相同的活动，按结束日当天归一。
        if (start.date() != end.date() and start.month == end.month
                and start.day == end.day and start.year != end.year):
            start = start.replace(year=end.year)
        if start > end:
            continue
        try:
            activity_id = int(row['id'])
        except (KeyError, TypeError, ValueError):
            continue
        if activity_id <= 0:
            continue
        result.append({
            'id': activity_id, 'name': str(row.get('name') or activity_id),
            'start': start, 'end': end, 'buffSceneId': scenes,
            'week': str(row.get('week') or '0;1;2;3;4;5;6'),
        })
    result.sort(key=lambda item: (item['start'], item['id']))
    return {'rows': result, 'version': load()['version']}


def active_buffs(now=None, config=None):
    current = _normalize_now(now)
    cfg = config or buff_config()
    return [row for row in cfg['rows']
            if row['start'] <= current <= row['end'] and _week_open(row, current)]


def today_buffs(now=None, config=None):
    current = _normalize_now(now)
    cfg = config or buff_config()
    return [row for row in cfg['rows']
            if row['start'].date() <= current.date() <= row['end'].date()
            and _week_open(row, current)]


def window_text(row):
    if row['start'].date() == row['end'].date():
        return row['start'].strftime('%H:%M') + '–' + row['end'].strftime('%H:%M')
    return row['start'].strftime('%m/%d %H:%M') + '–' + row['end'].strftime('%m/%d %H:%M')


def claimed_ids(scene):
    raw = ((scene or {}).get('curRecord') or {}).get('giftList')
    result = set()

    def add(value):
        if isinstance(value, dict):
            for key in ('id', 'activeId', 'giftId'):
                if key in value:
                    add(value[key])
                    return
            return
        try:
            result.add(str(int(value)))
        except (TypeError, ValueError):
            pass

    if isinstance(raw, dict):
        for key, value in raw.items():
            try:
                result.add(str(int(key)))
            except (TypeError, ValueError):
                add(value)
    elif isinstance(raw, (list, tuple, set)):
        for value in raw:
            add(value)
    return result


def points(scene):
    user = (scene or {}).get('user') or {}
    values = (user.get('gem'), user.get('usedGem'))
    if any(value is None for value in values):
        raise RuntimeError('缺少点券数据，已停止')
    return values


def _check_session(app, client, slot):
    if app.client is not client or (app.current_save or {}).get('index') != slot:
        raise RuntimeError('账号或存档已切换，停止节日双倍BUFF操作')


def server_now(flow):
    reply = flow.request('scene.playerSecondHandler.getCurDateTime', {}, timeout=15)
    if not isinstance(reply, dict) or reply.get('code') != 200 or reply.get('error'):
        error = reply.get('error', reply.get('code')) if isinstance(reply, dict) else '无有效回包'
        raise RuntimeError('无法确认服务器时间：%s' % error)
    stamp = reply.get('time')
    if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or stamp < 1000000000000:
        raise RuntimeError('无法确认服务器时间，停止执行')
    return datetime.fromtimestamp(stamp / 1000, BEIJING).replace(tzinfo=None)


def claim_active(flow, scene, row):
    baseline = points(scene)
    reply = flow.request(ROUTE, {'activeId': int(row['id'])}, timeout=20)
    if not isinstance(reply, dict):
        raise RuntimeError('领取回包不是对象，结果待核实；不自动重试')
    if reply.get('code') != 200 or reply.get('error'):
        text = str(reply.get('error', reply.get('code')))
        if any(word in text for word in ('不能重复领取', '已经领取', '已领取')):
            return {'already': True, 'id': row['id'], 'points': baseline}
        raise RuntimeError('领取失败：%s；未自动重试' % text)
    if reply.get('activeId') is not None and str(reply['activeId']) != str(row['id']):
        raise RuntimeError('领取回包活动ID不符，结果待核实；不自动重试')
    buffs = reply.get('buffs')
    if not isinstance(buffs, list):
        raise RuntimeError('领取回包缺少buffs，结果待核实；不自动重试')
    got = set()
    for item in buffs:
        if isinstance(item, dict) and item.get('buffId') is not None:
            try:
                got.add(int(item['buffId']))
            except (TypeError, ValueError):
                pass
    missing = [bid for bid in row['buffSceneId'] if bid not in got]
    if missing:
        raise RuntimeError('领取回包缺少场景BUFF %s，结果待核实；不自动重试' % missing)
    return {'already': False, 'id': row['id'], 'points': baseline,
            'buffs': [bid for bid in row['buffSceneId'] if bid in got]}


def run(app, expected_client=None, expected_slot=None):
    client = app.client if expected_client is None else expected_client
    slot = app.current_save['index'] if expected_slot is None else expected_slot
    flow = None
    try:
        _check_session(app, client, slot)
        flow, _, scene = app._connect_and_enter(slot, expected_client=client)
        _check_session(app, client, slot)
        current = server_now(flow)
        cfg = buff_config()
        active = active_buffs(current, cfg)
        if not active:
            today = today_buffs(current, cfg)
            detail = '、'.join('%s（%s）' % (row['name'], window_text(row))
                               for row in today) or '今日没有配置双倍BUFF'
            app._log('[节日双倍BUFF] 当前不在开放时段（%s），跳过' % detail)
            return {'skipped': True, 'reason': 'outside', 'date': current.strftime('%Y/%m/%d')}
        claimed = claimed_ids(scene)
        pending = [row for row in active if str(row['id']) not in claimed]
        if not pending:
            app._log('[节日双倍BUFF] 今日已领取：%s，无需重复' % '、'.join(row['name'] for row in active))
            return {'skipped': True, 'reason': 'claimed', 'ids': [row['id'] for row in active]}
        baseline = points(scene)
        claimed_now = []
        for row in pending:
            result = claim_active(flow, scene, row)
            if result['already']:
                app._log('[节日双倍BUFF] %s 服务器提示已领取，转入重登核对' % row['name'])
            else:
                claimed_now.append(row)
        flow.disconnect()
        flow = None
        _check_session(app, client, slot)
        flow, _, after = app._connect_and_enter(slot, expected_client=client)
        _check_session(app, client, slot)
        if points(after) != baseline:
            raise RuntimeError('重登后点券或累计消费变化，请核实')
        claimed_after = claimed_ids(after)
        for row in pending:
            if str(row['id']) not in claimed_after:
                raise RuntimeError('重登后未确认%s已领取，结果待核实；不自动重试' % row['name'])
        if claimed_now:
            buff_text = '、'.join(str(bid) for row in claimed_now for bid in row['buffSceneId'])
            app._log('[节日双倍BUFF] %s 领取成功：场景BUFF %s；已重登核对，点券未变' % (
                '、'.join(row['name'] for row in claimed_now), buff_text))
            return {'skipped': False, 'ids': [row['id'] for row in claimed_now],
                    'buffs': [bid for row in claimed_now for bid in row['buffSceneId']]}
        app._log('[节日双倍BUFF] 今日已领取（服务器确认），无需重复')
        return {'skipped': True, 'reason': 'claimed', 'ids': [row['id'] for row in pending]}
    finally:
        if flow:
            flow.disconnect()


def refresh(app, expected_client=None, expected_slot=None):
    client = app.client if expected_client is None else expected_client
    slot = app.current_save['index'] if expected_slot is None else expected_slot
    cfg = buff_config()
    flow = None
    try:
        _check_session(app, client, slot)
        flow, _, scene = app._connect_and_enter(slot, expected_client=client)
        _check_session(app, client, slot)
        current = server_now(flow)
        metrics = {
            'now': current, 'active': active_buffs(current, cfg),
            'today': today_buffs(current, cfg), 'claimed': claimed_ids(scene),
            'version': cfg['version'],
        }
        app._log('[节日双倍BUFF] ' + _status_text(metrics).replace('\n', '；'))
        return metrics
    finally:
        if flow:
            flow.disconnect()


def _status_text(metrics):
    if not metrics:
        return '登录并选择存档后点击「刷新双倍BUFF状态」'
    now = metrics['now']
    active = metrics['active']
    today = metrics['today']
    claimed = metrics['claimed']
    lines = ['服务器时间：%s' % now.strftime('%Y/%m/%d %H:%M:%S')]
    if active:
        for row in active:
            state = '今日已领取' if str(row['id']) in claimed else '当前可领取（免费）'
            lines.append('%s（%s）：%s；场景BUFF：%s' % (
                row['name'], window_text(row), state,
                '、'.join(str(bid) for bid in row['buffSceneId'])))
    elif today:
        for row in today:
            state = '今日已领取' if str(row['id']) in claimed else '当前不在开放时段'
            lines.append('%s 开放时段 %s：%s' % (row['name'], window_text(row), state))
    else:
        lines.append('今天没有配置节日双倍BUFF')
    lines.append('配置版本：%s；仅在配置时段内领取，不消耗点券。' % metrics.get('version', '?'))
    return '\n'.join(lines)


def _post_status(app, client, slot, metrics):
    def update():
        if app.client is client and (app.current_save or {}).get('index') == slot:
            label = getattr(app, 'lbl_festival_buff_status', None)
            if label is not None:
                label.config(text=_status_text(metrics))
    app.root.after(0, update)


def _launch(app, action, worker):
    if not app._ensure_login() or getattr(app, '_limited_activity_busy', False):
        return
    client, slot = app.client, app.current_save['index']
    app._limited_activity_busy = True
    buttons = [getattr(app, name) for name in ('btn_festival_buff_refresh', 'btn_festival_buff_claim')
               if getattr(app, name, None) is not None]
    for button in buttons:
        button.config(state='disabled')

    def run_worker():
        metrics = None
        try:
            if action == 'refresh':
                metrics = worker(client, slot)
            else:
                worker(client, slot)
        except Exception as error:
            app._log('[节日双倍BUFF] 未完成：%s' % error)
        finally:
            try:
                if action != 'refresh' or metrics is None:
                    metrics = refresh(app, client, slot)
            except Exception as error:
                app._log('[节日双倍BUFF] 刷新状态失败：%s' % error)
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
        cfg = buff_config()
        info = ('节日双倍BUFF：读取最新 Activity.xml 中 type=1、itemType=buff、带 buffSceneId 的活动，'
                '仅在配置时段内通过 rewardGiftByFree 领取今日BUFF；不消耗点券，不补领已过期时段。')
        rows = today_buffs(config=cfg)
        if rows:
            row = rows[0]
            info += '\n今日：%s（%s），场景BUFF：%s。' % (
                row['name'], window_text(row), '、'.join(str(bid) for bid in row['buffSceneId']))
        info += '\n配置版本：%s' % cfg['version']
    except Exception as error:
        info = '节日双倍BUFF配置不可用：%s；请刷新配置。' % error
    ttk.Label(tab, text=info, wraplength=900, foreground='blue').pack(anchor='w', pady=(0, 4))
    ttk.Label(tab, text='每个活动每日一次免费领取，领取后重登核对 giftList 记录与点券不变；'
                        '已领取或不在开放时段会自动跳过。',
              wraplength=900, foreground='gray').pack(anchor='w', pady=(0, 6))
    action = ttk.Frame(tab)
    action.pack(fill='x', pady=4)
    app.btn_festival_buff_refresh = ttk.Button(
        action, text='刷新双倍BUFF状态',
        command=lambda: _launch(app, 'refresh', lambda c, s: refresh(app, c, s)))
    app.btn_festival_buff_refresh.pack(side='left', padx=4)
    app.btn_festival_buff_claim = ttk.Button(
        action, text='领取今日双倍BUFF',
        command=lambda: _launch(app, 'claim', lambda c, s: run(app, c, s)))
    app.btn_festival_buff_claim.daily_label = '节日双倍BUFF·领取'
    app.btn_festival_buff_claim.pack(side='left', padx=4)
    app.lbl_festival_buff_status = ttk.Label(tab, text=_status_text(None), justify='left', wraplength=900)
    app.lbl_festival_buff_status.pack(anchor='w', pady=(8, 3))
    ttk.Label(tab, text='开放时段、场景BUFF和活动期限均来自本地最新官方 Activity.xml。',
              wraplength=900, foreground='gray').pack(anchor='w')
