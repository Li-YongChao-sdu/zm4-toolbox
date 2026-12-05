"""Mobile collaboration additions; no game protocol changes."""
import base64,json,secrets,threading,time
from pathlib import Path

class Captcha:
    def __init__(self):self.lock=threading.RLock();self.current=None
    def public(self):
        with self.lock:
            c=self.current
            return {'id':c['id'],'image':c['image']} if c and not c['event'].is_set() else None
    def answer(self,ident,text):
        if not isinstance(text,str) or (text!='__REFRESH__' and len(text)>16):return False
        with self.lock:
            c=self.current
            if not c or c['id']!=ident or c['event'].is_set():return False
            c['answer']=text;c['event'].set();return True
    def prompt(self,verification,loader,stop):
        while not stop.is_set():
            image=base64.b64encode(loader()).decode('ascii')
            c={'id':secrets.token_hex(16),'image':image,'event':threading.Event(),'answer':None}
            with self.lock:self.current=c
            deadline=time.monotonic()+180
            try:
                while not c['event'].wait(.2):
                    if stop.is_set() or time.monotonic()>deadline:return None
                if stop.is_set():return None
                if c['answer']=='__REFRESH__':continue
                return c['answer'] or None
            finally:
                with self.lock:
                    if self.current is c:self.current=None
        return None

class DailyPlan:
    def __init__(self,folder):self.path=Path(folder)/'mobile_daily_plan.json'
    def validate(self,steps,allowed):
        if not isinstance(steps,list) or len(steps)>30:raise ValueError('方案最多30项')
        result=[]
        for row in steps:
            if not isinstance(row,dict) or set(row)!={'id','params'} or not isinstance(row['id'],str) or row['id'] not in allowed or row['id']=='daily.run':raise ValueError('方案包含未开放任务')
            params=row['params']
            if not isinstance(params,dict) or any(type(v) not in (str,int,float,bool) for v in params.values()):raise ValueError('参数格式错误')
            allowed_params={'limit'} if row['id']=='secret.shop' else set()
            if set(params)-allowed_params:raise ValueError('任务含未知参数')
            if params.get('limit') not in (None,''):
                value=params['limit']
                if type(value) not in (str,int) or not str(value).isdigit() or not 0<=int(value)<=100:raise ValueError('次数须为0至100，0表示按VIP上限')
            if len(json.dumps(params))>4096:raise ValueError('参数过长')
            result.append({'id':row['id'],'params':dict(params)})
        if len({r['id'] for r in result})!=len(result):raise ValueError('方案任务不能重复')
        # Liveness must run after the actions which generate points.
        return sorted(result,key=lambda r:r['id']=='liveness.claim')
    def load(self,allowed):
        if not self.path.exists():return []
        data=json.loads(self.path.read_text(encoding='utf-8'))
        if data.get('version')!=1:raise ValueError('方案版本未知')
        return self.validate(data['steps'],allowed)
    def save(self,steps,allowed):
        result=self.validate(steps,allowed);self.path.parent.mkdir(parents=True,exist_ok=True)
        temporary=self.path.with_suffix('.tmp');temporary.write_text(json.dumps({'version':1,'steps':result},ensure_ascii=False),encoding='utf-8');temporary.replace(self.path)
        return result
