# Beit Romano / Teder, Tel Aviv: an open 3D model

A walkable model of Beit Romano (בית רומנו), the 1947 building at Derech Yafo 9 that is home to the Teder (התדר): the
courtyard, the first-floor gallery, the stairs and their graffiti, the passages, and the street and park around it.

**[Walk through it in your browser](https://beit-romano-teder.pages.dev/)**

![The courtyard](docs/images/courtyard.jpg)

## Two versions

| | Open version | Counter-Strike 1.6 version |
|---|---|---|
| For | Your own game, film or visualisation, in any engine | Playing on the real map |
| File | `beit_romano_teder.glb` (glTF 2.0, 51 MB) | `de_teder.bsp` |
| Size | Real size, in metres | Enlarged for the game, with wider stairs |
| Contains | Visual model, collision model, lights, baked light, named places | Bomb sites, spawns, buy zones, signs |
| Read | **[docs/export.md](docs/export.md)** | **[docs/cs-map.md](docs/cs-map.md)** |

Download both from the **Releases** page. You only need this repository to change or rebuild them.

There is also a lighter open version for phones, `beit_romano_teder_mobile.glb` (36 MB).

## Quick start

**Use the model:** import `beit_romano_teder.glb` into Blender, Godot, Unity, Unreal or three.js. The default scene is
the building; the scene named `collision` holds the collision meshes.

**Play the map:** copy `de_teder.bsp` into `Half-Life/cstrike/maps/`, start Counter-Strike 1.6 and type `map de_teder`
in the console.

**Run the viewer on your computer:** put the `.glb` in `build/export/`, then run `tools/export/viewer/serve.sh`.

## Change it

Both versions come from one Python generator. All dimensions are in one file, [src/spec.py](src/spec.py), in metres,
each marked with where it came from.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# open version -> build/export/beit_romano_teder.glb
tools/export/export.sh --lightmaps textures/lightmap

# game map -> build/de_teder.bsp   (the first line downloads and builds the compiler, once)
tools/build_sdhlt.sh
./build.sh --final
```

Developed and tested on macOS with Apple Silicon. The open version needs only Python (and Node for the optional file
check), so it should run elsewhere; Windows and Linux are untested.

| Folder | What |
|---|---|
| `src/` | The generator: dimensions, building, furniture, lights |
| `maps/` | The generated game map source (`de_teder.map`), opens in TrenchBroom |
| `textures/` | 341 textures: game size (`src/`), high resolution (`hires/`), baked light (`lightmap/`) |
| `tools/export/` | The glTF exporter and the browser viewer |
| `docs/` | [Open version](docs/export.md), [game map](docs/cs-map.md), [building and measurements](docs/building.md), [textures](docs/textures.md) |

## Licence

Code: [MIT](LICENSE). Model, map and textures: [CC BY 4.0](LICENSE-CC-BY-4.0.txt). Two exceptions, explained in
[LICENSE-ASSETS.md](LICENSE-ASSETS.md):

- **Posters, graffiti, record sleeves, shop names and logos belong to their owners.** Our licence does not cover them.
- **The compiled `de_teder.bsp` must stay free of charge,** because of the compiler's terms.

By Jonathan Roizin and Rom Ashkenazi. Sources and thanks: [CREDITS.md](CREDITS.md). Unofficial; not affiliated with Valve.
