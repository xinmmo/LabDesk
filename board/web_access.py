"""Browser authentication and shared RK appearance. Secrets never go into the HTML."""
import hashlib
import json
import re
import secrets
import time
from http.cookies import SimpleCookie, CookieError
from core import ROOT, db, lock, get
import appearance
from theme_profile import COLORS

def set_code(code):
    if not re.fullmatch(r'[0-9]{4,12}',code):
        raise ValueError('请输入 4–12 位数字')
    with lock,db:
        db.execute("replace into kv values('web',?)",(json.dumps(code),))
        db.execute('delete from browser_sessions')

with lock,db:
    db.execute("create table if not exists browser_sessions(digest text primary key, expires integer not null)")
    if not re.fullmatch(r'[0-9]{4,12}',get('web','')):
        set_code(str(100000+secrets.randbelow(900000)))

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def current(headers):
    cookies=SimpleCookie()
    try:
        cookies.load(headers.get('Cookie',''))
        return digest(cookies['labdesk_sid'].value)
    except (CookieError,KeyError):
        return ''

def valid_session(headers):
    with lock:
        return db.execute('select 1 from browser_sessions where digest=? and expires>?',
                          (current(headers),time.time())).fetchone() is not None

def cookie(token,age=None):
    text='labdesk_sid='+token+'; HttpOnly; SameSite=Strict; Path=/'
    if age is not None:
        text+='; Max-Age='+str(age)
    return text

def logout(headers):
    with lock,db:
        db.execute('delete from browser_sessions where digest=?',(current(headers),))
    return cookie('',0)

def login(headers,data,attempts):
    days=data.get('days',0)
    if type(days)!=int or not 0<=days<=365:
        raise ValueError('请选择本次会话或 1–365 天')
    code=data.get('code','')
    now=int(time.time())
    with lock,db:
        attempts[:]=[t for t in attempts if t>now-60]
        if len(attempts)>=10:
            raise ValueError('尝试次数过多，请一分钟后再试')
        if not isinstance(code,str) or not secrets.compare_digest(code.encode(),get('web').encode()):
            attempts.append(now)
            return None
        token=secrets.token_urlsafe(32)
        db.execute('delete from browser_sessions where expires<=? or digest=?',(now,current(headers)))
        db.execute('insert into browser_sessions values(?,?)',(digest(token),now+(days or 1)*86400))
        return cookie(token,days*86400 if days else None)

def style():
    with lock:
        index=get('theme',0)
        spec=appearance.profile(index)
        colors=spec['colors'] if spec else dict(zip(COLORS,[v[:7] for v in pal[index]]))
        return dict(colors=colors,version=f"{index}-{appearance.version('theme',index)}")

def background():
    with lock:
        index=get('theme',0)
        if index<5:
            return (ROOT/f'scene{index}.png').read_bytes()
        return appearance.read('theme',index)

pal = [
    [
        "#081625",
        "#f0f7ff",
        "#a0b8ce",
        "#61edcd",
        "#082f32",
        "#10253ef7",
        "#26405a",
        "#72afff",
    ],
    [
        "#211d42",
        "#fff2d8",
        "#dfcbe4",
        "#ffcc72",
        "#332138",
        "#352950",
        "#63486c",
        "#91e2c3",
    ],
    [
        "#f4f3ef",
        "#1a292d",
        "#586665",
        "#126d64",
        "#fff",
        "#fffffffa",
        "#dfe7e4",
        "#799589",
    ],
    [
        "#100e29",
        "#fcf3ff",
        "#d5c3f9",
        "#4dfaff",
        "#081934",
        "#1e143ef7",
        "#483063",
        "#ff54bc",
    ],
    [
        "#fff0d6",
        "#503937",
        "#855c4b",
        "#ac4b33",
        "#fff9ec",
        "#fff8eafa",
        "#f1d7b6",
        "#5f9283",
    ],
]
