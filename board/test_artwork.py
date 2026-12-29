"""离线测试外观接口：PNG 校验、访问码、槽位冲突、撤销/恢复和动作图刷新。"""

import os
import tempfile
import base64
import io
import threading
import time
from pathlib import Path
from PIL import Image, ImageDraw
from art_tool import pack, ACTIONS
import requests

# 不打开正式数据库，也不访问真实串口。
with tempfile.TemporaryDirectory() as directory:
    os.environ.update(LAB_DATA=directory, QT_QPA_PLATFORM="offscreen")
    import desk
    import service
    import appearance
    from core import get, db, listing
    import testdata

    testdata.fill(db)
    desk.weather = lambda: None
    w = desk.Desk()
    w.show()
    desk.app.processEvents()

    # 在随机端口启动网页服务，测试外观 HTTP 接口。
    web = service.ThreadingHTTPServer(("127.0.0.1", 0), service.Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()

    def post(key=None, **payload):
        """用 X-Monitor 配对头发送外观请求，默认执行 list。"""
        return requests.post(
            "http://127.0.0.1:%d/desktop/art" % web.server_port,
            json=payload or {"op": "list"},
            headers={
                "X-Monitor": get("monitor") if key is None else key,
                "X-Lab": get("web"),
            },
            timeout=5,
        )

    def send(kind, revision, raw=b"", op="upload", status=200, slot=0, key=None):
        """发送一次外观操作，断言状态码并让界面处理响应。"""
        r = post(
            key=key,
            kind=kind,
            slot=slot,
            revision=revision,
            op=op,
            png=base64.b64encode(raw).decode(),
        )
        assert r.status_code == status, r.text
        w.tick()
        desk.app.processEvents()
        return r.json()

    assert len(listing()) == 121 and post().json()["pet"]["active"] == 0
    # 配对密钥错误必须返回 403。
    assert post(key="bad").status_code == 403

    def png(im):
        """把 PIL 图片编码为 PNG 字节串。"""
        b = io.BytesIO()
        im.save(b, "PNG")
        return b.getvalue()

    scene = png(Image.new("RGB", (1280, 800), "#113344"))
    # 错误配对、无效槽位和坏 PNG 都应被拒绝。
    send("theme", 0, scene, key="bad", status=403)
    send("theme", 0, scene, slot=6, status=400)
    send("theme", 0, b"bad", status=400)
    # 内置主题/宠物对所有写操作只读。
    for k in ["theme", "pet"]:
        for i in range(5):
            for op in ("upload", "reset", "undo"):
                send(k, 0, scene, op, status=400, slot=i)
            assert not appearance.read(k, i)
    spec = dict(
        version=1,
        name="海岸",
        clock="mono",
        background="background.png",
        colors=dict.fromkeys(desk.COLORS, "#113344"),
    )
    assert (
        post(
            kind="theme",
            op="create",
            profile=spec,
            png=base64.b64encode(scene).decode(),
        ).json()["created"]
        == 5
    )
    # 新建主题、应用主题，并检查修订号冲突和撤销/恢复。
    send("theme", 0, op="activate", slot=5)
    assert w.theme == 5 and get("pet", 0) == 0
    assert w.pet.back.toImage().pixelColor(12, 12).name() == "#113344"
    send("theme", 0, scene, slot=5)
    send("theme", 0, scene, status=400, slot=5)
    send("theme", 1, op="reset", slot=5)
    send("theme", 2, op="undo", slot=5)
    send("theme", 3, op="undo", status=400, slot=5)
    # 动作图必须是透明背景、含可见角色的 512×384 或 1024×768 图片。
    for raw in [
        scene,
        png(Image.new("RGBA", (512, 384))),
        png(Image.new("RGB", (512, 384))),
    ]:
        assert (
            post(
                kind="pet", op="create", name="星星", png=base64.b64encode(raw).decode()
            ).status_code
            == 400
        )
    # 生成 6×8 帧测试动作图，再通过离线工具拼成一张 PNG。
    root = Path(directory)
    for y, name in enumerate(ACTIONS):
        (root / name).mkdir()
        for x in range(8):
            im = Image.new("RGBA", (64, 64))
            ImageDraw.Draw(im).rectangle(
                (14, 14, 50, 50), fill=(20 + y * 30, x * 30, 120, 255)
            )
            im.save(root / name / ("%02d.png" % x))
    pack(root, root / "sheet.png")
    sheet = (root / "sheet.png").read_bytes()

    def create(name):
        """创建宠物并返回 HTTP 响应。"""
        return post(
            kind="pet", op="create", name=name, png=base64.b64encode(sheet).decode()
        )

    assert create("星星").json()["created"] == 5 and get("pet", 0) == 0
    assert create("星星").status_code == 400 and create("橘猫").status_code == 400
    send("pet", 0, op="activate", slot=5)
    assert w.theme == 5 and get("pet") == 5
    assert not w.pet.sheet.isNull()

    # 六行动作分别渲染一次，检查取到的像素行正确。
    for action in range(6):
        pet = w.pet
        pet.last = time.time() - (130 if action == 2 else 0)
        pet.until = 0
        pet.started = time.monotonic() - (12 if action == 1 else 0)
        if action >= 3:
            pet.speak("测试", action)
        assert (
            pet.grab().toImage().pixelColor(137, 144).red() == 20 + action * 30
        ), action

    # 上传、撤销后动作图仍有效；切回内置宠物时恢复程序绘制。
    send("pet", 0, sheet, slot=5)
    send("pet", 1, op="undo", slot=5)
    assert not w.pet.sheet.isNull()
    send("theme", 0, op="activate", slot=0)
    assert w.theme == 0 and not w.pet.sheet.isNull()
    send("pet", 0, op="activate", slot=0)
    assert w.pet.sheet.isNull()

    # 触摸界面选择自建宠物，并在重新打开后保持。
    w.screen("settings")
    from PyQt5.QtWidgets import QPushButton

    def click(host, title):
        """点击指定父控件中文字匹配的按钮。"""
        next(b for b in host.findChildren(QPushButton) if b.text() == title).click()

    desk.QTimer.singleShot(70, lambda: click(desk.app.activeModalWidget(), "星星"))
    click(w.tab, "全部宠物 ›")
    assert get("pet") == 5
    w.close()
    w = desk.Desk()
    assert w.pet.pet_id == 5 and not w.pet.sheet.isNull()
    assert len(listing()) == 121
    web.shutdown()
    web.server_close()
    w.close()
    db.close()
    print(
        "PASS PNG, access code, slot, conflict, undo/reset, "
        "6 sprite rows, live theme and pet refresh"
    )
