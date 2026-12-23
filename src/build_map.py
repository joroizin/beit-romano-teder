#!/usr/bin/env python3
"""Generate textures/teder_dev.wad, maps/de_teder.map (+ maps/detail.map merged) and plan SVGs.

Usage: python3 src/build_map.py
Exit code 1 on validation errors.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import spec          # noqa: E402
import geom          # noqa: E402
import wad           # noqa: E402
import textures      # noqa: E402
import building      # noqa: E402
import entities      # noqa: E402
import mapfile       # noqa: E402
import validate      # noqa: E402
import plan_svg      # noqa: E402
import section_svg   # noqa: E402

WAD_PATH = os.path.join(ROOT, "textures", "teder_dev.wad")     # tool textures (sky, CLIP, NULL, ...) + dev set
WAD_REAL = textures.WAD_REAL                                   # photo textures (tools/textures/make_textures.py)
RAD_PATH = os.path.join(ROOT, "maps", spec.MAP_NAME + ".rad")
# texlights (HLRAD -lights): r g b intensity. Small emitters need high values (light ~ area x intensity).
TEXLIGHTS = {
    "br_bulb": (255, 196, 120, 2500),         # festoon bulbs (PHOTO 31-33, 2200-2700 K)
    "br_fluor": (225, 235, 255, 900),         # canopy fluorescent battens (PHOTO 20)
    "br_exit": (60, 255, 90, 600),            # exit lightboxes
    "br_sign_nuweiba": (255, 240, 210, 250),  # Nuweiba lightbox
    "br_tederfm_lit": (255, 70, 80, 40),      # lit TEDER.FM banner
    "br_cargo": (255, 60, 50, 60),            # 'Cargo' neon (v1.5, video t273)
    "br_neon_sale": (255, 70, 150, 60),       # lingerie window neon (v1.6, video2 t190)
    "br_sign_nuw2": (255, 220, 120, 120),     # yellow NUWEIBA lightbox (v1.6)
    "br_yardroof": (255, 250, 236, 45),       # service-yard roof sheets = daylight (v1.7, site 026 / 027)
    "br_rom_lamp": (255, 205, 140, 110),      # Romano ceiling lantern (v1.10, site 155 / 156)
}
ALPHA_ENT = {"rendermode": "4", "renderamt": "255"}
MAP_PATH = os.path.join(ROOT, "maps", spec.MAP_NAME + ".map")
DETAIL_PATH = os.path.join(ROOT, "maps", "detail.map")
BUILD = os.path.join(ROOT, "build")


PROP_KINDS = ("prop", "column", "beam", "rail", "tree")
COURT_SPLIT_Y = 33.0          # courtyard bmodels are split into S / N halves here (metres)


def split_halves(brushes):
    """[brush] -> [[S half], [N half]] by bbox centre y (courtyard alpha cards: plants, festoons, railing)."""
    yc = geom.PY(COURT_SPLIT_Y)
    s_, n_ = [], []
    for b in brushes:
        (s_ if (b.bbox[1] + b.bbox[4]) / 2 < yc else n_).append(b)
    return [h for h in (s_, n_) if h]


def prop_groups(brushes):
    """Split solid props by area: courtyard ground / courtyard overhead (beams, awning) / each room / park /
    street / rest. Returns ({area: [brush]}, [brushes that stay func_detail])."""
    groups, rest = {}, []
    for b in brushes:
        if b.kind not in PROP_KINDS:
            rest.append(b)
            continue
        x0, y0, z0, x1, y1, z1 = b.bbox
        mx, my = geom.to_metres((x0 + x1) / 2, (y0 + y1) / 2)
        area = None
        for r in spec.ROOMS + [dict(name=n, rect=rc, level=lvl) for n, rc, lvl in spec.PROP_AREAS]:
            rx0, ry0, rx1, ry1 = r["rect"]
            lv = building_levels()["fl"][r["level"]]
            if rx0 <= mx <= rx1 and ry0 <= my <= ry1 and lv - 8 <= z0 <= lv + 200:
                area = r["name"]
                break
        if b.kind == "tree":       # one bmodel per trunk (+ branches): culled per tree
            near = min(spec.PARK["trees"], key=lambda t: (t[0] - mx) ** 2 + (t[1] - my) ** 2)
            area = "tree %d %d" % (round(near[0]), round(near[1]))
        if area is None:
            if spec.COURT_X[0] - 0.5 <= mx <= spec.COURT_X[1] + 0.5 and spec.COURT_Y[0] <= my <= spec.COURT_Y[1]:
                area = "courtyard high" if b.kind == "beam" else "courtyard"
                if b.kind == "rail":
                    area = "courtyard rail"
                elif b.kind == "column":
                    # one bmodel per column ROW: octagon planes of one column never cross another column of
                    # the same row (the bmodel BSP then splits nothing; one entity for all 54 split each ~2x)
                    area = ("cols N" if abs(my - spec.COLUMNS_N[0][1]) < 0.3 and mx < 26.0 else
                            "cols W" if mx < 23.0 else "cols E")
                # and per courtyard half: a bmodel is drawn whole once its bbox is in view (views across the
                # courtyard or towards one end then skip half of the props)
                if area != "cols N":
                    area += " S" if my < COURT_SPLIT_Y else " N"
            elif b.kind == "rail":
                rest.append(b)          # stair-landing edges stay detail
                continue
            elif my < 0:
                area = "street"
            elif my > 61.0:
                area = "park W" if mx < 20.0 else "park E"   # pergola + cart | benches (culled apart)
            else:
                area = "misc"
        groups.setdefault(area, []).append(b)
    # bmodels are not CSG'd against the world: faces resting on a floor / under a ceiling stay and are drawn
    # whenever they face the camera (column bottoms seen from the arcade below the gallery, upstand bottoms,
    # planter bottoms...). They can never be seen -> NULL (not compiled).
    lv = building_levels()
    floors = {lv["base"], 0, 8, lv["fl"]["first"], lv["fl"]["second"]}
    ceils = set(lv["ceil"].values())
    for bl in groups.values():
        for b in bl:
            z0, z1 = b.bbox[2], b.bbox[5]
            for f in b.faces:
                n = f.normal()
                if n[2] < -0.99 and any(abs(z0 - fz) <= 1 for fz in floors):
                    f.tex = "NULL"
                elif n[2] > 0.99 and b.kind == "column" and any(abs(z1 - cz) <= 1 for cz in ceils):
                    f.tex = "NULL"
    return groups, rest


_L = {}


def building_levels():
    if not _L:
        _L.update(building.compute_levels())
    return _L


def main():
    for d in ("textures", "maps", "build"):
        os.makedirs(os.path.join(ROOT, d), exist_ok=True)
    wad.write_wad(WAD_PATH)
    wad_names = textures.load(wad.TEXTURES)
    with open(RAD_PATH, "w") as f:
        f.write("// generated by src/build_map.py: texture lights for hlrad -lights\n")
        for name, (r, g, b, i) in TEXLIGHTS.items():
            f.write("%s %d %d %d %d\n" % (name, r, g, b, i))

    scene = building.build_scene()
    ents, spawns, sites = entities.gameplay_entities(scene)

    world_props = {"classname": "worldspawn", "mapversion": "220", "wad": "../textures/teder.wad;../textures/teder_dev.wad",
                   "skyname": spec.SKY_NAME, "MaxRange": "8192",
                   "message": "de_teder - Beit Romano / Teder (%s)" % spec.VERSION}
    # Solid props (columns, planters, rail upstand, beams, furniture) go into one func_wall PER AREA instead of
    # func_detail: SDHLT splits every face inside a portal leaf by the planes of all detail brushes in it
    # (detail nodes), so 54 octagon columns + planters chopped the arcade floors/ceilings/facades into ~5x
    # more polygons. A bmodel has its own BSP (no cross-splitting with the world) and is culled as a whole.
    # zhlt_lightflags 2 = opaque: they still cast shadows in HLRAD. Park tree trunks: one bmodel per tree.
    groups, rest = prop_groups(scene.detail)
    detail_ent = ({"classname": "func_detail", "zhlt_detaillevel": "1"}, rest)
    prop_ents = [({"classname": "func_wall", "zhlt_lightflags": "2", "targetname": "props_" + k.replace(" ", "_").lower()}, v)
                 for k, v in sorted(groups.items())]
    noclip_ent = ({"classname": "func_detail", "zhlt_detaillevel": "2", "zhlt_noclip": "1"}, scene.noclip)
    chop_ent = ({"classname": "func_detail", "zhlt_detaillevel": "1", "zhlt_chopdown": "1"}, scene.detail_chop)
    # alpha-tested ('{') textures need brush entities with rendermode 4 (solid / alpha test), renderamt 255:
    # railing panels block players (func_wall); plants, tree crowns and lanterns are noclip func_illusionary
    fx = [({"classname": "func_wall", **ALPHA_ENT}, h) for h in split_halves(scene.rails)] + \
         [({"classname": "func_wall", **ALPHA_ENT}, b) for b in scene.balust] + \
         [({"classname": "func_illusionary", "zhlt_noclip": "1", **ALPHA_ENT}, h) for h in split_halves(scene.plants)] + \
         [({"classname": "func_illusionary", "zhlt_noclip": "1", **ALPHA_ENT}, scene.deco)]
    fx += [({"classname": "func_illusionary", "zhlt_noclip": "1", **ALPHA_ENT}, h)
           for b in scene.festoon for h in split_halves(b)]
    fx += [({"classname": "func_illusionary", "zhlt_noclip": "1", **ALPHA_ENT}, b) for b in scene.room_deco.values()]
    fx += [({"classname": "func_illusionary", "zhlt_noclip": "1", **ALPHA_ENT}, b) for b in scene.trees]
    fx += [({"classname": "func_illusionary", "zhlt_noclip": "1"}, b) for b in scene.signs]
    fx += [({"classname": "func_illusionary", "zhlt_noclip": "1", **ALPHA_ENT}, b) for b in scene.marks]
    fx += [({"classname": "func_wall", "rendermode": "2", "renderamt": "70"}, scene.glass)]
    # v1.11: breakable glass panes (site A's window = second way in once broken). material 0 = glass (shatters,
    # glass sound + shards), low health: one bullet or knife hit; restored by the game every round
    fx += [({"classname": "func_breakable", "rendermode": "2", "renderamt": "70", "material": "0", "health": "5",
             "explodemagnitude": "0"}, b) for b in scene.breakglass]
    fx = [e for e in fx if e[1]]
    ents = fx + ents + scene.extra_ents
    n_dw, n_de = mapfile.write_map(MAP_PATH, world_props, scene.world, [detail_ent, noclip_ent, chop_ent] + prop_ents + ents, DETAIL_PATH)

    errors, warns, info = validate.check(scene, ents, spawns, sites, wad_names)
    plan_svg.render(scene, spawns, "ground", os.path.join(BUILD, "plan_ground.svg"))
    plan_svg.render(scene, spawns, "first", os.path.join(BUILD, "plan_first.svg"))
    section_svg.render(scene, os.path.join(BUILD, "section_courtyard.svg"))

    n_lights = sum(1 for p, _ in ents if p["classname"] == "light")
    print("de_teder generator: world brushes %d, detail brushes %d (+%d noclip), alpha brushes %d (rails %d), "
          "entities %d (lights %d), voids %d"
          % (len(scene.world), len(scene.detail), len(scene.noclip),
             len(scene.rails) + len(scene.plants) + sum(map(len, scene.trees)) + len(scene.deco) + sum(map(len, scene.festoon))
             + sum(len(b) for b in scene.room_deco.values()), len(scene.rails),
             len(ents) + 2, n_lights, len(scene.voids)))
    lr = scene.light_report
    print("lights: %d rule-based placed (%d nudged out of solids, %d dropped)" % (lr["placed"], lr["moved"], len(lr["dropped"])))
    for name, p in lr["dropped"]:
        print("WARN: light dropped (inside solid): %s at %s" % (name, p))
    print("detail.map merged: %d world brushes, %d entities" % (n_dw, n_de))
    L = scene.levels
    print("levels (u): " + ", ".join("%s=%d" % (k, v) for k, v in L["fl"].items()) + "; sky=%d" % L["sky"])
    for line in info:
        print("  " + line)
    for w in warns:
        print("WARN: " + w)
    for e in errors:
        print("ERROR: " + e)
    print("wrote %s, %s, build/plan_ground.svg, build/plan_first.svg, build/section_courtyard.svg" % (os.path.relpath(MAP_PATH, ROOT), os.path.relpath(WAD_PATH, ROOT)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
