import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
import tempfile
import json
from weekend_daily import reset_once,WeekendDailyWindow

SCENE={'user':{'gem':15,'usedGem':100},'curRecord':{'p1':{'level':126}}}
FRIDAY=datetime(2026,12,11,12,tzinfo=timezone(timedelta(hours=8)))
class Flow:
    def __init__(self,used=None,reject=False):self.used=list(used or []);self.calls=[];self.reject=reject
    def request(self,route,payload,**kw):
        self.calls.append((route,payload))
        if route.endswith('returnTime'):
            if self.reject:return {'code':500,'error':'拒绝'}
            self.used.append(payload['id'])
        return {'code':200,'timeGift':{'returnTimeList':list(self.used)}}
class Tests(unittest.TestCase):
    def test_special_followups_do_not_mix(self):
        w=WeekendDailyWindow.__new__(WeekendDailyWindow)
        w.entries={k:SimpleNamespace(key=k) for k in ('special_dizang','special_xukong')}
        self.assertEqual([e.key for e in w.followup_candidates(14)],['special_dizang'])
        self.assertEqual([e.key for e in w.followup_candidates(19)],['special_xukong'])
    def test_theme_default_only_when_binding_is_missing(self):
        window=WeekendDailyWindow.__new__(WeekendDailyWindow)
        window.profile=lambda:'test'
        window.bindings={'test':{}}
        action=SimpleNamespace(key='theme')
        window.followup_candidates=lambda rid:[action]
        self.assertEqual(window.binding(10),'theme')
        self.assertNotIn('10',window.bindings['test'])
        window.bindings['test']['10']=''
        self.assertEqual(window.binding(10),'')
        window.bindings['test']['10']='custom'
        self.assertEqual(window.binding(10),'custom')
        self.assertEqual(window.binding(13),'')
        window.bindings={'test':{}}
        window.followup_candidates=lambda rid:[]
        self.assertEqual(window.binding(10),'')
        window.followup_candidates=lambda rid:[action,SimpleNamespace(key='other')]
        self.assertEqual(window.binding(10),'')
    def test_query_reset_query_order(self):
        flow=Flow();reset_once(flow,SCENE,13,80,FRIDAY)
        self.assertEqual([r.split('.')[-1] for r,p in flow.calls],['getTimeGiftInfo','returnTime','getTimeGiftInfo'])
        self.assertEqual(flow.calls[1][1],{'id':13})
    def test_weekday_does_not_send_reset(self):
        flow=Flow()
        with self.assertRaises(RuntimeError):reset_once(flow,SCENE,13,80,FRIDAY.replace(day=8))
        self.assertEqual(len(flow.calls),1)
    def test_already_reset_or_quota_full_does_not_resend(self):
        for used in ([13],[1,2,3,4]):
            flow=Flow(used)
            with self.assertRaises(RuntimeError):reset_once(flow,SCENE,13,80,FRIDAY)
            self.assertEqual(len(flow.calls),1)
    def test_level_gate(self):
        flow=Flow()
        with self.assertRaises(RuntimeError):reset_once(flow,SCENE,13,130,FRIDAY)
        self.assertEqual(len(flow.calls),1)
    def test_rejection_not_retried(self):
        flow=Flow(reject=True)
        with self.assertRaises(RuntimeError):reset_once(flow,SCENE,13,80,FRIDAY)
        self.assertEqual(len(flow.calls),2)
    def test_unknown_state_blocks(self):
        flow=SimpleNamespace(request=lambda *a,**k:{'code':200})
        with self.assertRaises(RuntimeError):reset_once(flow,SCENE,13,80,FRIDAY)
    def test_followup_only_after_reset_and_refresh_not_on_failure_or_stop(self):
        from unittest.mock import patch
        from weekend_daily import ResetTask
        for fail,stop in ((False,False),(True,False),(False,True)):
            events=[];client=object()
            flow=SimpleNamespace(disconnect=lambda:events.append('disconnect'),request=lambda *a,**k:{'code':200})
            def connect(*a,**k):events.append('connect');return flow,{},SCENE
            app=SimpleNamespace(client=client,current_save={'index':3},root=SimpleNamespace(after=lambda delay,fn:fn()),
                _ensure_login=lambda:True,_connect_and_enter=connect,_log=lambda *a:None,
                _quick_queue=[],_quick_active=True,_quick_stopping=stop)
            follow=SimpleNamespace(key='follow',page='其他',label='后续任务',queue_item='batch3')
            owner=SimpleNamespace(app=app,binding=lambda rid:'follow',entries={'follow':follow},followup_candidates=lambda rid:[follow],pending_followups=[],successful_resets=set())
            button=SimpleNamespace(config=lambda **kw:None)
            class Thread:
                def __init__(self,target,**kw):self.target=target
                def start(self):self.target()
            def reset(*a):
                events.append('reset')
                if fail:raise RuntimeError('拒绝')
            with patch('weekend_daily.threading.Thread',Thread),patch('weekend_daily.reset_once',reset):
                ResetTask(owner,13,'空桑谷',80,button).run()
            self.assertEqual(app._quick_queue,[])
            self.assertEqual(owner.pending_followups,[] if fail or stop else [follow])
            self.assertEqual(events.count('connect'),1 if fail else 2)
    def test_candidates_follow_complete_reset_page_mapping(self):
        window=WeekendDailyWindow.__new__(WeekendDailyWindow)
        mapping={2:('坐骑副本','悲鸣冰川','冰封层'),3:('坐骑副本','悲鸣冰川','水岩层'),
                 4:('坐骑副本','冰川（熔岩层）'),11:('坐骑副本','枯焰流沙'),
                 12:('坐骑副本','迷雾沮泽'),16:('坐骑副本','丰花原野'),
                 13:('宠物装备副本','空桑谷'),15:('宠物装备副本','月华境'),17:('宠物装备副本','云隐渊'),
                 7:('日常任务',),18:('日常助手2','太古秘境')}
        window.app=SimpleNamespace(_TIMEBOAT_PAGE_MAP=mapping)
        window.entries={key:SimpleNamespace(key=key,page=page,label='任务批量接取3' if key=='daily' else key) for key,page in
            (('mount','坐骑副本'),('pet','宠物装备副本'),('daily','日常任务'),('ancient','太古秘境'),
             ('fish','深海垂钓'),('collect','骑装加速养成'))}
        window._page_chain=lambda key:[]
        for rid in (2,3,4,11,12,16):self.assertEqual([e.key for e in window.followup_candidates(rid)],['mount'])
        for rid in (13,15,17):self.assertEqual([e.key for e in window.followup_candidates(rid)],['pet'])
        self.assertEqual([e.key for e in window.followup_candidates(7)],['daily'])
        self.assertEqual([e.key for e in window.followup_candidates(18)],['ancient'])
        self.assertEqual(window.followup_candidates(999),[])

    def test_weekend_window_build_and_independent_favorites(self):
        root=tk.Tk();root.withdraw()
        try:
            book=ttk.Notebook(root);page=ttk.Frame(book);book.add(page,text='日常助手')
            button=ttk.Button(page,text='普通任务');button.pack()
            mount=ttk.Frame(book);book.add(mount,text='坐骑副本')
            ttk.Button(mount,text='坐骑副本批量3').pack()
            daily=ttk.Frame(book);book.add(daily,text='日常任务')
            ttk.Button(daily,text='任务批量接取3').pack()
            pet=ttk.Frame(book);book.add(pet,text='宠物装备副本')
            ttk.Button(pet,text='宠物副本批量3').pack()
            theme=ttk.Frame(book);book.add(theme,text='主题挑战')
            ttk.Button(theme,text='执行选中关卡').pack()
            opened=[]
            app=SimpleNamespace(root=root,notebook=book,timeboat_items=[(13,'空桑谷',1,80),(7,'日常任务',2,20),(4,'熔岩层',1,44),(10,'主题挑战',1,40)],
                _TIMEBOAT_PAGE_MAP={4:('坐骑副本','冰川（熔岩层）'),7:('日常任务',),13:('宠物装备副本','空桑谷'),10:('日常助手2','主题挑战')},_open_timeboat_settings=opened.append,
                client=SimpleNamespace(uid=123),current_save={'index':3},btn_quick_stop=ttk.Button(root,state='disabled'),
                btn_task=button,_quick_stop=lambda:None,lbl_status=ttk.Label(root,text='test'),
                save_var=tk.StringVar(root,value='3'),lbl_quick_status=ttk.Label(root,text='空闲'))
            with tempfile.TemporaryDirectory() as tmp:
                window=WeekendDailyWindow(app,[('work','普通任务','run','btn_task')],Path(tmp)/'my_daily_weekend_favorites.json')
                window.open();root.update_idletasks()
                self.assertIn('weekend_reset_13',window.entries)
                self.assertIn('weekend_reset_7',window.entries)
                self.assertEqual(window.favorites,[])
                self.assertFalse(window.SUPPORT_SCHEDULE)
                self.assertEqual(window.profile(),'123::3')
                self.assertEqual(window.binding(13),'')
                window.open_settings('weekend_reset_4'); root.update_idletasks()
                dialog=next(w for w in window.window.winfo_children() if isinstance(w,tk.Toplevel))
                combo=next(w for w in dialog.winfo_children() if isinstance(w,ttk.Combobox))
                self.assertEqual(list(combo.cget('values')),['仅重置，不自动执行','坐骑副本 / 坐骑副本批量3'])
                jump=next(w for w in dialog.winfo_children() if isinstance(w,ttk.Button) and str(w.cget('text')).startswith('打开对应关卡设置'))
                jump.invoke(); self.assertEqual(opened,[4]);dialog.destroy()
                window.open_settings('weekend_reset_7');root.update_idletasks()
                dialog=next(w for w in window.window.winfo_children() if isinstance(w,tk.Toplevel))
                combo=next(w for w in dialog.winfo_children() if isinstance(w,ttk.Combobox))
                self.assertEqual(list(combo.cget('values')),['仅重置，不自动执行','日常任务 / 任务批量接取3'])
                combo.current(1)
                next(w for w in dialog.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='保存周末设置').invoke()
                self.assertEqual(window.entries[window.binding(7)].label,'任务批量接取3')
                mount_key=window.followup_candidates(4)[0].key
                pet_key=window.followup_candidates(13)[0].key
                window.bindings['123::3']['4']=mount_key
                window.bindings['123::3']['13']=pet_key
                window.bindings['123::3']['_workflow']={'accept_batches':[1,2],'claim':False}
                window.bindings['123::3'].pop('_claim_after_resets',None)
                window.favorites=['weekend_reset_13','weekend_reset_7','weekend_reset_4']
                for key in window.favorites:window.check_vars[key].set(True)
                window.open_workflow_settings();root.update_idletasks()
                flow_dialog=next(w for w in window.window.winfo_children() if isinstance(w,tk.Toplevel))
                self.assertFalse(any(isinstance(w,ttk.Checkbutton) for w in flow_dialog.winfo_children()))
                listing=next(w for w in flow_dialog.winfo_children() if isinstance(w,tk.Listbox))
                accept_label='日常任务 / 任务批量接取3（固定：副本前）'
                self.assertEqual(list(listing.get(0,tk.END)),[accept_label,'宠物装备副本 / 宠物副本批量3','坐骑副本 / 坐骑副本批量3'])
                bar=next(w for w in flow_dialog.winfo_children() if isinstance(w,ttk.Frame))
                # The visible acceptance row cannot be moved behind a dungeon.
                next(w for w in bar.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='下移').invoke()
                self.assertEqual(listing.get(0),accept_label)
                listing.selection_clear(0,tk.END);listing.selection_set(1)
                next(w for w in bar.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='下移').invoke()
                self.assertEqual(listing.get(1),'坐骑副本 / 坐骑副本批量3')
                next(w for w in flow_dialog.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='保存路由顺序').invoke()
                self.assertEqual(window.bindings['123::3']['_workflow'],{'route_order':[mount_key,pet_key]})
                self.assertFalse(window.claim_after_resets())
                # A configured but unchecked reset must disappear from the flow list.
                window.check_vars['weekend_reset_4'].set(False)
                window.open_workflow_settings();root.update_idletasks()
                flow_dialog=next(w for w in window.window.winfo_children() if isinstance(w,tk.Toplevel))
                listing=next(w for w in flow_dialog.winfo_children() if isinstance(w,tk.Listbox))
                self.assertEqual(list(listing.get(0,tk.END)),[accept_label,'宠物装备副本 / 宠物副本批量3'])
                self.assertEqual(window.binding(4),mount_key)
                next(w for w in flow_dialog.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='保存路由顺序').invoke()
                self.assertEqual(window.bindings['123::3']['_workflow'],{'route_order':[mount_key,pet_key]})
                window.bindings['123::3']['7']=''
                window.open_workflow_settings();root.update_idletasks()
                flow_dialog=next(w for w in window.window.winfo_children() if isinstance(w,tk.Toplevel))
                self.assertTrue(any(isinstance(w,ttk.Label) and '日常任务接取：未配置' in str(w.cget('text')) for w in flow_dialog.winfo_children()))
                flow_dialog.destroy()
                # No selected resets means an empty flow; ordinary tasks are not added.
                for key in window.favorites:window.check_vars[key].set(False)
                window.open_workflow_settings();root.update_idletasks()
                flow_dialog=next(w for w in window.window.winfo_children() if isinstance(w,tk.Toplevel))
                listing=next(w for w in flow_dialog.winfo_children() if isinstance(w,tk.Listbox))
                self.assertEqual(listing.size(),0)
                labels=[str(w.cget('text')) for w in flow_dialog.winfo_children() if isinstance(w,ttk.Label)]
                self.assertTrue(any('尚未勾选时光之舟重置项' in text for text in labels))
                self.assertFalse(any('日常任务接取：未配置' in text for text in labels))
                flow_dialog.destroy()
                # Supplementary dungeons are configured with reset-daily, not flow ordering.
                window.open_settings('weekend_reset_7');root.update_idletasks()
                dialog=next(w for w in window.window.winfo_children() if isinstance(w,tk.Toplevel))
                next(w for w in dialog.winfo_children() if isinstance(w,ttk.Combobox)).current(1)
                box=next(w for w in dialog.winfo_children() if isinstance(w,ttk.LabelFrame))
                picks=[w for w in box.winfo_children() if isinstance(w,ttk.Checkbutton)]
                self.assertEqual([str(w.cget('text')) for w in picks],['坐骑副本 / 坐骑副本批量3','宠物装备副本 / 宠物副本批量3'])
                picks[1].invoke()
                next(w for w in dialog.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='保存周末设置').invoke()
                self.assertEqual([e.key for e in window.configured_extras()],[pet_key])
                self.assertEqual(json.loads(window.binding_path.read_text(encoding='utf-8'))['123::3']['_extra_routes'],[pet_key])
                app.current_save={'index':4}
                self.assertEqual(window.configured_extras(),[])
                app.current_save={'index':3}
                window.check_vars['weekend_reset_7'].set(True)
                window.open_workflow_settings();root.update_idletasks()
                flow_dialog=next(w for w in window.window.winfo_children() if isinstance(w,tk.Toplevel))
                listing=next(w for w in flow_dialog.winfo_children() if isinstance(w,tk.Listbox))
                self.assertEqual(list(listing.get(0,tk.END)),[accept_label,'宠物装备副本 / 宠物副本批量3（补充，不重置）'])
                self.assertEqual([e.key for e in window.order_candidates()].count(pet_key),1)
                flow_dialog.destroy()
                window.check_vars['weekend_reset_7'].set(False)
                self.assertEqual(window.order_candidates(),[])
                window.open_settings('weekend_reset_10');root.update_idletasks()
                dialog=next(w for w in window.window.winfo_children() if isinstance(w,tk.Toplevel))
                combo=next(w for w in dialog.winfo_children() if isinstance(w,ttk.Combobox))
                self.assertEqual(combo.current(),1)
                self.assertIn('主题挑战',combo.get())
                combo.current(0)
                next(w for w in dialog.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='保存周末设置').invoke()
                self.assertEqual(window.binding(10),'')
                window.window.destroy()
        finally:root.destroy()

if __name__=='__main__':unittest.main()
