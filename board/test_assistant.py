"""Run with isolated DB, synthetic API response and independent pairing secret."""
import tempfile,os,json,base64,zlib,time,datetime as dt
tmp=tempfile.TemporaryDirectory()
os.environ.update(LAB_DATA=tmp.name,QT_QPA_PLATFORM='offscreen')
import daily as d, assistant as ai,service as svc
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
key=os.urandom(32)
(d.DATA/'daily.key').write_bytes(key)
aes=AESGCM(key)
def send(cmd,chunk=0,target=0):
    data=dict(cmd=cmd,month='2026-12',known=-1,chunk=chunk,target=target)
    iv=os.urandom(12)
    raw=base64.b64encode(iv+aes.encrypt(iv,json.dumps(data).encode(),b'LabDesk/request')).decode()
    assert not d.exchange(raw[:-6]+'AAAAAA')
    for via in ['bt','lan']:
        p=dict(key=svc.get('monitor'),daily=raw,cpu=3)
        svc.report(p,via)
        out=svc.response_for(p,via)
        assert 'daily' in out
        payload=base64.b64decode(out['daily'])
        x=json.loads(aes.decrypt(payload[:12],payload[12:],iv))
        if via=='bt':first=x
        if cmd and via=='lan':assert x['error']
    return first
cmd=dict(op='secret',value='temporary-test-only',rev=d.load()['rev'])
assert not send(cmd)['error']
assert (d.DATA/'deepseek.key').read_text()==cmd['value']
def intent(op,**kw):
    ai.chat=lambda *a:json.dumps(dict(op=op,**kw))
    return ai.plan('测试',[])
assert '已添加' in ai.execute(intent('save',title='焊接',date='2030-06-09',time='15:00',kind='日程'))
result=intent('delete',date='2030-06-09',title='焊接')
assert result['confirm'] and d.load()['events']
ai.execute(result)
assert not d.load()['events']
assert '45' in ai.execute(intent('start',minutes=45))
assert d.load()['timer']['total']==2700
r=intent('setting',field='water',value=50)
assert r['confirm'] and d.load()['cfg']['water']==45
ai.execute(r);assert d.load()['cfg']['water']==50
svc.weather_forecast=lambda days:[{'date':'2030-06-09','min':1,'max':2,'sky':'晴'}]
assert '6/9' in intent('weather',days=2)['answer'] and '晴' in intent('weather',days=2)['answer']
ai.chat=lambda *a:json.dumps(dict(op='status',device='rk',metric='npu'))
assert '34.5' in ai.plan('测试',[{'npu':12.0},{'npu':34.5}])['answer']
today=dt.date.today();tomorrow=today+dt.timedelta(days=1)
fake_forecast=[
    dict(date=today.isoformat(),min=-1,max=9,sky='晴',night_sky='晴',rain=False,wind=''),
    dict(date=tomorrow.isoformat(),min=0,max=10,sky='雨',night_sky='雨',rain=True,wind='东风 微风'),
]
fake_weather=dict(city='测试城',province='',temp=5,sky='晴',source='nmc',forecast=fake_forecast,
                  air={'aqi':35,'text':'优'},humidity=40,wind={'direct':'北风','power':'微风'})
svc.weather_for=lambda city=None:fake_weather
svc.find_weather_place=lambda text:''
assert '测试城' in ai.plan('今天天气怎么样',[])['answer']
assert '有降水' in ai.plan('明天会下雨吗',[])['answer']
assert '偏冷' in ai.plan('今天冷不冷',[])['answer']
assert '建议' in ai.plan('明天穿什么',[])['answer']
assert 'AQI 35' in ai.plan('空气质量怎么样',[])['answer']
# 本地查元件：中文数字/单位、类别推断、型号和语音同音字
assert 'A001' in ai.plan('找一下十K的电阻',[])['answer']
assert 'A001' in ai.plan('找一下零六零三的十K电阻',[])['answer']
assert '100nF' in ai.plan('找一下一百纳法的电容',[])['answer']
ans=ai.plan('找一下MOS管',[])['answer']
assert 'SI2301A' in ans and 'AO3400' in ans
ans=ai.plan('找一下温湿度传感器',[])['answer']
assert 'DHT11' in ans and 'SHT30' in ans
assert 'C8T6' in ai.plan('找一下STM32F103C8T6',[])['answer']
assert 'MOS' in ai.plan('找一下三极管',[])['answer']
# 语音同音字/漏字推断：石凯≈十K，一白纳法≈一百纳法
assert 'A001' in ai.plan('找一下石凯的店组',[])['answer']
assert '100nF' in ai.plan('找一下一白纳法的电容',[])['answer']
# 识别词含糊时由 LLM 推断出标准关键词，再交给本地检索
ai.chat=lambda *a:json.dumps(dict(op='parts',terms=['10k','电阻']))
assert 'A001' in ai.plan('测试',[])['answer']
for i in range(160):d.change(dict(op='save',date='2026-12-27',time='12:30',kind='待办',title=d.uid()))
rev=d.load()['rev']
chunks=[]
while True:
    x=send({},len(chunks),rev)
    chunks.append(x['body'])
    if not x['more']:break
assert len(chunks)>1
snap=json.loads(zlib.decompress(base64.b64decode(''.join(chunks))[4:]))
assert len(snap['events'])==160 and 'temporary-test-only' not in json.dumps(snap)
voice_reply=send(dict(op='voice',asr='deepseek',localModel='light',rev=d.load()['rev']))
assert not voice_reply['error']
assert d.voice_settings()=={'asr':'deepseek','localModel':'light'}
assert d.load()['voice']['asr']=='deepseek'
print('PASS encrypted paging, tamper, replay, voice mock, confirm, profiles, recognition switch')

