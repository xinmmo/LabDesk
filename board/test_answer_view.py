"""离屏检查宠物助手回答区，不启动录音或访问网络。"""
import os
import tempfile

tmp = tempfile.TemporaryDirectory()
os.environ.update(LAB_DATA=tmp.name, QT_QPA_PLATFORM="offscreen")
import desk
from dashboard import answer_view
from PyQt5.QtCore import Qt, QPoint, QEvent
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QScroller, QWidget

for theme in range(5):
    desk.color(theme)
    panel = QWidget()
    panel.resize(926, 550)
    panel.setStyleSheet("background:" + desk.bg)
    view = answer_view(panel)
    panel.show()
    view.setPlainText("已找到。")
    desk.app.processEvents()
    bar = view.verticalScrollBar()
    assert not bar.isVisible()
    view.setPlainText("你   我有没有一百纳法的电容\n\n助手   按 100nF 电容查找，共 12 条：\n" +
                      "\n".join("C%03d   ·   FCC0603B104K500CT  0603  [100nF 电容]" % n for n in range(12)))
    desk.app.processEvents()
    assert bar.isVisible() and not view.horizontalScrollBar().isVisible()
    assert QScroller.hasScroller(view.viewport())
    if os.getenv("ANSWER_PREVIEW"):
        view.grab().save("answer%d.png" % theme)
    QTest.mousePress(bar, Qt.LeftButton, pos=QPoint(6, 15))
    assert bar.isSliderDown(), (bar.width(),bar.height())
    desk.app.sendEvent(bar, QMouseEvent(QEvent.MouseMove, QPoint(6,bar.height()-5),
                                        Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
    QTest.mouseRelease(bar, Qt.LeftButton, pos=QPoint(6, bar.height()-5))
    assert bar.value()==bar.maximum(), (theme, bar.value(), bar.maximum())
    view.clear()
    desk.app.processEvents()
    assert not bar.isVisible()
    panel.close()
print("PASS five themes, visibility, scrolling, wide drag target")
