"""Touchscreen test with a temporary database and no live sessions."""
import tempfile,os
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(LAB_DATA=tmp,QT_QPA_PLATFORM='offscreen')
    import desk
    desk.weather=lambda:None
    w=desk.Desk()
    w.show()
    w.screen('settings')
    def tap(host,text):
        next(b for b in host.findChildren(desk.QPushButton) if b.text()==text).click()
    def enter():
        dialog=desk.app.activeModalWidget()
        for n in '01234':
            tap(dialog,n)
        tap(dialog,'退格')
        desk.QTimer.singleShot(80,lambda:tap(desk.app.activeModalWidget(),'确认更改'))
        tap(dialog,'确认新码')
    desk.QTimer.singleShot(100,enter)
    tap(w.tab,'修改访问码')
    assert desk.get('web')=='0123'
    w.close()
    desk.db.close()
    print('PASS touch PIN keypad, leading zero, confirm')