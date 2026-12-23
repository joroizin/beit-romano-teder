// Procedural walking character for the walk-through viewer (no external assets: geometry + animation in code).
// A jointed figure (~1.75 m): hips -> spine -> chest -> neck -> head; shoulders -> upper arm -> forearm -> hand;
// hips -> thigh -> shin -> foot. Feet at y = 0, facing -Z.
// Gait is driven by the distance actually travelled (phase += speed / stride), so the feet don't skate; walk and run
// poses blend by speed; plus hip bob / sway / twist, counter-rotating chest, lean into speed and turns, knee lift on
// stairs, airborne + landing poses, idle breathing and glances.
// Two material sets: 'live' = MeshStandardMaterial (lit by the sun + sky), 'baked' = MeshMatcapMaterial (needs no
// lights; tinted by the baked light under the feet, see setLightLevel) so it sits in the lightmapped scene.
import * as THREE from 'three';

const TAU = Math.PI * 2;
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const lerp = (a, b, t) => a + (b - a) * t;

function matcapTexture() {
  // soft studio sphere: key light top-left-front, warm fill, dark rim at the bottom
  const S = 256, c = document.createElement('canvas');
  c.width = c.height = S;
  const g = c.getContext('2d');
  const img = g.createImageData(S, S);
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    const nx = (x + 0.5) / S * 2 - 1, ny = 1 - (y + 0.5) / S * 2;
    const r2 = nx * nx + ny * ny;
    const i = (y * S + x) * 4;
    if (r2 > 1) { img.data[i + 3] = 0; continue; }
    const nz = Math.sqrt(1 - r2);
    const key = Math.max(0, nx * -0.35 + ny * 0.62 + nz * 0.7);
    const fill = Math.max(0, nx * 0.5 + ny * -0.1 + nz * 0.86);
    const amb = 0.34 + 0.18 * ny;
    const v = amb + 0.62 * Math.pow(key, 1.3) + 0.16 * fill + 0.12 * Math.pow(key, 24);
    img.data[i] = clamp(v * 255 * 1.0, 0, 255);
    img.data[i + 1] = clamp(v * 255 * 0.97, 0, 255);
    img.data[i + 2] = clamp(v * 255 * 0.93, 0, 255);
    img.data[i + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function blobTexture() {
  const S = 128, c = document.createElement('canvas');
  c.width = c.height = S;
  const g = c.getContext('2d');
  const grd = g.createRadialGradient(S / 2, S / 2, 0, S / 2, S / 2, S / 2);
  grd.addColorStop(0, 'rgba(0,0,0,0.55)');
  grd.addColorStop(0.45, 'rgba(0,0,0,0.32)');
  grd.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, S, S);
  return new THREE.CanvasTexture(c);
}

export class Character {
  constructor() {
    this.root = new THREE.Group();
    this.palette = {
      skin: 0xc8946c, hair: 0x2b1d14, shirt: 0xe0633a, shirt2: 0xf2e9dc, jeans: 0x34496a,
      sole: 0xeeeae2, shoe: 0x26272b, eye: 0x1a1412, bag: 0x6e5a3c,
    };
    this.mats = { live: {}, baked: {} };
    const matcap = matcapTexture();
    for (const [k, col] of Object.entries(this.palette)) {
      this.mats.live[k] = new THREE.MeshStandardMaterial({ color: col, roughness: k === 'hair' ? 0.6 : 0.82 });
      this.mats.baked[k] = new THREE.MeshMatcapMaterial({ color: col, matcap });
      this.mats.baked[k].userData.base = new THREE.Color(col);
    }
    this.meshes = [];
    this._build();
    this.mode = 'live';
    // animation state
    this.phase = 0; this.t = 0; this.runW = 0; this.moveW = 0; this.airW = 0; this.land = 0;
    this.lean = 0; this.roll = 0; this.glance = 0; this.glanceT = 2; this.lastYaw = 0; this.yawRate = 0;
    this.joints = {};
    // blob shadow (placed by the viewer on the ground under the feet)
    this.blob = new THREE.Mesh(new THREE.CircleGeometry(0.42, 24),
      new THREE.MeshBasicMaterial({ map: blobTexture(), transparent: true, depthWrite: false,
                                    polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
    this.blob.rotation.x = -Math.PI / 2;
    this.blob.renderOrder = 2;
  }

  _mesh(geo, matKey, parent, x = 0, y = 0, z = 0) {
    const m = new THREE.Mesh(geo, this.mats.live[matKey]);
    m.userData.matKey = matKey;
    m.position.set(x, y, z);
    m.castShadow = true;
    parent.add(m);
    this.meshes.push(m);
    return m;
  }

  _limb(parent, len, r0, r1, matKey, cap = true) {
    // tapered segment hanging down from its pivot (radius r0 at the top, r1 at the bottom) + a joint sphere
    const seg = this._mesh(new THREE.CylinderGeometry(r0, r1, len, 14, 1), matKey, parent, 0, -len / 2, 0);
    if (cap) this._mesh(new THREE.SphereGeometry(r0, 14, 10), matKey, parent, 0, 0, 0);
    return seg;
  }

  _build() {
    const P = (x = 0, y = 0, z = 0) => { const g = new THREE.Group(); g.position.set(x, y, z); return g; };
    const HIP = 0.96;
    const hips = P(0, HIP, 0); this.root.add(hips);
    // pelvis (jeans): squashed lathe
    const pel = new THREE.LatheGeometry([[0.0, -0.1], [0.135, -0.1], [0.155, -0.02], [0.15, 0.06], [0.13, 0.1], [0, 0.1]]
      .map(([r, y]) => new THREE.Vector2(r, y)), 20);
    this._mesh(pel, 'jeans', hips).scale.set(1, 1, 0.72);
    // belt line
    this._mesh(new THREE.CylinderGeometry(0.133, 0.135, 0.025, 20), 'shoe', hips, 0, 0.09, 0).scale.set(1, 1, 0.72);
    const spine = P(0, 0.1, 0); hips.add(spine);
    const chest = P(0, 0.0, 0); spine.add(chest);
    // torso (t-shirt): lathe from waist to shoulders, flattened front-back
    const torso = new THREE.LatheGeometry([[0, -0.02], [0.128, -0.02], [0.125, 0.08], [0.14, 0.2], [0.158, 0.3],
                                           [0.16, 0.36], [0.13, 0.43], [0.06, 0.47], [0, 0.47]]
      .map(([r, y]) => new THREE.Vector2(r, y)), 22);
    this._mesh(torso, 'shirt', chest).scale.set(1.05, 1, 0.66);
    // collar
    this._mesh(new THREE.TorusGeometry(0.055, 0.012, 6, 16), 'shirt2', chest, 0, 0.452, 0).rotation.x = Math.PI / 2;
    // tote bag strap across the chest + bag on the right hip
    const strap = this._mesh(new THREE.BoxGeometry(0.035, 0.6, 0.012), 'bag', chest, 0.0, 0.2, -0.1);
    strap.rotation.z = 0.62;
    const strapB = this._mesh(new THREE.BoxGeometry(0.035, 0.6, 0.012), 'bag', chest, 0.0, 0.2, 0.1);
    strapB.rotation.z = 0.62;
    const bag = P(0.17, -0.05, 0.02); chest.add(bag);
    this._mesh(new THREE.BoxGeometry(0.05, 0.24, 0.22), 'bag', bag, 0, -0.1, 0);
    // neck + head
    const neck = P(0, 0.46, 0); chest.add(neck);
    this._mesh(new THREE.CylinderGeometry(0.045, 0.05, 0.09, 12), 'skin', neck, 0, 0.03, 0);
    const head = P(0, 0.09, 0); neck.add(head);
    this._mesh(new THREE.SphereGeometry(0.105, 24, 18), 'skin', head, 0, 0.1, 0).scale.set(0.92, 1.08, 1.0);
    // jaw / chin
    this._mesh(new THREE.SphereGeometry(0.07, 16, 10), 'skin', head, 0, 0.045, -0.035).scale.set(1.0, 0.8, 0.9);
    // hair: cap covering top + back, short fringe
    // top cap tilted back: hairline high on the forehead, low at the nape; a little volume on top
    const hairG = new THREE.SphereGeometry(0.114, 26, 14, 0, TAU, 0, Math.PI * 0.47);
    const hair = this._mesh(hairG, 'hair', head, 0, 0.112, 0.012); hair.scale.set(0.96, 1.12, 1.05);
    hair.rotation.x = 0.42;
    const back = this._mesh(new THREE.SphereGeometry(0.106, 18, 12, Math.PI * 0.08, Math.PI * 0.84, Math.PI * 0.2, Math.PI * 0.5),
      'hair', head, 0, 0.1, 0.014);
    back.rotation.y = Math.PI; back.scale.set(0.98, 1.05, 1.02);
    // ears, nose, eyes, brows
    for (const s of [-1, 1]) {
      this._mesh(new THREE.SphereGeometry(0.022, 10, 8), 'skin', head, s * 0.098, 0.095, 0.005).scale.set(0.5, 1, 0.8);
      this._mesh(new THREE.SphereGeometry(0.011, 8, 6), 'eye', head, s * 0.036, 0.112, -0.096);
      this._mesh(new THREE.BoxGeometry(0.03, 0.006, 0.008), 'hair', head, s * 0.036, 0.135, -0.097).rotation.z = -s * 0.12;
    }
    const nose = this._mesh(new THREE.ConeGeometry(0.014, 0.04, 8), 'skin', head, 0, 0.085, -0.108);
    nose.rotation.x = -Math.PI / 2 + 0.35;
    // arms: shoulder -> elbow -> wrist
    const arms = {};
    for (const s of [-1, 1]) {
      const sh = P(s * 0.185, 0.4, 0); chest.add(sh);
      this._limb(sh, 0.31, 0.057, 0.047, 'skin');
      // short sleeve over the top of the upper arm
      this._mesh(new THREE.CylinderGeometry(0.068, 0.063, 0.14, 14), 'shirt', sh, 0, -0.06, 0);
      this._mesh(new THREE.SphereGeometry(0.068, 14, 10), 'shirt', sh, 0, 0, 0);
      const el = P(0, -0.31, 0); sh.add(el);
      this._limb(el, 0.27, 0.046, 0.036, 'skin');
      const wr = P(0, -0.27, 0); el.add(wr);
      const hand = this._mesh(new THREE.SphereGeometry(0.044, 12, 10), 'skin', wr, 0, -0.048, -0.005);
      hand.scale.set(0.75, 1.25, 0.95);
      this._mesh(new THREE.SphereGeometry(0.017, 8, 6), 'skin', wr, s * -0.022, -0.03, -0.03);   // thumb
      arms[s] = { sh, el, wr };
    }
    // legs: hip -> knee -> ankle
    const legs = {};
    for (const s of [-1, 1]) {
      const hp = P(s * 0.088, -0.02, 0); hips.add(hp);
      this._limb(hp, 0.44, 0.088, 0.064, 'jeans');
      const kn = P(0, -0.44, 0); hp.add(kn);
      this._limb(kn, 0.43, 0.064, 0.05, 'jeans');
      // jeans hem
      this._mesh(new THREE.CylinderGeometry(0.055, 0.057, 0.03, 14), 'jeans', kn, 0, -0.405, 0);
      const an = P(0, -0.43, 0); kn.add(an);
      // sneaker: rounded upper + white sole, toe forward (-Z)
      const up = this._mesh(new THREE.CapsuleGeometry(0.045, 0.17, 6, 12), 'shoe', an, 0, -0.025, -0.045);
      up.rotation.x = Math.PI / 2; up.scale.set(1.0, 1.0, 0.75);
      this._mesh(new THREE.BoxGeometry(0.095, 0.022, 0.27), 'sole', an, 0, -0.06, -0.045);
      this._mesh(new THREE.BoxGeometry(0.03, 0.03, 0.1), 'sole', an, s * 0.047, -0.03, -0.02);   // side stripe
      legs[s] = { hp, kn, an };
    }
    this.parts = { hips, spine, chest, neck, head, arms, legs };
  }

  setMode(mode) {
    if (mode === this.mode) return;
    this.mode = mode;
    for (const m of this.meshes) m.material = this.mats[mode][m.userData.matKey];
    this.blob.material.opacity = mode === 'baked' ? 1 : 0.55;
  }

  // baked mode: brightness of the baked light where the character stands (1 = sunlit courtyard)
  setLightLevel(L) {
    const k = clamp(L, 0.12, 1.5);
    for (const m of Object.values(this.mats.baked)) m.color.copy(m.userData.base).multiplyScalar(k);
  }

  // s = {vel: Vector3, grounded, airTime, fly, vertical speed vy, lookYaw (camera yaw), facing yaw (root.rotation.y)}
  update(dt, s) {
    this.t += dt;
    const hs = Math.hypot(s.vel.x, s.vel.z);
    const yaw = this.root.rotation.y;
    let dy = yaw - this.lastYaw; dy = Math.atan2(Math.sin(dy), Math.cos(dy));
    this.yawRate = lerp(this.yawRate, dt > 0 ? dy / dt : 0, 1 - Math.exp(-8 * dt));
    this.lastYaw = yaw;

    const air = !s.grounded && !s.fly && s.airTime > 0.12;
    // landing impact: remember how fast we came down
    if (this._wasAir && !air && s.grounded) this.land = clamp(this._fallSpeed / 7, 0.15, 1);
    this._wasAir = air;
    this._fallSpeed = air ? Math.max(this._fallSpeed || 0, -s.vel.y) : 0;
    this.land *= Math.exp(-7 * dt);

    const k = (rate) => 1 - Math.exp(-rate * dt);
    this.moveW = lerp(this.moveW, s.fly ? 0 : smooth(0.08, 0.7, hs), k(10));
    this.runW = lerp(this.runW, smooth(2.6, 4.4, hs), k(6));
    this.airW = lerp(this.airW, air ? 1 : 0, k(air ? 10 : 14));
    const stairs = s.grounded && hs > 0.3 ? clamp(s.vel.y / 1.2, -1, 1) : 0;   // + up / - down

    // gait phase by distance: one cycle = two steps
    const stride = lerp(1.32, 2.5, this.runW);
    if (!air && !s.fly) this.phase += TAU * hs / stride * dt;
    const p = this.phase;

    const { hips, spine, chest, neck, head, arms, legs } = this.parts;
    const W = this.moveW, Rw = this.runW, A = this.airW;

    // ---- hips: bob, sway, twist, lateral shift
    const bobWalk = 0.024 * Math.cos(2 * p), bobRun = -0.05 * Math.cos(2 * p) + 0.02;
    const idleBreath = Math.sin(this.t * TAU / 4.2);
    let hipY = 0.96 + W * lerp(bobWalk, bobRun, Rw) - 0.1 * this.land - 0.05 * Rw * W + 0.004 * idleBreath * (1 - W);
    hipY -= 0.03 * Math.max(0, -stairs) * W;
    hipY = lerp(hipY, 0.92, A);
    hips.position.y = hipY;
    hips.position.x = W * (1 - Rw) * 0.018 * Math.sin(p) + (1 - W) * 0.012 * Math.sin(this.t * 0.7);
    hips.rotation.y = W * lerp(0.13, 0.2, Rw) * Math.sin(p);
    hips.rotation.z = W * 0.045 * Math.sin(p) * (1 - Rw);

    // ---- torso: lean with speed / acceleration, counter twist, roll into turns, breathing
    const leanT = W * lerp(0.05, 0.24, Rw) + 0.12 * A + 0.08 * this.land + 0.06 * Math.max(0, stairs);
    this.lean = lerp(this.lean, leanT, k(6));
    const rollT = clamp(-this.yawRate * hs * 0.045, -0.28, 0.28);
    this.roll = lerp(this.roll, rollT, k(6));
    spine.rotation.set(-this.lean, -hips.rotation.y * 1.6, -hips.rotation.z * 0.6 + this.roll);
    chest.scale.set(1, 1 + 0.012 * idleBreath * (1 - W), 1 + 0.02 * idleBreath * (1 - W));

    // ---- head: steady + glances when idle; looks a bit toward the camera direction
    this.glanceT -= dt;
    if (this.glanceT < 0) { this.glanceT = 2.5 + Math.random() * 3.5; this.glance = (Math.random() - 0.5) * 1.1; }
    let rel = (s.lookYaw ?? yaw) - yaw; rel = Math.atan2(Math.sin(rel), Math.cos(rel));
    const headYawT = clamp((1 - W) * (0.5 * this.glance + 0.35 * clamp(rel, -1.2, 1.2)) + W * 0.25 * clamp(rel, -1, 1), -0.9, 0.9)
                     - spine.rotation.y - hips.rotation.y;
    head.rotation.y = lerp(head.rotation.y, headYawT, k(4));
    head.rotation.x = lerp(head.rotation.x, this.lean * 0.6 - 0.04 * idleBreath * (1 - W), k(6));
    neck.rotation.z = -this.roll * 0.4;

    // ---- legs
    for (const sd of [-1, 1]) {
      const L = legs[sd];
      const q = p + (sd < 0 ? 0 : Math.PI);
      const sw = Math.cos(q);                      // > 0: leg swinging forward
      // walk
      const thW = 0.42 * Math.sin(q) + 0.06;
      const knW = 0.08 + 0.12 * Math.max(0, Math.sin(q)) + 0.78 * Math.pow(Math.max(0, sw), 1.6) * (1 + 0.5 * Math.max(0, stairs));
      // run
      const thR = 0.7 * Math.sin(q) + 0.18;
      const knR = 0.35 + 1.45 * Math.pow(Math.max(0, sw), 1.2) + 0.25 * Math.max(0, -Math.sin(q));
      let th = lerp(thW + 0.12 * Math.max(0, stairs) * Math.max(0, sw), thR, Rw);
      let kn = lerp(knW, knR, Rw);
      // idle: weight shift, slight knee softness
      const idleTh = 0.02 * sd * Math.sin(this.t * 0.7), idleKn = 0.06;
      th = lerp(idleTh, th, W); kn = lerp(idleKn, kn, W);
      // air: tuck, one leg forward
      th = lerp(th, sd < 0 ? 0.55 : 0.15, A); kn = lerp(kn, sd < 0 ? 0.9 : 0.55, A);
      // landing squat
      th += 0.35 * this.land; kn += 0.7 * this.land;
      L.hp.rotation.x = lerp(L.hp.rotation.x, th, k(22));
      L.kn.rotation.x = lerp(L.kn.rotation.x, -kn, k(22));
      // foot roughly flat; toe-off at the back of the stride, toes up before heel strike
      const toe = W * ((1 - Rw) * (0.3 * Math.max(0, -Math.sin(q)) * Math.max(0, -sw) - 0.15 * Math.max(0, Math.sin(q)) * Math.max(0, sw))
                       + Rw * 0.25 * Math.max(0, -sw));
      L.an.rotation.x = lerp(L.an.rotation.x, -(th - kn) * 0.9 + toe + 0.2 * A, k(22));
      L.hp.rotation.z = sd * lerp(0.03, 0.12, A);
    }

    // ---- arms (opposite to the legs)
    for (const sd of [-1, 1]) {
      const a = arms[sd];
      const q = p + (sd < 0 ? Math.PI : 0);
      let sh = W * lerp(0.36, 0.75, Rw) * Math.sin(q) + 0.04;
      let el = lerp(0.22 + 0.12 * Math.max(0, Math.sin(q)) * W, 1.45, Rw * W) + 0.05;
      let ab = sd * lerp(0.07, 0.14, Rw * W);
      // idle: arms relaxed, tiny breathing swing
      sh += (1 - W) * 0.03 * idleBreath;
      // air: arms up and out
      sh = lerp(sh, -0.35, A); el = lerp(el, 0.6, A); ab = lerp(ab, sd * 0.75, A);
      sh -= 0.2 * this.land; ab += sd * 0.25 * this.land;
      a.sh.rotation.x = lerp(a.sh.rotation.x, sh, k(18));
      a.sh.rotation.z = lerp(a.sh.rotation.z, ab, k(18));
      a.el.rotation.x = lerp(a.el.rotation.x, el, k(18));
      a.wr.rotation.x = 0.1;
      if (s.fly) { a.sh.rotation.z = lerp(a.sh.rotation.z, sd * 1.2, k(6)); a.sh.rotation.x = lerp(a.sh.rotation.x, 0.1, k(6)); }
    }
    if (s.fly) { hips.rotation.x = lerp(hips.rotation.x, 0.25, k(4)); } else { hips.rotation.x = lerp(hips.rotation.x, 0, k(8)); }
  }
}
