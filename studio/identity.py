"""Per-Windows-user Ed25519 identity. No portable private key."""
import ctypes as ct
import base64,hashlib,io,os,re,socket,sys
from pathlib import Path
import paramiko
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PrivateFormat,PublicFormat,NoEncryption

class Blob(ct.Structure):
    _fields_=[("n",ct.c_ulong),("data",ct.c_void_p)]

def protect(data,encrypt):
    buf=ct.create_string_buffer(data)
    src=Blob(len(data),ct.addressof(buf))
    out=Blob()
    fn=ct.windll.crypt32.CryptProtectData if encrypt else ct.windll.crypt32.CryptUnprotectData
    if not fn(ct.byref(src),None,None,None,None,1,ct.byref(out)):
        raise ct.WinError()
    try:return ct.string_at(out.data,out.n)
    finally:ct.windll.kernel32.LocalFree(ct.c_void_p(out.data))

def identity():
    folder=Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent/"keys"
    folder.mkdir(exist_ok=True)
    uid=hashlib.sha256((socket.gethostname()+"/"+os.getlogin()).encode()).hexdigest()[:16]
    path=folder/(uid+".dpapi")
    if path.exists():
        return Ed25519PrivateKey.from_private_bytes(protect(path.read_bytes(),False))
    key=Ed25519PrivateKey.generate()
    with path.open("xb") as f:
        f.write(protect(key.private_bytes(Encoding.Raw,PrivateFormat.Raw,NoEncryption()),True))
    return key

def request(sock,notify):
    key=identity()
    name=re.sub("[^a-zA-Z0-9_.-]","_",socket.gethostname())[:48] or "Windows"
    pub=key.public_key().public_bytes(Encoding.OpenSSH,PublicFormat.OpenSSH).split()[1]
    with sock.makefile("rb",buffering=0) as f:
        challenge=b""
        while len(challenge)<32:
            data=f.read(32-len(challenge))
            if not data:raise ConnectionError("未收到板端确认请求")
            challenge+=data
        sig=key.sign(b"LabDesk-v1:"+challenge+name.encode())
        sock.sendall(name.encode()+b" "+pub+b" "+base64.b64encode(sig)+b"\n")
        notify(hashlib.sha256(challenge+pub).hexdigest()[:8].upper())
        sock.settimeout(72)
        status=f.readline(16)
        if status!=b"OK\n":raise PermissionError("板端正忙" if status==b"BUSY\n" else "板端拒绝或确认超时")
        sock.settimeout(12)
    pem=key.private_bytes(Encoding.PEM,PrivateFormat.OpenSSH,NoEncryption())
    return paramiko.Ed25519Key.from_private_key(io.StringIO(pem.decode()))
