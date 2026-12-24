// Walk-through viewer for build/export/beit_romano_teder.glb (three.js, vendored in ./vendor/three).
// Scene 0 'visual' is drawn; scene 1 'collision' (-colonly trimeshes) becomes an Octree for a capsule player.
// The glb's 200+ KHR punctual lamps are removed (a forward renderer can't afford them). Two lighting modes, key L:
//  * baked (default when the glb carries lightmaps: material extras.lightmap / MSFT_lightmap on TEXCOORD_1):
//    lightmap = all the light (sun, sky, lamps, bounces), no realtime lights on the model;
//  * live: a sun with a following shadow map + a hemisphere sky light.
// URL params: ?glb=URL  ?markers=URL  ?at=<marker name>  ?steps=1 (no ramps)  ?light=live|baked
//             ?quality=full|mobile (hosted copy: which glb variant; default mobile on touch devices).
// Phones/tablets: on-screen controls (touch.js). Character: character.js (procedural, animated).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { Octree } from 'three/addons/math/Octree.js';
import { Capsule } from 'three/addons/math/Capsule.js';
import { Character } from './character.js';
import { isTouchDevice, setupTouch } from './touch.js';

const TOUCH = isTouchDevice();

const qs = new URLSearchParams(location.search);
// Hosted copy: the page carries <meta name="teder-model" content=
// "model/manifest.json"> and the glb is split into parts below the host's per-file limit (Cloudflare Pages: 25 MiB).
const MANIFEST = qs.get('manifest') || document.querySelector('meta[name="teder-model"]')?.content || null;
const GLB = qs.get('glb') || '../../../build/export/beit_romano_teder.glb';
let MARKERS = qs.get('markers') || GLB.replace(/\.glb(\?.*)?$/, '.markers.json');

// ---------------------------------------------------------------- renderer, scene, lights
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, TOUCH ? 1.5 : 2));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
document.body.prepend(renderer.domElement);

const SKY = 0xa8c6e6;
const scene = new THREE.Scene();
scene.background = new THREE.Color(SKY);
scene.fog = new THREE.Fog(SKY, 120, 450);

const camera = new THREE.PerspectiveCamera(70, innerWidth / innerHeight, 0.05, 900);
camera.rotation.order = 'YXZ';

const hemi = new THREE.HemisphereLight(0xe4eeff, 0x8f8270, 1.55);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff0d8, 2.9);
sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096);
Object.assign(sun.shadow.camera, { left: -45, right: 45, top: 45, bottom: -45, near: 1, far: 260 });
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.03;
scene.add(sun, sun.target);
const sunDir = new THREE.Vector3(0.3531, -0.8192, -0.452).normalize();   // replaced by the markers' sun

// ---------------------------------------------------------------- UI helpers
const $ = (id) => document.getElementById(id);
const overlay = $('overlay'), statusEl = $('status'), barEl = $('bar').firstElementChild;
const setStatus = (t) => { statusEl.textContent = t; };
const setBar = (f) => { barEl.style.width = (Math.max(0, Math.min(1, f)) * 100).toFixed(1) + '%'; };

// ---------------------------------------------------------------- player (capsule) + character
const R = 0.3, H = 1.75, EYE = 1.62;
const capsule = new Capsule(new THREE.Vector3(0, R, 0), new THREE.Vector3(0, H - R, 0), R);
const vel = new THREE.Vector3();
let onFloor = false, worldOctree = null, airTime = 0;   // airTime: s since the last floor contact
const grounded = () => onFloor || airTime < 0.15;
let camYaw = 0, camPitch = 0.2, camDist = 4.6, firstPerson = false, fly = false;
const WALK = 2.2, RUN = 5.5, FLY = 9, FLY_FAST = 25, GRAVITY = 22, JUMP = 5.2, STEP_SNAP = 0.4;

const character = new Character();
const charRoot = character.root;
scene.add(charRoot, character.blob);
let lightLevel = 1;               // baked light under the feet (setLightLevel), sampled every ~0.25 s
const _feet = new THREE.Vector3();

function animateCharacter(dt) {
  if (Math.hypot(vel.x, vel.z) > 0.2 && !fly) {
    const target = Math.atan2(-vel.x, -vel.z);
    let d = target - charRoot.rotation.y;
    d = Math.atan2(Math.sin(d), Math.cos(d));
    charRoot.rotation.y += d * Math.min(1, 9 * dt);
  } else if (fly) {
    let d = camYaw - charRoot.rotation.y; d = Math.atan2(Math.sin(d), Math.cos(d));
    charRoot.rotation.y += d * Math.min(1, 6 * dt);
  }
  character.update(dt, { vel, grounded: grounded(), airTime, fly, lookYaw: camYaw });
  charRoot.position.set(capsule.start.x, capsule.start.y - R, capsule.start.z);
  // blob shadow on the ground under the feet
  _feet.set(capsule.start.x, capsule.start.y, capsule.start.z);
  _ray.set(_feet, _down);
  const hit = worldOctree && worldOctree.rayIntersect(_ray);
  const blob = character.blob;
  if (hit && hit.distance < 4) {
    const h = hit.distance - R;
    blob.visible = !firstPerson;
    blob.position.set(capsule.start.x, hit.position.y + 0.012, capsule.start.z);
    const sc = 1 + Math.max(0, h) * 0.35;
    blob.scale.setScalar(sc);
    blob.material.opacity = (lighting === 'baked' ? 1 : 0.5) / (1 + Math.max(0, h) * 1.5);
  } else blob.visible = false;
}

function teleport(x, y, z, yaw) {
  capsule.start.set(x, y + R + 0.05, z);
  capsule.end.set(x, y + H - R + 0.05, z);
  vel.set(0, 0, 0);
  if (yaw !== undefined) { camYaw = yaw; charRoot.rotation.y = yaw; }
}

// ---------------------------------------------------------------- input
const keys = {};
addEventListener('keydown', (e) => {
  if (e.target.tagName === 'INPUT') return;
  keys[e.code] = true;
  if (e.code === 'KeyV') firstPerson = !firstPerson;
  if (e.code === 'KeyF') { fly = !fly; vel.set(0, 0, 0); }
  if (e.code === 'KeyT') togglePlaces();
  if (e.code === 'KeyL') setLighting(lighting === 'baked' ? 'live' : 'baked');
  if (e.code === 'Space') { e.preventDefault(); if (!e.repeat) jumpBuf = 0.25; }
});
addEventListener('keyup', (e) => { keys[e.code] = false; });
addEventListener('blur', () => { for (const k in keys) keys[k] = false; });

const canvas = renderer.domElement;
let dragging = false;
const look = (dx, dy) => {
  camYaw -= dx * 0.0025;
  camPitch = Math.max(-1.35, Math.min(1.35, camPitch + dy * 0.0025));
};
document.addEventListener('mousemove', (e) => {
  if (document.pointerLockElement === canvas || dragging) look(e.movementX, e.movementY);
});
canvas.addEventListener('mousedown', (e) => {
  if (!ready) return;
  if (document.pointerLockElement !== canvas) {
    dragging = true;
    canvas.requestPointerLock?.()?.catch?.(() => {});
  }
});
addEventListener('mouseup', () => { dragging = false; });
canvas.addEventListener('wheel', (e) => {
  e.preventDefault();
  camDist = Math.max(0.8, Math.min(12, camDist * Math.exp(e.deltaY * 0.001)));
  if (firstPerson && e.deltaY > 0) firstPerson = false;
}, { passive: false });
// keep at least ~62 deg horizontally on tall (portrait phone) screens: widen the vertical field of view
function fitCamera() {
  camera.aspect = innerWidth / innerHeight;
  const hMin = THREE.MathUtils.degToRad(62);
  const vForH = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(hMin / 2) / camera.aspect));
  camera.fov = Math.min(100, Math.max(70, vForH));
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
}
addEventListener('resize', fitCamera);
fitCamera();

// ---------------------------------------------------------------- physics
const _fwd = new THREE.Vector3(), _right = new THREE.Vector3(), _want = new THREE.Vector3();
const _ray = new THREE.Ray(), _down = new THREE.Vector3(0, -1, 0);

function wishDir() {
  _fwd.set(-Math.sin(camYaw), 0, -Math.cos(camYaw));
  _right.set(Math.cos(camYaw), 0, -Math.sin(camYaw));
  _want.set(0, 0, 0);
  if (keys.KeyW || keys.ArrowUp) _want.add(_fwd);
  if (keys.KeyS || keys.ArrowDown) _want.sub(_fwd);
  if (keys.KeyD || keys.ArrowRight) _want.add(_right);
  if (keys.KeyA || keys.ArrowLeft) _want.sub(_right);
  if (_want.lengthSq() > 0) _want.normalize();
  analog = 1;
  if (debugMove) { _want.set(-Math.sin(debugMove.yaw), 0, -Math.cos(debugMove.yaw)); analog = debugMove.mag ?? 1; return _want; }
  if (touch && (touch.move.x || touch.move.y)) {       // joystick: direction + how far it is pushed
    const m = Math.min(1, Math.hypot(touch.move.x, touch.move.y));
    if (m > 0.12) {
      _want.set(0, 0, 0).addScaledVector(_fwd, touch.move.y).addScaledVector(_right, touch.move.x).normalize();
      analog = m;
    }
  }
  return _want;
}
let analog = 1, touch = null, debugMove = null, jumpBuf = 0;   // debugMove {yaw, mag, run}: tests walk in a fixed direction

function collide() {
  const r = worldOctree.capsuleIntersect(capsule);
  onFloor = false;
  if (!r) return;
  onFloor = r.normal.y > 0.35;
  if (!onFloor) vel.addScaledVector(r.normal, -r.normal.dot(vel));
  else if (vel.y < 0) vel.y = 0;
  if (r.depth >= 1e-10) capsule.translate(r.normal.multiplyScalar(r.depth));
}

function snapDown() {         // keep the feet on the ground when walking down steps and ramps
  _ray.set(capsule.start, _down);
  const hit = worldOctree.rayIntersect(_ray);
  if (hit && hit.distance - R < STEP_SNAP && hit.distance - R > 0.002) {
    capsule.translate(new THREE.Vector3(0, -(hit.distance - R), 0));
    onFloor = true; vel.y = 0;
  }
}

function physics(dt) {
  const want = wishDir();
  if (fly) {
    const sp = keys.ShiftLeft || keys.ShiftRight ? FLY_FAST : FLY;
    const look3 = new THREE.Vector3(); camera.getWorldDirection(look3);
    const v = new THREE.Vector3();
    if (keys.KeyW || keys.ArrowUp) v.add(look3);
    if (keys.KeyS || keys.ArrowDown) v.sub(look3);
    if (keys.KeyD || keys.ArrowRight) v.add(_right);
    if (keys.KeyA || keys.ArrowLeft) v.sub(_right);
    if (touch && (touch.move.x || touch.move.y)) v.addScaledVector(look3, touch.move.y).addScaledVector(_right, touch.move.x);
    if (keys.Space || touch?.up) v.y += 1;
    if (keys.KeyC || keys.ControlLeft || touch?.down) v.y -= 1;
    if (v.lengthSq() > 0) v.normalize().multiplyScalar(sp);
    vel.lerp(v, Math.min(1, 8 * dt));
    capsule.translate(vel.clone().multiplyScalar(dt));
    onFloor = false;
    return;
  }
  const wasOnFloor = grounded();
  let sp = keys.ShiftLeft || keys.ShiftRight || debugMove?.run ? RUN : WALK;
  if (touch && (touch.move.x || touch.move.y)) sp = analog > 0.85 ? RUN : WALK * Math.max(0.35, analog / 0.85);
  const accel = grounded() ? 14 : 2.5;
  vel.x += (want.x * sp - vel.x) * Math.min(1, accel * dt);
  vel.z += (want.z * sp - vel.z) * Math.min(1, accel * dt);
  if (touch?.jumpTap) { touch.jumpTap = false; jumpBuf = 0.25; }
  jumpBuf -= dt;
  if (grounded() && (jumpBuf > 0 || keys.Space || touch?.jump) && vel.y <= 0.01) { vel.y = JUMP; onFloor = false; airTime = 1; jumpBuf = 0; }
  if (!onFloor) vel.y -= GRAVITY * dt;
  capsule.translate(vel.clone().multiplyScalar(dt));
  collide();
  if (!onFloor && wasOnFloor && vel.y <= 0) snapDown();
  airTime = onFloor ? 0 : airTime + dt;
  if (capsule.start.y < -30) respawn();      // fell out of the world
}

// ---------------------------------------------------------------- camera
const _pivot = new THREE.Vector3(), _back = new THREE.Vector3(), _target = new THREE.Vector3();
function updateCamera() {
  _pivot.set(capsule.start.x, capsule.start.y - R + (firstPerson ? EYE : 1.55), capsule.start.z);
  _back.set(Math.sin(camYaw) * Math.cos(camPitch), Math.sin(camPitch), Math.cos(camYaw) * Math.cos(camPitch));
  let d = firstPerson ? 0 : camDist;
  if (d > 0 && worldOctree && !fly) {
    _ray.set(_pivot, _back);
    const hit = worldOctree.rayIntersect(_ray);
    if (hit && hit.distance < d + 0.2) d = Math.max(0.25, hit.distance - 0.2);
  }
  camera.position.copy(_pivot).addScaledVector(_back, d);
  charRoot.visible = !firstPerson && d > 1.05;
  _target.copy(_pivot).addScaledVector(_back, -1);
  camera.lookAt(_target);
  // sun + its shadow frustum follow the player (snapped to shadow texels to avoid shimmering)
  const texel = 90 / 4096;
  const fx = Math.round(_pivot.x / texel) * texel, fz = Math.round(_pivot.z / texel) * texel;
  sun.target.position.set(fx, 0, fz);
  sun.position.set(fx, 0, fz).addScaledVector(sunDir, -140);
}

// ---------------------------------------------------------------- HUD + places
let markers = {}, spaces = [], ready = false;
const toLocal = (p) => ({ x: p.x, y: -p.z, z: p.y });

function whereAmI(p) {
  let best = null, bestVol = Infinity;
  for (const s of spaces) for (const b of s.boxes) {
    if (p.x >= b.min[0] && p.x <= b.max[0] && p.z >= b.min[2] && p.z <= b.max[2] &&
        p.y >= b.min[1] - 0.5 && p.y <= b.max[1] + 0.5) {
      const vol = (b.max[0] - b.min[0]) * (b.max[2] - b.min[2]);
      if (vol < bestVol) { best = s.label; bestVol = vol; }
    }
  }
  return best || (p.z > 0 ? 'Jaffa Rd' : p.z < -63 ? 'Park HaMesila side' : 'Beit Romano');
}

let hudT = 0, frames = 0, fps = 0, lastWhere = '', toastTimer = 0;
function updateHud(dt) {
  frames++; hudT += dt;
  if (hudT < 0.25) return;
  fps = frames / hudT; frames = 0; hudT = 0;
  const feet = new THREE.Vector3(capsule.start.x, capsule.start.y - R, capsule.start.z);
  const L = toLocal(feet);
  const where = whereAmI(feet);
  $('where').textContent = where;
  if (TOUCH && where !== lastWhere && overlay.classList.contains('hidden')) {           // phones: no status panel, just the area name for a moment
    lastWhere = where;
    const t = $('toast'); t.textContent = where; t.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), 2200);
  }
  $('coords').textContent = `x ${L.x.toFixed(1)}  y ${L.y.toFixed(1)}  z ${L.z.toFixed(2)} m   ·   ${fps.toFixed(0)} fps`;
  $('mode').textContent = (fly ? 'flying' : grounded() ? 'walking' : 'in the air') + (firstPerson ? ' · first person' : '') +
    ' · ' + (lighting === 'baked' ? 'baked light' : 'live light') + (bakedMats.length && !TOUCH ? ' (L)' : '');
}

function yawFromFacing(f) { return f ? Math.atan2(-f[0], -f[2]) : 0; }

function placeList() {
  const groups = { 'Start here': [], 'Places': [], 'Entrances': [], 'Stairs': [] };
  const add = (g, label, pos, yaw) => groups[g].push({ label, pos, yaw });
  for (const [name, m] of Object.entries(markers)) {
    if (m.kind === 'start_area') add('Start here', m.label, m.centre, yawFromFacing(m.facing));
    else if (m.kind === 'objective_area') add('Places', m.label.split(':')[0], [m.centre[0], m.boxes[0].min[1], m.centre[2]]);
    else if (m.kind === 'space') add('Places', m.label, [m.centre[0], m.floor_m ?? m.centre[1], m.centre[2]]);
    else if (m.kind === 'entrance') {
      const i = m.inward || [0, 0, -1];
      add('Entrances', m.label.split('(')[0].trim(), [m.centre[0] - i[0] * 2.5, m.centre[1], m.centre[2] - i[2] * 2.5],
          Math.atan2(-i[0], -i[2]));
    } else if (m.kind === 'stair') {
      const b = m.boxes[0];
      add('Stairs', m.label.split('(')[0].trim() + ' (top)', [m.centre[0], b.max[1] + 0.1, m.centre[2]]);
    }
  }
  groups['Places'].sort((a, b) => a.label.localeCompare(b.label));
  return groups;
}

function buildPlaces() {
  const el = $('places');
  el.innerHTML = '';
  for (const [g, items] of Object.entries(placeList())) {
    if (!items.length) continue;
    const h = document.createElement('h3'); h.textContent = g; el.appendChild(h);
    for (const it of items) {
      const b = document.createElement('button');
      b.textContent = it.label;
      b.onclick = () => { teleport(it.pos[0], it.pos[1], it.pos[2], it.yaw); fly = false; togglePlaces(false); };
      el.appendChild(b);
    }
  }
}
function togglePlaces(show) {
  const el = $('places');
  const on = show ?? el.style.display !== 'block';
  el.style.display = on ? 'block' : 'none';
  $('placesBtn').classList.toggle('hidden', on || !ready || TOUCH);
  if (on) document.exitPointerLock?.();
}
$('placesBtn').onclick = () => togglePlaces(true);

function respawn() {
  // Jaffa Rd sidewalk east of the bus stop, facing the gate (camera behind = south-east, clear of the bus)
  const g = markers.entrance_gate_jaffa_rd;
  const gx = g ? g.centre[0] : 22.65, gz = g ? g.centre[2] : 0;
  const x = START[0], z = START[1];
  teleport(x, -0.17, z, Math.atan2(-(gx - x), -(gz - 10 - z)));   // look through the gate into the courtyard
  camPitch = 0.24; camDist = 3.7;
}
// sidewalk just east of the gate axis, a step south of the building line: the gate passage and the courtyard
// (string lights, TEDER.FM banner) frame the character; the camera stops short of the bus stop behind it
const START = [24.0, 0.3];           // glTF x, z (= local x 24.0, y -0.3)

// ---------------------------------------------------------------- lighting: baked lightmaps <-> live sun + sky
// Lightmap encoding (docs/export.md "Baked lighting"): 8-bit sRGB PNG, linear = srgb_to_linear(texel) * intensity,
// shaded = base colour * linear. three.js divides lightmaps by PI -> lightMapIntensity = intensity * PI.
let lighting = 'live';
const bakedMats = [];          // [material, intensity]

// baked light level under the character: ray down onto the visual meshes, read the lightmap texel at the hit's UV2
let lmPixels = null, lmW = 0, lmH = 0, lmScale = 2.5, lmT = 0;
const lmMeshes = [];
const _rc = new THREE.Raycaster(); _rc.far = 4;
function prepareLightProbe(tex, intensity) {
  try {
    const img = tex.image, S = TOUCH ? 1024 : 2048;
    const c = document.createElement('canvas'); c.width = c.height = S;
    const g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(img, 0, 0, S, S);
    lmPixels = g.getImageData(0, 0, S, S).data; lmW = lmH = S; lmScale = intensity;
  } catch (e) { console.warn('light probe', e); }
}
const s2l = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
function sampleLight(dt) {
  lmT -= dt;
  if (lmT > 0 || !lmPixels || lighting !== 'baked') return;
  lmT = 0.25;
  _rc.set(new THREE.Vector3(capsule.start.x, capsule.start.y + 0.2, capsule.start.z), _down);
  const hits = _rc.intersectObjects(lmMeshes, false);
  const h = hits.find((x) => x.uv1);
  if (!h) return;
  const u = THREE.MathUtils.clamp(h.uv1.x, 0, 1), v = THREE.MathUtils.clamp(h.uv1.y, 0, 1);
  const i = (Math.floor(v * (lmH - 1)) * lmW + Math.floor(u * (lmW - 1))) * 4;
  const L = (0.2126 * s2l(lmPixels[i]) + 0.7152 * s2l(lmPixels[i + 1]) + 0.0722 * s2l(lmPixels[i + 2])) * lmScale;
  // daylight in the courtyard is ~1.5-2.5 in these units; map so that sunlit = 1.2, deep shade ~0.35
  lightLevel = THREE.MathUtils.lerp(lightLevel, THREE.MathUtils.clamp(0.25 + L * 0.5, 0.25, 1.35), 0.6);
  character.setLightLevel(lightLevel);
}

// The lightmap is one large image (4096 x 4096, 64 MB decoded). GLTFLoader decodes it with createImageBitmap and
// returns null when the browser refuses (seen in the field on a Windows Chrome: low memory is the usual reason).
// Then: decode it once more through an <img> element; if that fails as well the viewer runs on live light.
const lmRetry = new Map();
function lightmapTexture(gltf, index) {
  return gltf.parser.getDependency('texture', index).then((t) => {
    if (t) return t;
    if (!lmRetry.has(index)) lmRetry.set(index, decodeTextureViaImg(gltf, index).catch((e) => {
      console.warn('baked lighting unavailable (lightmap image could not be decoded), using live light:', e.message || e);
      return null;
    }));
    return lmRetry.get(index);
  });
}
async function decodeTextureViaImg(gltf, index) {
  const json = gltf.parser.json, def = json.textures[index], image = json.images[def.source];
  if (image.bufferView === undefined) throw new Error('lightmap image is not embedded');
  const buf = await gltf.parser.getDependency('bufferView', image.bufferView);
  const url = URL.createObjectURL(new Blob([buf], { type: image.mimeType || 'image/png' }));
  try {
    const img = new Image();
    await new Promise((res, rej) => { img.onload = res; img.onerror = () => rej(new Error('image decode failed')); img.src = url; });
    // half size: a quarter of the memory, and still 10-50 cm per lightmap texel
    const S = Math.min(2048, img.naturalWidth), c = document.createElement('canvas');
    c.width = S; c.height = Math.round(S * img.naturalHeight / img.naturalWidth);
    c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
    const t = new THREE.CanvasTexture(c);
    t.flipY = false;               // glTF convention; colour space, channel and wrap are set by the caller
    t.name = def.name || 'lightmap';
    console.warn('lightmap decoded through <img> at ' + c.width + ' px after createImageBitmap failed');
    return t;
  } finally { URL.revokeObjectURL(url); }
}

async function wireLightmaps(gltf) {
  const jobs = [];
  gltf.scenes.forEach((s) => s.traverse((o) => {
    if (!o.isMesh) return;
    for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
      const lm = m.userData?.lightmap;
      if (!lm || m.userData.__lm) continue;
      m.userData.__lm = true;
      jobs.push(lightmapTexture(gltf, lm.texture).then((t) => {
        if (!t) return;            // lightmap image unusable in this browser: this material stays on live light
        if (!t.userData.__lmReady) {
          t.colorSpace = THREE.SRGBColorSpace;
          t.channel = lm.texCoord ?? 1;
          t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping;
          t.userData.__lmReady = true;
          t.needsUpdate = true;
        }
        m.lightMap = t;
        m.needsUpdate = true;
        bakedMats.push([m, lm.intensity ?? 1]);
        if (!lmPixels && t.image) prepareLightProbe(t, lm.intensity ?? 1);
        if (!lmMeshes.includes(o) && o.geometry.attributes.uv1 && !m.transparent && !m.alphaTest) lmMeshes.push(o);
      }));
    }
  }));
  await Promise.all(jobs);
}

function setLighting(mode) {
  if (mode === 'baked' && !bakedMats.length) mode = 'live';
  lighting = mode;
  const baked = mode === 'baked';
  for (const [m, k] of bakedMats) m.lightMapIntensity = baked ? k * Math.PI : 0;
  sun.visible = !baked;
  hemi.visible = !baked;
  // the walking figure has no lightmap: in baked mode it switches to matcap materials tinted by the light under it
  character.setMode(baked ? 'baked' : 'live');
  touch?.setState({ fly, firstPerson, lighting, canBake: bakedMats.length > 0 });
}

// ---------------------------------------------------------------- load
// manifest = {glb: name, bytes, parts: [{url, bytes}], markers: url}; parts are fetched in parallel (streamed for the
// progress bar), joined in order and parsed; the byte count is checked so a stale cached part can't slip in
async function loadParts(man, base) {
  const total = man.bytes, got = new Array(man.parts.length).fill(0);
  const show = () => {
    const n = got.reduce((a, b) => a + b, 0);
    setBar(n / total);
    setStatus(`Loading the model… ${(n / 1e6).toFixed(0)} / ${(total / 1e6).toFixed(0)} MB`);
  };
  const bufs = await Promise.all(man.parts.map(async (p, i) => {
    const r = await fetch(new URL(p.url, base));
    if (!r.ok) throw new Error(`model part ${i + 1}: HTTP ${r.status}`);
    const rd = r.body.getReader(), chunks = [];
    for (;;) {
      const { done, value } = await rd.read();
      if (done) break;
      chunks.push(value); got[i] += value.length; show();
    }
    const out = new Uint8Array(got[i]); let o = 0;
    for (const c of chunks) { out.set(c, o); o += c.length; }
    if (out.length !== p.bytes) throw new Error(`model part ${i + 1}: ${out.length} bytes, expected ${p.bytes}`);
    return out;
  }));
  const all = new Uint8Array(total); let o = 0;
  for (const b of bufs) { all.set(b, o); o += b.length; }
  return new GLTFLoader().parseAsync(all.buffer, new URL('.', base).href);
}

let man = null, manBase = null;
async function load() {
  if (MANIFEST) {
    manBase = new URL(MANIFEST, location.href).href;
    const r = await fetch(manBase, { cache: 'no-cache' });
    if (!r.ok) throw new Error('model manifest: HTTP ' + r.status);
    man = await r.json();
    if (man.variants) {             // {full: {...}, mobile: {...}}: lighter textures for phones
      const want = qs.get('quality') || (TOUCH ? 'mobile' : 'full');
      man = man.variants[want] || man.variants.full;
    }
    if (man.markers && !qs.get('markers')) MARKERS = new URL(man.markers, manBase).href;
  }
  try {
    const r = await fetch(MARKERS);
    if (r.ok) markers = (await r.json()).markers || {};
  } catch (e) { console.warn('markers', e); }
  spaces = Object.values(markers).filter((m) => (m.kind === 'space' || m.kind === 'objective_area') && m.boxes);
  const ref = markers.site_reference;
  if (ref?.sun?.direction_gltf) sunDir.fromArray(ref.sun.direction_gltf).normalize();

  const gltf = man ? await loadParts(man, manBase) : await new GLTFLoader().loadAsync(GLB, (e) => {
    setBar(e.total ? e.loaded / e.total : e.loaded / 34e6);
    setStatus(`Loading the model… ${(e.loaded / 1e6).toFixed(0)} MB`);
  });
  setBar(1);
  setStatus('Preparing textures and collision…');
  await new Promise((r) => setTimeout(r, 30));

  const visual = gltf.scenes.find((s) => s.name !== 'collision') || gltf.scene;
  const coll = gltf.scenes.find((s) => s.name === 'collision');
  const aniso = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const lamps = [];
  visual.traverse((o) => {
    if (o.isLight) lamps.push(o);
    if (!o.isMesh) return;
    let blend = false;
    for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
      for (const k of ['map', 'emissiveMap']) if (m[k]) m[k].anisotropy = aniso;
      if (m.transparent) blend = true;
    }
    o.castShadow = !blend;
    o.receiveShadow = true;
  });
  lamps.forEach((l) => l.removeFromParent());
  await wireLightmaps(gltf);
  setLighting(qs.get('light') === 'live' ? 'live' : 'baked');
  scene.add(visual);

  worldOctree = new Octree();
  if (coll) {
    // ?steps=1: walk on the real steps only (the Octree skips meshes outside its layer 0)
    if (qs.get('steps') === '1') {
      coll.traverse((o) => {
        let n = o; while (n && !/stair_ramps/.test(n.name)) n = n.parent;
        if (n && o.isMesh) o.layers.set(1);
      });
    }
    worldOctree.fromGraphNode(coll);
  } else {
    worldOctree.fromGraphNode(visual);
  }

  const at = qs.get('at') && markers[qs.get('at')];
  if (at) teleport(at.centre[0], at.centre[1], at.centre[2], yawFromFacing(at.facing));
  else respawn();
  buildPlaces();
  renderer.compile(scene, camera);
  ready = true;
  window.__viewer = { ready: true, teleport, camera, capsule, setYaw: (y, p) => { camYaw = y; if (p !== undefined) camPitch = p; },
                      keys, setLighting, move: (m) => { debugMove = m; }, setDist: (d) => { camDist = d; }, state: () => ({ onFloor: grounded(), fly, firstPerson, lighting,
                                                         lightmapped: bakedMats.length, pos: capsule.start.toArray() }) };
  $('hud').classList.remove('hidden');
  if (TOUCH) {
    setStatus('Tap to walk in. Left thumb: walk (push further to run). Right thumb: look. Pinch: zoom.');
    document.body.classList.add('touch');
    overlay.onclick = () => {
      overlay.classList.add('hidden');
      document.documentElement.requestFullscreen?.()?.catch?.(() => {});
      touch = setupTouch({
        surface: canvas,
        look: (dx, dy) => look(dx * 1.9, dy * 1.9),
        zoom: (f) => { camDist = Math.max(1.2, Math.min(12, camDist * f)); if (firstPerson && f > 1.02) firstPerson = false; },
        action: (a) => {
          if (a === 'view') firstPerson = !firstPerson;
          if (a === 'places') togglePlaces();
          if (a === 'light') setLighting(lighting === 'baked' ? 'live' : 'baked');
          if (a === 'fly') { fly = !fly; vel.set(0, 0, 0); }
          touch.setState({ fly, firstPerson, lighting, canBake: bakedMats.length > 0 });
        },
      });
      touch.setState({ fly, firstPerson, lighting, canBake: bakedMats.length > 0 });
      window.__viewer.touch = touch;
    };
  } else {
    setStatus('Click to walk in. Esc frees the mouse.');
    $('help').classList.remove('hidden');
    $('placesBtn').classList.remove('hidden');
    overlay.onclick = () => {
      overlay.classList.add('hidden');
      canvas.requestPointerLock?.()?.catch?.(() => {});
    };
  }
}

document.addEventListener('pointerlockchange', () => {
  if (document.pointerLockElement === canvas) togglePlaces(false);
});

load().catch((e) => {
  console.error(e);
  setStatus('Could not load the model: ' + (e.message || e) + (MANIFEST ? '. Try reloading the page.'
            : '. Serve the repo over http (tools/export/viewer/serve.sh) and build the .glb first (tools/export/export.sh).'));
});

// ---------------------------------------------------------------- loop
const timer = new THREE.Timer();
const SUBSTEPS = 5;
renderer.setAnimationLoop(() => {
  timer.update();
  const dt = Math.min(0.05, timer.getDelta());
  if (ready) {
    for (let i = 0; i < SUBSTEPS; i++) physics(dt / SUBSTEPS);
    animateCharacter(dt);
    sampleLight(dt);
    updateCamera();
    updateHud(dt);
  }
  renderer.render(scene, camera);
});
