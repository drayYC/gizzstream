"""Throwaway read-only scrape for discovery: kept items of every archive.org entry, with the fields the build needs."""
import sys, json, time, os
sys.dont_write_bytecode = True
sys.path.insert(0, "tools")
import requests, artists as tool
r = tool.load_reader()
tool.FIELDS = "identifier,title,date,addeddate,collection,venue,coverage,format,creator"
entries, _ = r.load(r.PATH)
OUT = "plans/artists-fixes/live"
mp3 = []
for e in entries:
    if e.kind == "phishin":
        continue
    t = time.time()
    try:
        items = tool.fetch_pages(requests.get, r.find_clause(e.id))
    except tool.Failure as x:
        print(e.id, "FAILED", x, flush=True); continue
    kept = [i for i in items if not r.reason(e, i)]
    novenue = sum(1 for i in kept if not i.get("venue") and not i.get("coverage"))
    lossless = ("flac", "shorten", "24bit flac", "apple lossless audio", "wave", "aiff")
    audio = ("mp3", "vbr mp3", "ogg vorbis")
    n = 0
    for i in kept:
        f = [str(x).lower() for x in (i.get("format") if isinstance(i.get("format"), list) else [i.get("format")])]
        if any("mp3" in x or "ogg" in x for x in f) and not any("flac" in x or "shorten" in x for x in f):
            n += 1; mp3.append({"artist": e.id, **{k: i.get(k) for k in ("identifier", "date", "title", "format")}})
    if e.id in ("AllmanBrothersBand", "JerryGarciaBand", "Osees", "GovtMule"):
        json.dump([{k: i.get(k) for k in ("identifier", "date", "title", "venue", "coverage", "creator")} for i in kept], open(f"{OUT}/titles-{e.id}.json", "w"), indent=0, ensure_ascii=False)
    print(e.id, "found", len(items), "kept", len(kept), "no venue/coverage", novenue, "mp3-only", n, f"{time.time()-t:.0f}s", flush=True)
json.dump(mp3, open(f"{OUT}/mp3-only.json", "w"), indent=0, ensure_ascii=False)
