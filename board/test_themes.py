"""离线测试自建主题：新建、校验、触摸选择、上传、恢复和重新载入。"""

import os
import tempfile
import base64
import io
from PIL import Image

# 使用临时数据库，避免影响正式主题数据。
with tempfile.TemporaryDirectory() as folder:
    os.environ.update(LAB_DATA=folder, QT_QPA_PLATFORM="offscreen")
    import desk
    import appearance
    from core import db, get, listing, ROOT
    import testdata

    testdata.fill(db)
    from theme_profile import COLORS
    from PyQt5.QtWidgets import QPushButton
    from PyQt5.QtCore import QTimer

    desk.weather = lambda: None
    w = desk.Desk()
    w.show()
    w.screen("settings")

    # 一份合法的自定义主题配置。
    spec = dict(
        name="海盐",
        version=1,
        clock="mono",
        background="background.png",
        colors=dict(
            zip(
                COLORS,
                [
                    "#012345",
                    "#FFFFFF",
                    "#F0F0F0",
                    "#88BBFF",
                    "#112233",
                    "#182738",
                    "#233455",
                    "#579AFA",
                ],
            )
        ),
    )

    def image(color):
        stream = io.BytesIO()
        Image.new("RGB", (1280, 800), color).save(stream, "PNG")
        return base64.b64encode(stream.getvalue()).decode()

    create = dict(kind="theme", op="create", profile=spec, png=image("#103050"))

    def bad(**changes):
        """传入非法配置时必须抛 ValueError。"""
        try:
            appearance.change(dict(create, **changes))
        except ValueError:
            return
        raise AssertionError("invalid theme accepted")

    # 重名、非法时钟、缺少颜色、坏 PNG 和重复创建都应被拒绝。
    bad(profile=dict(spec, name="深色科技"))
    bad(profile=dict(spec, clock="bad"))
    bad(profile=dict(spec, colors={}))
    bad(png="AA==")
    r = appearance.change(create)
    assert r["created"] == 5 and r["theme"]["active"] == 0
    bad()
    assert len(appearance.theme_names()) == 6 and not appearance.read("theme", 0)

    def click(host, title):
        """在指定父控件中点击标题匹配的按钮。"""
        next(b for b in host.findChildren(QPushButton) if b.text() == title).click()

    # 触摸选择"海盐"后应切换配色和时钟字体。
    QTimer.singleShot(70, lambda: click(desk.app.activeModalWidget(), "海盐"))
    click(w.tab, "全部主题 ›")
    assert w.theme == 5 and get("theme") == 5 and desk.bg == "#012345"
    w.screen("home")
    desk.app.processEvents()
    assert "DejaVu Sans Mono" in w.clock.styleSheet()
    assert w.pet.back.toImage().pixelColor(15, 15).name() == "#103050"

    # 上传替换图、恢复原图，首页宠物背景应同步刷新。
    appearance.change(
        dict(kind="theme", op="upload", slot=5, png=image("#551133"), revision=0)
    )
    w.tick()
    assert w.pet.back.toImage().pixelColor(15, 15).name() == "#551133"
    appearance.change(dict(kind="theme", op="reset", slot=5, revision=1))
    w.tick()
    assert w.pet.back.toImage().pixelColor(15, 15).name() == "#103050"

    # 重新打开界面仍保持自建主题，且可以切回内置主题。
    w.close()
    w = desk.Desk()
    assert w.theme == 5 and len(listing()) == 121
    w.screen("settings")
    click(w.tab, "深色科技")
    assert get("theme") == 0
    w.close()
    db.close()
    print(
        "PASS create, invalid, duplicate, picker, colors, clock, "
        "original background, reload, back to built-in"
    )
