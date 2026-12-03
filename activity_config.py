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


def page_deadlines():
    mapping = {'感恩节免费领取': (26690,), '缉妖令': (1259, 1260), '抓捕金甲战猿': (885, 886),
               '重阳签到': (904,), '挑战年兽': (262, 263, 869), '挑战刑天': (101, 106, 599),
               '仙境危机': (1179,), '玉兔逐月': (1439,), '月宫厨房': (1440,),
               '国庆签到·千万灵魂': (1430,), '活动副本（往期）': (674, 675, 1180, 1181),
               '福果来': (1320,), '深海垂钓': (int(fishing_config()['activeId']),),
               '宠物加速养成': (int(collect_config(1)['activeId']),),
               '骑装加速养成': (int(collect_config(2)['activeId']),)}
    by_id = {int(row['id']): row for row in rows('Activity.xml')}
    return {title: max((datetime.strptime(by_id[key]['underTime'], FORMAT) for key in ids if key in by_id),
                       default=datetime.min) for title, ids in mapping.items()}
