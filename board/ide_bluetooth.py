"""Dedicated encrypted RFCOMM transport to the local OpenSSH server."""
import socket,selectors,sys
from contextlib import closing

def forward(radio):
    with socket.create_connection(("127.0.0.1",22),5) as ssh, selectors.DefaultSelector() as sel:
        radio.settimeout(20)
        ssh.settimeout(20)
        sel.register(radio,selectors.EVENT_READ,ssh)
        sel.register(ssh,selectors.EVENT_READ,radio)
        while True:
            for key,_ in sel.select():
                data=key.fileobj.recv(8192)
                if not data:return
                key.data.sendall(data)

def serve(peer):
    with socket.socket(socket.AF_BLUETOOTH,socket.SOCK_STREAM,socket.BTPROTO_RFCOMM) as server:
        server.setsockopt(274,4,bytes([2,0]))  # SOL_BLUETOOTH, BT_SECURITY_MEDIUM
        server.bind(("00:00:00:00:00:00",23))
        server.listen(1)
        while True:
            conn,address=server.accept()
            with closing(conn):
                if address[0].upper()!=peer.upper():continue
                try:forward(conn)
                except OSError:pass

if __name__=="__main__":serve(sys.argv[1])
