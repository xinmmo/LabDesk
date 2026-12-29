import os, tempfile, hashlib, base64
from pathlib import Path
import unittest
from unittest.mock import patch
from engineering import calculate, TOOLS

class PhaseTwo(unittest.TestCase):
    def test_tools(self):
        for name,spec in TOOLS.items():
            self.assertTrue(calculate(name,[v for k,v in spec])[0])
        self.assertEqual(calculate("贴片阻容",["电容","472"])[0],"4.7nF")
        self.assertEqual(calculate("电阻色环",["棕","黑","无","橙","金"])[0],"10kΩ   ±5%")
        self.assertEqual(calculate("LED 限流",["5","2","20"])[1],["电阻 150Ω"])
        self.assertIn("65",calculate("进制转换",["HEX","41"])[0])
        with self.assertRaises(ValueError):calculate("电阻分压",["3","5"])

    def test_resume(self):
        import parcel
        with tempfile.TemporaryDirectory() as d,patch.object(parcel,"ROOT",Path(d)):
            data=b"LabDesk"*10000
            msg=dict(name="资料.txt",sha=hashlib.sha256(data).hexdigest(),size=len(data))
            def send(at,n):
                return parcel.receive(dict(msg,at=at,data=base64.b64encode(data[at:at+n]).decode()))
            self.assertEqual(send(0,4096)["offset"],4096)
            self.assertEqual(send(0,4096)["offset"],4096)
            self.assertEqual(parcel.receive(msg)["offset"],4096)
            self.assertTrue(send(4096,len(data))["done"])
            self.assertTrue(parcel.receive(msg)["done"])
            self.assertEqual((Path(d)/msg["name"]).read_bytes(),data)
            for name in ["../file.txt","a.py","/a.md"]:
                self.assertIn("error",parcel.receive(dict(msg,name=name)))
            msg["sha"]="0"*64
            self.assertIn("error",send(0,len(data)))
            msg["name"]="bad.txt"
            self.assertIn("error",send(0,len(data)))
            self.assertFalse((Path(d)/"bad.txt").exists())

    def test_workbench(self):
        if not os.environ.get("LAB_DATA"):self.skipTest("requires isolated LAB_DATA")
        import desk as u, assistant, smart
        with patch.object(u,"weather",lambda:None):
            w=u.Desk()
            w.show()
            w.screen("bench")
            for k in TOOLS:
                w.tool=k
                w.screen("bench")
            for w.section in [1,2]:
                w.screen("bench")
                u.app.processEvents()
            self.assertIn("分钟",assistant.plan("今天专注了多久",[])["answer"])
            self.assertEqual(assistant.plan("打开设备状态页面",[])["page"],"status")
            self.assertIn("confirm",assistant.plan("把屏幕亮度调低一点",[]))
            for scene in smart.SCENES:
                u.put("scene",scene)
                w.tick()
                u.app.processEvents()
            w.screen("home")
            w.smart.last-=700
            w.tick()
            self.assertFalse(w.smart.off.isVisible())
            u.put("timeout",600)
            w.smart.last-=700
            w.tick()
            self.assertTrue(w.smart.off.isVisible())
            self.assertGreater(w.smart.level,0)
            u.put("timeout",0)
            w.tick()
            self.assertFalse(w.smart.off.isVisible())
            w.close()

if __name__=="__main__":
    unittest.main()
