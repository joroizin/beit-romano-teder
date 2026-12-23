"""Fixtures and objects (v1.5). Positions were checked against two walk-through videos; "video t264" /
"video2 t184" in the comments = second 264 / 184 of the first / second video (CREDITS.md). No frame is included here.

Areas (docs/cs-map.md):
  court_furniture  beer-garden tables + benches (W side), beach chairs / white chairs / navy stools on rugs,
                   DJ corner (gingham tables, black booth, 'Cargo' neon), palm pots, bamboo planters, bleacher
  court_fixtures   wall fans, patio heaters, hanging line-array speakers, box fan + exit signs at the N arc,
                   red fire standpipes, fire cabinet + dumpster at the S end, S-walkway green wall
  gate_passage     red barred gate leaves (see-through), white leaves, gig-poster wall, hamsa + tag shutters,
                   pedestrian door
  north_passage    Teder pizza service windows + counter, round sign, vine fringe + amber globe lamps, tarp,
                   palm pots, wooden planter
  park_front       condenser units over the passage door, split ACs, cables, kegs, dumpster, painted low wall,
                   Jazz Kissa corrugated lean-to awning (replaces the open pergola)
Same r_speeds rules as src/details.py: solid props -> S.detail (kind "prop": per-area func_wall), wall-hugging
boxes -> S.detail_chop, decals -> S.noclip, alpha cards -> func_illusionary groups (S.room_deco[...] / S.deco).
"""
import math
import spec
from geom import U, PX, PY, PXr, PYr, box, octagon, polyhedron, plate, prism_brush, segment_wall, tsel
from details import vcard, lpair, table, _r, hcard, npc, stool, festoon_span
import building

GROUND_Z = 0


# ------------------------------------------------------------------------------------------
# helpers
# ------------------------------------------------------------------------------------------

def deco(S, name, y_m=None):
    """func_illusionary alpha group: courtyard cards are split S / N (bmodels culled per half)."""
    if y_m is not None:
        name += " S" if y_m < 33.0 else " N"
    return S.room_deco.setdefault(name, [])


def pbox(S, x0, y0, x1, y1, z0, z1, tex, chop=False):
    """solid prop box in metres (x/y) and units (z)."""
    r = _r(x0, y0, x1, y1)
    (S.detail_chop if chop else S.detail).append(box(r[0], r[1], z0, r[2], r[3], z1, tex, "prop"))


def beer_set(S, xa, xb, yc, z0=0, top="br_wood_light"):
    """Biergarten set along x (video t264/t417): light wood table 0.6 m deep on black trestles + a bench
    each side. Low-poly: top slab + 2 trestle plates per piece."""
    for (dy, w, h) in ((0.0, 0.30, 0.75), (-0.55, 0.15, 0.45), (0.55, 0.15, 0.45)):
        y0, y1 = yc + dy - w, yc + dy + w
        zt = z0 + int(h * 48)
        pbox(S, xa, y0, xb, y1, zt - 3, zt, tsel(top, top))
        for xl in (xa + 0.25, xb - 0.3):
            pbox(S, xl, y0 + 0.04, xl + 0.05, y1 - 0.04, z0, zt - 3, "br_metal_blk")


def chair_group(S, x, y, kinds, r=0.75, yaw0=0, table_d=0.55, rug=None, rug_size=(2.6, 2.4)):
    """Small round-ish black table with folding chairs around it (non-solid cards), optional rug."""
    k = deco(S, "court chairs", y)
    if rug:
        hx, hy = rug_size[0] / 2, rug_size[1] / 2
        S.noclip.append(box(PXr(x - hx), PYr(y - hy), 0, PXr(x + hx), PYr(y + hy), 1,
                            tsel(rug, "NULL", "NULL"), "decal"))
    if table_d:
        table(S, x, y, 1 if rug else 0, w=table_d, d=table_d, h=0.7, top="br_metal_blk")
    for i, kind in enumerate(kinds):
        a = math.radians(yaw0 + 360.0 * i / len(kinds))
        cx, cy = x + r * math.cos(a), y + r * math.sin(a)
        tex, w, h = {"b": ("{br_bchair_b|fit", 26, 41), "p": ("{br_bchair_p|fit", 26, 41),
                     "g": ("{br_bchair_g|fit", 26, 41), "w": ("{br_wchair|fit", 24, 41),
                     "s": ("{br_pstool|fit", 18, 22)}[kind]
        yaw = 90.0 * round((yaw0 + 360.0 * i / len(kinds)) / 90.0)
        k += lpair(PXr(cx), PYr(cy), w, 1, 1 + h, tex, yaw)


def palm_pot(S, x, y, h=2.0, pot=0.5, grp="court palms", z0=0):
    """Black plastic pot + palm fronds (2 L-cards), video t264/t405/t426."""
    hp = pot / 2
    pbox(S, x - hp, y - hp, x + hp, y + hp, z0, z0 + int(pot * 1.1 * 48), tsel("br_grass", "br_metal_blk"))
    k = deco(S, grp, y if grp.startswith("court") else None)
    k += lpair(PXr(x), PYr(y), int(h * 0.75 * 48), z0 + int(pot * 0.8 * 48), z0 + int(h * 48), "{br_palm|fit")


def seg_box(a, b, z0, z1, depth, front, side, kind="prop"):
    """Box standing on a (slanted) facade segment a->b (units, CCW outline order: outside = right of a->b),
    `depth` units outwards; `front` on the outer face, `side` elsewhere."""
    w = segment_wall(b, a, depth, z0, z1, side)          # left of b->a = outside
    if not w:
        return None
    dx, dy = b[0] - a[0], b[1] - a[1]
    l = math.hypot(dx, dy)
    on = (dy / l, -dx / l)

    def fn(c, n):
        return front if n[0] * on[0] + n[1] * on[1] > 0.9 else side
    return prism_brush(w.poly, z0, z1, fn, kind)


def on_edge(e0, e1, x):
    """point (units) on the grid-snapped facade line e0-e1 (metres) at real x."""
    a, b = (PX(e0[0]), PY(e0[1])), (PX(e1[0]), PY(e1[1]))
    t = (PX(x) - a[0]) / (b[0] - a[0])
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


# ------------------------------------------------------------------------------------------
# courtyard
# ------------------------------------------------------------------------------------------

def court_furniture(S, L):
    vx0, vx1 = spec.GALLERY_VOID["x"]
    # W side: beer-garden sets at right angles to the arcade, one per bay (video t264, t417: rows of light
    # wood tables + benches along the west edge); replaces the v1 planter-benches
    ys = [c[1] for c in spec.COLUMNS_W]
    for ya, yb in zip(ys, ys[1:]):
        m = (ya + yb) / 2
        if m < 21.0:
            continue
        if 35.0 < m < 39.0:
            continue        # v1.9: the second mint-green bleacher stands in this bay (site 086, src/entrance.py)
        # v1.9 (site 060-063 / 086): weathered grey timber in the north half, two orange-painted sets
        beer_set(S, vx0 + 0.2, vx0 + 2.4, m, top="br_wood_orng" if 39.0 < m < 46.0 else
                 "br_wood_grey" if m > 31.0 else "br_wood_light")
    # E side, S half: one beer set (table E1 of the plan) + beach-chair groups on rugs (video t273/t300)
    beer_set(S, vx1 - 2.4, vx1 - 0.2, 27.4)
    chair_group(S, 25.6, 21.0, "bpw", rug="br_rug_pink", yaw0=20)
    chair_group(S, 22.4, 24.6, "gbs", rug="br_rug_white", yaw0=-30)
    chair_group(S, 23.0, 29.2, "pbws", rug="br_rug_pink", yaw0=60)
    # site A middle: a few stools + chairs only (video: the middle stays an open walkway)
    chair_group(S, 23.0, 39.4, "wbs", rug="br_rug_white", yaw0=10, rug_size=(2.2, 2.0))
    # (v1.9: the chair group at (23.6, 45.0) made way for the round timber bench planter, src/entrance.py)
    # DJ corner on the E side (video t273/t276/t405): black booth (= PLAN mobile bar 1, moved N 4.8 m) with
    # two gingham-covered tables + decks in front of it, red 'Cargo' neon on the shop behind
    pbox(S, 25.6, 40.0, 26.5, 42.6, 0, U(1.15), tsel("br_metal_blk", "br_metal_blk", nx="br_speaker|fit"))
    for (ya, yb) in ((40.1, 41.3), (41.4, 42.6)):
        pbox(S, 24.3, ya, 25.4, yb, 0, U(0.72), tsel("br_gingham", "br_gingham"))
        S.noclip.append(box(PXr(24.45), PYr(ya + 0.15), U(0.72), PXr(25.25), PYr(yb - 0.15), U(0.72) + 3,
                            tsel("br_djtop|fit", "br_metal_blk"), "decal"))
    k = deco(S, "court chairs", 41.0)
    k += lpair(PXr(23.6), PYr(40.9), 18, 1, 23, "{br_pstool|fit", 0)
    S.noclip.append(plate("-x", PX(spec.COURT_X[1]), PY(40.4), PY(42.0), U(2.85), U(3.45), "br_cargo|fit", t=2))
    # E side, N half: wooden planters on castors with palms / bamboo (video t273/t405/t411)
    for yc in (33.0, 36.9, 44.8, 48.6):
        pbox(S, vx1 - 0.75, yc - 0.9, vx1 - 0.2, yc + 0.9, 0, U(0.55), tsel("br_grass", "br_wood_dark"))   # v1.9: site 068
        k = deco(S, "court palms", yc)
        k.append(vcard((PXr(vx1 - 0.48), PYr(yc - 0.85)), (PXr(vx1 - 0.48), PYr(yc + 0.85)), U(0.4), U(2.3),
                       "{br_palm|fit"))
    # black palm pots by the columns (video t264, t405, t420)
    for (x, y) in ((19.0, 19.2), (19.0, 23.1), (19.0, 27.1), (19.0, 31.1), (19.0, 38.9), (19.0, 46.8),
                   (27.15, 23.0), (27.15, 30.9), (21.6, 50.35), (24.6, 50.35), (27.0, 50.0)):
        palm_pot(S, x, y, h=1.9 if y < 49 else 2.3)
    # N end: the bleacher (video t417/t420: 3 tiers of black cushions on a dark-green steel frame) -
    # same footprint / step heights as the plan's bleacher (spec.PROPS)
    for i, (ya, h) in enumerate(((47.0, 0.33), (48.0, 0.67), (49.0, 1.0))):
        zt = U(h)
        pbox(S, 22.0, ya, 25.0, 50.0, zt - 6, zt, tsel("br_wood_grey", "br_paint_mint"))   # v1.9: mint steel +
        pbox(S, 22.0, ya, 25.0, ya + 0.08, 0, zt - 6, "br_paint_mint")                     #   timber decks (013)
    for x in (22.0, 24.92):
        pbox(S, x, 47.0, x + 0.08, 50.0, 0, U(0.33) - 6, "br_paint_mint")
    chair_group(S, 22.6, 46.3, "bp", table_d=0, yaw0=-60, r=0.5)


def court_fixtures(S, L):
    fl, ceil = L["fl"], L["ceil"]
    zc = ceil["ground"]
    vx0, vx1 = spec.GALLERY_VOID["x"]
    # industrial wall fans high on the columns of the N half (video t258, t405, t420), facing the courtyard
    for side, cols, sx in (("W", spec.COLUMNS_W[5:], 1), ("E", spec.COLUMNS_E[5:8], -1)):
        for (cx, cy) in cols:
            x = PXr(cx + sx * 0.32)
            k = deco(S, "court fixtures", cy)
            k.append(vcard((x, PYr(cy) - 16), (x, PYr(cy) + 16), U(2.55), U(2.55) + 32, "{br_fan|fit"))
            xa, xb = sorted((PXr(cx), x))
            S.noclip.append(box(xa, PYr(cy) - 2, U(2.7), xb, PYr(cy) + 2, U(2.7) + 4, "br_metal_blk", "decal"))
    # infrared patio heaters on the north-row columns, facing south (video t420)
    for (cx, cy) in spec.COLUMNS_N + [spec.COLUMNS_W[9], spec.COLUMNS_E[8]]:
        S.noclip.append(plate("-y", PYr(cy) - 9, PXr(cx) - 5, PXr(cx) + 6, U(1.9), U(2.6), "br_heater|fit", t=3))
    # hanging line-array speakers under the gallery slab edge at site A (video t390, t405)
    for x, face in ((vx0 + 0.25, "+x"), (vx1 - 0.25, "-x")):
        xu = PXr(x)
        S.noclip.append(box(xu - 10, PYr(36.2) - 12, zc - U(1.0), xu + 10, PYr(36.2) + 12, zc - 4,
                            tsel("br_metal_blk", "br_metal_blk", **{"px" if face == "+x" else "nx": "br_speaker|fit"}),
                            "decal"))
        S.noclip.append(box(xu - 1, PYr(36.2) - 1, zc - 4, xu + 1, PYr(36.2) + 1, zc, "br_metal_blk", "decal"))
    # N arc (video t417): square box fan hanging at the apex + exit lightboxes along the arched fascia
    north = building.arc_points("N")
    apex = max(north, key=lambda p: p[1])
    ax, ay = apex[0], apex[1] - 14
    S.noclip.append(box(ax - 18, ay - 3, zc - U(1.05), ax + 18, ay + 3, zc - U(1.05) + 36,
                        tsel("br_metal_blk", "br_metal_blk", py="br_boxfan|fit", ny="br_boxfan|fit"), "decal"))
    S.noclip.append(box(ax - 1, ay - 1, zc - U(1.05) + 36, ax + 1, ay + 1, zc, "br_metal_blk", "decal"))
    for i in (1, 4, 5):
        (xa, ya), (xb, yb) = north[i], north[i + 1]
        xm, ym = (xa + xb) // 2, (ya + yb) // 2 - 12
        S.noclip.append(box(xm - 10, ym - 2, zc - 14, xm + 10, ym + 2, zc - 2,
                            tsel("br_metal_blk", "br_metal_blk", py="br_exit|fit", ny="br_exit|fit"), "decal"))
    # S end (video t300/t309/t312): red fire standpipes at the gate-passage mouth, red hose cabinet, green
    # dumpster against the E arcade shopfront (clear of the SE stair door)
    for (x, y) in ((19.45, 12.4), (25.85, 12.4)):
        S.detail.append(octagon(PXr(x), PYr(y), 7, 0, zc, "br_redpaint", "prop"))
    # v1.10 (site 109): the cabinet's west face, seen from the gate passage, carries the real sticker-covered box
    pbox(S, 26.45, 11.95, 27.3, 12.45, 0, U(1.3), tsel("br_redpaint", "br_redpaint", py="br_firebox|fit",
                                                       nx="br_redbox|fit"))
    pbox(S, 29.0, 13.0, 30.1, 14.8, 0, U(1.3), tsel("br_dumpster_t", "br_dumpster|fit"))
    # S walkway front (video t300/t309): planter greenery along its railing
    gp = spec.GATE_PASSAGE
    yS = PY(spec.S_FACADE_Y) + 4
    k = deco(S, "court plants", 12.0)
    zr = fl["first"] + U(spec.GALLERY_RAIL_H)
    k.append(vcard((PX(gp[0]), yS + 4), (PX(gp[2]), yS + 4), zr - 20, zr + 40, "{br_plants2|fv"))
    # (v1.6: the pothos strands over the gate mouth were removed - they blocked the view into the courtyard)


# ------------------------------------------------------------------------------------------
# gate passage
# ------------------------------------------------------------------------------------------

def gate_passage(S, L):
    """v1.9, site 105-111 / 134-137 / 147-152: ONE gate line with a burgundy steel frame. The two white steel
    leaves stand open towards the STREET (the v1.5 video pass had red barred leaves there and white ones folded
    on the courtyard side); the fixed panel east of the opening holds the pedestrian double door (courtyard
    side) behind a red grille (street side); the west panel carries the no-parking sign. Passage walls south of
    the gate: two graffiti shutters (W), frosted panel + fan + poster pier + the vintage shop window (E).
    Floor: asphalt driveway (void texture, building.py) between two pink / grey terrazzo strips."""
    g = spec.GATE
    gx0, gx1 = PX(spec.GATE_PASSAGE[0]), PX(spec.GATE_PASSAGE[2])
    oa, ob = PX(g["opening"][0]), PX(g["opening"][1])
    gy = PY(g["y"])
    ll, lh = U(g["leaf_len"]), U(g["leaf_h"])
    hp = U(spec.GATE_PASSAGE_H)
    # white leaves, open towards the street: solid, opaque (107 / 134 east leaf; 152 west leaf)
    S.detail.append(box(oa, gy - 8 - ll, 0, oa + 6, gy - 8, lh,
                        tsel("br_g_white", "br_g_white", px="br_g_wleaf2|fit"), "gate"))
    S.detail.append(box(ob - 6, gy - 8 - ll, 0, ob, gy - 8, lh,
                        tsel("br_g_white", "br_g_white", nx="br_g_wleaf|fit"), "gate"))
    # burgundy frame: posts at the opening + the lintel / track above the leaves (107 / 151 / 152)
    for x in (oa - 5, ob):
        S.noclip.append(box(x, gy - 13, 0, x + 5, gy - 8, lh, "br_awn_burg", "decal"))
    S.noclip.append(box(oa - 5, gy - 14, lh, ob + 5, gy - 6, hp, "br_awn_burg", "decal"))
    # red grille in front of the east panel, street side (150 / 151): see-through, not solid
    k = deco(S, "Gate")
    k.append(vcard((ob + 6, gy - 11), (gx1 - 2, gy - 11), 0, U(3.0), "{br_redgate|fit"))
    # W wall south of the gate: the two graffiti shutters (137 = silver / yellow throw-ups, 152 = orange / blue)
    S.noclip.append(plate("+x", gx0, PYr(0.2), PYr(2.9), 0, U(3.0), "br_g_shut137|fit", t=2))
    S.noclip.append(plate("+x", gx0, PYr(3.05), PYr(5.45), 0, 108, "br_g_shut152|fit", t=2))
    # E wall south of the gate (134 / 149-151): vintage shop window, then poster pier + frosted panel + fan
    S.noclip.append(plate("-x", gx1, PYr(0.3), PYr(4.2), 0, 154, "br_g_vshop|fit", t=1))
    S.noclip.append(plate("-x", gx1, PYr(4.3), PYr(6.9), 0, 158, "br_g_ewall|fit", t=1))
    # floor: terrazzo strips along both walls, as wide as the gate panels (152 / 150 / 108); 1 u decals
    y0, y1 = PY(spec.GATE_PASSAGE[1]), PY(spec.COURT_Y[0])
    for xa, xb, tr in ((gx0, oa, "tr+x"), (ob, gx1, "tr-x")):
        for ya, yb in ((y0, gy - 8), (gy + 8, y1)):
            S.noclip.append(box(xa, ya, 0, xb, yb, 1, tsel("br_gate_trz|%s|fv" % tr, "NULL", "NULL"), "decal"))


# ------------------------------------------------------------------------------------------
# north passage (Teder pizza counter)
# ------------------------------------------------------------------------------------------

def north_passage(S, L):
    np_ = spec.NORTH_PASSAGE
    zc = L["ceil"]["ground"]
    wx, ex = PX(np_[0]), PX(np_[2])
    k = deco(S, "North passage")
    # pizza service windows in the W wall (video t252/t255/t426): green steel glazing above a concrete
    # counter with a wooden top; two bays either side of the direction boards
    # v1.6: the windows are real openings into the kitchen (spec.ROOMS 'Teder pizza' windows): fixed glass in
    # the upper third, open serving hatch below, dark green steel mullions
    z0w, z1w = U(1.15), U(1.15) + U(1.55)
    zg = z0w + 44
    xw0, xw1 = PX(23.0), PX(23.4)
    xm = (xw0 + xw1) // 2
    for (ya, yb) in ((56.4, 58.4), (59.95, 62.5)):
        y0u, y1u = PY(ya), PY(yb)
        S.glass.append(box(xm - 1, y0u, zg, xm + 1, y1u, z1w, "br_glass", "glass"))
        S.noclip.append(box(xw0 - 2, y0u, zg - 3, xw1 + 2, y1u, zg, "br_paint_green", "decal"))
        n = max(2, round((yb - ya) / 0.8))
        for i in range(n + 1):
            yy = y0u + (y1u - y0u) * i // n
            S.noclip.append(box(xw0 - 2, yy - 2, zg if 0 < i < n else z0w, xw1 + 2, yy + 2, z1w, "br_paint_green", "decal"))
    S.noclip.append(plate("+x", wx, PY(55.9), PY(62.7), z1w, z1w + 10, "br_paint_green", t=2))
    # queue stanchions in front of the counter (video2 t176)
    for yy in (56.3, 57.7):
        S.noclip.append(octagon(PXr(24.2), PYr(yy), 4, 0, 46, "br_steel", "decal"))
    S.noclip.append(box(PXr(24.2) - 1, PYr(56.3), 38, PXr(24.2) + 1, PYr(57.7), 41, "br_redpaint", "decal"))
    # park mouth (video2 t170): heavy dark curtains gathered at both sides + a rusty gate leaf folded open outside
    for xc in (23.55, 26.45):
        S.noclip.append(plate("+x", PXr(xc), PY(62.6), PY(63.5), 0, U(2.7), "br_curtain", side="br_curtain", t=6, both=True))
    # (v1.9: the rusty gate leaf of video2 is replaced by the real door leaves of site 008 / 009, src/entrance.py)
    S.detail_chop.append(box(wx, PY(55.9), 0, wx + 20, PY(62.7), U(1.0), "br_parapet", "prop"))
    S.detail_chop.append(box(wx, PY(55.9), U(1.0), wx + 24, PY(62.7), U(1.0) + 3, "br_wood_light", "prop"))
    # round 'PIZZA TEDER' sign on a bracket over the counter
    ys = PY(59.3)
    k.append(vcard((wx + 6, ys), (wx + 34, ys), U(2.55) - 2, U(2.55) + 27, "{br_pizzasign|fit"))
    S.noclip.append(box(wx, ys - 1, U(2.55) + 27, wx + 36, ys + 1, U(2.55) + 29, "br_metal_blk", "decal"))
    # vine canopy fringe under the ceiling + amber globe clusters (video t249/t252/t426)
    for x in (wx + 26, ex - 22):
        k.append(vcard((x, PY(56.0)), (x, PY(63.4)), zc - 34, zc, "{br_plants2|fv"))
    cx = (wx + ex) // 2
    for yy in (57.4, 60.0, 62.6):
        k += lpair(cx, PY(yy), 28, zc - 30, zc, "{br_globes|fit")
        S.lights.append((cx, PY(yy), zc - 34, (255, 180, 90, 70)))
    # E wall: white tarp, palm pots, wooden planter by the park end (video t252, t426)
    S.noclip.append(plate("-x", ex, PY(56.0), PY(62.6), 4, U(2.7), "br_tarp", t=1))
    for yy in (57.3, 61.2):
        palm_pot(S, 26.1, yy, h=1.7, pot=0.45, grp="North passage")
    pbox(S, 25.95, 62.9, 26.55, 64.1, 0, U(0.6), tsel("br_grass", "br_wood_light"))
    k.append(vcard((PXr(26.25), PY(62.95)), (PXr(26.25), PY(64.05)), U(0.45), U(2.1), "{br_palm|fit"))


# ------------------------------------------------------------------------------------------
# park facade
# ------------------------------------------------------------------------------------------

W_EDGE = ((22.0, 65.0), (4.2, 68.5))       # CCW order (E -> W) along the slanted W part of the N facade
E_EDGE = ((42.3, 61.0), (27.3, 64.0))


def park_front(S, L):
    fl = L["fl"]
    np_ = spec.NORTH_PASSAGE
    yn = PY(63.6)                                   # notch face at the passage mouth
    # passage mouth: a lower header over the door (2.7 m) carrying two big condenser units (video t243)
    S.detail_chop.append(box(PX(np_[0]), yn - 12, U(2.7), PX(np_[2]), yn, L["ceil"]["ground"],
                             tsel("br_plaster_n", "br_plaster_n", "br_metal_blk"), "wall"))
    # v1.9 (site 008): the two tagged condenser units on their white panel = one photo box
    pbox(S, 23.5, 63.6, 26.5, 64.0, U(2.75), U(2.75) + 54, tsel("br_g_white", "br_g_white", py="br_p_cond|fit"))
    S.deco.append(plate("+y", yn + 3, PX(22.05), PX(27.25), U(3.65), U(4.65), "{br_cables|fit", side="NULL", t=1,
                        both=True, kind="card"))
    # split AC units all over the park facade (video t207-t243: on every floor, next to the windows)
    for edge, xs in ((W_EDGE, ((6.2, "first"), (9.6, "second"), (11.8, "first"), (14.4, "third"), (16.9, "first"),
                              (18.6, "second"), (20.4, "third"), (8.0, "third"))),
                     (E_EDGE, ((29.2, "first"), (31.0, "second"), (33.9, "third"), (36.1, "first"),
                               (38.4, "second"), (40.6, "first"), (35.2, "second")))):
        for x, lv in xs:
            z0 = fl[lv] + U(0.35)
            a, b = on_edge(edge[0], edge[1], x + 0.4), on_edge(edge[0], edge[1], x - 0.4)
            br = seg_box((int(round(a[0])), int(round(a[1]))), (int(round(b[0])), int(round(b[1]))), z0, z0 + 29, 14,
                         "br_ac|fit", "br_beam")
            if br:
                S.detail.append(br)
    # notch face: two more units over the door + one each side
    for (xa, z) in ((22.2, fl["first"] + U(0.3)), (26.4, fl["first"] + U(1.4)), (23.2, fl["second"] + U(0.4))):
        pbox(S, xa, 63.6, xa + 0.8, 63.9, z, z + 29, tsel("br_beam", "br_beam", py="br_ac|fit"))
    # (v1.9: the kegs, the dumpster and the graffiti low wall of the video are gone; site 008 / 009 show white
    #  planter walls, big plants and a timber planter there: src/entrance.py park())
    # Jazz Kissa terrace (video t228, photo 47): corrugated lean-to awning on thin posts along the facade,
    # replaces the v1.3 open pergola; the paper lanterns stay (src/building.py park_decor)
    e0, e1 = W_EDGE
    d = (e0[0] - e1[0], e0[1] - e1[1])
    l = math.hypot(*d)
    n = (-d[1] / l, d[0] / l)                      # outward (north) normal of the W facade part
    if n[1] < 0:
        n = (-n[0], -n[1])
    xa, xb, depth = 4.7, 14.6, 3.0
    za, zb = U(3.3), U(2.75)
    pa, pb = on_edge(e0, e1, xa), on_edge(e0, e1, xb)
    oa = (pa[0] + n[0] * U(depth), pa[1] + n[1] * U(depth))
    ob = (pb[0] + n[0] * U(depth), pb[1] + n[1] * U(depth))
    P = [(int(round(p[0])), int(round(p[1]))) for p in (pa, pb, ob, oa)]
    t = 4
    v = [(P[0][0], P[0][1], za + t), (P[1][0], P[1][1], za + t), (P[2][0], P[2][1], zb + t), (P[3][0], P[3][1], zb + t),
         (P[0][0], P[0][1], za), (P[1][0], P[1][1], za), (P[2][0], P[2][1], zb), (P[3][0], P[3][1], zb)]
    faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    aw = polyhedron(v, faces, "br_metal_blk", "prop")
    for f in aw.faces:
        if abs(f.normal()[2]) > 0.7:
            f.tex = "br_corrugated"
    S.detail.append(aw)
    for k in range(4):
        tt = k / 3.0
        p = (P[3][0] + (P[2][0] - P[3][0]) * tt - n[0] * 4, P[3][1] + (P[2][1] - P[3][1]) * tt - n[1] * 4)
        S.detail.append(octagon(int(round(p[0])), int(round(p[1])), 6, 0, zb, "br_metal_blk", "prop"))
    # cafe tables + wooden folding chairs under it
    kk = S.deco
    for (x, y) in ((10.2, 68.6), (12.6, 68.1)):
        table(S, x, y, 0, w=0.7, d=0.7, h=0.74, top="br_wood_light")
        kk += lpair(PXr(x - 0.55), PYr(y), 22, 0, 48, "{br_chair|fit", 0)
        kk += lpair(PXr(x + 0.55), PYr(y), 22, 0, 48, "{br_chair|fit", 180)


# ------------------------------------------------------------------------------------------
# Two solid cover pieces at site A + the one-day items of the video (flower market,
# motorcycle, desk + fridge at the S end)
# ------------------------------------------------------------------------------------------

def site_a_cover(S, L):
    # stack of black plastic crates (video t285) where the plan's middle table M2 stood
    pbox(S, 22.6, 33.4, 23.8, 34.2, 0, U(1.1), tsel("br_crates", "br_crates"))
    # wooden planter on castors with palms, across the middle north of the bomb spot (video t405/t411)
    pbox(S, 21.9, 41.0, 23.8, 41.55, 0, U(0.6), tsel("br_grass", "br_wood_light"))
    deco(S, "court palms", 41.0).append(vcard((PXr(21.95), PYr(41.27)), (PXr(23.75), PYr(41.27)), U(0.45), U(2.2),
                                              "{br_palm|fit"))


def one_day_items(S, L):
    # flower / produce market tables down the W-middle of the S half (video t288, t300, t381): folding
    # tables with checked cloths, produce boxes or bouquets on top
    k = deco(S, "court market", 15.0)
    for i, (ya, yb) in enumerate(((13.4, 15.2), (15.4, 17.2), (17.4, 19.2))):
        x0, x1 = 26.5, 27.25          # v1.6: moved to the E void edge (was in the gate-mouth line)
        pbox(S, x0, ya, x1, yb, 34, 37, tsel("br_produce|fit|rot" if i == 1 else "br_gingham_b", "br_gingham_b"))
        for xl in (x0 + 0.05, x1 - 0.1):
            pbox(S, xl, ya + 0.02, xl + 0.05, yb - 0.02, 6, 34, "br_gingham_b")
        if i != 1:
            for yy in (ya + 0.45, yb - 0.45):
                k.append(vcard((PXr(x0 + 0.05), PYr(yy)), (PXr(x1 - 0.05), PYr(yy)), 37, 37 + 24,
                               "{br_flowers|fit" if i == 0 else "{br_flowers2|fit"))
    # flower buckets with price cards at the S end in front of the gate mouth (video t309): non-solid
    for j, (x, y, col, tex, price) in enumerate(((25.95, 13.7, "br_metal_blk", "{br_flowers|fit", "40"),
                                                 (25.95, 14.4, "br_redpaint", "{br_flowers2|fit", "50"),
                                                 (25.95, 15.1, "br_metal_blk", "{br_flowers|fit", "70"),
                                                 (25.95, 15.8, "br_paint_blue", "{br_flowers2|fit", "40"),
                                                 (25.95, 16.5, "br_metal_blk", "{br_flowers2|fit", "50"))):
        xu, yu = PXr(x), PYr(y)
        S.noclip.append(octagon(xu, yu, 14, 0, 16, tsel("br_grass", col), "decal"))
        k += lpair(xu, yu, 22, 10, 36, tex, 90 * j)
        S.noclip.append(plate("-x", xu - 8, yu - 6, yu + 6, 4, 14, "br_price" + price + "|fit", side="br_price40", t=1))
    # black motorcycle parked W of the gate mouth (video t309, t381; v1.6 moved out of the entrance line)
    k += [vcard((PXr(19.95), PYr(12.9)), (PXr(19.95), PYr(14.9)), 0, 53, "{br_moto|fit")]
    k.append(vcard((PXr(19.63), PYr(13.15)), (PXr(20.27), PYr(13.15)), 0, 53, "{br_moto_f|fit"))
    # desk + white fridge in the pocket W of the gate mouth, behind the white leaf (video t309)
    pbox(S, 19.25, 10.0, 19.85, 11.2, 34, 37, "br_desk")
    for yy in (10.05, 11.1):
        pbox(S, 19.3, yy, 19.8, yy + 0.05, 0, 34, "br_desk")
    pbox(S, 19.25, 9.3, 19.85, 9.9, 0, U(1.6), tsel("br_fridge", "br_fridge|fit"))


def place(S, L):
    court_furniture(S, L)
    court_fixtures(S, L)
    gate_passage(S, L)
    north_passage(S, L)
    park_front(S, L)
    site_a_cover(S, L)
    one_day_items(S, L)
    north_end_extras(S, L)
    nuweiba_passage(S, L)
    corridor_shops(S, L)
    lane_bar(S, L)
    # (v1.7: the invented "Public toilets" room and its WC signs are gone; real toilets: src/nwcorner.py)


# ------------------------------------------------------------------------------------------
# v1.6 (second reference video)
# ------------------------------------------------------------------------------------------

def north_end_extras(S, L):
    """North end of the courtyard (video2 t178-t182): round wooden ledge tables around the north-row columns,
    two black POS stands, bins, a 'NUWEIBA' lightbox on the NE column pointing into the passage."""
    # v1.9 (site 012-015 / 069): no ledge tables around the north-row columns; the west POS stand + bin made way
    # for the wood waste-sorting counter (src/entrance.py)
    for (x, y) in ((27.0, 52.4),):
        pbox(S, x - 0.22, y - 0.2, x + 0.22, y + 0.2, 0, U(1.0), tsel("br_window_dk|fit", "br_metal_blk"))
    for (x, y) in ((26.6, 51.8),):
        S.detail.append(octagon(PXr(x), PYr(y), 22, 0, U(0.8), "br_metal_blk", "prop"))
    cx, cy = spec.COLUMNS_E[8]
    S.noclip.append(plate("-y", PYr(cy) - 9, PXr(cx) - 13, PXr(cx) + 13, U(2.3), U(2.3) + 26, "br_sign_nuw2|fit", t=3))


def nuweiba_passage(S, L):
    """The narrow passage east from the courtyard NE corner (spec.NE_VESTIBULE, video2 t184-t198): mannequin
    + lingerie (Triumph) windows and the Nuweiba bar (real room, spec.ROOMS) on the N side; poster wall, the
    TEDER door and a cushioned bench on the S side; vine ceiling with globe chandeliers; graffiti double doors
    into the Beit HaBad 3 corridor at X 42.3."""
    x0, y0, x1, y1 = spec.NE_VESTIBULE
    zc = L["ceil"]["ground"]
    yN, yS = PY(y1), PY(y0)
    k = deco(S, "Nuweiba passage")
    # --- N side: shop windows (photo plates) + signs
    S.noclip.append(plate("-y", yN, PX(30.45), PX(32.6), 4, U(2.75), "br_sf_manne|fit", t=2))
    S.noclip.append(plate("-y", yN, PX(32.85), PX(35.75), 4, U(2.75), "br_sf_triumph|fit", t=2))
    S.noclip.append(plate("-y", yN, PX(33.3), PX(35.3), U(2.8), U(2.8) + 16, "br_neon_sale|fit", t=3))
    S.noclip.append(plate("+x", PX(32.72), yN - 40, yN - 2, U(2.25), U(2.25) + 29, "br_sign_triumph|fit", t=2, both=True))
    S.noclip.append(plate("+x", PX(41.9), yN - 30, yN - 2, U(2.4), U(2.4) + 26, "br_sign_nuw2|fit", t=3, both=True))
    S.noclip.append(plate("+x", PX(30.9), yN - 30, yN - 2, U(2.4), U(2.4) + 26, "br_sign_nuw2|fit", t=3, both=True))
    # Nuweiba: real glazing in the window opening (spec.ROOMS 'Nuweiba' windows) + white frames + door frame
    r = [rm for rm in spec.ROOMS if rm["name"] == "Nuweiba"][0]
    rx0, ry0 = r["rect"][0], r["rect"][1]
    (side, a, b, sill, h) = r["windows"][0]
    gx0, gx1 = PX(rx0 + a), PX(rx0 + b)
    gz0, gz1 = U(sill), U(sill) + U(h)
    gy = PY(ry0 - 0.1)
    # v1.11 (site A = Nuweiba): the glazing is BREAKABLE (ONE func_breakable pane over the whole opening, glass,
    # same look as the fixed pane it replaces). Broken, the opening (192 u wide, sill 24 u, 96 u high) is the
    # second way into the room: a jump over the sill. The white frame bars incl. the middle mullion stay decor
    # (not solid), as they always were: a first version with two panes and a SOLID mullion trapped a bot, which
    # steered for the middle of the window and jumped against the mullion for 6 s (engine test, docs 0m).
    S.breakglass.append([box(gx0, gy - 1, gz0, gx1, gy + 1, gz1, "br_glass", "glass")])
    for xx in (gx0, (gx0 + gx1) // 2, gx1 - 4):
        S.noclip.append(box(xx, gy - 3, gz0, xx + 4, gy + 3, gz1, "br_parapet", "decal"))
    for zz in (gz0, gz1 - 4):
        S.noclip.append(box(gx0, gy - 3, zz, gx1, gy + 3, zz + 4, "br_parapet", "decal"))
    # orange waiting chairs in front of the windows (video2 t198), non-solid
    k.append(vcard((PXr(36.6), yN - 14), (PXr(38.4), yN - 14), 0, 41, "{br_ochairs|fit"))
    k.append(vcard((PXr(38.5), yN - 14), (PXr(40.3), yN - 14), 0, 41, "{br_ochairs|fit"))
    # --- S side: poster wall, TEDER door + sign, cushioned bench, speaker box
    S.noclip.append(plate("+y", yS, PX(36.1), PX(38.3), U(0.4), U(2.25), "br_posters3|fit", t=1))
    S.noclip.append(plate("+y", yS, PX(38.7), PX(39.8), 0, U(2.2), "br_metal_blk", t=2))
    S.noclip.append(plate("+y", yS, PX(38.55), PX(39.95), U(2.28), U(2.28) + 21, "br_sign_teder2|fit", t=4))
    pbox(S, 40.05, y0, 41.95, y0 + 0.5, 0, 22, tsel("br_cush_pat", "br_wood_dark"))
    S.noclip.append(plate("+y", yS, PX(40.1), PX(41.9), 22, U(1.05), "br_cush_pat", t=4))
    S.noclip.append(plate("+y", yS, PX(40.2), PX(41.1), U(1.15), U(2.25), "br_posters2|fit", t=1))
    S.noclip.append(box(PX(36.0), yS, U(2.15), PX(36.5), yS + 18, U(2.15) + 24,
                        tsel("br_metal_blk", "br_metal_blk", py="br_speaker|fit"), "decal"))
    # --- vine canopy + globe chandeliers (video2 t184)
    for xx in (31.2, 33.4, 35.6, 37.8, 40.0):
        k.append(hcard(PXr(xx), (yN + yS) // 2, 50, zc - 8, "{br_plants|fit"))
    for yy in (yS + 6, yN - 6):
        k.append(vcard((PX(30.3), yy), (PX(42.1), yy), zc - 30, zc - 2, "{br_plants2|fv"))
    for xx in (32.0, 36.2, 40.2):
        k += lpair(PXr(xx), (yN + yS) // 2, 30, zc - 38, zc - 4, "{br_globes|fit")
        S.lights.append((PXr(xx), (yN + yS) // 2, zc - 44, (255, 185, 100, 80)))
    # --- graffiti double doors at the end (open, folded against the corridor walls) + header + exit sign
    xh = PX(42.3)
    S.detail_chop.append(box(xh - 8, yS, U(2.45), xh, yN, zc, "br_plaster_s", "wall"))
    S.noclip.append(plate("-x", xh - 8, (yS + yN) // 2 - 10, (yS + yN) // 2 + 10, U(2.45) + 4, U(2.45) + 16,
                          "br_exit|fit", t=3))
    for yy, face in ((yS, "+y"), (yN, "-y")):
        S.detail.append(box(xh - 8, yy - 6 if face == "-y" else yy, 0, xh, yy + 6 if face == "+y" else yy, U(2.45),
                            "br_parapet", "prop"))
    ep = spec.EAST_PASSAGE_OUT
    for wall, rev in (("south", True), ("north", False)):
        a, b_ = _cw(wall, 42.45), _cw(wall, 43.45)
        p = building.seg_plate(b_, a, 0, U(2.4), "br_door_graf|fit", out=4) if rev else \
            building.seg_plate(a, b_, 0, U(2.4), "br_door_graf|fit", out=4)
        if p:
            S.noclip.append(p)


def _cw(wall, x):
    """Point (float units) on the corridor wall line 'south' / 'north' (spec.EAST_PASSAGE_OUT) at real x."""
    ep = spec.EAST_PASSAGE_OUT
    (x0, x1) = ep["x"]
    y0, y1 = ep[wall]
    ax, ay, bx, by = PX(x0), PY(y0), PX(x1), PY(y1)
    t = (PX(x) - ax) / (bx - ax)
    return (int(round(ax + t * (bx - ax))), int(round(ay + t * (by - ay))))


def _zf(x):
    ep = spec.EAST_PASSAGE_OUT
    rise = U(ep["rise"])
    x0, rx1 = ep["x"][0], ep["ramp_x"][1]
    return int(rise * max(0.0, min(1.0, (x - x0) / (rx1 - x0))))


def corridor_shops(S, L):
    """The corridor through Beit HaBad 3 (spec.EAST_PASSAGE_OUT, video2 t202-t218): small shops on both sides -
    mesh-grilled windows, a roller shutter, aluminium glass doors, a black scissor gate in front of an orange
    shop, a glass vitrine, the lit gallery window, a postcard trellis with bench + mailboxes + plants; cage
    lamps; stained-glass transom 'Beit HaBad 3' over the exit."""
    ep = spec.EAST_PASSAGE_OUT
    rise = U(ep["rise"])
    ceil_z = rise + U(ep["ceil"])
    k = deco(S, "Corridor")

    def wall_plate(wall, xa, xb, z0, z1, tex, out=2):
        a, b_ = _cw(wall, xa), _cw(wall, xb)
        p = building.seg_plate(b_, a, z0, z1, tex, out=out) if wall == "south" else \
            building.seg_plate(a, b_, z0, z1, tex, out=out)
        if p:
            S.noclip.append(p)

    # north side (left walking east)
    for xa, xb, tex, zz in ((43.7, 45.3, "br_mesh_win|fit", (0.3, 2.6)), (45.7, 47.3, "br_rollsh2|fit", (0.0, 2.6)),
                            (47.8, 49.4, "br_mesh_win|fit", (0.3, 2.6)), (50.3, 51.9, "br_alu_door|fit", (0.0, 2.5)),
                            (52.6, 54.2, "br_mesh_win|fit", (0.3, 2.6)), (55.4, 57.6, "br_trellis|fit", (0.9, 2.3))):
        wall_plate("north", xa, xb, _zf(xa) + U(zz[0]), _zf(xa) + U(zz[1]), tex)
    wall_plate("north", 57.9, 58.3, _zf(58) + U(1.1), _zf(58) + U(1.5), "br_mailbox|fit", out=6)
    a, b_ = _cw("north", 55.5), _cw("north", 57.5)
    bench = seg_box(a, b_, _zf(55.5), _zf(55.5) + 22, 18, "br_wood_light", "br_wood_dark")
    if bench:
        S.detail.append(bench)
    # south side (right walking east)
    for xa, xb, tex, zz in ((44.0, 46.6, "br_scissor|fit", (0.0, 2.3)), (49.0, 52.2, "br_gal_win|fit", (0.4, 2.4)),
                            (53.0, 54.6, "br_mesh_win|fit", (0.3, 2.6)), (56.0, 57.6, "br_alu_door|fit", (0.0, 2.5)),
                            (58.4, 60.4, "br_sf_cafe|fit", (0.2, 2.4))):
        wall_plate("south", xa, xb, _zf(xa) + U(zz[0]), _zf(xa) + U(zz[1]), tex)
    a, b_ = _cw("south", 48.0), _cw("south", 47.2)
    vit = seg_box(a, b_, _zf(47.2), _zf(47.2) + U(1.8), 20, "br_shopglass|fit", "br_metal_blk")
    if vit:
        S.detail.append(vit)
    # plants + steel bin near the end (video2 t214)
    for x, wall in ((54.9, "north"), (58.8, "north"), (55.6, "south")):
        p = _cw(wall, x)
        off = -26 if wall == "north" else 26
        palm_pot(S, (p[0] / 48.0) + spec.MAP_ORIGIN[0], ((p[1] + off) / 48.0) + spec.MAP_ORIGIN[1], h=1.3, pot=0.45,
                 grp="Corridor", z0=_zf(x))
    # cage pendant lamps on the centre line
    for x in (44.5, 48.5, 52.5, 56.5, 60.5):
        pa, pb = _cw("south", x), _cw("north", x)
        k += lpair((pa[0] + pb[0]) // 2, (pa[1] + pb[1]) // 2, 14, ceil_z - 34, ceil_z, "{br_cagelamp|fit")
    # stained-glass transom over the exit (video2 t216): a lintel 2.35 m above the floor
    dx = PX(ep["door_x"])
    pa, pb = _cw("south", ep["door_x"] - 0.2), _cw("north", ep["door_x"] - 0.2)
    S.detail_chop.append(box(dx - 10, pa[1] - 10, rise + U(2.35), dx, pb[1] + 10, ceil_z,
                             tsel("br_plaster_s", "br_plaster_s", nx="br_stainglass|fit"), "wall"))


def lane_bar(S, L):
    """The bar right after the corridor exit on Simtat Beit HaBad (video2 t218-t232): a covered portico along
    the west side of the lane (columns wrapped in gig posters, wall fans, string lights), long benches and
    small tables against the beige back wall, the bar counter + back-bar next to the exit with a bartender,
    a graffiti roller shutter further south."""
    ep = spec.EAST_PASSAGE_OUT
    rise = U(ep["rise"])
    lx0 = spec.LANE["rect"][0]
    ry = spec.LANE["rise_y"][1]

    def zl(y):
        return int(rise * max(0.0, min(1.0, y / ry)))
    xw = PX(lx0)
    zr = rise + U(3.2)
    ya, yb = 38.0, 51.9
    S.detail.append(box(xw, PY(ya), zr, PX(65.4), PY(yb), zr + 12, tsel("br_roof|k2", "br_parapet", "br_soffit"), "prop"))
    cols = (38.6, 42.0, 45.4, 50.2)
    for y in cols:
        S.detail.append(octagon(PX(64.95), PYr(y), 20, 0, zr, tsel("br_col_posters", "br_col_posters"), "prop"))
        k = deco(S, "Lane bar")
        k.append(vcard((PX(64.95) - 14, PYr(y) - 16), (PX(64.95) - 14, PYr(y) + 16), zr - 70, zr - 38, "{br_fan|fit"))
    # back wall (hotel GF facade) decals
    S.noclip.append(plate("+x", xw, PY(38.1), PY(43.3), zl(38.1), zl(38.1) + U(2.3), "br_lane_wall|fit", t=2))
    S.noclip.append(plate("+x", xw, PY(43.5), PY(45.75), zl(43.5), zl(43.5) + U(2.7), "br_lane_bar|fit", t=2))
    S.noclip.append(plate("+x", xw, PY(30.0), PY(36.8), zl(30.0), zl(30.0) + U(3.0), "br_graf_sh|fit", t=2))
    # bar next to the exit: back-bar on the wall, counter, bartender
    S.noclip.append(plate("+x", xw, PY(49.1), PY(51.75), rise + U(0.95), rise + U(2.3), "br_backbar|fv", t=2))
    pbox(S, 63.35, 49.2, 63.95, 51.75, rise, rise + int(1.05 * 48), tsel("br_counter_top", "br_wood_dark"))
    npc(S, 62.9, 50.4, rise, 0, seq=53, body=3)
    S.lights.append((PX(62.85), PY(50.4), rise + U(2.6), (255, 205, 150, 70)))       # back-bar light
    # benches along the wall + small tables + folding chairs
    pbox(S, 62.55, 38.4, 63.0, 43.2, zl(38.4), zl(43.2) + 22, tsel("br_wood_light", "br_wood_dark"))
    k = deco(S, "Lane bar")
    for y in (39.4, 41.7):
        table(S, 63.5, y, zl(y), w=0.6, d=0.6, h=0.72, top="br_wood_light")
        k += lpair(PXr(64.05), PYr(y), 20, zl(y), zl(y) + 41, "{br_fchair|fit", 90)
    # string lights + warm lights under the portico
    festoon_span(S, (PX(64.6), PY(38.4), zr - 6), (PX(64.6), PY(51.6), zr - 6), U(0.3), 4, 0, group=4)
    for y in (40.0, 44.5, 49.5):
        S.lights.append((PX(63.6), PY(y), zr - 20, (255, 200, 140, 120)))
