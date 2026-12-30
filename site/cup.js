// The cup in the header. One bean floats for each story of the day; reading a story drops its bean into the cup and
// the coffee rises, and its latte art gets clearer. Loaded after the page works, and never needed by it.
import * as T from "./vendor/three.min.js";

const TAU = Math.PI * 2, FLOOR = 0.95, FULL = 1.8;                  // coffee height when empty and when full
const ease = (t) => t * t * (3 - 2 * t);
const wide = (y) => 0.72 + 0.66 * (1 - Math.pow(1 - Math.min(1, Math.max(0, y) / 1.25), 2.3)) + 0.035 * y;  // inner radius at a height
function dice(seed) { return () => (seed = (seed * 16807) % 2147483647) / 2147483647; }     // the same speckles every time

function paint(size, draw) {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  draw(c.getContext("2d"), size);
  const t = new T.CanvasTexture(c);
  t.colorSpace = T.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}
function coffee(art) {
  return paint(1024, (g, n) => {
    const m = n / 2, f = g.createRadialGradient(m, m, 0, m, m, m), roll = dice(11);
    for (const [at, c] of [[0, "#8f5a30"], [0.6, "#7d4c27"], [0.86, "#6b3d1e"], [0.95, "#9c6a3c"], [1, "#4a2814"]]) f.addColorStop(at, c);
    g.fillStyle = f; g.fillRect(0, 0, n, n);
    g.translate(m, m);
    if (!art) {                                                  // crema: slow swirls and a few small bubbles
      for (let i = 0; i < 240; i++) {
        const q = roll() * TAU, d = Math.sqrt(roll()) * m * 0.92, w = 0.15 + roll() * 0.5;
        g.strokeStyle = roll() > 0.5 ? "rgba(226,160,92,.1)" : "rgba(64,26,8,.12)"; g.lineWidth = 3 + roll() * 12;
        g.beginPath(); g.arc(0, 0, d, q, q + w); g.stroke();
      }
      for (let i = 0; i < 60; i++) {
        const q = roll() * TAU, d = m * (0.84 + roll() * 0.1);
        g.fillStyle = "rgba(236,186,124,.5)"; g.beginPath(); g.arc(Math.cos(q) * d, Math.sin(q) * d, 1.5 + roll() * 4, 0, TAU); g.fill();
      }
      return;
    }
    g.clearRect(-m, -m, n, n);
    g.fillStyle = "#fff3e2"; g.shadowColor = "rgba(255,226,190,.8)"; g.shadowBlur = 10;
    for (let i = 0; i < 7; i++) {                                // a rosetta: thin leaves on both sides, then a heart
      const y = 270 - i * 74, w = 330 * Math.sin(0.75 + i * 0.27), up = 104 - i * 5;
      for (const k of [-1, 1]) {
        g.beginPath(); g.moveTo(0, y + 40); g.bezierCurveTo(k * w * 0.45, y + 34, k * w * 0.9, y - up * 0.35, k * w, y - up);
        g.bezierCurveTo(k * w * 0.8, y - up * 0.3, k * w * 0.4, y - 4, 0, y - 2); g.fill();
      }
    }
    g.beginPath(); g.moveTo(0, -196); g.bezierCurveTo(-150, -268, -112, -384, 0, -322); g.bezierCurveTo(112, -384, 150, -268, 0, -196); g.fill();
    g.beginPath(); g.moveTo(-5, 330); g.lineTo(-2, -300); g.lineTo(2, -300); g.lineTo(5, 330); g.fill();
  });
}
// Speckled stoneware: `bands` are glaze colours along the shape, from its first point (0) to its last (1).
function stoneware(bands, seed) {
  return paint(1024, (g, n) => {
    const f = g.createLinearGradient(0, n, 0, 0), roll = dice(seed);
    for (const [at, c] of bands) f.addColorStop(at, c);
    g.fillStyle = f; g.fillRect(0, 0, n, n);
    for (let i = 0; i < 260; i++) {                              // uneven glaze
      const x = roll() * n, y = roll() * n, d = 20 + roll() * 70, h = g.createRadialGradient(x, y, 0, x, y, d), c = roll() > 0.5 ? "255,240,214" : "120,72,38";
      h.addColorStop(0, `rgba(${c},.07)`); h.addColorStop(1, `rgba(${c},0)`);
      g.fillStyle = h; g.fillRect(x - d, y - d, d * 2, d * 2);
    }
    for (let i = 0; i < 2600; i++) {                             // iron speckles, mostly tiny
      const d = 0.7 + Math.pow(roll(), 7) * 2.6;
      g.fillStyle = `rgba(84,56,36,${0.2 + roll() * 0.5})`;
      g.beginPath(); g.ellipse(roll() * n, roll() * n, d * 0.55, d, 0, 0, TAU); g.fill();
    }
  });
}
function walnut() {
  return paint(1024, (g, n) => {
    const roll = dice(5);
    g.fillStyle = "#4c3425"; g.fillRect(0, 0, n, n);
    for (let i = 0; i < 420; i++) {
      const y = roll() * n, a = 6 + roll() * 22, b = roll() * 6;
      g.strokeStyle = roll() > 0.55 ? `rgba(28,13,6,${0.1 + roll() * 0.25})` : `rgba(150,112,80,${0.05 + roll() * 0.14})`;
      g.lineWidth = 0.7 + roll() * 4;
      g.beginPath(); g.moveTo(0, y);
      for (let x = 0; x <= n; x += 32) g.lineTo(x, y + Math.sin(x / 170 + b) * a * 0.5 + Math.sin(x / 61 + b) * 2);
      g.stroke();
    }
  });
}
function softDisc(rgb) {
  return paint(128, (g, n) => {
    const f = g.createRadialGradient(n / 2, n / 2, 0, n / 2, n / 2, n / 2);
    f.addColorStop(0, `rgba(${rgb},1)`); f.addColorStop(0.45, `rgba(${rgb},.45)`); f.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = f; g.fillRect(0, 0, n, n);
  });
}
function room(renderer) {                                          // soft window light, for the reflections
  const s = new T.Scene(), box = new T.BoxGeometry(1, 1, 1);
  s.background = new T.Color("#3a2219");
  const panel = (color, power, x, y, z, w, h, d) => {
    const m = new T.Mesh(box, new T.MeshBasicMaterial({ color: new T.Color(color).multiplyScalar(power) }));
    m.position.set(x, y, z); m.scale.set(w, h, d); s.add(m);
  };
  panel("#ffe2b8", 9, -7, 5, 3, 0.2, 5, 4); panel("#ffffff", 5, 3, 8, 2, 5, 0.2, 5); panel("#ffb765", 3, 8, 1, -3, 0.2, 6, 5);
  const gen = new T.PMREMGenerator(renderer), map = gen.fromScene(s, 0.05).texture;
  gen.dispose();
  return map;
}
function beanShape() {
  const g = new T.SphereGeometry(0.17, 28, 20), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    let x = p.getX(i) * 0.78, y = p.getY(i) * 1.18, z = p.getZ(i) * 0.62;
    if (z > 0) z = z * 0.55 - 0.05 * Math.exp(-Math.pow((x - 0.02 * Math.sin(y * 18)) / 0.022, 2));    // flat side with its crease
    p.setXYZ(i, x, y, z);
  }
  g.computeVertexNormals();
  return g;
}

export function startCup(canvas) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "low-power" });
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.shadowMap.enabled = true;
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(30, 1, 0.1, 60);
  scene.environment = room(renderer);
  scene.environmentIntensity = 0.5;
  const sun = new T.DirectionalLight("#ffe3bf", 3.3);              // low window light from the left, as in the photos
  sun.position.set(-5.5, 6.5, 3.2);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024); sun.shadow.radius = 5; sun.shadow.bias = -0.002; sun.shadow.normalBias = 0.07;
  Object.assign(sun.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4, near: 1, far: 18 });
  scene.add(sun, new T.HemisphereLight("#ffe9cf", "#2a1712", 0.45));

  const all = new T.Group(), cup = new T.Group();
  scene.add(all); all.add(cup);
  const solid = (m) => { m.castShadow = m.receiveShadow = true; return m; };
  const clay = (map) => new T.MeshPhysicalMaterial({ map, roughness: 0.55, clearcoat: 0.35, clearcoatRoughness: 0.4, side: T.DoubleSide });
  // turns a smooth line through the points; even spacing keeps the speckles even
  const turned = (pts, n) => new T.LatheGeometry(new T.CatmullRomCurve3(pts.map(([x, y]) => new T.Vector3(x, y, 0)), false, "catmullrom", 0.35)
    .getSpacedPoints(n).map((v) => new T.Vector2(Math.max(0, v.x), v.y)), 112);

  const body = [[0, 0.06], [0.62, 0.06], [0.66, 0], [0.76, 0], [0.8, 0.07]];
  for (let i = 1; i <= 15; i++) body.push([wide(i / 8) + 0.1, 0.05 + i / 8]);
  body.push([1.545, 2.03], [1.51, 2.07], [1.465, 2.04]);
  for (let i = 15; i >= 1; i--) body.push([wide(i / 8), 0.08 + i / 8]);
  body.push([0.6, 0.13], [0, 0.12]);
  cup.add(solid(new T.Mesh(turned(body, 120), clay(stoneware([[0, "#9c8468"], [0.15, "#ab9478"], [0.21, "#d6c9b4"], [0.28, "#ece3d3"],
    [0.455, "#e6dbc8"], [0.474, "#a58765"], [0.488, "#6f4d35"], [0.502, "#a58765"], [0.525, "#e2d7c4"], [1, "#d3c6b0"]], 7)))));

  const curve = new T.CatmullRomCurve3([[1.42, 1.66], [1.78, 1.74], [2.14, 1.52], [2.15, 1.08], [1.82, 0.74], [1.2, 0.68]].map(([x, y]) => new T.Vector3(x, y, 0)));
  const ear = new T.TubeGeometry(curve, 72, 0.115, 20), ep = ear.attributes.position, mid = new T.Vector3();
  for (let i = 0; i <= 72; i++) {                                 // a flat strap that widens where it joins the cup
    curve.getPointAt(i / 72, mid);
    const k = 1 + 0.45 * Math.pow(Math.abs(i / 36 - 1), 6);
    for (let j = 0; j <= 20; j++) {
      const v = i * 21 + j;
      ep.setXYZ(v, mid.x + (ep.getX(v) - mid.x) * k, mid.y + (ep.getY(v) - mid.y) * k, ep.getZ(v) * k * 1.5);
    }
  }
  ear.computeVertexNormals();
  cup.add(solid(new T.Mesh(ear, clay(stoneware([[0, "#e8decd"], [1, "#e4d9c6"]], 23)))));

  const plate = solid(new T.Mesh(turned([[0, 0], [0.78, 0], [0.9, 0.015], [1.0, 0.06], [1.5, 0.1], [2.05, 0.24], [2.3, 0.34], [2.36, 0.33], [2.33, 0.27], [2.0, 0.12],
    [1.4, -0.03], [1.2, -0.12], [0, -0.12]], 110), clay(stoneware([[0, "#d8ccb7"], [0.2, "#ddd2be"], [0.43, "#e8decd"], [0.462, "#a58765"], [0.482, "#6f4d35"], [0.51, "#a58765"], [1, "#9c8468"]], 41))));
  const board = solid(new T.Mesh(new T.CylinderGeometry(2.95, 2.88, 0.24, 112), [0, 1, 2].map((i) =>
    new T.MeshPhysicalMaterial({ map: i === 1 ? walnut() : null, color: i === 1 ? "#ffffff" : "#3a2013", roughness: 0.62 }))));
  board.position.y = -0.24; board.rotation.y = 0.5;
  const under = new T.Mesh(new T.PlaneGeometry(3.1, 3.1), new T.MeshBasicMaterial({ map: softDisc("48,22,8"), transparent: true, opacity: 0.6, depthWrite: false }));
  under.rotation.x = -Math.PI / 2; under.position.y = 0.11;       // where the cup meets the saucer
  all.add(plate, board, under);
  const shade = new T.Mesh(new T.PlaneGeometry(9, 9), new T.MeshBasicMaterial({ map: softDisc("10,4,2"), transparent: true, opacity: 0.85, depthWrite: false }));
  shade.rotation.x = -Math.PI / 2; shade.position.y = -0.37;
  all.add(shade);

  const disc = new T.CircleGeometry(1, 80), look = { roughness: 0.32, clearcoat: 0.5, clearcoatRoughness: 0.15 };
  const black = new T.Mesh(disc, new T.MeshPhysicalMaterial({ map: coffee(false), ...look }));
  const latte = new T.Mesh(disc, new T.MeshPhysicalMaterial({ map: coffee(true), ...look, roughness: 0.45, transparent: true, opacity: 0 }));
  black.rotation.x = latte.rotation.x = -Math.PI / 2;
  latte.rotation.z = 0.25;
  black.receiveShadow = latte.receiveShadow = true;
  cup.add(black, latte);
  const ring = new T.Mesh(new T.RingGeometry(0.9, 1, 64), new T.MeshBasicMaterial({ color: "#f0c48c", transparent: true, opacity: 0, depthWrite: false }));
  ring.rotation.x = -Math.PI / 2;
  cup.add(ring);

  const puff = softDisc("255,240,224"), steam = [];
  for (let i = 0; i < 9; i++) {
    const s = new T.Sprite(new T.SpriteMaterial({ map: puff, transparent: true, opacity: 0, depthWrite: false }));
    steam.push({ s, at: i / 9, turn: i * 2.4 });
    cup.add(s);
  }

  const shape = beanShape(), skin = new T.MeshPhysicalMaterial({ color: "#6b3a1e", roughness: 0.42, clearcoat: 0.45, clearcoatRoughness: 0.35 });
  for (const [x, z, turn] of [[-2.52, 0.7, 0.4], [-2.3, 1.25, 2.1], [-2.62, 0.2, 1.2], [1.2, 2.42, 0.9], [0.75, 2.6, 2.6]]) {   // a few at rest on the board
    const b = solid(new T.Mesh(shape, skin));
    b.position.set(x, -0.02, z); b.rotation.set(-Math.PI / 2, 0, turn); all.add(b);
  }
  let beans = [], level = FLOOR, target = FLOOR, art = 0, artTo = 0, splash = 1, known = false;
  function makeBeans(n) {
    for (const b of beans) all.remove(b.mesh);
    beans = Array.from({ length: n }, (_, i) => {
      const mesh = solid(new T.Mesh(shape, skin)), a = i * 2.39996;       // golden angle: evenly spread, never in rows
      mesh.rotation.set(a * 3, a * 5, a);
      all.add(mesh);
      return { mesh, a, r: 2.5 + 0.6 * ((i * 0.618) % 1), y: 1.3 + 2.1 * ((i * 0.382) % 1), t: 0, in: false, hit: false };
    });
  }
  function set(read, total) {
    if (beans.length !== total) { makeBeans(total); known = false; }
    beans.forEach((b, i) => {
      const into = i < read;
      if (into !== b.in) { b.in = into; b.hit = false; if (!known) { b.t = into ? 1 : 0; b.hit = into; } }
    });
    target = FLOOR + (FULL - FLOOR) * (total ? read / total : 0);
    artTo = total ? Math.pow(read / total, 0.8) : 0;               // the pattern gets clearer with every story
    if (!known) { level = target; art = artTo; }
    known = true;
    if (!running) frame(performance.now());
  }

  const aim = { x: 0, y: 0 }, now = { x: 0, y: 0 };
  let spin = 0, push = 0, grab = null;
  addEventListener("pointermove", (e) => {
    aim.x = (e.clientX / innerWidth) * 2 - 1; aim.y = (e.clientY / innerHeight) * 2 - 1;
    if (grab !== null) { push = (e.clientX - grab) * 0.008; spin += push; grab = e.clientX; }
  }, { passive: true });
  canvas.addEventListener("pointerdown", (e) => { grab = e.clientX; });
  for (const n of ["pointerup", "pointercancel"]) addEventListener(n, () => { grab = null; });

  function size() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const far = Math.max(13.4, 12.6 / Math.min(1.1, camera.aspect));
    camera.position.set(0, far * 0.6, far * 0.8);
    camera.lookAt(0, 0.95, 0);
    camera.updateProjectionMatrix();
  }
  const mouth = new T.Vector3(), home = new T.Vector3();
  let running = false, seen = true, last = 0;
  function frame(ms) {
    const dt = Math.min(0.05, (ms - last) / 1000 || 0.016), s = ms / 1000;
    last = ms;
    now.x += (aim.x - now.x) * dt * 3; now.y += (aim.y - now.y) * dt * 3;
    if (grab === null) { push *= 1 - dt * 2.5; spin += push; }
    all.rotation.set(now.y * 0.07, -0.55 + now.x * 0.22 + spin + Math.sin(s * 0.35) * 0.06, 0);
    level += (target - level) * dt * 2; art += (artTo - art) * dt * 1.2;
    const r = wide(level) - 0.004;
    black.position.y = level; black.scale.setScalar(r);
    latte.position.y = level + 0.004; latte.scale.setScalar(r); latte.material.opacity = art; latte.visible = art > 0.01;
    splash = Math.min(1, splash + dt * 1.1);
    ring.position.y = level + 0.01; ring.scale.setScalar(0.08 + ease(splash) * (r - 0.1)); ring.material.opacity = 0.6 * (1 - splash);
    for (const p of steam) {
      const t = (s * 0.12 + p.at) % 1;
      p.s.position.set(Math.sin(t * 5 + p.turn) * 0.34 * (0.4 + t), level + 0.25 + t * 2.7, Math.cos(t * 4 + p.turn) * 0.22);
      p.s.scale.setScalar(0.55 + t * 1.5); p.s.material.opacity = 0.17 * Math.sin(Math.PI * t);
    }
    mouth.set(0, level - 0.25, 0);
    for (const b of beans) {
      b.t = Math.max(0, Math.min(1, b.t + (b.in ? dt : -dt) * 0.85));
      const a = b.a + s * 0.09, t = ease(b.t);
      home.set(Math.cos(a) * b.r, b.y + Math.sin(s * 0.8 + b.a) * 0.09, Math.sin(a) * b.r);
      b.mesh.position.lerpVectors(home, mouth, t);
      b.mesh.position.y += Math.sin(Math.PI * t) * 1.9;             // over the rim, then down
      b.mesh.rotation.x += dt * (0.25 + b.t * 5 * (1 - b.t)); b.mesh.rotation.y += dt * 0.18;
      b.mesh.visible = b.t < 0.985;
      if (b.in && !b.hit && b.t > 0.93) { b.hit = true; splash = 0; }
    }
    renderer.render(scene, camera);
  }
  const loop = (ms) => { if (running) { frame(ms); requestAnimationFrame(loop); } };
  function wake() {
    const go = seen && !document.hidden;
    if (go && !running) { running = true; last = performance.now(); requestAnimationFrame(loop); }
    running = go;
  }
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; wake(); }).observe(canvas);   // rests when out of sight
  document.addEventListener("visibilitychange", wake);
  new ResizeObserver(size).observe(canvas);
  canvas.addEventListener("webglcontextlost", () => { running = false; document.body.classList.remove("cup"); });
  size();
  return { set };
}
