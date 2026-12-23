"""Photo texture set (textures/teder.wad + textures/texinfo.json) + tool textures (textures/teder_dev.wad).

* Names are looked up case-insensitively; `canonical()` returns the exact WAD spelling (br_* lowercase,
  alpha textures keep their '{' prefix, tool textures CLIP/NULL/... uppercase, sky lowercase).
* `scale(name)` = (scale_u, scale_v) at 48 u/m from texinfo.json (separate U and V scales).
* A face's texture string may carry ALIGNMENT MODES after '|' (parsed by geom.Face.to_str), e.g.
  "br_fac_bay|fit" or "br_jaffa_ribbon|fv|zb232". See `parse()` and docs/cs-map.md.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXINFO = os.path.join(ROOT, "textures", "texinfo.json")
WAD_REAL = os.path.join(ROOT, "textures", "teder.wad")

INFO = {}        # lower name -> dict(w, h, su, sv, alpha)
CANON = {}       # lower name -> WAD spelling


def load(dev_textures):
    """dev_textures: {NAME: (size, ...)} from wad.TEXTURES (tool + dev textures in teder_dev.wad)."""
    INFO.clear()
    CANON.clear()
    for name, t in dev_textures.items():
        spelled = name.lower() if name == "SKY" else name
        CANON[name.lower()] = spelled
        INFO[name.lower()] = dict(w=t[0], h=t[0], su=float(t[3]), sv=float(t[3]), alpha=False)
    d = json.load(open(TEXINFO))
    for name, t in d["textures"].items():
        CANON[name.lower()] = name
        INFO[name.lower()] = dict(w=t["width"], h=t["height"], su=float(t["scale"][0]), sv=float(t["scale"][1]),
                                  alpha=bool(t.get("alpha")))
    return sorted(CANON.values())


def parse(tex):
    """'name|mode|mode' -> (name, [modes])."""
    parts = tex.split("|")
    return parts[0], parts[1:]


def canonical(name):
    return CANON.get(name.lower(), name)


def known(name):
    return name.lower() in INFO


def size(name):
    t = INFO.get(name.lower())
    return (t["w"], t["h"]) if t else (64, 64)


def scale(name):
    t = INFO.get(name.lower())
    return (t["su"], t["sv"]) if t else (1.0, 1.0)


def is_alpha(name):
    return name.startswith("{")


def real_names():
    return [n for n in CANON.values() if n.lower().startswith(("br_", "{br_"))]
