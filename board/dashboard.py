"""PyQt5 日常助手、宠物交互和设备状态。"""
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
import calendar, datetime as dt, collections, re, time, subprocess, sys, os, math
from pathlib import Path
import daily as D
import desk as u
import psutil

L,B,F=u.label,u.btn,u.box
WHEEL_UNITS=dict(cycles='轮',volume='%',quietStart='时',quietEnd='时')

class AnswerScrollBar(QScrollBar):
    """保留 Qt 的滑块命中和滚动逻辑，只绘制居中的主题色滑块。"""
    def paintEvent(self, event):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        rect = self.style().subControlRect(QStyle.CC_ScrollBar, option,
                                          QStyle.SC_ScrollBarSlider, self)
        width = 12 if self.isSliderDown() else 8
        color = QColor(u.a)
        color.setAlpha(235 if self.isSliderDown() else 150)
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(u.card))
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF((self.width()-width)/2, rect.y(), width,
                                       rect.height()), width/2, width/2)


def answer_view(parent):
    """让回答区支持手指滑动，滑块保留宽于可见部分的触控区域。"""
    text = QTextBrowser(parent)
    text.setGeometry(36, 150, 854, 286)
    text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    text.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    text.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    text.setTextInteractionFlags(Qt.NoTextInteraction)
    QScroller.grabGesture(text.viewport(), QScroller.LeftMouseButtonGesture)
    bar = AnswerScrollBar(Qt.Vertical, text)
    text.setVerticalScrollBar(bar)
    bar.setFixedWidth(30)
    text.setStyleSheet("""
        QTextBrowser {background:%s;color:%s;border:0;border-radius:16px;
                      padding:12px 4px 12px 12px;font-size:22px}
    """ % (u.card, u.fg))
    bar.setStyleSheet("""
        QScrollBar:vertical {background:transparent;border:0;width:30px;margin:2px 0}
        QScrollBar::handle:vertical {background:transparent;min-height:44px}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;border:0;background:transparent}
        QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent}
    """)
    return text

def reminder_audio(n,cfg,hour):
    """已经混好的本地语音提示与普通通知共用免打扰和提醒音量。"""
    if not cfg['volume'] or D.quiet(cfg,hour):
        return None
    source='/usr/share/sounds/freedesktop/stereo/message.oga'
    cue=n.get('cue')
    if cue in ('water','move','both'):
        wav=D.ROOT/'sounds'/(cue+'.wav')
        if wav.is_file():
            source=str(wav)
    return ['paplay','--volume='+str(cfg['volume']*655),source]

def clock(s):
    return time.strftime('%H:%M',time.localtime(s))

def minute(sec):
    return '%02d:%02d'%divmod(max(0,sec),60)

def text_file(path):
    try:return Path(path).read_text().strip()
    except OSError:return ''

def numeric(path,scale=1):
    try:return round(float(text_file(path).split('@')[0])/scale,1)
    except ValueError:return None

def npu_usage():
    """读取 rknpu debugfs 的实际占用率；devfreq load 在 rknpu_ondemand 下恒为 100%。"""
    raw=''
    for path in ('/run/labdesk-npu-load','/sys/kernel/debug/rknpu/load'):
        try:
            raw=Path(path).read_text()
            if raw.strip():break
        except OSError:
            pass
    match=re.search(r'(\d+(?:\.\d+)?)\s*%',raw)
    return float(match.group(1)) if match else None

class Devices:
    def __init__(self):
        self.samples=collections.deque(maxlen=60)
        self.net=None
        self.high={}
        self.last=0
    def read(self,pc):
        now=time.monotonic()
        if now-self.last<.9:return
        n=psutil.net_io_counters()
        drive=psutil.disk_usage('/')
        root='/sys/class/devfreq/fde60000.gpu/'
        npu_root='/sys/class/devfreq/fde40000.npu/'
        v=dict(cpu=psutil.cpu_percent(),mem=psutil.virtual_memory().percent,
            temp=numeric('/sys/class/thermal/thermal_zone0/temp',1000),
            gpuTemp=numeric('/sys/class/thermal/thermal_zone1/temp',1000),
            gpu=numeric(root+'load'),gpuHz=numeric(root+'cur_freq',1e6),
            npu=npu_usage(),npuHz=numeric(npu_root+'cur_freq',1e6),
            cpuHz=numeric('/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq',1000),
            used=drive.used/2**30,total=drive.total/2**30)
        if self.net:
            v.update(down=max(0,n.bytes_recv-self.net.bytes_recv)/(now-self.last)/1e6,
                     up=max(0,n.bytes_sent-self.net.bytes_sent)/(now-self.last)/1e6)
        self.net=n
        self.last=now
        for k in ('cpu','mem','gpu','temp','npu','down','up'):v['pc'+k]=pc.get(k)
        self.samples.append(v)
        for k,title,limit in [('temp','板端 SoC 温度',80),('gpuTemp','板端 GPU 温度',80),('pctemp','电脑 GPU 温度',88),('mem','板端内存使用率',95)]:
            value=v.get(k)
            if value is None or value<limit-3:self.high[k]=0
            elif value>=limit:
                self.high[k]=self.high.get(k,0)+1
                if self.high[k]==6:D.alert('%s 持续偏高 · %.0f%s'%(title,value,'%' if k=='mem' else '°C'))
            elif self.high.get(k,0)<6:self.high[k]=0

def fmt(v,unit='',digits=0):
    return '—' if v is None else ('%.*f'%(digits,v))+unit

class Graph(QWidget):
    def __init__(self,w,dev,keys,x,y,width,h,color,large=False):
        super().__init__(w)
        self.dev,self.keys,self.color,self.large=dev,keys,color,large
        self.setGeometry(x,y,width,h)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
    def paintEvent(self,event):
        q=QPainter(self);q.setRenderHint(QPainter.Antialiasing)
        series=list(self.dev.samples)
        width,h=self.width()-6,self.height()-10
        for j in range(4):
            q.setPen(QColor(u.edge));q.drawLine(3,5+h*j//3,width,5+h*j//3)
        top=max([1]+[v[k] for v in series for k in self.keys if v.get(k)!=None])*1.12
        for index,key in enumerate(self.keys):
            col=QColor([self.color,u.alt][index])
            prev=None
            for i,row in enumerate(series):
                if row.get(key)==None:prev=None;continue
                pt=QPointF(3+width*(60-len(series)+i)/59,5+h*(1-row[key]/top))
                if prev is not None:
                    q.setPen(QPen(col,3));q.drawLine(prev,pt)
                q.setPen(QPen(col,4));q.drawPoint(pt)
                prev=pt
        q.end()

class Dial(QWidget):
    def __init__(self,w,x,y,r,c):
        super().__init__(w)
        self.setGeometry(x,y,r,r);self.col=c;self.p=0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
    def paintEvent(self,e):
        q=QPainter(self);q.setRenderHint(QPainter.Antialiasing)
        for c,v in [(u.edge,1),(self.col,self.p)]:
            q.setPen(QPen(QColor(c),12 if self.width()>150 else 8,Qt.SolidLine,Qt.RoundCap))
            q.drawArc(self.rect().adjusted(8,8,-8,-8),1440,-int(5760*min(1,max(0,v))))
        q.end()

def hit(w,x,y,width,h,fn):
    b=QPushButton(w);b.setGeometry(x,y,width,h)
    b.setStyleSheet('QPushButton{background:transparent;border:none} QPushButton:pressed{background:rgba(130,170,200,35);border-radius:16px}')
    b.clicked.connect(lambda:fn())
    return b

def sample_info(dev):
    v=dev.samples[-1]
    ip='  '.join(a.address for k,arr in psutil.net_if_addrs().items() if k in ('wlan0','eth0') for a in arr if a.family==2)
    return [('GPU',fmt(v['gpuHz'],' MHz')+'   '+fmt(v['gpuTemp'],' °C')),
            ('存储','%.1f / %.1f GB'%(v['used'],v['total'])),('IP',ip or '未连接'),
            ('GM65',(u.current_port() or '未识别').replace('/dev/','')),('运行','%.1f 小时'%((time.time()-psutil.boot_time())/3600))]

class Dashboard:
    def status_ui(self,w):
        self.cards=[]
        for i,(title,keys,c) in enumerate([('RK3566  ·  SoC 温度',['temp'],u.a),('Windows  ·  显卡温度',['pctemp'],u.alt),('Windows  ·  网络 MB/s',['pcdown','pcup'],'#e6a452')]):
            x=40+i*405;F(w,x,100,390,221)
            L(w,title,x+23,111,295,48,20,u.fg,True)
            L(w,'60 秒',x+309,111,73,48,17,u.sub)
            self.cards.append(L(w,'',x+23,156,350,53,34,c,True))
            Graph(w,self.dev,keys,x+22,214,345,90,c)
            hit(w,x,100,390,221,lambda name=title,k=keys:self.detail_chart(name,k))
        F(w,40,337,793,331);F(w,849,337,391,331)
        L(w,'处理器与内存',65,350,360,44,23,u.fg,True)
        L(w,'点按查看详情  ›',668,350,158,44,17,u.sub)
        self.gauges={};self.sources=[]
        rows=[
            ('RK3566',[('cpu','CPU'),('gpu','GPU'),('npu','NPU'),('mem','内存')]),
            ('Windows',[('pccpu','CPU'),('pcgpu','GPU'),('pcmem','内存')])
        ]
        for i,(title,metrics) in enumerate(rows):
            y=407+i*121;c=u.a if not i else u.alt
            L(w,title,67,y+6,155,40,21,c,True)
            self.sources.append(L(w,'',67,y+50,170,40,17,u.sub))
            for j,(key,name) in enumerate(metrics):
                x=235+j*145
                dial=Dial(w,x,y,90,c)
                val=L(w,'',x,y,90,90,18,u.fg,True,True)
                self.gauges[key]=(dial,val)
                L(w,name,x+96,y,55,90,17,u.sub)
                hit(w,x,y,145,92,lambda n=title+' · '+name+' (%)',k=key:self.detail_chart(n,[k]))
        L(w,'终端详情',873,350,210,44,23,u.fg,True)
        L(w,'RK3566  ›',1114,350,110,44,18,u.a)
        self.info=[]
        for i in range(5):
            y=402+49*i
            self.info.append((L(w,'',873,y,76,46,18,u.sub),L(w,'',956,y,266,46,17,u.fg,True)))
        hit(w,849,337,391,331,lambda:self.detail_chart('RK3566 · 网络 MB/s',['down','up']))
    def update_status(self):
        v=self.dev.samples[-1]
        for label,s in zip(self.cards,[fmt(v['temp'],' °C',1),fmt(v['pctemp'],' °C'),'↓ '+fmt(v['pcdown'],'',2)+'  ↑ '+fmt(v['pcup'],'',2)]):label.setText(s)
        for k,(dial,l) in self.gauges.items():
            dial.p=(v[k] or 0)/100;dial.update();l.setText(fmt(v[k],'%'))
        self.sources[0].setText(fmt(v['cpuHz'],' MHz'))
        self.sources[1].setText({'bt':'蓝牙在线','lan':'局域网在线','':'离线'}[u.state()[0]])
        for labels,pair in zip(self.info,sample_info(self.dev)):
            for l,val in zip(labels,pair):l.setText(val)
        for g in self.tab.findChildren(Graph):g.update()
    def detail_chart(self,name,keys):
        d=u.dialog(self,name+'   /   最近 60 秒',970,545)
        graph=Graph(d,self.dev,keys,46,165,878,218,u.a)
        val=L(d,'',46,84,878,60,22,u.a,True)
        system=next((x[13:].strip('"') for x in text_file('/etc/os-release').splitlines() if x.startswith('PRETTY_NAME=')),'')
        info=L(d,'',46,397,884,120,18,u.sub)
        def refresh():
            graph.update()
            parts=[]
            for k in keys:
                nums=[v[k] for v in self.dev.samples if v.get(k)!=None]
                parts.append(('↓ ' if 'down' in k else '↑ ' if 'up' in k else '')+fmt(self.dev.samples[-1].get(k),'',2)+('  峰值 %.2f'%max(nums) if nums else ''))
            val.setText('      '.join(parts))
            info.setText(system+'   ·   蓝牙适配器 '+('可用' if Path('/sys/class/bluetooth/hci0').exists() else '未发现')+'   ·   '+str(u.current_port() or '未检测到串口')+'\n'+'    '.join(k+' '+v for k,v in sample_info(self.dev))+'\n板端内存 %.1f GB    电脑内存 '%(psutil.virtual_memory().total/2**30)+fmt(u.state()[1].get('total'),' GB',1))
        timer=QTimer(d);timer.timeout.connect(refresh);timer.start(1000)
        refresh();d.exec_();timer.stop();d.deleteLater()

    def daily_ui(self,w):
        s=D.load()
        self.day=getattr(self,'day',dt.date.today())
        self.last_date=dt.date.today()
        self.drawn=s['rev']
        F(w,40,100,524,454)
        def task():
            value=u.keyboard(w,"当前专注任务",D.get("currentTask",""))[:36]
            D.put("currentTask",value)
            task_button.setText("任务 · "+(value[:9] or "设置当前任务"))
        task_button=B(w,"任务 · "+(D.get("currentTask","")[:9] or "设置当前任务"),58,115,278,49,task,2,17)
        B(w,s['name'][:7]+'  ⌄',349,115,188,49,self.options,2,17)
        self.dial=Dial(w,168,163,268,u.a)
        self.phase=L(w,'',202,222,200,42,20,u.a,True,True)
        self.counter=L(w,'',165,253,274,93,61,u.fg,True,True)
        self.round=L(w,'',197,340,210,43,17,u.sub,False,True)
        self.end=B(w,'结束',78,461,188,62,lambda:self.act(op='stop'))
        self.start=B(w,'开始专注',281,461,244,62,self.toggle,1,22)
        F(w,40,570,524,98)
        self.pet=u.Pet(w);self.pet.mini=True;self.pet.instant=True;self.pet.setGeometry(60,574,112,89)
        self.pet.back=QPixmap(112,89);self.pet.back.fill(QColor(u.card));self.pet.reload()
        self.bubble=L(w,'',180,578,374,40,19,u.fg,True)
        self.today=L(w,'',180,617,374,40,17,u.sub)
        F(w,580,100,388,355)
        L(w,self.day.strftime('%Y 年 %m 月'),606,115,226,48,22,u.fg,True)
        B(w,'‹',832,115,54,48,lambda:self.shift(-1),2,26)
        B(w,'›',895,115,54,48,lambda:self.shift(1),2,26)
        first=self.day.replace(day=1)
        cells=calendar.Calendar().monthdatescalendar(first.year,first.month)
        step=260//len(cells)
        dates={e['date'] for e in s['events'] if not e['done']}
        for i,name in enumerate('一二三四五六日'):
            L(w,name,606+48*i,166,46,28,16,u.sub,False,True)
        for j,week in enumerate(cells):
            for i,day in enumerate(week):
                x,y=606+48*i,194+step*j
                if day==self.day or day==dt.date.today():F(w,x+2,y+1,42,step-3,u.a if day==self.day else u.edge,16)
                L(w,str(day.day),x,y-2,46,step,18,u.ink if day==self.day else u.fg if day.month==first.month else u.sub,True,True)
                if str(day) in dates:F(w,x+20,y+step-9,6,6,u.ink if day==self.day else u.alt,3)
                hit(w,x,y,46,step,lambda d=day:self.pick(d))
        self.health=[]
        for i,(k,name,c) in enumerate([('water','喝水提醒',u.alt),('move','起身活动','#eaa558')]):
            y=100+185*i;F(w,984,y,256,169)
            L(w,name+'   ›',1009,y+11,222,43,21,u.fg,True)
            self.health.append((k,L(w,'',1009,y+50,215,63,40,c,True),L(w,'',1009,y+115,211,43,17,u.sub)))
            hit(w,984,y,256,169,self.options)
        F(w,580,471,660,197)
        B(w,'今天',596,484,81,48,lambda:self.pick(dt.date.today()),2,17)
        L(w,self.day.strftime('%m/%d')+'  '+D.lunar(str(self.day)),690,482,332,52,17,u.fg,True)
        B(w,'全部',1030,484,82,48,self.agenda,2,17)
        B(w,'＋新建',1120,484,104,48,lambda:self.edit_event(),1,17)
        entries=self.entries(s)
        if not entries:L(w,'这一天还没有安排',610,560,550,60,20,u.sub)
        for j,e in enumerate(entries[:2]):
            self.event_line(w,e,605,544+j*56,603)
    def entries(self,s):
        return [e for e in s['events'] if e['date']==str(self.day) or (e['kind']=='倒计日' and e['date']>str(self.day) and not e['done'])]
    def event_line(self,w,e,x,y,width):
        k=e['kind']
        tag=e['time'] if k=='日程' else ('剩 %d 天'%((dt.date.fromisoformat(e['date'])-self.day).days) if k=='倒计日' else '待办')
        B(w,'✓' if e['done'] else '○',x,y,52,47,lambda:self.finish(e,w),2)
        L(w,tag,x+66,y,124,46,17,u.alt,True)
        title=L(w,'',x+186,y,width-212,46,19,u.sub if e['done'] else u.fg)
        title.setText(title.fontMetrics().elidedText(e['title'],Qt.ElideRight,width-220))
        L(w,'›',x+width-16,y,20,46,21,u.a)
        hit(w,x+57,y,width-57,48,lambda:self.open_event(e,w))
    def finish(self,e,w):
        if isinstance(w,QDialog):w.accept()
        self.act(op='done',id=e['id'],rev=self.drawn)
    def open_event(self,e,w):
        if isinstance(w,QDialog):w.accept()
        self.edit_event(e)
    def shift(self,n):
        m=self.day.month-1+n
        if 2000<=self.day.year+m//12<=2100:self.pick(dt.date(self.day.year+m//12,m%12+1,1))
    def pick(self,d):
        if 2000<=d.year<=2100:self.day=d;self.screen('daily')
    def agenda(self):
        s=D.load();events=self.entries(s);page=[0]
        d=u.dialog(self,str(self.day)+'   /   当日安排与倒计日',900,640)
        stat=s['stats'].get(str(self.day),[0,0])
        L(d,'完成 %d 轮   ·   专注 %d 分钟'%(stat[0],stat[1]),35,76,780,50,21,u.a)
        def draw(delta):
            page[0]=max(0,min(page[0]+delta,(len(events)-1)//6))
            for child in d.findChildren(QWidget,options=Qt.FindDirectChildrenOnly):
                if 128<=child.y()<540:child.hide();child.setParent(None);child.deleteLater()
            for i,e in enumerate(events[page[0]*6:page[0]*6+6]):self.event_line(d,e,36,132+i*66,818)
            for child in d.findChildren(QWidget,options=Qt.FindDirectChildrenOnly):
                if 128<=child.y()<540:child.show()
            count.setText('第 %d 页  ·  共 %d 条'%(page[0]+1,len(events)))
        count=L(d,'',336,550,250,62,18)
        B(d,'上一页',35,550,208,61,lambda:draw(-1))
        B(d,'下一页',655,550,208,61,lambda:draw(1))
        draw(0);d.exec_();d.deleteLater()
    def edit_event(self,e=None):
        now=dt.datetime.now()+dt.timedelta(minutes=30)
        val=dict(e or dict(date=str(self.day),time=now.strftime('%H:%M'),title='',kind='日程'))
        d=u.dialog(self,'编辑安排' if e else '新建安排',854,500)
        def edit(k):
            if k=='time':
                val[k]=u.time_of_day(d,'选择提醒时间',val[k])
            else:
                val[k]=u.keyboard(d,{'title':'内容','date':'日期 YYYY-MM-DD'}[k],val[k])[:64]
            fields[k].setText(val[k] or '点此输入')
        fields={}
        for i,k in enumerate(['title','date','time']):
            L(d,['内容','日期','时间'][i],35,171+70*i,91,57,20,u.sub)
            fields[k]=B(d,val[k] or '点此输入',135,171+70*i,676,58,lambda k=k:edit(k),2,18)
        def kind(k):
            val['kind']=k
            for j,b in enumerate(buttons):b.setText(('✓   ' if k==D.KINDS[j] else '')+D.KINDS[j])
        buttons=[B(d,k,35+i*263,89,252,58,lambda k=k:kind(k)) for i,k in enumerate(D.KINDS)]
        kind(val['kind'])
        def save(delete=False):
            if delete and not u.msg(d,'删除「'+val['title']+'」？','确认删除',True):return
            try:D.change(dict(val,op='delete' if delete else 'save',rev=self.drawn))
            except ValueError:u.msg(d,'请检查标题、日期和时间，或关闭后刷新重试');return
            d.accept()
        if e:B(d,'删除',35,403,180,64,lambda:save(True))
        B(d,'保存',490,403,320,64,save,1)
        if d.exec_():self.pick(dt.date.fromisoformat(val['date']))
        d.deleteLater()
    def options(self):
        s=D.load();cfg=s['cfg'].copy()
        d=u.dialog(self,'专注方案与提醒   ·   时间可调至秒',1110,720)
        active=[s['name']]
        def choose():
            picker=u.dialog(d,'选择方案',960,525)
            for i,k in enumerate(s['profiles']):
                B(picker,k[:9],30+i%4*226,94+i//4*80,215,66,lambda k=k:(active.__setitem__(0,k),picker.accept()),2,18)
            if picker.exec_():cfg.update(s['profiles'][active[0]]);refresh()
            picker.deleteLater()
        def rename():
            active[0]=u.keyboard(d,'另存方案名称',active[0])[:16] or active[0];refresh()
        profile=B(d,'',30,85,490,54,choose,2)
        B(d,'另存为新方案',540,85,530,54,rename)
        keys=['focus','short','long','cycles','water','move','snooze','volume',
              'quietStart','quietEnd','quiet','waterOn','moveOn','focusOn','read']
        names=['专注','短休息','长休息','长休息周期 / 轮','喝水间隔','活动间隔','稍后提醒','提示音量 %','勿扰开始 / 时','勿扰结束 / 时','夜间免打扰','喝水提醒','久坐提醒','番茄钟提醒','AI 本地朗读']
        def refresh():
            profile.setText(active[0]+'   ▾')
            for i,k in enumerate(keys):
                v=cfg[k]
                if k in D.DURATIONS:
                    text='%d 分 %02d 秒'%(cfg[k],cfg[k+'Sec'])
                elif type(v)==bool:
                    text='开启' if v else '关闭'
                else:
                    text=str(v)
                buttons[i].setText(names[i]+'   '+text)
        def edit(i):
            k=keys[i]
            if type(cfg[k])==bool:
                cfg[k]=not cfg[k]
            elif k in D.DURATIONS:
                cfg[k],cfg[k+'Sec']=u.duration(d,names[i],cfg[k],cfg[k+'Sec'],1,D.LIMITS[k])
            else:
                # 轮次、音量和勿扰小时仍使用滚轮；时长和日程时间使用滑块。
                low=0 if k in ('volume','quietStart','quietEnd') else 1
                cfg[k]=u.wheel(d,names[i],cfg[k],low,D.LIMITS[k],WHEEL_UNITS.get(k,''))
            refresh()
        buttons=[B(d,'',30+i%3*351,157+i//3*82,337,69,lambda i=i:edit(i),2,18) for i in range(15)]
        refresh()
        def save():
            try:D.change(dict(op='profile',name=active[0],cfg=cfg,rev=s['rev']))
            except ValueError:u.msg(d,'检查数值范围、勿扰时段或刷新后重试');return
            d.accept()
        L(d,'调整时长从下一轮生效',36,599,472,68,19,u.sub)
        B(d,'保存并启用',655,597,414,72,save,1)
        if d.exec_():self.screen('daily')
        d.deleteLater()
    def act(self,**cmd):
        try:D.change(cmd)
        except (ValueError,KeyError):u.msg(self,'数据已更新，请重试')
        if self.page=='daily':self.screen('daily')
        else:self.tick()
    def toggle(self):
        t=D.load()['timer']
        self.act(op='start' if not t else 'resume' if 'left' in t else 'pause')
    def update_daily(self,s,now):
        if self.last_date!=dt.date.today() and not u.app.activeModalWidget():
            self.pick(dt.date.today());return
        if self.drawn!=s['rev'] and not u.app.activeModalWidget():
            self.screen('daily');return
        t=s['timer'];c=s['cfg'];p=t.get('phase','idle')
        sec=D.remaining(t,now) if t else D.duration(c,'focus')
        self.dial.p=sec/t.get('total',max(1,sec));self.dial.update()
        self.phase.setText('已暂停' if 'left' in t else {'focus':'专注中','idle':'准备专注','short':'短休息','long':'长休息'}[p])
        self.counter.setText(minute(sec))
        self.round.setText('第 %d 轮  /  共 %d 轮'%(s['round']+1,c['cycles']))
        self.end.setEnabled(bool(t))
        self.start.setText('开始专注' if not t else '继续' if 'left' in t else '暂停')
        self.bubble.setText(self.pet.event if self.pet.until>time.time() else '点我，试试语音助手' if not t else '先歇一下吧' if p in ('long','short') else '专注暂停中' if 'left' in t else '我陪你专注到 '+clock(t['end']))
        self.today.setText('今天完成 %d 轮  ·  %d 分钟'%tuple(s['stats'].get(D.stamp(now),[0,0])))
        for k,l,h in self.health:
            if c[k+'On'] and s.get('healthPaused'):
                l.setText('已暂停')
                h.setText('%02d:00 恢复计时'%c['quietEnd'])
                continue
            l.setText(('待提醒' if (k=='water' and '喝水' in s['pending']) or (k=='move' and '起身活动' in s['pending']) else clock(s[k])) if c[k+'On'] else '关闭')
            h.setText('休息时一起提醒' if p=='focus' and c[k+'On'] else '每 %s  ·  设置'%D.duration_text(D.duration(c,k)))

    def sound_due(self,s,now):
        # 屏幕仍显示上一次通知时，也要能听到本次提醒。每次只播放一条。
        self.sounded.intersection_update(n['id'] for n in s['notices'])
        if os.name!='posix' or os.getenv('LAB_DATA'):
            return
        previous=getattr(self,'reminder_player',None)
        if previous and previous.poll() is None:
            return
        due=[n for n in s['notices'] if n['at']<=now and n['id'] not in self.sounded]
        for n in sorted(due,key=lambda it:not it.get('cue')):
            self.sounded.add(n['id'])
            if now-n['at']>120:
                continue  # 重启或长时间扫码后只保留旧消息，不连续补播
            cmd=reminder_audio(n,s['cfg'],time.localtime(now).tm_hour)
            if cmd:
                try:
                    self.reminder_player=subprocess.Popen(cmd)
                except OSError:
                    pass
                break

    def reminders(self,s,now):
        if not u.app.activeModalWidget():
            self.sound_due(s,now)
        n=D.active(s,now)
        old=getattr(self,'notice',None)
        if old and (not n or old!=n['id']):
            self.toast.hide();self.toast.deleteLater();self.notice=None
        if not n or u.app.activeModalWidget() or getattr(self,'notice',None):return
        self.notice=n['id']
        pet=self.page in ('home','daily')
        home=self.page=='home'
        w=self.toast=QFrame(self.tab)
        w.setGeometry(*( (548,424,692,245) if home else (40,544,1200,126) if pet else (330,10,765,78)))
        w.setStyleSheet('QFrame#notice{background:%s;border:2px solid %s;border-radius:24px}'%(u.card,u.a))
        w.setObjectName('notice')
        x=22
        if pet:
            p=u.Pet(w);p.mini=not home
            p.setGeometry(16,7,242 if home else 137,224 if home else 110)
            p.back=QPixmap(p.size());p.back.fill(QColor(u.card));p.reload()
            p.speak('休息一下吧' if '专注完成' in n['text'] else '提醒时间到',5)
            p.cup='喝水' in n['text'];x=268 if home else 162
        if pet:L(w,'日常助手   ·   '+clock(n['at']),x,11,360,37,17,u.a,True)
        body=L(w,n['text'],x,49 if pet else 5,400 if home else 550 if pet else 310,98 if home else 64,20,u.fg,True)
        body.setToolTip(n['text'])
        if n.get('details'):
            def show_details():
                d=u.dialog(self,'错过的日程',900,560)
                view=QTextBrowser(d)
                view.setGeometry(32,90,836,430)
                view.setStyleSheet('font-size:22px;padding:12px;background:%s;color:%s'%(u.card,u.fg))
                view.setPlainText('\n\n'.join(n['details']))
                d.exec_()
                d.deleteLater()
            body.setText(n['text']+'  ›')
            hit(w,x,49 if pet else 5,400 if pet else 312,68,show_details)
        elif len(n['text'])>24:
            body.setText(n['text'][:22]+'…  ›')
            hit(w,x,49 if pet else 5,400 if pet else 312,68,lambda:u.msg(self,n['text']))
        x,y=(265,164) if home else (752,31) if pet else (348,9)
        for i,k in enumerate(('later','ack')):
            B(w,[D.duration_text(D.duration(s['cfg'],'snooze'))+'后提醒','知道了'][i],x+i*206,y,193,59,
              lambda op=k:self.act(op=op,id=n['id']),2-i,18)
        w.show();w.raise_()

    def speak_ai(self):
        import assistant as ai
        if u.app.activeModalWidget():
            return

        # 识别方式在 Windows 上位机的“设备设置”里切换；这里同步提示当前方式与隐私范围。
        voice = D.voice_settings()
        cloud = voice["asr"] == "deepseek"
        initial = "准备 DeepSeek 识别…" if cloud else "准备本地识别…"
        note_text = (
            "本次录音会上传到 DeepSeek 做语音识别  ·  提问文字与必要信息也会发送"
            if cloud
            else "原始录音留在本机  ·  识别文字与必要信息发往 DeepSeek"
        )

        d = u.dialog(self, "宠物助手  ·  DeepSeek", 926, 550)
        title = L(d, initial, 38, 83, 820, 58, 24, u.a, True)
        text = answer_view(d)
        import threading
        import queue

        queue_ui = queue.Queue()
        cancel = threading.Event()
        round_id = [0]
        close_timer = QTimer(d)
        close_timer.setSingleShot(True)
        close_timer.timeout.connect(d.accept)
        if D.load()["cfg"]["read"]:
            u.pool.submit(ai.speech, "你好")

        def run():
            try:
                said = ai.listen(queue_ui.put, cancel)
                if not said:
                    queue_ui.put("没有听清，请重试")
                    return
                queue_ui.put(("heard", said))
                result = ai.plan(said, list(self.dev.samples))
                queue_ui.put(("reply", result))
            except ValueError as exc:
                queue_ui.put(str(exc))
            except Exception:
                queue_ui.put("未能完成请求，请检查网络、语音模型和密钥")

        def again():
            # 重新说之前停掉上一轮可能还在播放的回答，并取消上一轮的自动关闭。
            ai.stop()
            round_id[0] += 1
            close_timer.stop()
            retry.hide()
            text.clear()
            title.setText(initial)
            u.pool.submit(run)

        retry = B(d, "重新说", 660, 460, 227, 63, again, 1)
        L(d, note_text, 38, 452, 605, 76, 17, u.sub)

        def poll():
            while not queue_ui.empty():
                item = queue_ui.get()
                if isinstance(item, str):
                    title.setText(item)
                    if not item.endswith("…"):
                        retry.show()
                elif item[0] == "heard":
                    title.setText("正在理解…")
                    text.setPlainText("你    " + item[1])
                elif item[0] == "answer":
                    if len(item) > 2 and item[2] != round_id[0]:
                        continue
                    text.setPlainText(text.toPlainText() + "\n\n助手   " + item[1])
                    title.setText("回答")
                    retry.show()
                elif item[0] == "finished":
                    if not cancel.is_set() and item[2] == round_id[0]:
                        close_timer.start(int(item[1]))
                else:
                    result = item[1]
                    token = round_id[0]
                    try:
                        prompt = result.get("confirm")
                        answer = (
                            ai.execute(result)
                            if not prompt or u.msg(d, prompt, "确认执行", True)
                            else "已取消，没有修改"
                        )
                        if result.get("page"):
                            self.screen(result["page"])
                            d.accept()
                            return
                    except Exception:
                        answer = "执行失败，请检查内容或重新提问"
                    if D.load()["cfg"]["read"]:
                        title.setText("准备语音…")

                        def spoken(text=answer, token=token):
                            if not cancel.is_set():
                                queue_ui.put(("answer", text, token))

                        def finished(token=token):
                            if not cancel.is_set() and token == round_id[0]:
                                queue_ui.put(("finished", 1500, token))

                        u.pool.submit(ai.say, answer, spoken, cancel, finished)
                    else:
                        delay = max(4000, min(12000, len(answer) * 80))
                        queue_ui.put(("answer", answer, token))
                        queue_ui.put(("finished", delay, token))

        tm = QTimer(d)
        tm.timeout.connect(poll)
        tm.start(100)
        again()
        d.exec_()
        close_timer.stop()
        cancel.set()
        ai.stop()
        tm.stop()
        d.deleteLater()

