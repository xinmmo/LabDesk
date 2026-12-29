"""仅在国内商城公开查询受限时运行，授权令牌留在 RK 端。"""
import getpass
import json
import os
import secrets
import webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit, parse_qs

import paramiko

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'config'


def board_host():
    """板端地址：优先环境变量，其次 config/board-host.txt，最后提示输入。"""
    host = os.environ.get('LABDESK_BOARD_HOST', '').strip()
    if host:
        return host
    file = CONFIG / 'board-host.txt'
    if file.is_file():
        for line in file.read_text('utf8').splitlines():
            if line.strip() and not line.lstrip().startswith('#'):
                return line.strip()
    return input('RK 板端 IP 或主机名：').strip()


def board_user():
    """板端桌面用户名：优先环境变量，其次 config/board-user.txt，最后提示输入。"""
    user = os.environ.get('LABDESK_BOARD_USER', '').strip()
    if user:
        return user
    file = CONFIG / 'board-user.txt'
    if file.is_file():
        for line in file.read_text('utf8').splitlines():
            if line.strip() and not line.lstrip().startswith('#'):
                return line.strip()
    return input('RK 桌面用户名：').strip()


class Callback(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        if (url.path != '/callback' or not query.get('code') or
                not secrets.compare_digest(query.get('state',[''])[0], self.server.state)):
            self.send_error(400)
            return
        self.server.reply = {k:query[k][0] for k in ('code','state')}
        self.send_response(200)
        self.send_header('Content-Type','text/plain; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write('已收到授权码。请返回 LabDesk 授权窗口查看结果。'.encode())


def main():
    host, user = board_host(), board_user()
    known = CONFIG / 'board_hosts'
    if not known.is_file():
        raise SystemExit(f'缺少已核验的主机指纹文件 {known}。'
                         '请先从板端读取 /etc/ssh/ssh_host_ed25519_key.pub，'
                         '按 known_hosts 格式写入该文件后再运行。')
    with paramiko.SSHClient() as ssh, HTTPServer(('127.0.0.1',0),Callback) as server:
        ssh.load_host_keys(str(known))
        ssh.connect(host,username=user,password=getpass.getpass('RK SSH 密码：'),
                    allow_agent=False,look_for_keys=False,timeout=10)
        stdin,stdout,_ = ssh.exec_command('cd LabDesk && python3 -u mall_auth.py',timeout=40)
        stdin.write(str(server.server_port)+'\n')
        stdin.flush()
        url = stdout.readline().strip()
        if not url.startswith('https://passport.jlc.com/oauth/authorize?'):
            raise RuntimeError('未能取得官方授权链接')
        server.state = parse_qs(urlsplit(url).query)['state'][0]
        server.timeout = 180
        print('请在浏览器核对嘉立创官方域名并授权。取消时可关闭本窗口。')
        webbrowser.open(url)
        server.handle_request()
        if not hasattr(server,'reply'):
            raise RuntimeError('授权已取消或超时')
        stdin.write(json.dumps(server.reply)+'\n')
        stdin.flush()
        if stdout.readline().strip()!='OK':
            raise RuntimeError('商城授权未完成')
        print('已授权。可点「更新资料」立即重试，或等待后台自动刷新。')


if __name__=='__main__':
    main()
