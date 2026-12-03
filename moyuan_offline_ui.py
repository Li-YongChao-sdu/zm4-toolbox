"""Tk controls for the isolated portable replay engine."""
from pathlib import Path
import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox


def build_panel(app, parent):
    from moyuan_offline import run, validate_seeds
    frame = ttk.LabelFrame(parent, text='本地离线模拟 · JSON录像', padding=10)
    frame.pack(fill='x', pady=12)
    frame.columnconfigure(1, weight=1)
    engine = tk.StringVar()
    source = tk.StringVar()
    seeds = tk.StringVar()
    fast = tk.BooleanVar(value=True)
    status = tk.StringVar(value='选择完整便携版目录和单局JSON；留空种子即使用录像原种子。')
    messages = queue.Queue()
    stop_event = threading.Event()
    state = {'running': False, 'folder': None, 'closed': False}

    def button(parent, **kwargs):
        widget = ttk.Button(parent, **kwargs)
        widget.daily_hidden = True  # Offline experiments must never become daily tasks.
        return widget

    def choose_engine():
        chosen = filedialog.askdirectory(title='选择含“程序”文件夹的便携版目录', parent=app.root)
        if chosen:
            engine.set(chosen)

    def choose_json():
        chosen = filedialog.askopenfilename(title='选择单局录像JSON', filetypes=[('JSON录像', '*.json')], parent=app.root)
        if chosen:
            source.set(chosen)

    for row, (label, variable, choose) in enumerate((('便携版目录', engine, choose_engine), ('录像JSON', source, choose_json))):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky='w', pady=4)
        ttk.Entry(frame, textvariable=variable).grid(row=row, column=1, sticky='ew', padx=6)
        button(frame, text='浏览', command=choose).grid(row=row, column=2)
    ttk.Label(frame, text='种子（可选）').grid(row=2, column=0, sticky='w', pady=4)
    ttk.Entry(frame, textvariable=seeds).grid(row=2, column=1, columnspan=2, sticky='ew', padx=6)
    ttk.Label(frame, text='多个种子用英文逗号分隔，最多10局，逐局运行。沿用录像结束帧，不补写结束后的操作。\n'
              '旧JSON目前支持第四届大鹏九层 cg1_20261019_1 单人录像；也支持同版本的原生入场JSON。\n'
              '旧录像属于跨版本模拟，尚未验证与官方同种子逐帧一致。不会登录账号或提交线上奖励。',
              wraplength=650, justify='left').grid(row=3, column=0, columnspan=3, sticky='w', pady=8)
    actions = ttk.Frame(frame)
    actions.grid(row=4, column=0, columnspan=3, sticky='w')
    ttk.Checkbutton(actions, text='快速推进（取消则普通模式）', variable=fast).pack(side='left', padx=(0, 8))
    log = tk.Text(frame, height=8, width=70, wrap='word', state='disabled')
    log.grid(row=6, column=0, columnspan=3, sticky='ew', pady=5)
    ttk.Label(frame, textvariable=status, wraplength=650).grid(row=5, column=0, columnspan=3, sticky='w', pady=6)

    def start():
        if state['running']:
            return
        try:
            folder, file = engine.get().strip(), source.get().strip()
            if not folder or not file:
                raise ValueError('请先选择便携版目录和录像JSON。')
            text = seeds.get().strip()
            selected = validate_seeds([int(s.strip()) for s in text.split(',')]) if text else None
            selected_mode = 'fast' if fast.get() else 'normal'
        except ValueError as error:
            messagebox.showerror('无法开始', str(error), parent=app.root)
            return
        state['running'] = True
        stop_event.clear()
        start_button.configure(state='disabled')
        stop_button.configure(state='normal')
        status.set('正在启动本地模拟……')

        def worker():
            try:
                result = run(folder, file, selected, lambda text: messages.put(('log', text)), stop_event, mode=selected_mode)
                messages.put(('result', result))
            except Exception as error:
                messages.put(('error', str(error)))
            finally:
                messages.put(('done', None))
        threading.Thread(target=worker, daemon=True, name='moyuan-offline').start()

    def stop():
        stop_event.set()
        stop_button.configure(state='disabled')
        status.set('已请求停止；当前局结束后停止，不再启动下一局。')

    def open_results():
        if state['folder']:
            try:
                os.startfile(str(Path(state['folder'])))
            except OSError as error:
                messagebox.showerror('打开失败', str(error), parent=app.root)

    start_button = button(actions, text='运行本地模拟', command=start)
    start_button.pack(side='left', padx=(0, 8))
    stop_button = button(actions, text='本局结束后停止', command=stop, state='disabled')
    stop_button.pack(side='left', padx=(0, 8))
    result_button = button(actions, text='打开本次结果', command=open_results, state='disabled')
    result_button.pack(side='left')

    def poll():
        if state['closed']:
            return
        try:
            while True:
                kind, value = messages.get_nowait()
                if kind in ('log', 'error'):
                    log.configure(state='normal')
                    log.insert('end', value + '\n')
                    log.see('end')
                    log.configure(state='disabled')
                    status.set(value)
                elif kind == 'result':
                    state['folder'] = value['directory']
                    result_button.configure(state='normal')
                elif kind == 'done':
                    state['running'] = False
                    start_button.configure(state='normal')
                    stop_button.configure(state='disabled')
        except queue.Empty:
            pass
        frame.after(150, poll)

    def destroyed(event):
        if event.widget == frame:
            state['closed'] = True
            stop_event.set()
    frame.bind('<Destroy>', destroyed, add='+')
    frame.after(150, poll)
