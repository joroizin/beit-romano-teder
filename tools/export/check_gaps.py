#!/usr/bin/env python3
"""Ray test for holes in the exported meshes (differential: real profile vs the game-map profile).

    .venv/bin/python tools/export/check_gaps.py REAL.glb [CS.glb]

From the centre of every enclosed space marker (rooms, stairs, passages, toilets, yard; floor + 1.2 m) rays go out
in 16 horizontal directions + up + down. A ray that hits nothing within 400 m has left the building through a hole
(or through an opening that is really there: doors, passage ends, the yard roof...). Run on both profiles: rays that
escape in REAL but not in CS point at cracks / gaps caused by the real profile's geometry changes. Tested meshes:
the opaque visual triangles (MASK / BLEND materials ignored) and, separately, the collision scene.
"""
import json
import math
import struct
import sys

import numpy as np

KINDS = ("room", "stair", "wc", "yard", "passage")


def load(path):
    b = open(path, "rb").read()
    jl = struct.unpack("<I", b[12:16])[0]
    J = json.loads(b[20:20 + jl])
    off = 20 + jl
    bl = struct.unpack("<I", b[off:off + 4])[0]
    BIN = b[off + 8:off + 8 + bl]

    def acc(i):
        a = J["accessors"][i]
        v = J["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5123: np.uint16, 5125: np.uint32}[a["componentType"]]
        nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        arr = np.frombuffer(BIN, dt, a["count"] * nc, v.get("byteOffset", 0) + a.get("byteOffset", 0))
        return arr.reshape(-1, nc) if nc > 1 else arr

    mats = J.get("materials", [])

    def tris(scene_idx, opaque_only):
        out = []

        def walk(ni):
            n = J["nodes"][ni]
            if "mesh" in n:
                for p in J["meshes"][n["mesh"]]["primitives"]:
                    if opaque_only and "material" in p and mats[p["material"]].get("alphaMode", "OPAQUE") != "OPAQUE":
                        continue
                    pos = acc(p["attributes"]["POSITION"]).astype(np.float64)
                    idx = acc(p["indices"]).astype(np.int64).reshape(-1, 3)
                    out.append(pos[idx])
            for c in n.get("children", []):
                walk(c)
        for r in J["scenes"][scene_idx]["nodes"]:
            walk(r)
        return np.concatenate(out)
    return J, tris


def hits(T, o, d):
    """Möller-Trumbore against all triangles: distance to the nearest hit of the ray o + t d (inf if none)."""
    v0, e1, e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    p = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    s = o - v0
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, e1)
    v = (q @ d) * inv
    t = np.einsum("ij,ij->i", e2, q) * inv
    m = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > 1e-4) & (t < 400)
    return float(t[m].min()) if m.any() else math.inf


def run(path):
    J, tris = load(path)
    markers = {n["name"]: n.get("extras", {}) for n in J["nodes"] if n.get("extras", {}).get("kind") == "space"}
    dirs = [(math.cos(a), 0.0, -math.sin(a)) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
    dirs += [(0.0, 1.0, 0.0), (0.0, -1.0, 0.0)]
    dirs = [np.array(d) for d in dirs]
    res = {}
    for label, T in (("visual", tris(0, True)), ("collision", tris(1, False))):
        out = {}
        for name, m in sorted(markers.items()):
            if m.get("space_kind") not in KINDS:
                continue
            for bi, b in enumerate(m["boxes"]):
                for fx in (0.25, 0.5, 0.75):
                    for fz in (0.25, 0.5, 0.75):
                        o = np.array([b["min"][0] + fx * (b["max"][0] - b["min"][0]), b["min"][1] + 1.2,
                                      b["min"][2] + fz * (b["max"][2] - b["min"][2])])
                        out["%s#%d@%.2f,%.2f" % (name, bi, fx, fz)] = [hits(T, o, d) for d in dirs]
        res[label] = out
    return res


def main():
    real = run(sys.argv[1])
    cs = run(sys.argv[2]) if len(sys.argv) > 2 else None
    bad = 0
    for label in ("visual", "collision"):
        r = real[label]
        esc = [k for k, v in r.items() if any(math.isinf(x) for x in v)]
        print("%s: %d sample points, %d with rays leaving the model" % (label, len(r), len(esc)))
        if cs is None:
            continue
        for k, v in r.items():
            ref = cs[label].get(k)
            if ref is None:
                continue
            # a ray that now travels much further than in the game-map geometry passed where something was
            longer = [i for i, (a, b) in enumerate(zip(v, ref)) if a > b * 1.5 + 1.0]
            if longer:
                bad += 1
                print("   %-9s %-48s dirs %s: %s m (CS %s m)" % (label, k, longer,
                      [round(v[i], 1) for i in longer], [round(ref[i], 1) for i in longer]))
    if cs is not None:
        print("sample points with longer rays than in the CS profile: %d" % bad)
    return 0


if __name__ == "__main__":
    sys.exit(main())
