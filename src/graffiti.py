"""Graffiti pass (v1.8, site photos 090-104 / 112-118 / 124-132): the real tags of the three graffiti
stairwells (and a few other tagged surfaces) as fitted wall panels.

One PANEL = one texture = one thin non-solid plate (1 u, noclip func_detail like the dado and the posters) in
front of a wall, covering the wall above the marble dado: a rectangle on a landing wall, a polygon whose
bottom edge is the sloped dado line beside a flight. The panel textures are composed
from rectified photo areas ON the map's plain stair-wall colour
(br_stair_wall), so a panel's own background is the wall and its edges do not show; this module is the single
source of the panel geometry for both the generator and the texture tool.

walls()[name] = dict(face, plane, panels=[dict(tex, poly, ppu)]):
  face   '+x' '-x' '+y' '-y' = direction the wall faces (toward the viewer); 'ceil' = a ceiling read by a
         viewer whose "up" is east and whose right is north
  plane  world coordinate of the wall plane (units)
  poly   convex polygon [(a, b), ...] in world units: a = x for +-y walls, y for +-x walls and the ceiling;
         b = z (the ceiling: x). The texture covers the polygon's bounding box.
  ppu    texture pixels per unit (2 = 96 px per metre), lowered automatically so that no side exceeds 512 px
No geometry, collision or vis change: plates are not solid and not structural.
"""
import math

import spec

# face -> (normal N, viewer's right R, viewer's up Up): R x Up = N
FACES = {
    "-y": ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
    "+y": ((0, 1, 0), (-1, 0, 0), (0, 0, 1)),
    "+x": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "-x": ((-1, 0, 0), (0, -1, 0), (0, 0, 1)),
    "ceil": ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
}
PPU = 2.0
T = 1                 # plate thickness (units)


def _axis(v):
    i = max(range(3), key=lambda k: abs(v[k]))
    return i, (1 if v[i] > 0 else -1)


def core(name):
    """(spec core, rect units, dog-leg data, floor z) of a stair core, exactly as building.stair_cores builds it."""
    import building
    from geom import dogleg, rect_u
    L = building.compute_levels()
    c = next(c for c in spec.STAIR_CORES if c["name"] == name)
    r = rect_u(c["rect"])
    zb = c.get("z0_u", 0)
    d = dogleg(r, c["near"], c["a_half"], zb, L["fl"]["first"], L["ceil"]["first"], spec.STAIR_TREAD_U,
               spec.STAIR_RISER_MAX_U, c.get("entry_u", spec.STAIR_ENTRY_U), spec.STAIR_DIVIDER_U,
               flight_w=getattr(spec, "STAIR_FLIGHT_W_U", None))
    return c, r, d, zb, L


def _walls():
    from geom import STAIR_DADO_H as H
    W = {}

    def wall(name, face, plane, *panels, **kw):
        W[name] = dict(face=face, plane=plane, base=kw.get("base", ("br_stair_wall", 1.2)),
                       panels=[dict(tex=t, poly=[tuple(p) for p in poly], ppu=kw.get("ppu", PPU))
                               for (t, poly) in panels],
                       fill=[[tuple(p) for p in poly] for poly in kw.get("fill", [])], t=kw.get("t", T))

    def door_x(c, x0):
        """World x span of the core's 1F door in its north wall."""
        from geom import PX
        (side, f0, f1, lv), = c["doors"]
        assert side == "N" and lv == "first"
        return PX(c["rect"][0] + f0), PX(c["rect"][0] + f1)

    def rect(a0, b0, a1, b1):
        return [(a0, b0), (a1, b0), (a1, b1), (a0, b1)]

    # ---------------------------------------------------------------- NE stair (site 090-104); not mirrored:
    # upper flight on the north half (descends east), lower flight on the south half (descends west), as built
    c, (x0, y0, x1, y1), d, zb, L = core("NE stair")
    top, ceil, zl, t = L["fl"]["first"], L["ceil"]["first"], d["z_land"], d["tread"]
    a_s, l0, bf = d["a_start"], d["land0"], d["b_far"]
    assert d["sgn"] == 1 and d["door_a"][0] == y0
    ya1, yb0 = d["door_a"][1], d["door_b"][0]
    # north wall: upper landing | flight B (dado line bf -> l0 + t) + far landing
    wall("ne_n", "-y", y1,
         ("br_g_ne_n1", rect(x0, top + H, bf, ceil)),
         ("br_g_ne_n2", [(bf, top + H), (l0 + t, zl + H), (x1, zl + H), (x1, ceil), (bf, ceil)]))
    # east (far landing) wall
    wall("ne_e", "-x", x1, ("br_g_ne_e", rect(y0, zl + H, y1, ceil)))
    # south wall: far landing | flight A (dado line l0 -> a_s - t) + first landing
    wall("ne_s", "+y", y0,
         ("br_g_ne_s1", rect(l0, zl + H, x1, ceil)),
         ("br_g_ne_s2", [(l0, zl + H), (a_s - t, zb + H), (x0, zb + H), (x0, ceil), (l0, ceil)]))
    # the marble dado of the far landing carries as much graffiti as the wall above it (skull, monsters, fish):
    # panels over the level dado plates of the east and south walls (2 u, in front of the 1 u dado plates);
    # their background is the map's dado texture laid out exactly like the plate they cover
    wall("ne_e_d", "-x", x1, ("br_g_ne_ed", rect(y0, zl, y1, zl + H)), base=("br_stair_dado", "dado"), t=2)
    wall("ne_s_d", "+y", y0, ("br_g_ne_sd", rect(l0, zl, x1, zl + H)), base=("br_stair_dado", "dado"), t=2)
    # west wall: above the entrance tunnel (south half) | around the grey door under the upper landing
    wall("ne_w", "+x", x0,
         ("br_g_ne_w1", rect(y0, zb + 120, ya1, ceil)),
         ("br_g_ne_w2", rect(ya1, zb + H, y1, top - 16)))
    # the nook under flight B: its back wall and the face of the top step above it (the real place has a white
    # panelled partition with posters there, site 099 / 100)
    if d.get("well"):
        # real profile (open well): flight B has a sloped soffit, so the top-step face (pk2) does not exist and
        # the landing face ends one riser lower, under the soffit slab
        wall("ne_pk1", "-x", l0, ("br_g_ne_pk1", rect(yb0, zb, y1, zl - d["riser"])))
    else:
        wall("ne_pk1", "-x", l0, ("br_g_ne_pk1", rect(yb0, zb, y1, zl)))
        wall("ne_pk2", "-x", bf, ("br_g_ne_pk2", rect(yb0, zl, y1, top - 16)))
    # entrance tunnel (3 steps up from the east arcade): whole side walls, photo incl. the dado (site 102 / 104)
    zk = 8
    wall("ne_tn", "-y", ya1, ("br_g_ne_tn", rect(x0 - 64, zk, x0, zb + 120)))
    wall("ne_ts", "+y", y0, ("br_g_ne_ts", rect(x0 - 64, zk, x0, zb + 120)))

    # ---------------------------------------------------------------- SW stair (site 124-132). The real stair
    # has its UPPER flight on the south side and the lower one on the north side; the map's is mirrored (lower
    # flight A south, upper flight B north). Each real wall goes on the map wall with the same role (outer wall
    # of the upper flight -> north wall, landing end wall -> west wall, outer wall of the lower flight -> south
    # wall); tags are never mirrored, their ORDER along the walk is kept.
    c, (x0, y0, x1, y1), d, zb, L = core("SW stair")
    zl, t, sg = d["z_land"], d["tread"], d["sgn"]
    a_s, l0, bf = d["a_start"], d["land0"], d["b_far"]
    assert sg == -1 and d["door_a"][0] == y0 and zb == 0
    wall("sw_s", "+y", y0,
         ("br_g_sw_s1", rect(x0, zl + H, l0, ceil)),
         ("br_g_sw_s2", [(l0, zl + H), (a_s - sg * t, H), (x1, H), (x1, ceil), (l0, ceil)]))
    wall("sw_w", "+x", x0, ("br_g_sw_w", rect(y0, zl + H, y1, ceil)))
    g0, g1 = door_x(c, x0)
    dh = top + 120                                   # 1F door head (spec.DOOR_H)
    wall("sw_n", "-y", y1,
         ("br_g_sw_n", [(x0, zl + H), (l0 + sg * t, zl + H), (bf, top + H), (bf, ceil), (x0, ceil)]),
         fill=[rect(bf, top + H, g0, ceil), rect(g0, dh, g1, ceil), rect(g1, top + H, x1, ceil)])
    # the real stair has a low sloping soffit over the upper flight, covered in green tags (126-128); the map's
    # core is open to a flat ceiling: the tags go on that ceiling above flight B (a = y, b = x)
    wall("sw_c", "ceil", ceil, ("br_g_sw_c", rect(d["door_b"][0], bf - 160, d["door_b"][1], bf)),
         base=("br_soffit", 0.9 * 1.5))

    # ---------------------------------------------------------------- SE stair (site 112-118): sparse, a few
    # tags only -> small panels around them (their background is the plain wall, so the edges do not show)
    c, (x0, y0, x1, y1), d, zb, L = core("SE stair")
    zl, t, sg = d["z_land"], d["tread"], d["sgn"]
    a_s, l0, bf = d["a_start"], d["land0"], d["b_far"]
    assert sg == 1 and zb == 0
    g0, g1 = door_x(c, x0)
    wall("se_s", "+y", y0, ("br_g_se_s", rect(l0, zl + H, x1, zl + H + 100)),                    # sun face (114)
         fill=[rect(l0, zl + H + 100, x1, ceil),
               [(l0, zl + H), (a_s - sg * t, H), (x0, H), (x0, ceil), (l0, ceil)]])
    wall("se_e", "-x", x1, ("br_g_se_e", rect(y0, zl + H, y1, zl + H + 96)),                     # QULET + fish (115)
         fill=[rect(y0, zl + H + 96, y1, ceil)])
    wall("se_n", "-y", y1,                                                                      # sprays (117)
         ("br_g_se_n", [(l0 - 24, zl + H + 34), (l0 + t, zl + H), (x1, zl + H), (x1, zl + H + 108),
                        (l0 - 24, zl + H + 108)]),
         fill=[rect(l0 - 24, zl + H + 108, x1, ceil),
               [(bf, top + H), (l0 - 24, zl + H + 34), (l0 - 24, ceil), (bf, ceil)],
               rect(g1, top + H, bf, ceil), rect(g0, dh, g1, ceil), rect(x0, top + H, g0, ceil)])
    return W


_WALLS = {}


def walls():
    """The wall / panel table (built on first use: it needs building.compute_levels and the dog-leg data)."""
    if not _WALLS:
        _WALLS.update(_walls())
    return _WALLS


def panel_box(wall, panel):
    """(r0, u0, r1, u1) of the panel's bounding box in the wall's viewer coordinates (r = right, u = up)."""
    N, R, Up = FACES[wall["face"]]
    sr, su = _axis(R)[1], _axis(Up)[1]
    rs = [a * sr for a, _ in panel["poly"]]
    us = [b * su for _, b in panel["poly"]]
    return min(rs), min(us), max(rs), max(us)


def panel_px(wall, panel):
    """Texture size (W, H) in px: multiples of 16, <= 512."""
    r0, u0, r1, u1 = panel_box(wall, panel)
    ppu = min(panel.get("ppu", PPU), 512.0 / (r1 - r0), 512.0 / (u1 - u0))
    return (min(512, int(math.ceil((r1 - r0) * ppu / 16.0)) * 16), min(512, int(math.ceil((u1 - u0) * ppu / 16.0)) * 16))


def build(S, L):
    """Add every panel as a noclip decal plate with the texture fitted to its bounding box."""
    from geom import polyhedron
    for name, w in walls().items():
        N, R, Up = FACES[w["face"]]
        (ir, sr), (iu, su), (ino, sn) = _axis(R), _axis(Up), _axis(N)
        for p in w["panels"]:
            poly = p["poly"]
            n = len(poly)

            def pt(a, b, off):
                v = [0, 0, 0]
                v[ir], v[iu], v[ino] = a, b, w["plane"] + sn * off
                return tuple(v)
            verts = [pt(a, b, w["t"]) for a, b in poly] + [pt(a, b, 0) for a, b in poly]
            faces = [list(range(n)), list(range(n, 2 * n))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
            b = polyhedron(verts, faces, "NULL", "decal")
            r0, u0, r1, u1 = panel_box(w, p)
            Wp, Hp = panel_px(w, p)
            if spec.PROFILE == "real":
                # the WAD texture was composed for the game map's panel box; the glTF exporter normalises UVs by
                # that WAD size, so fit the image to the (slightly different) real-profile box with the WAD size
                import textures
                Wp, Hp = textures.size(p["tex"])
            su_, sv_ = (r1 - r0) / float(Wp), (u1 - u0) / float(Hp)
            hit = 0
            for f in b.faces:
                fn = f.normal()
                if fn[0] * N[0] + fn[1] * N[1] + fn[2] * N[2] > 0.9:
                    f.tex = p["tex"]
                    f.axes = (tuple(float(c) for c in R), tuple(-float(c) for c in Up), su_, sv_,
                              (-r0 / su_) % Wp, (u1 / sv_) % Hp)
                    hit += 1
            assert hit == 1, (name, p["tex"])
            S.noclip.append(b)
        # the rest of a partly covered wall: plain plates with the wall's own texture, so that every visible
        # part of the wall is a plate (a plate and the wall face behind it are not lit exactly alike)
        for poly in w["fill"]:
            if max(a for a, _ in poly) - min(a for a, _ in poly) < 2:
                continue
            n = len(poly)

            def pt(a, b, off):
                v = [0, 0, 0]
                v[ir], v[iu], v[ino] = a, b, w["plane"] + sn * off
                return tuple(v)
            verts = [pt(a, b, T) for a, b in poly] + [pt(a, b, 0) for a, b in poly]
            faces = [list(range(n)), list(range(n, 2 * n))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
            b = polyhedron(verts, faces, "NULL", "decal")
            for f in b.faces:
                fn = f.normal()
                if fn[0] * N[0] + fn[1] * N[1] + fn[2] * N[2] > 0.9:
                    f.tex = w["base"][0]
            S.noclip.append(b)
