"""Markdown reader. Remote images live only for the current document."""
import http.client
import io
import ipaddress
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urljoin
from PIL import Image, ImageOps
from PyQt5.QtWidgets import QTextBrowser
from PyQt5.QtGui import QImage, QTextDocument, QPainter, QColor
from PyQt5.QtCore import QTimer, QUrl, Qt

workers=ThreadPoolExecutor(max_workers=2)
MAX_BYTES=8*1024*1024

def fetch(url):
    deadline=time.monotonic()+18
    for _ in range(4):
        parts=urlsplit(url)
        if parts.scheme not in ("http","https") or not parts.hostname or parts.username is not None:
            raise ValueError("仅支持网络图片")
        port=parts.port or (443 if parts.scheme=="https" else 80)
        addresses=socket.getaddrinfo(parts.hostname,port,type=socket.SOCK_STREAM)
        # Connect to the checked address, keeping the original TLS and Host name.
        ips=[ipaddress.ip_address(a[4][0]) for a in addresses]
        if not ips or not all(ip.is_global and not ip.is_multicast for ip in ips):
            raise ValueError("非公网地址")
        ip=min(ips,key=lambda a:a.version)
        cls=http.client.HTTPSConnection if parts.scheme=="https" else http.client.HTTPConnection
        conn=cls(parts.hostname,port,timeout=6)
        conn._create_connection=lambda address,timeout,source:socket.create_connection((str(ip),port),timeout)
        try:
            conn.request("GET",parts.path+("?" + parts.query if parts.query else "") or "/",
                         headers={"Accept":"image/*","User-Agent":"LabDesk/2"})
            with conn.getresponse() as response:
                if response.status in (301,302,303,307,308) and response.getheader("Location"):
                    url=urljoin(url,response.getheader("Location"))
                    continue
                if response.status!=200 or int(response.getheader("Content-Length","0"))>MAX_BYTES:
                    raise ValueError("图片不可用")
                raw=bytearray()
                while len(raw)<=MAX_BYTES and time.monotonic()<deadline:
                    chunk=response.read1(65536)
                    if not chunk:return raw
                    raw.extend(chunk)
                raise ValueError("图片过大或超时")
        finally:
            conn.close()
    raise ValueError("重定向次数过多")

def decode(url):
    with Image.open(io.BytesIO(fetch(url)),formats=["JPEG","PNG","GIF","WEBP","BMP"]) as im:
        if im.width*im.height>20000000:
            raise ValueError("图像尺寸过大")
        im.thumbnail((1010,900))
        im=ImageOps.exif_transpose(im).convert("RGBA")
        return QImage(im.tobytes(),im.width,im.height,im.width*4,QImage.Format_RGBA8888).copy()

def marker(message):
    image=QImage(290,46,QImage.Format_RGB32)
    image.fill(QColor("#edf3fa"))
    painter=QPainter(image)
    painter.setPen(QColor("#476182"))
    painter.drawText(image.rect(),Qt.AlignCenter,message)
    painter.end()
    return image

class MarkdownView(QTextBrowser):
    def __init__(self,parent):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.pending={}
        self.total=0
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.waiting=marker("正在加载网络图片…")
        self.failed=marker("图片不可用")
        parent.finished.connect(self.stop)

    def stop(self):
        self.timer.stop()
        for future in self.pending.values():
            future.cancel()
        self.pending.clear()

    def loadResource(self,kind,url):
        if kind!=QTextDocument.ImageResource:return None
        if url.scheme() not in ("http","https") or self.total>=48*1024*1024:
            return self.failed
        key=bytes(url.toEncoded()).decode("ascii")
        if key not in self.pending:
            if len(self.pending)>=64:return self.failed
            self.pending[key]=workers.submit(decode,key)
            self.timer.start(120)
        return self.waiting

    def poll(self):
        doc=self.document()
        changed=False
        for key,job in list(self.pending.items()):
            if not job.done():continue
            del self.pending[key]
            try:
                image=job.result()
                self.total+=image.sizeInBytes()
                if self.total>48*1024*1024:image=self.failed
            except Exception:
                image=self.failed
            doc.addResource(QTextDocument.ImageResource,QUrl(key),image)
            changed=True
        if changed:
            doc.markContentsDirty(0,doc.characterCount())
            self.viewport().update()
        if not self.pending:self.timer.stop()

    def show_markdown(self,text):
        doc=self.document()
        doc.setDocumentMargin(18)
        flags=QTextDocument.MarkdownFeatures(QTextDocument.MarkdownDialectGitHub | QTextDocument.MarkdownNoHTML)
        doc.setMarkdown(text,flags)
