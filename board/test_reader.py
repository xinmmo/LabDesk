import os, tempfile, io
from unittest.mock import patch
from types import SimpleNamespace

def run():
    import desk as u
    from PyQt5.QtTest import QTest
    import markdown_view as md
    import smart
    import bench
    from PIL import Image
    from pathlib import Path
    u.weather=lambda:None
    w=u.Desk()
    w.show()
    p=w.pet
    p.timer.stop()
    p.cold=True
    p.rain=False
    p.mood=""
    p.sheet=u.QPixmap()
    def scarf(t):
        p.t=t
        image=p.grab().toImage()
        red=u.QColor("#fc7657")
        return next((x,y) for y in range(120,210) for x in range(image.width()) if image.pixelColor(x,y)==red)
    a,b=scarf(0),scarf(9)
    assert (b[0]-a[0],b[1]-a[1])==(28,-4),(a,b)
    p.sheet=u.QPixmap(128,96)
    p.sheet.fill(u.Qt.transparent)
    with patch("desk.time.monotonic",return_value=p.started+12):a=scarf(0)
    with patch("desk.time.monotonic",return_value=p.started+15):b=scarf(0)
    assert b[0]>a[0]+20,(a,b)
    d=u.dialog(w,"Markdown")
    view=md.MarkdownView(d)
    view.setGeometry(30,90,900,550)
    d.show()
    buf=io.BytesIO()
    Image.new("RGB",(500,300),"#4c8ffa").save(buf,"PNG")
    uri="https://example.invalid/test.png"
    before=set(Path(os.environ["LAB_DATA"]).iterdir())
    def stub(url):
        if url!=uri:raise OSError("offline")
        return buf.getvalue()
    with patch.object(md,"fetch",side_effect=stub) as fetch:
        view.show_markdown("# LabDesk\n\n**重点**\n\n- GPIO\n\n![LED]("+uri+")\n\n![bad](https://example.invalid/missing.png)\n\n![local](file:///etc/passwd)")
        view.grab()
        QTest.qWait(600)
        assert "LabDesk" in view.toPlainText() and "**" not in view.toPlainText()
        assert view.document().firstBlock().blockFormat().headingLevel()==1
        assert not view.pending
        img=view.document().resource(u.QTextDocument.ImageResource,u.QUrl(uri))
        assert img.width()==500,(img.width(),fetch.call_args_list)
        assert view.document().resource(u.QTextDocument.ImageResource,u.QUrl("https://example.invalid/missing.png")).width()==290
        assert all(x.args[0].startswith("https:") for x in fetch.call_args_list)
        assert set(Path(os.environ["LAB_DATA"]).iterdir())==before
    d.accept()
    for url in ("file:///etc/passwd","http://127.0.0.1"):
        try:md.fetch(url)
        except ValueError:continue
        raise AssertionError(url)
    for suffix in [".md",".markdown",".txt"]:
        path=Path(os.environ["LAB_DATA"])/("sample"+suffix)
        path.write_text("# 中文标题\n\n|a|b|\n|-|-|\n|1|2|")
        u.QTimer.singleShot(150,lambda:u.app.activeModalWidget().accept())
        bench.reader(w,path,[path])
    w.close()
    print("PASS moving scarf, mirrored sprite, Markdown, memory image, offline, local block and TXT")

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(LAB_DATA=tmp,QT_QPA_PLATFORM="offscreen")
        run()
