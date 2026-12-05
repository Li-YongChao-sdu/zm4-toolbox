# -*- coding: utf-8 -*-
"""造梦西游4 工具箱 · 手机版后端。

只用标准库起一个本地 HTTP 服务：
  * 复用桌面版 pypomelo / zm4_client / 各业务模块，不重写游戏协议
  * 给手机端网页提供 JSON 接口 + SSE 实时日志
  * 内置演示模式，没有账号也能预览界面

默认只监听 127.0.0.1；要给局域网内的手机访问时用 --host 0.0.0.0，
此时会生成一个 PIN，手机端首次访问需要输入。
"""
import argparse
import errno
import ipaddress
import json
import mimetypes
import queue
import random
import socket
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BASE = Path(__file__).resolve().parent
WEB_DIR = BASE.parent / "web"
VERSION = "0.4.26-collab2"

sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE.parent / "bridge"))

from zm4_shim import install_tk_stub          # noqa: E402

TK_STUBBED = install_tk_stub()

import zm4_bridge                             # noqa: E402

# 全部功能要把桌面版界面整体建起来，导入业务模块前先装无显示 Tk
zm4_bridge.install_headless_tk()

import zm4_session                            # noqa: E402
import zm4_tasks                              # noqa: E402
from zm4_collaboration import Captcha, DailyPlan
from zm4_logbus import LogBus, sse_pack       # noqa: E402


# --------------------------------------------------------------------- 运行器
class Runner:
    """同一时间只跑一个任务（和桌面版一致，避免并发抢同一存档）。"""

    def __init__(self, app):
        self.app = app
        self._thread = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.name = None
        # 不能用 thread.is_alive()：结束时的状态是任务线程自己推的，
        # 那一刻线程还活着，界面会永远停在"正在执行"。用显式标志位。
        self._running = False

    @property
    def busy(self):
        # 兜底自愈：线程异常退出时标志位可能没落，避免界面永远"正在执行"
        if self._running and self._thread is not None and not self._thread.is_alive():
            self._running = False
            self.name = None
        return self._running

    def start(self, name, fn):
        with self._lock:
            if self.busy:
                raise RuntimeError("已有任务正在运行，请等待完成或先停止")
            self._stop.clear()
            self.name = name
            self._running = True
            self._thread = threading.Thread(target=self._wrap, args=(name, fn),
                                            name="zm4-job", daemon=True)
            self._thread.start()

    def stop(self):
        if self.busy:
            self._stop.set()
            self.app.bus.log("正在请求停止…", "warn")
            return True
        return False

    def _wrap(self, name, fn):
        app = self.app
        app.bus.log("▶ 开始：%s" % name, "step")
        ok, summary, error = True, None, None
        try:
            summary = fn(self._stop)
            if self._stop.is_set():
                raise zm4_tasks.StopRequested('已停止')
        except zm4_session.LoginCancelled:
            ok, error = False, "已取消"
            app.bus.log("已取消：%s" % name, "warn")
        except zm4_tasks.StopRequested:
            ok, error = False, "已停止"
            app.bus.log("已停止：%s" % name, "warn")
        except zm4_bridge.BridgeStopped:
            ok,error=False,'已停止'
            app.bus.log('已停止，旧业务线程已收尾；实际结果请核查日志','warn')
        except Exception as exc:                     # noqa: BLE001
            ok, error = False, str(exc)
            app.bus.log("✗ %s：%s" % (name, exc), "error")
            app.bus.emit({"type": "trace", "text": traceback.format_exc()})
        finally:
            # 先落标志位再推状态，前端收到的最后一个 state 才是 busy=false
            self.name = None
            self._running = False
            app.bus.done(ok, summary, error)
            app.bus.state(app.state())


class MobileApp:
    def __init__(self, demo=False, pin=None, data_dir=None):
        self.bus = LogBus()
        self.captcha=Captcha()
        self.daily_plan=DailyPlan(data_dir or (Path.cwd()/"mobile_data"))
        self.demo = bool(demo)
        self.pin = pin
        if demo:
            from zm4_mock import MockSession
            self.session = MockSession()
        else:
            self.session = zm4_session.MobileSession()
        self.runner = Runner(self)
        self.started_at = time.time()
        self.bridge = zm4_bridge.Bridge(
            lambda text, level="info": self.bus.log(text, level))
        if not self.demo:
            threading.Thread(target=self._warm_bridge, name="zm4-bridge-build",
                             daemon=True).start()

    def _warm_bridge(self):
        """后台把桌面版界面建好，手机第一次打开「全部功能」时就不用等。"""
        try:
            self.bridge.ensure()
            self.bus.state(self.state())
        except Exception as error:                       # noqa: BLE001
            self.bus.log("[全部功能] 加载失败：%s" % error, "error")
            self.bus.emit({"type": "trace", "text": traceback.format_exc()})

    # ------------------------------------------------------------------ 状态
    def state(self):
        payload = self.session.state()
        payload.update({
            "tasks": zm4_tasks.catalog(),
            "running": self.runner.name,
            "busy": self.runner.busy,
            "version": VERSION,
            "demo": self.demo,
            "captcha":self.captcha.public(),
            "tkStubbed": bool(TK_STUBBED),
            "fullReady": self.bridge.ready,
            "fullButtons": len(self.bridge._buttons) if self.bridge.ready else 0,
        })
        return payload

    # ------------------------------------------------------------------ 动作
    def login(self, data, stop):
        self.session.logout()
        self.bus.state(self.state())
        mode = (data.get("mode") or "cookie").lower()
        log = lambda text, level="info": self.bus.log(text, level)   # noqa: E731
        if mode == "cookie":
            cookie = (data.get("cookie") or "").strip()
            if not cookie:
                raise RuntimeError("请粘贴完整的 4399 Cookie")
            self.session.login_cookie(cookie, log, stop)
        else:
            username = (data.get("username") or "").strip()
            password = data.get("password") or ""
            cookie = (data.get("cookie") or "").strip()
            if not username or not password:
                raise RuntimeError("请输入账号和密码")
            self.session.login_password(username, password, cookie, log, stop, captcha_prompt=lambda v,load:self.captcha.prompt(v,load,stop))
        self.bus.state(self.state())
        return {"username": getattr(self.session.client, "username", "")}

    def select_slot(self, index):
        index = int(index)
        save = next((s for s in self.session.saves if s.get("index") == index), None)
        if save is None:
            raise RuntimeError("存档不存在，请重新登录")
        if save.get("unavailable") or save.get("empty"):
            raise RuntimeError("该存档不可用")
        self.session.slot = index
        self.session.player = {"name": save.get("name"), "level": save.get("level")}
        self.bus.log("[存档] 已切换到槽%s %s Lv.%s" % (
            index, save.get("name"), save.get("level")), "ok")
        self.bus.state(self.state())
        return {"slot": index}

    def probe_slot(self, index, stop):
        state = self.session.probe_slot(index, self.bus.log, stop)
        self.bus.state(self.state())
        return {"slot": state.get("slot")}

    def refresh_saves(self, stop):
        state = self.session.refresh_saves(self.bus.log, stop)
        self.bus.state(self.state())
        return {"saves": len(state.get("saves") or [])}

    def run_full(self, bid, stop):
        """执行桌面版某个按钮的真实回调。"""
        self.bridge.ensure()
        text = self.bridge.button_text(bid)
        if not text:
            raise RuntimeError("按钮不存在，请刷新全部功能列表")
        return self.bridge.run(bid, self.session, stop)

    def run_plan(self,steps,stop):
        if not steps:raise RuntimeError('请先保存方案')
        if self.session.slot is None:raise RuntimeError('请先选择可用存档')
        bound=(getattr(self.session.client,'uid',None),self.session.slot)
        results=[]
        for step in steps:
            if stop.is_set():raise zm4_tasks.StopRequested('已停止')
            if bound!=(getattr(self.session.client,'uid',None),self.session.slot):raise RuntimeError('账号或存档已变化，方案停止')
            self.bus.log('方案：'+zm4_tasks.find(step['id']).name,'step')
            result=self.run(step,stop)
            results.append({'id':step['id'],'result':result})
            if isinstance(result,dict) and result.get('failed'):raise RuntimeError('本项有失败结果，后续停止')
        return {'steps':results,'status':'submitted','verified':False}

    def run(self, data, stop):
        key = data.get("id")
        params = data.get("params") or {}
        task = zm4_tasks.find(key)
        if not self.session.logged_in:
            raise RuntimeError("请先登录账号")
        ctx = zm4_tasks.Context(self.session, self.bus, params, stop)
        ctx.on_state = lambda: self.bus.state(self.state())
        flow = None
        try:
            flow, entry, scene = self.session.connect(self.session.slot, ctx.log, stop)
            ctx.flow, ctx.entry, ctx.scene = flow, entry, scene
            self.bus.state(self.state())
            result = task.fn(ctx)
            # 任务常会消耗点券/灵魂，收尾再拉一次快照，界面上的数值才是最新的
            try:
                ctx.refresh_scene()
            except Exception:
                pass
            return result if result is not None else ctx.result
        finally:
            if flow is not None:
                try:
                    flow.disconnect()
                except Exception:
                    pass
                self.bus.log("[连接] 已断开", "info")
            self.bus.state(self.state())


# --------------------------------------------------------------------- HTTP
class MobileHTTPServer(ThreadingHTTPServer):
    """Windows 的 SO_REUSEADDR 允许两个进程抢同一端口，这里关掉，
    端口冲突时才能正确报错并自动换到下一个端口。"""

    daemon_threads = True
    allow_reuse_address = False

    def process_request_thread(self, request, client_address):
        # SSE 长连接会让请求线程常驻；打个标记，桥判断"是否还在干活"时排除掉
        threading.current_thread().name = "zm4-http"
        return super().process_request_thread(request, client_address)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    server_version = "ZM4Mobile/" + VERSION
    app = None          # type: MobileApp

    # 只保留错误日志，避免刷屏
    def log_message(self, fmt, *args):      # noqa: A003
        return

    # ---------------------------------------------------------------- helpers
    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise RuntimeError("请求体不是合法 JSON")

    def _authorized(self, query):
        if not self.app.pin:
            return True
        # 本机（电脑自己开浏览器）不需要 PIN，只有局域网里的手机要输入
        if self.client_address[0] in ("127.0.0.1", "::1"):
            return True
        sent = self.headers.get("X-ZM4-PIN") or (query.get("pin") or [""])[0]
        return sent == self.app.pin

    # ---------------------------------------------------------------- routing
    def do_GET(self):                                       # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        try:
            if path.startswith("/api/"):
                if not self._authorized(query):
                    return self._json({"ok": False, "error": "PIN 不正确"}, 401)
                if path == "/api/daily":
                    return self._json({'ok':True,'steps':self.app.daily_plan.load({t.key for t in zm4_tasks.TASKS})})
                if path == "/api/state":
                    return self._json({"ok": True, "state": self.app.state()})
                if path == "/api/full/catalog":
                    if self.app.demo:
                        return self._json({"ok": True, "groups": [], "demo": True})
                    self.app.bridge.ensure()
                    self.app.bridge.sync_session(self.app.session)
                    return self._json({"ok": True,
                                       "groups": self.app.bridge.refresh_values(),
                                       "buttons": len(self.app.bridge._buttons)})
                if path == "/api/events":
                    return self._events()
                return self._json({"ok": False, "error": "未知接口"}, 404)
            return self._static(path)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as exc:                            # noqa: BLE001
            return self._json({"ok": False, "error": str(exc)}, 500)

    def do_POST(self):                                      # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if not path.startswith("/api/"):
            return self._json({"ok": False, "error": "未知接口"}, 404)
        if not self._authorized(query):
            return self._json({"ok": False, "error": "PIN 不正确"}, 401)
        try:
            data = self._read_json()
        except (RuntimeError, ValueError) as exc:
            return self._json({"ok": False, "error": str(exc)}, 400)

        app = self.app

        def drop_pool():
            # 登录 / 切档 / 精选任务都要新建会话；先断开「保持在线」的复用连接，
            # 否则同一账号两条会话会互相顶掉。
            bridge = getattr(app, "bridge", None)
            if bridge is not None:
                try:
                    bridge.close_pooled_session()
                except Exception:
                    pass

        try:
            if path == "/api/captcha":
                accepted=app.captcha.answer(data.get('id'),data.get('answer'))
                return self._json({'ok':accepted,'error':None if accepted else '验证码已失效'},200 if accepted else 409)
            if path in ('/api/daily/save','/api/daily/run'):
                if app.runner.busy:return self._json({'ok':False,'error':'任务运行中'},409)
                allowed={t.key for t in zm4_tasks.TASKS}
                if path.endswith('/save'):
                    return self._json({'ok':True,'steps':app.daily_plan.save(data.get('steps'),allowed)})
                if not app.session.logged_in:raise RuntimeError('请先登录')
                steps=app.daily_plan.load(allowed)
                if not steps:raise ValueError('请先选择日常任务并保存方案')
                drop_pool()
                app.runner.start('我的日常',lambda stop:app.run_plan(steps,stop))
                app.bus.state(app.state())
                return self._json({'ok':True})
            if path == "/api/login":
                if app.runner.busy:
                    return self._json({"ok": False, "error": "正在运行其它任务"}, 409)
                drop_pool()
                app.runner.start("登录账号", lambda stop: app.login(data, stop))
                return self._json({"ok": True})
            if path == "/api/logout":
                if app.runner.busy:
                    return self._json({"ok": False, "error": "任务运行中不能退出"}, 409)
                drop_pool()
                app.session.logout()
                app.bus.log("[登录] 已退出当前账号", "warn")
                app.bus.state(app.state())
                return self._json({"ok": True, "state": app.state()})
            if path == "/api/slot":
                if app.runner.busy:return self._json({'ok':False,'error':'任务运行中不能切档'},409)
                drop_pool()
                return self._json({"ok": True, "state": app.state(),
                                   **(app.select_slot(data.get("index")))})
            if path == "/api/run":
                if not app.session.logged_in:
                    return self._json({"ok": False, "error": "请先登录账号"}, 400)
                if app.runner.busy:
                    return self._json({"ok": False, "error": "已有任务在运行"}, 409)
                key = data.get("id")
                if not key:
                    return self._json({"ok": False, "error": "缺少任务 id"}, 400)
                drop_pool()
                task = zm4_tasks.find(key)
                app.runner.start(task.name, lambda stop: app.run(data, stop))
                app.bus.state(app.state())
                return self._json({"ok": True})
            if path == "/api/full/run":
                if app.demo:
                    return self._json({"ok": False,
                                       "error": "演示模式不支持全部功能，请用正式模式启动"}, 400)
                if app.runner.busy:
                    return self._json({"ok": False, "error": "已有任务在运行"}, 409)
                bid = data.get("id")
                if not bid:
                    return self._json({"ok": False, "error": "缺少按钮 id"}, 400)
                app.bridge.ensure()
                text = app.bridge.button_text(bid) or "全部功能"
                app.runner.start("全部功能 · " + text,
                                 lambda stop, item=bid: app.run_full(item, stop))
                app.bus.state(app.state())
                return self._json({"ok": True, "button": text})
            if path == "/api/full/set":
                if app.runner.busy:
                    return self._json({'ok':False,'error':'任务运行中不能修改参数'},409)
                if app.demo:
                    return self._json({"ok": False,
                                       "error": "演示模式不支持全部功能"}, 400)
                app.bridge.ensure()
                app.bridge.set_control(data.get("id"), data.get("value"))
                return self._json({"ok": True})
            if path == "/api/saves/probe":
                if app.demo:
                    return self._json({"ok": False, "error": "演示模式不能读存档"}, 400)
                if not app.session.logged_in:
                    return self._json({"ok": False, "error": "请先登录账号"}, 400)
                if app.runner.busy:
                    return self._json({"ok": False, "error": "已有任务在运行"}, 409)
                index = data.get("index")
                try:
                    index = int(index)
                except (TypeError, ValueError):
                    return self._json({"ok": False, "error": "槽位必须是 0-7"}, 400)
                drop_pool()
                app.runner.start("读取存档槽%s" % index,
                                 lambda stop: app.probe_slot(index, stop))
                app.bus.state(app.state())
                return self._json({"ok": True, "index": index})
            if path == "/api/saves/refresh":
                if app.demo:
                    return self._json({"ok": False, "error": "演示模式不能读存档"}, 400)
                if not app.session.logged_in:
                    return self._json({"ok": False, "error": "请先登录账号"}, 400)
                if app.runner.busy:
                    return self._json({"ok": False, "error": "已有任务在运行"}, 409)
                drop_pool()
                app.runner.start("重新读取存档", lambda stop: app.refresh_saves(stop))
                app.bus.state(app.state())
                return self._json({"ok": True})
            if path == "/api/stop":
                stopped = app.runner.stop()
                if not stopped:
                    drop_pool()
                return self._json({"ok": True, "stopped": stopped})
            if path == "/api/logs/clear":
                app.bus.clear()
                app.bus.emit({"type": "clear"})
                return self._json({"ok": True})
            return self._json({"ok": False, "error": "未知接口"}, 404)
        except KeyError as exc:
            return self._json({"ok": False, "error": str(exc)}, 404)
        except (RuntimeError, ValueError) as exc:
            return self._json({"ok": False, "error": str(exc)}, 400)
        except Exception as exc:                            # noqa: BLE001
            return self._json({"ok": False, "error": str(exc)}, 500)

    # ------------------------------------------------------------------- SSE
    def _events(self):
        app = self.app
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        channel = app.bus.subscribe()
        try:
            self.wfile.write(sse_pack({"type": "hello", "version": VERSION,
                                       "demo": app.demo}))
            for event in app.bus.history():
                self.wfile.write(sse_pack(event))
            self.wfile.write(sse_pack({"type": "state", "state": app.state()}))
            self.wfile.flush()
            while True:
                try:
                    event = channel.get(timeout=10)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    continue
                self.wfile.write(sse_pack(event))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            app.bus.unsubscribe(channel)

    # ---------------------------------------------------------------- 静态文件
    def _static(self, path):
        if path in ("/", ""):
            path = "/index.html"
        target = (WEB_DIR / path.lstrip("/")).resolve()
        try:
            target.relative_to(WEB_DIR.resolve())
        except ValueError:
            return self._json({"ok": False, "error": "路径不合法"}, 403)
        if not target.is_file():
            return self._json({"ok": False, "error": "文件不存在"}, 404)
        mime = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if target.suffix == ".webmanifest":
            mime = "application/manifest+json"
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime + ("; charset=utf-8"
                                                 if mime.startswith("text/") or
                                                 mime in ("application/javascript",
                                                          "application/json") else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)


# --------------------------------------------------------------------- 启动
def lan_address():
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        address = probe.getsockname()[0]
        probe.close()
        return address
    except OSError:
        return "127.0.0.1"


def is_loopback(host):
    if host in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="造梦西游4 工具箱 · 手机版后端")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，手机访问用 0.0.0.0")
    parser.add_argument("--port", type=int, default=8765, help="监听端口")
    parser.add_argument("--demo", action="store_true", help="演示模式：不连游戏，用假数据跑界面")
    parser.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    parser.add_argument("--pin", default="", help="强制访问 PIN（局域网访问会自动生成）")
    return parser.parse_args(argv)


def probe_existing(port, timeout=1.5):
    """端口上是不是已经有一个我们自己的服务？返回它的状态。"""
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/state" % port,
                                    timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception:
        return None
    state = data.get("state") if isinstance(data, dict) else None
    return state if isinstance(state, dict) else None


def bind_server(host, port):
    """端口被占用时自动往后找，避免"启动不了"只因为 8765 被别的程序占了。"""
    last_error = None
    for candidate in range(port, port + 10):
        try:
            httpd = MobileHTTPServer((host, candidate), Handler)
            return httpd, candidate
        except OSError as exc:
            last_error = exc
            if exc.errno not in (errno.EADDRINUSE, 10048):
                raise
    raise last_error


def main(argv=None):
    args = parse_args(argv)

    # 关键：如果这个端口上已经跑着服务，先看模式对不对，绝不静默开第二个。
    existing = probe_existing(args.port)
    if existing is not None:
        running_demo = bool(existing.get("demo"))
        want_demo = bool(args.demo)
        running_text = "演示模式" if running_demo else "正式模式"
        want_text = "演示模式" if want_demo else "正式模式"
        running_version = str(existing.get("version") or "")

        if running_version and running_version != VERSION:
            print("!" * 62, flush=True)
            print(" 端口 %d 上还在运行【旧版本 v%s】的服务，" % (args.port, running_version), flush=True)
            print(" 本次启动的是 v%s。" % VERSION, flush=True)
            print("", flush=True)
            print(" 请先关掉那个黑窗口（或结束残留的 python 进程），", flush=True)
            print(" 再重新双击本脚本，否则你用的还是旧代码。", flush=True)
            print("!" * 62, flush=True)
            return

        if running_demo != want_demo:
            print("!" * 62, flush=True)
            print(" 端口 %d 上已经有一个【%s】服务在运行，" % (args.port, running_text), flush=True)
            print(" 和你这次启动的【%s】不一致。" % want_text, flush=True)
            print("", flush=True)
            print(" 请先关掉那个黑窗口（或结束残留的 python 进程），", flush=True)
            print(" 再重新双击本脚本。", flush=True)
            print(" 浏览器里的旧标签页也要关掉，它连的还是旧服务。", flush=True)
            print("!" * 62, flush=True)
            return
        print(" 服务已经在运行（%s），无需再开一个：" % running_text, flush=True)
        print(" http://127.0.0.1:%d/" % args.port, flush=True)
        if args.open:
            webbrowser.open("http://127.0.0.1:%d/" % args.port)
        return

    pin = (args.pin or "").strip()
    if not is_loopback(args.host) and not pin:
        pin = "%04d" % random.randint(0, 9999)
    app = MobileApp(demo=args.demo, pin=pin or None)
    Handler.app = app
    httpd, port = bind_server(args.host, args.port)
    if port != args.port:
        print("端口 %d 被占用，改用 %d" % (args.port, port), flush=True)

    local = "http://127.0.0.1:%d/" % port

    def say(text=""):
        print(text, flush=True)

    say("=" * 52)
    say(" 造梦西游4 工具箱 · 手机版  v%s" % VERSION)
    say(" 模式：%s" % ("演示（不连游戏）" if args.demo else "正式（需 4399 账号）"))
    if args.demo:
        say(" ⚠ 演示模式：不会连接游戏，只能看界面。")
        say("   要登录真实账号，请关闭本窗口，双击「启动手机版.cmd」。")
    say(" 本机：%s" % local)
    if not is_loopback(args.host):
        say(" 手机：http://%s:%d/" % (lan_address(), port))
        if pin:
            say(" 访问 PIN：%s" % pin)
    say(" 关闭此窗口即停止服务")
    say("=" * 52)

    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(local)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
