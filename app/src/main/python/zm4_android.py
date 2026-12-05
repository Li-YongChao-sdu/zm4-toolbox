# -*- coding: utf-8 -*-
"""Chaquopy 入口：在手机本机起一个 HTTP 服务，把手机版界面交给 WebView。

目录约定（sync_python.py 会生成）：
    <python>/zm4_client.py ...        仓库根目录模块
    <python>/pypomelo/                协议层
    <python>/output_cg1_.../          用到的配置表
    <python>/mobile/server/           手机版后端
    <python>/mobile/bridge/           桌面版界面桥（全部功能）
    <python>/mobile/web/              手机版界面
"""
import os
import sys
import threading

_SERVER = {"httpd": None, "port": 0}


def _count_files(path):
    try:
        return len(os.listdir(path))
    except OSError:
        return 0


def _ensure_configs(base, data_dir):
    """Chaquopy 各版本对非 .py 数据文件的解压行为不同：

    如果模块目录里缺配置表，就用 Kotlin 从 assets 解压出来的副本补齐，
    保证悬赏/日常任务这些依赖配置表的功能一定能读到数据。
    """
    target = os.path.join(base, "output_cg1_20260921_1_2")
    if _count_files(target) >= 200:
        return
    source = os.path.join(data_dir, "config_bundle", "output_cg1_20260921_1_2")
    if _count_files(source) < 200:
        return
    import shutil
    try:
        shutil.copytree(source, target, dirs_exist_ok=True)
    except Exception:
        pass


def start(data_dir):
    """启动本地服务并返回端口号。重复调用返回同一个端口。"""
    if _SERVER["httpd"] is not None:
        return _SERVER["port"]

    base = os.path.dirname(os.path.abspath(__file__))
    _ensure_configs(base, data_dir)
    server_dir = os.path.join(base, "mobile", "server")
    if server_dir not in sys.path:
        sys.path.insert(0, server_dir)

    # 让临时文件、缓存落到应用私有目录（Android 上其他目录通常不可写）
    os.environ.setdefault("ZM4_KEEP_SESSION", "1")
    os.environ.setdefault("HOME", data_dir)
    os.environ.setdefault("TMPDIR", data_dir)

    from zm4_server import Handler, MobileApp, MobileHTTPServer  # noqa: E402

    app = MobileApp(demo=False, data_dir=data_dir)
    Handler.app = app

    httpd = MobileHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, name="zm4-http", daemon=True).start()

    _SERVER["httpd"] = httpd
    _SERVER["port"] = httpd.server_address[1]
    return _SERVER["port"]
