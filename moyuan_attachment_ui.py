"""Open the separately distributed Moyuan research attachment."""
from pathlib import Path
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox


def attachment_directory():
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    roots = [base] if getattr(sys, "frozen", False) else [base, base.parent]
    candidates = []
    for root in roots:
        candidates.append(root / "独立附件" / "魔渊回放研究室_v5950ef")
        candidates.append(root / "独立附件" / "魔渊回放研究室_附件")
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


def build_panel(app, parent):
    folder = attachment_directory()
    guide = "README.md" if (folder / "README.md").exists() else "开始前必读.md"
    ttk.Label(parent, text="魔渊第九层录像研究室 · 独立附件（最新版 v5950ef）",
              font=("Microsoft YaHei", 12, "bold")).pack(anchor="w", pady=(8, 12))
    ttk.Label(parent, text="新版流程：Fiddler 替换 v5950ef.swf → 游戏内批量读取榜单 → 导出自身快照 → "
              "网页筛选/同种子A/B对照/技能觉醒对比 → 导出回放或实战操作 → 游戏内运行。\n"
              "附件独立运行，工具箱登录不会自动传入附件；仅支持 v5950ef 本期第九层，角色和心法必须与操作来源一致。\n"
              "支持自定义属性、同种子对照、直接导出实战操作、多打法随机抽取、实战操作随机抖动/无效按键多变体与同操作复刻标记/去重、420帧超时自动点返回进失败页，以及内置打法文件夹（7个角色心法包、共210种打法）。",
              wraplength=680, justify="left").pack(anchor="w", pady=8)

    def open_item(relative=None):
        target = folder / relative if relative else folder
        if not target.exists():
            messagebox.showerror("附件未找到", "请将完整附件目录放在工具箱旁：\n%s\n\n缺少：%s" % (folder, target), parent=app.root)
            return
        try:
            os.startfile(str(target))
        except OSError as error:
            messagebox.showerror("打开附件失败", str(error), parent=app.root)

    actions = ttk.Frame(parent)
    actions.pack(fill="x", pady=10)
    for column, (title, relative) in enumerate((("打开研究室网页", "研究室.html"), ("查看完整流程", guide), ("打开附件文件夹", None))):
        ttk.Button(actions, text=title, command=lambda name=relative: open_item(name)).grid(row=column // 2, column=column % 2, sticky="w", padx=(0, 12), pady=5)
    ttk.Label(parent, text="游戏内使用：\n"
              "• 本地回放：导入回放/实战JSON → 回放连测开关 → 导出批量结果；不会提交战绩。\n"
              "• 实战打法：导入单打法或多打法随机包 → F8 实战持续预备 → 手动进入单人魔渊第九层。\n"
              "• 每次实战会从所选包内随机抽一种操作；F7 自动重新挑战默认开启，成功自动停止；F9/实战急停可随时停止并松键。",
              wraplength=680, justify="left").pack(anchor="w", pady=8)
    ttk.Label(parent, text="附件位置（可选中复制）：").pack(anchor="w", pady=(12, 3))
    path_text = tk.StringVar(value=str(folder))
    ttk.Entry(parent, textvariable=path_text, state="readonly").pack(fill="x", pady=3)
