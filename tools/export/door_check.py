#!/usr/bin/env python3
"""Door / opening check for a generator profile: every Void of kind door / opening must be open at both ends
along one horizontal axis (the point just beyond each end face is not inside a solid brush). Catches doors that
a fine snap grid leaves closed by a thin skin of wall (real profile: 64 u door tunnels assumed the 8 u grid).
  TEDER_PROFILE=real .venv/bin/python tools/export/door_check.py      (exit 1 on blocked doors)"""
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))
import contextlib, io  # noqa: E402
import spec, geom, building, textures, wad  # noqa: E402,F401


def solid_brushes(S):
    out = []
    for lst in (S.world, S.detail, S.detail_chop):
        out += [b for b in lst if b.solid and b.kind not in ("sky", "clip", "trigger", "hint")]
    return out


def inside(b, pt, eps=0.5):
    x0, y0, z0, x1, y1, z1 = b.bbox
    if not (x0 - eps <= pt[0] <= x1 + eps and y0 - eps <= pt[1] <= y1 + eps and z0 - eps <= pt[2] <= z1 + eps):
        return False
    for n, p in b._pl:
        if (pt[0] - p[0]) * n[0] + (pt[1] - p[1]) * n[1] + (pt[2] - p[2]) * n[2] > -eps:
            return False
    return True


def main():
    with contextlib.redirect_stdout(io.StringIO()):
        textures.load(wad.TEXTURES)
        S = building.build_scene()
    sol = solid_brushes(S)
    for b in sol:
        b._pl = [(f.normal(), f.p[1]) for f in b.faces]     # outward normals (geom.oriented_face)
    doors = [v for v in S.voids if v.kind in ("door", "opening") or "door" in v.name.lower()]
    bad = 0
    for v in doors:
        x0, y0, z0, x1, y1, z1 = v.b
        zc = z1 - 30                      # just under the head (the floor may hold entry steps)
        xc, yc = (x0 + x1) / 2, (y0 + y1) / 2
        ok_axes = []
        for axis in (0, 1):
            ends = ((x0 - 1.5, yc), (x1 + 1.5, yc)) if axis == 0 else ((xc, y0 - 1.5), (xc, y1 + 1.5))
            blocked = [any(inside(b, (e[0], e[1], zc)) for b in sol) for e in ends]
            ok_axes.append(not any(blocked))
        if not any(ok_axes):
            bad += 1
            m = geom.to_metres
            a, c = m(x0, y0), m(x1, y1)
            print("BLOCKED: %-40s x %.2f-%.2f  y %.2f-%.2f  z %.2f" % (v.name, a[0], c[0], a[1], c[1], z0 / spec.SCALE))
    print("profile %s: %d door/opening voids, %d blocked" % (spec.PROFILE, len(doors), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
