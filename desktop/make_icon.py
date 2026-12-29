"""用原有 LabDesk 波形绘制网页和 Windows 图标。仅重新生成资源时需要 PyQt5。"""
from pathlib import Path
from struct import pack
from PyQt5.QtCore import Qt, QBuffer, QIODevice, QPointF, QRectF
from PyQt5.QtGui import QImage, QPainter, QPen, QPolygonF, QLinearGradient, QColor

root = Path(__file__).resolve().parents[1] / 'Board'


def render(size, square=False):
    image = QImage(size * 4, size * 4, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 16, size / 16)
    blue = QLinearGradient(12, 0, 48, 64)
    blue.setColorAt(0, QColor('#219DFF'))
    blue.setColorAt(1, QColor('#005BEA'))
    p.setBrush(blue)
    p.setPen(Qt.NoPen)
    radius = 0 if square else 15
    p.drawRoundedRect(QRectF(0, 0, 64, 64), radius, radius)
    p.setPen(QPen(Qt.white, 7 if size <= 24 else 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline(QPolygonF([QPointF(x,y) for x,y in
                    [(9,33),(20,33),(27,15),(37,49),(45,28),(55,28)]]))
    p.end()
    return image.scaled(size, size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


sizes = (16, 20, 24, 32, 40, 48, 64, 128, 256)
directory = pack('<HHH', 0, 1, len(sizes))
payload = b''
for size in sizes:
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    if not render(size).save(buf, 'PNG'):
        raise RuntimeError('PNG export failed')
    png = bytes(buf.data())
    offset = 6 + 16 * len(sizes) + len(payload)
    directory += pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
    payload += png
(root / 'favicon.ico').write_bytes(directory + payload)
# Windows 小图标使用原生 BGRA 位图和透明蒙版，256 像素使用 PNG。
directory = pack('<HHH', 0, 1, len(sizes))
payload = b''
for size in sizes:
    if size == 256:
        frame = png
    else:
        image = render(size).convertToFormat(QImage.Format_ARGB32).mirrored(False, True)
        pixels = image.constBits().asstring(image.sizeInBytes())
        stride = ((size + 31) // 32) * 4
        mask = bytearray(stride * size)
        for y in range(size):
            for x in range(size):
                if not pixels[4*(y*size+x)+3]:
                    mask[y*stride+x//8] |= 128 >> (x%8)
        frame = pack('<IiiHHIIiiII',40,size,size*2,1,32,0,len(pixels),0,0,0,0) + pixels + mask
    directory += pack('<BBBBHHII',size%256,size%256,0,0,1,32,len(frame),6+16*len(sizes)+len(payload))
    payload += frame
Path(__file__).with_name('labdesk.ico').write_bytes(directory + payload)
if not render(180, True).save(str(root / 'apple-touch-icon.png')) or not render(192).save(str(root / 'labdesk.png')):
    raise RuntimeError('Web icon export failed')
