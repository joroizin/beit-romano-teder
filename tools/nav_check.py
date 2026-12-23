#!/usr/bin/env python3
"""Read a CS 1.6 bot navigation mesh (.nav v5, written by ReGameDLL's own walk analysis in the engine) and
check that the bots' walkable graph connects the stairs, doors and bomb sites in BOTH directions (v1.7 rework,
v1.9-v1.10 dressing, v1.11: all four stairs + both spawns <-> both sites + the two ways into site A).

  python3 tools/nav_check.py path/to/cstrike/maps/de_teder.nav

For each test the search is confined to a box (metres) so the path has to use the stair / door in question.
"""
import collections
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import spec  # noqa: E402


def load(path):
    d = open(path, "rb").read()
    o = 0

    def rd(fmt):
        nonlocal o
        v = struct.unpack_from("<" + fmt, d, o)
        o += struct.calcsize("<" + fmt)
        return v
    magic, ver = rd("II")
    assert magic == 0xFEEDFACE and ver == 5, (hex(magic), ver)
    rd("I")
    (np,) = rd("H")
    for _ in range(np):
        (ln,) = rd("H")
        o += ln
    (na,) = rd("I")
    areas = {}
    for _ in range(na):
        aid, _flags = rd("IB")
        ext = rd("6f")
        rd("2f")
        conn = []
        for _dir in range(4):
            (c,) = rd("I")
            conn += list(rd("%dI" % c)) if c else []
        (hs,) = rd("B")
        o += hs * 17
        (ap,) = rd("B")
        o += ap * 14
        (en,) = rd("I")
        for _e in range(en):
            rd("IBIB")
            (sc,) = rd("B")
            o += sc * 5
        rd("H")
        areas[aid] = (ext, conn)
    assert o == len(d), (o, len(d))
    return areas


def m(v, axis):
    return v / spec.SCALE + spec.MAP_ORIGIN[axis]


def main():
    areas = load(sys.argv[1])
    info = {}
    for aid, (e, conn) in areas.items():
        info[aid] = ((m((e[0] + e[3]) / 2, 0), m((e[1] + e[4]) / 2, 1), (e[2] + e[5]) / 2), conn)

    def near(x, y, z, r=1.6, dz=40):
        best = None
        for aid, ((cx, cy, cz), _c) in info.items():
            dd = (cx - x) ** 2 + (cy - y) ** 2
            if abs(cz - z) <= dz and dd <= r * r and (best is None or dd < best[0]):
                best = (dd, aid)
        if best is None:
            # v1.10: no area CENTRE within r (a big merged area, e.g. the whole terrace): take the smallest area
            # that contains the point
            for aid, (e, _c) in areas.items():
                x0, y0, x1, y1 = m(e[0], 0), m(e[1], 1), m(e[3], 0), m(e[4], 1)
                if x0 - 0.3 <= x <= x1 + 0.3 and y0 - 0.3 <= y <= y1 + 0.3 and abs((e[2] + e[5]) / 2 - z) <= dz:
                    ar = (x1 - x0) * (y1 - y0)
                    if best is None or ar < best[0]:
                        best = (ar, aid)
        return best[1] if best else None

    def reach(a, b, box):
        seen, q = {a}, collections.deque([a])
        while q:
            cur = q.popleft()
            if cur == b:
                return True
            for n in info[cur][1]:
                if n in info and n not in seen:
                    (cx, cy, _cz) = info[n][0]
                    if box[0] <= cx <= box[2] and box[1] <= cy <= box[3]:
                        seen.add(n)
                        q.append(n)
        return False

    ALL = (-1e9, -1e9, 1e9, 1e9)
    tests = [
        ("Romano stair: W arcade (mouth) <-> terrace at the stair top", (17.3, 50.5, 8), (14.0, 52.0, 200), (9.0, 47.5, 19.0, 56.2)),
        ("Romano stair top <-> inside Romano (door A)", (14.0, 52.0, 200), (13.9, 58.0, 200), (4.5, 50.0, 20.5, 63.0)),
        ("north strip <-> west corridor (mural end)", (17.3, 54.5, 8), (7.5, 54.5, 0), (4.5, 52.5, 19.0, 56.2)),
        ("west corridor <-> service yard (middle)", (7.5, 54.5, 0), (6.1, 48.0, 0), (4.5, 42.0, 9.5, 56.2)),
        ("NE stair: E arcade <-> E gallery at the 1F door", (29.0, 46.4, 8), (29.0, 48.9, 200), (27.0, 44.5, 38.5, 50.6)),
        # v1.9 (entrance / park / courtyard pass)
        ("Jaffa Rd <-> courtyard through the gate (between the open leaves)", (22.7, -2.0, 0), (22.7, 14.0, 0),
         (19.0, -4.0, 26.3, 19.5)),      # v1.10: box to Y 19.5 (the courtyard-end area's centre can lie at Y ~15.8)
        ("park <-> north strip through the north passage (under the canopy)", (25.0, 68.5, 0), (25.0, 53.5, 8),
         (22.0, 52.0, 28.5, 70.5)),
        ("north end <-> courtyard at the Teder bar (old site A), past the bleacher and the round bench", (26.0, 49.0, 0), (25.2, 43.2, 0),
         (18.5, 42.0, 27.6, 52.0)),
        # v1.10 (first floor + interiors pass)
        ("Romano: door B <-> west end of the room (bomb ring)", (17.7, 58.0, 200), (9.0, 58.0, 200), (4.5, 55.5, 20.5, 63.0)),
        ("Romano: door A <-> door B inside the room", (13.9, 58.0, 200), (17.7, 58.0, 200), (12.0, 55.5, 20.5, 63.0)),
        ("terrace: stair top <-> east end past the cabinet", (14.0, 52.5, 200), (32.0, 53.5, 200), (12.0, 50.0, 36.5, 56.2)),
        ("W arcade along the thicker columns", (17.2, 46.0, 8), (17.2, 16.0, 8), (15.5, 11.5, 19.0, 50.0)),
    ]
    # v1.11: all four stairs, both ways (the Romano and NE stairs are the first and fifth tests above). The SE
    # stair was a KNOWN gap until v1.10: the nav analysis never linked the top of its upper flight to the landing
    # (cause + fix: spec.STAIR_CORES "SE stair" top_block_u, docs/cs-map.md).
    tests += [
        ("SW stair: gate passage <-> upper landing on 1F", (19.6, 8.1, 0), (17.6, 10.6, 200), (11.0, 6.5, 20.5, 12.2)),
        ("SE stair: gate passage <-> upper landing on 1F", (25.6, 8.1, 0), (26.4, 10.8, 200), (23.0, 6.5, 34.5, 12.2)),
        ("SE stair: gate passage <-> E gallery through the stair's 1F north door", (25.6, 8.1, 0), (28.9, 16.0, 200),
         (23.0, 6.5, 34.5, 18.0)),
        ("SW stair: gate passage <-> W gallery through the stair's 1F north door", (19.6, 8.1, 0), (17.4, 16.0, 200),
         (11.0, 6.5, 20.5, 18.0)),
        # v1.11: bomb site A = Nuweiba. Whole-map searches from both spawns, then the two ways into the room
        ("T spawn <-> site A (ring inside Nuweiba)", (50.0, -10.5, -8), (38.8, 57.3, 0), ALL),
        ("CT spawn <-> site A (ring inside Nuweiba)", (13.0, 78.0, 0), (38.8, 57.3, 0), ALL),
        ("T spawn <-> site B (ring inside Romano)", (50.0, -10.5, -8), (9.0, 58.0, 200), ALL),
        ("CT spawn <-> site B (ring inside Romano)", (13.0, 78.0, 0), (9.0, 58.0, 200), ALL),
        ("site A: Nuweiba passage <-> inside, through the DOOR only", (41.2, 52.0, 0), (40.9, 55.6, 0),
         (40.3, 50.0, 42.2, 60.4)),
        ("site A: Nuweiba passage <-> inside, through the WINDOW only (breakable glass)", (38.0, 52.0, 0),
         (38.9, 57.0, 0), (36.0, 50.0, 40.3, 58.6)),
        ("site A <-> site B without leaving the building (NE stair or Romano stair)", (38.8, 57.3, 0), (9.0, 58.0, 200),
         (4.5, 42.0, 42.4, 63.0)),
    ]
    bad = 0
    print("%d nav areas" % len(info))
    for name, pa, pb, box in tests:
        a, b = near(*pa), near(*pb)
        if a is None or b is None:
            print("NO AREA  %s (start %s, end %s)" % (name, a, b))
            bad += 1
            continue
        f, r = reach(a, b, box), reach(b, a, box)
        bad += not (f and r)
        print("%-8s %s  [up/there %s, down/back %s]" % ("OK" if f and r else "FAIL", name, f, r))
    N = spec.NW
    for i, (ya, yb) in enumerate(N["wc_y"]):
        inside = [aid for aid, ((cx, cy, cz), _c) in info.items()
                  if N["wc_x"][0] <= cx <= N["wc_x"][1] and ya <= cy <= yb and cz < 60]
        print("toilet %d: %d nav areas inside the cubicle" % (i + 1, len(inside)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
