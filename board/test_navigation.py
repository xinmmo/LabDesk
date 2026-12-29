import os, tempfile
with tempfile.TemporaryDirectory() as root:
    os.environ.update(LAB_DATA=root, QT_QPA_PLATFORM="offscreen")
    import desk
    desk.weather=lambda:None
    w=desk.Desk()
    w.show()
    def tap(text):
        b=next(b for b in w.tab.findChildren(desk.QPushButton) if b.text().startswith(text))
        assert b.isVisible()
        b.click()
        desk.app.processEvents()
    for origin in ["home","list","status"]:
        w.screen(origin)
        tap("设置")
        assert w.page=="settings"
        before=desk.music_cover()
        tap("专辑封面")
        assert desk.music_cover()!=before and w.page=="settings"
        tap("关闭设置")
        assert w.page==origin
    w.close()
    desk.db.close()
    print("PASS home, list, status, cover switch, return")
