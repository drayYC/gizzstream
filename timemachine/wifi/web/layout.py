"""The look of the phone pages: one HTML document with inline CSS, and no outside address.

The colours are fixed ones of the box's paper look. They are repeated here because this package must not import the
UI; a test holds them equal.
"""

import html

BLACK = (12, 8, 30)
INK = (255, 243, 222)
MUTE = (255, 198, 130)
FAINT = (172, 60, 72)
OFF = (40, 20, 76)
AMBER = (255, 190, 40)


def hexcolor(color):
    """`#rrggbb` for an (r, g, b) tuple."""
    return "#%02x%02x%02x" % color


STYLE = f"""
body{{margin:0;padding:16px;background:{hexcolor(BLACK)};color:{hexcolor(INK)};
font:18px/1.4 -apple-system,Helvetica,Arial,sans-serif}}
main{{max-width:480px;margin:0 auto}}
h1{{font-size:24px;margin:0 0 12px}}
h2{{font-size:18px;margin:20px 0 4px;color:{hexcolor(MUTE)}}}
p{{margin:4px 0 12px}}
.note{{color:{hexcolor(MUTE)};font-size:15px}}
.notice{{padding:12px;border:2px solid {hexcolor(AMBER)};border-radius:8px;color:{hexcolor(AMBER)}}}
label.row{{display:flex;align-items:center;gap:12px;min-height:44px;padding:6px 12px;margin:6px 0;
background:{hexcolor(OFF)};border-radius:8px}}
label.row input{{width:22px;height:22px}}
label.row span.lock{{margin-left:auto;color:{hexcolor(MUTE)}}}
input[type=text],input[type=password]{{box-sizing:border-box;width:100%;min-height:44px;padding:8px 12px;
font-size:18px;background:{hexcolor(OFF)};color:{hexcolor(INK)};border:1px solid {hexcolor(FAINT)};border-radius:8px}}
input::placeholder{{color:{hexcolor(MUTE)};opacity:1}}
button{{min-height:44px;width:100%;margin-top:16px;font-size:18px;font-weight:bold;background:{hexcolor(AMBER)};
color:{hexcolor(BLACK)};border:0;border-radius:8px}}
"""


def page(title, body_html):
    """A whole HTML document as UTF-8 bytes. `title` is plain text; `body_html` is already safe HTML."""
    head = '<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    document = (
        f"<!DOCTYPE html><html lang=\"en\"><head>{head}<title>{html.escape(title)}</title>"
        f"<style>{STYLE}</style></head><body><main>{body_html}</main></body></html>"
    )
    return document.encode("utf-8")
