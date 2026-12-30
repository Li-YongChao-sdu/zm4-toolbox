"""主线及隐藏房刷取共用流程。"""

REWARD_MODES = {
    "全部领取（道具/经验/灵魂）": "all",
    "不领道具，领取经验和灵魂": "exp_spirit",
    "只通关，全部不领取": "none",
}

# 缉妖令只领取活动面板展示的四种奖励，场内恢复道具和能量飞球不入包。
JIYAO_REWARD_IDS = frozenset(("197200005", "197100006", "106100002", "107100002"))


def dungeon_rows():
    """始终读取当前本地官方配置表 Dungeon.xml（随配置刷新）。"""
    from activity_config import load
    return {int(row['id']): row for row in load()['tables']['Dungeon.xml']}


def mainline_levels():
    """从 Dungeon.xml 推导普通主线关卡，返回倒序 [(关卡ID, 名称), ...]。"""
    rows = dungeon_rows()
    levels = []
    for mid in sorted(rows):
        row = rows[mid]
        if (0 < mid < 100 and str(row.get('isHide', '0')) == '0'
                and str(row.get('difficult', '0')) == '0'):
            levels.append((mid, str(row.get('name') or mid)))
    levels.reverse()
    return levels


def nightmare_levels():
    """从 Dungeon.xml 推导噩梦关卡，返回倒序 [(关卡ID, 名称, 体力), ...]。

    正式噩梦关卡的共性是 difficult=1 且消耗正数体力；隐藏/BOSS 子房间
    consumePower=-1，不列入关卡列表（由对应入口关的 BOSS 分支处理）。
    """
    levels = []
    for mid, row in dungeon_rows().items():
        if str(row.get('difficult', '0')) != '1':
            continue
        try:
            power = int(row.get('consumePower', 0) or 0)
        except (TypeError, ValueError):
            continue
        if power > 0:
            levels.append((mid, str(row.get('name') or mid), power))
    levels.sort(reverse=True)
    return levels


def required_hidden_map():
    """从 Dungeon.xml 推导相邻主线之间必经的隐藏Boss关：{前置主线: 隐藏关}。"""
    rows = dungeon_rows()
    levels = sorted(mid for mid in rows
                    if 0 < mid < 100 and str(rows[mid].get('isHide', '0')) == '0'
                    and str(rows[mid].get('difficult', '0')) == '0')
    result = {}
    for current, following in zip(levels, levels[1:]):
        row = rows[following]
        for key in ('fromId', 'prevId'):
            try:
                hidden = int(row.get(key, -1) or -1)
            except (TypeError, ValueError):
                continue
            if hidden in rows and hidden != current and str(rows[hidden].get('isHide')) == '1':
                result[current] = hidden
                break
    return result

# 少数早期隐藏房 fromId 写的是后一关；按实际入口关补全，避免误用 prevId 串到无关关卡。
HIDDEN_ENTRY_OVERRIDES = {
    7: (1005,),  # 普陀隐藏：配置 fromId=8，入口在普陀山脚
}

def free_ticket(row):
    """ticket 为 300 等数值时代表每次进入消耗点券，自动路线一律拒绝。"""
    return (row or {}).get("ticket") in (None, "", 0, "0", {}, [])

def hidden_choices(mid):
    """列出本关可进的隐藏/Boss房。早期关多写 fromId/specialDoor，后期才有 comefromId。"""
    rows = dungeon_rows()
    key = str(mid)
    found, seen = [], set()

    def add(row):
        if not row or str(row.get("isHide")) != "1" or str(row.get("consumePointTicket")) != "0":
            return
        rid = int(row["id"])
        if rid in seen:
            return
        seen.add(rid)
        found.append(row)

    for row in rows.values():
        linked = (str(row.get("comefromId")), str(row.get("fromId")), str(row.get("specialDoor")))
        if key in linked:
            add(row)
    for rid in HIDDEN_ENTRY_OVERRIDES.get(int(mid), ()):
        add(rows.get(rid))
    found.sort(key=lambda row: int(row["id"]))
    return found

def side_clear_route(entry_id, target_id, need):
    """支线通关路线：同关计次，或入口关 + 单独隐藏/Boss房计次。"""
    try:
        entry_id = int(entry_id)
        target_id = int(target_id)
        need = int(need)
    except (TypeError, ValueError):
        return None
    if entry_id <= 0 or target_id <= 0 or need <= 0:
        return None
    rows = dungeon_rows()
    entry = rows.get(entry_id)
    target = rows.get(target_id)
    if not entry or not target:
        return None
    if not free_ticket(entry) or not free_ticket(target):
        return None
    if str(entry.get("consumePointTicket")) != "0" or str(target.get("consumePointTicket")) != "0":
        return None
    if entry_id == target_id:
        stages = [(entry_id, False)]
    else:
        hide_ids = {int(row["id"]) for row in hidden_choices(entry_id)}
        if target_id not in hide_ids or str(target.get("isHide")) != "1":
            return None
        # 与主线刷取勾选隐藏Boss房一致：先打入口关并带 W，再打计次的 Boss 房。
        stages = [(entry_id, True), (target_id, False)]
    return {
        "stages": stages,
        "need": need,
        "entry_id": entry_id,
        "target_id": target_id,
        "dungeon_name": target.get("name", str(target_id)),
    }

def boss_clear_route(dungeon_id, target_id, need):
    """击败型支线：目标怪就是该副本 Boss 时，通关 need 次即可。"""
    try:
        dungeon_id = int(dungeon_id)
        target_id = int(target_id)
        need = int(need)
    except (TypeError, ValueError):
        return None
    if dungeon_id <= 0 or target_id <= 0 or need <= 0:
        return None
    dungeon = dungeon_rows().get(dungeon_id)
    if not dungeon or str(dungeon.get("consumePointTicket")) != "0":
        return None
    if not free_ticket(dungeon):
        return None
    follow = None
    if str(dungeon.get("bossId")) == str(target_id):
        stages = [(dungeon_id, False)]
    else:
        # 二阶段 Boss：入口关带 W 通关后，再打后续隐藏/Boss 房。
        for row in hidden_choices(dungeon_id):
            if str(row.get("bossId")) == str(target_id) and free_ticket(row):
                follow = row
                break
        if not follow:
            return None
        stages = [(dungeon_id, True), (int(follow["id"]), False)]
    return {
        "stages": stages,
        "need": need,
        "entry_id": dungeon_id,
        "target_id": target_id,
        "dungeon_name": (follow or dungeon).get("name", str(dungeon_id)),
    }

def clear_stage(flow, scene, mid, enter_w=False, pick_equips=False, *, reward_mode="all",
                only_item_ids=None, quest_count=False, report_kills=False, filter_jiyao_rewards=True,
                failure_settlement=False):
    if reward_mode not in REWARD_MODES.values():
        raise ValueError("未知的奖励领取模式")
    row = dungeon_rows().get(mid)
    if not row or str(row.get("consumePointTicket")) != "0":
        raise RuntimeError("关卡配置缺失或需要点券，已停止")
    def request(route, data):
        response = flow.request("scene.copyHandler." + route, data, timeout=20)
        if response.get("code") != 200 or response.get("error"):
            detail = ""
            if route == "syncDropInfoNew" and isinstance(data, dict):
                detail = "（拾取%d项，经验%s，灵魂%s，enterW=%s）" % (
                    len(data.get("pickItems", [])), data.get("pickExp"),
                    data.get("pickSp"), data.get("enterW", 0))
            raise RuntimeError("%s关%s失败：%s%s" % (mid, route, response.get("error", response), detail))
        return response
    created = request("createSinglePlayerCopy", {"mid": mid, "costGem": 0})
    drops = created.get("drops") or {}
    if not drops.get("copyId"):
        raise RuntimeError("服务器未返回副本ID")
    picks, mobs, kills, counts, details = [], [], [], {}, []
    feather_counts = {}
    exp = spirit = 0
    allow = {str(x) for x in only_item_ids} if only_item_ids else None
    if filter_jiyao_rewards and row.get("classType") == "Zhudongfuyao":
        allow = JIYAO_REWARD_IDS if allow is None else allow & JIYAO_REWARD_IDS
    for drop in drops.get("newDrops") or []:
        monster = str(drop.get("monsterId", "0")); index = drop.get("index", 0)
        exp += int(drop.get("exp", 0) or 0); spirit += int(drop.get("spirit", 0) or 0)
        pickup_groups = dict(drop.get("item") or {})
        for iid, values in (drop.get("feather") or {}).items():
            values = values if isinstance(values, list) else [values]
            pickup_groups.setdefault(iid, []).extend(values)
        if pick_equips:
            for iid, values in (drop.get("equip") or {}).items():
                values = values if isinstance(values, list) else [values]
                pickup_groups.setdefault(iid, []).extend(values)
        if allow is not None:
            # 只拾取指定道具（如年兽断角），其余掉落留在原地
            pickup_groups = {iid: values for iid, values in pickup_groups.items() if str(iid) in allow}
        if pickup_groups or (report_kills and monster != "0"):
            mobs.append(monster); kills.append("%s_%s" % (monster, index))
        if pickup_groups:
            for iid, values in pickup_groups.items():
                for value in values:
                    picks.append(value)
                    count = int(value.get("count", 1) or 1) if isinstance(value, dict) else 1
                    is_feather = iid in (drop.get("feather") or {})
                    target_counts = feather_counts if is_feather else counts
                    target_counts[str(iid)] = target_counts.get(str(iid), 0) + count
                    details.append({"monsterId": monster, "itemId": str(iid), "count": count,
                                    "kind": "feather" if is_feather else "item"})
    if reward_mode != "all":
        picks, counts, details = [], {}, []
        feather_counts = {}
        exp = spirit = 0
    if reward_mode == "none" and not report_kills:
        mobs, kills = [], []
    import time
    time.sleep(0.5)
    request("bossDead", None)
    request("finishDungeon", {"dungeonId": mid})
    p1 = scene["curRecord"]["p1"]
    # quest_count：支线任务计次需要 completed 带 16777216 且带 enterW，由支线模块显式开启；
    # failure_settlement：主线刷取使用 completed=0 的失败结算，保留已拾取掉落/经验/灵魂但不增加通关计数。
    counted = enter_w or quest_count
    completed = 0 if failure_settlement else ((1 | 16777216) if counted else 1)
    payload = {"copyId": drops["copyId"], "pickItems": picks, "mobIds": mobs,
        "killMonsters": kills, "completed": completed,
        "currentEXP": p1.get("experience", 0),
        "pickExp": exp, "pickSp": spirit, "propertyP1Str": ";".join(str(p1.get(k, 0))
        for k in ("hpMax", "mpMax", "atk", "phyDef", "reHP", "reMP")),
        "propertyP2Total": 0, "hitCombo": 100}
    if counted and not failure_settlement:
        payload["enterW"] = 1
    settled = request("syncDropInfoNew", payload)
    return {"mid": mid, "counts": counts, "featherCounts": feather_counts,
            "details": details, "settled": settled, "completed": completed,
            "failureSettlement": bool(failure_settlement)}
