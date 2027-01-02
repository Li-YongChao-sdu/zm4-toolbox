"""背包管理：道具背包/仓库、装备背包与魂器背包。"""
import threading
import time
from decimal import Decimal, ROUND_CEILING
from types import SimpleNamespace

from league_garden import prop_config


# Exact IDs: never include similarly named consumables or material gift packs.
WUDU_TIERS = (
    ((110000001, '蟾衣'), (110000002, '蛛壳'), (110000003, '蜈蚣皮'), (110000004, '蛇鳞'), (110000005, '蝎壳')),
    ((110000006, '蟾酥'), (110000007, '蛛腺'), (110000008, '蜈蚣腺'), (110000009, '蛇毒'), (110000010, '蝎毒')),
    ((110000011, '蟾舌'), (110000012, '蛛齿'), (110000014, '蜈蚣角'), (110000013, '蛇皮'), (110000015, '蝎钳')),
    ((110000016, '蟾肝'), (110000017, '蛛螯'), (110000019, '蜈蚣刺'), (110000018, '蛇牙'), (110000020, '蝎尾')),
    ((110000021, '蟾胆'), (110000022, '蛛爪'), (110000025, '蜈蚣头'), (110000023, '蛇胆'), (110000024, '蝎腹')),
)
WUDU_NAMES = dict(pair for tier in WUDU_TIERS for pair in tier)


def sale_estimate(plan, config):
    """Match Unify.sellPrice: ceil(Common.sellDiscount * price * count)."""
    discount = None
    from activity_config import related_rows
    rows = related_rows('Common.xml')
    for row in rows if isinstance(rows, list) else [rows]:
        if isinstance(row, dict) and 'sellDiscount' in row:
            discount = Decimal(str(row['sellDiscount']))
            break
    if discount is None or not 0 <= discount <= 1:
        raise RuntimeError('缺少有效售出折扣配置，请停止并核对配置')
    return sum(int((Decimal(str(config[key]['price'])) * count * discount)
                   .to_integral_value(rounding=ROUND_CEILING)) for key, count in plan.items())


def wudu_sale_estimate(plan, config):
    return sale_estimate(plan, config)


def is_openable(item_id, config):
    """仅配置允许使用且描述为“打开后…”的宝箱/礼包可开启。"""
    row = config.get(int(item_id), {})
    return (str(row.get('isUse')) in ('1', '2')
            and '打开后' in str(row.get('describe') or ''))


def sell_plan_for(snapshot, config, item_id):
    key = int(item_id)
    row = config.get(key, {})
    name = row.get('name')
    if not name:
        raise RuntimeError('未识别道具：%s' % key)
    if str(row.get('isSell')) != '1':
        raise RuntimeError('%s 配置不允许出售（isSell=%s）' % (name, row.get('isSell')))
    count = int(snapshot['backpack']['counts'].get(key, 0))
    if count <= 0:
        raise RuntimeError('%s 不在背包中' % name)
    return {key: count}


def verify_sale(before, after, item_id):
    key = int(item_id)
    expected = dict(before['backpack']['counts'])
    expected.pop(key, None)
    if after['backpack']['counts'] != expected:
        raise RuntimeError('售出后背包数量不符合预期，请刷新核对')
    if before['warehouse']['counts'] != after['warehouse']['counts']:
        raise RuntimeError('仓库数量变化，请核对')
    for name in ('gem', 'usedGem'):
        if before['points'].get(name) != after['points'].get(name):
            raise RuntimeError('点券数据变化，已停止')
    if (before.get('spirit') is not None and after.get('spirit') is not None
            and after['spirit'] < before['spirit']):
        raise RuntimeError('灵魂数量减少，已停止')


def verify_box_use(before, after, item_id, used):
    key = int(item_id)
    removed = before['backpack']['counts'].get(key, 0) - after['backpack']['counts'].get(key, 0)
    if removed != used:
        raise RuntimeError('宝箱消耗数量不符：预期%d，实际%d，请刷新核对' % (used, removed))
    for other, count in before['backpack']['counts'].items():
        if other != key and after['backpack']['counts'].get(other, 0) < count:
            raise RuntimeError('其他道具数量意外减少：%s' % other)
    if before['warehouse']['counts'] != after['warehouse']['counts']:
        raise RuntimeError('仓库数量变化，请核对')
    for name in ('gem', 'usedGem'):
        if before['points'].get(name) != after['points'].get(name):
            raise RuntimeError('点券数据变化，已停止')


def wudu_sale_plan(snapshot, config):
    plan = {}
    for key, name in WUDU_NAMES.items():
        row = config.get(key, {})
        if row.get('name') != name or str(row.get('isSell')) != '1':
            raise RuntimeError('五毒材料配置不匹配：%s，停止售出' % key)
        count = snapshot['backpack']['counts'].get(key, 0)
        if count > 0:
            plan[key] = count
    return plan


def verify_wudu_sale(before, after, item_id):
    if item_id not in WUDU_NAMES:
        raise RuntimeError('不在五毒材料白名单')
    expected = dict(before['backpack']['counts'])
    expected.pop(item_id, None)
    if after['backpack']['counts'] != expected:
        raise RuntimeError('售出后背包数量不符合预期，请刷新核对')
    if before['warehouse']['counts'] != after['warehouse']['counts']:
        raise RuntimeError('仓库数量变化，请核对')
    for key in ('gem', 'usedGem'):
        if before['points'].get(key) != after['points'].get(key):
            raise RuntimeError('点券数据变化，已停止')


def checked(flow, route, payload):
    reply = flow.request(route, payload, timeout=20)
    if reply.get('code') != 200 or reply.get('error'):
        raise RuntimeError(str(reply.get('error') or '请求失败：' + route))
    return reply


def read_bag(value):
    if not isinstance(value, dict):
        raise RuntimeError('未收到预期的背包/仓库数据')
    rows = value.get('items') or []
    if isinstance(rows, dict):
        rows = list(rows.values())
    if not isinstance(rows, list):
        raise RuntimeError('未知物品列表格式')
    counts = {}
    used = 0
    for row in rows:
        if not isinstance(row, dict) or 'id' not in row:
            raise RuntimeError('物品数据缺少ID')
        key = int(row['id'])
        count = int(row.get('count', 1))
        if count <= 0:
            continue
        used += 1
        counts[key] = counts.get(key, 0) + count
    capacity = value.get('itemCount')
    return dict(counts=counts, used=used, capacity=int(capacity) if capacity is not None else None)


def read_independent_bag(value):
    """读取装备/魂器等独立背包，保留每条实例数据（entityId、属性、镶嵌等）。"""
    if not isinstance(value, dict):
        return dict(items=[], used=0, capacity=None, free=None, available=False)
    rows = value.get('items') or []
    if isinstance(rows, dict):
        rows = list(rows.values())
    if not isinstance(rows, list):
        raise RuntimeError('未知独立背包列表格式')
    items = [row for row in rows if isinstance(row, dict)]
    capacity = value.get('itemCount')
    free = value.get('freeCount')
    used = len(items)
    try:
        capacity = int(capacity) if capacity is not None else None
    except (TypeError, ValueError):
        capacity = None
    try:
        free = int(free) if free is not None else None
    except (TypeError, ValueError):
        free = None
    if free is None and capacity is not None:
        free = max(0, capacity - used)
    return dict(items=items, used=used, capacity=capacity, free=free, available=True)


STAT_FIELDS = (('hpMax', '生命'), ('mpMax', '魔法'), ('atk', '攻击'), ('phyDef', '物防'),
               ('magRes', '魔抗'), ('critical', '暴击'), ('dodge', '闪避'), ('hit', '命中'),
               ('lucky', '幸运'), ('guardian', '守护'), ('reHP', '回血'), ('reMP', '回魔'))


def format_stats(item):
    parts = []
    for key, label in STAT_FIELDS:
        value = item.get(key)
        if value in (None, 0, '0', ''):
            continue
        if isinstance(value, float):
            text = '%g' % value
        else:
            text = str(value)
        parts.append('%s:%s' % (label, text))
    return ' '.join(parts[:6]) or '-'


def inspect_inventory(flow, scene, soul_bag=None):
    reply = checked(flow, 'scene.playerSecondHandler.getWareHouseInfo', {})
    cur = scene.get('curRecord') or {}
    return dict(backpack=read_bag(cur.get('itemsBag')),
                warehouse=read_bag(reply.get('itemWareHouse')),
                equipment=read_independent_bag(cur.get('equipsBag')),
                soul=read_independent_bag(soul_bag),
                spirit=int(cur.get('spirit') or 0),
                points={key: (scene.get('user') or {}).get(key) for key in ('gem', 'usedGem')})


def category(item_id, config):
    value = str(config.get(item_id, {}).get('propType', ''))
    return {'2': '木', '3': '矿', '4': '布'}.get(value, '其他')


def source_and_target(snapshot, direction):
    if direction not in (1, 2):
        raise RuntimeError('未知存取方向')
    names = ('backpack', 'warehouse') if direction == 1 else ('warehouse', 'backpack')
    return snapshot[names[0]], snapshot[names[1]]


def transfer(flow, snapshot, direction, item_id):
    source, target = source_and_target(snapshot, direction)
    if source['counts'].get(item_id, 0) <= 0:
        raise RuntimeError('来源中已没有所选道具，请刷新')
    if item_id not in target['counts'] and target['capacity'] is not None and target['used'] >= target['capacity']:
        raise RuntimeError('目标没有空格，请先整理')
    return checked(flow, 'scene.playerSecondHandler.operateWareHourse',
                   {'operateType': direction, 'itemId': item_id, 'type': 1})


def merge_same(flow, snapshot, direction):
    source, target = source_and_target(snapshot, direction)
    if not set(source['counts']).intersection(target['counts']):
        raise RuntimeError('背包和仓库没有相同道具可合并')
    return checked(flow, 'scene.playerSecondHandler.operateAllWareHourse', {'operateType': direction})


def verify_transfer(before, after, direction, expected_ids):
    source_before, target_before = source_and_target(before, direction)
    source_after, target_after = source_and_target(after, direction)
    moved = {}
    for key in expected_ids:
        removed = source_before['counts'].get(key, 0) - source_after['counts'].get(key, 0)
        added = target_after['counts'].get(key, 0) - target_before['counts'].get(key, 0)
        if removed < 0 or removed != added:
            raise RuntimeError('道具%s两侧数量变化不一致，请核对' % key)
        if removed:
            moved[key] = removed
    for key in ('gem', 'usedGem'):
        old, new = before['points'].get(key), after['points'].get(key)
        if old is not None and new is not None and old != new:
            raise RuntimeError('点券数据变化，已停止，请查看日志')
    return moved


def build_panel(app, parent):
    import tkinter as tk
    from tkinter import messagebox, ttk
    notebook = ttk.Notebook(parent)
    notebook.pack(fill='both', expand=True)
    items_tab = ttk.Frame(notebook, padding=8)
    notebook.add(items_tab, text='道具背包 / 仓库')
    equip_tab = ttk.Frame(notebook, padding=8)
    notebook.add(equip_tab, text='装备背包')
    soul_tab = ttk.Frame(notebook, padding=8)
    notebook.add(soul_tab, text='魂器背包')
    ttk.Label(items_tab, text='道具背包 / 仓库', font=('Microsoft YaHei', 12, 'bold')).pack(anchor='w', pady=5)
    ttk.Label(items_tab, text='单项存取沿用游戏原始请求，实际转移数量由服务器决定。'
              '同类合并处理两边全部相同道具，不受搜索和分类筛选影响。', wraplength=850).pack(anchor='w', pady=5)
    filters = ttk.Frame(items_tab)
    filters.pack(fill='x', pady=5)
    ttk.Label(filters, text='名称/ID：').pack(side='left')
    query = tk.StringVar()
    ttk.Entry(filters, textvariable=query, width=26).pack(side='left', padx=4)
    kind = tk.StringVar(value='全部')
    ttk.Combobox(filters, textvariable=kind, values=('全部', '木', '布', '矿', '木布矿', '其他'),
                 state='readonly', width=10).pack(side='left', padx=4)
    status = tk.StringVar(value='先登录、选择存档，再刷新。可读取道具背包/仓库、装备与魂器背包；支持存取、合并、五毒售出、所选宝箱使用和所选道具出售。')
    ttk.Label(items_tab, textvariable=status, wraplength=850).pack(anchor='w', pady=5)
    state = {'snapshot': None, 'identity': None, 'busy': False, 'config': {}}
    tables = {}
    panels = ttk.Frame(items_tab)
    panels.pack(fill='both', expand=True)
    panels.rowconfigure(0, weight=1)
    for column, (side, title) in enumerate((('backpack', '背包'), ('warehouse', '仓库'))):
        panels.columnconfigure(column, weight=1)
        box = ttk.LabelFrame(panels, text=title, padding=5)
        box.grid(row=0, column=column, sticky='nsew', padx=3)
        capacity = tk.StringVar(value='未读取')
        ttk.Label(box, textvariable=capacity).pack(anchor='w')
        area = ttk.Frame(box)
        area.pack(fill='both', expand=True)
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        tree = ttk.Treeview(area, columns=('name', 'id', 'count', 'other', 'kind'), show='headings',
                            selectmode='browse', height=14)
        for field, heading, width in (('name', '物品', 165), ('id', 'ID', 100), ('count', '本侧数量', 80),
                                      ('other', '另一侧数量', 90), ('kind', '分类', 55)):
            tree.heading(field, text=heading)
            tree.column(field, width=width, stretch=field == 'name')
        vertical = ttk.Scrollbar(area, orient='vertical', command=tree.yview)
        horizontal = ttk.Scrollbar(area, orient='horizontal', command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        tree.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        tables[side] = (tree, capacity)
    actions = ttk.Frame(items_tab)
    actions.pack(anchor='w', pady=8)
    actions2 = ttk.Frame(items_tab)
    actions2.pack(anchor='w', pady=(0, 4))
    box_count = tk.StringVar(value='1')
    buttons = []
    ttk.Label(items_tab, text='单项存取、双向同类合并已有实测记录；五毒一键售出仅处理背包内1—5阶25种材料。'
              '使用所选宝箱仅支持配置 isUse=1/2 且描述含「打开后」的宝箱/礼包，每次请求使用1个并结算；'
              '出售所选道具仅支持配置 isSell=1 的背包道具，按整组售出。两者都会二次确认并重登核对点券不变；'
              '若服务器要求二级密码，停止并显示原始业务提示，不绕过验证。',
              foreground='gray', wraplength=850).pack(anchor='w', pady=4)

    # ---------- 装备背包（只读） ----------
    ttk.Label(equip_tab, text='装备背包（只读）', font=('Microsoft YaHei', 12, 'bold')).pack(anchor='w', pady=5)
    ttk.Label(equip_tab, text='来自当前存档 curRecord.equipsBag，仅展示服务器返回的装备列表，不执行穿戴、出售或分解。',
              wraplength=850).pack(anchor='w', pady=4)
    equip_filters = ttk.Frame(equip_tab)
    equip_filters.pack(fill='x', pady=5)
    ttk.Label(equip_filters, text='名称/ID/实体ID：').pack(side='left')
    equip_query = tk.StringVar()
    ttk.Entry(equip_filters, textvariable=equip_query, width=28).pack(side='left', padx=4)
    equip_capacity = tk.StringVar(value='未读取')
    ttk.Label(equip_tab, textvariable=equip_capacity).pack(anchor='w', pady=3)
    equip_area = ttk.Frame(equip_tab)
    equip_area.pack(fill='both', expand=True)
    equip_area.rowconfigure(0, weight=1)
    equip_area.columnconfigure(0, weight=1)
    equip_tree = ttk.Treeview(equip_area, columns=('name', 'id', 'entity', 'level', 'power', 'stats', 'inlay'),
                              show='headings', selectmode='browse', height=16)
    for field, heading, width in (('name', '装备', 165), ('id', '装备ID', 95), ('entity', '实体ID', 105),
                                  ('level', '等级', 50), ('power', '强化经验', 75),
                                  ('stats', '属性', 280), ('inlay', '镶嵌', 200)):
        equip_tree.heading(field, text=heading)
        equip_tree.column(field, width=width, stretch=field in ('name', 'stats', 'inlay'))
    equip_v = ttk.Scrollbar(equip_area, orient='vertical', command=equip_tree.yview)
    equip_h = ttk.Scrollbar(equip_area, orient='horizontal', command=equip_tree.xview)
    equip_tree.configure(yscrollcommand=equip_v.set, xscrollcommand=equip_h.set)
    equip_tree.grid(row=0, column=0, sticky='nsew')
    equip_v.grid(row=0, column=1, sticky='ns')
    equip_h.grid(row=1, column=0, sticky='ew')
    equip_controls = ttk.Frame(equip_tab)
    equip_controls.pack(anchor='w', pady=6)

    # ---------- 魂器背包（只读） ----------
    ttk.Label(soul_tab, text='魂器背包（只读）', font=('Microsoft YaHei', 12, 'bold')).pack(anchor='w', pady=5)
    ttk.Label(soul_tab, text='来自登录后 onSendRecord 推送的 soulBag，仅展示服务器返回的魂器列表，不执行操作。',
              wraplength=850).pack(anchor='w', pady=4)
    soul_filters = ttk.Frame(soul_tab)
    soul_filters.pack(fill='x', pady=5)
    ttk.Label(soul_filters, text='名称/ID/实体ID：').pack(side='left')
    soul_query = tk.StringVar()
    ttk.Entry(soul_filters, textvariable=soul_query, width=28).pack(side='left', padx=4)
    soul_capacity = tk.StringVar(value='未读取')
    ttk.Label(soul_tab, textvariable=soul_capacity).pack(anchor='w', pady=3)
    soul_area = ttk.Frame(soul_tab)
    soul_area.pack(fill='both', expand=True)
    soul_area.rowconfigure(0, weight=1)
    soul_area.columnconfigure(0, weight=1)
    soul_tree = ttk.Treeview(soul_area, columns=('name', 'id', 'entity', 'level', 'power', 'stats', 'beads'),
                             show='headings', selectmode='browse', height=16)
    for field, heading, width in (('name', '魂器', 165), ('id', '魂器ID', 95), ('entity', '实体ID', 105),
                                  ('level', '等级', 50), ('power', '强化经验', 75),
                                  ('stats', '属性', 280), ('beads', '魂珠', 200)):
        soul_tree.heading(field, text=heading)
        soul_tree.column(field, width=width, stretch=field in ('name', 'stats', 'beads'))
    soul_v = ttk.Scrollbar(soul_area, orient='vertical', command=soul_tree.yview)
    soul_h = ttk.Scrollbar(soul_area, orient='horizontal', command=soul_tree.xview)
    soul_tree.configure(yscrollcommand=soul_v.set, xscrollcommand=soul_h.set)
    soul_tree.grid(row=0, column=0, sticky='nsew')
    soul_v.grid(row=0, column=1, sticky='ns')
    soul_h.grid(row=1, column=0, sticky='ew')
    soul_controls = ttk.Frame(soul_tab)
    soul_controls.pack(anchor='w', pady=6)

    def identity_now():
        return (str(app.client.uid), app.current_save['index']) if app.client and app.current_save else None

    def render_equipment():
        selected = equip_tree.selection()
        equip_tree.delete(*equip_tree.get_children())
        snapshot = state['snapshot']
        if not snapshot:
            equip_capacity.set('未读取')
            return
        bag = snapshot.get('equipment') or {}
        if not bag.get('available'):
            equip_capacity.set('未读取到装备背包数据，请刷新')
            return
        cap, free = bag.get('capacity'), bag.get('free')
        equip_capacity.set('已用：%d / %s　空余：%s　装备件数：%d' % (
            bag.get('used', 0), cap if cap is not None else '未知',
            free if free is not None else '未知', len(bag.get('items') or [])))
        try:
            from activity_config import equipment_names, prop_names
            names, pnames = equipment_names(), prop_names()
        except Exception:
            names, pnames = {}, {}
        needle = equip_query.get().strip().casefold()
        for index, item in enumerate(bag.get('items') or []):
            iid = str(item.get('id', ''))
            entity = str(item.get('entityId', ''))
            name = names.get(iid, '未识别装备')
            if needle and needle not in name.casefold() and needle not in iid.casefold() and needle not in entity.casefold():
                continue
            inlays = []
            for row in item.get('inlayInfo') or []:
                if isinstance(row, dict):
                    key = str(row.get('itemId', ''))
                    if key:
                        inlays.append(pnames.get(key, key))
            equip_tree.insert('', 'end', iid='e%d' % index,
                              values=(name, iid, entity, item.get('level', ''),
                                      item.get('intensifyExp', ''), format_stats(item),
                                      '、'.join(inlays) or '-'))
        if selected and equip_tree.exists(selected[0]):
            equip_tree.selection_set(selected[0])

    def render_soul():
        selected = soul_tree.selection()
        soul_tree.delete(*soul_tree.get_children())
        snapshot = state['snapshot']
        if not snapshot:
            soul_capacity.set('未读取')
            return
        bag = snapshot.get('soul') or {}
        if not bag.get('available'):
            soul_capacity.set('未收到魂器背包 soulBag 推送，请刷新重试')
            return
        cap, free = bag.get('capacity'), bag.get('free')
        soul_capacity.set('已用：%d / %s　空余：%s　魂器件数：%d' % (
            bag.get('used', 0), cap if cap is not None else '未知',
            free if free is not None else '未知', len(bag.get('items') or [])))
        try:
            from activity_config import prop_names, related_rows
            pnames = prop_names()
            names = {str(row['id']): str(row.get('name') or row['id'])
                     for row in related_rows('Soul.xml') if isinstance(row, dict) and row.get('id') is not None}
        except Exception:
            pnames, names = {}, {}
        needle = soul_query.get().strip().casefold()
        for index, item in enumerate(bag.get('items') or []):
            iid = str(item.get('id', ''))
            entity = str(item.get('entityId', ''))
            name = names.get(iid, '未识别魂器')
            if needle and needle not in name.casefold() and needle not in iid.casefold() and needle not in entity.casefold():
                continue
            beads = item.get('soulBeads') or {}
            if isinstance(beads, dict):
                values = [str(value) for value in beads.values() if str(value) not in ('', '0')]
            elif isinstance(beads, list):
                values = [str(value.get('itemId', value) if isinstance(value, dict) else value) for value in beads]
            else:
                values = []
            bead_text = '、'.join(pnames.get(value, value) for value in values) or '-'
            soul_tree.insert('', 'end', iid='s%d' % index,
                             values=(name, iid, entity, item.get('level', ''),
                                     item.get('intensifyExp', ''), format_stats(item), bead_text))
        if selected and soul_tree.exists(selected[0]):
            soul_tree.selection_set(selected[0])

    def render(*unused):
        snapshot = state['snapshot']
        if not snapshot:
            return
        needle = query.get().strip().casefold()
        selected_kind = kind.get()
        for side, (tree, capacity) in tables.items():
            selected = tree.selection()
            tree.delete(*tree.get_children())
            bag = snapshot[side]
            other = snapshot['warehouse' if side == 'backpack' else 'backpack']['counts']
            cap = bag['capacity']
            capacity.set('已用格子：%d / %s　空余：%s　道具种类：%d' %
                         (bag['used'], cap if cap is not None else '未知',
                          max(0, cap - bag['used']) if cap is not None else '未知', len(bag['counts'])))
            for key, count in sorted(bag['counts'].items()):
                name = state['config'].get(key, {}).get('name', '未识别道具')
                label = category(key, state['config'])
                if needle and needle not in name.casefold() and needle not in str(key):
                    continue
                if selected_kind != '全部' and not (label in ('木', '布', '矿') if selected_kind == '木布矿' else label == selected_kind):
                    continue
                tree.insert('', 'end', iid=str(key), values=(name, key, count, other.get(key, 0), label))
            if selected and tree.exists(selected[0]):
                tree.selection_set(selected[0])
        render_equipment()
        render_soul()
    query.trace_add('write', render)
    kind.trace_add('write', render)
    equip_query.trace_add('write', lambda *unused: render_equipment())
    soul_query.trace_add('write', lambda *unused: render_soul())

    def start(action, direction=1):
        if state['busy'] or not app._ensure_login():
            return
        identity = identity_now()
        client = app.client
        slot = identity[1]
        item_id = None
        expected = {}
        box_plan = None
        box_before_count = 0
        sale_plan = None
        if action != 'inspect':
            if state['identity'] != identity or not state['snapshot']:
                status.set('请先刷新当前账号存档的背包和仓库')
                return
            source, target = source_and_target(state['snapshot'], direction)
            if action in ('use_box', 'sell_selected'):
                selection = tables['backpack'][0].selection()
                if not selection:
                    status.set('请先在背包一侧选择一个道具')
                    return
                item_id = int(selection[0])
                name = state['config'].get(item_id, {}).get('name', str(item_id))
                held = state['snapshot']['backpack']['counts'].get(item_id, 0)
                if action == 'use_box':
                    if not is_openable(item_id, state['config']):
                        status.set('所选道具不是可开启的宝箱/礼包')
                        return
                    try:
                        use_count = int(box_count.get())
                    except (tk.TclError, ValueError):
                        status.set('请输入 1—99 的宝箱使用数量')
                        return
                    if not 1 <= use_count <= 99:
                        status.set('宝箱使用数量必须在 1—99 之间')
                        return
                    if use_count > held:
                        status.set('背包只有 %d 个 %s，不能使用 %d 个' % (held, name, use_count))
                        return
                    if not messagebox.askokcancel(
                        '使用所选宝箱',
                        '将使用背包中的以下宝箱/礼包：\n%s（%s）× %d\n当前持有 %d 个。\n'
                        '开启后获得的道具/装备进入对应背包，操作无法撤回，确认执行？' %
                        (name, item_id, use_count, held), parent=parent):
                        return
                    box_plan = {item_id: use_count}
                    box_before_count = held
                else:
                    try:
                        sale_plan = sell_plan_for(state['snapshot'], state['config'], item_id)
                    except RuntimeError as error:
                        status.set(str(error))
                        return
                    try:
                        estimate = sale_estimate(sale_plan, state['config'])
                    except (RuntimeError, ValueError, KeyError) as error:
                        status.set(str(error))
                        return
                    count = sale_plan[item_id]
                    if not messagebox.askokcancel(
                        '出售所选道具',
                        '将整组售出背包中的以下道具（不含仓库）：\n%s（%s）× %d\n'
                        '配置估算 %d 灵魂。\n售出无法撤回，确认执行？' %
                        (name, item_id, count, estimate), parent=parent):
                        return
                    expected = {item_id: (held, state['snapshot']['warehouse']['counts'].get(item_id, 0))}
            elif action == 'sell_wudu':
                try:
                    sale_plan = wudu_sale_plan(state['snapshot'], state['config'])
                except RuntimeError as error:
                    status.set(str(error))
                    return
                if not sale_plan:
                    status.set('背包没有可售出的五毒1—5阶材料')
                    return
                preview = '\n'.join('%s × %d' % (WUDU_NAMES[key], count) for key, count in sale_plan.items())
                try:
                    estimate = wudu_sale_estimate(sale_plan, state['config'])
                except (RuntimeError, ValueError, KeyError) as error:
                    status.set(str(error))
                    return
                if not messagebox.askokcancel('售出五毒材料',
                    '将整组售出以下背包材料（不含仓库）：\n%s\n共%d种、%d件，配置估算%d灵魂。\n售出无法撤回，确认执行？' %
                    (preview, len(sale_plan), sum(sale_plan.values()), estimate), parent=parent):
                    return
                ids = set(sale_plan)
            elif action == 'transfer':
                selection = tables['backpack' if direction == 1 else 'warehouse'][0].selection()
                if not selection:
                    status.set('请先在来源一侧选择一个道具')
                    return
                item_id = int(selection[0])
                ids = {item_id}
            else:
                ids = set(source['counts']).intersection(target['counts'])
                if not ids:
                    status.set('没有相同道具可以合并')
                    return
                preview = '\n'.join('%s：来源%d，目标%d' %
                                    (state['config'].get(key, {}).get('name', str(key)),
                                     source['counts'][key], target['counts'][key]) for key in sorted(ids)[:12])
                if not messagebox.askokcancel('合并全部同类道具',
                    '方向：%s\n共%d种相同道具，包含筛选范围外的物品。\n%s\n\n实际数量由服务器决定，是否执行？' %
                    ('背包 → 仓库' if direction == 1 else '仓库 → 背包', len(ids), preview), parent=parent):
                    return
            if action not in ('use_box', 'sell_selected'):
                expected = {key: (source['counts'].get(key, 0), target['counts'].get(key, 0)) for key in ids}
        state['busy'] = True
        for button in buttons:
            button.configure(state='disabled')
        status.set('正在读取背包、仓库、装备与魂器…')

        def worker():
            flow = None
            snapshot = None
            config = None
            message = ''
            attempted = False
            invalidate = False
            # Freeze the login client for this operation, even if the UI switches account.
            holder = SimpleNamespace(client=client, current_save={'index': slot}, _soul_bag=None)

            def capture_soul_bag(body):
                if isinstance(body, dict) and isinstance(body.get('soulBag'), dict):
                    holder._soul_bag = body['soulBag']
            holder._capture_soul_bag = capture_soul_bag

            def reconnect(wait_soul=False):
                nonlocal flow
                if flow:
                    flow.disconnect()
                    flow = None
                flow, _, scene = type(app)._connect_and_enter(holder, slot)
                if scene.get('code') != 200:
                    raise RuntimeError('进入存档失败')
                soul_bag = None
                if wait_soul:
                    for _ in range(10):
                        if holder._soul_bag:
                            break
                        time.sleep(0.3)
                    soul_bag = holder._soul_bag
                return inspect_inventory(flow, scene, soul_bag)

            try:
                config = prop_config()
                snapshot = reconnect(wait_soul=(action == 'inspect'))
                if action == 'use_box':
                    if identity_now() != identity:
                        raise RuntimeError('账号或存档已切换，未使用宝箱')
                    before = snapshot
                    if before['backpack']['counts'].get(item_id, 0) != box_before_count:
                        raise RuntimeError('宝箱数量已变化，请重新确认')
                    use_total = box_plan[item_id]
                    attempted = True
                    used = 0
                    replies = []
                    stop_error = None
                    for _ in range(use_total):
                        if identity_now() != identity:
                            stop_error = '账号或存档已切换，停止后续开启'
                            break
                        try:
                            reply = checked(flow, 'scene.playerHandler.useItem',
                                            {'itemId': item_id, 'pNum': 1})
                        except Exception as error:
                            stop_error = str(error)
                            break
                        used += 1
                        replies.append(reply)
                        time.sleep(0.25)
                    snapshot = None
                    snapshot = reconnect()
                    verify_box_use(before, snapshot, item_id, used)
                    added_items, added_equips = {}, {}
                    for reply in replies:
                        for row in reply.get('items') or []:
                            if not isinstance(row, dict):
                                continue
                            key = int(row.get('id', 0) or 0)
                            added_items[key] = added_items.get(key, 0) + int(row.get('count', 1) or 1)
                        for row in reply.get('equips') or []:
                            if not isinstance(row, dict):
                                continue
                            key = int(row.get('id', 0) or 0)
                            added_equips[key] = added_equips.get(key, 0) + int(row.get('count', 1) or 1)
                    reward_parts = []
                    for key, count in sorted(added_items.items()):
                        reward_parts.append('%s×%d' % (config.get(key, {}).get('name', key), count))
                    if added_equips:
                        try:
                            from activity_config import equipment_names
                            equip_names = equipment_names()
                        except Exception:
                            equip_names = {}
                        for key, count in sorted(added_equips.items()):
                            reward_parts.append('%s×%d' % (equip_names.get(str(key), key), count))
                    reward_text = '、'.join(reward_parts) if reward_parts else '无道具/装备入包'
                    if stop_error:
                        message = '已使用%s ×%d 后停止：%s；已重登核对，本次获得 %s' % (
                            config.get(item_id, {}).get('name', item_id), used, stop_error, reward_text)
                    else:
                        message = '宝箱使用完成：%s ×%d；已重登核对，本次获得 %s' % (
                            config.get(item_id, {}).get('name', item_id), used, reward_text)
                    app._log('[宝箱使用] ' + message)
                elif action == 'sell_selected':
                    if identity_now() != identity:
                        raise RuntimeError('账号或存档已切换，未售出')
                    if sell_plan_for(snapshot, config, item_id) != sale_plan:
                        raise RuntimeError('道具数量已变化，请重新确认')
                    before = snapshot
                    attempted = True
                    checked(flow, 'scene.playerHandler.sellItem', {'itemId': item_id, 'bagType': 1})
                    snapshot = None
                    snapshot = reconnect()
                    verify_sale(before, snapshot, item_id)
                    message = '道具售出完成：%s ×%d，已重登核对；灵魂 %s→%s' % (
                        config.get(item_id, {}).get('name', item_id), sale_plan[item_id],
                        before.get('spirit'), snapshot.get('spirit'))
                    app._log('[道具出售] ' + message)
                elif action == 'sell_wudu':
                    if identity_now() != identity:
                        raise RuntimeError('账号或存档已切换，未售出')
                    if wudu_sale_plan(snapshot, config) != sale_plan:
                        raise RuntimeError('五毒材料数量已变化，请重新确认')
                    sold = []
                    for key in sale_plan:
                        if identity_now() != identity:
                            raise RuntimeError('账号或存档已切换，停止后续售出')
                        before = snapshot
                        attempted = True
                        checked(flow, 'scene.playerHandler.sellItem', {'itemId': key, 'bagType': 1})
                        snapshot = None
                        snapshot = reconnect()
                        verify_wudu_sale(before, snapshot, key)
                        sold.append(key)
                        app._log('[五毒材料售出] 重登核对：%s ×%d 已售出' % (WUDU_NAMES[key], sale_plan[key]))
                    message = '五毒材料售出完成：%d种、%d件，已逐项重登核对。' % (len(sold), sum(sale_plan.values()))
                elif action != 'inspect':
                    if identity_now() != identity:
                        raise RuntimeError('账号或存档已切换，未执行存取')
                    source, target = source_and_target(snapshot, direction)
                    if any((source['counts'].get(key, 0), target['counts'].get(key, 0)) != counts
                           for key, counts in expected.items()):
                        raise RuntimeError('物品数量已变化，列表已刷新，请重新选择')
                    ids = set(expected)
                    if action == 'merge' and ids != set(source['counts']).intersection(target['counts']):
                        raise RuntimeError('同类道具集合已变化，列表已刷新，请重新确认')
                    before = snapshot
                    attempted = True
                    if action == 'transfer':
                        transfer(flow, before, direction, item_id)
                    else:
                        merge_same(flow, before, direction)
                    snapshot = None
                    snapshot = reconnect()
                    moved = verify_transfer(before, snapshot, direction, ids)
                    if not moved:
                        message = '请求已返回，重登未发现道具转移；未自动重试。'
                    else:
                        text = '；'.join('%s ×%d' % (config.get(key, {}).get('name', key), count)
                                        for key, count in sorted(moved.items()))
                        message = '重登核对完成：%s，%s' % ('存入仓库' if direction == 1 else '取出到背包', text)
                else:
                    message = '槽%s背包、仓库、装备与魂器已读取，显示当前服务器返回数据。' % slot
            except Exception as error:
                message = '停止：' + (str(error) if isinstance(error, RuntimeError) else type(error).__name__)
                if attempted:
                    invalidate = True
                    message += '；未自动重试，请先刷新核对实际结果。'
            finally:
                if flow:
                    try:
                        flow.disconnect()
                    except Exception:
                        pass
                app._log('[背包/仓库] ' + message)
                def finish():
                    state['busy'] = False
                    for button in buttons:
                        button.configure(state='normal')
                    if identity_now() != identity:
                        state.update(snapshot=None, identity=None)
                        for tree, capacity in tables.values():
                            tree.delete(*tree.get_children())
                            capacity.set('未读取当前账号存档')
                        equip_tree.delete(*equip_tree.get_children())
                        soul_tree.delete(*soul_tree.get_children())
                        equip_capacity.set('未读取当前账号存档')
                        soul_capacity.set('未读取当前账号存档')
                        status.set('账号或存档已切换，请重新刷新')
                        return
                    if snapshot is not None and config is not None:
                        old_soul = (state.get('snapshot') or {}).get('soul')
                        if old_soul and not (snapshot.get('soul') or {}).get('available'):
                            snapshot['soul'] = old_soul
                        state.update(snapshot=snapshot, config=config, identity=None if invalidate else identity)
                        render()
                    elif invalidate:
                        state['identity'] = None
                    status.set(message)
                app.root.after(0, finish)
        threading.Thread(target=worker, daemon=True).start()

    for title, action, direction in (('刷新全部背包', 'inspect', 1), ('所选存入 →', 'transfer', 1),
                                      ('← 所选取出', 'transfer', 2), ('全部同类合并至仓库', 'merge', 1),
                                      ('全部同类合并至背包', 'merge', 2), ('五毒材料一键售出', 'sell_wudu', 1)):
        button = ttk.Button(actions, text=title, command=lambda a=action, d=direction: start(a, d))
        button.pack(side='left', padx=(0, 6))
        buttons.append(button)
    ttk.Label(actions2, text='宝箱数量：').pack(side='left')
    ttk.Spinbox(actions2, from_=1, to=99, width=5, textvariable=box_count).pack(side='left', padx=(0, 6))
    for title, action in (('使用所选宝箱', 'use_box'), ('出售所选道具', 'sell_selected')):
        button = ttk.Button(actions2, text=title, command=lambda a=action: start(a))
        button.pack(side='left', padx=(0, 6))
        buttons.append(button)
    for frame, title in ((equip_controls, '刷新装备背包'), (soul_controls, '刷新魂器背包')):
        button = ttk.Button(frame, text=title, command=lambda: start('inspect'))
        button.pack(side='left', padx=(0, 6))
        buttons.append(button)
    ttk.Label(equip_tab, text='装备与魂器背包目前仅提供只读展示；不执行穿戴、出售、分解或镶嵌操作。',
              foreground='gray', wraplength=850).pack(anchor='w', pady=4)
    ttk.Label(soul_tab, text='魂器背包依赖登录后 onSendRecord 推送；若提示未收到，请点击刷新重试。',
              foreground='gray', wraplength=850).pack(anchor='w', pady=4)
