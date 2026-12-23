"""Detail pass (v1.3): festoon strings, trees, venue interiors.

Rules (r_speeds, docs/cs-map.md):
  * Everything here is NON-STRUCTURAL: solid props go to S.detail (func_detail, never splits vis leaves);
    wall-hugging props (shelves, counters, speakers, boxes) go to S.detail_chop (func_detail with
    zhlt_chopdown 1: they also remove the world wall/floor faces they cover -> no dark hidden lightmaps),
    thin non-solid decor to S.noclip (func_detail + zhlt_noclip), alpha cards ('{' textures) to brush
    entities with rendermode 4 (S.festoon / S.trees / S.room_deco[room] -> func_illusionary, noclip).
  * Alpha cards are 2 u thick: only the two big faces carry the texture, the rest is NULL (not drawn);
    the renderer back-face culls, so a card costs 1 epoly when seen.
  * Keep furniture low-poly: tables = top + pedestal, stools = seat + pole, chairs = 2 crossed alpha cards.
"""
import math
import spec
import textures
from geom import (U, PX, PY, PXr, PYr, rect_u, box, octagon, polyhedron, plate, prism_brush, segment_wall,
                  tsel)


# ------------------------------------------------------------------------------------------
# Generic alpha cards
# ------------------------------------------------------------------------------------------

def vcard(p, q, z0, z1, tex, t=2):
    """Vertical two-sided alpha card along p->q (integer units, plan), z0..z1; tex on both big faces
    (fitted with '|fit' if tex has no mode), all other faces NULL."""
    w = segment_wall(p, q, t, z0, z1, tex)
    if not w:
        return None
    dx, dy = q[0] - p[0], q[1] - p[1]
    l = math.hypot(dx, dy)
    d = (dx / l, dy / l)

    def fn(c, n):
        return tex if abs(n[2]) < 0.1 and abs(n[0] * d[0] + n[1] * d[1]) < 0.2 else "NULL"
    return prism_brush(w.poly, z0, z1, fn, "card")


def hcard(cx, cy, r, z, tex, t=2):
    """Horizontal alpha card (square 2r), texture on top and bottom."""
    return box(cx - r, cy - r, z, cx + r, cy + r, z + t,
               lambda c, n: tex if abs(n[2]) > 0.7 else "NULL", "card")


def _rot(cx, cy, a, u, v):
    """Local (u along yaw a, v to its left) -> integer world point."""
    c, s_ = math.cos(a), math.sin(a)
    return (int(round(cx + u * c - v * s_)), int(round(cy + u * s_ + v * c)))


def triangle(cx, cy, r, z0, z1, tex, yaw0=0.0, gap=4, t=2):
    """3 vertical cards forming a triangle around (cx, cy) (circumradius r) with small gaps at the corners:
    NO card plane crosses another card, so the bmodel BSP does not split them (a 3-card star through the
    centre is cut into ~12 pieces per side)."""
    out = []
    pts = [_rot(cx, cy, math.radians(yaw0 + 120 * k), r, 0) for k in range(3)]
    for k in range(3):
        p, q = pts[k], pts[(k + 1) % 3]
        l = math.hypot(q[0] - p[0], q[1] - p[1])
        e = (gap * (q[0] - p[0]) / l, gap * (q[1] - p[1]) / l)
        b = vcard((int(round(p[0] + e[0])), int(round(p[1] + e[1]))), (int(round(q[0] - e[0])), int(round(q[1] - e[1]))),
                  z0, z1, tex, t)
        if b:
            out.append(b)
    return out


def lpair(cx, cy, w, z0, z1, tex, yaw=0.0, t=2):
    """Two perpendicular cards as an 'L' with a gap at the corner (neither plane crosses the other card):
    a crossed look without bmodel BSP splits."""
    a = math.radians(yaw)
    h = w / 2.0
    A = vcard(_rot(cx, cy, a, -h, -h), _rot(cx, cy, a, h, -h), z0, z1, tex, t)
    B = vcard(_rot(cx, cy, a, -h - t - 2, h), _rot(cx, cy, a, -h - t - 2, -h + t + 2), z0, z1, tex, t)
    return [b for b in (A, B) if b]


def star(cx, cy, r, z0, z1, tex, yaw0=0.0, n=3, t=2):
    """n vertical cards through (cx, cy), radius r, evenly rotated from yaw0 (degrees)."""
    out = []
    for k in range(n):
        a = math.radians(yaw0 + 180.0 * k / n)
        dx, dy = r * math.cos(a), r * math.sin(a)
        b = vcard((int(round(cx - dx)), int(round(cy - dy))), (int(round(cx + dx)), int(round(cy + dy))),
                  z0, z1, tex, t)
        if b:
            out.append(b)
    return out


# ------------------------------------------------------------------------------------------
# Festoon strings (PHOTO 01-03, 31-33): sagging bulb strings criss-crossing the courtyard
# ------------------------------------------------------------------------------------------

FESTOON_TEX = "{br_festoon"
FESTOON_H = 24          # card height = one texture height (32 px at 0.75 u/px): cable on the top edge


def festoon_card(P, Q, h=FESTOON_H, t=2, tex=FESTOON_TEX):
    """Vertical alpha card hanging under the sloped segment P->Q (integer (x, y, z)). Texture axes are
    sheared so the texture's top row (cable) follows the slope: U = horizontal direction, V = (k*h, -1)."""
    dx, dy, dz = Q[0] - P[0], Q[1] - P[1], Q[2] - P[2]
    lh = math.hypot(dx, dy)
    if lh < 4:
        return None
    hx, hy = dx / lh, dy / lh
    o = (int(round(-hy * t)), int(round(hx * t)), 0)
    if o[0] == 0 and o[1] == 0:
        o = (0, 1, 0) if abs(hx) > abs(hy) else (1, 0, 0)
    front = [tuple(P), tuple(Q), (Q[0], Q[1], Q[2] - h), (P[0], P[1], P[2] - h)]
    back = [(v[0] + o[0], v[1] + o[1], v[2]) for v in front]
    verts = front + back
    faces = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (3, 2, 6, 7), (0, 3, 7, 4), (1, 2, 6, 5)]
    b = polyhedron(verts, faces, "NULL", "card", solid=False)
    k = dz / lh
    su, sv = textures.scale(tex)
    Uax = (hx, hy, 0.0)
    Vax = (k * hx, k * hy, -1.0)
    ov = -(Vax[0] * P[0] + Vax[1] * P[1] + Vax[2] * P[2]) / sv
    nperp = (-hy, hx)
    for f in b.faces:
        n = f.normal()
        if abs(n[0] * nperp[0] + n[1] * nperp[1]) > 0.9:
            f.tex = tex
            f.axes = (Uax, Vax, su, sv, 0.0, ov % 32)
    return b


def festoon_span(S, A, B, sag, nseg, nlights, light=None, group=0, tex=FESTOON_TEX):
    """String from A to B (units, (x, y, z)) sagging `sag` units at mid span, nseg straight segments
    (approximate catenary = parabola), nlights point lights hanging 16 u under it."""
    L_ = math.hypot(B[0] - A[0], B[1] - A[1]) or 1.0
    e = (3 * (B[0] - A[0]) / L_, 3 * (B[1] - A[1]) / L_)    # 3 u gap at the ends: cards of adjacent spans
    A = (int(round(A[0] + e[0])), int(round(A[1] + e[1])), A[2])   # must not touch (ambiguous leaf in the bmodel)
    B = (int(round(B[0] - e[0])), int(round(B[1] - e[1])), B[2])
    # make the plan offset divisible by nseg: the break points are then EXACT integer points on the line A-B,
    # so all segments of a span lie in one vertical plane (otherwise they split each other in the bmodel BSP)
    dx, dy = B[0] - A[0], B[1] - A[1]
    B = (A[0] + dx - dx % nseg, A[1] + dy - dy % nseg, B[2])
    pts = []
    for i in range(nseg + 1):
        t = i / nseg
        pts.append((A[0] + (B[0] - A[0]) * i // nseg, A[1] + (B[1] - A[1]) * i // nseg,
                    int(round(A[2] + (B[2] - A[2]) * t - 4 * sag * t * (1 - t)))))
    while len(S.festoon) <= group:
        S.festoon.append([])
    for p, q in zip(pts, pts[1:]):
        c = festoon_card(p, q, tex=tex)
        if c:
            S.festoon[group].append(c)
    for i in range(nlights):
        t = (i + 0.5) / nlights
        x = A[0] + (B[0] - A[0]) * t
        y = A[1] + (B[1] - A[1]) * t
        z = A[2] + (B[2] - A[2]) * t - 4 * sag * t * (1 - t) - 20
        S.lights.append((int(x), int(y), int(z), light or spec.LIGHT_STRING))


def festoons(S, L):
    """Courtyard festoon layout (photos_analysis §5):
      (a) one sagging string under each steel beam (+10 m);
      (b) two zig-zag strings criss-crossing the void diagonally between the upper facades (column lines)
          at ~+7.3 and ~+8.6 m, 4 m pitch, offset by one bay -> X pattern;
      (c) lengthwise swags along both gallery soffit edges, one per column bay (+7.0);
      (d) stacked strings in front of the street-wing face at the S end.
    Each group of mutually non-crossing strings is its own func_illusionary (S.festoon[group]): cards whose
    vertical planes cross split each other in a bmodel BSP. 0 = transverse (a)+(d), 1/2 = the two zig-zags,
    3 = the lengthwise swags (they hang 8 u from the facades, outside the other strings' x range)."""
    fs = spec.FESTOONS
    ux0, ux1 = PX(spec.UPPER_FACADE_X[0]) + 14, PX(spec.UPPER_FACADE_X[1]) - 14
    vx0, vx1 = PX(spec.GALLERY_VOID["x"][0]), PX(spec.GALLERY_VOID["x"][1])
    cb = spec.CROSS_BEAM
    # (a) under the beams
    zb = U(cb["z"]) - 6
    y = cb["y"][0]
    while y <= cb["y"][1] + 1e-6:
        yu = PY(y) + 6
        festoon_span(S, (ux0, yu, zb), (ux1, yu, zb), U(fs["beam_sag"]), 3, 2, group=0)
        y += cb["pitch"]
    # (b) zig-zags: alternate W/E attachment points every `pitch` along Y
    for grp, zz, start_w in ((1, fs["zig_z"][0], True), (2, fs["zig_z"][1], False)):
        z = U(zz)
        y, w = fs["zig_y"][0], start_w
        while y + fs["zig_pitch"] <= fs["zig_y"][1] + 1e-6:
            a = (ux0 if w else ux1, PY(y), z)
            b = (ux1 if w else ux0, PY(y + fs["zig_pitch"]), z)
            festoon_span(S, a, b, U(fs["zig_sag"]), 3, 2, group=grp)
            y += fs["zig_pitch"]
            w = not w
    # (c) lengthwise swags along both GALLERY (1F slab) edges, one per column bay, dense bulbs (v1.5, video
    #     t300/t309/t417: the bulb strings run just under the gallery fascia, ~+3.9 m, not under the 2F slab);
    #     plus one across the S end in front of the S walkway
    zs = L["ceil"]["ground"] - 4
    for cols, x in ((spec.COLUMNS_W, vx0 + 4), (spec.COLUMNS_E[:8], vx1 - 5)):
        ys = [PYr(c[1]) for c in cols]
        for i, (ya, yb) in enumerate(zip(ys, ys[1:])):
            festoon_span(S, (x, ya + 10, zs), (x, yb - 10, zs), U(0.25), 2, 1 if i % 2 == 0 else 0, group=3,
                         tex="{br_festoon2")
    festoon_span(S, (vx0 + 12, PY(spec.S_FACADE_Y) + 10, zs), (vx1 - 12, PY(spec.S_FACADE_Y) + 10, zs), U(0.3), 3, 2,
                 group=3, tex="{br_festoon2")
    # (d) S end: stacked strings across in front of the street-wing face
    yS = PY(spec.S_END_STRINGS["y"])
    for zz in spec.S_END_STRINGS["z"]:
        z = U(zz)
        xa, xb = (vx0, vx1) if z < L["fl"]["second"] else (ux0, ux1)
        festoon_span(S, (xa, yS, z), (xb, yS, z), U(fs["beam_sag"]), 3, 2, group=0)


# ------------------------------------------------------------------------------------------
# Trees (PHOTO 28/29: young broadleaf trees + cypress along the park facade)
# ------------------------------------------------------------------------------------------

def tree(S, x, y, kind, dia, trunk_h, seed):
    T = []                  # this tree's crown cards = one func_illusionary (culled per tree, not per park)
    S.trees.append(T)
    """Trunk (solid func_detail octagon + 2 branches for big trees) + crown of NON-crossing alpha cards
    (one bmodel per tree): a triangle of 3 crown billboards around the trunk + 2 smaller cluster cards
    parallel to two of its sides, just outside them (no BSP splits: ~5 faces drawn per tree)."""
    xu, yu = PX(x), PY(y)
    rnd = ((seed * 7919) % 97) / 97.0
    if kind == "cypress":
        h = U(dia * 4.0)
        S.detail.append(octagon(xu, yu, 12, 0, U(0.9), "br_bark|k2", "tree"))
        T += lpair(xu, yu, U(dia), U(0.4), U(0.4) + h, "{br_cypress|fit", yaw=rnd * 90)
        return
    d = 28 if dia >= 5.5 else 20
    th = U(trunk_h)
    ch = U(dia * 0.85)
    z0 = th - U(0.5)
    S.detail.append(octagon(xu, yu, d, 0, th + ch // 3, "br_bark|k2", "tree"))
    r = U(dia) // 2
    crown = "{br_crown|fit" if seed % 3 else "{br_crown2|fit"
    a0 = rnd * 60.0
    # triangle circumradius so that each side (= card width) is ~0.85 crown diameter
    T += triangle(xu, yu, int(r * 0.98), z0, z0 + ch, crown, yaw0=a0)
    for k, zf in ((0, 0.12), (1, 0.28)):
        # side k of the triangle runs between corners k and k+1; its outward normal is at a0 + 60 + 120 k
        an = math.radians(a0 + 60 + 120 * k)
        inr = r * 0.98 * 0.5                         # inradius of the triangle
        off = inr + 10                               # just outside the side
        cx, cy = xu + off * math.cos(an), yu + off * math.sin(an)
        hw = r * 0.45
        dx, dy = -math.sin(an) * hw, math.cos(an) * hw
        rr = int(r * 0.6)
        b = vcard((int(round(cx - dx)), int(round(cy - dy))), (int(round(cx + dx)), int(round(cy + dy))),
                  z0 + int(ch * zf), z0 + int(ch * zf) + rr, crown)
        if b:
            T.append(b)
    if dia >= 5.5:   # two branches forking from the trunk top into the crown
        for k in (0, 1):
            a = math.radians(a0 + 30 + 180 * k)
            ex, ey = xu + int(r * 0.45 * math.cos(a)), yu + int(r * 0.45 * math.sin(a))
            zt = th + ch // 2
            w = 5
            v = [(xu - w, yu - w, th - 8), (xu + w, yu - w, th - 8), (xu + w, yu + w, th - 8), (xu - w, yu + w, th - 8),
                 (ex - 3, ey - 3, zt), (ex + 3, ey - 3, zt), (ex + 3, ey + 3, zt), (ex - 3, ey + 3, zt)]
            S.detail.append(polyhedron(v, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
                                           (3, 0, 4, 7)], "br_bark|k2", "tree"))


def trees(S, L):
    for i, t in enumerate(spec.PARK["trees"]):
        x, y, kind, dia, th = t
        tree(S, x, y, kind, dia, th, i + 1)
    # (v1.5: the potted ficus by the arcade columns became black palm pots, src/fixtures.py)


# ------------------------------------------------------------------------------------------
# Interiors (PHOTO 40 Teder FM studio, 42-45 Romano, 46 Jazz Kissa, 39 Nuweiba, 17 Teder bar)
# ------------------------------------------------------------------------------------------

def _r(x0, y0, x1, y1):
    """metre rect -> raw integer unit rect (no grid snap: furniture)."""
    return (PXr(min(x0, x1)), PYr(min(y0, y1)), PXr(max(x0, x1)), PYr(max(y0, y1)))


def solid(S, r_m, z0, h_m, tex, kind="prop"):
    r = _r(*r_m)
    S.detail_chop.append(box(r[0], r[1], z0, r[2], r[3], z0 + U(h_m) if h_m > 0.3 else z0 + int(round(h_m * 48)),
                        tex, kind))


def face_tex(face, front, side, top=None):
    """tex_fn: `front` on the face pointing to `face` ('+x','-x','+y','-y'), `top` on top, `side` elsewhere."""
    d = {"+x": (1, 0), "-x": (-1, 0), "+y": (0, 1), "-y": (0, -1)}[face]

    def fn(c, n):
        if n[2] > 0.7:
            return top or side
        if n[2] < -0.7:
            return side
        return front if n[0] * d[0] + n[1] * d[1] > 0.7 else side
    return fn


def counter(S, r_m, z0, face, h=1.05, front="br_wood_dark", top="br_counter_top"):
    r = _r(*r_m)
    S.detail_chop.append(box(r[0], r[1], z0, r[2], r[3], z0 + int(h * 48), face_tex(face, front, "br_wood_dark", top),
                             "prop"))


def shelf(S, r_m, z0, h, face, front, side="br_wood_dark"):
    """Box against a wall with `front` on its free face: fitted when the texture is one picture, else fitted in
    V only (tiling shelves: back-bar, records, garments)."""
    r = _r(*r_m)
    mode = "|fv" if front in ("br_backbar", "br_records", "br_clothes") else "|fit"
    S.detail_chop.append(box(r[0], r[1], z0, r[2], r[3], z0 + int(h * 48), face_tex(face, front + mode, side),
                             "prop"))


def cross(lst, x, y, z0, z1, w, tex, yaw=0.0):
    """Two perpendicular alpha cards (L pair, w units) at (x, y) metres, axis-aligned by default so cards of
    different props in the same room rarely cross each other's planes."""
    lst += lpair(PXr(x), PYr(y), w, z0, z1, tex, yaw)


def stool(lst, x, y, z0):
    """Bar stool = 2 crossed alpha cards (velvet seat + chrome pole), non-solid: 2 faces instead of ~10."""
    cross(lst, x, y, z0, z0 + 36, 22, "{br_stool|fit")


def table(S, x, y, z0, w=0.7, d=0.7, h=0.75, top="br_wood_dark"):
    xu, yu = PXr(x), PYr(y)
    hw, hd = int(w * 24), int(d * 24)
    zh = z0 + int(h * 48)
    S.detail.append(box(xu - hw, yu - hd, zh - 3, xu + hw, yu + hd, zh, tsel(top, "br_wood_dark"), "prop"))
    S.detail.append(box(xu - 3, yu - 3, z0, xu + 3, yu + 3, zh - 3, "br_metal_blk", "prop"))


def chair(lst, x, y, z0, yaw):
    """Bentwood chair = L pair of alpha cards (non-solid), 24 x 48 u, axis-aligned."""
    lst += lpair(PXr(x), PYr(y), 22, z0, z0 + 48, "{br_chair|fit", 90.0 * round(yaw / 90.0))


def chairs_around(lst, x, y, z0, n=3, r=0.6, yaw0=0):
    for k in range(n):
        a = yaw0 + 360.0 * k / n
        chair(lst, x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)), z0, a + 90)


def speaker(S, r_m, z0, h, face, tex="br_speaker", stand=0.0):
    r = _r(*r_m)
    zs = z0 + int(stand * 48)
    if stand > 0:
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        S.detail.append(box(cx - 2, cy - 2, z0, cx + 2, cy + 2, zs, "br_metal_blk", "prop"))
    S.detail_chop.append(box(r[0], r[1], zs, r[2], r[3], zs + int(h * 48), face_tex(face, tex + "|fit", "br_metal_blk"),
                             "prop"))


def wall_plate(S, face, wall_m, a0, a1, z0, z1, tex, axis_x):
    """Decal on a wall: face direction, wall coordinate (metres, x for +-x faces else y), span a0..a1 (m)."""
    wall = PX(wall_m) if axis_x else PY(wall_m)      # v1.6: snapped like the room voids (PXr put plates inside walls)
    a = (PYr(a0), PYr(a1)) if axis_x else (PXr(a0), PXr(a1))
    S.noclip.append(plate(face, wall, a[0], a[1], z0, z1, tex, side="br_wood_dark", t=2))


def pendant(lst, x, y, z_ceil, drop=0.7):
    """Pendant lamp (cord, black shade, warm bulb) = 2 crossed alpha cards hanging from the ceiling."""
    cross(lst, x, y, z_ceil - 48, z_ceil, 22, "{br_pendant|fit")


def npc(S, x, y, z, yaw, seq=13, body=0, model="models/scientist.mdl"):
    """Static person (v1.6): cycler_sprite showing a studio model frozen in one pose (frame 0 of `seq`).
    Standard HL/CS entity: takes no damage, no collision box, not a hostage. scientist.mdl's white coat
    reads as a cook / bartender. seq: 47 console, 49 dryhands, 52 studycart, 53 lean, 67 deskidle."""
    if spec.PROFILE == "real":       # game asset (studio model), not exported
        return
    S.extra_ents.append(({"classname": "cycler_sprite", "model": model, "origin": "%d %d %d" % (PXr(x), PYr(y), z + 2),
                          "angles": "0 %d 0" % yaw, "sequence": str(seq), "framerate": "0", "body": str(body)}, []))


def oven(S, deco, r_m, z0, h=86):
    """Teder pizza oven with a REAL fire. The front is an alpha card ({br_oven: copper tiles, the arched mouth
    is transparent) on solid body pieces around a cavity; in the cavity: animated fire sprites, a flickering
    warm light, a fire loop sound and a trigger_hurt (DMG_BURN) that also sticks 6 u out of the mouth ->
    touching the fire burns (standard entities only, no game rule changes)."""
    x0, y0, x1, y1 = _r(*r_m)
    yf = y0 + 1                                                     # body starts behind the 1 u front card
    mx0, mx1, mz0, mz1 = x0 + 21, x1 - 21, z0 + 8, z0 + 57          # cavity behind the mouth of {br_oven
    inn = "br_oven_in"
    S.detail_chop.append(box(x0, yf, z0, mx0, y1, z0 + h, tsel(inn, inn, nx="br_colbase_r"), "prop"))
    S.detail_chop.append(box(mx1, yf, z0, x1, y1, z0 + h, tsel(inn, inn, px="br_colbase_r"), "prop"))
    S.detail_chop.append(box(mx0, yf, z0, mx1, y1, mz0, inn, "prop"))            # hearth
    S.detail_chop.append(box(mx0, yf, mz1, mx1, y1, z0 + h, inn, "prop"))        # lintel / dome
    S.detail_chop.append(box(mx0, y1 - 1, mz0, mx1, y1, mz1, inn, "prop"))       # sooty back
    deco.append(plate("-y", yf, x0, x1, z0, z0 + h, "{br_oven|fit", side="NULL", t=1, kind="card"))
    cx, cy = (mx0 + mx1) // 2, (yf + y1) // 2 + 4
    if spec.PROFILE == "real":       # glTF export: keep the warm fire light only (no game sprites / sound / damage)
        S.extra_ents.append(({"classname": "light", "origin": "%d %d %d" % (cx, cy - 6, mz0 + 24),
                              "_light": "255 130 50 160", "style": "3"}, []))
        return
    for dx, dy, sc, fr in ((-14, 4, 0.40, 12), (0, 0, 0.48, 15), (14, 6, 0.36, 18)):
        S.extra_ents.append(({"classname": "env_sprite", "model": "sprites/fire.spr", "spawnflags": "1",
                              "origin": "%d %d %d" % (cx + dx, cy + dy, mz0 + int(48 * sc)),
                              "rendermode": "5", "renderamt": "255", "rendercolor": "255 255 255",
                              "framerate": str(fr), "scale": "%.2f" % sc}, []))
    S.extra_ents.append(({"classname": "light", "origin": "%d %d %d" % (cx, cy - 6, mz0 + 24),
                          "_light": "255 130 50 160", "style": "3"}, []))
    S.extra_ents.append(({"classname": "ambient_generic", "origin": "%d %d %d" % (cx, cy, mz0 + 24),
                          "message": "ambience/burning1.wav", "health": "6", "pitch": "100",
                          "spawnflags": "2"}, []))
    S.extra_ents.append(({"classname": "trigger_hurt", "dmg": "20", "damagetype": "8"},
                         [box(mx0, y0 - 6, mz0, mx1, y1 - 1, mz1, "AAATRIGGER", "trigger", solid=False)]))


# ------------------------------------------------------------------------------------------
# Bomb-site signage: yellow "A / B BOMB SITE" boards, red floor markings, direction boards
# ------------------------------------------------------------------------------------------

def _board(S, face, wall, a0, a1, z0, z1, tex, both=False):
    S.signs.append([plate(face, wall, a0, a1, z0, z1, tex + "|fit", side="br_metal_blk", t=2, both=both)])


def blade_sign(S, col, side, z0, tex, w=34):
    """Blade board on a column (readable from north and south); side +1 = east of the column, -1 = west."""
    cx, cy = PXr(col[0]), PYr(col[1])
    _board(S, "+y", cy - 1, cx + side * 6, cx + side * (6 + w), z0, z0 + w, tex, both=True)


def floor_mark(S, x, y, z, size, tex):
    """Painted ring + letter on the floor (alpha card, 1 u thick, top face only)."""
    xu, yu, h = PXr(x), PYr(y), int(size * 24)
    S.marks.append([box(xu - h, yu - h, z, xu + h, yu + h, z + 1, tsel(tex + "|fit", "NULL", "NULL"), "card")])


def dir_boards(S, face, wall, a0, a1, z0, texs):
    """Direction boards stacked on a passage wall (1.2 x 0.6 m each), top one first."""
    for i, tex in enumerate(texs):
        z = z0 - i * 32
        _board(S, face, wall, a0, a1, z, z + 29, tex)


def site_signs(S, L):
    """Where are the bomb sites: 'A/B BOMB SITE' boards at each site, a red ring + letter painted on the floor
    where the bomb goes, a board inside each site room, and direction boards (letter + arrow) in the entrance
    passages and at every turn towards a site.
    v1.11: site A = Nuweiba + the Nuweiba passage in front of it (was the courtyard at the Teder bar: its four
    column boards, floor ring and the board inside the Teder bar are gone). Arrow textures point ALONG the wall
    they hang on (_l / _r = the viewer's left / right when facing the board); boards are one-sided."""
    g0, g1 = L["fl"]["ground"], L["fl"]["first"]
    cw, ce, cn = spec.COLUMNS_W, spec.COLUMNS_E, spec.COLUMNS_N
    # --- site A (Nuweiba): blade boards on the room front at both ends of the big window (readable from both
    # directions along the passage), a ring in the passage in front of the door + window, a ring on the free
    # floor inside, a board on the room's east wall above the record shelf
    rm = [r for r in spec.ROOMS if r["name"] == "Nuweiba"][0]
    nx0, ny0, nx1, ny1 = rm["rect"]
    (_side, wa, wb, _sill, _h) = rm["windows"][0]
    yN = PY(spec.NE_VESTIBULE[3])
    zb = U(2.35)
    for xu in (PX(nx0 + wa) - 8, PX(nx0 + wb) + 3):
        _board(S, "+x", xu, yN - 36, yN - 2, zb, zb + 34, "br_site_a", both=True)
    floor_mark(S, 38.6, 51.8, g0, 2.0, "{br_site_a")
    floor_mark(S, 38.8, 57.3, g0, 1.8, "{br_site_a")
    _board(S, "-x", PX(nx1), PYr(56.15), PYr(56.15) + 34, g0 + 106, g0 + 140, "br_site_a")
    # --- site B (Romano + its terrace, 1st floor): boards on the gallery-level columns of the north row
    # v1.7: site B moved west with the Romano room (terrace X 12.7-24 + room X 5-20): boards on the NW corner
    # column and the first north-row column, ring on the terrace in front of the doors, ring inside the room
    blade_sign(S, cw[9], -1, g1 + U(2.0), "br_site_b")
    blade_sign(S, cn[0], 1, g1 + U(2.0), "br_site_b")
    floor_mark(S, 16.6, 53.6, g1, 2.0, "{br_site_b")
    floor_mark(S, 9.0, 57.9, g1, 2.0, "{br_site_b")
    x0, y0, x1, y1 = room_rect("Romano")
    _board(S, "+x", PXr(x0), PYr(59.4), PYr(59.4) + 34, g1 + 72, g1 + 106, "br_site_b")
    # --- direction boards. Gate passage (walking north): A straight on (through the courtyard to its NE corner),
    # B up the stairs flanking the gate
    gp, npas = spec.GATE_PASSAGE, spec.NORTH_PASSAGE
    # v1.9: moved clear of the real shutters (W wall) and above the frosted panel (E wall), src/fixtures.py
    dir_boards(S, "+x", PX(gp[0]), PYr(5.62), PYr(5.62) + 58, U(2.2), ("br_dir_a_r", "br_dir_bu_r"))
    dir_boards(S, "-x", PX(gp[2]), PYr(4.45), PYr(4.45) + 58, 150, ("br_dir_a_l", "br_dir_bu_l"))
    # north passage (walking south from the park): both sites lie ahead ...
    dir_boards(S, "+x", PX(npas[0]), PY(58.6), PY(58.6) + 58, U(2.2), ("br_dir_a_l", "br_dir_bu_l"))
    dir_boards(S, "-x", PX(npas[2]), PY(58.6), PY(58.6) + 58, U(2.2), ("br_dir_a_r", "br_dir_bu_r"))
    # ... and split at its courtyard mouth (v1.11): on the north face of the north-row column straight ahead,
    # under the wall fan: A to the left (east, Nuweiba passage), B upstairs to the right (west, Romano stair)
    cx, cy = PXr(cn[1][0]), PYr(cn[1][1])
    dir_boards(S, "+y", cy + 9, cx - 29, cx + 29, 86, ("br_dir_a_l", "br_dir_bu_r"))
    # NE corner of the courtyard (v1.11), where the Nuweiba passage leaves the east arcade:
    cx, cy = PXr(ce[8][0]), PYr(ce[8][1])
    #   south face of the NE corner column, under the NUWEIBA lightbox (walking north in the courtyard / east
    #   arcade): A to the right
    #   (below the patio heater that hangs on this face at z 88-128, fixtures.court_fixtures)
    _board(S, "-y", cy - 9, cx - 29, cx + 29, 56, 85, "br_dir_a_r")
    #   its east face (coming out of the Nuweiba passage, walking west): B upstairs to the left = the NE stair
    #   door on the east arcade
    #   (it starts at the plane of the south-face board and runs north: two centred 58 u boards on adjacent
    #   faces of an 18 u column would cut through each other)
    _board(S, "+x", cx + 9, cy - 9, cy + 49, 56, 85, "br_dir_bu_l")
    #   the wall stub at the east end of the north strip, right beside the passage mouth (walking east from the
    #   north passage / west corridor / Romano stair): A to the right
    ys, ye = PY(spec.NE_VESTIBULE[3]), PY(spec.COURT_Y[1])
    ym = (ys + ye) // 2
    _board(S, "-x", PX(spec.COURT_X[1]), ym - 29, ym + 29, 104, 133, "br_dir_a_r")
    # east arcade column opposite the Club Rafi door (T route Jaffa shop -> service corridor -> Club Rafi):
    # A to the right (north)
    cx, cy = PXr(ce[4][0]), PYr(ce[4][1])
    _board(S, "+x", cx + 11, cy - 29, cy + 29, 80, 109, "br_dir_a_r")
    # east end of the Nuweiba passage, where the corridor from Simtat Beit HaBad arrives: on the east face of
    # the door header (walking west): A to the right = the Nuweiba door just behind the header
    xh = PX(spec.NE_VESTIBULE[2])
    y0u, y1u = PY(spec.NE_VESTIBULE[1]), PY(spec.NE_VESTIBULE[3])
    ym = (y0u + y1u) // 2
    _board(S, "+x", xh, ym - 29, ym + 29, U(2.45) + 16, U(2.45) + 45, "br_dir_a_r")
    # the corridor itself, just inside the doors on Simtat Beit HaBad (walking west): both sites lie ahead
    import fixtures
    import building
    ep = spec.EAST_PASSAGE_OUT
    zf = U(ep["rise"])
    for wall, xa, texs in (("north", 59.3, ("br_dir_a_l", "br_dir_bu_l")), ("south", 60.55, ("br_dir_a_r", "br_dir_bu_r"))):
        a, b_ = fixtures._cw(wall, xa), fixtures._cw(wall, xa + 1.2)
        for i, tex in enumerate(texs):
            z = zf + 104 - i * 32
            pl = building.seg_plate(b_, a, z, z + 29, tex + "|fit", out=2) if wall == "south" else \
                building.seg_plate(a, b_, z, z + 29, tex + "|fit", out=2)
            S.signs.append([pl])


def room_rect(name):
    for r in spec.ROOMS:
        if r["name"] == name:
            return r["rect"]
    raise KeyError(name)


def interiors(S, L):
    fl, ceil = L["fl"], L["ceil"]
    deco = S.room_deco
    g0, g1 = fl["ground"], fl["first"]
    zc0, zc1 = ceil["ground"], ceil["first"]

    # --- Teder bar (unit C, site A): bar along the W wall with back-bar shelves, stools, tables, the
    #     Teder FM studio corner (pegboard, decks, speaker, hanging pothos; PHOTO 40) on the N wall.
    k = deco.setdefault("Teder bar", [])
    x0, y0, x1, y1 = room_rect("Teder bar")
    shelf(S, (x0, 30.4, x0 + 0.45, 37.0), g0, 2.3, "+x", "br_backbar")
    for yy in (31.0, 32.0, 33.0, 34.0, 35.0, 36.0):
        stool(k, 8.25, yy, g0)
    table(S, 10.6, 31.4, g0)
    table(S, 10.6, 35.4, g0)
    table(S, 12.6, 33.4, g0, w=0.8, d=0.8)
    chairs_around(k, 10.6, 31.4, g0, 3, 0.62, 30)
    chairs_around(k, 10.6, 35.4, g0, 3, 0.62, 10)
    chairs_around(k, 12.6, 33.4, g0, 2, 0.66, 0)
    wall_plate(S, "-y", y1, 9.0, 12.6, g0 + U(0.9), g0 + U(2.6), "br_pegboard", False)
    shelf(S, (9.6, y1 - 0.7, 12.0, y1), g0, 0.95, "-y", "br_djfront", side="br_wood_dark")
    S.detail.append(box(PXr(10.0), PYr(y1 - 0.6), g0 + 46, PXr(11.6), PYr(y1 - 0.15), g0 + 48, "br_djtop|fit", "prop"))
    speaker(S, (9.0, y1 - 0.5, 9.55, y1 - 0.05), g0, 0.55, "-y", stand=1.2)
    speaker(S, (12.05, y1 - 0.5, 12.6, y1 - 0.05), g0, 0.55, "-y", stand=1.2)
    for xx in (9.3, 11.2, 12.4):
        k.append(vcard((PXr(xx - 0.5), PYr(y1) - 3), (PXr(xx + 0.5), PYr(y1) - 3), g0 + U(1.2), zc0 - 2, "{br_plants|fit"))
    for (px, py) in ((10.6, 31.4), (10.6, 35.4), (12.6, 33.4)):
        pendant(k, px, py, zc0)

    # --- Romano (1F, site B): v1.10 src/firstfloor.py romano() (re-matched to site 153-159)

    # --- Teder pizza (unit A), v1.6: a REAL kitchen behind the two service windows onto the north passage
    #     (video2 t172-t176): oven on the N wall, steel prep counter + shelves (W), the serving counter under
    #     the windows (E) with POS, steel containers and pizza boxes, white subway tiles, two cooks (NPC models)
    k = deco.setdefault("Teder pizza", [])
    x0, y0, x1, y1 = room_rect("Teder pizza")
    oven(S, k, (20.3, y1 - 0.9, 22.3, y1), g0)
    counter(S, (x0, 57.2, x0 + 0.65, 61.6), g0, "+x", h=0.95, front="br_steel", top="br_dough|fit")
    wall_plate(S, "+x", x0, 57.3, 59.3, g0 + U(1.3), g0 + U(2.7), "br_kit_shelf|fit", True)
    wall_plate(S, "+x", x0, 59.6, 61.4, g0 + U(1.35), g0 + U(2.35), "br_menu|fit", True)
    counter(S, (x1 - 0.55, 56.3, x1, 62.5), g0, "-x", h=1.17, front="br_steel", top="br_wood_light")
    zt = g0 + int(1.17 * 48)
    S.detail.append(box(PXr(x1 - 0.45), PYr(57.2), zt, PXr(x1 - 0.1), PYr(57.55), zt + 14, tsel("br_metal_blk", "br_metal_blk",
                        nx="br_window_dk|fit"), "prop"))                                     # POS screen
    for yy in (58.0, 60.4, 61.0, 61.6):                                                   # steel containers
        S.detail.append(octagon(PXr(x1 - 0.3), PYr(yy), 12, zt, zt + 12, "br_steel", "prop"))
    S.detail.append(box(PXr(x1 - 0.5), PYr(59.3), zt, PXr(x1 - 0.05), PYr(59.75), zt + 10, "br_boxes", "prop"))  # pizza boxes
    for yy in (57.4, 59.4, 61.4):
        pendant(k, x1 - 0.9, yy, zc0, 0.6)
    npc(S, 21.9, 59.3, g0, 0, seq=52, body=1)          # at the pass, looking down at the counter
    S.lights.append((PX(21.6), PY(59.3), g0 + U(2.9), (255, 235, 210, 80)))
    S.lights.append((PX(20.6), PY(57.2), g0 + U(2.9), (255, 235, 210, 90)))
    S.lights.append((PX(20.3), PY(60.5), g0 + U(2.9), (255, 235, 210, 70)))
    npc(S, 20.9, 61.2, g0, 90, seq=47, body=2)         # at the oven

    # --- Teder bar B (unit B): ordering bar along the E wall with back-bar + fridge, speakers
    k = deco.setdefault("Teder bar B", [])
    x0, y0, x1, y1 = room_rect("Teder bar B")
    shelf(S, (x1 - 0.35, 57.0, x1, 61.0), g0, 2.2, "-x", "br_backbar")
    counter(S, (x1 - 1.5, 57.2, x1 - 0.85, 61.0), g0, "-x")
    solid(S, (x1 - 0.9, y1 - 0.8, x1, y1), g0, 1.9, tsel("br_steel", "br_steel"))
    for yy in (57.8, 58.9, 60.0):
        stool(k, x1 - 1.85, yy, g0)
    speaker(S, (x0 + 0.1, y1 - 0.5, x0 + 0.7, y1 - 0.05), g0, 0.55, "-y", stand=1.6)

    # --- Nuweiba (v1.6, video2 t198-t200): records + drinks. Bar along the N wall in front of bottle + record
    #     shelves, record shelves on the side walls, two LP bin islands, bar stools, dark beamed ceiling,
    #     a bartender (NPC model). The big S window is real glass onto the passage (v1.11: breakable, site A).
    k = deco.setdefault("Nuweiba", [])
    x0, y0, x1, y1 = room_rect("Nuweiba")
    wall_plate(S, "-y", y1, x0 + 0.3, x1 - 0.3, g0 + U(2.0), g0 + U(3.1), "br_nuw_back|fit", False)
    shelf(S, (x0 + 0.5, y1 - 0.35, x1 - 0.5, y1), g0, 1.95, "-y", "br_backbar")
    S.lights.append((PX(39.0), PY(y1 - 0.6), g0 + U(2.7), (255, 200, 140, 90)))       # back-bar light
    counter(S, (x0 + 0.9, y1 - 1.75, x1 - 0.9, y1 - 1.15), g0, "-y", h=1.05, front="br_wood_dark", top="br_counter_top")
    for xx in (37.4, 38.4, 39.4, 40.4):
        stool(k, xx, y1 - 2.15, g0)
    npc(S, 39.2, y1 - 0.55, g0, 270, seq=49, body=0)      # bartender drying hands, facing the room
    shelf(S, (x0, y0 + 0.6, x0 + 0.4, y1 - 2.2), g0, 2.1, "+x", "br_records")
    shelf(S, (x1 - 0.4, y0 + 1.4, x1, y1 - 2.2), g0, 2.1, "-x", "br_records")
    wall_plate(S, "+x", x0, y0 + 0.8, y1 - 2.4, g0 + U(2.2), g0 + U(3.2), "br_vinylwall", True)
    # v1.11 (site A): the two LP bins turned 90 deg (long side N-S; were E-W at (37.3, 55.2) / (39.4, 55.6), which
    # left three 38-43 u lanes right behind the window). Now the lanes are 58 / 60 / 70 u wide and the strip
    # behind the window (Y 53.6-54.9) is clear from wall to wall.
    for bx in (37.6, 39.5):
        solid(S, (bx, 54.9, bx + 0.65, 56.2), g0, 0.85, tsel("br_records", "br_nuw_bins|fit"))
    for (px, py) in ((37.5, 56.8), (40.5, 56.8), (39.0, 58.2)):
        pendant(k, px, py, zc0, 0.6)

    # --- Jazz Kissa (PHOTO 46): back-bar with bottles + records on the N wall flanked by big speakers,
    #     bar counter with stools, low tables
    k = deco.setdefault("Jazz Kissa", [])
    x0, y0, x1, y1 = room_rect("Jazz Kissa")
    shelf(S, (9.6, y1 - 0.4, 13.4, y1), g0, 2.3, "-y", "br_backbar")
    speaker(S, (8.7, y1 - 0.7, 9.55, y1 - 0.1), g0 + U(1.2), 0.75, "-y")
    speaker(S, (13.45, y1 - 0.7, 14.3, y1 - 0.1), g0 + U(1.2), 0.75, "-y")
    shelf(S, (8.7, y1 - 0.7, 9.55, y1 - 0.1), g0, 1.2, "-y", "br_records")
    shelf(S, (13.45, y1 - 0.7, 14.3, y1 - 0.1), g0, 1.2, "-y", "br_records")
    counter(S, (9.4, 62.4, 13.2, 63.1), g0, "-y")
    for xx in (9.9, 10.9, 11.9, 12.8):
        stool(k, xx, 61.95, g0)
    for (tx, ty) in ((7.6, 58.6), (10.6, 58.4)):
        table(S, tx, ty, g0, w=0.9, d=0.6, h=0.5)
        chairs_around(k, tx, ty, g0, 2, 0.7, 90)
    for xx in (10.0, 11.5, 13.0):
        pendant(k, xx, 62.75, zc0, 0.5)

    # --- Club Rafi: DJ booth + speaker stacks on the N wall, bar along the S wall
    x0, y0, x1, y1 = room_rect("Club Rafi")
    counter(S, (33.2, y1 - 1.1, 35.6, y1 - 0.4), g0, "-y", h=1.05, front="br_djfront|fit")
    S.detail.append(box(PXr(33.5), PYr(y1 - 1.0), g0 + 50, PXr(35.3), PYr(y1 - 0.5), g0 + 51, "br_djtop|fit", "prop"))
    for xa in (32.2, 35.9):
        speaker(S, (xa, y1 - 0.75, xa + 0.8, y1 - 0.05), g0, 0.75, "-y")
        speaker(S, (xa, y1 - 0.75, xa + 0.8, y1 - 0.05), g0 + 36, 0.75, "-y")
    shelf(S, (32.4, y0, 37.4, y0 + 0.35), g0, 2.2, "+y", "br_backbar")
    counter(S, (32.6, y0 + 1.0, 37.2, y0 + 1.65), g0, "+y")

    # --- Jaffa shop (clothing): wall racks of garments, a display table, stock boxes
    x0, y0, x1, y1 = room_rect("Jaffa shop")
    shelf(S, (x0, 1.0, x0 + 0.5, 5.8), g0, 2.0, "+x", "br_clothes")
    shelf(S, (x1 - 0.5, 0.9, x1, 4.2), g0, 2.0, "-x", "br_clothes")
    solid(S, (35.8, 3.7, 37.4, 4.6), g0, 0.8, tsel("br_clothes|rot", "br_wood_light"))
    solid(S, (x0 + 0.6, y1 - 0.8, x0 + 1.4, y1), g0, 1.2, "br_boxes")
    solid(S, (x0 + 1.45, y1 - 0.6, x0 + 2.05, y1), g0, 0.6, "br_boxes")
