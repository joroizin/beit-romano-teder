"""Dev-texture WAD3 writer (stdlib only). Generates textures/teder_dev.wad.

Each texture: flat colour + grid lines (minor 16 px, major 64 px) + a pixel-font label, so floors,
walls and storeys are distinguishable in-game. Tool textures (SKY, CLIP, NULL, ...) are included
so the BSP has no external WAD dependency (compiled with -wadinclude teder_dev).
"""
import struct

# name: (size, rgb, style, world_scale, label)
TEXTURES = {
    "DEV_FLOOR0":   (128, (178, 128, 96), "grid", 1, "FLOOR G"),
    "DEV_FLOOR1":   (128, (104, 136, 182), "grid", 1, "FLOOR 1"),
    "DEV_CASPHALT": (128, (84, 84, 88), "cracks", 2, "ASPHALT"),
    "DEV_TILE0":    (128, (196, 150, 112), "checker", 1, "TILE G"),
    "DEV_TILE1":    (128, (150, 170, 196), "checker", 1, "TILE 1"),
    "DEV_SHUTTER":  (128, (150, 156, 160), "shutter", 1, "SHUTTER"),
    "DEV_PLANTER":  (64, (70, 120, 60), "crate", 1, "PLANT"),
    "DEV_GATE":     (64, (120, 30, 40), "grid", 1, "GATE"),
    "DEV_STAIR":    (64, (232, 146, 40), "stripes", 1, "STAIR"),
    "DEV_ROOF":     (128, (92, 92, 98), "grid", 2, "ROOF"),
    "DEV_CEIL":     (128, (204, 204, 194), "grid", 1, "CEIL"),
    "DEV_WALL0":    (128, (216, 196, 160), "grid", 1, "WALL G"),
    "DEV_WALL1":    (128, (168, 196, 222), "grid", 1, "WALL 1"),
    "DEV_SHOP":     (128, (70, 150, 150), "shop", 1, "SHOP"),
    "DEV_FACADE0":  (128, (206, 182, 140), "grid", 1, "FACADE G"),
    "DEV_FACADE1":  (128, (176, 192, 206), "grid", 1, "FACADE 1"),
    "DEV_FACADE2":  (128, (184, 206, 170), "grid", 1, "FACADE 2"),
    "DEV_FACADE3":  (128, (214, 180, 180), "grid", 1, "FACADE 3"),
    "DEV_FACADE4":  (128, (190, 176, 214), "grid", 1, "FACADE 4"),
    "DEV_WINDOW":   (64, (40, 62, 96), "window", 1, ""),
    "DEV_COLUMN":   (64, (238, 232, 216), "grid", 1, "COL"),
    "DEV_COLBASE":  (64, (46, 48, 70), "grid", 1, "BASE"),
    "DEV_COLUMN1":  (64, (154, 148, 151), "grid", 1, "COL 1"),
    "DEV_RAIL":     (64, (200, 44, 44), "hazard", 1, ""),
    "DEV_BEAM":     (64, (64, 64, 64), "grid", 1, "BEAM"),
    "DEV_PROP":     (64, (150, 110, 70), "crate", 1, "PROP"),
    "DEV_BAR":      (64, (124, 70, 40), "crate", 1, "BAR"),
    "DEV_ASPHALT":  (128, (62, 62, 66), "grid", 2, "ROAD"),
    "DEV_SIDEWALK": (128, (172, 172, 166), "grid", 1, "WALK"),
    "DEV_GRASS":    (128, (82, 140, 62), "grid", 2, "GRASS"),
    "DEV_PATH":     (128, (124, 112, 100), "grid", 2, "PATH"),
    "DEV_BACKDROP": (128, (130, 110, 152), "grid", 2, "BACKDROP"),
    "DEV_NEIGHBOR": (128, (164, 152, 140), "window", 2, ""),
    "DEV_TRUNK":    (64, (104, 72, 40), "grid", 1, ""),
    "DEV_LEAVES":   (64, (52, 112, 42), "grid", 1, ""),
    # tool textures (recognised by name in SDHLT)
    "SKY":          (64, (120, 170, 232), "flat", 1, "SKY"),
    "CLIP":         (64, (200, 120, 40), "flat", 1, "CLIP"),
    "NULL":         (64, (120, 0, 120), "flat", 1, "NULL"),
    "SKIP":         (64, (120, 0, 120), "flat", 1, "SKIP"),
    "HINT":         (64, (120, 0, 120), "flat", 1, "HINT"),
    "ORIGIN":       (64, (255, 140, 0), "flat", 1, "ORIGIN"),
    "AAATRIGGER":   (64, (200, 80, 200), "flat", 1, "TRIGGER"),
}

GLYPHS = {  # 5x7 pixel font, rows top->bottom
    'A': ".###. #...# #...# ##### #...# #...# #...#",
    'B': "####. #...# #...# ####. #...# #...# ####.",
    'C': ".###. #...# #.... #.... #.... #...# .###.",
    'D': "####. #...# #...# #...# #...# #...# ####.",
    'E': "##### #.... #.... ####. #.... #.... #####",
    'F': "##### #.... #.... ####. #.... #.... #....",
    'G': ".###. #...# #.... #.### #...# #...# .####",
    'H': "#...# #...# #...# ##### #...# #...# #...#",
    'I': ".###. ..#.. ..#.. ..#.. ..#.. ..#.. .###.",
    'J': "..### ...#. ...#. ...#. #..#. #..#. .##..",
    'K': "#...# #..#. #.#.. ##... #.#.. #..#. #...#",
    'L': "#.... #.... #.... #.... #.... #.... #####",
    'M': "#...# ##.## #.#.# #.#.# #...# #...# #...#",
    'N': "#...# ##..# #.#.# #..## #...# #...# #...#",
    'O': ".###. #...# #...# #...# #...# #...# .###.",
    'P': "####. #...# #...# ####. #.... #.... #....",
    'Q': ".###. #...# #...# #...# #.#.# #..#. .##.#",
    'R': "####. #...# #...# ####. #.#.. #..#. #...#",
    'S': ".#### #.... #.... .###. ....# ....# ####.",
    'T': "##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..",
    'U': "#...# #...# #...# #...# #...# #...# .###.",
    'V': "#...# #...# #...# #...# #...# .#.#. ..#..",
    'W': "#...# #...# #...# #.#.# #.#.# #.#.# .#.#.",
    'X': "#...# #...# .#.#. ..#.. .#.#. #...# #...#",
    'Y': "#...# #...# .#.#. ..#.. ..#.. ..#.. ..#..",
    'Z': "##### ....# ...#. ..#.. .#... #.... #####",
    '0': ".###. #...# #..## #.#.# ##..# #...# .###.",
    '1': "..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.",
    '2': ".###. #...# ....# ...#. ..#.. .#... #####",
    '3': "####. ....# ....# .###. ....# ....# ####.",
    '4': "...#. ..##. .#.#. #..#. ##### ...#. ...#.",
    '5': "##### #.... ####. ....# ....# #...# .###.",
    '6': ".###. #.... #.... ####. #...# #...# .###.",
    '7': "##### ....# ...#. ..#.. .#... .#... .#...",
    '8': ".###. #...# #...# .###. #...# #...# .###.",
    '9': ".###. #...# #...# .#### ....# ....# .###.",
    ' ': "..... ..... ..... ..... ..... ..... .....",
    '_': "..... ..... ..... ..... ..... ..... #####",
    '-': "..... ..... ..... ##### ..... ..... .....",
}


def _shade(rgb, f):
    return tuple(max(0, min(255, int(c * f))) for c in rgb)


def _texture_pixels(size, rgb, style, label):
    """Return (palette list of rgb, pixel indices list)."""
    lum = 0.3 * rgb[0] + 0.59 * rgb[1] + 0.11 * rgb[2]
    text = (20, 20, 20) if lum > 140 else (245, 245, 245)
    pal = [rgb, _shade(rgb, 0.86), _shade(rgb, 0.66), text, _shade(rgb, 1.15), (230, 230, 230), (30, 30, 30)]
    px = [0] * (size * size)
    for y in range(size):
        for x in range(size):
            i = 0
            if style == "grid" or style == "flat":
                if style == "grid":
                    if x % 64 == 0 or y % 64 == 0:
                        i = 2
                    elif x % 16 == 0 or y % 16 == 0:
                        i = 1
                elif x in (0, size - 1) or y in (0, size - 1):
                    i = 2
            elif style == "stripes":
                i = 2 if (y % 16) < 2 else (1 if ((x + y) // 8) % 2 else 0)
            elif style == "hazard":
                i = 5 if ((x + y) // 8) % 2 else 0
            elif style == "window":
                i = 6 if (x % 32 < 3 or y % 32 < 3) else (4 if (x % 32 > 20 and y % 32 < 12) else 0)
            elif style == "shop":
                i = 6 if (x % 32 < 3 or y < 3 or (y > 96 and y < 100)) else (4 if y > 100 else 0)
            elif style == "checker":
                i = 1 if ((x // 32) + (y // 32)) % 2 else 0
                if x % 32 == 0 or y % 32 == 0:
                    i = 2
            elif style == "shutter":
                i = 2 if y % 8 < 2 else (4 if y % 8 == 2 else 0)
                if y > 120:
                    i = 6
            elif style == "cracks":
                i = 1 if ((x * 7 + y * 13) % 29 == 0) else 0
                if (x + 2 * y) % 97 in (0, 1) or (3 * x - y) % 131 == 0:
                    i = 2
            elif style == "crate":
                i = 2 if (x % 32 in (0, 1) or y % 32 in (0, 1) or (x % 32) == (y % 32)) else 0
            px[y * size + x] = i
    if label:
        s = 2 if size >= 128 else 1
        x0, y0 = 4 * s, 4 * s
        for ci, ch in enumerate(label.upper()):
            g = GLYPHS.get(ch, GLYPHS[" "]).replace(" ", "")
            for gy in range(7):
                for gx in range(5):
                    if g[gy * 5 + gx] == "#":
                        for sy in range(s):
                            for sx in range(s):
                                X = x0 + ci * 6 * s + gx * s + sx
                                Y = y0 + gy * s + sy
                                if X < size and Y < size:
                                    px[Y * size + X] = 3
    return pal, px


def _nearest(pal, c):
    best, bi = 1e18, 0
    for i, p in enumerate(pal):
        d = (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2
        if d < best:
            best, bi = d, i
    return bi


def _miptex(name, size, pal, px):
    mips = [bytes(px)]
    for lvl in (1, 2, 3):
        s = 1 << lvl
        w = size // s
        cache, out = {}, bytearray()
        for y in range(w):
            for x in range(w):
                acc = [0, 0, 0]
                for yy in range(s):
                    row = (y * s + yy) * size + x * s
                    for xx in range(s):
                        c = pal[px[row + xx]]
                        acc[0] += c[0]; acc[1] += c[1]; acc[2] += c[2]
                n = s * s
                key = (acc[0] // n, acc[1] // n, acc[2] // n)
                if key not in cache:
                    cache[key] = _nearest(pal, key)
                out.append(cache[key])
        mips.append(bytes(out))
    offs, o = [], 40
    for m in mips:
        offs.append(o)
        o += len(m)
    palb = b"".join(bytes(c) for c in pal) + b"\0" * (768 - 3 * len(pal))
    head = struct.pack("<16sII4I", name.encode()[:15], size, size, *offs)
    return head + b"".join(mips) + struct.pack("<H", 256) + palb + b"\0\0"


def write_wad(path):
    lumps = []
    for name, (size, rgb, style, _scale, label) in TEXTURES.items():
        pal, px = _texture_pixels(size, rgb, style, label)
        name = name.lower() if name == "SKY" else name   # engine draws skybox only for lowercase "sky*"
        lumps.append((name, _miptex(name, size, pal, px)))
    data, dirs, off = b"", b"", 12
    for name, body in lumps:
        dirs += struct.pack("<iiibbbb16s", off, len(body), len(body), 0x43, 0, 0, 0, name.encode()[:15])
        data += body
        off += len(body)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sii", b"WAD3", len(lumps), off) + data + dirs)
    return list(TEXTURES)


def scales():
    return {n: t[3] for n, t in TEXTURES.items()}
