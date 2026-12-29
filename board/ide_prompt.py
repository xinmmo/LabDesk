"""LabDesk touch confirmation, launched separately from the SSH bridge."""
import getpass
import json
import math
import sys
import time

from PyQt5.QtCore import Qt, QTimer
import desk as ui


def prompt(name, source, code):
    ui.color(ui.get("theme", 0))
    d = ui.RoundDialog(None, 684, 438)
    d.setWindowFlag(Qt.WindowStaysOnTopHint)
    d.setWindowTitle("LabDesk 开发连接")
    d.move(ui.app.primaryScreen().availableGeometry().center() - d.rect().center())
    ui.label(d, "开发终端连接请求", 32, 16, 430, 52, 28, ui.fg, True)
    countdown = ui.label(d, "", 461, 20, 190, 44, 18, ui.sub)
    countdown.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    for y, title, value in [(78, "电脑", name), (122, "来源", source)]:
        ui.label(d, title, 33, y, 78, 40, 20, ui.sub)
        field = ui.label(d, value, 116, y, 534, 40, 21, ui.fg, True)
        field.setWordWrap(False)
        field.setText(field.fontMetrics().elidedText(value, Qt.ElideMiddle, field.width()))
        field.setToolTip(value)
    ui.box(d, 30, 177, 624, 89)
    ui.label(d, "连接核对码", 54, 190, 170, 62, 21, ui.sub)
    digits = ui.label(d, code, 244, 183, 383, 75, 40, ui.a, True)
    digits.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    digits.setStyleSheet(digits.styleSheet() + ";letter-spacing:5px")
    ui.label(d, f"允许后，对方可使用 {getpass.getuser()} 账户读写文件、运行代码。", 32, 275, 626, 34, 19)
    ui.label(d, "请确认连接由你发起，且两端核对码一致。", 32, 309, 626, 32, 18, ui.sub)
    deadline = time.monotonic() + 60

    def update():
        left = math.ceil(deadline - time.monotonic())
        if left <= 0:
            d.reject()
        else:
            countdown.setText(f"{left} 秒后自动拒绝")

    deny = ui.btn(d, "拒绝", 30, 355, 220, 58, d.reject)
    allow = ui.btn(d, "允许本次", 268, 355, 386, 58,
                   lambda: d.accept() if time.monotonic() < deadline else d.reject(), 1)
    for button in (deny, allow):
        button.setAutoDefault(False)
        button.setDefault(False)
    timer = QTimer(d)
    timer.timeout.connect(update)
    timer.start(250)
    update()
    return d


if __name__ == "__main__":
    dialog = prompt(*json.load(sys.stdin))
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    sys.exit(42 if dialog.exec_() == dialog.Accepted else 1)
