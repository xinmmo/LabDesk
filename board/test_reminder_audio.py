"""在临时数据库验证生活提醒，不播放声音。"""
import os, tempfile, time, wave
from pathlib import Path
tmp = tempfile.TemporaryDirectory()
os.environ.update(LAB_DATA=tmp.name,QT_QPA_PLATFORM='offscreen')
import daily as d, desk
from dashboard import reminder_audio
now = int(time.mktime((2026,12,28,12,0,0,0,0,-1)))
for kind in ('water','move','both'):
    s=d.load()
    s.update(water=now if kind!='move' else now+200,move=now if kind!='water' else now+200,
             notices=[],timer={},pending=[])
    d.commit(s)
    d.change(dict(op='start',minutes=1),now)
    assert not d.tick(now)['notices']
    s=d.tick(now+60)
    assert len(s['notices'])==1
    n=s['notices'][0]
    assert n['cue']==kind
    c=s['cfg']
    cmd=reminder_audio(n,c,12)
    assert Path(cmd[-1]).name==kind+'.wav'
    with wave.open(cmd[-1]) as wav:
        assert wav.getnchannels()==1 and 1<wav.getnframes()/wav.getframerate()<10
    assert not reminder_audio(n,c,23)
    assert not reminder_audio(n,dict(c,volume=0),12)
    d.change(dict(op='later',id=n['id']),now+60)
    assert d.load()['notices'][0]['cue']==kind
assert reminder_audio({'text':'日程：喝水'},c,12)[-1].endswith('message.oga')
from unittest.mock import patch
from types import SimpleNamespace
from dashboard import Dashboard
screen=SimpleNamespace(sounded=set())
state=dict(cfg=dict(c,quiet=False),notices=[
    dict(id='old',at=now-250),dict(id='new',at=now,cue='move')])
with patch.dict(os.environ,LAB_DATA=''),patch('dashboard.subprocess.Popen') as play:
    play.return_value.poll.return_value=0
    Dashboard.sound_due(screen,state,now)
    Dashboard.sound_due(screen,state,now+1)
    assert play.call_count==1 and play.call_args.args[0][-1].endswith('move.wav')
print('PASS water, move, combined, focus, quiet, volume, snooze, ordinary notification')

