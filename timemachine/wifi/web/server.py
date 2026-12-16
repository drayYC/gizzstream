"""The HTTP server of the setup pages: one thread to accept, one per request, all ended by `stop()`."""

import logging
import socket
import socketserver
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from timemachine.wifi.web.router import Request, Response

logger = logging.getLogger(__name__)

MAX_BODY = 4096
DRAIN = 16384  # how much of a refused body is read, so the client sees the answer and not a reset
TIMEOUT = 10  # seconds a connection may stall
POLL = 0.05  # seconds between the accept loop's checks for `stop()`, which waits for one
JOIN_WAIT = 2.0  # seconds `stop()` waits for each request thread once its socket is shut


class _Server(ThreadingHTTPServer):
    """Request threads are daemons, and are also kept here so `stop()` can end and join them."""

    daemon_threads = True

    def __init__(self, address, handler, router):
        self.router = router
        self.live = []
        self.lock = threading.Lock()
        super().__init__(address, handler)

    def server_bind(self):
        # HTTPServer.server_bind looks up the host's name, which can stall for half a minute with no DNS upstream,
        # and the hotspot has none.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def process_request(self, request, client_address):
        thread = threading.Thread(
            target=self.process_request_thread, args=(request, client_address), name="wifi-web-request", daemon=True
        )
        with self.lock:
            self.live = [(t, r) for t, r in self.live if t.is_alive()]
            self.live.append((thread, request))
        thread.start()

    def handle_error(self, request, client_address):
        pass  # a stalled or dropped client is normal here; nothing of the request is logged


class _Handler(BaseHTTPRequestHandler):
    timeout = TIMEOUT
    protocol_version = "HTTP/1.0"
    server_version = "TimeMachine"
    sys_version = ""

    def log_message(self, *args):
        pass

    def log_error(self, *args):
        pass

    def do_GET(self):
        self._answer(Request("GET", self.path, self.headers.get("Host", ""), {}))

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            length = -1
        if length < 0:
            return self._send(Response(400, {}, b""))
        if length > MAX_BODY:
            self.rfile.read(min(length, DRAIN))
            return self._send(Response(413, {}, b""))
        if not self.headers.get("Content-Type", "").startswith("application/x-www-form-urlencoded"):
            return self._send(Response(400, {}, b""))
        body = self.rfile.read(length).decode("utf-8", "replace")
        form = {key: values[0] for key, values in parse_qs(body, keep_blank_values=True).items()}
        self._answer(Request("POST", self.path, self.headers.get("Host", ""), form))

    def _answer(self, request):
        try:
            response = self.server.router.handle(request)
        except Exception as e:  # a page bug must not take the thread's connection down silently
            logger.warning("page failed: %s", type(e).__name__)
            response = Response(500, {}, b"")
        self._send(response)

    def _send(self, response):
        self.send_response(response.status)
        headers = {"Cache-Control": "no-store", "Content-Length": str(len(response.body))}
        if response.body:
            headers["Content-Type"] = "text/html; charset=utf-8"
        headers.update(response.headers)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(response.body)


class PageServer:
    """Serves a router on `host:port` from its own thread. `port` is the bound one once started."""

    def __init__(self, router, host, port):
        self._router = router
        self._host = host
        self.port = port
        self._httpd = None
        self._thread = None

    def start(self):
        """Bind and serve; an address that cannot be bound raises `OSError`."""
        self._httpd = _Server((self._host, self.port), _Handler, self._router)
        self.port = self._httpd.server_address[1]
        self._router.bind(self._host, self.port)
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, kwargs={"poll_interval": POLL}, name="wifi-web", daemon=True
        )
        self._thread.start()

    def stop(self):
        """Stop accepting, end every request in flight, join all threads and free the port."""
        httpd, thread = self._httpd, self._thread
        if httpd is None:
            return
        self._httpd = self._thread = None
        httpd.shutdown()
        httpd.server_close()
        thread.join()
        with httpd.lock:
            live, httpd.live = httpd.live, []
        for worker, request in live:
            if worker.is_alive():
                try:
                    request.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            worker.join(JOIN_WAIT)
