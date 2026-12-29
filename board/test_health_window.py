"""只操作临时数据库，模拟本地时钟跨越夜间窗口。"""
import datetime as dt
import os
import tempfile

def at(day,hour,minute=0):
    return int(dt.datetime(2026,12,day,hour,minute).timestamp())

with tempfile.TemporaryDirectory() as tmp:
    os.environ['LAB_DATA']=tmp
    import daily as d
    from core import db
    cfg=dict(d.DEFAULT,quiet=True,quietStart=23,quietEnd=10,water=70,move=60)
    def profile(now,**changes):
        return d.change(dict(op='profile',name='测试',cfg=dict(cfg,**changes)),now)

    s=profile(at(27,22,50))
    s['pending']=['喝水','起身活动']
    d.notify(s,'记得喝水',at(27,22,55),'water')
    d.notify(s,'专注完成 · 记得起身活动',at(27,22,56),'move')
    d.notify(s,'日程：喝水',at(28,1))
    d.commit(s)
    d.change(dict(op='later',id=s['notices'][0]['id']),at(27,22,55))
    s=d.tick(at(27,23))
    assert not s['pending'] and s['healthPaused']
    assert [n['text'] for n in s['notices']]==['专注完成','日程：喝水']
    assert all('cue' not in n for n in s['notices'])
    assert d.tick(at(28,0))['rev']==s['rev']
    s=profile(at(28,1),water=71)
    assert s['water']==at(28,11,11)
    profile(at(28,2))
    d.change(dict(op='start',minutes=1),at(28,3))
    assert d.tick(at(28,3,1))['timer']['phase']=='short'
    s=d.tick(at(28,9,59))
    assert not any(n.get('cue') for n in s['notices'])
    s=d.tick(at(28,10))
    assert not s['healthPaused'] and s['move']==at(28,11) and s['water']==at(28,11,10)
    assert not any(n.get('cue') for n in d.tick(at(28,11)-1)['notices'])
    assert d.tick(at(28,11))['notices'][-1]['cue']=='move'
    assert d.tick(at(28,11,10))['notices'][-1]['cue']=='water'
    # 跨夜停机后，不能补发前一天的消息。
    s=d.tick(at(29,10,5))
    assert not any(n.get('cue') for n in s['notices']) and s['move']==at(29,11)
    s=profile(at(29,12),quietStart=12,quietEnd=14)
    assert s['healthPaused'] and s['move']==at(29,15)
    s=profile(at(29,13),quiet=False)
    assert not s.get('healthPaused') and s['move']==at(29,14)
    assert d.tick(at(29,14))['notices'][-1]['cue']=='move'
    db.close()
    print('PASS quiet boundaries, snooze, focus, schedule, restart, custom hours and disabled quiet')
