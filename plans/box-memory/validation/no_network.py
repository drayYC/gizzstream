"""pytest plugin for V1: no test may reach a speaker, the local network or the internet.

Loaded with `-p no_network`. A Python audit hook sees every socket call in the process,
including those made by SoCo and by background threads. A call to anywhere but this machine
is written to the file named by SUITE_NETWORK_LOG and then refused. It is written down as well
as refused because the code under test may swallow the error.
"""
import os
import sys

LOG = os.environ["SUITE_NETWORK_LOG"]
LOCAL = ("localhost", "::1", "")
# event: position of the address or host in its arguments
EVENTS = {
    "socket.connect": 1,
    "socket.sendto": 1,
    "socket.sendmsg": 1,
    "socket.getaddrinfo": 0,
    "socket.gethostbyname": 0,
}


def is_local(address):
    if address is None:
        return True  # sendmsg on a socket that is already connected
    host = address[0] if isinstance(address, tuple) else address
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    # A Unix socket's address is a path.
    return host is None or host in LOCAL or host.startswith(("127.", "/"))


def refuse_network(event, args):
    if event not in EVENTS:
        return
    address = args[EVENTS[event]]
    if is_local(address):
        return
    host = address[0] if isinstance(address, tuple) else address
    test = os.environ.get("PYTEST_CURRENT_TEST", "outside a test")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{event} {host!r} during {test}\n")
    raise OSError(f"the check blocks the network: {event} {host!r}")


sys.addaudithook(refuse_network)
