"""The QR code that joins a phone to the open setup hotspot. The only module that imports segno."""

import segno

ESCAPED = '\\;,:"'


def join_text(ssid):
    """The text a phone camera reads as "join this open Wi-Fi network"."""
    name = "".join("\\" + c if c in ESCAPED else c for c in ssid)
    return f"WIFI:T:nopass;S:{name};;"


def matrix(text):
    """The code as rows of 0/1 bytes (1 is dark), without the quiet zone.

    Error level L, never boosted, and never a Micro code, so the size depends on the text alone."""
    code = segno.make(text, micro=False, error="L", boost_error=False)
    return tuple(bytes(row) for row in code.matrix)
