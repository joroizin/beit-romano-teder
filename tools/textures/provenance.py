#!/usr/bin/env python3
"""Where does every texture come from? Reads textures/textures.json and classifies each entry by the images
its layers use (directly or through `ref` to another texture):

  own         the authors' own site photos / video frames (Teder_Photos/, shot 2026-11-26; not published)
  graf        graffiti panels rectified from those same photos (textures/graf/)
  procedural  no image at all (drawn by the pipeline)
  web         photos collected from the web : NOT ours
  video       frames of other people's videos : NOT ours

  .venv/bin/python tools/textures/provenance.py              # summary + list of textures that are not ours
  .venv/bin/python tools/textures/provenance.py --check      # exit 1 if any texture is not ours
  .venv/bin/python tools/textures/provenance.py --md docs/texture_sources.md   # full table
  .venv/bin/python tools/textures/provenance.py --json out.json

"faces" = number of brush faces in maps/de_teder.map that use the texture (0 = in the WAD but not in the map).
"""
import argparse
import collections
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAN = os.path.join(ROOT, "textures", "textures.json")
MAP = os.path.join(ROOT, "maps", "de_teder.map")
THIRD = ("web", "video")


def classify(path):
    if path.startswith("Teder_Photos/"):
        return "own"
    if path.startswith("textures/graf/"):
        return "graf"
    if path.startswith("research/video/"):
        return "video"
    if re.fullmatch(r"\d+", path) or path.startswith("research/photos/"):
        return "web"
    return "unknown"


def collect(o, photos, refs, planes):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "photo" and isinstance(v, str):
                photos.add(v)
            elif k == "plane" and isinstance(v, str):
                photos.add(planes[v]["photo"])
            elif k == "ref" and isinstance(v, str):
                refs.add(v)
            else:
                collect(v, photos, refs, planes)
    elif isinstance(o, list):
        for v in o:
            collect(v, photos, refs, planes)


def site_label(path):
    """Teder_Photos/PXL_x.jpg -> 'site 083' (position in the sorted list), frames -> 'video v1 t95'."""
    base = os.path.basename(path)
    if path.startswith("Teder_Photos/frames/"):
        return "own video " + os.path.splitext(base)[0].replace("_", " ")
    if path.startswith("Teder_Photos/"):
        fs = sorted(os.path.basename(f) for f in glob.glob(os.path.join(ROOT, "Teder_Photos", "*.jpg")))
        return "site %03d" % (fs.index(base) + 1) if base in fs else base
    if path.startswith("textures/graf/"):
        return "graffiti panel " + os.path.splitext(base)[0]
    if path.startswith("research/video/"):
        return "3rd-party video " + "/".join(path.split("/")[-2:])
    return "web photo " + path


def audit():
    m = json.load(open(MAN))
    T = {t["name"]: t for t in m["textures"]}
    planes = m.get("planes", {})

    def sources(n, seen=()):
        photos, refs = set(), set()
        collect(T[n], photos, refs, planes)
        for r in refs:
            if r not in seen and r in T:
                photos |= sources(r, seen + (n,))
        return photos

    faces = collections.Counter()
    if os.path.exists(MAP):
        pat = re.compile(r"\s*\( [-\d. e]+ \) \( [-\d. e]+ \) \( [-\d. e]+ \) (\S+) ")
        for line in open(MAP, errors="ignore"):
            mm = pat.match(line)
            if mm:
                faces[mm.group(1).lower()] += 1
    out = {}
    for n, t in T.items():
        s = sorted(sources(n))
        cls = sorted({classify(p) for p in s}) or ["procedural"]
        out[n] = dict(classes=cls, sources=s, faces=faces.get(n.lower(), 0), surface=t.get("surface", ""),
                      skip=bool(t.get("skip")))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--md", default="")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    res = audit()
    third = {n: r for n, r in res.items() if set(r["classes"]) & set(THIRD) or "unknown" in r["classes"]}
    cnt = collections.Counter("+".join(r["classes"]) for r in res.values())
    used = collections.Counter("+".join(r["classes"]) for r in res.values() if r["faces"])
    print("textures in manifest: %d   used in the map: %d" % (len(res), sum(1 for r in res.values() if r["faces"])))
    for k in sorted(cnt):
        print("  %-12s %4d  (in the map: %d)" % (k, cnt[k], used.get(k, 0)))
    if third:
        print("NOT OURS (%d):" % len(third))
        for n, r in sorted(third.items(), key=lambda kv: -kv[1]["faces"]):
            print("  %-16s faces %4d  %s  | %s" % (n, r["faces"], ", ".join(site_label(p) for p in r["sources"]
                                                                          if classify(p) in THIRD + ("unknown",)),
                                                 r["surface"][:70]))
    else:
        print("every texture is the authors' own photo material or procedural")
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)
    if a.md:
        L = ["# Texture sources", "",
             "Generated by `tools/textures/provenance.py --md` from `textures/textures.json`. Do not edit by hand.", "",
             "- **own**: the authors' own site photos and video frames, shot at Beit Romano on 2026-11-26 "
             "(photo number = position in the sorted `Teder_Photos/` list).",
             "- **graf**: graffiti panels rectified from those same site photos.",
             "- **procedural**: drawn by the texture pipeline, no image source.",
             "- **web / video**: third-party images. None should be left; `provenance.py --check` fails if one is.", "",
             "| Class | Textures | Used in the map |", "|---|---|---|"]
        for k in sorted(cnt):
            L.append("| %s | %d | %d |" % (k, cnt[k], used.get(k, 0)))
        L += ["", "| Texture | Class | Faces | Sources | Surface |", "|---|---|---|---|---|"]
        for n, r in sorted(res.items()):
            if r["skip"]:
                continue
            L.append("| `%s` | %s | %d | %s | %s |" % (n, "+".join(r["classes"]), r["faces"],
                                                     ", ".join(site_label(p) for p in r["sources"]) or "-",
                                                     r["surface"].replace("|", "/")))
        open(os.path.join(ROOT, a.md), "w").write("\n".join(L) + "\n")
        print("wrote", a.md)
    if a.check and third:
        sys.exit(1)


if __name__ == "__main__":
    main()
