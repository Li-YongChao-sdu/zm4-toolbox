# -*- coding: utf-8 -*-
"""手机版会话层：登录 4399 账号、读取存档、连接游戏服并进入存档。

这里不重新实现协议，全部复用桌面版已经验证过的 pypomelo / zm4_client / zm4_version。
连接参数与 zm4_toolbox.ToolBoxApp._connect_and_enter 保持一致：
    取 token -> gate 服 queryEntry -> 场景服 auth -> entry 进存档 -> enterScene
"""
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent          # mobile/server
ROOT = BASE.parents[1]                          # 仓库根目录
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pypomelo.flow import GameLoginFlow                       # noqa: E402
from pypomelo.login4399 import fetch_game_token               # noqa: E402
from zm4_client import ZM4Client, ZM4_GAME_ID, ZM4_GATE_IPS, ZM4_PORT  # noqa: E402
from zm4_version import (                                     # noqa: E402
    EmptySaveSlot, enter_record, get_client_version, save_summary,
)


class LoginCancelled(RuntimeError):
    pass


class GateUnreachable(RuntimeError):
    """gate 服连续不可达：直接终止登录，不要逐个槽位熬下去。"""


# 存档里可能存在的"角色名"字段（不同版本字段名不一样，按优先级找）
NAME_KEYS = ("name", "nickName", "nickname", "roleName", "playerName", "roleNick")


def prefer_player_name(player, fallback):
    """优先显示角色昵称；没有昵称就用职业名。"""
    if not isinstance(player, dict):
        return fallback
    profession = player.get("kindName")
    for key in NAME_KEYS:
        value = player.get(key)
        if isinstance(value, str) and value.strip() and value.strip() != profession:
            return value.strip()
    return fallback


def player_summary(entry, scene):
    """从进存档回包里提取手机端要展示的角色信息。"""
    record = (entry or {}).get("record") or {}
    p1 = record.get("p1") or {}
    cur = (scene or {}).get("curRecord") or {}
    user = (scene or {}).get("user") or {}
    return {
        "name": prefer_player_name(p1, p1.get("kindName") or "未知"),
        "profession": p1.get("kindName"),
        "level": p1.get("level"),
        "uid": user.get("uid") or cur.get("uid"),
        "gem": user.get("gem"),
        "spirit": cur.get("spirit"),
        "vip": user.get("vipLevel", 0),
        "serverTime": (scene or {}).get("serverTime") or cur.get("time"),
    }


class MobileSession:
    def __init__(self):
        self.client = None
        self.saves = []
        self.slot = None
        self.player = {}
        self.last_login_at = 0.0
        self._gate_cache = None
        self._shared_flow = None
        self._shared_fp = None
        self._reuse_ok = True
        self._open_count = 0

    # ------------------------------------------------------------------ 状态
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
            "mode": "live",
        }

    def logout(self):
        self._close_shared()
        self.client = None
        self.saves = []
        self.slot = None
        self.player = {}

    # ------------------------------------------------------------------ 登录
    def login_cookie(self, cookie_text, log, stop=None):
        log("[登录] 正在用 Cookie 换取游戏 token…", "step")
        client = ZM4Client.from_cookie_string(cookie_text, record_index=0)
        return self._finish_login(client, log, stop)

    def login_password(self, username, password, cookie_text, log, stop=None, captcha_prompt=None):
        log("[登录] 正在用账号密码登录 4399…", "step")
        try:
            from ptlogin_login import login_by_password
            result=login_by_password(username,password,verbose=False,captcha_prompt=captcha_prompt)
            if not result.get('ok'):
                if result.get('status')=='cancelled':raise LoginCancelled('已取消验证码登录')
                raise RuntimeError(result.get('error','登录未成功'))
            client=ZM4Client(uid=str(result['uid']),username=username,cookies=result['cookies'],record_index=0)
        except LoginCancelled:
            raise
        except Exception as error:
            if captcha_prompt is not None:
                raise
            if "验证码" not in str(error) or not cookie_text:
                raise
            fallback = ZM4Client.from_cookie_string(cookie_text, record_index=0)
            if fallback.username != username:
                raise RuntimeError(
                    "账号密码登录需要验证码；备用 Cookie 与输入账号不一致，请粘贴同一账号的 Cookie") from None
            log("[登录] 账号密码触发验证码，改用同一账号的备用 Cookie", "warn")
            client = fallback
        return self._finish_login(client, log, stop)

    def _finish_login(self, client, log, stop=None):
        log("[登录] 账号 %s，正在读取存档（0-7）…" % client.username, "step")
        # 先记住登录态：即使存档扫描失败/为空，也能在账号页手动读某个槽位
        self.client = client
        self.last_login_at = time.time()
        try:
            saves = self.list_saves(client, log, stop=stop)
        except Exception:
            self.saves = []
            raise
        finally:
            self._close_shared()
        available = [s for s in saves if not s.get("unavailable") and not s.get("empty")]
        self.saves = saves
        if available:
            self.slot = available[0]["index"]
            self.player = {
                "name": available[0].get("name"),
                "level": available[0].get("level"),
            }
            log("[登录] 成功：%s，共 %d 个可用存档（已选槽%s）" % (
                client.username, len(available), self.slot), "ok")
        else:
            self.slot = None
            self.player = {}
            log("[登录] 账号已登录，但没有读到可用存档：可以在账号页手动读取指定槽位", "warn")
        return self.state()

    # ------------------------------------------------------- 手动读槽 / 重扫
    def probe_slot(self, index, log, stop=None):
        """只读一个槽位：扫描结果不对时的兜底。"""
        if not self.client:
            raise RuntimeError("请先登录 4399 账号")
        try:
            index = int(index)
        except (TypeError, ValueError):
            raise RuntimeError("槽位必须是 0-7 的数字")
        if not 0 <= index <= 7:
            raise RuntimeError("槽位必须是 0-7")
        log("[存档] 单独读取槽%s…" % index, "step")
        try:
            saves = self.list_saves(self.client, log, slots=[index], stop=stop)
        finally:
            self._close_shared()
        summary = saves[0] if saves else {}
        if summary.get("unavailable"):
            raise RuntimeError("槽%s 读取失败，原因见上面的日志" % index)
        if summary.get("empty"):
            raise RuntimeError("槽%s 没有创建存档" % index)
        merged = {s.get("index"): s for s in self.saves}
        merged[index] = summary
        self.saves = [merged[key] for key in sorted(merged)]
        self.slot = index
        self.player = {"name": summary.get("name"), "level": summary.get("level")}
        log("[存档] 已选择槽%s：%s Lv.%s" % (
            index, summary.get("name"), summary.get("level")), "ok")
        return self.state()

    def refresh_saves(self, log, stop=None):
        """重新扫描 0-7，已选槽位失效时自动落到第一个可用存档。"""
        if not self.client:
            raise RuntimeError("请先登录 4399 账号")
        self._reuse_ok = True
        try:
            saves = self.list_saves(self.client, log, stop=stop)
        finally:
            self._close_shared()
        self.saves = saves
        available = [s for s in saves if not s.get("unavailable") and not s.get("empty")]
        valid = {s["index"] for s in available}
        if self.slot not in valid:
            self.slot = available[0]["index"] if available else None
        if self.slot is not None:
            current = next((s for s in available if s["index"] == self.slot), None)
            if current:
                self.player = {"name": current.get("name"),
                               "level": current.get("level")}
        return self.state()

    # ------------------------------------------------------------- 读取存档
    def list_saves(self, client, log, slots=None, stop=None, debug=True):
        """读取 0-7 号槽位；单个槽位失败会自动重试一次（手机网络容易抖）。"""
        slots = list(range(8)) if slots is None else list(slots)
        log("[登录] 客户端协议版本：%s" % get_client_version(), "info")
        log("[登录] 开始读取 %d 个槽位…" % len(slots), "info")

        saves, fingerprints, failures = [], {}, []
        self._open_count = 0
        pending = list(slots)
        for attempt in (1, 2, 3):
            retry = []
            gate_failures = 0
            for index in pending:
                if stop is not None and stop.is_set():
                    raise LoginCancelled("已取消登录")
                started = time.time()
                try:
                    summary = self._probe_slot(client, index, log, debug, fingerprints)
                    gate_failures = 0
                    log("[存档] 槽%s 用时 %.1fs" % (index, time.time() - started), "info")
                except GateUnreachable:
                    gate_failures += 1
                    if gate_failures >= 3:
                        raise
                    retry.append(index)
                    time.sleep(0.8)
                    continue
                except EmptySaveSlot:
                    summary = {"index": index, "name": "空存档", "level": "-", "empty": True}
                    log("[存档] 槽%s：没有创建该存档" % index, "warn")
                except Exception as error:                      # noqa: BLE001
                    message = str(error)
                    if "版本不匹配" in message:
                        raise
                    if attempt < 3:
                        log("[存档] 槽%s 读取失败（%s），稍后重试（第%d次）"
                            % (index, message, attempt), "warn")
                        retry.append(index)
                        time.sleep(0.6 * attempt)
                        continue
                    failures.append("槽%s：%s" % (index, message))
                    log("[存档] 槽%s 读取失败：%s" % (index, message), "warn")
                    summary = {"index": index, "name": "读取失败", "level": "-",
                               "unavailable": True}
                saves.append(summary)
                time.sleep(0.15 if self._shared_flow is not None else 0.6)
            pending = retry
            if not pending:
                break
            log("[存档] %d 个槽位没读出来，稍后重试…" % len(pending), "warn")
            time.sleep(0.8 * attempt)

        self._close_shared()
        log("[登录] 读取完成：建立游戏连接 %d 次%s"
            % (self._open_count, "（同连接切槽生效）" if self._reuse_ok and self._open_count <= 2 else ""),
            "info")
        saves.sort(key=lambda item: item.get("index", 99))
        if saves and not any(not s.get("unavailable") for s in saves) and failures:
            raise RuntimeError("存档全部读取失败：" + "；".join(failures[:3]))
        return saves

    def _resolve_gate(self, flow, force=False):
        """探测 gate 服并缓存 5 分钟：读 8 个槽位只扫一次，手机端省一半时间。"""
        now = time.time()
        cache = getattr(self, "_gate_cache", None)
        if not force and cache and now - cache[0] < 300:
            return cache[1], cache[2]
        host = port = None
        for ip in ZM4_GATE_IPS:
            try:
                host, port = flow.query_entry(ip, ZM4_PORT, timeout=6)
                break
            except Exception:
                continue
        self._gate_cache = (now, host, port) if host else None
        return host, port

    def _open_flow(self, client, log):
        """token + gate + auth，返回已认证连接（不进入存档）。"""
        self._open_count = getattr(self, "_open_count", 0) + 1
        token = fetch_game_token(client.uid, client.username, client.cookies,
                                 game_id=ZM4_GAME_ID)
        flow = GameLoginFlow(client.uid, token)
        try:
            host, port = self._resolve_gate(flow)
            if not host:
                raise GateUnreachable("所有 gate 连接失败")
            auth = flow.auth(host, port, timeout=12)
            if auth.get("code") != 200 or auth.get("error"):
                host, port = self._resolve_gate(flow, force=True)
                if not host:
                    raise GateUnreachable("所有 gate 连接失败")
                auth = flow.auth(host, port, timeout=12)
                if auth.get("code") != 200 or auth.get("error"):
                    raise RuntimeError("游戏认证失败：%s" % auth.get("error", auth.get("code")))
            return flow
        except Exception:
            try:
                flow.disconnect()
            except Exception:
                pass
            raise

    def _summarize(self, entry, index, log, debug):
        """entry 回包 -> 存档摘要 + 指纹。"""
        try:
            summary = save_summary(entry, index)
        except Exception:
            record = entry.get("record") if isinstance(entry, dict) else None
            log("[诊断] 槽%s 回包：code=%s error=%s record字段=%s" % (
                index,
                entry.get("code") if isinstance(entry, dict) else "?",
                entry.get("error") if isinstance(entry, dict) else "?",
                list(record)[:8] if isinstance(record, dict) else type(record).__name__),
                "warn")
            raise

        record = entry.get("record") or {}
        p1 = record.get("p1") or record.get("p2") or {}
        summary = dict(summary)
        summary["profession"] = p1.get("kindName")
        summary["name"] = prefer_player_name(p1, summary.get("name"))
        if debug:
            log("[诊断] 槽%s 记录字段=%s 角色字段=%s" % (
                index, list(record)[:12], list(p1)[:12]), "info")

        fingerprint = (summary.get("name"), summary.get("level"),
                       record.get("uid"), record.get("createTime"),
                       p1.get("createTime"), record.get("experience"))
        return summary, fingerprint

    def _close_shared(self):
        flow = getattr(self, "_shared_flow", None)
        self._shared_flow = None
        self._shared_fp = None
        if flow is not None:
            try:
                flow.disconnect()
            except Exception:
                pass

    def _probe_slot(self, client, index, log, debug, fingerprints):
        """读一个槽位：优先复用已认证连接直接切槽，切不过去再重连。

        8 个槽位如果每次都重新 token+gate+auth，手机网络上很容易 auth 超时；
        同连接能切槽时整个登录只需要认证一次。
        """
        last_error = None
        for attempt in (1, 2):
            reused = self._shared_flow is not None and self._reuse_ok
            flow = self._shared_flow
            if not reused:
                self._close_shared()
                flow = self._open_flow(client, log)
            try:
                if reused:
                    time.sleep(0.15)
                entry = enter_record(flow, index, client.user_agent, timeout=15)
                summary, fingerprint = self._summarize(entry, index, log, debug)
                if reused and fingerprint == self._shared_fp:
                    # 服务器没把连接切到新槽位：关掉复用，退回一次重连
                    self._reuse_ok = False
                    raise RuntimeError("同一连接切换存档未生效")
                self._shared_flow = flow
                self._shared_fp = fingerprint
                if fingerprint in fingerprints:
                    log("[诊断] 槽%s 与槽%s 返回了同一份存档（%s Lv.%s）" % (
                        index, fingerprints[fingerprint],
                        summary.get("name"), summary.get("level")), "warn")
                fingerprints[fingerprint] = index
                log("[存档] 槽%s：%s Lv.%s" % (index, summary.get("name"), summary.get("level")),
                    "ok")
                return summary
            except EmptySaveSlot:
                # 服务器明确说这个槽没建存档：连接没问题，直接上报
                raise
            except Exception as error:
                last_error = error
                try:
                    flow.disconnect()
                except Exception:
                    pass
                self._shared_flow = None
                self._shared_fp = None
                if reused:
                    # 同连接切槽不被支持（服务端直接断开）：关掉复用，换新连接重读
                    self._reuse_ok = False
                    log("[存档] 同连接切槽失败（%s），改为逐槽重连" % error, "info")
                elif attempt == 2:
                    raise
                else:
                    log("[存档] 槽%s 读取失败（%s），重试" % (index, error), "warn")
                time.sleep(0.5)
        raise last_error

    # ------------------------------------------------------------- 连接游戏
    def connect(self, slot=None, log=None, stop=None):
        if not self.client:
            raise RuntimeError("请先登录 4399 账号")
        slot = self.slot if slot is None else int(slot)
        if stop is not None and stop.is_set():
            raise LoginCancelled("已取消")
        say = log or (lambda *a, **k: None)
        say("[连接] 正在进入存档 %s…" % slot, "step")
        token = fetch_game_token(self.client.uid, self.client.username,
                                 self.client.cookies, game_id=ZM4_GAME_ID)
        flow = GameLoginFlow(self.client.uid, token)
        try:
            host = port = None
            for ip in ZM4_GATE_IPS:
                try:
                    host, port = flow.query_entry(ip, ZM4_PORT, timeout=10)
                    break
                except Exception:
                    continue
            if not host:
                raise RuntimeError("所有 gate 服连接失败")
            auth = flow.auth(host, port, timeout=15)
            if auth.get("code") != 200 or auth.get("error"):
                raise RuntimeError("游戏认证失败：%s" % auth.get("error", auth.get("code")))
            entry = enter_record(flow, slot, self.client.user_agent)
            scene = flow.request("scene.playerHandler.enterScene", None)
            if (not isinstance(scene, dict) or scene.get("code") != 200
                    or scene.get("error") or not scene.get("curRecord")):
                raise RuntimeError("进入场景失败：%s" % (
                    scene.get("error", scene.get("code")) if isinstance(scene, dict) else scene))
            self.player = player_summary(entry, scene)
            say("[连接] 已进入游戏：%s Lv.%s" % (self.player.get("name"),
                                                self.player.get("level")), "ok")
            return flow, entry, scene
        except Exception:
            flow.disconnect()
            raise
