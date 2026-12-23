"""Every show on this box: can all of its words be read, and does the finished picture hold up? Reads the app's own lists, needs no screen,
and the music can keep playing.

    bash play.sh check
"""

import argparse
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (os.path.dirname(HERE), HERE) if p not in sys.path]
import mybox  # noqa: E402
import panel  # noqa: E402
from check import check_picture, check_words  # noqa: E402
from papermoon import places  # noqa: E402
from papermoon.night import View  # noqa: E402


def run(args):
    print("Reading the lists on this box. This can take half a minute, and the music can keep playing.")
    bands, folder, trouble = mybox.read(args.repo)
    out = [panel.about()]
    if not bands:
        return out + ["no show lists found", *trouble[:5]]
    songs = mybox.titles(folder, args.repo)
    titles = sorted({t for v in songs.values() for t in v})
    rows = [(b, d, s) for b, v in bands.items() for d, s in v.items()]
    out.append(f"{len(rows)} shows, {len(bands)} bands, {len(titles)} song names from tapes this box has opened")
    if trouble:
        out.append(f"could not read {len(trouble)}: " + "; ".join(trouble[:4]))
    print(f"{len(rows):,} shows. First their words.")
    bad, seen, kinds, plain, none, t0 = [], {}, {}, {}, 0, time.monotonic()
    for i, (b, d, s) in enumerate(rows):
        v = s["venue"]
        none += not v
        if v not in seen:
            seen[v], p = check_words(v), places.read(v)
            k = places.building(p)
            kinds[k] = kinds.get(k, 0) + 1
            if k == "club" and p["hall"]:
                plain[p["hall"]] = 0
        bad += [f"{b} {d[0]}/{d[1]}/{d[2]} | {what} | {t}" for what, t in seen[v]]
        hall = places.read(v)["hall"] if v else ""
        if hall in plain:
            plain[hall] += 1
        if i % 5000 == 4999:
            print(f"  {i + 1:,}")
    two = [f"{what} | {x}" for t in titles for what, x in check_words("", [t])]
    bad += [x for x in two if "two turns" not in x]
    out.append(
        f"words: {len(bad)} problems, {time.monotonic() - t0:.0f} s. {none} shows have no venue. {sum('two turns' in x for x in two)} songs take two turns"
    )
    out += ["  " + x for x in bad[:12]]
    out.append("buildings: " + ", ".join(f"{k} {n}" for k, n in sorted(kinds.items(), key=lambda x: -x[1])))
    out.append(
        "halls it could only guess at, most shows first: " + "; ".join(h for h, _ in sorted(plain.items(), key=lambda x: -x[1])[:25])
    )
    # the pictures: the hardest ones, and one of each band in turn
    hard, some, order = sorted(rows, key=lambda r: -len(r[2]["venue"]))[:30], [], mybox.shuffled(bands, 1)
    for (b, d), _ in zip(order, range(args.pictures)):
        some.append((b, d, bands[b][d]))
    print(f"Now {len(hard) + len(some)} finished pictures. A few minutes.")
    r, wrong, lows, t0 = random.Random(5), [], [], time.monotonic()
    longest = sorted(titles, key=len)[-40:] or json.load(open(os.path.join(HERE, "data", "songs.json")))
    for i, (b, d, s) in enumerate(hard + some):
        counts = {}
        for q in bands[b]:
            counts[q[2]] = counts.get(q[2], 0) + 1
        view = View(
            mybox.name_of(b),
            b,
            d,
            s["venue"],
            r.choice(longest if i % 2 else titles or longest),
            1 + i % 20,
            20 + i % 30,
            0.4,
            mybox.kind_of(s, args.repo),
            tapes=s["tapes"],
        )
        try:
            w, low, _ = check_picture(view, {q[1] for q in bands[b] if q[0] == d[0] and q[2] == d[2]}, counts)
        except Exception as e:
            w, low = [(f"failed: {type(e).__name__}: {e}", view.track)], 0
        lows.append((low, b))
        wrong += [f"{b} {d[0]}/{d[1]}/{d[2]} | {x} | {t}" for x, t in w]
        if i % 50 == 49:
            print(f"  {i + 1}")
    out.append(
        f"pictures: {len(wrong)} problems in {2 * len(lows)} pictures of {len(lows)} shows, lowest contrast {min(lows)[0]:.1f} ({min(lows)[1]}), {(time.monotonic() - t0) * 1000 / max(1, len(lows)):.0f} ms a show"
    )
    return out + ["  " + x for x in wrong[:12]]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pictures", type=int, default=150, help="how many finished pictures to measure, beside the 30 hardest")
    p.add_argument("--repo", default="~/gizzstream")
    try:
        print("\n--- paste this back ---\n" + "\n".join(run(p.parse_args())) + "\n--- to here ---")
    except KeyboardInterrupt:
        sys.exit(130)
