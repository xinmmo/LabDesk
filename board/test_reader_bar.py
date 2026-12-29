import tempfile,os
from pathlib import Path

def run(root):
    import desk as u
    import bench
    from PyQt5.QtTest import QTest
    path=Path(root)/"reader.md"
    u.color(0)
    w=u.QWidget()
    for count in (1,400):
        path.write_text("# Reader\n"+"\n\n".join("Section %d"%i for i in range(count)))
        result=[]
        def check():
            d=u.app.activeModalWidget()
            try:
                bar=d.findChild(bench.ReaderBar)
                result.append(bar.isVisible())
                if count==1:return
                opt=u.QStyleOptionSlider()
                bar.initStyleOption(opt)
                rect=bar.style().subControlRect(u.QStyle.CC_ScrollBar,opt,u.QStyle.SC_ScrollBarSlider,bar)
                result.extend([bar.width(),rect.height()])
                QTest.mousePress(bar,u.Qt.LeftButton,pos=u.QPoint(3,rect.center().y()))
                result.append(bar.isSliderDown())
                pos=u.QPoint(3,bar.height()-10)
                u.app.sendEvent(bar,u.QMouseEvent(u.QEvent.MouseMove,pos,u.Qt.NoButton,u.Qt.LeftButton,u.Qt.NoModifier))
                QTest.mouseRelease(bar,u.Qt.LeftButton,pos=pos)
                result.append(bar.value()==bar.maximum())
            finally:
                d.accept()
        u.QTimer.singleShot(160,check)
        bench.reader(w,path,[path])
        print(count,result)
        assert result==([False] if count==1 else [True,36,56,True,True])

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as root:
        os.environ.update(LAB_DATA=root,QT_QPA_PLATFORM="offscreen")
        run(root)
