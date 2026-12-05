# -*- coding: utf-8 -*-
"""演示模式：不连游戏服、不需要真实账号，用假数据把手机端界面和流程跑通。

用途：真机/浏览器上预览界面、验证任务编排。真实登录仍然走 zm4_session。
"""
import json
import random
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]


def _load(name):
    try:
        data = json.loads((ROOT / "output_cg1_20260921_1_2" / name).read_text(encoding="utf-8"))
        return data.get("RECORD", [])
    except Exception:
        return []


def _now_ms():
    return int(time.time() * 1000)


class MockClient:
    username = "演示账号"
    uid = "100000001"
    cookies = {}
    user_agent = "ZM4-Toolbox-Mobile/Mock"


class MockSession:
    """与 MobileSession 同接口的演示实现。"""

    def __init__(self):
        self.client = None
        self.saves = []
        self.slot = None
        self.player = {}
        self.log = lambda *a, **k: None

    @property
    def logged_in(self):
        return self.client is not None

    def state(self):
        return {
            "loggedIn": self.logged_in,
            "username": getattr(self.client, "username", "") if self.client else "",
            "uid": getattr(self.client, "uid", "") if self.client else "",
            "saves": self.saves,
            "slot": self.slot,
            "player": self.player,
            "mode": "demo",
        }

    def logout(self):
        self.client = None
        self.saves = []
        self.slot = None
        self.player = {}

    # ---------------------------------------------------------------- 登录
    def login_cookie(self, cookie_text, log, stop=None):
        return self._fake_login(log)

    def login_password(self, username, password, cookie_text, log, stop=None, captcha_prompt=None):
        if not username or not password:
            raise RuntimeError("请输入账号和密码（演示模式不会真的登录）")
        self._fake_login(log, username)
        return self.state()

    def _fake_login(self, log, username="演示账号"):
        log("[演示] 正在模拟登录 4399…", "step")
        time.sleep(0.4)
        log("[演示] 客户端协议版本：590（模拟）")
        self.client = MockClient()
        self.client.username = username
        time.sleep(0.3)
        self.saves = [
            {"index": 0, "name": "齐天大圣", "level": 88},
            {"index": 1, "name": "空存档", "level": "-", "empty": True},
            {"index": 2, "name": "玉兔仙子", "level": 42},
        ]
        self.slot = 0
        self.player = {"name": "齐天大圣", "level": 88}
        for save in self.saves:
            log("[存档] 槽%s：%s Lv.%s" % (save["index"], save["name"], save["level"]),
                "warn" if save.get("empty") else "ok")
        log("[演示] 登录完成，可以点击任务体验流程", "ok")
        return self.state()

    # ---------------------------------------------------------------- 连接
    def connect(self, slot=None, log=None, stop=None):
        if not self.client:
            raise RuntimeError("请先登录（演示模式请直接点登录）")
        say = log or (lambda *a, **k: None)
        slot = self.slot if slot is None else int(slot)
        say("[演示] 模拟连接 gate 服…", "step")
        time.sleep(0.25)
        say("[演示] 模拟 auth 与 enterScene…", "step")
        time.sleep(0.15)
        state = MockFlow(self)
        entry, scene = state.entry, state.scene
        self.player = {
            "name": (entry["record"].get("p1") or {}).get("kindName"),
            "level": (entry["record"].get("p1") or {}).get("level"),
        }
        self.player.update({
            "uid": scene["user"].get("uid"),
            "gem": scene["user"].get("gem"),
            "spirit": scene["curRecord"].get("spirit"),
            "vip": scene["user"].get("vipLevel"),
        })
        say("[连接] 已进入游戏：%s Lv.%s" % (self.player.get("name"),
                                            self.player.get("level")), "ok")
        return state, state.entry, state.scene


class MockFlow:
    """假 flow：request() 返回与真实服务端同结构的字段。"""

    def __init__(self, session):
        self.session = session
        self.closed = False
        self.mails = [
            {"id": 9001, "title": "每日签到奖励", "subType": 1},
            {"id": 9002, "title": "活动补偿", "subType": 2},
            {"id": 9003, "title": "系统公告", "subType": 0},
        ]
        self.liveness = {
            "dayActivePoint": 75, "activePoint": 480,
            "tasks": {"101": {"isCompleted": 1}, "102": {"isCompleted": 1},
                      "103": {"isCompleted": 0}},
            "dayRewardHistory": {}, "weekRewardHistory": {},
        }
        self.learned = 0
        self.love_sent = False
        self.purchases = 0
        self.spirit = 12000
        self.gem = 320
        self.record = self._record()
        self.user = {"uid": 100000001, "gem": self.gem, "vipLevel": 0,
                     "accountInfo": {"learnSkill": {}}}
        self.scene = {"code": 200, "curRecord": self.record, "user": self.user,
                      "serverTime": _now_ms()}
        self.entry = {"code": 200, "record": {"p1": self.record["p1"]}}

    # ------------------------------------------------------------------ 数据
    def _record(self):
        now = _now_ms()
        return {
            "uid": 100000001,
            "time": now,
            "spirit": 12000,
            "p1": {"kindName": "齐天大圣", "level": 88, "hpMax": 24680,
                   "mpMax": 13579, "atk": 4321, "phyDef": 2100,
                   "reHP": 120, "reMP": 80, "experience": 880000},
            "itemsBag": {"itemCount": 60,
                         "items": [{"id": 120100001, "count": 12},
                                   {"id": 120200001, "count": 6}]},
            "vipInfo": {"secretStallNum": 0},
            "accountInfo": {"learnSkill": {}},
            "liveness": json.loads(json.dumps(self.liveness)),
            "criticiseTop1": 0,
        }

    # ------------------------------------------------------------------ 请求
    def on(self, route, callback):
        return None

    def disconnect(self):
        self.closed = True

    def request(self, route, payload=None, timeout=15, **kwargs):
        if self.closed:
            raise ConnectionError("演示连接已关闭")
        time.sleep(random.uniform(0.12, 0.28))
        handler = getattr(self, "_r_" + route.replace(".", "_"), None)
        if handler is None:
            return {"code": 200}
        return handler(payload or {})

    # ---- 各接口
    def _r_scene_playerHandler_enterScene(self, payload):
        self.record["time"] = _now_ms()
        self.record["spirit"] = self.spirit
        self.record["liveness"] = json.loads(json.dumps(self.liveness))
        self.user["gem"] = self.gem
        return {"code": 200, "curRecord": self.record, "user": self.user,
                "serverTime": _now_ms()}

    def _r_scene_mailHandler_getAllMail(self, payload):
        return {"code": 200, "mails": [dict(m) for m in self.mails]}

    def _r_scene_mailHandler_getAndRemoveMail(self, payload):
        mail_id = payload.get("mailId")
        self.mails = [m for m in self.mails if m["id"] != mail_id]
        return {"code": 200, "items": [{"id": 120100001, "count": 2}]}

    def _r_scene_socialHandler_getSocialInfo(self, payload):
        return {"code": 200, "serverTime": _now_ms(),
                "info": {"friends": {"3001": {"type": 1,
                                              "createTime": _now_ms() - 10 * 86400000,
                                              "name": "菩提祖师"}}}}

    def _r_scene_socialHandler_learnSkill(self, payload):
        self.learned += 1
        self.spirit = max(0, self.spirit - 50)
        return {"code": 200, "buffId": 7001, "learnSkill": {"today": self.learned},
                "gem": self.gem, "spirit": self.spirit}

    def _r_scene_livenessHandler_getLivenessPoint(self, payload):
        task_id = str(payload.get("id"))
        if task_id in self.liveness["tasks"]:
            self.liveness["tasks"][task_id]["isCompleted"] = 0
            self.liveness["dayActivePoint"] += 20
            self.liveness["activePoint"] += 20
        return {"code": 200, "liveness": json.loads(json.dumps(self.liveness))}

    def _r_scene_livenessHandler_getReward(self, payload):
        kind, level = int(payload.get("type", 0)), str(payload.get("id"))
        key = "dayRewardHistory" if kind == 0 else "weekRewardHistory"
        self.liveness[key][level] = 1
        return {"code": 200, "liveness": json.loads(json.dumps(self.liveness)),
                "add": [{"id": 130000001, "count": 5}]}

    def _shop_goods(self):
        """灵魂商品：consumePointTicket <= 0 且 consumeSpirit > 0。"""
        rows = _load("179___ShopItem.xml.json")
        goods = [row for row in rows
                 if int(row.get("consumeSpirit", -1) or -1) > 0
                 and int(row.get("consumePointTicket", 0) or 0) <= 0]
        return goods[:2]

    def _r_scene_itemHandler_enterSecretShop(self, payload):
        goods = self._shop_goods() if self.purchases < 2 else []
        stalls = [{"stallId": 9 - index, "goodsId": row["id"]}
                  for index, row in enumerate(goods)]
        self._stall_goods = {str(9 - index): row for index, row in enumerate(goods)}
        return {"code": 200, "stallData": stalls, "spirit": self.spirit,
                "secretStallNum": 5, "vipSecretStallNum": 0}

    def _r_scene_itemHandler_secretShop(self, payload):
        row = getattr(self, "_stall_goods", {}).get(str(payload.get("stallId"))) or {}
        cost = int(row.get("consumeSpirit", 1000) or 1000)
        self.purchases += 1
        self.spirit = max(0, self.spirit - cost)
        return {"code": 200, "spirit": self.spirit, "gem": self.gem,
                "secretStallNum": 5 - self.purchases, "vipSecretStallNum": 0}

    def _r_scene_roleRankHandler_getAllTop1(self, payload):
        return {"code": 200, "data": {"1": {"uid": 200000002, "name": "榜一大哥"}}}

    def _r_scene_roleRankHandler_criticiseTop1Like(self, payload):
        self.love_sent = True
        return {"code": 200, "items": [{"id": 130000001, "count": 3}],
                "user": self.user, "curRecord": self.record}

    def _r_scene_playerSecondHandler_getWareHouseInfo(self, payload):
        return {"code": 200, "itemWareHouse": {
            "itemCount": 100,
            "items": [{"id": 120100001, "count": 30}, {"id": 120200001, "count": 12}]}}


class MockBackend:
    """演示入口：login 由 MockSession 处理。"""

    @staticmethod
    def create():
        return MockSession()
