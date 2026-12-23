#!/usr/bin/env python3
"""Darkness audit: read the compiled lightmaps of build/de_teder.bsp and report, for every playable space
(generator Voids: rooms, passages, stair cores, arcade, galleries, walkways, courtyard) plus a few extra
named zones (Jaffa canopy, east passage), how bright its floor and walls are.

For each BSP face the lightmap samples (style 0, RGB, post-gamma 0-255) are read; the face is assigned to
the smallest zone that contains a point 4 u in front of the face centre. Per zone we report:
  mean   = area-weighted mean luminance of all its faces' samples
  p10    = 10th percentile of the samples (dark corners)
  floor  = mean luminance of the upward-facing faces (what the player walks on)
  dark%  = share of samples below DARK (=24; reads as near-black in GoldSrc)
Exit code 1 if any zone has mean < MIN_MEAN or p10 < MIN_P10 (thresholds below), so the build can gate
on it.  Usage: python3 tools/light_audit.py [--bsp build/de_teder.bsp] [--quiet]
"""
import argparse
import math
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

DARK = 24
MIN_MEAN = 70      # zone mean below this = "dark room" (sunlit courtyard floor ~100-110)
MIN_P10 = 30       # 10 % of the zone's samples below this = "near-black corners"


def read_bsp(path):
    d = open(path, "rb").read()
    lumps = [struct.unpack_from("<ii", d, 4 + 8 * i) for i in range(15)]

    def lump(i):
        o, l = lumps[i]
        return d[o:o + l]

    planes = [struct.unpack_from("<4fi", lump(1), i * 20) for i in range(len(lump(1)) // 20)]
    verts = [struct.unpack_from("<3f", lump(3), i * 12) for i in range(len(lump(3)) // 12)]
    texinfo = [struct.unpack_from("<8f2i", lump(6), i * 40) for i in range(len(lump(6)) // 40)]
    faces = [struct.unpack_from("<hhihh4Bi", lump(7), i * 20) for i in range(len(lump(7)) // 20)]
    edges = [struct.unpack_from("<2H", lump(12), i * 4) for i in range(len(lump(12)) // 4)]
    surfedges = struct.unpack_from("<%di" % (len(lump(13)) // 4), lump(13))
    light = lump(8)
    m = lump(14)
    first, nfaces = struct.unpack_from("<ii", m, 56)       # model 0 = world
    return planes, verts, texinfo, faces, edges, surfedges, light, (first, nfaces)


def face_samples(face, planes, verts, texinfo, edges, surfedges, light):
    planenum, side, fe, ne, ti, s0, s1, s2, s3, lofs = face
    pts = []
    for k in range(ne):
        se = surfedges[fe + k]
        pts.append(verts[edges[se][0]] if se >= 0 else verts[edges[-se][1]])
    tx = texinfo[ti]
    if lofs < 0 or s0 == 255 or (tx[9] & 1):
        return pts, None, None
    vs = [tx[0:4], tx[4:8]]
    size = []
    for a in vs:
        vals = [p[0] * a[0] + p[1] * a[1] + p[2] * a[2] + a[3] for p in pts]
        size.append(int(math.ceil(max(vals) / 16.0) - math.floor(min(vals) / 16.0)) + 1)
    n = size[0] * size[1]
    raw = light[lofs:lofs + 3 * n]
    lum = [(raw[3 * i] + raw[3 * i + 1] + raw[3 * i + 2]) / 3.0 for i in range(len(raw) // 3)]
    pl = planes[planenum]
    normal = tuple(-c for c in pl[:3]) if side else tuple(pl[:3])
    return pts, lum, normal


def polygon_area(pts):
    if len(pts) < 3:
        return 0.0
    ax = ay = az = 0.0
    p0 = pts[0]
    for a, b in zip(pts[1:], pts[2:]):
        u = (a[0] - p0[0], a[1] - p0[1], a[2] - p0[2])
        v = (b[0] - p0[0], b[1] - p0[1], b[2] - p0[2])
        ax += u[1] * v[2] - u[2] * v[1]
        ay += u[2] * v[0] - u[0] * v[2]
        az += u[0] * v[1] - u[1] * v[0]
    return 0.5 * math.sqrt(ax * ax + ay * ay + az * az)


def zones():
    """Named audit zones (units): every named playable Void + extra outdoor/covered zones."""
    import building
    import lighting
    S = building.build_scene()
    out = []
    for v in S.voids:
        if v.name == "Arcade":          # spans the whole courtyard floor; strips audited separately
            out.append(("Courtyard floor", "court", v.b))
        elif v.kind in ("room", "passage", "stair", "gallery", "arcade", "yard", "wc") and v.name:
            out.append((v.name, v.kind, v.b))
    out += [(n, k, b) for n, k, b in lighting.extra_zones(S.levels)]
    # court last: largest, only catches what no covered zone owns
    for v in S.voids:
        if v.kind == "court" and v.name:
            out.append((v.name, v.kind, v.b))
    return out


def inside(b, p):
    return b[0] <= p[0] <= b[3] and b[1] <= p[1] <= b[4] and b[2] <= p[2] <= b[5]


def audit(bsp_path):
    planes, verts, texinfo, faces, edges, surfedges, light, (first, nf) = read_bsp(bsp_path)
    Z = zones()
    vol = [max(1, (b[3] - b[0]) * (b[4] - b[1]) * (b[5] - b[2])) for _n, _k, b in Z]
    acc = {i: dict(samples=[], w=0.0, s=0.0, fw=0.0, fs=0.0) for i in range(len(Z))}
    for fi in range(first, first + nf):
        pts, lum, n = face_samples(faces[fi], planes, verts, texinfo, edges, surfedges, light)
        if not lum:
            continue
        c = tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))
        q = (c[0] + 4 * n[0], c[1] + 4 * n[1], c[2] + 4 * n[2])
        best = None
        for i, (_name, _kind, b) in enumerate(Z):
            if inside(b, q) and (best is None or vol[i] < vol[best]):
                best = i
        if best is None:
            continue
        a = polygon_area(pts)
        m = sum(lum) / len(lum)
        A = acc[best]
        A["samples"] += lum
        A["w"] += a
        A["s"] += a * m
        if n[2] > 0.7:
            A["fw"] += a
            A["fs"] += a * m
    rows = []
    for i, (name, kind, b) in enumerate(Z):
        A = acc[i]
        if not A["samples"]:
            rows.append((name, kind, None, None, None, None))
            continue
        sm = sorted(A["samples"])
        p10 = sm[len(sm) // 10]
        dark = 100.0 * sum(1 for x in sm if x < DARK) / len(sm)
        rows.append((name, kind, A["s"] / A["w"] if A["w"] else 0, p10, A["fs"] / A["fw"] if A["fw"] else None, dark))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bsp", default=os.path.join(ROOT, "build", "de_teder.bsp"))
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    rows = audit(a.bsp)
    bad = []
    if not a.quiet:
        print("  %-30s %-8s %6s %6s %6s %6s" % ("zone", "kind", "mean", "p10", "floor", "dark%"))
    for name, kind, mean, p10, flo, dark in rows:
        if mean is None:
            if not a.quiet:
                print("  %-30s %-8s   (no lit faces)" % (name, kind))
            continue
        flag = ""
        if kind != "court" and (mean < MIN_MEAN or p10 < MIN_P10):
            flag = "  <-- DARK"
            bad.append(name)
        if not a.quiet or flag:
            print("  %-30s %-8s %6.0f %6.0f %6s %5.1f%s" % (name, kind, mean, p10, "%.0f" % flo if flo is not None else "-", dark, flag))
    print("light audit: %d zones, %d dark%s" % (len(rows), len(bad), (": " + ", ".join(bad)) if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
