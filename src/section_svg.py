"""Vertical sections through the courtyard (build/section_courtyard.svg).

Panel 1: transverse section (x-z) across the courtyard at the Teder bar (bomb site A until v1.10).
Panel 2: longitudinal section (y-z) along the courtyard axis, Jaffa Rd -> park.
Brushes are cut exactly through their footprint polygon; sloped brushes show their bounding box.
"""
import spec
from geom import PX, PY, U

S = 0.36          # px per unit
LM = 190          # left margin (level labels)
SKIP = ("sky", "clip", "trigger", "pane", "hint")
FILL = {"mass": "#9a958c", "neighbour": "#c4bdcf", "column": "#ffffff", "rail": "#d33", "beam": "#333",
        "cable": "#555", "stair": "#e8902a", "prop": "#9c6b3c", "slab": "#9a958c", "ground": "#6b6b70",
        "kerb": "#d9b48c", "gate": "#7a1e28", "canopy": "#b9b2a6", "wall": "#8a857c", "tree": "#3f7f35",
        "detail": "#888"}


def _interval(fp, axis, c):
    """Intersection of a convex footprint with the line coord[axis] == c -> (lo, hi) on the other axis."""
    o = 1 - axis
    vals = []
    for i in range(len(fp)):
        p, q = fp[i], fp[(i + 1) % len(fp)]
        if p[axis] == q[axis]:
            if p[axis] == c:
                vals += [p[o], q[o]]
            continue
        if (p[axis] - c) * (q[axis] - c) <= 0:
            t = (c - p[axis]) / (q[axis] - p[axis])
            vals.append(p[o] + t * (q[o] - p[o]))
    if len(vals) < 2 or max(vals) - min(vals) < 0.5:
        return None
    return min(vals), max(vals)


def _panel(scene, axis, c, lo_m, hi_m, title, oy, notes):
    """axis=1: cut at y=c, horizontal = x. axis=0: cut at x=c, horizontal = y."""
    L = scene.levels
    fl = L["fl"]
    conv = PX if axis == 1 else PY
    h0, h1 = conv(lo_m), conv(hi_m)
    zmin, zmax = L["base"] - 56, L["sky"]
    W = (h1 - h0) * S
    out = []

    def X(h):
        return LM + (h - h0) * S

    def Z(z):
        return oy + (zmax - z) * S

    def rect(a, b, z0, z1, fill, extra=""):
        a, b = max(a, h0), min(b, h1)
        if b <= a:
            return ""
        return '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" %s/>' % (
            X(a), Z(z1), (b - a) * S, (z1 - z0) * S, fill, extra)

    def text(x, y, s, size=10, fill="#111", anchor="middle", weight="normal"):
        t = ('<text x="%.1f" y="%.1f" font-size="%d" font-family="Helvetica,Arial,sans-serif" text-anchor="%s" '
             'font-weight="%s" %%s>%s</text>' % (x, y, size, anchor, weight, s))
        return (t % 'fill="none" stroke="#fff" stroke-width="2.5" stroke-linejoin="round"') + (t % ('fill="%s"' % fill))

    out.append(rect(h0, h1, zmin, zmax, "#eaf3fb"))
    # voids crossing the cut (playable space)
    for v in scene.voids:
        if v.kind in ("window", "plan_only"):
            continue
        b = v.b
        lo, hi = (b[0], b[3]) if axis == 1 else (b[1], b[4])
        cl, ch = (b[1], b[4]) if axis == 1 else (b[0], b[3])
        cc = PY(c) if axis == 1 else PX(c)
        if cl < cc < ch and v.kind != "court":
            out.append(rect(lo, hi, b[2], b[5], "#fbf3df"))
    cc = PY(c) if axis == 1 else PX(c)
    order = {"ground": 0, "neighbour": 1, "mass": 2, "slab": 3}
    brushes = sorted((b for b in scene.world + scene.detail + scene.detail_chop if b.kind not in SKIP), key=lambda b: order.get(b.kind, 5))
    for b in brushes:
        iv = _interval(b.footprint, axis, cc)
        if not iv:
            continue
        stroke = 'stroke="#333" stroke-width="0.4"' if b.kind in ("column", "stair") else ""
        out.append(rect(iv[0], iv[1], b.bbox[2], b.bbox[5], FILL.get(b.kind, "#888"), stroke))
    # level lines
    marks = [("GF +0.00", 0), ("1F +%.2f" % (fl["first"] / spec.SCALE), fl["first"]),
             ("2F +%.2f" % (fl["second"] / spec.SCALE), fl["second"]), ("3F +%.2f" % (fl["third"] / spec.SCALE), fl["third"]),
             ("roof +%.2f" % (fl["roof"] / spec.SCALE), fl["roof"]),
             ("parapet +%.2f" % (L["parapet"] / spec.SCALE), L["parapet"]),
             ("4F roof (street wing) +%.2f" % (fl["fifth_top"] / spec.SCALE), fl["fifth_top"])]
    for name, z in marks:
        out.append('<line x1="%d" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#06c" stroke-opacity="0.35" stroke-dasharray="4,3"/>'
                   % (LM - 5, Z(z), LM + W, Z(z)))
        out.append(text(LM - 8, Z(z) + 3, "%s (%d u)" % (name, z), 9, "#06c", "end"))
    # metre ticks along the horizontal axis
    for m in range(int(lo_m // 5 * 5 + 5), int(hi_m) + 1, 5):
        out.append(text(X(conv(m)), Z(zmin) + 14, ("x%d" if axis == 1 else "y%d") % m, 9, "#06c"))
    for (h_m, z, s) in notes:
        out.append(text(X(conv(h_m)), Z(z), s, 9, "#222"))
    out.append(text(LM, oy - 10, title, 13, "#000", "start", "bold"))
    return out, W


def render(scene, path):
    L = scene.levels
    fl, ceil = L["fl"], L["ceil"]
    g = spec.GALLERY_VOID
    vx0, vx1 = g["x"]
    yA = 36.0
    xc = 24.0      # courtyard axis, through the gate and the north passage
    rail = fl["first"] + U(spec.GALLERY_RAIL_H)
    beam = U(spec.CROSS_BEAM["z"])
    notes1 = [
        ((vx0 + vx1) / 2, fl["first"] + 30, "courtyard (asphalt): slab opening %.2f m, sky opening %.1f m between facades" %
         (vx1 - vx0, spec.UPPER_FACADE_X[1] - spec.UPPER_FACADE_X[0])),
        ((vx0 + vx1) / 2, beam + 40, "steel beams +%.1f m (pitch %.0f m, Y %.0f-%.0f only)" % (beam / spec.SCALE, spec.CROSS_BEAM["pitch"],
                                                                         spec.CROSS_BEAM["y"][0], spec.CROSS_BEAM["y"][1])),
        ((vx0 + vx1) / 2, U(spec.STRING_LIGHTS["z"]) + 20, "string lights +%.1f m" % spec.STRING_LIGHTS["z"]),
        ((spec.COURT_X[0] + vx0) / 2, ceil["ground"] + 40, "gallery %.2f m, rail %.2f m" %
         (vx0 - spec.GALLERY_1F_X[0], spec.GALLERY_RAIL_H)),
        ((spec.COURT_X[0] + vx0) / 2, ceil["ground"] // 2, "arcade"),
        ((4.8 + 15.6) / 2, ceil["ground"] // 2, "Teder bar (unit C)"),
        ((spec.COURT_X[0] + vx0) / 2, 18, "GF clear %.2f m" % (ceil["ground"] / spec.SCALE)),
    ]
    p1, w1 = _panel(scene, 1, yA, -2.0, 48.0, "Transverse section at y = %.0f m (Teder bar, looking north)" % yA, 40, notes1)
    oy2 = 40 + (L["sky"] - L["base"] + 56) * S + 90
    sx0, sy0, sx1, sy1 = spec.S_WALKWAY
    notes2 = [
        (5.0, U(spec.GATE_PASSAGE_H) // 2, "gate passage (clear %.1f m)" % spec.GATE_PASSAGE_H),
        (spec.GATE["y"], U(spec.GATE["leaf_h"]) + 20, "gate"),
        ((sy0 + sy1) / 2, fl["first"] + 70, "S walkway"),
        (8.0, fl["fifth_top"] + 30, "street wing 4F (set back)"),
        ((spec.GALLERY_VOID["y"][1] + spec.N_SETBACK_Y) / 2, fl["second"] + 40, "2F terrace"),
        (31.0, fl["first"] // 2, "courtyard: void %.1f m long, arcs %.1f m deep at both ends" %
         (g["y"][1] - g["y"][0], g["sagitta"])),
        (60.0, ceil["ground"] // 2, "N passage -> park"),
        (59.0, fl["first"] + 70, "Romano (1F)"),
        (-1.5, U(spec.STREET_CANOPY["soffit"]) + 30, "canopy"),
    ]
    p2, w2 = _panel(scene, 0, xc, -8.0, 72.0, "Longitudinal section at x = %.2f m (courtyard axis, Jaffa Rd left, park right)"
                    % xc, oy2, notes2)
    H = oy2 + (L["sky"] - L["base"] + 56) * S + 60
    Wt = max(w1, w2) + LM + 30
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (Wt, H, Wt, H),
           '<rect width="%d" height="%d" fill="#fbfaf7"/>' % (Wt, H)] + p1 + p2
    out.append('<text x="%d" y="%.1f" font-size="10" font-family="Helvetica,Arial">de_teder %s greybox. Grey = building mass, '
               'lilac = neighbours, cream = playable rooms/passages, orange = stairs, red = rails, white = columns. '
               '%d u per real metre; heights from PLAN (DWF sections) + PHOTO/EST (docs/cs-map.md).</text>'
               % (LM, H - 20, spec.VERSION, spec.SCALE))
    out.append("</svg>")
    with open(path, "w") as f:
        f.write("\n".join(o for o in out if o))
