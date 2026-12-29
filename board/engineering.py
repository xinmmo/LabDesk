"""Offline calculators. Resistance in ohms, capacitance in pF."""
import math
import re

COLORS = list("黑棕红橙黄绿蓝紫灰白金银")
TOL = {"棕":1, "红":2, "绿":.5, "蓝":.25, "紫":.1, "灰":.05, "金":5, "银":10}
E24 = [n * 10**p for p in range(-1, 6) for n in
       (10,11,12,13,15,16,18,20,22,24,27,30,33,36,39,43,47,51,56,62,68,75,82,91)]
TOOLS = {
    "电阻色环": [("有效数字","棕"),("第二环","黑"),("第三位","无"),("倍率","橙"),("精度","金")],
    "贴片阻容": [("器件","电阻"),("丝印","103")],
    "电阻分压": [("输入 V","5"),("目标 V","3.3")],
    "LED 限流": [("电源 V","5"),("正向压降 V","2"),("电流 mA","20")],
    "进制转换": [("输入类型","DEC"),("输入值","65")]
}

def format_value(n, cap=False):
    for unit, scale in ([("μF",1e6),("nF",1e3),("pF",1)] if cap else
                        [("MΩ",1e6),("kΩ",1e3),("Ω",1)]):
        if n >= scale or scale == 1:
            return "%g%s" % (n/scale, unit)

UNITS = {"Ω": 1, "kΩ": 1000, "MΩ": 1000000}

def divider_output(fields):
    vin, top, upper_unit, bottom, lower_unit = fields
    vin = float(vin)
    upper = float(top) * UNITS[upper_unit]
    lower = float(bottom) * UNITS[lower_unit]
    if not (math.isfinite(vin) and math.isfinite(upper + lower) and min(upper, lower) > 0):
        raise ValueError("阻值须为正数")
    return vin * (lower / (upper + lower)), [format_value(r) for r in (upper, lower)]

def calculate(name, fields):
    if name == "电阻分压" and len(fields) == 5:
        voltage, values = divider_output(fields)
        return "空载输出  %.6g V" % voltage, ["电阻 "+x for x in values]
    if name == "进制转换":
        mode, raw = fields
        n = ord(raw) if mode == "ASCII" else int(raw, {"HEX":16,"BIN":2,"DEC":10}[mode])
        if not 0 <= n <= (127 if mode=="ASCII" else 0xffffffff):
            raise ValueError
        return "HEX %X   DEC %d   ASCII %s\nBIN %s" % (n,n,chr(n) if 32<=n<127 else "—",bin(n)[2:]), []
    if name == "电阻色环":
        x,y,z,m,t = fields
        digits = [COLORS.index(i) for i in [x,y]+([] if z=="无" else [z])]
        if max(digits)>9 or not digits[0]:
            raise ValueError
        n=int("".join(map(str,digits))) * 10**({"金":-1,"银":-2}.get(m,COLORS.index(m)))
        val=format_value(n)
        return val+"   ±%g%%"%TOL[t],["电阻 "+val]
    if name == "贴片阻容":
        kind,code=fields
        code=code.strip().upper()
        if re.fullmatch(r"[0-9]{3,4}",code):
            n=int(code[:-1])*10**int(code[-1])
        elif re.fullmatch(r"[0-9]*R[0-9]+",code) or code=="0":
            n=float(code.replace("R","."))
        else:
            raise ValueError
        val=format_value(n,kind=="电容")
        return val,[kind+" "+val]
    vin,v,*rest=map(float,fields)
    if not 0<v<vin<=10000:
        raise ValueError
    if name=="LED 限流":
        if not 0<rest[0]<=10000:
            raise ValueError
        r=(vin-v)*1000/rest[0]
        chosen=next((x for x in E24 if x>=r-1e-9),None)
        if not chosen:
            raise ValueError
        val=format_value(chosen)
        return ("理论 %g Ω   E24 %s\n实际 %.2f mA   耗散 %.4g W" %
                (r,val,1000*(vin-v)/chosen,(vin-v)**2/chosen)),["电阻 "+val]
    pairs=((a,b) for a in E24 for b in E24 if 1000<=a+b<=100000)
    a,b=min(pairs,key=lambda p:(round(abs(vin*p[1]/sum(p)-v),9),abs(sum(p)-20000)))
    vals=[format_value(x) for x in (a,b)]
    return "上臂 %s   下臂 %s\n空载输出 %.5g V"%(vals[0],vals[1],vin*b/(a+b)),["电阻 "+x for x in vals]
