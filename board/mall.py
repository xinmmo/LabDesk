"""国内立创商城公开搜索、商品页和本地素材。仅接受校验过的商品编号。"""
import json
import re
import subprocess
import tempfile
from urllib.parse import urlsplit, urljoin

import requests

SEARCH = 'https://so.szlcsc.com/global.html?k='
ITEM = 'https://item.szlcsc.com/'
SOURCE = 'szlcsc.com'


class NeedsLogin(ValueError):
    pass


def item_number(link):
    if not isinstance(link, str):
        raise ValueError('请粘贴国内立创商城商品链接')
    match = re.fullmatch(r'https://item\.szlcsc\.com/([0-9]{1,14})\.html(?:[?#].*)?',link.strip())
    if not match:
        raise ValueError('请从立创商城复制 https://item.szlcsc.com/数字.html 形式的商品链接')
    return match[1]


def page(text):
    script = re.search(r'<script\b[^>]*\bid="__NEXT_DATA__"[^>]*>(.*?)</script>', text, re.S)
    if not script:
        raise ValueError("商城未返回商品数据")
    return json.loads(script[1])['props']['pageProps']


def search(pc):
    if not re.fullmatch(r'C[0-9]{2,15}', pc):
        raise ValueError('编号无效')
    # 使用系统 HTTPS 客户端，不跟随跳转，也不加载用户的 curl 配置。
    response = subprocess.run(['curl','-q','-sS','--proto','=https','--max-time','12',
        '--max-filesize','5000000','-w','\n%{redirect_url}\n%{http_code}', SEARCH+pc],
        capture_output=True, timeout=15, check=True).stdout
    content, redirect, code = response.rsplit(b'\n',2)
    if code in (b'401',b'403',b'405') or redirect.startswith(b'https://passport.jlc.com/login'):
        raise NeedsLogin('公开查询受限')
    if code != b'200':
        raise ValueError('商城搜索暂不可用')
    data = page(content.decode())['soData']['searchResult']
    for row in (data or {}).get('productRecordList') or []:
        product = row.get('productVO') or {}
        number = str(product.get('productId'))
        if product.get('productCode') == pc and re.fullmatch('[0-9]{1,14}',number):
            return number, product, bool(row.get('isMro') or row.get('mroProductTypeCode'))
    raise ValueError('未找到相同立创编号')


def domestic(url):
    if not isinstance(url,str) or not url.startswith('https://'):
        return False
    return bool(re.fullmatch(r'(?:[A-Za-z0-9-]+\.)*szlcsc\.com',urlsplit(url).netloc))


def get_bytes(url, limit):
    if not domestic(url):
        raise ValueError('非国内商城地址')
    with requests.get(url, stream=True, timeout=(5,12), allow_redirects=False) as r:
        if r.status_code != 200:
            raise ValueError('商城资源暂不可用')
        data = bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            if len(data)>limit:
                raise ValueError('文件过大')
        return data


def product(pc, number, record=None, mro=False):
    if not re.fullmatch('[0-9]{1,14}',number):
        raise ValueError('商品页编号无效')
    url = ITEM + ('mro/' if mro else '') + number + '.html'
    web = {'productRecord':record} if mro else page(get_bytes(url,5000000).decode())['webData']
    p = web['productRecord']
    if p.get('productCode') != pc:
        raise ValueError('商品页编号不符')
    brand = p.get('productGradePlateName') or ''
    name = p.get('productName') or ''
    model = p.get('productModel') or ''
    if not (name or model):
        raise ValueError('缺少商品名称')
    pkg = p.get('encapsulationModel') or ''
    if pkg == '-':
        pkg = ''
    params = [str(a['parameterName'])+' '+str(a['parameterValue'])
              for a in web.get('paramList') or [] if a.get('parameterName') and a.get('parameterValue')]
    pdf = (web.get('pdfFileDetailVO') or {}).get('fileUrl') or ''
    if pdf.startswith('/upload/'):
        pdf = urljoin('https://atta.szlcsc.com/',pdf)
    img = p.get('breviaryImageUrl') or ''
    return dict(source=SOURCE, number=number, product=url, mro=mro, name=model or name,
                brand=brand, title=name, pkg=pkg,
                spec=' · '.join(filter(None,[brand,name,pkg,*params])),
                pdf=pdf if domestic(pdf) else '',img=img if domestic(img) else '')


def download(url, path, kind):
    if not domestic(url):
        raise ValueError('非国内商城地址')
    limit = (80 if kind=='pdf' else 12) * 1024 * 1024
    temp = None
    try:
        with requests.get(url,stream=True,timeout=(5,20),allow_redirects=False) as r:
            if r.status_code!=200 or int(r.headers.get('Content-Length') or 0)>limit:
                raise ValueError('素材不可用或过大')
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
                temp = path.parent / out.name
                for chunk in r.iter_content(65536):
                    if out.tell()+len(chunk)>limit:
                        raise ValueError('文件过大')
                    out.write(chunk)
                out.seek(0)
                head = out.read(12)
                if kind=='pdf':
                    out.seek(max(0,out.seek(0,2)-4096))
                    ok = head.startswith(b'%PDF-') and b'%%EOF' in out.read()
                else:
                    ok = head.startswith((b'\xff\xd8\xff',b'\x89PNG\r\n\x1a\n')) or (
                        head.startswith(b'RIFF') and head[8:12]==b'WEBP')
                if not ok:
                    raise ValueError('素材格式错误')
        temp.replace(path)
    finally:
        if temp:
            temp.unlink(missing_ok=True)
