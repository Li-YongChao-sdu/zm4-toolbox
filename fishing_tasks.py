"""深海垂钓六任务：正常完整结算、逐项重读状态，不重试不明交易。"""
import time

import activity_config
from fishing_activity import bag, points, claim_ready

NAMES = {9001: '主题挑战', 9002: '悬赏任务', 9003: '材料采集',
         9004: '冰封层', 9005: '宠物副本（万灵馆）', 9006: '竞技场'}


class Unavailable(RuntimeError):
    """Known prerequisite failure; other independent tasks can continue."""


def definitions(name):
    from activity_config import related_rows
    table = {'210___TaskType.xml.json': 'TaskType.xml',
             '025___Collect.xml.json': 'Collect.xml'}.get(name, name)
    return related_rows(table)


def task_states(entry, scene):
    result = {}
    for owner in (entry, entry.get('record') or {}, scene, scene.get('curRecord') or {}):
        result.update(owner.get('activityTask') or {})
    return {key: int((result.get(str(key)) or {}).get('status', 0)) for key in NAMES}


class TaskRun:
    def __init__(self, connect, config, theme_groups, auto_soul_buy, log):
        self.connect, self.config, self.groups = connect, config, theme_groups
        self.auto_soul_buy, self.log = auto_soul_buy, log
        self.flow = None
        self.baseline = None

    def refresh(self):
        if self.flow:
            self.flow.disconnect()
            self.flow = None
        for attempt in range(2):
            try:
                self.flow, self.entry, self.scene = self.connect()
                break
            except Exception as error:
                transient = isinstance(error, (TimeoutError, ConnectionError, OSError)) or any(
                    token in str(error).lower() for token in ('超时', 'timeout', '连接已断开', '所有gate服连接失败'))
                if attempt or not transient:
                    raise
                self.log('重连读取状态失败，稍后仅重试登录一次；不重发挑战或购买')
                time.sleep(2)
        if self.baseline is None:
            self.baseline = points(self.scene)
        elif points(self.scene) != self.baseline:
            raise RuntimeError('点券或累计消费发生变化，停止全部任务')

    def request(self, route, payload, **kwargs):
        activity_config.require_open(self.config['activeId'])
        reply = self.flow.request(route, payload, timeout=20)
        if not isinstance(reply, dict):
            raise RuntimeError('服务器回包不完整，停止且不重试：' + route)
        for owner in (reply, reply.get('user') or {}):
            if any(owner.get(k) is not None and owner[k] != self.baseline[k] for k in ('gem', 'usedGem')):
                raise RuntimeError('点券或累计消费发生变化，停止全部任务')
        if reply.get('code') != 200 or reply.get('error'):
            raise Unavailable('服务器拒绝%s：%s' % (route, reply.get('error', reply.get('code'))))
        return reply

    def clear(self, mid):
        from mainfarm_routes import clear_stage
        # Full create/dead/finish/sync flow; no sweep, no inventory loot.
        return clear_stage(self, self.scene, mid, reward_mode='none', quest_count=True)

    def theme(self):
        group = int(self.request('scene.copyHandler.getDungeonThemeList', {})['id'])
        choices = sorted(self.groups.get(group, []))
        if not choices:
            raise Unavailable('当前主题组没有可用关卡配置')
        self.clear(int(choices[0][1]))

    def wanted(self):
        rows = {int(r['id']): r for r in definitions('210___TaskType.xml.json')}
        def supported(row):
            return row and int(row['taskClass']) == 3 and int(row['taskType']) == 0
        active = [t for t in self.scene['curRecord'].get('curTasks', []) if supported(rows.get(int(t['taskId'])))]
        if active:
            task = active[0]
            tid = int(task['taskId'])
            if int(task.get('taskState', 0)) == 1:
                self.request('scene.taskHandler.handoverTask', {'taskId': tid})
                return
        else:
            board = self.request('scene.taskHandler.lookupWantedTask', {'isRefresh': 0})['taskList']
            choices = [rows[int(i)] for i in board.get('taskIdList', []) if supported(rows.get(int(i)))]
            if not choices:
                raise Unavailable('没有支持的免费悬赏任务；不会花点券刷新')
            row = next((r for r in choices if int(r['dungeonId']) == 3006), choices[0])
            tid = int(row['id'])
            self.request('scene.taskHandler.startTask', {'taskId': tid})
        self.clear(int(rows[tid]['dungeonId']))
        self.refresh()
        ready = next((t for t in self.scene['curRecord'].get('curTasks', []) if int(t['taskId']) == tid), None)
        if not ready or int(ready.get('taskState', 0)) != 1:
            raise Unavailable('完整通关后悬赏仍未完成，保留任务，不重复挑战')
        self.request('scene.taskHandler.handoverTask', {'taskId': tid})

    def collect(self):
        from material_collect import collect_slots, claim_and_repeat
        state = self.request('scene.copyHandler.collectData', {'q': 1, 'index': 1})
        slots = collect_slots(state['collectInfo'])
        if slots:
            if not any(int(t['endTime']) <= int(state['serverTime']) for t in slots.values()):
                raise Unavailable('已有未完成采集，保留原任务；不等待、不自动取消')
            self.refresh()
            claim_and_repeat(self.request, definitions('025___Collect.xml.json'), self.scene, self.log)
            return
        row = next(r for r in definitions('025___Collect.xml.json') if str(r['id']) == '43')
        power = self.scene['curRecord'].get('collectPower')
        if power is None or int(power) < int(row['collectPower']):
            raise Unavailable('采集体力不足，未开始采集')
        if bag(self.scene)[1] < 1:
            raise Unavailable('道具背包不足1格，未开始采集')
        created = self.request('scene.copyHandler.collectData', {'id': 43, 'num': 1, 'index': 1})
        own_slots = collect_slots(created.get('collectInfo'))
        state = self.request('scene.copyHandler.collectData', {'q': 1, 'index': 1})
        slots = collect_slots(state['collectInfo'])
        if len(slots) != 1 or slots != own_slots:
            raise RuntimeError('新采集无法唯一确认，不自动取消或重试')
        index, task = next(iter(slots.items()))
        if str(task.get('id')) != '43' or int(task.get('num', 0)) != 1:
            raise RuntimeError('新采集内容不匹配，不取消任何任务')
        result = self.request('scene.copyHandler.endCollectData',
                              {'type': 0, 'isSubGem': 0, 'index': str(index), 'num': 1})
        if result.get('needGem', 0) != 0 or result.get('isSubGem', 0) != 0:
            raise RuntimeError('免费停止采集回包异常，停止后续任务')
        state = self.request('scene.copyHandler.collectData', {'q': 1, 'index': 1})
        if collect_slots(state['collectInfo']):
            raise RuntimeError('停止后仍有采集记录，不重复操作')
        self.refresh()
        if task_states(self.entry, self.scene)[9003] not in (1, 2):
            raise Unavailable('本期服务器尚未计入采集任务，不重复采集或花点券')
        self.log('新建1轮采集后免费停止，重登确认垂钓任务已完成；无需等待采集到时')

    def ice(self):
        self.clear(2001)

    def pet(self):
        from wanling_tickets import buy_one, verify_purchase, snapshot
        before = snapshot(self.scene)
        if before['tickets'] < 1:
            if not self.auto_soul_buy:
                raise Unavailable('万灵馆挑战券不足，且已关闭灵魂补券')
            # All preflight failures send no purchase; ambiguous replies abort the run.
            from wanling_tickets import ticket_goods
            ticket_goods()
            weekly = self.scene['curRecord'].get('weekBuyGoodsNum', [])
            if before['spirit'] < 2000 or sum(int(r['num']) for r in weekly if str(r.get('itemId')) == '143300002') >= 10:
                raise Unavailable('万灵馆补券灵魂不足或本周限购已满')
            purchase = buy_one(self.request, self.scene)
            self.refresh()
            verify_purchase(purchase, self.scene)
            before = snapshot(self.scene)
            self.log('已用2000灵魂补1张万灵馆挑战券，重登核验点券未变化')
        self.request('scene.copyHandler.createSinglePlayerCopy', {'mid': 7002, 'costGem': 0})
        time.sleep(3)
        self.request('scene.copyHandler.bossDead', None)
        time.sleep(0.5)
        self.request('scene.copyHandler.finishDungeon', {'dungeonId': 7002})
        time.sleep(0.5)
        self.request('scene.playerFourthHandler.petTrainReward', {})
        self.refresh()
        if snapshot(self.scene)['tickets'] != before['tickets'] - 1:
            raise RuntimeError('万灵馆挑战券扣除数量异常，停止')

    def arena(self):
        from arena_daily import state, fight
        cur = self.scene['curRecord']
        count, rivals = state(self, cur, False)
        if count <= 0 or not rivals:
            raise Unavailable('竞技场无免费次数或无推荐对手')
        fight(self, cur, rivals[-1], False)


def complete_tasks(connect, theme_groups, auto_soul_buy=True, log=lambda text: None):
    config = activity_config.fishing_config()
    activity_config.require_open(config['activeId'])
    configured = {int(r['id']) for r in activity_config.rows('ActivityTask.xml')
                  if str(r.get('activityId')) == str(config['activeId'])
                  and str(r.get('taskClass')) == str(config['taskClass'])}
    if configured != set(NAMES):
        raise RuntimeError('本期六任务配置发生变化，请更新程序后再一键完成')
    run = TaskRun(connect, config, theme_groups, auto_soul_buy, log)
    skipped = {}
    try:
        run.refresh()
        if bag(run.scene)[1] < 3:
            raise RuntimeError('请至少留3个道具背包空格后再一键完成')
        actions = {9001: run.theme, 9002: run.wanted, 9003: run.collect,
                   9004: run.ice, 9005: run.pet, 9006: run.arena}
        for key in (9001, 9002, 9004, 9005, 9006, 9003):
            if task_states(run.entry, run.scene)[key] in (1, 2):
                log('%s已完成，跳过挑战' % NAMES[key])
                continue
            log('开始：' + NAMES[key])
            try:
                actions[key]()
            except Unavailable as error:
                skipped[key] = str(error)
                log('%s未完成：%s' % (NAMES[key], error))
            run.refresh()
            if task_states(run.entry, run.scene)[key] == 0:
                skipped.setdefault(key, '服务器仍未标记完成，不重复提交')
                log('%s：%s' % (NAMES[key], skipped[key]))
        claim_ready(run, run.entry, run.scene, config, log)
        run.refresh()
        states = task_states(run.entry, run.scene)
        for key, status in states.items():
            log('%s：%s' % (NAMES[key], {0: '未完成', 1: '已完成待领取', 2: '已领取'}.get(status, '未知状态')))
        return {'tasks': states, 'skipped': skipped, 'allClaimed': all(v == 2 for v in states.values())}
    finally:
        if run.flow:
            run.flow.disconnect()
