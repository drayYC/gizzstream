"""The Wi-Fi setup page: pick a network, type its password, join.

The page only asks the machine (`networks()`, `status()`, `seen()`, `join()`). The password goes from the form to
`join` and nowhere else: it is not echoed in any page and not logged.
"""

import html

from timemachine.wifi.nm import valid_ssid
from timemachine.wifi.web.layout import page
from timemachine.wifi.web.router import Response

TITLE = "Wi-Fi setup"
PROBES = (
    "/hotspot-detect.html",
    "/library/test/success.html",
    "/generate_204",
    "/gen_204",
    "/ncsi.txt",
    "/connecttest.txt",
)
TRUE = ("1", "on", "yes", "true")
SHORT = "The password must be 8 to 63 characters"
BAD_NAME = "Pick a network from the list, or type its name (1 to 32 characters)"
OPEN = "This network has no password. Leave the password empty"
BUSY = "The box is already joining a network"
REFUSED = "The box can't join that network from this page"

# Show or hide the password: an input's type can only be switched by script.
SCRIPT = """<script>
var box = document.getElementById("show");
var field = document.getElementById("password");
box.onchange = function () {
  field.type = box.checked ? "text" : "password";
};
</script>"""


def esc(text):
    """Text made safe for HTML, quotes included."""
    return html.escape(text, quote=True)


def joining_text(network):
    return f"The box is joining {network}. Your phone will leave this Wi-Fi. Look at the box's screen."


def network_row(network):
    lock = '<span class="lock" title="Needs a password">&#128274;</span>' if network.security != "none" else ""
    return f'<label class="row"><input type="radio" name="ssid" value="{esc(network.ssid)}">{esc(network.ssid)}{lock}</label>'


def form_html(machine, bound):
    rows = "".join(network_row(n) for n in machine.networks()) or '<p class="note">No networks were found.</p>'
    return (
        f'<form method="post" action="http://{esc(bound)}/join">'
        "<h2>Networks found when setup began</h2>"
        '<p class="note">This list is from when setup began.</p>'
        f"{rows}"
        "<h2>My network isn't listed</h2>"
        '<input type="text" name="typed" maxlength="32" placeholder="Network name" '
        'autocapitalize="off" autocorrect="off" spellcheck="false">'
        "<h2>Password</h2>"
        '<input type="password" id="password" name="password" maxlength="63" autocomplete="off">'
        '<label class="row"><input type="checkbox" id="show">Show password</label>'
        '<button type="submit">Join</button>'
        f"</form>{SCRIPT}"
    )


def render(machine, bound, notice=""):
    """The page for the machine's state, with an optional `notice` (plain text) above the form."""
    status = machine.status()
    parts = ["<h1>Wi-Fi setup</h1>"]
    if status.state == "failed":
        notice = notice or f"Couldn't join {status.network}. Check the password."
    if status.state == "joining" and not notice:
        notice = joining_text(status.network)
    if notice:
        parts.append(f'<p class="notice">{esc(notice)}</p>')
    if status.state != "joining":
        parts.append(form_html(machine, bound))
    return Response(200, {}, page(TITLE, "".join(parts)))


def password_problem(password, listed):
    """The message for a password the box would refuse, or ""; `listed` is the network from the list, if any."""
    if listed is not None and listed.security == "none":
        return OPEN if password else ""
    if listed is None and not password:
        return ""  # a typed name with no password is an open network
    if not 8 <= len(password) <= 63 or any(ord(c) < 32 or ord(c) == 127 for c in password):
        return SHORT
    return ""


def register(router, machine):
    """Add the setup page to `router`: the page, the captive-portal probes and `POST /join`."""

    def show(request, bound):
        machine.seen()
        return render(machine, bound)

    def join(request, bound):
        form = request.form
        typed = form.get("typed", "")
        ssid = typed or form.get("ssid", "")
        password = form.get("password", "")
        if not valid_ssid(ssid):
            return render(machine, bound, BAD_NAME)
        listed = {n.ssid: n for n in machine.networks()}.get(ssid)
        problem = password_problem(password, listed)
        if problem:
            return render(machine, bound, problem)
        hidden = bool(typed) or listed is None or form.get("hidden", "").lower() in TRUE
        result = machine.join(ssid, password, hidden)
        if result == "ok":
            return Response(200, {}, page(TITLE, f'<h1>Wi-Fi setup</h1><p class="notice">{esc(joining_text(ssid))}</p>'))
        return render(machine, bound, BUSY if result == "busy" else REFUSED)

    router.add("GET", "/", show)
    for path in PROBES:
        router.add("GET", path, show, any_host=True)
    router.add("POST", "/join", join)
