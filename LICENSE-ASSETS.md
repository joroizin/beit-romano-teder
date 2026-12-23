# Licence of the model, the map and the textures

| What | Licence |
|---|---|
| Code: `src/`, `tools/`, `build.sh` | [MIT](LICENSE) |
| The 3D model (`.glb`), `maps/`, `textures/`, `docs/` | [Creative Commons Attribution 4.0](LICENSE-CC-BY-4.0.txt), except the artwork below |
| The compiled game map (`de_teder.bsp`) | The same, and it must stay free of charge (see below) |
| `tools/export/viewer/vendor/three/` | three.js, MIT, its own licence file |

Credit line for CC BY:

> Beit Romano / Teder 3D model by Jonathan Roizin and Rom Ashkenazi, CC BY 4.0. Contains data © OpenStreetMap contributors.

## Artwork and signs that are not ours

This is a real place, so some textures show things other people made. **Our licence covers our photographs and our
work on them. It gives you no rights in the artwork, names or logos they show.** Those stay with their owners.

| What | Textures (examples) |
|---|---|
| Film posters | `br_film79`, `br_posters1`, `br_poster_ar` |
| Gig and event posters | `br_posters2`, `br_posters3`, `br_pinkpost`, `br_stairpost`, `br_col_posters`, `br_se_sign`, `br_studio`, `br_blkdoor`, `br_wc_bdoor`, `br_door_graf`, `br_g_part`, `br_g_peddoor`, `br_p_leafb`, `br_p_leafw` |
| Exhibition wall text | `br_ybox_vinyl` |
| Record sleeves and prints | `br_vinylwall`, `br_shopglass`, `br_gal_win`, `br_backbar`, `br_nuw_back`, `br_sf_cafe`, `br_sf_records` |
| Graffiti, murals, stickers | `br_mural`, `br_g_*`, `br_graf_*`, `br_shutter_*`, `br_yardgraf`, `br_wcdoor`, `br_cor_cab`, `br_firebox` |
| Venue and shop names, logos | `br_rom_*`, `br_sign_*`, `br_sg_*`, `br_sf_*`, `br_op_*`, `br_tederfm*`, `{br_pizzasign`, `br_ac` |

The list is a guide, not complete. If you build something commercial, or something the owners may not want to be part
of, ask them or swap those textures first. One command does it: [docs/textures.md](docs/textures.md#replace-a-texture).

If something of yours is shown here and you want it removed, open an issue.

## Why the compiled map must stay free

`de_teder.bsp` is built with SDHLT, a compiler that contains code by Valve. Its terms allow use only for "non-commercial
enhancements to products from Valve LLC". So share the `.bsp` freely, but do not sell it. The `.map` source, the
textures and the `.glb` are not made with that compiler and do not have this limit.

The map uses a few files that come with the game (a sky, a fire sprite, a fire sound, a character model). It only
names them. They are not in this repository.
