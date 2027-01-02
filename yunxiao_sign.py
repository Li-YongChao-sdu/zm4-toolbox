"""云霄预热签到：按新配置表每日免费签到，重登核对奖励入包与点券。"""
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from inventory_warehouse import read_bag

TITLE = '云霄预热签到'
ACTIVITY_ID = 1465
KNOWN_NAMES = {'105200007': '补签卡', '199400038': '云霄创建宝箱', '197300007': '凶兽宝箱'}
_PROP_NAMES = None


def _date_key(value):
    """统一日期键为 YYYY/MM/DD；官方 YxSign.xml 的 1 月日期是不补零的。"""
    text = str(value).strip()
    try:
        return datetime.strptime(text, '%Y/%m/%d').strftime('%Y/%m/%d')
    except (TypeError, ValueError):
        return text


def item_name(item_id):
    global _PROP_NAMES
    try:
        from activity_config import prop_names
        name = prop_names().get(str(item_id))
        if name:
            return name
    except Exception:
        pass
    if _PROP_NAMES is None:
        names = {}
        try:
            path = Path(__file__).resolve().parent / 'output_cg1_20260921_1_2' / '150___Prop.xml.json'
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            rows = data.get('RECORD', data if isinstance(data, list) else [])
            if isinstance(rows, dict):
                rows = [rows]
            for row in rows:
                if isinstance(row, dict) and 'id' in row:
                    names[str(row['id'])] = str(row.get('name') or row['id'])
        except (OSError, ValueError, TypeError):
            names = {}
        _PROP_NAMES = names
    return _PROP_NAMES.get(str(item_id)) or KNOWN_NAMES.get(str(item_id)) or '道具%s' % item_id


def config(current=None):
    from activity_config import load, related_rows, require_open
    act = require_open(ACTIVITY_ID, current)
    if act.get('name') != TITLE:
        raise RuntimeError('云霄预热签到活动配置名称变化，已停止')
    common = related_rows('Common.xml')
    raw = next((row.get('yxSign') for row in common
                if isinstance(row, dict) and row.get('yxSign')), None)
    if not raw:
        raise RuntimeError('最新配置缺少云霄预热签到规则（Common.yxSign）')
    try:
        yx = json.loads(raw)
    except (TypeError, ValueError):
        raise RuntimeError('云霄预热签到规则格式异常，已停止')
    if not isinstance(yx, dict) or int(yx.get('activityId', -1)) != ACTIVITY_ID:
        raise RuntimeError('云霄预热签到规则活动ID与配置不符，已停止')
    target = int(yx.get('targetNum', 0) or 0)
    bu_prop = int(yx.get('buPropId', -1) or -1)
    box_prop = int(yx.get('propId', -1) or -1)
    if target <= 0 or bu_prop <= 0 or box_prop <= 0:
        raise RuntimeError('云霄预热签到累计奖励配置异常，已停止')
    rows = []
    for row in related_rows('YxSign.xml'):
        if not isinstance(row, dict):
            raise RuntimeError('YxSign.xml 配置格式异常，已停止')
        try:
            rid = int(row['id'])
            prop = int(row['propId'])
            num = int(row['num'])
            date = str(row['signTime']).strip()
            parsed_date = datetime.strptime(date, '%Y/%m/%d')
        except (KeyError, TypeError, ValueError):
            raise RuntimeError('YxSign.xml 签到奖励配置异常，已停止')
        if rid <= 0 or prop <= 0 or num <= 0:
            raise RuntimeError('YxSign.xml 签到奖励数值异常，已停止')
        rows.append({'id': rid, 'signTime': parsed_date.strftime('%Y/%m/%d'),
                     'propId': prop, 'num': num,
                     'title': str(row.get('title') or date), '_date': parsed_date})
    if not rows or len({row['signTime'] for row in rows}) != len(rows):
        raise RuntimeError('YxSign.xml 签到日期配置异常，已停止')
    rows.sort(key=lambda row: (row['_date'], row['id']))
    for row in rows:
        row.pop('_date')
    return {'activity': act, 'targetNum': target, 'buPropId': bu_prop, 'boxPropId': box_prop,
            'roleId': int(yx.get('roleId', -1) or -1), 'rows': rows,
            'version': load()['version']}


def server_today(flow):
    reply = flow.request('scene.playerSecondHandler.getCurDateTime', {}, timeout=15)
    if not isinstance(reply, dict) or reply.get('code') != 200 or reply.get('error'):
        error = reply.get('error', reply.get('code')) if isinstance(reply, dict) else '无有效回包'
        raise RuntimeError('无法确认服务器时间：%s' % error)
    stamp = reply.get('time')
    if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or stamp < 1000000000000:
        raise RuntimeError('无法确认服务器时间，停止执行')
    date = datetime.fromtimestamp(stamp / 1000, timezone(timedelta(hours=8)))
    if date.hour == 23 and date.minute == 59 and date.second >= 50:
        raise RuntimeError('临近服务器跨日，请稍后刷新再签到')
    return date.strftime('%Y/%m/%d')


def yx_state(scene):
    user = (scene or {}).get('user') or {}
    raw = user.get('yxSign')
    if not isinstance(raw, dict):
        raw = {}
    sign_day = raw.get('signDay')
    if not isinstance(sign_day, dict):
        sign_day = {}
    else:
        sign_day = {_date_key(key): value for key, value in sign_day.items()}
    try:
        days = int(raw.get('days', 0) or 0)
    except (TypeError, ValueError):
        days = 0
    return {'raw': raw, 'actId': raw.get('actId'), 'days': days, 'signDay': sign_day}


def points(scene):
    user = (scene or {}).get('user') or {}
    values = (user.get('gem'), user.get('usedGem'))
    if any(value is None for value in values):
        raise RuntimeError('缺少点券数据，已停止')
    return values


def _check_session(app, client, slot):
    if app.client is not client or (app.current_save or {}).get('index') != slot:
        raise RuntimeError('账号或存档已切换，停止云霄预热签到操作')


def _check_act_id(state):
    if state['actId'] is not None and str(state['actId']) != str(ACTIVITY_ID):
        raise RuntimeError('账号签到活动ID（%s）与配置不一致，已停止' % state['actId'])


def sign_session(flow, scene, cfg, today):
    """发送今日免费签到并校验回包；不自动重试。"""
    state = yx_state(scene)
    _check_act_id(state)
    if state['signDay'].get(today):
        raise RuntimeError('今日已签到，无需重复操作')
    row = next((row for row in cfg['rows'] if row['signTime'] == today), None)
    if row is None:
        raise RuntimeError('服务器日期%s不在云霄预热签到配置日期内，已停止' % today)
    bag = read_bag((scene.get('curRecord') or {}).get('itemsBag'))
    if bag['capacity'] is not None and bag['capacity'] - bag['used'] < 1:
        raise RuntimeError('道具背包不足1个空格，请先清理')
    baseline = points(scene)
    expected = {int(row['propId']): int(row['num'])}
    before_counts = {iid: bag['counts'].get(iid, 0) for iid in expected}
    reply = flow.request('scene.holidayHandler.yunXiaoSign',
                         {'id': int(row['id']), 'signed': 0}, timeout=20)
    if not isinstance(reply, dict) or reply.get('code') != 200 or reply.get('error'):
        error = reply.get('error', reply.get('code')) if isinstance(reply, dict) else '无有效回包'
        raise RuntimeError('云霄预热签到失败：%s' % error)
    yx = reply.get('yxSign')
    if not isinstance(yx, dict):
        raise RuntimeError('签到回包缺少 yxSign，结果待核实；不自动重试')
    if yx.get('actId') is not None and str(yx['actId']) != str(ACTIVITY_ID):
        raise RuntimeError('签到回包活动ID与配置不符，结果待核实；不自动重试')
    reply_day = yx.get('signDay')
    if isinstance(reply_day, dict):
        reply_day = {_date_key(key): value for key, value in reply_day.items()}
    if not isinstance(reply_day, dict) or not reply_day.get(today):
        raise RuntimeError('签到回包未确认今日已签到，结果待核实；不自动重试')
    try:
        days_reply = int(yx.get('days', 0) or 0)
    except (TypeError, ValueError):
        raise RuntimeError('签到回包累计天数格式异常，结果待核实；不自动重试')
    if days_reply != state['days'] + 1:
        raise RuntimeError('签到累计天数异常（%d→%d），结果待核实；不自动重试' % (
            state['days'], days_reply))
    received = {}
    for item in reply.get('give') or []:
        if not isinstance(item, dict):
            raise RuntimeError('签到回包奖励格式异常，结果待核实；不自动重试')
        try:
            iid = int(item['id'])
            count = int(item.get('count', 1) or 1)
        except (KeyError, TypeError, ValueError):
            raise RuntimeError('签到回包奖励格式异常，结果待核实；不自动重试')
        received[iid] = received.get(iid, 0) + count
    if received != expected:
        raise RuntimeError('签到回包奖励与配置不一致：预期%s，实际%s，结果待核实' % (
            expected, received))
    return {'skipped': False, 'date': today, 'row': row, 'expected': expected,
            'beforeCounts': before_counts, 'points': baseline,
            'daysBefore': state['days'], 'daysAfter': days_reply}


def verify_sign(result, after_scene):
    if points(after_scene) != result['points']:
        raise RuntimeError('重登后点券或累计消费变化，请核实')
    state = yx_state(after_scene)
    _check_act_id(state)
    if not state['signDay'].get(result['date']):
        raise RuntimeError('重登后未确认今日已签到，请刷新核对')
    if state['days'] != result['daysAfter']:
        raise RuntimeError('重登后累计签到天数与回包不一致（回包%d，实际%d）' % (
            result['daysAfter'], state['days']))
    bag = read_bag((after_scene.get('curRecord') or {}).get('itemsBag'))
    delta = {iid: bag['counts'].get(iid, 0) - result['beforeCounts'].get(iid, 0)
             for iid in result['expected']}
    if delta != result['expected']:
        raise RuntimeError('签到奖励入包不一致：预期%s，实际%s' % (result['expected'], delta))
    return delta


def refresh(app, expected_client=None, expected_slot=None):
    client = app.client if expected_client is None else expected_client
    slot = app.current_save['index'] if expected_slot is None else expected_slot
    cfg = config()
    flow = None
    try:
        _check_session(app, client, slot)
        flow, _, scene = app._connect_and_enter(slot, expected_client=client)
        _check_session(app, client, slot)
        today = server_today(flow)
        state = yx_state(scene)
        _check_act_id(state)
        row = next((row for row in cfg['rows'] if row['signTime'] == today), None)
        bag = read_bag((scene.get('curRecord') or {}).get('itemsBag'))
        metrics = {
            'date': today, 'row': row, 'days': state['days'], 'target': cfg['targetNum'],
            'signedToday': bool(state['signDay'].get(today)),
            'signedDates': sorted(key for key, value in state['signDay'].items() if value),
            'buCount': bag['counts'].get(cfg['buPropId'], 0),
            'boxCount': bag['counts'].get(cfg['boxPropId'], 0),
            'deadline': cfg['activity']['underTime'], 'version': cfg['version'],
        }
        app._log('[云霄预热签到] ' + _status_text(metrics).replace('\n', '；'))
        return metrics
    finally:
        if flow:
            flow.disconnect()


def run(app, expected_client=None, expected_slot=None):
    client = app.client if expected_client is None else expected_client
    slot = app.current_save['index'] if expected_slot is None else expected_slot
    cfg = config()
    flow = None
    try:
        _check_session(app, client, slot)
        flow, _, scene = app._connect_and_enter(slot, expected_client=client)
        _check_session(app, client, slot)
        today = server_today(flow)
        state = yx_state(scene)
        _check_act_id(state)
        row = next((row for row in cfg['rows'] if row['signTime'] == today), None)
        if row is None:
            raise RuntimeError('服务器日期%s不在云霄预热签到配置日期内，已停止' % today)
        if state['signDay'].get(today):
            app._log('[云霄预热签到] 今日(%s)已签到，累计 %d/%d，无需重复签到' % (
                today, state['days'], cfg['targetNum']))
            return {'skipped': True, 'date': today, 'days': state['days'],
                    'target': cfg['targetNum']}
        if server_today(flow) != today:
            raise RuntimeError('服务器日期已变化，请重新刷新')
        result = sign_session(flow, scene, cfg, today)
        flow.disconnect()
        flow = None
        _check_session(app, client, slot)
        flow, _, after = app._connect_and_enter(slot, expected_client=client)
        _check_session(app, client, slot)
        delta = verify_sign(result, after)
        app._log('[云霄预热签到] %s 签到成功：%s；累计 %d/%d；重登核验通过，点券未变' % (
            today, '、'.join('%s×%d' % (item_name(iid), count) for iid, count in delta.items()),
            result['daysAfter'], cfg['targetNum']))
        return {'skipped': False, 'date': today, 'row': row, 'items': delta,
                'days': result['daysAfter'], 'target': cfg['targetNum']}
    finally:
        if flow:
            flow.disconnect()


def _status_text(metrics):
    if metrics is None:
        return '今日签到状态：待刷新；请登录并选择存档后点击「刷新签到状态」'
    row = metrics.get('row')
    if row:
        reward = '%s×%d' % (item_name(row['propId']), row['num'])
        row_text = '今日(%s)签到奖励：%s' % (metrics['date'], reward)
    else:
        row_text = '服务器日期%s不在本期签到配置日期内' % metrics['date']
    state_text = '已签到' if metrics.get('signedToday') else '未签到，可免费领取'
    dates = '、'.join(metrics.get('signedDates') or []) or '无'
    return ('%s\n今日状态：%s；累计签到：%d/%d；已签日期：%s\n'
            '补签卡：%d 张（本页不自动补签）；云霄专属宝箱：%d 个；活动截止：%s（北京时间）') % (
                row_text, state_text, metrics['days'], metrics['target'], dates,
                metrics['buCount'], metrics['boxCount'], metrics['deadline'])


def _post_status(app, client, slot, metrics):
    def update():
        if app.client is client and (app.current_save or {}).get('index') == slot:
            label = getattr(app, 'lbl_yunxiao_status', None)
            if label is not None:
                label.config(text=_status_text(metrics))
    app.root.after(0, update)


def _launch(app, action, worker):
    if not app._ensure_login() or getattr(app, '_limited_activity_busy', False):
        return
    client, slot = app.client, app.current_save['index']
    app._limited_activity_busy = True
    buttons = [getattr(app, name) for name in ('btn_yunxiao_refresh', 'btn_yunxiao_sign')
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
            app._log('[云霄预热签到] 未完成：%s' % error)
        finally:
            try:
                if action != 'refresh' or metrics is None:
                    metrics = refresh(app, client, slot)
            except Exception as error:
                app._log('[云霄预热签到] 刷新进度失败：%s' % error)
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
        info = ('云霄预热签到：每日签到领取对应奖励；累计签到 %d 天可在云霄上线后领取专属宝箱（%s，%s）。\n'
                '补签卡：%s；签到日期与奖励读取最新配置 YxSign.xml。本页仅执行服务器当天的免费签到，'
                '不自动使用补签卡补签。') % (
                    cfg['targetNum'], item_name(cfg['boxPropId']), cfg['boxPropId'],
                    item_name(cfg['buPropId']))
    except Exception as error:
        info = '云霄预热签到配置不可用：%s；请刷新配置。' % error
    ttk.Label(tab, text=info, wraplength=900, foreground='blue').pack(anchor='w', pady=(0, 4))
    ttk.Label(tab, text='今日已签到会自动跳过；签到后重登核对累计签到天数、奖励入包与点券未变。'
                        '开签前请预留至少1个道具背包空格。',
              wraplength=900, foreground='gray').pack(anchor='w', pady=(0, 6))

    action = ttk.Frame(tab)
    action.pack(fill='x', pady=4)
    app.btn_yunxiao_refresh = ttk.Button(
        action, text='刷新签到状态',
        command=lambda: _launch(app, 'refresh', lambda c, s: refresh(app, c, s)))
    app.btn_yunxiao_refresh.pack(side='left', padx=4)
    app.btn_yunxiao_sign = ttk.Button(
        action, text='今日免费签到并领奖',
        command=lambda: _launch(app, 'sign', lambda c, s: run(app, c, s)))
    app.btn_yunxiao_sign.pack(side='left', padx=4)

    app.lbl_yunxiao_status = ttk.Label(tab, text=_status_text(None), justify='left',
                                       wraplength=900)
    app.lbl_yunxiao_status.pack(anchor='w', pady=(8, 3))
    ttk.Label(tab, text='活动起止时间、签到日期与奖励均来自本地官方配置表；过期后页面自动隐藏。',
              wraplength=900, foreground='gray').pack(anchor='w')
