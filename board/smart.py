"""Home modes, screen idle management and local companion state."""
import time, random, subprocess, os
from pathlib import Path
from PyQt5.QtCore import QObject,QEvent,Qt,QRect
from PyQt5.QtWidgets import QLabel
from PyQt5.QtGui import QColor
import daily
from core import get,put,listing

SCENES=["工作","实验","休息","睡眠"]
LIGHT=Path("/sys/class/backlight/backlight")

def today(data):
    return sorted((e["time"]+" "+e["title"] for e in data["events"]
                   if not e["done"] and e["date"]==daily.stamp(time.time())))

def brief(data):
    w=get("weather",{})
    return "%s %s %s°\n%s"%(w.get("city","天气"),w.get("sky","待更新"),w.get("temp","—"),
                            "\n".join(today(data)) or "今天暂无安排")

def grow(kind):
    stats=get("growth",{})
    stats[kind]=stats.get(kind,0)+1
    stats.setdefault("since",daily.stamp(time.time()))
    put("growth",stats)

def touch(pet):
    grow("touch")
    tips=["电阻串联，阻值相加","103 电阻通常是 10 kΩ","电容并联，容量相加","LED 需要限流","472 电阻通常是 4.7 kΩ"]
    items=today(daily.load())
    pet.speak(random.choice(items if items and random.randrange(2) else tips)[:15])

def decorate(p,q,neck_x,neck_y):
    if p.mini:return
    # Inherit the sprite mirror transform and translate every prop with its neck.
    q.save()
    q.translate(neck_x-125,neck_y-163)
    mood=getattr(p,"mood","")
    if getattr(p,"rain",False):
        q.fillRect(207,85,5,90,QColor("#7e533c"))
        for i in range(6):
            q.fillRect(203-8*i,42+6*i,14+16*i,7,QColor("#58aae4"))
    elif getattr(p,"cold",False):
        q.fillRect(74,156,102,15,QColor("#fc7657"))
        q.fillRect(147,167,15,32,QColor("#ffad6d"))
    if mood=="学习":
        for i in range(2):
            q.fillRect(78+i*49,173,47,32,QColor("#77b0c8"))
            q.fillRect(81+i*49,171,41,29,QColor("#fff5da"))
        q.fillRect(83+(p.t%10)*9,181,7,7,QColor("#4277af"))
    if mood=="忙碌" or (p.action==5 and time.time()<p.until):
        for i in range(5):
            q.fillRect(40+i*44,52+(p.t*6+i*19)%46,8,10,QColor("#ffb339" if p.action==5 else "#75cdef"))

    q.restore()

def show_brief(parent):
    import desk as u
    from PyQt5.QtWidgets import QPlainTextEdit,QScroller
    d=u.dialog(parent,"每日简报  ·  天气与安排",860,590)
    view=QPlainTextEdit(d)
    view.setGeometry(35,90,790,465)
    view.setStyleSheet("background:transparent;color:%s;font-size:25px;border:0"%u.fg)
    view.setReadOnly(True)
    view.setPlainText(brief(daily.load()).replace("\n","\n\n"))
    QScroller.grabGesture(view.viewport(),QScroller.LeftMouseButtonGesture)
    d.finished.connect(d.deleteLater)
    d.exec_()

def display_level(scene,night):
    manual=get("brightness",100)
    if not get("autoDim",False):
        return manual
    return min(manual,20 if night else 65 if scene=="休息" else 100)

class Smart(QObject):
    def __init__(self,window):
        super().__init__(window)
        import desk as u
        self.w=window
        self.last=time.monotonic()
        self.level=None
        self.scene=get("scene","工作")
        self.load=0
        self.recent=""
        self.cache=0
        self.off=QLabel(window)
        self.off.setGeometry(0,0,1280,800)
        self.off.setStyleSheet("background:black;color:#627990;font-size:54px")
        self.off.hide()
        u.app.installEventFilter(self)
        u.app.aboutToQuit.connect(lambda:self.brightness(100))
    def brightness(self,n):
        if self.level==n:return
        # Keep the panel powered so touch can always wake the black overlay.
        self.level=n
        if os.getenv("LAB_DATA") or not LIGHT.exists():return
        try:
            maximum=int((LIGHT/"max_brightness").read_text())
            n=max(3,min(100,n))
            subprocess.run(["sudo","-n","tee",str(LIGHT/"brightness")],input=str(round(n*maximum/100)).encode(),
                           timeout=.5,stdout=subprocess.DEVNULL,check=True)
        except (OSError,ValueError,subprocess.SubprocessError):
            self.off.setProperty("lightUnavailable",True)
    def wake(self):
        self.last=time.monotonic()
        if self.off.isVisible():
            self.off.hide()
            self.brightness(display_level(self.scene,getattr(self,"night",False)))
    def eventFilter(self,obj,e):
        if e.type() in (QEvent.MouseButtonPress,QEvent.TouchBegin,QEvent.KeyPress,QEvent.Wheel):
            sleeping=self.off.isVisible()
            self.wake()
            if sleeping:
                e.accept()
                return True
        return False
    def menu(self):
        import desk as u
        choice=u.choose(self.w,"切换场景  ·  "+self.scene,SCENES)
        if choice in SCENES:
            put("scene",choice)
            self.scene=choice
            self.w.screen("bench" if choice=="实验" else "home")

    def display(self):
        import desk as u
        d=u.dialog(self.w,"显示与休眠",938,555)
        d.finished.connect(d.deleteLater)
        manual=u.label(d,"",36,86,840,46,22,u.fg,True)
        slider=u.QSlider(Qt.Horizontal,d)
        slider.setGeometry(40,140,853,52)
        slider.setRange(10,100)
        slider.setValue(get("brightness",100))
        slider.setStyleSheet("QSlider::groove:horizontal{height:10px;background:%s;border-radius:5px}"
                             "QSlider::sub-page:horizontal{background:%s;border-radius:5px}"
                             "QSlider::handle:horizontal{width:36px;margin:-13px 0;background:%s;border-radius:18px}"%(u.edge,u.a,u.a))
        def change(k,v):
            put(k,v)
            refresh()
        auto=u.btn(d,"",36,222,248,62,lambda:change("autoDim",not get("autoDim",False)),2)
        u.label(d,"开启后休息场景最高 65%，睡眠或夜间最高 20%。",302,222,598,62,18,u.sub)
        u.label(d,"定时息屏",36,305,670,48,22,u.fg,True)
        choices={}
        for i,n in enumerate((0,120,300,600,1800)):
            choices[n]=u.btn(d,"常亮" if not n else "%d 分钟"%(n//60),36+174*i,368,162,62,
                             lambda n=n:change("timeout",n),2,19)
        u.label(d,"开启定时息屏后，静置时先显示时钟，轻触屏幕即可唤醒。",36,455,860,58,18,u.sub)
        def refresh():
            level=display_level(self.scene,self.night)
            self.brightness(level)
            manual.setText("手动亮度  %d%%       当前亮度  %d%%"%(get("brightness",100),level))
            auto.setText("自动调光  ·  "+("开" if get("autoDim",False) else "关"))
            for n,b in choices.items():
                b.setText(("✓  " if n==get("timeout",0) else "")+("常亮" if not n else "%d 分钟"%(n//60)))
        slider.valueChanged.connect(lambda v:manual.setText("手动亮度  %d%%"%v))
        slider.sliderReleased.connect(lambda:change("brightness",slider.value()))
        slider.valueChanged.connect(lambda v:None if slider.isSliderDown() else change("brightness",v))
        refresh()
        d.exec_()

    def growth(self):
        import desk as u
        g=get("growth",{})
        a,b=g.get("touch",0),g.get("scan",0)
        achievements=[s for ok,s in [(a,"初次互动"),(a>=10,"好朋友"),(b,"首次入库"),(b>=20,"整理达人")] if ok]
        u.msg(self.w,"Lv.%d   从 %s 开始陪伴\n互动 %d 次    入库 %d 次\n%s"%(
            1+(a+2*b)//10,g.get("since","今天"),a,b," · ".join(achievements) or "点击宠物解锁成就"))

    def home(self,parent):
        import desk as u
        self.panel=u.box(parent,818,108,422,398)
        self.title=u.label(self.panel,"",23,15,380,53,24,u.a,True)
        self.big=u.label(self.panel,"",20,71,382,100,66,u.fg,True,True)
        self.body=u.label(self.panel,"",24,76,374,300,21)
        self.quick=u.btn(parent,"每日简报",818,536,422,90,lambda:show_brief(parent),2)
    def tick(self,data,via,v,now):
        import desk as u
        w=self.w
        scene=get("scene","工作")
        modal=u.app.activeModalWidget()
        if not modal and scene!=self.scene:
            self.scene=scene
            self.wake()
            w.screen("bench" if scene=="实验" else "home")
            return
        t=data["timer"]
        night=scene=="睡眠" or (now.hour<6 or now.hour>=23) and not t
        idle=time.monotonic()-self.last
        timeout=get("timeout",0)
        if not timeout or modal or t:
            self.wake()
        elif timeout and idle>=timeout*.65:
            self.off.raise_()
            self.off.show()
            self.off.setText("" if idle>=timeout else " "*(int(idle/15)%26+2)+now.strftime("%H:%M"))
        self.night=night
        level=display_level(scene,night)
        if self.off.isVisible():level=3 if not self.off.text() else 10
        self.brightness(level)
        self.load=self.load+1 if max(v.get("cpu",0),v.get("gpu",0))>=85 else 0
        if w.page!="home":return
        z=get("weather",{})
        focus=t.get("phase")=="focus"
        p=w.pet
        p.mood="睡眠" if night else "学习" if focus else "忙碌" if self.load>=30 else ""
        p.rain="雨" in z.get("sky","")
        p.cold=isinstance(z.get("temp"),(float,int)) and z["temp"]<10
        online=bool(via and not night and not t and scene!="休息")
        self.panel.setVisible(not online)
        self.big.setVisible(bool(t and not night))
        w.nowplaying.setVisible(online and bool(w.nowplaying.track))
        self.quick.setVisible(True)
        w.hum.setVisible(not night)
        self.body.setGeometry(24,178 if t and not night else 76,374,200 if t and not night else 300)
        if night:
            self.title.setText("晚安  ·  夜间模式")
            self.body.setText(brief(data).splitlines()[0]+"\n\n轻触场景可切换模式")
        elif t:
            self.title.setText(("专注中" if focus else "休息中")+("  ·  已暂停" if "left" in t else ""))
            self.big.setText("%02d:%02d"%divmod(daily.remaining(t,int(time.time())),60))
            rest="short" if (data["round"]+1)%data["cfg"]["cycles"] else "long"
            task=get("currentTask","") or (today(data) or [data["name"]])[0]
            self.body.setText(task+"\n\n"+("下一次休息 "+daily.duration_text(daily.duration(data["cfg"],rest)) if focus else "休息结束后可继续专注"))
        elif not online:
            if time.monotonic()>self.cache:
                self.recent="\n".join(str(x["name"])[:18] for x in listing()[:2]) or "暂无记录"
                self.cache=time.monotonic()+20
            forecast=[f for f in z.get("forecast",[]) if f["date"]>=str(now.date())]
            self.title.setText("今日安排  ·  "+("休息" if scene=="休息" else "离线"))
            self.body.setText("\n".join(x[:20] for x in today(data)[:2]) or "暂无安排")
            self.body.setText(self.body.text()+"\n\n最近入库\n"+self.recent+"\n\n"+
                ("预报  {sky}  {min}～{max}°".format(**forecast[0]) if forecast else "暂无天气预报"))
