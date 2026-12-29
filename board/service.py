"""开发板服务层：蓝牙串口、局域网监控、元器件网页接口和系统设置。"""

from core import *
import appearance
import web_access
import psutil
import socket
import serial
import serial.tools.list_ports
import hmac
import collections
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

# 上位机最近一次上报：协议来源(bt/lan) -> (时间戳, 数据)。
pcdata = {}
# 等待上位机执行的播放控制命令，最多保留 8 条。
pending = collections.deque(maxlen=8)
# 最近一条命令的状态文字和执行时间。
command_status = ["", 0]
def request_track(action):
    """把界面的上一首/下一首/播放/暂停请求排入待发送队列。"""
    if (
        action not in ("prev", "next", "play", "pause")
        or not music_enabled()
        or not state()[1].get("music")
    ):
        return
    with lock:
        pending.append((time.monotonic(), secrets.token_hex(12), action))
        command_status[:] = ["正在发送…", time.monotonic()]


def control():
    """取出队首命令给上位机；超过 5 秒的命令自动丢弃。"""
    with lock:
        if not music_enabled():
            pending.clear()
        while pending and time.monotonic() - pending[0][0] > 5:
            pending.popleft()
            command_status[:] = ["操作超时，请重试", time.monotonic()]
        if pending:
            return list(pending[0][1:])
        return None


# 以下模块只用于校验和缓存 QQ 音乐封面。
import base64
import hashlib
import io
from PIL import Image


def music_enabled():
    """设置中是否开启音乐同步。"""
    return get("music", True)


def music_cover():
    """设置中是否显示音乐封面。"""
    return get("art", True)


# 登录自启动文件：~/.config/autostart/labdesk.desktop。
login_entry = Path.home() / ".config/autostart/labdesk.desktop"


def autostart():
    """判断开发板登录自启当前是否开启。"""
    return login_entry.is_file()


def set_autostart(enabled):
    """切换开发板登录自启：复制桌面文件，或移动到 .disabled 备份。"""
    with lock:
        if enabled == autostart():
            return
        saved = login_entry.with_suffix(".desktop.disabled")
        source, target = (saved, login_entry) if enabled else (login_entry, saved)
        if target.exists():
            raise OSError("启动项冲突")
        if enabled and not saved.exists():
            login_entry.parent.mkdir(parents=True, exist_ok=True)
            with login_entry.open("xb") as f:
                f.write((ROOT / "labdesk.desktop").read_bytes())
        else:
            source.rename(target)


def response_for(packet, via):
    if "parcel" in packet:
        import parcel
        return {"parcel":parcel.receive(packet["parcel"])}
    reply=preferences()
    reply["scene"]=get("scene","工作")
    if packet.get("routes"):
        import subprocess
        try:
            reply["routes"]=subprocess.check_output(["hostname","-I"],timeout=1).decode().split()[:8]
        except (OSError,subprocess.SubprocessError):
            reply["routes"]=[]
    if packet.get('daily') and not packet.get('probe') and get("mode","auto") in ("auto",via):
        import daily
        reply['daily']=daily.exchange(packet['daily'])
    return reply


def preferences():
    """汇总上位机设置页面需要的当前状态。"""
    via, v = state()
    track = v.get("music", {}) if music_enabled() else {}
    return {
        "cmd": control(),
        "mode": get("mode", "auto"),
        "bt": via == "bt",
        "music": music_enabled(),
        "art": music_cover(),
        "active": bool(track),
        "cid": track.get("cid", "") if music_cover() else "",
        "autostart": autostart(),
        "city": get("city", ""),
        "weatherError": get("err", ""),
        "weatherCity": get("weather", {}).get("city", ""),
    }


def apply_settings(changes):
    """校验并保存上位机下发的设置，天气刷新放到后台线程。"""
    if not isinstance(changes, dict) or set(changes) - {"mode", "city", "autostart","scene"}:
        return
    if changes.get("scene","工作") not in ("工作","实验","休息","睡眠"):
        return
    if "autostart" in changes and type(changes["autostart"]) != bool:
        return
    if "mode" in changes and changes["mode"] not in ("auto", "lan", "bt"):
        return
    city = changes.get("city", "")
    if (
        not isinstance(city, str)
        or len(city) > 60
        or (city and (not city.isprintable() or not city.strip()))
    ):
        return
    with lock:
        if "scene" in changes:
            put("scene",changes["scene"])
        if "autostart" in changes:
            try:
                set_autostart(changes["autostart"])
            except OSError:
                logging.exception("autostart")
                return
        if "mode" in changes and changes["mode"] != get("mode", "auto"):
            put("mode", changes["mode"])
        if "city" in changes and (
            city.strip() != get("city", "") or get("err", "") not in ("", "正在更新")
        ):
            put("city", city.strip())
            put("err", "正在更新")
            pool.submit(weather)


def music_packet(item, via):
    """校验上位机上报的音乐信息，并接收/复用封面缩略图。"""
    if not music_enabled() or not isinstance(item, dict):
        return {}
    title = item.get("title")
    if not isinstance(title, str) or not title.strip():
        return {}
    track = {
        k: " ".join(str(item.get(k, "")).split())[:160]
        for k in ["title", "artist", "album"]
    }
    track.update(playing=item.get("playing") is True)
    if not music_cover():
        return track
    cid = item.get("cid", "")
    if not isinstance(cid, str) or not re.fullmatch("[a-f0-9]{20}", cid):
        return track
    old = pcdata.get(via, (0, {}))[1].get("music", {})
    if old.get("cid") == cid:
        # 同一首歌沿用已缓存的封面，避免每次上报都重复传输。
        track.update(cid=cid, image=old["image"])
    else:
        try:
            enc = item.get("cover", "")
            if enc and len(enc) <= 30000 and hashlib.sha256(enc.encode()).hexdigest()[:20] == cid:
                raw = base64.b64decode(enc, validate=True)
                with Image.open(io.BytesIO(raw), formats=["JPEG"]) as im:
                    if max(im.size) <= 260:
                        im.load()
                        track.update(cid=cid, image=raw)
        except (ValueError, TypeError, AttributeError, OSError, Image.DecompressionBombError):
            pass
    return track


def music_change(k, value):
    """保存音乐/封面开关，并同步清理已缓存的数据。"""
    put(k, value)
    for _, sample in list(pcdata.values()):
        if not value and k == "music":
            sample.pop("music", None)
        if not value and k == "art":
            item = sample.get("music", {})
            item.pop("cid", None)
            item.pop("image", None)


def report(data, via):
    """处理上位机通过蓝牙或局域网发来的监控数据和设置。"""
    if not secrets.compare_digest(str(data.get("key", "")).encode(), get("monitor").encode()):
        raise ValueError("token")
    if "settings" in data:
        apply_settings(data["settings"])
    if data.get("probe") or get("mode", "auto") not in ("auto", via):
        return
    with lock:
        if pending and data.get("completed") == pending[0][1]:
            pending.popleft()
            command_status[:] = [
                "已发送" if data.get("ok") else "播放器未响应",
                time.monotonic(),
            ]
    values = {
        k: float(data[k])
        for k in ["cpu", "mem", "total", "gpu", "temp", "up", "down"]
        if data.get(k) != None and math.isfinite(float(data[k]))
    }
    track = music_packet(data.get("music"), via)
    if track:
        values["music"] = track
    pcdata[via] = (time.monotonic(), values)


def state():
    """返回当前有效的上位机来源和数据，9 秒内没有上报视为离线。"""
    for via in sorted(("bt","lan"),key=lambda k:pcdata.get(k,(0,))[0],reverse=True):
        t, d = pcdata.get(via, (0, {}))
        if d and get("mode", "auto") in ("auto", via) and time.monotonic() - t < 9:
            return via, d
    return "", {}


def bluetooth():
    """注册 BlueZ 串口配置，并通过 DBus 接收上位机的蓝牙连接。"""
    import dbus
    import dbus.service
    import dbus.mainloop.glib
    from gi.repository import GLib

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()

    def listen(fd):
        """读取一条蓝牙串口连接上的换行分隔 JSON。"""
        with socket.socket(fileno=fd) as s:
            s.settimeout(25)
            with s.makefile("rb") as f:
                while True:
                    try:
                        raw = f.readline(48000)
                    except OSError:
                        break
                    if not raw:
                        break
                    try:
                        packet = json.loads(raw)
                        if not isinstance(packet,dict):break
                        report(packet, "bt")
                    except (ValueError,TypeError,KeyError):
                        logging.warning("Bluetooth: invalid frame or pairing error")
                        break
                    if packet.get("feedback"):
                        try:
                            s.sendall(json.dumps(response_for(packet,"bt")).encode() + b"\n")
                        except OSError:
                            break

    class Profile(dbus.service.Object):
        """BlueZ Profile1 服务，负责接受 SPP 串口连接。"""

        @dbus.service.method(
            "org.bluez.Profile1", in_signature="oha{sv}", out_signature=""
        )
        def NewConnection(self, path, fd, options):
            threading.Thread(target=listen, args=(fd.take(),), daemon=True).start()

        @dbus.service.method(
            "org.bluez.Profile1", in_signature="o", out_signature=""
        )
        def RequestDisconnection(self, path):
            pcdata.pop("bt", None)

        @dbus.service.method("org.bluez.Profile1", in_signature="", out_signature="")
        def Release(self):
            pass

    path = "/org/labdesk/serial"
    profile = Profile(bus, path)
    manager = dbus.Interface(
        bus.get_object("org.bluez", "/org/bluez"), "org.bluez.ProfileManager1"
    )
    manager.RegisterProfile(
        path,
        "00001101-0000-1000-8000-00805f9b34fb",
        dbus.Dictionary(
            dict(
                Name="LabDesk",
                Role="server",
                Channel=dbus.UInt16(12),
                RequireAuthentication=True,
            ),
            signature="sv",
        ),
    )
    GLib.MainLoop().run()


def ports():
    """列出可能连接的 GM65 USB 虚拟串口。"""
    return [
        p.device
        for p in serial.tools.list_ports.comports()
        if p.device.startswith(("/dev/ttyACM", "/dev/ttyUSB"))
    ]


def current_port():
    """按 USB 序列号找回之前选择的 GM65 串口，拔插后端口号变化也能匹配。"""
    p = get("port", None)
    if p == "":
        return ""
    uid = get("usb_id", "")
    if p is None:
        found = [
            x
            for x in serial.tools.list_ports.comports()
            if x.vid == 0x6666 and x.pid == 0x7777
        ]
        if len(found) != 1:
            return ""
        put("usb_id", found[0].serial_number or "")
        put("port", found[0].device)
        return found[0].device
    return next(
        (
            x.device
            for x in serial.tools.list_ports.comports()
            if x.serial_number == uid and uid
        ),
        "" if uid else p if p in ports() else "",
    )


def scan(port):
    """触发 GM65 扫码枪并读取一维码或立创二维码。"""
    if not port or port not in ports():
        raise ValueError("请在设置中选择 GM65 串口")
    with serial.Serial(
        port, 115200, timeout=0.15, write_timeout=1, exclusive=True
    ) as s:
        time.sleep(0.18)
        s.reset_input_buffer()
        s.write(bytes.fromhex("7e000801000201abcd"))
        end = time.monotonic() + 5.7
        buf = b""
        while time.monotonic() < end:
            buf += s.read(512)
            if len(buf) > 7 and re.fullmatch(rb"C\d+([\r\n]+)", buf[7:]):
                return buf[7:].decode().strip()
            if b"}" in buf and b"{" in buf:
                return buf[buf.index(b"{"):buf.index(b"}") + 1].decode("gb18030")
        if len(buf) > 7:
            raise ValueError("读到了其他条码，请对准立创二维码")
        raise ValueError(
            "未读到标签，请重试"
            if b"\x02\x00\x00\x01\x00\x33\x31" in buf
            else "未收到应答，检查触发模式和串口"
        )


# 网页访问码错误记录：IP -> 最近一分钟内的失败时间列表。
bad = collections.defaultdict(list)


class Handler(BaseHTTPRequestHandler):
    """同时服务元件库网页和上位机的监控/外观接口。"""

    def log_message(self, *a):
        """关闭 HTTP 访问日志，避免写满开发板日志文件。"""
        pass

    def send(self, data, status=200, kind="application/json", cookie=None):
        """统一发送响应并添加禁缓存/安全响应头。"""
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        """提供首页和手机扫码识别用的 jsQR 脚本。"""
        icon = self.path.split("?",1)[0]
        if icon in ("/favicon.ico", "/labdesk.png", "/apple-touch-icon.png"):
            return self.send((ROOT / icon[1:]).read_bytes(), 200,
                             "image/x-icon" if icon.endswith(".ico") else "image/png")
        if self.path == "/theme":
            return self.send(dict(web_access.style(), authenticated=web_access.valid_session(self.headers)))
        if self.path.split("?",1)[0] == "/scene.png":
            if not web_access.valid_session(self.headers):
                return self.send({},403)
            return self.send(web_access.background(),200,"image/png")
        if self.path in ["/", "/jsQR.js"]:
            return self.send(
                (ROOT / ("web.html" if self.path == "/" else "jsQR.js")).read_bytes(),
                200,
                "text/html; charset=utf-8" if self.path == "/" else "application/javascript",
            )
        self.send({}, 404)

    def do_POST(self):
        """处理上位机配对接口和需要访问码的元件库接口。"""
        try:
            n = int(self.headers.get("Content-Length", "0"))
            limit = {"/monitor": 48000, "/desktop/art": 5600000,"/desktop/parcel":360000}.get(self.path, 12000)
            if not 0 < n < limit or self.headers.get_content_type() != "application/json":
                raise ValueError("请求无效")

            # 外观与宠物接口用上位机配对密钥 X-Monitor，不依赖网页访问码。
            if self.path == "/desktop/parcel":
                import parcel
                self.connection.settimeout(8)
                body=self.rfile.read(n)
                key=get("monitor","").encode()
                if not key or not hmac.compare_digest(hmac.digest(key,body,"sha256").hex(),self.headers.get("X-Sign","")):
                    return self.send({"error":"配对无效"},403)
                packet=json.loads(body)
                reply=parcel.receive(packet) if "sha" in packet else {"ready":True}
                raw=json.dumps(reply)
                return self.send({"reply":raw,"sign":hmac.digest(key,hashlib.sha256(body).digest()+raw.encode(),"sha256").hex()})

            if self.path == "/desktop/art":
                if not secrets.compare_digest(
                    self.headers.get("X-Monitor", "").encode(), get("monitor").encode()
                ):
                    return self.send({"error": "上位机未配对"}, 403)
                self.connection.settimeout(30)
                data = json.loads(self.rfile.read(n))
                return self.send(
                    appearance.catalog()
                    if data.get("op") == "list"
                    else appearance.change(data)
                )

            if self.path == "/monitor":
                data = json.loads(self.rfile.read(n))
                report(data, "lan")
                return self.send(response_for(data,"lan"))

            self.connection.settimeout(12)
            data = json.loads(self.rfile.read(n))
            if self.path == "/login":
                cookie = web_access.login(self.headers,data,bad[self.client_address[0]])
                if not cookie:
                    return self.send({"error":"访问码不正确"},403)
                return self.send({"ok":True},cookie=cookie)
            if self.path == "/logout":
                return self.send({"ok":True},cookie=web_access.logout(self.headers))
            if not web_access.valid_session(self.headers):
                return self.send({"error":"请重新输入开发板访问码"},403)
            if self.path == "/search":
                import part_search
                items,note=part_search.archive(str(data.get("q","")))
                return self.send(dict(items=items,note=note))
            if self.path == "/items":
                return self.send(dict(items=listing(), pack=PACK))
            if self.path == "/prepare":
                return self.send(prepare(data))
            if self.path == "/detail":
                return self.send(detail(data["id"]))
            if self.path == "/delete-part":
                delete_part(data.get("id"), data.get("count"))
                return self.send({"ok": True})
            if self.path == "/link-part":
                number = mall.item_number(data.get("url"))
                part = detail(data["id"])
                if not valid(part["pc"]) or data.get("pc") != part["pc"]:
                    raise ValueError("请重新打开元器件详情核对立创编号")
                enrich(part["pc"], True, number)
                return self.send({"ok": True})
            if self.path == "/save":
                return self.send(dict(id=save(data)))
            if self.path == "/fetch":
                pc = data["pc"]
                if valid(pc):
                    pool.submit(enrich, pc, bool(data.get("force")))
                return self.send({})
            if self.path == "/asset" and valid(data["pc"]) and data["kind"] in ["pdf", "img"]:
                p = DATA / (data["pc"] + "." + data["kind"])
                if p.exists():
                    return self.send(
                        p.read_bytes(),
                        200,
                        "application/pdf" if p.suffix == ".pdf" else "image/jpeg",
                    )
            return self.send({}, 404)
        except ValueError as e:
            return self.send({"error": str(e)[:120]}, 400)
        except Exception:
            return self.send({"error": "操作失败，请检查输入"}, 400)


def start():
    """在后台启动网页接口和蓝牙服务，返回 HTTP 服务器供测试关闭。"""
    server = ThreadingHTTPServer(("0.0.0.0", 8765), Handler)
    server.web_thread=threading.Thread(target=server.serve_forever, daemon=True)
    server.web_thread.start()
    threading.Thread(target=mall_worker, daemon=True, name="szlcsc").start()
    server.bt_thread=threading.Thread(target=bluetooth, daemon=True)
    server.bt_thread.start()
    return server


def health_log(server):
    """Record transitions only. A stalled UI must not block the diagnostic thread."""
    previous=set()
    while True:
        time.sleep(10)
        failed=set()
        if not server.web_thread.is_alive():failed.add('web')
        if not server.bt_thread.is_alive():failed.add('bluetooth')
        if time.monotonic()-server.ui_beat>15:failed.add('ui')
        if failed!=previous:
            logging.warning('LabDesk health: %s',sorted(failed) or 'recovered')
            previous=failed
        try:
            path=DATA/'desk.log'
            if path.is_file() and path.stat().st_size>5*1024*1024:
                with path.open('rb+') as f:
                    f.seek(-1024*1024,2)
                    (DATA/'desk.log.1').write_bytes(f.read())
                    f.truncate(0)
        except OSError:
            logging.warning('Log rotation failed')
