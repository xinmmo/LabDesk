"""LabDesk 主题配置 v1，离线校验工具和开发板共用。"""

import re

# 支持的五种时钟字体样式，顺序与设置页面的下拉框一致。
CLOCKS = ("bold", "mono", "regular", "italic", "serif")
# 主题必须提供的 8 个颜色字段。
COLORS = (
    "background",
    "text",
    "secondary",
    "accent",
    "onAccent",
    "card",
    "border",
    "pressed",
)


def validate_theme(value):
    """校验主题配置，合法时原样返回，否则抛出 ValueError。"""
    if not isinstance(value, dict) or set(value) != {
        "version",
        "name",
        "clock",
        "background",
        "colors",
    }:
        raise ValueError("主题字段需要 version、name、clock、background、colors")

    if (
        type(value["version"]) != int
        or value["version"] != 1
        or value["background"] != "background.png"
    ):
        raise ValueError("需要版本 1 和固定文件名 background.png")

    name = value["name"]
    # 名称 1–10 个字符，首字符不能是空格或分隔符。
    if (
        not isinstance(name, str)
        or not re.fullmatch(
            r"[\u4e00-\u9fffA-Za-z0-9][\u4e00-\u9fffA-Za-z0-9 _-]{0,9}", name
        )
        or name != name.strip()
    ):
        raise ValueError(
            "名称限 1–10 个汉字、英文字母、数字、空格、下划线或短横线，"
            "开头须为文字或数字"
        )

    if value["clock"] not in CLOCKS:
        raise ValueError("未知时钟样式")

    colors = value["colors"]
    if not isinstance(colors, dict) or set(colors) != set(COLORS):
        raise ValueError("请提供全部 8 个颜色")

    if not all(
        isinstance(c, str) and re.fullmatch("#[0-9a-fA-F]{6}", c)
        for c in colors.values()
    ):
        raise ValueError("颜色请使用 #RRGGBB")

    return value
