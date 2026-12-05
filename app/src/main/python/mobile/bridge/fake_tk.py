# -*- coding: utf-8 -*-
"""无显示 Tk 垫片：在没有屏幕/没有 tkinter 的环境里把桌面版界面"建"起来。

目的不是画界面，而是让 ToolBoxApp._build_ui() 正常跑完，从而拿到
每个页签、每个按钮的 text 与 command（真实回调），供手机端调用。
"""
import itertools
import sys
import types

_counter = itertools.count(1)


class _Event:
    """假事件对象：桌面版回调多半写成 lambda event: ... / def f(event)。"""

    def __init__(self, widget=None):
        self.widget = widget
        self.x = 0
        self.y = 0
        self.delta = 0
        self.keysym = ""
        self.char = ""

    def __str__(self):
        return "<Event>"


def _fire(bindings, sequence, widget=None):
    callback = (bindings or {}).get(sequence)
    if callback is None:
        return
    try:
        callback(_Event(widget))
        return
    except TypeError:
        pass
    except Exception:
        return
    try:
        callback()
    except Exception:
        pass


class _Var:
    _default = None

    def __init__(self, master=None, value=None, name=None):
        self._value = self._coerce(value if value is not None else self._default_value())
        self._traces = []

    def _default_value(self):
        return None

    def _coerce(self, value):
        return value

    def get(self):
        return self._coerce(self._value)

    def set(self, value):
        self._value = self._coerce(value)
        for callback in list(self._traces):
            try:
                callback("", "", "")
            except Exception:
                pass

    def trace_add(self, mode, callback):
        self._traces.append(callback)
        return "trace" + str(next(_counter))

    def trace_remove(self, *args):
        pass

    def trace(self, mode, callback):
        self._traces.append(callback)
        return "trace"


class StringVar(_Var):
    def _default_value(self):
        return ""

    def _coerce(self, value):
        return "" if value is None else str(value)


class IntVar(_Var):
    def _default_value(self):
        return 0

    def _coerce(self, value):
        # 桌面版 IntVar 会把 "3" 当 3 返回；配置里默认值常是字符串
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0


class DoubleVar(_Var):
    def _default_value(self):
        return 0.0

    def _coerce(self, value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0


class BooleanVar(_Var):
    def _default_value(self):
        return False

    def _coerce(self, value):
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return bool(value)


class Widget:
    """所有控件的基类：布局与配置调用一律吞掉，只保留 text/command/values。"""

    registry = []

    def __init__(self, master=None, **kwargs):
        self._uid = next(_counter)
        self.master = master
        self._options = dict(kwargs)
        self._children = []
        self._packed = True
        self.class_name = type(self).__name__
        self._text = kwargs.get("text", "")
        self._command = kwargs.get("command")
        self._values = list(kwargs.get("values") or [])
        self._selected = -1
        self._value = kwargs.get("value", "")
        self._visible = kwargs.get("state", "normal") != "hidden"
        if master is not None and hasattr(master, "_children"):
            master._children.append(self)
        Widget.registry.append(self)

    # ---------------------------------------------------------------- 布局
    def _noop(self, *args, **kwargs):
        return self

    pack = grid = place = pack_forget = grid_remove = grid_forget = place_forget = _noop
    pack_configure = grid_configure = place_configure = _noop
    pack_propagate = grid_propagate = pack_slaves = grid_slaves = _noop
    lift = lower = focus_set = focus_force = grab_set = grab_release = _noop
    wait_window = update = update_idletasks = _noop
    unbind = bind_all = unbind_all = after = after_cancel = _noop

    # 事件绑定要真的存下来：Treeview 选择变化会触发按钮启用逻辑
    def bind(self, sequence=None, callback=None, add=None):
        if sequence and callback:
            self.__dict__.setdefault("_bindings", {})[sequence] = callback
        return None

    def event_generate(self, sequence, **kwargs):
        _fire(self.__dict__.get("_bindings"), sequence, self)
        return None
    rowconfigure = columnconfigure = rowconfigure = _noop
    protocol = title = geometry = minsize = maxsize = resizable = iconbitmap = _noop
    report_callback_exception = _noop
    destroy = _noop
    mainloop = _noop
    quit = _noop
    update_idletasks = _noop

    def __str__(self):
        # 对应真实 Tk 的控件路径（如 .!frame.!notebook.!frame2）：
        # 桌面版大量用 str(widget) 作字典键，必须和 notebook.select() 返回同一个值
        return "!w%d" % self._uid

    # ---------------------------------------------------------------- 状态
    def configure(self, **kwargs):
        self._options.update(kwargs)
        if "text" in kwargs:
            self._text = kwargs["text"]
        if "command" in kwargs:
            # 桌面版大量「先建按钮、后 config(command=...) 绑定回调」，
            # 不更新 _command 的话点下去执行的是旧回调（通常是空）
            self._command = kwargs["command"]
        if "values" in kwargs:
            self._values = list(kwargs["values"] or [])
        if "state" in kwargs:
            self._visible = kwargs["state"] != "hidden"
        return None

    config = configure

    def cget(self, option):
        if option == "text":
            return self._text
        if option == "values":
            return self._values
        return self._options.get(option, "")

    def __setitem__(self, key, value):
        self.configure(**{key: value})

    def __getitem__(self, key):
        return self.cget(key)

    def invoke(self):
        if callable(self._command):
            return self._command()
        return None

    def winfo_children(self):
        return list(self._children)

    def winfo_exists(self):
        return 1

    def winfo_width(self):
        return 100

    def winfo_height(self):
        return 24

    def winfo_screenwidth(self):
        return 1280

    def winfo_screenheight(self):
        return 800

    def winfo_toplevel(self):
        node = self
        while getattr(node, "master", None) is not None:
            node = node.master
        return node

    def winfo_reqwidth(self):
        return 100

    def winfo_reqheight(self):
        return 24

    def winfo_ismapped(self):
        return 0

    def winfo_viewable(self):
        return 1

    def winfo_x(self):
        return 0

    def winfo_y(self):
        return 0

    def see(self, *args, **kwargs):
        return None

    def yview(self, *args, **kwargs):
        return None

    def xview(self, *args, **kwargs):
        return None

    def yview_moveto(self, *args, **kwargs):
        return None

    def xview_moveto(self, *args, **kwargs):
        return None

    def focus_get(self):
        return None

    def clipboard_get(self):
        raise RuntimeError("剪贴板不可用")

    def clipboard_clear(self, *args, **kwargs):
        return None

    def clipboard_append(self, *args, **kwargs):
        return None

    def __getattr__(self, name):
        if name.startswith("_"):
            # 私有/内部名字必须走正常 AttributeError，否则 getattr(x, "_y", default) 会拿到函数
            raise AttributeError(name)
        # 没显式实现的控件方法一律当空操作
        def _fallback(*args, **kwargs):
            return None
        return _fallback


# ------------------------------------------------------------------ 具体控件
class Frame(Widget):
    pass


class Label(Widget):
    pass


class LabelFrame(Widget):
    pass


class Button(Widget):
    pass


class Entry(Widget):
    def get(self):
        variable = self._options.get("textvariable")
        if variable is not None:
            return variable.get()
        return self._text

    def insert(self, index, text):
        variable = self._options.get("textvariable")
        if variable is not None:
            variable.set(str(variable.get()) + str(text))
        else:
            self._text = (self._text or "") + str(text)

    def delete(self, *args):
        variable = self._options.get("textvariable")
        if variable is not None:
            variable.set("")
        else:
            self._text = ""

    def icursor(self, *args):
        return None


class Text(Widget):
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)
        self._content = ""

    def insert(self, index, text, *args):
        self._content += str(text)
        return None

    def delete(self, *args):
        self._content = ""
        return None

    def get(self, *args):
        return self._content

    def index(self, *args):
        return "1.0"

    def mark_set(self, *args):
        return None

    def tag_add(self, *args):
        return None

    def tag_config(self, *args, **kwargs):
        return None

    def tag_configure(self, *args, **kwargs):
        return None

    def tag_remove(self, *args, **kwargs):
        return None

    def search(self, *args, **kwargs):
        return ""


class Canvas(Widget):
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)
        self._window = None

    def create_window(self, *args, **kwargs):
        self._window = kwargs.get("window")
        return 1

    def create_rectangle(self, *args, **kwargs):
        return 1

    def create_text(self, *args, **kwargs):
        return 1

    def create_oval(self, *args, **kwargs):
        return 1

    def create_line(self, *args, **kwargs):
        return 1

    def create_image(self, *args, **kwargs):
        return 1

    def delete(self, *args):
        return None

    def itemconfig(self, *args, **kwargs):
        return None

    def itemconfigure(self, *args, **kwargs):
        return None

    def bbox(self, *args, **kwargs):
        return (0, 0, 100, 100)

    def coords(self, *args, **kwargs):
        return None


class Listbox(Widget):
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)
        self._items = []
        self._selected = set()

    def size(self):
        return len(self._items)

    def curselection(self):
        return tuple(sorted(self._selected))

    def selection_clear(self, first=0, last=None):
        self._selected.clear()

    def selection_set(self, first, last=None):
        try:
            self._selected.add(int(first))
        except (TypeError, ValueError):
            pass

    def selection_includes(self, index):
        try:
            return int(index) in self._selected
        except (TypeError, ValueError):
            return False

    def activate(self, index):
        try:
            self._selected = {int(index)}
        except (TypeError, ValueError):
            pass

    def insert(self, index, *items):
        self._items.extend(str(i) for i in items)

    def delete(self, first, last=None):
        self._items = []
        self._selected.clear()

    def get(self, first, last=None):
        try:
            start = int(first)
        except (TypeError, ValueError):
            return "" if last is None else []
        if last is None:
            return self._items[start] if 0 <= start < len(self._items) else ""
        end = len(self._items) - 1 if str(last) == "end" else int(last)
        return list(self._items[start: end + 1])

    def nearest(self, y):
        return 0


class Scrollbar(Widget):
    pass


class Checkbutton(Widget):
    pass


class Radiobutton(Widget):
    pass


class Spinbox(Entry):
    pass


class Scale(Widget):
    def get(self):
        try:
            return float(self._options.get("from_", 0))
        except Exception:
            return 0.0

    def set(self, value):
        self._value = value


class Treeview(Widget):
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)
        self._rows = {}          # iid -> {"values": (...), "tags": (...)}
        self._selected = set()

    def heading(self, *args, **kwargs):
        return None

    def column(self, *args, **kwargs):
        return None

    def tag_configure(self, *args, **kwargs):
        return None

    tag_config = tag_configure

    def insert(self, parent, index, iid=None, values=(), tags=(), **kwargs):
        iid = str(iid) if iid else "I%03d" % (len(self._rows) + 1)
        self._rows[iid] = {"values": tuple(values), "tags": tuple(tags)}
        return iid

    def delete(self, *items):
        if not items:
            self._rows.clear()
        for item in items:
            self._rows.pop(str(item), None)
        self._selected &= set(self._rows)

    def get_children(self, item=""):
        return tuple(self._rows)

    def item(self, iid, option=None, **kwargs):
        row = self._rows.get(str(iid)) or {"values": (), "tags": ()}
        if option is None:
            return dict(row)
        return row.get(option)

    def exists(self, iid):
        return str(iid) in self._rows

    def selection(self):
        return tuple(sorted(self._selected))

    def _selection_items(self, items):
        for item in items:
            if isinstance(item, (tuple, list)):
                yield from self._selection_items(item)
            elif str(item) in self._rows:
                yield str(item)

    def selection_set(self, *items):
        # ttk 既接受多个 iid，也接受 get_children() 返回的单个 tuple/list。
        self._selected = set(self._selection_items(items))
        self._fire_select()

    def selection_add(self, *items):
        self._selected.update(self._selection_items(items))
        self._fire_select()

    def selection_remove(self, *items):
        self._selected.difference_update(self._selection_items(items))
        self._fire_select()

    def selection_toggle(self, *items):
        for item in self._selection_items(items):
            self._selected.discard(item) if item in self._selected else self._selected.add(item)
        self._fire_select()

    def focus(self, item=None):
        return ""

    def _fire_select(self):
        _fire(self.__dict__.get("_bindings"), "<<TreeviewSelect>>", self)

    def set(self, item, column=None, value=None):
        """读写数据列；更新单列时保留同一行的其他值与 tags。"""
        row = self._rows.get(str(item))
        columns = self._options.get("columns", ())
        columns = columns.split() if isinstance(columns, str) else list(columns)
        values = list(row.get("values", ())) if row is not None else []
        if column is None:
            return {name: values[index] if index < len(values) else ""
                    for index, name in enumerate(columns)} if row is not None else {}

        def data_index(identifier):
            # 数字是从 0 开始的数据列；列名可以是任意字符串。
            if identifier in columns:
                return columns.index(identifier)
            try:
                index = int(identifier)
            except (TypeError, ValueError):
                return None
            return index if 0 <= index < len(columns) else None

        identifier = str(column)
        if identifier.startswith("#"):
            # #1 是第一显示数据列，#0 是树标签列，不在 values 中。
            display = self._options.get("displaycolumns", "#all")
            display = display.split() if isinstance(display, str) else list(display)
            if display == ["#all"]:
                display = list(range(len(columns)))
            try:
                position = int(identifier[1:]) - 1
                index = data_index(display[position]) if 0 <= position < len(display) else None
            except ValueError:
                index = None
        else:
            index = data_index(column)

        # 其余垫片方法对失效行/列保持宽容，这里也不让延迟界面回调崩溃。
        if row is None or index is None:
            return "" if value is None else None
        if value is None:
            return values[index] if index < len(values) else ""
        values.extend([""] * max(0, index + 1 - len(values)))
        values[index] = value
        row["values"] = tuple(values)
        return None


class Combobox(Entry):
    def configure(self, **kwargs):
        if "values" in kwargs:
            self._values = list(kwargs.pop("values") or [])
        if kwargs:
            super().configure(**kwargs)
        return self

    config = configure

    def current(self, index=None):
        if index is None:
            return self._selected
        self._selected = int(index)
        if 0 <= self._selected < len(self._values):
            self.set(str(self._values[self._selected]))
        return None

    def set(self, value):
        variable = self._options.get("textvariable")
        if variable is not None:
            variable.set(str(value))
        else:
            self._text = str(value)

    def __setitem__(self, key, value):
        if key == "values":
            self._values = list(value or [])
        else:
            self.configure(**{key: value})

    def __getitem__(self, key):
        if key == "values":
            return self._values
        return self.cget(key)


class Notebook(Widget):
    def __init__(self, master=None, **kwargs):
        super().__init__(master, **kwargs)
        self._pages = []
        self._by_id = {}

    def _track(self, page):
        self._by_id[str(page)] = page
        return page

    def add(self, child, **kwargs):
        # 桌面版会把 tabs() 拿到的路径字符串再 add 回来，这里要认字符串
        if isinstance(child, str):
            child = self._by_id.get(child)
            if child is None:
                return None
        if not hasattr(child, "_page_text") or not child._page_text:
            child._page_text = kwargs.get("text", "")
        child._page_hidden = False
        self._track(child)
        if child not in self._pages:
            self._pages.append(child)
        if not hasattr(self, "_selected_page"):
            self._selected_page = child
        return child

    def insert(self, index, child, **kwargs):
        if isinstance(child, str):
            child = self._by_id.get(child)
            if child is None:
                return None
        if kwargs.get("text"):
            child._page_text = kwargs["text"]
        child._page_hidden = False
        self._track(child)
        if child not in self._pages:
            self._pages.insert(int(index), child)
        return None

    def tabs(self):
        return tuple(str(page) for page in self._pages)

    def nametowidget(self, name):
        return self._resolve(name)

    def _resolve(self, identifier):
        if isinstance(identifier, Widget):
            return identifier
        if isinstance(identifier, int):
            return self._pages[identifier] if 0 <= identifier < len(self._pages) else None
        for page in self._pages:
            if str(page) == str(identifier):
                return page
        return None

    def tab(self, identifier, option=None, **kwargs):
        page = self._resolve(identifier)
        if page is None:
            return {} if option is None else ""
        if option == "text":
            return getattr(page, "_page_text", "")
        if kwargs:
            if "text" in kwargs:
                page._page_text = kwargs["text"]
            return None
        return {"text": getattr(page, "_page_text", "")}

    def index(self, identifier):
        page = self._resolve(identifier)
        return self._pages.index(page) if page in self._pages else 0

    def select(self, identifier=None):
        if identifier is None:
            selected = getattr(self, "_selected_page", self._pages[0] if self._pages else self)
            return str(selected)
        page = self._resolve(identifier)
        if page is not None:
            self._selected_page = page
            for callback in getattr(self, "_tab_callbacks", []):
                try:
                    callback(_Event(self))
                except TypeError:
                    try:
                        callback()
                    except Exception:
                        pass
                except Exception:
                    pass
        return str(page)

    def hide(self, identifier):
        page = self._resolve(identifier)
        if page is not None:
            page._page_hidden = True
            if page in self._pages:
                self._pages.remove(page)

    def forget(self, identifier):
        self.hide(identifier)

    def bind(self, sequence=None, callback=None, add=None):
        if sequence == "<<NotebookTabChanged>>" and callback:
            self.__dict__.setdefault("_tab_callbacks", []).append(callback)
        return None

    def enable_traversal(self):
        return None


class Style:
    def __init__(self, master=None):
        pass

    def layout(self, *args, **kwargs):
        return None

    def theme_names(self):
        return ("clam",)

    def theme_use(self, *args):
        return None

    def configure(self, *args, **kwargs):
        return None

    def map(self, *args, **kwargs):
        return None

    def lookup(self, *args, **kwargs):
        return ""


class Root(Frame):
    def __init__(self, *args, **kwargs):
        super().__init__(None)
        self.class_name = "Tk"

    def mainloop(self, *args):
        return None

    def after(self, ms, callback=None, *args):
        if callback is not None:
            self.__dict__.setdefault("_pending", []).append((ms, callback, args))
        return "after" + str(next(_counter))

    def update(self):
        return None


class _DummyImage:
    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


def _install():
    tk = types.ModuleType("tkinter")
    tk.__dict__.update({
        "Tk": Root, "Toplevel": Root, "Frame": Frame, "Label": Label,
        "Button": Button, "Entry": Entry, "Text": Text, "Canvas": Canvas,
        "Listbox": Listbox, "Scrollbar": Scrollbar, "Checkbutton": Checkbutton,
        "Radiobutton": Radiobutton, "Spinbox": Spinbox, "Scale": Scale,
        "Menu": Widget, "LabelFrame": LabelFrame, "PhotoImage": _DummyImage,
        "StringVar": StringVar, "IntVar": IntVar, "BooleanVar": BooleanVar,
        "DoubleVar": DoubleVar, "Variable": _Var,
        "END": "end", "LEFT": "left", "RIGHT": "right", "TOP": "top",
        "BOTTOM": "bottom", "X": "x", "Y": "y", "BOTH": "both", "NSEW": "nsew",
        "W": "w", "E": "e", "N": "n", "S": "s", "NW": "nw", "NE": "ne",
        "SW": "sw", "SE": "se", "HORIZONTAL": "horizontal",
        "VERTICAL": "vertical", "DISABLED": "disabled", "NORMAL": "normal",
        "ACTIVE": "active", "INSERT": "insert", "SEL": "sel",
        "ANCHOR": "anchor", "CENTER": "center", "WORD": "word",
        "CHAR": "char", "MULTIPLE": "multiple", "EXTENDED": "extended",
        "SINGLE": "single", "BROWSE": "browse", "NONE": "none",
        "RAISED": "raised", "SUNKEN": "sunken", "FLAT": "flat",
        "GROOVE": "groove", "RIDGE": "ridge", "SOLID": "solid",
        "Message": Label, "messagebox": None, "filedialog": None,
    })
    ttk = types.ModuleType("tkinter.ttk")
    ttk.__dict__.update({
        "Frame": Frame, "Label": Label, "Button": Button, "Entry": Entry,
        "Combobox": Combobox, "Notebook": Notebook, "Treeview": Treeview,
        "Scrollbar": Scrollbar, "Checkbutton": Checkbutton,
        "Radiobutton": Radiobutton, "LabelFrame": LabelFrame, "Style": Style,
        "Progressbar": Widget, "Separator": Widget, "Sizegrip": Widget,
        "Panedwindow": Widget, "PanedWindow": Widget, "Scale": Scale,
        "Spinbox": Spinbox, "Menubutton": Widget, "OptionMenu": Widget,
        "ScrollableFrame": Widget,
    })
    messagebox = types.ModuleType("tkinter.messagebox")
    calls = []

    def _box(kind):
        def handler(title=None, message=None, **kwargs):
            calls.append((kind, title, message))
            return True if kind in ("askyesno", "askokcancel", "askretrycancel") else None
        return handler

    for kind in ("showinfo", "showwarning", "showerror", "askquestion",
                 "askyesno", "askokcancel", "askretrycancel", "askyesnocancel"):
        setattr(messagebox, kind, _box(kind))
    messagebox.calls = calls

    filedialog = types.ModuleType("tkinter.filedialog")
    filedialog.askopenfilename = lambda *a, **k: ""
    filedialog.asksaveasfilename = lambda *a, **k: ""
    filedialog.askdirectory = lambda *a, **k: ""

    simpledialog = types.ModuleType("tkinter.simpledialog")
    simpledialog.askstring = lambda *a, **k: ""
    simpledialog.askinteger = lambda *a, **k: 0

    scrolledtext = types.ModuleType("tkinter.scrolledtext")
    scrolledtext.ScrolledText = Text

    font = types.ModuleType("tkinter.font")
    font.Font = Widget
    font.nametofont = lambda *a, **k: Widget()
    font.families = lambda *a, **k: ()

    constants = types.ModuleType("tkinter.constants")
    for name, value in list(tk.__dict__.items()):
        if name.isupper():
            setattr(constants, name, value)

    tk.ttk = ttk
    tk.messagebox = messagebox
    tk.filedialog = filedialog
    tk.simpledialog = simpledialog
    tk.scrolledtext = scrolledtext
    tk.font = font
    tk.constants = constants

    modules = {
        "tkinter": tk, "tkinter.ttk": ttk, "tkinter.messagebox": messagebox,
        "tkinter.filedialog": filedialog, "tkinter.simpledialog": simpledialog,
        "tkinter.scrolledtext": scrolledtext, "tkinter.font": font,
        "tkinter.constants": constants,
    }
    sys.modules.update(modules)
    tk.messagebox.calls = calls
    return tk


def install():
    return _install()
