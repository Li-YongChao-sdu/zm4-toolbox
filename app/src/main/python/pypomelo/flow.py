"""完整登录/进游戏编排(对应 AS 的两阶段连接)。

流程:
  1. (可选) 用 4399 cookie 换游戏 token: login4399.fetch_game_token()
  2. TLS 连 gate 服 -> 握手 -> request("gate.gateHandler.queryEntry", {uid})
     -> 返回 {host, port}
  3. 断开 gate, TLS 连场景服 host:port -> 握手
  4. request("connector.entryHandler.auth", {token, userAgent}) -> 进存档
  5. 之后 request/on 正常发日常任务、收推送

注意: PomeloClient 的回调都跑在【接收线程】里, 所以握手回调里只能"发出请求立刻返回",
不能在里面同步等待响应, 否则接收线程被堵死读不到回包(死锁)。
"""

import threading
import time

from .client import PomeloClient
from .login4399 import DEFAULT_UA


# 同进程内按账号共享，换存档/重建连接也不重置发送间隔。
_COPY_REQUEST_INTERVAL = 1.0
_COPY_REQUEST_NAMES = frozenset({
    'createSinglePlayerCopy', 'createPetOnlineCopy', 'bossDead',
    'finishDungeon', 'syncDropInfoNew', 'syncDropInfo1', 'quitCopy',
    'sweep', 'getDumpActRewards', 'getXianJinDungeonRewards',
    'getTeamHorseBossReward', 'getDungeonTreasure', 'getSpecialDrop',
})
_COPY_SEND_STATES = {}
_COPY_SEND_STATES_LOCK = threading.Lock()


def _copy_send_state(uid):
    with _COPY_SEND_STATES_LOCK:
        return _COPY_SEND_STATES.setdefault(str(uid), {
            'lock': threading.Lock(), 'last_sent': None,
        })


class GameLoginFlow:
    def __init__(self, uid, token, user_agent=DEFAULT_UA,
                 proto_cache_path=None):
        self.uid = uid
        self.token = token
        self.user_agent = user_agent
        self.proto_cache_path = proto_cache_path
        self.gate = None
        self.game = None
        self._copy_created_at = {}
        # 断线续跑：记住场景服地址、进入存档的 payload，掉线后自动重连并重试一次
        self.host = None
        self.port = None
        self._entry_payload = None
        self._scene_entered = False
        self._reconnecting = False
        self.on_reconnect = None
        self.on_log = None

    # 进游戏后(主线程)用的同步请求
    def _request_sync(self, client, route, data, timeout=15):
        done = threading.Event()
        box = {}

        def cb(body):
            box["body"] = body
            done.set()

        def fail():
            box["closed"] = True
            done.set()

        # 在实际发送位置限速，统一覆盖首次发送和上层/底层重试。
        if (route.startswith('scene.copyHandler.')
                and route.rsplit('.', 1)[-1] in _COPY_REQUEST_NAMES):
            state = _copy_send_state(self.uid)
            with state['lock']:
                if state['last_sent'] is not None:
                    while True:
                        remaining = _COPY_REQUEST_INTERVAL - (time.monotonic() - state['last_sent'])
                        if remaining <= 0:
                            break
                        time.sleep(remaining)
                try:
                    client.request(route, data, cb, on_closed=fail)
                finally:
                    # 即使发送抛异常也保留时间，避免下一次调用紧接着重发。
                    state['last_sent'] = time.monotonic()
        else:
            client.request(route, data, cb, on_closed=fail)
        if not done.wait(timeout):
            raise TimeoutError("等待 %s 响应超时" % route)
        if box.get("closed"):
            raise ConnectionError("连接已断开，%s 未完成" % route)
        return box["body"]

    # ---- 阶段1: gate 服 queryEntry ----
    def query_entry(self, gate_host, gate_port, timeout=15):
        self.gate = PomeloClient(proto_cache_path=self.proto_cache_path)
        done = threading.Event()
        entry = {}

        def on_query_resp(body):
            entry["resp"] = body
            done.set()

        def on_handshake(resp):
            # 接收线程里: 只发请求, 立即返回, 不等待
            self.gate.request(
                "gate.gateHandler.queryEntry", {"uid": self.uid}, on_query_resp)

        self.gate.connect(gate_host, gate_port, user={},
                          handshake_cb=on_handshake)
        if not done.wait(timeout + 5):
            raise TimeoutError("gate 握手/queryEntry 超时")
        body = entry["resp"]
        host, port = body["host"], body["port"]
        self.gate.disconnect()
        self.gate = None
        return host, port

    # ---- 阶段2: 场景服 auth ----
    def auth(self, host, port, timeout=15):
        self.host, self.port = host, port
        self.game = PomeloClient(proto_cache_path=self.proto_cache_path)
        done = threading.Event()
        result = {}

        def on_auth_resp(body):
            result["body"] = body
            done.set()

        def on_handshake(resp):
            self.game.request(
                "connector.entryHandler.auth",
                {"token": self.token, "userAgent": self.user_agent},
                on_auth_resp)

        self.game.connect(host, port, user={}, handshake_cb=on_handshake)
        if not done.wait(timeout + 5):
            raise TimeoutError("场景服握手/auth 超时")
        body = result["body"]
        if isinstance(body, dict) and body.get("code") == 50:
            raise RuntimeError("auth 被拒: %s" % body.get("error"))
        return body

    # ---- 一把连到底 ----
    def login(self, gate_host, gate_port, timeout=15):
        host, port = self.query_entry(gate_host, gate_port, timeout)
        return self.auth(host, port, timeout)

    # ---- 进游戏后发请求(主线程调用) ----
    def _emit(self, message, level="warn"):
        callback = getattr(self, "on_log", None)
        if callable(callback):
            try:
                callback(message, level)
            except Exception:
                pass

    def _reconnect(self):
        """连接断了以后重建场景服会话：重新 auth → 重进存档 → 重进场景。"""
        if self._reconnecting or not (self.host and self.port):
            return False
        self._reconnecting = True
        self._emit("[连接] 连接已断，正在重连游戏服…")
        try:
            try:
                if self.game:
                    self.game.disconnect()
            except Exception:
                pass
            try:
                auth = self.auth(self.host, self.port, timeout=10)
            except Exception as error:
                self._emit("[连接] 重连失败（%s），继续重试或停止" % error)
                return False
            if isinstance(auth, dict) and (auth.get("code") != 200 or auth.get("error")):
                return False
            if self._entry_payload is not None:
                self._request_sync(self.game, "connector.entryHandler.entry",
                                   self._entry_payload, 15)
            if self._scene_entered:
                self._request_sync(self.game, "scene.playerHandler.enterScene", None, 12)
            callback = getattr(self, "on_reconnect", None)
            if callable(callback):
                try:
                    callback()
                except Exception:
                    pass
            return True
        except Exception:
            return False
        finally:
            self._reconnecting = False

    def reconnect(self):
        """供上层在断线后重建会话（返回 True 表示已重连并重进存档/场景）。"""
        return self._reconnect()

    def request(self, route, data, timeout=15):
        if not self.game:
            raise RuntimeError("尚未登录进游戏")
        if route == 'connector.entryHandler.entry' and isinstance(data, dict):
            self._entry_payload = dict(data)
        elif route == 'scene.playerHandler.enterScene':
            self._scene_entered = True
        settle = route == 'scene.copyHandler.syncDropInfoNew' and isinstance(data, dict)
        if settle:
            created = self._copy_created_at.get(str(data.get('copyId')))
            if created is not None:
                wait = 1.25 - (time.monotonic() - created)
                if wait > 0:
                    time.sleep(wait)
        try:
            result = self._request_sync(self.game, route, data, timeout)
        except OSError as error:
            # 掉线（TLS EOF/超时/连接被关）→ 自动重连一次再补发；
            # 结算请求不重发，避免重复领取。
            if settle:
                self._emit("[连接] 结算请求失败（%s），不自动重发" % error)
                raise
            self._emit("[连接] %s 超时/断开（%s），重连后补发" % (route, error))
            if not self._reconnect():
                raise
            result = self._request_sync(self.game, route, data, timeout)
        if route == 'scene.copyHandler.createSinglePlayerCopy' and isinstance(result, dict):
            drops = result.get('drops') or {}
            if result.get('code') == 200 and not result.get('error') and drops.get('copyId'):
                self._copy_created_at[str(drops['copyId'])] = time.monotonic()
                if len(self._copy_created_at) > 64:
                    self._copy_created_at.pop(next(iter(self._copy_created_at)))
        if (settle and int(data.get('completed', 0) or 0) != 0
                and isinstance(result, dict) and result.get('code') == 500
                and str(result.get('error', '')).strip() == '通关数据异常'):
            from toolbox_audit import record
            record('settlement_retry', {'route': route, 'request': data, 'firstResponse': result})
            time.sleep(.25)
            result = self._request_sync(self.game, route, data, timeout)
            record('settlement_retry_result', {'route': route, 'response': result})
        return result

    def on(self, route, callback):
        if not self.game:
            raise RuntimeError("尚未登录进游戏")
        self.game.on(route, callback)

    def disconnect(self):
        if self.game:
            self.game.disconnect()
        if self.gate:
            self.gate.disconnect()
