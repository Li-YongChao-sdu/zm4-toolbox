# -*- coding: utf-8 -*-
"""全部功能桥：用无显示 Tk 垫片把桌面版界面完整建起来，再直接调用它自己的回调。

这样手机端拿到的是桌面版**真实的功能**（20 个页签、292 个按钮、全部参数控件），
不需要把 6 万行界面逻辑重写一遍；桌面版以后加了功能，手机端自动跟着有。
"""
import os
import re
import sys
import threading
import time
import traceback
import types
from pathlib import Path

BASE = Path(__file__).resolve().parent          # mobile/bridge
ROOT = BASE.parents[1]                          # 仓库根目录
for path in (str(ROOT), str(BASE)):
    if path not in sys.path:
        sys.path.insert(0, path)

import fake_tk                                   # noqa: E402

# 这些按钮只负责弹出桌面窗口，手机端没有对应界面，直接不在目录里出现
HIDDEN_BUTTON_TEXTS = {"打开「我的日常」窗口"}

IDLE_AFTER = 3.0        # 多久没有新日志就认为这一轮跑完了
IDLE_WITH_THREADS = 75.0  # 还有线程活着（例如在等网络）时，最多再多等这么久（手机网络慢）
MAX_RUN_SECONDS = 600.0

class BridgeStopped(RuntimeError):pass

def _has_failure_signal(message):
    for line in str(message).splitlines():
        # A zero failure count in a success summary is not an error report.
        if '成功' in line:
            line = re.sub(r'失败(?:或待核实)?\s*[:：]?\s*0(?!\d)(?:次|项|个|局)?', '', line)
        if any(word in line for word in ('失败', '异常', '错误')):
            return True
    return False


def install_headless_tk():
    """必须在 import zm4_toolbox 之前调用。"""
    fake_tk.install()
    _stub_windows_ctypes()
    _patch_case_insensitive_open()
    _patch_thread_tags()



def _patch_case_insensitive_open():
    """安卓文件系统区分大小写，Windows 不区分。

    桌面版有些路径是拼出来的、静态扫描覆盖不到；这里在 open 层面兜底：
    找不到时按大小写不敏感再找一次，找到就用真实路径打开。
    """
    if os.name == "nt":
        return
    import builtins
    import io
    if getattr(builtins, "_zm4_case_open", False):
        return
    real_open = io.open

    def _open(path, *args, **kwargs):
        try:
            return real_open(path, *args, **kwargs)
        except FileNotFoundError:
            try:
                text_path = os.fspath(path)
            except TypeError:
                raise
            folder, name = os.path.split(text_path)
            folder = folder or "."
            if name and os.path.isdir(folder):
                lowered = name.lower()
                try:
                    entries = os.listdir(folder)
                except OSError:
                    entries = []
                for entry in entries:
                    if entry.lower() == lowered:
                        return real_open(os.path.join(folder, entry), *args, **kwargs)
            raise

    _open._zm4_case_open = True
    builtins.open = _open
    io.open = _open



_RUN_TOKEN = [None]
_THREAD_TAG_PATCHED = [False]


def _patch_thread_tags():
    """给本次任务派生的线程打标：收尾时只等它们，不等历史残留线程。"""
    if _THREAD_TAG_PATCHED[0]:
        return
    original_start = threading.Thread.start

    def start(self):
        if not hasattr(self, "_zm4_run_token"):
            self._zm4_run_token = _RUN_TOKEN[0]
        return original_start(self)

    threading.Thread.start = start
    _THREAD_TAG_PATCHED[0] = True


def build_wintypes_stub():
    """构造一个 ctypes.wintypes 替身。

    必须是真正的 ctypes 类型：account_profiles 里有
    class Blob(ctypes.Structure) 且 _fields_ 用到 wintypes.DWORD，
    塞 Python 的 int 进去会报 "second item in _fields_ tuple must be a C type"。
    """
    import ctypes

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_uint32),
                    ("dwHighDateTime", ctypes.c_uint32)]

    module = types.ModuleType("ctypes.wintypes")
    module.__dict__.update({
        "DWORD": ctypes.c_ulong,
        "WORD": ctypes.c_ushort,
        "BYTE": ctypes.c_ubyte,
        "BOOL": ctypes.c_int,
        "UINT": ctypes.c_uint,
        "LONG": ctypes.c_long,
        "ULONG": ctypes.c_ulong,
        "HWND": ctypes.c_void_p,
        "HANDLE": ctypes.c_void_p,
        "HINSTANCE": ctypes.c_void_p,
        "LPVOID": ctypes.c_void_p,
        "LPARAM": ctypes.c_ssize_t,
        "WPARAM": ctypes.c_size_t,
        "LPCWSTR": ctypes.c_wchar_p,
        "LPWSTR": ctypes.c_wchar_p,
        "LPCSTR": ctypes.c_char_p,
        "RECT": RECT,
        "POINT": POINT,
        "FILETIME": FILETIME,
    })
    return module


def _stub_windows_ctypes():
    """安卓/Linux 上没有 ctypes.wintypes，account_profiles 导入时会炸；补一个真的替身。"""
    if os.name == "nt":
        return
    import ctypes
    if "ctypes.wintypes" in sys.modules:
        return
    module = build_wintypes_stub()
    sys.modules["ctypes.wintypes"] = module
    ctypes.wintypes = module


class _SyntheticButton:
    """手机端补出来的按钮：先切到对应页签，再调用桌面版的刷取按钮。"""

    def __init__(self, text, command, source=None):
        self._text = text
        self._command = command
        self._source = source

    def invoke(self):
        return self._command()

    def cget(self, key):
        # 层页面的入口始终可点：桌面版那个"刷取当前层"要检测后才亮，
        # 但处理函数本身不依赖检测结果，直接放行体验更好
        return "normal" if key == "state" else ""


class Bridge:
    def __init__(self, log=None):
        self._log = log or (lambda text, level="info": None)
        self.app = None
        self.groups = []
        self._buttons = {}
        self._controls = {}
        self._lock = threading.RLock()
        self._built = False
        self._pump_thread = None
        self._pending = []
        self._control_base = {}
        self._synced_key = None
        self._current_token = None
        self._last_activity = time.monotonic()
        self._attr_names = {}
        self._baseline_threads = set()

    # ------------------------------------------------------------------ 构建
    def ensure(self):
        with self._lock:
            if self._built:
                return self
            started = time.monotonic()
            install_headless_tk()
            import zm4_toolbox
            app = zm4_toolbox.ToolBoxApp(zm4_toolbox.tk.Tk())
            app._log = self._capture_log
            self.app = app
            self._attr_names = {id(value): name for name, value in vars(app).items()
                                if isinstance(value, fake_tk.Widget)}
            self._patch_messagebox()
            self._build_catalog()
            self._baseline_threads = {thread.name for thread in threading.enumerate()}
            self._built = True
            self._start_pump()
            self._log("[全部功能] 已加载 %d 个界面分组、%d 个按钮，用时 %.1fs" % (
                len(self.groups), len(self._buttons), time.monotonic() - started), "ok")
            return self

    @property
    def ready(self):
        return self._built

    # ------------------------------------------------------------------ 日志
    def _capture_log(self, message, level="info"):
        self._last_activity = time.monotonic()
        if hasattr(self,'_run_messages') and (level == 'error' or _has_failure_signal(message)):
            self._run_messages.append(str(message)[:200])
        for line in str(message).splitlines():
            self._log(line, level)

    def _patch_messagebox(self):
        import tkinter.messagebox as box

        def wrap(kind, default):
            def handler(title=None, message=None, **kwargs):
                text = "%s：%s" % (title, message) if title else str(message)
                self._last_activity = time.monotonic()
                if kind=='showerror' and hasattr(self,'_run_messages'):self._run_messages.append(text[:200])
                self._log("[弹窗·%s] %s" % (kind, text),
                          "warn" if kind in ("showwarning", "showerror") else "info")
                return default
            return handler

        for name, default in (("showinfo", None), ("showwarning", None),
                              ("showerror", None), ("askyesno", True),
                              ("askokcancel", True), ("askquestion", True)):
            setattr(box, name, wrap(name, default))

    # ------------------------------------------------------------------ 目录
    def _title_of(self, notebook, page):
        return notebook.tab(page, "text") or ""

    def _build_catalog(self):
        app = self.app
        notebook = app.notebook
        groups = []
        counter = [0]

        def new_id(prefix):
            counter[0] += 1
            return "%s%d" % (prefix, counter[0])

        def collect(node, group):
            for child in getattr(node, "_children", []):
                if isinstance(child, fake_tk.Notebook):
                    continue
                if isinstance(child, fake_tk.Button) and (child._text or "").strip():
                    text = child._text.strip()
                    if text in HIDDEN_BUTTON_TEXTS:
                        continue
                    bid = new_id("b")
                    self._buttons[bid] = child
                    group["buttons"].append({"id": bid, "text": text,
                                             "disabled": self._is_disabled(child)})
                elif isinstance(child, fake_tk.Text):
                    name = self._attr_names.get(id(child)) or ""
                    label = self.TEXT_CONTROLS.get(name)
                    if not label:
                        continue
                    cid = new_id("c")
                    self._controls[cid] = child
                    item = self._control_info(child, cid)
                    item["label"] = label
                    group["controls"].append(item)
                elif self._is_control(child):
                    cid = new_id("c")
                    self._controls[cid] = child
                    group["controls"].append(self._control_info(child, cid))
                collect(child, group)

        def nested_notebooks(node):
            for child in getattr(node, "_children", []):
                if isinstance(child, fake_tk.Notebook):
                    yield child
                else:
                    yield from nested_notebooks(child)

        def decorate(group):
            """给重名按钮补上上下文：同一行的标签文字，或第几行。"""
            counts = {}
            for item in group["buttons"]:
                counts[item["text"]] = counts.get(item["text"], 0) + 1
            for item in group["buttons"]:
                widget = self._buttons.get(item["id"])
                context = ""
                if counts[item["text"]] > 1 and widget is not None:
                    context = self._context_for(widget) or self._row_label(widget)
                item["context"] = context

        # 宠物页的按钮会随"将军/关卡"切换文案，两种都要认
        RUN_TEXTS = {"刷取当前层", "刷取当前关卡", "刷取当前将军", "刷取熔岩层"}

        def find_run_button(root):
            """本页签里桌面版的"刷取当前层/关"按钮——层的执行入口就是它。"""
            for child in getattr(root, "_children", []):
                if isinstance(child, fake_tk.Notebook):
                    continue
                if (isinstance(child, fake_tk.Button)
                        and (child._text or "").strip() in RUN_TEXTS):
                    return child
                found = find_run_button(child)
                if found is not None:
                    return found
            return None

        def direct_notebooks(page):
            """本页直接包含的子页签（不再往子页里钻）。"""
            found = []
            def walk(node):
                for child in getattr(node, "_children", []):
                    if isinstance(child, fake_tk.Notebook):
                        found.append(child)
                    else:
                        walk(child)
            walk(page)
            return found

        def page_has_buttons(page):
            for child in getattr(page, "_children", []):
                if isinstance(child, fake_tk.Notebook):
                    continue
                if isinstance(child, fake_tk.Button) and (child._text or "").strip():
                    return True
                if page_has_buttons(child):
                    return True
            return False

        def walk(page, path, notebook=None, ancestors=(), root_page=None):
            """返回 (本页分组, 需要显示的后代分组)。

            叶子子页如果只有参数、没有按钮（坐骑/宠物的"某一层"就是这种空壳），
            不单独成组，而是把参数并入父分组并加上层名，手机端看起来就是竖向一列。
            """
            group = {"id": new_id("g"), "path": path, "buttons": [], "controls": []}
            collect(page, group)
            # 桌面版用标签页切换，没有"当前页签"这种控件；
            # 手机端由层页面的「刷取这一层」自己切页签，这里不再生成下拉。
            for item in group["controls"]:
                self._control_base.setdefault(item["id"], item["label"])
            decorate(group)
            self._decorate_controls(group)

            children = []
            for sub in nested_notebooks(page):
                for child_page in sub._pages:
                    child_group, child_desc = walk(
                        child_page, path + [self._title_of(sub, child_page)],
                        notebook=sub, ancestors=ancestors + ((notebook, page),),
                        root_page=root_page)
                    children.append((child_group, child_desc))
            group["_leaf"] = not children

            # 层页面：桌面版这里只有一个勾选框，执行要切到这一层再点上层的「刷取当前层」。
            # 手机端直接补一个按钮，点一下等于"选中这一层 + 刷取"。
            run_button = find_run_button(root_page) if root_page is not None else None
            if group["_leaf"] and not group["buttons"] and run_button is not None:
                label = "刷取这一关" if "宠物" in str(path[0] if path else "") else "刷取这一层"
                bid = new_id("b")
                synthetic = _SyntheticButton(
                    label, self._layer_action(notebook, ancestors, page, run_button),
                    source=run_button)
                self._buttons[bid] = synthetic
                group["buttons"].append({"id": bid, "text": label,
                                         "disabled": self._is_disabled(synthetic)})
                group["note"] = self._page_note(page)

            if children:
                self._decorate_controls(group)

            # 父页只有参数、下级页才有按钮时，把参数分发到每个下级页，
            # 这样"须弥山"这种空壳父页就不会单独占一个分组
            # 父页有按钮、子页只是几个参数的（如超值礼包的子类型），把参数并进父页
            if group["buttons"]:
                for child_group, _desc in children:
                    if (child_group.get("_leaf") and not child_group["buttons"]
                            and child_group["controls"]):
                        prefix = child_group["path"][-1]
                        for item in child_group["controls"]:
                            label = item["label"] or ""
                            item["label"] = (prefix + " · " + label) if label else prefix
                            self._control_base[item["id"]] = item["label"]
                        group["controls"].extend(child_group["controls"])
                        child_group["merged"] = True

            live_children = [child for child, _ in children if not child.get("merged")]
            if (not group["buttons"] and group["controls"] and live_children
                    and all(child["buttons"] for child in live_children)):
                shared = group["controls"]
                for child_group in live_children:
                    copies = []
                    for item in shared:
                        cid = new_id("c")
                        self._controls[cid] = self._controls[item["id"]]
                        copy = dict(item)
                        copy["id"] = cid
                        copies.append(copy)
                        self._control_base[cid] = item["label"]
                    child_group["controls"] = copies + child_group["controls"]
                group["controls"] = []

            # display 只放后代（本页由调用方负责放进列表），否则会重复
            display = []
            for child_group, child_desc in children:
                if (not child_group.get("merged")
                        and (child_group["buttons"] or child_group["controls"])):
                    display.append(child_group)
                display.extend(child_desc)
            return group, display

        for tab_id in notebook.tabs():
            page = notebook._resolve(tab_id)
            group, display = walk(page, [self._title_of(notebook, tab_id)],
                                  notebook=None, ancestors=(), root_page=page)
            if group["buttons"] or group["controls"]:
                groups.append(group)
            groups.extend(display)
        for group in groups:
            group.pop("_leaf", None)
            group.pop("merged", None)
        self.groups = groups
        self._add_global_settings()
        try:
            self._log("[全部功能] 配置：悬赏 %d 条 / 日常任务 %d 条"
                      % (len(app.wanted_task_defs), len(app._daily_task_defs)))
        except Exception:
            pass

    STATUS_LABELS = {"尚未读取", "待检测", "待刷新", "未读取", "待读取", "未知", "-", "无"}

    # 只暴露这些 Text（日志和掉落文本太长/太吵，不放进目录）
    TEXT_CONTROLS = {"text_survival": "题目与最优解", "text_moon": "结果输出"}

    def _attr_label(self, widget):
        name = self._attr_names.get(id(widget)) or ""
        for prefix in ("entry_", "var_", "combo_", "spin_", "list_", "tree_",
                       "text_", "btn_", "lbl_"):
            if name.startswith(prefix):
                name = name[len(prefix):]
                break
        return name.replace("_", " ").strip()

    def _section_label(self, widget):
        node = getattr(widget, "master", None)
        depth = 0
        while node is not None and depth < 8:
            if isinstance(node, fake_tk.LabelFrame) and (node._text or "").strip():
                return node._text.strip()
            node = getattr(node, "master", None)
            depth += 1
        return ""


    def _add_global_settings(self):
        """桌面版把「全局过滤」固定在主窗口底部，不在任何页签里，这里单独挂一个分组。"""
        app = self.app
        variable = getattr(app, "var_skip_supply_pickups", None)
        if variable is None:
            return
        holder = fake_tk.Frame(app.root)
        check = fake_tk.Checkbutton(holder, text="不拾取桃子 / 萝卜 / 蓝瓶 / 蓝壶",
                                    variable=variable)
        cid = "global-skip-supply"
        self._controls[cid] = check
        group = {
            "path": ["全局设置"],
            "title": "全局设置",
            "note": "对所有副本和一键运行生效；固定领奖不属于可选择拾取，不受影响。",
            "buttons": [],
            "controls": [{"id": cid, "label": "全局拾取过滤", "type": "toggle",
                          "value": bool(variable.get()), "options": []}],
            "hint": False,
        }
        self._decorate_controls(group)
        self.groups.insert(0, group)

    def _decorate_controls(self, group):
        """同组重名或占位名的参数，补上所在分组/属性名；仍重名的加序号。"""
        counts = {}
        for item in group["controls"]:
            base = self._control_base.get(item["id"], item["label"])
            counts[base] = counts.get(base, 0) + 1
        for position, item in enumerate(group["controls"], 1):
            base = self._control_base.get(item["id"], item["label"])
            label = base
            if counts.get(base, 0) > 1 or base in ("参数", ""):
                widget = self._controls.get(item["id"])
                prefix = ""
                if widget is not None:
                    prefix = self._section_label(widget) or self._attr_label(widget)
                if prefix and prefix not in base and prefix != base:
                    label = "%s · %s" % (prefix, base)
            if label == "参数":
                label = "设置项 %d" % position
            item["label"] = label
        seen = {}
        for item in group["controls"]:
            label = item["label"]
            seen[label] = seen.get(label, 0) + 1
            if seen[label] > 1:
                item["label"] = "%s %d" % (label, seen[label])

    @staticmethod
    def _context_for(button):
        """按钮所在行/容器的说明文字：桌面版用它区分同名按钮。"""
        master = getattr(button, "master", None)
        if master is None:
            return ""
        for kid in getattr(master, "_children", []):
            if isinstance(kid, fake_tk.Label):
                text = (kid._text or "").strip()
                if text.endswith(("：", ":")):
                    continue      # "间隔(秒)：" 这种是字段名，不是行标题
                if text and len(text) <= 120:
                    return text
            elif isinstance(kid, (fake_tk.Button, fake_tk.Entry, fake_tk.Combobox,
                                  fake_tk.Checkbutton)):
                continue
        if isinstance(master, fake_tk.LabelFrame) and (master._text or "").strip():
            return master._text.strip()
        return ""

    @staticmethod
    def _row_label(button):
        """没有文字标签时，退回“第 N 行”。"""
        master = getattr(button, "master", None)
        parent = getattr(master, "master", None) if master is not None else None
        if parent is None:
            return ""
        frames = [kid for kid in getattr(parent, "_children", [])
                  if isinstance(kid, fake_tk.Frame)]
        if len(frames) <= 1:
            return ""
        try:
            return "第%d行" % (frames.index(master) + 1)
        except ValueError:
            return ""

    @staticmethod
    def _layer_action(notebook, ancestors, page, run_button):
        def action():
            try:
                for outer_notebook, outer_page in ancestors:
                    if outer_notebook is not None and outer_page is not None:
                        outer_notebook.select(outer_page)
                if notebook is not None:
                    notebook.select(page)
            except Exception:
                pass
            run_button.invoke()
        return action

    def _page_note(self, page):
        """层页面的说明文字（等级要求/次数/掉落）。"""
        for kid in getattr(page, "_children", []):
            if isinstance(kid, fake_tk.Label):
                text = (kid._text or "").strip()
                if text and text not in self.STATUS_LABELS and len(text) <= 120:
                    return text
        return ""

    @staticmethod
    def _is_disabled(widget):
        try:
            return str(widget.cget("state")) == "disabled"
        except Exception:
            return False

    @staticmethod
    def _is_control(widget):
        return isinstance(widget, (fake_tk.Entry, fake_tk.Combobox, fake_tk.Checkbutton,
                                   fake_tk.Spinbox, fake_tk.Listbox, fake_tk.Radiobutton,
                                   fake_tk.Treeview))

    @staticmethod
    def _tree_text(row):
        values = row.get("values") or ()
        return " · ".join(str(v) for v in values if str(v).strip())[:140]

    def _control_info(self, widget, cid):
        kind, value, options = "text", "", []
        if isinstance(widget, fake_tk.Combobox):
            kind, value, options = "select", widget.get(), list(widget._values)
        elif isinstance(widget, fake_tk.Checkbutton) or isinstance(widget, fake_tk.Radiobutton):
            variable = widget._options.get("variable")
            kind = "toggle"
            value = bool(variable.get()) if variable is not None else False
            options = [str(widget._options.get("value"))] if widget._options.get("value") else []
        elif isinstance(widget, fake_tk.Listbox):
            kind, options = "list", list(widget._items)
            selected = list(widget.curselection())
            value = [options[i] for i in selected if 0 <= i < len(options)]
        elif isinstance(widget, fake_tk.Treeview):
            kind = "table"
            rows = getattr(widget, "_rows", {})
            options = [self._tree_text(row) for row in rows.values()]
            value = [self._tree_text(rows[iid]) for iid in widget.selection() if iid in rows]
        elif isinstance(widget, fake_tk.Text):
            kind = "textbox"
            try:
                value = str(widget.get())[:8000]
            except Exception:
                value = ""
        elif isinstance(widget, (fake_tk.Entry, fake_tk.Spinbox)):
            kind, value = "text", widget.get()
        label = self._label_for(widget)
        if kind == "table":
            if " · " in label:
                label = label.split(" · ")[0]
            if (label in ("参数", "tree")
                    or any(word in label for word in
                           ("待读取", "待刷新", "尚未读取", "未读取"))):
                label = "任务列表"
        return {"id": cid, "label": label, "type": kind,
                "value": value, "options": options[:200]}

    def _label_for(self, widget):
        # 复选框/单选框自己的文字才是它的含义（外层分组名会把一排复选框显示成同一个名字）
        if isinstance(widget, (fake_tk.Checkbutton, fake_tk.Radiobutton)):
            text = (widget._text or "").strip()
            if text:
                return text
        master = getattr(widget, "master", None)
        kids = getattr(master, "_children", []) if master is not None else []
        try:
            index = kids.index(widget)
        except ValueError:
            index = len(kids)
        def usable(text):
            text = (text or "").strip().rstrip("：:")
            if not text or text in self.STATUS_LABELS or len(text) > 32:
                return ""
            if text.endswith(("。", "！", "？")) or "；" in text:
                return ""
            return text

        for previous in reversed(kids[:index]):
            if isinstance(previous, fake_tk.Label):
                text = usable(previous._text)
                if text:
                    return text
        for following in kids[index + 1:]:
            if isinstance(following, fake_tk.Label):
                text = usable(following._text)
                if text:
                    return text
        if isinstance(master, fake_tk.LabelFrame) and (master._text or "").strip():
            return master._text.strip()
        section = self._section_label(widget)
        own = self._attr_label(widget)
        if own:
            if section and section not in own:
                return "%s · %s" % (section, own)
            return own
        if section:
            return section
        return "参数"

    # ------------------------------------------------------------------ 交互
    def set_control(self, cid, value):
        with self._lock:
            if not self._built:
                raise RuntimeError("全部功能还未加载")
            widget = self._controls.get(cid)
            if widget is None:
                raise KeyError("参数不存在：%s" % cid)
            if isinstance(widget, fake_tk.Combobox):
                widget.set(str(value))
            elif isinstance(widget, fake_tk.Listbox):
                widget.selection_clear(0)
                items = list(widget._items)
                wanted = value if isinstance(value, list) else [value]
                for name in wanted:
                    for index, text in enumerate(items):
                        if str(text).split(" - ")[0] == str(name).split(" - ")[0]:
                            widget.selection_set(index)
                            break
            elif isinstance(widget, fake_tk.Treeview):
                rows = getattr(widget, "_rows", {})
                wanted = value if isinstance(value, list) else [value]
                widget.selection_remove(*widget.selection())
                for iid, row in rows.items():
                    if iid in wanted or self._tree_text(row) in wanted:
                        widget.selection_set(iid)
            elif isinstance(widget, fake_tk.Text):
                return True          # 只读展示，不允许改
            elif isinstance(widget, (fake_tk.Checkbutton, fake_tk.Radiobutton)):
                variable = widget._options.get("variable")
                if isinstance(widget, fake_tk.Radiobutton):
                    if variable is not None:
                        variable.set(widget._options.get("value"))
                elif variable is not None:
                    variable.set(1 if str(value).lower() in ("1", "true", "on", "yes") else 0)
                else:
                    widget.invoke()
            else:
                variable = widget._options.get("textvariable")
                if variable is not None:
                    variable.set(str(value))
                else:
                    widget.delete(0, "end")
                    widget.insert(0, str(value))
            return True

    def close_pooled_session(self):
        app = self.app
        if app is not None:
            try:
                app._close_pooled_session()
            except Exception:
                pass

    def sync_session(self, session):
        """把手机端的登录状态交给桌面版对象，_ensure_login() 才会放行。"""
        app = self.app
        if app is None:
            return
        app.client = session.client if getattr(session, "logged_in", False) else None
        app.saves = list(getattr(session, "saves", []) or [])
        slot = getattr(session, "slot", None)
        if app.client is not None and slot is not None:
            app.current_save = next((s for s in app.saves if s.get("index") == slot), None)
        else:
            app.current_save = None
        try:
            app.var_login_mode.set("cookie")
        except Exception:
            pass

        # 桌面版是在"登录成功"回调里统一启用按钮的；手机端直接塞登录态会绕过它，
        # 导致登录后一票按钮仍是灰的。这里补调一次（只在账号/存档变化时）。
        key = (str(getattr(session, "uid", "")), slot, app.client is not None)
        if key != self._synced_key:
            self._synced_key = key
            if app.client is not None and app.current_save is not None:
                try:
                    app._enable_all_buttons()
                    self._log("[全部功能] 已按登录状态启用按钮", "info")
                except Exception as error:      # noqa: BLE001
                    self._log("[全部功能] 启用按钮失败：%s" % error, "warn")

    def refresh_values(self):
        """参数值是按需读取的：catalog 里存的是快照，返回前刷新一次。"""
        with self._lock:
            for group in self.groups:
                counts = {}
                for item in group["buttons"]:
                    counts[item["text"]] = counts.get(item["text"], 0) + 1
                for item in group["buttons"]:
                    widget = self._buttons.get(item["id"])
                    if widget is None:
                        continue
                    item["disabled"] = self._is_disabled(widget)
                    context = ""
                    if counts[item["text"]] > 1:
                        context = self._context_for(widget) or self._row_label(widget)
                    item["context"] = context
                for control in group["controls"]:
                    widget = self._controls.get(control["id"])
                    if widget is None:
                        continue
                    info = self._control_info(widget, control["id"])
                    control["value"] = info["value"]
                    control["options"] = info["options"]
                    control["type"] = info["type"]
                self._decorate_controls(group)
        return self.groups

    def button_text(self, bid):
        widget = self._buttons.get(bid)
        return (widget._text or "").strip() if widget is not None else ""

    def run(self, bid, session, stop=None):
        with self._lock:
            if not self._built:
                raise RuntimeError("全部功能还未加载")
            widget = self._buttons.get(bid)
            if widget is None:
                raise KeyError("按钮不存在：%s" % bid)
            text = (widget._text or "").strip()
        self.sync_session(session)
        self._run_messages=[]
        self._last_activity = time.monotonic()
        self._log("▶ %s" % text, "step")
        token = object()
        previous = _RUN_TOKEN[0]
        _RUN_TOKEN[0] = token
        self._current_token = token
        try:
            try:
                widget.invoke()
            except Exception as error:
                # 回调可能先派生线程再抛错，仍需等业务线程收尾。
                self._log("✗ %s：%s" % (text, error), "error")
                self._log(traceback.format_exc(limit=6), "error")
                self._drain_until_idle(stop)
                raise
            self._drain_until_idle(stop)
        finally:
            _RUN_TOKEN[0] = previous
            self._current_token = None
        if stop is not None and stop.is_set():
            raise BridgeStopped('已停止；当前桌面线程已结束，结果请核查日志')
        uncertain=bool(self._run_messages)
        self._log('%s：%s'%(text,'存在异常日志，结果待核查' if uncertain else '回调已结束；未自动认定业务成功'),'warn')
        return {'button':text,'status':'needs_review' if uncertain else 'submitted','verified':False}

    # ------------------------------------------------------------- after 队列
    def _start_pump(self):
        if self._pump_thread is not None and self._pump_thread.is_alive():
            return
        self._pump_thread = threading.Thread(target=self._pump_loop, name="zm4-bridge-pump",
                                             daemon=True)
        self._pump_thread.start()

    def _pump_loop(self):
        """常驻泵：桌面版把收尾（复位 busy、恢复按钮）放在 root.after 里，
        漏跑会让页面的 busy 标志永远为真，下次点按钮就直接 return。"""
        while True:
            root = getattr(self.app, "root", None)
            pending = getattr(root, "_pending", None)
            if pending:
                batch = list(pending)
                pending.clear()
                for _ms, callback, args in batch:
                    # 不刷新 _last_activity：界面定时器不代表任务还在干活
                    try:
                        callback(*args)
                    except Exception as error:
                        self._log("[界面回调] %s" % error, "warn")
            time.sleep(0.08)

    def _worker_threads(self):
        """桌面版的操作大多跑在自己开的工作线程里，这些还没结束就说明活没干完。"""
        # audit-writer 是 toolbox_audit 的常驻落盘线程，真连过一次游戏就会出现，
        # 绝不能把它当成"任务还在跑"，否则任务永远不结束。
        skip = {"MainThread", "zm4-bridge-pump", "zm4-bridge-build",
                "zm4-http", "zm4-job", "audit-writer", "zm4-game-reader"}
        token = self._current_token
        return [thread for thread in threading.enumerate()
                if thread.is_alive() and thread.name not in skip
                # pypomelo 的心跳用 threading.Timer 定时重排；连接没断时会一直活着，
                # 不能当成"任务还在跑"，否则界面会一直显示正在执行
                and 'process_request_thread' not in thread.name
                and not isinstance(thread, threading.Timer)
                and thread.name not in self._baseline_threads
                and (token is None or getattr(thread, "_zm4_run_token", None) is token)]

    def _drain_until_idle(self, stop=None):
        """任务收尾：只看本次任务派生的线程，不看日志。

        之前用"多久没日志"判断，任务结束后若有零星日志（界面回调、状态刷新）
        就会一直等下去；现在线程全部结束满 IDLE_AFTER 秒就收工。
        """
        deadline = time.monotonic() + MAX_RUN_SECONDS
        quiet_since = None
        warned = False
        while True:
            if time.monotonic() > deadline and not warned:
                self._log('桌面任务仍未收尾，保持忙碌状态；请勿重复启动', 'warn')
                warned = True
            stopping = stop is not None and stop.is_set()
            if stopping:
                for name, value in vars(self.app).items():
                    if isinstance(value, threading.Event) and any(tag in name.lower() for tag in ('stop', 'abort', 'cancel')):
                        value.set()
            if self._worker_threads():
                quiet_since = None
            else:
                if quiet_since is None:
                    quiet_since = time.monotonic()
                elif time.monotonic() - quiet_since >= IDLE_AFTER:
                    break
            time.sleep(0.2)
        if time.monotonic() >= deadline:
            alive = [t.name for t in self._worker_threads()]
            if alive:
                self._log("[全部功能] 超过最长执行时间，仍有线程未结束：%s" % ", ".join(alive[:6]),
                          "warn")
        if stop is not None and stop.is_set():
            self._log("[全部功能] 已停止", "warn")
        elif time.monotonic() < deadline:
            self._log("[全部功能] 线程已结束，业务结果请核查日志", "info")
