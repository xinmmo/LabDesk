"""触摸界面主流程的离屏回归测试：主题、列表、入库和通信路由。"""

import tempfile
import os
import sys

# 用临时数据库和离屏 Qt 平台，测试不触碰正式数据也不弹真实窗口。
os.environ["LAB_DATA"] = tempfile.mkdtemp(prefix="labdesk-test-")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from desk import *
import desk
from PyQt5.QtTest import QTest

# 使用合成夹具准备 121 条档案和 14 个库位。
import core
import testdata

testdata.fill(core.db)
assert len(listing()) == 121 and len(set(i["loc"] for i in listing())) == 14
assert all(i in PACK for i in ("0603", "0402", "0805", "开发板"))

# 禁止测试访问网络和立创商品页。
core.enrich = lambda pc: {}
desk.weather = lambda: None


def act(s):
    """点击当前弹窗中文字为 s 的按钮，找不到就退出测试。"""
    w = app.activeModalWidget() or a
    b = next(
        (b for b in w.findChildren(QPushButton) if b.isVisible() and b.text() == s),
        None,
    )
    if not b:
        print(
            "Missing",
            s,
            [b.text() for b in w.findChildren(QPushButton) if b.isVisible()],
        )
        os._exit(2)
    QTest.mouseClick(b, Qt.LeftButton)


def later(s, fn):
    QTimer.singleShot(s, fn)


# 依次切换五套内置主题，确认每套都能完整渲染 1280×800 首页。
a = Desk()
a.show()
app.processEvents()
for n in range(5):
    a.theme = n
    put("theme", n)
    color(n)
    a.screen("home")
    app.processEvents()
    assert a.grab().size() == QSize(1280, 800)
a.theme = 0
color(0)
for p in ["status", "settings", "list"]:
    a.screen(p)
    app.processEvents()
a.grab().save("test_list.png")


def first():
    """通过弹窗自动完成一次带封装和库位的入库。"""
    w = app.activeModalWidget()
    w.grab().save("test_form.png")
    later(80, lambda: act("开发板"))
    act("点选或手动输入")
    later(80, lambda: act("C003"))
    act("点选或手动输入")
    act("确认入库")


later(120, first)
a.form(prepare(dict(name="TEST BOARD")))
assert listing()[0]["pkg"] == "开发板" and listing()[0]["loc"] == "C003"
# 验证软键盘手动输入封装名。
later(80, lambda: act("手动输入"))


def enter():
    act("S")
    act("1")
    act("完成")


later(200, enter)
assert choose(a, "封装", PACK, True) == "S1"

# 验证立创标签解析、同 nonce 幂等、已登记标签需确认后追加历史。
x = prepare(
    dict(raw="{on:SO123,pc:C455282,pm:TS-1089S-02526,qty:10,mc:,cc:1,pdi:8,hp:null}")
)
x["loc"] = "B003"
pid = save(x)
assert save(x) == pid
y = prepare({"raw": x["tag"]})
assert y["id"] == pid and y["loc"] == "B003"
try:
    save(y)
    raise AssertionError()
except ValueError:
    pass
y["confirmed"] = y["prior"][0]["id"]
save(y)
assert len(detail(pid)["history"]) == 2
def remove_dialog():
    later(80, lambda: act("取消"))
    act("删除元器件")
    assert len(detail(pid)["history"]) == 2
    later(80, lambda: act("确认删除"))
    act("删除元器件")

later(100, remove_dialog)
a.detail_ui(pid)
assert not prepare({"raw": x["tag"]})["prior"]
assert not any(item["id"] == pid for item in a.found)

# 三种通信模式下的数据来源选择。
for mode in ["auto", "lan", "bt"]:
    put("mode", mode)
    pcdata.clear()
    for via in ["lan", "bt"]:
        report(dict(key=get("monitor"), cpu=9), via)
    assert state()[0] == ("lan" if mode == "lan" else "bt")
print("PASS: five themes, 121 rows, manual, preset, keyboard, repeat, history, routes")
db.close()
shutil.rmtree(DATA)
