"""设置、鉴权、通信模式和天气刷新的离线回归测试。"""

import os
import tempfile
from unittest.mock import patch

# 必须在导入 service 之前设置 LAB_DATA，避免测试写到正式数据库。
with tempfile.TemporaryDirectory() as root:
    os.environ["LAB_DATA"] = root
    import service as s

    # 登录自启动文件也指向临时目录，测试不会改动本机真正的启动项。
    s.login_entry = s.Path(root) / "autostart/labdesk.desktop"
    s.put("monitor", "test")

    def update(via="bt", key="test", **settings):
        """模拟上位机通过指定通道上报一次设置。"""
        s.report(dict(key=key, probe=True, settings=settings), via)

    # 拦截后台线程里的天气刷新，用调用次数验证是否触发。
    with patch.object(s.pool, "submit") as weather:
        # 自启动开关应能反复切换。
        for enabled in [True, False, True]:
            update(autostart=enabled)
            assert s.preferences()["autostart"] == enabled

        # 配对密钥错误时必须拒绝设置。
        try:
            update(key="wrong", mode="lan")
        except ValueError:
            pass
        else:
            raise AssertionError("unauthenticated")

        # 非法通信模式不能保存，修改城市才触发天气刷新。
        update(mode="bad", city="上海")
        assert s.preferences()["mode"] == "auto" and not weather.called
        update(mode="lan", city="上海")
        assert s.preferences()["mode"] == "lan" and s.preferences()["city"] == "上海"

        # 局域网数据应在未连接蓝牙时被采用。
        s.report(dict(key="test", cpu=50), "lan")
        assert s.state()[0] == "lan"

        update("lan", mode="bt")
        assert s.preferences()["mode"] == "bt" and weather.call_count == 1
        update("lan", mode="auto", city="")
        assert s.preferences()["city"] == "" and weather.call_count == 2
    s.db.close()
    print("PASS settings, authentication, mode, automatic/manual weather")
