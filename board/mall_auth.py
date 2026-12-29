"""立创商城 OAuth 和只读商品查询。由电脑授权助手通过已认证 SSH 调用。"""
import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
from urllib.parse import urlencode

import requests
from mall import NeedsLogin

AUTH = 'https://passport.jlc.com/oauth/'
MCP = 'https://agent.szlcsc.com/mcp'
LOCK = threading.Lock()


def post(url, **kw):
    r = requests.post(url, timeout=(5, 18), allow_redirects=False, **kw)
    if not 200 <= r.status_code < 300:
        raise NeedsLogin('请重新授权')
    return r


def store(path, fields, client, refresh=None):
    obj = dict(client=client, token=fields['access_token'],
               refresh=fields.get('refresh_token') or refresh,
               expiry=time.time()+int(fields.get('expires_in',3600))-60)
    tmp = path.with_suffix('.tmp')
    with open(tmp, 'w', encoding='utf8') as out:
        os.chmod(tmp,0o600)
        json.dump(obj,out)
    tmp.replace(path)
    return obj['token']


def authorize():
    from core import DATA, rows, get, put
    port = int(input())
    if not 1024 <= port <= 65535:
        raise ValueError()
    uri = 'http://127.0.0.1:%d/callback'%port
    client = post(AUTH+'register',json=dict(client_name='LabDesk',
        redirect_uris=[uri],token_endpoint_auth_method='none',
        grant_types=['authorization_code','refresh_token'],response_types=['code'],
        scope='mcp:invoke offline_access')).json()['client_id']
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    print(AUTH+'authorize?'+urlencode(dict(client_id=client,redirect_uri=uri,
        response_type='code',scope='mcp:invoke offline_access',resource=MCP,
        state=state,code_challenge=challenge,code_challenge_method='S256')),flush=True)
    reply = json.loads(input())
    if not secrets.compare_digest(reply['state'],state):
        raise ValueError()
    fields = post(AUTH+'token',data=dict(grant_type='authorization_code',code=reply['code'],
        client_id=client,code_verifier=verifier,redirect_uri=uri,resource=MCP)).json()
    store(DATA/'mall-oauth.json',fields,client)
    for item in rows("select k from kv where k like 'mall:%'"):
        if get(item['k'],{}).get('auth'):
            put(item['k'],dict(message="已授权，等待重试",next=0))
    print('OK', flush=True)


def token(data):
    with LOCK:
        path = data/'mall-oauth.json'
        if not path.exists():
            raise NeedsLogin('需要授权')
        auth = json.loads(path.read_text())
        if time.time()<auth['expiry']:
            return auth['token']
        if not auth.get('refresh'):
            raise NeedsLogin('授权已过期')
        fields = post(AUTH+'token',data=dict(grant_type='refresh_token',
            client_id=auth['client'],refresh_token=auth['refresh'],resource=MCP)).json()
        return store(path,fields,auth['client'],auth['refresh'])


def search_args(tools, pc):
    # 只允许只读商品搜索，禁止执行订单、购物车等操作。
    for tool in tools:
        name = tool['name']
        if not re.fullmatch(r'(?i)(?:lcsc_)?(?:(?:search|query|get)_?products?(?:_?(?:list|info|by_?code))?|products?_?(?:search|query))',name):
            continue
        schema = tool.get('inputSchema',{})
        for k in ('productCode','product_code','keyword','keywords','query','searchText','productCodes'):
            prop = schema.get('properties',{}).get(k)
            if prop and set(schema.get('required',[])) <= {k}:
                return dict(name=name,arguments={k:[pc] if prop.get('type')=='array' else pc})
    raise ValueError('未识别商城搜索接口')


def match(data, pc):
    if isinstance(data,dict):
        if data.get('productCode',data.get('product_code'))==pc:
            number = str(data.get('productId',data.get('product_id','')))
            if re.fullmatch('[0-9]{1,14}',number):
                return (number,None,False)
        for value in data.values():
            found = match(value,pc)
            if found:
                return found
    elif isinstance(data,list):
        for value in data:
            found = match(value,pc)
            if found:
                return found
    elif isinstance(data,str):
        if data.lstrip().startswith(('[','{')):
            try:
                return match(json.loads(data),pc)
            except ValueError:
                pass
        link = re.search(r'https://item\.szlcsc\.com/([0-9]{1,14})\.html',data)
        if link and re.search(r'\b'+pc+r'\b',data):
            return (link[1],None,False)


def lookup(pc, data):
    headers = {'Authorization':'Bearer '+token(data),'Accept':'application/json, text/event-stream'}
    def rpc(i,method,params):
        body = dict(jsonrpc='2.0',method=method,params=params)
        if i:
            body['id']=i
        with post(MCP,headers=headers,json=body,stream=True) as r:
            if r.headers.get('Mcp-Session-Id'):
                headers['Mcp-Session-Id']=r.headers['Mcp-Session-Id']
            if not i:
                return
            if 'text/event-stream' in r.headers.get('Content-Type',''):
                for line in r.iter_lines():
                    if line.startswith(b'data:'):
                        result = json.loads(line[5:])
                        if result.get('id')==i:
                            return result['result']
                raise ValueError('无查询结果')
            return r.json()['result']
    init = rpc(1,'initialize',dict(protocolVersion='2025-06-18',capabilities={},
        clientInfo=dict(name='LabDesk',version='1.0')))
    headers['MCP-Protocol-Version']=init['protocolVersion']
    rpc(None,'notifications/initialized',{})
    args=search_args(rpc(2,'tools/list',{})['tools'],pc)
    result=match(rpc(3,'tools/call',args),pc)
    if not result:
        raise ValueError('无精确商品匹配')
    return result


if __name__=='__main__':
    os.umask(0o077)
    authorize()
