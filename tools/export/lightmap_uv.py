"""Lightmap UV set (glTF TEXCOORD_1) for the export: charts from the planar convex faces, packed into atlases.

Used by export_gltf.py --uv2 / --lightmaps (docs/export.md "Baked lighting"). Deterministic: the same polygons in
the same order always give the same layout (the layout hash ties a bake to the geometry it was baked on).

Rules
  * a chart = one polygon, or several polygons of the SAME material on the SAME plane whose 2D boxes touch and
    whose union box wastes little (<= MERGE_WASTE x their area): floors / walls split by the CSG become one chart,
    so there is no seam inside a plane;
  * texel size per polygon (metres per lightmap pixel): see texel_size();
  * every chart is a rectangle in its plane frame (U horizontal on walls, U = east on floors), at least MIN_PX
    pixels each way (thin faces get stretched so a pixel centre always lies inside), PAD pixels of gutter on
    each side (filled by the bake's margin), rotated 90 deg when taller than wide, shelf-packed (next-fit,
    decreasing height) into ATLAS x ATLAS images;
  * more than one atlas: materials are distributed first (largest first, onto the least loaded atlas), so a
    material normally sits in one atlas (one glTF material per (texture, atlas)).
"""
import hashlib
import math

import numpy as np

ATLAS = 4096
PAD = 3            # px of gutter on each side of a chart (6 px between two charts: bilinear + mip level 2)
MIN_PX = 2
MERGE_WASTE = 1.3


def texel_size(group, cat, y_min, base):
    """Metres per lightmap pixel for a polygon of node `group`, category `cat` (solid/decal/card/...), lowest
    point y_min (glTF Y = height, m). `base` = the eye-level density."""
    if group.startswith("surroundings/neighbour"):
        return base * 5.0                     # neighbours' massing, mostly far / above eye level
    if group.startswith("surroundings/"):
        return base * 2.4                     # road, sidewalks, park lawn
    if group.startswith("structure/roof"):
        return base * 4.0
    if group.startswith(("trees/", "string_lights/", "plants/")):
        return base * 2.0                     # leaf cards, festoon cables + bulbs, pots
    if group.startswith("structure/upper_floors") or y_min > 8.0:
        return base * 2.0                     # facades above the gallery
    if cat == "card":
        return base * 1.2
    return base


def _frame(n):
    nx, ny, nz = n
    if abs(ny) > 0.7:                         # floor / ceiling: U = east projected on the plane
        e = np.array([1.0, 0.0, 0.0])
    else:                                     # wall: U horizontal
        e = np.cross(np.array([0.0, 1.0, 0.0]), np.array(n))
        if np.linalg.norm(e) < 1e-6:
            e = np.array([1.0, 0.0, 0.0])
    nn = np.array(n, dtype=np.float64)
    u = e - nn * np.dot(e, nn)
    u /= np.linalg.norm(u)
    v = np.cross(nn, u)
    return u, v


class Poly:
    __slots__ = ("prim", "start", "count", "mat", "group", "cat", "n", "pts", "area", "t", "chart")


class Chart:
    __slots__ = ("polys", "box", "area", "t", "U", "V", "w", "h", "rot", "atlas", "x", "y", "n", "mat")


def build(polys, base=0.05, atlas=ATLAS, max_atlases=8):
    """polys: list of Poly (pts = np array k x 3 glTF metres, n = unit normal). Fills poly.chart and returns
    (charts, atlases [(w, h)], info dict)."""
    # ---- group by material + plane + density
    groups = {}
    for p in polys:
        n = p.n
        d = float(np.dot(p.pts[0], n))
        key = (p.mat, round(n[0], 3), round(n[1], 3), round(n[2], 3), round(d, 3), p.t)
        groups.setdefault(key, []).append(p)
    charts = []
    for key, gl in groups.items():
        n = gl[0].n
        U, V = _frame(n)
        items = []
        for p in gl:
            uu = p.pts @ U
            vv = p.pts @ V
            items.append((float(vv.min()), float(uu.min()), p, (float(uu.min()), float(vv.min()),
                                                                 float(uu.max()), float(vv.max()))))
        items.sort(key=lambda it: (round(it[0], 4), round(it[1], 4)))
        open_ = []               # clusters of this plane: [box, area, polys]
        eps = 1e-3
        for _, _, p, b in items:
            best = None
            for c in open_:
                cb = c[0]
                if b[0] > cb[2] + eps or b[2] < cb[0] - eps or b[1] > cb[3] + eps or b[3] < cb[1] - eps:
                    continue
                nb = (min(cb[0], b[0]), min(cb[1], b[1]), max(cb[2], b[2]), max(cb[3], b[3]))
                if (nb[2] - nb[0]) * (nb[3] - nb[1]) <= MERGE_WASTE * (c[1] + p.area) + 1e-9:
                    best = (c, nb)
                    break
            if best:
                c, nb = best
                c[0] = nb
                c[1] += p.area
                c[2].append(p)
            else:
                open_.append([b, p.area, [p]])
        for b, a, pl in open_:
            ch = Chart()
            ch.polys, ch.box, ch.area, ch.t, ch.U, ch.V = pl, b, a, gl[0].t, U, V
            ch.n, ch.mat = n, gl[0].mat
            charts.append(ch)
    # ---- pixel sizes
    maxc = atlas - 2 * PAD
    for ch in charts:
        bw, bh = ch.box[2] - ch.box[0], ch.box[3] - ch.box[1]
        t = ch.t
        if max(bw, bh) / t > maxc:
            t = max(bw, bh) / maxc
            ch.t = t
        ch.w = max(MIN_PX, int(math.ceil(bw / t - 1e-6)))
        ch.h = max(MIN_PX, int(math.ceil(bh / t - 1e-6)))
        ch.rot = ch.h > ch.w
    # ---- distribute materials over atlases, then shelf-pack each atlas
    def padded(ch):
        w, h = (ch.h, ch.w) if ch.rot else (ch.w, ch.h)
        return w + 2 * PAD, h + 2 * PAD

    total = sum(padded(c)[0] * padded(c)[1] for c in charts)
    n_at = max(1, int(math.ceil(total / (0.80 * atlas * atlas))))
    while True:
        if n_at > max_atlases:
            raise SystemExit("lightmap: needs more than %d atlases of %d px: raise the texel size" %
                             (max_atlases, atlas))
        by_mat = {}
        for c in charts:
            by_mat.setdefault(c.mat, []).append(c)
        load = [0] * n_at
        assign = {}
        for m in sorted(by_mat, key=lambda m_: (-sum(padded(c)[0] * padded(c)[1] for c in by_mat[m_]), str(m_))):
            a = min(range(n_at), key=lambda i: load[i])
            assign[m] = a
            load[a] += sum(padded(c)[0] * padded(c)[1] for c in by_mat[m])
        ok = True
        sizes = []
        for ai in range(n_at):
            cs = [c for c in charts if assign[c.mat] == ai]
            cs.sort(key=lambda c: (-padded(c)[1], -padded(c)[0], str(c.mat), c.box))
            x = y = shelf_h = 0
            used_w = 0
            for c in cs:
                w, h = padded(c)
                if x + w > atlas:
                    y += shelf_h
                    x, shelf_h = 0, 0
                if y + h > atlas:
                    ok = False
                    break
                c.atlas, c.x, c.y = ai, x, y
                x += w
                used_w = max(used_w, x)
                shelf_h = max(shelf_h, h)
            if not ok:
                break
            hh = y + shelf_h
            sizes.append((atlas, 1 << max(6, int(math.ceil(math.log2(max(hh, 1)))))))
        if ok:
            break
        n_at += 1
    # ---- UVs
    for ch in charts:
        u0, v0, u1, v1 = ch.box
        su = ch.w / max(u1 - u0, 1e-9)
        sv = ch.h / max(v1 - v0, 1e-9)
        W, H = sizes[ch.atlas]
        for p in ch.polys:
            a = (p.pts @ ch.U - u0) * su
            b = (p.pts @ ch.V - v0) * sv
            if ch.rot:
                a, b = b, a
            px = ch.x + PAD + a
            py = ch.y + PAD + b
            p.chart = (ch.atlas, np.stack([px / W, py / H], axis=1))
    used_px = sum(c.w * c.h for c in charts)
    info = dict(atlases=len(sizes), atlas_sizes=[list(s) for s in sizes], charts=len(charts), polygons=len(polys),
                content_px=int(used_px), padded_px=int(total),
                fill=[round(sum(padded(c)[0] * padded(c)[1] for c in charts if c.atlas == i) /
                            float(sizes[i][0] * sizes[i][1]), 3) for i in range(len(sizes))],
                base_texel_m=base, pad_px=PAD)
    return charts, sizes, info


def layout_hash(arrays):
    h = hashlib.sha1()
    for a in arrays:
        h.update(np.ascontiguousarray(np.round(a, 6), dtype=np.float32).tobytes())
    return h.hexdigest()[:16]


def overlap_check(charts, sizes):
    """Padded chart rects must not overlap (raster test per atlas). Returns the number of overlapping pixels."""
    bad = 0
    for ai, (W, H) in enumerate(sizes):
        m = np.zeros((H, W), dtype=np.uint8)
        for c in charts:
            if c.atlas != ai:
                continue
            w, h = (c.h, c.w) if c.rot else (c.w, c.h)
            m[c.y:c.y + h + 2 * PAD, c.x:c.x + w + 2 * PAD] += 1
        bad += int((m > 1).sum())
    return bad
