"""Weekend second round runs after ordinary work and all its tail rewards."""
import threading
from toolbox_identity import require_identity
from fishing_activity import points


def acceptance_groups(settings):
    raw = settings.get('accept_batches')
    if raw is None:
        old = settings.get('accept_batch')
        raw = [old] if old else []
    if not isinstance(raw,list) or any(type(g) is not int or g not in (1,2,3) for g in raw):
        raise RuntimeError('日常接取批量配置无效，请重新保存流程设置')
    return sorted(set(raw))


def check_reset_budget(info, ids):
    if not ids or len(ids) != len(set(ids)) or len(ids) > 4:
        raise RuntimeError('每轮须选择1至4个不同重置项')
    used = (info.get('timeGift') or {}).get('returnTimeList')
    if not isinstance(used,list):raise RuntimeError('重置记录缺失，未发送重置')
    used = set(map(int,used))
    if set(ids) & used:raise RuntimeError('所选项目含已重置项，请先取消：%s' % sorted(set(ids)&used))
    remaining = max(0,4-len(used))
    if len(ids) > remaining:raise RuntimeError('服务器本期仅剩%d次，本次选择%d项；请减少勾选，整轮未发送重置' % (remaining,len(ids)))
    return remaining


class BudgetGate:
    def __init__(self,owner,ids):
        self.owner,self.ids=owner,ids
        self.key,self.label='weekend_reset_budget','刷新并核对整轮重置额度'
        from tkinter import ttk
        self.button=ttk.Button(owner.app.root)
    def run(self):
        from datetime import datetime,timezone,timedelta
        from toolbox_identity import IdentityBoundFlow
        from fishing_activity import checked_request
        owner,app=self.owner,self.owner.app
        client,slot=owner.flow_identity
        self.button.config(state='disabled')
        def worker():
            flow=None
            try:
                require_identity(app,client,slot)
                flow,_,scene=app._connect_and_enter(slot,expected_client=client)
                info=checked_request(IdentityBoundFlow(flow,lambda:require_identity(app,client,slot)),points(scene),
                                     'scene.playerThirdHandler.getTimeGiftInfo',{})
                remaining=check_reset_budget(info,self.ids)
                stamp=info.get('serverTime') or scene.get('serverTime')
                now=datetime.fromtimestamp(int(stamp)/1000,timezone(timedelta(hours=8))) if stamp else datetime.now(timezone(timedelta(hours=8)))
                if now.weekday()<4:raise RuntimeError('时光之舟仅周五至周日开放，整轮未发送重置')
                levels={rid:level for rid,_,_,level in app.timeboat_items}
                if any(rid not in levels or int(scene['curRecord']['p1']['level'])<levels[rid] for rid in self.ids):
                    raise RuntimeError('所选重置项有等级不足或配置缺失，整轮未发送重置')
                app._log('[周末流程] 服务器剩余%d次，本轮%d项，额度核对通过' % (remaining,len(self.ids)))
            except Exception as error:
                app._quick_stopping=True;app._log('[周末流程] '+str(error))
            finally:
                if flow:flow.disconnect()
                app.root.after(0,lambda:self.button.config(state='normal'))
        threading.Thread(target=worker,daemon=True).start()


def is_accept(entry):
    return entry.page == '日常任务' and '批量接取' in entry.label


def is_claim(entry):
    return entry.page == '日常任务' and entry.label == '一键领取已完成任务'


def split_actions(entries):
    """Stable partition and de-duplicate shared batches selected by several resets."""
    seen, accepts, work, late, liveness = set(), [], [], [], []
    for entry in entries:
        if entry.key in seen: continue
        seen.add(entry.key)
        if is_claim(entry): continue
        if is_accept(entry): accepts.append(entry)
        elif '领取活跃度' in entry.label: liveness.append(entry)
        elif entry.page == '深海垂钓' and entry.label == '领取已完成任务及进度鱼钩': late.append(entry)
        else: work.append(entry)
    accepts.sort(key=lambda e:int(e.label[-1]))
    return accepts, work+late, liveness


class BoundTask:
    def __init__(self, owner, entry):
        self.owner,self.entry=owner,entry
        self.key,self.label,self.button=entry.key,entry.label,entry.button
        item=entry.queue_item
        if isinstance(item,(tuple,list)):
            prepare=getattr(owner.app,'QUICK_PREPARE',{}).get(item[0])
            if prepare and not getattr(self.button,'daily_prepare',None):self.button.daily_prepare=prepare
    def run(self):
        app=self.owner.app
        try:
            require_identity(app,*self.owner.flow_identity)
            item=self.entry.queue_item
            if isinstance(item,(tuple,list)): getattr(app,item[2])()
            else: item.run()
        except Exception as error:
            app._quick_stopping=True
            app._log('[周末流程] 后续流程停止：'+str(error))


class RefreshGate:
    def __init__(self, owner, expected=(), label='刷新日常任务状态'):
        self.owner,self.expected=owner,set(expected)
        self.key,self.label='weekend_refresh_'+str(id(self)),label
        from tkinter import ttk
        self.button=ttk.Button(owner.app.root)
    def run(self):
        owner,app=self.owner,self.owner.app
        client,slot=owner.flow_identity
        self.button.config(state='disabled')
        def worker():
            flow=None;snapshot=None
            try:
                require_identity(app,client,slot)
                flow,_,scene=app._connect_and_enter(slot,expected_client=client)
                points(scene)
                snapshot=app._daily_task_make_snapshot(scene,slot)
                missing=[tid for tid in self.expected if snapshot['states'].get(tid) not in ('进行中','可领奖','今日已领')]
                if missing: raise RuntimeError('所选批量有任务尚未接取：%s；停止副本，避免白打' % missing)
                app._log('[周末流程] '+self.label+'完成')
            except Exception as error:
                app._quick_stopping=True
                app._log('[周末流程] 状态核验失败，停止后续：'+str(error))
            finally:
                if flow:flow.disconnect()
                def finish():
                    try:
                        require_identity(app,client,slot)
                        if snapshot is not None: app._daily_task_display_snapshot(snapshot)
                    except Exception as error:
                        app._quick_stopping=True;app._log('[周末流程] '+str(error))
                    finally:self.button.config(state='normal')
                app.root.after(0,finish)
        threading.Thread(target=worker,daemon=True).start()


class ContinuePlan:
    def __init__(self, owner, regular, override, claim):
        self.owner,self.regular,self.override,self.claim=owner,regular,override,claim
        self.key,self.label='weekend_expand','编排接取 → 副本 → 刷新领奖'
        from tkinter import ttk
        self.button=ttk.Button(owner.app.root)
    def run(self):
        owner,app=self.owner,self.owner.app
        try:
            require_identity(app,*owner.flow_identity)
            entries=list(owner.pending_followups)+self.regular
            accepts,work,liveness=split_actions(entries)
            if getattr(owner,'required_daily_reset',False) and 7 not in owner.successful_resets:
                raise RuntimeError('日常任务重置未成功，停止第二轮，避免未接任务先打副本')
            if getattr(owner,'required_daily_reset',False) and not accepts:
                raise RuntimeError('未登记重置后的接取批量，停止第二轮副本')
            order = {key:i for i,key in enumerate(getattr(owner,'flow_order',[]))}
            normal = [e for e in work if not (e.page=='深海垂钓' and e.label=='领取已完成任务及进度鱼钩')]
            late = [e for e in work if e not in normal]
            normal.sort(key=lambda e:order.get(e.key,len(order)))
            work=normal+late
            expected=set()
            for entry in accepts:
                group=int(entry.label[-1]);ids=app._daily_task_batch_ids(group)
                if not ids:raise RuntimeError('日常批量%d为空，停止后续流程'%group)
                expected.update(ids)
            queue=[BoundTask(owner,e) for e in accepts]
            if accepts:queue.append(RefreshGate(owner,expected,'刷新并核验日常任务已接取'))
            queue.extend(BoundTask(owner,e) for e in work)
            if self.claim and (accepts or work or any(is_claim(e) for e in entries)):
                claim=next((e for e in owner.entries.values() if is_claim(e)),None)
                if claim is None:raise RuntimeError('未找到日常任务领奖入口，停止流程')
                queue.extend([RefreshGate(owner),BoundTask(owner,claim)])
            queue.extend(BoundTask(owner,e) for e in liveness)
            if not app._quick_stopping:app._quick_queue[0:0]=queue
            app._log('[周末流程] 顺序：'+' → '.join(e.label for e in queue))
        except Exception as error:
            app._quick_stopping=True;app._log('[周末流程] 编排失败：'+str(error))
