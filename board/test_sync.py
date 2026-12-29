"""Offline replay and batching. Never open a production DB."""
import os, tempfile, time, json, base64, uuid
with tempfile.TemporaryDirectory() as tmp:
    os.environ['LAB_DATA']=tmp
    import daily as d, core
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    now=int(time.time())
    key=os.urandom(32)
    (d.DATA/'daily.key').write_bytes(key)
    def post(cmd):
        iv=os.urandom(12)
        req=json.dumps(dict(cmd=cmd,month='2026-01',known=-1)).encode()
        raw=base64.b64decode(d.exchange(base64.b64encode(iv+AESGCM(key).encrypt(iv,req,b'LabDesk/request'))))
        return json.loads(AESGCM(key).decrypt(raw[:12],raw[12:],iv))
    def send(**cmd):
        cmd.update(token=d.uid(),rev=-1)
        res=post(cmd)
        assert not res['error'] and res.get('applied'),res.get('error')
        assert post(cmd)['applied']==res['applied']
    for i in range(5):
        send(op='save',create=True,id=d.uid(),kind='日程',title='test'+str(i),date='2020-01-01',time='11:00')
        assert not d.tick(now)['notices']
    send(op='finish')
    s=d.load()
    assert len(s['events'])==5 and len(s['notices'])==1 and len(s['notices'][0]['details'])==5
    e=s['events'][0]
    send(op='done',id=e['id'],target=True,base=e)
    assert d.load()['events'][0]['done']
    assert post(dict(op='delete',token=d.uid(),id=e['id'],base=e))['conflict']
    send(op='delete',id=e['id'],base=d.load()['events'][0])
    send(op='voice',asr='local',localModel='auto',base=s['voice'])
    send(op='profile',name='test',cfg=s['cfg'])
    assert d.load()['name']=='test'
    assert post(dict(op='start',rev=d.load()['rev']))['error']==''
    assert post(dict(op='stop',rev=-2))['error']
    for i in range(20):
        cmd=dict(op='save',create=True,id=d.uid(),token=d.uid(),title='Reconnect '+str(i),
                 kind='待办',time='12:00',date='2025-01-01')
        post(cmd)  # Simulate a lost reply and reload from SQLite before retry.
        assert post(cmd)['applied']==d.load()['rev']
        assert sum(e['id']==cmd['id'] for e in d.load()['events'])==1
    for elapsed in range(0,8*3600+1,30):
        d.tick(now+elapsed)
    assert len(d.load()['events'])==24
    assert core.db.execute('pragma quick_check').fetchone()[0]=='ok'
    core.db.close()
print('PASS: encrypted exchange, replay, conflict, missed batch, voice/profile, legacy')
