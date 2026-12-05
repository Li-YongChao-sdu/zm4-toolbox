# -*- coding: utf-8 -*-
"""平台兼容垫片。

桌面版的大量业务模块在文件头 import tkinter（它们同时承载界面与业务逻辑）。
安卓（Chaquopy）没有 tkinter，直接 import 会失败。这里在缺少 tkinter 时注入
一个空壳模块：只要不真正创建控件，业务函数就能照常运行。
"""
import sys
import types

_STUB_NAMES = (
    "tkinter",
    "tkinter.ttk",
    "tkinter.messagebox",
    "tkinter.filedialog",
    "tkinter.scrolledtext",
    "tkinter.simpledialog",
    "tkinter.font",
    "tkinter.constants",
)


class _DummyModule(types.ModuleType):
    """任意属性都能取到一个新的空壳模块，调用它同样返回空壳。"""

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        child = _DummyModule(self.__name__ + "." + name)
        setattr(self, name, child)
        return child

    def __call__(self, *args, **kwargs):
        return _DummyModule(self.__name__ + "()")

    def __iter__(self):
        return iter(())

    def __bool__(self):
        return True


def has_tkinter():
    try:
        import tkinter  # noqa: F401
        return True
    except Exception:
        return False


def install_tk_stub():
    """没有 tkinter 时装上空壳；返回是否安装了垫片。"""
    if has_tkinter():
        return False
    for name in _STUB_NAMES:
        sys.modules[name] = _DummyModule(name)
    tk = sys.modules["tkinter"]
    for name in _STUB_NAMES[1:]:
        setattr(tk, name.rsplit(".", 1)[1], sys.modules[name])
    return True
