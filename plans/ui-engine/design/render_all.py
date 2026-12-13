"""Render every reference screen and animation from gizz_ui.py and gizz_viz.py.

    python render_all.py   -> reference/screens/*.png      160x128, panel-converted (test references)
                              reference/anim/*-strip.png   animation frames stacked vertically
                              review/preview/*@3x.png      3x nearest-neighbour previews
                              review/anim/*.gif            2x GIFs at real frame timing
                              review/contact-sheet-*.png, review/scene-gallery.png, review/record-gallery.png
    python render_all.py --no-anim   screens and galleries only
"""
import os, math, random, shutil, subprocess, sys
from PIL import Image, ImageDraw, ImageFont
from gizz_ui import *
import gizz_viz as viz

REF = os.path.join(HERE, "reference")   # commit these: test references
REV = os.path.join(HERE, "review")      # for people only, do not commit
for p in (REF + "/screens", REF + "/anim", REV + "/preview", REV + "/anim"): os.makedirs(p, exist_ok=True)

# ---------------------------------------------------------------- sample data (worst cases from the handoff)
GD = dict(collection="GratefulDead", date=(5, 8, 1977), venue="Barton Hall, Cornell University, Ithaca, NY",
          track="Playing in the Band > Uncle John's Band > Morning Dew", n=12, N=22, frac=.3, sbd=True, tapes=9)
KG = dict(collection="KingGizzardAndTheLizardWizard", date=(9, 14, 2024), venue="Forest Hills Stadium, Queens, NY",
          track="The Dripping Tap", n=3, N=14, frac=.55, flac=True, room="Living Room + Kitchen")
PH = dict(collection="Phish", date=(12, 31, 1995), venue="Madison Square Garden, New York, NY",
          track="Audio Track", n=7, N=19, frac=.8, flac=True, room="Master Bedroom")
WSP = dict(collection="WidespreadPanic", date=(4, 18, 1998), venue="", track="03 Chilly Water", n=3, N=24, frac=.1)
OSEES = dict(collection="Osees", date=(6, 2, 2019), venue="Levitation, Austin, TX", track="Set Break", n=9, N=16, frac=.5)
GD_YEARS = {1965: 5, 1966: 20, 1967: 60, 1968: 140, 1969: 145, 1970: 142, 1971: 110, 1972: 90, 1973: 80, 1974: 40, 1976: 45,
            1977: 60, 1978: 85, 1979: 82, 1980: 75, 1981: 72, 1982: 68, 1983: 62, 1984: 66, 1985: 72, 1986: 48, 1987: 85,
            1988: 75, 1989: 73, 1990: 80, 1991: 78, 1992: 57, 1993: 84, 1994: 84, 1995: 47}
MAY77 = {1, 3, 4, 5, 7, 8, 9, 11, 12, 13, 15, 17, 18, 19, 21, 22, 25, 26, 28}
ALL = list(BANDS)
GD_ACC = band("GratefulDead")[1]
MAIN_ROWS = [("Artist", "Grateful Dead"), ("Speaker", "Living Room + Kitchen"), ("Random show", "Surprise me"),
             ("Tapes", "9 for May 8 1977"), ("Visuals", "Full-screen art: On"), ("Info", "Wi-Fi, IP address, version"),
             ("Restart", "Restart the Time Machine"), ("Shut down", "Turn off safely"), ("Back", "Back to the music")]
ARTISTS = [dict(text="All bands", collection="TimeMachine", palette=NEUTRAL, scene="swirl")] + \
          [dict(text=band(c)[0], collection=c) for c in ALL] + [dict(text="Back", kind="back")]
SPEAKERS_SEARCH = [dict(text="This box"), dict(text="Living Room"), dict(text="Looking", kind="searching"), dict(text="Back", kind="back")]
SPEAKERS = [dict(text="This box"), dict(text="Living Room"), dict(text="Master Bedroom"), dict(text="Living Room + Kitchen"),
            dict(text="Search again"), dict(text="Back", kind="back")]
SPEAKERS_NONE = [dict(text="This box"), dict(text="No Sonos found", kind="muted"), dict(text="Search again"), dict(text="Back", kind="back")]
TAPES = ["gd1977-05-08.sbd.hicks.4982.sbeok.shnf", "gd1977-05-08.sbd.miller.97065.sbeok.flac16", "gd77-05-08.aud.vernon.9999.sbeok.shnf",
         "gd1977-05-08.mtx.seamons.91237.flac16", "gd1977-05-08.aud.moore.berger.28354.sbeok.flac16", "gd1977-05-08.fm.gmb.96581.flac16",
         "gd1977-05-08.sbd.unknown.11830.shnf", "gd77-05-08.aud.popi.8351.sbeok.shnf", "gd1977-05-08.137684.sirmick.flac24"]
BOOT = dict(status="Connecting to Wi-Fi", sub="This can take a minute")

SCREENS = [
 ("S01-boot-wifi",          "Starting up",                       lambda: boot(0.5)),
 ("S01b-boot-wifi-slow",    "Starting up, Wi-Fi slow (60 s+)",   lambda: boot(1.4, status="Still looking for Wi-Fi", sub="Check that the router is on")),
 ("S02-loading",            "Loading",                           lambda: boot(2.1, status="Loading shows", sub="Almost there")),
 ("S03-collecting",         "First run: collecting shows",       lambda: collecting(ALL, 6, 0.8, 23412)),
 ("S04a-dial-first-run",    "Dial, first time only",             lambda: dial(GD, MAY77, GD_YEARS, hint=True)),
 ("S04b-dial",              "Dial: turning DAY",                 lambda: dial(GD, MAY77, GD_YEARS, hot=1)),
 ("S04b2-dial-rolling",     "Dial: a reel mid-roll",             lambda: dial(dict(GD, date=(5, 9, 1977)), MAY77, GD_YEARS, hot=1, settled=False, roll=("8", 0.5, 1))),
 ("S04c-dial-noshow",       "Dial: no show that date",           lambda: dial(dict(GD, date=(5, 6, 1977)), MAY77, GD_YEARS)),
 ("S04d-dial-noyear",       "Dial: no shows that year",          lambda: dial(dict(GD, date=(5, 6, 1975)), set(), GD_YEARS, hot=2)),
 ("S04e-dial-while-playing","Dial while a show plays",           lambda: dial(dict(GD, date=(12, 31, 1978), venue="Winterland Arena, San Francisco, CA", tapes=6), {2, 12, 15, 16, 17, 19, 21, 22, 27, 28, 29, 30, 31}, GD_YEARS, now_playing=dict(GD, frac=.42))),
 ("S04f-dial-today",        "Dial: YEAR press (today in history)",lambda: dial(dict(GD, date=(12, 13, 1980), venue="Long Beach Arena, Long Beach, CA"), {1, 5, 6, 12, 13, 26, 27, 28, 30, 31}, GD_YEARS, top_left="TODAY IN HISTORY")),
 ("S15-dial-year-range",    "Dial: year range",                  lambda: dial(dict(GD, year_text="1977–79"), MAY77, GD_YEARS)),
 ("S05-travel",             "Fetching the show",                 lambda: travel(GD, 0.9, 1991)),
 ("S09-travel-random",      "Random show",                       lambda: travel(KG, 0.6, 2017, chip_text="RANDOM SHOW")),
 ("S06a-playing",           "Playing, headphone jack",           lambda: playing(GD, 0.4)),
 ("S06b-playing-sonos",     "Playing on Sonos, lossless",        lambda: playing(KG, 1.2)),
 ("S06c-playing-generic",   "Playing: generic track name",       lambda: playing(PH, 2.6)),
 ("S06d-playing-noband",    "Band with no assigned color",       lambda: playing(OSEES, 0.9)),
 ("S06e-seek",              "Seeking (FFWD hold)",               lambda: playing(KG, 1.2, seek=(30, 761, 1082))),
 ("S06f-offline",           "Lost connection while playing",     lambda: playing(dict(WSP, offline=True), 0.3)),
 ("S06g-hold",              "Holding PLAY (hold bar)",           lambda: hold_bar(playing(GD, 0.4), "HOLD: RANDOM SHOW", 0.6)),
 ("S07a-paused",            "Paused (box or Sonos app)",         lambda: playing(KG, 1.2, state="pause")),
 ("S07b-stopped",           "Stopped",                           lambda: playing(GD, 0.4, state="stop")),
 ("S07c-ended",             "End of show",                       lambda: playing(PH, 2.6, state="ended")),
 ("S20a-ambient",           "Ambient: art fills the screen",     lambda: ambient(GD, 4.0)),
 ("S20b-ambient-title",     "Ambient: a new track starts",       lambda: ambient(dict(GD, n=13, track="Morning Dew", frac=.02), 6.0, sc=scene_for(dict(GD, n=13), step=1), title=1.0)),
 ("S20c-ambient-gizz",      "Ambient: King Gizzard",             lambda: ambient(KG, 5.0, sc=scene_for(KG, step=1))),
 ("S08-tape-list",          "Tapes (SELECT hold, or Menu)",      lambda: tape_list(TAPES, 2, GD_ACC, playing_index=0)),
 ("S10a-menu",              "Menu",                              lambda: main_menu(MAIN_ROWS, 0, GD_ACC)),
 ("S10b-menu-scrolled",     "Menu, scrolled",                    lambda: main_menu(MAIN_ROWS, 3, GD_ACC)),
 ("S10c-menu-end",          "Menu, bottom",                      lambda: main_menu(MAIN_ROWS, 7, GD_ACC)),
 ("S11a-artist",            "Artist menu",                       lambda: list_menu("Artist", ARTISTS, 1, GD_ACC, current="Grateful Dead")),
 ("S11b-artist-scrolled",   "Artist menu, scrolled",             lambda: list_menu("Artist", ARTISTS, 7, GD_ACC, current="Grateful Dead")),
 ("S11c-switching",         "Switching bands",                   lambda: switching("KingGizzardAndTheLizardWizard", 0.7)),
 ("S16a-speaker-searching", "Speaker menu, searching",           lambda: list_menu("Speaker", SPEAKERS_SEARCH, 1, GD_ACC, current="This box", rot=1)),
 ("S16b-speaker",           "Speaker menu",                      lambda: list_menu("Speaker", SPEAKERS, 3, GD_ACC, current="Living Room")),
 ("S16c-speaker-none",      "Speaker menu, none found",          lambda: list_menu("Speaker", SPEAKERS_NONE, 2, GD_ACC, current="This box")),
 ("S16d-speaker-set",       "Speaker changed",                   lambda: notice("Speaker changed", "Living Room + Kitchen", "The music plays there now.", color=GD_ACC)),
 ("S17-sonos-missing",      "Sonos not found at startup",        lambda: notice("Sonos", "Can't find Living Room", "Playing on this box instead.")),
 ("S18-fetch-failed",       "Couldn't load a show",              lambda: notice("Couldn't play", "This show didn't load", "Press SELECT to try again.")),
 ("S19-no-wifi",            "Wi-Fi dropped",                     lambda: notice("No Wi-Fi", "Lost the connection", "Trying again. Music resumes on its own.")),
 ("S12-info",               "Info",                              lambda: info([("Wi-Fi", "Ensor Home 5G"), ("IP address", "192.168.1.42"), ("Version", "gizzstream 2.0 (7669dfe)"), ("MAC address", "dc:a6:32:4f:19:0b")], GD_ACC)),
 ("S13a-confirm-shutdown",  "Shut down?",                        lambda: confirm("Shut down", "Shut down?", "The music will stop.", "Shut down", 0, GD_ACC)),
 ("S13b-confirm-restart",   "Restart?",                          lambda: confirm("Restart", "Restart?", "Back in about a minute.", "Restart", 1, GD_ACC)),
 ("S13c-shutting-down",     "Shutting down",                     lambda: boot(0.2, title=("SEE YOU", "SOON"), status="Shutting down", sub="Unplug when it goes dark")),
 ("S13d-restarting",        "Restarting",                        lambda: boot(0.9, title=("BE RIGHT", "BACK"), status="Restarting", sub="Back in about a minute")),
]

def save_screens():
    shots = []
    for key, title, fn in SCREENS:
        im = to_panel(fn())
        im.save(os.path.join(REF, "screens", key + ".png"))
        im.resize((W * 3, H * 3), Image.NEAREST).save(os.path.join(REV, "preview", key + "@3x.png"))
        shots.append((key, title, im))
    return shots

def contact_sheet(shots, path, cols=3, S=2):
    pad, cap = 16, 30
    lf = ImageFont.truetype(os.path.join(FONTS, "Inter-Bold.otf"), 15)
    rows = math.ceil(len(shots) / cols)
    sh = Image.new("RGB", (cols * (W * S + pad) + pad, rows * (H * S + cap + pad) + pad), (232, 232, 232)); d = ImageDraw.Draw(sh)
    for i, (key, title, im) in enumerate(shots):
        x = pad + (i % cols) * (W * S + pad); y = pad + (i // cols) * (H * S + cap + pad)
        d.text((x, y), key.split("-")[0] + "  " + title, font=lf, fill=(20, 20, 20))
        sh.paste(im.resize((W * S, H * S), Image.NEAREST), (x, y + cap - 6))
    sh.save(path)

def galleries():
    lf = ImageFont.truetype(os.path.join(FONTS, "Inter-Bold.otf"), 14)
    names = list(viz.SCENES); cols = [GD, KG, PH, WSP]
    sh = Image.new("RGB", (len(cols) * (W + 8) + 96, len(names) * (H + 8) + 8), (24, 24, 28)); d = ImageDraw.Draw(sh)
    for j, n in enumerate(names):
        d.text((8, 8 + j * (H + 8) + 56), n, font=lf, fill=(230, 230, 230))
        for i, s in enumerate(cols):
            sh.paste(to_panel(scene_frame(viz.make_scene(n, s["collection"], s["date"], band(s["collection"])[2]), 7.0)), (96 + i * (W + 8), 8 + j * (H + 8)))
    sh.save(os.path.join(REV, "scene-gallery.png"))
    dates = [(5, 8, 1977), (12, 31, 1978), (7, 4, 1989), (9, 14, 2024), (2, 13, 1970), (10, 31, 1991), (6, 22, 2019), (8, 27, 1972)]
    sh = Image.new("RGB", (len(dates) * 104 + 4, len(BANDS) * 104 + 4), BLACK)
    for j, c in enumerate(BANDS):
        for i, dt in enumerate(dates):
            rc = record(art(c, dt), 50, 0.3, ring=band(c)[1]); sh.paste(rc, (4 + i * 104, 4 + j * 104), rc)
    to_panel(sh).save(os.path.join(REV, "record-gallery.png"))

# ---------------------------------------------------------------- animations (frame lists at the intended fps)
FPS = 20
STEP = SPIN / FPS                           # record turn per frame at 20 fps: 0.1745 rad, 36 frames per turn

def gif(name, frames, fps, scale=2, video_only=False):
    """GIF for quick looks, plus an MP4 (small, exact frame rate) when ffmpeg is installed."""
    fr = [to_panel(f).resize((W * scale, H * scale), Image.NEAREST) for f in frames]
    path = os.path.join(REV, "anim", name)
    if shutil.which("ffmpeg"):
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W * scale}x{H * scale}",
                              "-r", str(fps), "-i", "-", "-vf", "scale=iw*2:ih*2:flags=neighbor", "-pix_fmt", "yuv420p", "-crf", "23", path + ".mp4"], stdin=subprocess.PIPE)
        for f in fr: p.stdin.write(f.tobytes())
        p.stdin.close(); p.wait()
        if video_only: return
    fr[0].save(path + ".gif", save_all=True, append_images=fr[1:], duration=round(1000 / fps), loop=0)

def strip(name, frames, box=None):
    x, y, w, h = box or (0, 0, W, H)
    st = Image.new("RGB", (w, h * len(frames)))
    for i, f in enumerate(frames): st.paste(to_panel(f).crop((x, y, x + w, y + h)), (0, i * h))
    st.save(os.path.join(REF, "anim", name + "-strip.png"))

def rolled(prev, new, hot, days, n=3, **kw):
    """Frames for one detent: the hot reel rolls from prev to new over n frames."""
    old = [MON[prev["date"][0] - 1], str(prev["date"][1]), str(prev["date"][2])][hot]
    direction = 1 if new["date"][::-1][0:1] + new["date"][0:2] > prev["date"][::-1][0:1] + prev["date"][0:2] else -1
    return [dial(new, days, GD_YEARS, hot=hot, settled=False, roll=(old, (i + 1) / n, direction), **kw) for i in range(n)]

def trip_frames(s):
    """Select -> travel -> landing. Returns (frames, record angle at the end)."""
    fr = []; ys = travel_years(2026, s["date"][2], 20)
    for i in range(34): fr.append(travel(s, i / FPS, ys[min(i, 19)]))
    rot = 0.0
    for i in range(16): rot += STEP; fr.append(landing(s, i, rot, fr[33]))
    return fr, rot

def anims():
    turn = round(2 * math.pi / STEP)        # 36
    spin = [playing(GD, i * STEP) for i in range(turn)]
    gif("A1-record-spin-20fps", spin * 2, FPS); strip("A1-record-spin", spin, SPIN_BOX)
    gif("A4-boot-20fps", [boot(i * STEP) for i in range(turn)] * 2, FPS)
    gif("A5-collecting-20fps", [collecting(ALL, 6, i * STEP, 23412) for i in range(turn)], FPS)
    # --- A2: dial (reels rolling) -> select -> travel -> landing -> playing
    fr = []; cur = dict(GD, date=(5, 3, 1972))
    for y in range(1973, 1978):
        new = dict(cur, date=(5, 3, y)); fr += rolled(cur, new, 2, MAY77) + [dial(new, MAY77, GD_YEARS, hot=2, settled=False)] * 2; cur = new
    for dd in (4, 5, 7, 8):
        new = dict(cur, date=(5, dd, 1977)); fr += rolled(cur, new, 1, MAY77) + [dial(new, MAY77, GD_YEARS, hot=1, settled=False)] * 3; cur = new
    fr += [dial(GD, MAY77, GD_YEARS, hot=1)] * 10 + [dial(GD, MAY77, GD_YEARS)] * 14
    trip, rot = trip_frames(GD); fr += trip
    for i in range(50): rot += STEP; fr.append(playing(dict(GD, frac=.3 + i * .001), rot))
    gif("A2-dial-travel-play-20fps", fr, FPS)
    strip("A2-travel", trip[:34:2]); strip("A3-landing", trip[34:])
    strip("A12-reel-roll", rolled(dict(GD, date=(5, 7, 1977)), GD, 1, MAY77), (60, REEL_Y, 31, REEL_H))
    # --- A13/A14: playing -> ambient -> new track (caption, melt to the next scene) -> a button brings it back
    fr = []; rot = 0.0
    for i in range(24): rot += STEP; fr.append(playing(GD, rot))
    for i in range(22):
        if i < 14: rot += STEP * max(0.0, 1 - i / 14)         # the record coasts to a stop as it opens
        fr.append(opening(GD, i, rot, t=0.0))
    t = 0.0; home = scene_for(GD)
    for i in range(70): t += 1 / FPS; fr.append(ambient(dict(GD, frac=.3 + i * .0005), t, sc=home))
    nxt = dict(GD, n=13, track="Morning Dew", frac=0.0); sc2 = scene_for(nxt, step=1); t2 = 0.0
    for i in range(20):                                       # 1 s melt between scenes, caption fading in
        t += 1 / FPS; t2 += 1 / FPS
        fr.append(Image.blend(ambient(GD, t, sc=home), ambient(nxt, t2, sc=sc2, title=min(1, i / 6)), (i + 1) / 20))
    for i in range(70): t2 += 1 / FPS; fr.append(ambient(dict(nxt, frac=i * .0005), t2, sc=sc2, title=1.0 if i < 50 else max(0, 1 - (i - 50) / 6)))
    last = fr[-1]; rot = 0.0
    for i in range(12): rot += STEP; fr.append(closing(nxt, i, rot, last))     # any button brings the info back
    for i in range(24): rot += STEP; fr.append(playing(nxt, rot))
    gif("A13-ambient-20fps", fr, FPS, video_only=True)
    strip("A13-opening", [opening(GD, i, 0.0) for i in range(22)]); strip("A14-closing", [closing(GD, i, i * STEP, ambient(GD, 3.0)) for i in range(12)])
    # --- A15: one band's ambient scenes, 2.5 s each with 1 s melts (review only)
    for s, tag in ((GD, "dead"), (KG, "gizz")):
        fr = []; scs = [scene_for(dict(s, n=s["n"] + k), step=k) for k in range(4)]; ts = [0.0] * 4
        for k in range(4):
            for i in range(40): ts[k] += 1 / FPS; fr.append(ambient(s, ts[k], sc=scs[k]))
            nk = (k + 1) % 4
            for i in range(20):
                ts[k] += 1 / FPS; ts[nk] += 1 / FPS
                fr.append(Image.blend(ambient(s, ts[k], sc=scs[k]), ambient(s, ts[nk], sc=scs[nk]), (i + 1) / 20))
        gif(f"A15-scenes-{tag}-20fps", fr, FPS, video_only=True)
    # --- A8 random: years flicker, then ease to the pick
    rng = random.Random(4); fr = []
    for i in range(20): fr.append(travel(KG, i / FPS, rng.randint(2010, 2026), chip_text="RANDOM SHOW"))
    for i, y in enumerate(travel_years(2012, 2017, 12)): fr.append(travel(KG, (20 + i) / FPS, y, chip_text="RANDOM SHOW"))
    for i in range(14): fr.append(travel(KG, (32 + i) / FPS, 2017, chip_text="SEP 14"))
    gif("A8-random-20fps", fr, FPS)
    # --- small ones
    gif("A6-speaker-search", [list_menu("Speaker", SPEAKERS_SEARCH, 1, GD_ACC, current="This box", rot=i) for i in range(6)], 2.5)
    fr = []; rot = 0.0; v = STEP
    for i in range(40): rot += v; v *= 0.92; fr.append(boot(rot, title=("SEE YOU", "SOON"), status="Shutting down", sub="Unplug when it goes dark"))
    gif("A9-shutdown-20fps", fr, FPS)
    fr = [hold_bar(playing(GD, i * STEP), "HOLD: RANDOM SHOW", min(1, i / 9)) for i in range(10)]
    gif("A16-hold-bar-20fps", [playing(GD, 0)] * 5 + fr + [fr[-1]] * 4, FPS)
    # menu scrolling, one row per detent
    gif("A17-menu-scroll", [main_menu(MAIN_ROWS, i, GD_ACC) for i in list(range(9)) + [8, 8] + list(range(8, -1, -1))], 4)

if __name__ == "__main__":
    shots = save_screens()
    third = math.ceil(len(shots) / 3)
    for k in range(3): contact_sheet(shots[k * third:(k + 1) * third], os.path.join(REV, f"contact-sheet-{k + 1}.png"))
    galleries()
    if "--no-anim" not in sys.argv: anims()
    print(len(shots), "screens")
