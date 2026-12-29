import os,tempfile,time,json,datetime as dt
tmp=tempfile.TemporaryDirectory()
os.environ.update(LAB_DATA=tmp.name,QT_QPA_PLATFORM='offscreen')
import daily as D,desk
desk.weather=lambda:None
now=int(time.time())
s=D.load()
c=dict(s['cfg'],water=2,move=3,focus=4,quiet=False)
D.change(dict(op='profile',name='测试',cfg=c),now)
D.change(dict(op='start'),now)
s=D.tick(now+181)
assert len(s['pending'])==2 and not s['notices']
s=D.tick(now+240)
assert len(s['notices'])==1 and s['stats'][D.stamp(now+240)]==[1,4]
D.change(dict(op='ack',id=s['notices'][0]['id']))
D.change(dict(op='stop'))
# 秒级时长：1 分 30 秒必须到 90 秒才结束，不能按整分钟提前触发。
c=dict(D.load()['cfg'],focus=1,focusSec=30,short=1,shortSec=0,long=1,longSec=0,
       water=2,waterSec=0,move=3,moveSec=0,snooze=1,snoozeSec=30)
D.change(dict(op='profile',name='秒级测试',cfg=c),now)
D.change(dict(op='start'),now)
assert D.load()['timer']['total']==90
D.tick(now+89);assert D.load()['timer']['phase']=='focus'
D.tick(now+90);assert D.load()['timer']['phase']=='short'
D.change(dict(op='stop'))
for n in D.load()['notices']:D.change(dict(op='ack',id=n['id']))
D.change(dict(op='save',title='示波器校准',kind='待办',date=D.stamp(now),time='12:30'))
assert D.month('2026-12')[26]
w=desk.Desk();w.show();w.dev.read({})
for p in ['daily','status','home']:
    w.screen(p);desk.app.processEvents()
    w.grab().save(p+'.png')
assert 'npu' in w.dev.samples[-1] and 'npu' in w.gauges
w.screen('daily')
for method in (w.options,w.agenda,w.edit_event):
    desk.QTimer.singleShot(80,lambda:desk.app.activeModalWidget().reject())
    method()
w.screen('home')
D.alert('专注完成 · 记得喝水、起身活动')
w.tick()
desk.app.processEvents()
w.grab().save('notice.png')
assert w.notice
w.act(op='ack',id=w.notice)
assert not w.notice
print('PASS daily')

