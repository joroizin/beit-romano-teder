"""Gameplay + lighting entities (spawns, buy zones, bomb targets, map parameters, lights)."""
import spec
from geom import U, PX, PY, PZ, rect_u, box


def spawn_grid(cfg, floor_z):
    cx, cy = PX(cfg["center"][0]), PY(cfg["center"][1])
    p = cfg["pitch_u"]
    out = []
    for r in range(cfg["rows"]):
        for c in range(cfg["cols"]):
            x = cx + int((c - (cfg["cols"] - 1) / 2) * p)
            y = cy + int((r - (cfg["rows"] - 1) / 2) * p)
            out.append((x, y, floor_z + 37))
    return out


def trigger_brush(r_m, z0, z1):
    r = rect_u(r_m)
    return box(r[0], r[1], z0, r[2], r[3], z1, "AAATRIGGER", "trigger", solid=False)


def map_bearing_to_yaw(bearing):
    """Real compass bearing -> map yaw (deg CCW from +x). Map +y = spec.NORTH_AXIS_BEARING."""
    return (90.0 - (bearing - spec.NORTH_AXIS_BEARING)) % 360.0


def gameplay_entities(scene):
    L = scene.levels
    fl, base = L["fl"], L["base"]
    ents = []          # (props dict, [brushes])
    spawns = {}
    spawns["T"] = spawn_grid(spec.T_SPAWN, base)       # on the road surface
    spawns["CT"] = spawn_grid(spec.CT_SPAWN, 0)        # on the park lawn/path
    for (x, y, z) in spawns["T"]:
        ents.append(({"classname": "info_player_deathmatch", "origin": "%d %d %d" % (x, y, z),
                      "angle": str(spec.T_SPAWN["angle"])}, []))
    for (x, y, z) in spawns["CT"]:
        ents.append(({"classname": "info_player_start", "origin": "%d %d %d" % (x, y, z),
                      "angle": str(spec.CT_SPAWN["angle"])}, []))
    ents.append(({"classname": "func_buyzone", "team": "1"}, [trigger_brush(spec.BUYZONE_T, base, base + 256)]))
    ents.append(({"classname": "func_buyzone", "team": "2"}, [trigger_brush(spec.BUYZONE_CT, 0, 256)]))
    sites = []
    for s in spec.BOMBSITES:
        z0 = fl[s["level"]]
        bs = [trigger_brush(r, z0, z0 + U(s["h"])) for r in s["rects"]]
        ents.append(({"classname": "func_bomb_target"}, bs))
        sites.append((s, bs))
    ents.append(({"classname": "info_map_parameters", "buying": "0", "bombradius": str(spec.BOMB_RADIUS),
                  "origin": "0 0 %d" % (fl["first"] + 64)}, []))
    # sun (only emits through SKY faces)
    sun = spec.SUN
    yaw = map_bearing_to_yaw((sun["from_bearing"] + 180.0) % 360.0)
    cx, cy = rect_u((spec.GALLERY_VOID["x"][0], spec.GALLERY_VOID["y"][0], 0, 0))[:2]
    ents.append(({"classname": "light_environment", "origin": "%d %d %d" % (cx + 64, cy + 64, 256),
                  "angles": "0 %d 0" % round(yaw), "pitch": "%d" % sun["pitch"],
                  "_light": "%d %d %d %d" % (*sun["color"], sun["brightness"]),
                  "_diffuse_light": "%d %d %d %d" % (*sun["diffuse"], sun["diffuse_brightness"])}, []))
    for (x, y, z, col) in scene.lights:
        ents.append(({"classname": "light", "origin": "%d %d %d" % (x, y, z), "_light": "%d %d %d %d" % col}, []))
    return ents, spawns, sites
