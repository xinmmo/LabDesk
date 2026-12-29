"""LabDesk desktop developer window."""
import sys,os,threading,queue,stat,time,uuid,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))

from PyQt5.QtWidgets import *
from PyQt5.QtCore import Qt,QTimer,pyqtSignal as Signal,QSettings
from PyQt5.QtGui import QIcon,QKeySequence,QTextCursor
from PyQt5.QtNetwork import QLocalSocket,QLocalServer
import serial,serial.tools.list_ports
from link import Link,CONFIG,BASE,ACTIVE,read,write,digest,pp
from widgets import Editor,Terminal

def button(layout,text,fn,primary=False):
    b=QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda checked=False:fn())
    if primary:b.setObjectName("primary")
    layout.addWidget(b)
    return b

def row(parent):
    lay=QHBoxLayout()
    parent.addLayout(lay)
    return lay

def valid(name):
    return name and name not in (".","..") and "/" not in name and "\\" not in name and name.isprintable()

def loop_terminal(conn,shell,send,receive):
    while True:
        for i in range(32):
            try:item=send.get_nowait()
            except queue.Empty:break
            if isinstance(item,tuple):
                if isinstance(conn,Link):shell.resize_pty(*item)
            elif isinstance(conn,Link):shell.sendall(item)
            else:shell.write(item)
        if isinstance(conn,Link):
            if shell.closed:break
            if not shell.recv_ready():time.sleep(.025);continue
            data=shell.recv(8192)
            if not data:break
        else:
            if not shell.is_open:break
            data=shell.read(max(1,min(8192,shell.in_waiting)))
        if data:receive(data)

class Selector(QComboBox):
    def __init__(self):
        super().__init__()
        self.setView(QListView())
        self.setStyleSheet("QComboBox{padding-right:30px} QComboBox::down-arrow{image:none}"
                           "QListView{background:white;border:1px solid #ccddf3;padding:4px;outline:none}"
                           "QListView::item{height:34px;padding-left:10px;border-radius:7px}"
                           "QListView::item:selected{background:#deedff;color:#1766bc}")
    def paintEvent(self,event):
        from PyQt5.QtGui import QPainter,QPen,QColor
        super().paintEvent(event)
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#44628a"),1.8,Qt.SolidLine,Qt.RoundCap))
        p.translate(self.width()-16,self.height()//2)
        if self.view().isVisible():p.scale(1,-1)
        p.drawLine(-4,-2,0,2)
        p.drawLine(0,2,4,-2)
        p.end()

class Studio(QMainWindow):
    dispatch=Signal(object)
    def __init__(self):
        super().__init__()
        self.dispatch.connect(lambda fn:fn(),Qt.QueuedConnection)
        self.setWindowTitle("LabDesk   /   开发终端")
        area=QApplication.primaryScreen().availableGeometry()
        self.resize(min(940,int(area.width()*.91)),min(620,int(area.height()*.84)))
        self.setWindowIcon(QIcon(str(Path(__file__).parent/"LabDeskStudio.ico")))
        self.setStyleSheet("""
        QWidget{color:#183653;background:#edf3fc;font:10pt 'Microsoft YaHei UI'}
        QLabel#brand{font-size:20px;font-weight:bold}
        QComboBox::drop-down{border:none;width:23px}
        QComboBox QAbstractItemView{background:white;selection-background-color:#dcecff;selection-color:#1768bf;outline:none}
        QScrollBar:vertical{border:none;background:#f1f6fc;width:12px}
        QScrollBar::handle:vertical{background:#b6c9df;border-radius:5px;min-height:34px;margin:1px}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
        QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent}
        QPushButton,QComboBox,QLineEdit{background:white;padding:5px 7px;border:1px solid #d6e3f4;border-radius:8px}
        QPushButton:hover{background:#e1efff;border-color:#90bfff}
        QPushButton#primary{color:white;background:#1776dc;border-color:#1776dc}
        QPushButton:disabled,QPushButton#primary:disabled{color:#94a3b7;background:#e6eef7;border-color:#d9e5ef}
        QPlainTextEdit,QListWidget,QTabWidget::pane{background:white;border:1px solid #dbe7f4;border-radius:8px}
        QListWidget::item{padding:7px} QListWidget::item:selected{background:#d8ebff;color:#095fbc}
        QTabBar::tab{padding:8px 14px;color:#56708d} QTabBar::tab:selected{background:white;color:#126ecb}
        QSplitter::handle{background:transparent}""")
        self.settings=QSettings("LabDesk","Studio")
        self.conn=None
        self.epoch=0
        self.job=self.settings.value("job","")
        self.busy=False
        self.remote=""
        panel=QWidget()
        self.setCentralWidget(panel)
        root=QVBoxLayout(panel)
        root.setContentsMargins(12,10,12,9)
        head=row(root)
        title=QLabel("开发终端")
        title.setObjectName("brand")
        head.addWidget(title)
        head.addSpacing(15)
        self.mode=Selector()
        self.mode.addItems(["网络 SSH","蓝牙 SSH","Debug 串口"])
        head.addWidget(self.mode)
        self.host=QLineEdit(self.settings.value("host",CONFIG["host"]))
        self.host.setPlaceholderText("板端 IP 或主机名")
        head.addWidget(self.host,1)
        self.radio=QLabel("已配对的 RK 板  ·  独立蓝牙通道")
        head.addWidget(self.radio,1)
        self.port=Selector()
        port_config=Path(__file__).resolve().parents[2]/"config/bluetooth.txt"
        reserved=port_config.read_text("utf8").strip().upper() if port_config.exists() else ""
        self.port.addItems([x.device for x in serial.tools.list_ports.comports() if x.device.upper()!=reserved
                           if "BTH" not in x.hwid.upper() and "BLUETOOTH" not in x.description.upper()])
        self.port.setCurrentIndex(self.port.findText(CONFIG["serial"]))
        self.port.setPlaceholderText("选择调试口")
        self.port.setToolTip("1500000 · 8N1")
        head.addWidget(self.port,1)
        self.connect_btn=button(head,"连接",self.toggle,True)
        self.status=QLabel("未连接")
        self.status.setMinimumWidth(130)
        head.addWidget(self.status)
        split=QSplitter(Qt.Horizontal)
        root.addWidget(split,1)
        self.files=QWidget()
        fs=QVBoxLayout(self.files)
        fs.setContentsMargins(0,6,6,0)
        fs.addWidget(QLabel("板端文件   /   双击打开"))
        self.path=QLineEdit()
        self.path.returnPressed.connect(lambda:self.listing(self.path.text()))
        fs.addWidget(self.path)
        line=row(fs)
        for title,fn in [("上级",lambda:self.listing(pp.dirname(self.remote))),("刷新",lambda:self.listing()),("新目录",self.mkdir)]:
            button(line,title,fn)
        self.tree=QListWidget()
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tree.setTextElideMode(Qt.ElideMiddle)
        self.tree.itemDoubleClicked.connect(self.open_item)
        fs.addWidget(self.tree)
        line=row(fs)
        button(line,"上传",self.upload)
        button(line,"下载",self.download)
        line=row(fs)
        button(line,"重命名",self.rename)
        button(line,"删除",self.remove)
        split.addWidget(self.files)
        right=QSplitter(Qt.Vertical)
        split.addWidget(right)
        self.work=QWidget()
        layout=QVBoxLayout(self.work)
        layout.setContentsMargins(5,3,0,3)
        line=row(layout)
        button(line,"新建",self.new)
        button(line,"打开",self.local)
        button(line,"保存",self.save)
        button(line,"另存为",lambda:self.save(True))
        button(line,"替换",self.replace)
        line.addStretch()
        self.keep=QCheckBox("断线后继续运行")
        line.addWidget(self.keep)
        self.runbtn=button(line,"▶  运行",self.run,True)
        self.stopbtn=button(line,"■  停止",self.stop)
        self.tabs=QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self.discard)
        layout.addWidget(self.tabs)
        right.addWidget(self.work)
        self.views=QTabWidget()
        self.views.setUsesScrollButtons(True)
        right.addWidget(self.views)
        self.term=Terminal()
        self.shells={}
        self.serial_number=1
        self.more=QWidget()
        tools=QHBoxLayout(self.more)
        tools.setContentsMargins(0,0,0,0)
        self.display=Selector()
        self.display.addItems(["RK 屏幕  :0","无界面"])
        self.display.setToolTip("运行按钮及新建终端的显示目标。已打开的终端保持原设置。")
        tools.addWidget(self.display)
        self.plus=button(tools,"＋ 终端",self.add_shell)
        self.minus=button(tools,"关闭终端",self.drop_shell)
        self.views.setCornerWidget(self.more)
        QShortcut(QKeySequence("Ctrl+Shift+T"),self,activated=self.add_shell)
        self.log=QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setStyleSheet("background:#10223a;color:#d8efff;font:11pt Consolas;padding:8px")
        self.views.addTab(self.term,"交互终端")
        self.views.addTab(self.log,"运行与编译输出")
        self.task=QLabel("单文件运行   ·   Python / Shell / C / C++")
        root.addWidget(self.task)
        split.setSizes([195,720])
        right.setSizes([280,240])
        self.mode.currentIndexChanged.connect(self.refresh)
        self.mode.setCurrentIndex(self.settings.value("mode",1,type=int))
        self.tab("hello.py",'print("Hello, LabDesk!")\n')
        self.refresh()
        QShortcut(QKeySequence.Save,self,activated=self.save)
        QShortcut(QKeySequence("F5"),self,activated=self.run)

    def send(self,data):
        term=self.views.currentWidget()
        if term in self.shells:self.shells[term][1].put(data)

    def attach(self,term,shell):
        conn,epoch=self.conn,self.epoch
        q=queue.Queue()
        self.shells[term]=(shell,q)
        term.reset_screen()
        self.views.setCurrentWidget(term)
        self.views.setTabText(self.views.indexOf(term),"终端 %d"%self.serial_number if isinstance(conn,Link) else "串口")
        term.setFocus()
        q.put((term.screen.columns,term.screen.lines))
        term.send.connect(q.put)
        term.resized.connect(lambda c,r:q.put((c,r)))
        def receive(data):
            self.dispatch.emit(lambda:term.feed(data) if epoch==self.epoch and term in self.shells else None)
        def done(_):
            if term not in self.shells:return
            if len(self.shells)==1:self.disconnect()
            else:self.drop_shell(term)
        self.background(lambda:loop_terminal(conn,shell,q,receive),done,done)

    def add_shell(self):
        if not isinstance(self.conn,Link):return
        conn=self.conn
        display=self.display.currentIndex()==0
        def opened(shell):
            self.serial_number+=1
            term=Terminal()
            self.views.insertTab(self.views.count()-1,term,"终端")
            self.attach(term,shell)
        self.background(lambda:conn.new_shell(display),opened,self.error)

    def drop_shell(self,term=None):
        term=term or self.views.currentWidget()
        if term not in self.shells:return
        if len(self.shells)==1:return self.disconnect()
        shell,_=self.shells.pop(term)
        self.views.removeTab(self.views.indexOf(term))
        term.deleteLater()
        self.term=next(iter(self.shells))
        self.views.setCurrentWidget(self.term)
        threading.Thread(target=shell.close,daemon=True).start()

    def refresh(self):
        mode=self.mode.currentIndex()
        ssh=isinstance(self.conn,Link)
        for i,w in enumerate([self.host,self.radio,self.port]):
            w.setVisible(mode==i)
            w.setEnabled(not self.conn)
        self.mode.setEnabled(not self.conn and self.connect_btn.isEnabled())
        self.files.setVisible(mode!=2)
        self.work.setVisible(mode!=2)
        self.files.setEnabled(ssh and not self.busy)
        self.views.setTabVisible(self.views.indexOf(self.log),mode!=2)
        self.more.setVisible(mode!=2)
        self.plus.setEnabled(ssh)
        self.minus.setEnabled(ssh)
        self.runbtn.setEnabled(ssh and not self.job and not self.busy)
        self.stopbtn.setEnabled(bool(ssh and self.job and not self.busy))
        self.connect_btn.setText("断开" if self.conn else "连接")

    def error(self,exc):
        QMessageBox.warning(self,"开发终端",str(exc)[:600] or "连接已关闭")

    def background(self,fn,success,failed):
        epoch=self.epoch
        def invoke():
            try:v=fn()
            except Exception as e:
                self.dispatch.emit(lambda e=e:failed(e) if self.epoch==epoch else None)
            else:self.dispatch.emit(lambda:success(v) if self.epoch==epoch else None)
        threading.Thread(target=invoke,daemon=True).start()

    def io(self,fn,success=lambda _:None):
        if not isinstance(self.conn,Link) or self.busy:return
        self.busy=True
        self.refresh()
        conn=self.conn
        def finish(value,ok):
            self.busy=False
            self.refresh()
            if ok:success(value)
            else:self.error(value)
        self.background(lambda:fn(conn),lambda v:finish(v,True),lambda e:finish(e,False))

    def disconnect(self):
        self.epoch+=1
        previous=self.conn
        for term in list(self.shells):
            if term is self.term:
                term.send.disconnect()
                term.resized.disconnect()
            else:
                self.views.removeTab(self.views.indexOf(term))
                term.deleteLater()
        self.shells.clear()
        self.serial_number=1
        self.conn=None
        self.busy=False
        if previous:threading.Thread(target=previous.close,daemon=True).start()
        self.status.setText("未连接")
        self.connect_btn.setEnabled(True)
        self.tree.clear()
        self.refresh()
        if self.job:self.task.setText("连接中断 · 任务状态未知，重连后查询原任务")

    def toggle(self):
        if self.conn:return self.disconnect()
        mode=self.mode.currentIndex()
        host=self.host.text().strip()
        port=self.port.currentText()
        if mode==2 and not port:return self.error("请先选择调试串口")
        self.connect_btn.setEnabled(False)
        self.refresh()
        self.status.setText("正在连接…")
        display=self.display.currentIndex()==0
        def notify(code):
            self.dispatch.emit(lambda:self.status.setText("请在 RK 核对 "+code))
        self.background(lambda:serial.Serial(port,1500000,timeout=.05,write_timeout=2) if mode==2 else Link(host,mode==1,display,notify),
                        self.connected,lambda e:(self.disconnect(),self.error(e)))

    def connected(self,conn):
        self.conn=conn
        if isinstance(conn,Link):self.settings.setValue("mode",self.mode.currentIndex())
        self.connect_btn.setEnabled(True)
        self.status.setText("●  "+(CONFIG["user"]+" · 已连接" if isinstance(conn,Link) else "1500000 · 8N1"))
        self.refresh()
        self.attach(self.term,conn.shell if isinstance(conn,Link) else conn)
        if isinstance(conn,Link):
            if self.mode.currentIndex()==0:self.settings.setValue("host",self.host.text())
            self.listing(self.remote or conn.home)
            if self.job:self.watch()

    def listing(self,path=None):
        path=path or self.remote
        def show(result):
            self.remote,items=result
            self.path.setText(self.remote)
            self.tree.clear()
            for item in sorted(items,key=lambda a:(not stat.S_ISDIR(a.st_mode),a.filename.casefold())):
                if not valid(item.filename):continue
                line=QListWidgetItem(item.filename)
                line.setData(Qt.UserRole,item.st_mode)
                line.setIcon(self.style().standardIcon(QStyle.SP_DirIcon if stat.S_ISDIR(item.st_mode) else QStyle.SP_FileIcon))
                self.tree.addItem(line)
        self.io(lambda c:(c.fs.normalize(path),c.fs.listdir_attr(path)),show)

    def selected(self):
        item=self.tree.currentItem()
        return pp.join(self.remote,item.text()) if item else None

    def open_item(self,item):
        path=self.selected()
        if stat.S_ISDIR(item.data(Qt.UserRole)):return self.listing(path)
        if not stat.S_ISREG(item.data(Qt.UserRole)):return self.error("请选择普通文件")
        for i in range(self.tabs.count()):
            if self.tabs.widget(i).remote==path:
                self.tabs.setCurrentIndex(i)
                return
        def show(data):
            try:self.tab(pp.basename(path),data.decode("utf8"),path,digest(data))
            except UnicodeError:self.error("仅支持 UTF-8 文本，请下载后查看")
        self.io(lambda c:read(c.fs,path),show)

    def tab(self,name,text="",remote=None,revision=None):
        ed=Editor(name,text,remote,revision)
        self.tabs.setCurrentIndex(self.tabs.addTab(ed,name))
        self.tabs.setTabToolTip(self.tabs.currentIndex(),remote or name)
        ed.document().modificationChanged.connect(lambda changed:self.tabs.setTabText(
            self.tabs.indexOf(ed),ed.name+(" *" if changed else "")))
        return ed

    def new(self):
        name,ok=QInputDialog.getText(self,"新建代码","文件名",text="main.py")
        if ok and valid(name):self.tab(name)

    def local(self):
        path=QFileDialog.getOpenFileName(self,"打开本地代码")[0]
        if path:
            try:
                if Path(path).stat().st_size>4194304:raise ValueError("编辑器上限 4 MiB")
                ed=self.tab(Path(path).name,Path(path).read_text("utf8"))
                ed.local=path
            except Exception as e:self.error(e)

    def saved(self,ed,rev,text):
        ed.revision=rev
        if ed.toPlainText()==text:ed.document().setModified(False)

    def save(self,as_local=False):
        ed=self.tabs.currentWidget()
        if not ed:return
        text=ed.toPlainText()
        if ed.remote and not as_local:
            if not isinstance(self.conn,Link) or self.busy:return self.error("请连接后保存或另存到本机")
            return self.io(lambda c:write(c.fs,ed.remote,text.encode(),ed.revision),lambda rev:self.saved(ed,rev,text))
        path=None if as_local else getattr(ed,"local",None)
        if not path:path=QFileDialog.getSaveFileName(self,"保存到本机",ed.name)[0]
        if path:
            try:
                Path(path).write_bytes(text.encode())
                ed.local=path
                ed.remote=None
                ed.name=Path(path).name
                self.tabs.setTabText(self.tabs.indexOf(ed),ed.name)
                self.tabs.setTabToolTip(self.tabs.indexOf(ed),path)
                ed.document().setModified(False)
            except OSError as e:self.error(e)

    def replace(self):
        ed=self.tabs.currentWidget()
        if not ed:return
        key,ok=QInputDialog.getText(self,"全部替换","查找内容")
        if not ok or not key:return
        value,ok=QInputDialog.getText(self,"全部替换","替换为")
        if ok:
            ed.selectAll()
            ed.insertPlainText(ed.toPlainText().replace(key,value))

    def discard(self,i):
        ed=self.tabs.widget(i)
        if self.busy:return
        if ed.document().isModified() and not self.confirm("放弃未保存的修改？"):return
        self.tabs.removeTab(i)
        ed.deleteLater()

    def confirm(self,text):
        return QMessageBox.question(self,"请确认",text,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes

    def upload(self):
        path=QFileDialog.getOpenFileName(self,"上传到当前目录")[0]
        if not path:return
        dest=pp.join(self.remote,Path(path).name)
        def upload_file(c):
            tmp=pp.join(self.remote,".upload-"+uuid.uuid4().hex)
            try:
                c.fs.put(path,tmp)
                c.fs.rename(tmp,dest)
            except Exception:
                try:c.fs.remove(tmp)
                except OSError:pass
                raise
        self.io(upload_file,lambda _:self.listing())

    def download(self):
        src=self.selected()
        if not src:return
        dest=QFileDialog.getSaveFileName(self,"下载文件",pp.basename(src))[0]
        if not dest:return
        def download_file(c):
            tmp=dest+"."+uuid.uuid4().hex
            try:
                c.fs.get(src,tmp)
                os.replace(tmp,dest)
            finally:Path(tmp).unlink(missing_ok=True)
        self.io(download_file)

    def mkdir(self):
        name,ok=QInputDialog.getText(self,"新目录","目录名称")
        if ok and valid(name):self.io(lambda c:c.fs.mkdir(pp.join(self.remote,name)),lambda _:self.listing())

    def rename(self):
        path=self.selected()
        if not path:return
        name,ok=QInputDialog.getText(self,"重命名","新名称",text=pp.basename(path))
        if ok and valid(name):self.io(lambda c:c.fs.rename(path,pp.join(self.remote,name)),lambda _:self.listing())

    def remove(self):
        path=self.selected()
        if not path or not self.confirm("删除板端文件或空目录？\n"+path):return
        directory=stat.S_ISDIR(self.tree.currentItem().data(Qt.UserRole))
        self.io(lambda c:(c.fs.rmdir if directory else c.fs.remove)(path),lambda _:self.listing())

    def record(self,job):
        self.job=job
        self.settings.setValue("job",job)
        self.settings.sync()
        self.refresh()

    def run(self):
        ed=self.tabs.currentWidget()
        if not ed or not self.runbtn.isEnabled():return
        name,data,keep=ed.name,ed.toPlainText().encode(),self.keep.isChecked()
        if pp.splitext(name)[1] not in (".py",".sh",".c",".cpp",".cc",".cxx"):
            return self.error("仅支持 .py .sh .c .cpp .cc .cxx")
        if len(data)>4194304:return self.error("源码上限为 4 MiB")
        self.keep.setChecked(False)
        self.views.setCurrentWidget(self.log)
        self.log.clear()
        self.task.setText("正在上传临时副本 · "+name)
        job=uuid.uuid4().hex
        self.record(job)
        display=self.display.currentIndex()==0
        def start(c):
            c.run(name,data,keep,job,display)
        def failed(e):
            self.busy=False
            self.task.setText("启动结果未知，正在核对")
            self.watch()
            self.error(e)
        conn=self.conn
        self.busy=True
        self.refresh()
        self.background(lambda:start(conn),lambda _:self.watch(),failed)

    def watch(self):
        self.busy=False
        self.refresh()
        job=self.job
        if not re.fullmatch("[0-9a-f]{32}",job):return self.record("")
        conn=self.conn
        epoch=self.epoch
        def monitor():
            with conn.files() as fs:
                root=conn.jobs+"/"+job
                previous=None
                while self.epoch==epoch and job==self.job:
                    try:state=conn.poll(fs,job)
                    except FileNotFoundError:return "未找到任务记录，未重新执行"
                    text=None
                    try:
                        size=fs.stat(root+"/log").st_size
                        if previous!=size or state not in ACTIVE:
                            with fs.open(root+"/log","rb") as f:
                                f.seek(max(0,size-32768))
                                text=f.read(32768).decode(errors="replace")
                            previous=size
                    except FileNotFoundError:pass
                    self.dispatch.emit(lambda s=state,t=text:self.output(job,s,t) if epoch==self.epoch else None)
                    if state not in ACTIVE:return state
                    time.sleep(.85)
        def finished(state):
            self.task.setText(state)
            self.record("")
        def lost(e):
            self.disconnect()
            self.task.setText("任务状态未知，请重新连接查询 · "+str(e)[:70])
        self.background(monitor,finished,lost)

    def output(self,job,state,text):
        if job!=self.job:return
        self.task.setText(state+"   ·   "+job[:8]+"   ·   显示最近 32 KiB 输出")
        if text is not None:
            self.log.setPlainText(text)
            self.log.moveCursor(QTextCursor.End)

    def stop(self):
        if not self.job or not self.conn:return
        job,conn=self.job,self.conn
        self.background(lambda:conn.stop(job),lambda _:self.task.setText("已请求停止"),self.error)

    def closeEvent(self,e):
        dirty=any(self.tabs.widget(i).document().isModified() for i in range(self.tabs.count()))
        if (dirty or self.busy or self.job) and not self.confirm(
                "仍有未保存内容、文件操作或运行任务。关闭将放弃未保存内容并断开连接，任务按启动时的断线策略处理。继续？"):
            e.ignore()
            return
        self.disconnect()
        e.accept()

if __name__=="__main__":
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LabDesk.Developer")
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app=QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(Path(__file__).parent/"LabDeskStudio.ico")))
    name="LabDeskStudio-"+str(os.getlogin())
    socket=QLocalSocket()
    socket.connectToServer(name)
    if socket.waitForConnected(350):sys.exit(0)
    server=QLocalServer()
    server.setSocketOptions(QLocalServer.UserAccessOption)
    if not server.listen(name):sys.exit(1)
    window=Studio()
    def restore():
        server.nextPendingConnection().deleteLater()
        window.showNormal()
        window.raise_()
        window.activateWindow()
    server.newConnection.connect(restore)
    window.show()
    sys.exit(app.exec())

