# The building and how it was measured

Beit Romano, Derech Yafo 9, Tel Aviv-Yafo. Built in 1947, four storeys around one long courtyard, with a partial fifth
storey on the street side. The model shows its state in late 2026.

## Coordinates

All positions in `src/spec.py` are real metres:

- Origin: south-west corner of the plot (block 7421, parcel 9) on the Jaffa Road building line.
- **x** runs east along Jaffa Road, **y** runs north towards the park, **z** is up, with 0 at courtyard level.
- The building is rotated: "north" here is compass bearing 342°.
- Main gate: 32.060388 N, 34.769456 E, about 14.8 m above sea level.

## Where each number comes from

| Tag in `spec.py` | Source | Accuracy |
|---|---|---|
| `PLAN` | 1:100 plan of 2025 from the municipal building file | 0.1–0.5 m |
| `PHOTO` | Measured from photos, scaled by the plan | 0.3–1 m |
| `GIS` | Tel Aviv-Yafo municipal map data | 1 m |
| `OSM` | OpenStreetMap | 1–2 m |
| `EST` | Estimate | 1–3 m |
| `GAME` | Chosen for gameplay, not real | – |

This is a model for games and visualisation. **Do not use it for construction, safety or evacuation planning.**

## Main dimensions

| Part | Metres |
|---|---|
| Courtyard, between shop fronts | 14.1 wide |
| Opening above the courtyard at first-floor level | 8.6 × 38.7, with rounded ends |
| Column spacing | 3.95 |
| Column diameter | 0.375 |
| First floor level | +4.20 |
| Second, third floor, roof | +7.50, +10.80, +14.10 |
| Gate passage | 6.95 wide, 3.9 high |
| Passage to the park | 3.2 wide |
| Stairs | 25 steps of 16.8 cm per storey, 1.375 wide |

## What is certain and what is not

- **Good:** courtyard, columns, gallery, gate, stair positions, floor levels, north and east passages.
- **Fair:** upper floors, parapets, beams, canopy, window rhythm, shop fronts.
- **Estimated:** exact size of the north-east stair, some room interiors, the east end of the north facade (up to 2 m off),
  street widths.
- **Simplified:** the Romano stair has three flights; the real one has four and is less steep. Parts that stand at a slight
  angle were straightened.
- **Invented:** the back route through the Jaffa Road shop and service corridor, the dead end of the lane, the positions of
  movable furniture.
- **Mirrored:** the south-west and south-east stairs and their graffiti.
