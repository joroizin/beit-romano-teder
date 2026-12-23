#!/usr/bin/env python3
"""Run SDHLT (CSG -> BSP -> VIS -> RAD) on maps/de_teder.map -> build/de_teder.bsp, then check
leaks, warnings and engine limits. Writes build/logs/*.log and build/stats.json.

Usage: python3 src/compile.py [--final | --visfull]   (--visfull: fast RAD, full VIS for r_speeds checks)
Exit code 1 on: tool failure, leak, any lump over its limit, engine limits exceeded.
"""
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import spec  # noqa: E402

BIN = os.path.join(ROOT, "tools", "sdhlt", "bin")
BUILD = os.path.join(ROOT, "build")
LOGS = os.path.join(BUILD, "logs")
NAME = spec.MAP_NAME
THREADS = str(os.cpu_count() or 8)

FAST = [
    ("sdHLCSG", ["-cliptype", "precise", "-wadinclude", "teder.wad", "-wadinclude", "teder_dev"]),
    ("sdHLBSP", ["-nohull2", "-maxnodesize", "4096"]),
    ("sdHLVIS", ["-fast"]),
    ("sdHLRAD", ["-fast", "-bounce", "2"]),
]
FINAL = [
    ("sdHLCSG", ["-cliptype", "precise", "-wadinclude", "teder.wad", "-wadinclude", "teder_dev"]),
    ("sdHLBSP", ["-nohull2", "-maxnodesize", "4096"]),
    ("sdHLVIS", ["-full"]),
    ("sdHLRAD", ["-extra", "-bounce", "8", "-smooth", "50", "-chop", "64", "-texchop", "32"]),
]
# Engine (not compiler) limits, GoldSrc
ENGINE = {"worldfaces": 32768, "worldleaves": 8192, "clipnodes": 32767, "edicts": 900, "textures": 512}
CHART_RE = re.compile(r"^\s*\*?\s*(\w+)\s+(?:(\d+)/(\d+)|\[variable\])\s+(\d+)/(\d+)\s+\(\s*([\d.]+)%\)")


def run(final):
    os.makedirs(LOGS, exist_ok=True)
    src = os.path.join(ROOT, "maps", NAME + ".map")
    dst = os.path.join(BUILD, NAME + ".map")
    shutil.copyfile(src, dst)
    rad = os.path.join(ROOT, "maps", NAME + ".rad")
    if os.path.exists(rad):
        shutil.copyfile(rad, os.path.join(BUILD, NAME + ".rad"))
    for ext in (".err", ".pts", ".lin", ".bsp", ".prt", "_portal.pts", ".log"):
        p = os.path.join(BUILD, NAME + ext)
        if os.path.exists(p):
            os.remove(p)
    stages = FINAL if final else FAST
    if not final and "--visfull" in sys.argv:      # fast RAD but real PVS (r_speeds measurements)
        stages = [(t, ["-full"] if t == "sdHLVIS" else a) for t, a in FAST]
    logs, times = {}, {}
    for tool, args in stages:
        cmd = [os.path.join(BIN, tool)] + args + ["-threads", THREADS, "-chart", NAME]
        t0 = time.time()
        p = subprocess.run(cmd, cwd=BUILD, capture_output=True, text=True, errors="replace")
        times[tool] = round(time.time() - t0, 2)
        out = p.stdout + p.stderr
        logs[tool] = out
        with open(os.path.join(LOGS, tool + ".log"), "w") as f:
            f.write("$ " + " ".join(cmd) + "\n" + out)
        print("  %-8s %6.2fs  exit %d" % (tool, times[tool], p.returncode))
        if p.returncode != 0 or os.path.exists(os.path.join(BUILD, NAME + ".err")):
            tail = "\n".join(out.strip().splitlines()[-25:])
            return False, logs, times, "%s failed (exit %d):\n%s" % (tool, p.returncode, tail)
        if tool == "sdHLBSP" and (os.path.exists(os.path.join(BUILD, NAME + ".pts")) or "=== LEAK" in out):
            return False, logs, times, "LEAK detected (see build/%s.pts; load in TrenchBroom: File > Load Point File)" % NAME
    return True, logs, times, ""


def parse_chart(text):
    rows = {}
    for line in text.splitlines():
        m = CHART_RE.match(line)
        if m:
            if m.group(2) is not None:
                rows[m.group(1)] = dict(count=int(m.group(2)), max=int(m.group(3)), pct=float(m.group(6)))
            else:   # [variable] lumps: bytes
                rows[m.group(1)] = dict(count=int(m.group(4)), max=int(m.group(5)), pct=float(m.group(6)))
    return rows


def bsp_stats(path):
    """Read BSP v30 lumps for engine-side limits (world faces/leaves, textures, entities)."""
    data = open(path, "rb").read()
    ver = struct.unpack_from("<i", data, 0)[0]
    lumps = [struct.unpack_from("<ii", data, 4 + 8 * i) for i in range(15)]
    ent_off, ent_len = lumps[0]
    ents = data[ent_off:ent_off + ent_len].decode("latin-1")
    n_ents = ents.count("{")
    tex_off = lumps[2][0]
    n_tex = struct.unpack_from("<i", data, tex_off)[0]
    m_off, m_len = lumps[14]
    # dmodel_t: mins[3] maxs[3] origin[3] headnode[4] visleafs firstface numfaces = 64 bytes
    _vis_leafs, _first, n_world_faces = struct.unpack_from("<iii", data, m_off + 52)
    n_models = m_len // 64
    light_len = lumps[8][1]
    vis_len = lumps[4][1]
    return dict(version=ver, entities=n_ents, textures=n_tex, worldfaces=n_world_faces,
                worldleaves=_vis_leafs, models=n_models, lightdata=light_len, visdata=vis_len,
                bsp_bytes=len(data))


def warnings_of(logs):
    out = []
    for tool, text in logs.items():
        for line in text.splitlines():
            l = line.strip()
            if re.match(r"(?i)^(warning|error)", l) or "Ambiguous leafnode" in l or "perpendicular" in l:
                out.append("%s: %s" % (tool, l))
    return out


def main():
    final = "--final" in sys.argv
    print("SDHLT %s compile of %s" % ("FINAL" if final else "fast", NAME))
    ok, logs, times, why = run(final)
    stats = dict(mode="final" if final else "fast", times=times, ok=ok)
    if not ok:
        print("FAILED: " + why)
        json.dump(stats, open(os.path.join(BUILD, "stats.json"), "w"), indent=1)
        return 1
    chart = parse_chart(logs.get("sdHLRAD", "")) or parse_chart(logs.get("sdHLVIS", "")) or parse_chart(logs.get("sdHLBSP", ""))
    bsp = bsp_stats(os.path.join(BUILD, NAME + ".bsp"))
    stats.update(chart=chart, bsp=bsp)
    problems, notes = [], []
    print("\n  lump            count /    max   fullness")
    for k, r in chart.items():
        flag = ""
        if r["pct"] > 100:
            problems.append("lump %s over limit (%.1f%%)" % (k, r["pct"]))
            flag = "  <-- OVER"
        elif r["pct"] > 80:
            notes.append("lump %s at %.1f%%" % (k, r["pct"]))
            flag = "  <-- >80%"
        print("  %-12s %8d / %6d  %6.1f%%%s" % (k, r["count"], r["max"], r["pct"], flag))
    print("\n  engine limits:")
    for k, lim in ENGINE.items():
        v = bsp.get(k) if k in bsp else (chart.get(k, {}).get("count") if k in chart else None)
        if k == "edicts":
            v = bsp["entities"]
        if v is None:
            continue
        pct = 100.0 * v / lim
        flag = "  <-- OVER" if v > lim else ("  <-- >80%" if pct > 80 else "")
        if v > lim:
            problems.append("engine %s %d > %d" % (k, v, lim))
        print("  %-12s %8d / %6d  %6.1f%%%s" % (k, v, lim, pct, flag))
    print("  bsp v%d, %.1f KB, lightdata %.1f KB, visdata %.1f KB" % (bsp["version"], bsp["bsp_bytes"] / 1024, bsp["lightdata"] / 1024, bsp["visdata"] / 1024))
    warns = warnings_of(logs)
    stats["warnings"] = warns
    if warns:
        print("\n  compiler warnings (%d):" % len(warns))
        for w in warns[:30]:
            print("   " + w)
    stats["problems"], stats["notes"] = problems, notes
    json.dump(stats, open(os.path.join(BUILD, "stats.json"), "w"), indent=1)
    if problems:
        print("\nFAILED: " + "; ".join(problems))
        return 1
    print("\nOK: build/%s.bsp (leak-free)%s" % (NAME, ("; notes: " + "; ".join(notes)) if notes else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
