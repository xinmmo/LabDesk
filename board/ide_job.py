"""One unprivileged job launched via SSH in its own systemd user unit."""
import os,sys,time,subprocess,signal,selectors
from pathlib import Path

LIMIT=512*1024

def main(job,source,keep):
    root=Path.home()/".local/state/labdesk-jobs"/job
    source=Path(source)
    def status(text):
        tmp=root/"next"
        tmp.write_text(text)
        tmp.replace(root/"state")
    def reason():
        if (root/"stop").exists():return "用户停止"
        if not keep and time.monotonic()-lease[0]>15:return "连接超时，已停止"
        return ""
    lease=[time.monotonic(),None]
    def execute(args):
        if reason():return reason()
        child=subprocess.Popen(args,cwd=source.parent,stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
        with selectors.DefaultSelector() as sel,child.stdout:
            sel.register(child.stdout,selectors.EVENT_READ)
            while True:
                tick=(root/"pulse").stat().st_mtime_ns
                if tick!=lease[1]:lease[:]=time.monotonic(),tick
                why=reason()
                if why:
                    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGKILL):
                        try:os.killpg(child.pid,sig)
                        except ProcessLookupError:break
                        try:child.wait(timeout=1)
                        except subprocess.TimeoutExpired:pass
                    child.wait()
                    return why
                if sel.get_map():
                    if sel.select(.2):
                        data=os.read(child.stdout.fileno(),32768)
                        if data:
                            with (root/"log").open("ab") as f:
                                f.write(data)
                                if f.tell()>LIMIT:
                                    f.close()
                                    (root/"log").replace(root/"previous")
                            continue
                        sel.unregister(child.stdout)
                else:time.sleep(.1)
                if child.poll() is not None and not sel.get_map():return child.returncode
    try:
        ext=source.suffix
        if ext in (".c",".cpp",".cc",".cxx"):
            status("编译中")
            binary=str(root/"app")
            code=execute(["gcc" if ext==".c" else "g++","-Wall",str(source),"-o",binary])
            if code:
                status(code if isinstance(code,str) else "编译失败 · %d"%code)
                return
            command=[binary]
        else:
            command={".py":["python3","-u"],".sh":["bash"]}[ext]+[str(source)]
        status("运行中")
        result=execute(command)
        status(result if isinstance(result,str) else "已结束 · %d"%result)
    except Exception as exc:
        status("失败 · "+str(exc)[:200])

if __name__=="__main__":
    if sys.argv[4:]==["1"]:
        runtime="/run/user/"+str(os.getuid())
        os.environ.update(DISPLAY=":0",XDG_RUNTIME_DIR=runtime,DBUS_SESSION_BUS_ADDRESS="unix:path="+runtime+"/bus")
        if Path(runtime+"/gdm/Xauthority").exists():
            os.environ["XAUTHORITY"]=runtime+"/gdm/Xauthority"
    else:
        for key in ("DISPLAY","WAYLAND_DISPLAY"):os.environ.pop(key,None)
    main(sys.argv[1],sys.argv[2],sys.argv[3]=="1")
