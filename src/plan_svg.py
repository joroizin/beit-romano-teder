"""Top-down SVG plans per playable level (build/plan_ground.svg, build/plan_first.svg)."""
import math
import spec
from geom import rect_u, to_metres

S = 0.22   # px per unit

VOID_FILL = {"court": "#f3ead2", "arcade": "#e8d3b0", "gallery": "#c9d8ee", "passage": "#e6c9a0",
             "room": "#efe0c6", "door": "#efe0c6", "stair": "#f6c58a", "stairwell": "#f6c58a",
             "recess": "#e4e4e4"}
KIND_FILL = {"mass": "#555", "neighbour": "#8a8197", "column": "#fff", "rail": "#d33", "prop": "#9c6b3c",
             "tree": "#3f7f35", "wall": "#555", "beam": "#333", "canopy": "#aaa", "stair": "#e8902a",
             "gate": "#7a1e28", "kerb": "#d9b48c", "pane": "#2a3e60", "cable": "#333", "slab": "#bbb"}
GROUND_FILL = {"br_road": "#6b6b70", "br_road_y": "#6b6b70", "br_sidewalk": "#cfcfc8", "br_grass": "#9ccc7a",
               "br_pavers": "#b9aa98", "br_bikelane": "#5fa36f", "br_tile_walk": "#e6c9a0"}


def render(scene, spawns, level, path):
    L = scene.levels
    floor = L["fl"][level]
    cut = floor + 48
    bx0, by0, bx1, by1 = rect_u(spec.MAP_BOUNDS)
    W, H = (bx1 - bx0) * S, (by1 - by0) * S

    def X(x):
        return (x - bx0) * S

    def Y(y):
        return (by1 - y) * S

    def rect(x0, y0, x1, y1, fill, extra=""):
        return '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" %s/>' % (
            X(min(x0, x1)), Y(max(y0, y1)), abs(x1 - x0) * S, abs(y1 - y0) * S, fill, extra)

    def poly(pts, fill, extra=""):
        return '<polygon points="%s" fill="%s" %s/>' % (" ".join("%.1f,%.1f" % (X(x), Y(y)) for x, y in pts), fill, extra)

    def text(x, y, s, size=10, fill="#111", weight="normal", anchor="middle"):
        t = ('<text x="%.1f" y="%.1f" font-size="%d" font-family="Helvetica,Arial,sans-serif" font-weight="%s" '
             'text-anchor="%s" %%s>%s</text>' % (X(x), Y(y), size, weight, anchor, s))
        return (t % 'fill="none" stroke="#fff" stroke-width="2.5" stroke-linejoin="round"') + (t % ('fill="%s"' % fill))

    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (W + 1, H + 60, W + 1, H + 60),
           '<rect width="100%" height="100%" fill="#fbfaf7"/>']
    # outdoor ground (ground level only)
    if level == "ground":
        for b in scene.world:
            if b.kind == "ground":
                tex = b.faces[0].texname       # top face (photo texture name, modes stripped)
                out.append(poly(b.footprint, GROUND_FILL.get(tex, "#ccc")))
    else:
        out.append(rect(bx0, by0, bx1, by1, "#e9e9e9"))
    # voids of this level (rooms etc.)
    for v in scene.voids:
        b = v.b
        if v.kind in ("window", "plan_only"):
            continue
        if b[2] <= cut < b[5]:
            fill = VOID_FILL.get(v.kind, "#eee")
            if v.kind == "court" and level != "ground":
                fill = VOID_FILL["gallery"] if b[2] < floor else "#e3eef7"   # slab round the opening / open above
            out.append(rect(b[0], b[1], b[3], b[4], fill))
    # 1st floor: slab opening with arched ends, hatched "open to below"
    if level != "ground" and scene.void_poly:
        out.append('<defs><pattern id="h" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
                   '<line x1="0" y1="0" x2="0" y2="8" stroke="#9fb7cc" stroke-width="2"/></pattern></defs>')
        out.append(poly(scene.void_poly, "#d9e7f2"))
        out.append(poly(scene.void_poly, "url(#h)", 'stroke="#d33" stroke-width="1.2"'))
    elif scene.void_poly:
        out.append(poly(scene.void_poly, "none", 'stroke="#5a7fa0" stroke-width="0.8" stroke-dasharray="5,4"'))
    # cut solids
    for b in scene.world + scene.detail + scene.detail_chop + scene.noclip:
        z0, z1 = b.bbox[2], b.bbox[5]
        if b.kind in ("ground", "sky", "clip", "trigger", "hint"):
            continue
        if b.kind == "stair":
            show = (level == "ground" and z0 < floor + 8 and z1 <= L["fl"]["first"]) or \
                   (level != "ground" and z1 > floor - 120 and z1 <= floor + 8)
            if show:
                t = (z1 - z0) / max(1, L["fl"]["first"])
                shade = int(240 - 110 * min(1, max(0, (z1 - floor) / 208 + (1 if level == "ground" else 0.5))))
                out.append(poly(b.footprint, "rgb(240,%d,60)" % max(90, shade), 'stroke="#7a4a10" stroke-width="0.4"'))
            continue
        if z0 <= cut < z1 or (b.kind in ("prop", "rail") and floor - 1 <= z0 <= cut):
            out.append(poly(b.footprint, KIND_FILL.get(b.kind, "#666"),
                            'stroke="#222" stroke-width="0.5"' if b.kind == "column" else ""))
    # metre grid (local coordinates of docs/building.md)
    mx0, my0, mx1, my1 = spec.MAP_BOUNDS
    for xm in range(int(math.ceil(mx0 / 10) * 10), int(mx1) + 1, 10):
        xu = rect_u((xm, 0, xm, 0))[0]
        out.append('<line x1="%.1f" y1="0" x2="%.1f" y2="%.1f" stroke="#08f" stroke-opacity="0.25" stroke-width="0.6"/>' % (X(xu), X(xu), H))
        out.append(text(xu, by0 + 30, "x%d" % xm, 9, "#06c"))
    for ym in range(int(math.ceil(my0 / 10) * 10), int(my1) + 1, 10):
        yu = rect_u((0, ym, 0, ym))[1]
        out.append('<line x1="0" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#08f" stroke-opacity="0.25" stroke-width="0.6"/>' % (Y(yu), W, Y(yu)))
        out.append(text(bx0 + 40, yu + 6, "y%d" % ym, 9, "#06c", anchor="start"))
    # bomb sites
    for s in spec.BOMBSITES:
        for k, rm in enumerate(s["rects"]):
            r = rect_u(rm)
            if s["level"] == level:
                out.append(rect(*r, "#ff3b30", 'fill-opacity="0.18" stroke="#ff3b30" stroke-width="2" stroke-dasharray="6,3"'))
                if k == 0:
                    out.append(text((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 - 40, s["name"], 34, "#d00", "bold"))
                    out.append(text((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 - 110, s["label"], 10, "#d00"))
            else:
                out.append(rect(*r, "none", 'stroke="#ff3b30" stroke-opacity="0.4" stroke-width="1" stroke-dasharray="2,3"'))
    # stairs labels
    for r, lv, name in scene.stairs:
        if lv == level:
            out.append(text((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, name, 8, "#6a3a00", "bold"))
    # labels
    for x, y, lv, name in scene.labels:
        if lv == level or (lv is None and level == "ground"):
            out.append(text(x, y, name, 9))
    if level == "ground":
        for team, col in (("T", "#d22"), ("CT", "#1554d6")):
            for (x, y, _z) in spawns[team]:
                out.append('<circle cx="%.1f" cy="%.1f" r="3.4" fill="%s" stroke="#fff" stroke-width="0.8"/>' % (X(x), Y(y), col))
            xs = [p[0] for p in spawns[team]]
            ys = [p[1] for p in spawns[team]]
            out.append(text(sum(xs) / len(xs), max(ys) + 60 if team == "CT" else min(ys) - 90,
                            "%s spawn (%d)" % (team, len(xs)), 11, col, "bold"))
        for r_m, team, col in ((spec.BUYZONE_T, "T buy", "#d22"), (spec.BUYZONE_CT, "CT buy", "#1554d6")):
            r = rect_u(r_m)
            out.append(rect(*r, "none", 'stroke="%s" stroke-width="1.2" stroke-dasharray="4,4"' % col))
    # title, scale bar, north arrow
    title = "de_teder %s greybox - %s floor (cut at z=%d u; floor %d u)" % (spec.VERSION, level, cut, floor)
    out.append('<text x="8" y="%.1f" font-size="13" font-family="Helvetica,Arial" font-weight="bold">%s</text>' % (H + 20, title))
    out.append('<text x="8" y="%.1f" font-size="10" font-family="Helvetica,Arial">grid = 10 m real (local coords x east / y north, building.md §0); %d u per m. '
               'Dark = walls/mass cut, orange = stairs, red = rails, brown = props.</text>' % (H + 36, spec.SCALE))
    sb = 10 * spec.SCALE * S
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#000" stroke-width="3"/>' % (W - sb - 20, H + 20, W - 20, H + 20))
    out.append('<text x="%.1f" y="%.1f" font-size="10" font-family="Helvetica,Arial" text-anchor="middle">10 m</text>' % (W - sb / 2 - 20, H + 34))
    ang = 360 - spec.NORTH_AXIS_BEARING   # real north relative to +y, clockwise
    ax, ay = W - 40, 50
    out.append('<g transform="translate(%.1f,%.1f) rotate(%.1f)"><polygon points="0,-22 7,8 0,2 -7,8" fill="#000"/>'
               '<text x="0" y="22" font-size="11" text-anchor="middle" font-family="Helvetica,Arial">N</text></g>' % (ax, ay, ang))
    out.append("</svg>")
    with open(path, "w") as f:
        f.write("\n".join(out))
