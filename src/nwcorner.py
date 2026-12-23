"""NW corner (map v1.7, site visit 2026-11-26; spec.NW): west corridor + mural, service yard, toilets and the
Romano stair.

  voids(S, L)   playable voids (called right after building.building_voids)
  build(S, L)   stair brushes + clip ramps, balustrade, dado plates, props, decals, lights

Ground floor (units; x = east, y = north):
  corridor  x -1216..-672, y 920..1048  opens east into the north strip of the arcade; MURAL on the west end
            wall with 3 bench tiers in front; door in the south wall at the west end -> yard
  yard      x -1216..-1080, y 400..904  brick pavers, concrete west wall with pink posters, lit corrugated
            roof at +3.0 m; closed grille gate at y 472 (dead end), dumpster backdrop behind it
  toilets   3 cubicles x -1072..-1008 on the yard's east side, blue doors facing west, trough sinks + louvre
            vents on the wall north of each door
  stair     core x -992..-672, y 680..904 (mouth = the whole east side, on the west arcade line):
            apron +8 | flight 1 (4 risers, full width 224 u, heading W) | landing 1 +72 (bench on the north
            half, in front of the painted "well" under flight 3) | flight 2 (4 risers, south half, W) | landing 2 +136 (west wall: Romano sign) | flight 3
            (4 risers, north half 118 u, heading E) -> +200 = west end of the Romano terrace (x -832).
            Risers 16 u, treads 20 u, CLIP ramps through the nosings like geom.dogleg.
Voids: the core is 184 u high (arcade ceiling) with the terrace slab over its north-east part; the stairwell
west of x -832 and the south half up to x -680 are open to the 1F ceiling (posters, sign).
"""
import spec
import textures
from geom import (U, PX, PY, rect_u, Void, box, plate, card, ramp, polyhedron, sloped_plate, stair_fn, tsel,
                  STAIR_LAND, STAIR_DADO_H)

TREAD, RISER = spec.STAIR_TREAD_U, 16
N_RISERS = 4                  # per flight (3 flights: 12 risers from the arcade kerb +8 to +200)
if spec.PROFILE == "real":    # glTF export: 3 x 8 risers of ~0.17 m on 10 u treads, same footprint (RISER set in _g)
    TREAD, N_RISERS = spec.ROMANO_STAIR["tread_u"], spec.ROMANO_STAIR["risers_per_flight"]
STRIP = 16                    # balustrade strip between the south and north halves
GG = "br_stair_gg"            # grey-green wall paint (site 072-075)
DADO = "br_stair_dado"
PAVER = "br_paver|wa"
SOFFIT = "br_soffit|k1.5"
STAIR_RGB = (236, 238, 226)   # daylight-ish white (site 072-075)
WC_RGB = (255, 236, 205)


def _g(L):
    """All derived unit coordinates of the NW corner."""
    N = spec.NW
    g = {}
    g["cor"] = rect_u(N["corridor"])
    g["yard"] = rect_u(N["yard"])
    g["yard_h"] = U(N["yard_h"])
    g["gate"] = PY(N["gate_y"])
    g["ydoor"] = (PX(N["yard_door"][0]), PX(N["yard_door"][1]))
    g["wcx"] = (PX(N["wc_x"][0]), PX(N["wc_x"][1]))
    g["wcy"] = [(PY(a), PY(b)) for a, b in N["wc_y"]]
    g["wch"] = U(N["wc_h"])
    d0, d1, dh = N["wc_door"]
    g["wcdoor"] = (int(round(d0 * 48)), int(round(d1 * 48)), U(dh))
    sx0, sy0, sx1, sy1 = rect_u(N["stair"])
    g["st"] = (sx0, sy0, sx1, sy1)
    mid = (sy0 + sy1) // 2
    g["s_half"] = (sy0, mid - STRIP // 2)             # flight 2
    g["n_half"] = (mid - STRIP // 2, sy1)             # flight 3 incl. the strip it carries the balustrade on
    g["top_x"] = PX(N["stair_top_x"])
    z0 = U(spec.ARCADE_KERB)                          # the arcade walkway is one kerb above grade
    if spec.PROFILE == "real":
        global RISER
        RISER = (L["fl"]["first"] - z0) / (3.0 * N_RISERS)
    g["z"] = (z0, z0 + N_RISERS * RISER, z0 + 2 * N_RISERS * RISER, L["fl"]["first"])
    assert abs(g["z"][2] + N_RISERS * RISER - g["z"][3]) < 1e-6, "Romano stair: riser count does not reach the 1st floor"
    f1 = sx1 - TREAD                                  # first riser one tread inside the mouth (ramp starts AT it)
    l1a = f1 - TREAD * (N_RISERS - 1)                 # east edge of landing 1
    f3 = g["top_x"] - TREAD * (N_RISERS - 1)          # first riser of flight 3 = east edge of landing 2
    g["x"] = dict(f1=f1, l1a=l1a, l1b=g["top_x"], f2=g["top_x"], l2=f3, f3=f3)
    assert f3 - sx0 >= (96 if spec.PROFILE != "real" else 80) and l1a - g["top_x"] >= 72, \
        "Romano stair: landings too short"
    return g


# ------------------------------------------------------------------------------------------
# Voids
# ------------------------------------------------------------------------------------------

def voids(S, L):
    g = _g(L)
    ceil = L["ceil"]
    V = S.voids
    cx0, cy0, cx1, cy1 = g["cor"]
    tcor = dict(floor=PAVER, ceil=SOFFIT, wall="br_cor_blue")
    V.append(Void(cx0, cy0, 0, cx1, cy1, ceil["ground"], "West corridor", "passage", tcor, level="ground"))
    # yard: two halves so the west wall (concrete) and the east wall (toilet render) get their own texture
    yx0, yy0, yx1, yy1 = g["yard"]
    ym = (yx0 + yx1) // 2
    ty = dict(floor="br_yardpav", ceil="br_yardroof")
    V.append(Void(yx0, yy0, 0, ym, yy1, g["yard_h"], "Service yard W", "yard", dict(ty, wall="br_yardwall"), level="ground"))
    V.append(Void(ym, yy0, 0, yx1, yy1, g["yard_h"], "Service yard", "yard", dict(ty, wall="br_wc_wall"), level="ground"))
    # door corridor -> yard (through the 16 u wall)
    dx0, dx1 = g["ydoor"]
    V.append(Void(dx0, yy1 - 4, 0, dx1, cy0 + 4, U(2.33), "Yard door", "opening",
                  dict(floor=PAVER, ceil="br_metal_blk", wall="br_metal_blk")))
    # toilets
    wx0, wx1 = g["wcx"]
    d0, d1, dh = g["wcdoor"]
    twc = dict(floor="br_terrazzo", ceil=SOFFIT, wall="br_wc_wall")
    for i, (ya, yb) in enumerate(g["wcy"]):
        V.append(Void(wx0, ya, 0, wx1, yb, g["wch"], "Toilet %d" % (i + 1), "wc", twc, level="ground"))
        V.append(Void(yx1 - 4, ya + d0, 0, wx0 + 4, ya + d1, dh, "Toilet door", "opening",
                      dict(floor="br_terrazzo", ceil="br_wc_blue", wall="br_wc_blue")))
    # Romano stair
    sx0, sy0, sx1, sy1 = g["st"]
    tst = dict(floor=STAIR_LAND, ceil=SOFFIT, wall=GG)
    V.append(Void(sx0, sy0, 0, sx1, sy1, ceil["ground"], "Romano stair", "stair", tst))
    V.append(Void(sx0, sy0, ceil["ground"], g["top_x"], sy1, ceil["first"], "Romano stairwell", "stair", tst))
    V.append(Void(g["top_x"], sy0, ceil["ground"], sx1 - 8, g["s_half"][1] - 8, ceil["first"], "Romano stair hall",
                  "stair", tst))
    S.stairs.append((g["st"], "ground", "Romano stair UP"))
    S.stairs.append(((sx0, sy0, g["top_x"], sy1), "first", "Romano stair"))
    S.labels.append(((yx0 + yx1) // 2, (yy0 + yy1) // 2, "ground", "Service yard"))
    S.labels.append(((wx0 + wx1) // 2, g["wcy"][1][0] + 30, "ground", "WC"))


# ------------------------------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------------------------------

_QUAD = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (3, 2, 6, 7), (0, 3, 7, 4), (1, 2, 6, 5)]


def sloped_card(y, a0, zb0, a1, zb1, h, tex, t=2):
    """Two-sided alpha panel in the plane y..y+t whose bottom edge runs from (a0, zb0) to (a1, zb1) (x, z) and
    whose top edge is h above: the balustrade of a flight. Both big faces carry `tex` with sheared axes (V fitted
    to h, texture rows parallel to the slope); the other faces are NULL."""
    front = [(a0, y, zb0 + h), (a1, y, zb1 + h), (a1, y, zb1), (a0, y, zb0)]
    back = [(x, y + t, z) for (x, _y, z) in front]
    b = polyhedron(front + back, _QUAD, "NULL", "card")
    m = (zb1 - zb0) / float(a1 - a0)
    su, _sv = textures.scale(tex)
    H = textures.size(tex)[1]
    sv = h / float(H)
    ov = -(m * a0 - (zb0 + h)) / sv
    for f in b.faces:
        if abs(f.normal()[1]) > 0.9:
            f.tex = tex
            f.axes = ((1.0, 0.0, 0.0), (m, 0.0, -1.0), su, sv, 0.0, ov % H)
    return b


def sloped_bar(y0, y1, a0, z0, a1, z1, h, tex, kind="rail"):
    """Sloped bar (handrail): bottom edge (a0, z0) -> (a1, z1), h high, between y0 and y1."""
    v = [(a0, y0, z0 + h), (a1, y0, z1 + h), (a1, y0, z1), (a0, y0, z0),
         (a0, y1, z0 + h), (a1, y1, z1 + h), (a1, y1, z1), (a0, y1, z0)]
    return polyhedron(v, _QUAD, tex, kind)


def _flight(S, x_first, sgn, y0, y1, z_from, tex=None):
    """Steps of one flight: riser k (1..N) at x_first + sgn * TREAD * (k - 1); the last riser steps onto the
    landing beyond. Steps are solid down to z 0 (no hollows: see stair()). Returns the x of the last riser."""
    up = "+x" if sgn > 0 else "-x"
    for k in range(1, N_RISERS):
        xa = x_first + sgn * TREAD * (k - 1)
        S.detail.append(box(xa, y0, 0, xa + sgn * TREAD, y1, z_from + RISER * k, tex or stair_fn(up), "stair"))
    return x_first + sgn * TREAD * (N_RISERS - 1)


def _prop(S, x0, y0, z0, x1, y1, z1, tex, chop=False):
    (S.detail_chop if chop else S.detail).append(box(x0, y0, z0, x1, y1, z1, tex, "prop"))


def _light(S, x, y, z, rgb, i):
    S.lights.append((x, y, z, (rgb[0], rgb[1], rgb[2], i)))


# ------------------------------------------------------------------------------------------
# Romano stair
# ------------------------------------------------------------------------------------------

def stair(S, L):
    g = _g(L)
    sx0, sy0, sx1, sy1 = g["st"]
    s0, s1 = g["s_half"]
    n0, n1 = g["n_half"]
    z0, z1, z2, z3 = g["z"]
    X = g["x"]
    top = g["top_x"]
    ceil1 = L["ceil"]["first"]
    D = S.detail
    # apron at arcade level inside the mouth, flight 1 (full width, heading west), landing 1
    D.append(box(X["f1"], sy0, 0, sx1, sy1, z0, tsel(STAIR_LAND, STAIR_LAND), "stair"))
    _flight(S, X["f1"], -1, sy0, sy1, z0)
    D.append(box(X["l1b"], sy0, 0, X["l1a"], sy1, z1, stair_fn("-x", STAIR_LAND), "stair"))
    # flight 2 on the south half, landing 2 at the west wall (full width)
    _flight(S, X["f2"], -1, s0, s1, z1)
    D.append(box(sx0, sy0, 0, X["l2"], sy1, z2, stair_fn("-x", STAIR_LAND), "stair"))

    # flight 3 on the north half, heading east; solid underneath like the other flights. In reality the stair
    # well is open here (site 070 / 071: railing behind the bench, dark well, blue-grey stringer of the upper
    # flight) -> the two faces of the mass under flight 3 that face landing 1 (east) and flight 2 (south) are
    # painted near-black with a blue-grey stringer band, behind solid railing cards. (An open nook under thin
    # steps was tried: the bots' nav analysis found "ground" in the hollows between the steps and the soffit
    # and the nav mesh broke in the middle of the flight.)
    def f3tex(c, n, _base=stair_fn("+x")):
        return "br_metal_blk" if (n[0] > 0.7 or n[1] < -0.7) else _base(c, n)
    _flight(S, X["f3"], 1, n0, n1, z2, tex=f3tex)
    S.noclip.append(plate("+x", top, n0, n1, z3 - RISER - 30, z3 - RISER, "br_cor_blue|k2", side="NULL"))
    S.noclip.append(sloped_plate(0, n0, -1, X["f3"], z2, top, z3 - RISER, 28, "br_cor_blue"))
    S.noclip.append(plate("-x", top, n0 + 2, n1, z3 - RISER, z3, "br_stair_riser|tl", side="NULL"))   # top riser
    # CLIP ramps through the nosings (smooth movement, as in geom.straight_flight)
    S.world.append(ramp(X["l1a"], sy0, sx1, sy1, z0, z1, "-x"))
    S.world.append(ramp(X["l2"], s0, X["f2"] + TREAD, s1 - 4, z1, z2, "-x"))
    S.world.append(ramp(X["f3"] - TREAD, n0 + 2, top, n1, z2, z3, "+x"))
    # balustrade on the south edge of flight 3 (steel bars + timber top rail), solid alpha func_wall; a short
    # level piece behind the bench (non-structural look of the well railing)
    bal = [sloped_card(n0, X["f3"], z2, top, z3 - RISER, 60, "{br_balust"),
           sloped_bar(n0 - 2, n0 + 4, X["f3"], z2 + 60, top, z3 - RISER + 60, 3, "br_wood_dark"),
           box(X["f3"] - 4, n0 - 3, z2, X["f3"], n0 + 4, z2 + 48, "br_metal_blk", "rail"),
           # flight 2's balustrade towards the well (site 072 / 073), 2 u south of the one above
           sloped_card(n0 - 3, X["f2"], z1, X["l2"], z2 - RISER, 60, "{br_balust"),
           sloped_bar(n0 - 4, n0, X["f2"], z1 + 60, X["l2"], z2 - RISER + 60, 3, "br_wood_dark"),
           # level railing between landing 1 (bench) and the (painted) well
           card("+x", top + 2, n0, n1, z1, z1 + 44, "{br_balust|fv", t=2),
           box(top + 1, n0, z1 + 44, top + 5, n1, z1 + 47, "br_wood_dark", "rail")]
    S.balust.append(bal)
    # ---- marble dado following the flights (1 u decal plates, as building.stair_dado), grey-green above
    H = STAIR_DADO_H
    hp = H + 18
    P = S.noclip

    def level(face, wall, a0, a1, z):
        P.append(plate(face, wall, a0, a1, z, z + H, DADO + "|fv", side="NULL"))

    def slope(wall, side, a0, za, a1, zb):
        P.append(sloped_plate(0, wall, side, a0, za + H, a1, zb + H, hp, DADO))

    for wall, side, face in ((sy0, 1, "+y"), (sy1, -1, "-y")):
        slope(wall, side, sx1, z0, X["l1a"], z1)                    # flight 1 (both side walls)
    level("+y", sy0, X["l1a"], X["f2"] + TREAD, z1)                  # landing 1, south wall
    level("-y", sy1, X["l1a"], top, z1)                              # landing 1, north wall
    slope(sy0, 1, X["f2"] + TREAD, z1, X["l2"], z2)                  # flight 2, south wall
    level("+y", sy0, X["l2"], sx0, z2)                               # landing 2: south, west, north walls
    level("+x", sx0, sy0, sy1, z2)
    level("-y", sy1, sx0, X["f3"] - TREAD, z2)
    slope(sy1, -1, X["f3"] - TREAD, z2, top, z3)                     # flight 3, north wall
    # black wall rails (site 072-074)
    P.append(sloped_plate(0, sy0, 1, X["f1"], z0 + RISER + 44, X["l1a"], z1 + 44, 3, "br_metal_blk", t=3))
    P.append(sloped_plate(0, sy0, 1, X["f2"], z1 + RISER + 44, X["l2"], z2 + 44, 3, "br_metal_blk", t=3))
    P.append(sloped_plate(0, sy1, -1, X["f3"], z2 + RISER + 44, top, z3 + 44, 3, "br_metal_blk", t=3))
    # ---- dressing: pasted gig posters on the SOUTH wall over flight 1 / landing 1 (site 070 / 072: the wall on
    # the left when climbing west), the Romano sign + white cabinet on the west wall facing flight 2 (073), the
    # glazed wall of Romano beside the last flight (075 / 076; painted backdrop), bench on landing 1 (071)
    P.append(plate("+y", sy0, top + 4, top + 132, z1 + H + 8, z1 + H + 72, "br_stairpost|fit", side="NULL"))
    ym = (s0 + s1) // 2
    P.append(plate("+x", sx0, ym - 30, ym + 30, z2 + H + 6, z2 + H + 66, "br_rom_sign|fit", side="br_metal_blk", t=2))
    P.append(plate("+x", sx0, ym - 29, ym + 29, z2 + H + 76, z2 + H + 124, "br_rom_cab|fit", side="br_parapet", t=3))
    P.append(plate("-y", sy1, sx0 + 8, top - 20, z3 + 64, z3 + 136, "br_rom_win|fit", side="br_metal_blk", t=2))
    bx0, bx1 = top + 6, top + 26
    wood = tsel("br_wood_light", "br_wood_light")
    D.append(box(bx0, n0 + 22, z1 + 18, bx1, n1 - 6, z1 + 21, wood, "wall"))                 # seat
    D.append(box(bx0 - 2, n0 + 22, z1 + 24, bx0 + 1, n1 - 6, z1 + 40, wood, "wall"))          # back
    for yy in (n0 + 24, n1 - 10):
        D.append(box(bx0, yy, z1, bx1, yy + 2, z1 + 18, "br_metal_blk", "wall"))
    # ---- lights (cool white): under the terrace slab over flight 1 / landing 1, in the tall south hall, in
    # the stairwell over landing 2 and over flight 3
    zc = L["ceil"]["ground"] - 20
    _light(S, (X["l1a"] + sx1) // 2, (n0 + n1) // 2 + 8, zc, STAIR_RGB, 150)
    _light(S, (top + sx1) // 2, (s0 + s1) // 2, ceil1 - 24, STAIR_RGB, 190)
    _light(S, (sx0 + X["l2"]) // 2, (s0 + s1) // 2, ceil1 - 24, STAIR_RGB, 190)
    _light(S, (sx0 + top) // 2, (n0 + n1) // 2 + 8, ceil1 - 24, STAIR_RGB, 170)


# ------------------------------------------------------------------------------------------
# West corridor + mural
# ------------------------------------------------------------------------------------------

def corridor(S, L):
    import details
    g = _g(L)
    cx0, cy0, cx1, cy1 = g["cor"]
    zc = L["ceil"]["ground"]
    P = S.noclip
    # the mural covers the whole west end wall from 0.5 m up (site 023); 3 bench tiers in front of it (022 / 023:
    # black cushions on a pale steel frame over a timber pallet bench)
    P.append(plate("+x", cx0, cy0, cy1, 24, 168, "br_mural|fit", side="NULL"))
    for i, (h, top, side) in enumerate(((62, "br_cushion", "br_paint_green"), (42, "br_cushion", "br_paint_green"),
                                        (22, "br_wood_dark", "br_wood_dark"))):
        _prop(S, cx0 + 16 * i, cy0 + 10, h - 5, cx0 + 16 * (i + 1), cy1 - 10, h, tsel(top, top))
        _prop(S, cx0 + 16 * i, cy0 + 12, 0, cx0 + 16 * (i + 1) - 2, cy1 - 12, h - 5, tsel(side, side))
    # door to the yard: black steel frame + the poster-covered leaf folded back against the south wall (024)
    dx0, dx1 = g["ydoor"]
    P.append(plate("+y", cy0, dx1 + 4, dx1 + 4 + 76, 2, 106, "br_blkdoor|fit", side="br_metal_blk", t=2))
    P.append(plate("+y", cy0, dx0 - 4, dx1 + 4, U(2.33), U(2.33) + 6, "br_metal_blk", t=2))
    # south wall towards the mouth (019 / 020): sticker-covered cabinets, a sticker door, a white fridge, a green
    # dumpster just inside the mouth (017 / 018)
    sx0 = g["st"][0]
    P.append(plate("+y", cy0, sx0 + 24, sx0 + 68, 10, 96, "br_cor_cab|fit", side="br_metal_blk", t=3))
    P.append(plate("+y", cy0, sx0 + 104, sx0 + 144, 0, 100, "br_wcdoor|fit", side="br_metal_blk", t=1))
    _prop(S, sx0 + 176, cy0, 0, sx0 + 204, cy0 + 28, 84, tsel("br_fridge", "br_fridge|fit"), chop=True)
    _prop(S, cx1 - 84, cy0, 0, cx1 - 24, cy0 + 40, 62, tsel("br_dumpster_t", "br_dumpster|fit"))
    # north wall: glazed shopfronts in white aluminium frames (018-020) between the mural and the Jazz Kissa door
    kx0 = PX(12.6)                                      # Jazz Kissa south door (spec.ROOMS): X 12.6-15.0
    for xa, xb, tex in ((cx0 + 72, cx0 + 196, "br_sf_store|fit"), (cx0 + 204, kx0 - 12, "br_shopglass|fit")):
        P.append(plate("-y", cy1, xa, xb, 4, 124, tex, side="br_parapet", t=2))
        P.append(plate("-y", cy1, xa, xb, 124, 148, "br_mesh", side="br_parapet", t=2))
    # blue beams under the ceiling + globe chandeliers (019-021: warm light)
    k = S.room_deco.setdefault("West corridor", [])
    for x in (cx0 + 150, cx0 + 340):
        P.append(box(x - 8, cy0, zc - 14, x + 8, cy1, zc, "br_cor_blue", "decal"))
    for x in (cx0 + 96, cx0 + 250, cx0 + 420):
        k += details.lpair(x, (cy0 + cy1) // 2, 30, zc - 38, zc - 4, "{br_globes|fit")
    _light(S, cx0 + 60, (cy0 + cy1) // 2, zc - 40, (255, 205, 150), 110)      # on the mural


# ------------------------------------------------------------------------------------------
# Service yard + toilets
# ------------------------------------------------------------------------------------------

def yard(S, L):
    g = _g(L)
    yx0, yy0, yx1, yy1 = g["yard"]
    zr = g["yard_h"]
    gy = g["gate"]
    P = S.noclip
    # west wall (025-027): blue spray tag high up, row of pink posters, black bin
    ym = (g["wcy"][1][0] + g["wcy"][1][1]) // 2
    P.append(plate("+x", yx0, ym - 72, ym + 72, zr - 50, zr - 2, "br_yardgraf|fit", side="NULL"))
    P.append(plate("+x", yx0, ym - 40, ym + 56, 56, 94, "br_pinkpost|fit", side="NULL"))
    _prop(S, yx0, ym + 70, 0, yx0 + 26, ym + 98, 44, "br_metal_blk")
    # closed grille gate (two leaves, solid alpha func_wall) + black lintel; behind it the light well with the
    # dumpsters as a lit backdrop (027)
    xm = (yx0 + yx1) // 2
    S.balust.append([box(xa, gy, 0, xb, gy + 3, zr - 6, tsel("NULL", "NULL", py="{br_yardgate|fit", ny="{br_yardgate|fit"),
                         "gate") for xa, xb in ((yx0, xm), (xm, yx1))])
    P.append(box(yx0, gy - 2, zr - 6, yx1, gy + 5, zr, "br_metal_blk", "decal"))
    P.append(plate("+y", yy0, yx0 + 16, yx1 - 16, 0, zr - 10, "br_yard_far|fit", side="NULL"))
    _light(S, xm, (yy0 + gy) // 2 + 6, zr - 28, (255, 250, 238), 170)
    # daylight through the roof sheets: the texlight (build_map.TEXLIGHTS br_yardroof) + three fill lights
    for yy in (gy + 70, (gy + yy1) // 2, yy1 - 70):
        _light(S, xm, yy, zr - 30, (255, 250, 238), 120)
    # east wall: per cubicle a blue door frame, the blue leaf standing open (non-solid card), and on the wall
    # north of the door a steel trough sink under a white louvre vent (028-031)
    wx0, wx1 = g["wcx"]
    d0, d1, dh = g["wcdoor"]
    for (ya, yb) in g["wcy"]:
        a, b = ya + d0, ya + d1
        for (q0, q1) in ((a - 4, a), (b, b + 4)):
            P.append(box(yx1 - 3, q0, 0, yx1, q1, dh + 4, "br_wc_blue", "decal"))
        P.append(box(yx1 - 3, a - 4, dh, yx1, b + 4, dh + 4, "br_wc_blue", "decal"))
        P.append(card("+y", b + 1, yx1 - 3 - (b - a), yx1 - 3, 2, dh - 2, "br_wc_bdoor|fit", t=2))
        s0, s1 = yb + 8, yb + 50                       # wall strip north of the cubicle
        _prop(S, yx1 - 20, s0, 30, yx1, s1, 42, tsel("br_steel", "br_steel"))
        for q in (s0 + 1, s1 - 3):
            _prop(S, yx1 - 18, q, 0, yx1 - 16, q + 2, 30, "br_steel")
        P.append(plate("-x", yx1, s0 - 4, s1 + 4, 60, 94, "br_wc_louvre|fit", side="br_parapet", t=2))
        # inside: toilet bowl + cistern on the back wall, warm lamp
        cy = (ya + yb) // 2
        _prop(S, wx1 - 26, cy - 9, 0, wx1 - 4, cy + 9, 19, "br_ceramic")
        _prop(S, wx1 - 9, cy - 11, 19, wx1, cy + 11, 40, "br_ceramic", chop=True)
        _light(S, (wx0 + wx1) // 2 - 6, cy, g["wch"] - 18, WC_RGB, 100)


def build(S, L):
    stair(S, L)
    corridor(S, L)
    yard(S, L)
