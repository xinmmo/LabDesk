"""Both transports use the on-disk partial length as the acknowledgement."""
import base64
import hashlib
import os
import re
import shutil
import threading
from core import DATA

ROOT=DATA/"资料"
EXT={".pdf",".png",".jpg",".jpeg",".txt",".md",".markdown"}
mutex=threading.Lock()
LIMIT=128*1024*1024

def checksum(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(262144), b""):
            h.update(block)
    return h.hexdigest()

def receive(p):
    try:
        with mutex:
            return accept(p)
    except (KeyError,TypeError,AttributeError,ValueError,OverflowError):
        return {"error":"文件或分块无效"}
    except OSError:
        return {"error":"板端存储不可用"}

def accept(p):
    name,digest,size=p["name"],p["sha"],p["size"]
    if (not re.fullmatch("[a-f0-9]{64}",digest) or type(size)!=int or not 0<size<=LIMIT
            or not name.isprintable() or name.startswith(".") or len(name.encode())>180
            or "/" in name or "\\" in name or (ROOT/name).suffix.lower() not in EXT):
        raise ValueError
    ROOT.mkdir(exist_ok=True)
    dest=ROOT/name
    temp=ROOT/("."+digest+".part")
    if temp.is_symlink() or dest.is_symlink():
        raise ValueError
    if dest.exists():
        if dest.stat().st_size==size and checksum(dest)==digest:
            return dict(offset=size,done=True)
        return dict(error="存在同名资料，请重命名后发送")
    offset=temp.stat().st_size if temp.exists() else 0
    if offset<size and p.get("at")==offset:
        data=base64.b64decode(p["data"], validate=True)
        if not 0<len(data)<=262144 or offset+len(data)>size:
            raise ValueError
        if shutil.disk_usage(ROOT).free<size-offset+16*1024*1024:
            return dict(error="板端空间不足")
        with temp.open("ab") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        offset+=len(data)
    if offset>=size:
        if offset!=size or checksum(temp)!=digest:
            temp.unlink()
            return dict(error="校验失败，请重新发送")
        temp.rename(dest)
        return dict(offset=size,done=True)
    return dict(offset=offset)
