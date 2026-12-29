"""LabDesk 开发板端 PyQt5 触摸界面。

负责首页时钟/天气/宠物/音乐/电脑监控、元器件入库、设备状态和系统设置。
界面控件都按 1280×800 固定坐标布局，适合 10.1 寸触摸屏。
"""

from service import *
from theme_profile import CLOCKS, COLORS
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
import sys
import datetime
import shutil
import subprocess
import random

# 开发板使用文件锁保证只运行一个界面进程；Windows 调试时没有 fcntl。
if os.name == "posix":
    import fcntl

# 创建 Qt 应用并加载中文字体。Windows 开发调试时手动注册系统字体。
app = QApplication(sys.argv)
app.setApplicationName("LabDesk")
if os.name == "nt":
    for f in ["msyh.ttc", "msyhbd.ttc", "segoeui.ttf"]:
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + f)
app.setFont(QFont("Microsoft YaHei" if os.name == "nt" else "Noto Sans CJK SC", 14))
themes = appearance.THEMES
pets = appearance.PETS

# 五套内置主题的备用调色板，字段顺序与 theme_profile.COLORS 一致。
from web_access import pal, set_code
# 拼音输入法候选表：拼音串 -> 候选汉字字符串。
pydict = json.loads((ROOT / "py.json").read_text())


def color(i):
    """根据主题槽位设置全局配色变量。"""
    global bg, fg, sub, a, ink, card, edge, alt
    spec = appearance.profile(i)
    bg, fg, sub, a, ink, card, edge, alt = (
        [spec["colors"][k] for k in COLORS]
        if spec
        else [s[:7] for s in pal[i if 0 <= i < 5 else 0]]
    )


def label(w, text, x, y, width, h, size=22, c=None, bold=False, center=False):
    """创建统一字体的文本标签。"""
    l = QLabel(w)
    l.setTextFormat(Qt.PlainText)
    l.setText(str(text))
    l.setGeometry(x, y, width, h)
    l.setStyleSheet(
        "background:transparent;border:none;color:%s;font-size:%dpx;font-weight:%s"
        % (c or fg, size, "bold" if bold else "normal")
    )
    l.setAlignment(Qt.AlignVCenter | (Qt.AlignHCenter if center else Qt.AlignLeft))
    l.setWordWrap(True)
    return l


def box(w, x, y, width, h, c=None, r=21):
    """创建圆角卡片或进度条背景。"""
    f = QFrame(w)
    f.setGeometry(x, y, width, h)
    f.setStyleSheet(
        "QFrame{background:%s;border-radius:%dpx;border:1px solid %s}"
        % (c or card, r, edge)
    )
    return f


def btn(w, s, x, y, width, h, fn, style=0, size=21):
    """创建统一风格的按钮并绑定点击回调。"""
    b = QPushButton(s.replace("&", "&&"), w)
    b.setGeometry(x, y, width, h)
    b.setStyleSheet(
        "QPushButton{background:%s;color:%s;border-radius:13px;"
        "font-size:%dpx;font-weight:bold;border:1px solid %s}"
        "QPushButton:pressed{background:%s;color:%s}"
        % ([card, a, edge, bg][style], [fg, ink, a, sub][style], size, edge, alt, ink)
    )
    b.clicked.connect(lambda _=False: fn())
    b.setFocusPolicy(Qt.NoFocus)
    return b


class RoundDialog(QDialog):
    """无边框圆角窗口：用 X11 shape mask 让窗口本身成为圆角方形。"""

    def __init__(self, parent, width, height, radius=24):
        super().__init__(parent, Qt.FramelessWindowHint | Qt.Dialog)
        self.setFixedSize(width, height)
        self.radius = radius
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setStyleSheet("QDialog{background:transparent;border:none;}")
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, width, height), radius, radius)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        full = QPainterPath()
        full.addRoundedRect(
            QRectF(0, 0, self.width(), self.height()), self.radius, self.radius
        )
        p.fillPath(full, QColor(bg))
        edge_path = QPainterPath()
        edge_path.addRoundedRect(
            QRectF(1, 1, self.width() - 2, self.height() - 2),
            self.radius - 1,
            self.radius - 1,
        )
        p.setPen(QPen(QColor(edge), 2))
        p.drawPath(edge_path)


def dialog(w, title, W=1020, H=700):
    """创建无边框模态圆角窗口，包含标题和关闭按钮。"""
    d = RoundDialog(w, W, H)
    label(d, title, 32, 14, W - 210, 60, 28, fg, True)
    btn(d, "关闭  ×", W - 145, 16, 119, 53, d.reject)
    return d


def msg(w, text, yes="知道了", ask=False):
    """显示提示/确认框，返回用户是否确认。"""
    d = dialog(w, "LabDesk", 690, 305)
    label(d, text, 32, 76, 628, 135, 22)
    if ask:
        btn(d, "取消", 30, 224, 190, 58, d.reject)
    btn(d, yes, 336, 224, 324, 58, d.accept, 1)
    result = d.exec_()
    d.deleteLater()
    return result


def web_code_dialog(w):
    d = dialog(w, "修改网页访问码", 590, 645)
    field = QLineEdit(d)
    field.setGeometry(35, 92, 520, 66)
    field.setPlaceholderText("4–12 位数字")
    field.setAlignment(Qt.AlignCenter)
    field.setMaxLength(12)
    field.setValidator(QRegExpValidator(QRegExp("[0-9]{0,12}"), d))
    field.setStyleSheet("background:%s;color:%s;border-radius:12px;font-size:30px" % (card, fg))
    for i, digit in enumerate("123456789"):
        btn(d, digit, 35 + 176 * (i % 3), 180 + 87 * (i // 3), 168, 76,
            lambda n=digit: field.insert(n), 0, 26)
    btn(d, "清空", 35, 441, 168, 76, field.clear, 2)
    btn(d, "0", 211, 441, 168, 76, lambda: field.insert("0"), 0, 26)
    btn(d, "退格", 387, 441, 168, 76, field.backspace, 2)
    save = btn(d, "确认新码", 35, 540, 520, 76, d.accept, 1)
    save.setEnabled(False)
    field.textChanged.connect(lambda v: save.setEnabled(len(v)>=4))
    ok = d.exec_()
    code = field.text() if ok else ""
    d.deleteLater()
    return code


def keyboard(w, title, initial):
    """打开触摸软键盘，支持 ABC 大小写和拼音输入。"""
    d = dialog(w, title, 1130, 624)
    line = QLineEdit(str(initial), d)
    line.setGeometry(30, 90, 1068, 65)
    line.setMaxLength(300)
    line.setStyleSheet(
        "background:%s;color:%s;font-size:26px;border-radius:12px;padding:8px"
        % (card, fg)
    )
    line.selectAll()
    # state：当前模式、已输入的拼音串、候选字起始下标。
    state = ["ABC", "", 0]
    letters = []
    cands = []
    term = label(d, "", 33, 159, 155, 60, 20, a)

    def refresh():
        """刷新软键盘的候选字、字母大小写和模式文字。"""
        term.setText(state[1])
        chars = pydict.get(state[1], "")
        for i, b in enumerate(cands):
            b.setText(chars[state[2] + i : state[2] + i + 1])
        for ch, b in letters:
            b.setText(ch.lower() if state[0] != "ABC" else ch)
        mode.setText(state[0])

    def key(c):
        """处理一个键盘按键，拼音模式下累积字母。"""
        if state[0] == "拼音" and c.isalpha():
            state[1] += c.lower()
            state[2] = 0
        else:
            line.insert(c.lower() if state[0] == "abc" else c)
        refresh()

    def pick(i):
        """把候选字插入输入框。"""
        if cands[i].text():
            line.insert(cands[i].text())
            state[1] = ""
            state[2] = 0
            refresh()

    def more():
        """候选字翻页。"""
        state[2] += 10
        if state[2] >= len(pydict.get(state[1], "")):
            state[2] = 0
        refresh()

    def back():
        """删除拼音字母或输入框最后一个字符。"""
        if state[1]:
            state[1] = state[1][:-1]
            state[2] = 0
            refresh()
        else:
            line.backspace()

    def toggle():
        """在 ABC、abc、拼音三种模式间切换。"""
        state[:] = [{"ABC": "abc", "abc": "拼音", "拼音": "ABC"}[state[0]], "", 0]
        refresh()

    for i in range(10):
        cands.append(btn(d, "", 190 + 78 * i, 163, 72, 54, lambda i=i: pick(i), 2))
    btn(d, "换一页", 972, 163, 126, 54, more)
    for j, r in enumerate(
        ["1234567890-+", "QWERTYUIOP./", "ASDFGHJKL_Ω%", "ZXCVBNM()µ:#"]
    ):
        for i, ch in enumerate(r):
            letters.append(
                (
                    ch,
                    btn(
                        d,
                        ch,
                        30 + 89 * i,
                        227 + 74 * j,
                        82,
                        67,
                        lambda ch=ch: key(ch),
                        0,
                        24,
                    ),
                )
            )
    mode = btn(d, "ABC", 30, 527, 150, 70, toggle, 2)
    btn(d, "空格", 190, 527, 188, 70, lambda: line.insert(" "))
    btn(
        d,
        "清空",
        389,
        527,
        140,
        70,
        lambda: (line.clear(), state.__setitem__(1, ""), refresh()),
    )
    btn(d, "退格", 539, 527, 189, 70, back)
    btn(d, "完成", 740, 527, 358, 70, d.accept, 1)
    line.returnPressed.connect(d.accept)
    d.finished.connect(d.deleteLater)
    return line.text().strip() if d.exec_() else initial


def choose(w, title, options, custom=False):
    """在列表中分页选择一项，可选手动输入。"""
    d = dialog(w, title, 980, 635)
    result = []
    page = [0]
    buttons = []

    def select(i):
        """选中当前页的一项并关闭对话框。"""
        k = page[0] * 20 + i
        if k < len(options):
            result.append(options[k])
            d.accept()

    def flip(n):
        """按 20 项一页翻页并刷新按钮文字。"""
        page[0] = (page[0] + n) % max(1, math.ceil(len(options) / 20))
        for i, b in enumerate(buttons):
            k = page[0] * 20 + i
            b.setText(options[k][:14] if k < len(options) else "")
            b.setVisible(k < len(options))

    for i in range(20):
        buttons.append(
            btn(
                d,
                "",
                32 + 231 * (i % 4),
                90 + 84 * (i // 4),
                220,
                74,
                lambda i=i: select(i),
                0,
                19,
            )
        )
    flip(0)
    if custom:
        btn(
            d,
            "手动输入",
            32,
            528,
            260,
            72,
            lambda: (result.append(keyboard(d, title, "")), d.accept()),
            1,
        )
    if len(options) > 20:
        btn(d, "下一页 ›", 674, 528, 270, 72, lambda: flip(1), 2)
    d.finished.connect(d.deleteLater)
    return result[0] if d.exec_() and result else ""


class TimeWheel(QWidget):
    """一个时间值控制两列，位置只保留不足半格的拖动量。"""
    def __init__(self, parent, first, second, low, high, clock=False, single=False):
        super().__init__(parent)
        self.single, self.clock = single, clock
        self.base = 1 if single else 60
        self.low, self.high = low*self.base, high*self.base
        self.total = self.limit(first*self.base+second)
        self.col = 0
        self.offset = self.speed = self.wheel_delta = 0.
        self.moving = False
        self.anim = QTimer(self)
        self.anim.timeout.connect(self.coast)
        self.anim.setInterval(16)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def limit(self, value):
        if self.clock:
            return value % 1440
        return max(self.low, min(self.high, value))

    def shift(self, n):
        raw = self.total+n*(1 if self.col else self.base)
        self.total = self.limit(raw)
        self.update()
        return self.clock or raw == self.total

    def move_rows(self, delta):
        self.offset += delta
        steps = round(self.offset)
        if steps and not self.shift(steps):
            self.offset = self.speed = 0.
        else:
            self.offset -= steps
        self.update()

    def coast(self):
        if abs(self.speed) > .012:
            self.move_rows(self.speed)
            self.speed *= .87
        elif abs(self.offset) > .01:
            self.offset *= .60
        else:
            self.offset = 0.
            self.anim.stop()
        self.update()

    def choose_column(self, x):
        col = int(not self.single and x >= self.width()/2)
        if col != self.col:
            self.wheel_delta = 0.
        self.col = col
        self.anim.stop()
        self.offset = self.speed = 0.

    def wheelEvent(self, e):
        ticks = e.angleDelta().y()
        pixels = e.pixelDelta().y()
        if not (ticks or pixels):
            return
        self.choose_column(e.pos().x())
        self.wheel_delta -= pixels/(self.height()/5) if pixels else ticks/120.
        steps = int(self.wheel_delta)
        self.wheel_delta -= steps
        self.shift(steps)
        e.accept()

    def mousePressEvent(self, e):
        self.dragged = self.anim.isActive()
        self.choose_column(e.x())
        self.moving = True
        self.wheel_delta = 0.
        self.start_y = self.last_y = e.y()
        self.elapsed = QElapsedTimer()
        self.elapsed.start()
        self.update()

    def mouseMoveEvent(self, e):
        if not self.moving:
            return
        if not self.dragged and abs(e.y()-self.start_y)<6:
            return
        self.dragged=True
        delta=(self.last_y-e.y())*5/self.height()
        ms=max(8,self.elapsed.restart())
        self.speed=max(-.38,min(.38,delta*16/ms))
        self.move_rows(delta)
        self.last_y=e.y()

    def mouseReleaseEvent(self, e):
        if not self.moving:
            return
        if self.last_y!=e.y():
            self.mouseMoveEvent(e)
        self.moving=False
        if not self.dragged:
            self.shift(int(e.y()*5/self.height())-2)
        elif self.elapsed.elapsed()>55 or abs(self.speed)<.15:
            self.speed=0.
        self.anim.start()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left,Qt.Key_Right,Qt.Key_Up,Qt.Key_Down):
            self.choose_column({Qt.Key_Left:0,Qt.Key_Right:self.width()}.get(e.key(),self.col*self.width()))
            self.shift({Qt.Key_Up:-1,Qt.Key_Down:1}.get(e.key(),0))
        else:
            super().keyPressEvent(e)

    def paintEvent(self, event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h=self.height()/5
        count=1 if self.single else 2
        width=self.width()/count
        highlight=QColor(a)
        highlight.setAlpha(36)
        p.setPen(Qt.NoPen)
        p.setBrush(highlight)
        p.drawRoundedRect(QRectF(0,h*2,self.width(),h),15,15)
        for col in range(count):
            for i in range(-3,4):
                raw=self.total+i*(1 if col else self.base)
                if not self.clock and raw!=self.limit(raw):
                    continue
                val=self.limit(raw)
                val=val%60 if col else val//self.base
                dist=i-(self.offset if col==self.col else 0)
                font=QFont(app.font())
                font.setPixelSize(44 if i==0 else 29)
                font.setBold(i==0)
                p.setFont(font)
                p.setPen(QColor(a if i==0 else sub))
                p.setOpacity(max(.22,1.-abs(dist)*.28))
                p.drawText(QRectF(col*width,(2+dist)*h,width,h),Qt.AlignCenter,str(val) if self.single else f"{val:02d}")
        if not self.single:
            p.setOpacity(1.)
            p.setPen(QColor(a))
            p.drawText(self.rect(),Qt.AlignCenter,":")


def wheel(w, title, value, low, high, unit=""):
    d=dialog(w,title,640,600)
    label(d,unit or "上下滑动选择",70,78,500,32,17,sub,False,True)
    panel=box(d,70,118,500,360,None,30)
    picker=TimeWheel(panel,value,0,low,high,single=True)
    picker.setGeometry(24,18,452,325)
    btn(d,"取消",100,515,200,62,d.reject,0,20)
    btn(d,"确定",340,515,200,62,d.accept,1,20)
    selected=picker.total if d.exec_() else value
    d.deleteLater()
    return selected


def _wheel_picker(w, title, first_label, second_label, first_values, second_values, first, second):
    d=dialog(w,title,760,620)
    panel=box(d,60,118,640,360,None,30)
    for x,unit in [(100,first_label),(410,second_label)]:
        label(d,unit,x,78,250,32,19,sub,False,True)
    picker=TimeWheel(panel,first,second,first_values[0],first_values[-1],first_label=="时")
    picker.setGeometry(18,12,604,335)
    btn(d,"取消",100,510,260,66,d.reject,0,20)
    btn(d,"确定",400,510,260,66,d.accept,1,20)
    result=divmod(picker.total,60) if d.exec_() else None
    d.deleteLater()
    return result


def duration(w, title, minutes, seconds, low, high):
    """分钟+秒双滚轮；返回 (分钟, 秒)，取消时返回原值。"""
    result = _wheel_picker(
        w, title, "分钟", "秒", range(low, high + 1), range(60), minutes, seconds
    )
    return result if result else (minutes, seconds)


def time_of_day(w, title, value):
    """小时+分钟双滚轮；返回 HH:MM，取消时返回原值。"""
    try:
        hour0, minute0 = map(int, value.split(":")[:2])
    except (ValueError, AttributeError):
        hour0, minute0 = 8, 0
    result = _wheel_picker(
        w, title, "时", "分", range(24), range(60), hour0, minute0
    )
    return "%02d:%02d" % result if result else value


def after(w, f, cb):
    """轮询后台 Future，完成后回调结果。"""
    t = QTimer(w)

    def done():
        if f.done():
            t.stop()
            try:
                v = f.result()
            except Exception as e:
                msg(w, str(e))
                return
            cb(v)

    t.timeout.connect(done)
    t.start(120)


def art_pixmap(kind, slot):
    """读取自定义素材，不存在时回退到内置主题图片。"""
    pix = QPixmap()
    raw = appearance.read(kind, slot)
    if raw:
        pix.loadFromData(raw, "PNG")
    if pix.isNull() and kind == "theme":
        pix.load(str(ROOT / ("scene%d.png" % slot)))
    return pix


class Pet(QWidget):
    """首页桌面宠物控件，支持程序绘制、动作图和点击互动。"""

    def __init__(self, w):
        """初始化宠物控件、动画定时器和图层。"""
        super().__init__(w)
        self.setGeometry(548, 433, 275, 230)
        self.mini = self.cup = False
        self.instant = False
        self.pressed = False
        self.hold = QTimer(self)
        self.hold.setSingleShot(True)
        self.hold.timeout.connect(self.voice)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        # t 是动画帧计数；event/until 控制气泡文字和显示时长；
        # last 用于判断宠物是否长时间无人互动而进入睡眠。
        self.t = 0
        self.event = ""
        self.until = 0
        self.last = time.time()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.sheet = QPixmap()
        self.back = QPixmap()

    def reload(self):
        """重新读取当前宠物槽位并启动帧动画。"""
        # 槽位 0–4 是程序绘制的内置宠物，>=5 是上传的动作图。
        self.pet_id = get("pet", 0)
        self.sheet = art_pixmap("pet", self.pet_id)
        self.started = time.monotonic()
        self.action = 3
        self.timer.start(240 if self.sheet.isNull() else 125)
        self.update()

    def step(self):
        """动画定时器回调，只按需重绘以降低 CPU 占用。"""
        self.t += 1
        if (
            not self.sheet.isNull()
            or self.t % 100 < 40
            or self.t % 30 < 2
            or (time.time() < self.until + 0.5)
            or (self.t % 12 == 0)
        ):
            self.update()

    def speak(self, s, action=3):
        """让宠物显示一句话并切换到指定动作。"""
        self.event = s
        self.until = time.time() + 4
        self.last = time.time()
        self.action = action
        self.started = time.monotonic()
        self.update()

    def sprite(self, q):
        """计算动作行、帧和位移，把动作图当前帧画到控件上。"""
        tick = int((time.monotonic() - self.started) * 8)
        elapsed = time.time() - self.last
        # 动作行：0 待机，1 行走，2 睡眠，3 触摸，4 扫码，5 入库成功。
        # 互动动作优先；长时间无操作进入睡眠，否则按周期行走。
        row = (
            self.action
            if time.time() < self.until
            else {"睡眠":2,"学习":0,"忙碌":1}.get(getattr(self,"mood",""),2 if elapsed > 120 else 1 if 96 <= tick % 160 else 0)
        )
        frame = tick // (2 if row in (0, 2) else 1) % 8
        phase = tick % 160 - 96 if row == 1 else 0
        x = 57 + round(48 * math.sin(phase * math.pi / 32))
        n = self.sheet.width() // 8
        q.setRenderHint(QPainter.SmoothPixmapTransform, False)
        if 16 < phase <= 48:
            q.translate(2 * x + 160, 0)
            q.scale(-1, 1)
        q.drawPixmap(
            QRect(x, 64, 160, 160), self.sheet, QRect(frame * n, row * n, n, n)
        )
        smart.decorate(self,q,x+80,164)

    def mousePressEvent(self, e):
        # 日常助手里的小宠物点一下就能说话；首页宠物仍用长按，避免误触。
        self.pressed = True
        if not self.instant:
            self.hold.start(650)

    def voice(self):
        """打开语音助手。"""
        if self.isVisible():
            self.window().speak_ai()

    def mouseReleaseEvent(self, e):
        """日常宠物单点进入语音；首页宠物短按只显示互动文字。"""
        if self.instant:
            if self.pressed and self.rect().contains(e.pos()):
                self.voice()
            self.pressed = False
            return
        if not self.hold.isActive():
            return
        self.hold.stop()
        if not self.rect().contains(e.pos()):
            return
        smart.touch(self)

    def paintEvent(self, e):
        """绘制宠物背景、气泡和程序生成的内置像素宠物。"""
        q = QPainter(self)
        q.drawPixmap(0, 0, self.back)
        if self.mini:
            q.scale(.49,.49)
            q.translate(0,-47)
        elif self.width()<275:q.scale(.86,.9)
        p = self.pet_id if 0 <= self.pet_id < 5 else 0
        sleep = getattr(self,"mood","")=="睡眠" or not getattr(self,"mood","") and time.time() - self.last > 120 and (
            not self.sheet.isNull() or self.t % 500 > 180
        )
        # 气泡文字：互动事件优先，否则睡眠时显示 "Z z z"。
        s = self.event if self.until > time.time() else "Z z z" if sleep else ""
        if not s:s={"学习":"专心学习中","忙碌":"电脑忙碌中…"}.get(getattr(self,"mood",""),"")
        if s and not self.mini:
            q.setBrush(QColor(card))
            q.setPen(QColor(edge))
            q.drawRoundedRect(5, 0, 264, 47, 18, 18)
            q.setPen(QColor(a))
            q.drawText(QRect(5, 0, 264, 47), Qt.AlignCenter, s)
        if not self.sheet.isNull():
            self.sprite(q)
            return
        # 没有动作图时，用字符画绘制五种内置像素宠物。
        c = {
            "#": "#241c30",
            "o": ["#ff9d43", "#504963", "#efede4", "#61c8e5", "#e16a29"][p],
            "b": ["#d96130", "#393449", "#312c36", "#4b7cbd", "#b44b20"][p],
            "w": "#fff4e3",
            "p": "#ff8186",
        }
        cat = [
            "..##......##........",
            "..#o#....#o#........",
            "..#po####op#........",
            "..#oooobbooo#.......",
            ".#oooboboooo#.......",
            ".#owwwwwwwwo#.......",
            ".#w#wwwww#wwo#......",
            ".#w#wwpww#wwo#....##",
            ".#ppww#wwwpp#....#w#",
            "..#wwwwwwww#....#wo#",
            "...#bbbbbbbo#..#oo#.",
            "...#owwwwooob##ob#..",
            "..#oowwwwbooo#oo#...",
            "..#oowwwwoooboo#....",
            "..#ww#ww#wwwo##.....",
            "..############......",
        ]
        # 机器猫和狐狸的耳朵/头部与橘猫不同，覆盖前三行。
        if p == 3:
            cat[0] = "......pp......"
            cat[1] = "......##......"
            cat[2] = "..##########.."
        if p == 4:
            cat[0] = ".##........##"
            cat[1] = ".#o#......#o#"
        # 没有气泡时每 100 帧中有 38 帧向左/右行走。
        walking = not s and self.t % 100 < 38
        y = 70 - (
            int(abs(math.sin(self.t * 0.85)) * 13)
            if s and (not sleep)
            else 4 * (self.t % 2) if walking else 0
        )
        x = 26 + int(29 * math.sin(self.t % 100 * math.pi / 19)) if walking else 26
        for j, row in enumerate(cat):
            for i, v in enumerate(row):
                if v == ".":
                    continue
                if (sleep or self.t % 30 == 0) and j == 7 and (i in (3, 9)):
                    v = "w"
                q.fillRect(
                    x + i * 10,
                    y + j * 10 + (int(math.sin(self.t * 0.37) * 6) if i >= 16 else 0),
                    10,
                    10,
                    QColor(c[v]),
                )


        smart.decorate(self,q,x+75,y+105)
        if self.cup:
            q.fillRect(x+87,y+107,42,44,QColor('#bcf5ff'))
            q.fillRect(x+92,y+115,32,31,QColor('#328bca'))

class MusicCard(QWidget):
    """音乐卡片；小卡片展示信息，点击后打开播放控制弹窗。"""

    def __init__(self, parent, large=False):
        """初始化音乐卡片的位置、状态和封面缓存。"""
        super().__init__(parent)
        self.large = large
        self.setGeometry(*((32, 94, 928, 344) if large else (40, 510, 487, 148)))
        self.track = None
        self.artwork = QPixmap()
        self.setCursor(Qt.PointingHandCursor)
        self.hide()

    def refresh(self):
        """从当前电脑数据中刷新歌曲信息与封面。"""
        via, sample = state()
        song = sample.get("music") if music_enabled() else None
        if not song:
            self.track = None
            self.artwork = QPixmap()
            self.hide()
            return False
        if self.track != song:
            # 只有歌曲内容或封面 cid 变化时才重新解码封面图。
            if not self.track or self.track.get("cid") != song.get("cid"):
                self.artwork = QPixmap()
                if song.get("image") and music_cover():
                    self.artwork.loadFromData(song["image"], "JPEG")
            self.track = song.copy()
            self.update()
        self.show()
        return True

    def mousePressEvent(self, e):
        """点击小卡片打开大卡片播放控制弹窗。"""
        if self.large or not self.track:
            return
        win = dialog(self.window(), "QQ 音乐 · 播放控制", 992, 720)
        bigger = MusicCard(win, True)
        btn(win, "上一首", 32, 454, 276, 76, lambda: request_track("prev"))
        toggle = btn(
            win,
            "播放",
            326,
            454,
            340,
            76,
            lambda: request_track(
                "pause" if (bigger.track or {}).get("playing") else "play"
            ),
            1,
            25,
        )
        btn(win, "下一首", 684, 454, 276, 76, lambda: request_track("next"))
        status = label(win, "", 32, 536, 928, 44, 19, sub, False, True)
        vol = label(win, "", 305, 591, 382, 76, 24, fg, True, True)

        def volume(delta=0):
            sink = "alsa_output.platform-rk809-sound.HiFi__hw_rockchiprk809co__sink"
            try:
                out = subprocess.check_output(
                    ["pactl", "get-sink-volume", sink], timeout=0.4
                )
                value = int(re.search(b"(\\d+)%", out).group(1))
                if delta:
                    value = max(0, min(100, value + delta))
                    subprocess.run(
                        ["pactl", "set-sink-volume", sink, str(value) + "%"],
                        timeout=0.4,
                        check=True,
                    )
                vol.setText("开发板音量   %d%%" % value)
            except (OSError, subprocess.SubprocessError, AttributeError):
                vol.setText("音量暂不可用")

        btn(win, "音量 −", 32, 591, 276, 76, lambda: volume(-5))
        btn(win, "音量 ＋", 684, 591, 276, 76, lambda: volume(5))

        def update_player():
            if not bigger.refresh():
                win.reject()
                return
            toggle.setText("暂停" if bigger.track.get("playing") else "播放")
            control()
            status.setText(
                command_status[0]
                if time.monotonic() - command_status[1] < 5
                else "通过 Windows 上位机控制 QQ 音乐"
            )

        volume()
        update_player()
        # 每 450ms 轮询一次歌曲状态和命令执行结果。
        tick = QTimer(win)
        tick.timeout.connect(update_player)
        tick.start(450)
        win.exec_()
        win.deleteLater()

    def paintEvent(self, e):
        """绘制封面、曲名、歌手、专辑和播放状态。"""
        if not self.track:
            return
        t = self.track
        big = self.large
        q = QPainter(self)
        q.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        q.setBrush(QColor(card))
        q.setPen(QColor(edge))
        q.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 22, 22)
        # 左侧是正方形封面，右侧是文字区；大卡片文字更大。
        margin = 24 if big else 16
        side = self.height() - 2 * margin
        area = QRect(margin, margin, side, side)
        q.save()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(area), 14, 14)
        q.setClipPath(clip)
        if not self.artwork.isNull():
            img = self.artwork
            s = min(img.width(), img.height())
            q.drawPixmap(
                area, img, QRect((img.width() - s) // 2, (img.height() - s) // 2, s, s)
            )
        else:
            q.fillRect(area, QColor(edge))
            q.setPen(QColor(a))
            font = QFont("DejaVu Sans")
            font.setPixelSize(side // 2)
            q.setFont(font)
            q.drawText(area, Qt.AlignCenter, "♫")
        q.restore()
        left = side + margin + (30 if big else 20)

        def write(text, top, h, px, tint, weight=False, wrap=False, offset=0):
            """在指定区域绘制文本，必要时省略或自动换行。"""
            font = QFont(app.font())
            font.setPixelSize(px)
            font.setBold(weight)
            q.setFont(font)
            q.setPen(QColor(tint))
            region = QRect(left + offset, top, self.width() - left - margin - offset, h)
            if not wrap:
                text = QFontMetrics(font).elidedText(
                    text, Qt.ElideRight, region.width()
                )
            q.drawText(
                region,
                Qt.AlignVCenter | Qt.AlignLeft | (Qt.TextWrapAnywhere if wrap else 0),
                text,
            )

        # 用几根小竖条表示播放/暂停状态。
        y = 58 if big else 32
        for j, height in enumerate([11, 20, 15, 8] if t["playing"] else [13, 13]):
            q.fillRect(left + j * 7, y - height // 2, 4, height, QColor(a))
        write(
            "QQ 音乐   ·   " + ("播放中" if t["playing"] else "已暂停"),
            y - 17,
            34,
            21 if big else 17,
            a,
            True,
            offset=37,
        )
        if big:
            write(t["title"], 85, 109, 34, fg, True, True)
            write(t["artist"] or "未知歌手", 201, 54, 26, fg)
            write(t["album"], 260, 53, 20, sub)
        else:
            write(t["title"], 50, 49, 27, fg, True)
            write(t["artist"] or "未知歌手", 99, 34, 20, sub)
        q.end()


sys.modules.setdefault('desk',sys.modules[__name__])
import daily
from dashboard import Dashboard,Devices
import smart,bench,part_search

class Desk(QWidget,Dashboard):
    bench_ui=bench.bench_ui
    """主窗口：页面切换、定时刷新、设备设置和入库流程。"""

    def __init__(self):
        """创建固定尺寸的无边框主窗口并启动定时器。"""
        super().__init__()
        self.setFixedSize(1280, 800)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.page = ""
        self.dev=Devices()
        self.sounded=set()
        self.search = ""
        self.loc = ""
        self.index = 0
        self.tab = None
        self.theme = get("theme", 0)
        color(self.theme)
        self.smart=smart.Smart(self)
        self.screen("bench" if self.smart.scene=="实验" else "home")
        # 1 秒刷新界面动态数据，30 分钟刷新一次天气，启动时立即拉取一次。
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.wtimer = QTimer(self)
        self.wtimer.timeout.connect(lambda: pool.submit(weather))
        self.wtimer.start(1800000)
        pool.submit(weather)
        # 启动后后台预热轻量本地识别模型，避免第一次长按还要等待加载。
        # 测试会设置 LAB_DATA 使用隔离数据库，此时不预热。
        if not os.getenv("LAB_DATA"):
            try:
                voice = daily.voice_settings()
                if (
                    voice["asr"] == "local"
                    and voice["localModel"] in ("auto", "light")
                    and daily.voice_available().get("light")
                ):
                    import assistant

                    pool.submit(assistant.warm)
            except Exception:
                pass

    def screen(self, page):
        """切换到指定页面并重新创建页面控件。"""
        if page == "settings" and self.page != "settings":
            self.settings_origin = self.page or "home"
        # 每次进入页面都重建控件，避免旧页面的输入状态和定时器残留。
        if self.tab:
            self.tab.hide()
            self.tab.deleteLater()
        self.page = page
        self.notice=None
        w = self.tab = QWidget(self)
        w.setGeometry(0, 0, 1280, 800)
        w.setObjectName("canvas")
        w.setStyleSheet("#canvas{background:" + bg + ";}")
        if page == "home":
            self.scene = QLabel(w)
            self.scene.setGeometry(0, 0, 1280, 800)
            self.art_version = None
        label(
            w,
            {
                "home": "⌁  LabDesk    /    电子实验室",
                "bench":"实验工作台",
                "list": "元器件管理",
                "status": "设备状态",
                "daily": "日常助手",
                "settings": "系统设置",
            }[page],
            42,
            22,
            560,
            55,
            27,
            fg,
            True,
        )
        self.status = label(w, "", 622, 25, 468, 52, 18, sub, False, True)
        in_settings = page == "settings"
        if in_settings:
            btn(w,"显示与休眠",423,23,180,54,self.smart.display,2,19)
        else:
            btn(w,"场景 · "+self.smart.scene,423,23,180,54,self.smart.menu,2,19)
        target = self.settings_origin if in_settings else "settings"
        btn(w, "关闭设置" if in_settings else "设置", 1110, 23, 130, 54,
            lambda: self.screen(target), 1 if in_settings else 2, 20)
        for j, (name, k) in enumerate(
            [
                ("⌂   首页", "home"),
                ("▣   元器件", "list"),
                ("◷   日常助手", "daily"),
                ("工作台", "bench"),
                ("▤   设备状态", "status"),
                ("＋   扫码", "scan"),
            ]
        ):
            nav=btn(
                w,
                name,
                40 + 202 * j,
                692,
                191,
                79,
                self.scan if k == "scan" else lambda k=k: self.screen(k),
                1 if k == "scan" else 2 if k == page else 0,
                24,
            )
            if k=="bench":
                icon=QPixmap(28,26)
                icon.fill(Qt.transparent)
                p=QPainter(icon)
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(QPen(QColor(a if k==page else fg),2))
                p.drawRoundedRect(2,7,24,17,3,3)
                p.drawPolyline(QPolygon([QPoint(9,7),QPoint(9,3),QPoint(19,3),QPoint(19,7)]))
                p.drawLine(2,14,26,14)
                p.drawLine(14,12,14,17)
                p.end()
                nav.setIcon(QIcon(icon))
                nav.setIconSize(QSize(24,23))
                nav.setText("  工作台")
        getattr(self, page + "_ui")(w)
        self.tick()
        w.show()

    def home_ui(self, w):
        """创建首页：时钟、天气、音乐、宠物、监控和导航。"""
        self.clock = label(w, "", 42, 87, 750, 237, 178, fg, True)
        # 自建主题自带时钟样式；内置主题按槽位选择字体。
        spec = appearance.profile(self.theme)
        style = (
            CLOCKS.index(spec["clock"])
            if spec
            else self.theme if 0 <= self.theme < 5 else 0
        )
        self.clock.setStyleSheet(
            "color:%s;font: %s %dpx '%s';background:transparent"
            % (
                fg,
                ["bold", "bold", "normal", "italic bold", "bold"][style],
                176,
                [
                    "DejaVu Sans",
                    "DejaVu Sans Mono",
                    "DejaVu Sans",
                    "Liberation Sans",
                    "DejaVu Serif",
                ][style],
            )
        )
        self.date = label(w, "", 55, 326, 610, 62, 29)
        self.temp = label(w, "", 49, 405, 205, 82, 52, a, True)
        self.place = label(w, "", 259, 406, 433, 45, 23)
        self.hum = label(w, "", 260, 451, 465, 42, 17, fg)
        self.nowplaying = MusicCard(w)
        self.pet = Pet(w)
        box(w, 818, 108, 422, 398)
        label(w, "▣  我的电脑", 846, 127, 208, 46, 23, fg, True)
        self.link = label(w, "", 1038, 127, 181, 46, 18, a, False, True)
        self.metrics = []
        # 三行监控：左边文字，右边进度条；进度条宽度最大 360px。
        for j, s in enumerate(["CPU", "GPU", "内存"]):
            y = 190 + 77 * j
            label(w, s, 847, y, 76, 38, 21, fg, True)
            l = label(w, "", 927, y, 270, 38, 21)
            box(w, 847, y + 48, 360, 8, edge, 4)
            bar = box(w, 847, y + 48, 5, 8, alt if j == 1 else a, 4)
            self.metrics.append((l, bar))
        self.speed = label(w, "", 847, 425, 374, 55, 20)
        self.smart.home(w)

    def tick(self):
        """每秒刷新页面上的时间、天气、监控、状态等动态内容。"""
        selected = get("theme", 0)
        # 有弹窗时不切换页面；主题或设置被其他客户端改动时重新进入当前页。
        if self.theme != selected and (not app.activeModalWidget()):
            self.theme = selected
            color(selected)
            self.screen(self.page)
            return
        if (
            self.page == "settings"
            and getattr(self, "settings_snapshot", None)
            != (get("mode", "auto"), get("city", ""), get("pet", 0), autostart())
            and (not app.activeModalWidget())
        ):
            self.screen("settings")
            return
        via, v = state()
        connected = {"bt": "蓝牙", "lan": "局域网", "": "未连接"}[via]
        now = datetime.datetime.now()
        self.status.setText(
            ("GM65  已连接" if current_port() else "GM65  未连接")
            + "      ·      电脑  "
            + connected
            + "     "
            + ("" if self.page == "home" else now.strftime("%H:%M"))
        )
        if self.page == "home":
            pet_id = get("pet", 0)
            versions = (
                appearance.version("theme", self.theme),
                pet_id,
                appearance.version("pet", pet_id),
            )
            # 主题、宠物或原始素材版本变化时重新载入背景和宠物。
            if versions != self.art_version:
                scene = art_pixmap("theme", self.theme)
                self.scene.setPixmap(scene)
                self.pet.back = scene.copy(self.pet.geometry())
                self.pet.reload()
                self.art_version = versions
            if self.clock.text() != now.strftime("%H:%M"):
                self.clock.setText(now.strftime("%H:%M"))
            self.date.setText(
                now.strftime("%m 月 %d 日   星期") + "一二三四五六日"[now.weekday()]
            )
            # 天气只有晴天显示太阳，其他天气统一显示云朵。
            z = get("weather", {})
            self.temp.setText(
                ("☀ " if z.get("sky") == "晴" else "☁ ") + str(z.get("temp", "—")) + "°"
            )
            self.place.setText(
                (
                    z.get("city", "天气")
                    + "  "
                    + z.get("sky", "")
                    + "  "
                    + (
                        "上次更新 " + time.strftime("%H:%M", time.localtime(z["stamp"]))
                        if z and (time.time() - z["stamp"] > 3600 or get("err"))
                        else ""
                    )
                )[:25]
            )
            self.hum.setText(z.get("detail", get("err") or "正在定位…"))
            self.nowplaying.refresh()
            self.link.setText(connected)
            # 把 CPU/GPU/内存百分比同时显示为文字和进度条。
            for k, (l, bar) in zip(["cpu", "gpu", "mem"], self.metrics):
                val = v.get(k)
                extra = ""
                if k == "gpu" and "temp" in v:
                    extra = "      %.0f °C" % v["temp"]
                if k == "mem" and "total" in v and (val != None):
                    extra = "   %.1f / %.1f GB" % (v["total"] * val / 100, v["total"])
                l.setText("—" if val == None else "%.0f%%" % val + extra)
                bar.setFixedWidth(int(min(100, max(0, val or 0)) * 3.6))
            self.speed.setText(
                "↓ %.2f MB/s      ↑ %.2f MB/s" % (v["down"], v["up"])
                if "up" in v and "down" in v
                else "等待电脑连接" if not v else "网速暂无数据"
            )
        self.dev.read(v)
        stamp=int(time.time())
        data=daily.tick(stamp)
        self.smart.tick(data,via,v,now)
        if self.page=="status":self.update_status()
        if self.page=="daily":self.update_daily(data,stamp)
        self.reminders(data,stamp)

    def settings_ui(self, w):
        """创建设置页，处理主题、天气、串口和自启动。"""
        self.settings_snapshot = (
            get("mode", "auto"),
            get("city", ""),
            get("pet", 0),
            autostart(),
        )

        def change(k, v):
            """保存一个设置并刷新设置页。"""
            put(k, v)
            if k == "theme":
                self.theme = v
                color(v)
            self.screen("settings")

        def more(k):
            """打开全部主题/宠物列表并应用所选项目。"""
            names = appearance.theme_names() if k == "theme" else appearance.pet_names()
            options = list(names.values())
            selected = choose(
                w,
                ("全部主题" if k == "theme" else "全部宠物")
                + " · 当前使用 "
                + names.get(get(k, 0), ""),
                options,
            )
            if selected:
                change(k, list(names)[options.index(selected)])

        for j, (title, k, items, values, default) in enumerate(
            [
                ("主题", "theme", themes, range(5), 0),
                ("宠物", "pet", pets, range(5), 0),
                (
                    "电脑通信",
                    "mode",
                    ["自动 · 蓝牙优先", "仅蓝牙", "仅局域网"],
                    ["auto", "bt", "lan"],
                    "auto",
                ),
            ]
        ):
            y = 108 + 87 * j
            label(w, title, 44, y, 140, 65, 22, sub)
            width = 1040 // len(items)
            if k in ("theme", "pet"):
                if k=="pet":
                    btn(w,"宠物成长",196+6*148,y,136,65,self.smart.growth,2,19)
                width = 148 if k=="pet" else 1040 // 6
                btn(
                    w,
                    "全部主题 ›" if k == "theme" else "全部宠物 ›",
                    196 + 5 * width,
                    y,
                    width - 12,
                    65,
                    lambda k=k: more(k),
                    1 if get(k, 0) >= 5 else 2,
                    19,
                )
            for i, v in enumerate(values):
                btn(
                    w,
                    items[i],
                    196 + width * i,
                    y,
                    width - 12,
                    65,
                    lambda k=k, v=v: change(k, v),
                    1 if get(k, default) == v else 0,
                    20,
                )

        def city(aut):
            """保存手动城市或切换为自动定位。"""
            v = (
                ""
                if aut
                else keyboard(w, "天气城市 · 点 ABC 两次切换拼音", get("city", ""))
            )
            if not v and (not aut):
                return
            put("city", v)
            put("err", "正在更新")
            pool.submit(weather)
            self.screen("settings")

        label(w, "天气", 44, 369, 135, 66, 22, sub)
        btn(
            w,
            "自动定位",
            196,
            369,
            203,
            65,
            lambda: city(True),
            2 if not get("city") else 0,
        )
        btn(w, get("city") or "手动设置城市", 410, 369, 253, 65, lambda: city(False))

        def port():
            """选择连接 GM65 的串口。"""
            v = choose(w, "选择连接 GM65 的端口", ports() + ["断开"])
            if v:
                put(
                    "usb_id",
                    next(
                        (
                            p.serial_number or ""
                            for p in serial.tools.list_ports.comports()
                            if p.device == v
                        ),
                        "",
                    ),
                )
                change("port", "" if v == "断开" else v)

        btn(w, "GM65   " + (current_port() or "选择 USB 串口"), 680, 369, 546, 65, port)
        box(w, 42, 461, 1186, 114)
        # 显示一个非回环 IPv4 地址，方便设备不支持 mDNS 时直连网页。
        address = next(
            (
                x.address
                for group in psutil.net_if_addrs().values()
                for x in group
                if x.family == socket.AF_INET and (not x.address.startswith("127."))
            ),
            "离线",
        )
        def edit_web():
            code = web_code_dialog(w)
            if not code:
                return
            if not re.fullmatch("[0-9]{4,12}", code):
                msg(self,"请输入 4–12 位数字")
                return
            if msg(self,"新访问码 "+code+"，保存后所有已登录浏览器需要重新配对。","确认更改",True):
                set_code(code)
                self.screen("settings")

        label(w,"http://labdesk.local    ·    "+address+":8765",69,469,638,50,21,a,True)
        label(w,"访问码  "+get("web"),720,469,285,50,21,fg,True)
        btn(w,"修改访问码",1010,467,194,52,edit_web,2,19)
        label(
            w,
            "仅在可信局域网中使用   ·   天气 Open-Meteo   ·   定位 ipwho.is   ·   元件 JLCPCB",
            69,
            521,
            1130,
            44,
            18,
            sub,
        )

        def music_switch(k):
            """切换音乐或封面显示开关。"""
            music_change(k, not get(k, True))
            self.screen("settings")

        btn(
            w,
            "QQ 音乐  " + ("开" if music_enabled() else "关"),
            43,
            598,
            213,
            65,
            lambda: music_switch("music"),
            1 if music_enabled() else 0,
            20,
        )
        btn(
            w,
            "专辑封面  " + ("开" if music_cover() else "关"),
            269,
            598,
            199,
            65,
            lambda: music_switch("art"),
            2 if music_cover() else 0,
            19,
        )

        def toggle_login():
            """切换开发板登录自启动。"""
            try:
                set_autostart(not autostart())
            except OSError:
                msg(self, "无法更新登录启动项")
                return
            self.screen("settings")

        btn(
            w,
            "登录自启动  " + ("开" if autostart() else "关"),
            483,
            598,
            246,
            65,
            toggle_login,
            1 if autostart() else 0,
            19,
        )
        label(
            w,
            (
                "蓝牙就绪"
                if list(Path("/sys/class/bluetooth").glob("hci*"))
                else "未识别蓝牙"
            )
            + "  "
            + get("err", ""),
            819,
            69,
            405,
            35,
            15,
            sub,
        )

        def bt_settings():
            """打开系统蓝牙设置窗口。"""
            if os.name == "posix":
                subprocess.Popen(["gnome-control-center", "bluetooth"])
                self.showMinimized()

        btn(w, "蓝牙配对", 744, 598, 230, 65, bt_settings)
        btn(w, "退出 LabDesk", 994, 598, 230, 65, self.leave)

    def leave(self):
        """选择最小化或退出开发板程序。"""
        d = dialog(self, "退出 LabDesk", 820, 305)
        label(
            d,
            "退出 LabDesk 会暂停网页服务；最小化会关闭设置页并在后台继续运行。\n"
            "可从应用菜单重新打开。",
            32,
            76,
            756,
            135,
            22,
        )
        btn(d, "取消", 30, 224, 180, 58, d.reject)
        btn(d, "最小化", 230, 224, 250, 58, lambda: d.done(2))
        btn(d, "退出 LabDesk", 500, 224, 290, 58, d.accept, 1)
        result = d.exec_()
        d.deleteLater()
        if result == 2:
            self.showMinimized()
        elif result == 1:
            app.quit()

    def showMinimized(self):
        """最小化后关闭设置页，避免切换页面时闪一下。"""
        super().showMinimized()
        if self.page == "settings":
            QTimer.singleShot(300, self.close_settings_after_minimize)

    def close_settings_after_minimize(self):
        """窗口已经最小化后，再切回进入设置前的页面。"""
        if self.page == "settings" and self.isMinimized():
            self.screen(getattr(self, "settings_origin", "home"))

    def keyPressEvent(self, e):
        """按 Esc 返回首页。"""
        if e.key() == Qt.Key_Escape:
            self.screen("home")

    def list_ui(self, w):
        """创建元器件列表页，支持搜索、库位筛选和分页。"""

        def query():
            """弹出软键盘修改搜索关键字。"""
            self.search = keyboard(w, "查找元器件", self.search)
            refresh()

        def filt():
            """选择库位筛选条件。"""
            v = choose(
                w,
                "按库位筛选",
                ["全部库位"] + sorted(set((i["loc"] for i in listing()))),
            )
            if v:
                self.loc = "" if v == "全部库位" else v
                refresh()

        def refresh():
            """重置页码并刷新列表。"""
            self.index = 0
            self.screen("list")

        btn(
            w,
            self.search[:26] or "搜索名称、型号、封装或立创编号",
            40,
            99,
            572,
            65,
            query,
        )
        btn(w, self.loc or "全部库位", 625, 99, 184, 65, filt, 2)
        btn(w, "刷新", 821, 99, 112, 65, lambda: self.screen("list"))
        btn(w, "＋ 自定义入库", 946, 99, 294, 65, lambda: self.form(prepare({})), 1)
        records,note=part_search.archive(self.search)
        self.found=[i for i in records if not self.loc or self.loc==i["loc"]]
        if note.startswith("近似"):self.status.setText(note)
        # 列表每页显示 5 行，页码超出范围时回到最后一页。
        self.index = min(self.index, max(0, (len(self.found) - 1) // 5))
        for x, s in zip(
            [60, 490, 723, 929, 1074],
            ["名称 / 型号", "封装", "立创编号", "库位", "最近入库"],
        ):
            label(w, s, x, 173, 169, 47, 18, sub)
        for j, i in enumerate(self.found[self.index * 5 : self.index * 5 + 5]):
            y = 223 + 73 * j
            b = btn(w, "", 40, y, 1200, 67, lambda i=i: self.detail_ui(i["id"]))
            for x, width, k in [
                (20, 414, "name"),
                (450, 211, "pkg"),
                (683, 202, "pc"),
                (889, 137, "loc"),
                (1034, 153, "qty"),
            ]:
                l = label(
                    b,
                    str(i[k] or "—"),
                    x,
                    0,
                    width,
                    66,
                    19,
                    a if k == "loc" else fg,
                    k == "loc",
                )
                l.setAttribute(Qt.WA_TransparentForMouseEvents)
        total = max(1, math.ceil(len(self.found) / 5))
        label(
            w,
            "共 %s 条档案     第 %d / %d 页" % (len(self.found), self.index + 1, total),
            49,
            601,
            468,
            65,
            20,
            sub,
        )

        def move(j):
            """翻到上一页或下一页。"""
            self.index = (self.index + j) % total
            self.screen("list")

        btn(w, "连续扫码入库", 530, 600, 280, 62, self.batch_scan, 1)
        btn(w, "上页", 831, 600, 190, 62, lambda: move(-1))
        btn(w, "下页", 1040, 600, 200, 62, lambda: move(1))

    def detail_ui(self, pid):
        """打开元器件详情，展示历史记录和资料入口。"""
        try:
            i = detail(pid)
        except ValueError as exc:
            msg(self, str(exc))
            self.screen("list")
            return
        m = i["meta"]
        d = dialog(self, "元器件详情", 1090, 716)
        label(d, i["name"], 35, 82, 817, 78, 27, a, True)
        label(
            d,
            "   /   ".join([i["pc"] or "手动档案", i["pkg"] or "未标注封装", i["loc"]]),
            35,
            166,
            820,
            54,
        )
        label(
            d,
            (m.get("name", "") + "   " + m.get("spec", ""))[:110],
            35,
            222,
            802,
            87,
            17,
            sub,
        )
        label(d, m.get("status",""), 35, 309, 820, 38, 16, sub)
        f = DATA / (i["pc"] + ".img")
        if f.exists():
            label(d, "", 870, 108, 174, 176).setPixmap(
                QPixmap(str(f)).scaled(
                    172, 172, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
        h = QListWidget(d)
        h.setGeometry(36, 353, 1014, 237)
        h.setStyleSheet(
            "QListWidget{background:"
            + card
            + ";color:"
            + fg
            + ";border:none;font-size:19px}QListWidget::item{height:57px}"
        )
        QScroller.grabGesture(h.viewport(), QScroller.LeftMouseButtonGesture)
        for r in i["history"]:
            h.addItem(
                "   %s      %s      入库 %s      %s"
                % (r["dt"], r["loc"], r["qty"] or "—", r["ord"])
            )
        if i["source"]:
            h.addItem("   旧表导入 · 第 %d 行" % i["source"])

        def add():
            """从详情页进入追加入库表单。"""
            d.accept()
            self.form(prepare({k: i[k] for k in ["id", "name", "pkg", "loc", "pc"]}))

        def fetch():
            """请求后台补全立创资料。"""
            pool.submit(enrich, i["pc"], True)
            msg(d, "正在从国内立创商城更新，稍后重新打开查看。")

        def pdf():
            """尝试打开已下载的数据手册，否则提示使用网页查看。"""
            p = DATA / (i["pc"] + ".pdf")
            if p.exists() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))):
                return
            msg(d, "请在手机或电脑网页打开该元件，查看数据手册或商品页。")

        def remove():
            count = len(i["history"])
            name = QFontMetrics(d.font()).elidedText(i["name"], Qt.ElideRight, 460)
            prompt = "删除「%s」？\n%s　当前库位 %s\n一并删除全部 %d 条入库记录，无法撤销。" % (
                name, i["pc"] or "手动档案", i["loc"][:14], count)
            if not msg(d, prompt, "确认删除", True):
                return
            try:
                delete_part(pid, count)
            except (ValueError, sqlite3.Error) as exc:
                msg(d, str(exc))
            d.accept()
            self.screen("list")

        danger = btn(d, "删除元器件", 488, 618, 205, 65, remove)
        danger.setStyleSheet(danger.styleSheet() + "QPushButton{color:#fff;background:#bf3545}QPushButton:pressed{background:#942437}")
        if i["pc"]:
            btn(d, "更新资料", 36, 618, 206, 65, fetch)
            btn(d, "数据手册", 260, 618, 208, 65, pdf)
        btn(d, "追加入库", 735, 618, 315, 65, add, 1)
        d.exec_()
        d.deleteLater()

    def batch_scan(self):
        """每批固定一个库位。GM65 由实体键触发，串口只做非阻塞读取。"""
        if getattr(self, "scanning", False):
            msg(self, "上次扫码尚未结束，请稍后再试。")
            return
        port = current_port()
        if not port or port not in ports():
            msg(self, "请先接入 GM65 并在设置中选择串口。")
            return

        def pick():
            options = sorted({p["loc"] for p in listing()})
            if self.loc in options:
                options.remove(self.loc)
                options.insert(0, self.loc)
            value = choose(self, "连续扫码入库 · 选库位后按 GM65 实体键扫码", options, True)
            return value.strip().upper()[:180]

        location = pick()
        if not location:
            return
        d = dialog(self, "连续扫码入库", 1020, 660)
        box(d, 32, 90, 956, 148)
        dest = label(d, "", 56, 102, 508, 62, 30, a, True)
        total = label(d, "", 570, 102, 386, 62, 25, fg, True, True)
        status = label(d, "", 56, 161, 900, 65, 21, sub)
        label(d, "最近入库", 40, 251, 270, 42, 21, fg, True)
        history = [label(d, "", 44, 300 + 46*i, 930, 44, 20) for i in range(4)]
        label(d, "按 GM65 实体键逐袋扫码。相同标签自动跳过，结束后已入库记录保留。", 42, 492, 950, 48, 18, sub)
        count = pieces = 0
        recent = []
        reader = None
        buffer = bytearray()
        paused = True
        last_byte = 0
        repeated = None
        skipped = None

        def summary():
            dest.setText("库位   " + location)
            total.setText("本次   %d 袋   ·   %d 件" % (count, pieces))
            for field, text in zip(history, recent):
                field.setText(text)

        def pause(value):
            nonlocal paused, reader
            paused = True
            buffer.clear()
            again.hide()
            pause_btn.setText("继续扫码")
            if value:
                status.setText("已暂停，暂停期间的扫码不会入库")
                return
            try:
                if reader is None:
                    reader = serial.Serial(port, 115200, timeout=0, exclusive=True)
                reader.reset_input_buffer()
            except (OSError, serial.SerialException):
                if reader:
                    reader.close()
                reader = None
                status.setText("无法读取 GM65，检查连接后点击继续扫码")
                return
            paused = False
            pause_btn.setText("暂停扫码")
            status.setText("等待标签，请按 GM65 实体键扫码")

        def change_location():
            nonlocal location
            pause(True)
            new = pick()
            if new:
                location = new
                summary()
            pause(False)

        def record(f, duplicate=False):
            nonlocal count, pieces, repeated, skipped
            if f.get("id") and f.get("loc") != location:
                if not msg(d, "%s 当前在 %s，本次入库将当前库位改为 %s。历史记录保留。" %
                           (f["pc"], f["loc"], location), "确认入库", True):
                    skipped = f["tag"]
                    status.setText("已跳过 " + f["pc"] + "，请更换标签")
                    return
            f["loc"] = location
            if duplicate:
                f["confirmed"] = f["prior"][0]["id"]
            save(f)
            count += 1
            pieces += int(f["qty"])
            recent.insert(0, "%s     %s     %s     × %s     %s" %
                          (time.strftime("%H:%M:%S"), location[:10], f["pc"], f["qty"], f["name"][:25]))
            del recent[4:]
            summary()
            status.setText("✓  已入库   %s   × %s　请换下一袋" % (f["pc"], f["qty"]))
            repeated = skipped = None
            again.hide()

        def repeat_bag():
            if not repeated or paused:
                return
            timer.stop()
            try:
                if msg(d, "相同标签已登记。确认这是另一袋 %s，数量 %s，库位 %s？" %
                       (repeated["pc"], repeated["qty"], location), "确认追加", True):
                    record(repeated, True)
            except Exception as exc:
                status.setText("未入库：" + str(exc))
            finally:
                timer.start()

        def poll():
            nonlocal repeated, skipped, reader, last_byte
            if paused:
                return
            try:
                chunk = reader.read(4096)
            except (OSError, serial.SerialException):
                reader.close()
                reader = None
                pause(True)
                status.setText("GM65 已断开，请重新连接后继续")
                return
            if chunk:
                last_byte = time.monotonic()
                buffer.extend(chunk)
            # 支持标签分包和多袋连发，结束花括号即可分帧，无需回车。
            while buffer and buffer[0] in b"\\r\\n \\t":
                del buffer[0]
            if not buffer:
                return
            end = buffer.find(b"}")
            if end < 0:
                if len(buffer)>4096 or time.monotonic()-last_byte>1:
                    buffer.clear()
                    status.setText("未入库：请扫描完整的立创二维码")
                    again.hide()
                return
            raw_bytes = bytes(buffer[:end+1])
            del buffer[:end+1]
            raw_bytes = raw_bytes[raw_bytes.rfind(b"{"):] if b"{" in raw_bytes else b""
            timer.stop()
            again.hide()
            repeated = None
            try:
                try:
                    raw = raw_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    raw = raw_bytes.decode("gb18030")
                if not raw or len(raw)>2048:
                    raise ValueError("请扫描完整的立创二维码")
                if skipped == raw:
                    status.setText("已跳过，请扫下一袋")
                    return
                skipped = None
                with lock:
                    f = prepare({"raw": raw})
                    if not f.get("tag") or not re.fullmatch(r"[1-9][0-9]{0,8}", f.get("qty", "")):
                        raise ValueError("请扫描带数量的立创二维码，其他条码可用单次扫码")
                    f["name"] = f.get("name") or f["pc"]
                    if f["prior"]:
                        repeated = f
                        status.setText("同一标签已登记，未重复入库   ·   " + f["pc"])
                        again.show()
                        return
                    if not f.get("id") or f.get("loc") == location:
                        record(f)
                        return
                record(f)
            except ValueError as exc:
                status.setText("未入库：" + str(exc))
            except Exception as exc:
                pause(True)
                status.setText("已暂停，请检查设备或记录：" + str(exc))
            finally:
                timer.start()

        pause_btn = btn(d, "暂停扫码", 32, 558, 212, 68, lambda: pause(not paused), 2)
        btn(d, "切换库位", 260, 558, 210, 68, change_location)
        again = btn(d, "同码另加一袋", 486, 558, 245, 68, repeat_bag)
        again.hide()
        btn(d, "结束入库", 747, 558, 241, 68, d.accept, 1)
        summary()
        pause(False)
        timer = QTimer(d)
        timer.setInterval(60)
        timer.timeout.connect(poll)
        timer.start()
        try:
            d.exec_()
        finally:
            timer.stop()
            if reader:
                reader.close()
        d.deleteLater()
        if count:
            self.loc, self.index, self.search = location, 0, ""
            self.screen("list")

    def scan(self):
        """调用 GM65 扫描二维码并进入入库表单。"""
        if getattr(self, "scanning", False):
            return
        if current_port() not in ports():
            msg(
                self,
                "请接入 GM65 并在设置里选择对应 USB 串口。也可以从元器件页自定义入库。",
            )
            return
        if self.page == "home":
            self.pet.speak("请对准标签", 4)
        d = dialog(self, "GM65    /    扫描中", 690, 306)
        l = label(d, "请对准二维码", 40, 90, 610, 140, 28, a, True, True)
        if self.page == "home":
            d.move(self.mapToGlobal(QPoint(295, 108)))
        self.scanning = True
        # 扫码放在后台线程，界面每 300ms 更新倒计时，每 100ms 检查是否完成。
        f = pool.submit(scan, current_port())
        f.add_done_callback(lambda f: setattr(self, "scanning", False))
        start = time.monotonic()
        t = QTimer(d)
        t.timeout.connect(
            lambda: l.setText(
                "请对准二维码   %d s" % max(0, 5 - int(time.monotonic() - start))
            )
        )
        t.start(300)
        t2 = QTimer(d)
        t2.timeout.connect(lambda: d.accept() if f.done() else None)
        t2.start(100)
        ok = d.exec_()
        d.deleteLater()
        if ok:
            try:
                raw = f.result()
            except ValueError as e:
                msg(self, str(e))
                return
            except OSError as e:
                msg(self, "无法读取 GM65：" + str(e))
                return
            try:
                self.form(prepare({"raw": raw}))
            except ValueError as e:
                msg(self, str(e))

    def form(self, f):
        """创建入库表单，支持扫码匹配、关联旧档和确认保存。"""
        d = dialog(self, "追加入库" if f.get("id") else "自定义入库", 1180, 746)
        buttons = {}

        def edit(k):
            """编辑表单中的一个字段。"""
            if k == "pkg":
                v = choose(
                    d,
                    "选择封装或手动输入",
                    list(
                        dict.fromkeys(
                            PACK
                            + sorted(set((i["pkg"] for i in listing() if i["pkg"])))
                        )
                    ),
                    True,
                )
            elif k == "loc":
                v = choose(
                    d,
                    "选择抽屉或输入新库位",
                    sorted(set((i["loc"] for i in listing()))),
                    True,
                )
            else:
                v = keyboard(d, names[k], f.get(k, ""))
            if k in ("pkg", "loc") and (not v):
                return
            f[k] = v
            buttons[k].setText((v or "点此输入")[:32])

        names = dict(
            name="名称 / 型号 *",
            pc="立创编号",
            pkg="封装 / 类型",
            loc="存放位置 *",
            qty="本次入库数量",
            ord="订单号",
        )
        # 六个字段排成两列三行，每个字段是一个按钮，点击后弹软键盘/选择框。
        for j, k in enumerate(names):
            x = 34 + j % 2 * 562
            y = 85 + j // 2 * 132
            label(d, names[k], x, y, 420, 44, 20, sub)
            buttons[k] = btn(
                d,
                str(
                    f.get(k)
                    or ("点选或手动输入" if k in ("pkg", "loc") else "点此输入")
                )[:32],
                x,
                y + 45,
                539,
                73,
                lambda k=k: edit(k),
                2 if k == "loc" else 0,
            )
        if f.get("tag") or (f.get("id") and f.get("pc")):
            buttons["pc"].setEnabled(False)
        prior = f.get("prior")
        note = (
            "疑似重复扫码 · 上次登记 " + prior[0]["dt"] + "   " + prior[0]["loc"]
            if prior
            else (
                "已匹配现有元件，确认后追加记录"
                if f.get("id")
                else "名称和库位必填，数量与立创编号可留空。"
            )
        )
        label(d, note, 38, 492, 1110, 55, 21, alt if prior else sub)

        def match():
            """按当前料号匹配已有档案，打开追加入库表单。"""
            try:
                g = prepare(f)
            except ValueError as e:
                msg(d, str(e))
                return
            if g["pc"] and (not g.get("id")):
                pool.submit(enrich, g["pc"])
            d.accept()
            QTimer.singleShot(0, lambda: self.form(g))

        def submit():
            """确认重复标签后保存入库。"""
            if prior:
                if not msg(
                    d, "相同标签已登记。确认这是另一袋元件？", "确认追加入库", True
                ):
                    return
                f["confirmed"] = prior[0]["id"]
            try:
                save(f)
            except Exception as e:
                msg(d, str(e))
                return
            d.accept()
            self.search = ""
            self.loc = ""
            self.index = 0
            smart.grow("scan")
            self.smart.cache=0
            if self.page == "home":
                self.pet.speak("入库成功！", 5)
            else:
                self.screen("list")

        def associate():
            """为手动录入的元件关联同名旧档案。"""
            opts = [
                p
                for p in listing()
                if not p["pc"]
                and (
                    f.get("name", "").lower() in p["name"].lower()
                    or p["name"].lower() in f.get("name", "").lower()
                )
            ]
            if not opts:
                msg(d, "没有同名旧档案，可新建，也可从原档案详情追加入库。")
                return
            items = ["%s %s #%d" % (p["loc"], p["name"][:7], p["id"]) for p in opts]
            v = choose(d, "请核对后关联旧档案", items)
            if v:
                p = opts[items.index(v)]
                f.update(id=p["id"], loc=p["loc"], pkg=p["pkg"] or f.get("pkg", ""))
                d.accept()
                QTimer.singleShot(0, lambda: self.form(f))

        # 只知道立创编号时，后台补全封装和名称，界面轮询到数据后自动填入。
        if valid(f.get("pc", "")) and (not f.get("pkg")):
            pool.submit(enrich, f["pc"])

            def fill():
                """等待立创资料补全后自动填入封装和名称。"""
                m = get("m" + f["pc"], {})
                for k in ["pkg", "name"]:
                    if m.get(k) and (not f.get(k)):
                        f[k] = m[k]
                        buttons[k].setText(m[k][:32])
                if m:
                    tm.stop()

            tm = QTimer(d)
            tm.timeout.connect(fill)
            tm.start(550)
        if not f.get("id"):
            btn(d, "关联同名旧档", 36, 555, 240, 55, associate)
        btn(d, "按料号匹配", 35, 634, 280, 76, match, 2)
        btn(d, "取消", 340, 634, 239, 76, d.reject)
        btn(
            d,
            "确认并追加入库" if f.get("id") else "确认入库",
            671,
            634,
            476,
            76,
            submit,
            1,
        )
        d.exec_()
        d.deleteLater()


if __name__ == "__main__":
    # 文件锁用于防止重复启动；已有实例时直接退出。
    guard = open(DATA / "app.lock", "w")
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(0)
    # 启动网页/蓝牙服务，然后全屏显示触摸界面。
    server = start()
    server.ui_beat=time.monotonic()
    watchdog=QTimer(app)
    watchdog.timeout.connect(lambda:setattr(server,'ui_beat',time.monotonic()))
    watchdog.start(2000)
    threading.Thread(target=health_log,args=(server,),daemon=True).start()
    desk = Desk()
    desk.showFullScreen()
    sys.exit(app.exec_())
