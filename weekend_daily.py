"""Independent weekend favorites, with verified time-boat reset chains."""
import json
from pathlib import Path
import threading
from datetime import datetime, timezone, timedelta
import tkinter as tk
from tkinter import ttk, messagebox
from my_daily import (MyDailyWindow, DailyEntry, discover_tree, walk_nodes,
                      load_active_profile, profile_variant_path)
from toolbox_identity import require_identity, IdentityBoundFlow, lock_controls
from fishing_activity import points, checked_request


def reset_once(flow, scene, reset_id, level, now=None):
    baseline = points(scene)
    def request(route, payload):
        return checked_request(flow, baseline, 'scene.playerThirdHandler.' + route, payload)
    info = request('getTimeGiftInfo', {})  # Always query before any mutation.
    stamp = info.get('serverTime') or scene.get('serverTime')
    current = (datetime.fromtimestamp(int(stamp)/1000, timezone(timedelta(hours=8))) if stamp
               else now or datetime.now(timezone(timedelta(hours=8))))
    if current.weekday() < 4:
        raise RuntimeError('时光之舟仅周五至周日开放，未发送重置')
    used = (info.get('timeGift') or {}).get('returnTimeList')
    if not isinstance(used, list):
        raise RuntimeError('未收到重置记录，停止')
    used = list(map(int, used))
    if reset_id in used or len(used) >= 4:
        raise RuntimeError('该项已经重置或本期4次额度已用完，跳过后续任务')
    if int(scene['curRecord']['p1']['level']) < level:
        raise RuntimeError('角色等级不足，未发送重置')
    request('returnTime', {'id': reset_id})
    info = request('getTimeGiftInfo', {})
    after = (info.get('timeGift') or {}).get('returnTimeList')
    if not isinstance(after, list) or set(map(int, after)) != set(used) | {reset_id}:
        raise RuntimeError('重置状态核验失败，不重试，不执行后续任务')


class ResetTask:
    def __init__(self, owner, rid, name, level, button):
        self.owner, self.rid, self.level = owner, rid, level
        self.key, self.label, self.button = 'weekend_reset_'+str(rid), '时光之舟重置·'+name, button

    def run(self):
        owner, app = self.owner, self.owner.app
        if not app._ensure_login(): return
        client, slot = app.client, app.current_save['index']
        if hasattr(owner,'flow_identity'):
            try: require_identity(app,*owner.flow_identity)
            except Exception as error:
                app._quick_stopping=True;app._log('[周末流程] '+str(error));return
            client,slot=owner.flow_identity
        target = owner.binding(self.rid)
        follow = owner.entries.get(target) if target else None
        if target and (follow is None or target not in {e.key for e in owner.followup_candidates(self.rid)}):
            app._log('[周末日常] 后续任务与该重置项不匹配或已不可用，请重新设置；未发送重置')
            return
        if follow:
            readers = {'宠物装备副本':'_pet_batch_data', '坐骑副本':'_mount_batch_data', '日常任务':'_daily_task_batch_ids'}
            reader = readers.get(follow.page)
            group = next((g for g in (1,2,3) if follow.label.endswith(str(g))), None)
            if reader and group and not getattr(app, reader)(group):
                app._log('[周末日常] 所选批量尚未配置，未发送重置')
                return
        app._weekend_reset_busy = True
        self.button.config(state='disabled')
        lock_controls(app, True)
        def worker():
            flow = None
            success = False
            try:
                require_identity(app, client, slot)
                flow, _, scene = app._connect_and_enter(slot, expected_client=client)
                guarded = IdentityBoundFlow(flow, lambda: require_identity(app, client, slot))
                reset_once(guarded, scene, self.rid, self.level)
                before = points(scene)
                flow.disconnect(); flow = None
                require_identity(app, client, slot)
                flow, _, refreshed = app._connect_and_enter(slot, expected_client=client)
                if points(refreshed) != before:
                    raise RuntimeError('重登点券核验失败，停止后续任务')
                checked_request(IdentityBoundFlow(flow, lambda: require_identity(app, client, slot)), before,
                                'scene.playerThirdHandler.getTimeGiftInfo', {})
                success = True
                app._log('[周末日常] %s成功，已重新入场刷新状态' % self.label)
            except Exception as error:
                app._log('[周末日常] 重置未完成：%s；不重试、不执行后续任务' % error)
            finally:
                if flow: flow.disconnect()
                def finish():
                    try:
                        require_identity(app, client, slot)
                        if success:
                            owner.successful_resets.add(self.rid)
                        if success and follow and app._quick_active and not app._quick_stopping:
                            owner.pending_followups.append(follow)
                            app._log('[周末日常] 已登记到整轮流程：'+follow.label)
                    except Exception as error:
                        app._log('[周末日常] '+str(error))
                    finally:
                        app._weekend_reset_busy = False
                        lock_controls(app, False)
                        self.button.config(state='normal')
                app.root.after(0, finish)
        threading.Thread(target=worker, daemon=True).start()


class WeekendDailyWindow(MyDailyWindow):
    TITLE = '我的日常（周末）'
    SUPPORT_SCHEDULE = False

    def __init__(self, app, tasks, path, enable_profiles=False):
        self.reset_buttons = {}
        self.pending_followups = []
        self.successful_resets = set()
        self.binding_base_path = Path(path).with_name('my_daily_weekend_resets.json')
        if enable_profiles:
            profile_name = load_active_profile(path)
            self.binding_path = profile_variant_path(self.binding_base_path, profile_name)
        else:
            self.binding_path = self.binding_base_path
        self.bindings = {}
        self._load_bindings()
        super().__init__(app, tasks, path, enable_profiles=enable_profiles)
        legacy = [k for k,v in self.check_vars.items() if k.startswith('weekend_reset_') and v.get()]
        if len(legacy) > 4:
            for key in legacy: self.check_vars[key].set(False)
            self._check_changed()
            app._log('[周末日常] 旧配置勾选了超过4个重置项，已取消重置勾选，请重新选择（最多4项）')

    def _load_bindings(self):
        try:
            data = json.loads(self.binding_path.read_text(encoding='utf-8'))
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        self.bindings = data

    def apply_profile_switch(self, name):
        super().apply_profile_switch(name)
        if getattr(self, 'binding_base_path', None) is not None:
            self.binding_path = profile_variant_path(self.binding_base_path, name)
            self._load_bindings()

    def profile(self):
        if not self.app.client or not self.app.current_save:
            raise RuntimeError('请先登录并选择存档后配置重置后动作')
        return str(self.app.client.uid)+'::'+str(self.app.current_save['index'])

    def binding(self, rid):
        saved=self.bindings.get(self.profile(), {})
        # Missing configuration differs from an explicitly saved reset-only choice.
        if str(rid) in saved:return saved[str(rid)]
        if rid == 10:
            candidates=self.followup_candidates(rid)
            if len(candidates)==1:return candidates[0].key
        return ''

    def catalog_nodes(self):
        nodes = discover_tree(self.app, self.tasks)
        for node in walk_nodes(nodes):
            for entry in node['entries']:
                if entry.key=='taigu':entry.button.daily_prepare=self.app._do_taigu_check
        entries = []
        for rid, name, _, level in self.app.timeboat_items:
            if rid not in self.reset_buttons:
                self.reset_buttons[rid] = ttk.Button(self.app.root)
            button = self.reset_buttons[rid]
            task = ResetTask(self, rid, name, level, button)
            entries.append(DailyEntry(task.key, task.label, button, '时光之舟（周末）', task,
                '普通日常全部收尾后运行本重置项；第二轮接取在前、副本居中、刷新领奖在后。'))
        nodes.append({'title':'时光之舟（周末）', 'path':'时光之舟（周末）', 'entries':entries, 'children':[]})
        return nodes

    def _has_custom_settings(self, key):
        return key.startswith('weekend_reset_')

    def followup_candidates(self, rid):
        exact={14:'special_dizang',19:'special_xukong'}
        if rid in exact:
            entry=self.entries.get(exact[rid])
            return [entry] if entry is not None else []
        titles = getattr(self.app, '_TIMEBOAT_PAGE_MAP', {}).get(rid)
        if not titles:
            return []
        result = []
        for key, entry in self.entries.items():
            if key.startswith('weekend_reset_'):
                continue
            if titles[0] in ('坐骑副本', '宠物装备副本', '日常任务'):
                allowed = entry.page == titles[0]
            else:
                target = titles[-1]
                labels = [str(book.tab(page, 'text')).removesuffix('（已过期）')
                          for book, page in self._page_chain(key)]
                allowed = entry.page == target or target in labels
            if allowed and (rid != 7 or '批量接取' in entry.label):
                result.append(entry)
        return result

    def build_extra_controls(self, bar):
        ttk.Button(bar, text='流程设置（仅调整第二轮路由顺序）', command=self.open_workflow_settings).pack(side='left', padx=4)

    def validate_selection(self, keys, show=True):
        count = len({key for key in keys if key.startswith('weekend_reset_')})
        if count <= 4: return True
        if show:
            messagebox.showwarning(self.TITLE, '时光之舟本期最多重置4项，本次选择了%d项，请取消多选项。' % count, parent=self.window)
        return False

    def _check_changed(self, key=None):
        chosen = [k for k,var in self.check_vars.items() if var.get()]
        if key and not self.validate_selection(chosen):
            self.check_vars[key].set(False)
            return
        return super()._check_changed(key)

    def order_candidates(self):
        result, seen = [], set()
        selected = set(self.selected())
        for rid,_,_,_ in self.app.timeboat_items:
            if 'weekend_reset_'+str(rid) not in selected:
                continue
            target = self.binding(rid)
            allowed = {e.key:e for e in self.followup_candidates(rid)}
            if target in allowed and target not in seen:
                seen.add(target); result.append(allowed[target])
        if 'weekend_reset_7' in selected:
            for entry in self.configured_extras():
                if entry.key not in seen:
                    seen.add(entry.key);result.append(entry)
        return result

    def extra_candidates(self):
        """Reuse existing battle entries; selecting one never adds a reset."""
        prefixes={'宠物装备副本':'宠物副本批量','坐骑副本':'坐骑副本批量'}
        result=[]
        for entry in self.entries.values():
            if entry.key.startswith('weekend_reset_'):continue
            prefix=prefixes.get(entry.page)
            if entry.key in ('nightmare','shenyu') or (prefix and entry.label in [prefix+str(g) for g in (1,2,3)]):
                result.append(entry)
        return result

    def configured_extras(self, strict=False):
        keys=self.bindings.get(self.profile(),{}).get('_extra_routes',[])
        if not isinstance(keys,list) or any(not isinstance(k,str) for k in keys):
            if strict:raise RuntimeError('补充副本配置无效，请重新保存重置日常任务设置')
            return []
        available={e.key:e for e in self.extra_candidates()}
        if strict and any(k not in available for k in keys):
            raise RuntimeError('所选补充副本已不可用，请重新保存重置日常任务设置；未发送重置')
        return [available[k] for k in dict.fromkeys(keys) if k in available]

    def claim_after_resets(self):
        profile = self.bindings.get(self.profile(),{})
        return bool(profile.get('_claim_after_resets',profile.get('_workflow',{}).get('claim',True)))

    def open_workflow_settings(self):
        from weekend_workflow import is_accept, is_claim
        if self._busy(): return
        try: profile = self.profile()
        except RuntimeError as error:
            self.app._log('[周末流程] '+str(error)); return
        self.refresh_catalog()
        configured = self.order_candidates()
        accepts = sorted((e for e in configured if is_accept(e)),key=lambda e:int(e.label[-1]))
        candidates = [e for e in configured if not is_accept(e) and not is_claim(e)]
        saved = self.bindings.get(profile,{}).get('_workflow',{}).get('route_order',[])
        by_key = {e.key:e for e in candidates}
        order = [k for k in dict.fromkeys(saved) if k in by_key]
        order += [e.key for e in candidates if e.key not in order]
        dialog = tk.Toplevel(self.window); dialog.title('第二轮路由顺序')
        ttk.Label(dialog, text='普通日常及收尾全部结束后，才运行时光之舟第二轮。\n这里只显示勾选重置项的后续路由及其补充副本；接取在前、刷新领奖在后。',
                  padding=12, wraplength=650).pack()
        if 'weekend_reset_7' in self.selected() and not accepts:
            ttk.Label(dialog,text='日常任务接取：未配置。请到「重置日常任务 → 打开设置」选择接取批量。',wraplength=650).pack(padx=12,pady=4)
        listing = tk.Listbox(dialog,width=72,height=10,exportselection=False); listing.pack(padx=12,pady=8)
        def draw(index=0):
            listing.delete(0,tk.END)
            for entry in accepts:listing.insert(tk.END,entry.page+' / '+entry.label+'（固定：副本前）')
            extra_keys={e.key for e in self.configured_extras()} if 'weekend_reset_7' in self.selected() else set()
            for key in order: listing.insert(tk.END,by_key[key].page+' / '+by_key[key].label+('（补充，不重置）' if key in extra_keys else ''))
            if accepts or order: listing.selection_set(index)
        draw()
        bar = ttk.Frame(dialog);bar.pack(pady=4)
        def move(delta):
            chosen=listing.curselection()
            if not chosen: return
            offset=len(accepts)
            i=int(chosen[0])-offset; j=i+delta
            if 0<=i<len(order) and 0<=j<len(order): order[i],order[j]=order[j],order[i];draw(j+offset)
        ttk.Button(bar,text='上移',command=lambda:move(-1)).pack(side='left',padx=6)
        ttk.Button(bar,text='下移',command=lambda:move(1)).pack(side='left',padx=6)
        ttk.Label(dialog,text='接取批量1/2/3及无需重置的补充副本，请在「重置日常任务 → 打开设置」中选择。此处只调整路由顺序。',wraplength=650).pack(padx=12,pady=8)
        if not order and not accepts:
            chosen_resets=any(k.startswith('weekend_reset_') for k in self.selected())
            text=('所选重置项尚未配置后续路由，请在对应重置项中选择。' if chosen_resets
                  else '尚未勾选时光之舟重置项，请先在周末列表中勾选要执行的重置项。')
            ttk.Label(dialog,text=text,wraplength=650).pack(padx=12)
        def save():
            if self.profile()!=profile:raise RuntimeError('账号或存档已切换')
            current=self.bindings.setdefault(profile,{})
            current.setdefault('_claim_after_resets',self.claim_after_resets())
            # Keep saved positions for temporarily unchecked resets, without showing them.
            remaining=iter(order)
            merged=[next(remaining) if k in by_key else k for k in dict.fromkeys(saved)]
            merged.extend(remaining)
            current['_workflow']={'route_order':merged}
            temporary=self.binding_path.with_suffix('.tmp')
            temporary.write_text(json.dumps(self.bindings,ensure_ascii=False,indent=2),encoding='utf-8')
            temporary.replace(self.binding_path);dialog.destroy()
        ttk.Button(dialog,text='保存路由顺序',command=save).pack(pady=12)

    def execute(self, keys, quit_after=False):
        from weekend_workflow import ContinuePlan, BudgetGate, BoundTask, is_accept, is_claim
        if self._busy() or not self.app._ensure_login(): return
        self.refresh_catalog()
        keys = list(dict.fromkeys(k for k in keys if k in self.entries))
        if not keys: return
        if not self.validate_selection(keys): return
        if not any(k.startswith('weekend_reset_') for k in keys):
            return super().execute(keys, quit_after=quit_after)
        resets = [self.entries[k] for k in keys if k.startswith('weekend_reset_')]
        settings = self.bindings.get(self.profile(),{}).get('_workflow',{})
        try:
            planned = []
            for entry in resets:
                rid = entry.queue_item.rid; target = self.binding(rid)
                if target:
                    available = {e.key:e for e in self.followup_candidates(rid)}
                    if target not in available: raise RuntimeError('重置项后续动作已不可用，请重新设置')
                    planned.append(available[target])
            extras = self.configured_extras(strict=True) if any(e.queue_item.rid == 7 for e in resets) else []
            planned.extend(extras)
            if any(e.queue_item.rid == 7 for e in resets) and not any(is_accept(e) for e in planned):
                self.app._log('[周末流程] 请在重置日常任务项中选择接取批量1/2/3')
                self.open_settings('weekend_reset_7'); return
            for entry in planned:
                readers = {'宠物装备副本':'_pet_batch_data','坐骑副本':'_mount_batch_data','日常任务':'_daily_task_batch_ids'}
                number = next((g for g in (1,2,3) if entry.label.endswith(str(g))),None)
                reader = readers.get(entry.page)
                if reader and number and not getattr(self.app,reader)(number):
                    raise RuntimeError(entry.label+'尚未保存，未发送任何重置')
            claim = self.claim_after_resets()
            if claim and not any(is_claim(e) for e in self.entries.values()):
                raise RuntimeError('日常领奖入口不可用，未发送重置')
        except Exception as error:
            self.app._log('[周末流程] '+str(error)); return
        self.flow_identity = (self.app.client, self.app.current_save['index'])
        self.flow_order = settings.get('route_order',[])
        self.required_daily_reset = any(e.queue_item.rid == 7 for e in resets)
        self.pending_followups = []; self.successful_resets = set()
        plan = ContinuePlan(self, extras, [], claim)
        self._place_claim_after_dungeons(keys)
        normal = [self.entries[k] for k in keys if not k.startswith('weekend_reset_')]
        queue = [BoundTask(self,e) for e in normal]
        if resets: queue += [BudgetGate(self,[e.queue_item.rid for e in resets])]+[e.queue_item for e in resets]+[plan]
        if quit_after: self.app._quick_quit_after = True
        if not self.app._start_quick_queue(queue,self.TITLE):
            self.app._quick_quit_after = False

    def open_settings(self, key):
        if not self._has_custom_settings(key):
            return super().open_settings(key)
        if self._busy(): return
        try: profile = self.profile()
        except RuntimeError as error:
            self.app._log('[周末日常] '+str(error)); return
        rid = int(key.removeprefix('weekend_reset_'))
        candidates = self.followup_candidates(rid)
        dialog = tk.Toplevel(self.window); dialog.title(self.entries[key].label+' · 后续动作')
        ttk.Label(dialog, text='整轮重置完成后，统一先接任务、再打副本、最后刷新领奖。\n此处选择该重置项在第二轮执行的批量；“流程设置”只调整第二轮路由顺序。',padding=12).pack()
        options = ['仅重置，不自动执行']+[e.page+' / '+e.label for e in candidates]
        choice = ttk.Combobox(dialog,values=options,state='readonly',width=65); choice.pack(padx=12,pady=8)
        selected = self.binding(rid)
        keys = ['']+[e.key for e in candidates]
        choice.current(keys.index(selected) if selected in keys else 0)
        if rid == 10:
            ttk.Label(dialog,text='未单独设置时默认执行主题挑战，星级和次数沿用主题页；选择“仅重置，不自动执行”可关闭。',wraplength=570).pack(padx=12,pady=4)
        claim = None
        extra_vars = {}
        if rid == 7:
            claim = tk.BooleanVar(dialog,value=self.claim_after_resets())
            ttk.Checkbutton(dialog,text='第二轮副本完成后刷新并领取日常任务奖励',variable=claim).pack(padx=12,pady=6)
            box=ttk.LabelFrame(dialog,text='无需重置的补充副本（第二轮）',padding=8);box.pack(fill='x',padx=12,pady=6)
            ttk.Label(box,text='接取并核验成功后执行，不占重置名额。万灵馆请先存入宠物批量；批量内只勾选本轮需要的关卡。',wraplength=570).pack(anchor='w')
            selected_extras={e.key for e in self.configured_extras()}
            for entry in self.extra_candidates():
                variable=tk.BooleanVar(dialog,value=entry.key in selected_extras)
                extra_vars[entry.key]=variable
                ttk.Checkbutton(box,text=entry.page+' / '+entry.label,variable=variable).pack(anchor='w')
            ttk.Label(box,text='关卡、难度、次数及挑战券处理沿用原页面和批量配置；此处不会自动选择副本。',wraplength=570).pack(anchor='w',pady=4)

        titles = getattr(self.app, '_TIMEBOAT_PAGE_MAP', {}).get(rid, ())
        if titles:
            ttk.Button(dialog, text='打开对应关卡设置：'+' / '.join(titles),
                       command=lambda: self.app._open_timeboat_settings(rid)).pack(padx=12, pady=6)
        if selected and selected not in keys:
            ttk.Label(dialog, text='原后续动作与此重置项不匹配或已不可用，请重新选择并保存。',
                      foreground='red').pack(padx=12, pady=4)
        if not candidates:
            ttk.Label(dialog, text='当前没有可用后续任务，可先打开对应页面配置；也可选择仅重置。').pack(padx=12)

        def save():
            if self.profile() != profile: raise RuntimeError('账号或存档已切换，请重新设置')
            self.bindings.setdefault(profile,{})[str(rid)] = keys[choice.current()]
            if claim is not None:
                self.bindings[profile]['_claim_after_resets']=claim.get()
                self.bindings[profile]['_extra_routes']=[k for k,v in extra_vars.items() if v.get()]
            temporary = self.binding_path.with_suffix('.tmp')
            temporary.write_text(json.dumps(self.bindings,ensure_ascii=False,indent=2),encoding='utf-8')
            temporary.replace(self.binding_path)
            dialog.destroy()
        ttk.Button(dialog,text='保存周末设置',command=save).pack(pady=12)
