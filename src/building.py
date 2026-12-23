"""Assemble Beit Romano + surroundings from spec into a Scene (brushes, voids, labels, lights). Greybox v1."""
import math
import spec
import lighting
import details
import fixtures
import nwcorner
import graffiti
import entrance
import firstfloor
from geom import (clean_poly, clip_half, U, PX, PY, PZ, PXr, PYr, rect_u, poly_u, poly_bbox, Void, Prism,
                  subtract_all, prism_brush, box, octagon, cylinder, dogleg, segment_wall, seg_brush, sloped_prism,
                  sheared_slab, ramp, tsel, plate, card, polyhedron, hexagon, sloped_plate, stair_fn, STAIR_LAND,
                  STAIR_WALL, STAIR_DADO_H)


class Scene:
    def __init__(self):
        self.world = []        # Brush (worldspawn)
        self.detail = []       # Brush (func_detail)
        self.noclip = []       # Brush (func_detail, zhlt_noclip: thin decor such as panes and cables)
        self.detail_chop = []  # Brush (func_detail, zhlt_chopdown 1: props against walls chop the hidden faces)
        self.voids = []        # Void (playable/open space; also used for texturing + plans)
        self.lights = []       # (x, y, z, (r, g, b, i))
        self.labels = []       # (x, y, level, text) units, for plans
        self.stairs = []       # (rect_u, level, text) for plans
        self.levels = {}
        self.void_poly = []    # 1st-floor slab opening outline (units, CCW) for plans/sections
        # brush entities for alpha-tested ('{') textures, rendermode 4 (see build_map.py):
        self.rails = []        # func_wall: gallery railing panels (solid)
        self.balust = []       # [[brush]] func_wall per stair core: balustrade panels
        self.plants = []       # func_illusionary (noclip): courtyard plant cards (gallery, planters)
        self.trees = []        # [[brush]] one func_illusionary (noclip) per park tree crown (culled per tree)
        self.deco = []         # func_illusionary (noclip): Jazz Kissa lanterns, Cassata valance
        self.festoon = []      # [[brush]] func_illusionary per non-crossing festoon group (src/details.py)
        self.room_deco = {}    # room name -> [alpha cards] (chairs, hanging plants): one func_illusionary each
        self.glass = []        # func_wall rendermode 2 (see-through glazing: Nuweiba windows, pizza windows), v1.6
        self.breakglass = []   # [[brush]] one func_breakable (glass, rendermode 2) each: Nuweiba window, v1.11
        self.signs = []        # [[brush]] one func_illusionary (noclip, opaque) per bomb-site / direction board
        self.marks = []        # [[brush]] one func_illusionary (noclip, alpha) per painted bomb-site floor marking
        self.extra_ents = []   # (props, [brushes]) other entities (pizza-oven fire: sprites, light, trigger_hurt)


# ------------------------------------------------------------------------------------------
# Levels
# ------------------------------------------------------------------------------------------

def compute_levels():
    """Floor levels (units). FL[name] = finished floor height; ceiling = next floor - slab."""
    fl, z = {}, 0.0
    names = [s[0] for s in spec.STOREYS]
    for name, h in spec.STOREYS:
        fl[name] = PZ(z)
        z += h
    fl["roof"] = PZ(z)
    fl["fifth"] = fl["roof"]
    fl["fifth_top"] = PZ(z + spec.FIFTH_STOREY)
    slab = U(spec.SLAB)
    ceil = {n: (fl[names[i + 1]] if i + 1 < len(names) else fl["roof"]) - slab for i, n in enumerate(names)}
    ceil["fifth"] = fl["fifth_top"] - slab
    return dict(fl=fl, ceil=ceil, slab=slab, base=PZ(spec.GROUND_FLOOR_Z), names=names,
                sky=PZ(spec.SKY_TOP), parapet=fl["roof"] + U(spec.PARAPET_H),
                parapet5=fl["fifth_top"] + U(spec.PARAPET5_H))


# Photo textures (textures/teder.wad, docs/textures.md). "@facade" = resolved per face by facade_tex();
# "@wallz" = stair-core walls (marble dado below +1.15 m, painted wall above).
ROOF = "br_roof|k3"           # unplayable roofs: 3x the nominal scale (fewer lightmap luxels)
SOFFIT = "br_soffit|k1.5"     # plain plaster ceilings: 1.5x (lightmap budget, docs/cs-map.md)
FAR = "|k2"                   # suffix for unplayable / distant plain walls
FACADE_TEX = {"ground": "@facade", "first": "@facade", "second": "@facade",
              "third": "@facade", "fifth": "@facade", "parapet": "@facade"}
# Materials pass (site visit 2026-11-26, docs/textures.md "Materials pass"): surface textures from the on-site
# photos. "|wa" = world-aligned although a scale mode is present (tile / paver grids continuous across brushes).
YARD = "br_yard"                    # courtyard + gate passage: pale concrete slabs (site 105)
# v1.10: the three tile textures are authored at their TRUE size with the texel density the old "|k1.5" gave
# (textures/textures.json): a 20 cm paver was drawn 30 cm wide, a 30 cm tile 45 cm.
PAVER = "br_paver|wa"               # GF arcade + passages: 20 cm grey / red-brown pavers (site 017 / 033)
GAL_TILE = "br_tile_gallery|wa"     # 1F W gallery / S walkway: cream 30 cm tiles laid diagonally (site 084 / 119)
GAL_TILE_S = "br_tile_gal_s|wa"     # 1F east gallery + Romano terrace: the same tiles laid straight (site 088 / 080)
# v1.10 (site 077-088): 1F walls. One texture per storey-high wall face (V fitted to the storey, so no face is
# split at the dado line): terrace = marble dado 1.15 m + sage green; side galleries = marble-clad piers to the
# shop lintel (2.33 m) + sage band above.
GAL_WALL = "br_gal_wall|fv|zt%d|zb%d"
GAL_PIER = "br_gal_pier|fv|zt%d|zb%d"
CEIL_TILE = "br_ceiltile"           # 1F gallery / terrace / Romano: 60 x 120 ceiling boards (site 082 / 084)
RENDER = "br_render"                # arcade / passage / gallery walls: off-white cream render (site 012 / 033)
ROOM_TEX = {"ground": dict(floor="br_terrazzo", ceil=SOFFIT, wall="br_parapet"),
            "first": dict(floor=GAL_TILE, ceil=SOFFIT, wall="br_plaster_w")}
ROOM_TEX_BY_NAME = {      # per-room overrides (photos 14/17 tiles, 46 Jazz Kissa wood, 44/45 Romano)
    # v1.3: room floors/ceilings at 1.5-2x texture scale (fewer 240-texel subdivisions + luxels; r_speeds)
    "Teder bar": dict(floor="br_tile_walk|k1.5", ceil=SOFFIT, wall="br_parapet"),
    "Teder pizza": dict(floor="br_tile_walk|k1.5", ceil=SOFFIT, wall="br_tile_kit"),
    "Teder bar B": dict(floor="br_tile_walk|k1.5", ceil=SOFFIT, wall="br_parapet"),
    "Nuweiba": dict(floor="br_floor_dark", ceil="br_ceil_dark", wall="br_plaster_e"),
    "Jazz Kissa": dict(floor="br_wood_light|k1.5", ceil="br_wood_slat|k2", wall="br_wood_dark|k2"),
    "Romano": dict(floor="br_rom_floor|k1.5|rot|wa", ceil=CEIL_TILE, wall="br_parapet"),   # boards run N-S (site 157-159);
                                                                    #   v1.10: darker, browner boards (was br_floor_dark)
    "Club Rafi": dict(floor="br_terrazzo", ceil=SOFFIT, wall="br_stair_paint"),
    "Service corridor": dict(floor="br_terrazzo", ceil=SOFFIT, wall="br_plaster_n"),
}
TEX_COURT = dict(floor=YARD, ceil=SOFFIT, wall="@facade")
TEX_ARCADE = dict(floor=YARD, ceil=SOFFIT, wall=RENDER)
TEX_GALLERY = dict(floor=GAL_TILE, ceil=CEIL_TILE + "|rot|wa", wall=RENDER)   # W / E galleries: boards along y
TEX_OPEN1 = dict(floor=GAL_TILE, ceil=SOFFIT, wall="@facade")


def _b(r, z0, z1):
    return (r[0], r[1], z0, r[2], r[3], z1)


def _rp(r):
    return [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]


def _c(r):
    return ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)


# ------------------------------------------------------------------------------------------
# Mass
# ------------------------------------------------------------------------------------------

def courtyard_hole_ring():
    """Open-to-sky outline at roof level (metres, CW so segment_wall puts walls on the roof side)."""
    ux0, ux1 = spec.UPPER_FACADE_X
    y0, y1 = spec.S_FACADE_Y, spec.N_SETBACK_Y
    return [(ux0, y0), (ux0, y1), (ux1, y1), (ux1, y0)]


def fifth_ring():
    """Outline (CCW, metres) of the street-wing 4F, minus the courtyard notch."""
    x0, y0, x1, y1 = spec.FIFTH_RECT
    ux0, ux1 = spec.UPPER_FACADE_X
    sy = spec.S_FACADE_Y
    return [(x0, y0), (x1, y0), (x1, y1), (ux1, y1), (ux1, sy), (ux0, sy), (ux0, y1), (x0, y1)]


def _inside(r, R_):
    return r[0] >= R_[0] and r[1] >= R_[1] and r[2] <= R_[2] and r[3] <= R_[3]


def building_mass(L):
    fl = L["fl"]
    bands = [("ground", L["base"], fl["first"]), ("first", fl["first"], fl["second"]),
             ("second", fl["second"], fl["third"]), ("third", fl["third"], fl["roof"])]
    mass = []
    for _name, poly in spec.FOOTPRINT:
        pu = clean_poly(poly_u(poly))
        for band, z0, z1 in bands:
            mass.append(Prism(pu, z0, z1, {"side": FACADE_TEX[band], "top": ROOF, "bottom": SOFFIT}, "mass", band))
    # partial 5th storey (4F) on the street wing, set back from Jaffa Rd (courtyard notch carved by the voids)
    mass.append(Prism(_rp(rect_u(spec.FIFTH_RECT)), fl["roof"], fl["fifth_top"],
                      {"side": FACADE_TEX["fifth"], "top": ROOF, "bottom": SOFFIT}, "mass", "fifth"))
    for c in spec.STAIR_CORES:
        if _inside(c["rect"], spec.FIFTH_RECT):
            continue
        x0, y0, x1, y1 = rect_u(c["rect"])
        mass.append(Prism(_rp((x0, y0, x1, y1)), fl["roof"], fl["roof"] + U(spec.HEADHOUSE_H),
                          {"side": FACADE_TEX["third"], "top": ROOF}, "mass", "parapet"))
    t = U(spec.PARAPET_T)
    rings = [(poly_u(spec.OUTLINE_RING), fl["roof"], L["parapet"]),
             (poly_u(courtyard_hole_ring()), fl["roof"], L["parapet"]),
             (poly_u(fifth_ring()), fl["fifth_top"], L["parapet5"])]
    jaffa = fl["roof"] + U(spec.PARAPET_JAFFA_H)
    for r, z0, z1 in rings:
        for i in range(len(r)):
            p, q = r[i], r[(i + 1) % len(r)]
            top = jaffa if (r is rings[0][0] and p[1] == q[1] == PY(0.0)) else z1
            w = segment_wall(p, q, t, z0, top, FACADE_TEX["parapet"])
            if w:
                w.band = "parapet"
                w.tex["top"] = "br_parapet"
                mass.append(w)
    return mass


# ------------------------------------------------------------------------------------------
# Voids
# ------------------------------------------------------------------------------------------

def door_void(rect_m, side, a_from, a_to, z0, h_m, depth_m, tex, name):
    x0, y0, x1, y1 = rect_m
    e = 0.25   # metres inside the room
    if side in "EW":
        ya, yb = y0 + a_from, y0 + a_to
        xa, xb = (x1 - e, x1 + depth_m) if side == "E" else (x0 - depth_m, x0 + e)
    else:
        xa, xb = x0 + a_from, x0 + a_to
        ya, yb = (y1 - e, y1 + depth_m) if side == "N" else (y0 - depth_m, y0 + e)
    return Void(PX(xa), PY(ya), z0, PX(xb), PY(yb), z0 + U(h_m), name, "door", tex)


def building_voids(S, L):
    fl, ceil, sky = L["fl"], L["ceil"], L["sky"]
    V = S.voids
    vx0, vx1 = spec.GALLERY_VOID["x"]
    vy0, vy1 = spec.GALLERY_VOID["y"]
    cx0, cx1 = spec.COURT_X
    cy0, cy1 = spec.COURT_Y
    # ground: arcade + courtyard floor (shopfront to shopfront), covered by the gallery slab
    V.append(Void(*_b(rect_u((cx0, cy0, cx1, cy1)), 0, ceil["ground"]), name="Arcade", kind="arcade",
                  level="ground", tex=TEX_ARCADE))
    # open to the sky: slab opening (box; arc corners are filled back in), then between the upper facades
    # (column lines) above the 1st floor, then the north-wing 2F terrace
    ux0, ux1 = spec.UPPER_FACADE_X
    V.append(Void(*_b(rect_u((vx0, vy0, vx1, vy1)), 0, sky), name="Courtyard (Teder plaza)", kind="court",
                  tex=TEX_COURT))
    V.append(Void(*_b(rect_u((ux0, spec.S_FACADE_Y, ux1, vy1)), fl["first"], sky), name="", kind="court",
                  tex=TEX_OPEN1))
    V.append(Void(*_b(rect_u((ux0, vy1, ux1, spec.N_SETBACK_Y)), fl["second"], sky), name="", kind="court",
                  tex=dict(floor="br_tile_walk", ceil=SOFFIT, wall="@facade")))
    V.append(Void(*_b(rect_u(spec.S_WALKWAY), fl["first"], ceil["first"]), name="S walkway", kind="gallery",
                  level="first", tex=dict(TEX_GALLERY, ceil=SOFFIT)))        # site 119: plain plaster ceiling
    # 1st-floor gallery (covered by the overhanging upper floors) + north walkway
    gx0, gx1 = spec.GALLERY_1F_X
    pier = GAL_PIER % (ceil["first"], fl["first"])
    V.append(Void(*_b(rect_u((gx0, cy0, vx0, cy1)), fl["first"], ceil["first"]), name="W gallery",
                  kind="gallery", level="first", tex=dict(TEX_GALLERY, wall=pier)))
    V.append(Void(*_b(rect_u((vx1, cy0, gx1, cy1)), fl["first"], ceil["first"]), name="E gallery",
                  kind="gallery", level="first", tex=dict(TEX_GALLERY, floor=GAL_TILE_S, wall=pier)))
    V.append(Void(*_b(rect_u(spec.N_WALKWAY), fl["first"], ceil["first"]), name="N walkway (Romano terrace)",
                  kind="gallery", level="first",
                  tex=dict(TEX_GALLERY, ceil=CEIL_TILE, floor=GAL_TILE_S,          # boards along x; site 077 / 080:
                           wall=GAL_WALL % (ceil["first"], fl["first"]))))         #   straight tiles, sage + dado
    # passages
    ptex = dict(floor=PAVER, ceil=SOFFIT, wall=RENDER)       # site 011 / 036-039: pavers in both passages
    V.append(Void(*_b(rect_u(spec.GATE_PASSAGE), 0, U(spec.GATE_PASSAGE_H)), name="Gate passage", kind="passage",
                  level="ground", tex=dict(floor="br_gate_asph|k1.25", ceil=SOFFIT, wall=RENDER)))   # v1.9, site
                                                             #   107 / 151: worn grey asphalt driveway
    for name, r in (("North passage", spec.NORTH_PASSAGE), ("Nuweiba passage", spec.NE_VESTIBULE)):
        V.append(Void(*_b(rect_u(r), 0, ceil["ground"]), name=name, kind="passage", level="ground", tex=ptex))
    for r in spec.LIGHT_WELLS:
        V.append(Void(*_b(rect_u(r), 0, sky), name="", kind="recess",
                      tex=dict(floor="br_kerb", ceil=SOFFIT, wall="br_plaster_n")))
    # rooms + doors
    for room in spec.ROOMS:
        lv = room["level"]
        t = ROOM_TEX_BY_NAME.get(room["name"]) or (ROOM_TEX[lv] if room["kind"] == "room" else
                                                    dict(TEX_ARCADE, floor=PAVER))
        V.append(Void(*_b(rect_u(room["rect"]), fl[lv], ceil[lv]), name=room["name"], kind=room["kind"],
                      level=lv, tex=t))
        for d in room["doors"]:
            side, a, b = d[0], d[1], d[2]
            h = d[3] if len(d) > 3 else spec.DOOR_H
            depth = d[4] if len(d) > 4 else 0.8
            V.append(door_void(room["rect"], side, a, b, fl[lv], h, depth, t, room["name"] + " door"))
        for (side, a, b, sill, h) in room.get("windows", []):
            V.append(door_void(room["rect"], side, a, b, fl[lv] + U(sill), h, 0.8, t, room["name"] + " window"))
    for w in spec.FACADE_WINDOWS:
        V.extend(window_voids(w, L))
    V.extend(shopfront_voids(L, S))


def window_voids(w, L):
    out = []
    fl = L["fl"]
    face, line, (s0, s1) = w["face"], w["line"], w["span"]
    n = int((s1 - s0 + 1e-6) // w["pitch"])
    if n < 1:
        return out
    margin = ((s1 - s0) - n * w["pitch"]) / 2
    if w.get("photo"):
        return out            # painted in the photo facade texture (aligned per bay/storey)
    d = spec.WINDOW_DEPTH
    tex = dict(back=w.get("back", "br_window_dk|fit"), wall="br_parapet", floor="br_parapet", ceil="br_parapet")
    for floor in w["floors"]:
        z0 = fl[floor] + U(w["sill"])
        z1 = z0 + U(w["h"])
        for i in range(n):
            c = s0 + margin + (i + 0.5) * w["pitch"]
            out.append(_recess(face, line, c - w["w"] / 2, c + w["w"] / 2, z0, z1, d, tex))
    return [v for v in out if v]


def _recess(face, line, a, b, z0, z1, d, tex):
    facing = {"S": (0, -1, 0), "N": (0, 1, 0), "E": (1, 0, 0), "W": (-1, 0, 0)}[face]
    if face == "S":
        r = (a, line - 0.1, b, line + d)
    elif face == "N":
        r = (a, line - d, b, line + 0.1)
    elif face == "E":
        r = (line - d, a, line + 0.1, b)
    else:
        r = (line - 0.1, a, line + d, b)
    ru = rect_u(r)
    if ru[0] == ru[2] or ru[1] == ru[3]:
        return None
    return Void(*_b(ru, z0, z1), name="", kind="window", tex=tex, facing=facing)


# Shopfront kinds per bay (deterministic; photos 01/07/26/35/36/37): back texture of the shutter recess,
# optional glass height (m, the rest of the recess gets a transom plate) and decals.
SHOP_KINDS = {
    "shutter": dict(back="br_shutter|fva"),
    "g1": dict(back="br_shutter_g1|fva"),
    "g2": dict(back="br_shutter_g2|fva"),
    # (v1.9: the shutter of site 137 is on the WEST WALL of the gate passage, not on Jaffa Rd: fixtures.gate_passage)
    # v1.9 real courtyard shops (site 060-068): photo front up to the sign (glass_h), a BOX sign on the wall line
    # above it: box = (texture, height m, extra width m each side)
    "r22": dict(back="br_sf_r22|fit", glass_h=2.2, transom="br_mesh", box=("br_sg_22", 0.5, 0.05)),
    "moshe": dict(back="br_sf_moshe|fit", glass_h=2.45, transom="br_mesh", box=("br_sg_moshe", 0.7, 0.0)),
    "mizr25": dict(back="br_sf_mizr25|fit", glass_h=2.3, transom="br_mesh", box=("br_sg_mizr", 0.5, 0.0)),
    "br26": dict(back="br_sf_26|fit", glass_h=2.47, transom="br_mesh", box=("br_sg_70os", 1.4, 0.2)),
    "kohli": dict(back="br_sf_kohli|fit", glass_h=2.55, transom="br_mesh", box=("br_sg_kohli", 1.3, 0.0)),
    "para": dict(back="br_sf_para|fit", glass_h=2.6, transom="br_mesh", box=("br_sg_para", 0.75, 0.0)),
    "timber": dict(back="br_sf_timber|fit"),
    "mesh": dict(back="br_mesh"),
    "bars": dict(back="br_win_bars|fva"),
    "grille": dict(back="br_grille|fit"),      # v1.10, site 088: rust-brown scissor grille, stone sill, mesh transom
    "saffe": dict(back="br_shop_saffe|fit", aspect=1.6, transom="br_mesh"),
    "nuweiba": dict(back="br_shop_nuweiba|fit", aspect=2.0, transom="br_lintel|fv", sign="nuweiba"),
    "glass": dict(back="br_shopglass|fva", glass_h=2.0, transom="br_mesh"),
    "mizr": dict(back="br_shopglass|fva", glass_h=2.0, transom="br_mesh", sign="mizr"),
    "jaffa": dict(back="br_shop_jaffa|fit"),
    "studio": dict(back="br_studio|fit"),      # Teder FM studio window (PHOTO 40), next to the Teder bar
    # v1.6 glazed shopfronts (video2): interior crops behind drawn frames
    "clothes": dict(back="br_sf_clothes|fit"), "records": dict(back="br_sf_records|fit"),
    "purple": dict(back="br_sf_purple|fit"), "cafe": dict(back="br_sf_cafe|fit"),
    "dark": dict(back="br_sf_dark|fit"), "store": dict(back="br_sf_store|fit"),
}
# v1.9 (site 060-068): the real shops on their bays. West, S -> N: bay 1 Moshe Mol
# (065), bay 3 no. 22 (064), bays 4-5 the timber glazed doors of the Teder bar (063 / 064), bay 6 Y. Mizrahi 25
# (062), bay 7 Beit Romano 26 under the big fan sign (061); bay 8 is the Romano stair mouth (the real glazed bay of
# 060 has no place). East: bay 1 the purple-framed shop (066), bay 2 Achim Kohli 12 (067), bay 3 shutter + plants
# (068). Bays 0 / 2 west and 0 / 4-6 east keep the video-pass fronts (no site photo).
SHOPS_W_GF = ["clothes", "moshe", "studio", "r22", "timber", "timber", "mizr25", "br26", "shutter"]   # S -> N
SHOPS_E_GF = ["clothes", "para", "kohli", "g2", "dark", "records", "dark"]
SIGNS_W_GF = ["br_sign_odfim", None, None, None, None, None, None, None, None]
SIGNS_E_GF = ["br_sign_mitpara", None, None, None, "br_sign_tak", "br_sign_vinyl", None]
# v1.10 (site 084 / 088): most 1F fronts are closed scissor grilles between marble piers
SHOPS_W_1F = ["grille", "shutter", "grille", "bars", "grille", "grille", "bars", "saffe", "grille"]
SHOPS_E_1F = ["grille", "grille", "shutter", "grille", "bars", "grille", "grille"]
SHOPS_JAFFA = ["g1", "jaffa", "shutter", "g2", "jaffa", "g1", "shutter", "jaffa"]              # W -> E


_SHOP_ZMAX = [184]        # GF soffit (set by shopfront_voids): box signs end below it


def _shop(S, v, face, kind, z0, wall_line):
    """Texture the recess void v (facing `face`) as shopfront `kind`; add transom/sign decals to S.noclip."""
    k = SHOP_KINDS[kind]
    b = v.b
    back = {"E": b[0], "W": b[3], "S": b[4], "N": b[1]}[face]
    pdir = {"E": "+x", "W": "-x", "S": "-y", "N": "+y"}[face]
    a0, a1 = (b[1], b[4]) if face in "EW" else (b[0], b[3])
    z1 = b[5]
    tex = k["back"]
    gh = None
    if "aspect" in k:
        gh = int(round((a1 - a0) / k["aspect"]))
    elif "glass_h" in k:
        gh = U(k["glass_h"])
    if gh is not None and gh < z1 - z0 - 8:
        tex += "|zt%d|zb%d" % (z0 + gh, z0)
        S.noclip.append(plate(pdir, back, a0, a1, z0 + gh, z1, k["transom"], side="br_metal_blk"))
        if k.get("sign") == "nuweiba":
            m = (a0 + a1) // 2
            S.noclip.append(plate(pdir, back + (1 if pdir[0] == "+" else -1), m - 17, m + 17, z0 + gh + 4,
                                  min(z1 - 2, z0 + gh + 34), "br_sign_nuweiba|fit", side="br_metal_blk"))
    elif "|" in tex:
        tex += "|zt%d|zb%d" % (z1, z0)
    if k.get("box"):                  # v1.9: box sign on the wall line, from the top of the shop front upwards
        btex, bh, bx = k["box"]
        zt = min(z0 + gh + int(bh * 48), _SHOP_ZMAX[0] - 2)
        S.noclip.append(plate(pdir, wall_line, a0 - int(bx * 48), a1 + int(bx * 48), z0 + gh + 1, zt, btex + "|fit",
                              side="br_g_white", t=4))
    if k.get("sign") == "mizr":       # yellow 'Y. Mizrahi 25' board on the arcade wall above the shop
        S.noclip.append(plate(pdir, wall_line, a0 + 8, a1 - 8, z1 + 4, z1 + 26, "br_sign_mizr|fit", t=2))
    v.tex = dict(back=tex, wall="br_parapet", floor="br_parapet", ceil="br_parapet")
    return v


def shopfront_voids(L, S):
    """One shutter recess per column bay on the courtyard shopfronts (GF + 1F) and per shop on Jaffa Rd,
    each with its own shopfront texture (SHOPS_* sequences)."""
    fl = L["fl"]
    _SHOP_ZMAX[0] = L["ceil"]["ground"]
    sf = spec.SHOPFRONT
    d = sf["depth_u"] / spec.SCALE
    out = []
    for cols, face, lines, seqs in ((spec.COLUMNS_W, "E", (spec.COURT_X[0], spec.GALLERY_1F_X[0]),
                                     (SHOPS_W_GF, SHOPS_W_1F)),
                                    (spec.COLUMNS_E[:8], "W", (spec.COURT_X[1], spec.GALLERY_1F_X[1]),
                                     (SHOPS_E_GF, SHOPS_E_1F))):
        ys = [c[1] for c in cols]
        for i, (ya, yb) in enumerate(zip(ys, ys[1:])):
            a, b = ya + sf["gap"] / 2, yb - sf["gap"] / 2
            for line, z0, h, seq in ((lines[0], 0, sf["h0"], seqs[0]), (lines[1], fl["first"], sf["h1"], seqs[1])):
                if face == "E" and z0 == 0 and b > spec.NW["stair"][1]:
                    continue        # v1.7: the last west bay of the arcade is the mouth of the Romano stair
                v = _recess(face, line, a, b, z0, z0 + U(h), d, None)
                if v:
                    out.append(_shop(S, v, face, seq[i % len(seq)], z0, PX(line)))
                    signs = (SIGNS_W_GF if face == "E" else SIGNS_E_GF) if z0 == 0 else []
                    if i < len(signs) and signs[i]:     # fascia sign above the shop (video2 t38/t64)
                        S.noclip.append(plate("+x" if face == "E" else "-x", PX(line), PY(a) + 4, PY(b) - 4,
                                              z0 + U(h) + 4, z0 + U(h) + 30, signs[i] + "|fit", t=3))
    ss = spec.STREET_SHOPS
    k = 0
    for s0, s1 in ss["spans"]:
        n = int((s1 - s0) // ss["pitch"])
        m = ((s1 - s0) - n * ss["pitch"]) / 2
        for i in range(n):
            c = s0 + m + (i + 0.5) * ss["pitch"]
            v = _recess("S", 0.0, c - ss["w"] / 2, c + ss["w"] / 2, 0, U(ss["h"]), d, None)
            if v:
                out.append(_shop(S, v, "S", SHOPS_JAFFA[k % len(SHOPS_JAFFA)], 0, PY(0.0)))
            k += 1
    return out


# ------------------------------------------------------------------------------------------
# Stairs
# ------------------------------------------------------------------------------------------

def stair_dado(c, d, z0, z1):
    """Marble dado that FOLLOWS THE FLIGHTS and runs around the landings of one stair core (site photos
    072-075, 090, 111-117, 126-131): 1 u decal plates (noclip detail, like the posters). Sloped plates on the
    outer wall and on the divider beside each flight (sheared texture: the cap strip follows the slope, the
    top line starts one tread before the first riser so it meets the level dado of the landing), level plates
    around the far landing and beside the upper landing (cut at the 1F side doors). The ground-floor band is
    painted on the wall faces themselves (@wallz). c = spec core, d = geom.dogleg() result."""
    H, tex = STAIR_DADO_H, "br_stair_dado"
    axis, sgn, t = d["axis"], d["sgn"], d["tread"]
    lat0, lat1 = d["lat"]
    mid, dv = d["mid"], d["divider"]
    a_start, land0, b_far, near, far, z_land = d["a_start"], d["land0"], d["b_far"], d["near"], d["far"], d["z_land"]
    hp = H + 18                      # sloped plates: dado + one riser (the bottom edge hides inside the steps)

    def walls(half):                 # (outer wall, facing), (divider face, facing) of a lateral half
        lo = half[0] == lat0
        return ((lat0, 1) if lo else (lat1, -1)), ((mid - dv // 2, -1) if lo else (mid + dv // 2, 1))

    def level(wall, facing, a0, a1, za):     # level plate on a lateral wall
        if abs(a1 - a0) < 4:
            return []
        face = ("+y" if facing > 0 else "-y") if axis == 0 else ("+x" if facing > 0 else "-x")
        return [plate(face, wall, a0, a1, za, za + H, tex + "|fv", side="NULL")]

    (oa, fa), (da, fda) = walls(d["door_a"])
    (ob, fb), (db, fdb) = walls(d["door_b"])
    ma = (z_land - z0) / float(abs(land0 - a_start) + t)
    mb = (z1 - z_land) / float(abs(land0 - b_far) + t)
    if d.get("well"):                # real profile: open well, no divider wall -> outer walls only
        out = [sloped_plate(axis, oa, fa, a_start - sgn * t, z0 + H, land0, z_land + H, hp, tex),
               sloped_plate(axis, ob, fb, land0 + sgn * t, z_land + H, b_far, z1 + H, hp, tex)]
    else:
        out = [sloped_plate(axis, oa, fa, a_start - sgn * t, z0 + H, land0, z_land + H, hp, tex),
               sloped_plate(axis, da, fda, a_start, z0 + H + int(round(ma * t)), land0, z_land + H, hp, tex),
               sloped_plate(axis, ob, fb, land0 + sgn * t, z_land + H, b_far, z1 + H, hp, tex),
               sloped_plate(axis, db, fdb, land0, z_land + H + int(round(mb * t)), b_far, z1 + H, hp, tex)]
    # far landing: both outer walls + the far wall
    out += level(oa, fa, land0, far, z_land) + level(ob, fb, land0 + sgn * t, far, z_land)
    far_face = ("-x" if sgn > 0 else "+x") if axis == 0 else ("-y" if sgn > 0 else "+y")
    out.append(plate(far_face, far, lat0, lat1, z_land, z_land + H, tex + "|fv", side="NULL"))
    # upper landing (half B, near end): outer wall minus the 1F side doors, + the divider stub
    letter = ("N" if ob == lat1 else "S") if axis == 0 else ("E" if ob == lat1 else "W")
    spans = [tuple(sorted((b_far, near)))]
    for (side, f0, f1, lv) in c.get("doors", []):
        if side == letter and lv == "first":
            o = c["rect"][0] if axis == 0 else c["rect"][1]
            conv = PX if axis == 0 else PY
            g0, g1 = conv(o + f0), conv(o + f1)
            spans = [q for (s0, s1) in spans for q in ((s0, min(s1, g0)), (max(s0, g1), s1)) if q[1] - q[0] >= 4]
    for (s0, s1) in spans:
        out += level(ob, fb, s0, s1, z1)
    if not d.get("well"):
        out += level(db, fdb, b_far, a_start, z1)
    return out


def stair_cores(S, L):
    fl, ceil = L["fl"], L["ceil"]
    tex_core = dict(floor=STAIR_LAND, ceil=SOFFIT, wall="@wallz")
    for c in spec.STAIR_CORES:
        r = rect_u(c["rect"])
        zb = c.get("z0_u", 0)            # v1.7: core floor above grade (NE stair: first landing up 3 entry steps)
        tex = dict(tex_core, wall="@wallz%d" % zb) if zb else tex_core
        S.voids.append(Void(*_b(r, zb, ceil["first"]), name=c["name"], kind="stair", tex=tex))
        d = dogleg(r, c["near"], c["a_half"], zb, fl["first"], ceil["first"], spec.STAIR_TREAD_U,
                   spec.STAIR_RISER_MAX_U, c.get("entry_u", spec.STAIR_ENTRY_U), spec.STAIR_DIVIDER_U,
                   balust=c.get("balust", "{br_balust"), top_block=c.get("top_block_u", 0),
                   flight_w=getattr(spec, "STAIR_FLIGHT_W_U", None))
        S.detail += d["detail"]
        S.world += d["clip"]
        S.balust.append(d["alpha"])      # own func_wall per core (else the courtyard railing bmodel is
                                          # drawn from inside every stair and vice versa)
        S.noclip += stair_dado(c, d, zb, fl["first"])
        # framed Egyptian film posters (PHOTO 11/50) on the lobby side wall of the entry zone, bottom on the
        # dado top: lateral wall of half A between the door face and the first step
        # v1.7: only where spec says so (SW / SE are plain white stairwells; the Romano dressing is on the Romano
        # stair, src/nwcorner.py)
        if c["near"] in "EW":
            lat_wall, face = (r[1], "+y") if c["a_half"] == "lo" else (r[3], "-y")
        else:
            lat_wall, face = (r[0], "+x") if c["a_half"] == "lo" else (r[2], "-x")
        e = c.get("entry_u", spec.STAIR_ENTRY_U)
        a0, a1 = sorted((d["near"] - d["sgn"] * 8, d["near"] + d["sgn"] * (e - 8)))
        if c.get("lobby_posters"):
            S.noclip.append(plate(face, lat_wall, a0, a1, 58, 58 + int((a1 - a0) * 0.75), "br_posters1|fit",
                                  side="br_wood_dark"))
        if c.get("graffiti"):          # NE stair (site 091-097): tags on the white walls, grey graffiti door
            ne_stair_dressing(S, L, c, d, r, zb)
        if c.get("window"):
            stair_window(S, c, r, zb)
        # doors through the near wall (ground: half A, upper: half B), 8 u jambs
        nearc = d["near"]
        for half, z0, tag in ((d["door_a"], 0, "ground"), (d["door_b"], fl["first"], "first")):
            l0, l1 = half[0], half[1]          # full flight width (100 u)
            h = U(spec.DOOR_H)
            if zb and tag == "ground":
                # raised first landing: the door tunnel starts at the arcade kerb level and holds the entry steps
                # (16 u risers, 20 u treads, climbing away from the arcade); tunnel head 120 u above the landing
                assert c["near"] in "EW"
                zk = U(spec.ARCADE_KERB)
                sg = 1 if c["near"] == "W" else -1
                xo = nearc - sg * 64                     # arcade end of the tunnel
                v = Void(xo, l0, zk, nearc + sg * 8, l1, zb + h, c["name"] + " door", "door")
                v.tex = ROOM_TEX[tag]
                S.voids.append(v)
                n = (zb - zk) // 16
                up = "+x" if sg > 0 else "-x"
                if spec.PROFILE == "real":           # ~6 real risers instead of 3 x 16 u (glTF export)
                    n = max(1, round((zb - zk) / spec.NE_ENTRY_RISER_U))
                    tr = spec.NE_ENTRY_TREAD_U
                    for i in range(1, n + 1):
                        xa = xo + sg * (8 + tr * (i - 1))
                        xb = xa + sg * tr if i < n else nearc + sg * 8
                        S.detail.append(box(xa, l0, zk, xb, l1, zk + (zb - zk) * i / n, stair_fn(up), "stair"))
                    continue
                for i in range(1, n + 1):
                    xa = xo + sg * (8 + 20 * (i - 1))
                    xb = xa + sg * 20 if i < n else nearc + sg * 8
                    S.detail.append(box(xa, l0, zk, xb, l1, zk + 16 * i, stair_fn(up), "stair"))
                continue
            # door tunnel depth: 64 u reaches the next space on the 8 u grid; the real profile's 1 u grid leaves
            # the core wall off-grid (NE stair: X 31.4 -> 67 u from the E gallery wall), so 64 u stopped 3 u short
            # and a skin of wall closed the 1F door (tools/export/door_check.py)
            dd = 64 if spec.PROFILE != "real" else 72
            if c["near"] == "E":
                v = Void(nearc - 8, l0, z0, nearc + dd, l1, z0 + h, c["name"] + " door", "door")
            elif c["near"] == "W":
                v = Void(nearc - dd, l0, z0, nearc + 8, l1, z0 + h, c["name"] + " door", "door")
            elif c["near"] == "N":
                v = Void(l0, nearc - 8, z0, l1, nearc + dd, z0 + h, c["name"] + " door", "door")
            else:
                v = Void(l0, nearc - dd, z0, l1, nearc + 8, z0 + h, c["name"] + " door", "door")
            v.tex = ROOM_TEX[tag]
            S.voids.append(v)
        for (side, fa, fb, lv) in c.get("doors", []):
            S.voids.append(door_void(c["rect"], side, fa, fb, fl[lv], spec.DOOR_H, 0.8, ROOM_TEX[lv],
                                     c["name"] + " side door"))
        S.stairs.append((r, "ground", c["name"] + " UP"))
        S.stairs.append((r, "first", c["name"]))


def stair_window(S, c, r, zb):
    """Fixed window in a stair-core wall (v1.7 NE stair: north wall of the first landing, onto the Nuweiba
    passage; site 098 / 101): an opening through the wall + glass (S.glass: solid, see-through) + cream frame."""
    w = c["window"]
    assert w["side"] == "N"
    x0, x1 = PX(c["rect"][0] + w["span"][0]), PX(c["rect"][0] + w["span"][1])
    z0 = zb + U(w["sill"])
    z1 = z0 + U(w["h"])
    yw = r[3]
    S.voids.append(Void(x0, yw - 4, z0, x1, yw + 12, z1, c["name"] + " window", "opening",
                        dict(floor="br_parapet", ceil="br_parapet", wall="br_parapet")))
    S.glass.append(box(x0, yw + 3, z0, x1, yw + 5, z1, "br_glass", "glass"))
    for xx in (x0, (x0 + x1) // 2 - 2, x1 - 4):
        S.noclip.append(box(xx, yw + 1, z0, xx + 4, yw + 7, z1, "br_parapet", "decal"))
    for zz in (z0, z1 - 4):
        S.noclip.append(box(x0, yw + 1, zz, x1, yw + 7, zz + 4, "br_parapet", "decal"))


def ne_stair_dressing(S, L, c, d, r, zb):
    """NE stair (site 097): the grey graffiti door beside the entrance on the first landing. The wall graffiti
    (v1.7: two small plates) is now the fitted panel set of src/graffiti.py (v1.8)."""
    assert c["near"] == "W"
    x0, y0, x1, y1 = r
    H = STAIR_DADO_H
    lo, hi = d["door_a"], d["door_b"]
    nb = (hi if hi[0] > lo[0] else lo)                     # north half (the pocket under the upper landing)
    # grey steel door on the west wall of the pocket, next to the entrance
    ym = (nb[0] + nb[1]) // 2
    S.noclip.append(plate("+x", x0, ym - 22, ym + 22, zb, zb + 98, "br_ne_door|fit", side="br_metal_blk", t=2))


# ------------------------------------------------------------------------------------------
# Gallery slab opening with arched ends
# ------------------------------------------------------------------------------------------

def arc_points(end):
    """Arc vertices (units, raw) of one end of the slab opening, ordered W -> E.
    end='S': tip at the south (y0) bulging south; end='N': tip at y1 bulging north."""
    g = spec.GALLERY_VOID
    x0, x1 = PX(g["x"][0]), PX(g["x"][1])
    y0, y1 = PY(g["y"][0]), PY(g["y"][1])
    h = g["sagitta"] * spec.SCALE
    c = (x1 - x0) / 2.0
    R = (c * c + h * h) / (2 * h)
    th0 = math.asin(c / R)
    n = 2 * g["segs"]
    pts = []
    for i in range(n + 1):
        th = -th0 + 2 * th0 * i / n
        dx, dy = R * math.sin(th), R - R * math.cos(th)      # dy = 0 at the tip, h at the corners
        x = x0 if i == 0 else (x1 if i == n else int(round((x0 + x1) / 2.0 + dx)))
        dyi = int(round(dy)) if 0 < i < n else int(round(h))
        pts.append((x, y0 + dyi) if end == "S" else (x, y1 - dyi))
    return pts


def gallery_opening(S, L):
    """Fill the corners of the rectangular slab opening back in (arched ends) and outline it."""
    g = spec.GALLERY_VOID
    y0, y1 = PY(g["y"][0]), PY(g["y"][1])
    z1 = L["fl"]["first"]
    z0 = z1 - L["slab"]
    south, north = arc_points("S"), arc_points("N")

    tex = tsel(GAL_TILE, "br_parapet", SOFFIT)

    for pts, edge in ((south, y0), (north, y1)):
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            poly = clean_poly([(xa, edge), (xb, edge), (xb, yb), (xa, ya)])
            if poly:
                # func_detail (v1.3): the structural opening stays a rectangle; the 12 slanted arc planes no
                # longer split the courtyard's portal leaves / faces
                S.detail.append(prism_brush(poly, z0, z1, tex, "slab"))
    S.void_poly = south + list(reversed(north))      # CCW: S arc W->E, then N arc E->W


# ------------------------------------------------------------------------------------------
# Colonnade, railings, planters, beams, lights
# ------------------------------------------------------------------------------------------

def seg_card(p, q, off, t, z0, z1, tex):
    """Alpha panel along segment p->q (units), `off` units to the LEFT of the line, `t` thick; the two big
    faces carry tex, the rest NULL (for the func_wall railing)."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    l = math.hypot(dx, dy)
    lx, ly = -dy / l, dx / l
    pa = (int(round(p[0] + lx * off)), int(round(p[1] + ly * off)))
    qa = (int(round(q[0] + lx * off)), int(round(q[1] + ly * off)))
    w = segment_wall(pa, qa, t, z0, z1, tex)
    if not w:
        return None
    d = (dx / l, dy / l)

    def fn(c, n):
        return tex if abs(n[2]) < 0.1 and abs(n[0] * d[0] + n[1] * d[1]) < 0.2 else "NULL"
    return prism_brush(w.poly, z0, z1, fn, "card")


def offset_loop(loop, d):
    """Closed CCW loop (units) offset by d to the RIGHT (outside), with mitred vertices (float points)."""
    out = []
    n = len(loop)
    for i in range(n):
        p0, p1, p2 = loop[i - 1], loop[i], loop[(i + 1) % n]
        rn = []
        for a, b in ((p0, p1), (p1, p2)):
            dx, dy = b[0] - a[0], b[1] - a[1]
            l = math.hypot(dx, dy)
            rn.append((dy / l, -dx / l))
        mx, my = rn[0][0] + rn[1][0], rn[0][1] + rn[1][1]
        ml = math.hypot(mx, my)
        mx, my = mx / ml, my / ml
        k = d / (mx * rn[1][0] + my * rn[1][1])
        out.append((p1[0] + mx * k, p1[1] + my * k))
    return out


def loop_band(loop, d0, d1, z0, z1, tex, alpha=False):
    """One convex brush per loop edge covering the band between offsets d0..d1 (mitred, gap-free)."""
    a, b = offset_loop(loop, d0), offset_loop(loop, d1)
    out = []
    n = len(loop)
    for i in range(n):
        j = (i + 1) % n
        poly = clean_poly([a[i], a[j], b[j], b[i]])
        if not poly:
            continue
        if alpha:
            ex, ey = loop[j][0] - loop[i][0], loop[j][1] - loop[i][1]
            el = math.hypot(ex, ey)

            def fn(c, nn, ex=ex / el, ey=ey / el):
                return tex if abs(nn[2]) < 0.1 and abs(nn[0] * ex + nn[1] * ey) < 0.3 else "NULL"
            out.append(prism_brush(poly, z0, z1, fn, "card"))
        else:
            out.append(prism_brush(poly, z0, z1, tex, "rail"))
    return out


def gallery_railing(S, L, south, north):
    """Gallery balustrade on the slab edge (PLAN h 1.05, PHOTO 06/07) along the whole opening outline (straight
    sides + arched ends, mitred joints): cream concrete upstand (solid detail), white steel bar railing =
    alpha texture {br_rail on a 4 u panel (func_wall, rendermode 4; solid: it is the player blocker),
    light-grey handrail on top."""
    z = L["fl"]["first"]
    t = U(spec.GALLERY_RAIL_T)
    up, rh = U(spec.GALLERY_UPSTAND_H), U(spec.GALLERY_RAIL_H)
    loop = south + list(reversed(north))              # CCW around the opening; slab = right side
    S.detail += loop_band(loop, 0, t, z, z + up, "br_parapet")
    # (v1.3: no separate handrail band - the alpha texture's top bar is the handrail; -60 wpoly)
    S.rails += loop_band(loop, t / 2 - 2, t / 2 + 2, z + up, z + rh, "{br_rail|fv", alpha=True)


def colonnade(S, L):
    fl, ceil = L["fl"], L["ceil"]
    d = max(spec.COLUMN_MIN_U, spec.COLUMN_DIAM * spec.SCALE)
    all_cols = spec.COLUMNS_W + spec.COLUMNS_E + spec.COLUMNS_N
    zb = U(spec.COLUMN_BASE_H)
    if spec.PROFILE == "real":       # glTF export: smooth cylinders at the real diameter
        segs = spec.COLUMN_SEGS
        for (x, y) in all_cols:
            cx, cy = (x - spec.MAP_ORIGIN[0]) * spec.SCALE, (y - spec.MAP_ORIGIN[1]) * spec.SCALE
            S.detail.append(cylinder(cx, cy, d, 0, ceil["ground"], "br_colfull|fv", segs=segs))
            S.detail.append(cylinder(cx, cy, d, fl["first"], ceil["first"], "br_col|k2", segs=segs))
        all_cols = []
    for (x, y) in all_cols:
        # one brush per GF column: BLACK ~1.15 m base + white rough-render shaft in one texture (br_colfull, V
        # fitted to the height; site photos 012 / 015 / 033: every GF column, also at the north end)
        S.detail.append(hexagon(PXr(x), PYr(y), d, 0, ceil["ground"], "br_colfull|fv"))
        # gallery-level columns stacked on the GF ones: the same white render, no base (site 084 / 085 / 088)
        S.detail.append(hexagon(PXr(x), PYr(y), d, fl["first"], ceil["first"], "br_col|k2"))
    # tiled arcade walkway one kerb above the asphalt (sides + north strip); dark stone kerb face
    k = U(spec.ARCADE_KERB)
    cx0, cy0, cx1, cy1 = rect_u((spec.COURT_X[0], spec.COURT_Y[0], spec.COURT_X[1], spec.COURT_Y[1]))
    vx0, vx1 = PX(spec.GALLERY_VOID["x"][0]), PX(spec.GALLERY_VOID["x"][1])
    kn = PY(50.55)
    for (a, b, c_, e) in ((cx0, cy0, vx0, cy1), (vx1 + 8, cy0, cx1, cy1), (vx0, kn, vx1 + 8, cy1)):
        S.detail.append(box(a, b, 0, c_, e, k, tsel(PAVER, "br_kerb_dark|tl"), "kerb"))
    # gallery railing on the slab edge: straight sides + arcs
    z = fl["first"]
    t = U(spec.GALLERY_RAIL_T)
    south, north = arc_points("S"), arc_points("N")
    gallery_railing(S, L, south, north)
    # planters on the viewing strip, one per bay, against the railing: dark wooden trough + greenery card
    # on top + plants cascading over the slab edge down into the arcade (PHOTO 01/07/08: densest W and N)
    pl = spec.PLANTER
    pd, ph, half = U(pl["depth"]), U(pl["h"]), pl["len"] / 2
    trough = tsel("br_grass", "br_wood_dark")
    for side, cols, x_in, x_out in (("W", spec.COLUMNS_W, vx0 - t - pd, vx0 - t),
                                    ("E", spec.COLUMNS_E[:8], vx1 + t, vx1 + t + pd)):
        ys = [c[1] for c in cols]
        for i, (ya, yb) in enumerate(zip(ys, ys[1:])):
            m = (ya + yb) / 2
            y0, y1 = PY(m - half), PY(m + half)
            S.detail.append(box(x_in, y0, z, x_out, y1, z + ph, trough, "prop"))
            S.plants.append(card("+x", (x_in + x_out) // 2, y0 - 8, y1 + 8, z + ph - 8, z + ph + 40, "{br_plants2|fv"))
            # v1.5 (video t300/t309/t381): long pothos curtains on EVERY bay, both sides, 2.0-2.8 m below the rail
            yc0, yc1 = PY(ya + 0.35), PY(yb - 0.35)
            xc = vx0 + 1 if side == "W" else vx1 - 2
            drop = U((2.8, 2.15, 2.5)[(i + (side == "E")) % 3])
            S.plants.append(card("+x", xc, yc0, yc1, z + up_h() - drop, z + up_h(), "{br_pothos|fv"))
            # split AC units standing on the viewing strip by the rail (PHOTO 07, W gallery towards NW)
            if side == "W" and i in (5, 7):
                yy = PY(yb - 0.3)
                S.detail.append(box(x_in + 4, yy - 40, z, x_out, yy, z + 29,
                                    tsel("br_beam", "br_beam", px="br_ac|fit", nx="br_ac|fit"), "prop"))
    # (v1.5: the wooden planter-benches along the void edges became beer-garden sets / planters, src/fixtures.py)
    # north-wing 2F terrace: planter troughs along its edge (white troughs, PHOTO 01/08)
    ux0, ux1 = PX(spec.UPPER_FACADE_X[0]), PX(spec.UPPER_FACADE_X[1])
    ny = PY(spec.GALLERY_VOID["y"][1])
    S.detail.append(box(ux0, ny, fl["second"], ux1, ny + 24, fl["second"] + 24, tsel("br_grass", "br_parapet"), "prop"))
    S.plants.append(card("+y", ny + 11, ux0, ux1, fl["second"] + 16, fl["second"] + 64, "{br_plants2|fv"))
    # light-grey steel beams across the N/middle courtyard at ~+10 m, E rail, W louvre awning
    cb = spec.CROSS_BEAM
    zb0 = U(cb["z"])
    zb1 = zb0 + max(16, U(cb["h"]))
    bw = max(8, U(cb["w"])) // 2
    y = cb["y"][0]
    while y <= cb["y"][1] + 1e-6:
        yu = PY(y)
        S.detail.append(box(ux0 - 8, yu - bw, zb0, ux1 + 8, yu + bw, zb1, "br_beam|k3", "beam"))
        y += cb["pitch"]
    er = spec.E_RAIL
    S.detail.append(box(ux1 - U(er["w"]), PY(er["y"][0]), U(er["z"]), ux1, PY(er["y"][1]), U(er["z"]) + U(er["h"]),
                        "br_paint_blue|k3", "beam"))
    aw = spec.AWNING
    ax0, ax1 = (ux0, ux0 + U(aw["width"])) if aw["side"] == "W" else (ux1 - U(aw["width"]), ux1)
    z_hi, z_lo = U(aw["z"]), U(aw["z"]) - U(aw["drop"])
    y = aw["y"][0]
    louvre = lambda c, n: "br_louvre|rot|k2" if abs(n[2]) > 0.7 else "br_paint_blue|k2"
    while y + 1.0 < aw["y"][1]:
        ya, yb = PY(y), PY(min(y + aw["panel"], aw["y"][1]))
        za, zb = (z_hi, z_lo) if aw["side"] == "W" else (z_lo, z_hi)
        S.detail.append(sheared_slab(ax0, ax1, ya + 8, yb - 8, za, zb, max(4, U(aw["t"])), louvre, "beam"))
        y += aw["panel"]
    # drain grates / manhole on the courtyard centre line (PHOTO 01/02: X ~23; Y ~17, 21, 30)
    for yd in (17.0, 21.0, 30.0):
        xd, ydu = PX(23.05), PY(yd)
        S.noclip.append(box(xd - 14, ydu - 14, 0, xd + 14, ydu + 14, 1, tsel("br_drain|fit", "br_metal_blk"), "decal"))
    # festoon strings: src/details.py (v1.3 criss-cross layout)


def up_h():
    return U(spec.GALLERY_UPSTAND_H) + 4


def street_front(S, L):
    """Jaffa Rd canopy + cornice, the gate (piers + open leaves) in the gate passage, and the street-side
    decals: YBOX graffiti lintel (PHOTO 52), boom barrier (19), Romano/TEDER sign board over a poster door
    (21), exit signs, canopy fluorescent battens (20)."""
    c = spec.STREET_CANOPY
    cz0, cz1 = PZ(c["soffit"]), PZ(c["soffit"] + c["t"])
    S.detail.append(box(PX(c["span"][0]), PY(-c["depth"]), cz0, PX(c["span"][1]), PY(0.0), cz1,
                        tsel(ROOF, "br_canopy_fas|fv", SOFFIT), "canopy"))
    xa = c["span"][0] + 1.0
    while xa < c["span"][1] - 1.0:            # fluorescent battens under the canopy soffit (texlight)
        x = PX(xa)
        S.noclip.append(box(x - 28, PY(-c["depth"] / 2) - 3, cz0 - 3, x + 28, PY(-c["depth"] / 2) + 3, cz0,
                            tsel("br_metal_blk", "br_metal_blk", "br_fluor|fit"), "decal"))
        xa += spec.LIGHTING["canopy_pitch"]
    co = spec.CORNICE
    top = L["parapet"]
    S.detail.append(box(PX(4.2), PY(-co["depth"]), top - U(co["t"]), PX(42.3), PY(0.0), top + 8, "br_parapet",
                        "canopy"))
    g = spec.GATE
    gx0, _, gx1, _ = rect_u(spec.GATE_PASSAGE)
    oa, ob = PX(g["opening"][0]), PX(g["opening"][1])
    gy = PY(g["y"])
    hp = U(spec.GATE_PASSAGE_H)
    # v1.9 (site 107 / 152): the fixed gate panels are white steel: west = no-parking sign + food poster on the
    # street side; east = the pedestrian double door with posters on the courtyard side (red grille in front of
    # its street side, src/fixtures.py)
    S.detail.append(box(gx0, gy - 8, 0, oa, gy + 8, hp, tsel("br_g_white", "br_g_white", ny="br_g_wpier|fit"), "wall"))
    S.detail.append(box(ob, gy - 8, 0, gx1, gy + 8, hp, tsel("br_g_white", "br_g_white", py="br_g_part|fit"), "wall"))
    # gate leaves: src/fixtures.py (v1.5: red barred see-through leaves + white leaves, video t312)
    # YBOX graffiti mural on the lintel band between the passage soffit and the canopy (street side)
    S.noclip.append(plate("-y", PY(0.0), gx0, gx1, hp, cz0, "br_graf_ybox|fit", side="br_lintel"))
    # (boom barrier: v1.9 src/entrance.py street())
    # Romano / TEDER / Sussie's Art Bay board over a poster-covered door, W wall of the gate passage
    wx = PX(spec.GATE_PASSAGE[0])
    S.noclip.append(plate("+x", wx, PY(3.0), PY(4.6), U(2.3), U(3.5), "br_sign_romano|fit", t=2))
    # (v1.9: the poster door under it is the second graffiti shutter of site 152, src/fixtures.py)
    # (v1.10: the poster plate at Y 8.4-9.4 on the E wall hung across the SE stair doorway -> gone)
    # green exit lightboxes (PHOTO 02/31): gate passage courtyard mouth, north passage mouth
    zc = L["ceil"]["ground"]
    for y_, face in ((spec.COURT_Y[0], "+y"), (spec.NORTH_PASSAGE[1] + 0.3, "-y")):
        xm = PX(22.65) if face == "+y" else PX(25.0)
        S.noclip.append(plate(face, PY(y_), xm - 10, xm + 10, zc - 12, zc, "br_exit|fit", t=3, both=True))
    # WWW.TEDER.FM sign band over the north colonnade bay (PHOTO 01/07, day: white letters on black)
    yn = PYr(spec.COLUMNS_N[0][1])
    S.noclip.append(plate("-y", yn + 2, PX(21.3), PX(24.9), U(2.85), U(2.85) + 22, "br_tederfm|fit", t=4,
                          both=True))
    # event banner across the courtyard at gallery-parapet height (PHOTO 34, lit pink-red letters)
    vx0, vx1 = PX(spec.GALLERY_VOID["x"][0]), PX(spec.GALLERY_VOID["x"][1])
    zr = L["fl"]["first"] + U(spec.GALLERY_RAIL_H)
    S.noclip.append(plate("-y", PY(38.0) + 1, vx0, vx1, zr + 4, zr + 56, "br_tederfm_lit|fit", t=2, both=True))


def seg_plate(a, b, z0, z1, tex, out=2):
    """Decal plate on a (slanted) facade: segment a->b (units, on the facade line of a CCW outline), `out` units
    proud of it on the outside (right of a->b); tex on the outer face only."""
    p, q = a, b
    w = segment_wall(q, p, out, z0, z1, tex)          # left of q->p = outside
    if not w:
        return None
    dx, dy = q[0] - p[0], q[1] - p[1]
    l = math.hypot(dx, dy)
    on = (dy / l, -dx / l)

    def fn(c, n):
        return tex if n[0] * on[0] + n[1] * on[1] > 0.9 else "br_metal_blk"
    return prism_brush(w.poly, z0, z1, fn, "decal")


def park_gf(S, L):
    """Ground floor of the slanted park (north) facades (PHOTO 23/28): barred windows and graffiti shutters
    as decal plates between the Jazz Kissa tunnel and the north passage, and east of it."""
    def on_edge(e0, e1, x):            # point on the grid-snapped facade line (units), at real x
        a, b = (PX(e0[0]), PY(e0[1])), (PX(e1[0]), PY(e1[1]))
        t = (PX(x) - a[0]) / (b[0] - a[0])
        return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
    k = 0
    for e0, e1, xs in (((4.2, 68.5), (22.0, 65.0), (10.0, 13.3, 16.6, 19.9)),
                       ((27.3, 64.0), (42.3, 61.0), (None, None, 36.6, 40.0))):   # v1.9: site 008 cable wall
        for xc in xs:
            if xc is None:
                k += 1
                continue
            if k % 2 == 0:
                w, z0, z1, tex = 1.3, U(0.9), U(2.5), "br_win_bars|fit"
            else:
                w, z0, z1, tex = 2.6, 0, U(2.8), ("br_shutter_g2|fit" if k % 4 == 1 else "br_shutter_g1|fit")
            # the CCW outline runs E -> W along the north facades: pass the plate's ends in that order
            b = seg_plate(on_edge(e0, e1, xc + w / 2), on_edge(e0, e1, xc - w / 2), z0, z1, tex)
            if b:
                S.noclip.append(b)
            k += 1


def venue_decals(S, L):
    """Interior/venue decals: gig posters in the Teder bar (PHOTO 21), tall black-barred windows on the Romano
    terrace wall between its doors (16)."""
    y0 = PY(29.6)
    for xc in (9.2, 10.6, 12.0):      # (v1.3: the W wall holds the back-bar, src/details.py)
        S.noclip.append(plate("+y", y0, PX(xc - 0.5), PX(xc + 0.5), U(1.0), U(2.25), "br_posters2|fit"))
    S.noclip.append(plate("+y", y0, PX(13.0), PX(15.2), U(1.0), U(2.65), "br_posters1|fit"))
    z = L["fl"]["first"]
    # (v1.10: the terrace north wall = src/firstfloor.py terrace(), site 077-087)
    # terrace south wall by the stair top (078 / 079): black security door, framed Egyptian film poster over a
    # timber bench
    yS = PY(spec.N_WALKWAY[1])
    tx = PX(spec.NW["stair_top_x"])
    S.noclip.append(plate("+y", yS, tx + 14, tx + 60, z, z + 100, "br_blkdoor2|fit", side="br_stair_dado", t=2))
    S.noclip.append(plate("+y", yS, tx + 88, tx + 124, z + 44, z + 114, "br_film79|fit", side="br_wood_dark", t=2))
    S.detail.append(box(tx + 76, yS, z, tx + 148, yS + 16, z + 22, tsel("br_wood_dark", "br_wood_dark"), "prop"))


def park_decor(S, L):
    """Park side: Jazz Kissa red/white paper lanterns (PHOTO 47; v1.5: under the awning of src/fixtures.py), Cassata cart (48)."""
    post = "br_metal_blk"
    h = U(2.7)          # lantern height (v1.5: hung under the corrugated awning, src/fixtures.py)
    k = 0
    for xl in (5.2, 6.4, 7.6, 8.8):
        for yl in (69.6, 70.8):
            tex = "{br_lantern_r|fit" if k % 2 == 0 else "{br_lantern_w|fit"
            cx, cy = PX(xl), PY(yl)
            zt = h - 6 - 4 * (k % 3)
            S.deco.append(card("+x", cx, cy - 11, cy + 11, zt - 38, zt, tex))
            S.deco.append(card("+y", cy, cx - 11, cx + 11, zt - 38, zt, tex))
            k += 1
    # Cassata ice-cream cart: stainless body, white awning with green scalloped valance
    cx0, cx1, cy0, cy1 = PX(10.9), PX(12.3), PY(68.7), PY(69.5)
    S.detail.append(box(cx0, cy0, 0, cx1, cy1, U(0.95), tsel("br_beam", "br_beam"), "prop"))
    for x in (cx0, cx1 - 2):
        S.detail.append(box(x, cy0 + 8, U(0.95), x + 2, cy0 + 10, U(2.1), post, "prop"))
    ax0, ax1, ay0, ay1, az = cx0 - 12, cx1 + 12, cy0 - 16, cy1 + 16, U(2.1)
    S.detail.append(box(ax0, ay0, az, ax1, ay1, az + 4, tsel("br_soffit", "br_soffit"), "prop"))
    S.deco.append(card("+y", ay0 - 1, ax0, ax1, az - 14, az + 2, "{br_cassata|fv"))
    S.deco.append(card("+y", ay1, ax0, ax1, az - 14, az + 2, "{br_cassata|fv"))
    S.deco.append(card("+x", ax0 - 1, ay0, ay1, az - 14, az + 2, "{br_cassata|fv"))
    S.deco.append(card("+x", ax1, ay0, ay1, az - 14, az + 2, "{br_cassata|fv"))


# ------------------------------------------------------------------------------------------
# East passage through the neighbouring plot + Simtat Beit HaBad
# ------------------------------------------------------------------------------------------

def east_passage(S, L, hotel):
    ep = spec.EAST_PASSAGE_OUT
    base = L["base"]
    (x0, x1), (s0, s1), (n0, n1) = ep["x"], ep["south"], ep["north"]

    def ys(x):
        return s0 + (s1 - s0) * (x - x0) / (x1 - x0)

    def yn(x):
        return n0 + (n1 - n0) * (x - x0) / (x1 - x0)

    def lattice(xm, y_a, y_b):
        """Integer point ON the wall reference line (PX(x0), PY(y_a))-(PX(x1), PY(y_b)) nearest to real x.
        Strip vertices must lie exactly on the wall planes, else the floor/roof strips and the hotel
        pieces leave sub-unit cracks and slivers (dark seams, hidden faces) along the slanted walls."""
        ax, ay, bx, by = PX(x0), PY(y_a), PX(x1), PY(y_b)
        if spec.PROFILE == "real":       # fine grid: few/no lattice points on the line -> nearest integer point
            xu = PX(xm)
            return (xu, int(round(ay + (by - ay) * (xu - ax) / float(bx - ax))))
        g = math.gcd(bx - ax, abs(by - ay)) or 1
        sx, sy = (bx - ax) // g, (by - ay) // g
        k = round((PX(xm) - ax) / sx) if xm not in (x0, x1) else (0 if xm == x0 else g)
        return (ax + k * sx, ay + k * sy)

    def strip(xa, xb):
        return clean_poly([lattice(xa, s0, s1), lattice(xb, s0, s1), lattice(xb, n0, n1), lattice(xa, n0, n1)])

    rise = U(ep["rise"])
    rx0, rx1 = ep["ramp_x"]
    ceil_z = rise + U(ep["ceil"])
    top = min(PZ(hotel["h"]), L["sky"] - 16)
    hx0, hy0, hx1, hy1 = hotel["rect"]

    def ntex(c, n):
        if n[2] > 0.7:
            return ROOF
        if n[2] < -0.7:
            return SOFFIT
        return "br_plaster_s" if abs(n[0]) > 0.02 and abs(n[1]) > 0.02 else nb_win("br_nb_white")

    south = clean_poly(poly_u([(hx0, hy0), (hx1, hy0), (hx1, ys(hx1)), (hx0, ys(hx0))]))
    north = clean_poly(poly_u([(hx0, yn(hx0)), (hx1, yn(hx1)), (hx1, hy1), (hx0, hy1)]))
    for poly in (south, north):
        S.world.append(prism_brush(poly, base, top, ntex, "neighbour"))
    S.world.append(prism_brush(strip(x0, x1), ceil_z, top, ntex, "neighbour"))      # passage roof
    # floor: ramp (sloped top) then a flat landing at the door level
    ux0, ux1 = PX(rx0), PX(rx1)
    S.world.append(sloped_prism(strip(x0, rx1), base, lambda x, y: (x - ux0) / (ux1 - ux0) * rise,
                                "br_terrazzo", "ground"))           # video2 t202-t216: terrazzo corridor
    S.world.append(prism_brush(strip(rx1, x1), base, rise, "br_terrazzo", "ground"))
    # double-door frame at the lane end
    dx = PX(ep["door_x"])
    for yy in (PY(ys(ep["door_x"])), PY(yn(ep["door_x"])) - 12):
        S.detail.append(box(dx, yy, rise, dx + 12, yy + 12, ceil_z, "br_metal_blk", "gate"))
    c = strip(x0, x1)
    S.voids.append(Void(min(p[0] for p in c), min(p[1] for p in c), 0, max(p[0] for p in c),
                        max(p[1] for p in c), ceil_z, "", "plan_only"))
    S.labels.append(((PX(x0) + PX(x1)) // 2, PY((ys(52.0) + yn(52.0)) / 2) + 40, "ground", "East passage (+1.1 m)"))
    S.labels.append(((PX(hx0) + PX(hx1)) // 2, (PY(hy0) + PY(ys(52.0))) // 2, None, hotel["name"]))
    # Simtat Beit HaBad: lane floor rising to the door level, dead end at Y 52
    lx0, ly0, lx1, ly1 = rect_u(spec.LANE["rect"])
    ry1 = PY(spec.LANE["rise_y"][1])
    lane = tsel("br_road", "br_kerb")
    S.world.append(box(lx0, ly0, base, lx1, ly1, 0, lane, "ground"))
    S.world.append(ramp(lx0, ly0, lx1, ry1, 0, rise, "+y", lane, "ground"))
    S.world.append(box(lx0, ry1, 0, lx1, ly1, rise, lane, "ground"))
    S.labels.append(((lx0 + lx1) // 2, (ly0 + ly1) // 2, None, "Simtat Beit HaBad"))


# ------------------------------------------------------------------------------------------
# Surroundings
# ------------------------------------------------------------------------------------------

def nb_win(name):
    """Neighbour facade with windows: one texture height = one storey (160 u), anchored at the roof line."""
    import textures
    return "%s|tl|sv%.4f" % (name, 160.0 / textures.size(name)[1])
NEIGHBOUR_TEX = {              # name -> (facade texture, has street shopfronts on its GF)
    "Jaffa 7": ("br_nb_ochre", True), "Jaffa 11": ("br_nb_ochre", True), "opposite row": ("br_nb_ochre", True),
    "NW tower": ("br_nb_white", False), "Beit HaBad 1": ("br_nb_white", False),
    "north of park": ("br_nb_white", False), "east of lane": ("br_park_fac", False),
    "pocket garden wall": ("br_plaster_n", False), "closed footway": ("br_plaster_n", False),
}


def prop_tex(name, tex):
    """Texture function for spec.PROPS entries (photos 31-33/36: wooden benches/tables, black steel)."""
    if tex == "DEV_BAR":
        return tsel("br_wood_light", "br_wood_dark")
    if tex == "DEV_PLANTER":
        return tsel("br_grass", "br_wood_dark")
    if tex == "DEV_RAIL":
        return tsel("br_metal_blk", "br_kerb_rw|rot")
    if name.startswith("bleacher"):
        return tsel("br_wood_light", "br_wood_light")
    if "table" in name:
        return tsel("br_wood_light", "br_metal_blk", "br_metal_blk")
    if "crates" in name:
        return tsel("br_wood_light", "br_wood_dark")
    if "bench" in name:
        return tsel("br_wood_light", "br_wood_dark")
    if name == "bus":
        return tsel(ROOF, "br_beam", "br_metal_blk")
    if name.startswith("car"):
        body = {"car 1": "br_paint_blue", "car 2": "br_metal_blk", "car 3": "br_beam"}[name]
        return tsel(body, body)
    if name.startswith("dumpster"):
        return tsel("br_dumpster_t", "br_dumpster|fit")
    return tsel("br_wood_light", "br_wood_dark")


def surroundings(S, L):
    base, sky = L["base"], L["sky"]
    bx0, by0, bx1, by1 = rect_u(spec.MAP_BOUNDS)
    W = S.world
    # ground slabs go FIRST in the world list: where they overlap the building mass (the lawn runs under
    # the slanted north wing), hlcsg keeps the later brush's coplanar z=0 face, i.e. the room/passage floor
    # (v1 showed grass in the north passage and the Jazz Kissa park tunnel).
    J = spec.JAFFA_RD
    yc = (J["road"][0] + J["road"][1]) / 2           # road centre line: double yellow (br_road_y, PHOTO 26)
    ycl0, ycl1 = PY(yc - 2.0), PY(yc + 2.0)
    ground = [box(bx0, by0, base - 56, bx1, ycl0, base, "br_road|k2", "ground"),
              box(bx0, ycl0, base - 56, bx1, ycl1, base, "br_road_y", "ground"),
              box(bx0, ycl1, base - 56, bx1, by1, base, "br_road|k2", "ground")]
    # sidewalks: grey tiles, kerb painted red/white in front of Beit Romano (PHOTO 19/20/26)
    # north sidewalk: in front of Beit Romano the pink / grey terrazzo band at the building + concrete to the
    # kerb (site 137 / 152; one texture over the full depth, top edge = building line); dark pavers elsewhere
    # (site 138). Same slab, split only where the texture changes.
    fx0, fx1 = PX(spec.STREET_CANOPY["span"][0]), PX(spec.STREET_CANOPY["span"][1])
    # v1.9: the pink / grey terrazzo is only INSIDE the gate mouth (site 150 / 152: the strips along the passage
    # walls, src/fixtures.py); the public sidewalk is dark pavers along the whole frontage (138 / 149) -> one slab
    ground.append(box(bx0, PY(J["sidewalk_n"][0]), base, bx1, PY(J["sidewalk_n"][1]), 0,
                      tsel("br_sidewalk|k2|wa", "br_kerb_rw|fv"), "ground"))
    ground.append(box(bx0, PY(J["sidewalk_s"][0]), base, bx1, PY(J["sidewalk_s"][1]), 0,
                      tsel("br_sidewalk|k2|wa", "br_kerb|fv"), "ground"))
    P = spec.PARK
    lx0, ly0, lx1, ly1 = P["lawn"]
    px0, py0, px1, py1 = P["path"]
    pm = py0 + 2.0          # green bike lane (PHOTO 28) on the facade side of the path, pavers beyond
    ground.append(box(PX(lx0), PY(ly0), base, PX(lx1), PY(py0), 0, tsel("br_grass|k2.5", "br_kerb"), "ground"))
    ground.append(box(PX(px0), PY(py0), base, PX(px1), PY(pm), 0, "br_bikelane|k2", "ground"))
    ground.append(box(PX(px0), PY(pm), base, PX(px1), PY(py1), 0, "br_pavers|k1.5", "ground"))
    ground.append(box(PX(lx0), PY(py1), base, PX(lx1), PY(ly1), 0, tsel("br_grass|k2.5", "br_kerb"), "ground"))
    W[0:0] = ground
    for n in spec.NEIGHBOURS:
        if n.get("passage"):
            east_passage(S, L, n)
            continue
        r = rect_u(n["rect"])
        top = min(PZ(n["h"]), sky - 16)
        ftex, street = NEIGHBOUR_TEX.get(n["name"], ("br_plaster_n", False))
        side = nb_win(ftex) if ftex.startswith(("br_nb", "br_park")) else ftex + FAR
        z_split = L["fl"]["first"] if street and top > L["fl"]["first"] + 64 else base
        if z_split > base:      # street-facing shopfronts on the ground floor
            W.append(prism_brush(_rp(r), base, z_split, tsel(ROOF, "br_jaffa_plas", py="br_shop_jaffa|fva",
                                                              ny="br_shop_jaffa|fva"), "neighbour"))
        W.append(prism_brush(_rp(r), z_split, top, tsel(ROOF, side, SOFFIT), "neighbour"))
        S.labels.append(((r[0] + r[2]) // 2, (r[1] + r[3]) // 2, None, n["name"]))
    for (x0, y0, x1, y1, h) in spec.END_CAPS:
        r = rect_u((x0, y0, x1, y1))
        W.append(box(r[0], r[1], base, r[2], r[3], PZ(h), tsel("br_parapet" + FAR, "br_plaster_n" + FAR), "neighbour"))
    # trees: src/details.py (v1.3 card crowns)
    for (name, r, z0, h, tex) in spec.PROPS:
        ru = rect_u(r)
        S.detail.append(box(ru[0], ru[1], PZ(z0), ru[2], ru[3], PZ(z0) + U(h), prop_tex(name, tex), "prop"))
        if name == "bus":       # window band on all four sides
            zw0, zw1 = PZ(z0) + U(1.2), PZ(z0) + U(2.6)
            S.noclip.append(plate("-y", ru[1], ru[0] + 16, ru[2] - 16, zw0, zw1, "br_window_dk|fv"))
            S.noclip.append(plate("+y", ru[3], ru[0] + 16, ru[2] - 16, zw0, zw1, "br_window_dk|fv"))
            S.noclip.append(plate("-x", ru[0], ru[1] + 8, ru[3] - 8, zw0, zw1, "br_window_dk|fit"))
            S.noclip.append(plate("+x", ru[2], ru[1] + 8, ru[3] - 8, zw0, zw1, "br_window_dk|fit"))
    sky_lid(S, L)
    hints(S, L)
    t = 16
    zb, zt = base - 56 - t, sky
    for b in ((bx0 - t, by0 - t, zb, bx1 + t, by1 + t, zb + t), (bx0 - t, by0 - t, zt, bx1 + t, by1 + t, zt + t),
              (bx0 - t, by0 - t, zb, bx0, by1 + t, zt + t), (bx1, by0 - t, zb, bx1 + t, by1 + t, zt + t),
              (bx0 - t, by0 - t, zb, bx1 + t, by0, zt + t), (bx0 - t, by1, zb, bx1 + t, by1 + t, zt + t)):
        W.append(box(*b, "sky", "sky"))


def hints(S, L):
    """HINT planes (spec.HINTS): 2 u brushes, HINT on the face at the given coordinate, SKIP elsewhere."""
    for axis, v, (a0, a1), (b0, b1) in spec.HINTS:
        if axis == "x":
            x = PX(v)
            b = box(x - 2, PY(a0), U(b0), x, PY(a1), U(b1), tsel("SKIP", "SKIP", px="HINT"), "hint", solid=False)
        elif axis == "y":
            y = PY(v)
            b = box(PX(a0), y - 2, U(b0), PX(a1), y, U(b1), tsel("SKIP", "SKIP", py="HINT"), "hint", solid=False)
        else:
            z = U(v)
            b = box(PX(a0), PY(b0), z - 2, PX(a1), PY(b1), z, tsel("HINT", "SKIP", "SKIP"), "hint", solid=False)
        S.world.append(b)


def sky_lid(S, L):
    """Solid sky from the main roof level (680 u) to SKY_TOP everywhere except the open-air columns
    (spec.SKY_COLUMNS): separates the outdoor volumes for VIS (no PVS links over the roofs). Roof tops,
    parapet tops and headhouses inside it are removed by CSG; faces towards a column stay visible."""
    z0, z1 = L["fl"]["roof"], L["sky"]
    bx0, by0, bx1, by1 = rect_u(spec.MAP_BOUNDS)
    slab = [Prism(_rp((bx0, by0, bx1, by1)), z0, z1, {"side": "sky", "top": "sky", "bottom": "sky"}, "sky")]
    cols = [Void(*_b(rect_u(r), z0 - 8, z1 + 8), name=n, kind="sky") for n, r in spec.SKY_COLUMNS]
    # FIRST in the world list: where a column boundary is coplanar with a facade (street-wing 4F courtyard
    # face, parapets), hlcsg keeps the LATER brush's face -> the facade must win, not the sky
    S.world[0:0] = [prism_brush(p.poly, p.z0, p.z1, "sky", "sky") for p in subtract_all(slab, cols)]


# ------------------------------------------------------------------------------------------
# Texturing of the subtracted mass
# ------------------------------------------------------------------------------------------

# Courtyard upper-facade bay patterns (2F, 3F): br_fac_bay = 2 windows + AC (PHOTO 07), br_fac_win = 1 window
# per half bay (2 per bay), "|mir" = mirrored bay. Plain plaster outside the column bays.
BAY_PATTERN = {"second": ["br_fac_bay|fit", "br_fac_win|fv", "br_fac_bay|fit|mir", "br_fac_bay|fit",
                          "br_fac_win|fv|mir"],
               "third": ["br_fac_win|fv", "br_fac_bay|fit|mir", "br_fac_bay|fit", "br_fac_win|fv|mir",
                         "br_fac_bay|fit|mir"]}


def _bays_courtyard():
    """{('W'|'E'): [(y0_u, y1_u), ...]} column bays (units) of the courtyard wings."""
    out = {}
    for side, cols in (("W", spec.COLUMNS_W), ("E", spec.COLUMNS_E)):
        ys = [PY(c[1]) for c in cols]
        out[side] = list(zip(ys, ys[1:]))
    return out


def _bays_jaffa():
    jb = spec.JAFFA_BAYS
    xs = [PX(jb["x0"] + k * jb["pitch"]) for k in range(jb["n"] + 1)]
    return list(zip(xs, xs[1:]))


def facade_tex(piece, c, n, L):
    """Texture of an exterior face of the building mass, by band (storey) and by which facade it is on."""
    band = piece.band
    fl = L["fl"]
    x0, y0, x1, y1 = poly_bbox(piece.poly)
    nx, ny = n[0], n[1]
    ux0, ux1 = PX(spec.UPPER_FACADE_X[0]), PX(spec.UPPER_FACADE_X[1])
    in_court_x = PX(spec.COURT_X[0]) - 8 <= c[0] <= PX(spec.COURT_X[1]) + 8
    in_court_y = PY(spec.COURT_Y[0]) - 8 <= c[1] <= PY(spec.COURT_Y[1]) + 8
    # --- Jaffa Rd (street) facade
    nxt = {"first": "second", "second": "third", "third": "roof"}
    if ny < -0.99 and abs(c[1] - PY(0.0)) <= 2:
        if band in ("second", "third"):
            # anchored to the bay + storey in WORLD coords (ua/ub, zt/zb), so a piece cut anywhere (by voids,
            # bands, BSP) still shows its part of the bay texture (v1.3)
            for k, (a, b) in enumerate(_bays_jaffa()):
                if a <= c[0] < b:
                    return "br_jaffa_upper|fit|ua%d|ub%d|zt%d|zb%d" % (a, b, fl[nxt[band]], fl[band]) + \
                        ("|mir" if (k + (band == "third")) % 3 == 1 else "")
        return "br_jaffa_plas"
    # --- street-wing 4F (set back from Jaffa Rd): windows towards the street
    if band == "fifth" and ny < -0.99 and c[1] < PY(spec.S_FACADE_Y):
        return "br_fac_win|fv"
    # --- courtyard long wings, 2F/3F on the column lines: photo bays
    if band in ("second", "third") and abs(nx) > 0.99 and in_court_y:
        side = "W" if (nx > 0 and abs(c[0] - ux0) <= 2) else ("E" if (nx < 0 and abs(c[0] - ux1) <= 2) else None)
        if side:
            for k, (a, b) in enumerate(_bays_courtyard()[side]):
                if a <= c[1] < b:
                    pat = BAY_PATTERN[band]
                    t = pat[(k + (3 if side == "E" else 0)) % len(pat)]
                    # world-anchored bay + storey (ua/ub are world y; face_texdef applies the U sign)
                    return t + "|zt%d|zb%d|ua%d|ub%d" % (fl[nxt[band]], fl[band], a, b)
            return "br_plaster_w" if side == "W" else "br_plaster_e"
    # --- park (north) facades: barred windows + AC units band per storey (PHOTO 23/28)
    if ny > 0.3 and c[1] > PY(spec.COURT_Y[1]) + 8:
        if band in ("first", "second", "third"):
            nxt = {"first": "second", "second": "third", "third": "roof"}[band]
            return "br_fac_win|fv|wu|zt%d|zb%d" % (fl[nxt], fl[band])
        return "br_plaster_e" if band == "ground" else "br_plaster_e" + FAR
    # --- courtyard faces (plain plaster per wing) vs outer walls
    if in_court_x and in_court_y:
        if abs(nx) > 0.7:
            return "br_plaster_w" if nx > 0 else "br_plaster_e"
        return "br_plaster_s"
    return "br_plaster_n" + FAR


DADO_U = 56       # stair-hall marble dado height (PHOTO 13/49: 1.15 m)


def _cut(pr, axis, value):
    """Split an axis-aligned rectangular prism by the line coord[axis] = value (nothing removed)."""
    if len(pr.poly) != 4 or any(a[0] != b[0] and a[1] != b[1] for a, b in zip(pr.poly, pr.poly[1:] + pr.poly[:1])):
        return [pr]
    bb = poly_bbox(pr.poly)
    if not (bb[axis] < value < bb[axis + 2]):
        return [pr]
    out = [pr.copy_with(c, pr.z0, pr.z1) for c in (clean_poly(clip_half(pr.poly, axis, value, k)) for k in (True, False))
           if c]
    return out if len(out) == 2 else [pr]


def recess_bands(voids, L):
    """Shopfront / window recesses -> one 'band' void per wall plane and z range (back plane to facade), so
    the structural wall is FLAT at the recess back plane; band minus recesses (the piers and jambs between
    recesses) becomes func_detail. Removes 2 structural planes per recess (BSP splits of every face in the
    arcades/galleries, docs/cs-map.md)."""
    groups = {}
    for v in voids:
        if v.kind != "window" or not v.facing:
            continue
        b = v.b
        fx, fy = v.facing[0], v.facing[1]
        key = (("x", b[0]) if fx > 0 else ("x", b[3]) if fx < 0 else ("y", b[1]) if fy > 0 else ("y", b[4])) \
            + (fx, fy, b[2], b[5])
        groups.setdefault(key, []).append(b)
    # the band spans the whole storey (floor below the recess .. next ceiling/floor plane above it), so the
    # recess heads and sills are detail too and add no horizontal structural planes (they used to cut every
    # column in the arcades / galleries in two)
    floors = sorted(set(L["fl"].values()))
    tops = sorted(set(L["ceil"].values()) | set(L["fl"].values()))
    out = []
    for key, bs in groups.items():
        if len(bs) < 2:
            continue
        z0 = min(b[2] for b in bs)
        z1 = max(b[5] for b in bs)
        z0 = max([f for f in floors if f <= z0] or [z0])
        z1 = min([t for t in tops if t >= z1] or [z1])
        out.append(Void(min(b[0] for b in bs), min(b[1] for b in bs), z0,
                        max(b[3] for b in bs), max(b[4] for b in bs), z1, "", "band"))
    return out


def _overlaps(v, p):
    bb = poly_bbox(p.poly)
    b = v.b
    return bb[0] < b[3] and bb[2] > b[0] and bb[1] < b[4] and bb[3] > b[1] and p.z0 < b[5] and p.z1 > b[2]


def clip_to_boxes(prisms, boxes):
    """Parts of the prisms inside each box (mass within the recess bands)."""
    out = []
    for v in boxes:
        b = v.b
        for p in prisms:
            if p.z1 <= b[2] or p.z0 >= b[5]:
                continue
            q = clip_half(clip_half(clip_half(clip_half(p.poly, 0, b[0], False), 0, b[3], True), 1, b[1], False), 1, b[4], True)
            q = clean_poly(q)
            if q:
                out.append(p.copy_with(q, max(p.z0, b[2]), min(p.z1, b[5])))
    return out


def split_for_textures(pieces, L, voids=()):
    """Pre-split the subtracted mass so one face = one texture repeat where alignment matters:
      * courtyard wings 2F/3F at every column (one photo bay per face, BAY_PATTERN),
      * Jaffa Rd 2F/3F at every 3.95 m bay (br_jaffa_upper),
      * walls around the stair cores at the dado height (+1.15 m above each floor)."""
    ux0, ux1 = PX(spec.UPPER_FACADE_X[0]), PX(spec.UPPER_FACADE_X[1])
    bays = _bays_courtyard()
    cuts_w = sorted({a for a, b in bays["W"]} | {b for a, b in bays["W"]})
    cuts_e = sorted({a for a, b in bays["E"]} | {b for a, b in bays["E"]})
    jb = _bays_jaffa()
    cuts_j = sorted({a for a, b in jb} | {b for a, b in jb})
    out = []
    for p in pieces:
        parts = [p]
        if p.band in ("second", "third"):
            bb = poly_bbox(p.poly)
            if bb[2] == ux0:
                for y in cuts_w:
                    parts = [q for r in parts for q in _cut(r, 1, y)]
            if bb[0] == ux1:
                for y in cuts_e:
                    parts = [q for r in parts for q in _cut(r, 1, y)]
            if bb[1] == PY(0.0):
                for x in cuts_j:
                    parts = [q for r in parts for q in _cut(r, 0, x)]
        out += parts
    # one face per recess back (shopfronts, windows): cut the piece behind each recess at the recess edges,
    # else one mass face backs several recesses and gets a single texture (anchored to one of them)
    for v in voids:
        if not v.facing:
            continue
        vb = v.b
        fx, fy = v.facing[0], v.facing[1]
        nxt = []
        for p in out:
            bb = poly_bbox(p.poly)
            if p.z1 <= vb[2] or p.z0 >= vb[5]:
                nxt.append(p)
                continue
            if fx and ((fx > 0 and bb[2] == vb[0]) or (fx < 0 and bb[0] == vb[3])) and bb[1] < vb[4] and bb[3] > vb[1]:
                parts = [p]
                for y in (vb[1], vb[4]):
                    parts = [q for r in parts for q in _cut(r, 1, y)]
                nxt += parts
            elif fy and ((fy > 0 and bb[3] == vb[1]) or (fy < 0 and bb[1] == vb[4])) and bb[0] < vb[3] and bb[2] > vb[0]:
                parts = [p]
                for x in (vb[0], vb[3]):
                    parts = [q for r in parts for q in _cut(r, 0, x)]
                nxt += parts
            else:
                nxt.append(p)
        out = nxt
    # dado split of the walls touching a stair core
    cores = [(rect_u(c["rect"]), c.get("z0_u", 0)) for c in spec.STAIR_CORES]
    res = []
    for p in out:
        bb = poly_bbox(p.poly)
        near = [zb for r, zb in cores
                if bb[0] <= r[2] + 1 and bb[2] >= r[0] - 1 and bb[1] <= r[3] + 1 and bb[3] >= r[1] - 1]
        if near:
            for zc in sorted({zb + DADO_U for zb in near}):
                if p.z0 < zc < p.z1:
                    res.append(p.copy_with(p.poly, p.z0, zc))
                    p = p.copy_with(p.poly, zc, p.z1)
        res.append(p)
    return res


def make_tex_fn(piece, voids, L):
    fl1 = L["fl"]["first"]

    def resolve(t, c, n=(0, 0, 0)):
        if t == "@facade":
            return facade_tex(piece, c, n, L)
        if t.startswith("@wallz"):   # lowest band only (above the core floor, "@wallz<z0>"); the dado on the
            zb = int(t[6:] or 0)       # flights / landings = plates (stair_dado)
            return "br_stair_dado|tl|zt%d" % (zb + DADO_U) if c[2] < zb + DADO_U else STAIR_WALL
        return t

    def contact(v, n, e):
        """Area of face extent e (a flat box) that touches void v from the outside (normal n)."""
        b = v.b
        q = [e[0] + n[0] * 2, e[1] + n[1] * 2, e[2] + n[2] * 2, e[3] + n[0] * 2, e[4] + n[1] * 2, e[5] + n[2] * 2]
        ov = []
        for k in range(3):
            lo, hi = max(q[k], b[k]), min(q[k + 3], b[k + 3])
            if q[k] == q[k + 3]:                  # flat axis of the face: must lie inside the void
                if not (b[k] < q[k] < b[k + 3]):
                    return 0
                continue
            if hi <= lo:
                return 0
            ov.append(hi - lo)
        return ov[0] * ov[1] if len(ov) == 2 else 0

    def pick(c, n, e):
        """Void the face looks into: the one with the largest contact area (axis-aligned faces; hidden
        parts of a face touch solid mass and are removed by CSG, so the visible part is where it touches
        voids), else the smallest void containing the point 2 u in front of the face centre."""
        best, best_a = None, 0
        axis_aligned = sum(1 for k in n if abs(k) > 1e-6) == 1
        if e is not None and axis_aligned:
            for v in voids:
                if v.kind in ("plan_only", "band"):
                    continue
                a = contact(v, n, e)
                if a > best_a or (a == best_a and a > 0 and v.volume < best.volume):
                    best, best_a = v, a
        if best is None:
            p = (c[0] + n[0] * 2, c[1] + n[1] * 2, c[2] + n[2] * 2)
            for v in voids:
                if v.kind not in ("plan_only", "band") and v.contains(p) and (best is None or v.volume < best.volume):
                    best = v
        return best

    def fn(c, n, e=None):
        best = pick(c, n, e)
        if best is not None:
            if n[2] > 0.7:
                t = best.tex.get("floor", "br_terrazzo")
            elif n[2] < -0.7:
                t = best.tex.get("ceil", SOFFIT)
            elif best.facing and abs(n[0] - best.facing[0]) < 0.01 and abs(n[1] - best.facing[1]) < 0.01:
                t = best.tex.get("back", "br_window_dk|fit")
                if "|" in t:
                    # the mass face behind a recess is usually much larger than the recess (CSG hides the rest):
                    # anchor / fit the texture to the recess opening, not to the brush face
                    vb = best.b
                    ua, ub = (vb[1], vb[4]) if abs(n[0]) > 0.5 else (vb[0], vb[3])
                    if "|ua" not in t:
                        t += "|ua%d|ub%d" % (ua, ub)
                    if "|zt" not in t:
                        t += "|zt%d|zb%d" % (vb[5], vb[2])
            else:
                t = best.tex.get("wall", "@facade")
            return resolve(t, c, n)
        if n[2] > 0.7:
            t = piece.tex.get("top", ROOF)
            return ROOF if t.startswith("@") else t
        if n[2] < -0.7:
            t = piece.tex.get("bottom", SOFFIT)
            return SOFFIT if t.startswith("@") else t
        return resolve(piece.tex.get("side", "@facade"), c, n)

    fn.wants_face = True
    return fn


# ------------------------------------------------------------------------------------------
# Labels for rooms/passages (lights: src/lighting.py)
# ------------------------------------------------------------------------------------------

def room_labels(S, L):
    for v in S.voids:
        if v.kind in ("room", "passage") and v.name:
            b = v.b
            cx, cy = (b[0] + b[3]) // 2, (b[1] + b[4]) // 2
            S.labels.append((cx, cy, v.level, v.name))
        elif v.kind == "gallery" and v.name:
            b = v.b
            S.labels.append(((b[0] + b[3]) // 2, (b[1] + b[4]) // 2, "first", v.name))
    r = rect_u((spec.GALLERY_VOID["x"][0], spec.GALLERY_VOID["y"][0], spec.GALLERY_VOID["x"][1], spec.GALLERY_VOID["y"][1]))
    S.labels.append((*_c(r), "ground", "COURTYARD (concrete slabs)"))
    S.labels.append((*_c(r), "first", "VOID (open to courtyard)"))


# ------------------------------------------------------------------------------------------

def register_ref_lines():
    """Slanted facade / passage lines whose faces must stay exactly coplanar after clipping."""
    import geom
    geom.REF_LINES.clear()
    for _name, poly in spec.FOOTPRINT:
        pu = clean_poly(poly_u(poly))
        for i in range(len(pu)):
            p, q = pu[i], pu[(i + 1) % len(pu)]
            if p[0] != q[0] and p[1] != q[1]:
                geom.REF_LINES.append((p, q))
    ep = spec.EAST_PASSAGE_OUT
    (x0, x1) = ep["x"]
    for (y0, y1) in (ep["south"], ep["north"]):
        geom.REF_LINES.append(((PX(x0), PY(y0)), (PX(x1), PY(y1))))


def build_scene():
    S = Scene()
    L = compute_levels()
    register_ref_lines()
    S.levels = L
    building_voids(S, L)
    nwcorner.voids(S, L)
    stair_cores(S, L)
    mass = building_mass(L)
    bands = recess_bands(S.voids, L)
    cut = [v for v in S.voids if v.kind != "plan_only"]
    pieces = subtract_all(mass, cut + bands)
    pieces = split_for_textures(pieces, L, S.voids)
    for p in pieces:
        S.world.append(prism_brush(p.poly, p.z0, p.z1, make_tex_fn(p, S.voids, L), "mass"))
    # recess jambs / piers / lintels as func_detail (chopdown: they remove the hidden back-wall faces)
    for p in subtract_all(clip_to_boxes(mass, bands), cut):
        if p.z0 == min(b.b[2] for b in bands if _overlaps(b, p)):
            p = p.copy_with(p.poly, p.z0 + 1, p.z1)      # 1 u above the floor/sill: do not chop the floor face
        if p.z1 > p.z0:
            S.detail_chop.append(prism_brush(p.poly, p.z0, p.z1, make_tex_fn(p, S.voids, L), "wall"))
    gallery_opening(S, L)
    colonnade(S, L)
    street_front(S, L)
    park_decor(S, L)
    park_gf(S, L)
    venue_decals(S, L)
    surroundings(S, L)
    details.festoons(S, L)
    details.trees(S, L)
    details.interiors(S, L)
    if spec.PROFILE != "real":        # game-only: objective boards, floor rings, direction boards
        details.site_signs(S, L)
    fixtures.place(S, L)
    entrance.build(S, L)          # v1.9: entrance / park / courtyard dressing from the site photos
    firstfloor.build(S, L)        # v1.10: 1F terrace / galleries / Romano interior / SE stair entrance (site 077-123, 153-160)
    nwcorner.build(S, L)
    graffiti.build(S, L)          # v1.8: real graffiti panels in the stairwells (site 090-104, 112-118, 124-132)
    room_labels(S, L)
    lighting.place(S, L)
    return S
