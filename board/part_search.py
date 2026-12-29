"""语音/文字查元器件：纠正口语与同音字，推断类别/参数/封装，再做模糊匹配。

搜索不只查 name/pkg/loc/pc，也会查立创补全的 meta.spec；这样 100nF 电容、
10k 电阻、MOS 管等按参数或类别的问法能找到名称为纯型号的档案。
"""

import math
import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher

import core

KIND_CN = {
    "resistor": "电阻",
    "capacitor": "电容",
    "inductor": "电感",
    "ferrite": "磁珠",
    "diode": "二极管",
    "mosfet": "MOS管",
    "transistor": "三极管",
    "mcu": "单片机",
    "devboard": "开发板",
    "module": "模块",
    "screen": "屏幕",
    "sensor": "传感器",
    "camera": "摄像头",
    "crystal": "晶振",
    "connector": "连接器",
    "switch": "按键/开关",
    "led": "LED",
    "transformer": "变压器",
    "driver": "驱动芯片",
    "opamp": "运放",
    "power": "电源芯片",
    "logic": "逻辑芯片",
    "memory": "存储芯片",
    "fuse": "保险丝",
    "motor": "电机",
    "antenna": "天线",
    "adapter": "转接板",
    "fpga": "FPGA",
    "relay": "继电器",
    "buzzer": "蜂鸣器",
    "battery": "电池",
    "other": "其他",
}

CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
CN_DIGIT_TRANS = str.maketrans("零〇一二两三四五六七八九", "001223456789")

HOMOPHONES = [
    ("发光二极官", "发光二极管"), ("发光二集管", "发光二极管"),
    ("二集管", "二极管"), ("二级管", "二极管"), ("二极官", "二极管"), ("二极馆", "二极管"),
    ("三集管", "三极管"), ("三级管", "三极管"), ("三极官", "三极管"), ("三极馆", "三极管"),
    ("店组", "电阻"), ("电组", "电阻"), ("电祖", "电阻"), ("垫阻", "电阻"),
    ("电融", "电容"), ("电熔", "电容"), ("电荣", "电容"), ("垫容", "电容"),
    ("电杆", "电感"), ("电干", "电感"), ("电敢", "电感"),
    ("莫斯管", "mos管"), ("摩斯管", "mos管"), ("模斯管", "mos管"),
    ("莫斯", "mos"), ("摩斯", "mos"), ("模斯", "mos"),
    ("场效管", "场效应管"),
    ("开发版", "开发板"), ("开法板", "开发板"), ("开发班", "开发板"),
    ("单片几", "单片机"), ("单片鸡", "单片机"),
    ("金振", "晶振"), ("晶震", "晶振"), ("精振", "晶振"),
    ("传感气", "传感器"), ("传敢器", "传感器"),
    ("连接气", "连接器"), ("联接器", "连接器"),
    ("太普c", "typec"), ("泰普c", "typec"), ("taipuc", "typec"), ("taipu c", "typec"),
    ("type c", "typec"), ("type-c", "typec"), ("usb c", "typec"), ("usb-c", "typec"), ("c口", "typec"),
    # 语音里常见的数字/单位同音字
    ("石凯", "十K"), ("时凯", "十K"), ("十凯", "十K"), ("石开", "十K"),
    ("一白", "一百"), ("二白", "二百"), ("两白", "两百"), ("三白", "三百"),
    ("四白", "四百"), ("五白", "五百"), ("六白", "六百"), ("七白", "七百"),
    ("八白", "八百"), ("九白", "九百"),
    ("威法", "微法"), ("威亨", "微亨"), ("欧母", "欧姆"), ("照欧", "兆欧"),
    ("豪安", "毫安"), ("豪伏", "毫伏"), ("豪瓦", "毫瓦"),
]

UNIT_WORDS = [
    ("千欧姆", "kΩ"), ("兆欧姆", "MΩ"), ("毫欧姆", "mΩ"),
    ("千欧", "kΩ"), ("兆欧", "MΩ"), ("毫欧", "mΩ"), ("欧姆", "Ω"),
    ("微法", "uF"), ("纳法", "nF"), ("那法", "nF"), ("钠法", "nF"),
    ("皮法", "pF"), ("批法", "pF"), ("毫法", "mF"),
    ("微亨", "uH"), ("纳亨", "nH"), ("毫亨", "mH"),
    ("兆赫", "MHz"), ("千赫", "kHz"), ("赫兹", "Hz"),
    ("毫伏", "mV"), ("毫安", "mA"), ("毫瓦", "mW"),
]

UNIT_MAP = {"欧": "Ω", "法": "F", "亨": "H", "伏": "V", "安": "A", "瓦": "W", "赫": "Hz"}

KIND_WORDS = [
    ("开关电源", {"power"}, set()),
    ("led驱动", {"driver"}, {"LED驱动"}),
    ("开关二极管", {"diode"}, {"开关"}),
    ("电机驱动", {"driver"}, {"电机驱动"}),
    ("栅极驱动", {"driver"}, {"栅极驱动"}),
    ("稳压二极管", {"diode"}, {"稳压"}),
    ("发光二极管", {"led", "diode"}, {"发光"}),
    ("p沟道", {"mosfet"}, {"p沟道"}),
    ("n沟道", {"mosfet"}, {"n沟道"}),
    ("热敏", {"resistor", "sensor"}, {"热敏"}),
    ("光敏", {"sensor"}, {"光敏"}),
    ("压敏", {"resistor"}, {"压敏"}),
    ("水泥", {"resistor"}, {"水泥"}),
    ("色环", {"resistor"}, {"色环"}),
    ("无刷", {"motor"}, {"无刷"}),
    ("共阳", {"led"}, {"共阳"}),
    ("共阴", {"led"}, {"共阴"}),
    ("触摸", {"screen"}, {"触摸"}),
    ("ips", {"screen"}, {"ips"}),
    ("采样", {"resistor"}, {"采样"}),
    ("快恢复", {"diode"}, {"快恢复"}),
    ("lcd", {"screen"}, set()),
    ("oled", {"screen"}, set()),
    ("tft", {"screen"}, set()),
    ("温湿度传感器", {"sensor"}, {"温湿度", "温度", "湿度"}),
    ("温度传感器", {"sensor"}, {"温度"}),
    ("湿度传感器", {"sensor"}, {"湿度"}),
    ("光敏传感器", {"sensor"}, {"光敏"}),
    ("电源芯片", {"power"}, set()),
    ("驱动芯片", {"driver"}, {"驱动"}),
    ("逻辑芯片", {"logic"}, set()),
    ("存储芯片", {"memory"}, set()),
    ("开发板", {"devboard"}, set()),
    ("核心板", {"devboard"}, set()),
    ("评估板", {"devboard"}, set()),
    ("单片机", {"mcu"}, set()),
    ("微控制器", {"mcu"}, set()),
    ("mcu", {"mcu"}, set()),
    ("soc", {"mcu"}, set()),
    ("场效应管", {"mosfet"}, set()),
    ("mos管", {"mosfet"}, set()),
    ("mosfet", {"mosfet"}, set()),
    ("nmos", {"mosfet"}, {"n沟道"}),
    ("pmos", {"mosfet"}, {"p沟道"}),
    ("n-mos", {"mosfet"}, {"n沟道"}),
    ("p-mos", {"mosfet"}, {"p沟道"}),
    ("mos", {"mosfet"}, set()),
    ("三极管", {"transistor"}, set()),
    ("晶体管", {"transistor"}, set()),
    ("二极管", {"diode"}, set()),
    ("肖特基", {"diode"}, {"肖特基"}),
    ("快恢复", {"diode"}, {"快恢复"}),
    ("稳压管", {"diode"}, {"稳压"}),
    ("tvs", {"diode"}, {"tvs"}),
    ("esd", {"diode"}, {"esd"}),
    ("发光管", {"led"}, {"发光"}),
    ("数码管", {"led"}, set()),
    ("排针", {"connector"}, {"排针"}),
    ("排母", {"connector"}, {"排母"}),
    ("端子", {"connector"}, {"端子"}),
    ("插座", {"connector"}, {"插座"}),
    ("连接器", {"connector"}, set()),
    ("接插件", {"connector"}, set()),
    ("转接板", {"adapter"}, set()),
    ("变压器", {"transformer"}, set()),
    ("保险丝", {"fuse"}, set()),
    ("保险管", {"fuse"}, set()),
    ("自恢复", {"fuse"}, {"自恢复"}),
    ("蜂鸣器", {"buzzer"}, set()),
    ("继电器", {"relay"}, set()),
    ("摄像头", {"camera", "sensor"}, {"摄像头"}),
    ("传感器", {"sensor"}, set()),
    ("显示屏", {"screen"}, set()),
    ("屏幕", {"screen"}, set()),
    ("液晶", {"screen"}, set()),
    ("显示", {"screen"}, set()),
    ("晶振", {"crystal"}, set()),
    ("晶体", {"crystal"}, set()),
    ("振荡器", {"crystal"}, set()),
    ("磁珠", {"ferrite"}, set()),
    ("电感", {"inductor"}, set()),
    ("电阻", {"resistor"}, set()),
    ("电容", {"capacitor"}, set()),
    ("电位器", {"resistor"}, set()),
    ("排阻", {"resistor"}, set()),
    ("光耦", {"other"}, set()),
    ("二极管", {"diode"}, set()),
    ("运放", {"opamp"}, set()),
    ("比较器", {"opamp"}, set()),
    ("存储器", {"memory"}, set()),
    ("存储", {"memory"}, set()),
    ("eeprom", {"memory"}, set()),
    ("flash", {"memory"}, set()),
    ("逻辑", {"logic"}, set()),
    ("缓冲", {"logic"}, {"缓冲"}),
    ("收发", {"logic"}, {"收发"}),
    ("电平转换", {"logic"}, set()),
    ("电机", {"motor"}, set()),
    ("电磁铁", {"motor"}, {"电磁铁"}),
    ("天线", {"antenna"}, set()),
    ("模块", {"module"}, set()),
    ("按键", {"switch"}, set()),
    ("轻触", {"switch"}, {"轻触"}),
    ("开关", {"switch"}, set()),
    ("电源", {"power"}, set()),
    ("稳压", {"power"}, set()),
    ("ldo", {"power"}, {"ldo"}),
    ("dc-dc", {"power"}, {"dc-dc"}),
    ("dcdc", {"power"}, {"dcdc"}),
    ("降压", {"power"}, {"降压"}),
    ("升压", {"power"}, {"升压"}),
    ("驱动", {"driver"}, set()),
    ("fpga", {"fpga", "devboard"}, set()),
    ("模块", {"module"}, set()),
    ("芯片", {"mcu", "memory", "power", "logic", "driver", "opamp", "other"}, set()),
    ("ic", {"mcu", "memory", "power", "logic", "driver", "opamp", "other"}, set()),
    ("led", {"led"}, set()),
    ("rgb", {"led"}, {"rgb"}),
    ("type-c", {"connector"}, {"type-c"}),
    ("typec", {"connector"}, {"type-c"}),
    ("usb", {"connector"}, {"usb"}),
    ("xt30", {"connector"}, {"xt30"}),
    ("fpc", {"connector"}, {"fpc"}),
    ("gh1.25", {"connector"}, {"gh1.25"}),
    ("ph2.0", {"connector"}, {"ph2.0"}),
    ("sh1.0", {"connector"}, {"sh1.0"}),
    ("wafer", {"connector"}, set()),
    ("can", {"module"}, {"can"}),
    ("lora", {"module", "devboard"}, {"lora"}),
]

KNOWN_MODELS = [
    ("si2301a", {"mosfet"}, {"p沟道"}, [("V", 20.0)]),
    ("ao3400", {"mosfet"}, {"n沟道"}, [("V", 30.0)]),
    ("ss24", {"diode"}, {"肖特基"}, [("V", 40.0), ("I", 2.0)]),
    ("1n5819", {"diode"}, {"肖特基"}, [("V", 40.0), ("I", 1.0)]),
    ("1n4148", {"diode"}, {"开关", "开关二极管"}, []),
    ("bzt52", {"diode"}, {"稳压"}, [("V", 3.6)]),
    ("lesd5z", {"diode"}, {"esd", "tvs"}, []),
    ("me6217", {"power"}, {"ldo", "稳压"}, [("V", 3.3)]),
    ("sy8088", {"power"}, {"降压", "dc-dc"}, []),
    ("mp9943", {"power"}, {"降压", "dc-dc"}, []),
    ("sgm3732", {"power", "driver"}, {"升压", "dc-dc", "LED驱动"}, []),
    ("drv8701", {"driver"}, {"电机驱动", "栅极驱动"}, []),
    ("sn74hc125", {"logic"}, {"缓冲"}, []),
    ("gs8551", {"opamp"}, set(), []),
    ("ch32v006", {"mcu"}, set(), []),
    ("ch570q", {"mcu"}, set(), []),
    ("at24c02", {"memory"}, {"eeprom", "存储"}, []),
    ("sht30", {"sensor"}, {"温湿度", "温度", "湿度"}, []),
    ("dht11", {"sensor"}, {"温湿度", "温度", "湿度"}, []),
    ("sc3336", {"sensor", "camera"}, {"摄像头"}, []),
    ("ts-1089", {"switch"}, {"轻触", "按键"}, []),
    ("xl-3528", {"led"}, {"rgb", "发光", "共阳"}, []),
    ("ma35v", {"capacitor"}, set(), []),
    ("lt51", {"transformer"}, set(), []),
    ("jer2512", {"resistor"}, {"采样"}, []),
    ("ph2.0", {"connector"}, set(), []),
    ("sh1.0", {"connector"}, set(), []),
    ("gh1.25", {"connector"}, set(), []),
    ("xt30", {"connector"}, set(), []),
    ("wafer", {"connector"}, set(), []),
    ("fpc", {"connector", "adapter"}, set(), []),
    ("c347482", {"mosfet"}, {"p沟道"}, []),
    ("fcc0603b104k500ct", {"capacitor"}, set(), []),
]

# 立创补全 spec 里的英文类目，用来识别纯型号档案。
SPEC_KINDS = [
    ("multilayer ceramic capacitors", {"capacitor"}),
    ("polymer aluminum capacitors", {"capacitor"}),
    ("aluminum capacitors", {"capacitor"}),
    ("capacitors", {"capacitor"}),
    ("thick film resistor", {"resistor"}),
    ("chip resistor", {"resistor"}),
    ("current sense resistor", {"resistor"}),
    ("alloy resistor", {"resistor"}),
    ("resistors", {"resistor"}),
    ("mosfets", {"mosfet"}),
    ("schottky diodes", {"diode"}),
    ("switching diodes", {"diode"}),
    ("zener diodes", {"diode"}),
    ("diodes", {"diode"}),
    ("microcontrollers", {"mcu"}),
    ("gate drivers", {"driver"}),
    ("motor drivers", {"driver"}),
    ("precision op amps", {"opamp"}),
    ("operational amplifiers", {"opamp"}),
    ("buffers, drivers, receivers, transceivers", {"logic"}),
    ("wire to board connector", {"connector"}),
    ("power connector", {"connector"}),
    ("plug connector", {"connector"}),
    ("connectors", {"connector"}),
    ("power transformers", {"transformer"}),
    ("transformers", {"transformer"}),
    ("leds", {"led"}),
    ("tactile switches", {"switch"}),
    ("switches", {"switch"}),
    ("crystals", {"crystal"}),
    ("sensors", {"sensor"}),
    ("voltage regulators", {"power"}),
    ("linear voltage regulators", {"power"}),
    ("dc-dc", {"power"}),
    ("inductors", {"inductor"}),
    ("ferrite beads", {"ferrite"}),
]

SPEC_KEYWORDS = [
    ("p-channel", "p沟道"), ("n-channel", "n沟道"),
    ("schottky", "肖特基"), ("zener", "稳压"),
    ("rgb", "rgb"), ("common anode", "共阳"),
    ("tactile", "轻触"), ("gate", "栅极"),
    ("motor", "电机驱动"), ("current sense", "采样"),
    ("buffer", "缓冲"), ("transceiver", "收发"),
    ("ldo", "ldo"), ("buck", "降压"), ("boost", "升压"),
    ("eeprom", "eeprom"), ("flash", "flash"),
]

MULT = {"": 1.0, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}

STOP_PHRASES = [
    "帮我", "帮忙", "给我", "我想", "我要", "请问", "找一下", "查一下", "搜一下", "看一下",
    "看看", "查查", "找找", "有没有", "还有", "库存", "库位", "里面", "位置", "在哪里",
    "在哪儿", "在哪", "哪里", "哪个", "哪些", "什么", "多少", "几个", "一个", "一下",
    "那个", "这个", "所有", "全部", "元件", "元器件", "零件", "东西", "板子", "立创",
    "的", "吗", "呢", "吧", "呀", "啊", "请", "找", "查", "搜", "有", "在", "里", "和", "与", "及",
]

SOFT_WORDS = ["贴片", "直插", "功率", "高精度", "低功耗", "车规", "普通", "常用", "无源", "有源"]

EXTRA_KEYWORDS = [
    "热敏", "光敏", "压敏", "水泥", "色环", "无刷", "共阳", "共阴", "触摸", "ips",
    "采样", "自恢复", "肖特基", "快恢复", "轻触", "rgb", "tvs", "esd",
    "p沟道", "n沟道", "p-channel", "n-channel", "eeprom", "缓冲", "收发",
    "电机驱动", "栅极驱动", "wafer",
]

BRAND_WORDS = [
    "pico", "luckfox", "lora", "ra-01sc", "can", "正点原子", "野火", "无名科技",
    "地阔星", "天猛星", "地猛星", "天空星", "衡山派",
]

SWITCH_LIKE = ("选择", "开关", "拨动", "轻触", "按键")
SEARCH_VERBS = ("找", "查", "搜", "有没有", "还有", "库存", "库位", "在哪", "哪里", "哪个", "位置", "哪些", "多少", "看看", "看下", "列出", "清单", "拿", "取")
EXPLAIN_WORDS = ("是什么", "为什么", "怎么", "怎样", "原理", "区别", "作用", "用法", "如何", "能不能", "可以吗")
OTHER_ACTIONS = ("添加", "新增", "入库", "删除", "修改", "保存", "设置", "记住", "提醒", "日程", "待办", "专注", "番茄", "喝水", "音乐", "播放", "暂停", "天气")
COMPONENT_NOUNS = (
    "元件", "元器件", "零件", "电阻", "电容", "电感", "磁珠", "二极管", "三极管", "晶体管",
    "mos", "场效应", "开发板", "核心板", "评估板", "单片机", "芯片", "ic", "模块", "传感器",
    "屏幕", "显示屏", "液晶", "连接器", "端子", "排针", "排母", "插座", "按键", "开关",
    "保险丝", "保险管", "晶振", "晶体", "变压器", "天线", "运放", "比较器", "电源", "稳压",
    "驱动", "逻辑", "存储", "eeprom", "flash", "fpga", "继电器", "蜂鸣器", "转接板",
    "电机", "摄像头", "电位器", "光耦", "数码管", "接口", "type-c", "typec", "usb", "led",
    "rgb", "tvs", "esd", "ldo", "dc-dc", "dcdc", "mcu", "soc", "电池", "热敏", "保险",
    "保险丝", "自恢复", "肖特基", "稳压管", "光敏", "温湿度传感器", "温度传感器",
)


def _fmt_num(value):
    if value == int(value):
        return str(int(value))
    return ("%.6f" % value).rstrip("0").rstrip(".")


def cn_number(text):
    """把中文数字（含十/百/千/点和口语小数点）转成 float。"""
    text = str(text or "").strip()
    if not text:
        return None
    if "点" in text:
        whole, frac = text.split("点", 1)
    else:
        whole, frac = text, ""
    total = 0
    current = 0
    for ch in whole:
        if ch in CN_DIGITS:
            current = CN_DIGITS[ch]
        elif ch in {"十": 10, "百": 100, "千": 1000, "万": 10000}:
            unit = {"十": 10, "百": 100, "千": 1000, "万": 10000}[ch]
            if current == 0:
                current = 1
            total += current * unit
            current = 0
        else:
            return None
    total += current
    fraction = "".join(str(CN_DIGITS[ch]) for ch in frac if ch in CN_DIGITS)
    if frac and len(fraction) != len(frac):
        return None
    try:
        return float(str(total) + ("." + fraction if fraction else ""))
    except ValueError:
        return None


def _convert_cn_numbers(text):
    units = [
        "MHz", "kHz", "Hz", "kΩ", "KΩ", "MΩ", "mΩ", "Ω", "uF", "µF", "μF",
        "nF", "pF", "mF", "F", "uH", "nH", "mH", "H", "mV", "mA", "mW",
        "k", "K", "M", "m", "欧", "法", "亨", "伏", "安", "瓦", "赫",
    ]
    units.sort(key=len, reverse=True)
    unit_re = "|".join(re.escape(u) for u in units)
    cn_re = r"[零〇一二两三四五六七八九十百千万点]+"

    def repl(match):
        number = cn_number(match.group(1))
        if number is None:
            return match.group(0)
        unit = UNIT_MAP.get(match.group(2), match.group(2))
        return _fmt_num(number) + unit

    text = re.sub(r"(" + cn_re + r")\s*(" + unit_re + r")", repl, text)
    text = re.sub(
        r"(" + cn_re + r")\s*(?=(?:电阻|电容|电感))",
        lambda m: (_fmt_num(cn_number(m.group(1))) if cn_number(m.group(1)) is not None else m.group(0)),
        text,
    )
    return text


def normalize_text(text):
    """标准化语音识别文本（保留单位大小写，供数值提取）。"""
    s = unicodedata.normalize("NFKC", str(text or ""))
    for a, b in (("－", "-"), ("—", "-"), ("–", "-"), ("−", "-"), ("_", " ")):
        s = s.replace(a, b)
    low = s.lower()
    for a, b in HOMOPHONES:
        s = re.sub(re.escape(a), b, s, flags=re.IGNORECASE)
    for a, b in UNIT_WORDS:
        s = s.replace(a, b)
    # “十开”这类 K 的口语识别
    s = re.sub(r"([零〇一二两三四五六七八九十百千万点]+)\s*开(?![发关])", r"\1k", s)
    # 连写的三位/四位中文数字：零六零三、一零三、二五一二
    s = re.sub(
        r"(?<![零〇一二两三四五六七八九])([零〇一二两三四五六七八九]{3,4})(?![零〇一二两三四五六七八九])",
        lambda m: m.group(1).translate(CN_DIGIT_TRANS),
        s,
    )
    s = _convert_cn_numbers(s)
    # 型号里的中文数字：stm三二f一零三c八t六、c八t六、sot二三
    def fix_model(match):
        token = match.group(0)
        if re.search(r"[A-Za-z]", token) and re.search(r"[零〇一二两三四五六七八九]", token):
            return token.translate(CN_DIGIT_TRANS)
        return token

    s = re.sub(r"[A-Za-z0-9零〇一二两三四五六七八九]+", fix_model, s)
    # 阿拉伯数字后面的单字中文单位：10欧、5伏、20赫
    s = re.sub(r"(\d+(?:\.\d+)?)\s*([kKmM])\s*(欧|Ω)", lambda m: m.group(1) + m.group(2) + "Ω", s)
    s = re.sub(
        r"(\d+(?:\.\d+)?)\s*(欧|法|亨|伏|安|瓦|赫)",
        lambda m: m.group(1) + UNIT_MAP[m.group(2)],
        s,
    )
    # 型号空格/连字符统一留给提取逻辑处理
    return s


def _match_number_unit(text, pattern, kind, multiplier_map):
    result = []
    for m in re.finditer(pattern, text, re.IGNORECASE):
        try:
            value = float(m.group(1)) * multiplier_map(m.group(2))
        except (TypeError, ValueError):
            continue
        result.append((kind, value))
    return result


def extract_values(text):
    """从标准文本中提取电阻、电容、电感、频率、电压、电流、功率值。"""
    text = normalize_text(text)
    values = []
    # 频率
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*([GMk]?hz)(?![A-Za-z0-9])", text, re.IGNORECASE):
        prefix = m.group(2).lower()[:-2]
        try:
            values.append(("F", float(m.group(1)) * {"": 1.0, "k": 1e3, "m": 1e6, "g": 1e9}[prefix]))
        except (ValueError, KeyError):
            pass
    # 电阻桥接写法：4K7、5R1、1M5、0R1
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+)([rRkKmM])(\d)(?![A-Za-z0-9.])", text):
        try:
            values.append(("R", float(m.group(1) + "." + m.group(3)) * MULT[m.group(2)]))
        except ValueError:
            pass
    # 电阻带 Ω/ohm 或 K/M 后缀
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*([kKmM]?)\s*(Ω|ω|[oO][hH][mM]s?)(?![A-Za-z0-9])", text):
        values.append(("R", float(m.group(1)) * MULT.get(m.group(2), 1.0)))
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(m?[rR])(?![A-Za-z0-9])", text):
        values.append(("R", float(m.group(1)) * (1e-3 if m.group(2)[0] == "m" else 1.0)))
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*([kKmM])(?![A-Za-z0-9])", text):
        values.append(("R", float(m.group(1)) * MULT[m.group(2)]))
    # 电容
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*([pnuµmμ]?)[fF](?![A-Za-z0-9])", text):
        values.append(("C", float(m.group(1)) * MULT.get(m.group(2), 1.0)))
    # 电感
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*([pnuµmμ]?)[hH](?![A-Za-z0-9])", text):
        values.append(("L", float(m.group(1)) * MULT.get(m.group(2), 1.0)))
    # 电压、电流、功率
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(m?)[vV](?![A-Za-z0-9])", text):
        values.append(("V", float(m.group(1)) * (1e-3 if m.group(2) else 1.0)))
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(m?)[aA](?![A-Za-z0-9])", text):
        values.append(("I", float(m.group(1)) * (1e-3 if m.group(2) else 1.0)))
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(m?)[wW](?![A-Za-z0-9])", text):
        values.append(("P", float(m.group(1)) * (1e-3 if m.group(2) else 1.0)))
    # 去重
    result = []
    seen = set()
    for cls, value in values:
        key = (cls, round(value, 12))
        if key not in seen:
            seen.add(key)
            result.append((cls, value))
    return result


def _normalize_pkg(pkg):
    pkg = re.sub(r"\s+", "", str(pkg or "")).upper()
    pkg = re.sub(r"^(?:R|C|L)(?=\d{4})", "", pkg)
    pkg = pkg.replace("-", "")
    return pkg


def extract_packages(text):
    s = normalize_text(text).upper()
    found = []
    for m in re.finditer(r"(?<![0-9])(0201|0402|0603|0805|1206|1210|1812|2010|2512|3225|2016|2520|5032)(?![0-9])", s):
        found.append(m.group(1))
    for m in re.finditer(r"(SOT-?23(?:-?[56])?|SOD-?123|SOD-?323|SOP-?8|SOIC-?8|TSSOP-?14|QFN-?20|VQFN-?24|SMD-?[46]P)", s):
        found.append(_normalize_pkg(m.group(1)))
    return list(dict.fromkeys(found))


def extract_locations(text):
    return list(dict.fromkeys(re.findall(r"(?<![A-Za-z0-9])([A-E]\d{3})(?![A-Za-z0-9])", normalize_text(text).upper())))


def _is_value_token(token):
    token = token.strip(".")
    if not token:
        return False
    if re.fullmatch(r"\d+(?:\.\d+)?[a-zA-Zµμ]+", token):
        return bool(extract_values(token))
    if re.fullmatch(r"\d+[rRkKmM]\d", token):
        return True
    if re.fullmatch(r"\d+[pnuµmμ]\d", token):
        return True
    return False


def extract_bridge_units(text):
    """4u7、2n2 这类省略单位的写法；先交给类别决定是电容还是电感。"""
    text = normalize_text(text)
    result = []
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d+)([pnuµmμ])(\d)(?![A-Za-z0-9.])", text):
        try:
            result.append((m.group(2), float(m.group(1) + "." + m.group(3)) * MULT[m.group(2)]))
        except ValueError:
            pass
    return result


def _is_package_token(token):
    token = token.upper()
    if token in {"SOT23", "SOT235", "SOT236", "SOD123", "SOD323", "SOP8", "SOIC8", "TSSOP14", "QFN20", "VQFN24", "SMD4P", "SMD6P", "SMD2016", "3225"}:
        return True
    if re.fullmatch(r"(?:R|C|L)\d{4}", token):
        return True
    if re.fullmatch(r"\d{4}", token) and token in {"0201", "0402", "0603", "0805", "1206", "1210", "1812", "2010", "2512", "3225", "2016", "2520", "5032"}:
        return True
    return False


def extract_part_tokens(text, packages=None, locations=None):
    s = normalize_text(text).lower()
    packages = {p.upper() for p in (packages or extract_packages(text))}
    locations = set(locations or extract_locations(text))
    tokens = []
    for raw in re.findall(r"[a-z0-9][a-z0-9._/-]*", s):
        token = re.sub(r"[^a-z0-9]", "", raw)
        if len(token) < 3:
            continue
        if not re.search(r"[a-z]", token) or not re.search(r"\d", token):
            continue
        if _is_value_token(raw) or _is_package_token(token) or token.upper() in packages:
            continue
        if re.fullmatch(r"[a-e]\d{3}", token) or token.upper() in locations:
            continue
        if token in {"sot23", "sot235", "sot236", "sod123", "sod323", "sop8", "soic8", "tssop14", "qfn20", "vqfn24", "smd4p", "smd6p", "smd2016"}:
            continue
        tokens.append(token)
    return list(dict.fromkeys(tokens))


def _eia_codes(text):
    """查询里独立的 3/4 位 EIA 阻容代码；排除封装、库位、型号和日期。"""
    s = normalize_text(text)
    if re.search(r"[年月日号]", s) or re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", s):
        return []
    packages = set(extract_packages(s))
    codes = []
    for m in re.finditer(r"(?<![A-Za-z0-9.])(\d{3,4})(?![A-Za-z0-9.])", s):
        code = m.group(1)
        if code in packages or code in {"0201", "0402", "0603", "0805", "1206", "1210", "1812", "2010", "2512", "3225", "2016", "2520", "5032"}:
            continue
        if code == "2026" and not re.search(r"找|查|搜|库存|有没有|还有", s):
            continue
        codes.append(code)
    return codes


def _kind_from_words(text):
    kinds = set()
    keywords = set()
    low = normalize_text(text).lower()
    for phrase, kind_set, kw_set in KIND_WORDS:
        if phrase in low:
            kinds |= set(kind_set)
            keywords |= set(kw_set)
    # 复合名词优先：避免“开关二极管”同时被当成开关、“稳压二极管”被当成电源芯片
    if "稳压二极管" in low or "稳压管" in low:
        kinds.discard("power")
        keywords.add("稳压")
    if "开关二极管" in low:
        kinds.discard("switch")
        keywords.add("开关")
    if "开关电源" in low:
        kinds.discard("switch")
    if "电机驱动" in low or "栅极驱动" in low:
        kinds.discard("motor")
    if "触摸屏" in low or "电阻触摸" in low or "电容触摸" in low:
        kinds |= {"screen"}
        kinds.discard("resistor")
        kinds.discard("capacitor")
    # “芯片”是宽泛词，遇到具体类别时只保留具体类别
    if "电源芯片" in low or "电源管理芯片" in low or "稳压芯片" in low:
        kinds = {"power"}
    elif "驱动芯片" in low or "栅极驱动芯片" in low or "电机驱动芯片" in low:
        kinds = {"driver"}
    elif "逻辑芯片" in low:
        kinds = {"logic"}
    elif "存储芯片" in low:
        kinds = {"memory"}
    elif "运放芯片" in low:
        kinds = {"opamp"}
    elif "单片机" in low or "mcu" in low or "soc" in low:
        kinds = {"mcu"}
    if "dc-dc" in keywords or "dcdc" in keywords:
        keywords |= {"dc-dc", "dcdc"}
    for word in EXTRA_KEYWORDS:
        if word in low:
            keywords.add(word)
    # 特殊词汇：贴片/直插是安装方式，不要求匹配
    for word in SOFT_WORDS:
        low = low.replace(word, " ")
    return kinds, keywords


def _extra_keywords(text):
    low = normalize_text(text).lower()
    return {word for word in EXTRA_KEYWORDS if word in low}


def _kind_from_value_and_package(text, kinds):
    low = normalize_text(text).lower()
    values = extract_values(text)
    packages = extract_packages(text)
    if not kinds:
        classes = {c for c, _ in values}
        if "R" in classes:
            kinds.add("resistor")
        if "C" in classes:
            kinds.add("capacitor")
        if "L" in classes:
            kinds.add("inductor")
    # R/C/L 前缀封装（R0603/C0603/L0603）在没类目时补类型
    if not kinds:
        if re.search(r"(?<![a-z0-9])r(?:0201|0402|0603|0805|1206|1210|1812|2010|2512)(?![0-9])", low):
            kinds.add("resistor")
        elif re.search(r"(?<![a-z0-9])c(?:0201|0402|0603|0805|1206|1210|1812|2010|2512)(?![0-9])", low):
            kinds.add("capacitor")
        elif re.search(r"(?<![a-z0-9])l(?:0201|0402|0603|0805|1206|1210|1812|2010|2512|1008|0420|0630)(?![0-9])", low):
            kinds.add("inductor")
    return kinds


def _query_part_kind(text, kinds):
    low = normalize_text(text).lower()
    for prefix, kind in (
        ("stm32", "mcu"), ("gd32", "mcu"), ("esp32", "mcu"), ("rp2040", "mcu"),
        ("ch32", "mcu"), ("ch57", "mcu"), ("ch37", "mcu"), ("mspm0", "mcu"),
        ("py32", "mcu"), ("at24c", "memory"), ("si2301", "mosfet"), ("ao3400", "mosfet"),
        ("ss24", "diode"), ("1n5819", "diode"), ("1n4148", "diode"), ("bzt52", "diode"),
        ("lesd", "diode"), ("me6217", "power"), ("sy8088", "power"), ("mp9943", "power"),
        ("sgm3732", "power"), ("drv8701", "driver"), ("sn74hc", "logic"), ("gs8551", "opamp"),
        ("sht30", "sensor"), ("dht11", "sensor"), ("sc3336", "sensor"),
        ("ts-1089", "switch"), ("xl-3528", "led"), ("xt30", "connector"), ("wafer", "connector"),
        ("gh1.25", "connector"), ("ph2.0", "connector"), ("sh1.0", "connector"),
        ("msp", "mcu"), ("c347482", "mosfet"),
    ):
        if prefix in low and not kinds:
            kinds.add(kind)
    return kinds


def _known_keywords(text):
    low = normalize_text(text).lower()
    result = set()
    for key, kinds, kws, _values in KNOWN_MODELS:
        if key in low:
            result |= set(kws)
    for key, kw in (
        ("pico", "pico"), ("luckfox", "luckfox"), ("lora", "lora"), ("ra-01sc", "lora"),
        ("can", "can"), ("正点原子", "正点原子"), ("野火", "野火"), ("无名科技", "无名科技"),
        ("地阔星", "地阔星"), ("天猛星", "天猛星"), ("地猛星", "地猛星"),
        ("天空星", "天空星"), ("衡山派", "衡山派"),
    ):
        if key in low:
            result.add(kw)
    return result


def _remove_words(text, words):
    for word in sorted(words, key=len, reverse=True):
        text = text.replace(word, " ")
    return text


def _phrases(text, known_terms):
    """从剩余中文里取品牌/系列等短语；未识别的短语可用于判断 ASR 是否含糊。"""
    rest = normalize_text(text).lower()
    # 去掉 ASCII 型号、数值、封装、库位
    rest = re.sub(r"[a-z0-9][a-z0-9._/-]*", " ", rest)
    # 去掉类别/关键词/口语
    rest = _remove_words(rest, known_terms)
    rest = _remove_words(rest, STOP_PHRASES)
    rest = _remove_words(rest, SOFT_WORDS)
    chunks = re.findall(r"[\u4e00-\u9fff]{2,}", rest)
    return [c for c in chunks if c not in ("电阻", "电容", "电感", "二极管", "三极管", "开发板", "单片机", "传感器", "屏幕", "显示屏", "连接器", "磁珠", "晶振", "变压器", "保险丝", "按键", "开关", "模块", "电机", "天线", "运放", "逻辑", "存储", "驱动", "电源")]


def infer_query(text, extra_terms=()):
    """解析自然语言查询为结构化条件；extra_terms 可来自 LLM 标准化。"""
    combined = str(text or "")
    if extra_terms:
        combined += " " + " ".join(str(x) for x in extra_terms)
    norm = normalize_text(combined)
    values = extract_values(combined)
    packages = extract_packages(combined)
    locations = extract_locations(combined)
    kinds, keywords = _kind_from_words(combined)
    kinds = _kind_from_value_and_package(combined, kinds)
    bridges = extract_bridge_units(combined)
    if bridges:
        if "inductor" in kinds and "capacitor" not in kinds:
            values += [("L", v) for _p, v in bridges]
        elif "resistor" not in kinds:
            values += [("C", v) for _p, v in bridges]
            kinds.add("capacitor")
    kinds = _query_part_kind(combined, kinds)
    parts = extract_part_tokens(combined, packages, locations)
    keywords |= _known_keywords(combined)
    # 未识别的中文短语：用于“立创地阔星”等型号系列匹配
    known_terms = set(STOP_PHRASES) | set(SOFT_WORDS)
    for phrase, _k, kw in KIND_WORDS:
        known_terms.add(phrase)
        known_terms |= set(kw)
    for _key, _kinds, kws, _vals in KNOWN_MODELS:
        known_terms |= set(kws)
    known_terms |= set(EXTRA_KEYWORDS)
    known_terms |= {"立创", "pico", "luckfox", "lora", "ra-01sc", "can", "正点原子", "野火", "无名科技", "地阔星", "天猛星", "地猛星", "天空星", "衡山派", "沟道"}
    phrases = _phrases(combined, known_terms)
    # 兼容 EIA 三位/四位阻容代码
    eia = []
    either = False
    for code in _eia_codes(norm):
        if len(code) == 3:
            r_val = int(code[:2]) * (10 ** int(code[2]))
            c_val = r_val * 1e-12
            primary = any(c in ("R", "C", "L", "F") for c, _ in values)
            if "resistor" in kinds and "capacitor" not in kinds and not any(c == "R" for c, _ in values):
                values.append(("R", r_val))
            elif "capacitor" in kinds and "resistor" not in kinds and not any(c == "C" for c, _ in values):
                values.append(("C", c_val))
            elif not kinds and not primary:
                values += [("R", r_val), ("C", c_val)]
                kinds |= {"resistor", "capacitor"}
                either = True
                eia.append((r_val, c_val, code))
        elif len(code) == 4:
            r_val = int(code[:3]) * (10 ** int(code[3]))
            primary = any(c in ("R", "C", "L", "F") for c, _ in values)
            if "resistor" in kinds and not any(c == "R" for c, _ in values):
                values.append(("R", r_val))
            elif not kinds and not primary:
                values.append(("R", r_val))
                kinds.add("resistor")
    return dict(
        raw=str(text or ""),
        norm=norm,
        kinds=kinds,
        keywords=keywords,
        values=values,
        packages=packages,
        locations=locations,
        parts=parts,
        phrases=phrases,
        eia=eia,
        either=either,
    )


def _infer_categories(name, pkg, spec, meta_name):
    low = f"{name} {pkg} {spec} {meta_name}".lower()
    kinds = set()
    keywords = set()
    upper_name = str(name or "").upper()
    if upper_name.startswith(("FRC", "0603WAF", "0402WGF")):
        kinds.add("resistor")
    if upper_name.startswith(("FCC", "HGC", "CSA", "CC0603")):
        kinds.add("capacitor")
    # 已知型号
    for key, kind_set, kw_set, _values in KNOWN_MODELS:
        if key in low:
            kinds |= set(kind_set)
            keywords |= set(kw_set)
    for phrase, _kind_set, kw_set in KIND_WORDS:
        if phrase in low:
            keywords |= set(kw_set)
    keywords |= _known_keywords(low)
    for word in EXTRA_KEYWORDS:
        if word in low:
            keywords.add(word)
    for text, kind_set in SPEC_KINDS:
        if text in low:
            kinds |= set(kind_set)
    for text, kw in SPEC_KEYWORDS:
        if text in low:
            keywords.add(kw)
    if "dc-dc" in keywords or "dcdc" in keywords:
        keywords |= {"dc-dc", "dcdc"}
    # 名称里的明确类别
    if any(x in low for x in ("屏幕", "lcd", "st7789", "st7735", "显示", "oled", "tft")) or re.search(r"\bips\b", low):
        kinds.add("screen")
    if any(x in low for x in ("摄像头", "相机", "sc3336")):
        kinds |= {"sensor", "camera"}
    if any(x in low for x in ("传感器", "sht30", "dht11", "温湿度")):
        kinds.add("sensor")
    if any(x in low for x in ("变压器", "transformer")):
        kinds.add("transformer")
    if any(x in low for x in ("磁珠", "ferrite", "bead")):
        kinds.add("ferrite")
    if any(x in low for x in ("保险丝", "保险管", "自恢复", "fuse")):
        kinds.add("fuse")
    if any(x in low for x in ("天线", "antenna")):
        kinds.add("antenna")
    if any(x in low for x in ("继电器", "relay")):
        kinds.add("relay")
    if any(x in low for x in ("蜂鸣器", "buzzer")):
        kinds.add("buzzer")
    if any(x in low for x in ("电机", "电磁铁", "motor")):
        kinds.add("motor")
    if any(x in low for x in ("开发板", "核心板", "评估板", "开发版", "luckfox", "color easy pico", "lora-kit", "正点原子")) or "立创衡山派" in low:
        kinds.add("devboard")
    if "fpga" in low:
        kinds.add("fpga")
        kinds.add("devboard")
    if any(x in low for x in ("模块", "module")):
        kinds.add("module")
    if any(x in low for x in ("转接板", "adapter")):
        kinds.add("adapter")
    if any(x in low for x in ("排针", "排母", "端子", "插座", "连接器", "接插件", "type-c", "typec", "type c", "usb", "fpc", "ph2.0", "sh1.0", "xt30", "wafer", "gh1.25", "aviation", "power connector", "plug connector", "wire to board", "连接器")):
        kinds.add("connector")
    if any(x in low for x in ("按键", "开关", "轻触", "tactile")) and "开关电源" not in low:
        kinds.add("switch")
    if any(x in low for x in ("led", "发光二极管", "rgb")):
        kinds.add("led")
        if "发光二极管" in low:
            kinds.add("diode")
    if any(x in low for x in ("mosfet", "mos管", "场效应", "p-channel", "n-channel", "si2301", "ao3400")):
        # 栅极驱动器规格里也会出现 Full-Bridge MOSFET，不能当成 MOS 管档案
        if "driver" not in kinds:
            kinds.add("mosfet")
    if any(x in low for x in ("三极管", "晶体管", "bipolar", "bjt", "s8050", "s8550")):
        kinds.add("transistor")
    if any(x in low for x in ("二极管", "肖特基", "schottky", "zener", "稳压二极管", "tvs", "esd", "rectifier", "diode", "bzt52", "ss24", "1n5819", "1n4148", "lesd")):
        kinds.add("diode")
    if any(x in low for x in ("运放", "op amp", "operational amplifier", "comparator", "比较器", "gs8551")):
        kinds.add("opamp")
    if any(x in low for x in ("gate driver", "motor driver", "栅极驱动", "电机驱动", "drv8701")):
        kinds.add("driver")
    if any(x in low for x in ("ldo", "稳压", "dc-dc", "dcdc", "buck", "boost", "voltage regulator", "regulator", "converter", "升压", "降压", "电源芯片", "me6217", "sy8088", "mp9943", "sgm3732")):
        kinds.add("power")
    if any(x in low for x in ("buffer", "transceiver", "逻辑", "缓冲", "收发器", "74hc", "sn74hc")):
        kinds.add("logic")
    if any(x in low for x in ("eeprom", "flash", "memory", "存储", "at24c")):
        kinds.add("memory")
    if any(x in low for x in ("晶振", "crystal", "oscillator")) or (
        any(x in low for x in ("mhz", "khz")) and any(x in low for x in ("3225", "smd2016"))
    ):
        kinds.add("crystal")
    if any(x in low for x in ("热敏", "ntc")):
        kinds.add("resistor")
        kinds.add("sensor")
        keywords.add("热敏")
        keywords.add("温度")
    if any(x in low for x in ("电阻", "resistor")) and "电阻触摸" not in low and "电阻容" not in low:
        kinds.add("resistor")
    if any(x in low for x in ("电容", "capacitor", "mlcc")) and "电容触摸" not in low:
        kinds.add("capacitor")
    if any(x in low for x in ("电感", "inductor")) and "磁珠" not in low:
        kinds.add("inductor")
    # 名称/封装/单位推断（只在还没有类别，或热敏/磁珠等交叉场景）
    if not kinds:
        pkg_low = str(pkg).lower()
        if pkg_low.startswith("r"):
            kinds.add("resistor")
        elif pkg_low.startswith("c"):
            kinds.add("capacitor")
        elif pkg_low.startswith("l"):
            kinds.add("inductor")
    all_values = extract_values(name + " " + spec)
    values = [v for v in all_values if v[0] in ("R", "C", "L", "F")]
    if not kinds:
        classes = {c for c, _ in values}
        if "R" in classes:
            kinds.add("resistor")
        if "C" in classes:
            kinds.add("capacitor")
        if "L" in classes:
            kinds.add("inductor")
    # 型号名里没有类别时
    if any(x in low for x in ("stm32", "gd32", "esp32", "rp2040", "ch32", "mspm0", "py32", "ch57", "ch37")):
        kinds.add("mcu")
    if any(x in low for x in ("pico", "luckfox")):
        kinds.add("mcu")
    if not kinds:
        kinds.add("other")
    return kinds, keywords, all_values


def _known_values(name):
    low = name.lower()
    values = []
    for key, _kinds, _kws, vals in KNOWN_MODELS:
        if key in low:
            values.extend(vals)
    if "bzt52c3v6" in low:
        values.append(("V", 3.6))
    return values


def _eia_from_part(name, kinds):
    """个别立创档案没有 meta，从常见料号里补出阻容值。"""
    vals = []
    upper = name.upper()
    if "resistor" in kinds and not any(c == "R" for c, _ in extract_values(name)):
        m = re.match(r"FRC0603[A-Z](\d{4})", upper)
        if m:
            vals.append(("R", int(m.group(1)[:3]) * 10 ** int(m.group(1)[3])))
        for m in re.finditer(r"(?:0603WAF|0402WGF)(\d{4})", upper):
            vals.append(("R", int(m.group(1)[:3]) * 10 ** int(m.group(1)[3])))
    return vals


def _record(row, meta):
    name = str(row.get("name") or "")
    pkg = str(row.get("pkg") or "")
    loc = str(row.get("loc") or "")
    pc = str(row.get("pc") or "")
    spec = str(meta.get("spec") or "")
    meta_name = str(meta.get("name") or "")
    kinds, keywords, values = _infer_categories(name, pkg, spec, meta_name)
    values = list(values) + _known_values(name) + _eia_from_part(name, kinds)
    # 去重
    seen = set()
    uniq = []
    for cls, val in values:
        key = (cls, round(val, 12))
        if key not in seen:
            seen.add(key)
            uniq.append((cls, val))
    values = uniq

    package_codes = set()
    npkg = _normalize_pkg(pkg)
    if npkg:
        package_codes.add(npkg)
    for code in re.findall(r"(?<![0-9])(0201|0402|0603|0805|1206|1210|1812|2010|2512|3225|2016|2520|5032)(?![0-9])", name):
        package_codes.add(code)
    name_norm = re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", (name + meta_name).lower())
    return dict(
        row=row,
        name=name,
        pkg=pkg,
        loc=loc,
        pc=pc,
        spec=spec,
        meta_name=meta_name,
        kinds=kinds,
        keywords=keywords,
        values=values,
        package_norm=npkg,
        package_codes=package_codes,
        name_norm=name_norm,
        pc_norm=pc.lower(),
        text_norm=(f"{name} {pkg} {loc} {pc} {meta_name} {spec}").lower(),
        text_compact=re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", f"{name} {meta_name} {spec}".lower()),
    )


def load_records(rows=None):
    rows = list(rows if rows is not None else core.listing())

    def meta_for(row):
        pc = row.get("pc") or ""
        return core.get("m" + pc, {}) if pc else {}

    return [_record(row, meta_for(row)) for row in rows]


def _value_equal(a, b):
    if a == b:
        return True
    if a == 0 or b == 0:
        return abs(a - b) < 1e-12
    return abs(a - b) / max(abs(a), abs(b)) <= 0.01


def _part_match(token, rec):
    token = re.sub(r"[^a-z0-9]", "", token.lower())
    if not token:
        return 0.0
    for text in (rec["name_norm"], rec["pc_norm"]):
        if token in text:
            return 1.0
        if len(token) < 4 or len(text) < len(token):
            continue
        best = 0.0
        for i in range(0, len(text) - len(token) + 1):
            ratio = SequenceMatcher(None, token, text[i : i + len(token)]).ratio()
            if ratio > best:
                best = ratio
        if best >= 0.8:
            return best
    return 0.0


def _package_match(qpkg, rec):
    qpkg = qpkg.upper()
    if qpkg in rec["package_codes"]:
        return True
    for rp in rec["package_codes"]:
        if rp.startswith(qpkg) and len(qpkg) >= 5:
            return True
    if qpkg == "SMD":
        return any(p.startswith("SMD") for p in rec["package_codes"])
    return False


def _query_matches(rec, query, *, ignore_keywords=False, ignore_phrases=False, ignore_package=False, ignore_values=False):
    if query["kinds"] and not (query["kinds"] & rec["kinds"]):
        return False
    if query["packages"] and not ignore_package:
        if not any(_package_match(p, rec) for p in query["packages"]):
            return False
    if query["locations"] and rec["loc"].upper() not in {x.upper() for x in query["locations"]}:
        return False
    if query["parts"]:
        for part in query["parts"]:
            if not _part_match(part, rec):
                return False
    if query["values"] and not ignore_values:
        if query.get("either"):
            primary = [(cls, v) for cls, v in query["values"] if cls in ("R", "C", "L", "F")]
            secondary = [(cls, v) for cls, v in query["values"] if cls not in ("R", "C", "L", "F")]
            if primary and not any(any(rcls == cls and _value_equal(rval, wanted) for cls, wanted in primary) for rcls, rval in rec["values"]):
                return False
            by_cls = defaultdict(list)
            for cls, value in secondary:
                by_cls[cls].append(value)
            for cls, wanted in by_cls.items():
                if not any(rcls == cls and any(_value_equal(rval, w) for w in wanted) for rcls, rval in rec["values"]):
                    return False
        else:
            by_cls = defaultdict(list)
            for cls, value in query["values"]:
                by_cls[cls].append(value)
            for cls, wanted in by_cls.items():
                if not any(rcls == cls and any(_value_equal(rval, w) for w in wanted) for rcls, rval in rec["values"]):
                    return False
    if query["keywords"] and not ignore_keywords:
        for word in query["keywords"]:
            if not any(word in kw for kw in rec["keywords"]) and word not in rec["text_norm"]:
                return False
    if query["phrases"] and not ignore_phrases:
        for phrase in query["phrases"]:
            if phrase not in rec["text_compact"]:
                return False
    return True


def _describe(query):
    parts = []
    value_texts = []
    for cls, val in query["values"]:
        value_texts.append(format_value(cls, val))
    if value_texts:
        parts.append(" / ".join(dict.fromkeys(value_texts)))
    for kind in sorted(query["kinds"], key=lambda x: list(KIND_CN).index(x) if x in KIND_CN else 99):
        if kind in ("other",) and query["kinds"] != {"other"}:
            continue
        parts.append(KIND_CN.get(kind, kind))
    display = {
        "p沟道": "P沟道", "n沟道": "N沟道", "rgb": "RGB", "esd": "ESD", "tvs": "TVS",
        "ldo": "LDO", "eeprom": "EEPROM", "type-c": "Type-C", "fpc": "FPC",
        "wafer": "WAFER", "can": "CAN", "lora": "LoRa", "pico": "Pico",
        "luckfox": "Luckfox", "dc-dc": "DC-DC", "xt30": "XT30",
        "gh1.25": "GH1.25", "ph2.0": "PH2.0", "sh1.0": "SH1.0",
    }
    shown = set()
    for kw in sorted(query["keywords"]):
        if kw in ("温度", "湿度") and "温湿度" in query["keywords"]:
            continue
        if kw in display:
            parts.append(display[kw])
            shown.add(kw)
    for kw in sorted(query["keywords"]):
        if kw in display or kw in ("温度", "湿度", "开关", "稳压"):
            continue
        parts.append(kw)
    for pkg in query["packages"]:
        parts.append(pkg)
    for loc in query["locations"]:
        parts.append("库位 " + loc)
    for phrase in query["phrases"]:
        parts.append(phrase)
    for part in query["parts"]:
        parts.append(part.upper())
    seen = set()
    unique = []
    for item in parts:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return "、".join(unique)


def format_value(cls, value):
    if cls == "R":
        if value >= 1e6:
            return _fmt_num(value / 1e6) + "MΩ"
        if value >= 1e3:
            return _fmt_num(value / 1e3) + "kΩ"
        if 0 < value < 1:
            return _fmt_num(value * 1e3) + "mΩ"
        return _fmt_num(value) + "Ω"
    if cls == "C":
        if value >= 1e-3:
            return _fmt_num(value / 1e-3) + "mF"
        if value >= 1e-6:
            return _fmt_num(value / 1e-6) + "uF"
        if value >= 1e-9:
            return _fmt_num(value / 1e-9) + "nF"
        return _fmt_num(value / 1e-12) + "pF"
    if cls == "L":
        if value >= 1e-3:
            return _fmt_num(value / 1e-3) + "mH"
        if value >= 1e-6:
            return _fmt_num(value / 1e-6) + "uH"
        if value >= 1e-9:
            return _fmt_num(value / 1e-9) + "nH"
        return _fmt_num(value) + "H"
    if cls == "F":
        if value >= 1e9:
            return _fmt_num(value / 1e9) + "GHz"
        if value >= 1e6:
            return _fmt_num(value / 1e6) + "MHz"
        if value >= 1e3:
            return _fmt_num(value / 1e3) + "kHz"
        return _fmt_num(value) + "Hz"
    if cls == "V":
        return _fmt_num(value / 1e-3) + "mV" if value < 1 else _fmt_num(value) + "V"
    if cls == "I":
        return _fmt_num(value / 1e-3) + "mA" if value < 1 else _fmt_num(value) + "A"
    if cls == "P":
        return _fmt_num(value / 1e-3) + "mW" if value < 1 else _fmt_num(value) + "W"
    return str(value)


def _primary_class(query):
    classes = [c for c, _ in query["values"]]
    for cls in ("R", "C", "L", "F"):
        if cls in classes:
            return cls
    return None


def _kind_class(kinds):
    if kinds & {"resistor"}:
        return "R"
    if kinds & {"capacitor"}:
        return "C"
    if kinds & {"inductor"}:
        return "L"
    if kinds & {"crystal"}:
        return "F"
    return None


def _brief(rec):
    """给纯型号档案补一个简短说明，方便语音结果里确认推断出的类别和参数。"""
    kinds = rec["kinds"]
    kws = rec["keywords"]

    def val(cls):
        return next((v for c, v in rec["values"] if c == cls), None)

    def value_text(cls, unit_kind):
        v = val(cls)
        return format_value(cls, v) + " " if v is not None else ""

    if "resistor" in kinds and "热敏" in kws:
        return value_text("R", "resistor") + "热敏电阻"
    if "resistor" in kinds:
        return value_text("R", "resistor") + "电阻"
    if "capacitor" in kinds:
        return value_text("C", "capacitor") + "电容"
    if "inductor" in kinds:
        return value_text("L", "inductor") + "电感"
    if "ferrite" in kinds:
        return "磁珠"
    if "devboard" in kinds:
        prefix = "FPGA " if "fpga" in kinds else ("LoRa " if "lora" in kws else "")
        return prefix + "开发板"
    if "fpga" in kinds:
        return "FPGA"
    if "mcu" in kinds:
        return "单片机"
    if "memory" in kinds:
        return "EEPROM 存储芯片" if "eeprom" in kws else "存储芯片"
    if "driver" in kinds:
        if "电机驱动" in kws:
            return "电机驱动芯片"
        if "栅极驱动" in kws:
            return "栅极驱动芯片"
        if "LED驱动" in kws:
            return "LED 驱动芯片"
        return "驱动芯片"
    if "power" in kinds:
        if "ldo" in kws:
            return "LDO 电源芯片"
        if "升压" in kws:
            return "升压电源芯片"
        if "降压" in kws:
            return "降压电源芯片"
        if "dc-dc" in kws:
            return "DC-DC 电源芯片"
        return "电源芯片"
    if "logic" in kinds:
        return "缓冲器" if "缓冲" in kws else "逻辑芯片"
    if "opamp" in kinds:
        return "运放"
    def max_voltage():
        vs = [v for c, v in rec["values"] if c == "V"]
        return max(vs) if vs else None

    if "mosfet" in kinds:
        prefix = "P沟道 " if "p沟道" in kws else ("N沟道 " if "n沟道" in kws else "")
        v = max_voltage()
        return (format_value("V", v) + " " if v is not None else "") + prefix + "MOS管"
    if "diode" in kinds:
        prefix = ""
        for word in ("肖特基", "稳压", "开关", "快恢复"):
            if word in kws:
                prefix = word
                break
        if "tvs" in kws or "esd" in kws:
            prefix = "ESD/TVS"
        v = max_voltage()
        return (format_value("V", v) + " " if v is not None else "") + prefix + "二极管"
    if "led" in kinds:
        return "RGB LED" if "rgb" in kws else "LED"
    if "crystal" in kinds:
        return value_text("F", "crystal") + "晶振"
    if "screen" in kinds:
        return "触摸屏" if "触摸" in kws else "屏幕"
    if "camera" in kinds:
        return "摄像头"
    if "sensor" in kinds:
        if "温湿度" in kws:
            return "温湿度传感器"
        return "传感器"
    if "connector" in kinds:
        if "type-c" in kws:
            return "Type-C 连接器"
        if "fpc" in kws:
            return "FPC 连接器"
        if "wafer" in kws:
            return "WAFER 连接器"
        return "连接器"
    if "adapter" in kinds:
        return "FPC 转接板" if "fpc" in kws else "转接板"
    if "switch" in kinds:
        return "轻触按键" if "轻触" in kws else "按键/开关"
    if "fuse" in kinds:
        return "自恢复保险丝" if "自恢复" in kws else "保险丝"
    if "motor" in kinds:
        if "无刷" in kws:
            return "无刷电机"
        if "电磁铁" in kws:
            return "电磁铁"
        return "电机"
    if "transformer" in kinds:
        return "变压器"
    if "antenna" in kinds:
        return "天线"
    if "module" in kinds:
        prefix = "CAN " if "can" in kws else ("LoRa " if "lora" in kws else "")
        return prefix + "模块"
    if "relay" in kinds:
        return "继电器"
    if "buzzer" in kinds:
        return "蜂鸣器"
    return ""


def _row_line(rec):
    line = "%s   ·   %s %s %s" % (
        rec["loc"],
        rec["name"],
        rec["pkg"] or "—",
        rec["pc"] or "—",
    )
    brief = _brief(rec)
    return line + ("   [%s]" % brief if brief else "")


def _near_value(records, query, cls):
    wanted = [v for c, v in query["values"] if c == cls]
    if not wanted:
        return []
    target = wanted[0]
    scored = []
    for rec in records:
        if query["kinds"] and not (query["kinds"] & rec["kinds"]):
            continue
        for c, v in rec["values"]:
            if c != cls or v <= 0 or target <= 0:
                continue
            distance = abs(math.log10(v / target))
            scored.append((distance, rec))
    scored.sort(key=lambda item: item[0])
    result = []
    seen = set()
    for _dist, rec in scored:
        if rec["row"].get("id") in seen:
            continue
        seen.add(rec["row"].get("id"))
        result.append(rec)
        if len(result) >= 6:
            break
    return result


def search(text, extra_terms=()):
    """返回 dict(query, rows, mode, note, total)；rows 是匹配或最接近的档案。"""
    query = infer_query(text, extra_terms)
    records = load_records()
    # 完全匹配
    exact = [r for r in records if _query_matches(r, query)]
    if exact:
        return dict(query=query, rows=exact, mode="exact", note="", total=len(exact))
    # 三极管不存在时按 MOS 管推断
    if "transistor" in query["kinds"]:
        q2 = dict(query)
        q2["kinds"] = {"mosfet"} | (set(query["kinds"]) - {"transistor"})
        exact2 = [r for r in records if _query_matches(r, q2)]
        if exact2:
            return dict(query=query, rows=exact2, mode="mos", note="库存没有三极管，按 MOS 管推断", total=len(exact2))
    # 放宽关键词
    if query["keywords"] or query["phrases"]:
        loose = [r for r in records if _query_matches(r, query, ignore_keywords=True, ignore_phrases=True)]
        if loose:
            return dict(query=query, rows=loose, mode="loose", note="放宽类别关键词", total=len(loose))
    # 放宽封装
    if query["packages"]:
        loose = [r for r in records if _query_matches(r, query, ignore_package=True)]
        if loose:
            return dict(query=query, rows=loose, mode="loose", note="放宽封装", total=len(loose))
    # 放宽非主参数（电压/电流/功率）
    primary_cls = _primary_class(query)
    if any(c in ("V", "I", "P") for c, _ in query["values"]):
        q2 = dict(query)
        q2["values"] = [(c, v) for c, v in query["values"] if c in ("R", "C", "L", "F")]
        loose = [r for r in records if _query_matches(r, q2)]
        if loose:
            return dict(query=query, rows=loose, mode="relaxed", note="已忽略电压/电流/功率条件", total=len(loose))
    # 参数值找不到时，按最接近的参数值推荐
    cls = primary_cls or _kind_class(query["kinds"])
    if cls:
        near = _near_value(records, query, cls)
        if near:
            return dict(query=query, rows=near, mode="near", note="参数最接近", total=len(near))
    # 直接按类别给相近结果
    if query["kinds"]:
        loose = [r for r in records if query["kinds"] & r["kinds"]]
        if loose:
            return dict(query=query, rows=loose, mode="loose", note="只能按类别列出", total=len(loose))
    return dict(query=query, rows=[], mode="none", note="", total=0)


def archive(term):
    term=term.strip()[:180]
    if not term:
        return core.listing(),"全部档案"
    result=search(term)
    rows=[rec["row"] for rec in result["rows"]]
    q=result["query"]
    if not any(q[k] for k in ("kinds","values","packages","parts","locations","keywords","phrases")) or result["mode"]!="exact":
        direct=[x for x in core.listing() if term.casefold() in
                " ".join(str(x.get(k) or "") for k in ("name","loc","pkg","pc")).casefold()]
        if direct or not any(q[k] for k in ("kinds","values","packages","parts","locations")):
            return direct,"档案搜索"
    return rows,("精确匹配" if result["mode"]=="exact" else "近似匹配 · "+result["note"]) if rows else "未找到"


def _is_ambiguous_eia(query):
    return bool(query.get("eia"))


def reply(text, extra_terms=()):
    """本地解析并回答查元器件；不是查元件时返回 None。"""
    if not is_parts_query(text):
        return None
    raw_low = normalize_text(text).lower()
    # 选型/替代/用途这类需要在库存之间做推理的问法交给 DeepSeek，避免只返回字面匹配。
    if any(w in raw_low for w in ("替代", "代替", "推荐", "哪个好", "哪种好", "怎么选", "选型")):
        return None
    if any(w in raw_low for w in ("能驱动", "能控制", "用于", "适合", "用来", "做主控", "当主控", "做电源", "做驱动", "驱动电机", "控制电机")):
        if not (extract_values(text) or extract_bridge_units(text) or extract_packages(text) or extract_part_tokens(text)):
            return None
    query = infer_query(text, extra_terms)
    # 纯参数/封装/型号也可以查；但完全没条件时交给 LLM 追问。
    has_filter = bool(
        query["kinds"] or query["values"] or query["packages"] or query["parts"]
        or query["locations"] or query["keywords"] or query["phrases"]
    )
    if not has_filter:
        return None
    # 未识别的残留中文短语（如把“十K”识别成“石凯”）交给 LLM 推断。
    if query["phrases"] and not query["values"] and not query["packages"] and not query["parts"]:
        all_text = " ".join(r["text_compact"] for r in load_records())
        if all(phrase not in all_text for phrase in query["phrases"]):
            return None
    result = search(text, extra_terms)
    rows = result["rows"]
    desc = _describe(query)
    if result["mode"] == "exact":
        head = "按 %s 查找，共 %d 条" % (desc or "库存", result["total"])
        if result["total"] > 12:
            head += "，先列前 12 条"
        lines = [_row_line(r) for r in rows[:12]]
        return head + "：\n" + "\n".join(lines)
    if result["mode"] == "mos":
        head = "没有三极管；按 MOS 管推断，找到 %d 条" % result["total"]
        return head + "：\n" + "\n".join(_row_line(r) for r in rows[:12])
    if result["mode"] == "near":
        head = "没有 %s；%s：" % (desc, result["note"])
        return head + "\n" + "\n".join(_row_line(r) for r in rows[:6])
    if result["mode"] == "none":
        return "库存里没有找到 %s。" % (desc or "匹配的元器件")
    head = "按 %s 查找没有完全匹配；%s%s：" % (
        desc or "相关条件", result["note"], "，找到 %d 条" % result["total"] if result["total"] else ""
    )
    return head + "\n" + "\n".join(_row_line(r) for r in rows[:12])


COMPONENT_EXTRAS = (
    "lcd", "oled", "tft", "wafer", "can", "lora", "pico", "luckfox",
    "正点原子", "野火", "无名科技", "地阔星", "天猛星", "地猛星", "天空星", "衡山派",
    "gh1.25", "ph2.0", "sh1.0", "xt30", "fpc", "排阻", "降压", "升压", "dc-dc", "dcdc",
    "p沟道", "n沟道", "沟道", "发光管", "快恢复", "保险", "wafer", "共阳", "共阴",
    "无刷", "水泥", "色环", "采样", "触摸", "触摸屏", "屏", "光敏", "压敏", "ips",
)


def is_parts_query(text):
    """判断是否在查库存/元器件；避免抢走天气、日程、设备温度和知识问答。"""
    raw = normalize_text(text or "")
    low = raw.lower()
    if not low.strip():
        return False
    starts_search = bool(re.match(
        r"^(?:帮我|帮忙|请|麻烦|给我|我想|我要)?\s*(?:找|查|搜|看看|看下|有没有|还有|列出|库存)",
        low,
    ))
    has_verb = any(v in low for v in SEARCH_VERBS)
    has_action = any(v in low for v in OTHER_ACTIONS)
    has_component = any(v in low for v in COMPONENT_NOUNS) or any(v in low for v in COMPONENT_EXTRAS)
    values = extract_values(raw)
    bridges = extract_bridge_units(raw)
    eia = _eia_codes(raw)
    has_value = bool(values) or bool(bridges) or bool(eia)
    has_pkg = bool(extract_packages(raw))
    has_loc = bool(extract_locations(raw))
    parts = extract_part_tokens(raw, extract_packages(raw) if has_pkg else None, extract_locations(raw) if has_loc else None)
    has_part = bool(parts)
    has_brand = any(v in low for v in BRAND_WORDS)
    has_explain = any(v in low for v in EXPLAIN_WORDS)
    # “电阻是什么”“怎么测电阻”“SS24有什么区别”这类知识问答交给 DeepSeek。
    if has_explain:
        return False
    if has_action and not starts_search:
        return False
    if has_component:
        return True
    if has_part or has_brand:
        return True
    if starts_search and (has_value or has_pkg or has_loc):
        return True
    if bool(re.search(r"(?<![0-9])(?:0201|0402|0603|0805|1206|2512|3225)(?![0-9])", low)):
        return True
    if has_pkg or has_loc:
        return True
    if any(c in {"R", "C", "L", "F"} for c, _ in values) or bridges or eia:
        return True
    return False
