"""隔离测试，商城和授权接口均不联网。"""
import json
import os
import tempfile
from unittest.mock import patch, Mock

with tempfile.TemporaryDirectory() as tmp:
    os.environ['LAB_DATA']=tmp
    import core as c
    import mall
    import mall_auth
    pc='C455282'
    def page(data):
        return ('<script id="__NEXT_DATA__">'+json.dumps(dict(props=dict(pageProps=data)))+'</script>').encode()
    product=dict(productId='457637',productCode=pc,productName='轻触开关',productModel='TS-1089S-02526',
                 encapsulationModel='SMD',productGradePlateName='讯普',breviaryImageUrl='https://foreign.invalid/test')
    result=page(dict(soData=dict(searchResult=dict(productRecordList=[
        dict(productVO=dict(product,productCode='C999')),dict(productVO=product)]))))
    with patch('subprocess.run',return_value=Mock(stdout=result+b'\n\n200')):
        assert mall.search(pc)[0]=='457637'
    with patch('subprocess.run',return_value=Mock(stdout=b'\nhttps://passport.jlc.com/login?x\n302')):
        try:
            mall.search(pc)
            raise AssertionError()
        except mall.NeedsLogin:
            pass
    assert not mall.domestic('https://szlcsc.com.fake.invalid/a')
    assert not mall.domestic('https://alimg.szlcsc.com@fake.invalid/a')
    assert mall.item_number('https://item.szlcsc.com/457637.html?fromZone=search')=='457637'
    for url in ['https://item.szlcsc.com.fake.invalid/457637.html','http://localhost/1.html','https://item.szlcsc.com/../1.html']:
        try:
            mall.item_number(url)
            raise AssertionError()
        except ValueError:
            pass
    with patch.object(c.pool,'submit'):
        pid=c.save(c.prepare(dict(name='手填名',pkg='自定义封装',loc='B003',pc=pc,qty=10)))
    before=c.detail(pid)
    c.put('m'+pc,dict(name='旧缓存',pdf='https://foreign.invalid/old.pdf'))
    assert 'pdf' not in c.detail(pid)['meta']
    with patch.object(mall,'search',return_value=('457637',product,False)),patch.object(
            mall,'get_bytes',return_value=page(dict(webData=dict(productRecord=product)))):
        assert c.enrich(pc)['brand']=='讯普'
        assert not c.detail(pid)['meta'].get('img')
        try:
            mall.product('C111','457637')
            raise AssertionError()
        except ValueError:
            pass
    with patch.object(mall,'product',side_effect=ValueError()),patch.object(
            mall,'search',side_effect=mall.NeedsLogin()):
        assert c.enrich(pc,True)['brand']=='讯普'
        assert c.get('mall:'+pc)['auth']
    after=c.detail(pid)
    assert all(before[k]==after[k] for k in before if k!='meta')
    with patch.object(mall,'get_bytes',return_value=page(dict(webData=dict(productRecord=dict(product,productCode='C123'))))):
        try:
            c.enrich(pc,True,'123')
            raise AssertionError()
        except ValueError as e:
            assert '不符' in str(e)
        assert c.detail(pid)==after
    with patch.object(mall,'get_bytes',return_value=page(dict(webData=dict(productRecord=product)))),patch.object(mall,'search') as search:
        assert c.enrich(pc,True,'457637')['number']=='457637'
        assert c.enrich(pc,True)['number']=='457637'
        search.assert_not_called()
    assert mall_auth.match([product],pc)==('457637',None,False)
    assert mall_auth.match([product],'C888') is None
    assert mall_auth.search_args([dict(name='search_product',inputSchema=dict(
        properties=dict(keyword=dict(type='string'))))],pc)['arguments']==dict(keyword=pc)
    c.db.close()
    print('PASS domestic lookup, exact ID, authorization fallback, offline cache and inventory')
