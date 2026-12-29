"""Run with python3 test_divider.py. Never use the live database or backlight."""
import os
import tempfile
from unittest.mock import patch
from math import isclose
import engineering as eng

def run():
    import desk as u
    import smart
    import assistant
    u.weather=lambda:None
    w=u.Desk()
    w.show()
    def button(name,parent=None):
        return next(b for b in (parent or w.tab).findChildren(u.QPushButton) if b.text().strip().startswith(name))
    assert button("每日简报").isVisible()
    assert not button("工作台").icon().isNull()
    button("工作台").click()
    button("电阻分压").click()
    button("按阻值算电压").click()
    assert button("查找 R1").isVisible()
    with patch.object(u,"keyboard",return_value="12"):
        button("5").click()
    with patch.object(u,"choose",return_value="MΩ"):
        button("kΩ").click()
    button("按电压选阻").click()
    assert w.inputs["电阻分压"]==["5","3.3"]
    button("按阻值算电压").click()
    assert w.resistors[:3]==["12","10","MΩ"]
    button("查找 R1").click()
    assert w.term=="电阻 10MΩ"
    w.screen("daily")
    with patch.object(u,"keyboard",return_value="测试任务"):
        button("任务").click()
    assert u.get("currentTask")=="测试任务"
    w.screen("settings")
    assert button("宠物成长").isVisible()
    results=[]
    def check():
        d=u.app.activeModalWidget()
        try:
            d.findChild(u.QSlider).setValue(80)
            results.append(u.get("brightness"))
            button("自动调光",d).click()
            results.append(u.get("autoDim"))
            button("5 分钟",d).click()
            results.append(u.get("timeout"))
        finally:
            d.accept()
    u.QTimer.singleShot(100,check)
    button("显示与休眠").click()
    assert results==[80,True,300],results
    assert smart.display_level("休息",False)==65
    assert smart.display_level("工作",True)==20
    u.put("autoDim",False)
    assert all(smart.display_level(s,n)==80 for s in smart.SCENES for n in (False,True))
    w.smart.last-=400
    w.tick()
    assert w.smart.off.isVisible() and w.smart.level==3
    w.smart.wake()
    assert w.smart.level==80
    assistant.execute(assistant.plan("亮度调低一点",[]))
    assert u.get("brightness")==70
    w.close()

if __name__=="__main__":
    for top,bottom,v in [(10,20,10/3),(20,10,5/3),(10,10,2.5)]:
        assert isclose(eng.divider_output([5,top,"kΩ",bottom*1000,"Ω"])[0],v)
    for bad in ("","0","-1","inf","nan"):
        try:eng.divider_output([5,bad,"MΩ",10,"Ω"])
        except ValueError:continue
        raise AssertionError(bad)
    with tempfile.TemporaryDirectory() as root:
        os.environ.update(LAB_DATA=root,QT_QPA_PLATFORM="offscreen")
        run()
    print("PASS divider, navigation, task, display settings, dimming, wake and voice")
