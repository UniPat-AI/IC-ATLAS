"""A per-trial Unix socket serving only a fixed model's inference endpoints."""

import http.client
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import socketserver
import socket
import struct
import threading
from urllib.parse import urlsplit

PATHS = frozenset(('/v1/messages', '/v1/messages/count_tokens',
                   '/v1/responses', '/v1/chat/completions'))
MAX_BODY = 64 * 1024 * 1024


def validate_request(path, body, model):
    target = urlsplit(path)
    if (target.scheme or target.netloc or target.path not in PATHS
            or target.fragment or target.query not in ('', 'beta=true')):
        raise ValueError('only fixed inference endpoints are available')
    def unique_pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate inference JSON key')
            result[key] = value
        return result
    def invalid_constant(value):
        raise ValueError('nonfinite inference JSON value')
    data = json.loads(body, object_pairs_hook=unique_pairs, parse_constant=invalid_constant)
    if not isinstance(data, dict) or data.get('model') != model:
        raise ValueError('request model does not match the trial model')
    if data.get('mcp_servers') or data.get('background'):
        raise ValueError('remote tools and background inference are disabled')
    tools = data.get('tools', [])
    if not isinstance(tools, list):
        raise ValueError('invalid tool definitions')
    def check_tools(entries):
        if not isinstance(entries, list):
            raise ValueError('invalid local tool definitions')
        for tool in entries:
            if not isinstance(tool, dict):
                raise ValueError('invalid local tool definition')
            kind = tool.get('type', 'custom')
            if kind == 'namespace':
                check_tools(tool.get('tools'))
            elif kind not in ('function', 'custom', 'local_shell'):
                raise ValueError('server-side tools are disabled')
    check_tools(tools)
    def check(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ('url', 'image_url', 'file_url') and isinstance(item, str):
                    if not item.startswith('data:'):
                        raise ValueError('remote content fetching is disabled')
                check(item)
        elif isinstance(value, list):
            for item in value:
                check(item)
    check(data)
    return target.path + ('?' + target.query if target.query else '')


class ModelProxy:
    def __init__(self, socket_path, base_url, api_key, model):
        upstream = urlsplit(base_url)
        if (upstream.scheme not in ('http', 'https') or not upstream.hostname
                or upstream.username or upstream.password or upstream.query or upstream.fragment):
            raise ValueError('model base URL must be a fixed HTTP(S) origin and path')
        if not api_key or not model:
            raise ValueError('model credentials and identity are required')
        self.socket_path = Path(socket_path)
        self.upstream, self.api_key, self.model = upstream, api_key, model
        self.requests = 0
        self.rejections = 0
        self._slots = threading.BoundedSemaphore(8)
        self._connections = set()
        self._connection_lock = threading.Lock()
        self._closed = False
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def setup(self):
                _, uid, _ = struct.unpack('3i', self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                if uid not in (0, 2000, os.getuid()):
                    raise PermissionError('Unix peer is outside this trial runtime')
                super().setup()
                with proxy._connection_lock:
                    proxy._connections.add(self.connection)

            def finish(self):
                try:
                    super().finish()
                finally:
                    with proxy._connection_lock:
                        proxy._connections.discard(self.connection)

            def log_message(self, *args):
                pass  # Bodies and credentials never enter the HTTP server log.

            def reject(self, message):
                proxy.rejections += 1
                data = json.dumps({'error': message}).encode()
                self.send_response(403)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(data)
                self.close_connection = True

            def do_POST(self):
                self.connection.settimeout(600)
                lengths = self.headers.get_all('Content-Length', [])
                if (len(lengths) != 1 or not lengths[0].isdigit()
                        or self.headers.get('Transfer-Encoding')
                        or not 0 < int(lengths[0]) <= MAX_BODY):
                    self.reject('bounded Content-Length required')
                    return
                body = self.rfile.read(int(lengths[0]))
                try:
                    path = validate_request(self.path, body, proxy.model)
                except (ValueError, UnicodeError, RecursionError) as exc:
                    self.reject(str(exc) if type(exc) is ValueError else 'invalid inference JSON')
                    return
                prefix = proxy.upstream.path.rstrip('/')
                if prefix.endswith('/v1'):
                    path = prefix + path[3:]
                else:
                    path = prefix + path
                connection_cls = (http.client.HTTPSConnection if proxy.upstream.scheme == 'https'
                                  else http.client.HTTPConnection)
                connection = connection_cls(proxy.upstream.hostname, proxy.upstream.port, timeout=600)
                with proxy._connection_lock:
                    if proxy._closed:
                        self.reject('agent model interval has ended')
                        return
                    proxy._connections.add(connection)
                headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
                           'Authorization': 'Bearer ' + proxy.api_key, 'x-api-key': proxy.api_key,
                           'anthropic-version': self.headers.get('anthropic-version', '2023-06-01'),
                           'Accept-Encoding': 'identity'}
                if self.headers.get('anthropic-beta'):
                    headers['anthropic-beta'] = self.headers['anthropic-beta']
                response_started = False
                try:
                    with proxy._slots:
                        proxy.requests += 1
                        connection.request('POST', path, body=body, headers=headers)
                        response = connection.getresponse()
                        if 300 <= response.status < 400:
                            self.reject('upstream redirects are disabled')
                            return
                        self.send_response(response.status)
                        self.send_header('Content-Type', response.getheader('Content-Type', 'application/json'))
                        for name in ('Content-Encoding', 'Retry-After'):
                            if response.getheader(name):
                                self.send_header(name, response.getheader(name))
                        self.send_header('Connection', 'close')
                        self.end_headers()
                        response_started = True
                        while chunk := response.read1(65536):
                            self.wfile.write(chunk)
                            self.wfile.flush()
                except (OSError, http.client.HTTPException):
                    if not response_started and not proxy._closed:
                        try:
                            self.send_error(502, 'fixed model upstream unavailable')
                        except OSError:
                            pass  # Client has already disconnected.
                finally:
                    self.close_connection = True
                    connection.close()
                    with proxy._connection_lock:
                        proxy._connections.discard(connection)

            def do_GET(self):
                self.reject('only inference POST is available')

            do_CONNECT = do_GET
            do_PUT = do_GET
            do_DELETE = do_GET
            do_PATCH = do_GET

        class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
            daemon_threads = True
            request_queue_size = 16

            def __init__(self, *args, **kwargs):
                self.workers = threading.BoundedSemaphore(16)
                super().__init__(*args, **kwargs)

            def server_bind(self):
                if len(os.fsencode(self.server_address)) <= 107:
                    return super().server_bind()
                # Bind in the existing mounted directory without a long sockaddr.
                directory = os.open(proxy.socket_path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
                try:
                    address = '/proc/self/fd/' + str(directory) + '/' + proxy.socket_path.name
                    if len(os.fsencode(address)) > 107:
                        raise ValueError('model socket filename exceeds the Unix socket limit')
                    self.socket.bind(address)
                finally:
                    os.close(directory)

            def process_request(self, request, client_address):
                if not self.workers.acquire(blocking=False):
                    request.close()
                    return
                try:
                    super().process_request(request, client_address)
                except BaseException:
                    self.workers.release()
                    raise

            def process_request_thread(self, request, client_address):
                try:
                    super().process_request_thread(request, client_address)
                finally:
                    self.workers.release()

        self.server = Server(str(self.socket_path), Handler)
        os.chmod(self.socket_path, 0o666)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self):
        self.thread.start()

    def close(self):
        self._closed = True
        self.server.shutdown()
        with self._connection_lock:
            connections = list(self._connections)
        for connection in connections:
            endpoint = connection if isinstance(connection, socket.socket) else connection.sock
            if endpoint is not None:
                try:
                    endpoint.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            connection.close()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.socket_path.unlink(missing_ok=True)
