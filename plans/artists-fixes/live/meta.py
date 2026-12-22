"""Throwaway read-only: raw metadata pages (minus reviews) of a few MP3-only items, and their files by source/format."""
import json, collections, requests
m = json.load(open("mp3-only.json"))
def fs(x): f = x["format"]; return f if isinstance(f, list) else [f]
def play(x): return sorted(f for f in fs(x) if f and ("mp3" in f.lower() or "ogg" in f.lower() or "wav" in f.lower() or "aiff" in f.lower() or "lossless" in f.lower() or "mpeg" in f.lower() and "4" in f or "lpcm" in f.lower()))
print(collections.Counter(tuple(play(x)) for x in m))
strict = [x for x in m if set(play(x)) <= {"MP3", "VBR MP3"}]
print("only MP3/VBR MP3:", len(strict), collections.Counter(x["artist"] for x in strict))
ids = ["wsp2014-10-05.dpa4023.mp3v0"] + [x["identifier"] for x in m if x["artist"] in ("Osees", "KingGizzardAndTheLizardWizard", "WidespreadPanic") and x["identifier"] != "wsp2014-10-05.dpa4023.mp3v0"]
for i in ids:
    d = requests.get("https://archive.org/metadata/" + i, timeout=60).json(); d.pop("reviews", None)
    json.dump(d, open("meta-" + i + ".json", "w"), indent=0, ensure_ascii=False)
    c = collections.Counter((f.get("source"), f.get("format"), "orig" if "original" in f else "no-orig") for f in d.get("files", []))
    print(i, d.get("metadata", {}).get("date")); [print("   ", k, v) for k, v in c.items() if "MP3" in str(k) or "Ogg" in str(k) or k[0] == "original"]
