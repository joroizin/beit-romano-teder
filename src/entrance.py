"""Entrance / park / courtyard pass (v1.9): dressing matched to the site photos of 2026-11-26
(numbers = photo numbers).

  street        Jaffa Rd: barrier cabinet + arm (shown raised: the gate is open), burgundy canvas awnings, the
                buildings across the road as flat photo facades (site 136-152)
  park          north facade: ivy overlay, canopy on posts over the passage door, door leaves, white planters,
                cable wall, AC row, the orange-column arcade at the NE corner as a flat backdrop (site 001-009, 161-164)
  kiosks        north arcade: octagonal box signs, blue shutters (site 033-036)
  courtyard     second mint-green bleacher, round timber bench planter, waste-sorting counter, wall fans on the
                north-row columns, bleacher railings (site 012-015, 060-069, 086)
  corridor      west corridor leftovers: cable bundles, wall fan, pizza-kitchen front + counter (site 017-021)
The gate itself (leaves, grille, wall plates, floor strips) is in fixtures.gate_passage; shop fronts and box signs
are SHOP_KINDS in building.py. Same r_speeds rules as fixtures.py (docs/cs-map.md): solid props -> kind
"prop" (per-area func_wall), thin decor -> S.noclip, alpha cards -> S.room_deco groups (func_illusionary).
"""
import math
import spec
from geom import U, PX, PY, PXr, PYr, box, octagon, polyhedron, plate, prism_brush, segment_wall, tsel
from details import vcard, lpair
from fixtures import deco, pbox, on_edge, W_EDGE, E_EDGE, palm_pot
import nwcorner

_SLAB = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]


def _pt(p):
    return (int(round(p[0])), int(round(p[1])))


def facade_card(a, b, z0, z1, tex, out=4, t=1):
    """Single-sided alpha card `out` units in front of a slanted facade: segment a->b in CCW outline order (the
    north facades run E -> W), outside = right of a->b. tex on the outer face, NULL elsewhere."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    l = math.hypot(dx, dy)
    on = (dy / l, -dx / l)
    p = _pt((a[0] + on[0] * out, a[1] + on[1] * out))
    q = _pt((b[0] + on[0] * out, b[1] + on[1] * out))
    # explicit vertices (prism_brush would snap the slanted edges to registered facade reference lines)
    o = _pt((on[0] * t if abs(on[0]) > 0.5 else 0, on[1] * t if abs(on[1]) > 0.5 else 0))
    v = [(p[0], p[1], z1), (q[0], q[1], z1), (q[0] + o[0], q[1] + o[1], z1), (p[0] + o[0], p[1] + o[1], z1),
         (p[0], p[1], z0), (q[0], q[1], z0), (q[0] + o[0], q[1] + o[1], z0), (p[0] + o[0], p[1] + o[1], z0)]
    return polyhedron(v, _SLAB, lambda c, n: tex if n[0] * on[0] + n[1] * on[1] > 0.9 else "NULL", "card")


def facade_plate(edge, xa, xb, z0, z1, tex, out=2):
    """Opaque decal plate on the north facade `edge` between real x = xa..xb (xa > xb: E -> W)."""
    import building
    return building.seg_plate(_pt(on_edge(edge[0], edge[1], xa)), _pt(on_edge(edge[0], edge[1], xb)), z0, z1, tex, out=out)


# ------------------------------------------------------------------------------------------
# Jaffa Road
# ------------------------------------------------------------------------------------------

OPPOSITE = [        # (texture, x_east, x_west, height u): flat facades on the row across the road, 1.2 x real size
    ("br_op_bauh", 43.5, 35.0, 552),     # white Bauhaus corner building (site 146; really across a side street)
    ("br_op_corner", 31.0, 26.4, 480),   # curved-balcony corner house (144)
    ("br_op_golb", 26.4, 17.4, 448),     # GOLBARY outlet + bay-window house (143): opposite the gate
    ("br_op_green", 17.4, 10.6, 480),    # green glazed balcony + mannequin shop (142)
]


def street(S, L):
    c = spec.STREET_CANOPY
    cz0 = U(c["soffit"])
    # barrier (site 136 / 148-151): drive cabinet on the west side of the gate mouth, in line with the west gate
    # panel; the arm is shown RAISED (the gate is open) and is not solid. Real: arm down across the mouth.
    bx0, by0 = PXr(20.15), PYr(-1.25)
    S.detail.append(box(bx0, by0, 0, bx0 + 22, by0 + 22, 53, tsel("br_g_white", "br_bar_box|fit"), "prop"))
    ay = by0 + 9
    ax0, az0 = bx0 + 18, 44
    ax1, az1 = ax0 + 168, az0 + 141                      # 4.6 m arm at 40 degrees
    S.noclip.append(nwcorner.sloped_bar(ay, ay + 4, ax0, az0, ax1, az1, 6, "br_bar_arm", "decal"))
    xm, zm = (ax0 + ax1) // 2, (az0 + az1) // 2
    deco(S, "Gate").append(vcard((xm - 12, ay - 2), (xm + 12, ay - 2), zm - 8, zm + 16, "{br_bar_stop|fit"))
    # burgundy canvas awnings under the shop canopy west of the gate (site 138-140): sloped sheets + valance
    yh, yl = PY(-c["depth"]) + 8, PY(-c["depth"] - 2.0)
    zh, zl = cz0 - 4, U(3.1)
    for xa, xb in ((13.4, 18.9), (6.2, 11.7)):
        x0, x1 = PX(xa), PX(xb)
        v = [(x0, yh, zh + 3), (x1, yh, zh + 3), (x1, yl, zl + 3), (x0, yl, zl + 3),
             (x0, yh, zh), (x1, yh, zh), (x1, yl, zl), (x0, yl, zl)]
        S.noclip.append(polyhedron(v, _SLAB, "br_awn_burg", "decal"))
        S.noclip.append(box(x0, yl - 2, zl - 12, x1, yl, zl + 3, "br_awn_burg", "decal"))
    # buildings across the road (site 141-146): flat photo facades on the 'opposite row' mass
    ys = PY(spec.JAFFA_RD["sidewalk_s"][0])
    for tex, xe, xw, h in OPPOSITE:
        S.detail_chop.append(plate("+y", ys, PX(xw), PX(xe), 0, h, tex + "|fit", side="br_jaffa_plas", t=2, kind="wall"))


# ------------------------------------------------------------------------------------------
# Park / north facade
# ------------------------------------------------------------------------------------------

def park(S, L):
    fl = L["fl"]
    zc = L["ceil"]["ground"]
    np_ = spec.NORTH_PASSAGE
    yn = PY(63.6)                                   # notch face at the passage mouth
    g = deco(S, "Park gate")
    # flat canopy on thin white posts over the door (site 008 / 009), above the two condenser units
    cx0, cx1, cy1 = PXr(22.9), PXr(27.1), PYr(66.1)
    S.detail.append(box(cx0, yn, zc - 4, cx1, cy1, zc, tsel("br_yardroof", "br_g_white", "br_yardroof"), "prop"))
    for x in (cx0 + 4, cx1 - 4):
        S.noclip.append(octagon(x, cy1 - 4, 5, 0, zc - 4, "br_g_white", "decal"))
    # door leaves folded open (008 / 009): the white pair with green / purple graffiti east of the opening, the
    # black poster leaf west of it
    S.noclip.append(plate("+y", yn, PXr(22.5), PX(np_[0]) - 2, 0, 125, "br_p_leafb|fit", side="br_metal_blk", t=2))
    g.append(vcard((PX(np_[2]) + 3, yn + 3), (PXr(28.3), yn + 30), 0, 127, "br_p_leafw|fit"))
    # the row of AC units right above the canopy (009)
    for xa in (23.3, 24.45, 25.6):
        pbox(S, xa, 63.6, xa + 0.8, 63.9, fl["first"] + 14, fl["first"] + 43, tsel("br_beam", "br_beam", py="br_ac|fit"))
    # east of the door: the cable / pipe / meter-box wall (008), a white low wall around a soil strip and a timber
    # planter on castors at its corner
    p = facade_plate(E_EDGE, 33.2, 28.4, 0, 216, "br_p_wall|fit")
    if p:
        S.noclip.append(p)
    white = tsel("br_g_white", "br_g_white")
    pbox(S, 26.8, 64.9, 27.1, 66.4, 0, 34, white)
    pbox(S, 27.1, 66.1, 34.0, 66.4, 0, 34, white)
    pbox(S, 27.15, 65.0, 27.9, 65.95, 6, 46, tsel("br_grass", "br_wood_light"))   # inside the walled strip (GAME:
    #   in front of the corner, as in the photo, it would pinch the way along the facade against the park bench)
    # west of the door: white planter with big schefflera / monstera (008 / 009)
    pbox(S, 19.8, 64.6, 22.8, 66.0, 0, 36, tsel("br_grass", "br_g_white"))
    g.append(vcard((PXr(19.9), PYr(65.3)), (PXr(22.7), PYr(65.3)), 30, 200, "{br_scheff|fit"))
    g.append(vcard((PXr(20.3), PYr(65.8)), (PXr(22.75), PYr(65.8)), 30, 170, "{br_scheff|fit|mir"))
    # ivy over the facade (009): single-sided alpha cards in front of the slanted facades and the notch, 2 rows
    z0 = fl["first"] + 8
    rows = ((z0, z0 + 202), (z0 + 202, z0 + 404), (z0 + 404, L["fl"]["roof"] + 8))
    for name, edge, cols in (("Park ivy W", W_EDGE, ((21.7, 16.4), (16.3, 11.0), (10.9, 5.6))),
                             ("Park ivy E", E_EDGE, ((33.0, 27.6), (38.5, 33.1)))):
        k = deco(S, name)
        for i, (xa, xb) in enumerate(cols):
            for j, (za, zb) in enumerate(rows):
                if (j == 2 and i > 0) or (name == "Park ivy E" and i == 1 and j == 1):
                    continue                 # full height only next to the passage; thinner towards the east end
                cd = facade_card(_pt(on_edge(edge[0], edge[1], xa)), _pt(on_edge(edge[0], edge[1], xb)), za, zb,
                                 "{br_ivy|fit" if j < 2 else "{br_ivy|fit|zt%d|zb%d" % (za + 202, za))
                if cd:
                    k.append(cd)
    deco(S, "Park ivy E").append(plate("+y", yn + 4, PX(22.0), PX(27.3), z0 + 60, z0 + 262, "{br_ivy|fit", side="NULL",
                                       t=1, kind="card"))
    # NE corner by the park (161-164): the arcade with orange columns as a flat backdrop on the neighbour's north
    # face: a picture of the view into it between two real orange columns under a short canopy. Not playable.
    yh = PY(61.0)
    S.noclip.append(plate("+y", yh, PX(43.4), PX(46.8), 0, 178, "br_p_orange|fit", side="br_plaster_n", t=1))
    for x in (43.1, 47.1):
        S.detail.append(octagon(PXr(x), yh + 14, 22, 0, 186, "br_p_ocol", "prop"))
    S.detail.append(box(PXr(42.7), yh, 186, PXr(47.5), yh + 30, 192, tsel("br_yardroof", "br_g_white", "br_yardroof"), "prop"))


# ------------------------------------------------------------------------------------------
# North arcade kiosks
# ------------------------------------------------------------------------------------------

def oct_box(x0, x1, yc, zc, r, face, side):
    """Octagonal box sign: octagon (across flats 2r) in the y-z plane, between x0 and x1."""
    R = r / math.cos(math.pi / 8)
    ring = [(int(round(yc + R * math.cos(math.radians(22.5 + 45 * k)))),
             int(round(zc + R * math.sin(math.radians(22.5 + 45 * k))))) for k in range(8)]
    v = [(x0, y, z) for y, z in ring] + [(x1, y, z) for y, z in ring]
    faces = [tuple(range(8)), tuple(range(8, 16))] + [(i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i) for i in range(8)]
    return polyhedron(v, faces, lambda c, n: face if abs(n[0]) > 0.9 else side, "decal")


def kiosks(S, L):
    """Octagonal box signs of the kiosk row (site 033-036) + blue shutters. The real kiosks stand about 2.4 m in
    front of the map's north wall (in line with the Nuweiba passage wall); that block would close the door of
    Teder bar B, so only the signs hang there, from the soffit, and the shutters are plates on the wall."""
    zc = L["ceil"]["ground"]
    yc = PYr(52.7)                  # clear of the Nuweiba passage wall (Y 53.4): faces inside a wall light black
    for x, tex in ((27.2, "br_oct_32"), (28.9, "br_oct_34"), (30.6, "br_oct_c")):
        xu = PXr(x)
        S.noclip.append(oct_box(xu - 6, xu + 6, yc, zc - 50, 26, tex + "|fit", "br_g_white"))
        for dy in (-12, 12):
            S.noclip.append(box(xu - 1, yc + dy - 1, zc - 24, xu + 1, yc + dy + 1, zc, "br_metal_blk", "decal"))
    yN = PY(spec.COURT_Y[1])
    k = U(spec.ARCADE_KERB)
    for xa, xb in ((26.75, 27.9), (30.3, 31.2)):
        S.noclip.append(plate("-y", yN, PXr(xa), PXr(xb), k, k + 106, "br_shut_blue|fv", side="br_g_white", t=2))


# ------------------------------------------------------------------------------------------
# Courtyard
# ------------------------------------------------------------------------------------------

def mint_rail(k, p, q, z):
    k.append(vcard(p, q, z, z + 53, "{br_mintrail|fv"))


def courtyard(S, L):
    vx0, vx1 = spec.GALLERY_VOID["x"]
    deck = tsel("br_wood_grey", "br_paint_mint")
    # railing of the north-end bleacher (fixtures.court_furniture: X 22-25, Y 47-50): mint steel (013)
    k = deco(S, "court bleachers", 48.0)
    mint_rail(k, (PXr(22.0), PYr(50.0) - 2), (PXr(25.0), PYr(50.0) - 2), U(1.0))
    mint_rail(k, (PXr(22.0) + 2, PYr(48.0)), (PXr(22.0) + 2, PYr(50.0) - 6), U(1.0))
    mint_rail(k, (PXr(25.0) - 2, PYr(48.0)), (PXr(25.0) - 2, PYr(50.0) - 6), U(1.0))
    # second mint-green bleacher on the west side (086 / 013 / 014), in place of one beer-garden set: two timber
    # decks (0.4 / 0.8 m) + a railing frame on the back and the ends
    xa, xm, xb, ya, yb = vx0 + 0.2, vx0 + 1.45, vx0 + 2.6, 35.85, 37.95     # GAME: 2.1 m long, so the gaps to the
    #   arcade columns at Y 34.9 / 38.9 stay walkable as they were beside the beer set
    pbox(S, xa, ya, xm, yb, 0, 38, deck)
    pbox(S, xm, ya, xb, yb, 0, 19, deck)
    k = deco(S, "court bleachers", 37.0)
    mint_rail(k, (PXr(xa) + 2, PYr(ya) + 4), (PXr(xa) + 2, PYr(yb) - 4), 38)
    mint_rail(k, (PXr(xa) + 6, PYr(ya) + 2), (PXr(xm), PYr(ya) + 2), 38)
    mint_rail(k, (PXr(xa) + 6, PYr(yb) - 2), (PXr(xm), PYr(yb) - 2), 38)
    # round timber bench with a planter in the middle (086), north of site A
    cx, cy = PXr(23.6), PYr(45.3)
    S.detail.append(octagon(cx, cy, 116, 0, 21, tsel("br_wood_grey", "br_wood_dark"), "prop"))
    S.detail.append(octagon(cx, cy, 56, 21, 40, tsel("br_grass", "br_wood_dark"), "prop"))
    deco(S, "court palms", 45.3).extend(lpair(cx, cy, 60, 34, 120, "{br_palm|fit"))
    # wood waste-sorting counter in the north strip (069 / 014 / 015)
    kz = U(spec.ARCADE_KERB)
    r = (PXr(20.4), PYr(52.0), PXr(22.9), PYr(52.65))
    S.detail.append(box(r[0], r[1], kz, r[2], r[3], kz + 53,
                        tsel("br_wood_grey", "br_wood_dark", py="br_wastecnt|fit", ny="br_wastecnt|fit"), "prop"))
    # black wall fans high on the north-row columns, seen from the north strip (012-015)
    k = deco(S, "court fixtures", 51.0)
    for (cx_, cy_) in spec.COLUMNS_N + [spec.COLUMNS_W[9], spec.COLUMNS_E[8]]:
        xu, yu = PXr(cx_), PYr(cy_) + 14
        k.append(vcard((xu - 16, yu), (xu + 16, yu), U(2.55), U(2.55) + 32, "{br_fan|fit"))
        S.noclip.append(box(xu - 2, PYr(cy_), U(2.7), xu + 2, yu, U(2.7) + 4, "br_metal_blk", "decal"))


# ------------------------------------------------------------------------------------------
# West corridor leftovers
# ------------------------------------------------------------------------------------------

def corridor(S, L):
    zc = L["ceil"]["ground"]
    kz = U(spec.ARCADE_KERB)
    cx0, cy0, cx1, cy1 = (PX(v) if i % 2 == 0 else PY(v) for i, v in enumerate(spec.NW["corridor"]))
    # cable bundles under the soffit along the south wall, running out into the north strip (017 / 018 / 033)
    S.noclip.append(plate("+y", cy0, cx0 + 160, cx1, zc - 26, zc - 2, "br_cabletray|fv", side="br_metal_blk", t=3))
    S.noclip.append(plate("-y", PY(spec.COURT_Y[1]), PX(23.0) - 110, PX(23.0) - 6, zc - 26, zc - 2, "br_cabletray|fv",
                          side="br_metal_blk", t=3))
    # wall fan on the south wall just inside the mouth (018)
    k = deco(S, "West corridor")
    fx = cx1 - 110
    k.append(vcard((fx - 16, cy0 + 12), (fx + 16, cy0 + 12), U(2.4), U(2.4) + 32, "{br_fan|fit"))
    S.noclip.append(box(fx - 2, cy0, U(2.55), fx + 2, cy0 + 12, U(2.55) + 4, "br_metal_blk", "decal"))
    # pizza-kitchen front on the north side of the mouth (017 / 018): steel glazing over a timber counter
    yN = PY(spec.COURT_Y[1])
    xa, xb = PXr(16.2), PXr(20.0)
    S.noclip.append(plate("-y", yN, xa, xb, kz + 52, kz + 172, "br_pizzawin2|fit", side="br_cor_blue", t=2))
    S.noclip.append(plate("-y", yN, xa, xb, kz, kz + 46, "br_cor_blue", side="br_cor_blue", t=2))
    S.noclip.append(box(xa, yN - 14, kz + 46, xb, yN, kz + 52, tsel("br_counter_top", "br_wood_dark"), "decal"))


def build(S, L):
    street(S, L)
    park(S, L)
    kiosks(S, L)
    courtyard(S, L)
    corridor(S, L)
