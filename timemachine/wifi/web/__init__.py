"""The phone pages of the box, served over the setup hotspot. A new page is a module here with `register`."""

from timemachine.wifi.web import setup
from timemachine.wifi.web.router import Router
from timemachine.wifi.web.server import PageServer

PAGES = (setup,)


def make_server(machine, host, port):
    """A `PageServer` (not started) that serves every page in `PAGES` for `machine`."""
    router = Router()
    for module in PAGES:
        module.register(router, machine)
    return PageServer(router, host, port)
