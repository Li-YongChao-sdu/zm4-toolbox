import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
from weekend_workflow import split_actions,ContinuePlan,RefreshGate,BoundTask,BudgetGate,acceptance_groups,check_reset_budget

def entry(key,page,label):return NS(key=key,page=page,label=label,button=NS(),queue_item=NS(run=lambda:None))
class Button:
    def config(self,**kw):pass
class Tests(unittest.TestCase):
    def test_unconfigured_theme_runs_only_after_successful_reset(self):
        from weekend_daily import WeekendDailyWindow,ResetTask
        class Thread:
            def __init__(self,target,**kw):self.target=target
            def start(self):self.target()
        for fails in (False,True):
            self.setUp()
            ran=[]
            theme=entry('theme','主题挑战','执行选中关卡')
            theme.queue_item=NS(run=lambda:ran.append('theme'))
            window=WeekendDailyWindow.__new__(WeekendDailyWindow)
            window.app=self.app;window.profile=lambda:'test';window.bindings={}
            window.entries={'theme':theme,'claim':self.claim}
            window.followup_candidates=lambda rid:[theme] if rid==10 else []
            window.pending_followups=[];window.successful_resets=set()
            window.flow_identity=(self.client,3)
            self.app._ensure_login=lambda:True;self.app._quick_active=True
            scene={'user':{'gem':15,'usedGem':100},'curRecord':{'p1':{'level':126}}}
            flow=NS(disconnect=lambda:None,request=lambda *a,**kw:{'code':200})
            self.app._connect_and_enter=lambda *a,**kw:(flow,{},scene)
            with patch('weekend_daily.threading.Thread',Thread),patch('weekend_daily.reset_once',side_effect=RuntimeError('拒绝') if fails else None),patch('tkinter.ttk.Button',lambda *a,**k:Button()):
                ResetTask(window,10,'主题挑战',40,Button()).run()
                ContinuePlan(window,[],[],True).run()
            self.assertEqual([x.key for x in self.app._quick_queue if isinstance(x,BoundTask)],[] if fails else ['theme','claim'])
            if not fails:self.app._quick_queue[0].run()
            self.assertEqual(ran,[] if fails else ['theme'])
    def setUp(self):
        self.client=object()
        self.app=NS(client=self.client,current_save={'index':3},root=NS(after=lambda delay,fn:fn()),
            _quick_queue=[],_quick_stopping=False,_log=lambda *a:None,_daily_task_batch_ids=lambda g:[100+g])
        self.accept=entry('accept3','日常任务','任务批量接取3')
        self.pet=entry('pet3','宠物装备副本','宠物副本批量3')
        self.mount=entry('mount3','坐骑副本','坐骑副本批量3')
        self.claim=entry('claim','日常任务','一键领取已完成任务')
        self.owner=NS(app=self.app,flow_identity=(self.client,3),pending_followups=[],successful_resets=set(),entries={'claim':self.claim})
    def expand(self,pending,regular=(),override=None,claim=True,success=True):
        self.owner.pending_followups=pending
        self.owner.successful_resets={7,13,4} if success else set()
        with patch('tkinter.ttk.Button',lambda *a,**k:Button()):
            ContinuePlan(self.owner,list(regular),override,claim).run()
        return self.app._quick_queue
    def test_bad_favorite_order_is_compiled_to_accept_fight_refresh_claim(self):
        q=self.expand([self.pet,self.mount,self.accept])
        self.assertEqual([x.label for x in q],[self.accept.label,'刷新并核验日常任务已接取',self.pet.label,self.mount.label,'刷新日常任务状态',self.claim.label])
    def test_same_batch_from_several_resets_only_runs_once(self):
        q=self.expand([self.pet,self.accept,self.pet],[self.pet])
        self.assertEqual(sum(x.key=='pet3' for x in q),1)
    def test_fishing_claim_remains_after_fights(self):
        fish=entry('fish','深海垂钓','领取已完成任务及进度鱼钩')
        q=self.expand([fish,self.accept,self.pet])
        labels=[e.key for e in q]
        self.assertLess(labels.index('pet3'),labels.index('fish'))
        self.assertLess(labels.index('fish'),labels.index('claim'))
    def test_window_finishes_all_ordinary_tail_before_reset_round(self):
        from weekend_daily import WeekendDailyWindow
        window=WeekendDailyWindow.__new__(WeekendDailyWindow)
        window.app=self.app
        window._busy=lambda:False
        window.refresh_catalog=lambda:None
        window.profile=lambda:'test'
        window.bindings={'test':{'_workflow':{'accept_batches':[1,3],'claim':True}}}
        old=entry('accept1','日常任务','任务批量接取1')
        fish=entry('page:深海垂钓|领取已完成任务及进度鱼钩','深海垂钓','领取已完成任务及进度鱼钩')
        claim=entry('page:日常任务|一键领取已完成任务','日常任务','一键领取已完成任务')
        live=entry('page:日常助手|领取活跃度奖励','日常助手','领取活跃度奖励')
        resets=[NS(key='weekend_reset_'+str(r),queue_item=NS(rid=r)) for r in (4,13,7)]
        window.entries={e.key:e for e in [self.accept,old,self.pet,self.mount,claim,fish,live]+resets}
        window.binding=lambda r:{4:'mount3',13:'pet3',7:'accept1'}[r]
        window.followup_candidates=lambda r:[self.accept,old,self.pet,self.mount]
        self.app._ensure_login=lambda:True
        self.app._pet_batch_data=lambda g:{'ids':[2112]}
        self.app._mount_batch_data=lambda g:{'beiming':['bingfeng']}
        self.app._daily_task_batch_ids=lambda g:[100+g]
        captured=[]
        self.app._start_quick_queue=lambda items,source:captured.extend(items) or True
        with patch('tkinter.ttk.Button',lambda *a,**k:Button()):
            # A reset selected first must still wait for ordinary work AND tail rewards.
            window.execute([resets[0].key,live.key,claim.key,fish.key,self.mount.key]+[e.key for e in resets[1:]])
            self.assertEqual([x.key for x in captured[:4]],[self.mount.key,fish.key,claim.key,live.key])
            self.assertIsInstance(captured[4],BudgetGate)
            self.assertEqual([x.rid for x in captured[5:-1]],[4,13,7])
            self.assertIsInstance(captured[-1],ContinuePlan)
            self.assertFalse(hasattr(window,'additional_accepts'))
            window.pending_followups=[self.mount,self.pet,old]
            window.successful_resets={4,13,7}
            captured[-1].run()
        self.assertEqual(self.app._quick_queue[0].key,'accept1')
        # The same dungeon must run again in the reset round, not deduplicate across rounds.
        self.assertEqual(sum(getattr(x,'key',None)==self.mount.key for x in captured+self.app._quick_queue),2)
    def test_legacy_global_accept_cannot_inject_another_batch(self):
        older=entry('accept1','日常任务','任务批量接取1')
        q=self.expand([older,self.pet],override=self.accept)
        self.assertEqual([x.key for x in q if x.key.startswith('accept')],['accept1'])
    def test_accept_group_migration_and_validation(self):
        self.assertEqual(acceptance_groups({'accept_batch':3}),[3])
        self.assertEqual(acceptance_groups({'accept_batches':[3,1,1,2]}),[1,2,3])
        self.assertEqual(acceptance_groups({'accept_batches':[],'accept_batch':3}),[])
        with self.assertRaises(RuntimeError):acceptance_groups({'accept_batches':[4]})
    def test_all_three_accept_groups_run_before_one_verification_gate(self):
        a1=entry('accept1','日常任务','任务批量接取1');a2=entry('accept2','日常任务','任务批量接取2')
        q=self.expand([self.accept,self.pet,a2,a1])
        self.assertEqual([e.key for e in q[:3]],['accept1','accept2','accept3'])
        self.assertEqual(q[3].expected,{101,102,103})
    def test_saved_order_only_reorders_actual_second_round_work(self):
        self.owner.flow_order=['unknown',self.mount.key,self.accept.key,self.pet.key]
        q=self.expand([self.pet,self.accept,self.mount])
        self.assertEqual([x.key for x in q if isinstance(x,BoundTask)],['accept3','mount3','pet3','claim'])
        self.assertFalse(any(x.key=='unknown' for x in q))
    def test_daily_reset_failure_blocks_second_round_dungeons(self):
        self.owner.required_daily_reset=True
        self.assertEqual(self.expand([self.pet],success=False),[])
        self.assertTrue(self.app._quick_stopping)
    def test_no_resets_keeps_original_daily_execution(self):
        from weekend_daily import WeekendDailyWindow
        from my_daily import MyDailyWindow
        window=WeekendDailyWindow.__new__(WeekendDailyWindow)
        window.app=self.app;window._busy=lambda:False;window.refresh_catalog=lambda:None
        window.entries={self.pet.key:self.pet,self.mount.key:self.mount}
        self.app._ensure_login=lambda:True
        with patch.object(MyDailyWindow,'execute') as normal:
            window.execute([self.mount.key,self.pet.key])
        normal.assert_called_once_with([self.mount.key,self.pet.key],quit_after=False)
    def configured_window(self):
        from weekend_daily import WeekendDailyWindow
        window=WeekendDailyWindow.__new__(WeekendDailyWindow)
        window.app=self.app;window._busy=lambda:False;window.refresh_catalog=lambda:None
        window.profile=lambda:'test'
        nightmare=entry('nightmare','噩梦','噩梦副本')
        resets=[NS(key='weekend_reset_'+str(r),queue_item=NS(rid=r)) for r in (7,4)]
        window.entries={e.key:e for e in [self.accept,self.pet,self.mount,self.claim,nightmare]+resets}
        window.bindings={'test':{'7':'accept3','4':'mount3','_extra_routes':['nightmare','pet3']}}
        window.followup_candidates=lambda rid:[self.accept] if rid==7 else [self.mount]
        self.app._ensure_login=lambda:True
        self.app._pet_batch_data=lambda g:{'wan':[7005]}
        self.app._mount_batch_data=lambda g:{'beiming':['bingfeng']}
        captured=[]
        self.app._start_quick_queue=lambda items,source:captured.extend(items) or True
        return window,captured
    def test_extra_dungeons_follow_verified_acceptance_without_new_reset(self):
        window,captured=self.configured_window()
        with patch('tkinter.ttk.Button',lambda *a,**k:Button()):
            window.execute(['weekend_reset_7'])
            self.assertEqual(captured[0].ids,[7])
            self.assertEqual([e.rid for e in captured[1:-1]],[7])
            window.pending_followups=[self.accept];window.successful_resets={7}
            captured[-1].run()
        q=self.app._quick_queue
        self.assertEqual([e.key for e in q if isinstance(e,BoundTask)],['accept3','nightmare','pet3','claim'])
        self.assertIsInstance(q[1],RefreshGate)
        self.assertEqual(q[1].expected,{103})
        self.assertEqual([e.key for e in captured[-1].regular],['nightmare','pet3'])
    def test_extra_batch_is_deduplicated_with_reset_batch(self):
        self.owner.required_daily_reset=True
        q=self.expand([self.accept,self.pet],regular=[self.pet,self.mount])
        self.assertEqual(sum(x.key=='pet3' for x in q),1)
    def test_extras_not_run_without_daily_reset(self):
        window,captured=self.configured_window()
        with patch('tkinter.ttk.Button',lambda *a,**k:Button()):
            window.execute(['weekend_reset_4'])
            self.assertEqual(captured[-1].regular,[])
    def test_empty_or_missing_extra_stops_before_any_reset(self):
        for invalid in ('empty','missing'):
            window,captured=self.configured_window()
            if invalid=='empty':self.app._pet_batch_data=lambda g:{}
            else:window.bindings['test']['_extra_routes']=['missing']
            with patch('tkinter.ttk.Button',lambda *a,**k:Button()):
                window.execute(['weekend_reset_7'])
            self.assertEqual(captured,[])
    def test_failed_daily_reset_does_not_run_extras(self):
        self.owner.required_daily_reset=True
        self.assertEqual(self.expand([],regular=[self.pet],success=False),[])
        self.assertTrue(self.app._quick_stopping)
    def test_successful_reset_without_registered_accept_does_not_run_extras(self):
        self.owner.required_daily_reset=True
        self.assertEqual(self.expand([],regular=[self.pet]),[])
        self.assertTrue(self.app._quick_stopping)
    def test_wanling_extra_uses_existing_pet_batch_levels_and_rounds(self):
        from zm4_toolbox import ToolBoxApp
        data={'wan':[7004,7005],'wan_times':2}
        selected=ToolBoxApp._pet_collect_selection(NS(),batch_data=data)
        self.assertEqual(selected,[(7004,'万灵馆','wanling'),(7005,'万灵馆','wanling')]*2)
        calls=[]
        app=NS(current_save={'index':3},_pet_batch_data=lambda g:data if g==3 else {},
               _do_pet_equip=lambda **kw:calls.append(kw))
        ToolBoxApp._pet_batch_run(app,3)
        self.assertEqual(calls,[{'batch_data':data,'batch_group':3}])
    def test_reset_budget_rejects_excess_remaining_used_and_duplicates(self):
        for used,ids in (([],[1,2,3,4,5]),([1,2],[3,4,5]),([1],[1]),([],[1,1])):
            with self.assertRaises(RuntimeError):check_reset_budget({'timeGift':{'returnTimeList':used}},ids)
        self.assertEqual(check_reset_budget({'timeGift':{'returnTimeList':[1,2]}},[3,4]),2)
    def test_insufficient_server_budget_gate_is_read_only_and_stops_entire_queue(self):
        calls=[]
        flow=NS(disconnect=lambda:None,request=lambda route,*a,**k:calls.append(route) or {'code':200,'timeGift':{'returnTimeList':[1,2]}})
        self.app._connect_and_enter=lambda *a,**kw:(flow,{}, {'user':{'gem':15,'usedGem':100}})
        class Thread:
            def __init__(self,target,**kw):self.target=target
            def start(self):self.target()
        with patch('tkinter.ttk.Button',lambda *a,**k:Button()),patch('weekend_workflow.threading.Thread',Thread):
            BudgetGate(self.owner,[3,4,5]).run()
        self.assertTrue(self.app._quick_stopping)
        self.assertEqual(calls,['scene.playerThirdHandler.getTimeGiftInfo'])
    def test_fifth_reset_checkbox_is_reverted(self):
        from weekend_daily import WeekendDailyWindow
        window=WeekendDailyWindow.__new__(WeekendDailyWindow);window.window=None
        values={str(g):True for g in range(5)}
        window.check_vars={'weekend_reset_'+str(g):NS(get=lambda g=g:values[str(g)],set=lambda v,g=g:values.__setitem__(str(g),v)) for g in range(5)}
        with patch('weekend_daily.messagebox.showwarning'):
            window._check_changed('weekend_reset_4')
        self.assertEqual(sum(values.values()),4)
        self.assertFalse(window.validate_selection(list(window.check_vars),show=False))
    def test_all_failed_resets_do_not_trigger_accept_or_claim(self):
        self.assertEqual(self.expand([],override=self.accept,success=False),[])
    def test_claim_can_be_disabled(self):
        q=self.expand([self.accept,self.pet],claim=False)
        self.assertFalse(any(x.key=='claim' for x in q))
    def test_liveness_remains_after_claim(self):
        live=entry('live','日常助手','领取活跃度奖励')
        self.assertEqual(self.expand([self.accept,self.pet],[live])[-1].key,'live')
    def test_missing_batch_aborts_before_fights(self):
        self.app._daily_task_batch_ids=lambda g:[]
        self.assertEqual(self.expand([self.accept,self.pet]),[])
        self.assertTrue(self.app._quick_stopping)
    def test_identity_change_prevents_followup(self):
        self.app.current_save={'index':4}
        self.assertEqual(self.expand([self.pet]),[])
        self.assertTrue(self.app._quick_stopping)
    def test_bound_task_does_not_run_on_changed_identity(self):
        called=[]; self.pet.queue_item=NS(run=lambda:called.append(1))
        task=BoundTask(self.owner,self.pet);self.app.current_save={'index':4};task.run()
        self.assertEqual(called,[])
    def test_refresh_gate_requires_real_server_acceptance(self):
        for state,stop in (('可接',True),('进行中',False),('可领奖',False),('今日已领',False)):
            self.app._quick_stopping=False
            flow=NS(disconnect=lambda:None)
            self.app._connect_and_enter=lambda *a,**kw:(flow,{}, {'user':{'gem':15,'usedGem':100}})
            self.app._daily_task_make_snapshot=lambda *a:{'states':{103:state}}
            self.app._daily_task_display_snapshot=lambda *a:None
            class Thread:
                def __init__(self,target,**kw):self.target=target
                def start(self):self.target()
            with patch('tkinter.ttk.Button',lambda *a,**k:Button()),patch('weekend_workflow.threading.Thread',Thread):
                RefreshGate(self.owner,[103]).run()
            self.assertEqual(self.app._quick_stopping,stop)

if __name__=='__main__':unittest.main()
