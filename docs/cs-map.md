# The Counter-Strike 1.6 map: `de_teder`

A bomb-defusal map of Beit Romano and the street, park and lane around it. Version 1.12.

![Courtyard in the game](images/cs_courtyard.jpg)

## Play it

1. Copy `de_teder.bsp` into `cstrike/maps/` of your Counter-Strike 1.6 installation
   (Steam: `Half-Life/cstrike/maps/`).
2. Start the game, open the console and type `map de_teder`, or pick the map under New Game.

On a server, copy the file to the same folder and add `de_teder` to `mapcycle.txt`. All our textures are inside the
`.bsp`, so players need no other file. The sky, fire and character model it uses come with the game.

**Tested with** Xash3D FWGS + CS16Client (ReGameDLL) on macOS and in the browser, with bots. People have
played earlier versions. **Not yet tested** in Valve's own Counter-Strike 1.6 on Windows. Reports are welcome.

## Layout

| | Where |
|---|---|
| Terrorists start | Jaffa Road, east of the gate (20 spawns) |
| Counter-Terrorists start | Park HaMesila, north of the building (20 spawns) |
| Bomb site A | Nuweiba Records and the passage in front of it, ground floor, north-east |
| Bomb site B | Romano and the terrace in front of it, first floor, north |

[Ground-floor plan](images/plan_ground.svg) · [First-floor plan](images/plan_first.svg)

Walking times, calculated (not measured in play):

| Route | Seconds |
|---|---|
| T → A through the gate and courtyard | 18 |
| T → A through the Jaffa Road shop and Club Rafi | 18 |
| T → A through Simtat Beit HaBad | 19 |
| T → B through the gate, south-west stair and west gallery | 19 |
| T → B through the gate and the Romano stair | 20 |
| T → B through Simtat Beit HaBad and the north-east stair | 29 |
| CT → A | 9–11 |
| CT → B | 10–15 |
| A ↔ B | 8–10 |

Site A has two ways in: the door, and the large window once its glass is shot out. Four stairs link the floors, and
bots use all of them. Bots need a navigation file, which servers with bot support generate the first time the map loads.

## Build it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
tools/build_sdhlt.sh        # once: downloads and builds the SDHLT compiler (needs git, CMake, Xcode command line tools)
./build.sh --final          # -> build/de_teder.bsp, about 30 s
```

| Command | Does |
|---|---|
| `./build.sh --gen` | Writes the map source, tool textures and plan drawings only |
| `./build.sh` | Quick compile for testing |
| `./build.sh --final` | Full quality; fails on leaks, exceeded limits or dark rooms |
| `python3 tools/walk_check.py` | Checks that a player can walk 42 routes in both directions |
| `python3 tools/nav_check.py FILE.nav` | Checks that bots can reach both sites by every stair |

`tools/build_sdhlt.sh` is written for macOS on Apple Silicon. On other systems, get or build
[SDHLT](https://github.com/seedee/SDHLT) 1.3.0 yourself and put `sdHLCSG`, `sdHLBSP`, `sdHLVIS` and `sdHLRAD` in
`tools/sdhlt/bin/`. We have not tried this.

Two compiles of the same source differ slightly, because the compiler works in parallel. The map source itself is always
identical.

## Edit it

- **Dimensions, rooms, spawns, bomb sites:** [`src/spec.py`](../src/spec.py), in real metres. Each value is marked with its
  source; `GAME` marks a gameplay choice.
- **By hand:** put brushes and entities in `maps/detail.map` with TrenchBroom. The generator merges them in. Do not edit
  `maps/de_teder.map`, it is overwritten.
- **Textures:** [textures.md](textures.md).

| File in `src/` | Contents |
|---|---|
| `spec.py` | All dimensions and gameplay positions |
| `building.py` | Walls, floors, stairs, columns, street, park, neighbours |
| `nwcorner.py`, `entrance.py`, `firstfloor.py`, `fixtures.py`, `details.py`, `graffiti.py` | The parts of the building and what is in them |
| `lighting.py`, `entities.py` | Lamps; spawns, buy zones, bomb sites |
| `geom.py`, `mapfile.py`, `wad.py`, `textures.py` | Geometry, map writer, texture files |
| `build_map.py`, `compile.py`, `validate.py` | Main program, compiler run, checks |

1 real metre is 48 game units on an 8-unit grid.

| Limit | Used |
|---|---|
| World faces | about 5,860 of 32,768 |
| Clipnodes | 5,955 of 32,767 |
| Lightmap blocks | 36 of 64 |
| Entities | 411 of 900 |

## Differences from the real building

- Stairs are wider and steeper, and some doors are wider.
- The south-west and south-east stairs are mirrored, with their graffiti.
- The route through the Jaffa Road shop, service corridor and Club Rafi is invented.
- The lane Simtat Beit HaBad is a dead end; in reality it goes on to the park.
- Upper floors and the roof are closed.

More in [building.md](building.md).

## Known issues

- Long views down the courtyard draw up to about 4,000 polygons, which may be slow on old machines.
- Counter-Terrorists reach site A about 9 seconds before the Terrorists. Balance has had little testing.
