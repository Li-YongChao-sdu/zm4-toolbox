"""深海垂钓独立页面：六任务及鱼钩领取，垂钓只使用已有鱼钩。"""
import json
import threading
import time

PREFIX = 'scene.playerFourthHandler.'


def points(scene):
    user = scene.get('user') or {}
    if user.get('gem') is None or user.get('usedGem') is None:
        raise RuntimeError('缺少点券及累计消费数据，停止操作')
    return {key: user[key] for key in ('gem', 'usedGem')}


def bag(scene):
    value = scene['curRecord']['itemsBag']
    items = value.get('items') or []
    if isinstance(items, dict):
        items = list(items.values())
    counts = {}
    for row in items:
        if int(row.get('count', 1)) > 0:
            key = int(row['id'])
            counts[key] = counts.get(key, 0) + int(row.get('count', 1))
    capacity = int(value.get('itemCount') or 0)
    if capacity <= 0:
        raise RuntimeError('背包容量未知，停止操作')
    return counts, capacity - sum(int(row.get('count', 1)) > 0 for row in items)


def checked_request(flow, baseline, route, payload):
    result = flow.request(route, payload, timeout=20)
    if not isinstance(result, dict) or result.get('code') != 200 or result.get('error'):
        raise RuntimeError('%s：%s' % (route, result))
    for owner in (result, result.get('user') or {}):
        for key in ('gem', 'usedGem'):
            if owner.get(key) is not None and owner[key] != baseline[key]:
                raise RuntimeError('点券/累计消费发生变化，停止后续请求')
    return result


def state_request(flow, config, baseline):
    result = checked_request(flow, baseline, PREFIX + 'getFishInfo', {})
    state = result.get('fish')
    if not isinstance(state, dict) or str(state.get('activeId')) != str(config['activeId']):
        raise RuntimeError('服务器钓鱼活动ID与本地配置不一致，请检查更新')
    if state.get('cdTime') is None and state.get('cd') == 0:
        state['cdTime'] = 0  # Official fresh-season response omits an unused cooldown.
    if result.get('serverTime') is None or state.get('cdTime') is None:
        raise RuntimeError('缺少服务器时间或垂钓冷却信息')
    return result


def fish_once(flow, scene, config, index, state, log=lambda text: None):
    from activity_config import require_open
    require_open(config['activeId'])
    if not 1 <= int(index) <= 6:
        raise RuntimeError('未知鱼种')
    spec = json.loads(config['fish%d' % int(index)])
    counts, free = bag(scene)
    hook, amount, reward = int(spec['changeId']), int(spec['changeNum']), int(spec['giveId'])
    if int(spec['index']) != int(index) or amount <= 0:
        raise RuntimeError('鱼种配置无效')
    if counts.get(hook, 0) < amount:
        raise RuntimeError('已有鱼钩不足，不购买或兑换鱼钩')
    if free < 1 and reward not in counts:
        raise RuntimeError('背包不足1格，停止垂钓')
    data = state['fish']
    if str(data.get('activeId')) != str(config['activeId']):
        raise RuntimeError('垂钓活动ID不匹配')
    if int(data['cdTime']) > int(state['serverTime']):
        raise RuntimeError('服务器垂钓冷却尚未结束，请稍后再试')
    result = checked_request(flow, points(scene), PREFIX + 'fishing', {'index': int(index)})
    if int(result.get('index', -1)) != int(index):
        raise RuntimeError('垂钓返回鱼种不匹配，停止')
    used = result.get('useItems') or []
    if len(used) != 1 or int(used[0]['id']) != hook or int(used[0]['count']) != amount:
        raise RuntimeError('鱼钩消耗回包不符合配置，停止')
    item = result.get('addItem') or {}
    if int(item.get('id', -1)) != reward or int(item.get('count', 0)) <= 0:
        raise RuntimeError('钓鱼奖励回包不符合配置，停止')
    log('钓得%s：消耗鱼钩%d×%d，获得%d×%s' % (spec['name'], hook, amount, reward, item['count']))
    return result


def batch_stop_reason(scene, config, index):
    """批量钓鱼继续前检查鱼钩与背包；返回停止原因文本，None 表示可继续。"""
    if not 1 <= int(index) <= 6:
        return '未知鱼种'
    spec = json.loads(config['fish%d' % int(index)])
    if int(spec['index']) != int(index) or int(spec['changeNum']) <= 0:
        return '鱼种配置无效'
    counts, free = bag(scene)
    hook, amount, reward = int(spec['changeId']), int(spec['changeNum']), int(spec['giveId'])
    have = counts.get(hook, 0)
    if have < amount:
        return '已有鱼钩不足（%s需要%d个，当前%d个），已自动停止' % (spec['name'], amount, have)
    if free < 1 and reward not in counts:
        return '背包不足1格，已自动停止'
    return None


def verify_catch(before, after, spec, result):
    if points(before) != points(after):
        raise RuntimeError('重登核对点券/累计消费不一致')
    old, _ = bag(before)
    new, _ = bag(after)
    hook, reward = int(spec['changeId']), int(spec['giveId'])
    if new.get(hook, 0) != old.get(hook, 0) - int(spec['changeNum']):
        raise RuntimeError('重登核对鱼钩消耗不一致')
    if new.get(reward, 0) != old.get(reward, 0) + int(result['addItem']['count']):
        raise RuntimeError('重登核对钓鱼奖励未正确到账')


def exchange_goods():
    import activity_config as cfg
    data = cfg.load()
    rows = data['tables'].get('Shop.xml')
    if rows is None:
        bundled = json.loads((cfg.BASE / 'activity_runtime_config.json').read_text(encoding='utf-8-sig'))
        if not data.get('sha256') or any(data.get(k) != bundled.get(k) for k in ('version', 'sha256')):
            raise RuntimeError('缺少本版本商店配置，请手动更新配置')
        rows = bundled['tables'].get('Shop.xml', [])
    expected = {21001: (143200015, 4, 197100009), 21002: (143200015, 4, 197100010),
                21003: (143200015, 4, 197100011), 21004: (143200016, 4, 197200018),
                21005: (143200016, 4, 197200019), 21006: (143200017, 3, 197300014)}
    goods = []
    for row in rows:
        gid = int(row['id'])
        if gid not in expected:
            continue
        if (int(row.get('changeID', 0)), int(row.get('purchaseNum', 0)), int(row.get('itemId', 0))) != expected[gid]:
            raise RuntimeError('宝箱兑换配置变化，请更新程序后再兑换')
        if any(int(row.get(k, -999)) != v for k, v in (('type', 21), ('itemType', 1), ('num', 1), ('isClose', 0))):
            raise RuntimeError('宝箱商品类型或上架状态变化，停止兑换')
        for key in ('consumeYB', 'consumeSpirit', 'yuanxiaoMoney', 'jjcMoney', 'petjjcMoney',
                    'baoQuan', 'needDevote', 'integral', 'xinYuanBi', 'beiKe', 'bonusPoints',
                    'plantPoints', 'extGem', 'extNum'):
            if int(row.get(key, 0)) > 0:
                raise RuntimeError('宝箱需要其他货币，停止兑换')
        if any(str(row.get(k, '-1')) not in ('-1', '0', '') for k in ('shelfTime', 'underTime', 'activeId')):
            raise RuntimeError('宝箱上架条件变化，停止兑换')
        if any(int(row.get(k, -1)) > 0 for k in ('purchaseMaxNum', 'weekPurchaseMaxNum')):
            raise RuntimeError('宝箱新增限购条件，请更新程序后再兑换')
        goods.append(dict(row))
    if {int(row['id']) for row in goods} != set(expected) or len(goods) != len(expected):
        raise RuntimeError('深海垂钓六种宝箱配置不完整')
    return sorted(goods, key=lambda row: int(row['id']))


def exchange_once(flow, scene, config, goods_id, quantity, log=lambda text: None):
    from activity_config import require_open
    require_open(config['activeId'])
    if isinstance(quantity, bool) or not str(quantity).isascii() or not str(quantity).isdigit() or not 1 <= int(quantity) <= 99:
        raise RuntimeError('兑换数量必须是1至99的整数')
    quantity = int(quantity)
    row = next((r for r in exchange_goods() if str(r['id']) == str(goods_id)), None)
    if row is None:
        raise RuntimeError('请选择本页提供的宝箱')
    if quantity > int(row.get('buyMaxNum', 1)):
        raise RuntimeError('兑换数量超过商品单次上限')
    counts, free = bag(scene)
    coin, reward = int(row['changeID']), int(row['itemId'])
    cost = int(row['purchaseNum']) * quantity
    if counts.get(coin, 0) < cost:
        raise RuntimeError('鱼币不足：本次需要%d枚，当前%d枚' % (cost, counts.get(coin, 0)))
    if free < 1 and not counts.get(reward):
        raise RuntimeError('背包没有宝箱空格，停止兑换')
    result = checked_request(flow, points(scene), 'scene.itemHandler.generalShop',
                             {'goodsId': int(goods_id), 'num': quantity})
    item = result.get('addItem') or {}
    if (str(result.get('itemId')) != str(reward) or str(item.get('id')) != str(reward)
            or int(item.get('count', 0)) != quantity):
        raise RuntimeError('兑换回包与预期宝箱不符，停止且不重试')
    log('已提交兑换%s×%d，消耗鱼币%d×%d，正在重登核验' % (row['name'], quantity, coin, cost))
    return {'coin': coin, 'cost': cost, 'reward': reward, 'quantity': quantity}


def verify_exchange(before, after, receipt):
    if points(before) != points(after):
        raise RuntimeError('重登核对兑换点券/累计消费变化')
    old, _ = bag(before)
    new, _ = bag(after)
    coin, reward = receipt['coin'], receipt['reward']
    if new.get(coin, 0) != old.get(coin, 0) - receipt['cost'] or new.get(reward, 0) != old.get(reward, 0) + receipt['quantity']:
        raise RuntimeError('重登核对鱼币消耗或宝箱到账不符，不重复兑换')


def claim_ready(flow, entry, scene, config, log=lambda text: None):
    from activity_config import require_open, rows
    require_open(config['activeId'])
    baseline = points(scene)
    counts, free = bag(scene)
    if free < 3:
        raise RuntimeError('领取任务鱼钩前请至少留3个背包空格')
    tasks, weekly = {}, {}
    for owner in (entry, entry.get('record') or {}, scene, scene.get('curRecord') or {}):
        tasks.update(owner.get('activityTask') or {})
        weekly.update(owner.get('everyWeekSetting') or {})
    replies = []
    allowed = [r for r in rows('ActivityTask.xml') if str(r.get('activityId')) == str(config['activeId'])
               and str(r.get('taskClass')) == str(config['taskClass'])]
    for task in allowed:
        status = tasks.get(str(task['id'])) or {}
        if int(status.get('status', 0)) != 1:
            continue
        require_open(config['activeId'])
        reply = checked_request(flow, baseline, 'scene.taskHandler.commitActivityTask', {'qId': int(task['id'])})
        replies.append(reply)
        weekly.update(reply.get('everyWeekSetting') or {})
        log('已领取任务%s：%s' % (task['id'], task['name'].replace('\n', '')))
    # Key uses server weekday and this save's actual record ID.
    state = state_request(flow, config, baseline)
    from datetime import datetime, timezone, timedelta
    day = (datetime.fromtimestamp(int(state['serverTime']) / 1000, timezone(timedelta(hours=8))).weekday() + 1) % 7
    prefix = '%s_%s_fishProgress' % (scene['curRecord']['_id'], day)
    progress = int(weekly.get(prefix, 0))
    claimed = weekly.get(prefix + '_reward') or {}
    if not isinstance(claimed, dict):
        raise RuntimeError('未知进度奖励记录格式，停止领取')
    for threshold in sorted(map(int, json.loads(config['fishProgress']))):
        if progress < threshold or str(threshold) in claimed:
            continue
        require_open(config['activeId'])
        reply = checked_request(flow, baseline, PREFIX + 'getFishProgressReward', {'progress': str(threshold)})
        replies.append(reply)
        log('已领取%s档进度鱼钩' % threshold)
    if not replies:
        log('当前没有已完成且未领取的任务/进度奖励')
    return replies


def build_tab(app):
    from tkinter import ttk
    import tkinter as tk
    from activity_config import fishing_config, activity
    config = fishing_config()
    row = activity(config['activeId'])
    if not hasattr(app, 'var_pet_wan_soul_buy'):
        app.var_pet_wan_soul_buy = tk.BooleanVar(value=True)
    page = app._limited_page('深海垂钓', padding=12)
    ttk.Label(page, text='活动%s，截止%s。仅使用背包已有鱼钩；不购买、不兑换鱼钩。' %
              (config['activeId'], row['underTime']), wraplength=800).pack(anchor='w', pady=6)
    ttk.Label(page, text='一键完成六项任务并领取鱼钩：使用免费挑战次数和采集体力；万灵馆缺券可用灵魂补券。'
              '已有采集不自动取消；空闲时开始1轮金钱木后免费停止，不等待倒计时。条件不足会说明原因。',
              wraplength=800).pack(anchor='w', pady=6)
    ttk.Label(page, text='此按钮以完成鱼钩任务为目的：主题、悬赏及冰封层不拾取场内掉落；万灵馆正常领奖。',
              wraplength=800).pack(anchor='w', pady=4)
    ttk.Checkbutton(page, text='万灵馆券不足时用灵魂补券（2000灵魂/张，每周限10张）',
                    variable=app.var_pet_wan_soul_buy).pack(anchor='w', pady=4)
    choices = [(i, json.loads(config['fish%d' % i])) for i in range(1, 7)]
    values = ['%s（鱼钩%d×%d）' % (spec['name'], int(spec['changeId']), int(spec['changeNum'])) for i, spec in choices]
    selection = ttk.Combobox(page, values=values, state='readonly', width=40)
    selection.current(1)
    selection.pack(anchor='w', pady=5)
    batch_row = ttk.Frame(page)
    batch_row.pack(anchor='w', pady=(0, 4))
    ttk.Label(batch_row, text='批量钓鱼次数：').pack(side='left')
    batch_times = tk.StringVar(value='10')
    batch_spin = ttk.Spinbox(batch_row, from_=1, to=99, width=5, textvariable=batch_times)
    batch_spin.pack(side='left', padx=6)
    ttk.Label(batch_row, text='次（1—99，按所选鱼种消耗对应鱼钩；次数用尽、鱼钩/背包不足或冷却异常时自动停止）').pack(side='left')
    status = tk.StringVar(value='登录后读取钓鱼状态；完成主题挑战、悬赏等任务后可领取鱼钩。')
    ttk.Label(page, textvariable=status, wraplength=850, justify='left').pack(anchor='w', pady=8)
    bar = ttk.Frame(page)
    bar.pack(anchor='w')
    buttons = []
    busy = {'value': False}
    shop = ttk.Frame(page)
    shop.pack(anchor='w', fill='x', pady=12)
    ttk.Label(shop, text='鱼币兑换宝箱：').pack(anchor='w')
    try:
        goods = exchange_goods()
        shop_error = None
    except (RuntimeError, ValueError, OSError) as error:
        goods, shop_error = [], str(error)
    coin_names = {143200015: '初级鱼币', 143200016: '中级鱼币', 143200017: '高级鱼币'}
    box_choice = ttk.Combobox(shop, state='readonly', width=48,
        values=['%s（%s×%s/箱）' % (r['name'], coin_names[int(r['changeID'])], r['purchaseNum']) for r in goods])
    if goods:
        box_choice.current(0)
    box_choice.pack(side='left', padx=(0, 6))
    quantity = tk.StringVar(value='1')
    ttk.Label(shop, text='数量：').pack(side='left')
    box_count = ttk.Spinbox(shop, from_=1, to=99, width=5, textvariable=quantity)
    box_count.pack(side='left', padx=6)
    if shop_error:
        ttk.Label(page, text=shop_error, foreground='red').pack(anchor='w')

    def start(action):
        if busy['value'] or not app._ensure_login():
            return
        from toolbox_identity import identity_busy, lock_controls
        if identity_busy(app) or getattr(app, '_limited_activity_busy', False):
            app._log('[深海垂钓] 其他任务正在运行，请稍后操作')
            return
        selected_goods, exchange_quantity, batch_limit = None, None, None
        if action == 'exchange':
            try:
                if not 0 <= box_choice.current() < len(goods):
                    raise ValueError('请选择宝箱；配置缺失时请手动更新配置')
                text = quantity.get().strip()
                if not text.isascii() or not text.isdigit() or not 1 <= int(text) <= 99:
                    raise ValueError('兑换数量必须是1至99的整数')
                selected_goods, exchange_quantity = int(goods[box_choice.current()]['id']), int(text)
            except ValueError as error:
                app._log('[深海垂钓] ' + str(error))
                return
        elif action == 'fish_batch':
            text = batch_times.get().strip()
            if not text.isascii() or not text.isdigit() or not 1 <= int(text) <= 99:
                app._log('[深海垂钓] 批量钓鱼次数必须是1至99的整数')
                return
            batch_limit = int(text)
        client, slot = app.client, app.current_save['index']
        index = choices[selection.current()][0]
        auto_soul_buy = app.var_pet_wan_soul_buy.get()
        busy['value'] = True
        app._limited_activity_busy = True
        lock_controls(app, True)
        for button in buttons:
            button.configure(state='disabled')

        def worker():
            flow = None
            try:
                from toolbox_identity import require_identity, IdentityBoundFlow
                from activity_config import require_open, fishing_config
                require_identity(app, client, slot)
                live = fishing_config()
                require_open(live['activeId'])
                flow, entry, scene = app._connect_and_enter(slot, expected_client=client)
                guarded = IdentityBoundFlow(flow, lambda: require_identity(app, client, slot))
                baseline = points(scene)
                original_scene = scene
                state = state_request(guarded, live, baseline)
                log = lambda text: app._log('[深海垂钓] ' + text)
                if action == 'fish':
                    last = getattr(app, '_fishing_last_attempt', 0)
                    wait = max(0, last + 3.5 - time.monotonic())
                    if wait:
                        time.sleep(wait)
                        state = state_request(guarded, live, baseline)
                    app._fishing_last_attempt = time.monotonic()
                    try:
                        caught = fish_once(guarded, scene, live, index, state, log)
                    finally:
                        app._fishing_last_attempt = time.monotonic()
                elif action == 'fish_batch':
                    spec = json.loads(live['fish%d' % index])
                    completed = 0
                    stop_reason = None
                    for cast_no in range(1, batch_limit + 1):
                        require_open(live['activeId'])
                        reason = batch_stop_reason(scene, live, index)
                        if reason:
                            stop_reason = reason
                            break
                        last = getattr(app, '_fishing_last_attempt', 0)
                        wait = max(0.0, last + 3.5 - time.monotonic())
                        cd_wait = max(0, int(state['fish']['cdTime']) - int(state['serverTime'])) / 1000.0
                        if cd_wait > 0:
                            wait = max(wait, cd_wait + 0.25)
                        if wait > 60:
                            stop_reason = '冷却等待超过60秒（%.1f秒），已自动停止' % wait
                            break
                        if wait > 0:
                            log('等待垂钓冷却 %.1f 秒...' % wait)
                            time.sleep(wait)
                            require_identity(app, client, slot)
                            state = state_request(guarded, live, baseline)
                        if int(state['fish']['cdTime']) > int(state['serverTime']):
                            stop_reason = '服务器垂钓冷却尚未结束，已自动停止'
                            break
                        app._fishing_last_attempt = time.monotonic()
                        try:
                            caught = fish_once(guarded, scene, live, index, state, log)
                        finally:
                            app._fishing_last_attempt = time.monotonic()
                        flow.disconnect()
                        flow = None
                        require_identity(app, client, slot)
                        flow, entry, after_scene = app._connect_and_enter(slot, expected_client=client)
                        guarded = IdentityBoundFlow(flow, lambda: require_identity(app, client, slot))
                        if points(after_scene) != baseline:
                            raise RuntimeError('重登核对点券/累计消费不一致，停止批量钓鱼')
                        verify_catch(scene, after_scene, spec, caught)
                        completed += 1
                        log('批量钓鱼进度 %d/%d：%s，鱼钩扣除与奖励到账核对通过'
                            % (completed, batch_limit, spec['name']))
                        scene = after_scene
                        state = state_request(guarded, live, baseline)
                        counts_now, free_now = bag(scene)
                        hooks_now = {key: counts_now.get(key, 0) for key in map(int, live['hookId'].split(';'))}
                        progress_text = '批量钓鱼 %d/%d 次完成；鱼钩%s；背包空格%d' % (
                            completed, batch_limit, hooks_now, free_now)
                        app.root.after(0, lambda value=progress_text: status.set(value))
                    if stop_reason:
                        log('批量钓鱼已自动停止：%s（完成 %d/%d 次）' % (stop_reason, completed, batch_limit))
                    else:
                        log('批量钓鱼完成：共 %d/%d 次' % (completed, batch_limit))
                elif action == 'claim':
                    claim_ready(guarded, entry, scene, live, log)
                elif action == 'exchange':
                    receipt = exchange_once(guarded, scene, live, selected_goods, exchange_quantity, log)
                elif action == 'complete':
                    from fishing_tasks import complete_tasks
                    from zm4_toolbox import THEME_CHALLENGE_GROUPS
                    flow.disconnect()
                    flow = None
                    def connect():
                        require_identity(app, client, slot)
                        raw, task_entry, task_scene = app._connect_and_enter(slot, expected_client=client)
                        return IdentityBoundFlow(raw, lambda: require_identity(app, client, slot)), task_entry, task_scene
                    outcome = complete_tasks(connect, THEME_CHALLENGE_GROUPS, auto_soul_buy, log)
                    log('六项任务均已领取鱼钩' if outcome['allClaimed'] else '部分任务尚未完成，原因见逐项日志')
                if action != 'refresh':
                    if flow:
                        flow.disconnect()
                    flow = None
                    require_identity(app, client, slot)
                    flow, entry, scene = app._connect_and_enter(slot, expected_client=client)
                    if points(scene) != baseline:
                        raise RuntimeError('重登核对点券/累计消费不一致，请检查日志')
                    if action == 'fish':
                        verify_catch(original_scene, scene, json.loads(live['fish%d' % index]), caught)
                    elif action == 'exchange':
                        verify_exchange(original_scene, scene, receipt)
                        log('重登核验：鱼币扣除正确，宝箱已入包，点券未变化（未开箱）')
                    guarded = IdentityBoundFlow(flow, lambda: require_identity(app, client, slot))
                    state = state_request(guarded, live, baseline)
                counts, free = bag(scene)
                hooks = {key: counts.get(key, 0) for key in map(int, live['hookId'].split(';'))}
                coins = '、'.join('%s%d' % (name, counts.get(key, 0)) for key, name in coin_names.items())
                text = '本期%s；鱼钩%s；%s；背包空格%d；冷却%.1f秒' % (live['activeId'], hooks, coins, free,
                        max(0, int(state['fish']['cdTime']) - int(state['serverTime'])) / 1000)
                app.root.after(0, lambda value=text: status.set(value))
                log(text)
            except Exception as error:
                app._log('[深海垂钓] ' + str(error))
                app.root.after(0, lambda value=str(error): status.set(value))
            finally:
                if flow:
                    flow.disconnect()
                def done():
                    busy['value'] = False
                    app._limited_activity_busy = False
                    lock_controls(app, False)
                    for button in buttons:
                        button.configure(state='normal')
                app.root.after(0, done)
        threading.Thread(target=worker, daemon=True).start()

    for title, action in (('一键完成六项任务并领取鱼钩', 'complete'), ('读取钓鱼状态', 'refresh'),
                          ('领取已完成任务/进度鱼钩', 'claim'), ('钓取所选鱼种一次', 'fish'),
                          ('批量钓取所选鱼种', 'fish_batch')):
        button = ttk.Button(bar, text=title, command=lambda key=action: start(key))
        button.pack(side='left', padx=4)
        button.daily_hidden = action != 'claim'
        if action == 'claim':
            button.daily_label = '领取已完成任务及进度鱼钩'
            button.daily_run = lambda: start('claim')
            app.btn_fishing_claim = button
        buttons.append(button)
    exchange_button = ttk.Button(shop, text='兑换所选宝箱', command=lambda: start('exchange'))
    exchange_button.pack(side='left', padx=6)
    exchange_button.daily_hidden = True
    buttons.append(exchange_button)
