"""LabDesk 公共数据层：SQLite 数据库、元器件档案、天气和立创资料补全。"""

import sqlite3
import json
import secrets
import os
import time
import threading
import re
import requests
import mall
import logging
import math
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

# 程序目录、数据目录；数据目录可以用 LAB_DATA 环境变量覆盖（测试用）。
ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("LAB_DATA", str(ROOT / "data")))
os.umask(0o077)
DATA.mkdir(exist_ok=True, parents=True)

# 后台任务池：补全立创资料和刷新天气都不会阻塞界面。
pool = ThreadPoolExecutor(5)
lock = threading.RLock()
db = sqlite3.connect(DATA / "lab.db", check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript(
    """PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS parts(id INTEGER PRIMARY KEY, name TEXT, pkg TEXT, loc TEXT, pc TEXT, source INTEGER UNIQUE);
CREATE UNIQUE INDEX IF NOT EXISTS code ON parts(pc) WHERE pc!='';
CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY,pid INTEGER,dt TEXT,loc TEXT,qty INTEGER,ord TEXT,tag TEXT,nonce TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY,v TEXT);"""
)

# parts 是当前档案，logs 是每次入库历史，kv 保存设置和缓存。
def rows(q, *a):
    """执行查询并返回字典列表；所有数据库访问共用同一把锁。"""
    with lock:
        return [dict(i) for i in db.execute(q, a)]


def get(k, d=None):
    """读取 kv 中的 JSON 配置，不存在时返回默认值。"""
    r = rows("select v from kv where k=?", k)
    return json.loads(r[0]["v"]) if r else d


def put(k, v):
    """写入 JSON 配置。"""
    with lock, db:
        db.execute("replace into kv values(?,?)", (k, json.dumps(v)))


# 网页访问码和上位机配对密钥首次启动时自动生成。
for k in ["web", "monitor"]:
    if not get(k):
        put(k, secrets.token_hex(5 if k == "web" else 24))

# 封装下拉框中预设的常用选项。
PACK = [
    "0603",
    "0402",
    "0805",
    "开发板",
    "1206",
    "SOP-8",
    "SOT-23",
    "SMD",
    "DIP-8",
    "模块",
]


def listing():
    """返回所有元件，最近一次入库的放在最前面，并附带最近入库数量。"""
    return rows(
        "select p.*,(select qty from logs where pid=p.id order by id desc limit 1) qty "
        "from parts p order by coalesce((select max(id) from logs where pid=p.id),0) desc,p.id"
    )


def valid(pc):
    """立创编号格式：字母 C 加 2–15 位数字。"""
    return bool(re.fullmatch("C[0-9]{2,15}", pc))


def parse(raw):
    """解析立创二维码：支持纯编号或 {pc:C...,pm:...} 形式的标签。"""
    raw = raw.strip()
    if valid(raw.upper()):
        return dict(pc=raw.upper())
    if not (raw.startswith("{") and raw.endswith("}")):
        raise ValueError("未识别立创标签")
    f = dict(
        (k, v.strip().strip('"'))
        for k, v in re.findall(
            r'(?:^|,)\s*"?(\w+)"?\s*:\s*(.*?)(?=,\s*"?\w+"?\s*:|$)', raw[1:-1]
        )
    )
    pc = f.get("pc", "").upper()
    if not valid(pc):
        raise ValueError("标签缺少有效立创编号")
    return dict(
        pc=pc, name=f.get("pm", ""), qty=f.get("qty", ""), ord=f.get("on", ""), tag=raw
    )


def detail(pid):
    """返回一条档案及其入库历史。"""
    r = rows("select * from parts where id=?", pid)
    if not r:
        raise ValueError("找不到元件")
    p = r[0]
    p.update(
        history=rows(
            "select dt,loc,qty,ord from logs where pid=? order by id desc", pid
        ),
        meta=cached_info(p["pc"]),
    )
    return p


def delete_part(pid, count):
    """仅删除确认时看到的整份档案，入库只追加，因此条数可用于检查变更。"""
    if type(pid) is not int or pid <= 0 or type(count) is not int or count < 0:
        raise ValueError("请重新打开元器件详情")
    with lock, db:
        db.execute("BEGIN IMMEDIATE")
        if not rows("select 1 from parts where id=?", pid):
            raise ValueError("元器件已删除，请刷新列表")
        if db.execute("select count(*) from logs where pid=?", (pid,)).fetchone()[0] != count:
            raise ValueError("入库记录已变化，请重新打开详情核对")
        # 保留已用编号上限，避免旧页面操作到后来新建的档案。
        if pid > get("last_deleted_part", 0):
            db.execute("replace into kv values('last_deleted_part',?)", (str(pid),))
        db.execute("delete from logs where pid=?", (pid,))
        db.execute("delete from parts where id=?", (pid,))


def prepare(f):
    """根据表单或扫码结果准备入库数据，并检查重复标签。"""
    f = dict(f)
    if f.get("raw"):
        f = parse(f["raw"])
    pc = f.get("pc", "").strip().upper()
    if pc and not valid(pc):
        raise ValueError("料号格式应为 C 加数字")
    p = rows("select * from parts where pc=?", pc) if pc else []
    if p:
        f.update(p[0])
    m = get("m" + pc, {})
    for k in ("pkg", "name"):
        if not f.get(k):
            f[k] = m.get(k, "")
    f["pc"] = pc
    # nonce 用于表单防重复提交，同一 nonce 只允许入库一次。
    f["nonce"] = secrets.token_hex(16)
    f["prior"] = (
        rows(
            "select id,dt,qty,loc from logs where tag=? order by id desc limit 1",
            f["tag"],
        )
        if f.get("tag")
        else []
    )
    return f


def save(f):
    """保存一次入库，返回档案 id；相同 nonce 重试时直接返回原 id。"""
    with lock, db:
        def val(k):
            return str(f.get(k) or "").strip()[:180]

        n = val("nonce")
        if not n:
            raise ValueError("请刷新后重试")
        r = rows("select pid from logs where nonce=?", n)
        if r:
            return r[0]["pid"]

        pc = val("pc").upper()
        name = val("name")
        pkg = val("pkg")
        loc = val("loc").upper()
        qty = val("qty")
        pid = int(f.get("id") or 0)
        if not name or not loc:
            raise ValueError("请填写名称和库位")
        if pc and not valid(pc):
            raise ValueError("立创编号应为 C 加数字，可留空")
        if qty and not re.fullmatch("[1-9][0-9]{0,8}", qty):
            raise ValueError("数量请输入正整数或留空")

        tag = str(f.get("tag", ""))[:2048]
        if tag and parse(tag)["pc"] != pc:
            raise ValueError("标签料号不一致")
        if tag:
            dup = rows("select max(id) last from logs where tag=?", tag)[0]["last"]
            if dup and f.get("confirmed") != dup:
                raise ValueError("标签已登记，请重新扫码核对")

        r = rows("select id from parts where pc=?", pc) if pc else []
        if r and pid != r[0]["id"]:
            raise ValueError("该料号已有档案，请先匹配或从详情追加入库")

        if pid:
            old = detail(pid)
            if old["pc"] and old["pc"] != pc:
                raise ValueError("已绑定其他料号")
            db.execute(
                "update parts set name=?,pkg=?,loc=?,pc=? where id=?",
                (name, pkg, loc, pc, pid),
            )
        else:
            pid = db.execute(
                "insert into parts(id,name,pkg,loc,pc) "
                "select max(coalesce(max(id),0),?)+1,?,?,?,? from parts",
                (get("last_deleted_part", 0), name, pkg, loc, pc),
            ).lastrowid
        db.execute(
            "insert into logs values(NULL,?,datetime('now','localtime'),?,?,?,?,?)",
            (pid, loc, int(qty) if qty else None, val("ord"), tag, n),
        )
    # 提交成功后异步从立创补全名称、封装、图片和手册。
    if pc:
        pool.submit(enrich, pc)
    return pid


fetching = set()
refresh_event = threading.Event()
REFRESH_INTERVAL = 30 * 86400


def cached_info(pc):
    """旧文件允许离线查看，禁止浏览器继续请求旧站。"""
    m = get("m" + pc, {}) if pc else {}
    for k in ("img", "pdf", "product"):
        if not mall.domestic(m.get(k)):
            m.pop(k, None)
    for k in ("img", "pdf"):
        if pc and valid(pc) and (DATA / (pc + "." + k)).is_file():
            m.setdefault(k, "local")
    if pc:
        m["product"] = m.get("product") or mall.SEARCH + pc
        m["status"] = get("mall:" + pc, {}).get("message") or (
            "立创商城" if m.get("source")==mall.SOURCE else "待更新 · 仅显示本地资料")
    return m


def enrich(pc, force=False, number=None):
    """只在精确匹配后写入，网络请求不持有数据库锁。"""
    if not valid(pc):
        return {}
    with lock:
        old = get("m" + pc, {})
        state = get("mall:" + pc, {})
        if number and pc in fetching:
            raise ValueError('此料号正在更新，请稍后重试')
        if pc in fetching or (not force and state.get("next",0)>time.time()):
            return old
        fetching.add(pc)
    try:
        m = None
        if number:
            m = mall.product(pc, number)
        elif old.get("source")==mall.SOURCE and old.get("number") and not old.get("mro"):
            try:
                m = mall.product(pc, old["number"])
            except ValueError:
                pass
        if m is None:
            try:
                match = mall.search(pc)
            except mall.NeedsLogin:
                import mall_auth
                match = mall_auth.lookup(pc, DATA)
            m = mall.product(pc, *match)
        pending, retained = [], []
        for kind in ("img", "pdf"):
            path = DATA / (pc + "." + kind)
            if m[kind]:
                try:
                    mall.download(m[kind], path, kind)
                    continue
                except Exception:
                    pending.append(kind)
            if path.exists():
                retained.append("图片" if kind=="img" else "手册")
        m["updated"] = int(time.time())
        message = "立创商城 · " + time.strftime("%Y-%m-%d")
        if retained:
            message += " · " + "、".join(retained) + "沿用旧缓存"
        if pending:
            message += " · 部分素材待重试"
        with lock, db:
            db.execute("replace into kv values(?,?)", ("m"+pc, json.dumps(m)))
            db.execute("update parts set pkg=? where pc=? and pkg=''", (m["pkg"],pc))
            db.execute("replace into kv values(?,?)", ("mall:"+pc, json.dumps(dict(
                message=message, next=time.time()+(21600 if pending else REFRESH_INTERVAL)))))
        return m
    except Exception as exc:
        if number:
            if isinstance(exc,ValueError) and str(exc)=='商品页编号不符':
                raise ValueError('商品页的立创编号与档案不符，未修改资料') from exc
            raise ValueError('暂时无法核对该商品页，请检查链接后重试') from exc
        auth = isinstance(exc, mall.NeedsLogin)
        message = "搜索受限，可在网页粘贴商品链接或在电脑授权" if auth else "国内资料未更新，稍后重试"
        if old:
            message += " · 保留本地缓存"
        logging.warning("szlcsc %s %s",pc,type(exc).__name__)
        put("mall:"+pc,dict(message=message, auth=auth,next=time.time()+3600))
        return old
    finally:
        with lock:
            fetching.discard(pc)


def mall_worker():
    """初次迁移及到期刷新。按库中实际编号续跑，不重复下载已完成的条目。"""
    while True:
        try:
            for row in rows("select pc from parts where pc!='' order by id"):
                pc = row["pc"]
                if not valid(pc) or get("mall:"+pc,{}).get("next",0)>time.time():
                    continue
                if rows("select id from parts where pc=?",pc):
                    enrich(pc)
                    time.sleep(2)
        except Exception:
            logging.exception("mall worker")
        refresh_event.wait(600)
        refresh_event.clear()


def sky_name(code):
    """把 Open-Meteo 的 WMO 天气码转成简短中文说明。"""
    if code == 0:
        return "晴"
    if code == 1:
        return "晴间多云"
    if code == 2:
        return "多云"
    if code == 3:
        return "阴"
    if code in (45, 48):
        return "雾"
    if 51 <= code <= 57:
        return "毛毛雨"
    if 61 <= code <= 67:
        return "雨"
    if 71 <= code <= 77:
        return "雪"
    if 80 <= code <= 82:
        return "阵雨"
    if 85 <= code <= 86:
        return "阵雪"
    if code >= 95:
        return "雷雨"
    return "多云"


_WEATHER_INDEX = None
_WEATHER_KEYS = None


def place_key(name):
    """把省市县名称归一化，去掉行政区后缀和括号里的上级城市。"""
    name = re.sub(r"[（(].*?[）)]", "", str(name or "")).replace(" ", "").strip()
    changed = True
    while changed:
        changed = False
        for suffix in (
            "特别行政区", "自治区", "自治州", "自治县", "自治旗",
            "地区", "市", "省", "盟", "县", "区", "旗",
        ):
            if name.endswith(suffix) and len(name) > len(suffix):
                name = name[: -len(suffix)]
                changed = True
                break
    return name


def _weather_index():
    global _WEATHER_INDEX, _WEATHER_KEYS
    if _WEATHER_INDEX is None:
        index = {}
        try:
            rows = json.loads((ROOT / "weather_cities.json").read_text(encoding="utf-8"))
            for row in rows.get("cities", []):
                key = place_key(row.get("city", ""))
                if key:
                    index.setdefault(key, []).append(row)
        except Exception:
            logging.exception("weather cities")
        _WEATHER_INDEX = index
        _WEATHER_KEYS = sorted(index, key=len, reverse=True)
    return _WEATHER_INDEX


def weather_place(name, province=""):
    """在中央气象台城市表里查站号；有省份时优先匹配该省。"""
    key = place_key(name)
    if not key:
        return None
    index = _weather_index()
    rows = index.get(key, [])
    if not rows:
        for other, values in index.items():
            if key in other or other in key:
                rows = values
                break
    if not rows:
        return None
    hint = place_key(province)
    if hint and len(rows) > 1:
        for row in rows:
            if place_key(row.get("province", "")) == hint:
                return row
    return rows[0]


def find_weather_place(text):
    """从自然语言问题里找城市名；找不到时返回空字符串。"""
    _weather_index()
    for key in _WEATHER_KEYS or []:
        if len(key) >= 2 and key in text:
            return key
    return ""


def _num(value):
    try:
        number = float(value)
        return None if number >= 9999 else number
    except (TypeError, ValueError):
        return None


def _condition(value):
    value = str(value or "").strip()
    return "" if value in ("", "9999", "-") else value


def _nmc_weather(row):
    """读取中央气象台城市实况和 7 天预报，返回统一的天气缓存结构。"""
    response = requests.get(
        "https://www.nmc.cn/rest/weather",
        params={"stationid": row.get("code")},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=9,
    )
    response.raise_for_status()
    data = (response.json().get("data") or {})
    real = data.get("real") or {}
    predict = data.get("predict") or {}
    station = real.get("station") or predict.get("station") or row
    chart = {}
    for entry in data.get("tempchart") or []:
        date = str(entry.get("time", "")).replace("/", "-")
        if date:
            chart[date] = entry
    forecast = []
    for item in predict.get("detail") or []:
        date = item.get("date")
        day = item.get("day") or {}
        night = item.get("night") or {}
        dayw = day.get("weather") or {}
        nightw = night.get("weather") or {}
        day_info = _condition(dayw.get("info"))
        night_info = _condition(nightw.get("info"))
        c = chart.get(date, {})
        high = _num(dayw.get("temperature"))
        low = _num(nightw.get("temperature"))
        if high is None:
            high = _num(c.get("max_temp"))
        if low is None:
            low = _num(c.get("min_temp"))
        sky = day_info or night_info or _condition(c.get("day_text")) or _condition(c.get("night_text"))
        if high is None and low is None and not sky:
            continue
        rain = any(x in (day_info + night_info) for x in ("雨", "雪", "雷"))
        precip = _num(item.get("precipitation"))
        if precip and precip > 0:
            rain = True
        wind = day.get("wind") or {}
        wind_text = " ".join(x for x in (_condition(wind.get("direct")), _condition(wind.get("power"))) if x)
        forecast.append(dict(
            date=date,
            min=round(low) if low is not None else None,
            max=round(high) if high is not None else None,
            sky=sky or "多云",
            night_sky=night_info or sky or "",
            rain=rain,
            precipitation=round(precip or 0, 1),
            wind=wind_text,
        ))
    rw = real.get("weather") or {}
    temp = _num(rw.get("temperature"))
    humidity = _num(rw.get("humidity"))
    hour = time.localtime().tm_hour
    today = time.strftime("%Y-%m-%d")
    today_item = next((x for x in forecast if x.get("date") == today), forecast[0] if forecast else None)
    current_sky = _condition(rw.get("info"))
    if not current_sky and today_item:
        current_sky = today_item.get("sky") if 6 <= hour < 18 else (today_item.get("night_sky") or today_item.get("sky"))
    if not current_sky:
        current_sky = "多云"
    low = today_item.get("min") if today_item else None
    high = today_item.get("max") if today_item else None
    if low is not None and high is not None:
        detail = "%s° ~ %s°" % (low, high)
    else:
        detail = "当前 %s°" % (round(temp) if temp is not None else "—")
    if humidity is not None:
        detail += "    湿度 %s%%" % round(humidity)
    air = data.get("air") or {}
    wind = real.get("wind") or {}
    return dict(
        city=station.get("city") or row.get("city", ""),
        province=station.get("province") or row.get("province", ""),
        temp=round(temp) if temp is not None else None,
        detail=detail,
        sky=current_sky,
        forecast=forecast,
        air=dict(aqi=air.get("aqi"), text=air.get("text") or ""),
        humidity=round(humidity) if humidity is not None else None,
        wind=dict(direct=wind.get("direct") or "", power=wind.get("power") or "", speed=wind.get("speed")),
        source="nmc",
        station=station.get("code") or row.get("code", ""),
        published=predict.get("publish_time") or real.get("publish_time") or "",
        stamp=time.time(),
    )


def weather():
    """优先使用中央气象台城市实况和 7 天预报；无法匹配时回退 Open-Meteo。"""
    city = get("city", "")
    try:
        ip = None
        row = None
        fallback_place = None
        if city:
            row = weather_place(city)
        else:
            ip = requests.get(
                "https://ipwho.is/", params={"lang": "zh-CN"}, timeout=9,
                headers={"User-Agent": "Mozilla/5.0"},
            ).json()
            label = ip.get("city", "")
            row = weather_place(label, ip.get("region", ""))
            fallback_place = dict(
                lat=ip.get("latitude"), lon=ip.get("longitude"), label=label, key=""
            )
        if row:
            try:
                data = _nmc_weather(row)
                if get("city", "") == city:
                    put("weather", data)
                    put("err", "")
                    put("location", dict(
                        source="nmc", code=row.get("code"), city=data["city"],
                        province=data["province"], key=city, label=data["city"],
                    ))
                return
            except Exception:
                logging.exception("nmc weather")
        # 回退到 Open-Meteo。手动城市按人口选择匹配结果，避免“洛阳”落到同名小镇。
        if city:
            results = requests.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params=dict(name=city, language="zh", count=10),
                timeout=9,
            ).json().get("results") or []
            if not results:
                raise ValueError("city not found")
            best = max(results, key=lambda r: r.get("population") or 0)
            place = dict(
                lat=best["latitude"], lon=best["longitude"],
                label=best.get("name") or city, key=city,
            )
        else:
            place = fallback_place or {}
            if not place.get("lat"):
                raise ValueError("ip location failed")
        j = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params=dict(
                latitude=place["lat"],
                longitude=place["lon"],
                current="temperature_2m,relative_humidity_2m,weather_code",
                daily="temperature_2m_max,temperature_2m_min,weather_code",
                timezone="auto",
                forecast_days=7,
            ),
            timeout=8,
        ).json()
        a = j["current"]
        d = j["daily"]
        sky = sky_name(a["weather_code"])
        forecast = []
        for i, day in enumerate(d.get("time", [])):
            try:
                forecast.append(dict(
                    date=day,
                    min=round(d["temperature_2m_min"][i]),
                    max=round(d["temperature_2m_max"][i]),
                    code=d["weather_code"][i],
                    sky=sky_name(d["weather_code"][i]),
                ))
            except (KeyError, IndexError, TypeError):
                break
        if get("city", "") == city:
            put("location", place)
            put("weather", dict(
                city=place["label"],
                temp=round(a["temperature_2m"]),
                detail="%s° ~ %s°    湿度 %s%%" % (
                    round(d["temperature_2m_min"][0]),
                    round(d["temperature_2m_max"][0]),
                    a["relative_humidity_2m"],
                ),
                sky=sky,
                forecast=forecast,
                source="open-meteo",
                stamp=time.time(),
            ))
            put("err", "")
    except Exception:
        if get("city", "") == city:
            put("err", "更新失败，检查城市或网络")
        logging.exception("weather")


def weather_for(city=None):
    """给助手取某个城市的实况；不传城市时用当前设置城市。"""
    if city:
        current = get("weather", {})
        if place_key(city) == place_key(current.get("city", "")) and current.get("source") == "nmc":
            return current
        row = weather_place(city)
        if not row:
            return {}
        try:
            return _nmc_weather(row)
        except Exception:
            logging.exception("weather_for")
            return {}
    data = get("weather", {})
    if not data.get("forecast") or data.get("source") != "nmc":
        weather()
        data = get("weather", {})
    return data


def weather_forecast(days=5):
    """返回含今天的未来天气预报；没有可用的缓存时尝试刷新一次。"""
    days = max(1, min(7, int(days)))
    today = time.strftime("%Y-%m-%d")
    def upcoming(data):
        return [d for d in (data.get("forecast") or []) if d.get("date", "") >= today]
    data = get("weather", {})
    forecast = upcoming(data)
    if not forecast:
        weather()
        data = get("weather", {})
        forecast = upcoming(data)
    return forecast[:days]
