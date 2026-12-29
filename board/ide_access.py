"""A physical confirmation gates each LabDesk SSH session."""
import base64,datetime,hashlib,os,re,socket,subprocess,threading,time
from pathlib import Path
import json
import sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_ssh_public_key
from ide_bluetooth import forward

gate=threading.Lock()
slots=threading.BoundedSemaphore(8)
keys=Path.home()/".ssh/authorized_keys"

def revoke(line):
    with gate:
        data=keys.read_bytes()
        if line not in data:return
        tmp=keys.with_name("labdesk-"+os.urandom(8).hex())
        with tmp.open("xb") as f:f.write(data.replace(line,b""))
        tmp.replace(keys)

def approve(c,address,bt):
    c.settimeout(6)
    if bt:
        info=subprocess.check_output(["bluetoothctl","info",address],env=dict(os.environ,LC_ALL="C"),timeout=4)
        if b"Paired: yes" not in info:return
    challenge=os.urandom(32)
    c.sendall(challenge)
    with c.makefile("rb",buffering=0) as f:
        req=f.readline(350).decode("ascii").strip().split()
    if len(req)!=3:return
    name,pub,sig=req
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,48}",name):return
    key=load_ssh_public_key(("ssh-ed25519 "+pub).encode())
    if not isinstance(key,Ed25519PublicKey):return
    key.verify(base64.b64decode(sig,validate=True),b"LabDesk-v1:"+challenge+name.encode())
    code=hashlib.sha256(challenge+pub.encode()).hexdigest()[:8].upper()
    if not gate.acquire(False):
        c.sendall(b"BUSY\n")
        return
    try:
        source=("蓝牙  " if bt else "网络  ")+address
        env=dict(os.environ)
        env.setdefault("DISPLAY", ":0")
        gdm_xauthority = Path(f"/run/user/{os.getuid()}/gdm/Xauthority")
        if gdm_xauthority.is_file():
            env.setdefault("XAUTHORITY", str(gdm_xauthority))
        subprocess.run(["xset","s","reset"],env=env,timeout=3)
        result=subprocess.run([sys.executable, str(Path(__file__).with_name("ide_prompt.py"))],
                 input=json.dumps([name,source,code]).encode(),env=env,timeout=66)
        if result.returncode != 42:
            c.sendall(b"NO\n")
            return
        # OpenSSH 8.9 parses expiry-time in the board's local timezone.
        end=datetime.datetime.fromtimestamp(time.time()+24).strftime("%Y%m%d%H%M%S")
        line=('from="127.0.0.1",restrict,pty,expiry-time="'+end+'" ssh-ed25519 '+pub+' LabDesk-'+code+'\n').encode()
        with keys.open("ab") as f:f.write(line)
        threading.Timer(26,revoke,args=(line,)).start()
    finally:gate.release()
    c.sendall(b"OK\n")
    forward(c)

def session(c,address,bt):
    with c:
        try:approve(c,address,bt)
        except Exception as exc:print(type(exc).__name__,flush=True)
        finally:slots.release()

def listen(bt):
    with socket.socket(socket.AF_BLUETOOTH if bt else socket.AF_INET,socket.SOCK_STREAM,
                       socket.BTPROTO_RFCOMM if bt else 0) as server:
        if bt:server.setsockopt(274,4,bytes([2,0]))
        else:server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        server.bind(("00:00:00:00:00:00",23) if bt else ("0.0.0.0",8766))
        server.listen(4)
        while True:
            c,addr=server.accept()
            if slots.acquire(False):threading.Thread(target=session,args=(c,addr[0],bt),daemon=True).start()
            else:c.close()

def radio():
    while True:
        try:listen(True)
        except OSError:time.sleep(5)

if __name__=="__main__":
    os.umask(0o077)
    threading.Thread(target=radio,daemon=True).start()
    listen(False)
