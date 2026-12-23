"""Generator-side checks: extents, textures, spawn clearance/spacing, zones, widths, route timing."""
import math
import spec

RUN_SPEED = 240.0   # u/s (knife 250, rifles 210-230)


def check(scene, ents, spawns, sites, wad_names):
    errors, warns, info = [], [], []
    solids = [b for b in scene.world + scene.detail + scene.detail_chop if b.solid and b.kind != "sky"]
    # ---- extents
    allb = scene.world + scene.detail + scene.detail_chop + scene.noclip
    lo = min(min(b.bbox[0], b.bbox[1], b.bbox[2]) for b in allb)
    hi = max(max(b.bbox[3], b.bbox[4], b.bbox[5]) for b in allb)
    if lo < -4096 or hi > 4096:
        errors.append("geometry outside +-4096: %d..%d" % (lo, hi))
    info.append("extent %d..%d units" % (lo, hi))
    # ---- textures
    used = set()
    for b in allb:
        for f in b.faces:
            used.add(f.texname.upper())
    for _p, brushes in ents:
        for b in brushes:
            for f in b.faces:
                used.add(f.texname.upper())
    missing = used - set(n.upper() for n in wad_names)
    if missing:
        errors.append("textures missing from WAD: %s" % sorted(missing))
    for t in used:
        if len(t) > 15:
            errors.append("texture name too long: %s" % t)
    # ---- spawns
    for team in ("T", "CT"):
        pts = spawns[team]
        if len(pts) < 16:
            errors.append("%s spawns: %d < 16" % (team, len(pts)))
        for i, a in enumerate(pts):
            for b in pts[i + 1:]:
                if abs(a[2] - b[2]) < 72 and math.hypot(a[0] - b[0], a[1] - b[1]) < 48:
                    errors.append("%s spawns too close: %s %s" % (team, a, b))
            hull = (a[0] - 16, a[1] - 16, a[2] - 36, a[0] + 16, a[1] + 16, a[2] + 36)
            for s in solids:
                if _overlap(hull, s.bbox):
                    errors.append("%s spawn %s intersects %s brush %s" % (team, a, s.kind, s.bbox))
                    break
            if not any(s.bbox[0] <= a[0] <= s.bbox[3] and s.bbox[1] <= a[1] <= s.bbox[4] and
                       abs(s.bbox[5] - (a[2] - 37)) <= 1 for s in solids):
                warns.append("%s spawn %s has no floor directly below" % (team, a))
    info.append("spawns: T %d, CT %d" % (len(spawns["T"]), len(spawns["CT"])))
    # ---- zones
    classes = [p.get("classname") for p, _ in ents]
    if classes.count("func_bomb_target") < 2:
        errors.append("need 2 func_bomb_target")
    if classes.count("func_buyzone") < 2:
        errors.append("need 2 func_buyzone")
    # ---- playable widths / door heights
    for v in scene.voids:
        b = v.b
        w = min(b[3] - b[0], b[4] - b[1])
        h = b[5] - b[2]
        if v.kind in ("passage", "room", "arcade", "gallery", "stair") and w < 96:
            warns.append("narrow %s '%s': %d u" % (v.kind, v.name, w))
        if v.kind == "door":
            if h < 112:
                warns.append("low door '%s': %d u" % (v.name, h))
            dw = max(b[3] - b[0], b[4] - b[1])     # width along the wall (depth is the short side)
            if dw < 88:
                warns.append("narrow door '%s': %d u" % (v.name, dw))
    # ---- route timing
    for name, pts, stair_m in spec.ROUTES:
        d = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))
        units = (d + 0.3 * stair_m) * spec.SCALE
        info.append("route %-34s %5.1f m  %5d u  ~%4.1f s" % (name, d, units, units / RUN_SPEED))
    return errors, warns, info


def _overlap(a, b):
    return a[0] < b[3] and a[3] > b[0] and a[1] < b[4] and a[4] > b[1] and a[2] < b[5] and a[5] > b[2]
