"""Check the local reference socket without creating a model session."""
import json
import os
import socket


with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
    client.settimeout(5)
    client.connect(os.environ.get("ORACLE_SOCKET", "/run/oracle/oracle.sock"))
    client.sendall(b'{"op":"info"}\n')
    with client.makefile("rb") as response:
        reply = json.loads(response.readline(1 << 20))
    if reply.get("ok") is not True:
        raise SystemExit("reference socket is not ready")
