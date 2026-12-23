"""Geometry core: unit conversion, convex prisms, box subtraction, Valve220 brushes, primitives.

Model:
  * Solid "mass" is a list of Prism (convex 2D polygon extruded in z, integer unit coords).
  * Playable space is a list of Void boxes (axis-aligned). mass - voids = world brushes.
    Never carve in an editor: subtraction happens here, producing only convex pieces.
  * Faces of the remaining pieces are textured from the void they face (floor/ceil/wall/back),
    or from the piece's own outdoor defaults when they face no void.
"""
import math
import spec
import textures

# ------------------------------------------------------------------------------------------
# Units
# ------------------------------------------------------------------------------------------

def U(m):
    """Real metres -> snapped game units (length)."""
    return int(round(m * spec.SCALE / spec.GRID)) * spec.GRID


def PX(x):
    return U(x - spec.MAP_ORIGIN[0])


def PY(y):
    return U(y - spec.MAP_ORIGIN[1])


def PZ(z):
    return U(z)


def PXr(x):
    """Real x -> integer units WITHOUT grid snapping (columns, arcs)."""
    return int(round((x - spec.MAP_ORIGIN[0]) * spec.SCALE))


def PYr(y):
    return int(round((y - spec.MAP_ORIGIN[1]) * spec.SCALE))


def rect_u(r):
    """Metre rect (x0, y0, x1, y1) -> unit rect."""
    return (PX(r[0]), PY(r[1]), PX(r[2]), PY(r[3]))


def poly_u(poly):
    return [(PX(x), PY(y)) for x, y in poly]


def to_metres(xu, yu):
    return (xu / spec.SCALE + spec.MAP_ORIGIN[0], yu / spec.SCALE + spec.MAP_ORIGIN[1])


# ------------------------------------------------------------------------------------------
# 2D polygon helpers (integer vertices, CCW)
# ------------------------------------------------------------------------------------------

def area2(poly):
    """Twice the signed area (CCW positive)."""
    s = 0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        s += x0 * y1 - x1 * y0
    return s


def clean_poly(poly):
    """Round, drop duplicates and collinear points, force CCW. None if degenerate."""
    pts = [(int(round(x)), int(round(y))) for x, y in poly]
    out = []
    for p in pts:
        if not out or out[-1] != p:
            out.append(p)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    changed = True
    while changed and len(out) >= 3:
        changed = False
        for i in range(len(out)):
            a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            if cross == 0:
                out.pop(i)
                changed = True
                break
    if len(out) < 3:
        return None
    a = area2(out)
    if abs(a) < 2:
        return None
    if a < 0:
        out.reverse()
    # verify convexity (rounding can break it on slivers)
    for i in range(len(out)):
        a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) < 0:
            return None
    return out


def clip_half(poly, axis, value, keep_le):
    """Sutherland-Hodgman clip against axis-aligned line. keep_le: keep coord <= value."""
    if not poly:
        return []

    def inside(p):
        return p[axis] <= value if keep_le else p[axis] >= value

    out = []
    for i in range(len(poly)):
        cur, prev = poly[i], poly[i - 1]
        ci, pi = inside(cur), inside(prev)
        if ci != pi:
            t = (value - prev[axis]) / (cur[axis] - prev[axis])
            q = [prev[0] + t * (cur[0] - prev[0]), prev[1] + t * (cur[1] - prev[1])]
            q[axis] = value
            out.append((q[0], q[1]))
        if ci:
            out.append(cur)
    return out


def poly_bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


# ------------------------------------------------------------------------------------------
# Voids and prisms
# ------------------------------------------------------------------------------------------

class Void:
    """Axis-aligned empty box (units). tex: dict floor/ceil/wall/back; facing: outward normal for 'back'."""

    def __init__(self, x0, y0, z0, x1, y1, z1, name="", kind="room", tex=None, facing=None, level=None):
        self.b = (min(x0, x1), min(y0, y1), min(z0, z1), max(x0, x1), max(y0, y1), max(z0, z1))
        self.name, self.kind, self.tex, self.facing, self.level = name, kind, tex or {}, facing, level

    def contains(self, p):
        b = self.b
        return b[0] < p[0] < b[3] and b[1] < p[1] < b[4] and b[2] < p[2] < b[5]

    @property
    def volume(self):
        b = self.b
        return (b[3] - b[0]) * (b[4] - b[1]) * (b[5] - b[2])


class Prism:
    """Convex polygon (units, CCW) extruded z0..z1. tex: defaults for faces facing no void."""

    def __init__(self, poly, z0, z1, tex=None, kind="mass", band=None):
        self.poly, self.z0, self.z1 = poly, z0, z1
        self.tex = tex or {}
        self.kind, self.band = kind, band

    def copy_with(self, poly, z0, z1):
        return Prism(poly, z0, z1, self.tex, self.kind, self.band)


def subtract(pr, v):
    """Prism minus axis-aligned box -> list of convex prisms (z slabs first, then x, then y)."""
    bx0, by0, bz0, bx1, by1, bz1 = v.b
    if pr.z1 <= bz0 or pr.z0 >= bz1:
        return [pr]
    px0, py0, px1, py1 = poly_bbox(pr.poly)
    if px1 <= bx0 or px0 >= bx1 or py1 <= by0 or py0 >= by1:
        return [pr]
    core = clip_half(clip_half(clip_half(clip_half(pr.poly, 0, bx0, False), 0, bx1, True), 1, by0, False), 1, by1, True)
    if clean_poly(core) is None:
        return [pr]
    out = []
    if pr.z0 < bz0:
        out.append(pr.copy_with(pr.poly, pr.z0, bz0))
    if pr.z1 > bz1:
        out.append(pr.copy_with(pr.poly, bz1, pr.z1))
    z0, z1 = max(pr.z0, bz0), min(pr.z1, bz1)
    left = clip_half(pr.poly, 0, bx0, True)
    right = clip_half(pr.poly, 0, bx1, False)
    mid = clip_half(clip_half(pr.poly, 0, bx0, False), 0, bx1, True)
    front = clip_half(mid, 1, by0, True)
    back = clip_half(mid, 1, by1, False)
    for p in (left, right, front, back):
        c = clean_poly(p)
        if c:
            out.append(pr.copy_with(c, z0, z1))
    return out


def split_xy(pr, x0, y0, x1, y1):
    """Split a prism by an axis-aligned rect into inside + outside pieces (nothing removed).
    Only axis-aligned rectangles are split: cutting slanted edges rounds vertices and makes
    adjacent facade faces non-coplanar ("Ambiguous leafnode" in hull expansion)."""
    if len(pr.poly) != 4 or any(a[0] != b[0] and a[1] != b[1] for a, b in zip(pr.poly, pr.poly[1:] + pr.poly[:1])):
        return [pr]
    px0, py0, px1, py1 = poly_bbox(pr.poly)
    if px1 <= x0 or px0 >= x1 or py1 <= y0 or py0 >= y1:
        return [pr]
    if px0 >= x0 and px1 <= x1 and py0 >= y0 and py1 <= y1:
        return [pr]
    mid = clip_half(clip_half(pr.poly, 0, x0, False), 0, x1, True)
    parts = [clip_half(pr.poly, 0, x0, True), clip_half(pr.poly, 0, x1, False),
             clip_half(mid, 1, y0, True), clip_half(mid, 1, y1, False),
             clip_half(clip_half(mid, 1, y0, False), 1, y1, True)]
    out = [pr.copy_with(c, pr.z0, pr.z1) for c in (clean_poly(p) for p in parts) if c]
    return out or [pr]


def subtract_all(prisms, voids):
    """mass - voids. Then split pieces whose top/bottom touches a void by that void's footprint,
    so floor/ceiling faces line up with rooms (one texture per face)."""
    pieces = list(prisms)
    for v in voids:
        nxt = []
        for p in pieces:
            nxt.extend(subtract(p, v))
        pieces = nxt
    for v in voids:
        if v.kind == "window":
            continue
        bx0, by0, bz0, bx1, by1, bz1 = v.b
        nxt = []
        for p in pieces:
            if p.z1 == bz0 or p.z0 == bz1:
                nxt.extend(split_xy(p, bx0, by0, bx1, by1))
            else:
                nxt.append(p)
        pieces = nxt
    return pieces


# ------------------------------------------------------------------------------------------
# Brushes (Valve220)
# ------------------------------------------------------------------------------------------

REF_LINES = []   # slanted reference segments (integer unit endpoints), see ref_line()


def ref_line(p, q):
    """If edge p-q lies on a registered slanted reference segment (within 1 u), return that segment's
    integer endpoints, so every brush face on that facade line gets the exact same plane. Clipping a
    slanted edge (by a room void) rounds the new vertex; without this the neighbouring pieces end up
    with nearly-coplanar planes ("Ambiguous leafnode content" in hull expansion)."""
    for a, b in REF_LINES:
        ex, ey = b[0] - a[0], b[1] - a[1]
        el = math.hypot(ex, ey)
        if el == 0:
            continue
        if all(abs((pt[0] - a[0]) * ey - (pt[1] - a[1]) * ex) / el < 1.0 for pt in (p, q)):
            if (q[0] - p[0]) * ex + (q[1] - p[1]) * ey < 0:
                a, b = b, a
            return a, b
    return p, q


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def tex_axes(n):
    """Valve220 texture axes (U, V) for a face with OUTWARD unit normal n, so that texture images read
    unmirrored and upright for a viewer looking at the face from outside (from the void):
      * U = the viewer's "right" (horizontal, in the face plane): U = z x n for walls,
        +x for floors and ceilings;
      * V = U x n = the viewer's "down" in the face plane (-z on walls, -y on floors, +y on ceilings).
    The old paraxial table used fixed axes per dominant plane (U = +y for both E and W walls, +x for N and
    S walls and for floors AND ceilings), which mirrors labels on W-, N-facing walls and on ceilings.
    Both axes lie in the face plane, so sloped / slanted faces get true-size, unstretched textures."""
    nx, ny, nz = n
    if abs(nz) >= max(abs(nx), abs(ny)):        # floor / ceiling (incl. ramps and sloped tops)
        u = (1.0 - nx * nx, -nx * ny, -nx * nz)  # +x projected into the face plane
    else:                                       # wall (incl. slanted facades, arc segments, octagons)
        u = (-ny, nx, 0.0)                      # z x n
    l = math.sqrt(_dot(u, u))
    u = (u[0] / l, u[1] / l, u[2] / l)
    v = _cross(u, n)
    return u, v


def _fmt_axis(a):
    out = []
    for c in a:
        t = ("%.6f" % c).rstrip("0").rstrip(".")
        out.append("0" if t in ("", "-0", "0") else t)
    return " ".join(out)


class Face:
    """Brush face. tex = texture name, optionally followed by alignment modes: "name|mode|mode..."
    (see face_texdef). verts = the face polygon (for extent-based alignment); optional."""

    def __init__(self, p0, p1, p2, tex, verts=None):
        self.p, self.tex, self.verts = [p0, p1, p2], tex, verts

    @property
    def texname(self):
        return textures.canonical(textures.parse(self.tex)[0])

    def normal(self):
        n = _cross(_sub(self.p[0], self.p[1]), _sub(self.p[2], self.p[1]))
        l = math.sqrt(_dot(n, n)) or 1.0
        return (n[0] / l, n[1] / l, n[2] / l)

    def to_str(self):
        pts = " ".join("( %d %d %d )" % tuple(p) for p in self.p)
        if getattr(self, "axes", None):     # explicit (possibly non-orthogonal) axes: sloped festoon cards
            u, v, su, sv, ou, ov = self.axes
            name = textures.canonical(textures.parse(self.tex)[0])
        else:
            name, u, v, su, sv, ou, ov = face_texdef(self)
        return "%s %s [ %s %s ] [ %s %s ] 0 %s %s" % (pts, name, _fmt_axis(u), _fnum(ou), _fmt_axis(v), _fnum(ov),
                                                     _fnum(su), _fnum(sv))


def _fnum(x):
    t = ("%.4f" % x).rstrip("0").rstrip(".")
    return "0" if t in ("", "-0") else t


def face_texdef(face):
    """Texture axes, scales and shifts for a face. Modes (after '|' in the texture string):
      tl        anchor the texture's top-left corner at the face's top-left (min U, min V; V = down)
      bl        anchor the texture's bottom-left corner at the face's bottom-left
      fit       scale U and V so one texture covers the face extent exactly (implies tl)
      fv / fva  fit V only; U keeps the nominal scale (fv) or the texture's aspect (fva)  (implies tl)
      fu / fua  fit U only; V nominal / aspect                                          (implies tl)
      zt<z> zb<z>   override the face's top / bottom world z for anchoring and fitting (walls)
      ua<c> ub<c>   override the face's U range by world coordinates along U's dominant axis
      k<f>      multiply the nominal scales by f (far / unplayable faces: fewer luxels)
      su<f> sv<f>   explicit nominal scales
      mir       mirror horizontally (negative U scale)
      wu        keep U world-aligned (no U anchoring; continuous across collinear faces, e.g. slanted facades)
      rot       rotate 90 degrees (U' = -V, V' = U)
      wa        world-aligned shifts (0, 0) although other modes (k, rot) are present: tile / paver / board
                grids stay continuous across brushes
      tr+x tr-x tr+y tr-y   floor faces: V (texture "down") points along this axis (stair treads:
                texture top edge = nosing; anchored at the face's edge facing -axis)
    Without modes the texture is world-aligned (shift 0), so neighbouring faces tile seamlessly."""
    name, modes = textures.parse(face.tex)
    canon = textures.canonical(name)
    n = face.normal()
    u, v = tex_axes(n)
    su, sv = textures.scale(name)
    W, H = textures.size(name)
    if not modes:
        return canon, u, v, su, sv, 0.0, 0.0
    m = {}
    for md in modes:
        for key in ("tr", "zt", "zb", "ua", "ub", "su", "sv", "k"):
            if md.startswith(key) and len(md) > len(key) and md not in ("fua",):
                m[key] = md[len(key):]
                break
        else:
            m[md] = True
    if "su" in m:
        su = float(m["su"])
    if "sv" in m:
        sv = float(m["sv"])
    if "k" in m:
        su, sv = su * float(m["k"]), sv * float(m["k"])
    if "tr" in m:
        d = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0)}[m["tr"]]
        v = d
        u = _cross(n, v)
    if "rot" in m:
        u, v = (-v[0], -v[1], -v[2]), u
    pts = face.verts or face.p
    us = [_dot(p, u) for p in pts]
    vs = [_dot(p, v) for p in pts]
    umin, umax, vmin, vmax = min(us), max(us), min(vs), max(vs)
    if ("zt" in m or "zb" in m) and abs(v[2]) > 0.99:
        za = float(m.get("zt", 0)) if "zt" in m else None
        zb = float(m.get("zb", 0)) if "zb" in m else None
        cand = [z * v[2] for z in (za, zb) if z is not None]
        if za is not None and zb is not None:
            vmin, vmax = min(cand), max(cand)
        elif za is not None:
            vmin = za * v[2] if v[2] < 0 else vmin
            vmax = za * v[2] if v[2] > 0 else vmax
        else:
            vmax = zb * v[2] if v[2] < 0 else vmax
            vmin = zb * v[2] if v[2] > 0 else vmin
    if "ua" in m or "ub" in m:
        k = max(range(3), key=lambda i: abs(u[i]))
        cs = [float(m[key]) * u[k] for key in ("ua", "ub") if key in m]
        if len(cs) == 2:
            umin, umax = min(cs), max(cs)
        else:
            umin = cs[0]
    du, dv = max(umax - umin, 1e-3), max(vmax - vmin, 1e-3)
    su0, sv0 = su, sv
    if "fit" in m:
        su, sv = du / W, dv / H
    elif "fv" in m:
        sv = dv / H
    elif "fva" in m:
        sv = dv / H
        su = sv * su0 / sv0
    elif "fu" in m:
        su = du / W
    elif "fua" in m:
        su = du / W
        sv = su * sv0 / su0
    if "mir" in m:
        su = -su
    ou = 0.0 if "wu" in m else (-umin / su) % W
    if "bl" in m:
        ov = (H - vmax / sv) % H
    else:
        ov = (-vmin / sv) % H
    if "wa" in m:
        ou = ov = 0.0
    return canon, u, v, su, sv, ou, ov


class Brush:
    """Convex brush + metadata for validation/plan rendering."""

    def __init__(self, faces, bbox, footprint, kind, solid=True):
        self.faces, self.bbox, self.footprint, self.kind, self.solid = faces, bbox, footprint, kind, solid

    def to_str(self):
        return "{\n" + "\n".join(f.to_str() for f in self.faces) + "\n}"

    def retexture(self, tex):
        for f in self.faces:
            f.tex = tex
        return self


def oriented_face(p0, p1, p2, centroid, tex, verts=None):
    n = _cross(_sub(p0, p1), _sub(p2, p1))
    if _dot(n, _sub(centroid, p1)) > 0:
        p0, p2 = p2, p0
    return Face(p0, p1, p2, tex, verts)


def prism_brush(poly, z0, z1, tex_fn, kind="mass", solid=True):
    """tex_fn(face_center, outward_normal) -> texture name; or a plain texture string.
    If tex_fn has the attribute wants_face, it is called as tex_fn(c, n, face) with face = the face's
    axis-aligned extent box (x0, y0, z0, x1, y1, z1) (used to pick the void with the largest contact)."""
    if isinstance(tex_fn, str):
        name = tex_fn
        tex_fn = lambda c, n: name
    if getattr(tex_fn, "wants_face", False):
        _fn = tex_fn
        bx = poly_bbox(poly)

        def tex_fn(c, n, _e=None):
            return _fn(c, n, _e)

        def _side(p, q):
            return (min(p[0], q[0]), min(p[1], q[1]), z0, max(p[0], q[0]), max(p[1], q[1]), z1)
    else:
        bx, _side = None, None
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    cen = (cx, cy, (z0 + z1) / 2)
    faces = []
    # top / bottom
    a, b, c = poly[0], poly[1], poly[2]
    if bx:
        t_top = tex_fn((cx, cy, z1), (0, 0, 1), (bx[0], bx[1], z1, bx[2], bx[3], z1))
        t_bot = tex_fn((cx, cy, z0), (0, 0, -1), (bx[0], bx[1], z0, bx[2], bx[3], z0))
    else:
        t_top, t_bot = tex_fn((cx, cy, z1), (0, 0, 1)), tex_fn((cx, cy, z0), (0, 0, -1))
    faces.append(oriented_face((a[0], a[1], z1), (b[0], b[1], z1), (c[0], c[1], z1), cen, t_top,
                               [(p[0], p[1], z1) for p in poly]))
    faces.append(oriented_face((a[0], a[1], z0), (b[0], b[1], z0), (c[0], c[1], z0), cen, t_bot,
                               [(p[0], p[1], z0) for p in poly]))
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        dx, dy = q[0] - p[0], q[1] - p[1]
        l = math.hypot(dx, dy)
        n = (dy / l, -dx / l, 0)      # CCW polygon: outward is to the right of the edge
        mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (z0 + z1) / 2)
        a, b = ref_line(p, q) if dx and dy else (p, q)
        t = tex_fn(mid, n, _side(p, q)) if bx else tex_fn(mid, n)
        faces.append(oriented_face((a[0], a[1], z0), (b[0], b[1], z0), (a[0], a[1], z1), cen, t,
                                   [(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)]))
    x0, y0, x1, y1 = poly_bbox(poly)
    b = Brush(faces, (x0, y0, z0, x1, y1, z1), poly, kind, solid)
    n = len(poly)
    b.mesh = ([(p[0], p[1], z1) for p in poly] + [(p[0], p[1], z0) for p in poly],
              [list(range(n)), list(range(2 * n - 1, n - 1, -1))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)])
    return b


def box(x0, y0, z0, x1, y1, z1, tex, kind="detail", solid=True):
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    z0, z1 = min(z0, z1), max(z0, z1)
    return prism_brush([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, tex, kind, solid)


def polyhedron(verts, faces_idx, tex, kind="clip", solid=True):
    """Convex brush from vertices and face vertex-index lists (>= 3 non-collinear each)."""
    cen = tuple(sum(v[i] for v in verts) / len(verts) for i in range(3))
    faces = [oriented_face(verts[f[0]], verts[f[1]], verts[f[2]], cen, "" if callable(tex) else tex,
                           [verts[i] for i in f]) for f in faces_idx]
    if callable(tex):        # tex(face_centre, outward_normal) like prism_brush's tex_fn
        for fc in faces:
            c = tuple(sum(p[i] for p in fc.verts) / len(fc.verts) for i in range(3))
            fc.tex = tex(c, fc.normal())
    xs, ys, zs = [v[0] for v in verts], [v[1] for v in verts], [v[2] for v in verts]
    fp = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
    b = Brush(faces, (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)), fp, kind, solid)
    b.mesh = (list(verts), [list(f) for f in faces_idx])
    return b


def ramp(x0, y0, x1, y1, z_lo, z_hi, up, tex="CLIP", kind="clip"):
    """Triangular wedge over rect: height 0 at the low end rising to z_hi-z_lo at the high end.
    up: '+x', '-x', '+y', '-y' (direction of ascent)."""
    if up == "+x":
        lo = [(x0, y0), (x0, y1)]; hi = [(x1, y0), (x1, y1)]
    elif up == "-x":
        lo = [(x1, y0), (x1, y1)]; hi = [(x0, y0), (x0, y1)]
    elif up == "+y":
        lo = [(x0, y0), (x1, y0)]; hi = [(x0, y1), (x1, y1)]
    else:
        lo = [(x0, y1), (x1, y1)]; hi = [(x0, y0), (x1, y0)]
    v = [(lo[0][0], lo[0][1], z_lo), (lo[1][0], lo[1][1], z_lo),
         (hi[0][0], hi[0][1], z_lo), (hi[1][0], hi[1][1], z_lo),
         (hi[0][0], hi[0][1], z_hi), (hi[1][0], hi[1][1], z_hi)]
    faces = [(0, 1, 3, 2),       # bottom
             (0, 4, 5, 1),       # slope (lo edge -> hi top edge)
             (2, 3, 5, 4),       # vertical back at the high end
             (0, 2, 4), (1, 5, 3)]  # sides
    return polyhedron(v, faces, tex, kind)


def sloped_prism(poly, z0, z_top, tex, kind="ground"):
    """Convex polygon (units) with a flat bottom at z0 and a planar top z_top(x, y) (must be linear and
    > z0 everywhere). Used for ramps on non-rectangular footprints (east passage)."""
    poly = clean_poly(poly)
    n = len(poly)
    verts = [(p[0], p[1], int(round(z_top(p[0], p[1])))) for p in poly] + [(p[0], p[1], z0) for p in poly]
    faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))] + \
            [[i, n + i, n + (i + 1) % n, (i + 1) % n] for i in range(n)]
    b = polyhedron(verts, faces, tex, kind)
    b.footprint = poly
    return b


def sheared_slab(x0, x1, y0, y1, z_at_x0, z_at_x1, t, tex, kind="detail"):
    """Thin slab over the rect whose top falls/rises linearly along x (awning panels)."""
    v = [(x0, y0, z_at_x0 + t), (x1, y0, z_at_x1 + t), (x1, y1, z_at_x1 + t), (x0, y1, z_at_x0 + t),
         (x0, y0, z_at_x0), (x1, y0, z_at_x1), (x1, y1, z_at_x1), (x0, y1, z_at_x0)]
    faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    return polyhedron(v, faces, tex, kind)


def seg_brush(p, q, t, z0, z1, tex, kind="rail"):
    """Brush along segment p->q (units), thickness t on the LEFT side. None if degenerate."""
    w = segment_wall(p, q, t, z0, z1, tex, kind)
    return prism_brush(w.poly, z0, z1, tex, kind) if w else None


def octagon(cx, cy, d, z0, z1, tex, kind="column"):
    if spec.PROFILE == "real":       # glTF export: round things are round (12-32 sides by size)
        return cylinder(cx, cy, d, z0, z1, tex, kind, segs=max(12, min(32, int(d / 3))))
    r = d / 2.0
    k = r * math.tan(math.pi / 8)
    pts = [(r, -k), (r, k), (k, r), (-k, r), (-r, k), (-r, -k), (-k, -r), (k, -r)]
    poly = clean_poly([(cx + x, cy + y) for x, y in pts])
    return prism_brush(poly, z0, z1, tex, kind)


def cylinder(cx, cy, d, z0, z1, tex, kind="column", segs=24):
    """Real profile (glTF export): smooth column = `segs`-sided prism with float vertices (not for the game map:
    .map brush points are written as integers)."""
    r = d / 2.0
    poly = [(cx + r * math.cos(2 * math.pi * (i + 0.5) / segs), cy + r * math.sin(2 * math.pi * (i + 0.5) / segs))
            for i in range(segs)]
    b = prism_brush(poly, z0, z1, tex, kind)
    if not isinstance(tex, str):
        return b
    # side faces: U runs continuously around the circumference (one texture wrap per circumference-length of
    # texture, no per-face restart), V top-anchored ('fv' fits it to the height); explicit axes like sloped_plate
    name, modes = textures.parse(tex)
    su, sv = textures.scale(name)
    W, H = textures.size(name)
    for md in modes:
        if md.startswith("k") and len(md) > 1:
            su, sv = su * float(md[1:]), sv * float(md[1:])
    if "fv" in modes:
        sv = (z1 - z0) / float(H)
    seg_len = 2 * r * math.sin(math.pi / segs)
    for f in b.faces:
        n = f.normal()
        if abs(n[2]) > 0.5:
            continue
        p0 = f.verts[0]                              # side face of edge k = poly[k] -> poly[k + 1] (CCW)
        k = min(range(segs), key=lambda i: (poly[i][0] - p0[0]) ** 2 + (poly[i][1] - p0[1]) ** 2)
        start, arc = poly[k], k * seg_len
        t = (-n[1], n[0], 0.0)                       # z x n = CCW tangent = the viewer's right
        # u_px(P) = dot(P, t) / su + ou  with  u_px(start) = arc / su  (wrap continuity is approximate at k = 0)
        ou = (arc - (start[0] * t[0] + start[1] * t[1])) / su
        f.tex = name
        f.axes = (t, (0.0, 0.0, -1.0), su, sv, ou % W, (z1 / sv) % H)
    return b


def hexagon(cx, cy, d, z0, z1, tex, kind="column"):
    """6-sided prism, flat sides facing +-y (v1.3 columns: 25% fewer faces than an octagon at 16 u)."""
    r = d / 2.0 / math.cos(math.pi / 6)      # across flats = d
    pts = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in (0, 60, 120, 180, 240, 300)]
    poly = clean_poly([(cx + x, cy + y) for x, y in pts])
    return prism_brush(poly, z0, z1, tex, kind)


# ------------------------------------------------------------------------------------------
# Composite primitives
# ------------------------------------------------------------------------------------------

def _along(rect, up):
    """Return (start, end, lateral0, lateral1, axis) for a rect and ascent direction."""
    x0, y0, x1, y1 = rect
    if up == "+x":
        return x0, x1, y0, y1, 0, 1
    if up == "-x":
        return x1, x0, y0, y1, 0, -1
    if up == "+y":
        return y0, y1, x0, x1, 1, 1
    return y1, y0, x0, x1, 1, -1


def _slice_box(axis, a0, a1, l0, l1, z0, z1, tex, kind):
    a0, a1 = min(a0, a1), max(a0, a1)
    if axis == 0:
        return box(a0, l0, z0, a1, l1, z1, tex, kind)
    return box(l0, a0, z0, l1, a1, z1, tex, kind)


STAIR_LAND = "br_stair_land"     # cream terrazzo: landings, core floors, step sides (site photos 113 / 133)
STAIR_WALL = "br_stair_wall"     # white painted wall above the marble dado
STAIR_DADO_H = 56                # marble dado height (1.15 m)


def stair_fn(up, top=None, riser=True):
    """tex_fn for stair steps / landings ascending toward `up` ('+x','-x','+y','-y'): tread top = cream
    terrazzo with the anti-slip nosing strips on the front edge (V = ascent direction, fitted to the tread
    depth), riser (face toward the descent) = riser texture with its top on the step top, rest terrazzo."""
    d = DIR_N[up]
    top = top or "br_stair_tread|fv|tr" + up

    def fn(c, n):
        if n[2] > 0.7:
            return top
        if n[2] < -0.7:
            return "br_soffit"
        if riser and n[0] * d[0] + n[1] * d[1] < -0.7:
            return "br_stair_riser|tl"
        return STAIR_LAND
    return fn


def straight_flight(rect, up, z0, z1, tread, riser_max, tex=None):
    """Straight stair inside rect (units) rising from z0 toward `up`; the last riser steps onto
    whatever is beyond the rect end at height z1. Returns (steps, clip_ramp, length_used).
    Steps are solid down to z0. The CLIP ramp passes through the nosings (smooth movement)."""
    start, end, l0, l1, axis, sgn = _along(rect, up)
    tex = tex or stair_fn(up)
    H = z1 - z0
    n = max(1, math.ceil(H / riser_max))
    steps = []
    for k in range(1, n):
        top = z0 + (k * H / n if spec.PROFILE == "real" else round(k * H / n))
        a = start + sgn * (k - 1) * tread
        steps.append(_slice_box(axis, a, a + sgn * tread, l0, l1, z0, top, tex, "stair"))
    run_end = start + sgn * (n - 1) * tread
    # ramp: from one tread before the first riser (at z0) to the top of the flight (z1)
    r0 = start - sgn * tread
    a0, a1 = min(r0, run_end), max(r0, run_end)
    if axis == 0:
        rb = ramp(a0, l0, a1, l1, z0, z1, up)
    else:
        rb = ramp(l0, a0, l1, a1, z0, z1, up)
    return steps, rb, abs(run_end - start)


def dogleg(rect, near, a_half, z0, z1, ceil_z, tread, riser_max, entry, divider, tex=None, balust="{br_balust",
           top_block=0, flight_w=None):
    """Dog-leg stair core. rect = core interior (units). near: 'E','W','N','S' (door face).
    Flight A on a_half ('lo'/'hi' lateral half) climbs away from the near face to a full-width
    landing at the far end; flight B climbs back on the other half to an upper landing at z1 at
    the near end. Doors (returned as lateral spans): ground door on half A, upper door on half B.
    Returns dict(detail=[brushes], clip=[brushes], alpha=[balustrade brushes for a func_wall],
    door_a=(l0, l1), door_b=(l0, l1))."""
    x0, y0, x1, y1 = rect
    if near in "EW":
        axis, lat0, lat1 = 0, y0, y1
        nearc, farc = (x1, x0) if near == "E" else (x0, x1)
    else:
        axis, lat0, lat1 = 1, x0, x1
        nearc, farc = (y1, y0) if near == "N" else (y0, y1)
    sgn = 1 if farc > nearc else -1      # direction from near toward far
    if flight_w:                         # real profile: flights of real width, the rest = wall between them
        divider = max(divider, (lat1 - lat0) - 2 * flight_w)
    mid = (lat0 + lat1) // 2
    half_lo = (lat0, mid - divider // 2)
    half_hi = (mid + divider // 2, lat1)
    ha, hb = (half_lo, half_hi) if a_half == "lo" else (half_hi, half_lo)
    H = z1 - z0
    n = max(2, math.ceil(H / riser_max))
    na = (n + 1) // 2
    z_land = z0 + (na * H / n if spec.PROFILE == "real" else round(na * H / n))
    width = ha[1] - ha[0]
    detail, clip, alpha = [], [], []

    def mk_rect(a0, a1, l):
        a0, a1 = min(a0, a1), max(a0, a1)
        return (a0, l[0], a1, l[1]) if axis == 0 else (l[0], a0, l[1], a1)

    up_dir = ("+x" if sgn > 0 else "-x") if axis == 0 else ("+y" if sgn > 0 else "-y")
    down_dir = ("-x" if sgn > 0 else "+x") if axis == 0 else ("-y" if sgn > 0 else "+y")
    # flight A
    a_start = nearc + sgn * entry
    a_len = (na - 1) * tread
    stA, rA, _ = straight_flight(mk_rect(a_start, a_start + sgn * a_len, ha), up_dir, z0, z_land, tread, riser_max)
    land0 = a_start + sgn * a_len
    if flight_w:
        # real profile = OPEN WELL. Flight A: steps a riser high on a stringer slab (terrazzo band, one riser
        # thick, under the line through the riser roots), the space under it closed by a spandrel wall down to
        # the floor (marble dado + white wall, as the core's walls)
        r = (z_land - z0) / float(len(stA) + 1)
        for st in stA:
            detail.append(_re_step(st, axis, r, stair_fn(up_dir)))
        rt = r / float(tread)
        detail.append(slant_brush(axis, ha[0], ha[1], a_start, land0, z0 - r, z0, z_land - 2 * r, z_land - r,
                                  STAIR_LAND, "stair"))
        a_k = a_start + sgn * (STAIR_DADO_H + r) / rt            # soffit line reaches the dado top
        dado = tsel("br_stair_dado", "br_stair_dado|tl")
        detail.append(profile_prism(axis, ha[0], ha[1], [(a_start + sgn * tread, z0), (land0, z0),
                                                          (land0, z0 + STAIR_DADO_H), (a_k, z0 + STAIR_DADO_H)],
                                    dado, "stair"))
        if z_land - 2 * r > z0 + STAIR_DADO_H + 1:
            detail.append(profile_prism(axis, ha[0], ha[1], [(a_k, z0 + STAIR_DADO_H), (land0, z0 + STAIR_DADO_H),
                                                              (land0, z_land - 2 * r)], STAIR_WALL, "stair"))
    else:
        detail += stA
    clip.append(rA)
    # far landing (full width)
    if abs(farc - land0) < width:
        raise ValueError("stair core too short for landing: %s" % (rect,))
    if flight_w:
        # real profile: a landing slab two risers thick on a wall (dado + white): it faces the well and the nook
        r2 = 2 * (z_land - z0) / float(len(stA) + 1)
        detail.append(_slice_box(axis, land0, farc, lat0, lat1, z_land - r2, z_land,
                                 stair_fn(up_dir, STAIR_LAND, riser=False), "stair"))
        detail.append(_slice_box(axis, land0, farc, lat0, lat1, z0, z0 + STAIR_DADO_H,
                                 tsel("br_stair_dado", "br_stair_dado|tl"), "stair"))
        if z_land - r2 > z0 + STAIR_DADO_H + 1:
            detail.append(_slice_box(axis, land0, farc, lat0, lat1, z0 + STAIR_DADO_H, z_land - r2, STAIR_WALL,
                                     "stair"))
    else:
        detail.append(_slice_box(axis, land0, farc, lat0, lat1, z0, z_land,
                                 stair_fn(up_dir, STAIR_LAND, riser=False), "stair"))
    # flight B (descending toward near from the landing edge)
    nb = n - na
    b_len = (nb - 1) * tread
    b_far = land0 - sgn * b_len         # near-most end of B steps
    stB, rB, _ = straight_flight(mk_rect(b_far, land0, hb), down_dir, z_land, z1, tread, riser_max)
    if flight_w:
        # real profile = OPEN WELL: flight B is a concrete flight with a sloped soffit, not a block solid down to
        # the far landing: each step is only its own riser high (bottom on the line through the riser roots) and
        # one slab under them, a riser thick (waist ~0.17 m), runs from the far landing's face to the upper
        # landing; its underside (br_soffit) meets the upper landing's underside (slab 2 risers thick) at b_far
        rb = (z1 - z_land) / float(len(stB) + 1)
        for st in stB:
            detail.append(_re_step(st, axis, rb, stair_fn(down_dir)))

        def slab_fn(c, n):
            return "br_soffit" if n[2] < -0.5 else STAIR_LAND
        detail.append(slant_brush(axis, hb[0], hb[1], land0, b_far, z_land - rb, z_land, z1 - 2 * rb, z1 - rb,
                                  slab_fn, "stair"))
        land_t = 2 * rb
    else:
        detail += stB
        land_t = 16
    clip.append(rB)
    # upper landing (half B, near end -> start of B steps), slab 16 thick
    if abs(b_far - nearc) < entry:
        raise ValueError("stair core too short for upper landing: %s" % (rect,))
    detail.append(_slice_box(axis, nearc, b_far, hb[0], hb[1], z1 - land_t, z1, stair_fn(down_dir, STAIR_LAND),
                             "stair"))
    # v1.11 (bot nav): top_block = the first `top_block` units of the upper landing next to the top riser are
    # solid down to the far-landing level, like the steps, instead of a 16 u slab over the open nook. ReGameDLL's
    # nav analysis probes the ground of the next 25 u grid point starting from the CURRENT node's height (+1,
    # +11, ...): when the last grid node on the flight lies more than 16 u below the landing (two steps down), the
    # probe starts under the thin slab, finds the nook floor instead of the landing, and the flight is never
    # linked to the landing (SE stair until v1.10). Needs >= 25 u (one grid step).
    if top_block:
        detail.append(_slice_box(axis, b_far, b_far - sgn * top_block, hb[0], hb[1], z_land, z1 - 16,
                                 stair_fn(down_dir, STAIR_LAND, riser=False), "stair"))
    if flight_w:
        well_rails(detail, alpha, axis, sgn, ha, hb, nearc, a_start, land0, b_far, z0, z_land, z1,
                   (z1 - z0) / float(n), balust)
        return dict(detail=detail, clip=clip, alpha=alpha, door_a=ha, door_b=hb, near=nearc, axis=axis, sgn=sgn,
                    far=farc, a_start=a_start, land0=land0, b_far=b_far, z_land=z_land, lat=(lat0, lat1),
                    mid=mid, divider=divider, tread=tread, a_half=a_half, well=True, riser=(z1 - z0) / float(n))
    # divider wall between flights (from the entry line to the far landing): marble dado + painted wall
    dz = min(ceil_z, z0 + 56)
    detail.append(_slice_box(axis, a_start, land0, mid - divider // 2, mid + divider // 2, z0, dz,
                             tsel("br_stair_dado", "br_stair_dado|tl"), "wall"))
    detail.append(_slice_box(axis, a_start, land0, mid - divider // 2, mid + divider // 2, dz, ceil_z,
                             STAIR_WALL, "wall"))
    # upper-landing edge over the open entry zone (near -> entry line): slab edge + wrought-iron
    # balustrade (alpha func_wall panel, 2 u, centred) + timber handrail
    rl = (mid - divider // 2, mid + divider // 2)
    detail.append(_slice_box(axis, nearc, a_start, rl[0], rl[1], z1 - 16, z1, STAIR_LAND, "rail"))
    detail.append(_slice_box(axis, nearc, a_start, mid - 2, mid + 2, z1 + 44, z1 + 48, "br_wood_dark", "rail"))
    face = "+y" if axis == 0 else "+x"
    a0, a1 = min(nearc, a_start), max(nearc, a_start)
    alpha.append(card(face, mid - 1, a0, a1, z1, z1 + 44, balust + "|fv", t=2))
    return dict(detail=detail, clip=clip, alpha=alpha, door_a=ha, door_b=hb, near=nearc, axis=axis, sgn=sgn,
                far=farc, a_start=a_start, land0=land0, b_far=b_far, z_land=z_land, lat=(lat0, lat1), mid=mid,
                divider=divider, tread=tread, a_half=a_half)


def _re_step(st, axis, r, tex):
    """Real profile: a straight_flight step block cut down to its own riser height r (top - r .. top)."""
    x0, y0, _z0, x1, y1, z1 = st.bbox
    return box(x0, y0, z1 - r, x1, y1, z1, tex, "stair")


def profile_prism(along, c0, c1, prof, tex, kind="detail", solid=True):
    """Convex brush = convex polygon prof [(a, z), ...] in the vertical plane of axis `along` (0 = x, 1 = y),
    extruded from c0 to c1 on the other horizontal axis."""
    def pt(a, c, z):
        return (a, c, z) if along == 0 else (c, a, z)
    n = len(prof)
    v = [pt(a, c0, z) for a, z in prof] + [pt(a, c1, z) for a, z in prof]
    faces = [list(range(n)), list(range(n, 2 * n))] + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
    return polyhedron(v, faces, tex, kind, solid)


RAIL_H = 44            # balustrade card above the nosing line / landing (0.92 m) + 4 u timber handrail = 1.0 m


def well_rails(detail, alpha, axis, sgn, ha, hb, nearc, a_start, land0, b_far, z0, z_land, z1, r, balust):
    """Real profile, open-well dog-leg: balustrade cards (alpha, solid: they go into the core's func_wall /
    the glTF railings collision) + timber handrails along every edge facing the well: the inner edge of flight A
    (sloped), the far landing's edge (slightly sloped: it joins the two flights' handrails), the inner edge of
    flight B (sloped) and of the upper landing (level, to the near wall). Cards stand in the well against the
    edge (side-mounted on the stringer, 2 u thick); their bottom edge runs one riser r below the nosing line
    (= the riser roots), so it is buried in the steps / slabs everywhere and nothing can be walked under."""
    ea = ha[1] if ha[0] < hb[0] else ha[0]          # inner lateral edge of half A / half B
    eb = hb[0] if ha[0] < hb[0] else hb[1]
    s = 1 if eb > ea else -1                         # lateral direction A -> B (= into the well, seen from A)
    lax = 1 - axis
    R, h = RAIL_H, RAIL_H + r

    def run(e, sd, a0, a1, zt0, zt1):
        """card + handrail along the main axis at lateral edge e, card on side sd (into the well)"""
        c0, c1 = sorted((e, e + 2 * sd))
        alpha.append(slant_card(axis, c0, c1, a0, a1, zt0 - h, zt0, zt1 - h, zt1, balust))
        c0, c1 = sorted((e - sd, e + 3 * sd))
        detail.append(slant_brush(axis, c0, c1, a0, a1, zt0, zt0 + 4, zt1, zt1 + 4, "br_wood_dark", "rail"))

    # flight A: nosing line z0 + r (first riser at a_start) -> z_land (last riser at land0)
    run(ea, s, a_start, land0, z0 + r + R, z_land + R)
    # far landing edge (in the well against the landing's face), A edge -> B edge
    c0, c1 = sorted((land0, land0 - 2 * sgn))
    alpha.append(slant_card(lax, c0, c1, ea, eb, z_land + R - h, z_land + R, z_land + r + R - h, z_land + r + R,
                            balust))
    c0, c1 = sorted((land0 + sgn, land0 - 3 * sgn))
    detail.append(slant_brush(lax, c0, c1, ea - s, eb + s, z_land + R, z_land + R + 4, z_land + r + R,
                              z_land + r + R + 4, "br_wood_dark", "rail"))
    # flight B: nosing line z_land + r at land0 -> z1 at b_far
    run(eb, -s, land0, b_far, z_land + r + R, z1 + R)
    # upper landing edge, level, b_far -> near wall
    run(eb, -s, b_far, nearc, z1 + R, z1 + R)


def sloped_plate(axis, wall, side, a0, zt0, a1, zt1, h, tex, t=1):
    """Decal plate on a stair-core wall whose top edge runs from (a0, zt0) to (a1, zt1) (a = coordinate along
    the flight axis, 0 = x / 1 = y; z) and whose bottom edge is h below: the marble dado following a flight.
    wall = lateral coordinate of the wall plane, side = +1 / -1 = lateral direction the plate faces.
    The visible face carries `tex` with SHEARED axes (V = (slope, -1), fitted to h) so the texture's top row
    (cap strip) follows the slope; all other faces NULL."""
    def pt(a, lat, z):
        return (a, lat, z) if axis == 0 else (lat, a, z)
    front = [pt(a0, wall + side * t, zt0), pt(a1, wall + side * t, zt1), pt(a1, wall + side * t, zt1 - h),
             pt(a0, wall + side * t, zt0 - h)]
    back = [pt(a0, wall, zt0), pt(a1, wall, zt1), pt(a1, wall, zt1 - h), pt(a0, wall, zt0 - h)]
    faces = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (3, 2, 6, 7), (0, 3, 7, 4), (1, 2, 6, 5)]
    b = polyhedron(front + back, faces, "NULL", "decal")
    m = (zt1 - zt0) / float(a1 - a0)
    su, _sv = textures.scale(tex)
    H = textures.size(tex)[1]
    sv = h / float(H)
    Uax = (1.0, 0.0, 0.0) if axis == 0 else (0.0, 1.0, 0.0)
    Vax = (m, 0.0, -1.0) if axis == 0 else (0.0, m, -1.0)
    ov = -(m * a0 - zt0) / sv
    lat_i = 1 if axis == 0 else 0
    for f in b.faces:
        if f.normal()[lat_i] * side > 0.9:
            f.tex = tex
            f.axes = (Uax, Vax, su, sv, 0.0, ov % H)
    return b


def slant_brush(along, c0, c1, a0, a1, zb0, zt0, zb1, zt1, tex, kind="detail", solid=True):
    """Convex brush that runs along axis `along` (0 = x, 1 = y) from a0 to a1, spans c0..c1 on the other
    horizontal axis, and whose bottom / top edges are straight lines: z zb0..zt0 at a0, zb1..zt1 at a1
    (a sloped handrail, a stair's soffit slab, a balustrade card). tex = texture or tex_fn(c, n)."""
    def pt(a, c, z):
        return (a, c, z) if along == 0 else (c, a, z)
    v = [pt(a0, c0, zb0), pt(a1, c0, zb1), pt(a1, c0, zt1), pt(a0, c0, zt0),
         pt(a0, c1, zb0), pt(a1, c1, zb1), pt(a1, c1, zt1), pt(a0, c1, zt0)]
    faces = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 3, 7, 4), (1, 2, 6, 5), (0, 1, 5, 4), (3, 2, 6, 7)]
    return polyhedron(v, faces, tex, kind, solid)


def slant_card(along, c0, c1, a0, a1, zb0, zt0, zb1, zt1, tex):
    """Two-sided alpha balustrade card (slant_brush shape, thickness c1 - c0) whose top edge may slope: both big
    faces carry `tex` with explicit axes, U = horizontal (z x normal: never mirrored), V sheared so the
    texture's rows follow the top edge and its columns stay vertical, V fitted to the card height (top row on
    the top edge). Other faces NULL. Real profile: the open-well stair balustrades."""
    b = slant_brush(along, c0, c1, a0, a1, zb0, zt0, zb1, zt1, "NULL", "card")
    h = zt0 - zb0
    m = (zt1 - zt0) / float(a1 - a0)            # slope of the top edge per unit along +along
    su, _sv = textures.scale(tex)
    H = textures.size(tex)[1]
    sv = h / float(H)
    ci = 1 - along
    top = (a0, c0, zt0) if along == 0 else (c0, a0, zt0)
    for f in b.faces:
        n = f.normal()
        if abs(n[ci]) > 0.9:
            U = (-n[1], n[0], 0.0)                 # z x n
            k = m * U[along]
            V = (k * U[0], k * U[1], -1.0)
            ov = -(V[0] * top[0] + V[1] * top[1] + V[2] * top[2]) / sv
            f.tex = tex
            f.axes = (U, V, su, sv, 0.0, ov % H)
    return b


def railing(x0, y0, x1, y1, z0, parapet_h, rail_h, post_pitch=96, post=4, bar=4):
    """Gallery balustrade over the strip rect (units): solid planter parapet + posts + handrail."""
    out = [box(x0, y0, z0, x1, y1, z0 + parapet_h, "DEV_RAIL", "rail")]
    if rail_h > parapet_h:
        long_x = (x1 - x0) >= (y1 - y0)
        cxm, cym = (x0 + x1) // 2, (y0 + y1) // 2
        if long_x:
            out.append(box(x0, cym - bar // 2, z0 + rail_h - bar, x1, cym + bar // 2, z0 + rail_h, "DEV_RAIL", "rail"))
            n = max(1, (x1 - x0) // post_pitch)
            for i in range(n + 1):
                px = x0 + round(i * (x1 - x0 - post) / n)
                out.append(box(px, cym - post // 2, z0 + parapet_h, px + post, cym + post // 2, z0 + rail_h - bar, "DEV_RAIL", "rail"))
        else:
            out.append(box(cxm - bar // 2, y0, z0 + rail_h - bar, cxm + bar // 2, y1, z0 + rail_h, "DEV_RAIL", "rail"))
            n = max(1, (y1 - y0) // post_pitch)
            for i in range(n + 1):
                py = y0 + round(i * (y1 - y0 - post) / n)
                out.append(box(cxm - post // 2, py, z0 + parapet_h, cxm + post // 2, py + post, z0 + rail_h - bar, "DEV_RAIL", "rail"))
    return out


def segment_wall(p, q, t, z0, z1, tex, kind="mass"):
    """Thin wall along segment p->q (units), thickness t on the LEFT side (inside of a CCW ring)."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    l = math.hypot(dx, dy)
    nx, ny = -dy / l * t, dx / l * t
    poly = clean_poly([p, q, (q[0] + nx, q[1] + ny), (p[0] + nx, p[1] + ny)])
    return Prism(poly, z0, z1, {"side": tex, "top": tex, "bottom": tex}, kind) if poly else None


# ------------------------------------------------------------------------------------------
# Texture selectors / thin decor helpers
# ------------------------------------------------------------------------------------------

def tsel(top, side, bottom=None, **dirs):
    """tex_fn by face orientation: top (n.z > 0.7), bottom (n.z < -0.7, default = side), side; optional
    per-direction side overrides px/nx/py/ny (outward normal +x/-x/+y/-y)."""
    bottom = bottom or side

    def fn(c, n):
        if n[2] > 0.7:
            return top
        if n[2] < -0.7:
            return bottom
        for key, (k, sgn) in (("px", (0, 1)), ("nx", (0, -1)), ("py", (1, 1)), ("ny", (1, -1))):
            if key in dirs and n[k] * sgn > 0.7:
                return dirs[key]
        return side
    return fn


DIR_N = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0)}


def plate(face, wall, a0, a1, z0, z1, tex, side="br_metal_blk", t=1, both=False, kind="decal"):
    """Thin plate in front of a wall plane (decals: signs, posters). face = direction the plate faces
    ('+x','-x','+y','-y'); wall = wall plane coordinate (units); a0..a1 along the wall; z0..z1."""
    d = DIR_N[face]
    a0, a1 = min(a0, a1), max(a0, a1)
    if face in ("+x", "-x"):
        x0, x1 = (wall, wall + t) if face == "+x" else (wall - t, wall)
        b = (x0, a0, z0, x1, a1, z1)
    else:
        y0, y1 = (wall, wall + t) if face == "+y" else (wall - t, wall)
        b = (a0, y0, z0, a1, y1, z1)

    def fn(c, n):
        dot = n[0] * d[0] + n[1] * d[1]
        if dot > 0.7 or (both and dot < -0.7):
            return tex
        return side
    return box(*b, fn, kind)


def card(face, centre, a0, a1, z0, z1, tex, t=1):
    """Two-sided alpha card (for func_illusionary / func_wall rendermode 4): thin brush whose two big
    faces carry `tex`, all other faces NULL. face = '+x'/'+y' (normal axis of the card plane)."""
    return plate(face, centre, a0, a1, z0, z1, tex, side="NULL", t=t, both=True, kind="card")
