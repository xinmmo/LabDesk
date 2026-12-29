"""Manual GM65 workflow with a real Linux pseudo-terminal and temporary DB."""
import os, tempfile, pty, select
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(LAB_DATA=tmp,QT_QPA_PLATFORM="offscreen")
    import desk, core
    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QPushButton,QLabel
    desk.weather=lambda:None
    core.enrich=lambda pc:None
    master,slave=pty.openpty()
    path=os.ttyname(slave)
    desk.current_port=lambda:path
    desk.ports=lambda:[path]
    def tag(i,pc='C455282'):
        return ('{on:SO123,pc:'+pc+',pm:TEST,qty:10,pdi:'+str(i)+'}').encode()
    w=desk.Desk();w.show();w.screen('list')
    def tap(host,name):
        button=next(b for b in host.findChildren(QPushButton) if b.isVisible() and b.text()==name)
        button.click()
    active=desk.app.activeModalWidget
    def logs():return core.rows('select * from logs order by id')
    def run():
        d=active()
        def stage2():
            assert len(logs())==1
            tap(d,'暂停扫码')
            os.write(master,tag(8))
            QTimer.singleShot(150,stage3)
        def stage3():
            tap(d,'继续扫码')
            os.write(master,tag(2)+b'\r\n'+tag(3))
            QTimer.singleShot(450,stage4)
        def stage4():
            assert len(logs())==3
            QTimer.singleShot(80,lambda:tap(active(),'B003'))
            tap(d,'切换库位')
            os.write(master,tag(4,'C555444'))
            QTimer.singleShot(350,stage5)
        def stage5():
            assert len(logs())==4
            os.write(master,tag(4,'C555444'))
            QTimer.singleShot(300,stage6)
        def stage6():
            assert len(logs())==4
            QTimer.singleShot(80,lambda:tap(active(),'确认追加'))
            tap(d,'同码另加一袋')
            assert len(logs())==5
            assert not select.select([master],[],[],0)[0], 'host sent bytes to GM65'
            os.write(master,tag(9))
            tap(d,'结束入库')
        os.write(master,tag(1)[:12])
        QTimer.singleShot(200,lambda:os.write(master,tag(1)[12:]+b'\r\n'+tag(1)))
        QTimer.singleShot(650,stage2)
    QTimer.singleShot(100,lambda:tap(active(),'A001'))
    QTimer.singleShot(450,run)
    tap(w.tab,'连续扫码入库')
    desk.app.processEvents()
    assert [x['loc'] for x in logs()]==['A001']*3+['B003']*2
    assert logs()[0]['pid']==logs()[1]['pid']
    assert sum(x['qty'] for x in logs())==50
    assert w.loc=='B003' and len(core.listing())==123
    os.close(master);os.close(slave)
    w.close();core.db.close()
    print('PASS manual only, no host write, split, duplicates, pause, burst, change bin, confirm, end')