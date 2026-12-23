#!/usr/bin/env python3
"""Offline walk check (v1.7): can a standing player walk a route without noclip?

Uses the compiled BSP's hull 1 (the 32 x 32 x 72 standing-player clip hull) of the world AND of every solid
brush entity (func_wall: props, balustrades, gates). A route is a polyline in real metres; the player origin
is moved along it in 2 u steps. At every step the hull must be empty somewhere between the current height
and +18 u (the engine's step height), then the player drops to the floor. A step that needs more than 18 u
of climb, or an origin stuck in solid, fails the route. Every route is walked in both directions.
Not modelled: acceleration, friction on ramps, crouching, jumping, doors (there are none) - so "OK" means
plain walking works; it is not an in-engine play test.

  python3 tools/walk_check.py [--bsp build/de_teder.bsp]
"""
import argparse
import math
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import spec  # noqa: E402

STEP = 18
HALF = 36          # origin above the feet
F1 = 200           # 1st floor (u)

# (name, start feet z (u), [(x, y) metres ...][, options: step = max rise per move (45 = jumping), broken = the
#  func_breakable panes are gone])
ROUTES = [
    ("Romano stair: W arcade -> 3 flights -> terrace -> Romano door A -> inside", 8,
     [(17.2, 50.5), (15.7, 50.5), (13.6, 50.5), (13.2, 49.2), (10.4, 49.2), (10.4, 51.8), (12.0, 51.8),
      (13.6, 51.8), (13.9, 54.8), (13.9, 57.6)]),
    ("Romano stair, north side of flight 1: arcade -> landing 1 (bench side)", 8,
     [(17.2, 52.2), (14.6, 52.2), (13.9, 51.6)]),
    ("west corridor: north strip -> mural end -> yard door -> yard -> gate", 8,
     [(17.2, 54.5), (7.2, 54.5), (6.6, 53.6), (6.6, 52.2), (6.1, 51.0), (6.1, 44.5)]),
    ("yard -> toilet 3 (in front of the bowl)", 0, [(6.1, 51.0), (8.05, 51.0)]),
    ("yard -> toilet 2 (in front of the bowl)", 0, [(6.1, 48.5), (8.05, 48.5)]),
    ("yard -> toilet 1 (in front of the bowl)", 0, [(6.1, 46.0), (8.05, 46.0)]),
    ("Jazz Kissa south door -> west corridor", 0, [(13.8, 57.4), (13.8, 54.5)]),
    ("terrace -> Romano door B -> inside", F1, [(17.7, 53.6), (17.7, 57.6)]),
    ("W gallery -> terrace -> Romano stair top", F1, [(17.4, 46.0), (17.4, 51.2), (13.6, 51.8)]),
    ("SW stair (unchanged): gate passage -> 1F W gallery", 0,
     [(19.6, 8.1), (12.6, 8.1), (12.6, 10.4), (17.5, 10.4), (17.5, 12.6)]),
    ("NE stair: E arcade -> entry steps -> flight A -> flight B -> 1F door -> E gallery -> terrace", 8,
     [(29.0, 46.4), (31.0, 46.4), (32.6, 46.4), (36.8, 46.4), (36.8, 48.9), (32.2, 48.9), (29.2, 48.9),
      (29.0, 52.0)]),
    ("Nuweiba passage -> E arcade -> NE stair door", 0, [(34.0, 51.8), (29.0, 51.8), (29.0, 46.4), (31.4, 46.4)]),
    # v1.9 (entrance / park / courtyard pass): the routes past the new solid objects
    ("Jaffa Rd -> gate (between the open leaves) -> courtyard", 0,
     [(27.0, -2.0), (22.7, -1.0), (22.7, 7.5), (22.7, 14.0)]),
    ("Jaffa Rd sidewalk past the barrier cabinet into the gate mouth", 0, [(16.0, -1.5), (19.2, -2.2), (21.4, -2.0), (21.4, 6.0)]),
    ("park -> under the canopy -> north passage -> north strip", 0,
     [(25.0, 72.0), (25.0, 66.0), (25.0, 56.5), (25.0, 53.4)]),
    ("park, along the facade between the planters and across the passage mouth", 0,
     [(34.5, 67.2), (27.5, 67.2), (23.5, 66.8), (19.0, 67.2)]),
    ("north strip: Nuweiba passage -> past the waste counter -> west corridor mouth", 0,
     [(29.4, 53.0), (24.0, 53.6), (17.2, 54.4)]),
    ("courtyard: old site A (Teder bar) -> east of the round bench and the bleacher -> north strip", 0,
     [(25.0, 43.6), (26.0, 44.0), (26.0, 51.6), (25.0, 53.2)]),
    ("courtyard: north edge of the old site A -> west of the round bench", 0, [(21.52, 42.6), (21.78, 43.4), (21.78, 46.6)]),
    ("courtyard: W arcade <-> courtyard between column and west bleacher", 0,
     [(17.4, 35.46), (21.95, 35.46), (21.95, 38.9)]),
    # v1.10 (first floor + interiors pass): past every new or moved solid
    ("terrace: stair top -> along the north wall past the steel cabinet -> east end -> E gallery", F1,
     [(13.6, 52.4), (19.0, 54.7), (22.7, 54.7), (30.0, 54.6), (33.6, 53.4), (29.0, 52.0), (29.0, 48.9)]),
    ("terrace east end: around the round table (north side, then east side)", F1,
     [(33.0, 53.0), (33.5, 55.4), (35.6, 55.4), (35.6, 53.2)]),
    ("Romano: door A -> past the WC-sign stub -> between DJ desk and bar -> west wall -> behind the DJ desk", F1,
     [(13.9, 54.8), (13.9, 57.8), (12.4, 58.3), (9.0, 58.9), (7.5, 59.75), (5.85, 59.75), (5.85, 57.4)]),
    ("Romano: east end of the bar -> behind the bar", F1, [(13.2, 59.6), (12.4, 60.6), (12.4, 61.6), (7.0, 61.65)]),
    ("Romano: door A -> along the south wall past the column -> door B -> terrace", F1,
     [(13.9, 57.3), (15.6, 57.35), (17.7, 57.3), (17.7, 53.6)]),
    ("Romano: door B -> between the tables -> WC door in the NE corner", F1,
     [(17.7, 53.6), (17.7, 57.8), (17.5, 59.7), (19.2, 60.6), (19.2, 61.8)]),
    ("Romano: door B -> west end along the middle of the room", F1, [(17.7, 57.8), (15.6, 58.6), (12.5, 58.6), (8.0, 58.2)]),
    ("W arcade past the thicker columns: north -> south between wall and column row", 8,
     [(17.2, 47.5), (17.2, 30.0), (17.2, 14.0)]),
    ("E arcade past the thicker columns: north -> south between wall and column row", 8,
     [(29.0, 47.0), (29.0, 30.0), (29.0, 16.5)]),
    ("SE stair (v1.11: solid block under the top of the upper flight): gate passage -> 1F S walkway", 0,
     [(25.2, 8.1), (27.4, 8.1), (32.9, 8.1), (32.9, 10.4), (27.4, 10.4), (25.2, 10.4)]),
    ("SE stair: gate passage -> flights -> 1F north door -> E gallery", 0,
     [(25.2, 8.1), (27.4, 8.1), (32.9, 8.1), (32.9, 10.4), (28.45, 10.4), (28.45, 12.6), (28.9, 16.0)]),
    ("SE stair: the pocket under the upper landing (under the new block: crouch height only beyond it)", 0,
     [(27.4, 8.1), (27.4, 10.4), (28.2, 10.4)]),
    # v1.11: bomb site A = Nuweiba
    ("site A: gate passage -> courtyard -> E arcade -> NE corner -> Nuweiba passage -> ring", 0,
     [(22.67, 9.0), (26.17, 19.67), (29.0, 22.0), (29.0, 51.0), (38.6, 51.8)]),
    ("site A: courtyard east of the round bench -> NE corner -> Nuweiba passage -> ring", 0,
     [(26.0, 44.0), (26.0, 50.3), (29.5, 51.8), (38.6, 51.8)]),
    ("site A: north passage -> north strip -> Nuweiba passage -> ring", 0,
     [(25.0, 60.0), (25.0, 56.0), (26.0, 53.6), (28.0, 53.4), (30.6, 52.0), (38.6, 51.8)]),
    ("site A: Club Rafi door -> E arcade north -> Nuweiba passage", 0,
     [(31.0, 31.0), (29.0, 31.5), (29.0, 51.6), (38.6, 51.8)]),
    ("site A: E arcade -> Nuweiba passage -> ring in front -> door -> inside -> ring on the floor", 8,
     [(29.0, 47.5), (29.0, 51.8), (38.6, 51.8), (41.2, 52.4), (41.2, 54.3), (40.9, 56.7), (38.8, 57.3)]),
    ("site A: Simtat corridor -> Nuweiba passage -> door -> inside", 56,
     [(61.0, 47.6), (50.0, 49.95), (43.0, 51.6), (41.2, 52.2), (41.2, 54.3), (40.9, 56.8)]),
    ("site A inside: door -> strip behind the window -> west lane -> open floor -> middle lane -> east lane -> door", 0,
     [(41.2, 54.3), (37.0, 54.3), (37.0, 57.0), (38.875, 57.0), (38.875, 54.3), (40.85, 54.3), (40.85, 57.0)]),
    ("site A window, glass broken, west half: passage -> jump over the sill -> inside", 0,
     [(37.33, 51.8), (37.33, 54.3), (37.0, 54.5), (37.0, 57.0)], dict(broken=True, step=45)),
    ("site A window, glass broken, east half: passage -> jump over the sill -> inside", 0,
     [(39.375, 51.8), (39.375, 54.3), (38.875, 54.6), (38.875, 57.0)], dict(broken=True, step=45)),
    ("site A window, glass broken, straight through the middle (past the decor mullion)", 0,
     [(38.375, 51.8), (38.375, 54.3), (38.875, 54.6)], dict(broken=True, step=45)),
]
# Routes that must be BLOCKED (name, start feet z, points, options): the window with the glass intact, and the
# sill without a jump
BLOCKED = [
    ("site A window, glass intact (jump allowed)", 0, [(37.33, 51.8), (37.33, 54.4)], dict(step=45)),
    ("site A window, broken, plain walking (no jump: the sill is 24 u)", 0, [(37.33, 51.8), (37.33, 54.4)],
     dict(broken=True)),
    # behind the Nuweiba bar (the bartender's strip): the gaps between the counter ends and the record shelves
    # are too small for the hull (v1.6 layout); only a crouch-jump over the 50 u counter gets there. The bomb
    # zone therefore ends at the counter front (spec.BOMBSITES)
    ("site A inside: round the west end of the bar to behind it (walking)", 0,
     [(38.8, 57.3), (37.2, 57.9), (36.9, 58.1), (36.45, 58.45), (36.45, 59.45)], {}),
    ("site A inside: round the east end of the bar to behind it (walking)", 0,
     [(38.8, 57.3), (40.8, 57.9), (41.1, 58.1), (41.55, 58.45), (41.55, 59.45)], {}),
]


class Bsp:
    def __init__(self, path):
        d = open(path, "rb").read()
        lumps = [struct.unpack_from("<ii", d, 4 + 8 * i) for i in range(15)]

        def lump(i):
            o, l = lumps[i]
            return d[o:o + l]
        pl = lump(1)
        self.planes = [struct.unpack_from("<4f", pl, i * 20) for i in range(len(pl) // 20)]
        cn = lump(9)
        self.clip = [struct.unpack_from("<ihh", cn, i * 8) for i in range(len(cn) // 8)]
        m = lump(14)
        self.models = [struct.unpack_from("<9f4i3i", m, i * 64) for i in range(len(m) // 64)]
        ents = lump(0).decode("latin-1")
        self.solid = [0]
        self.breakable = set()             # v1.11: models of func_breakable (skipped when a route says broken)
        for blk in re.findall(r"\{[^{}]*\}", ents):
            kv = dict(re.findall(r'"([^"]*)"\s+"([^"]*)"', blk))
            if kv.get("model", "").startswith("*") and kv.get("classname") in ("func_wall", "func_breakable"):
                self.solid.append(int(kv["model"][1:]))
                if kv["classname"] == "func_breakable":
                    self.breakable.add(int(kv["model"][1:]))
        self.broken = False

    def contents(self, model, p):
        node = self.models[model][9 + 1]        # headnode[1] = hull 1
        while node >= 0:
            pn, c0, c1 = self.clip[node]
            n = self.planes[pn]
            node = c0 if n[0] * p[0] + n[1] * p[1] + n[2] * p[2] - n[3] >= 0 else c1
        return node

    def empty(self, p):
        for m in self.solid:
            if self.broken and m in self.breakable:
                continue
            mn = self.models[m]
            if m and not (mn[0] - 40 <= p[0] <= mn[3] + 40 and mn[1] - 40 <= p[1] <= mn[4] + 40
                          and mn[2] - 40 <= p[2] <= mn[5] + 40):
                continue
            if self.contents(m, p) != -1:
                return False
        return True


def to_u(x, y):
    return (x - spec.MAP_ORIGIN[0]) * spec.SCALE, (y - spec.MAP_ORIGIN[1]) * spec.SCALE


def settle(b, x, y, z, step=STEP):
    """Origin height after a move to (x, y) from height z, or None if blocked. step = how far up the move may
    go: 18 u = walking; 45 u = a jump (v1.11 window routes; crude: any rise up to the jump height passes)."""
    zz = None
    for k in range(step, -1, -1):
        if b.empty((x, y, z + k)):
            zz = z + k
            break
    if zz is None:
        return None
    n = 0
    while b.empty((x, y, zz - 1)) and n < 400:
        zz -= 1
        n += 1
    return zz


def walk(b, pts, feet, step=STEP):
    ux, uy = to_u(*pts[0])
    z = settle(b, ux, uy, feet + HALF + 4)
    if z is None:
        return False, "start point is in solid", None
    z0 = z
    zmin = zmax = z
    for (a, c) in zip(pts, pts[1:]):
        ax, ay = to_u(*a)
        cx, cy = to_u(*c)
        n = max(1, int(math.hypot(cx - ax, cy - ay) / 2))
        for i in range(1, n + 1):
            x, y = ax + (cx - ax) * i / n, ay + (cy - ay) * i / n
            nz = settle(b, x, y, z, step)
            if nz is None:
                return False, "blocked at (%.2f, %.2f) m, feet z %d u" % (x / 48 + spec.MAP_ORIGIN[0],
                                                                          y / 48 + spec.MAP_ORIGIN[1], z - HALF), None
            z = nz
            zmin, zmax = min(zmin, z), max(zmax, z)
    return True, "", (z0 - HALF, z - HALF, zmin - HALF, zmax - HALF)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bsp", default=os.path.join(ROOT, "build", "de_teder.bsp"))
    a = ap.parse_args()
    b = Bsp(a.bsp)
    bad = 0
    for name, feet, pts, *opt in ROUTES:
        o = opt[0] if opt else {}
        b.broken = o.get("broken", False)
        st = o.get("step", STEP)
        for tag, p, f in (("->", pts, feet), ("<-", pts[::-1], None)):
            if f is None:
                ok0, _why, r0 = walk(b, pts, feet, st)
                f = r0[1] if ok0 else feet
            ok, why, r = walk(b, p, f, st)
            bad += not ok
            print("%-4s %s %s%s" % ("OK" if ok else "FAIL", tag, name,
                                    ("  [feet z %d -> %d u, range %d..%d]" % r) if ok else "  : " + why))
    for name, feet, pts, o in BLOCKED:
        b.broken = o.get("broken", False)
        ok, why, _r = walk(b, pts, feet, o.get("step", STEP))
        bad += ok
        print("%-4s xx %s%s" % ("FAIL" if ok else "OK", name, "  : NOT blocked" if ok else "  [blocked as expected: %s]" % why))
    b.broken = False
    print("walk check: %d routes x 2 directions + %d must-be-blocked, %d failed (%d solid brush models + world, hull 1)" % (
        len(ROUTES), len(BLOCKED), bad, len(b.solid) - 1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
