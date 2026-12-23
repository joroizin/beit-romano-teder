#!/usr/bin/env python3
"""Lightmap post-processing: denoise (Intel Open Image Denoise from the Blender bundle), fill the gutters,
encode to 8-bit PNG. docs/export.md "Baked lighting".

    .venv/bin/python tools/export/lightmap_post.py LAYOUT.json BAKEDIR [--scale 4] [--no-denoise]

Reads BAKEDIR/raw/lightmap_<k>.npy (+ bake_info.json) written by bake_lightmaps.py, writes
BAKEDIR/lightmap_<k>.png + BAKEDIR/lightmap.json (what export_gltf.py --lightmaps embeds).

ENCODING ("srgb8_scaled"): texel = sRGB transfer( clamp(L / scale, 0, 1) ), 8-bit RGB, L = linear irradiance
multiplier (shaded colour = base colour x L; 1.0 = lit like a white surface under a uniform white sky of
radiance 1). Decode: L = srgb_to_linear(texel) x scale. In three.js: texture.colorSpace = SRGBColorSpace,
material.lightMapIntensity = scale x PI (three.js divides lightmaps by PI).
"""
import argparse
import ctypes
import json
import os
import time

import numpy as np
from PIL import Image

OIDN_LIB = "/Applications/Blender.app/Contents/Resources/lib/libOpenImageDenoise.dylib"

ap = argparse.ArgumentParser()
ap.add_argument("layout")
ap.add_argument("bakedir")
ap.add_argument("--scale", type=float, default=2.5, help="encoding range: stored 1.0 = L of this value")
ap.add_argument("--no-denoise", action="store_true")
ap.add_argument("--oidn", default=os.environ.get("OIDN_LIB", OIDN_LIB))
A = ap.parse_args()


def oidn_denoise(color, normal=None, albedo=None, kind=b"RT"):
    """color: H x W x 3 float32 (HDR). Returns the denoised copy (OIDN 'RT' filter, hdr, CPU device; Blender's
    OIDN build has no weights for the 'RTLightmap' filter). normal needs albedo too."""
    lib = ctypes.CDLL(A.oidn)
    lib.oidnNewDevice.restype = ctypes.c_void_p
    lib.oidnNewDevice.argtypes = [ctypes.c_int]
    lib.oidnCommitDevice.argtypes = [ctypes.c_void_p]
    lib.oidnNewFilter.restype = ctypes.c_void_p
    lib.oidnNewFilter.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.oidnSetSharedFilterImage.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int,
                                             ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
                                             ctypes.c_size_t]
    lib.oidnSetFilterBool.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_bool]
    lib.oidnSetFilterInt.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    lib.oidnCommitFilter.argtypes = [ctypes.c_void_p]
    lib.oidnExecuteFilter.argtypes = [ctypes.c_void_p]
    lib.oidnGetDeviceError.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_char_p)]
    lib.oidnGetDeviceError.restype = ctypes.c_int
    lib.oidnReleaseFilter.argtypes = [ctypes.c_void_p]
    lib.oidnReleaseDevice.argtypes = [ctypes.c_void_p]
    dev = lib.oidnNewDevice(1)                      # OIDN_DEVICE_TYPE_CPU (host memory images)
    lib.oidnCommitDevice(dev)

    def check(where):
        msg = ctypes.c_char_p()
        if lib.oidnGetDeviceError(dev, ctypes.byref(msg)):
            raise SystemExit("OIDN %s: %s" % (where, msg.value))

    check("device")
    h, w, _ = color.shape
    out = np.empty_like(color)
    flt = lib.oidnNewFilter(dev, kind)
    keep = []

    def img(name, arr):
        arr = np.ascontiguousarray(arr, dtype=np.float32)
        keep.append(arr)
        lib.oidnSetSharedFilterImage(flt, name, arr.ctypes.data, 3, w, h, 0, 12, 12 * w)   # OIDN_FORMAT_FLOAT3

    img(b"color", color)
    if albedo is not None:
        img(b"albedo", albedo)
    if normal is not None:
        img(b"normal", normal)
    keep.append(out)
    lib.oidnSetSharedFilterImage(flt, b"output", out.ctypes.data, 3, w, h, 0, 12, 12 * w)
    if kind == b"RT":
        lib.oidnSetFilterBool(flt, b"hdr", True)
        lib.oidnSetFilterBool(flt, b"cleanAux", True)
    lib.oidnSetFilterInt(flt, b"quality", 6)        # OIDN_QUALITY_HIGH
    lib.oidnCommitFilter(flt)
    check("filter")
    lib.oidnExecuteFilter(flt)
    check("execute")
    lib.oidnReleaseFilter(flt)
    lib.oidnReleaseDevice(dev)
    return out


def chart_aux(layout, k, shape, res):
    """Normal aux image (each chart's padded rect painted with its plane normal) + chart-id map."""
    h, w = shape
    nrm = np.zeros((h, w, 3), np.float32)
    cid = np.full((h, w), -1, np.int32)
    for i, c in enumerate(layout["charts"]):
        if c[0] != k:
            continue
        x0, y0 = int(c[1] * res), int(c[2] * res)
        x1, y1 = int(round((c[1] + c[3]) * res)), int(round((c[2] + c[4]) * res))
        nrm[y0:y1, x0:x1] = c[5]
        cid[y0:y1, x0:x1] = i
    return nrm, cid


def fill_unbaked(rgb, baked, cid, iters=12):
    """Grow baked pixels into unbaked pixels of the SAME chart (never across charts), a few px."""
    rgb = rgb.copy()
    have = baked.copy()
    for _ in range(iters):
        acc = np.zeros_like(rgb)
        cnt = np.zeros(have.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            sh = np.roll(have, (dy, dx), axis=(0, 1))
            same = np.roll(cid, (dy, dx), axis=(0, 1)) == cid
            m = sh & same & ~have
            acc[m] += np.roll(rgb, (dy, dx), axis=(0, 1))[m]
            cnt[m] += 1
        new = cnt > 0
        if not new.any():
            break
        rgb[new] = acc[new] / cnt[new][:, None]
        have |= new
    return rgb, have


def srgb_oetf(x):
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 0.0031308), 1 / 2.4) - 0.055)


def main():
    t0 = time.time()
    layout = json.load(open(A.layout))
    info = json.load(open(os.path.join(A.bakedir, "raw", "bake_info.json")))
    if info["layout_hash"] != layout["hash"]:
        raise SystemExit("bake (%s) and layout (%s) do not match" % (info["layout_hash"], layout["hash"]))
    res = info["res"]
    atl = []
    rng = np.random.default_rng(1)
    stats = []
    for k, fn in enumerate(info["files"]):
        px = np.load(os.path.join(A.bakedir, "raw", fn)).astype(np.float32)
        h, w = px.shape[:2]
        rgb = np.nan_to_num(px[..., :3], nan=0.0, posinf=0.0, neginf=0.0).clip(0, None)
        # Cycles writes the material alpha into the bake's alpha (RGB is NOT premultiplied): glass = 0.27, alpha
        # cards 0 where cut out (RGB 0 there). Valid lighting = alpha > 0; the rest is filled from the same chart.
        baked = px[..., 3] > 1e-3
        nrm, cid = chart_aux(layout, k, (h, w), res)
        rgb, have = fill_unbaked(rgb, baked, cid)
        fallback = float(np.median(rgb[baked])) if baked.any() else 0.5
        empty_charts = len(set(np.unique(cid[cid >= 0]).tolist()) - set(np.unique(cid[have & (cid >= 0)]).tolist()))
        rgb[~have] = fallback                  # charts with no valid texel at all (fully cut-out card faces)
        t1 = time.time()
        if not A.no_denoise:
            # aux: white albedo (the bake is lighting only) + each chart's plane normal (keeps chart borders)
            rgb = oidn_denoise(rgb, normal=nrm, albedo=np.ones_like(rgb)).clip(0, None)
        t_dn = time.time() - t1
        q = rgb[baked]
        st = dict(atlas=k, size=[w, h], baked_pct=round(100.0 * baked.mean(), 1), mean=round(float(q.mean()), 4),
                  p50=round(float(np.median(q)), 4), p99=round(float(np.percentile(q, 99)), 3),
                  p999=round(float(np.percentile(q, 99.9)), 3), charts_without_texels=empty_charts, clipped_pct=round(100.0 * float((q > A.scale).any(
                      axis=1).mean()), 3), denoise_s=round(t_dn, 1))
        stats.append(st)
        print(st)
        enc = srgb_oetf(np.clip(rgb / A.scale, 0.0, 1.0)) * 255.0
        enc += rng.uniform(-0.5, 0.5, enc.shape).astype(np.float32)          # dither: no banding in dark rooms
        enc = np.clip(np.round(enc), 0, 255).astype(np.uint8)
        out = "lightmap_%d.png" % k
        Image.fromarray(enc, "RGB").save(os.path.join(A.bakedir, out), optimize=True)
        atl.append(dict(file=out, w=w, h=h, bytes=os.path.getsize(os.path.join(A.bakedir, out))))
    meta = dict(layout_hash=layout["hash"], encoding="srgb8_scaled", scale=A.scale, texCoord=1,
                decode="linear = srgb_to_linear(texel.rgb) * scale; shaded = baseColor * linear",
                atlases=atl, bake=info, denoised=not A.no_denoise, stats=stats)
    json.dump(meta, open(os.path.join(A.bakedir, "lightmap.json"), "w"), indent=1)
    print("wrote %s/lightmap.json (%d atlases, %.1f MB) in %.1f s" % (
        A.bakedir, len(atl), sum(a["bytes"] for a in atl) / 1e6, time.time() - t0))


if __name__ == "__main__":
    main()
