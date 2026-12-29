"""Touch workbench and bounded, offline document rendering."""
import re
import subprocess
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QImage, QImageReader, QPixmap
from PyQt5.QtWidgets import QGraphicsScene,QGraphicsView,QPlainTextEdit,QScroller
import desk as u
import engineering as eng
import parcel
import part_search

def render(path,page,zoom):
    scale=int(1150*zoom)
    if path.suffix.lower()==".pdf":
        info=subprocess.check_output(["pdfinfo",str(path)],timeout=8,env={"LC_ALL":"C","PATH":"/usr/bin:/bin"})
        pages=int(re.search(rb"Pages:\s+(\d+)",info)[1])
        page=min(page,pages-1)
        raw=subprocess.check_output(["pdftoppm","-scale-to",str(scale),"-f",str(page+1),
                                     "-singlefile","-png",str(path)],timeout=18)
        image=QImage.fromData(raw)
    else:
        pages=1
        source=QImageReader(str(path))
        size=source.size()
        if not size.isValid() or size.width()*size.height()>40000000:
            raise ValueError("图片尺寸过大或损坏")
        source.setScaledSize(size.scaled(QSize(scale,scale),Qt.KeepAspectRatio))
        image=source.read()
    if image.isNull():
        raise ValueError("无法读取此资料")
    return image,pages

class ReaderBar(u.QScrollBar):
    """Keep native thumb hit testing across the full touch target."""
    def __init__(self,parent):
        super().__init__(Qt.Vertical,parent)
        self.setFixedWidth(36)
        self.setStyleSheet("""
            QScrollBar:vertical {width:36px;margin:6px 0;background:white;border:0}
            QScrollBar::handle:vertical {min-height:56px;background:transparent}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;border:0}
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent}
        """)

    def paintEvent(self,event):
        opt=u.QStyleOptionSlider()
        self.initStyleOption(opt)
        rect=self.style().subControlRect(u.QStyle.CC_ScrollBar,opt,u.QStyle.SC_ScrollBarSlider,self)
        p=u.QPainter(self)
        p.setRenderHint(u.QPainter.Antialiasing)
        p.fillRect(self.rect(),u.QColor("white"))
        p.setPen(Qt.NoPen)
        p.setBrush(u.QColor("#eaf0f6"))
        p.drawRoundedRect(15,6,6,self.height()-12,3,3)
        radius=7 if self.isSliderDown() else 5
        p.setBrush(u.QColor("#176cba" if self.isSliderDown() else "#7499bb"))
        p.drawRoundedRect(18-radius,rect.y(),radius*2,rect.height(),radius,radius)

def reader(parent,path,files):
    d=u.dialog(parent,path.name[:38],1240,760)
    heading=d.findChild(u.QLabel)
    d.finished.connect(d.deleteLater)
    ext=path.suffix.lower()
    if ext in (".txt",".md",".markdown"):
        from markdown_view import MarkdownView
        edit=QPlainTextEdit(d) if ext==".txt" else MarkdownView(d)
        edit.setGeometry(28,84,1184,646)
        edit.setStyleSheet("QTextBrowser,QPlainTextEdit{font-size:21px;padding:12px 0 12px 16px;"
                           "background:white;color:#17314b;border:none;border-radius:14px}")
        edit.setVerticalScrollBar(ReaderBar(edit))
        edit.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        edit.setReadOnly(True)
        QScroller.grabGesture(edit.viewport(),QScroller.LeftMouseButtonGesture)
        try:
            with path.open("rb") as f:
                data=f.read(2**21+1)
            if len(data)>2**21:
                raise ValueError("文本大于 2 MB，请分段投送")
            text=data.decode("utf-8-sig",errors="replace")
            if ext==".txt":
                edit.setPlainText(text)
            else:
                edit.show_markdown(text)
        except (ValueError,OSError) as e:
            edit.setPlainText(str(e))
    else:
        view=QGraphicsView(d)
        scene=QGraphicsScene(view)
        view.setScene(scene)
        view.setGeometry(24,81,1192,582)
        view.setDragMode(QGraphicsView.ScrollHandDrag)
        view.setStyleSheet("border:none;background:#253241")
        desc=u.label(d,"",335,675,570,60,18,None,False,True)
        pdf=ext==".pdf"
        group=[path] if pdf else [p for p in files if p.suffix.lower() in (".png",".jpg",".jpeg")]
        index=group.index(path)
        count=len(group)
        zoom=1
        busy=False
        def change(delta=0,factor=1):
            nonlocal index,zoom,busy
            if busy:return
            index=max(0,min(count-1,index+delta))
            zoom=max(.5,min(3,zoom*factor))
            current=group[0 if pdf else index]
            if heading:heading.setText(current.name[:38])
            busy=True
            desc.setText("读取中…")
            def load():
                try:return render(current,index,zoom)
                except Exception:return None
            def ready(result):
                nonlocal count,busy
                busy=False
                scene.clear()
                if not result:
                    desc.setText("无法读取，请检查文件或更换页面")
                    return
                image,pages=result
                if pdf:count=pages
                scene.addPixmap(QPixmap.fromImage(image))
                scene.setSceneRect(scene.itemsBoundingRect())
                view.centerOn(scene.sceneRect().center())
                desc.setText("%s    %d / %d    %d%%"%(current.name[:18],index+1,count,zoom*100))
            u.after(d,u.pool.submit(load),ready)
        for x,title,args in [(26,"上一页",(-1,)),(175,"下一页",(1,)),(925,"缩小",(0,.8)),(1075,"放大",(0,1.25))]:
            u.btn(d,title,x,676,138,60,lambda args=args:change(*args),2)
        change()
    d.exec_()

def divider(self,w,refresh,search):
    if not hasattr(self,"divider_mode"):
        self.divider_mode=0
        self.resistors=["5","10","kΩ","20","kΩ"]
    mode=self.divider_mode
    fields=self.resistors if mode else self.inputs["电阻分压"]
    def select(i):
        self.divider_mode=i
        refresh(0)
    for i,name in enumerate(("按电压选阻","按阻值算电压")):
        u.btn(w,name,346+269*i,202,257,54,lambda i=i:select(i),1 if i==mode else 2,20)

    def edit(i,title):
        val=u.keyboard(w,title,fields[i])
        if val:
            fields[i]=val[:24]
            refresh(0)
    def unit(i):
        value=u.choose(w,"阻值单位",list(eng.UNITS))
        if value:
            fields[i]=value
            refresh(0)
    labels=[("输入电压 Vin",0),("上臂 R1",1),("下臂 R2",3)] if mode else [("输入电压 Vin",0),("目标电压",1)]
    for j,(title,i) in enumerate(labels):
        y=274+j*64
        u.label(w,title,348,y,155,53,19,u.sub)
        u.btn(w,fields[i][:16] or "输入",505,y,252,53,lambda i=i,t=title:edit(i,t),2,20)
        if mode and i:
            u.btn(w,fields[i+1]+"  ▾",766,y,105,53,lambda i=i:unit(i+1),0,19)
        else:
            u.label(w,"V",766,y,105,53,21,u.fg,False,True)
    try:
        result,terms=eng.calculate("电阻分压",fields)
    except (ValueError,OverflowError,KeyError):
        result,terms=("请输入有效电压和正阻值" if mode else "目标电压须大于零且低于输入电压"),[]
    u.label(w,result,348,469,535,82,25,u.fg,True)
    for i,term in enumerate(terms):
        u.btn(w,"查找 R%d · %s"%(i+1,term[3:]),348+i*269,572,257,62,lambda t=term:search(t),1,18)

    # Draw the divider with Qt primitives so the diagram follows the active theme.
    diagram=u.box(w,900,202,310,432,u.bg)
    pix=u.QPixmap(310,432)
    pix.fill(Qt.transparent)
    p=u.QPainter(pix)
    p.setRenderHint(u.QPainter.Antialiasing)
    p.setPen(u.QPen(u.QColor(u.sub),3))
    for start,end in [(60,99),(161,270),(332,371)]:
        p.drawLine(96,start,96,end)
    for i,y in enumerate((99,270)):
        p.drawRect(82,y,28,62)
        u.label(diagram,"R%d"%(i+1),132,y-7,146,34,19,u.sub)
        u.label(diagram,terms[i][3:] if terms else "—",132,y+23,150,42,20,u.fg,True)
    for j in range(3):
        p.drawLine(74+7*j,371+j*7,118-7*j,371+j*7)
    p.setPen(u.QPen(u.QColor(u.a),3))
    p.drawLine(96,215,154,215)
    p.setBrush(u.QColor(u.a))
    p.drawEllipse(91,210,10,10)
    p.end()
    overlay=u.QLabel(diagram)
    overlay.setGeometry(0,0,310,432)
    overlay.setStyleSheet("background:transparent;border:none")
    overlay.setPixmap(pix)
    u.label(diagram,"Vin",46,19,100,40,20,u.fg,True,True)
    u.label(diagram,"Vout",164,193,122,44,22,u.a,True)
    u.label(diagram,"GND",46,391,100,35,18,u.sub,False,True)

def bench_ui(self,w):
    if not hasattr(self,"inputs"):
        self.inputs={k:[x[1] for x in v] for k,v in eng.TOOLS.items()}
        self.tool=next(iter(eng.TOOLS))
        self.section=0
        self.term=""
        self.offset=0
    def switch(i):
        self.section=i
        self.offset=0
        self.screen("bench")
    for i,title in enumerate(["电子工具","智能查料","资料查看"]):
        u.btn(w,title,40+404*i,95,391,62,lambda i=i:switch(i),1 if i==self.section else 2)
    def search(term):
        self.term=term
        switch(1)
    if self.section==0:
        def select(k):
            self.tool=k
            switch(0)
        for i,k in enumerate(eng.TOOLS):
            u.btn(w,k,40,180+i*99,258,86,lambda k=k:select(k),2 if k==self.tool else 0)
        u.box(w,318,180,922,484)
        name=self.tool
        if name=="电阻分压":
            return divider(self,w,switch,search)
        fields=self.inputs[name]
        options={"有效数字":eng.COLORS[1:10],"第二环":eng.COLORS[:10],"第三位":["无"]+eng.COLORS[:10],
                 "倍率":eng.COLORS,"精度":list(eng.TOL),"器件":["电阻","电容"],"输入类型":["HEX","DEC","BIN","ASCII"]}
        def update(i,key):
            value=u.choose(w,key,options[key]) if key in options else u.keyboard(w,key,fields[i])
            if value:
                fields[i]=value[:36]
                switch(0)
        for i,(key,_) in enumerate(eng.TOOLS[name]):
            x,y=348+i%3*287,196+i//3*115
            u.label(w,key,x,y,270,38,18,u.sub)
            u.btn(w,fields[i][:17],x,y+40,270,63,lambda i=i,key=key:update(i,key),2)
        try:
            result,terms=eng.calculate(name,fields)
        except (ValueError,TypeError,OverflowError,KeyError):
            result,terms="请检查输入数值、单位或编码格式",[]
        u.label(w,result,348,433,858,108,28,u.fg,True)
        for i,term in enumerate(terms):
            u.btn(w,"查找  "+term,348+i*430,568,416,68,lambda term=term:search(term),1)
        return
    def page(delta):
        self.offset+=delta
        self.screen("bench")
    if self.section==1:
        u.btn(w,self.term[:36] or "输入型号、参数、封装或抽屉编号",40,177,930,65,
              lambda:search(u.keyboard(w,"智能查料",self.term)))
        u.btn(w,"清空",985,177,255,65,lambda:search(""),2)
        records,note=part_search.archive(self.term)
        def row(item,y):
            u.btn(w,"%s      %s    %s     ·     %s"%(item["name"][:27],item["pkg"],item["pc"],item["loc"]),
                  40,y,1200,59,lambda:self.detail_ui(item["id"]),0,19)
    else:
        try:
            records=sorted((p for p in parcel.ROOT.iterdir() if p.is_file() and not p.is_symlink()
                            and p.suffix.lower() in parcel.EXT),key=lambda p:p.name.casefold())
        except OSError:records=[]
        note="离线资料"
        u.label(w,"从上位机投送 PDF、PNG、JPG、TXT 或 Markdown",42,177,910,65,22)
        u.btn(w,"刷新",985,177,255,65,lambda:switch(2),2)
        def row(item,y):
            u.btn(w,item.name[:56],40,y,1200,59,lambda:reader(w,item,records),0,20)
    self.offset=max(0,min(self.offset,(len(records)-1)//5))
    start=self.offset*5
    for i,item in enumerate(records[start:start+5]):row(item,257+i*68)
    u.label(w,"%s   ·   共 %d 项    第 %d 页"%(note,len(records),self.offset+1),42,606,810,56,19,u.sub)
    for x,t,j in [(872,"上一页",-1),(1060,"下一页",1)]:
        u.btn(w,t,x,606,178,56,lambda j=j:page(j),2)
