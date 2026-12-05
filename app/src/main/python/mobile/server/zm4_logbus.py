# -*- coding: utf-8 -*-
"""日志总线：把运行日志推给所有手机端浏览器（SSE）。"""
import collections
import json
import queue
import threading
import time

LEVELS = ("info", "ok", "warn", "error", "step")


class LogBus:
    def __init__(self, history=500):
        self._subscribers = set()
        self._lock = threading.Lock()
        self._history = collections.deque(maxlen=history)

    # ---------------------------------------------------------------- subscribe
    def subscribe(self):
        channel = queue.Queue(maxsize=2000)
        with self._lock:
            self._subscribers.add(channel)
        return channel

    def unsubscribe(self, channel):
        with self._lock:
            self._subscribers.discard(channel)

    # -------------------------------------------------------------------- emit
    def emit(self, event):
        with self._lock:
            subscribers = list(self._subscribers)
        for channel in subscribers:
            try:
                channel.put_nowait(event)
            except queue.Full:
                # 手机端卡住时丢日志，绝不阻塞业务线程。
                pass

    def log(self, text, level="info"):
        event = {
            "type": "log",
            "level": level if level in LEVELS else "info",
            "text": str(text),
            "time": time.strftime("%H:%M:%S"),
        }
        with self._lock:
            self._history.append(event)
        self.emit(event)
        return event

    def state(self, state):
        self.emit({"type": "state", "state": state})

    def done(self, ok, summary=None, error=None):
        self.emit({"type": "done", "ok": bool(ok), "summary": summary, "error": error})

    def clear(self):
        with self._lock:
            self._history.clear()

    def history(self):
        with self._lock:
            return list(self._history)


def sse_pack(event):
    return ("data: " + json.dumps(event, ensure_ascii=False) + "\n\n").encode("utf-8")
