#!/usr/bin/env python3
"""de_teder photo-texture pipeline.

  .venv/bin/python tools/textures/make_textures.py            # build all -> textures/teder.wad
  .venv/bin/python tools/textures/make_textures.py --only br_asphalt,br_plaster_w   # subset (no WAD written)
  .venv/bin/python tools/textures/make_textures.py --check    # re-parse + validate textures/teder.wad

Manifest: textures/textures.json (format documented in docs/textures.md).
Outputs: textures/src/<name>.png (pre-quantized RGB/RGBA), textures/teder.wad (WAD3),
         textures/texinfo.json (sizes + recommended scale at 48 u/m), textures/contact_sheet.png.
"""
import argparse
import json
import math
import os
import sys
import time
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wad3  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEX_DIR = os.path.join(ROOT, "textures")
MANIFEST = os.path.join(TEX_DIR, "textures.json")
SRC_DIR = os.path.join(TEX_DIR, "src")
WAD_PATH = os.path.join(TEX_DIR, "teder.wad")

Image.MAX_IMAGE_PIXELS = None


# ----------------------------------------------------------------------------- helpers

def name_seed(name, mod):
    """Stable per-texture seed (the built-in hash() of a str changes with every interpreter run, which made
    each full rebuild re-roll the noise of every texture that uses `fill` noise or a blended tile seam)."""
    return zlib.crc32(name.encode("utf-8")) % mod


def hex2rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32) / 255.0


def lum(rgb):
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 + 1e-9), 0, 1)
    return t * t * (3 - 2 * t)


def to_pil(a):
    """float array HxWx{3,4} 0..1 -> PIL"""
    a = np.clip(a * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(a, "RGBA" if a.shape[2] == 4 else "RGB")


def from_pil(im):
    return np.asarray(im, dtype=np.float32) / 255.0


def blur(a, radius, wrap=False):
    """gaussian blur of float array (HxW or HxWxC) via PIL per channel (mode F)."""
    if radius <= 0:
        return a
    a = np.asarray(a, dtype=np.float32)
    # gaussian ~ 3 box passes; box width from sigma
    w = int(round(math.sqrt(12 * radius * radius / 3 + 1)))
    w = max(1, w | 1)
    r = w // 2

    def box(x, axis):
        n = x.shape[axis]
        rr = min(r, n - 1)
        if rr <= 0:
            return x
        pad = [(0, 0)] * x.ndim
        pad[axis] = (rr + 1, rr)
        xp = np.pad(x, pad, mode="wrap" if wrap else ("reflect" if n > rr + 1 else "edge"))
        c = np.cumsum(xp, axis=axis, dtype=np.float64)
        hi = np.take(c, np.arange(2 * rr + 1, 2 * rr + 1 + n), axis=axis)
        lo = np.take(c, np.arange(0, n), axis=axis)
        return ((hi - lo) / (2 * rr + 1)).astype(np.float32)

    for _ in range(3):
        a = box(a, 0)
        a = box(a, 1)
    return a


def value_noise(h, w, cell, seed=0):
    """smooth value noise in 0..1, feature size ~cell px."""
    rng = np.random.default_rng(seed)
    gh, gw = int(math.ceil(h / cell)) + 2, int(math.ceil(w / cell)) + 2
    g = rng.random((gh, gw)).astype(np.float32)
    im = Image.fromarray(g, "F").resize((int(gw * cell), int(gh * cell)), Image.BICUBIC)
    return np.clip(np.asarray(im)[:h, :w], 0, 1)


def value_noise_wrap(h, w, cell, seed=0, wrap_x=True, wrap_y=True):
    """value_noise with the same random grid, made periodic (period w x h) on the wrap axes: the first
    round(w / cell) grid columns (rows) are repeated. Hi-res mode, tiling textures without overlap blend."""
    rng = np.random.default_rng(seed)
    gh, gw = int(math.ceil(h / cell)) + 2, int(math.ceil(w / cell)) + 2
    g = rng.random((gh, gw)).astype(np.float32)
    nx = max(1, int(round(w / cell))) if wrap_x else gw
    ny = max(1, int(round(h / cell))) if wrap_y else gh
    g = g[:ny, :nx]
    big = np.tile(g, (3 if wrap_y else 1, 3 if wrap_x else 1))
    W3 = w * 3 if wrap_x else int(gw * cell)
    H3 = h * 3 if wrap_y else int(gh * cell)
    im = np.asarray(Image.fromarray(big, "F").resize((W3, H3), Image.BICUBIC))
    oy, ox = (h if wrap_y else 0), (w if wrap_x else 0)
    return np.clip(im[oy:oy + h, ox:ox + w], 0, 1)


def periodic_noise(h, w, cell, seed=0, octaves=3, min_cell=1):
    """tileable fractal value noise 0..1 (period = w x h). cell = px or (cx, cy).
    min_cell: stop adding octaves below this cell size in px (hi-res mode passes its pixel scale, so the
    octave count stays the one of the WAD-size texture)."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32); tot = 0.0; amp = 1.0
    cx, cy = (cell, cell) if np.isscalar(cell) else cell
    for o in range(octaves):
        nw, nh = max(1, int(round(w / cx))), max(1, int(round(h / cy)))
        g = rng.random((nh, nw)).astype(np.float32)
        big = np.tile(g, (3, 3))
        im = Image.fromarray(big, "F").resize((w * 3, h * 3), Image.BICUBIC)
        acc += np.asarray(im)[h:2 * h, w:2 * w] * amp
        tot += amp; amp *= 0.5; cx /= 2; cy /= 2
        if min(cx, cy) < min_cell:
            break
    return np.clip(acc / tot, 0, 1)


CHIP_MIN_R = float(os.environ.get("TEDER_CHIP_MIN_R", 1.0))  # hi-res: min chip radius in WAD work px


def _sc(v, ps):
    """scale a parameter given in WAD-size work pixels to the current work resolution (ps = 1: untouched)."""
    return v if ps == 1 else v * ps


def _sci(v, ps):
    """integer pixel parameter (filter half-sizes, line widths)."""
    return v if ps == 1 else max(1, int(round(v * ps)))


def _odd(k, ps):
    """odd filter size (median)."""
    return k if ps == 1 else max(3, int(round(k * ps)) | 1)


def bleed_rgb(rgb, a, empty, wrap=False):
    """fill the RGB of `empty` pixels from the others, weighted by alpha a (widening blur passes).
    Hi-res mode only: colour under fully transparent pixels, and decontam() of keyed photo layers."""
    rgb = np.asarray(rgb, dtype=np.float32)
    w = (~empty).astype(np.float32) * np.maximum(a, 1e-3)
    out = rgb.copy()
    todo = empty.copy()
    r = 2
    while todo.any() and r <= 4 * max(rgb.shape[:2]):
        acc = blur(rgb * w[..., None], r, wrap)
        ws = blur(w, r, wrap)
        ok = todo & (ws > 1e-5)
        out[ok] = acc[ok] / ws[ok][:, None]
        w = np.where(ok, 1e-3, w)  # filled pixels: weak sources for the next, wider pass
        rgb = np.where(ok[..., None], out, rgb)
        todo &= ~ok
        r *= 2
    if todo.any():
        out[todo] = rgb[~empty].mean(0) if (~empty).any() else 0.5
    return out


def decontam(rgb, a, thr=0.9):
    """keyed photo cut-outs: the semi-transparent edge pixels still carry the background colour (sky, wall),
    which shows as grey / dark fringes once the alpha is kept soft. Their colour is taken from the nearby
    solid pixels instead (hi-res mode only; the WAD keys at alpha 0.5 and never shows them)."""
    solid = a >= thr
    if solid.all() or not solid.any():
        return rgb
    return bleed_rgb(rgb, np.where(solid, 1.0, 0.0).astype(np.float32), ~solid)


def perspective_coeffs(dst, src):
    """coefficients for PIL PERSPECTIVE: maps output (dst) pixel -> input (src) pixel."""
    A, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    return np.linalg.solve(np.array(A, dtype=np.float64), np.array(b, dtype=np.float64)).tolist()


# ----------------------------------------------------------------------------- builder

class Builder:
    def __init__(self, manifest, hires=None):
        """hires: optional {name: [w, h]} output-size override (hi-res export, tools/textures/hires_textures.py).
        Pixel parameters of the manifest (blur radii, feathers, glow, noise cells, min line widths, grout
        anti-aliasing, sharpen radius, key erode/dilate, median sizes) are then scaled by the per-texture factor
        self.pscale[name] = sqrt(w*h / (size_w*size_h)), so the result is a sharper version of the same image.
        Without hires every code path is the WAD one (no scaling)."""
        self.m = manifest
        self.hires = hires or {}
        self.pscale = {}
        self.pxy = {}  # name -> (w / size_w, h / size_h): per-axis hi-res factor (random layouts are drawn at the WAD size)
        self.ups = manifest.get("units_per_m", 48)
        self.ws = manifest.get("work_scale", 2)
        self.photos_dir = os.path.join(ROOT, manifest["photos_dir"])
        self.defs = {t["name"]: t for t in manifest["textures"]}
        self._photos = {}
        self.results = {}  # name -> dict(rgba work-res float, final float)

    # ---- photos
    def photo(self, pid):
        if pid not in self._photos:
            if os.path.exists(os.path.join(ROOT, pid)):
                path = os.path.join(ROOT, pid)
            else:
                pref = "%02d_" % int(pid)
                match = [f for f in os.listdir(self.photos_dir) if f.startswith(pref)]
                assert match, "photo %s not found" % pid
                path = os.path.join(self.photos_dir, match[0])
            im = Image.open(path)
            im.draft("RGB", im.size)
            self._photos[pid] = im.convert("RGB")
        return self._photos[pid]

    def warp(self, pid, quad, out_w, out_h):
        """rectify photo quad (TL,TR,BR,BL in photo px) into out_w x out_h image (float RGB)."""
        im = self.photo(pid)
        q = np.array(quad, dtype=np.float64)
        x0, y0 = np.floor(q.min(0)).astype(int) - 4
        x1, y1 = np.ceil(q.max(0)).astype(int) + 4
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(im.width, x1), min(im.height, y1)
        crop = im.crop((x0, y0, x1, y1))
        q = q - [x0, y0]
        # pre-reduce when the source is much denser than the output (anti-aliasing)
        top = np.linalg.norm(q[1] - q[0]); bot = np.linalg.norm(q[2] - q[3])
        lef = np.linalg.norm(q[3] - q[0]); rig = np.linalg.norm(q[2] - q[1])
        dens = min(min(top, bot) / out_w, min(lef, rig) / out_h)
        f = int(dens // 2)
        if f >= 2:
            crop = crop.reduce(f)
            q = q / f
        dst = [(0, 0), (out_w, 0), (out_w, out_h), (0, out_h)]
        coeffs = perspective_coeffs(dst, [tuple(p) for p in q])
        out = crop.transform((out_w, out_h), Image.PERSPECTIVE, coeffs, Image.BICUBIC)
        return from_pil(out)

    # ---- planes: metric facade/ground planes defined once in manifest["planes"]
    def plane_H(self, name):
        p = self.m["planes"][name]
        w, h = p["real"]
        src = [(0, 0), (w, 0), (w, h), (0, h)]
        # homography plane-metres -> photo px
        A, b = [], []
        for (x, y), (u, v) in zip(src, p["quad"]):
            A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
            A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
        c = np.linalg.solve(np.array(A, float), np.array(b, float))
        return p["photo"], np.append(c, 1).reshape(3, 3)

    def plane_quad(self, name, region):
        pid, H = self.plane_H(name)
        x0, y0, x1, y1 = region
        q = []
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            u, v, w = H @ np.array([x, y, 1.0])
            q.append([u / w, v / w])
        return pid, q

    # ---- geometry
    def size_of(self, t):
        return tuple(self.hires.get(t["name"], t["size"]))

    def ps(self, name):
        return self.pscale.get(name, 1)

    def canvas_geom(self, t):
        W, H = self.size_of(t)
        rw, rh = t["real"]
        tile = t.get("tile", "none")
        ov = t.get("overlap", 0.125)
        ext_x = tile in ("both", "x")
        ext_y = tile in ("both", "y")
        cw = int(round(W * self.ws * (1 + ov if ext_x else 1)))
        ch = int(round(H * self.ws * (1 + ov if ext_y else 1)))
        ppm_x = W * self.ws / rw  # work px per metre
        ppm_y = H * self.ws / rh
        return cw, ch, ppm_x, ppm_y, ext_x, ext_y, ov

    def box_px(self, box, g):
        cw, ch, px, py = g[0], g[1], g[2], g[3]
        if box is None:
            return 0, 0, cw, ch
        x0, y0, x1, y1 = box
        return (int(round(x0 * px)), int(round(y0 * py)), int(round(x1 * px)), int(round(y1 * py)))

    def cs_box(self, L, tname, post=False):
        """width, height in px of a layer box at the WAD size (hi-res mode: to replay random layouts)."""
        t = self.defs[tname]
        W0, H0 = t["size"]
        cw, ch, px, py, ext_x, ext_y, ov = self.canvas_geom(dict(t, name="\0cs"))
        if post:
            cw, ch = W0 * self.ws, H0 * self.ws
        x0, y0, x1, y1 = self.box_px(L.get("box"), (cw, ch, px, py))
        return x1 - x0, y1 - y0

    # ---- adjustments
    def adjust(self, rgb, adj, alpha=None):
        if not adj:
            return rgb
        w = alpha if alpha is not None else None
        if "flatten" in adj:  # remove low-frequency lighting: [radius as fraction of max dim, strength]
            rf, st = adj["flatten"]
            L = lum(rgb)
            r = max(2, rf * max(L.shape))
            B = blur(L, r)
            m = float(np.average(L, weights=w)) if w is not None else float(L.mean())
            gain = (m / np.maximum(B, 1e-3)) ** st
            rgb = rgb * gain[..., None]
        if "wb" in adj:
            rgb = rgb * np.array(adj["wb"], dtype=np.float32)
        if "gray_world" in adj:
            s = adj["gray_world"]
            mean = rgb.reshape(-1, 3).mean(0)
            g = mean.mean() / np.maximum(mean, 1e-4)
            rgb = rgb * (1 + (g - 1) * s)
        if "sat" in adj:
            L = lum(rgb)[..., None]
            rgb = L + (rgb - L) * adj["sat"]
        if "contrast" in adj:
            L = lum(rgb)
            m = float(np.average(L, weights=w)) if w is not None else float(L.mean())
            rgb = m + (rgb - m) * adj["contrast"]
        if "gamma" in adj:
            rgb = np.clip(rgb, 0, None) ** adj["gamma"]
        if "mean" in adj:  # match mean colour (per-channel gain)
            tgt = hex2rgb(adj["mean"])
            flat = rgb.reshape(-1, 3)
            if w is not None:
                cur = (flat * w.reshape(-1, 1)).sum(0) / max(1e-6, w.sum())
            else:
                cur = flat.mean(0)
            s = adj.get("mean_strength", 1.0)
            g = (tgt / np.maximum(cur, 1e-4)) ** s
            rgb = rgb * g
        if "lum" in adj:  # match mean luminance only
            L = lum(rgb)
            m = float(np.average(L, weights=w)) if w is not None else float(L.mean())
            rgb = rgb * (adj["lum"] / max(m, 1e-4))
        if "brightness" in adj:
            rgb = rgb * adj["brightness"]
        if "tint" in adj:  # [hex, amount] blend toward colour (multiplicative keeps detail)
            c, a = adj["tint"]
            c = hex2rgb(c)
            L = lum(rgb)[..., None]
            rgb = rgb * (1 - a) + (L / max(1e-4, float(lum(c[None, None, :])[0, 0]))) * c * a
        return np.clip(rgb, 0, 1)

    def alpha_key(self, rgb, k, ps=1):
        t = k["type"]
        r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        if t == "green":
            v = (2 * g - r - b) / (r + g + b + 0.05)
        elif t == "dark":
            v = -lum(rgb)
        elif t == "bright":
            v = lum(rgb)
        elif t == "sat":
            mx = rgb.max(-1); mn = rgb.min(-1)
            v = (mx - mn) / (mx + 1e-3)
        elif t == "detail":  # local contrast vs blurred background (paint/tags on a plain surface)
            bl = blur(rgb, _sc(k.get("radius", 12), ps))
            v = np.sqrt(((rgb - bl) ** 2).sum(-1))
        elif t == "notsky":  # alpha = not blue sky
            v = np.maximum(r, g) - b
        elif t == "chroma":
            c = hex2rgb(k["color"])
            v = -np.sqrt(((rgb - c) ** 2).sum(-1))
        else:
            raise ValueError(t)
        a = smoothstep(k["lo"], k["hi"], v)
        if k.get("blur"):
            a = blur(a, _sc(k["blur"], ps))
        im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8), "L")
        if k.get("erode"):
            im = im.filter(ImageFilter.MinFilter(_sci(k["erode"], ps) * 2 + 1))
        if k.get("dilate"):
            im = im.filter(ImageFilter.MaxFilter(_sci(k["dilate"], ps) * 2 + 1))
        return np.asarray(im, dtype=np.float32) / 255.0

    # ---- layers
    def render_layer(self, L, canvas, g, tname):
        ps = self.ps(tname)
        x0, y0, x1, y1 = self.box_px(L.get("box"), g)
        bw, bh = x1 - x0, y1 - y0
        if bw <= 0 or bh <= 0:
            return
        alpha = None
        if "photo" in L or "plane" in L:
            if "plane" in L:
                pid, quad = self.plane_quad(L["plane"], L["region"])
                L = dict(L, photo=pid)
            elif "quad" in L:
                quad = L["quad"]
            else:
                rx0, ry0, rx1, ry1 = L["rect"]
                quad = [[rx0, ry0], [rx1, ry0], [rx1, ry1], [rx0, ry1]]
            rgb = self.warp(L["photo"], quad, bw, bh)
            if L.get("flip") in ("x", "xy"):
                rgb = rgb[:, ::-1]
            if L.get("flip") in ("y", "xy"):
                rgb = rgb[::-1]
            if "dewire" in L:  # remove thin wires/cables: replace outliers vs median by the median
                k, thr = L["dewire"]
                med = from_pil(to_pil(rgb).filter(ImageFilter.MedianFilter(_odd(k, ps))))
                dev = np.abs(lum(rgb) - lum(med))
                msk = blur((dev > thr).astype(np.float32), _sc(1.0, ps)) > 0.15
                rgb = np.where(msk[..., None], med, rgb)
            if "alpha_key" in L:
                alpha = self.alpha_key(rgb, L["alpha_key"], ps)
            rgb = self.adjust(rgb, L.get("adjust"), alpha)
            if ps != 1 and alpha is not None:
                rgb = decontam(rgb, alpha)
        elif "ref" in L:
            src = self.build(L["ref"])["work"]
            sd = self.defs[L["ref"]]
            per = L.get("period", sd["real"])  # metres per repeat
            pw, ph = max(1, int(round(per[0] * g[2]))), max(1, int(round(per[1] * g[3])))
            tile_im = to_pil(src).resize((pw, ph), Image.LANCZOS)
            ta = from_pil(tile_im)
            ox, oy = L.get("offset", [0, 0])
            ox, oy = int(round(ox * g[2])), int(round(oy * g[3]))
            yy = (np.arange(bh) + oy) % ph
            xx = (np.arange(bw) + ox) % pw
            arr = ta[yy][:, xx]
            rgb = arr[..., :3]
            if arr.shape[2] == 4:
                alpha = arr[..., 3]
            rgb = self.adjust(rgb, L.get("adjust"), alpha)
        elif "quilt" in L:  # texture synthesis: random feathered patches from a source, wraps (tileable)
            Q = L["quilt"]
            if "plane" in Q:
                pid, quad = self.plane_quad(Q["plane"], Q["region"])
                rw_, rh_ = Q["region"][2] - Q["region"][0], Q["region"][3] - Q["region"][1]
            else:
                pid = Q["photo"]
                quad = Q.get("quad") or [[Q["rect"][0], Q["rect"][1]], [Q["rect"][2], Q["rect"][1]], [Q["rect"][2], Q["rect"][3]], [Q["rect"][0], Q["rect"][3]]]
                rw_, rh_ = Q["real"]
            sw, sh_ = int(rw_ * g[2]), int(rh_ * g[3])
            src = self.warp(pid, quad, sw, sh_)
            if Q.get("dewire"):
                k, thr = Q["dewire"]
                med = from_pil(to_pil(src).filter(ImageFilter.MedianFilter(_odd(k, ps))))
                msk = blur((np.abs(lum(src) - lum(med)) > thr).astype(np.float32), _sc(1.0, ps)) > 0.15
                src = np.where(msk[..., None], med, src)
            src = self.adjust(src, Q.get("adjust", {"flatten": [0.25, 1.0]}))
            pw, ph = int(Q["patch"][0] * g[2]), int(Q["patch"][1] * g[3])
            pw, ph = min(pw, sw), min(ph, sh_)
            stx, sty = max(1, int(pw * 0.6)), max(1, int(ph * 0.6))
            if ps != 1:  # hi-res: draw the patch layout of the WAD-size texture, then scale it (same pattern)
                rx, ry = self.pxy[tname]
                swc, shc = int(rw_ * g[2] / rx), int(rh_ * g[3] / ry)
                pwc, phc = min(int(Q["patch"][0] * g[2] / rx), swc), min(int(Q["patch"][1] * g[3] / ry), shc)
                stxc, styc = max(1, int(pwc * 0.6)), max(1, int(phc * 0.6))
                bwc, bhc = self.cs_box(L, tname, len(g) == 4)
            rng = np.random.default_rng(Q.get("seed", 9))
            acc = np.zeros((bh, bw, 3), np.float32); wsum = np.zeros((bh, bw, 1), np.float32)
            wy = np.sin(np.linspace(0, math.pi, ph))[:, None] ** 2
            wx = np.sin(np.linspace(0, math.pi, pw))[None, :] ** 2
            win = ((wy * wx) ** Q.get("sharp", 2.0) + 1e-4)[..., None].astype(np.float32)
            ny_, nx_ = int(math.ceil(bh / sty)), int(math.ceil(bw / stx))
            if ps != 1:
                ny_, nx_ = int(math.ceil(bhc / styc)), int(math.ceil(bwc / stxc))
            for iy in range(ny_):
                for ix in range(nx_):
                    if ps != 1:
                        sx0 = rng.integers(0, swc - pwc + 1); sy0 = rng.integers(0, shc - phc + 1)
                        sx0 = min(sw - pw, int(round(sx0 * rx))); sy0 = min(sh_ - ph, int(round(sy0 * ry)))
                        ox = int(round((ix * stxc + rng.integers(-stxc // 4, stxc // 4 + 1)) * rx))
                        oy = int(round((iy * styc + rng.integers(-styc // 4, styc // 4 + 1)) * ry))
                    else:
                        sx0 = rng.integers(0, sw - pw + 1); sy0 = rng.integers(0, sh_ - ph + 1)
                    patch = src[sy0:sy0 + ph, sx0:sx0 + pw]
                    if ps == 1:
                        ox = ix * stx + rng.integers(-stx // 4, stx // 4 + 1); oy = iy * sty + rng.integers(-sty // 4, sty // 4 + 1)
                    yy = (np.arange(ph) + oy) % bh; xx = (np.arange(pw) + ox) % bw
                    acc[np.ix_(yy, xx)] += patch * win
                    wsum[np.ix_(yy, xx)] += win
            rgb = acc / np.maximum(wsum, 1e-6)
            # restore contrast lost by blending
            Lr = lum(rgb); Ls = lum(src)
            k = Ls.std() / max(1e-4, (Lr - blur(Lr, max(pw, ph), True)).std() + 1e-4) if Q.get("restore", True) else 1.0
            base = blur(rgb, max(pw, ph) * 0.5, True)
            rgb = base + (rgb - base) * min(k, 2.0)
        elif "tiles" in L:
            rgb = self.tiles(L["tiles"], bw, bh, g, tname)
        elif "chips" in L:  # terrazzo/granito chips: {"colors": [...], "density": per m2, "size": [min,max] m}
            c = L["chips"]
            rng = np.random.default_rng(c.get("seed", 3))
            im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            area = (bw / g[2]) * (bh / g[3])
            n = int(c["density"] * area)
            cols = [tuple(int(v * 255) for v in hex2rgb(h)) for h in c["colors"]]
            for _ in range(n):
                x, y = rng.random() * bw, rng.random() * bh
                r = (c["size"][0] + rng.random() ** 2 * (c["size"][1] - c["size"][0])) * g[2] / 2
                if ps != 1:  # the WAD canvas drew sub-pixel chips as whole pixels: keep that minimum size
                    r = max(r, CHIP_MIN_R * ps)
                col = cols[rng.integers(len(cols))]
                pts = [(x + r * (0.6 + 0.5 * rng.random()) * math.cos(a), y + r * (0.6 + 0.5 * rng.random()) * math.sin(a))
                       for a in np.linspace(0, 2 * math.pi, 7)[:-1] + rng.random()]
                for ox in (-bw, 0, bw):  # wrap so chips tile
                    for oy in (-bh, 0, bh):
                        d.polygon([(px + ox, py + oy) for px, py in pts], fill=col + (255,))
            arr = from_pil(im)
            rgb, alpha = arr[..., :3], arr[..., 3]
        elif "patina" in L:  # multiply canvas by tileable noise: {"cell": m, "amp": a, "octaves": n}
            pa = L["patina"]
            c = pa["cell"] if isinstance(pa["cell"], list) else [pa["cell"], pa["cell"]]
            n = periodic_noise(bh, bw, (max(_sc(2, ps), c[0] * g[2]), max(_sc(2, ps), c[1] * g[3])), seed=pa.get("seed", 5),
                               octaves=pa.get("octaves", 3), min_cell=ps)
            if pa.get("thresh") is not None:  # only darken where noise > thresh (stains, soot)
                n = smoothstep(pa["thresh"], pa["thresh"] + pa.get("soft", 0.1), n)
                gain = 1 - n * pa["amp"]
            else:
                gain = 1 + (n - 0.5) * pa["amp"]
            if pa.get("fade"):  # vertical fade of the effect: [top, bottom] multipliers
                fv = np.linspace(pa["fade"][0], pa["fade"][1], bh, dtype=np.float32)[:, None]
                gain = 1 + (gain - 1) * fv
            canvas[y0:y1, x0:x1, :3] *= gain[..., None]
            return
        elif "fill" in L:
            rgb = np.broadcast_to(hex2rgb(L["fill"]), (bh, bw, 3)).copy()
            if L.get("noise"):
                if ps == 1:
                    n = value_noise(bh, bw, max(2, L.get("noise_cell", 6) * self.ws), seed=name_seed(tname, 1000))
                    fine = np.random.default_rng(7).random((bh, bw)).astype(np.float32)
                else:
                    # hi-res: on a tiling texture without overlap blend a full-canvas fill must wrap (the WAD
                    # version has a faint seam there); the grain = per-pixel noise of the WAD-size work canvas:
                    # same grain size in metres, same std
                    td = self.defs[tname]
                    full = "box" not in L and td.get("overlap", 0.125) == 0 and len(g) == 7
                    wx = full and td.get("tile", "none") in ("both", "x")
                    wy = full and td.get("tile", "none") in ("both", "y")
                    nc = _sc(max(2, L.get("noise_cell", 6) * self.ws), ps)
                    if wx or wy:
                        n = value_noise_wrap(bh, bw, nc, name_seed(tname, 1000), wx, wy)
                        fine = value_noise_wrap(bh, bw, ps, 7, wx, wy)
                    else:
                        n = value_noise(bh, bw, nc, seed=name_seed(tname, 1000))
                        fine = value_noise(bh, bw, ps, seed=7)
                    fine = 0.5 + (fine - fine.mean()) * (0.2887 / max(1e-4, float(fine.std())))
                rgb = rgb * (1 + (n - 0.5) * L["noise"] + (fine - 0.5) * L["noise"] * 0.5)[..., None]
            if "mask_noise" in L:  # blotches: alpha from tileable noise {"cell": m|[cx,cy], "thresh", "soft", "seed"}
                mn = L["mask_noise"]
                c = mn["cell"] if isinstance(mn["cell"], list) else [mn["cell"], mn["cell"]]
                nz = periodic_noise(bh, bw, (max(_sc(2, ps), c[0] * g[2]), max(_sc(2, ps), c[1] * g[3])), seed=mn.get("seed", 3),
                                    octaves=mn.get("octaves", 4), min_cell=ps)
                alpha = smoothstep(mn["thresh"], mn["thresh"] + mn.get("soft", 0.05), nz)
            if "repeat" in L:  # repeated copies of the box: {"dx": m, "dy": m, "n": count}
                rp = L["repeat"]
                for i in range(1, rp["n"]):
                    dx = int(round(rp.get("dx", 0) * i * g[2])); dy = int(round(rp.get("dy", 0) * i * g[3]))
                    self._paste(canvas, rgb, None, x0 + dx, y0 + dy, L, ps)
        elif "lines" in L:
            ln = L["lines"]
            rgb = np.broadcast_to(hex2rgb(ln["color"]), (bh, bw, 3)).copy()
            alpha = np.zeros((bh, bw), np.float32)
            for axis in ("x", "y"):
                if ln["axis"] not in (axis, "both"):
                    continue
                ppm = g[2] if axis == "x" else g[3]
                per = ln["period"] * ppm
                wid = max(_sc(1.0, ps), ln["width"] * ppm)
                off = ln.get("offset", 0) * ppm
                n = bw if axis == "x" else bh
                c = (np.arange(n) - off) % per
                prof = np.clip(np.minimum(wid / 2 + 0.5 - np.minimum(c, per - c), 1), 0, 1)
                if axis == "x":
                    alpha = np.maximum(alpha, prof[None, :])
                else:
                    alpha = np.maximum(alpha, prof[:, None])
        elif "text" in L:
            im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            txt = L["text"]
            if L.get("rtl"):
                txt = txt[::-1]
            size = int(bh * L.get("fill_h", 0.8))
            font = ImageFont.truetype(L.get("font", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"), size,
                                      index=L.get("font_index", 0))
            while size > 4:
                bb = d.textbbox((0, 0), txt, font=font)
                if bb[2] - bb[0] <= bw * L.get("fill_w", 0.92):
                    break
                size -= 1
                font = ImageFont.truetype(L.get("font", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"), size,
                                          index=L.get("font_index", 0))
            bb = d.textbbox((0, 0), txt, font=font)
            tx = (bw - (bb[2] - bb[0])) / 2 - bb[0]
            ty = (bh - (bb[3] - bb[1])) / 2 - bb[1]
            d.text((tx, ty), txt, font=font, fill=tuple(int(v * 255) for v in hex2rgb(L.get("color", "#ffffff"))))
            arr = from_pil(im)
            rgb, alpha = arr[..., :3], arr[..., 3]
            if L.get("glow"):  # blurred halo instead of crisp text
                alpha = np.clip(blur(alpha, _sc(L["glow"] * self.ws, ps)) * L.get("glow_gain", 2.0), 0, 1)
        elif "shape" in L:  # {"shape": "ellipse"|"rect", "color": hex, "width": m (outline) or 0 (filled), "repeat": {"dx": m, "n": k}}
            im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            col = tuple(int(v * 255) for v in hex2rgb(L["color"])) + (255,)
            wpx = int(round(L.get("width", 0) * g[2]))
            if ps != 1:  # outline vs filled decided at the WAD size; min width = 1 WAD work px
                wpx = max(_sci(1, ps), wpx) if int(round(L.get("width", 0) * g[2] / ps)) else 0
            rp = L.get("repeat", {"dx": 0, "n": 1})
            for i in range(rp["n"]):
                ox = int(round(rp.get("dx", 0) * i * g[2]))
                bb = [ox, 0, ox + int(round(L.get("w", (x1 - x0) / g[2]) * g[2])) - 1, bh - 1]
                if L["shape"] == "ellipse":
                    d.ellipse(bb, fill=None if wpx else col, outline=col if wpx else None, width=max(1, wpx))
                else:
                    d.rectangle(bb, fill=None if wpx else col, outline=col if wpx else None, width=max(1, wpx))
            arr = from_pil(im)
            rgb, alpha = arr[..., :3], arr[..., 3]
        elif "shade" in L:  # multiply gradient: {"top": f, "bottom": f} or {"left","right"}
            sh = L["shade"]
            if "top" in sh:
                v = np.linspace(sh["top"], sh["bottom"], bh, dtype=np.float32)[:, None]
                gain = np.broadcast_to(v, (bh, bw))
            else:
                v = np.linspace(sh["left"], sh["right"], bw, dtype=np.float32)[None, :]
                gain = np.broadcast_to(v, (bh, bw))
            if sh.get("pow"):
                gain = gain ** sh["pow"]
            region = canvas[y0:y1, x0:x1]
            region[..., :3] *= gain[: region.shape[0], : region.shape[1], None]
            return
        elif "draw" in L:  # vector primitives in metres (box-relative): line / poly / ellipse / rect
            im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            sx, sy = g[2], g[3]
            for P in L["draw"]:
                col = tuple(int(v * 255) for v in hex2rgb(P.get("color", "#000000"))) + (255,)
                if "line" in P:
                    d.line([(x * sx, y * sy) for x, y in P["line"]], fill=col,
                           width=max(_sci(1, ps), int(round(P.get("w", 0.02) * sx))), joint="curve")
                elif "poly" in P:
                    d.polygon([(x * sx, y * sy) for x, y in P["poly"]], fill=col)
                elif "ellipse" in P:
                    e = P["ellipse"]
                    wpx = int(round(P.get("outline", 0) * sx))
                    if ps != 1:
                        wpx = max(_sci(1, ps), wpx) if int(round(P.get("outline", 0) * sx / ps)) else 0
                    d.ellipse([e[0] * sx, e[1] * sy, e[2] * sx, e[3] * sy], fill=None if wpx else col,
                              outline=col if wpx else None, width=max(1, wpx))
                elif "rect" in P:
                    e = P["rect"]
                    d.rectangle([e[0] * sx, e[1] * sy, e[2] * sx - 1, e[3] * sy - 1], fill=col)
            arr = from_pil(im)
            rgb, alpha = arr[..., :3], arr[..., 3]
            if L.get("glow"):  # soft halo around the drawn shapes (bulbs)
                halo = np.clip(blur(alpha, _sc(L["glow"] * self.ws, ps)) * L.get("glow_gain", 1.5), 0, 1)
                hc = hex2rgb(L.get("glow_color", "#ffd890"))
                rgb = rgb * alpha[..., None] + hc * (1 - alpha[..., None])
                alpha = np.maximum(alpha, halo)
        elif "scatter" in L:  # foliage crowns: keyed photo patch pasted many times inside a mask
            s = L["scatter"]
            rx0, ry0, rx1, ry1 = s["rect"]
            sw_, sh_ = int(rx1 - rx0), int(ry1 - ry0)
            src = self.warp(s["photo"], [[rx0, ry0], [rx1, ry0], [rx1, ry1], [rx0, ry1]], sw_, sh_)
            sa = self.alpha_key(src, s["key"])
            src = self.adjust(src, s.get("adjust"), sa)
            if ps != 1:  # hi-res: no fringe colour, and no straight cut edges where the leaves ran past the rect
                src = decontam(src, sa)
                ex = np.minimum(np.arange(sw_), np.arange(sw_)[::-1])[None, :]
                ey = np.minimum(np.arange(sh_), np.arange(sh_)[::-1])[:, None]
                sa = sa * smoothstep(0, 0.15 * min(sw_, sh_), np.minimum(ex, ey).astype(np.float32))
            rgba_src = to_pil(np.concatenate([src, sa[..., None]], -1))
            rng = np.random.default_rng(s.get("seed", 4))
            acc = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            items = []
            for _ in range(s["n"]):
                for _try in range(40):
                    u, v = rng.random(), rng.random()
                    rr = s.get("radius", 0.5)
                    if s.get("mask", "ellipse") == "ellipse":
                        ok = ((u - 0.5) ** 2 + (v - 0.5) ** 2) / (rr * rr) <= 1.0
                    else:  # cone (cypress): narrow top, round bottom
                        half = rr * min(1.0, 0.25 + 0.9 * v)
                        v = 0.5 + (v - 0.5) * rr / 0.5
                        ok = abs(u - 0.5) <= half * (1.0 if v < 0.8 else (1 - (v - 0.8) * 2.5))
                    if ok:
                        break
                items.append((v, u))
            items.sort(key=lambda t: -t[0])          # bottom (dark) patches first, top ones on top
            for v, u in items:
                sc = s["size"][0] + rng.random() * (s["size"][1] - s["size"][0])
                pw = max(4, int(bw * sc))
                ph = max(4, int(pw * sh_ / sw_))
                im = rgba_src.resize((pw, ph), Image.LANCZOS).rotate(rng.random() * 360, expand=True,
                                                                     resample=Image.BICUBIC)
                if rng.random() < 0.5:
                    im = im.transpose(Image.FLIP_LEFT_RIGHT)
                sh = s.get("shade", [1.1, 0.6])
                k = (sh[0] + (sh[1] - sh[0]) * v) * (0.85 + 0.3 * rng.random())
                a = from_pil(im)
                a[..., :3] *= k
                im = to_pil(np.clip(a, 0, 1))
                acc.alpha_composite(im, (int(u * bw - im.width / 2), int(v * bh - im.height / 2)))
            arr = from_pil(acc)
            rgb, alpha = arr[..., :3], arr[..., 3]
        elif "clone" in L:  # copy a canvas patch: {"from": [x,y] metres} -> box
            fx, fy = L["clone"]["from"]
            fx, fy = int(round(fx * g[2])), int(round(fy * g[3]))
            patch = canvas[fy:fy + bh, fx:fx + bw].copy()
            rgb = patch[..., :3]
            alpha = None
        else:
            raise ValueError("unknown layer %r in %s" % (L, tname))
        self._paste(canvas, rgb, alpha, x0, y0, L, ps)

    def tiles(self, T, bw, bh, g, tname):
        """Procedural tile floor, periodic with the texture's real size.
        T: size [m,m], grout m, grout_color, colors [hex..] (per-tile random choice), weights, jitter (brightness),
           diag (45 deg), bevel (edge darkening 0..1), src {photo, quad|rect, real [m,m], median px} material."""
        ppx, ppy = g[2], g[3]
        ps = self.ps(tname)
        sx, sy = T["size"]
        seed = T.get("seed", 1)
        rng = np.random.default_rng(seed)
        X = (np.arange(bw, dtype=np.float32) / ppx)[None, :] + 0 * np.zeros((bh, 1), np.float32)
        Y = (np.arange(bh, dtype=np.float32) / ppy)[:, None] + 0 * np.zeros((1, bw), np.float32)
        if T.get("diag"):
            U = (X + Y) / math.sqrt(2) / sx
            V = (Y - X) / math.sqrt(2) / sy
        else:
            U = X / sx + T.get("offset", [0, 0])[0]
            V = Y / sy + T.get("offset", [0, 0])[1]
        if T.get("stagger"):  # running bond along U
            U = U + 0.5 * (np.floor(V) % 2)
        iu, iv = np.floor(U).astype(np.int64), np.floor(V).astype(np.int64)
        fu, fv = U - iu, V - iv
        if "period_tiles" in T:
            nu, nv = T["period_tiles"]
        else:  # periodic with the box (use overlap 0 on tile textures -> exactly seamless)
            k = math.sqrt(2) if T.get("diag") else 1.0
            nu = max(1, int(round(bw / ppx / (sx * k))))
            nv = max(1, int(round(bh / ppy / (sy * k))))
        ku, kv = iu % nu, iv % nv
        cols = np.array([hex2rgb(h) for h in T["colors"]])
        wts = np.array(T.get("weights", [1] * len(cols)), dtype=np.float64)
        choice = rng.choice(len(cols), size=(nv, nu), p=wts / wts.sum())
        bright = 1 + (rng.random((nv, nu)) - 0.5) * 2 * T.get("jitter", 0.05)
        if "runs" in T:  # some colours only occur as short straight runs of tiles (red pavers among grey ones):
            R = T["runs"]  # {"colors": [indices into colors], "n": number of runs, "len": [min, max], "axis": u|v|both}
            base = [i for i in range(len(cols)) if i not in R["colors"]]
            choice = rng.choice(base, size=(nv, nu), p=wts[base] / wts[base].sum())
            for _ in range(R["n"]):
                v0, u0 = int(rng.integers(nv)), int(rng.integers(nu))
                ln = int(rng.integers(R["len"][0], R["len"][1] + 1))
                c = R["colors"][int(rng.integers(len(R["colors"])))]
                ax = R.get("axis", "u")
                if ax == "both":
                    ax = "u" if rng.random() < 0.5 else "v"
                for k in range(ln):
                    if ax == "u":
                        choice[v0, (u0 + k) % nu] = c
                    else:
                        choice[(v0 + k) % nv, u0] = c
        tcol = cols[choice[kv, ku]] * bright[kv, ku][..., None]
        if "src" in T:
            s = T["src"]
            mw, mh = int(s["real"][0] * ppx), int(s["real"][1] * ppy)
            if "quad" in s:
                quad = s["quad"]
            else:
                rx0, ry0, rx1, ry1 = s["rect"]
                quad = [[rx0, ry0], [rx1, ry0], [rx1, ry1], [rx0, ry1]]
            mat = self.warp(s["photo"], quad, mw, mh)
            if s.get("median"):
                mat = from_pil(to_pil(mat).filter(ImageFilter.MedianFilter(_odd(s["median"], ps))))
            mat = self.adjust(mat, {"flatten": s.get("flatten", [0.15, 1.0])})
            L = lum(mat)
            hp = s.get("highpass", 0.5)  # keep only detail finer than hp * tile size
            if hp:
                det = L / np.maximum(blur(L, hp * sx * ppx), 1e-3)
            else:
                det = L / max(1e-4, L.mean())
            det = 1 + np.clip(det - 1, -0.6, 0.6) * s.get("strength", 1.0)
            # random offset per tile
            if ps == 1:
                offx = rng.integers(0, max(1, mw - int(sx * ppx * 1.5)), (nv, nu))
                offy = rng.integers(0, max(1, mh - int(sy * ppy * 1.5)), (nv, nu))
            else:  # hi-res: the WAD-size offsets, scaled (same grain sample per tile)
                rx, ry = self.pxy[tname]
                offx = (rng.integers(0, max(1, int(s["real"][0] * ppx / rx) - int(sx * ppx / rx * 1.5)), (nv, nu)) * rx).astype(np.int64)
                offy = (rng.integers(0, max(1, int(s["real"][1] * ppy / ry) - int(sy * ppy / ry * 1.5)), (nv, nu)) * ry).astype(np.int64)
            px = (offx[kv, ku] + (fu * sx * ppx)).astype(np.int64) % mw
            py = (offy[kv, ku] + (fv * sy * ppy)).astype(np.int64) % mh
            tcol = tcol * det[py, px][..., None]
        # grout + bevel
        du = np.minimum(fu, 1 - fu) * sx
        dv = np.minimum(fv, 1 - fv) * sy
        d = np.minimum(du, dv)  # metres to nearest joint
        gw = T.get("grout", 0.004) / 2
        px1 = 1.0 / ppx
        gwa = gw
        if ps != 1:  # keep the WAD texture's grout line weight (its 1-px anti-aliasing widened thin joints), crisp edges
            gwa = gw + (px1 * ps - px1) / 4
        ga = smoothstep(gwa + px1, gwa - px1 * 0.5, d)
        bev = T.get("bevel", 0.25)
        shade = 1 - bev * smoothstep(gw + 0.012, gw, d)
        tcol = tcol * shade[..., None]
        gcol = hex2rgb(T.get("grout_color", "#505050"))
        return np.clip(tcol * (1 - ga[..., None]) + gcol * ga[..., None], 0, 1).astype(np.float32)

    def _paste(self, canvas, rgb, alpha, x0, y0, L, ps=1):
        bh, bw = rgb.shape[:2]
        a = np.ones((bh, bw), np.float32) if alpha is None else alpha.astype(np.float32).copy()
        fe = _sc(L.get("feather", 0) * self.ws, ps)
        if fe > 0:
            yy = np.minimum(np.arange(bh), np.arange(bh)[::-1])[:, None]
            xx = np.minimum(np.arange(bw), np.arange(bw)[::-1])[None, :]
            a *= np.clip(np.minimum(xx, yy) / fe, 0, 1)
        a *= L.get("opacity", 1.0)
        H, W = canvas.shape[:2]
        sx0, sy0 = max(0, -x0), max(0, -y0)
        dx0, dy0 = max(0, x0), max(0, y0)
        w = min(bw - sx0, W - dx0); h = min(bh - sy0, H - dy0)
        if w <= 0 or h <= 0:
            return
        src = rgb[sy0:sy0 + h, sx0:sx0 + w]
        sa = a[sy0:sy0 + h, sx0:sx0 + w, None]
        dst = canvas[dy0:dy0 + h, dx0:dx0 + w]
        if L.get("cut"):  # punch a hole into an alpha texture (oven mouth): the layer's shapes become transparent
            dst[..., 3:4] *= 1 - sa
            return
        mode = L.get("blend", "normal")
        if mode == "multiply":
            col = dst[..., :3] * src
        elif mode == "overlay_detail":  # add high-frequency detail of src
            col = dst[..., :3] + (src - src.mean((0, 1)))
        else:
            col = src
        if ps != 1 and mode == "normal":
            # hi-res: true "over" in colour (the WAD formula mixes in the black of a transparent canvas, which
            # darkens every soft edge; the WAD keys at 0.5 and hides most of it, soft alpha would not)
            da = dst[..., 3:4]
            ao = sa + da * (1 - sa)
            dst[..., :3] = np.where(ao > 1e-6, (col * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(ao, 1e-6), col)
        else:
            dst[..., :3] = dst[..., :3] * (1 - sa) + col * sa
        dst[..., 3:4] = np.maximum(dst[..., 3:4], sa) if L.get("keep_alpha") is None else dst[..., 3:4]

    # ---- seamless tiling (offset/overlap cross-blend with a noisy seam)
    def tile_blend(self, a, ext_x, ext_y, ov, W, H, seed):
        if ext_x:
            o = a.shape[1] - W
            ramp = np.linspace(0, 1, o, dtype=np.float32)[None, :]
            n = value_noise(a.shape[0], 1, max(4, a.shape[0] / 6), seed)[:, :1]
            w = smoothstep(0, 1, np.clip(ramp * 1.6 - 0.3 + (n - 0.5) * 0.6, 0, 1))[..., None]
            out = a[:, :W].copy()
            out[:, :o] = a[:, W:W + o] * (1 - w) + a[:, :o] * w
            a = out
        if ext_y:
            o = a.shape[0] - H
            ramp = np.linspace(0, 1, o, dtype=np.float32)[:, None]
            n = value_noise(1, a.shape[1], max(4, a.shape[1] / 6), seed + 1)[:1, :]
            w = smoothstep(0, 1, np.clip(ramp * 1.6 - 0.3 + (n - 0.5) * 0.6, 0, 1))[..., None]
            out = a[:H].copy()
            out[:o] = a[H:H + o] * (1 - w) + a[:o] * w
            a = out
        return a

    # ---- build one texture (work-res RGBA + final RGBA)
    def build(self, name):
        if name in self.results:
            return self.results[name]
        t = self.defs[name]
        if name in self.hires:
            W0, H0 = t["size"]
            W1, H1 = self.hires[name]
            self.pscale[name] = math.sqrt(W1 * H1 / float(W0 * H0))
            self.pxy[name] = (W1 / float(W0), H1 / float(H0))
        g = self.canvas_geom(t)
        cw, ch, _, _, ext_x, ext_y, ov = g
        W, H = self.size_of(t)
        is_alpha = name.startswith("{")
        bg = t.get("bg", "#808080")
        canvas = np.zeros((ch, cw, 4), np.float32)
        if bg != "transparent":
            canvas[..., :3] = hex2rgb(bg)
            canvas[..., 3] = 1.0
        for L in t.get("layers", []):
            self.render_layer(L, canvas, g, name)
        alpha = canvas[..., 3] if is_alpha else None
        canvas[..., :3] = self.adjust(canvas[..., :3], t.get("adjust"), alpha)
        canvas = self.tile_blend(canvas, ext_x, ext_y, ov, W * self.ws, H * self.ws, name_seed(name, 997))
        for L in t.get("post_layers", []):  # layers drawn after tiling (non-repeating decals, frames)
            self.render_layer(L, canvas, (canvas.shape[1], canvas.shape[0], g[2], g[3]), name)
        if not is_alpha:
            canvas[..., 3] = 1.0
        work = canvas
        # downscale (premultiplied for alpha)
        pm = work.copy()
        pm[..., :3] *= pm[..., 3:4]
        fin = from_pil(to_pil(pm).resize((W, H), Image.LANCZOS)) if self.ws != 1 else pm
        a = fin[..., 3:4]
        fin[..., :3] = np.where(a > 1e-3, fin[..., :3] / np.maximum(a, 1e-3), 0)
        post = t.get("post", {})
        if post.get("sharpen"):
            im = to_pil(fin[..., :3]).filter(ImageFilter.UnsharpMask(radius=_sc(1.0, self.ps(name)), percent=int(post["sharpen"] * 100),
                                                                     threshold=1))
            fin[..., :3] = from_pil(im)
        fin = np.clip(fin, 0, 1)
        self.results[name] = dict(work=work, final=fin)
        return self.results[name]


# ----------------------------------------------------------------------------- quantize + mips

def quantize(name, fin, dither=True):
    """fin: HxWx4 float. Returns (mips[4] bytes, palette 768 bytes, preview RGBA uint8)."""
    H, W = fin.shape[:2]
    is_alpha = name.startswith("{")
    rgb = to_pil(fin[..., :3])
    mask = fin[..., 3] >= 0.5 if is_alpha else np.ones((H, W), bool)
    ncol = 255 if is_alpha else 256
    # palette from opaque pixels only
    opaque = np.asarray(rgb)[mask]
    if len(opaque) == 0:
        opaque = np.zeros((1, 3), np.uint8)
    sample = Image.fromarray(opaque.reshape(1, -1, 3), "RGB")
    pq = sample.quantize(colors=ncol, method=Image.Quantize.MEDIANCUT, kmeans=4, dither=Image.Dither.NONE)
    pal = list(pq.getpalette()[: 3 * ncol])
    pal += [0] * (3 * ncol - len(pal))
    if is_alpha:
        mapping_pal = pal + pal[:3]  # entry 255 duplicates 0 for mapping; replaced by blue afterwards
    else:
        mapping_pal = pal
    palimg = Image.new("P", (1, 1))
    palimg.putpalette(mapping_pal)
    if is_alpha:  # bleed opaque colours into transparent area so dithering/mips don't pick up junk
        arr = fin[..., :3].copy()
        a = (fin[..., 3:4] >= 0.5).astype(np.float32)
        acc, wsum = arr * a, a.copy()
        for r in (2, 4, 8, 16):
            acc = blur(acc, r) if acc.ndim == 3 else acc
            wsum = blur(wsum[..., 0], r)[..., None]
            filled = acc / np.maximum(wsum, 1e-4)
            arr = np.where(a > 0, arr, filled)
            acc, wsum = arr * a, a.copy()
        rgb = to_pil(arr)

    def map_level(im_rgb, m, d):
        q = im_rgb.quantize(palette=palimg, dither=Image.Dither.FLOYDSTEINBERG if d else Image.Dither.NONE)
        idx = np.asarray(q).copy()
        if is_alpha:
            idx[idx == 255] = 0
            idx[~m] = 255
        return idx

    mips, previews = [], None
    for lvl in range(4):
        w, h = W >> lvl, H >> lvl
        if lvl == 0:
            im, m = rgb, mask
        else:
            pm = fin.copy()
            if is_alpha:
                pm[..., :3] = np.asarray(rgb, dtype=np.float32) / 255.0 * pm[..., 3:4]
            im4 = to_pil(pm).resize((w, h), Image.BOX)
            a4 = from_pil(im4)
            if is_alpha:
                c = a4[..., :3] / np.maximum(a4[..., 3:4], 1e-3)
                m = a4[..., 3] >= 0.5
            else:
                c = a4[..., :3]
                m = np.ones((h, w), bool)
            im = to_pil(np.clip(c, 0, 1))
        idx = map_level(im, m, dither and lvl == 0)
        mips.append(idx.astype(np.uint8).tobytes())
        if lvl == 0:
            previews = idx
    final_pal = pal + ([0, 0, 255] if is_alpha else [])
    palb = bytes(final_pal)
    assert len(palb) == 768
    P = np.frombuffer(palb, np.uint8).reshape(256, 3)
    prev = np.concatenate([P[previews], np.full((H, W, 1), 255, np.uint8)], -1)
    if is_alpha:
        prev[previews == 255, 3] = 0
    return mips, palb, prev


# ----------------------------------------------------------------------------- contact sheet

def contact_sheet(entries, path, cols=8, cell=256):
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 13)
        fontb = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 15)
    except Exception:
        font = fontb = ImageFont.load_default()
    pad, lab = 12, 48
    rows = int(math.ceil(len(entries) / cols))
    sheet = Image.new("RGB", (cols * (cell + pad) + pad, rows * (cell + lab + pad) + pad + 30), (34, 34, 38))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 8), "de_teder textures/teder.wad  (%d textures; tiling ones shown 2x2; alpha on checker)" % len(entries),
           fill=(230, 230, 230), font=fontb)
    for i, (t, prev) in enumerate(entries):
        cx = pad + (i % cols) * (cell + pad)
        cy = 30 + pad + (i // cols) * (cell + lab + pad)
        im = Image.fromarray(prev, "RGBA")
        tile = t.get("tile", "none")
        if tile != "none":
            nx = 2 if tile in ("both", "x") else 1
            ny = 2 if tile in ("both", "y") else 1
            big = Image.new("RGBA", (im.width * nx, im.height * ny))
            for yy in range(ny):
                for xx in range(nx):
                    big.paste(im, (xx * im.width, yy * im.height))
            im = big
        s = min(cell / im.width, cell / im.height)
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.NEAREST if s >= 1 else Image.LANCZOS)
        chk = Image.new("RGB", im.size, (120, 120, 120))
        cd = ImageDraw.Draw(chk)
        for yy in range(0, im.height, 8):
            for xx in range(0, im.width, 8):
                if (xx // 8 + yy // 8) % 2:
                    cd.rectangle([xx, yy, xx + 7, yy + 7], fill=(170, 170, 170))
        chk.paste(im, (0, 0), im)
        sheet.paste(chk, (cx + (cell - im.width) // 2, cy + (cell - im.height) // 2))
        W, H = t["size"]
        d.text((cx, cy + cell + 4), t["name"], fill=(255, 220, 120), font=fontb)
        d.text((cx, cy + cell + 22), "%dx%d  %.2gx%.2gm  %s" % (W, H, t["real"][0], t["real"][1], tile), fill=(200, 200, 200), font=font)
    sheet.save(path)


# ----------------------------------------------------------------------------- main

def check_wad(path, manifest=None):
    tex = wad3.read_wad(path)
    names = [t["name"].lower() for t in tex]
    assert len(set(names)) == len(names), "duplicate names"
    total = 0
    for t in tex:
        assert t["width"] % 16 == 0 and t["height"] % 16 == 0, t["name"]
        assert t["width"] <= 512 and t["height"] <= 512, t["name"]
        assert len(t["name"]) <= 15, t["name"]
        if t["name"].startswith("{"):
            assert t["palette"][765:768] == b"\x00\x00\xff", t["name"] + " palette[255] must be blue"
        total += t["size"]
    if manifest:
        want = {x["name"].lower() for x in manifest["textures"] if not x.get("skip")}
        assert want == set(names), (want ^ set(names))
    print("WAD OK: %s  %d textures  file %.2f MB  miptex data %.2f MB" % (
        os.path.relpath(path, ROOT), len(tex), os.path.getsize(path) / 1048576, total / 1048576))
    return tex


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--plane-view", default="", help="debug: NAME,x0,y0,x1,y1 (metres) -> rectified image with metre grid")
    ap.add_argument("--ppm", type=float, default=100)
    ap.add_argument("--grid-step", type=float, default=0.5)
    ap.add_argument("--out", default=None)
    ap.add_argument("--preview-dir", default=None, help="also write quantized previews (png) here")
    ap.add_argument("--overlay", default="", help="try-out: JSON file(s), comma separated, each {\"textures\": [...]}; "
                    "entries replace manifest entries by name IN MEMORY (needs --only + --preview-dir; "
                    "textures/src and the WAD are not touched)")
    a = ap.parse_args()
    manifest = json.load(open(MANIFEST))
    if a.overlay:
        assert a.only and a.preview_dir, "--overlay is a try-out mode: give --only and --preview-dir"
        byname = {t["name"]: i for i, t in enumerate(manifest["textures"])}
        for f in a.overlay.split(","):
            for t in json.load(open(f))["textures"]:
                if t["name"] in byname:
                    manifest["textures"][byname[t["name"]]] = t
                else:
                    byname[t["name"]] = len(manifest["textures"])
                    manifest["textures"].append(t)
    if a.plane_view:
        b = Builder(manifest)
        name, *reg = a.plane_view.split(",")
        reg = [float(v) for v in reg]
        ppm = a.ppm
        w, h = int((reg[2] - reg[0]) * ppm), int((reg[3] - reg[1]) * ppm)
        pid, q = b.plane_quad(name, reg)
        img = to_pil(b.warp(pid, q, w, h))
        d = ImageDraw.Draw(img)
        f = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 12)
        st = a.grid_step
        x = math.ceil(reg[0] / st) * st
        while x < reg[2]:
            X = (x - reg[0]) * ppm; d.line([(X, 0), (X, h)], fill=(255, 0, 255)); d.text((X + 2, 2), "%.1f" % x, fill=(255, 255, 0), font=f, stroke_width=2, stroke_fill=(0, 0, 0)); x += st
        y = math.ceil(reg[1] / st) * st
        while y < reg[3]:
            Y = (y - reg[1]) * ppm; d.line([(0, Y), (w, Y)], fill=(0, 255, 255)); d.text((2, Y + 2), "%.1f" % y, fill=(255, 255, 0), font=f, stroke_width=2, stroke_fill=(0, 0, 0)); y += st
        out = a.out or "/tmp/plane.png"
        img.save(out); print(out, img.size)
        return
    if a.check:
        check_wad(WAD_PATH, manifest)
        return
    os.makedirs(SRC_DIR, exist_ok=True)
    if a.preview_dir:
        os.makedirs(a.preview_dir, exist_ok=True)
    b = Builder(manifest)
    only = [s for s in a.only.split(",") if s]
    todo = [t for t in manifest["textures"] if not t.get("skip") and (not only or t["name"] in only)]
    names = [t["name"] for t in manifest["textures"]]
    assert len(set(n.lower() for n in names)) == len(names), "duplicate names in manifest"
    lumps, entries, info = [], [], {}
    for t in todo:
        n = t["name"]
        W, H = t["size"]
        assert len(n) <= 15 and W % 16 == 0 and H % 16 == 0 and W <= 512 and H <= 512, n
        t0 = time.time()
        r = b.build(n)
        fin = r["final"]
        to_pil(fin if n.startswith("{") else fin[..., :3]).save(
            os.path.join(a.preview_dir if a.overlay else SRC_DIR, "src_" * bool(a.overlay) + n + ".png"))
        mips, pal, prev = quantize(n, fin, t.get("dither", True))
        lumps.append((n, wad3.miptex_lump(n, W, H, mips, pal)))
        entries.append((t, prev))
        if a.preview_dir:
            os.makedirs(a.preview_dir, exist_ok=True)
            pim = Image.fromarray(prev, "RGBA")
            pim.save(os.path.join(a.preview_dir, n + ".png"))
            tl = t.get("tile", "none")
            nx = 3 if tl in ("both", "x") else 1
            ny = 3 if tl in ("both", "y") else 1
            rv = Image.new("RGBA", (W * nx, H * ny), (255, 0, 255, 255))
            for yy in range(ny):
                for xx in range(nx):
                    rv.alpha_composite(pim, (xx * W, yy * H))
            sc = min(3.0, 1100 / max(rv.size))
            rv.resize((int(rv.width * sc), int(rv.height * sc)), Image.NEAREST if sc >= 1 else Image.LANCZOS).save(
                os.path.join(a.preview_dir, "rv_" + n + ".png"))
        rw, rh = t["real"]
        info[n] = dict(width=W, height=H, real_m=[rw, rh], scale=[round(rw * b.ups / W, 4), round(rh * b.ups / H, 4)],
                       tile=t.get("tile", "none"), alpha=n.startswith("{"), surface=t.get("surface", ""))
        print("%-16s %3dx%-3d %5.2fx%-5.2fm scale %.3f/%.3f  %.1fs" % (n, W, H, rw, rh, info[n]["scale"][0],
                                                                     info[n]["scale"][1], time.time() - t0))
    if only:
        contact_sheet(entries, os.path.join(a.preview_dir or TEX_DIR, "contact_subset.png"))
        print("subset built (WAD not written)")
        return
    size = wad3.write_wad(WAD_PATH, lumps)
    json.dump(dict(units_per_m=b.ups, wad="textures/teder.wad", textures=info), open(os.path.join(TEX_DIR, "texinfo.json"), "w"), indent=1)
    contact_sheet(entries, os.path.join(TEX_DIR, "contact_sheet.png"))
    print("wrote %s (%.2f MB, %d textures)" % (WAD_PATH, size / 1048576, len(lumps)))
    check_wad(WAD_PATH, manifest)


if __name__ == "__main__":
    main()
