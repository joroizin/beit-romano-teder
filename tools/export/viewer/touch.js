// On-screen touch controls for phones / tablets.
//  * left part of the screen: a floating joystick appears under the thumb (push further = run);
//  * right part: drag to look, pinch (two fingers) to zoom the third-person camera;
//  * buttons: Jump (big), and a column with View (1st/3rd person), Places, Light (baked/live), Fly; Up/Down in fly.
// The viewer reads `touch.move` ({x, y} in -1..1, y = forward) every frame and gets callbacks for the rest.
const css = `
#tc { position: fixed; inset: 0; pointer-events: none; z-index: 5; user-select: none; -webkit-user-select: none; }
#tc .joy { position: absolute; width: 132px; height: 132px; margin: -66px 0 0 -66px; border-radius: 50%;
  background: rgba(20,22,27,.28); border: 2px solid rgba(255,255,255,.35); display: none; }
#tc .joy .knob { position: absolute; left: 50%; top: 50%; width: 58px; height: 58px; margin: -29px 0 0 -29px;
  border-radius: 50%; background: rgba(242,239,232,.75); box-shadow: 0 2px 8px rgba(0,0,0,.35); }
#tc .hint { position: absolute; left: 22px; bottom: 22px; width: 132px; height: 132px; border-radius: 50%;
  border: 2px dashed rgba(255,255,255,.35); display: flex; align-items: center; justify-content: center;
  color: rgba(255,255,255,.75); font: 600 12px/1.2 -apple-system, system-ui, sans-serif; text-align: center;
  text-shadow: 0 1px 3px rgba(0,0,0,.6); }
#tc button { pointer-events: auto; position: absolute; border: 0; border-radius: 50%; color: #f2efe8;
  background: rgba(20,22,27,.55); backdrop-filter: blur(4px); -webkit-backdrop-filter: blur(4px);
  font: 600 12px/1 -apple-system, system-ui, sans-serif; touch-action: none; -webkit-tap-highlight-color: transparent; }
#tc button.on { background: rgba(230,178,92,.85); color: #1b1d22; }
#tc button:active { transform: scale(.94); }
#tc .jump { right: 26px; bottom: 30px; width: 78px; height: 78px; font-size: 14px; }
#tc .col { position: absolute; right: 14px; top: 64px; display: flex; flex-direction: column; gap: 10px; }
#tc .col button { position: static; width: 52px; height: 52px; }
#tc .up { right: 120px; bottom: 96px; width: 56px; height: 56px; display: none; }
#tc .down { right: 120px; bottom: 30px; width: 56px; height: 56px; display: none; }
#tc.fly .up, #tc.fly .down { display: block; }
@media (max-height: 420px) { #tc .col { top: 10px; } #tc .col button { width: 46px; height: 46px; } }
`;

export function isTouchDevice() {
  return matchMedia('(pointer: coarse)').matches || (navigator.maxTouchPoints > 0 && 'ontouchstart' in window);
}

export function setupTouch(cb) {
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  const root = document.createElement('div'); root.id = 'tc';
  root.innerHTML = `<div class="hint">move<br>here</div><div class="joy"><div class="knob"></div></div>
    <button class="jump">Jump</button><button class="up">Up</button><button class="down">Down</button>
    <div class="col"><button data-a="view">View</button><button data-a="places">Places</button>
    <button data-a="light">Light</button><button data-a="fly">Fly</button></div>`;
  document.body.appendChild(root);
  const joy = root.querySelector('.joy'), knob = root.querySelector('.knob'), hint = root.querySelector('.hint');
  const R = 56;
  const t = { move: { x: 0, y: 0 }, jump: false, up: false, down: false, root };
  let joyId = null, jx0 = 0, jy0 = 0;
  const looks = new Map();             // touch id -> {x, y}
  let pinch0 = null;

  const hold = (el, key) => {
    el.addEventListener('pointerdown', (e) => {
      e.preventDefault(); t[key] = true; if (key === 'jump') t.jumpTap = true; el.setPointerCapture?.(e.pointerId);
    });
    for (const ev of ['pointerup', 'pointercancel', 'lostpointercapture']) el.addEventListener(ev, () => { t[key] = false; });
  };
  hold(root.querySelector('.jump'), 'jump');
  hold(root.querySelector('.up'), 'up');
  hold(root.querySelector('.down'), 'down');
  for (const b of root.querySelectorAll('.col button')) {
    b.addEventListener('pointerdown', (e) => { e.preventDefault(); cb.action?.(b.dataset.a); });
  }
  t.setState = (s) => {
    root.classList.toggle('fly', !!s.fly);
    root.querySelector('[data-a=fly]').classList.toggle('on', !!s.fly);
    root.querySelector('[data-a=view]').textContent = s.firstPerson ? '3rd' : '1st';
    root.querySelector('[data-a=light]').textContent = s.lighting === 'baked' ? 'Live' : 'Baked';
    root.querySelector('[data-a=light]').style.display = s.canBake ? '' : 'none';
  };

  const target = cb.surface;          // the canvas: joystick + look gestures start here
  const leftSide = (x) => x < innerWidth * 0.45;
  target.addEventListener('touchstart', (e) => {
    e.preventDefault();
    for (const tt of e.changedTouches) {
      if (joyId === null && leftSide(tt.clientX)) {
        joyId = tt.identifier; jx0 = tt.clientX; jy0 = tt.clientY;
        joy.style.left = jx0 + 'px'; joy.style.top = jy0 + 'px'; joy.style.display = 'block';
        knob.style.transform = ''; hint.style.display = 'none';
      } else {
        looks.set(tt.identifier, { x: tt.clientX, y: tt.clientY });
      }
    }
    if (looks.size === 2) { const [a, b] = [...looks.values()]; pinch0 = Math.hypot(a.x - b.x, a.y - b.y); }
  }, { passive: false });
  target.addEventListener('touchmove', (e) => {
    e.preventDefault();
    for (const tt of e.changedTouches) {
      if (tt.identifier === joyId) {
        let dx = tt.clientX - jx0, dy = tt.clientY - jy0;
        const d = Math.hypot(dx, dy);
        if (d > R) { dx *= R / d; dy *= R / d; }
        knob.style.transform = `translate(${dx}px, ${dy}px)`;
        t.move.x = dx / R; t.move.y = -dy / R;
      } else if (looks.has(tt.identifier)) {
        const o = looks.get(tt.identifier);
        if (looks.size === 1) cb.look?.(tt.clientX - o.x, tt.clientY - o.y);
        o.x = tt.clientX; o.y = tt.clientY;
      }
    }
    if (looks.size === 2 && pinch0) {
      const [a, b] = [...looks.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      cb.zoom?.(pinch0 / Math.max(1, d));
      pinch0 = d;
    }
  }, { passive: false });
  const end = (e) => {
    for (const tt of e.changedTouches) {
      if (tt.identifier === joyId) {
        joyId = null; t.move.x = t.move.y = 0; joy.style.display = 'none';
      }
      looks.delete(tt.identifier);
    }
    if (looks.size < 2) pinch0 = null;
  };
  target.addEventListener('touchend', end);
  target.addEventListener('touchcancel', end);
  return t;
}
