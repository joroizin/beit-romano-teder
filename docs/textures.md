# Textures

341 textures, all from the authors' own photos and videos or drawn by code. The source of each one:
[texture_sources.md](texture_sources.md). Artwork shown in them: [LICENSE-ASSETS.md](../LICENSE-ASSETS.md).

| Folder or file | Contents | Used by |
|---|---|---|
| `textures/hires/` | Full-colour PNG, up to 2048 px | Open version |
| `textures/src/` | Game-size PNG, up to 512 px | Source of the game file |
| `textures/teder.wad` | The same in the game's 256-colour format | Game map |
| `textures/lightmap/` | Baked light of the open version | Open version |
| `textures/graf/` | Graffiti panels, straightened from photos | Recipes |
| `textures/textures.json` | The recipe of every texture | `make_textures.py` |
| `textures/texinfo.json` | Pixel size and real-world size | Both versions |

Names start with `br_`. Names starting with `{` are cut-outs, such as plants and railings.

## Replace a texture

```bash
.venv/bin/python tools/textures/replace_texture.py br_posters2 my_poster.png
```

This updates the game-size file, the high-resolution file and that one entry of `teder.wad`. Use an image with the same
proportions as the old one. Then rebuild the version you need:

```bash
tools/export/export.sh --lightmaps textures/lightmap    # open version
./build.sh --final                                      # game map
```

Put names with `{` in single quotes: `'{br_ivy'`. Those images need a transparent background.

## Recipes

`make_textures.py` rebuilds textures from the recipes. The original photos are **not published**, because they show
passers-by and number plates. So only textures drawn by code can be rebuilt from this repository:

```bash
.venv/bin/python tools/textures/make_textures.py --only br_beam,br_sage --preview-dir build/preview
```

For the photo-based ones, edit the finished PNG and use `replace_texture.py`. The scripts use macOS system fonts for
textures with lettering.

`.venv/bin/python tools/textures/provenance.py --check` fails if a recipe uses an image that is not the authors' own.
