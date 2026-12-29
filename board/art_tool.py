"""离线 PNG 校验与动作图拼装工具，只依赖 Python 3 和 Pillow。"""

import argparse
import json
from theme_profile import validate_theme
from pathlib import Path
from PIL import Image
from artwork import ACTIONS, normalize


def pack(root, out):
    """把 root/<动作>/<帧号>.png 拼成一张 8×6 动作图并校验。"""
    sheet = None
    for row, name in enumerate(ACTIONS):
        for col in range(8):
            src = root / name / ("%02d.png" % col)
            with Image.open(src, formats=["PNG"]) as frame:
                if frame.size not in ((64, 64), (128, 128)) or getattr(
                    frame, "is_animated", False
                ):
                    raise ValueError(
                        str(src) + " 必须是 64 或 128 像素的正方形静态 PNG"
                    )
                n = frame.width
                if sheet is None:
                    sheet = Image.new("RGBA", (8 * n, 6 * n))
                if n * 8 != sheet.width:
                    raise ValueError(str(src) + " 尺寸不一致")
                sheet.paste(frame.convert("RGBA"), (n * col, n * row))

    # 先保存为 PNG，再交给 normalize 做尺寸、透明通道等统一校验。
    from io import BytesIO

    buf = BytesIO()
    sheet.save(buf, "PNG")
    data = normalize("pet", buf.getvalue())
    # "xb" 保证不会悄悄覆盖已有输出文件。
    with out.open("xb") as f:
        f.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    # 子命令 theme：校验解压后的主题目录。
    profile = commands.add_parser("theme")
    profile.add_argument("path", type=Path)
    # 子命令 check：校验单张背景或动作图。
    check = commands.add_parser("check")
    check.add_argument("kind", choices=["theme", "pet"])
    check.add_argument("path", type=Path)
    # 子命令 pack：把逐帧 PNG 合并成动作图。
    build = commands.add_parser("pack")
    build.add_argument("folder", type=Path)
    build.add_argument("path", type=Path)

    args = parser.parse_args()
    try:
        if args.command == "theme":
            manifest = args.path / "theme.json"
            if manifest.stat().st_size > 4096:
                raise ValueError("theme.json 超过 4096 字节")
            validate_theme(json.loads(manifest.read_text(encoding="utf-8-sig")))
            normalize("theme", (args.path / "background.png").read_bytes())
        elif args.command == "pack":
            pack(args.folder, args.path)
        else:
            normalize(args.kind, args.path.read_bytes())
    except (ValueError, OSError) as e:
        parser.error(str(e))
    print("OK", args.path)
