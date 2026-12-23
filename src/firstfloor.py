"""First floor + interiors pass (v1.10): the 1F galleries, the Romano terrace, the Romano room and the SE stair
entrance matched to the site photos of 2026-11-26 (numbers = photo numbers).

  terrace      Romano terrace = north gallery (site 077-087): north wall in the real order (rule plaques, black
               service hatch, beer-tap station, steel cabinet + glass shelves, barred windows behind the fern wall,
               red hose cabinet), ceiling fans, wall fans, round table at the east end
  fence        timber-slat planter fence on the W / N / E edges of the gallery void (083 / 079 / 084 / 088)
  galleries    W / E galleries: ceiling fans, ferns on the west wall (084); S walkway: the glazed gallery unit
               with the exhibition vinyl + YBOX letters (119-123)
  romano       Romano room (153-159): frieze beam, WC-sign stub wall, bar, hi-fi end at the WEST wall, sofa, WC
               door + barred store, glass-block strips, partition on the east wall, ceiling lantern
  se_entrance  SE stair entrance off the gate passage (105-111): red steel prop, marble plinth, poster, lift door,
               white stairlift rails
The sage / marble walls, the grille shopfronts, the floor textures and the column diameter are in building.py /
spec.py. Same r_speeds rules as fixtures.py (docs/cs-map.md): solid props -> kind "prop" (per-area func_wall),
thin decor -> S.noclip, alpha cards -> S.room_deco groups (func_illusionary).
"""
import math
import spec
from geom import U, PX, PY, PXr, PYr, rect_u, box, plate, card, tsel, prism_brush, clean_poly
from details import (vcard, table, chairs_around, pendant, stool, shelf, counter, speaker, room_rect, face_tex)
from fixtures import deco, pbox
import nwcorner


def ceiling_fan(S, k, x, y, zc):
    """Ceiling fan: horizontal alpha card 6 u under the ceiling, drawn from below only (no rod: 4 more faces per
    fan, and the fans are in the PVS of most courtyard views). x, y in metres."""
    xu, yu = PXr(x), PYr(y)
    k.append(box(xu - 31, yu - 31, zc - 8, xu + 31, yu + 31, zc - 6, tsel("NULL", "NULL", "{br_ceilfan|fit"), "card"))


# ------------------------------------------------------------------------------------------
# Romano terrace (north gallery)
# ------------------------------------------------------------------------------------------

def terrace(S, L):
    z, zc = L["fl"]["first"], L["ceil"]["first"]
    yN = PY(spec.COURT_Y[1])
    nw = spec.N_WALKWAY

    def P(xa, xb, z0, z1, tex, t=1, side="NULL"):
        S.noclip.append(plate("-y", yN, PXr(xa), PXr(xb), z0, z1, tex, side=side, t=t))

    # between the two Romano doors: the three black rule plaques over a timber ledge (160)
    P(15.2, 16.15, z + 60, z + 103, "br_rom_rules|fit", 1)
    S.noclip.append(box(PXr(15.15), yN - 8, z + 50, PXr(16.2), yN, z + 53, "br_wood_dark", "decal"))
    # east of door B, in the real order (077 / 080 / 081): black service hatch over a timber sill, the beer-tap
    # station on its marble pier, a steel drawer cabinet under glass shelves
    P(19.3, 20.3, z + 58, z + 122, "br_shut_blk|fv", 2)
    S.noclip.append(box(PXr(19.25), yN - 10, z + 54, PXr(20.35), yN, z + 58, "br_wood_dark", "decal"))
    P(20.4, 21.7, z, z + U(2.9), "br_tapstn|fit", 2)
    pbox(S, 21.95, 55.3, 23.45, 55.83, z, z + 44, tsel("br_counter_top", "br_steel"))          # SOLID
    P(22.0, 23.4, z + 50, z + 112, "br_backbar|fv", 2)
    # the plant wall (081 / 082 / 085): black-barred windows behind hanging ferns and pothos
    for xa in (24.0, 26.05, 28.1, 30.15):
        P(xa, xa + 1.6, z + 40, z + 120, "br_win_bars|fva", 2)
    k = deco(S, "Terrace plants")
    for i, xa in enumerate((23.7, 25.75, 27.8, 29.85)):
        k.append(card("+y", yN - 5, PXr(xa), PXr(xa + 2.0), zc - 128, zc - 2,
                      "{br_fernwall|fit" + ("|mir" if i % 2 else "")))
    # red fire-hose cabinet full of stickers at the end of the plant wall (085)
    xr = PXr(32.3)
    S.noclip.append(box(xr, yN - 10, z + 36, xr + 20, yN, z + 130,
                        tsel("br_redpaint", "br_redpaint", ny="br_redcab|fit"), "decal"))
    # east end (087): sage end wall with a wall fan, exit lightbox towards the NE stair, round timber table
    xE = PX(nw[2])
    kf = deco(S, "Terrace fans")
    ym = PYr(53.9)
    kf.append(vcard((xE - 6, ym - 16), (xE - 6, ym + 16), z + 92, z + 124, "{br_fan|fit"))
    S.noclip.append(plate("-x", xE, PYr(51.0), PYr(51.0) + 20, zc - 14, zc - 2, "br_exit|fit", side="NULL", t=2))
    table(S, 34.6, 54.25, z, w=1.2, d=1.2, top="br_wood_light")                                  # SOLID
    # ceiling fans along the terrace (077 / 082), wall fans on the north-row columns (082 / 085)
    for xa in (15.6, 19.6, 23.6, 27.6, 31.6):
        ceiling_fan(S, kf, xa, 53.2, zc)
    for (cx, cy) in spec.COLUMNS_N:
        xu, yu = PXr(cx), PYr(cy) + 12
        kf.append(vcard((xu - 16, yu), (xu + 16, yu), z + 90, z + 122, "{br_fan|fit"))


# ------------------------------------------------------------------------------------------
# Timber-slat planter fence on the void edge
# ------------------------------------------------------------------------------------------

def _band(loop_a, loop_b, i, z0, z1, tex, kind):
    n = len(loop_a)
    j = (i + 1) % n
    poly = clean_poly([loop_a[i], loop_a[j], loop_b[j], loop_b[i]])
    if not poly:
        return None
    ex, ey = loop_a[j][0] - loop_a[i][0], loop_a[j][1] - loop_a[i][1]
    el = math.hypot(ex, ey)

    def fn(c, nn, ex=ex / el, ey=ey / el):
        return tex if abs(nn[2]) < 0.1 and abs(nn[0] * ex + nn[1] * ey) < 0.3 else "NULL"
    return prism_brush(poly, z0, z1, fn, kind)


def fence(S, L):
    """Site 083 / 079 / 084 / 088: from the galleries the void edge is a dark timber-slat planter fence ~1.1 m
    high with ferns on top, not a white steel railing. A 2 u two-sided plate on top of the concrete upstand, right
    behind the (solid, alpha) railing panels, along the west side, the north arc and the east side; the south arc
    (S walkway, site 121) keeps the bar railing. Not solid: the railing in front of it is the blocker."""
    import building
    z = L["fl"]["first"]
    t = U(spec.GALLERY_RAIL_T)
    up = U(spec.GALLERY_UPSTAND_H)
    south, north = building.arc_points("S"), building.arc_points("N")
    loop = south + list(reversed(north))          # CCW; edges 0-5 S arc, 6 E side, 7-12 N arc, 13 W side
    a, b = building.offset_loop(loop, t - 2), building.offset_loop(loop, t)
    for i in range(6, len(loop)):
        br = _band(a, b, i, z + up, z + 53, "br_slatfence|fv|k1.25", "decal")
        if br:
            S.noclip.append(br)
    # ferns growing out of the fence along the terrace edge (083): one alpha card per arc segment
    a, b = building.offset_loop(loop, t + 2), building.offset_loop(loop, t + 4)
    for i in range(7, 13):
        br = _band(a, b, i, z + 44, z + 92, "{br_plants2|fv", "card")
        if br:
            S.plants.append(br)


# ------------------------------------------------------------------------------------------
# Side galleries + south walkway
# ------------------------------------------------------------------------------------------

def galleries(S, L):
    z, zc = L["fl"]["first"], L["ceil"]["first"]
    gx0 = PX(spec.GALLERY_1F_X[0])
    # ceiling fans, one every second bay (084 / 088)
    for name, xc in (("W gallery fans", 17.42), ("E gallery fans", 28.67)):
        for yy in (21.15, 29.1, 36.9, 44.8):
            ceiling_fan(S, deco(S, name, yy), xc, yy, zc)
    # the NE stair's west wall beside its 1F door continues the row of grilled fronts (088: marble piers + grilles
    # all along the east gallery; the map's stair core has a blank wall there)
    ne = next(c for c in spec.STAIR_CORES if c["name"] == "NE stair")
    gx1 = PX(spec.GALLERY_1F_X[1])
    for ya, yb in ((PY(ne["rect"][1]) + 14, PY(ne["rect"][1]) + 104), (PY(ne["rect"][1]) - 104, PY(ne["rect"][1]) - 14)):
        S.noclip.append(plate("-x", gx1, ya, yb, z, z + 112, "br_grille|fit", side="NULL", t=1))
    # hanging ferns on the west gallery wall near the terrace (084)
    k = deco(S, "W gallery plants")
    for i, ya in enumerate((39.6, 43.5, 47.4)):
        k.append(card("+x", gx0 + 4, PYr(ya), PYr(ya + 1.9), zc - 128, zc - 2,
                      "{br_fernwall|fit" + ("|mir" if i % 2 else "")))
    # south walkway (119-123): the glazed gallery unit on the street side with the exhibition vinyl; black YBOX
    # letters on the white wall stubs beside the stair doors
    sw = spec.S_WALKWAY
    x0, yS, x1, _y1 = rect_u(sw)
    xm = (x0 + x1) // 2
    S.noclip.append(plate("+y", yS, xm - 34, xm + 34, z, z + 125, "br_ybox_vinyl|fit", side="NULL", t=1))
    for xa, xb in ((x0 + 8, xm - 38), (xm + 38, x1 - 8)):
        S.noclip.append(plate("+y", yS, xa, xb, z, z + 125, "br_ybox_glass|fv", side="NULL", t=1))
    for xx in (x0 + 4, xm - 38, xm + 34, x1 - 8):
        S.noclip.append(box(xx, yS, z, xx + 4, yS + 3, z + 129, "br_g_white", "decal"))
    S.noclip.append(box(x0 + 8, yS, z + 125, x1 - 8, yS + 3, z + 129, "br_g_white", "decal"))
    for c in spec.STAIR_CORES[:2]:
        r = rect_u(c["rect"])
        ya, yb = r[1] + 30, r[1] + 102            # the stub south of the 1F stair door (upper door = north half)
        if c["near"] == "E":
            S.noclip.append(plate("+x", x0, ya, yb, z + 88, z + 119, "br_ybox_sign|fit", side="NULL", t=1))
        else:
            S.noclip.append(plate("-x", x1, ya, yb, z + 88, z + 119, "br_ybox_sign|fit", side="NULL", t=1))


# ------------------------------------------------------------------------------------------
# Romano room
# ------------------------------------------------------------------------------------------

def romano(S, L):
    """Site 153-159, taken from just inside the door at the room's SE corner (= door B here) panning from west
    to north-north-east. West half behind a beam with the black 'Romano' arrow frieze: the bar on the north side
    (white tiled front, back-bar), the hi-fi wall at the far west end. East half: tables, a sofa under glass-block
    strip windows, the brown WC door and the barred store in the NE corner, a timber-framed partition as the east
    wall, a square timber ceiling lantern; on the south side a cream column, a mesh screen over green wainscot and
    the WC sign on a stub wall under the beam."""
    g1, zc = L["fl"]["first"], L["ceil"]["first"]
    k = S.room_deco.setdefault("Romano", [])
    x0, y0, x1, y1 = room_rect("Romano")
    X0, Y0, X1, Y1 = rect_u((x0, y0, x1, y1))
    cream = "br_parapet"
    # --- beam + frieze across the room (155): not solid (underside 2.25 m above the floor)
    bx0, bx1 = PXr(12.37), PXr(12.7)
    S.noclip.append(box(bx0, Y0, g1 + 108, bx1, Y1, zc, cream, "decal"))
    ym = (Y0 + Y1) // 2
    for face, xw in (("+x", bx1), ("-x", bx0)):
        S.noclip.append(plate(face, xw, ym - 66, ym + 66, zc - 24, zc, "br_rom_frieze|fit" if face == "+x" else "br_metal_blk",
                              side="NULL", t=1))
        for ya, yb in ((Y0, ym - 66), (ym + 66, Y1)):
            S.noclip.append(plate(face, xw, ya, yb, zc - 24, zc, "br_metal_blk", side="NULL", t=1))
    # --- stub wall under the beam's south end with the WC sign (153 / 154), SOLID
    sy1 = Y0 + 48
    S.detail.append(box(bx0, Y0, g1, bx1, sy1, g1 + 108, cream, "prop"))
    S.noclip.append(plate("+x", bx1, Y0 + 9, Y0 + 38, g1 + 58, g1 + 94, "br_rom_wcsign|fit", side="NULL", t=1))
    S.noclip.append(plate("+x", bx1, Y0, sy1, g1, g1 + 46, "br_rom_wains|fv", side="NULL", t=1))
    # --- south wall between the two doors: mesh screen over green wainscot, cream column by door B (153), SOLID column
    da, db = PX(x0 + 9.9), PX(x0 + 11.4)            # east jamb of door A, west jamb of door B
    S.noclip.append(plate("+y", Y0, da + 4, db - 24, g1, g1 + 46, "br_rom_wains|fv", side="NULL", t=1))
    S.noclip.append(plate("+y", Y0, da + 4, db - 24, g1 + 46, g1 + 110, "br_mesh", side="NULL", t=1))
    S.detail.append(box(db - 22, Y0, g1, db - 2, Y0 + 20, zc, cream, "prop"))
    # --- north wall, east part (156-158), from the NE corner westwards: barred store, WC door, sofa under two
    #     glass-block strips with a film poster between them, the AC unit, the service cabinet under glass shelves
    def N(xa, xb, z0, z1, tex, t=1, side="NULL"):
        S.noclip.append(plate("-y", Y1, xa, xb, z0, z1, tex, side=side, t=t))
    N(X1 - 43, X1 - 2, g1, g1 + 103, "br_rom_store|fit")
    N(X1 - 91, X1 - 45, g1, g1 + 103, "br_rom_wcdoor|fit")
    N(X1 - 330, X1 - 93, g1, g1 + 46, "br_rom_wains|fv")
    N(X1 - 170, X1 - 110, g1 + 84, g1 + 106, "br_rom_gblock|fit")
    N(X1 - 310, X1 - 250, g1 + 84, g1 + 106, "br_rom_gblock|fit")
    N(X1 - 225, X1 - 195, g1 + 66, g1 + 106, "br_poster_ar|fit")
    S.noclip.append(box(X1 - 160, Y1 - 9, g1 + 118, X1 - 110, Y1, g1 + 132,
                        tsel("br_g_white", "br_g_white", ny="br_rom_ac|fit"), "decal"))
    sx0, sx1 = X1 - 220, X1 - 104                   # sofa (157 / 158), SOLID, 2.4 m
    S.detail.append(box(sx0, Y1 - 40, g1, sx1, Y1, g1 + 20, "br_rom_sofa", "prop"))
    S.detail.append(box(sx0, Y1 - 12, g1 + 20, sx1, Y1, g1 + 40, "br_rom_sofa", "prop"))
    for xa, xb in ((sx0, sx0 + 10), (sx1 - 10, sx1)):
        S.detail.append(box(xa, Y1 - 40, g1 + 20, xb, Y1 - 12, g1 + 30, "br_rom_sofa", "prop"))
    counter(S, (12.85, y1 - 0.5, 14.6, y1), g1, "-y", h=0.92, front="br_wood_light", top="br_wood_dark")   # SOLID
    N(PXr(12.9), PXr(14.5), g1 + 52, g1 + 110, "br_backbar|fv", t=2)
    # --- east wall: timber-framed partition (159)
    S.noclip.append(plate("-x", X1, Y0, Y1, g1, zc, "br_rom_part|fv", side="NULL", t=1))
    # --- square timber ceiling lantern over the east half (155 / 156): texlight
    lx, ly = PXr(15.6), PYr(59.3)
    S.noclip.append(box(lx - 33, ly - 33, zc - 12, lx + 33, ly + 33, zc,
                        tsel("NULL", "br_rom_lamp|fit", "br_rom_lamp|fit"), "decal"))
    # --- west half: bar on the north side (155): white tiled front, dark top, back-bar, stools, pendants
    r = (PXr(6.6), PYr(60.3), PXr(11.8), PYr(61.0))
    S.detail.append(box(r[0], r[1], g1, r[2], r[3], g1 + 53,
                        face_tex("-y", "br_tile_kit", "br_tile_kit", "br_counter_top"), "prop"))           # SOLID
    shelf(S, (6.4, y1 - 0.35, 12.0, y1), g1, 2.2, "-y", "br_backbar")
    for xx in (7.2, 8.2, 9.2, 10.2, 11.2):
        stool(k, xx, 59.8, g1)
    for xx in (7.6, 9.2, 10.8):
        pendant(k, xx, 60.65, zc, 0.5)
    # --- far west end (154 / 155): hi-fi wall, DJ desk in front of it, tall speakers (SOLID desk + speakers)
    shelf(S, (x0, 56.6, x0 + 0.4, 59.2), g1 + U(0.8), 1.55, "+x", "br_hifi")
    counter(S, (x0 + 1.2, 57.0, x0 + 1.9, 59.2), g1, "+x", h=1.05, front="br_djfront|fit")
    S.detail.append(box(PXr(x0 + 1.25), PYr(57.2), g1 + 50, PXr(x0 + 1.85), PYr(59.0), g1 + 51, "br_djtop|fit|rot", "prop"))
    speaker(S, (x0, 60.25, x0 + 0.55, 60.85), g1, 1.05, "+x", tex="br_speaker_t", stand=0.85)
    # --- tables + bentwood chairs (clear of both doors and of the bomb ring at (9.0, 57.9))
    for (tx, ty) in ((11.0, 57.5), (14.0, 59.7), (16.6, 60.7), (18.4, 58.9)):
        table(S, tx, ty, g1)
        chairs_around(k, tx, ty, g1, 2, 0.6, 0 if ty < 59 else 180)


# ------------------------------------------------------------------------------------------
# SE stair entrance off the gate passage
# ------------------------------------------------------------------------------------------

def se_entrance(S, L):
    """Site 105-111. The real entrance is a wide opening with three steps up to a landing; the map's is a door in
    the passage wall with the flight behind it (stair shape unchanged). Dressing: the red steel prop on a marble
    plinth at the north jamb, the green / red poster above, the lift door at the back of the nook under the upper
    flight (it faces the passage, left of the flight, as in 108 / 109), the white stairlift rails along the
    flight's outer wall with the folded platform at the foot. None of it is solid."""
    c = next(c for c in spec.STAIR_CORES if c["name"] == "SE stair")
    x0, y0, x1, y1 = rect_u(c["rect"])
    gx1 = PX(spec.GATE_PASSAGE[2])
    hp = U(spec.GATE_PASSAGE_H)
    mid = (y0 + y1) // 2
    dv = spec.STAIR_DIVIDER_U
    if spec.PROFILE == "real":       # real flights (geom.dogleg flight_w): the open well between them is wider
        dv = max(dv, (y1 - y0) - 2 * spec.STAIR_FLIGHT_W_U)
    jy = mid - dv // 2                                  # north jamb of the ground door
    S.noclip.append(box(gx1 - 11, jy + 3, 0, gx1 - 5, jy + 9, hp, "br_redpost|fv", "decal"))
    S.noclip.append(box(gx1 - 15, jy, 0, gx1, jy + 14, 28, tsel("br_stair_dado", "br_stair_dado|tl"), "decal"))
    S.noclip.append(plate("-x", gx1, jy + 22, jy + 41, 76, 107, "br_se_sign|fit", side="NULL", t=1))
    # flights (geom.dogleg numbers): entry zone, flight A on the south half up to the far landing
    n = max(2, math.ceil(L["fl"]["first"] / spec.STAIR_RISER_MAX_U))
    na = (n + 1) // 2
    z_land = round(na * L["fl"]["first"] / n)
    a_start = x0 + c.get("entry_u", spec.STAIR_ENTRY_U)
    land0 = a_start + (na - 1) * spec.STAIR_TREAD_U
    ym = (mid + dv // 2 + y1) // 2
    dh = 104
    if spec.PROFILE == "real":       # under flight B's sloped soffit (real profile): headroom at the landing face
        dh = min(dh, int(z_land - L["fl"]["first"] / float(n)) - 4)
    S.noclip.append(plate("-x", land0, ym - 20, ym + 20, 0, dh, "br_liftdoor|fit", side="NULL", t=1))
    k = deco(S, "SE stair lift")
    k.append(vcard((x0 + 56, y0 + 5), (a_start, y0 + 5), 12, 60, "{br_stairlift|fv"))
    k.append(nwcorner.sloped_card(y0 + 3, a_start, 12, land0, z_land + 12, 48, "{br_stairlift"))
    S.noclip.append(box(x0 + 8, y0, 6, x0 + 52, y0 + 5, 54, "br_g_white", "decal"))


def build(S, L):
    terrace(S, L)
    fence(S, L)
    galleries(S, L)
    romano(S, L)
    se_entrance(S, L)
