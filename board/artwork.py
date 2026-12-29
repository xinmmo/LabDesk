"""PNG 素材校验规则，板端应用和离线打包工具共用。"""

from io import BytesIO

from PIL import Image

# 宠物动作图共 6 行，每行 8 帧；这里的顺序必须与前端预览一致。
ACTIONS = ("idle", "walk", "sleep", "touch", "scan", "success")
# 单张上传素材的体积上限。
LIMIT = 4 * 1024 * 1024


def normalize(kind, raw):
    """校验 PNG，并返回去掉元数据、统一色彩格式后的 PNG 字节串。

    kind 为 theme 时要求 1280×800、完全不透明；为 pet 时要求是
    512×384 或 1024×768，且 48 个动作帧都必须同时包含透明背景和角色。
    """
    if not raw or len(raw) > LIMIT:
        raise ValueError("单个 PNG 文件不能超过 4 MiB")

    # Image.open 只读取文件头，这里同时限制格式必须是 PNG。
    try:
        with Image.open(BytesIO(raw), formats=["PNG"]) as source:
            if kind == "theme":
                if source.size != (1280, 800):
                    raise ValueError("背景必须为 1280 × 800")
            elif kind == "pet":
                if source.size not in ((512, 384), (1024, 768)):
                    raise ValueError("动作图必须为 512 × 384 或 1024 × 768")
            else:
                raise ValueError("素材类型错误")
            if getattr(source, "is_animated", False):
                raise ValueError("请使用单张 PNG，不支持 APNG")
            im = source.convert("RGBA")
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError("无法读取 PNG") from exc

    if kind == "theme":
        # 背景会铺满整个屏幕，透明像素会露出底色，因此必须全不透明。
        if im.getchannel("A").getextrema()[0] < 255:
            raise ValueError("背景必须完全不透明")
        im = im.convert("RGB")
    else:
        # 动作图按 8×6 切分为 48 帧，逐帧检查透明通道。
        alpha = im.getchannel("A")
        n = im.width // 8
        for y, action in enumerate(ACTIONS):
            for x in range(8):
                lo, hi = alpha.crop(
                    (x * n, y * n, (x + 1) * n, (y + 1) * n)
                ).getextrema()
                if lo != 0 or hi == 0:
                    raise ValueError(
                        "%s 第 %d 帧必须同时含透明像素和可见角色"
                        % (action, x + 1)
                    )

    # 去除原始 PNG 中的文本信息，避免把编辑器或来源信息带到开发板。
    im.info.clear()
    out = BytesIO()
    im.save(out, "PNG", compress_level=3)
    return out.getvalue()
