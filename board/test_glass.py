"""运行在隔离数据库，验证旧方案、状态迁移、进借位与实际绘制。"""
import os, tempfile, time
tmp = tempfile.TemporaryDirectory()
os.environ.update(LAB_DATA=tmp.name,QT_QPA_PLATFORM='offscreen')
import daily as d, desk
from PyQt5.QtCore import QTimer,Qt,QPoint
from PyQt5.QtTest import QTest
s=d.load()
assert s['cfg']['focus']==50
del s['deepFocusV1']
s['cfg'].update(focus=25,water=37,quiet=False)
s['profiles'][s['name']]=s['cfg'].copy()
d.start(s,'focus',100)
d.commit(s)
s=d.load()
assert len(s['profiles'])==2 and s['timer']['total']==1500
assert s['profiles']['深度专注']['focus']==25
s=d.change({'op':'stop'})
s=d.load()
assert s['cfg']['focus']==50 and s['cfg']['water']==37 and not s['cfg']['quiet']
now=int(time.time())
for pause in [600,600,1800]:
    d.change({'op':'start'},now)
    now+=3000
    assert d.tick(now)['timer']['total']==pause
    now+=pause
    assert not d.tick(now)['timer']
    now+=90
    assert not d.tick(now)['timer']
d.change(dict(op='profile',name='深度专注',cfg=s['profiles']['深度专注']))
assert d.load()['cfg']['focus']==25
desk.weather=lambda:None
w=desk.Desk()
w.screen('daily')
w.show()
desk.app.processEvents()
def pick():
    dialog=desk.app.activeModalWidget()
    v=dialog.findChild(desk.TimeWheel)
    dialog.grab().save('board-wheel.png')
    v.col=1
    v.shift(4)
    assert v.total==780
    v.shift(-4)
    assert v.total==776
    QTest.mouseClick(v,Qt.LeftButton,pos=QPoint(480,232))
    assert v.total==777
    dialog.accept()
QTimer.singleShot(120,pick)
assert desk.time_of_day(w,'日程时间','12:56')=='12:57'
v=desk.TimeWheel(w,50,0,1,180)
v.col=1
v.shift(-1)
assert divmod(v.total,60)==(49,59)
v.shift(-9999)
assert v.total==60
v.shift(99999)
assert v.total==10800
v.shift(-1)
assert v.total==10799
print('PASS glass')
