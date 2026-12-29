"""带版本记录的外观覆盖层。内置背景和程序绘制的宠物不允许修改。"""

import base64
import json
import re

from theme_profile import validate_theme
from core import db, lock, get, put
from artwork import normalize

# 内置主题和宠物，ID 0–4 分别对应下面的名称。
THEMES = ["深色科技", "像素复古", "极简", "赛博朋克", "日系治愈"]
PETS = ["橘猫", "黑猫", "奶牛猫", "机器猫", "小狐狸"]

# 自建风格/宠物的原始素材和每次上传的修订素材都保存在 SQLite 中。
with lock, db:
    db.execute(
        """CREATE TABLE IF NOT EXISTS pet_profiles(
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE COLLATE NOCASE,
 original BLOB NOT NULL)"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS theme_profiles(
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE COLLATE NOCASE,
 profile TEXT NOT NULL, original BLOB NOT NULL)"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS artwork(
 kind TEXT, slot INTEGER, current BLOB, previous BLOB,
 revision INTEGER NOT NULL, undo INTEGER NOT NULL, PRIMARY KEY(kind,slot))"""
    )


def theme_names():
    """返回 {位置 ID: 显示名称}，包含内置主题和自建主题。"""
    with lock:
        names = dict(enumerate(THEMES))
        names.update(
            (r[0] + 4, r[1])
            for r in db.execute("select id,name from theme_profiles order by id")
        )
        return names


def pet_names():
    """返回 {位置 ID: 显示名称}，包含内置宠物和自建宠物。"""
    with lock:
        names = dict(enumerate(PETS))
        names.update(
            (r[0] + 4, r[1])
            for r in db.execute("select id,name from pet_profiles order by id")
        )
        return names


def create_pet(data):
    """校验并保存一只自建宠物，返回最新目录和新建的槽位。"""
    name = data.get("name")
    if (
        not isinstance(name, str)
        or not re.fullmatch(
            r"[\u4e00-\u9fffA-Za-z0-9][\u4e00-\u9fffA-Za-z0-9 _-]{0,9}", name
        )
        or name != name.strip()
    ):
        raise ValueError("宠物名需 1–10 个字符，以汉字、字母或数字开头")

    encoded = data.get("png")
    if not isinstance(encoded, str):
        raise ValueError("缺少宠物动作图")
    image = normalize("pet", base64.b64decode(encoded, validate=True))

    with lock, db:
        # 名称不区分大小写做重复检查。
        if name.casefold() in {s.casefold() for s in pet_names().values()}:
            raise ValueError("已有同名宠物，请更换名称")
        slot = (
            db.execute(
                "insert into pet_profiles(name,original) values(?,?)", (name, image)
            ).lastrowid
            + 4
        )
    return dict(catalog(), created=slot)


def profile(slot):
    """读取自建主题的配置；内置主题返回 None。"""
    if slot < 5:
        return None
    with lock:
        row = db.execute(
            "select profile from theme_profiles where id=?", (slot - 4,)
        ).fetchone()
        return json.loads(row[0]) if row else None


def create_theme(data):
    """校验并保存一个自建风格，返回最新目录和新建的槽位。"""
    spec = validate_theme(data.get("profile"))
    encoded = data.get("png")
    if not isinstance(encoded, str):
        raise ValueError("缺少主题背景")
    image = normalize("theme", base64.b64decode(encoded, validate=True))

    with lock, db:
        # 风格名称与宠物一样不区分大小写。
        if spec["name"].casefold() in {s.casefold() for s in theme_names().values()}:
            raise ValueError("已有同名风格，请更换名称")
        cur = db.execute(
            "insert into theme_profiles(name,profile,original) values(?,?,?)",
            (spec["name"], json.dumps(spec, ensure_ascii=False), image),
        )
        slot = cur.lastrowid + 4
    return dict(catalog(), created=slot)


def version(kind, slot):
    """返回某个自建风格/宠物当前的修订号，内置项恒为 0。"""
    if slot < 5:
        return 0
    with lock:
        row = db.execute(
            "select revision from artwork where kind=? and slot=?", (kind, slot)
        ).fetchone()
        return row[0] if row else 0


def read(kind, slot):
    """读取当前使用的素材数据；没有单独覆盖时回退到创建时的原始素材。"""
    if slot < 5:
        return None
    with lock:
        row = db.execute(
            "select current from artwork where kind=? and slot=?", (kind, slot)
        ).fetchone()
        if row and row[0]:
            return row[0]
        table = "theme_profiles" if kind == "theme" else "pet_profiles"
        original = db.execute(
            "select original from " + table + " where id=?", (slot - 4,)
        ).fetchone()
        return original[0] if original else None


def catalog():
    """生成上位机外观页需要的完整目录，包含当前选中项和可撤销状态。"""
    with lock:
        result = {}
        for kind, labels in [("theme", theme_names()), ("pet", pet_names())]:
            items = []
            for i, label in labels.items():
                r = db.execute(
                    "select revision, current is not null, undo from artwork "
                    "where kind=? and slot=?",
                    (kind, i),
                ).fetchone()
                rev, custom, undo = (r if i >= 5 else None) or (0, 0, 0)
                items.append(
                    dict(
                        id=i,
                        label=label,
                        builtin=i < 5,
                        revision=rev,
                        custom=bool(custom),
                        undo=bool(undo),
                    )
                )
            result[kind] = dict(active=get(kind, 0), slots=items)
        return result


def change(data):
    """处理外观页的新建、切换、上传画面、恢复原图和撤销操作。"""
    kind, slot, op = data.get("kind"), data.get("slot"), data.get("op")
    if op == "create" and kind == "theme":
        return create_theme(data)
    if op == "create" and kind == "pet":
        return create_pet(data)

    # 除新建操作外，类型和槽位都必须先通过校验。
    if kind not in ("theme", "pet") or type(slot) != int or slot not in (
        theme_names() if kind == "theme" else pet_names()
    ):
        raise ValueError("请选择有效位置")

    if op == "activate":
        put(kind, slot)
        return catalog()

    # 内置项只读，只有自建项可以上传、恢复或撤销素材。
    if slot < 5:
        raise ValueError("内置风格与宠物只读，请新建")

    if op == "upload":
        encoded = data.get("png")
        if not isinstance(encoded, str):
            raise ValueError("未选择 PNG")
        image = normalize(kind, base64.b64decode(encoded, validate=True))
    elif op == "reset":
        image = None
    elif op != "undo":
        raise ValueError("不支持此操作")

    with lock, db:
        rev = version(kind, slot)
        # 修订号用来防止两个客户端互相覆盖对方的更新。
        if data.get("revision") != rev:
            raise ValueError("素材已被更新，请重新打开外观页")

        if op == "undo":
            c = db.execute(
                "update artwork set current=previous, previous=NULL, "
                "revision=revision+1, undo=0 "
                "where kind=? and slot=? and undo=1",
                (kind, slot),
            )
            if not c.rowcount:
                raise ValueError("没有可撤销的更新")
        else:
            prior = db.execute(
                "select current from artwork where kind=? and slot=?", (kind, slot)
            ).fetchone()
            db.execute(
                "insert or replace into artwork values(?,?,?,?,?,1)",
                (kind, slot, image, prior[0] if prior else None, rev + 1),
            )
    return catalog()
