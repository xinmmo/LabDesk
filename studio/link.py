"""Transport and file operations for one paired LabDesk."""
import hashlib,json,os,posixpath as pp,shlex,socket,time,uuid
from pathlib import Path
import paramiko
import sys
from identity import request

HERE=Path(__file__).resolve().parent
BASE=Path(os.environ.get("LOCALAPPDATA",Path.home()))/"LabDesk"/"Developer"
BASE.mkdir(parents=True,exist_ok=True)
APP_DIR=Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else HERE
def settings_file(name):
    override = APP_DIR / name
    return override if override.is_file() else HERE / name

CONFIG=json.loads(settings_file("board.json").read_text("utf8"))
ACTIVE={"等待启动","编译中","运行中"}

def digest(data):
    return hashlib.sha256(data).digest()

def read(sftp,path,limit=4*1024*1024):
    with sftp.open(path,"rb") as f:
        if f.stat().st_size>limit:raise ValueError("文件过大，请使用下载")
        return f.read(limit+1)

def write(sftp,path,data,expected=None):
    tmp=pp.join(pp.dirname(path),".labdesk-"+uuid.uuid4().hex)
    try:
        with sftp.open(tmp,"wb") as f:
            f.set_pipelined(True)
            f.write(data)
        if expected is None:
            sftp.rename(tmp,path)
        else:
            if digest(read(sftp,path))!=expected:
                raise ValueError("远端文件已改变，请另存或重新打开")
            sftp.chmod(tmp,sftp.stat(path).st_mode&0o777)
            sftp.posix_rename(tmp,path)
    except Exception:
        try:sftp.remove(tmp)
        except OSError:pass
        raise
    return digest(data)

class Link:
    def __init__(self,host="",bt=False,display=True,notify=lambda code:None):
        self.client=paramiko.SSHClient()
        hosts = settings_file("hosts")
        self.client.load_host_keys(str(hosts))
        if "labdesk-rk" not in self.client.get_host_keys():
            raise ValueError("请先在 hosts 中配置已核验的板端 SSH 主机公钥")
        if bt and not CONFIG["radio"]:
            raise ValueError("请在 board.json 中填写板端蓝牙地址")
        self.sock=None
        try:
            if bt:
                self.sock=socket.socket(socket.AF_BLUETOOTH,socket.SOCK_STREAM,socket.BTPROTO_RFCOMM)
                self.sock.settimeout(12)
                self.sock.connect((CONFIG["radio"],23))
            else:
                self.sock=socket.create_connection((host,8766),7)
            pkey=request(self.sock,notify)
            self.client.connect("labdesk-rk",sock=self.sock,username=CONFIG["user"],
                    pkey=pkey,timeout=12,
                    banner_timeout=12,auth_timeout=12,look_for_keys=False,allow_agent=False)
            self.client.get_transport().set_keepalive(4)
            self.fs=self.files()
            self.home=self.fs.normalize(".")
            self.jobs=pp.join(self.home,".local/state/labdesk-jobs")
            self.shell=self.new_shell(display)
        except Exception:
            self.close()
            raise

    def new_shell(self,display):
        shell=self.client.invoke_shell(term="xterm",width=90,height=26)
        shell.settimeout(5)
        shell.sendall(b"export DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/$(id -u); if [ -f \"$XDG_RUNTIME_DIR/gdm/Xauthority\" ]; then export XAUTHORITY=\"$XDG_RUNTIME_DIR/gdm/Xauthority\"; fi; export DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus\n" if display else b"unset DISPLAY WAYLAND_DISPLAY\n")
        return shell

    def files(self):
        s=self.client.open_sftp()
        s.get_channel().settimeout(12)
        return s

    def close(self):
        self.client.close()
        if self.sock:self.sock.close()

    def command(self,args):
        _,out,err=self.client.exec_command(shlex.join(args),timeout=12)
        result=out.read().decode(errors="replace")
        error=err.read().decode(errors="replace")
        if out.channel.recv_exit_status():raise RuntimeError(error or "执行失败")
        return result

    def run(self,source,data,keep,job,display=True):
        ext=pp.splitext(source)[1]
        if ext not in (".py",".sh",".c",".cpp",".cc",".cxx"):
            raise ValueError("请选择 Python、Shell、C 或 C++ 单文件")
        root=pp.join(self.jobs,job)
        self.command(["mkdir","-p","-m","700",root])
        path=pp.join(root,"source"+ext)
        write(self.fs,path,data)
        write(self.fs,root+"/pulse",b"1")
        write(self.fs,root+"/state","等待启动".encode())
        try:
            self.command(["systemd-run","--user","--collect","--unit=labdesk-"+job,
                          "--property=KillMode=control-group","--property=UMask=0077",
                          "/usr/bin/python3",self.home+"/LabDesk/ide_job.py",job,path,str(int(keep)),str(int(display))])
        except RuntimeError:
            self.fs.remove(root+"/state")
            raise

    def poll(self,sftp,job,pulse=True):
        root=pp.join(self.jobs,job)
        state=read(sftp,root+"/state",2048).decode()
        if pulse and state in ACTIVE:sftp.utime(root+"/pulse",None)
        return state

    def stop(self,job):
        with self.files() as fs:
            with fs.open(self.jobs+"/"+job+"/stop","wb"):pass
