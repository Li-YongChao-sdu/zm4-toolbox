"""Local official activity tables; reading never triggers a network request."""
import copy
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
from pathlib import Path
import re
import sys

BASE = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
FORMAT = '%Y/%m/%d-%H:%M:%S'

# 工具箱统一使用的最新配置表清单：super_gift.refresh 按此清单保存，
# 各模块通过 related_rows()/prop_names()/equip_names() 读取，配置刷新后自动跟随新表。
TABLE_NAMES = (
    'Activity.xml', 'PetCollect.xml', 'Fish.xml', 'ActivityTask.xml',
    'Shop.xml', 'ShopItem.xml', 'Dungeon.xml', 'DungeonActivity.xml', 'ZhuXie.xml',
    'YxSign.xml', 'Common.xml', 'VIP.xml',
    'Collect.xml', 'TaskType.xml', 'LearnSkill.xml', 'Reward.xml',
    'ShenyuWanted.xml', 'WantedWeather.xml', 'LevelEquity.xml',
    'TimeRepeat.xml', 'PanTaoHelp.xml', 'DungeonThemeList.xml',
    'Feather.xml', 'Magicweapon.xml', 'Wing.xml', 'PetCrystal.xml', 'QuestionReward.xml',
    'Question.xml', 'Prop.xml', 'Soul.xml', 'Horse.xml', 'Pet.xml',
)
# 只需 id->名称 的大表，以紧凑映射保存，避免缓存膨胀。
NAME_TABLES = {'propNames': 'Prop.xml', 'equipNames': 'Equipment.xml'}


def version(value):
    match = re.fullmatch(r'cg1_(\d{8})_(\d+)', str(value or ''))
    return tuple(map(int, match.groups())) if match else (0, 0)


def validate(data):
    if not isinstance(data, dict) or version(data.get('version')) == (0, 0):
        raise ValueError('活动关联表缺少有效版本')
    tables = data.get('tables')
    for key in ('Activity.xml', 'PetCollect.xml', 'Fish.xml', 'ActivityTask.xml'):
        if not isinstance(tables, dict) or not isinstance(tables.get(key), list) or not tables[key]:
            raise ValueError('活动关联表不完整：' + key)
    acts = {str(r['id']) for r in tables['Activity.xml']}
    for row in tables['PetCollect.xml'] + tables['Fish.xml']:
        if str(row.get('activeId')) not in acts:
            raise ValueError('活动关联ID缺失：' + str(row.get('activeId')))
    return data


@lru_cache(maxsize=4)
def _read(path, stamp, size):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def load():
    choices = []
    for path, nested in ((BASE / 'activity_runtime_config.json', False), (BASE / 'super_gift_cache.json', True)):
        try:
            st = path.stat()
            data = _read(str(path), st.st_mtime_ns, st.st_size)
            if nested:
                data = data.get('activityTables')
            choices.append(validate(data))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    if not choices:
        raise RuntimeError('缺少完整活动关联配置，请保留activity_runtime_config.json或手动检查更新')
    # Equal named builds can be republished: prefer a valid explicitly refreshed cache.
    return max(enumerate(choices), key=lambda item: (version(item[1]['version']), item[0]))[1]


def rows(table):
    return copy.deepcopy(load()['tables'][table])


def collect_config(kind):
    return next(row for row in rows('PetCollect.xml') if str(row['id']) == str(kind))


def fishing_config():
    return next(row for row in rows('Fish.xml') if str(row['id']) == '1')


def activity(activity_id):
    row = next((row for row in load()['tables']['Activity.xml'] if str(row['id']) == str(activity_id)), None)
    return copy.deepcopy(row)


def prop_names():
    return load().get('propNames') or {}


def equip_names():
    return load().get('equipNames') or {}


def equipment_names():
    """装备名映射：普通装备 + 装备背包里的法宝（Magicweapon）。"""
    names = dict(equip_names())
    try:
        for row in related_rows('Magicweapon.xml'):
            if isinstance(row, dict) and row.get('id') is not None:
                names[str(row['id'])] = str(row.get('name') or row['id'])
    except Exception:
        pass
    return names


def item_name(item_id, default=None):
    name = prop_names().get(str(item_id))
    if name:
        return name
    return default if default is not None else str(item_id)


def now():
    return datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None)


def require_open(activity_id, current=None):
    row = activity(activity_id)
    if row is None:
        raise RuntimeError('当前配置没有此活动：' + str(activity_id))
    current = current or now()
    if current.tzinfo is not None:
        current = current.astimezone(timezone(timedelta(hours=8))).replace(tzinfo=None)
    start, end = (datetime.strptime(row[key], FORMAT) for key in ('shelfTime', 'underTime'))
    if not start <= current <= end:
        raise RuntimeError('%s尚未开始或已过期（截止%s）' % (row['name'], row['underTime']))
    if str((current.weekday() + 1) % 7) not in str(row.get('week', '')).split(';'):
        raise RuntimeError(row['name'] + '今天未开放')
    return row


def is_open(activity_id, current=None):
    try:
        require_open(activity_id, current)
        return True
    except (RuntimeError, ValueError, KeyError):
        return False


def page_activity_ids():
    mapping = {'万圣节': (44,), '九转炼丹': (1450,), '挑战屏翳': (250,251,252,1058), '感恩节免费领取': (26690,), '缉妖令': (1259, 1260), '抓捕金甲战猿': (885, 886),
               '重阳签到': (904,), '挑战年兽': (262, 263, 869), '挑战刑天': (101, 106, 599),
               '仙境危机': (1179,), '玉兔逐月': (1439,), '月宫厨房': (1440,),
               '国庆签到·千万灵魂': (1430,), '活动副本（往期）': (674, 675, 1180, 1181),
               '福果来': (1320,), '热闹圣诞节': (67, 68), '深海垂钓': (int(fishing_config()['activeId']),),
               '宠物加速养成': (int(collect_config(1)['activeId']),),
               '骑装加速养成': (int(collect_config(2)['activeId']),),
               '凶兽入侵': (560,), '云霄预热签到': (1465,)}
    mapping['节日双倍BUFF'] = tuple(int(r['id']) for r in rows('Activity.xml')
                                   if str(r.get('type')) == '1'
                                   and str(r.get('itemType')) == 'buff'
                                   and str(r.get('buffSceneId') or '').strip() not in ('', '-1'))
    # 已实现且接口不区分年度的喂狗粮，读取最新同名活动记录。
    mapping['喂狗粮'] = tuple(int(r['id']) for r in rows('Activity.xml') if r.get('name') == '喂狗粮')
    try:
        period = int(json.loads((BASE / 'moyuan_weekly_config.json').read_text(encoding='utf-8-sig'))['actId'])
        linked = [int(r['activityId']) for r in related_rows('ZhuXie.xml') if int(r['ZhuXieNum']) == period]
    except (OSError,ValueError,TypeError,KeyError,RuntimeError): linked = []
    mapping['魔渊诛邪（前八层）'] = tuple(linked)
    return mapping


def page_deadlines():
    mapping = page_activity_ids()
    by_id = {int(row['id']): row for row in rows('Activity.xml')}
    return {title: max((datetime.strptime(by_id[key]['underTime'], FORMAT) for key in ids if key in by_id),
                       default=datetime.min) for title, ids in mapping.items()}


def pingyi_config():
    data = load()
    dungeons = data['tables'].get('Dungeon.xml')
    if dungeons is None:
        bundled = json.loads((BASE / 'activity_runtime_config.json').read_text(encoding='utf-8-sig'))
        if not data.get('sha256') or any(data.get(k) != bundled.get(k) for k in ('version','sha256')):
            raise RuntimeError('本期屏翳关卡关联配置缺失，请手动更新配置')
        dungeons = bundled['tables'].get('Dungeon.xml', [])
    modes = {'普通':2064,'精英':2065,'噩梦':2066,'地狱':2121}
    links = {2064:250,2065:251,2066:252,2121:1058}
    activities = {int(r['id']):r for r in data['tables']['Activity.xml']}
    by_mid = {int(r['id']):r for r in dungeons}
    for mid, aid in links.items():
        act, row = activities.get(aid,{}), by_mid.get(mid,{})
        if (act.get('name') != '挑战屏翳' or int(act.get('dungeonId',0)) != mid
                or int(row.get('dailyCountMax',-1)) != 1 or int(row.get('consumePointTicket',-1)) != 0
                or row.get('classType') != ('SuoyungeD' if mid == 2121 else 'SuoyungeA')
                or {int(i) for i in str(row.get('shareDungeonID','')).split(';') if i.isdigit()} != set(links)):
            raise RuntimeError('本期屏翳关卡或免费次数规则变化，停止挑战')
    return {'modes':modes,'activities':links,
            'deadline':max(datetime.strptime(activities[aid]['underTime'], FORMAT) for aid in links.values()).strftime(FORMAT),'version':data['version']}


def related_rows(table):
    data = load()
    if table in data['tables']: return copy.deepcopy(data['tables'][table])
    bundled = json.loads((BASE / 'activity_runtime_config.json').read_text(encoding='utf-8-sig'))
    if not data.get('sha256') or any(data.get(k) != bundled.get(k) for k in ('version','sha256')):
        raise RuntimeError('最新配置缺少关联表：'+table)
    if table not in bundled['tables']: raise RuntimeError('关联表缺失：'+table)
    return copy.deepcopy(bundled['tables'][table])


def period_text(title):
    deadline = page_deadlines().get(title, datetime.min)
    return '本期截止：%s（北京时间，随配置刷新）' % deadline.strftime(FORMAT) if deadline != datetime.min else '本地配置没有可用活动期限，请刷新配置'


def add_period_label(app, parent, title):
    from tkinter import ttk
    labels = getattr(app,'_activity_period_labels',None)
    if labels is None: labels = {}; app._activity_period_labels = labels
    label = ttk.Label(parent,text=period_text(title),wraplength=850,foreground='gray')
    label.pack(anchor='w',pady=6); labels[title]=label


def refresh_period_labels(app):
    for title,label in getattr(app,'_activity_period_labels',{}).items():
        label.config(text=period_text(title))


def page_is_open(title, current=None):
    return any(is_open(aid, current) for aid in page_activity_ids().get(title, ()))
