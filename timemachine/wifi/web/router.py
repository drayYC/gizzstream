"""A small router for the setup pages: paths to handlers, and a redirect for everything else.

A phone that joins the hotspot asks for any address it likes, so a request is answered by a page only when its path is
a registered one and, unless the route says it serves any host, its Host header names the box. All else is sent to
the box's own address, which is what makes the phone open the setup page.
"""

from collections import namedtuple

Request = namedtuple("Request", "method path host form")
Response = namedtuple("Response", "status headers body")


def host_part(host):
    """The host of a Host header, lower case, without a `:port`."""
    host = host.strip().lower()
    return host.split(":")[0] if host.count(":") == 1 else host


class Router:
    """Routes by method and path. `bind(host, port)` says which address the box answers on."""

    def __init__(self):
        self._routes = {}
        self._host = ""
        self.bound = ""

    def bind(self, host, port):
        """Record the address the server listens on; `bound` is that address, with `:port` unless the port is 80."""
        self._host = host.lower()
        self.bound = host if port == 80 else f"{host}:{port}"

    def add(self, method, path, handler, any_host=False):
        """Register `handler(request, bound) -> Response`. With `any_host` the route also answers a foreign Host."""
        self._routes[(method, path)] = (handler, any_host)

    def handle(self, request):
        """The response for a request: the page, or a redirect to the box's own address."""
        path = request.path.split("?", 1)[0]
        route = self._routes.get((request.method, path))
        if route is None:
            return self.redirect()
        handler, any_host = route
        if not any_host and host_part(request.host) != self._host:
            return self.redirect()
        return handler(request, self.bound)

    def redirect(self):
        """302 to the box's own page."""
        return Response(302, {"Location": f"http://{self.bound}/"}, b"")
