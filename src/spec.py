"""de_teder building + map specification. SINGLE SOURCE OF TRUTH for dimensions (greybox v1).

All lengths are REAL METRES in the local coordinate system of docs/building.md:
  origin = SW corner of plot 7421/9 on the Jaffa Rd building line,
  +x = ENE along the Jaffa Rd frontage ("east"), +y = NNW along the long axis ("north"),
  z = 0 at courtyard / ground-floor grade.
The real bearing of +y (342 deg) is ignored for geometry; it only rotates the sun (see SUN).

Every value carries a source tag:
  PLAN  = 2025 Teder business-licence DWF, 1:100 vector (docs/building.md)   (+-0.1-0.5 m)
  PHOTO = photo-derived (plan dims as scale anchors)             (+-0.3-1 m)
  GIS   = Tel Aviv municipal GIS polygons (building 14225 / parcel 7421-9)            (+-1 m)
  OSM   = OpenStreetMap traces                                                        (+-1-2 m)
  EST   = estimate (typical 1940s values, schematic plans)                            (+-1-3 m)
  GAME  = gameplay choice / compression / widening, intentionally not real

Rect = (x0, y0, x1, y1) in metres. Poly = [(x, y), ...] in metres.
Conversion to game units: generator multiplies by SCALE and snaps to GRID (see geom.py).
"""

import os

# Build profile (engine-neutral glTF export, tools/export/): "cs" = the Counter-Strike map (DEFAULT; the
# generated .map must stay byte-identical) | "real" = real proportions for the glTF export: real stair risers /
# treads / flight widths, smooth columns and arcs, a finer snap grid, no game-only items. Overrides at the END of
# this file; set with the environment variable TEDER_PROFILE. docs/export.md.
PROFILE = os.environ.get("TEDER_PROFILE", "cs")
if PROFILE not in ("cs", "real"):
    raise ValueError("TEDER_PROFILE must be 'cs' or 'real', not %r" % PROFILE)

# --------------------------------------------------------------------------------------------
# Global scale
# --------------------------------------------------------------------------------------------
SCALE = 48                 # units per real metre (~1.22x real)
GRID = 8                   # snap grid (units)
MAP_ORIGIN = (30.0, 34.0)  # real (x, y) that becomes map (0, 0); centres x -12..72 in +-4096
MAP_NAME = "de_teder"
VERSION = "v1.12"

# --------------------------------------------------------------------------------------------
# Storeys (floor-to-floor heights). Cumulative -> floor levels 0 / 4.20 / 7.50 / 10.80, roof 14.10.
# --------------------------------------------------------------------------------------------
STOREYS = [                # (name, floor-to-floor m)
    ("ground", 4.20),      # PLAN 1F at +4.20 (sections 1-1, A-A, B-B); GF clear 3.90 to concrete
    ("first", 3.30),       # PLAN 1F clear 3.00 + slab 0.30 (section 1-1)
    ("second", 3.30),      # PHOTO window-row spacing 02-05 (2F +7.50, sills +8.4)
    ("third", 3.30),       # PHOTO (3F +10.80) -> roof slab +14.10
]
# Partial 5th storey (4F) on the STREET WING, courtyard side: PHOTO 02/03 (5 storeys, top ~+17.0) + PLAN
# label "4 office floors above"; Jaffa Rd shows only 4 storeys (PHOTO 26/27) -> set back from the street.
FIFTH_STOREY = 3.0         # PHOTO top ~+17.0 (16.9-17.1)
FIFTH_RECT = (4.2, 5.5, 42.3, 14.9)   # PHOTO/EST: street wing (depth 14.9 PLAN), set back 5.5 m from Jaffa Rd
SLAB = 0.30                # PLAN slab + finish (GF clear 3.90 of 4.20)
PARAPET_H = 0.90           # PHOTO side wings: parapet top ~+15.0 (0.8-0.9 above the roof slab)
PARAPET_JAFFA_H = 1.60     # PHOTO 26/27: tall blank attic band above the Jaffa 3F windows (top ~+15.7)
PARAPET5_H = 0.30          # PHOTO street-wing 4F: "very low parapet"
PARAPET_T = 0.30           # EST parapet thickness
CORNICE = dict(depth=0.35, t=0.25)   # PHOTO 26: thin projecting cornice at the parapet top (Jaffa facade)
GROUND_FLOOR_Z = -0.17     # GAME base slab top under the road (road sits 8 u below sidewalks)

# --------------------------------------------------------------------------------------------
# Building footprint. Convex pieces, union = footprint.
# West wall X 4.2 (PLAN = GIS); east wall X 42.3 (PLAN interior span; GIS 41.0-41.6, drawing ~1-2% larger).
# North edge slants (GIS 69.3 at x=0 -> 61.2 at x=42); PLAN north facade differs by up to 2 m at the
# E end (schematic there) -> GIS kept for the north edge.
# --------------------------------------------------------------------------------------------
FOOTPRINT = [
    ("main", [(4.2, 0.0), (42.3, 0.0), (42.3, 61.0), (4.2, 61.0)]),            # PLAN/GIS
    ("nw_bulge", [(4.2, 57.6), (4.2, 68.5), (-0.1, 69.3), (-0.2, 67.8)]),     # GIS NW corner
    ("north_w", [(4.2, 61.0), (22.0, 61.0), (22.0, 65.0), (4.2, 68.5)]),      # GIS slanted N edge
    ("north_notch", [(22.0, 61.0), (27.3, 61.0), (27.3, 63.6), (22.0, 63.6)]),  # GIS notch at N passage
    ("north_e", [(27.3, 61.0), (42.3, 61.0), (27.3, 64.0)]),                  # GIS slanted N edge
]
# Outer ring (CCW) used for the roof parapet; must follow FOOTPRINT.
OUTLINE_RING = [(4.2, 0.0), (42.3, 0.0), (42.3, 61.0), (27.3, 64.0), (27.3, 63.6), (22.0, 63.6),
                (22.0, 65.0), (4.2, 68.5), (-0.1, 69.3), (-0.2, 67.8), (4.2, 57.6)]
# Light wells (GIS recesses in the outline), open to the sky. Only the two east ones on the Club Rafi
# back-of-house route are modelled (GAME route through them); the others are enclosed and never seen.
LIGHT_WELLS = [
    (37.9, 11.1, 42.0, 14.9),   # GIS (east wall moved to the PLAN line, 0.3 m wall kept)
    (38.8, 24.6, 42.0, 33.7),   # GIS
]
LIGHT_WELLS_NOT_MODELLED = [(38.1, 43.5, 41.6, 50.1), (4.0, 12.0, 8.3, 17.7), (4.0, 24.8, 7.6, 29.4),
                            (3.7, 40.8, 7.1, 45.2)]   # GIS

# --------------------------------------------------------------------------------------------
# Courtyard ("Teder plaza"), colonnade, gallery
# --------------------------------------------------------------------------------------------
COURT_X = (16.0, 30.1)     # PLAN ground shopfronts W 15.95 / E 30.0-30.3 (14.21 m N, 13.92 m S)
COURT_Y = (11.9, 55.8)     # PLAN S = north walls of the two gate stair cores (11.55 / 11.1; GAME +0.35);
                           #      N = north-wing south wall 55.8-56.0
COLUMN_DIAM = 0.375        # SITE 033: the black base is 1.87-1.93 pavers of 20 cm wide (37-39 cm), and 0.36 m
                           #   against its own 1.15 m height -> 0.375 m = 18 u (v1.10). PLAN: structural Ø30 cm
                           #   (bare concrete, before the rough render); v1-v1.9 used 16 u
COLUMN_MIN_U = 16          # GAME minimum column width in units (0.30 m = 14.4 u)
COLUMN_BASE_H = 1.15       # SITE 012/015/033: lower ~1.15 m of the GF columns painted BLACK (was navy 1.2;
                           #   the height is baked into the br_colfull texture, see textures/textures.json)
COLUMNS_W = [(18.4, y) for y in (15.25, 19.2, 23.1, 27.1, 31.1, 34.9, 38.9, 42.8, 46.8, 50.7)]   # PLAN 10 cols
COLUMNS_E = [(27.8, round(15.1 + 3.943 * i, 2)) for i in range(8)] + [(28.2, 50.25)]          # PLAN 8 + 1
COLUMNS_N = [(21.1, 50.8), (25.1, 50.8)]   # PLAN north cross-row at Y 50.8 (corner columns = W/E rows)
COLUMN_PITCH = 3.95        # PLAN bay pitch (3.93-3.97), one shop per bay
ARCADE_KERB = 0.15         # PHOTO 01/02: tiled arcade walkway raised one kerb above the asphalt
# 1st-floor slab opening over the courtyard ("חלל קומת קרקע"): straight sides + shallow arcs at both ends.
GALLERY_VOID = dict(
    x=(18.75, 27.35),      # PLAN 8.56 m between slab edges (8.16 between the inner railings), centred on
                           #      the column lines (X 18.4 / 27.8 -> columns stand ~0.4 m inside the slab)
    y=(11.9, 50.6),        # PLAN arc tips: S between the gate stairs (11.8), N at the north column row (50.5)
    sagitta=1.3,           # PLAN 1F crops: inner-rail arc rise ~1.1 m, balcony-band arc ~1.3 m (R ~7-14 m)
    segs=3,                # GAME brush segments per half arc (6 per end)
)
GALLERY_1F_X = (16.2, 30.0)   # PLAN 1F shopfronts (walkway 1.45 + viewing strip 1.40 -> slab edge)
# Upper floors (2F+) stand on stacked gallery-level columns: facades ON THE COLUMN LINES, no cantilever over
# the void; the sky opening is ~9.4 m wide (PHOTO 04/05/07/53, photos_analysis §1a).
UPPER_FACADE_X = (18.4, 27.8)  # PHOTO = PLAN column lines
S_FACADE_Y = 11.9          # PHOTO 02: street-wing courtyard face over the RECESSED 1F walkway between the cores
N_SETBACK_Y = 52.4         # PHOTO 01/08/31: north-wing 2F set back ~1.5 m behind a planter terrace on the
                           #   north gallery roof (N column row Y 50.8)
GALLERY_WALKWAY = 1.45     # PLAN walkway next to the shopfronts
GALLERY_VIEW_STRIP = 1.40  # PLAN "viewing-only balcony" strip (posts + rope every 2 m) -> planters here
GALLERY_RAIL_H = 1.05      # PLAN "מעקה H=1.05" at the slab edge (48 u)
GALLERY_UPSTAND_H = 0.40   # PHOTO 06/07/53: 0.35-0.45 m concrete upstand under the steel railing (16 u)
GALLERY_RAIL_T = 0.17      # GAME 8 u
PLANTER = dict(len=1.4, depth=0.5, h=0.75)   # GAME cover: one planter box per bay inside the railing (36 u
                                             #   hides crouched players). Real: ~0.25 m troughs on the rail
COURT_PLANTERS = dict(len=2.0, depth=0.6, h=0.6, x_off=0.3, y_from=22.0)   # PHOTO 31-33: dark wooden
                                             #   planter-benches lining both void edges, one per bay, Y 22-50
S_WALKWAY = (19.2, 7.6, 26.1, 11.9)   # PLAN "מעבר משותף" 1F walkway between the gate stairs, above the gate
                                      #   passage; covered (PHOTO 02: recessed under the street wing)
N_WALKWAY = (12.67, 50.4, 36.0, 55.8)  # PLAN 1F walkway north of the void: Romano stair top (v1.7: its west end,
                                       #   X 12.67) -> Romano -> NE toilets
CROSS_BEAM = dict(z=10.0, pitch=4.0, y=(25.0, 49.0), h=0.25, w=0.15)   # PHOTO 01-03: 6-7 light-grey box
                                          #   beams at ~+10 m, ~4 m apart, only over the N/middle courtyard
E_RAIL = dict(z=10.0, h=0.4, w=0.3, y=(24.0, 50.4))    # PHOTO: grey-blue longitudinal rail carrying beam ends
AWNING = dict(side="W", width=2.2, z=10.3, drop=0.4, y=(13.0, 50.4), panel=4.0, t=0.08)   # PHOTO 01/02/07:
                                          #   louvred aluminium cassette along the WEST wing at ~+10 m
STRING_LIGHTS = dict(z=6.0, pitch=4.0, y=(14.0, 50.0))   # PHOTO 07/31-33: festoon strings across ~+5.5-6.5
S_END_STRINGS = dict(y=12.4, z=(5.5, 9.0, 12.5))          # PHOTO 02/32: stacked strings in front of the S face
# v1.3 festoon layout (src/details.py, PHOTO 01-03/31-33): strings under each beam, two zig-zag strings
# criss-crossing diagonally between the upper facades (offset by one pitch -> X pattern), swags along the
# gallery soffit edges. Sags in metres (catenary approximated by 2-3 straight segments).
FESTOONS = dict(beam_sag=0.45, zig_z=(7.4, 8.7), zig_y=(13.0, 49.0), zig_pitch=4.0, zig_sag=0.7, swag_sag=0.35)

# v1.3 VIS HINT planes (building.hints): (axis, value, (a0, a1), (b0, b1)) in metres: the plane axis=value,
# spanning the other two axes in order (x: y-range, z-range; y: x-range, z-range; z: x-range, y-range).
# Without them the courtyard ground level was 2 portal leaves (y 11.8-35.2 / 35.2-55.8), so every view saw
# what is visible from half the courtyard (all rooms behind the shopfront doors, both stairs). Rules: cut
# long open spaces every ~2 bays, separate arcade strips / gallery level / open air, and extend passage
# mouths across the street and the park so the cells in front of a mouth are the only ones that see in.
HINTS = [
    # courtyard: transverse cuts every 2 bays (W column lines), full height
    *[("y", yy, (16.0, 30.1), (0.0, 18.0)) for yy in (15.25, 19.2, 27.1, 34.9, 42.8, 50.6)],
    # arcade strips | open courtyard (slab edges), arcade + gallery height
    ("x", 18.75, (11.9, 55.8), (0.0, 7.2)), ("x", 27.35, (11.9, 55.8), (0.0, 7.2)),
    ("x", 23.05, (11.9, 55.8), (0.0, 4.2)),          # courtyard centre line (ground level)
    # ground level | gallery level | upper air over the void and the sky opening
    ("z", 4.2, (18.75, 27.35), (11.9, 50.6)), ("z", 7.5, (18.4, 27.8), (11.9, 52.4)),
    ("z", 14.17, (18.4, 27.8), (11.9, 52.4)),
    # gate passage at the gate line
    ("y", 7.1, (19.2, 26.1), (0.0, 3.9)),
    # v1.7: mouths of the Romano stair and of the west corridor on the west arcade line
    ("x", 16.0, (48.17, 55.83), (0.0, 3.83)),
    # Jaffa Rd: gate-passage edges, Jaffa-shop door, lane mouth, extended across the street; street-level lid
    *[("x", xx, (-24.0, 0.0), (-0.2, 18.0)) for xx in (19.2, 26.1, 36.0, 38.2, 62.5)],
    ("z", 5.0, (-12.0, 72.0), (-17.0, 0.0)),
    # park: north-passage edges and the Jazz Kissa tunnel extended across the park; park-level lid
    *[("x", xx, (61.0, 86.0), (0.0, 18.0)) for xx in (5.4, 8.0, 23.4, 26.6)],
    ("z", 5.0, (-12.0, 72.0), (64.5, 86.0)),
]

# --------------------------------------------------------------------------------------------
# Passages
# --------------------------------------------------------------------------------------------
GATE_PASSAGE = (19.2, -0.5, 26.1, 12.2)   # PLAN 6.95 m clear (X 19.2-26.1), facade -> courtyard
GATE_PASSAGE_H = 3.9                      # PHOTO 19 (projective solve): 3.9 m flat soffit
GATE = dict(y=7.1, opening=(20.6, 24.9), leaf_len=2.1, leaf_h=3.5)   # PLAN gate line Y 7.5-7.7 (GAME -0.4 m
                                          #   so the piers clear the stair doors); PHOTO 19: piers narrow it
                                          #   to ~4.3 m, maroon leaves open outward
NORTH_PASSAGE = (23.4, 55.5, 26.6, 64.5)  # PLAN X 23.5-26.5 ("343"; 3.0 m wall-to-wall) -> park (Y 63.6)
NE_VESTIBULE = (30.1, 50.2, 42.3, 53.4)   # PLAN courtyard NE corner -> east passage, 3.2 m (Y 50.2-53.6 @ X 36).
                                          #   v1.6 (video2 t184-t198): ONE narrow passage = "Nuweiba passage":
                                          #   lingerie + mannequin windows and the Nuweiba bar on the N side,
                                          #   TEDER door + bench on the S side, graffiti double doors at X 42.3
# Slanted 2.4-2.6 m passage through the neighbouring plot (hotel, Beit HaBad 3) to doors at X 62:
EAST_PASSAGE_OUT = dict(
    x=(42.3, 62.5),
    south=(50.2, 46.0),    # PLAN y of the south wall at x0 / x1 (Y 47.6 @51, 46.1 @59 -> straightened); v1.6:
    north=(53.4, 48.8),    #   starts flush with the Nuweiba passage (3.2 m), 2.8 m at the lane (PLAN 2.4 + GAME)
    rise=1.1,              # PLAN levels 14.75 -> 15.86 ASL
    ramp_x=(42.3, 60.0),   # GAME ramp over this stretch (~3.8 deg), flat landing to the doors
    ceil=3.0,              # EST clear height above the passage floor's high end
    door_x=62.0,           # PLAN double doors
)
LANE = dict(rect=(62.5, 0.0, 67.5, 52.0), rise_y=(0.0, 44.0))   # GIS/OSM Simtat Beit HaBad (x~65); rises
                                          #   to the door level (+1.1 m PLAN). GAME: dead-ends at Y 52 (real
                                          #   footway continues to the park -> would let Ts into CT spawn)

# --------------------------------------------------------------------------------------------
# Stair cores. Dog-leg, ground -> 1st floor only (real ones continue to the roof).
# rect = core interior; near = face holding the doors; a_half = lateral half ('lo'/'hi' by coordinate)
# of flight A (ground door side; upper door on the other half). entry_u = open zone at the near end.
# doors = extra doors (side, from, to, level) in metres along that side from the rect's min coordinate.
# Real flights 1.33-1.41 m wide (64-68 u) are too narrow for CS -> widened to ~100 u (2.1 m) each (GAME),
# which makes each core ~4.5 m wide instead of 3.9 m.
# --------------------------------------------------------------------------------------------
STAIR_RISER_MAX_U = 16             # GAME units (<= 18 step height): 13 risers for 4.20 m
STAIR_TREAD_U = 20                 # GAME units (real 30 cm = 14 u; 38.7 deg, CLIP ramp normal.z 0.78 >= 0.7)
STAIR_ENTRY_U = 112                # GAME default entry/upper-landing depth at the near end
STAIR_DIVIDER_U = 16               # GAME wall between the two flights
STAIR_CORES = [
    # The two main stairs up to the gallery / Romano, FLANKING THE GATE PASSAGE (PLAN W X 12.3-19.4 x
    # Y 7.6-11.55, E X 26.3-33.4 x Y 7.1-11.1; two E-W flights each). Doors open onto the gate passage
    # (ground) and the 1F walkway above it; a north door at 1F opens onto the side gallery.
    # v1.7 (site visit 2026-11-26): plain white stairwells, no lobby posters (the Romano dressing moved to the
    # real Romano stair = the NW one, see NW below)
    dict(name="SW stair", rect=(11.5, 7.2, 19.0, 11.7), near="E", a_half="lo", entry_u=136,   # PLAN + GAME
         doors=[("N", 4.7, 7.2, "first")]),
    # v1.11: top_block_u = the upper landing is solid for 36 u next to the top riser (geom.dogleg): the bots' nav
    # analysis never linked this stair's upper flight to the landing. Its top riser is at map x -20 u, so the last
    # 25 u grid node on the flight (x 0) is TWO steps (31 u) below the landing and the ground probe for the next
    # node (x -25) started under the 16 u landing slab, in the open nook. The mirrored SW stair has its last node
    # (x -700) one step below the landing (riser at -684), so its probe starts inside the slab: connected by luck
    # of the grid. docs/cs-map.md.
    dict(name="SE stair", rect=(26.3, 7.2, 33.8, 11.7), near="W", a_half="lo", entry_u=136,   # PLAN + GAME
         doors=[("N", 1.15, 3.15, "first")], top_block_u=36),
    # (3rd stair NW: v1.7 = the custom Romano stair, spec.NW / src/nwcorner.py; the generic dog-leg at
    #  (5.0, 51.2, 12.0, 55.6) stood ON the real west corridor)
    # NE stair beside the lift (PLAN lift at (31.8, 50.5); stair from the embedded 1947 schematic, which shows 4
    # cores). v1.7 (site 089-104): the ground entrance is from the WEST, off the east arcade: 3 entry
    # steps heading east in the door tunnel (real ~6 risers) up to the first landing at +56 u (= z0_u), which has
    # a WINDOW in its north wall onto the Nuweiba passage (098 / 101) and a grey graffiti door (097); two E-W
    # flights (GAME dog-leg) up to the 1F door, which opens west onto the north end of the east gallery = NE
    # corner of the terrace (087 / 089). Was (31.4, 43.0, 35.8, 50.0) with N-S flights and the entrance from the
    # passage. White walls with graffiti, white steel balustrade (091 / 099). EST position / size.
    dict(name="NE stair", rect=(31.4, 45.3, 37.6, 50.0), near="W", a_half="lo", entry_u=112, z0_u=56,
         balust="{br_balust_w", window=dict(side="N", span=(0.25, 2.2), sill=0.55, h=1.5),
         graffiti=True),
]
# --------------------------------------------------------------------------------------------
# NW corner (v1.7, site visit 2026-11-26: photos 016-032, 069-082; arrangement checked on site; PLAN GF corridor 2.71 m + 3 WCs at its west end, 1F stair
# around a well). Real geometry is skewed parallel to the north facade -> axis-aligned here. Built by
# src/nwcorner.py. All rects snap exactly to the 8 u grid.
# --------------------------------------------------------------------------------------------
NW = dict(
    # west corridor from the north strip (arcade line X 16.0) to the MURAL on its west end wall     PLAN/SITE
    corridor=(4.67, 53.17, 16.0, 55.83),      # 2.67 m wide (PLAN 2.71); N wall = north-wing wall line
    # service yard behind the mural wall, running south from a door at the corridor's west end; closed grille
    # gate at gate_y, the nook south of it = the light well with the dumpsters (GIS well 3.7-7.1 x 40.8-45.2)
    yard=(4.67, 42.33, 7.5, 52.83), yard_h=3.0, gate_y=43.83,   # SITE 024-027 (corrugated roof ~3 m)
    yard_door=(5.67, 7.5),                    # door in the corridor's S wall (X range), black poster leaf
    # toilets: 3 shallow cubicles on the yard's EAST side, doors facing west                        PLAN/SITE 028-032
    wc_x=(7.67, 9.0), wc_y=[(45.33, 46.67), (47.83, 49.17), (50.33, 51.67)], wc_h=2.5,
    wc_door=(0.17, 1.17, 2.17),               # door: from / to along the cubicle (m), height (GAME 48 x 104 u)
    # Romano stair (replaces the "NW stair"): mouth on the west arcade line, 3 flights W / W / E, 12 risers of
    # 16 u from the arcade kerb (+8 u) to +4.20. Real: 4 flights (7 + 7 + ~8 + ~5 risers) around a well; the
    # 3rd (north) and 4th (east) are merged into one flight east on the north half (GAME).
    stair=(9.33, 48.17, 16.0, 52.83),
    stair_top_x=12.67,                        # the last flight arrives here = west end of the terrace
)
# Named areas for prop grouping (one func_wall per area, build_map.prop_groups): (name, rect, level)
PROP_AREAS = [
    ("West corridor", NW["corridor"], "ground"),
    ("Service yard", (4.67, 42.33, 9.0, 52.83), "ground"),
    ("Romano stair", NW["stair"], "ground"),
    # v1.10: props on the Romano terrace north of the column row (tables, cabinet) = their own bmodel
    ("Romano terrace", (12.67, 51.3, 36.0, 55.83), "first"),
]
HEADHOUSE_H = 2.8                  # EST stair headhouses on the roof

# --------------------------------------------------------------------------------------------
# Rooms (playable voids) and doors. level = storey name. Doors: (side, from, to[, h[, depth]]) where
# from/to are metres along that side measured from the rect's min coordinate.
# --------------------------------------------------------------------------------------------
DOOR_H = 2.5                       # GAME 120 u (>= 112)
ROOMS = [
    # --- ground floor ---
    dict(name="Teder bar", level="ground", rect=(4.8, 29.6, 15.6, 38.8), kind="room",          # PLAN unit C
         doors=[("E", 1.6, 3.8), ("E", 5.6, 7.8)]),                                           #   (Y 28-37)
    dict(name="Club Rafi", level="ground", rect=(30.5, 26.6, 38.6, 34.4), kind="room",         # EST/GAME
         doors=[("W", 2.4, 5.6), ("E", 1.6, 3.8)]),          # E = back door to the light well (T route)
    dict(name="Jaffa shop", level="ground", rect=(34.0, 0.6, 41.8, 6.4), kind="room",          # GAME T route
         doors=[("S", 2.0, 4.2, 2.5, 1.2), ("N", 5.9, 7.7)]),
    dict(name="Service corridor", level="ground", rect=(39.8, 6.6, 42.0, 24.8), kind="room",   # GAME
         doors=[]),
    dict(name="Teder pizza", level="ground", rect=(19.6, 56.2, 23.0, 62.8), kind="room",       # PLAN unit A
         doors=[("S", 0.6, 2.8)],
         windows=[("E", 0.2, 2.2, 1.15, 1.55), ("E", 3.75, 6.3, 1.15, 1.55)]),   # v1.6: real service windows
                                                                                 #   onto the north passage
    dict(name="Teder bar B", level="ground", rect=(27.0, 56.2, 31.2, 62.6), kind="room",       # PLAN unit B
         doors=[("S", 1.0, 3.2)]),
    dict(name="Nuweiba", level="ground", rect=(36.0, 53.6, 42.0, 60.2), kind="room",           # v1.6 VIDEO2
         doors=[("S", 4.45, 5.95)],                                  #   t198-t200: records + drinks bar on the N
         windows=[("S", 0.4, 4.3, 0.55, 2.0)]),                    #   side of the passage, big glass window
                                                                   #   (v1.11: breakable = 2nd way into site A)
    # (v1.7: the invented room "Public toilets" (10.0, 46.2, 15.4, 50.6) and the "NW vestibule" are gone:
    #  real toilets, west corridor and Romano stair = spec.NW)
    dict(name="Jazz Kissa", level="ground", rect=(5.0, 56.2, 15.6, 64.8), kind="room",         # EST (NW corner
         doors=[("S", 7.6, 10.0), ("N", 0.4, 3.0, 2.5, 4.0)]),   # by the park); N door tunnels to the park;
                                                                 #   v1.7: S door opens onto the west corridor
    # --- first floor ---
    # v1.7: Romano moved WEST (was (14.6, 56.2, 29.6, 62.6), centred above the north passage): PLAN 1F seating
    # hall in the NW corner, door right by the top of the Romano stair (SITE 076). Doors: A = by the
    # stair top (X 12.9-14.9), B = east end (X 16.4-19.0, as the old east door relative to the DJ end).
    dict(name="Romano", level="first", rect=(5.0, 56.2, 20.0, 62.6), kind="room",
         doors=[("S", 7.9, 9.9), ("S", 11.4, 14.0)]),
]

# --------------------------------------------------------------------------------------------
# Facade openings. Window recesses: face = outward normal side; line = facade coordinate;
# span = (from, to) along the facade; floors = storey names; w/h/sill/pitch in metres.
# --------------------------------------------------------------------------------------------
WINDOW_DEPTH = 0.33                # GAME recess depth (16 u)
UX0, UX1 = UPPER_FACADE_X
FACADE_WINDOWS = [
    # photo=True: the windows are PAINTED in the photo facade texture (br_jaffa_ribbon / br_jaffa_upper /
    # br_fac_bay / br_fac_win, aligned per bay and storey) -> no recess is carved (kept for plans/docs).
    # Jaffa Rd: 1st-floor grilled ribbon band (pier every ~3.95 m), 2nd/3rd punched windows  (PHOTO 26/27)
    dict(face="S", line=0.0, span=(4.6, 41.9), floors=["first"], w=3.5, h=1.2, sill=0.8, pitch=3.95,
         back="br_win_bars|fva"),     # recess (depth) w/ dark glass + steel bars; br_jaffa_ribbon too repetitive
    dict(face="S", line=0.0, span=(4.6, 41.9), floors=["second", "third"], w=0.9, h=1.4, sill=0.9, pitch=2.0,
         photo=True),
    # Courtyard long wings: 2 windows per 3.95 m bay on 2F/3F, facades on the column lines  (PHOTO 04/05/07)
    dict(face="E", line=UX0, span=(15.25, 50.7), floors=["second", "third"], w=0.9, h=1.5, sill=0.9, pitch=1.97,
         photo=True),
    dict(face="W", line=UX1, span=(15.1, 50.25), floors=["second", "third"], w=0.9, h=1.5, sill=0.9, pitch=1.97,
         photo=True),
    # Street wing courtyard face: group of 4 windows over the gate on 2F/3F/4F               (PHOTO 02/03)
    dict(face="N", line=S_FACADE_Y, span=(20.25, 25.05), floors=["second", "third", "fifth"], w=0.85, h=1.5,
         sill=0.9, pitch=1.2, back="br_window_dk|fit"),
    # North wing (set back behind the 2F terrace): 2F barred windows, 3F has 4 large windows (PHOTO 01/08/16)
    dict(face="S", line=N_SETBACK_Y, span=(19.0, 27.2), floors=["second"], w=0.9, h=1.4, sill=0.9, pitch=2.0,
         back="br_win_bars|fva"),
    dict(face="S", line=N_SETBACK_Y, span=(19.0, 27.2), floors=["third"], w=1.2, h=1.5, sill=0.9, pitch=2.05,
         back="br_window_dk|fit"),
]
# Bays of the photo facades (texture alignment, building.split_bays): Jaffa Rd 9 bays of 3.95 m centred on
# the frontage (PHOTO 26: regular rhythm); courtyard wings = column bays (COLUMNS_W / COLUMNS_E).
JAFFA_BAYS = dict(x0=5.475, pitch=3.95, n=9)
# Thin window panes proud of slanted facades (park side) where recesses cannot be carved.  (PHOTO 28/29)
FACADE_PANES = dict(floors=["first", "second", "third"], w=1.0, h=1.2, sill=0.9, pitch=3.0, min_len=4.0)
# One shop per column bay: shutter recesses on the courtyard shopfronts (GF + 1F) and on Jaffa Rd.  (PLAN/PHOTO)
SHOPFRONT = dict(gap=0.6, h0=3.0, h1=2.4, depth_u=8)
STREET_SHOPS = dict(spans=[(4.6, 19.0), (26.3, 41.9)], pitch=3.6, w=3.0, h=3.2)   # PLAN schematic 4 per side;
                                          #   PHOTO 26: glazing/roller shutters 3.0-3.3 m
STREET_CANOPY = dict(span=(4.2, 42.3), depth=2.2, soffit=4.5, t=0.4)   # PHOTO 19/20/26: soffit ~+4.5, 2.0-2.5 m

# --------------------------------------------------------------------------------------------
# Surroundings ("one hop out"). Extent of the sealed map:
# --------------------------------------------------------------------------------------------
MAP_BOUNDS = (-12.0, -24.0, 72.0, 92.0)   # GAME (x0, y0, x1, y1); east edge past Simtat Beit HaBad
SKY_TOP = 18.0                            # GAME sky ceiling (864 u) just above the street-wing 4F parapet (+17.5)
# v1.3 vis optimisation: above the main roof level (+14.17 = 680 u) everything is SOLID SKY except these
# open-air columns, so the street, the courtyard, the park and the lane cannot see each other over the roofs
# (building.sky_lid, docs/cs-map.md). Rects in metres; each column is open from the ground to SKY_TOP.
SKY_COLUMNS = [
    ("courtyard", (18.4, 11.9, 27.8, 52.4)),      # = upper sky opening (UPPER_FACADE_X x S_FACADE_Y..N_SETBACK_Y)
    ("Jaffa Rd", (-12.0, -24.0, 72.0, 0.0)),
    ("Jaffa roof", (4.2, 0.0, 42.3, 5.5)),        # street-wing front roof + attic parapet, in front of the 4F
    ("park", (-12.0, 61.0, 72.0, 92.0)),          # incl. the north wing's slanted roof edge + parapet
    ("Simtat Beit HaBad", (62.5, 0.0, 67.5, 52.0)),
]
SKY_NAME = "desert"                       # stock HL/CS sky (valve/gfx/env/desert*.tga). UNVERIFIED locally
JAFFA_RD = dict(
    sidewalk_n=(-3.0, 0.0),        # EST 3 m sidewalk in front of the building
    road=(-14.0, -3.0),            # EST 2 lanes + bus/parking lane, centreline ~ -8 (OSM)
    sidewalk_s=(-17.0, -14.0),     # EST
)
NEIGHBOURS = [                            # non-enterable massing (x0, y0, x1, y1, height m)
    dict(name="Jaffa 7", rect=(-12.0, 0.0, 4.2, 26.6), h=15.0),             # GIS 14219 (4 fl)
    dict(name="pocket garden wall", rect=(-12.0, 26.6, 4.2, 52.0), h=3.5),   # OSM park (not playable)
    dict(name="NW tower", rect=(-12.0, 52.0, 4.2, 73.0), h=20.5),           # GIS 14217 (6 fl; capped)
    dict(name="Jaffa 11", rect=(42.3, 0.0, 62.5, 14.0), h=14.0),            # GIS 52525 (3 fl)
    dict(name="Beit HaBad 1", rect=(42.3, 14.0, 62.5, 27.0), h=5.0),        # GIS 52530 (1 fl)
    dict(name="hotel (Beit HaBad 3)", rect=(42.3, 27.0, 62.5, 61.0), h=14.4, passage=True),  # GIS 52526
    dict(name="east of lane", rect=(67.5, 0.0, 72.0, 52.0), h=17.0),        # GIS 14223/14213
    dict(name="closed footway", rect=(62.5, 52.0, 72.0, 61.0), h=14.0),     # GAME blocks lane -> park (v1.3: a
                                                                             #   building, so the lane and the park
                                                                             #   do not see each other over it)
    dict(name="north of park", rect=(-12.0, 86.0, 72.0, 92.0), h=16.0),     # GIS 14221/14240 (backdrop)
    dict(name="opposite row", rect=(-12.0, -24.0, 72.0, -17.0), h=12.0),    # EST south side of Jaffa Rd (v1.9:
                                                                             #   12 m for the photo facades)
]
END_CAPS = [                              # street / park ends: low backdrop walls (x0, y0, x1, y1, h)
    (-12.0, -17.0, -11.0, 0.0, 6.0), (71.0, -17.0, 72.0, 0.0, 6.0),
    (-12.0, 73.0, -11.0, 86.0, 4.0), (71.0, 61.0, 72.0, 86.0, 4.0),
]
PARK = dict(
    lawn=(-12.0, 61.0, 72.0, 86.0),       # OSM Park HaMesila (linear park over the old railway trench)
    path=(-12.0, 73.0, 72.0, 77.0),       # OSM cycleway/footway y~73-77
    # (x, y, kind, crown diameter m (cypress: width), trunk height m)  EST; PHOTO 28/29: young broadleaf
    # trees along the facade + cypress; bigger trees deeper in the park (v1.3 detail pass, src/details.py)
    trees=[(2.0, 79.5, "broad", 5.0, 2.6), (6.0, 84.0, "broad", 6.5, 3.0), (20.0, 82.0, "broad", 7.0, 3.2),
           (34.0, 82.5, "broad", 6.0, 3.0), (40.0, 79.5, "cypress", 1.6, 0.0), (47.0, 82.0, "broad", 6.5, 3.0),
           (52.0, 79.0, "broad", 5.0, 2.6), (44.0, 68.0, "broad", 5.5, 2.4), (35.0, 69.0, "broad", 5.0, 2.4),
           (18.0, 70.0, "broad", 5.5, 2.4), (58.0, 70.0, "cypress", 1.6, 0.0), (64.0, 81.0, "broad", 6.0, 3.0),
           (68.0, 67.0, "broad", 4.5, 2.4), (12.5, 71.6, "cypress", 1.5, 0.0), (27.5, 83.4, "broad", 6.0, 3.0)],
    trunk_d=0.5, trunk_h=3.0, crown=3.0, crown_h=2.5,   # EST
)

# --------------------------------------------------------------------------------------------
# Props / cover (func_detail). (name, rect, z0, height, texture)
# --------------------------------------------------------------------------------------------
PROPS = [
    # v1.5 (video pass): bleacher, courtyard tables and mobile bar 1 are built in src/fixtures.py
    ("Teder bar counter", (7.0, 30.6, 7.75, 37.0), 0.0, 1.1, "DEV_BAR"),      # EST counter inside unit C (v1.3:
                                                                             #   W side, back-bar on the W wall)
    ("mobile bar 2", (19.8, 15.7, 20.8, 18.8), 0.0, 1.1, "DEV_BAR"),          # PLAN "בר משקאות נייד 2"
    ("beer crates", (24.4, 30.0, 25.6, 31.2), 0.0, 1.35, "DEV_PROP"),
    ("Romano terrace table 1", (16.8, 52.2, 18.2, 53.0), 4.2, 0.75, "DEV_PROP"),   # PHOTO 16
    ("Romano terrace table 2", (21.0, 52.4, 22.4, 53.2), 4.2, 0.75, "DEV_PROP"),
    ("Romano terrace planter", (26.0, 51.2, 27.6, 51.8), 4.2, 0.75, "DEV_PLANTER"),
    # (Romano bar: v1.10 src/firstfloor.py romano(), site 155)
    ("bus", (18.0, -6.6, 29.0, -4.0), GROUND_FLOOR_Z, 3.0, "DEV_PROP"),      # GAME bus at stop no. 9 (OSM)
    ("car 1", (0.0, -6.0, 4.5, -4.2), GROUND_FLOOR_Z, 1.5, "DEV_PROP"),
    ("car 2", (16.0, -13.8, 20.5, -12.0), GROUND_FLOOR_Z, 1.5, "DEV_PROP"),
    ("car 3", (56.0, -6.2, 60.5, -4.4), GROUND_FLOOR_Z, 1.5, "DEV_PROP"),
    # (barrier: v1.9 src/entrance.py street(): cabinet at X 20.15-20.6 on the sidewalk, site 148-151)
    ("dumpster 1", (65.6, 2.0, 67.2, 3.8), 0.0, 1.4, "DEV_PROP"),
    ("dumpster 2", (65.6, 48.2, 67.4, 50.2), 1.17, 1.4, "DEV_PROP"),
    ("park bench 1", (28.0, 68.0, 30.0, 68.6), 0.0, 0.5, "DEV_PROP"),
    ("park bench 2", (36.0, 66.0, 38.0, 66.6), 0.0, 0.5, "DEV_PROP"),
]

# --------------------------------------------------------------------------------------------
# Gameplay (v1)
# --------------------------------------------------------------------------------------------
T_SPAWN = dict(center=(50.0, -10.5), cols=5, rows=4, pitch_u=64, angle=180)  # GAME Jaffa Rd east of the gate
                                                                             #   (outside the gate view cone)
CT_SPAWN = dict(center=(13.0, 78.0), cols=5, rows=4, pitch_u=64, angle=270)  # GAME Park HaMesila, west of the
                                                                             #   N-passage view cone
BUYZONE_T = (40.0, -17.0, 60.0, -3.0)      # GAME
BUYZONE_CT = (4.0, 70.0, 30.0, 86.0)       # GAME
BOMBSITES = [
    # v1.11: site A = Nuweiba (room + the stretch of the Nuweiba passage in front of its door and
    # window, so the bomb can also be planted just outside; the zone starts at the passage wall line Y 53.4 to
    # cover the door threshold, and at X 35.0 = clear of the NE stair's landing window, X 31.6-33.6). Was the
    # courtyard at the Teder bar: (16.0, 30.0, 30.1, 42.0) + unit C (8.0, 29.8, 16.0, 38.6). The strip behind the
    # bar counter (Y 59.05-59.85) is NOT in the zone: it can only be reached by a crouch-jump over the 50 u counter
    # (tools/walk_check.py: no walking way round the counter ends).
    dict(name="A", label="Nuweiba + passage", level="ground", h=3.0,                      # GAME
         rects=[(36.0, 53.4, 42.0, 58.45), (35.0, 50.2, 42.3, 53.4)]),   # room up to the bar counter's front
    dict(name="B", label="Romano + north gallery", level="first", h=2.6,                   # GAME
         rects=[(5.0, 56.2, 20.0, 62.6), (12.67, 50.6, 24.0, 56.2)]),          # v1.7: room moved west + the
                                                                               #   terrace in front of it
]
BOMB_RADIUS = 500

# --------------------------------------------------------------------------------------------
# Lighting. Sun bearing = real compass direction the sun shines FROM. Map +y is real bearing 342.
# --------------------------------------------------------------------------------------------
NORTH_AXIS_BEARING = 342.0         # GIS bearing of local +y
SUN = dict(from_bearing=200.0,     # EST SSW afternoon sun
           pitch=-55.0,            # EST elevation 55 deg
           color=(255, 238, 205), brightness=280,
           diffuse=(150, 180, 230), diffuse_brightness=100)   # 70 -> 100 (north/park facade and shade
                                                               #   read too dark with the photo textures)
LIGHT_STRING = (255, 190, 110, 90)   # festoon bulbs on the string-light lines + under the steel beams
# Rule-based interior lighting (src/lighting.py). Intensities = HL "_light" brightness; tuned with
# tools/light_audit.py on the --final compile (hlrad -extra -bounce 8).
LIGHTING = dict(
    indoor=(255, 220, 170),          # warm incandescent / LED (photos_analysis §5)
    stair_rgb=(222, 232, 255),       # cooler fluorescent in the stair cores
    club_rgb=(235, 130, 255),        # Club Rafi: magenta-tinted
    kissa_rgb=(255, 180, 110),       # Jazz Kissa: amber lanterns (PHOTO 47)
    canopy_rgb=(255, 236, 205),      # Jaffa canopy soffit tubes (PHOTO 20)
    k_s=1.5, s_min=128, s_max=256,   # grid spacing = clamp(1.5 x clear height, 128, 256) u
    s_ref=200,                       # intensity scales with sqrt(cell area)/s_ref (0.75-1.35)
    drop=20,                         # light origin below the ceiling (u)
    canopy_drop=12, canopy_pitch=3.6, ep_pitch=5.0,
    kind=dict(room=175, room1=160, passage=170, gallery=140, arcade=150, stair=165, stair_low=120,
              canopy=120),
)

# Route waypoints for the timing estimate printed by the generator (metres; straight-line legs).
# Third value = metres of the route that are stair flights (counted 1.3x). 1 s of running ~ 240 u.
# v1.7 NE stair (entrance from the east arcade): door, flight A east on the south half, far landing, flight B west
# on the north half, 1F door onto the east gallery, terrace
NE_STAIR_PATH = [(31.4, 46.4), (33.7, 46.4), (36.6, 46.4), (36.6, 48.9), (34.2, 48.9), (31.4, 48.9), (29.2, 48.9),
                 (29.0, 52.5)]
# v1.11: site A = Nuweiba. Every A route ends at the ring in the passage in front of the Nuweiba door, (38.6, 51.8)
# (the ring inside the room is 9 m = ~1.8 s further: door, then round the LP bin).
A_END = (38.6, 51.8)
ROUTES = [
    ("T  -> A  via gate + courtyard + NE corner", [(50.0, -10.5), (27.0, -2.0), (22.7, 7.5), (22.7, 12.5),
                                                  (25.0, 43.6), (26.0, 44.0), (26.0, 50.3), (29.5, 51.8), A_END], 0),
    ("T  -> A  via Jaffa shop + Club Rafi + E arcade", [(50.0, -10.5), (37.1, -1.0), (37.1, 4.0), (40.9, 6.8),
                                                       (40.9, 29.3), (37.0, 29.3), (31.0, 31.0), (29.0, 31.5),
                                                       (29.0, 51.6), A_END], 0),
    ("T  -> A  via Simtat Beit HaBad + corridor", [(50.0, -10.5), (65.0, -2.0), (65.0, 46.8), (62.5, 46.8),
                                                  (42.3, 51.0), A_END], 0),
    # v1.7: every B route ends at the terrace in front of the Romano doors, (16.5, 54.0) (site B moved west with
    # the room; the v1.6 routes ended at (20.0, 52.5) / (29.0, 52.5) / (16.0, 53.5))
    ("T  -> B  via gate + SW stair", [(50.0, -10.5), (27.0, -2.0), (22.7, 7.5), (19.6, 8.1), (16.2, 8.1),
                                      (13.4, 8.1), (13.4, 10.4), (17.5, 10.4), (17.5, 12.2), (17.5, 51.5),
                                      (16.5, 54.0)], 7.3),
    ("T  -> B  via Simtat + NE stair", [(50.0, -10.5), (65.0, -2.0), (65.0, 46.8), (62.5, 46.8),
                                        (42.3, 50.7), (36.0, 51.8), (29.0, 51.8), (29.0, 46.4), *NE_STAIR_PATH,
                                        (16.5, 54.0)], 4.2),
    ("T  -> B  via gate + Romano stair", [(50.0, -10.5), (27.0, -2.0), (22.7, 7.5), (22.7, 12.5), (17.3, 14.0),
                                          (17.3, 50.5), (16.0, 50.5), (13.3, 49.4), (10.5, 49.4), (10.5, 51.7),
                                          (12.67, 51.7), (16.5, 54.0)], 3.75),
    ("CT -> A  via north passage", [(13.0, 78.0), (25.0, 66.0), (25.0, 56.0), (26.5, 53.2), (30.5, 52.0), A_END], 0),
    ("CT -> A  via Jazz Kissa + west corridor", [(13.0, 78.0), (6.6, 69.0), (6.6, 64.5), (13.8, 56.0), (13.8, 54.5),
                                                (29.5, 53.0), A_END], 0),
    ("CT -> B  via Jazz Kissa + Romano stair", [(13.0, 78.0), (6.6, 69.0), (6.6, 64.5), (13.8, 56.0),
                                                (13.8, 54.5), (16.8, 54.5), (16.8, 50.5), (16.0, 50.5),
                                                (13.3, 49.4), (10.5, 49.4), (10.5, 51.7), (12.67, 51.7),
                                                (16.5, 54.0)], 3.75),
    ("CT -> B  via north passage + Romano stair", [(13.0, 78.0), (25.0, 66.0), (25.0, 56.0), (17.2, 52.0),
                                                   (16.0, 50.5), (13.3, 49.4), (10.5, 49.4), (10.5, 51.7),
                                                   (12.67, 51.7), (16.5, 54.0)], 3.75),
    ("CT -> B  via north passage + NE stair", [(13.0, 78.0), (25.0, 66.0), (25.0, 56.0), (28.8, 51.0),
                                               (29.0, 46.4), *NE_STAIR_PATH, (16.5, 54.0)], 4.2),
    # v1.11: rotation between the sites (same time both ways by this method)
    ("A <-> B  via NE stair + terrace", [A_END, (29.0, 51.8), (29.0, 46.4), *NE_STAIR_PATH, (16.5, 54.0)], 4.2),
    ("A <-> B  via north strip + Romano stair", [A_END, (29.5, 52.5), (17.2, 52.0), (16.0, 50.5), (13.3, 49.4),
                                                (10.5, 49.4), (10.5, 51.7), (12.67, 51.7), (16.5, 54.0)], 3.75),
]


# --------------------------------------------------------------------------------------------
# REAL profile (TEDER_PROFILE=real; engine-neutral glTF export, docs/export.md). Never active for the game map.
# Only GAME-tagged values that are pure gameplay widening / compression and cheap to revert; layout inventions
# (routes, rooms, dead ends, spawn areas) stay as they are.
# --------------------------------------------------------------------------------------------
if PROFILE == "real":
    GRID = 1                       # 2 cm snap instead of 1/6 m (8 u)
    # stairs (PLAN flights 1.33-1.41 m wide, ~30 cm treads, 16.8 cm risers -> 25 risers per 4.20 m storey)
    STAIR_RISER_MAX_U = 0.170 * SCALE      # -> ceil(4.20 / 0.170) = 25 risers of 0.168 m
    STAIR_TREAD_U = 14                     # 0.29 m (integer units)
    STAIR_FLIGHT_W_U = 66                  # 1.375 m; the rest of each core's width goes into the wall between
                                           #   the flights (the cores keep their game-map outline)
    STAIR_ENTRY_U = 112
    for _c in STAIR_CORES:
        _c["entry_u"] = 112                # shorter open zone at the door face (the real flights are longer)
        _c.pop("top_block_u", None)        # bot-navigation fix, not a real feature
    NE_ENTRY_RISER_U = 8                   # NE stair door tunnel: ~6 real risers (site 089-091) instead of 3 x 16 u
    NE_ENTRY_TREAD_U = 10
    ROMANO_STAIR = dict(risers_per_flight=8, tread_u=10)   # 3 x 8 risers of ~0.17 m (game map: 3 x 4 x 0.33 m)
    # round things: true curves
    GALLERY_VOID["segs"] = 16              # 32 segments per arched end (game map: 6)
    COLUMN_SEGS = 28                       # columns = 28-sided cylinders (game map: hexagons)
    COLUMN_MIN_U = 0
    # gallery planters: real ~0.25 m troughs along the rail (the game map's 0.5 x 0.75 m boxes are cover)
    PLANTER = dict(len=1.4, depth=0.3, h=0.35)
