"""Brush-face CSG for the glTF export (pure Python, no dependencies).

Every brush is convex. For each face of a subject brush, the parts that lie inside another (clipper) brush are
cut away, like the Quake / hlcsg face clipping:
  * a face part strictly inside a clipper -> removed;
  * a face part lying ON a clipper's face plane and facing the opposite way (two brushes touching) -> removed;
  * a face part lying on a clipper's face plane facing the SAME way (coplanar overlap, would z-fight) -> removed
    only if the clipper comes LATER in the brush order (hlcsg keeps the later brush's face).
The result is a list of convex polygons per face (a face can be split into several pieces).
Coordinates are map units (floats). EPS = plane tolerance in units.
"""
import math

EPS = 0.02


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def newell(poly):
    nx = ny = nz = 0.0
    for i in range(len(poly)):
        x0, y0, z0 = poly[i]
        x1, y1, z1 = poly[(i + 1) % len(poly)]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    return (nx, ny, nz)


def poly_area(poly):
    n = newell(poly)
    return 0.5 * math.sqrt(dot(n, n))


def split(poly, n, d):
    """Split a convex polygon by plane (n, d). Returns (front, back); points within EPS count for both sides.
    front = part with dot(n, p) - d > 0 (outside a brush whose outward plane this is)."""
    ds = [dot(n, p) - d for p in poly]
    has_f = any(x > EPS for x in ds)
    has_b = any(x < -EPS for x in ds)
    if not has_f:
        return None, poly
    if not has_b:
        return poly, None
    front, back = [], []
    m = len(poly)
    for i in range(m):
        p, q = poly[i], poly[(i + 1) % m]
        dp, dq = ds[i], ds[(i + 1) % m]
        if dp >= -EPS:
            front.append(p)
        if dp <= EPS:
            back.append(p)
        if (dp > EPS and dq < -EPS) or (dp < -EPS and dq > EPS):
            t = dp / (dp - dq)
            r = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]), p[2] + t * (q[2] - p[2]))
            front.append(r)
            back.append(r)
    front = _dedup(front)
    back = _dedup(back)
    return (front if len(front) >= 3 else None), (back if len(back) >= 3 else None)


def _dedup(poly):
    out = []
    for p in poly:
        if not out or max(abs(p[0] - out[-1][0]), abs(p[1] - out[-1][1]), abs(p[2] - out[-1][2])) > 1e-6:
            out.append(p)
    if len(out) > 1 and max(abs(out[0][i] - out[-1][i]) for i in range(3)) <= 1e-6:
        out.pop()
    return out


class Clipper:
    """Convex solid brush used to clip faces: planes (outward unit normal, distance), bbox, order."""
    __slots__ = ("planes", "bbox", "order", "key")

    def __init__(self, planes, bbox, order, key):
        self.planes, self.bbox, self.order, self.key = planes, bbox, order, key


def outside_parts(poly, fn, clip, later):
    """Parts of the convex polygon `poly` (normal fn) that are not hidden by the clipper brush."""
    out = []
    cur = poly
    for n, d in clip.planes:
        c = dot(n, fn)
        if abs(c) > 1 - 1e-6 and all(abs(dot(n, p) - d) <= EPS for p in cur):
            if c > 0 and not later:
                out.append(cur)          # coplanar, same facing, clipper earlier: this face wins
                return out
            continue                     # coplanar opposite (touching) or later same-facing: inside here
        front, back = split(cur, n, d)
        if front:
            out.append(front)
        if not back:
            return out
        cur = back
    return out                           # cur is inside the clipper -> dropped


class Index:
    """Uniform grid over clipper bboxes (map units)."""

    def __init__(self, clippers, cell=256.0):
        self.cell, self.cells = cell, {}
        for c in clippers:
            for k in self._keys(c.bbox):
                self.cells.setdefault(k, []).append(c)

    def _keys(self, b):
        s = self.cell
        for i in range(int(math.floor(b[0] / s)), int(math.floor(b[3] / s)) + 1):
            for j in range(int(math.floor(b[1] / s)), int(math.floor(b[4] / s)) + 1):
                for k in range(int(math.floor(b[2] / s)), int(math.floor(b[5] / s)) + 1):
                    yield (i, j, k)

    def query(self, b):
        seen, out = set(), []
        for k in self._keys(b):
            for c in self.cells.get(k, ()):
                if id(c) in seen:
                    continue
                seen.add(id(c))
                cb = c.bbox
                if (cb[0] <= b[3] + EPS and cb[3] >= b[0] - EPS and cb[1] <= b[4] + EPS and cb[4] >= b[1] - EPS
                        and cb[2] <= b[5] + EPS and cb[5] >= b[2] - EPS):
                    out.append(c)
        out.sort(key=lambda c: c.order)
        return out


def bbox_of(poly):
    xs, ys, zs = [p[0] for p in poly], [p[1] for p in poly], [p[2] for p in poly]
    return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def clip_face(poly, fn, order, key, index):
    """-> list of convex polygons: the visible parts of the face."""
    pieces = [poly]
    for c in index.query(bbox_of(poly)):
        if c.key == key:
            continue
        later = c.order > order
        nxt = []
        for p in pieces:
            nxt.extend(outside_parts(p, fn, c, later))
        pieces = [p for p in nxt if poly_area(p) > 0.01]
        if not pieces:
            break
    return pieces
