"""Loopback-to-Unix transport inside a network_mode=none task container."""
import argparse
import select
import socket
import socketserver


def serve(socket_path, port):
    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as remote:
                remote.connect(socket_path)
                peers = [self.request, remote]
                while peers:
                    readable, _, _ = select.select(peers, [], [], 600)
                    if not readable:
                        return
                    for source in readable:
                        data = source.recv(65536)
                        target = remote if source is self.request else self.request
                        if not data:
                            return
                        target.sendall(data)

    class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
        daemon_threads = True

    with Server(('127.0.0.1', port), Handler) as server:
        server.serve_forever()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--socket', required=True)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    serve(args.socket, args.port)
