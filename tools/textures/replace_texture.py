#!/usr/bin/env python3
"""Replace one texture everywhere with your own image.

    python3 tools/textures/replace_texture.py br_posters2 my_poster.png

Writes textures/src/<name>.png (game size), textures/hires/<name>.png (glTF size) and swaps that one entry in
textures/teder.wad; every other entry stays byte-identical. The image is stretched to the texture's size, so give it
the same proportions (the sizes are printed, the real-world size is in textures/texinfo.json). Names that start with
'{' are cut-out textures: their image needs an alpha channel (quote the name: '{br_ivy').
Then rebuild: ./build.sh --final and/or tools/export/export.sh --lightmaps textures/lightmap
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_textures as mt  # noqa: E402
import wad3  # noqa: E402

HIRES = os.path.join(mt.TEX_DIR, "hires")


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    name, image = sys.argv[1:]
    wad = wad3.read_wad(mt.WAD_PATH)
    old = next((t for t in wad if t["name"] == name), None)
    if old is None:
        sys.exit("no texture %r in textures/teder.wad (see docs/texture_sources.md for the names)" % name)
    alpha = name.startswith("{")
    im = Image.open(image)
    if alpha and "A" not in im.getbands():
        sys.exit("%s is a cut-out texture: the image needs an alpha channel" % name)
    im = im.convert("RGBA" if alpha else "RGB")

    size = (old["width"], old["height"])
    small = im.resize(size, Image.LANCZOS)
    small.save(os.path.join(mt.SRC_DIR, name + ".png"))
    hi = os.path.join(HIRES, name + ".png")
    if os.path.exists(hi):
        with Image.open(hi) as h:
            hsize = h.size
        im.resize(hsize, Image.LANCZOS).save(hi)
        print("textures/hires/%s.png  %dx%d" % ((name,) + hsize))

    fin = np.asarray(small.convert("RGBA"), dtype=np.float32) / 255.0
    mips, pal, _ = mt.quantize(name, fin)
    lumps = [(t["name"], wad3.miptex_lump(name, *size, mips, pal) if t is old else
              wad3.miptex_lump(t["name"], t["width"], t["height"], t["mips"], t["palette"])) for t in wad]
    wad3.write_wad(mt.WAD_PATH, lumps)
    mt.check_wad(mt.WAD_PATH)
    print("textures/src/%s.png  %dx%d, textures/teder.wad updated" % ((name,) + size))


if __name__ == "__main__":
    main()
