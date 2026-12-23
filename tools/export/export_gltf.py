#!/usr/bin/env python3
"""Engine-neutral glTF 2.0 export of Beit Romano / Teder (Tel Aviv) -> ONE binary .glb.

Usage (from the project root; numpy + Pillow from .venv):
    .venv/bin/python tools/export/export_gltf.py [--profile real|cs] [--tex DIR] [--out FILE.glb]
                                                [--max-tex PX] [--jpeg-quality Q] [--no-images]
Or: tools/export/export.sh [same options]

Source = the Python generator's scene (src/building.build_scene()), NOT a compiled map: all faces that a game
compiler would delete (roof tops, faces nobody can see from the playable area) are kept; only faces hidden inside
or between solid brushes are removed (tools/export/csg.py). Frame: metres, Y up, X = east (local +x along the
Jaffa Rd frontage), Z = -north (local -y). Origin = SW corner of the plot on the Jaffa Rd building line, y = 0 =
courtyard grade. Details: docs/export.md.
"""
import argparse
import io
import json
import math
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--profile", default="real", choices=("real", "cs"),
                help="geometry profile: real (true proportions, default) or cs (the game map as built)")
ap.add_argument("--tex", default=None, help="texture image dir (<name>.png); default: textures/hires if it has "
                                            "hires.json, else textures/src")
ap.add_argument("--out", default=os.path.join(ROOT, "build", "export", "beit_romano_teder.glb"))
ap.add_argument("--max-tex", type=int, default=2048, help="downscale images larger than this (px, longest side)")
ap.add_argument("--jpeg-quality", type=int, default=87)
ap.add_argument("--no-images", action="store_true", help="materials without images (fast geometry checks)")
ap.add_argument("--uv2", action="store_true",
                help="add the lightmap UV set (TEXCOORD_1, one material per texture + atlas) and write "
                     "<out>.lightmap_layout.json (input of the bake, tools/export/bake_lightmaps.py)")
ap.add_argument("--lightmaps", default=None, metavar="DIR",
                help="embed the baked lightmaps of DIR/lightmap.json (implies --uv2; the layout must match)")
ap.add_argument("--lm-texel", type=float, default=0.05, help="lightmap texel size at eye level (m)")
ap.add_argument("--lm-atlas", type=int, default=4096, help="lightmap atlas size (px)")
ARGS = ap.parse_args()
if ARGS.lightmaps:
    ARGS.uv2 = True
os.environ["TEDER_PROFILE"] = ARGS.profile          # read by src/spec.py at import time

sys.path.insert(0, os.environ.get("TEDER_SRC") or os.path.join(ROOT, "src"))   # TEDER_SRC: a frozen copy (dev)
sys.path.insert(0, HERE)
import numpy as np                     # noqa: E402
from PIL import Image                  # noqa: E402

import spec                            # noqa: E402
import geom                            # noqa: E402
import wad                             # noqa: E402
import textures                        # noqa: E402
import building                        # noqa: E402
import build_map                       # noqa: E402  (prop grouping, texture-light table)
import entities                        # noqa: E402  (bearing -> yaw)
import csg                             # noqa: E402
from glb import GLB                    # noqa: E402

assert getattr(spec, "PROFILE", "cs") == ARGS.profile, "src/spec.py did not pick up TEDER_PROFILE"

TOOL_TEX = {"null", "skip", "hint", "clip", "sky", "aaatrigger", "origin", "bevel", "solidhint", "black_hidden"}
GAME_SIGN = re.compile(r"^\{?br_(site_|dir_)", re.I)          # objective boards / floor rings / direction boards
DROP_CLASSES = {"env_sprite", "ambient_generic", "trigger_hurt", "cycler_sprite", "info_player_start",
                "info_player_deathmatch", "func_buyzone", "func_bomb_target", "info_map_parameters"}
BANNED = ["counter", "strike", "cstrike", "de_teder", "bomb", "terror", "hostage", "buy", "valve", "half-life",
          "halflife", "goldsrc", "xash", "hlrad", "ct_", " t spawn", "spawn"]
# texture names that would trip the no-game-words scan (harmless words, renamed in the glTF only)
NEUTRAL = {"br_counter_top": "br_bar_top", "br_oct_32": "br_octagon_32", "br_oct_34": "br_octagon_34",
           "br_oct_c": "br_octagon_c"}
SC = float(spec.SCALE)
OX, OY = spec.MAP_ORIGIN


# ------------------------------------------------------------------------------------------
# Frames
# ------------------------------------------------------------------------------------------

def u2g(p):
    """map units (x, y, z) -> glTF metres (X east, Y up, Z -north), origin = local spec origin."""
    return (p[0] / SC + OX, p[2] / SC, -(p[1] / SC + OY))


def m2g(x, y, z=0.0):
    """local metres (x east, y north, z up) -> glTF."""
    return (x, z, -y)


def n2g(n):
    return (n[0], n[2], -n[1])


def r3(v):
    return [round(float(c), 4) for c in v]


# ------------------------------------------------------------------------------------------
# Areas (naming)
# ------------------------------------------------------------------------------------------

def slug(s):
    s = re.sub(r"[^0-9a-zA-Z]+", "_", s.strip().lower()).strip("_")
    return s or "misc"


def _zones(L):
    fl = L["fl"]
    z = []
    for c in spec.STAIR_CORES:
        z.append((c["name"], c["rect"], None))
    z.append(("Romano stair", spec.NW["stair"], None))
    for r in spec.ROOMS:
        z.append((r["name"], r["rect"], r["level"]))
    for n, rc, lvl in spec.PROP_AREAS:
        z.append((n, rc, lvl))
    z += [("Gate passage", spec.GATE_PASSAGE, "ground"), ("North passage", spec.NORTH_PASSAGE, "ground"),
          ("Nuweiba passage", spec.NE_VESTIBULE, "ground"),
          ("East passage", (42.3, 45.9, 62.5, 53.5), "ground"),
          ("Simtat Beit HaBad", spec.LANE["rect"], None),
          ("Courtyard", (spec.COURT_X[0], spec.COURT_Y[0], spec.COURT_X[1], spec.COURT_Y[1]), "ground"),
          ("Gallery", (spec.COURT_X[0], 7.6, spec.COURT_X[1], spec.COURT_Y[1]), "first")]
    return z


def area_of(mx, my, zu, L):
    fl = L["fl"]
    lvl = "ground" if zu < fl["first"] - 8 else ("first" if zu < fl["second"] - 8 else "upper")
    for name, (x0, y0, x1, y1), lv in ZONES:
        if x0 - 0.05 <= mx <= x1 + 0.05 and y0 - 0.05 <= my <= y1 + 0.05 and (lv is None or lv == lvl):
            return name
    if my < 0:
        return "Jaffa Rd"
    if my > 61.0:
        return "Park HaMesila"
    return "building " + lvl


def bcentre(b):
    x0, y0, z0, x1, y1, z1 = b.bbox
    mx, my = geom.to_metres((x0 + x1) / 2, (y0 + y1) / 2)
    return mx, my, (z0 + z1) / 2


# ------------------------------------------------------------------------------------------
# Scene -> brush records
# ------------------------------------------------------------------------------------------

class Rec:
    __slots__ = ("b", "group", "cat", "order", "glass")

    def __init__(self, b, group, cat, order, glass=False):
        self.b, self.group, self.cat, self.order, self.glass = b, group, cat, order, glass


def is_game_sign(b):
    return any(GAME_SIGN.match(textures.parse(f.tex)[0]) for f in b.faces)


def has_alpha(b):
    return any(textures.parse(f.tex)[0].startswith("{") for f in b.faces)


def collect(S, L, report):
    recs = []

    def add(b, group, cat, glass=False):
        if is_game_sign(b):
            report["dropped_game_signs"] += 1
            return
        recs.append(Rec(b, group, cat, len(recs), glass))

    fl = L["fl"]

    def storey(zc):
        if zc < fl["first"]:
            return "ground_floor"
        if zc < fl["second"]:
            return "first_floor"
        if zc < fl["roof"]:
            return "upper_floors"
        return "roof"

    # worldspawn (map order)
    for b in S.world:
        k = b.kind
        if k in ("sky",):
            report["dropped_sky_brushes"] += 1
            continue
        if k == "hint":
            report["dropped_hint_brushes"] += 1
            continue
        if k == "clip":
            add(b, "stair_ramps", "ramp")
            continue
        if k == "neighbour":
            add(b, "surroundings/neighbour_buildings", "solid")
        elif k == "ground":
            add(b, "surroundings/ground", "solid")
        else:
            add(b, "structure/" + storey(bcentre(b)[2]), "solid")
    # map boundary walls (the sealing box's 4 sides): collision only
    bx0, by0, bx1, by1 = geom.rect_u(spec.MAP_BOUNDS)
    zb, zt = L["base"] - 56, L["sky"]
    t = 16
    for bb in ((bx0 - t, by0 - t, zb, bx0, by1 + t, zt), (bx1, by0 - t, zb, bx1 + t, by1 + t, zt),
               (bx0 - t, by0 - t, zb, bx1 + t, by0, zt), (bx0 - t, by1, zb, bx1 + t, by1 + t, zt)):
        recs.append(Rec(geom.box(*bb, "NULL", "boundary"), "boundary", "boundary", len(recs)))
    # detail: props by area (one node per area, as the game map's per-area brush entities)
    groups, rest = build_map.prop_groups(S.detail)
    for b in rest:
        mx, my, zc = bcentre(b)
        if b.kind == "stair":
            add(b, "stairs/" + slug(area_of(mx, my, zc, L)), "solid")
        else:
            add(b, "structure/details", "solid")
    for b in S.noclip:
        mx, my, zc = bcentre(b)
        cat = "card" if has_alpha(b) else "decal"
        add(b, "decals/" + slug(area_of(mx, my, zc, L)), cat)
    for b in S.detail_chop:
        mx, my, zc = bcentre(b)
        if b.kind == "prop":
            add(b, "props/" + slug(area_of(mx, my, zc, L)), "solid")
        else:
            add(b, "structure/details", "solid")
    for k, bl in sorted(groups.items()):
        if k.startswith("tree "):
            g = "trees/" + slug(k)
        else:
            g = "props/" + slug(k)
        for b in bl:
            add(b, g, "solid")
    # alpha / see-through brush entities, in the map's order
    for b in S.rails:
        add(b, "railings/gallery", "solid_alpha")
    for bl in S.balust:
        if not bl:
            continue
        mx, my, zc = bcentre(bl[0])
        for b in bl:
            add(b, "railings/" + slug(area_of(mx, my, zc, L)), "solid_alpha")
    for b in S.plants:
        add(b, "plants/courtyard", "card")
    for b in S.deco:
        mx, my, zc = bcentre(b)
        add(b, "dressing/" + slug(area_of(mx, my, zc, L)), "card")
    for i, bl in enumerate(S.festoon):
        for b in bl:
            add(b, "string_lights/group_%d" % (i + 1), "card")
    for k, bl in S.room_deco.items():
        for b in bl:
            add(b, "dressing/" + slug(k), "card")
    trees = spec.PARK["trees"]
    for bl in S.trees:
        if not bl:
            continue
        mx, my, _ = bcentre(bl[0])
        near = min(trees, key=lambda t_: (t_[0] - mx) ** 2 + (t_[1] - my) ** 2)
        for b in bl:
            add(b, "trees/" + slug("tree %d %d" % (round(near[0]), round(near[1]))), "card")
    for bl in S.signs:
        for b in bl:
            add(b, "signs", "decal")
    for bl in S.marks:
        for b in bl:
            add(b, "signs", "card")
    for b in S.glass:
        add(b, "glass/windows", "glass", glass=True)
    for bl in S.breakglass:
        for b in bl:
            add(b, "glass/windows", "glass", glass=True)
    for props, bl in S.extra_ents:
        if bl and props.get("classname") in DROP_CLASSES:
            report["dropped_entity_brushes"] += len(bl)
    return recs


# ------------------------------------------------------------------------------------------
# Geometry
# ------------------------------------------------------------------------------------------

def face_poly(f):
    """Face polygon (map units, floats) wound CCW seen from outside, + outward unit normal."""
    n = f.normal()
    poly = [tuple(float(c) for c in p) for p in f.verts]
    poly = csg._dedup(poly)
    if len(poly) < 3:
        return None, n
    nn = csg.newell(poly)
    if csg.dot(nn, n) < 0:
        poly.reverse()
    return poly, n


def face_plane_d(f, n):
    return csg.dot(n, f.p[1])


def make_clipper(r):
    planes = []
    for f in r.b.faces:
        n = f.normal()
        planes.append((n, csg.dot(n, f.p[1])))
    x0, y0, z0, x1, y1, z1 = r.b.bbox
    vs = r.b.mesh[0] if getattr(r.b, "mesh", None) else None
    if vs:
        xs, ys, zs = [v[0] for v in vs], [v[1] for v in vs], [v[2] for v in vs]
        x0, y0, z0, x1, y1, z1 = min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)
    return csg.Clipper(planes, (x0, y0, z0, x1, y1, z1), r.order, id(r.b))


def texdef(f):
    if getattr(f, "axes", None):
        u, v, su, sv, ou, ov = f.axes
        name = textures.canonical(textures.parse(f.tex)[0])
    else:
        name, u, v, su, sv, ou, ov = geom.face_texdef(f)
    W, H = textures.size(name)
    return name, u, v, su, sv, ou, ov, W, H


def tri_fan(poly):
    return [(0, i, i + 1) for i in range(1, len(poly) - 1)]


class MeshAcc:
    """Per node: material key -> lists of positions / normals / uvs (flat, per polygon) + indices."""

    def __init__(self):
        self.prims = {}

    def add(self, mat, poly_g, n_g, uvs, cat=None):
        p = self.prims.setdefault(mat, dict(pos=[], nrm=[], uv=[], idx=[], polys=[]))
        base = len(p["pos"])
        p["polys"].append((base, len(poly_g), cat))
        p["pos"] += poly_g
        p["nrm"] += [n_g] * len(poly_g)
        if uvs is not None:
            p["uv"] += uvs
        for a, b, c in tri_fan(poly_g):
            p["idx"].append((base + a, base + b, base + c))


def build_geometry(recs, report):
    vis_clip = [make_clipper(r) for r in recs if r.cat in ("solid", "decal") and not has_alpha(r.b) and not r.glass]
    col_clip = [make_clipper(r) for r in recs if r.cat in ("solid", "solid_alpha", "glass")]
    vidx, cidx = csg.Index(vis_clip), csg.Index(col_clip)
    visual, collision = {}, {}
    st = report["faces"]
    for r in recs:
        b = r.b
        if r.cat in ("ramp", "boundary"):
            # collision only, whole hull (no CSG: ramps overlap the steps on purpose)
            acc = collision.setdefault(r.cat, MeshAcc())
            for f in b.faces:
                poly, n = face_poly(f)
                if poly is None:
                    continue
                if r.cat == "boundary" and _boundary_skip(n, poly, b):
                    continue
                acc.add(None, [u2g(p) for p in poly], n2g(n), None)
            continue
        collide = r.cat in ("solid", "solid_alpha", "glass")
        for f in b.faces:
            name = textures.parse(f.tex)[0]
            drawable = name.lower() not in TOOL_TEX and name != ""
            if not drawable and not collide:
                continue
            poly, n = face_poly(f)
            if poly is None:
                continue
            area0 = csg.poly_area(poly)
            if drawable:
                st["visual_in"] += 1
                pieces = csg.clip_face(poly, n, r.order, id(b), vidx)
                kept = sum(csg.poly_area(p) for p in pieces)
                if not pieces:
                    st["visual_removed"] += 1
                elif kept < area0 - 0.5:
                    st["visual_trimmed"] += 1
                if pieces:
                    tname, u, v, su, sv, ou, ov, W, H = texdef(f)
                    mat = (tname, "glass" if r.glass else "")
                    acc = visual.setdefault(r.group, MeshAcc())
                    ng = n2g(n)
                    for pc in pieces:
                        ss = [(csg.dot(p, u) / su + ou) / W for p in pc]
                        tt = [(csg.dot(p, v) / sv + ov) / H for p in pc]
                        s0, t0 = math.floor(min(ss)), math.floor(min(tt))
                        acc.add(mat, [u2g(p) for p in pc], ng, [(s - s0, t_ - t0) for s, t_ in zip(ss, tt)],
                                cat=r.cat)
            if collide:
                pieces = csg.clip_face(poly, n, r.order, id(b), cidx)
                g = {"solid": "structure", "solid_alpha": "railings", "glass": "glass"}[r.cat]
                if r.cat == "solid" and (r.group.startswith("props/") or r.group.startswith("trees/")):
                    g = "props"
                acc = collision.setdefault(g, MeshAcc())
                for pc in pieces:
                    acc.add(None, [u2g(p) for p in pc], n2g(n), None)
    return visual, collision


def apply_uv2(visual):
    """Lightmap UV set: charts + atlases (tools/export/lightmap_uv.py). Re-keys every primitive by
    (texture, variant, atlas) and adds per-vertex 'uv2'. Returns (layout dict for the bake, info)."""
    import lightmap_uv as LM
    polys = []
    for path in sorted(visual):
        acc = visual[path]
        for mk in sorted(acc.prims):
            p = acc.prims[mk]
            pos = np.array(p["pos"], dtype=np.float64)
            for (start, cnt, cat) in p["polys"]:
                q = LM.Poly()
                q.prim, q.start, q.count, q.mat, q.group, q.cat = (path, mk), start, cnt, mk, path, cat
                q.pts = pos[start:start + cnt]
                q.n = tuple(float(c) for c in p["nrm"][start])
                q.area = csg.poly_area([tuple(v) for v in q.pts])
                q.t = LM.texel_size(path, cat, float(q.pts[:, 1].min()), ARGS.lm_texel)
                q.chart = None
                polys.append(q)
    charts, sizes, info = LM.build(polys, base=ARGS.lm_texel, atlas=ARGS.lm_atlas)
    info["overlap_px"] = LM.overlap_check(charts, sizes)
    if info["overlap_px"]:
        raise SystemExit("lightmap: %d px of overlapping charts" % info["overlap_px"])
    # every UV inside its chart's content rect (+ tiny epsilon)
    worst = 0.0
    for ch in charts:
        W, H = sizes[ch.atlas]
        w, h = (ch.h, ch.w) if ch.rot else (ch.w, ch.h)
        x0, y0, x1, y1 = (ch.x + LM.PAD) / W, (ch.y + LM.PAD) / H, (ch.x + LM.PAD + w) / W, (ch.y + LM.PAD + h) / H
        for q in ch.polys:
            uv = q.chart[1]
            worst = max(worst, float(np.max(np.maximum(0, np.stack([x0 - uv[:, 0], uv[:, 0] - x1,
                                                                    y0 - uv[:, 1], uv[:, 1] - y1])))))
    if worst > 1e-5:
        raise SystemExit("lightmap: UV outside its chart by %.2g" % worst)
    # re-key primitives by atlas
    by_prim = {}
    for q in polys:
        by_prim.setdefault(q.prim, []).append(q)
    uv_arrays = []
    for path in sorted(visual):
        acc = visual[path]
        new = {}
        for mk in sorted(acc.prims):
            p = acc.prims[mk]
            for q in by_prim[(path, mk)]:
                a, uv2 = q.chart
                d = new.setdefault(mk + (a,), dict(pos=[], nrm=[], uv=[], uv2=[], idx=[], polys=[]))
                base = len(d["pos"])
                s, c = q.start, q.count
                d["pos"] += p["pos"][s:s + c]
                d["nrm"] += p["nrm"][s:s + c]
                d["uv"] += p["uv"][s:s + c]
                d["uv2"] += [tuple(r) for r in uv2.tolist()]
                d["polys"].append((base, c, q.cat))
                for i in range(1, c - 1):
                    d["idx"].append((base, base + i, base + i + 1))
        acc.prims = new
        for mk in sorted(new):
            uv_arrays.append(np.array(new[mk]["uv2"], dtype=np.float64))
    info["hash"] = LM.layout_hash(uv_arrays)
    texel_area = {}
    for ch in charts:
        k = round(ch.t, 4)
        texel_area[k] = texel_area.get(k, 0.0) + ch.area
    info["area_m2_by_texel_m"] = {str(k): round(v, 1) for k, v in sorted(texel_area.items())}
    layout = dict(hash=info["hash"], atlases=[dict(w=w, h=h) for (w, h) in sizes], pad_px=LM.PAD,
                  charts=[[c.atlas, c.x, c.y, (c.h if c.rot else c.w) + 2 * LM.PAD,
                           (c.w if c.rot else c.h) + 2 * LM.PAD, [round(v, 4) for v in c.n], round(c.t, 4),
                           [round(float(v), 2) for v in np.mean(np.concatenate([q.pts for q in c.polys]), axis=0)],
                           c.polys[0].group]
                          for c in charts])
    return layout, info


def _boundary_skip(n, poly, b):
    """Keep only the inward faces of the 4 boundary walls (the side facing the playable area)."""
    x0, y0, z0, x1, y1, z1 = b.bbox
    bx0, by0, bx1, by1 = geom.rect_u(spec.MAP_BOUNDS)
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    if abs(n[2]) > 0.5:
        return True
    inside = bx0 < cx + n[0] * 8 < bx1 and by0 < cy + n[1] * 8 < by1
    return not inside


# ------------------------------------------------------------------------------------------
# Materials + images
# ------------------------------------------------------------------------------------------

METAL = re.compile(r"(metal|steel|alu|grille|grill|rail|balust|beam|shutter|chrome|keg|barrier|gate|fan|lamp_post|"
                   r"cable|pipe|duct|ac$|_ac_|condens|dumpster|fridge)")
GLASSY = re.compile(r"(glass|window_dk|win_bars|vitrine|_win$|mirror)")
EMISSIVE_STRENGTH = lambda i: round(max(1.0, min(10.0, i / 250.0)), 2)   # noqa: E731


def material_params(name, variant):
    low = name.lower()
    m = {"metallicFactor": 0.0, "roughnessFactor": 0.85}
    if METAL.search(low):
        m = {"metallicFactor": 0.5, "roughnessFactor": 0.55}
    if GLASSY.search(low):
        m = {"metallicFactor": 0.0, "roughnessFactor": 0.15}
    if variant == "glass":
        m = {"metallicFactor": 0.0, "roughnessFactor": 0.05}
    return m


def find_tex_dir():
    if ARGS.tex:
        return ARGS.tex, os.path.exists(os.path.join(ARGS.tex, "hires.json"))
    hi = os.path.join(ROOT, "textures", "hires")
    if os.path.exists(os.path.join(hi, "hires.json")):
        return hi, True
    return os.path.join(ROOT, "textures", "src"), False


def load_image(name, tdir):
    """-> (PIL image or None, source path)."""
    for d in (tdir, os.path.join(ROOT, "textures", "src")):
        p = os.path.join(d, name + ".png")
        if os.path.exists(p):
            return Image.open(p), p
    if name.upper() in wad.TEXTURES:                    # dev texture: flat colour from the generator's table
        t = wad.TEXTURES[name.upper()]
        return Image.new("RGB", (t[0], t[0]), t[1]), "generated:" + name
    return None, None


def encode_image(im, alpha):
    if max(im.size) > ARGS.max_tex:
        k = ARGS.max_tex / float(max(im.size))
        im = im.resize((max(1, round(im.size[0] * k)), max(1, round(im.size[1] * k))), Image.LANCZOS)
    buf = io.BytesIO()
    if alpha:
        im.convert("RGBA").save(buf, "PNG", optimize=True)
        return buf.getvalue(), "image/png", im.size
    im.convert("RGB").save(buf, "JPEG", quality=ARGS.jpeg_quality, optimize=True, progressive=False)
    return buf.getvalue(), "image/jpeg", im.size


# ------------------------------------------------------------------------------------------
# Lights
# ------------------------------------------------------------------------------------------

POINT_CD_PER_UNIT = 12.5 / 175.0      # candela per HL "_light" brightness unit (175 -> 12.5 cd), see docs
SUN_LUX = 4.0


def quat_from_neg_z(v):
    """Quaternion (x, y, z, w) rotating (0, 0, -1) onto unit vector v."""
    a = (0.0, 0.0, -1.0)
    c = csg.cross(a, v)
    d = csg.dot(a, v)
    if d < -0.999999:
        return (1.0, 0.0, 0.0, 0.0)
    w = 1.0 + d
    q = (c[0], c[1], c[2], w)
    l = math.sqrt(sum(x * x for x in q))
    return tuple(x / l for x in q)


def collect_lights(S, L, profile):
    pts = [(x, y, z, col, None) for (x, y, z, col) in S.lights]
    for props, bl in S.extra_ents:
        if props.get("classname") == "light":
            x, y, z = (float(c) for c in props["origin"].split())
            col = tuple(int(c) for c in props["_light"].split())
            pts.append((x, y, z, col, props.get("style")))
    out = []
    for (x, y, z, col, style) in pts:
        r, g, b, i = col
        mx = max(r, g, b) or 1
        mxm, mym = geom.to_metres(x, y)
        out.append(dict(pos=u2g((x, y, z)), color=(r / mx, g / mx, b / mx), intensity=i * POINT_CD_PER_UNIT,
                        area=area_of(mxm, mym, z, L), source=dict(rgb=[r, g, b], brightness=i),
                        flicker=style == "3"))
    return out


def sun_direction():
    sun = spec.SUN
    yaw = math.radians(entities.map_bearing_to_yaw((sun["from_bearing"] + 180.0) % 360.0))
    el = math.radians(-sun["pitch"])
    d_local = (math.cos(el) * math.cos(yaw), math.cos(el) * math.sin(yaw), -math.sin(el))   # light travel
    return n2g(d_local)


# ------------------------------------------------------------------------------------------
# Markers
# ------------------------------------------------------------------------------------------

def box_marker(name, kind, rects, z0, z1, **extra):
    """Axis-aligned box(es) in local metres -> marker dict (glTF frame min/max + local)."""
    xs0 = min(r[0] for r in rects); ys0 = min(r[1] for r in rects)
    xs1 = max(r[2] for r in rects); ys1 = max(r[3] for r in rects)
    boxes = []
    for r in rects:
        a, b = m2g(r[0], r[1], z0), m2g(r[2], r[3], z1)
        boxes.append(dict(min=r3([min(a[i], b[i]) for i in range(3)]), max=r3([max(a[i], b[i]) for i in range(3)])))
    c = m2g((xs0 + xs1) / 2, (ys0 + ys1) / 2, z0)
    d = dict(kind=kind, centre=r3(c), boxes=boxes,
             local=dict(rects_m=[list(map(float, r)) for r in rects], z0_m=round(z0, 3), z1_m=round(z1, 3)))
    d.update(extra)
    return name, d


def grid_points(cfg, z_m):
    p = cfg["pitch_u"] / SC
    out = []
    for r_ in range(cfg["rows"]):
        for c in range(cfg["cols"]):
            x = cfg["center"][0] + (c - (cfg["cols"] - 1) / 2) * p
            y = cfg["center"][1] + (r_ - (cfg["rows"] - 1) / 2) * p
            out.append(r3(m2g(x, y, z_m)))
    return out


def heading_g(map_yaw_deg):
    """Map yaw (deg CCW from local +x) -> unit facing vector in glTF."""
    a = math.radians(map_yaw_deg)
    return r3(n2g((math.cos(a), math.sin(a), 0.0)))


def build_markers(S, L):
    fl = L["fl"]
    M = []
    base_m = L["base"] / SC
    # start areas
    for nm, cfg, z, label in (("start_south_jaffa_rd", spec.T_SPAWN, base_m, "Jaffa Rd (south), street side"),
                              ("start_north_park", spec.CT_SPAWN, 0.0, "Park HaMesila (north)")):
        c = cfg["center"]
        M.append((nm, dict(kind="start_area", label=label, centre=r3(m2g(c[0], c[1], z)),
                           points=grid_points(cfg, z), facing=heading_g(cfg["angle"]),
                           local=dict(centre_m=list(c), z_m=round(z, 3)))))
    # objective areas
    names = {"A": ("area_nuweiba", "Nuweiba record bar: room + the passage in front of it"),
             "B": ("area_romano", "Romano: first-floor room + the terrace in front of it")}
    for s in spec.BOMBSITES:
        nm, label = names[s["name"]]
        z0 = fl[s["level"]] / SC
        M.append(box_marker(nm, "objective_area", s["rects"], z0, z0 + s["h"], label=label, level=s["level"]))
    # floor levels
    lv = {k: round(v / SC, 4) for k, v in fl.items() if k != "fifth"}
    lv["street"] = round(base_m, 4)
    M.append(("floor_levels", dict(kind="floor_levels", levels_m=lv,
                                   ceilings_m={k: round(v / SC, 4) for k, v in L["ceil"].items()})))
    # rooms / venues / spaces: spec rooms + every named void (union bbox per name)
    spaces = {}
    for v in S.voids:
        if not v.name or v.kind in ("window", "recess", "plan_only", "door", "opening", "sky"):
            continue
        b = v.b
        x0, y0 = geom.to_metres(b[0], b[1])
        x1, y1 = geom.to_metres(b[3], b[4])
        e = spaces.setdefault(v.name, dict(kind=v.kind, rects=[], z0=b[2] / SC, z1=b[5] / SC))
        e["rects"].append((round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3)))
        e["z0"], e["z1"] = min(e["z0"], b[2] / SC), max(e["z1"], b[5] / SC)
    room_levels = {r["name"]: r["level"] for r in spec.ROOMS}
    for nm, e in sorted(spaces.items()):
        mn, d = box_marker("space_" + slug(nm), "space", e["rects"], e["z0"], e["z1"], label=nm,
                           space_kind=e["kind"], floor_m=round(e["z0"], 3))
        if nm in room_levels:
            d["level"] = room_levels[nm]
        M.append((mn, d))
    # entrances
    ep = spec.EAST_PASSAGE_OUT
    def _lerp(a, b, t_):
        return a + (b - a) * t_
    tx = (ep["door_x"] - ep["x"][0]) / (ep["x"][1] - ep["x"][0])
    ys, yn = _lerp(*ep["south"], tx), _lerp(*ep["north"], tx)
    gp, npas = spec.GATE_PASSAGE, spec.NORTH_PASSAGE
    jk = [r for r in spec.ROOMS if r["name"] == "Jazz Kissa"][0]["rect"]
    js = [r for r in spec.ROOMS if r["name"] == "Jaffa shop"][0]["rect"]
    ent = [("entrance_gate_jaffa_rd", "Vehicle gate from Jaffa Rd into the gate passage (gate leaves at the gate line)",
            (gp[0], 0.0), (gp[2], 0.0), 0.0, spec.GATE_PASSAGE_H, (0, 1),
            dict(gate_line_y_m=spec.GATE["y"], gate_opening_x_m=list(spec.GATE["opening"]))),
           ("entrance_north_passage_park", "North passage between the courtyard and Park HaMesila",
            (npas[0], 63.6), (npas[2], 63.6), 0.0, 3.0, (0, -1), {}),
           ("entrance_east_passage_simtat", "Double doors from the east passage onto Simtat Beit HaBad",
            (ep["door_x"], ys), (ep["door_x"], yn), ep["rise"], ep["rise"] + 2.5, (-1, 0), {}),
           ("entrance_jazz_kissa_park", "Jazz Kissa's north door / tunnel to the park",
            (jk[0] + 0.4, jk[3] + 4.0), (jk[0] + 3.0, jk[3] + 4.0), 0.0, spec.DOOR_H, (0, -1), {}),
           ("entrance_jaffa_shop_street", "Shop door on Jaffa Rd (back route via the service corridor)",
            (js[0] + 2.0, 0.0), (js[0] + 4.2, 0.0), 0.0, spec.DOOR_H, (0, 1), {})]
    for nm, label, a, b, z0, z1, inward, extra in ent:
        c = m2g((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, z0)
        d = dict(kind="entrance", label=label, centre=r3(c), width_m=round(math.hypot(b[0] - a[0], b[1] - a[1]), 3),
                 height_m=round(z1 - z0, 3), inward=r3(n2g((inward[0], inward[1], 0))),
                 local=dict(a_m=list(a), b_m=list(b), z_m=z0), **extra)
        M.append((nm, d))
    # stairs (cores between ground and first floor)
    for c in spec.STAIR_CORES:
        M.append(box_marker("stair_" + slug(c["name"]), "stair", [c["rect"]], 0.0, fl["first"] / SC,
                            label=c["name"] + " (ground floor <-> first floor)"))
    M.append(box_marker("stair_romano_stair", "stair", [spec.NW["stair"]], 0.0, fl["first"] / SC,
                        label="Romano stair (ground floor <-> first floor)"))
    # site-wide reference
    b = math.radians(spec.NORTH_AXIS_BEARING)
    north_local = (math.sin(-b), math.cos(-b))      # true north in local x/y (local +y = bearing 342 deg)
    M.append(("site_reference", dict(
        kind="reference", label="Beit Romano, Derech Yafo 9, Tel Aviv",
        true_north=r3(n2g((north_local[0], north_local[1], 0.0))),
        local_north_axis_bearing_deg=spec.NORTH_AXIS_BEARING,
        geo=dict(point_local_m=[22.75, 0.0, 0.0], point_gltf=r3(m2g(22.75, 0.0, 0.0)), lat=32.060388, lon=34.769456,
                 ground_asl_m=14.8, note="main gate on the Jaffa Rd building line (docs/building.md)"),
        sun=dict(from_bearing_deg=spec.SUN["from_bearing"], elevation_deg=-spec.SUN["pitch"],
                 direction_gltf=r3(sun_direction())),
        extent_gltf=dict(min=r3(m2g(spec.MAP_BOUNDS[0], spec.MAP_BOUNDS[3], base_m)),
                         max=r3(m2g(spec.MAP_BOUNDS[2], spec.MAP_BOUNDS[1], L["sky"] / SC))))))
    return M


# ------------------------------------------------------------------------------------------
# Main
# ------------------------------------------------------------------------------------------

def main():
    t0 = time.time()
    global ZONES
    textures.load(wad.TEXTURES)
    S = building.build_scene()
    L = S.levels
    ZONES = _zones(L)
    report = dict(profile=ARGS.profile, dropped_game_signs=0, dropped_sky_brushes=0, dropped_hint_brushes=0,
                  dropped_entity_brushes=0, faces=dict(visual_in=0, visual_removed=0, visual_trimmed=0))
    report["dropped_entities"] = sorted({p["classname"] for p, _ in S.extra_ents if p["classname"] in DROP_CLASSES})
    recs = collect(S, L, report)
    visual, collision = build_geometry(recs, report)
    layout = lminfo = lmdata = None
    if ARGS.uv2:
        layout, lminfo = apply_uv2(visual)
        if ARGS.lightmaps:
            lmdata = json.load(open(os.path.join(ARGS.lightmaps, "lightmap.json")))
            if lmdata["layout_hash"] != layout["hash"]:
                raise SystemExit("lightmaps in %s were baked on another geometry / UV layout (hash %s, now %s): "
                                 "re-run the bake (tools/export/export.sh --bake)"
                                 % (ARGS.lightmaps, lmdata["layout_hash"], layout["hash"]))
    t1 = time.time()

    tdir, hires = find_tex_dir()
    asset = {"version": "2.0", "generator": "beit_romano_teder tools/export/export_gltf.py",
             "copyright": "see docs/export.md",
             "extras": {"title": "Beit Romano / Teder, Derech Yafo 9, Tel Aviv",
                        "profile": ARGS.profile, "source_version": spec.VERSION,
                        "units": "metres",
                        "frame": "right-handed, Y up; X = east (local +x, along the Jaffa Rd frontage), "
                                 "Z = -north (local +y = the building's long axis, real bearing 342 deg); "
                                 "origin = SW corner of the plot on the Jaffa Rd building line, Y 0 = courtyard "
                                 "grade",
                        "scenes": "scene 0 'visual' (default): meshes, lights, markers; scene 1 'collision': "
                                  "trimesh collision meshes (nodes ending in -colonly)",
                        "lighting": "unbaked; KHR_lights_punctual (relative scale: sun %.0f lux, lamps in cd, "
                                    "see docs/export.md)" % SUN_LUX,
                        "textures": "real-world texel scale; UVs normalised per texture so higher-resolution "
                                    "images of the same texture drop in unchanged",
                        "texture_source": os.path.relpath(tdir, ROOT)}}
    if lmdata:
        asset["extras"]["lighting"] = ("unbaked: KHR_lights_punctual (relative scale: sun %.0f lux, lamps in cd); "
                                       "BAKED (optional layer): lightmaps on TEXCOORD_1 per material, "
                                       "MSFT_lightmap + extras.lightmap; decode: linear = srgb_to_linear(texel) x "
                                       "intensity, colour = base colour x that (docs/export.md 'Baked lighting')"
                                       % SUN_LUX)
        asset["extras"]["lightmap"] = {k: v for k, v in lmdata.items() if k not in ("atlases",)}
    G = GLB(asset)
    G.add("samplers", {"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497})

    # materials
    mat_index, tex_index, img_bytes = {}, {}, 0
    used = sorted({m for acc in visual.values() for m in acc.prims})
    texlights = build_map.TEXLIGHTS
    n_img = 0
    atlases_of = {}
    for mk in used:
        if len(mk) > 2:
            atlases_of.setdefault(mk[:2], set()).add(mk[2])
    lm_tex = []
    if lmdata:
        G.add("samplers", {"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071})
        for k, a in enumerate(lmdata["atlases"]):
            data = open(os.path.join(ARGS.lightmaps, a["file"]), "rb").read()
            ii = G.image(data, "image/png", "lightmap_%d" % k)
            lm_tex.append(G.add("textures", {"sampler": 1, "source": ii, "name": "lightmap_%d" % k}))
            img_bytes += len(data)
            n_img += 1
        G.ext_used.add("MSFT_lightmap")
    mat_atlas = {}
    for mk in used:
        name, variant = mk[0], mk[1]
        atlas = mk[2] if len(mk) > 2 else None
        alpha = name.startswith("{")
        if name not in tex_index and not ARGS.no_images:
            im, src = load_image(name, tdir)
            if im is None:
                print("WARN: no image for", name)
                tex_index[name] = None
            else:
                data, mime, size = encode_image(im, alpha)
                ii = G.image(data, mime, NEUTRAL.get(name, name))
                tex_index[name] = G.add("textures", {"sampler": 0, "source": ii, "name": NEUTRAL.get(name, name)})
                img_bytes += len(data)
                n_img += 1
        m = {"name": NEUTRAL.get(name, name) + ("_glass" if variant else ""),
             "pbrMetallicRoughness": material_params(name, variant)}
        if atlas is not None and len(atlases_of[mk[:2]]) > 1:
            m["name"] += "_lm%d" % atlas
        if atlas is not None:
            mat_atlas[m["name"]] = atlas
        ti = tex_index.get(name)
        if ti is not None:
            m["pbrMetallicRoughness"]["baseColorTexture"] = {"index": ti}
        if alpha:
            m["alphaMode"] = "MASK"
            m["alphaCutoff"] = 0.5
        if variant == "glass":
            m["alphaMode"] = "BLEND"
            m["pbrMetallicRoughness"]["baseColorFactor"] = [1.0, 1.0, 1.0, round(70 / 255.0, 3)]
            m["doubleSided"] = True
        tl = texlights.get(name.lower())
        if tl:
            r, g, b, i = tl
            mx = max(r, g, b)
            m["emissiveFactor"] = [round(r / mx, 3), round(g / mx, 3), round(b / mx, 3)]
            if ti is not None:
                m["emissiveTexture"] = {"index": ti}
            m["extensions"] = {"KHR_materials_emissive_strength": {"emissiveStrength": EMISSIVE_STRENGTH(i)}}
            G.ext_used.add("KHR_materials_emissive_strength")
        if lmdata:
            k_ = lmdata["scale"]
            m.setdefault("extensions", {})["MSFT_lightmap"] = {
                "lightmapTexture": {"index": lm_tex[atlas], "texCoord": 1}, "lightmapFactor": [k_, k_, k_]}
            m["extras"] = {"lightmap": {"texture": lm_tex[atlas], "texCoord": 1, "intensity": k_,
                                        "encoding": lmdata["encoding"]}}
        mat_index[mk] = G.add("materials", m)

    # node tree (visual)
    nodes_children = {}           # path -> list of child node indices

    def node(name, **kw):
        d = {"name": name}
        d.update(kw)
        return G.add("nodes", d)

    tri_vis = 0
    group_tris = {}
    for path in sorted(visual):
        acc = visual[path]
        prims = []
        ntri = 0
        for mk in sorted(acc.prims):
            p = acc.prims[mk]
            pos = np.array(p["pos"], dtype=np.float32)
            nrm = np.array(p["nrm"], dtype=np.float32)
            uv = np.array(p["uv"], dtype=np.float32)
            idx = np.array(p["idx"], dtype=np.uint32)
            uv2 = np.array(p["uv2"], dtype=np.float32) if "uv2" in p else None
            ntri += len(idx)
            prims.append(G.primitive(pos, nrm, uv, idx, mat_index[mk], uv2=uv2))
        tri_vis += ntri
        group_tris[path] = ntri
        mi = G.add("meshes", {"name": path.split("/")[-1], "primitives": prims})
        ni = node(path.split("/")[-1], mesh=mi)
        parent = path.rsplit("/", 1)[0] if "/" in path else ""
        nodes_children.setdefault(parent, []).append(ni)

    # group parents (paths are at most two levels: "props/teder_bar")
    top = list(nodes_children.get("", []))
    for parent in sorted(k for k in nodes_children if k):
        top.append(node(parent, children=nodes_children[parent]))

    # lights
    lights = collect_lights(S, L, ARGS.profile)
    G.ext_used.add("KHR_lights_punctual")
    ldefs, lkey = [], {}
    light_nodes = []
    for i, l in enumerate(lights):
        k = (tuple(round(c, 3) for c in l["color"]), round(l["intensity"], 2))
        if k not in lkey:
            lkey[k] = len(ldefs)
            ldefs.append({"type": "point", "color": list(k[0]), "intensity": k[1], "range": 12.0,
                          "name": "lamp_%d" % len(ldefs)})
        light_nodes.append(node("light_%03d_%s" % (i + 1, slug(l["area"])), translation=r3(l["pos"]),
                                extensions={"KHR_lights_punctual": {"light": lkey[k]}},
                                extras=dict(area=l["area"], source=l["source"], flicker=l["flicker"])))
    sun = spec.SUN
    sc = sun["color"]
    mxc = max(sc)
    ldefs.append({"type": "directional", "name": "sun", "color": [round(c / mxc, 3) for c in sc],
                  "intensity": SUN_LUX})
    q = quat_from_neg_z(sun_direction())
    light_nodes.append(node("sun", rotation=r3(q), extensions={"KHR_lights_punctual": {"light": len(ldefs) - 1}},
                            extras=dict(from_bearing_deg=sun["from_bearing"], elevation_deg=-sun["pitch"],
                                        sky_fill_rgb=list(sun["diffuse"]))))
    top.append(node("lights", children=light_nodes))

    # markers
    markers = build_markers(S, L)
    mk_nodes = []
    for nm, d in markers:
        kw = {}
        if "centre" in d:
            kw["translation"] = d["centre"]
        mk_nodes.append(node(nm, extras=d, **kw))
    top.append(node("markers", children=mk_nodes))
    root = node("beit_romano_teder", children=top)

    # collision scene
    tri_col = 0
    col_nodes = []
    col_names = {"structure": "structure-colonly", "props": "props-colonly", "railings": "railings-colonly",
                 "glass": "glass-colonly", "ramp": "stair_ramps-colonly", "boundary": "boundary-colonly"}
    col_tris = {}
    for g in ("structure", "props", "railings", "glass", "ramp", "boundary"):
        acc = collision.get(g)
        if not acc:
            continue
        p = acc.prims[None]
        pos = np.array(p["pos"], dtype=np.float64)
        idx = np.array(p["idx"], dtype=np.int64)
        # weld identical positions (1 mm)
        key = np.round(pos * 1000).astype(np.int64)
        uniq, inv = np.unique(key, axis=0, return_inverse=True)
        inv = inv.reshape(-1)
        upos = np.zeros((len(uniq), 3))
        upos[inv] = pos
        idx = inv[idx]
        ok = (idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 0] != idx[:, 2])
        idx = idx[ok]
        tri_col += len(idx)
        col_tris[col_names[g]] = int(len(idx))
        mi = G.add("meshes", {"name": col_names[g], "primitives": [G.primitive(upos.astype(np.float32), None, None,
                                                                                idx.astype(np.uint32))]})
        ex = {"collision": "trimesh"}
        if g == "ramp":
            ex["note"] = "smooth slopes over every stair flight: use instead of (or together with) the steps"
        if g == "boundary":
            ex["note"] = "invisible walls at the edge of the modelled area"
        col_nodes.append(node(col_names[g], mesh=mi, extras=ex))
    col_root = node("collision", children=col_nodes)

    G.j["scenes"] = [{"name": "visual", "nodes": [root]}, {"name": "collision", "nodes": [col_root]}]
    G.j["scene"] = 0
    G.j["extensions"] = {"KHR_lights_punctual": {"lights": ldefs}}

    # NO-game-reference scan of the JSON chunk
    js = json.dumps(G.to_json(), ensure_ascii=False).lower()
    hits = {w: js.count(w) for w in BANNED if w in js}
    if hits:
        for w in hits:
            for m_ in re.finditer(re.escape(w), js):
                print("  ...%s..." % js[max(0, m_.start() - 60):m_.end() + 40])
                break
        print("ERROR: banned words in the glTF JSON:", hits)
        sys.exit(2)

    os.makedirs(os.path.dirname(ARGS.out), exist_ok=True)
    total, _ = G.write(ARGS.out)
    if layout:
        layout["materials"] = mat_atlas
        with open(os.path.splitext(ARGS.out)[0] + ".lightmap_layout.json", "w") as f:
            json.dump(layout, f, separators=(",", ":"))
    # markers sidecar
    side = os.path.splitext(ARGS.out)[0] + ".markers.json"
    with open(side, "w") as f:
        json.dump({"frame": asset["extras"]["frame"], "units": "metres",
                   "markers": {nm: d for nm, d in markers}}, f, indent=1, ensure_ascii=False)
    side_txt = open(side).read().lower()
    side_hits = [w for w in BANNED if w in side_txt]
    if side_hits:
        print("ERROR: banned words in the markers sidecar:", side_hits)
        sys.exit(2)

    st = report["faces"]
    stats = dict(report, file=os.path.relpath(ARGS.out, ROOT), bytes=total, mb=round(total / 1e6, 2),
                 triangles_visual=tri_vis, triangles_collision=tri_col, nodes=len(G.j["nodes"]),
                 meshes=len(G.j["meshes"]), materials=len(G.j["materials"]), images=n_img,
                 image_mb=round(img_bytes / 1e6, 2), lights=len(lights) + 1, markers=len(markers),
                 texture_dir=os.path.relpath(tdir, ROOT), hires=hires, collision_triangles=col_tris,
                 seconds=dict(geometry=round(t1 - t0, 1), total=round(time.time() - t0, 1)),
                 banned_word_hits=0, lightmap_uv=lminfo, lightmaps=(dict(dir=os.path.relpath(ARGS.lightmaps, ROOT),
                 **{k: v for k, v in lmdata.items() if k != "atlases"}) if lmdata else None),
                 top_groups_by_triangles=sorted(group_tris.items(), key=lambda kv: -kv[1])[:15])
    with open(os.path.splitext(ARGS.out)[0] + ".stats.json", "w") as f:
        json.dump(stats, f, indent=1)
    print("faces in %d: removed %d fully hidden, trimmed %d partly hidden" % (st["visual_in"], st["visual_removed"],
                                                                           st["visual_trimmed"]))
    print("dropped: %d game-sign brushes, %d sky, %d hint, %d entity brushes; entities %s"
          % (report["dropped_game_signs"], report["dropped_sky_brushes"], report["dropped_hint_brushes"],
             report["dropped_entity_brushes"], ", ".join(report["dropped_entities"]) or "-"))
    print("triangles: visual %d, collision %d; nodes %d, meshes %d, materials %d, images %d (%.1f MB), lights %d, "
          "markers %d" % (tri_vis, tri_col, len(G.j["nodes"]), len(G.j["meshes"]), len(G.j["materials"]), n_img,
                          img_bytes / 1e6, len(lights) + 1, len(markers)))
    print("textures from %s%s" % (os.path.relpath(tdir, ROOT), " (hi-res)" if hires else ""))
    if lminfo:
        print("lightmap UV: %d charts, %d atlas(es) %s, fill %s, hash %s%s" % (
            lminfo["charts"], lminfo["atlases"], lminfo["atlas_sizes"], lminfo["fill"], lminfo["hash"],
            ", lightmaps embedded from " + os.path.relpath(ARGS.lightmaps, ROOT) if lmdata else ""))
    print("name scan: 0 hits")
    print("wrote %s (%.1f MB) + %s in %.1f s" % (os.path.relpath(ARGS.out, ROOT), total / 1e6,
                                                 os.path.relpath(side, ROOT), time.time() - t0))


if __name__ == "__main__":
    main()
