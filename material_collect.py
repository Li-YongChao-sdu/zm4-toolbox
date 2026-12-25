"""普通材料采集：材料目录来自游戏 Collect 配置。"""
import math
import threading


def server_time(entry, scene):
    """Accept server timestamps from both the outer reply and the record."""
    candidates = (scene.get('serverTime'), entry.get('serverTime'),
                  (scene.get('curRecord') or {}).get('time'))
    for value in candidates:
        if isinstance(value, bool):
            continue
        try:
            timestamp = int(value)
        except (ValueError, TypeError, OverflowError):
            continue
        if timestamp > 0:
            return timestamp
    return 0


def collect_slots(info):
    if not isinstance(info, dict):
        raise RuntimeError('采集任务格式未知')
    if 'slots' in info:
        if not isinstance(info['slots'], dict):
            raise RuntimeError('采集槽位格式未知')
        return {str(k): dict(v) for k, v in info['slots'].items() if v}
    return {'0': dict(info)} if info.get('id') else {}


def positive_int(value, name, maximum=None):
    if isinstance(value, bool) or not str(value).isdigit():
        raise RuntimeError(name + '无效')
    value = int(value)
    if value <= 0 or maximum is not None and value > maximum:
        raise RuntimeError(name + '超出范围')
    return value


def claim_and_repeat(request, rows, scene, log=lambda text: None):
    """Use only this invocation's authoritative server tasks, never UI settings/history."""
    baseline = {key: (scene.get('user') or {}).get(key) for key in ('gem', 'usedGem')}
    if any(v is None for v in baseline.values()):
        raise RuntimeError('点券信息不完整，停止领取续采')
    catalog = {int(row['id']): row for row in rows if str(row.get('propType')) in ('2', '3', '4')}
    counts = {}
    bag = (scene.get('curRecord') or {}).get('itemsBag') or {}
    items = bag.get('items') or []
    if isinstance(items, dict):
        items = list(items.values())
    for item in items:
        if int(item.get('count', 1)) > 0:
            counts[int(item['id'])] = counts.get(int(item['id']), 0) + int(item.get('count', 1))
    capacity = int(bag.get('itemCount') or 0)
    free = capacity - sum(int(item.get('count', 1)) > 0 for item in items)
    if capacity <= 0:
        raise RuntimeError('背包容量未知，停止领取续采')

    latest_power = (scene.get('curRecord') or {}).get('collectPower')

    def checked(route, payload):
        nonlocal latest_power
        reply = request(route, payload)
        if not isinstance(reply, dict) or reply.get('code') != 200 or reply.get('error'):
            raise RuntimeError('采集服务器拒绝或回包不完整：' + str(reply))
        for owner in (reply, reply.get('user') or {}):
            for key, original in baseline.items():
                if owner.get(key) is not None and owner[key] != original:
                    raise RuntimeError('点券/累计消费变化，停止后续领取及续采')
        if 'collectPower' in reply:
            latest_power = reply['collectPower']
        return reply

    def refresh():
        reply = checked('scene.copyHandler.collectData', {'q': 1, 'index': 1})
        if not isinstance(reply.get('collectInfo'), dict):
            raise RuntimeError('未收到服务器采集任务，停止')
        collect_slots(reply['collectInfo'])
        return reply

    state = refresh()
    slots = collect_slots(state['collectInfo'])
    stamp = positive_int(state.get('serverTime'), '服务器时间')
    outcome = {'claimed': [], 'started': [], 'skipped': []}

    def skip(text):
        outcome['skipped'].append(text)
        log(text)

    # Freeze all ready tasks before any claim clears their original material/round count.
    plans = []
    for slot, task in slots.items():
        end = positive_int(task.get('endTime'), '采集结束时间')
        if end > stamp:
            skip('槽位%s尚未完成，保留原任务' % slot)
            continue
        material = positive_int(task.get('id'), '原采集材料ID')
        rounds = positive_int(task.get('num'), '原采集轮数', 60)
        row = catalog.get(material)
        if row is None:
            skip('槽位%s材料%s不在布木矿配置中，保留任务' % (slot, material))
            continue
        unit_cost = positive_int(row.get('collectPower'), '每轮采集体力')
        plans.append({'slot': slot, 'task': task, 'id': material, 'num': rounds, 'row': row,
                      'cost': rounds * unit_cost})
    for plan in plans:
        slot, original, row = plan['slot'], plan['task'], plan['row']
        current = collect_slots(state['collectInfo']).get(slot)
        if current != original:
            raise RuntimeError('服务器采集任务已改变，停止领取，不覆盖新任务')
        prop = positive_int(row.get('propId'), '材料道具ID')
        if prop not in counts and free < 1:
            skip('槽位%s背包空间不足，保留原采集任务' % slot)
            continue
        reply = checked('scene.copyHandler.endCollectData',
                        {'type': 2, 'isSubGem': 0, 'index': slot, 'num': 0})
        gained = sum(int(item.get('count', 0)) for item in reply.get('data', []) if int(item['id']) == prop)
        if gained <= 0:
            raise RuntimeError('领取未返回预期材料，停止续采；原任务%s，%s轮' % (plan['id'], plan['num']))
        if prop not in counts:
            free -= 1
        counts[prop] = counts.get(prop, 0) + gained
        outcome['claimed'].append({'id': plan['id'], 'num': plan['num'], 'name': row['name'], 'cost': plan['cost']})
        log('已免费领取%s×%d；保留原任务材料ID%s、%d轮' % (row['name'], gained, plan['id'], plan['num']))
        state = refresh()
        if collect_slots(state['collectInfo']).get(slot) == original:
            raise RuntimeError('领取后原任务仍存在，停止，不重复领取')
    for plan in outcome['claimed']:
        # Re-read power/slots before every start. Never derive new rounds from reward quantity or VIP yield.
        state = refresh()
        power = latest_power
        if isinstance(power, bool) or not str(power).isdigit():
            skip('%s已领取，但体力未知，跳过续采' % plan['name'])
            continue
        if int(power) < plan['cost']:
            skip('%s已领取，续采原%d轮需%d体力，当前%s，跳过续采' %
                 (plan['name'], plan['num'], plan['cost'], power))
            continue
        existing = collect_slots(state['collectInfo'])
        max_slot = int(state['collectInfo'].get('maxSlot', 1))
        if len(existing) >= max_slot:
            skip('%s已领取，但没有空闲采集槽位，跳过续采' % plan['name'])
            continue
        reply = checked('scene.copyHandler.collectData', {'id': plan['id'], 'num': plan['num'], 'index': 1})
        after = reply if isinstance(reply.get('collectInfo'), dict) else refresh()
        after_slots = collect_slots(after['collectInfo'])
        def matches(tasks):
            return sum(str(task.get('id')) == str(plan['id']) and str(task.get('num')) == str(plan['num'])
                       for task in tasks.values())
        if matches(after_slots) != matches(existing) + 1:
            raise RuntimeError('续采回包未确认同材料同轮数，停止，不重复提交')
        if 'collectPower' not in reply:
            latest_power = int(power) - plan['cost']
        outcome['started'].append(dict(plan))
        log('已继续采集%s：材料ID%s，原样%d轮，需%d体力' %
            (plan['name'], plan['id'], plan['num'], plan['cost']))
    log('领取并续采完成：领取%d项、续采%d项、跳过%d项' %
        (len(outcome['claimed']), len(outcome['started']), len(outcome['skipped'])))
    return outcome


def build_tab(app):
    import tkinter as tk
    from tkinter import ttk, messagebox
    from activity_config import related_rows
    rows = related_rows('Collect.xml')
    rows = [r for r in rows if r.get('propType') in ('2', '3', '4')]
    tab = ttk.Frame(app.daily_notebook, padding=10)
    app.daily_notebook.add(tab, text='材料采集')
    category = tk.StringVar(value='木材')
    material = tk.StringVar()
    mode = tk.StringVar(value='按数量')
    amount = tk.StringVar(value='12')
    hours = tk.StringVar(value='1')
    ttk.Label(tab, text='选择具体材料采集', font=('Microsoft YaHei', 12, 'bold')).pack(anchor='w', pady=8)
    line = ttk.Frame(tab); line.pack(fill='x', pady=5)
    types = ttk.Combobox(line, textvariable=category, values=['木材', '矿石', '布料'], state='readonly', width=8)
    types.pack(side='left')
    choice = ttk.Combobox(line, textvariable=material, state='readonly', width=35)
    choice.pack(side='left', padx=8)
    available = {}
    def update(event=None):
        available.clear()
        from activity_config import related_rows
        current_rows = [r for r in related_rows('Collect.xml') if r.get('propType') in ('2', '3', '4')]
        kind = {'木材':'2', '矿石':'3', '布料':'4'}[category.get()]
        for r in current_rows:
            if r['propType'] == kind:
                available['%s（%s）' % (r['name'], r.get('label', ''))] = r
        choice['values'] = list(available)
        if available: choice.current(0)
    types.bind('<<ComboboxSelected>>', update); update()
    line = ttk.Frame(tab); line.pack(fill='x', pady=5)
    ttk.Combobox(line, textvariable=mode, values=['按数量', '按时长'], state='readonly', width=9).pack(side='left')
    ttk.Label(line, text='目标材料数量：').pack(side='left', padx=(8,0))
    ttk.Entry(line, textvariable=amount, width=8).pack(side='left')
    ttk.Label(line, text='时长（小时）：').pack(side='left', padx=(8,0))
    ttk.Entry(line, textvariable=hours, width=8).pack(side='left')
    ttk.Label(tab, text='数量按每轮产量向上取整；时长按完整采集轮次向上取整。VIP5及以上产量翻倍。\n采集消耗体力，材料解锁条件由服务器校验。先预览，再开始；到时点击领取。', wraplength=680).pack(anchor='w', pady=8)
    status = ttk.Label(tab, text='待操作', wraplength=680); status.pack(anchor='w', pady=8)
    buttons = []
    def operate(action):
        if not app._ensure_login(): return
        if getattr(app, '_material_collect_busy', False): return
        row = available.get(material.get())
        selected_mode = mode.get()
        value = None
        if action in ('开始', '预览'):
            try:
                value = float(amount.get() if selected_mode == '按数量' else hours.get())
                if not math.isfinite(value) or value <= 0: raise ValueError()
                if selected_mode == '按数量' and value != int(value): raise ValueError()
            except ValueError:
                messagebox.showwarning('提示', '请输入正整数数量或大于0的小时数'); return
        from toolbox_identity import identity_busy, lock_controls, require_identity
        if identity_busy(app) or getattr(app, '_limited_activity_busy', False):
            app._log('[材料采集] 其他任务正在运行，请稍后操作'); return
        client = app.client
        save = app.current_save['index']
        app._material_collect_busy = True
        lock_controls(app, True)
        for b in buttons: b.config(state='disabled')
        def worker():
            flow = None
            text = '操作未完成'
            try:
                require_identity(app, client, save)
                flow, entry, scene = app._connect_and_enter(save, expected_client=client)
                cur = scene.get('curRecord', {})
                def request(route, body):
                    require_identity(app, client, save)
                    result = flow.request(route, body, timeout=15)
                    if result.get('code') != 200 or result.get('error'):
                        raise RuntimeError(result.get('error') or str(result))
                    return result
                if action == '续采':
                    result = claim_and_repeat(request, rows, scene, lambda line: app._log('[材料采集] ' + line))
                    text = '领取%d项，按原材料及轮数续采%d项，跳过%d项。' % (
                        len(result['claimed']), len(result['started']), len(result['skipped']))
                    return
                result = {'collectInfo':(entry.get('record') or {}).get('collectInfo') or {}, 'serverTime':server_time(entry, scene), 'collectPower':cur.get('collectPower', 0)}
                info = result.get('collectInfo') or {}
                slots = info.get('slots') if isinstance(info, dict) else None
                tasks = list(slots.values()) if isinstance(slots, dict) else ([info] if info.get('id') else [])
                now = int(result.get('serverTime') or 0)
                if action == '领取':
                    if not tasks: raise RuntimeError('没有待领取的采集任务')
                    if not now: raise RuntimeError('服务器未返回时间，无法确认采集完成')
                    if any(int(t.get('endTime', 0)) > now for t in tasks):
                        raise RuntimeError('仍有采集未完成，请到时再领，避免提前终止')
                    results = []
                    for slot, task in (slots or {'0':info}).items():
                        if not task: continue
                        results.append(request('scene.copyHandler.endCollectData', {'type':2,'isSubGem':0,'index':str(slot),'num':0}))
                    result = {'data':[item for response in results for item in response.get('data', [])]}
                    names = {str(r['propId']):r['name'] for r in rows}
                    text = '领取回包：' + '、'.join('%s ×%s' % (names.get(str(x['id']), str(x['id'])), x['count']) for x in result.get('data', []))
                elif action == '状态':
                    names = {str(r['id']):r['name'] for r in rows}
                    text = '；'.join('%s：%s轮，%s' % (names.get(str(t.get('id')), str(t.get('id'))), t.get('num'), '可领取' if now and int(t.get('endTime',0)) <= now else '采集中') for t in tasks) or '没有进行中的采集'
                else:
                    if not row: raise RuntimeError('请选择材料')
                    vip = int((scene.get('user') or {}).get('vipLevel', 0) or 0)
                    per = int(row['collectNum']) * (2 if vip >= 5 else 1)
                    seconds = int(row['collectTime'])
                    num = math.ceil(value / per) if selected_mode == '按数量' else math.ceil(value * 3600 / seconds)
                    cost = num * int(row['collectPower'])
                    power = int(result.get('collectPower', cur.get('collectPower', 0)))
                    text = '%s：%d轮，预计%d个，%.2f小时，消耗%d体力；当前体力%d，VIP%d。' % (row['name'], num, num*per, num*seconds/3600, cost, power, vip)
                    if num > 60: raise RuntimeError(text + ' 单批最多60轮，请减少数量或时长。')
                    if action == '开始':
                        if tasks: raise RuntimeError('已有采集任务，请先完成并领取')
                        if cost > power: raise RuntimeError(text + ' 体力不足。')
                        result = request('scene.copyHandler.collectData', {'id':int(row['id']), 'num':num, 'index':1})
                        text = '服务器已接受采集。' + text
                app._log('[材料采集] ' + text)
            except Exception as error:
                text = '操作停止：%s' % error
                app._log('[材料采集] ' + text)
            finally:
                if flow: flow.disconnect()
                def finish(message=text):
                    app._material_collect_busy = False
                    lock_controls(app, False)
                    status.config(text=message)
                    for b in buttons: b.config(state='normal')
                app.root.after(0, finish)
        threading.Thread(target=worker, daemon=True).start()
    line = ttk.Frame(tab); line.pack(fill='x', pady=8)
    for label, action in [('预览数量/时长/消耗','预览'), ('开始采集','开始'), ('刷新采集状态','状态'),
                          ('领取已完成材料','领取'), ('领取并继续同样采集','续采')]:
        button = ttk.Button(line, text=label, command=lambda a=action: operate(a))
        if action == '续采':
            button.daily_run = lambda: operate('续采')
            button.daily_label = '领取并继续同样采集'
            app.btn_material_collect_repeat = button
        button.pack(side='left', padx=3); buttons.append(button)
    ttk.Label(tab, text='「领取并继续同样采集」直接读取服务器原任务的材料和轮数，不使用上面的设置。\n'
              '只免费领取已完成任务；体力不足时保留领取结果并跳过续采，不缩减轮数、不购买体力。\n'
              '我的日常收藏此合并项即可；先单独领取会清除原任务，届时无法读取原材料和轮数。',
              wraplength=680).pack(anchor='w', pady=6)
