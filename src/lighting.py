"""Systematic light placement (greybox v1.1).

Every enclosed / covered playable space gets lights from ONE rule (spec.LIGHTING), instead of the ad-hoc
"one light per 6 m on the long axis at the room centre" of v1 (whose stair-core lights sat inside the
flight divider wall and emitted nothing):

  * Grid rule (rooms, passages, walkways, galleries, arcade strips, vestibules):
      spacing s = clamp(k_s * clear height, s_min, s_max); a light at the centre of each cell of an
      ceil(w/s - 0.25) x ceil(d/s - 0.25) grid, `drop` units under the ceiling; intensity from the kind
      table, scaled by sqrt(cell area / s_ref^2) so that sparse grids are not darker per m².
  * Stair cores: one light above each flight half at both ends (under the 1F ceiling) + one in the
    pocket under the upper landing (= the ground entry zone). Cool white.
  * Jaffa Rd canopy: soffit strip lights every 3.6 m (PHOTO 20: fluorescent tubes on the soffit).
  * Long door tunnels (> 2 m deep): one light in the middle.
  * Courtyard: warm festoon points on the string lines and under the steel beams (building.colonnade).
  * Every light is tested against all solid brushes and nudged out (>= 12 u clearance) if it is inside
    one; a light that cannot be freed is dropped and reported.
Colours: indoor warm 255 220 170, stair cores cool 222 232 255, Club Rafi / Jazz Kissa tinted.
"""
import math
import spec
from geom import U, PX, PY, rect_u


def _clamp(v, a, b):
    return max(a, min(b, v))


def _col(rgb, i):
    return (int(rgb[0]), int(rgb[1]), int(rgb[2]), int(round(i)))


def grid(S, rect, z_ceil, kind, colour=None, name=""):
    """Grid rule over rect (units) under a ceiling at z_ceil; floor height = z_floor from the rect's level."""
    R = spec.LIGHTING
    x0, y0, x1, y1, zf = rect
    h = z_ceil - zf
    s = _clamp(R["k_s"] * h, R["s_min"], R["s_max"])
    w, d = x1 - x0, y1 - y0
    nx = max(1, math.ceil(w / s - 0.25))
    ny = max(1, math.ceil(d / s - 0.25))
    cell = math.sqrt((w / nx) * (d / ny))
    inten = R["kind"][kind] * _clamp(cell / R["s_ref"], 0.75, 1.35)
    rgb = colour or R["indoor"]
    z = z_ceil - R["drop"]
    out = []
    for i in range(nx):
        for j in range(ny):
            x = int(x0 + (i + 0.5) * w / nx)
            y = int(y0 + (j + 0.5) * d / ny)
            out.append((x, y, z, _col(rgb, inten), name, (x0, y0, zf, x1, y1, z_ceil)))
    return out


def stair_lights(c, L):
    """Lights for one dog-leg core (mirrors geom.dogleg's layout)."""
    R = spec.LIGHTING
    fl, ceil = L["fl"], L["ceil"]
    x0, y0, x1, y1 = rect_u(c["rect"])
    near = c["near"]
    if near in "EW":
        lat0, lat1 = y0, y1
        nearc, farc = (x1, x0) if near == "E" else (x0, x1)
    else:
        lat0, lat1 = x0, x1
        nearc, farc = (y1, y0) if near == "N" else (y0, y1)
    sgn = 1 if farc > nearc else -1
    mid = (lat0 + lat1) // 2
    dv = spec.STAIR_DIVIDER_U // 2
    half_lo, half_hi = ((lat0 + mid - dv) // 2), ((mid + dv + lat1) // 2)
    ha, hb = (half_lo, half_hi) if c["a_half"] == "lo" else (half_hi, half_lo)
    entry = c.get("entry_u", spec.STAIR_ENTRY_U)
    length = abs(farc - nearc)
    zc = ceil["first"] - R["drop"]
    pts = []
    for f in (0.2, 0.8):                    # above both halves near the near and far end
        a = nearc + sgn * int(f * length)
        for lat in (ha, hb):
            pts.append((a, lat, zc, R["kind"]["stair"]))
    # pocket under the upper landing next to the ground entry (half B, near end), below the landing slab
    pts.append((nearc + sgn * (entry // 2), hb, fl["first"] - 16 - 40, R["kind"]["stair_low"]))
    box_ = (min(x0, x1), min(y0, y1), 0, max(x0, x1), max(y0, y1), ceil["first"])
    out = []
    for a, lat, z, i in pts:
        x, y = (a, lat) if near in "EW" else (lat, a)
        out.append((x, y, z, _col(R["stair_rgb"], i), c["name"], box_))
    return out


def extra_zones(L):
    """Audit zones that are not single Voids (units): arcade strips, Jaffa canopy, east passage."""
    cx0, cy0, cx1, cy1 = rect_u((spec.COURT_X[0], spec.COURT_Y[0], spec.COURT_X[1], spec.COURT_Y[1]))
    vx0, vx1 = PX(spec.GALLERY_VOID["x"][0]), PX(spec.GALLERY_VOID["x"][1])
    kn = PY(spec.GALLERY_VOID["y"][1])
    g = L["ceil"]["ground"]
    c = spec.STREET_CANOPY
    ep = spec.EAST_PASSAGE_OUT
    return [
        ("W arcade", "arcade", (cx0, cy0, 0, vx0, cy1, g)),
        ("E arcade", "arcade", (vx1, cy0, 0, cx1, cy1, g)),
        ("N arcade", "arcade", (vx0, kn, 0, vx1, cy1, g)),
        ("Jaffa canopy (sidewalk)", "covered", (PX(c["span"][0]), PY(-c["depth"]), L["base"], PX(c["span"][1]),
                                                PY(0.0), U(c["soffit"]))),
        ("East passage (hotel)", "passage", (PX(ep["x"][0]), PY(min(ep["south"])), 0, PX(ep["x"][1]),
                                             PY(max(ep["north"])), U(ep["rise"] + ep["ceil"]))),
    ]


def place(S, L):
    """Append rule-based lights for all covered playable spaces to S.lights (after solid nudging)."""
    R = spec.LIGHTING
    fl, ceil = L["fl"], L["ceil"]
    cand = []
    by_name = {v.name: v for v in S.voids if v.name}
    # rooms, passages, walkways, galleries, vestibules
    for v in S.voids:
        b = v.b
        if not v.name:
            continue
        if v.kind == "room":
            kind = "room1" if b[2] >= fl["first"] else "room"
            colour = None
            if "Rafi" in v.name:
                colour = R["club_rgb"]
            elif "Kissa" in v.name:
                colour = R["kissa_rgb"]
            cand += grid(S, (b[0], b[1], b[3], b[4], b[2]), b[5], kind, colour, v.name)
        elif v.kind == "passage":
            cand += grid(S, (b[0], b[1], b[3], b[4], b[2]), b[5], "passage", None, v.name)
        elif v.kind == "gallery":
            cand += grid(S, (b[0], b[1], b[3], b[4], b[2]), b[5], "gallery", None, v.name)
        elif v.kind == "arcade" and v.name != "Arcade":
            cand += grid(S, (b[0], b[1], b[3], b[4], b[2]), b[5], "arcade", None, v.name)
        elif v.kind == "door" and max(b[3] - b[0], b[4] - b[1]) > U(2.0) and min(b[3] - b[0], b[4] - b[1]) >= 64:
            # long door tunnel (Jazz Kissa park door): light in the middle
            cand.append(((b[0] + b[3]) // 2, (b[1] + b[4]) // 2, b[5] - R["drop"],
                         _col(R["indoor"], R["kind"]["passage"]), v.name, b))
    # arcade strips under the gallery (the Arcade void spans the whole courtyard floor)
    for name, kind, b in extra_zones(L)[:3]:
        cand += grid(S, (b[0], b[1], b[3], b[4], b[2]), b[5], "arcade", None, name)
    # stair cores
    for c in spec.STAIR_CORES:
        cand += stair_lights(c, L)
    # Jaffa Rd canopy soffit strip lights
    c = spec.STREET_CANOPY
    zc = U(c["soffit"]) - R["canopy_drop"]
    yc = PY(-c["depth"] / 2)
    x = c["span"][0] + 1.0
    zone = extra_zones(L)[3][2]
    while x < c["span"][1] - 0.5:
        cand.append((PX(x), yc, zc, _col(R["canopy_rgb"], R["kind"]["canopy"]), "Jaffa canopy", zone))
        x += R["canopy_pitch"]
    # east passage through the hotel (slanted): lights along its centre line
    ep = spec.EAST_PASSAGE_OUT
    (ex0, ex1), (s0, s1), (n0, n1) = ep["x"], ep["south"], ep["north"]
    n = max(2, round((ex1 - ex0) / R["ep_pitch"]))
    for k in range(n):
        f = (k + 0.5) / n
        xm = ex0 + f * (ex1 - ex0)
        ym = (s0 + (s1 - s0) * f + n0 + (n1 - n0) * f) / 2
        cand.append((PX(xm), PY(ym), U(ep["rise"]) + U(ep["ceil"]) - R["drop"],
                     _col(R["indoor"], R["kind"]["passage"]), "East passage (hotel)", None))
    placed, dropped = nudge_all(S, cand)
    S.lights += [(x, y, z, col) for (x, y, z, col, _n, _b) in placed]
    S.light_report = dict(placed=len(placed), moved=sum(1 for p in placed if p[4].endswith("*")),
                          dropped=dropped)
    return placed, dropped


# ------------------------------------------------------------------------------------------
# Solid test + nudge
# ------------------------------------------------------------------------------------------

def _planes(brush):
    out = []
    for f in brush.faces:
        n = f.normal()
        p = f.p[1]
        out.append((n, n[0] * p[0] + n[1] * p[1] + n[2] * p[2]))
    return out


def _solids(S):
    sol = []
    for b in S.world + S.detail + S.detail_chop:
        if not b.solid or b.kind in ("sky", "clip", "trigger"):
            continue
        sol.append((b.bbox, _planes(b)))
    return sol


def _blocked(sol, p, margin):
    for bb, pl in sol:
        if not (bb[0] - margin < p[0] < bb[3] + margin and bb[1] - margin < p[1] < bb[4] + margin
                and bb[2] - margin < p[2] < bb[5] + margin):
            continue
        if all(n[0] * p[0] + n[1] * p[1] + n[2] * p[2] - d < margin for n, d in pl):
            return True
    return False


OFFSETS = [(0, 0, 0)] + [(dx, dy, dz) for r in (16, 32, 48, 64, 80) for dz in (0, -r // 2)
                         for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r), (r, r), (-r, r), (r, -r), (-r, -r))]


def nudge_all(S, cand, margin=12):
    sol = _solids(S)
    placed, dropped = [], []
    for (x, y, z, col, name, box_) in cand:
        ok = None
        for dx, dy, dz in OFFSETS:
            p = (x + dx, y + dy, z + dz)
            if box_ and not (box_[0] < p[0] < box_[3] and box_[1] < p[1] < box_[4] and box_[2] < p[2] < box_[5]):
                continue
            if not _blocked(sol, p, margin):
                ok = p
                break
        if ok is None:
            dropped.append((name, (x, y, z)))
            continue
        placed.append((ok[0], ok[1], ok[2], col, name + ("*" if ok != (x, y, z) else ""), box_))
    return placed, dropped
