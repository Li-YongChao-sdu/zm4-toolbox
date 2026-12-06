import json
from pathlib import Path
import sys, tempfile
from types import SimpleNamespace
import unittest
import tkinter as tk
from tkinter import ttk
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import my_daily as daily

class ExpiredActivities(unittest.TestCase):
    def setUp(self):
        self.root=tk.Tk(); self.root.withdraw()
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'favorites.json'
        self.expired=False
        book=ttk.Notebook(self.root)
        limited=ttk.Frame(book); book.add(limited,text='限时活动')
        events=ttk.Notebook(limited)
        event=ttk.Frame(events); events.add(event,text='缉妖令')
        button=ttk.Button(event,text='运行一次'); button.pack()
        normal=ttk.Frame(book); book.add(normal,text='日常助手')
        work=ttk.Button(normal,text='执行普通任务'); work.pack()
        self.events,self.event=events,event
        self.calls=[]
        self.app=SimpleNamespace(root=self.root,notebook=book,btn_event=button,btn_work=work,
            _limited_config_expired=lambda title:self.expired and title=='缉妖令',
            _start_quick_queue=lambda items,source:self.calls.append(items) or True)
        self.tasks=(('jiyao','缉妖令','run_event','btn_event'),('work','普通任务','run_work','btn_work'))
    def tearDown(self):
        self.root.destroy(); self.tmp.cleanup()
    def keys(self):
        return {entry.key for node in daily.walk_nodes(daily.discover_tree(self.app,self.tasks)) for entry in node['entries']}
    def test_expired_hidden_quick_task_not_reintroduced_by_fallback(self):
        self.expired=True; self.events.hide(self.event)
        self.assertNotIn('jiyao',self.keys()); self.assertIn('work',self.keys())
    def test_shown_expired_page_not_collectible(self):
        self.events.tab(self.event,text='缉妖令（已过期）')
        self.assertNotIn('jiyao',self.keys())
    def test_configuration_deadline_works_without_title_update(self):
        self.expired=True
        self.assertNotIn('jiyao',self.keys())
    def test_active_task_remains_available(self):
        self.assertIn('jiyao',self.keys())
    def test_refresh_removes_existing_favorite_checked_state_and_disk_entry(self):
        self.path.write_text(json.dumps({'favorites':['jiyao','work'],'checked':['jiyao','work']}),encoding='utf-8')
        window=daily.MyDailyWindow(self.app,self.tasks,self.path)
        self.expired=True
        window.refresh_catalog()
        self.assertEqual(window.favorites,['work']); self.assertNotIn('jiyao',window.check_vars)
        saved=json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(saved,{'favorites':['work'],'checked':['work']})
    def test_execute_rechecks_expired_cached_favorite(self):
        self.path.write_text(json.dumps({'favorites':['jiyao','work'],'checked':['jiyao','work']}),encoding='utf-8')
        window=daily.MyDailyWindow(self.app,self.tasks,self.path)
        self.expired=True
        window.execute(['jiyao','work'],quit_after=True)
        self.assertEqual([item[0] for item in self.calls[0]],['work'])
    def test_old_favorite_file_cleaned_on_initial_load(self):
        self.expired=True
        self.path.write_text(json.dumps({'favorites':['jiyao','work'],'checked':['jiyao','work']}),encoding='utf-8')
        window=daily.MyDailyWindow(self.app,self.tasks,self.path)
        self.assertEqual(window.favorites,['work'])
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['favorites'],['work'])
    def test_expired_item_already_in_queue_is_skipped(self):
        import types
        from unittest.mock import patch
        from test_quick_queue import load_dispatch,Button,Loop
        env,_=load_dispatch()
        called=[]
        app=SimpleNamespace(root=Loop(),_quick_stopping=False,_quick_active=True,
            _quick_queue=[self.tasks[0]],QUICK_PREPARE={},run_event=lambda:called.append(1),
            btn_event=Button(),btn_quick_run=Button(),btn_quick_stop=Button(),lbl_quick_status=Button(),
            _log=lambda *a:None,_quick_tag=lambda:'test',_quick_begin_item=lambda *a:None,
            _quick_end_item=lambda *a:None,_quick_restore_msgbox=lambda:None,_quick_report=lambda:None)
        app._quick_next=types.MethodType(env['_quick_next'],app)
        with patch('my_daily.button_activity_expired',return_value=True):
            app._quick_next(); app.root.drain()
        self.assertEqual(called,[])
        self.assertFalse(app._quick_active)

if __name__=='__main__':unittest.main()
