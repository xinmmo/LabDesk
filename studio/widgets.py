import re
import pyte
from PyQt5.QtCore import Qt,QTimer,pyqtSignal as Signal,QRect,QSize
from PyQt5.QtGui import (QColor,QFont,QKeySequence,QPainter,QTextCharFormat,
                            QSyntaxHighlighter,QTextCursor)
from PyQt5.QtWidgets import (QApplication,QPlainTextEdit,QWidget,QInputDialog,QShortcut)
from pygments import lex
from pygments.lexers import get_lexer_for_filename
from pygments.token import Token
from pygments.util import ClassNotFound

class Syntax(QSyntaxHighlighter):
    def __init__(self,doc,name):
        super().__init__(doc)
        try:self.lexer=get_lexer_for_filename(name)
        except ClassNotFound:self.lexer=None
    def highlightBlock(self,text):
        if not self.lexer or len(text)>4096:return
        i=0
        for token,value in lex(text,self.lexer):
            size=len(value.encode("utf-16-le"))//2
            for kind,color in [(Token.Keyword,"#7942cb"),(Token.Comment,"#648676"),
                    (Token.String,"#b13d1e"),(Token.Number,"#007b85"),(Token.Name.Function,"#0a66cc"),
                    (Token.Name.Builtin,"#1b6890"),(Token.Operator,"#b64377")]:
                if token in kind:
                    self.setFormat(i,size,QColor(color))
                    break
            i+=size

class Gutter(QWidget):
    def paintEvent(self,event):
        editor=self.parent()
        p=QPainter(self)
        p.fillRect(self.rect(),QColor("#f2f6fc"))
        p.setPen(QColor("#8095ac"))
        block=editor.firstVisibleBlock()
        while block.isValid():
            y=int(editor.blockBoundingGeometry(block).translated(editor.contentOffset()).top())
            if y>self.height():break
            p.drawText(0,y,48,editor.fontMetrics().height(),Qt.AlignRight,str(block.blockNumber()+1))
            block=block.next()

class Editor(QPlainTextEdit):
    def __init__(self,name,text="",remote=None,revision=None):
        super().__init__()
        self.name,self.remote,self.revision=name,remote,revision
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setStyleSheet("font:11pt Consolas;background:white;color:#16344f")
        self.setViewportMargins(58,0,0,0)
        self.gutter=Gutter(self)
        self.gutter.setFont(self.font())
        self.updateRequest.connect(lambda *_:self.gutter.update())
        self.setPlainText(text)
        self.syntax=Syntax(self.document(),name)
        QShortcut(QKeySequence.Find,self,activated=self.search)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.gutter.setGeometry(1,1,55,self.height()-2)
    def search(self):
        value,ok=QInputDialog.getText(self,"查找","搜索内容")
        if ok and value and not self.find(value):
            self.moveCursor(QTextCursor.Start)
            self.find(value)
    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Tab:self.insertPlainText("    ");return
        if e.key()==Qt.Key_Return:
            line=self.textCursor().block().text()
            prefix=re.match(r"\s*",line)[0]
            self.insertPlainText("\n"+prefix+("    " if line.rstrip().endswith((":", "{")) else ""))
            return
        super().keyPressEvent(e)

class Terminal(QPlainTextEdit):
    send=Signal(bytes)
    resized=Signal(int,int)
    codes={Qt.Key_Return:b"\r",Qt.Key_Enter:b"\r",Qt.Key_Tab:b"\t",Qt.Key_Backspace:b"\x7f",
           Qt.Key_Left:b"\x1b[D",Qt.Key_Right:b"\x1b[C",Qt.Key_Up:b"\x1b[A",Qt.Key_Down:b"\x1b[B",
           Qt.Key_Escape:b"\x1b",Qt.Key_Delete:b"\x1b[3~",Qt.Key_Home:b"\x1b[H",Qt.Key_End:b"\x1b[F"}
    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.setFont(QFont("Consolas",11))
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setStyleSheet("QPlainTextEdit{font:11pt Consolas;background:#10223a;color:#d8efff;border-radius:10px;padding:6px}")
        self.reset_screen()
        self.refresh=QTimer(self)
        self.refresh.timeout.connect(self.redraw)
        self.refresh.start(70)
    def reset_screen(self):
        old=self.__dict__.get("screen")
        self.screen=pyte.HistoryScreen(old.columns if old else 90,old.lines if old else 26,history=500)
        self.stream=pyte.ByteStream(self.screen)
        self.dirty=True
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not hasattr(self,"screen"):return
        cols=max(20,(self.viewport().width()-12)//self.fontMetrics().horizontalAdvance("M"))
        lines=max(4,(self.viewport().height()-12)//self.fontMetrics().height())
        self.screen.resize(lines,cols)
        self.resized.emit(cols,lines)
        self.dirty=True
    def feed(self,data):
        self.stream.feed(data)
        self.dirty=True
    def redraw(self):
        if not self.dirty or not self.isVisible():return
        self.dirty=False
        bar=self.verticalScrollBar()
        old=bar.value()
        bottom=old>=bar.maximum()-3
        rows=["".join(line[i].data if i in line else " " for i in range(self.screen.columns)).rstrip()
              for line in self.screen.history.top]
        active=list(self.screen.display)
        cur=self.screen.cursor
        if not cur.hidden and cur.y<len(active):
            row=active[cur.y]
            idx=len("".join(self.screen.buffer[cur.y][i].data for i in range(cur.x)))
            active[cur.y]=row[:idx]+"▏"+row[idx:]
        self.setPlainText("\n".join(rows+[r.rstrip() for r in active]))
        bar.setValue(bar.maximum() if bottom else old)
    def event(self,e):
        from PyQt5.QtCore import QEvent
        if e.type()==QEvent.KeyPress and e.key()==Qt.Key_Tab:
            self.send.emit(b"\t")
            return True
        return super().event(e)

    def keyPressEvent(self,e):
        ctrl=e.modifiers()&Qt.ControlModifier
        if ctrl and e.key()==Qt.Key_C and self.textCursor().hasSelection():self.copy();return
        if ctrl and e.key()==Qt.Key_V:
            self.send.emit(QApplication.clipboard().text().replace("\n","\r").encode());return
        if ctrl and Qt.Key_A<=e.key()<=Qt.Key_Z:self.send.emit(bytes([e.key()-64]));return
        data=self.codes.get(e.key(),e.text().encode())
        if data:self.send.emit(data)
