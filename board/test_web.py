"""Web pairing, persistence and theme tests, always in an isolated database."""
import tempfile, os, threading, requests, time
with tempfile.TemporaryDirectory() as tmp:
    os.environ['LAB_DATA']=tmp
    import service as s
    import web_access as auth
    import testdata

    # 使用合成夹具准备 121 条档案。
    testdata.fill(s.db)
    server=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url='http://127.0.0.1:%d'%server.server_port
    client=requests.Session()
    client.trust_env=False
    def call(path,**data):
        return client.post(url+'/'+path,json=data,timeout=3)
    try:
        for name in ('favicon.ico?v=1','labdesk.png','apple-touch-icon.png'):
            icon=client.get(url+'/'+name,timeout=3)
            assert icon.ok and icon.headers['Content-Type'].startswith('image/')
            assert icon.content==(s.ROOT/name.split('?')[0]).read_bytes()
        assert call('items').status_code==403
        assert call('delete-part',id=1,count=0).status_code==403
        assert len(s.get('web'))==6
        auth.set_code('012345')
        assert call('login',code='1111',days=30).status_code==403
        assert call('login',code='012345',days=400).status_code==400
        assert call('login',code='012345',days=7).ok
        assert 'Max-Age=604800' in call('login',code='012345',days=7).headers['Set-Cookie']
        assert len(call('items').json()['items'])==121
        def add(**fields):
            return call('save',**call('prepare',**fields).json()).json()['id']
        pid=add(name='同名',loc='A001')
        other=add(name='同名',loc='B002')
        assert add(name='同名',loc='C003',id=pid)==pid
        assert call('delete-part',id=pid,count=1).status_code==400
        assert len(s.detail(pid)['history'])==2
        assert call('delete-part',id=pid,count=2).ok
        assert not s.rows('select * from logs where pid=?',pid)
        assert call('detail',id=pid).status_code==400
        assert s.detail(other)['loc']=='B002'
        assert call('delete-part',id=other,count=1).ok
        assert add(name='新档案',loc='A001')>other
        assert call('delete-part',id=other,count=1).status_code==400
        assert call('delete-part',id=1,count=0).ok
        assert call('desktop/art',op='list').status_code==403
        for i in range(5):
            s.put('theme',i)
            assert client.get(url+'/theme').json()['colors']['text']==auth.pal[i][1]
            assert client.get(url+'/scene.png').content==(s.ROOT/('scene%d.png'%i)).read_bytes()
        auth.set_code('1234')
        assert call('items').status_code==403
        assert call('login',code='1234').ok
        with s.db:s.db.execute('update browser_sessions set expires=?',(time.time()-1,))
        assert call('items').status_code==403
        assert call('login',code='1234').ok
        assert call('logout').ok and call('items').status_code==403
        print('PASS auth, expiry, logout, change code, 5 themes, inventory, desktop isolation')
    finally:
        server.shutdown()
        server.server_close()
        s.db.close()
