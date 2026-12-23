# The open version: `beit_romano_teder.glb`

One glTF 2.0 file with the building, the street, the park and the lane around it, at real size. It has no ties to any
game or engine.

| | |
|---|---|
| File | 51 MB (phone version with smaller textures: 36 MB) |
| Triangles | 61,342 visual, 48,266 collision |
| Materials | 308, with 309 images |
| Lights | 213 lamps and a sun, plus baked daylight |
| Check | Khronos glTF validator: 0 errors, 0 warnings |

![Gate passage](images/gate.jpg)
![South-west stair](images/stair.jpg)

## Use it

| Engine | How | Baked light |
|---|---|---|
| three.js | `GLTFLoader`; full example in `tools/export/viewer/viewer.js` | Tested |
| Blender | File → Import → glTF 2.0 | Rebuild by hand, see below |
| Babylon.js | Reads the file directly | Should load by itself; not tested |
| Godot 4, Unity (glTFast), Unreal | Import the file | Needs a small material, see below; not tested |

**Units and axes:** metres. Y is up, X is east along Jaffa Road, −Z is north into the building. The origin is the
south-west corner of the plot, with Y = 0 at courtyard level. "North" here is compass bearing 342°.

## What is inside

**Scene `visual`** (the default), under one root node:

| Node | Contents |
|---|---|
| `structure/…` | Walls, slabs, roofs and facades, by storey |
| `stairs/…` | The four stairs |
| `props/<area>` | Furniture and fixtures |
| `decals/<area>` | Signs, posters, graffiti panels, shutters |
| `railings/…`, `glass/…` | Railings and see-through windows |
| `plants/…`, `trees/…`, `string_lights/…`, `dressing/…` | Plants, trees, light strings, small objects |
| `surroundings/…` | Street, park, lane and simple neighbouring buildings |
| `lights/…` | Lamps and the sun |
| `markers/…` | Empty nodes that name places |

To remove something, delete its node. To change a surface, swap the image of its material: each texture has one material.

**Scene `collision`**: meshes without materials. Node names end in `-colonly`, which Godot recognises.

| Node | Use |
|---|---|
| `structure`, `props`, `railings`, `glass` | Solid things |
| `stair_ramps` | Smooth slopes over the stairs, for player controllers that stumble on steps |
| `boundary` | Invisible walls at the edge of the model |

Some importers load only the default scene. In that case, load the scene named `collision` separately.

**Markers** give names and positions in their `extras`. The same data is in `beit_romano_teder.markers.json`.

| Names | Meaning |
|---|---|
| `start_south_jaffa_rd`, `start_north_park` | Two starting areas, 20 points each |
| `area_nuweiba`, `area_romano` | Two suggested goals |
| `space_…` | Rooms, passages and galleries, as boxes |
| `entrance_…`, `stair_…` | Ways in and stairs |
| `floor_levels`, `site_reference` | Floor heights; address, true north, coordinates and sun |

## Light

You can light the model in two ways. Use one, not both.

**1. Lamps.** 213 point lights and one sun (`KHR_lights_punctual`). Brightness is relative: sun 4, a room lamp about
12.5. For physically based units multiply everything by about 25,000. That many lamps is too much for most real-time
engines, so keep a few per room or bake them.

**2. Baked daylight.** A 4096 × 4096 lightmap on the second UV set holds sun, sky, lamps and reflected light.

- Formula: `colour = base colour × sRGB_to_linear(lightmap) × 2.5`
- Each material points to it twice: in the `MSFT_lightmap` extension and in `extras.lightmap`.

three.js:

```js
const jobs = [];
gltf.scene.traverse((o) => {
  const lm = o.isMesh && o.material.userData.lightmap;
  if (!lm) return;
  jobs.push(gltf.parser.getDependency('texture', lm.texture).then((t) => {
    t.colorSpace = THREE.SRGBColorSpace;
    t.channel = lm.texCoord;                              // second UV set
    o.material.lightMap = t;
    o.material.lightMapIntensity = lm.intensity * Math.PI;
    o.material.needsUpdate = true;
  }));
});
await Promise.all(jobs);                                  // then remove the lamps and the sun
```

Godot 4, as an unshaded shader (not tested):

```glsl
shader_type spatial;
render_mode unshaded;
uniform sampler2D albedo_tex : source_color;
uniform sampler2D lightmap : source_color;
void fragment() { ALBEDO = texture(albedo_tex, UV).rgb * texture(lightmap, UV2).rgb * 2.5; }
```

In Unity and Unreal the same multiplication works in an unlit material, or let the engine bake its own light on our
second UV set. The baked light is one time of day, and moving objects do not receive it.

## Build it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
tools/export/export.sh --lightmaps textures/lightmap      # -> build/export/beit_romano_teder.glb, about 15 s
```

| Option | Does |
|---|---|
| (none) | Export without baked light |
| `--lightmaps textures/lightmap` | Adds the supplied baked light. Stops if the geometry has changed |
| `--bake` | Bakes new light with Blender 5.2, about 7 min on an Apple M4. Needed after changing geometry |
| `--max-tex 512` | Limits the texture size, as in the phone version |
| `--profile cs` | Exports the enlarged game version instead of the real-size one |
| `--out FILE.glb` | Output file |

`--bake` was tested only on macOS with an Apple GPU. If Blender is somewhere else, set `BLENDER=/path/to/blender`.

Real dimensions are in `src/spec.py`; the block at its end holds the values that differ from the game map. What is exact
and what is estimated: [building.md](building.md).

## The viewer

`tools/export/viewer/` is the page at https://beit-romano-teder.pages.dev/. It is plain JavaScript with three.js included,
so there is nothing to install:

```bash
tools/export/viewer/serve.sh       # opens http://localhost:8780/tools/export/viewer/
```

It needs `beit_romano_teder.glb` and `beit_romano_teder.markers.json` in `build/export/`. Build them or take them from the
release.

| Key | Does |
|---|---|
| W A S D, mouse | Walk, look |
| Shift, Space | Run, jump |
| V | First or third person |
| F | Fly |
| T | List of places |
| L | Baked light or live sun |

Phones get on-screen controls.

## Licence

CC BY 4.0, except the artwork, names and logos shown in some textures: [LICENSE-ASSETS.md](../LICENSE-ASSETS.md).
