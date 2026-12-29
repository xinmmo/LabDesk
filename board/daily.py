"""板端日常助手。所有状态转换在数据库锁内完成，页面只负责显示。"""
from core import DATA, ROOT, get, put, lock
import base64, calendar, datetime as dt, importlib.util, json, os, sys, time, uuid, zlib
from functools import lru_cache

VOICE=ROOT/'voice'
sys.path.append(str(VOICE/'lib'))
sys.path.append(str(VOICE/'vendor'))
try:
    from lunar_python import Solar
    from lunar_python.util import HolidayUtil
except ImportError:
    Solar=None

@lru_cache(maxsize=800)
def lunar(day):
    d=dt.date.fromisoformat(day)
    if not Solar:
        return ''
    solar=Solar.fromYmd(d.year,d.month,d.day)
    moon=solar.getLunar()
    holiday=HolidayUtil.getHoliday(d.year,d.month,d.day)
    names=solar.getFestivals()+moon.getFestivals()
    if holiday:
        names.append(holiday.getName()+('调班' if holiday.isWork() else '休'))
    return moon.getMonthInChinese()+'月'+moon.getDayInChinese()+' '+' '.join(dict.fromkeys(names))

def month(key):
    return [lunar(f'{key}-{i:02d}') for i in range(1,calendar.monthrange(*map(int,key.split('-')))[1]+1)]

DEFAULT=dict(focus=50,short=10,long=30,cycles=3,water=45,move=60,snooze=10,
             focusSec=0,shortSec=0,longSec=0,waterSec=0,moveSec=0,snoozeSec=0,
             volume=45,quietStart=23,quietEnd=8,quiet=True,waterOn=True,moveOn=True,
             focusOn=True,read=False)
LIMITS=dict(focus=180,short=90,long=120,cycles=20,water=360,move=360,snooze=120,
            focusSec=59,shortSec=59,longSec=59,waterSec=59,moveSec=59,snoozeSec=59,
            volume=100,quietStart=23,quietEnd=23)
# 这些时长同时保存分钟和秒；旧数据加载时补 0 秒，保持原行为。
DURATIONS=('focus','short','long','water','move','snooze')
SECOND_KEYS=tuple(k+'Sec' for k in DURATIONS)
# 语音识别方式独立于专注方案保存；DeepSeek 识别会上传本次录音。
# localModel=auto 优先轻量的 Paraformer 小模型，再回退到 Vosk 小模型。
DEFAULT_VOICE=dict(asr='local',localModel='auto')
VOICE_OPTIONS=dict(asr=('local','deepseek'),localModel=('auto','light','small'))
LARGE_MODELS=('vosk-model-cn-0.22','vosk-model-cn-kaldi-multicn-0.22')
PARAFORMER_MODEL='sherpa-onnx-paraformer-zh-small-2024-03-09'
KINDS=['日程','待办','倒计日']
def uid():
    return uuid.uuid4().hex

def stamp(t):
    return time.strftime('%Y-%m-%d',time.localtime(t))

def duration(cfg,k):
    return cfg.get(k,0)*60+cfg.get(k+'Sec',0)

def duration_text(total):
    minutes,secs=divmod(max(0,int(total)),60)
    return '%d 分钟'%minutes if not secs else '%d 分 %02d 秒'%(minutes,secs)

def reset(s,now):
    for k in ('water','move'):
        s[k]=now+duration(s['cfg'],k)

def install_deep_focus(s):
    """一次性添加方案。已有的专注及其配套休息结束后再切换。"""
    if s.get('deepFocusV1'):
        return
    title = '深度专注'
    suffix = 2
    while title in s['profiles']:
        title = '深度专注 ' + str(suffix)
        suffix += 1
    cfg = s['cfg'].copy()
    for k in ('focus','short','long','focusSec','shortSec','longSec','cycles'):
        cfg[k] = DEFAULT[k]
    s['profiles'][title] = cfg
    s['deepFocusV1'] = title
    s['activateWhenIdle'] = title
    activate_pending(s)
    commit(s)

def activate_pending(s):
    if not s['timer'] and s.get('activateWhenIdle'):
        name = s.pop('activateWhenIdle')
        s.update(name=name,cfg=s['profiles'][name].copy(),round=0)

def load():
    with lock:
        s=get('daily_v1')
        if not s:
            s=dict(rev=1,profiles={'深度专注':DEFAULT.copy()},name='深度专注',cfg=DEFAULT.copy(),deepFocusV1='深度专注',
                   events=[],stats={},notices=[],pending=[],round=0,timer={},used=[],
                   voice=DEFAULT_VOICE.copy())
            reset(s,int(time.time()))
            put('daily_v1',s)
        if not isinstance(s.get('voice'),dict):
            s['voice']=DEFAULT_VOICE.copy()
        else:
            for k,v in DEFAULT_VOICE.items():
                s['voice'].setdefault(k,v)
        for cfg in [s['cfg']]+list(s['profiles'].values()):
            for k in SECOND_KEYS:
                cfg.setdefault(k,0)
        install_deep_focus(s)
        return s

def voice_settings(s=None):
    """返回校验后的语音识别设置，兼容没有 voice 字段的旧数据。"""
    s=s or load()
    stored=s.get('voice') if isinstance(s.get('voice'),dict) else {}
    return {k:stored[k] if stored.get(k) in VOICE_OPTIONS[k] else default
            for k,default in DEFAULT_VOICE.items()}

def voice_available():
    """报告板端可用的本地识别模型，供上位机提示。"""
    root=VOICE/PARAFORMER_MODEL
    light=((root/'model.int8.onnx').is_file() and (root/'tokens.txt').is_file()
           and importlib.util.find_spec('sherpa_onnx') is not None)
    return {'light':light,
            'small':(VOICE/'vosk-model-small-cn-0.22').is_dir(),
            'large':any((VOICE/name).is_dir() for name in LARGE_MODELS)}

def commit(s):
    s['rev']+=1
    put('daily_v1',s)

def notify(s,text,now,cue=None):
    notice=dict(id=uid(),text=text,at=now)
    if cue:
        notice['cue']=cue
    s['notices'].append(notice)

def alert(text):
    with lock:
        s=load()
        notify(s,text,int(time.time()))
        commit(s)

def quiet(c,hour):
    a,b=c['quietStart'],c['quietEnd']
    return c['quiet'] and (a<=hour<b if a<b else hour>=a or hour<b)

def health_window(s, now):
    """按板端本地日期划分生活提醒周期，即使关机跨过整段免打扰也能换日。"""
    c=s['cfg']
    local=dt.datetime.fromtimestamp(now)
    paused=quiet(c,local.hour)
    previous=s.get('healthWindow')
    if not c['quiet']:
        if previous is not None:
            s.pop('healthWindow')
            if s.pop('healthPaused',False):
                reset(s,now)
            return True
        return False
    end=local.replace(hour=c['quietEnd'],minute=0,second=0,microsecond=0)
    if paused and end<=local:
        end+=dt.timedelta(days=1)
    if not paused and end>local:
        end-=dt.timedelta(days=1)
    window=int(end.timestamp())
    if previous==window and s.get('healthPaused')==paused:
        return False
    # 首次升级保留白天已经开始的计时。夜间及跨过整夜的重启都清除旧提醒。
    expired=previous is None and any(s[k]-duration(c,k)<window for k in ('water','move') if c[k+'On'])
    if paused or expired or (previous is not None and previous!=window):
        reset(s,window if paused or not s.get('healthPaused') else now)
        s['pending'].clear()
    s['healthWindow']=window
    s['healthPaused']=paused
    kept=[]
    for n in s['notices']:
        if n.get('cue') in ('water','move','both') and (paused or n['at']<window):
            # 合并通知只去掉末尾的生活提醒，保留番茄钟本身的提示和 ID。
            focus,sep,_=n['text'].rpartition(' · 记得')
            if not sep:
                continue
            n['text']=focus
            del n['cue']
        kept.append(n)
    s['notices']=kept
    return True

def start(s,phase,now):
    secs=duration(s['cfg'],phase)
    s['timer']=dict(phase=phase,end=now+secs,total=secs)

def remaining(timer,now):
    return max(0,timer.get('left',timer.get('end',now)-now))

def flush_missed(s,now):
    missed=s.pop('missed',{})
    s.pop('flushAfter',None)
    lines=[e['date']+' '+e['time']+'  '+e['title'] for e in s['events']
           if missed.get(e['id'])==e['due'] and e['kind']=='日程' and not e['done']]
    if lines:
        notify(s,'你有 %d 条错过的日程'%len(lines),now)
        s['notices'][-1]['details']=lines

def tick(now=None):
    now=int(time.time() if now is None else now)
    with lock:
        s=load()
        c=s['cfg']
        changed=health_window(s,now)
        if s.get('missed') and now>=s['flushAfter']:
            flush_missed(s,now)
            changed=True
        for e in s['events']:
            if e['kind']=='日程' and not e['done'] and e['due']<=now and not e['sent']:
                e['sent']=True
                notify(s,e['date']+' '+e['time']+'  '+e['title'],now)
                changed=True
        for k,title in [('water','喝水'),('move','起身活动')]:
            if not s.get('healthPaused') and c[k+'On'] and now>=s[k]:
                changed=True
                s[k]=now+duration(c,k)
                if title not in s['pending']:
                    s['pending'].append(title)
        timer=s['timer']
        notes=[]
        if timer and 'left' not in timer and timer['end']<=now:
            changed=True
            if timer['phase']=='focus':
                day=stamp(timer['end'])
                stat=s['stats'].setdefault(day,[0,0])
                stat[0]+=1
                stat[1]+=timer['total']//60
                s['round']=(s['round']+1)%c['cycles']
                start(s,'short' if s['round'] else 'long',now)
                if c['focusOn']:
                    notes.append('专注完成，休息 '+duration_text(s['timer']['total']))
            else:
                s['timer']={}
                activate_pending(s)
                if c['focusOn']:
                    notes.append('休息结束，可以开始下一轮了')
        cue=None
        if s['pending'] and s['timer'].get('phase')!='focus':
            cue='both' if len(s['pending'])>1 else 'water' if '喝水' in s['pending'] else 'move'
            notes.append('记得'+'、'.join(s['pending']))
            s['pending']=[]
        if notes:
            notify(s,' · '.join(notes),now,cue)
            changed=True
        if changed:
            commit(s)
        return s

def check(ok):
    if not ok:
        raise ValueError('内容无效或已更新，请刷新后重试')

def text(v,n):
    check(isinstance(v,str) and v.strip() and v.isprintable() and len(v)<=n)
    return v.strip()

def change(cmd,now=None,*,state=None,offline=False):
    with lock:
        now=int(time.time() if now is None else now)
        s=load() if state is None else state
        op=cmd['op']
        timer=s['timer']
        c=s['cfg']
        if 'rev' in cmd:
            check(s['rev']==cmd['rev'])
        if op=='start':
            check(not timer)
            start(s,'focus',now)
            if 'minutes' in cmd:
                m=cmd['minutes']
                check(type(m)==int and 1<=m<=180)
                s['timer'].update(end=now+m*60,total=m*60)
        elif op=='pause':
            check(timer and 'left' not in timer)
            timer['left']=remaining(timer,now)
        elif op=='resume':
            check('left' in timer)
            timer['end']=now+timer.pop('left')
        elif op=='stop':
            s['timer']={}
            activate_pending(s)
        elif op in ('ack','later'):
            n=next((i for i in s['notices'] if i['id']==cmd['id']),None)
            if n:
                s['notices'].remove(n)
                if op=='later':
                    notify(s,n['text'],now+duration(c,'snooze'),n.get('cue'))
                    if 'details' in n:s['notices'][-1]['details']=n['details']
        elif op=='voice':
            check(set(cmd)<={'op','rev','asr','localModel'} and ('asr' in cmd or 'localModel' in cmd))
            settings=s.setdefault('voice',DEFAULT_VOICE.copy())
            if 'asr' in cmd:
                check(cmd['asr'] in VOICE_OPTIONS['asr'])
                settings['asr']=cmd['asr']
            if 'localModel' in cmd:
                check(cmd['localModel'] in VOICE_OPTIONS['localModel'])
                settings['localModel']=cmd['localModel']
        elif op=='profile':
            name=text(cmd['name'],16)
            cfg=cmd['cfg']
            check(set(cfg)==set(DEFAULT) and (name in s['profiles'] or len(s['profiles'])<20))
            for k,v in cfg.items():
                check(type(v)==type(DEFAULT[k]))
                if k in LIMITS:
                    lowest=0 if k in ['volume','quietStart','quietEnd']+list(SECOND_KEYS) else 1
                    check(lowest<=v<=LIMITS[k])
            check(cfg['quietStart']!=cfg['quietEnd'] or not cfg['quiet'])
            for k,name2 in [('water','喝水'),('move','起身活动')]:
                if duration(cfg,k)!=duration(c,k) or cfg[k+'On']!=c[k+'On']:
                    s[k]=now+duration(cfg,k)
                    if name2 in s['pending']:s['pending'].remove(name2)
            if name!=s['name']:s['round']=0
            s.pop('activateWhenIdle',None)
            s.update(name=name,cfg=cfg)
            s['profiles'][name]=cfg
            if s.get('healthPaused'):
                # 夜间修改间隔不能让新计时从保存设置的时刻开始。
                reset(s,s['healthWindow'])
            elif any(cfg[k]!=c[k] for k in ('quiet','quietStart','quietEnd')):
                s.pop('healthWindow',None)
                if cfg['quiet'] and not quiet(cfg,time.localtime(now).tm_hour):
                    reset(s,now)
        elif op=='finish' and offline:
            flush_missed(s,now)
        elif op in ('save','delete','done'):
            ident=cmd.get('id')
            e=next((e for e in s['events'] if e['id']==ident),None)
            if ident or op!='save':
                check(e or (offline and op=='save' and cmd.get('create') and ident))
            if op=='delete':
                s['events'].remove(e)
            elif op=='done':
                e['done']=cmd['target'] if offline else not e['done']
            else:
                day,hm=cmd['date'],cmd['time']
                when=dt.datetime.strptime(day+' '+hm,'%Y-%m-%d %H:%M')
                check(2000<=when.year<=2100 and cmd['kind'] in KINDS)
                due=int(when.timestamp())
                if not e:
                    e=dict(id=ident or uid(),done=False)
                    s['events'].append(e)
                same=e.get('due')==due and e.get('kind')==cmd['kind']
                sent=same and e.get('sent',False)
                if offline and cmd['kind']=='日程' and due<=now and not sent and not e['done']:
                    s.setdefault('missed',{})[e['id']]=due
                    s['flushAfter']=now+60
                    sent=True
                e.update(title=text(cmd['title'],64),date=day,time=hm,kind=cmd['kind'],due=due,
                         sent=sent or (not offline and due<now-59))
                s['events'].sort(key=lambda i:i['due'])
        else:
            raise ValueError('不支持的操作')
        health_window(s,now)
        if state is None:
            commit(s)
        return s

def active(s,now):
    return next((n for n in s['notices'] if n['at']<=now),{})

def set_key(value):
    check(isinstance(value,str) and value.isascii() and value.isprintable() and 12<=len(value)<=512 and ' ' not in value)
    p=DATA/'deepseek.key'
    tmp=p.with_suffix('.new')
    tmp.write_text(value)
    tmp.chmod(0o600)
    tmp.replace(p)

def snapshot(s,key):
    return dict(**{k:s[k] for k in ('rev','profiles','name','cfg','events','stats','timer','round')},
                month=key,lunar=month(key),configured=(DATA/'deepseek.key').is_file(),
                voice=voice_settings(s),voiceAvailable=voice_available())

# Windows 和 RK 独立配对密钥。每次请求的随机数绑定应答，旧版本写入会被拒绝。
def durable(cmd,now):
    """在调用方持锁时去重。回执与 daily_v1 共用一次 SQLite 提交。"""
    from core import db
    token=uuid.UUID(cmd['token']).hex
    db.execute('create table if not exists daily_receipts(token text primary key, rev integer)')
    row=db.execute('select rev from daily_receipts where token=?',(token,)).fetchone()
    if row:return dict(token=token,applied=row[0])
    s=load()
    op=cmd['op']
    check(op in ('save','done','delete','profile','voice','finish'))
    clean=dict(cmd)
    clean.pop('token')
    base=clean.pop('base',{})
    clean.pop('rev',None)
    clean.pop('batch',None)
    if op in ('save','done','delete'):
        ident=uuid.UUID(cmd['id']).hex
        check(ident==cmd['id'])
        current=next((e for e in s['events'] if e['id']==ident),{})
        if op=='done':check(type(cmd['target']) is bool)
        keys=('title','kind','date','time','done')
        if not current and op=='delete':
            clean=None
        elif not current and not (op=='save' and cmd.get('create')):
            return dict(conflict=True,token=token)
        elif current:
            if cmd.get('create'):return dict(conflict=True,token=token)
            for key in keys:
                if current.get(key)==base.get(key):continue
                if op=='delete':return dict(conflict=True,token=token)
                if op=='done' and key!='done':continue
                if op=='save' and key=='done':continue
                target='target' if key=='done' else key
                if clean[target]==base.get(key):clean[target]=current[key]
                elif clean[target]!=current[key]:return dict(conflict=True,token=token)
    elif op in ('profile','voice'):
        current=s['profiles'].get(cmd['name'],{}) if op=='profile' else s['voice']
        dest=clean['cfg'] if op=='profile' else clean
        for key,value in current.items():
            if base.get(key)==value:continue
            if dest.get(key)==base.get(key):dest[key]=value
            elif dest.get(key)!=value:return dict(conflict=True,token=token)
    if clean:change(clean,now,state=s,offline=True)
    if s.get('missed'):s['flushAfter']=now+60
    s['rev']+=1
    with db:
        db.execute("replace into kv values('daily_v1',?)",(json.dumps(s),))
        db.execute('insert into daily_receipts values(?,?)',(token,s['rev']))
    return dict(token=token,applied=s['rev'])

def exchange(packet):
    if not packet:return None
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        raw=base64.b64decode(packet,validate=True)
        cipher=AESGCM((DATA/'daily.key').read_bytes())
        req=json.loads(cipher.decrypt(raw[:12],raw[12:],b'LabDesk/request'))
    except Exception:
        return None
    with lock:
        try:
            s=load()
            err=''
            receipt={}
            cmd=req.get('cmd')
            if cmd:
                try:
                    if 'token' in cmd:
                        receipt=durable(cmd,int(time.time()))
                    elif cmd['rev']!=s['rev']:
                        err='记录已更新，请重新核对'
                    elif cmd['op']=='secret':
                        set_key(cmd['value'])
                        commit(s)
                    else:change(cmd)
                except (ValueError,KeyError,TypeError,OSError):
                    err='保存失败，数据可能已更新，请刷新重试'
                s=load()
            now=int(time.time())
            if health_window(s,now):
                commit(s)
            key=req['month']
            notice=dict(active(s,now))
            notice.pop('details',None)
            out=dict(rev=s['rev'],month=key,notice=notice,now=now,error=err,syncVersion=2,**receipt)
            if req.get('known')!=s['rev'] or cmd:
                chunk=req.get('chunk',0) if not cmd and req.get('target')==s['rev'] else 0
                payload=json.dumps(snapshot(s,key),ensure_ascii=False,separators=(',',':')).encode()
                content=base64.b64encode(len(payload).to_bytes(4,'big')+zlib.compress(payload)).decode()
                pos=chunk*3600
                out.update(chunk=chunk,body=content[pos:pos+3600],more=len(content)>pos+3600)
            iv=os.urandom(12)
            return base64.b64encode(iv+cipher.encrypt(iv,json.dumps(out,ensure_ascii=False).encode(),raw[:12])).decode()
        except Exception:
            return None

