"""离线界面/协议回归测试：用合成专辑检查封面缓存、暂停和播放控制。"""

import os
import tempfile
import shutil
import time
import base64
import io
import hashlib

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["LAB_DATA"] = tempfile.mkdtemp(prefix="ld_media_")
import desk
from desk import *
from PIL import Image

desk.weather = lambda: None
# 生成一张 140×140 JPEG 作为封面，并计算与上位机协议一致的 cid。
raw = io.BytesIO()
Image.new("RGB", (140, 140), "#d05b39").save(raw, format="JPEG")
cover = base64.b64encode(raw.getvalue()).decode()
cid = hashlib.sha256(cover.encode()).hexdigest()[:20]
packet = dict(
    cpu=17,
    key=get("monitor"),
    music=dict(
        title="测试曲目 · 触屏与蓝牙",
        artist="本地测试",
        album="演示",
        playing=True,
        cover=cover,
        cid=cid,
    ),
)
w = Desk()
w.show()
app.processEvents()
assert not w.nowplaying.isVisible()
# 五套主题下都应显示音乐卡片并正确解码封面。
for n in range(5):
    put("theme", n)
    w.theme = n
    color(n)
    w.screen("home")
    report(packet, "bt")
    w.tick()
    app.processEvents()
    assert w.nowplaying.isVisible() and not w.nowplaying.artwork.isNull()
    assert preferences()["cid"] == cid
    if n == 0:
        w.grab().save("music-test.png")
# 后续上报只带 cid 不带封面时，应复用已缓存的封面，并正确显示暂停状态。
packet["music"].pop("cover")
packet["music"]["playing"] = False
report(packet, "bt")
w.tick()
assert not w.nowplaying.artwork.isNull() and not w.nowplaying.track["playing"]
# 关闭封面显示开关：卡片保留，封面清空。
music_change("art", False)
w.tick()
assert w.nowplaying.isVisible() and w.nowplaying.artwork.isNull()
# 关闭音乐同步：卡片隐藏，但电脑状态数据仍保留。
music_change("music", False)
report(packet, "bt")
w.tick()
assert not w.nowplaying.isVisible() and state()[1]["cpu"] == 17
music_change("music", True)
music_change("art", True)
# cid 与封面不匹配时不应解码封面。
packet["music"]["cid"] = "0" * 20
report(packet, "bt")
w.tick()
assert w.nowplaying.artwork.isNull()
# 没有歌曲信息时卡片隐藏。
report(dict(cpu=9, key=get("monitor")), "bt")
w.tick()
assert not w.nowplaying.isVisible()
# 恢复有效封面，准备测试播放控制弹窗。
packet["music"]["cover"] = cover
packet["music"]["cid"] = cid
report(packet, "bt")
w.tick()


def verify_controls():
    """点击大卡片按钮，检查命令入队、上位机确认和队列清空。"""
    d = app.activeModalWidget()
    buttons = {b.text(): b for b in d.findChildren(QPushButton)}
    assert {"上一首", "下一首", "播放", "音量 −", "音量 ＋"} <= buttons.keys()
    for name, action in [("上一首", "prev"), ("下一首", "next"), ("播放", "play")]:
        buttons[name].click()
        token, cmd = control()
        assert cmd == action
        report(dict(packet, completed=token, ok=True), "bt")
        assert control() is None
    d.reject()


# 延迟打开弹窗，验证点击小卡片会弹出播放控制界面。
QTimer.singleShot(200, verify_controls)
w.nowplaying.mousePressEvent(None)
# 在设置页关闭音乐同步用于清理测试状态。
w.screen("settings")
app.processEvents()
for b in w.tab.findChildren(QPushButton):
    if b.text().startswith("QQ 音乐"):
        b.click()
        break
assert not music_enabled()
print("PASS: themes, cover caching, pause, absence, switch, settings, enlarged preview")
db.close()
shutil.rmtree(DATA)
