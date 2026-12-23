"""Blender (Cycles) lightmap bake of the export's stage .glb (headless). docs/export.md "Baked lighting".

    /Applications/Blender.app/Contents/MacOS/Blender -b -P tools/export/bake_lightmaps.py -- \
        STAGE.glb LAYOUT.json OUTDIR [--samples 256] [--res 1.0] [--sun 3.2] [--sky 0.55] [--lamps 1.0]
        [--emit 1.0] [--cpu]

STAGE.glb = export_gltf.py --uv2 output (TEXCOORD_1 = lightmap UVs, one material per texture + atlas; the material
-> atlas table is LAYOUT.json["materials"]). Lighting rebuilt in Cycles:
  * sun   = the file's KHR directional light (direction kept), strength --sun (Blender W/m^2), 0.6 deg disc;
  * sky   = world gradient (ground / horizon / zenith colours) x --sky;
  * lamps = the 213 KHR point lights, Blender W = cd value x LAMP_W_PER_CD x --lamps, split into a downward
            180 deg spot (1 - --lamp-up) + an omni (--lamp-up, ceiling glow), --lamp-radius 0.2 m;
  * emissive materials (bulbs, neon, signs, light boxes) emit as imported (x --emit).
Bake = DIFFUSE, direct + indirect, colour OFF (= irradiance multiplier: shaded colour = base colour x value),
margin = the layout's gutter (EXTEND). Alpha-masked materials cut shadows; BLEND glass lets light through.
Output: OUTDIR/raw/lightmap_<k>.npy (float16 H x W x 4, row 0 = TOP = glTF v 0; alpha = 1 where baked) +
OUTDIR/raw/bake_info.json. --res 0.25 bakes quarter-size test images (same UVs).
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
GLB, LAYOUT, OUT = argv[0], argv[1], argv[2]


def opt(name, default, cast=float):
    if name in argv:
        return cast(argv[argv.index(name) + 1])
    return default


SAMPLES = opt("--samples", 256, int)
RES = opt("--res", 1.0)
SUN = opt("--sun", 3.2)
SKY = opt("--sky", 0.55)
LAMPS = opt("--lamps", 1.3)
EMIT = opt("--emit", 1.0)
CPU = "--cpu" in argv
LAMP_W_PER_CD = 9.0          # same factor as the Eevee previews (12.5 cd room lamp -> ~110 W)
LAMP_UP = opt("--lamp-up", 0.15)          # share of each lamp kept omni (ceiling glow); the rest = downward spot
LAMP_R = opt("--lamp-radius", 0.2)
SKY_RAMP = [(0.0, (0.30, 0.28, 0.25)),      # straight down (ground bounce colour of the world)
            (0.47, (0.62, 0.64, 0.66)),
            (0.52, (0.92, 0.95, 1.00)),     # horizon
            (1.0, (0.42, 0.60, 0.95))]      # zenith

t_start = time.time()
layout = json.load(open(LAYOUT))
os.makedirs(os.path.join(OUT, "raw"), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.abspath(GLB), export_import_convert_lighting_mode="RAW",
                          import_shading="FLAT")
# drop the collision scene (+ its objects)
for sc in list(bpy.data.scenes):
    if sc.name == "collision":
        for ob in list(sc.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.scenes.remove(sc)
for ob in list(bpy.data.objects):
    if ob.name.endswith("-colonly") or ob.name == "collision":
        bpy.data.objects.remove(ob, do_unlink=True)
scn = bpy.context.scene
print("scene:", scn.name, [s.name for s in bpy.data.scenes])
vl = bpy.context.view_layer
t_import = time.time() - t_start

# ---------------------------------------------------------------- render device
scn.render.engine = "CYCLES"
cy = scn.cycles
if not CPU:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type != "CPU"
    cy.device = "GPU"
    print("devices:", [(d.name, d.type, d.use) for d in prefs.devices])
cy.samples = SAMPLES
cy.use_denoising = False
cy.max_bounces = 8
cy.diffuse_bounces = 5
cy.glossy_bounces = 1
cy.transmission_bounces = 4
cy.transparent_max_bounces = 32
cy.sample_clamp_direct = 0.0
cy.sample_clamp_indirect = 6.0
cy.caustics_reflective = False
cy.caustics_refractive = False
try:
    cy.use_light_tree = True
except Exception:
    pass

# ---------------------------------------------------------------- world sky
world = bpy.data.worlds.new("sky")
scn.world = world
world.use_nodes = True
nt = world.node_tree
bg = nt.nodes.get("Background")
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
mr = nt.nodes.new("ShaderNodeMapRange")
mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = -1.0, 1.0
ramp = nt.nodes.new("ShaderNodeValToRGB")
els = ramp.color_ramp.elements
while len(els) > 1:
    els.remove(els[-1])
els[0].position, els[0].color = SKY_RAMP[0][0], SKY_RAMP[0][1] + (1.0,)
for pos, col in SKY_RAMP[1:]:
    e = els.new(pos)
    e.color = col + (1.0,)
nt.links.new(tc.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = SKY

# ---------------------------------------------------------------- lights
n_pt = 0
for ob in list(scn.objects):
    if ob.type != "LIGHT":
        continue
    L = ob.data
    if L.type == "SUN":
        L.energy = SUN
        L.angle = math.radians(0.6)
        L.use_shadow = True
    else:
        n_pt += 1
        w = L.energy * LAMP_W_PER_CD * LAMPS
        # the lamps hang 0.42 m under the ceilings: as bare points they burn hot spots into the ceiling. Real
        # fixtures throw most light down -> a downward 180 deg spot (same intensity below as the point) + a weak
        # omni copy for the ceiling glow. 0.2 m radius: soft shadows of cords / pendants next to the lamp.
        L.energy = w * LAMP_UP
        L.shadow_soft_size = LAMP_R
        L.use_shadow = True
        sd = bpy.data.lights.new(ob.name + "_down", "SPOT")
        sd.energy = w * (1.0 - LAMP_UP)
        sd.color = L.color
        sd.spot_size = math.radians(180.0)
        sd.spot_blend = 0.25
        sd.shadow_soft_size = LAMP_R
        so = bpy.data.objects.new(ob.name + "_down", sd)
        so.rotation_mode = "XYZ"
        so.location = ob.matrix_world.translation
        so.rotation_euler = (0.0, 0.0, 0.0)          # spot points along its -Z = straight down
        scn.collection.objects.link(so)

# ---------------------------------------------------------------- materials: emission scale + bake target nodes
H_full = [a["h"] for a in layout["atlases"]]
W_full = [a["w"] for a in layout["atlases"]]
imgs = []
for k in range(len(layout["atlases"])):
    w, h = max(16, int(round(W_full[k] * RES))), max(16, int(round(H_full[k] * RES)))
    im = bpy.data.images.new("lightmap_%d" % k, w, h, alpha=True, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    im.generated_color = (0.0, 0.0, 0.0, 0.0)
    imgs.append(im)
mat_atlas = layout["materials"]
missing = []
for mat in bpy.data.materials:
    if not mat.node_tree:
        continue
    base = mat.name
    if base not in mat_atlas and "." in base and base.rsplit(".", 1)[1].isdigit():
        base = base.rsplit(".", 1)[0]
    if base not in mat_atlas:
        missing.append(mat.name)
        continue
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED" and EMIT != 1.0:
            n.inputs["Emission Strength"].default_value *= EMIT
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.name = node.label = "lightmap_target"
    node.image = imgs[mat_atlas[base]]
    node.interpolation = "Closest"
    for n in mat.node_tree.nodes:
        n.select = False
    node.select = True
    mat.node_tree.nodes.active = node
if missing:
    print("WARN: materials without atlas:", missing[:20], len(missing))

# ---------------------------------------------------------------- objects: lightmap UV active for the bake
meshes = [ob for ob in vl.objects if ob.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
# one object: Cycles bakes object by object (a scene sync each); joined = one pass. Transforms are applied by join.
for ob in meshes:
    ob.select_set(True)
vl.objects.active = meshes[0]
bpy.ops.object.join()
meshes = [ob for ob in vl.objects if ob.type == "MESH"]
print("joined into %d object(s): %d polygons" % (len(meshes), sum(len(o.data.polygons) for o in meshes)))
bpy.ops.object.select_all(action="DESELECT")
no_uv2 = []
for ob in meshes:
    uvs = ob.data.uv_layers
    if len(uvs) < 2:
        no_uv2.append(ob.name)
        continue
    uvs[0].active_render = True          # base colour / alpha textures read TEXCOORD_0
    uvs.active_index = 1                 # the bake rasterises the ACTIVE uv map = TEXCOORD_1
    ob.select_set(True)
if no_uv2:
    print("WARN: meshes without a 2nd UV map (not baked):", no_uv2)
vl.objects.active = [ob for ob in meshes if ob.select_get()][0]

bk = scn.render.bake
bk.use_pass_direct = True
bk.use_pass_indirect = True
bk.use_pass_color = False
bk.margin = max(1, int(round((layout["pad_px"] + 1) * RES)))
bk.margin_type = "EXTEND"
bk.target = "IMAGE_TEXTURES"
bk.use_clear = True
bk.use_selected_to_active = False

print("bake: %d objects, %d lamps, %d atlases %s, samples %d, sun %.2f sky %.2f lamps x%.2f" % (
    len([o for o in meshes if o.select_get()]), n_pt, len(imgs), [tuple(i.size) for i in imgs], SAMPLES, SUN, SKY,
    LAMPS))
t0 = time.time()
bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, margin=bk.margin, margin_type="EXTEND",
                    use_clear=True, target="IMAGE_TEXTURES")
t_bake = time.time() - t0
print("baked in %.1f s" % t_bake)

files = []
for k, im in enumerate(imgs):
    w, h = im.size
    px = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)[::-1]            # Blender row 0 = bottom -> row 0 = top (glTF v = 0)
    fn = "lightmap_%d.npy" % k
    np.save(os.path.join(OUT, "raw", fn), px.astype(np.float16))
    files.append(fn)
    lum = px[..., :3][px[..., 3] > 0.5]
    print("atlas %d: %dx%d, baked px %.1f%%, mean %.3f, p50 %.3f, p99 %.3f, max %.2f" % (
        k, w, h, 100.0 * len(lum) / (w * h), lum.mean(), np.median(lum), np.percentile(lum, 99), lum.max()))

info = dict(glb=os.path.relpath(GLB), layout_hash=layout["hash"], files=files, res=RES, samples=SAMPLES,
            sun_w_m2=SUN, sky_strength=SKY, sky_ramp=SKY_RAMP, lamp_w_per_cd=LAMP_W_PER_CD * LAMPS, emit=EMIT,
            device="CPU" if CPU else "GPU (Metal)", seconds=dict(import_=round(t_import, 1), bake=round(t_bake, 1),
                                                                 total=round(time.time() - t_start, 1)),
            blender=bpy.app.version_string)
json.dump(info, open(os.path.join(OUT, "raw", "bake_info.json"), "w"), indent=1)
print("wrote", OUT, "in %.1f s" % (time.time() - t_start))
