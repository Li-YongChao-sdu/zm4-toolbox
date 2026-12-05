# -*- coding: utf-8 -*-
"""手机版任务目录。

每个任务都是"连上游戏 -> 调用复用模块里的业务函数 -> 断开"。
业务函数来自桌面版模块（daily_mail / daily_liveness / ...），这里只做编排，
不复制规则，避免两边逻辑不一致。
"""
import time

# 这些模块在文件头 import tkinter，必须先把垫片装好再导入。
from zm4_shim import install_tk_stub
install_tk_stub()

import daily_liveness            # noqa: E402
import daily_mail                # noqa: E402
import daily_secret_shop         # noqa: E402
import daily_teacher             # noqa: E402
import daily_yanwu               # noqa: E402
import inventory_warehouse       # noqa: E402

from zm4_session import player_summary  # noqa: E402

GROUP_ORDER = ("连接", "日常", "活动", "查询")


class StopRequested(RuntimeError):
    pass


class Context:
    def __init__(self, session, bus, params, stop):
        self.session = session
        self.bus = bus
        self.params = params or {}
        self._stop = stop
        self.flow = None
        self.entry = None
        self.scene = None
        self.result = {}
        self.steps = []
        # 由服务端注入：拉完新快照后通知前端刷新（保证发出的是完整状态，不是半截）
        self.on_state = None

    # ------------------------------------------------------------------ 工具
    def log(self, text, level="info"):
        self.bus.log(text, level)
        return text

    def check_stop(self):
        if self._stop is not None and self._stop.is_set():
            raise StopRequested("已停止")

    def sleep(self, seconds):
        deadline = time.monotonic() + float(seconds)
        while time.monotonic() < deadline:
            self.check_stop()
            time.sleep(min(0.2, max(0.0, deadline - time.monotonic())))

    def refresh_scene(self):
        """重新拉一次 enterScene，拿到最新的 curRecord / user 快照。"""
        scene = self.flow.request("scene.playerHandler.enterScene", None)
        if isinstance(scene, dict) and scene.get("code") == 200 and scene.get("curRecord"):
            self.scene = scene
            self.session.player = player_summary(self.entry, scene)
            if self.on_state:
                self.on_state()
        return self.scene

    def param(self, key, default=None, cast=int):
        value = self.params.get(key, default)
        if value in (None, "", "null"):
            return default
        try:
            return cast(value)
        except (TypeError, ValueError):
            return default


class Task:
    def __init__(self, key, group, name, desc, fn, params=(), cost=1):
        self.key = key
        self.group = group
        self.name = name
        self.desc = desc
        self.fn = fn
        self.params = list(params)
        self.cost = cost

    def public(self):
        return {"id": self.key, "group": self.group, "name": self.name,
                "desc": self.desc, "params": self.params}


TASKS = []


def task(key, group, name, desc="", params=()):
    def decorate(fn):
        TASKS.append(Task(key, group, name, desc, fn, params))
        return fn
    return decorate


def catalog():
    """按分组顺序返回任务目录（给手机端渲染用）。"""
    order = {name: index for index, name in enumerate(GROUP_ORDER)}
    rows = [t.public() for t in TASKS]
    rows.sort(key=lambda row: order.get(row["group"], 99))
    return rows


def find(key):
    for item in TASKS:
        if item.key == key:
            return item
    raise KeyError("未知任务：%s" % key)


# --------------------------------------------------------------------- 任务
@task("conn.test", "连接", "连接测试",
      "登录并进入当前存档，确认网络与协议版本正常。")
def conn_test(ctx):
    player = ctx.session.player or {}
    ctx.log("[连接测试] 角色 %s Lv.%s，UID %s" % (
        player.get("name"), player.get("level"), player.get("uid")), "ok")
    ctx.log("[连接测试] 点券 %s，灵魂 %s，VIP%s" % (
        player.get("gem"), player.get("spirit"), player.get("vip")))
    return {"player": player}


@task("player.info", "查询", "角色概览",
      "重新拉取角色快照：等级、点券、灵魂、VIP、服务器时间。")
def player_info(ctx):
    scene = ctx.refresh_scene() or {}
    player = ctx.session.player or {}
    cur = scene.get("curRecord") or {}
    ctx.log("[角色] %s Lv.%s" % (player.get("name"), player.get("level")), "ok")
    ctx.log("[角色] 点券 %s ｜ 灵魂 %s ｜ VIP%s" % (
        player.get("gem"), cur.get("spirit"), player.get("vip")))
    ctx.result["player"] = player
    return {"player": player}


@task("mail.claim", "日常", "领取邮件附件",
      "读取邮件列表，逐封领取带附件的邮件，并复核是否已移除。")
def mail_claim(ctx):
    count = daily_mail.claim_mail_rewards(ctx.flow, ctx.log)
    ctx.log("[邮件] 共领取 %d 封" % count, "ok")
    return {"claimed": count}


@task("yanwu.love", "日常", "演武堂爱心",
      "给演武堂榜首送一次免费爱心（当日已送会跳过）。")
def yanwu_love(ctx):
    result = daily_yanwu.give_love(ctx.flow, ctx.entry, ctx.scene, ctx.log)
    return {"result": "ok" if result is None else result}


@task("teacher.learn", "日常", "师徒每日学艺",
      "读取师徒关系，按 VIP 与拜师天数领取当日免费学艺祝福。")
def teacher_learn(ctx):
    result = daily_teacher.learn(ctx.flow, ctx.entry, ctx.scene, ctx.log)
    return {"result": result}


@task("secret.shop", "活动", "神秘商店（灵魂商品）",
      "按格位号从大到小购买灵魂商品，到 VIP 每日上限即停。",
      params=[{"key": "limit", "label": "本轮次数上限", "type": "number",
               "default": 0, "hint": "0 = 按 VIP 每日上限自动"}])
def secret_shop(ctx):
    limit = ctx.param("limit", 0)
    bought = daily_secret_shop.buy(ctx.flow, ctx.scene, limit or None, ctx.log,
                                  entry=ctx.entry)
    ctx.log("[神秘商店] 本次购买 %d 次" % bought, "ok")
    return {"bought": bought}


@task("liveness.claim", "日常", "活跃度与档位奖励",
      "领取已完成任务的活跃度，再领达标的日/周档位奖励（建议最后执行）。")
def liveness_claim(ctx):
    ctx.refresh_scene()
    liveness = daily_liveness.claim(ctx.flow, ctx.entry, ctx.scene, ctx.log)
    day = (liveness or {}).get("dayActivePoint")
    total = (liveness or {}).get("activePoint")
    ctx.log("[活跃] 今日 %s ｜ 本周 %s" % (day, total), "ok")
    return {"day": day, "total": total}


@task("inventory.view", "查询", "背包 / 仓库概览",
      "读取背包与仓库占用，确认搬运前的基础数据。")
def inventory_view(ctx):
    snapshot = inventory_warehouse.inspect_inventory(ctx.flow, ctx.scene)
    bag = snapshot["backpack"]
    house = snapshot["warehouse"]
    ctx.log("[仓库] 背包 %s/%s ｜ 仓库 %s/%s" % (
        bag["used"], bag["capacity"], house["used"], house["capacity"]), "ok")
    ctx.log("[仓库] 点券 %s" % (snapshot.get("points") or {}).get("gem"))
    return {"backpack": {"used": bag["used"], "capacity": bag["capacity"]},
            "warehouse": {"used": house["used"], "capacity": house["capacity"]},
            "points": snapshot.get("points")}


DAILY_SEQUENCE = ("mail.claim", "yanwu.love", "teacher.learn",
                  "secret.shop", "liveness.claim")


@task("daily.run", "日常", "一键日常（5 项）",
      "依次执行：邮件 → 爱心 → 学艺 → 神秘商店 → 活跃度；单项异常时停止后续。")
def daily_run(ctx):
    completed, failed = [], []
    for index, key in enumerate(DAILY_SEQUENCE, 1):
        ctx.check_stop()
        step = find(key)
        ctx.log("—— [%d/%d] %s ——" % (index, len(DAILY_SEQUENCE), step.name), "step")
        try:
            ctx.result[key] = step.fn(ctx)
            completed.append(step.name)
        except StopRequested:
            raise
        except Exception as error:
            failed.append("%s：%s" % (step.name, error))
            ctx.log("[%s] 失败：%s" % (step.name, error), "error")
            raise
        ctx.sleep(0.4)
    if failed:
        ctx.log("一键日常完成 %d 项，失败 %d 项" % (len(completed), len(failed)), "warn")
    else:
        ctx.log("一键日常全部完成（%d 项）" % len(completed), "ok")
    return {"completed": completed, "failed": failed}
