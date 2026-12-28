import * as T from './vendor/three.js';
import { buildWorld } from './world.js';

const TEXT = {
  en: {
    title: 'What the drone saw', lead: 'A recorded flight over a real roundabout. Avak checks every frame and says when the drone should stop and wait.',
    kSeen: 'Found, sure enough', kWeak: 'Found, not sure enough', kNone: 'No frame: missed',
    alt: 'Height', speed: 'Speed', found: 'Sure / found', flight: 'Flight', play: 'Play', pause: 'Pause', cam: 'Drone camera', out: 'Outside view', other: 'Türkçe',
    go: 'NORMAL', stop: 'HOLD', fine: 'Every limit is met.', brief: 'Not long enough to stop.', stay: 'Stopped earlier. HOLD stays on until the end.',
    high: (v, m) => `Height is ${v} m. The limit is ${m} m.`, low: (v, m) => `Height is ${v} m. At least ${m} m is needed.`,
    sure: (c, v, m) => `The detector is only ${v}% sure about a ${c}. It needs ${m}%.`, other_: (n, v) => `${n} is ${v}, outside the limits.`,
    cls: ['person', 'car', 'truck', 'van', 'motorbike', 'bicycle', 'bus', 'trailer'], seek: 'Position in the flight', load: 'Loading the scene', fail: 'This browser cannot show 3D graphics (WebGL 2). The results are also in the repository README.', broken: 'A part of the scene did not load. Reload the page to try again.',
    names: ['Quiet traffic', 'Truck joins', 'Pedestrian nearby', 'Drone moving', 'Above the height limit', 'Two trucks', 'From 30 metres'],
    aboutT: 'About the data', source: 'Code, limits and the full safety case on GitHub',
    about1: 'Height, speed and detector results come from recorded flights of the public AU-AIR dataset. Vehicle positions are approximate. Playback is at half speed.',
    about2: 'The surroundings and the vehicles are 3D models. Avak ran on the recording afterwards; it did not control this drone.',
  },
  tr: {
    title: 'Drone ne gördü?', lead: 'Gerçek bir dönel kavşakta kaydedilmiş uçuş. Avak her kareyi denetler ve dronun ne zaman durup beklemesi gerektiğini söyler.',
    kSeen: 'Buldu, yeterince emin', kWeak: 'Buldu, yeterince emin değil', kNone: 'Çerçeve yok: kaçırdı',
    alt: 'Yükseklik', speed: 'Hız', found: 'Emin / bulunan', flight: 'Uçuş', play: 'Oynat', pause: 'Durdur', cam: 'Drone kamerası', out: 'Dışarıdan bak', other: 'English',
    go: 'NORMAL', stop: 'BEKLE', fine: 'Bütün sınırlar sağlanıyor.', brief: 'Durmak için henüz kısa.', stay: 'Daha önce durdu. BEKLE kaydın sonuna kadar sürer.',
    high: (v, m) => `Yükseklik ${v} m. Sınır ${m} m.`, low: (v, m) => `Yükseklik ${v} m. En az ${m} m olmalı.`,
    sure: (c, v, m) => `Algılayıcı gördüğü nesnenin ${c} olduğundan yalnız %${v} emin. En az %${m} gerekiyor.`, other_: (n, v) => `${n} değeri ${v}, sınırların dışında.`,
    cls: ['insan', 'otomobil', 'kamyon', 'minibüs', 'motosiklet', 'bisiklet', 'otobüs', 'treyler'], seek: 'Uçuştaki konum', load: 'Sahne yükleniyor', fail: 'Bu tarayıcı 3B görüntü (WebGL 2) gösteremiyor. Sonuçlar depodaki README dosyasında da var.', broken: 'Sahnenin bir parçası yüklenemedi. Sayfayı yenileyip yeniden dene.',
    names: ['Sakin trafik', 'Kamyon giriyor', 'Yakında yaya var', 'Drone hareketli', 'Yükseklik sınırının üstü', 'İki kamyon', '30 metreden'],
    aboutT: 'Veri hakkında', source: 'Kod, sınırlar ve güvence belgesinin tamamı GitHub’da',
    about1: 'Yükseklik, hız ve algılayıcı sonuçları, herkese açık AU-AIR veri kümesindeki uçuş kayıtlarından geliyor. Araçların konumu yaklaşıktır. Oynatma yarı hızda.',
    about2: 'Çevre ve araçlar 3B modeldir. Avak kayıt üzerinde sonradan çalıştırıldı, bu dronu yönetmedi.',
  },
};

const $ = (id) => document.getElementById(id), Q = new URLSearchParams(location.search);
let lang = Q.get('lang') || ((navigator.language || '').startsWith('tr') ? 'tr' : 'en'); if (!TEXT[lang]) lang = 'en';
const tx = (k) => TEXT[lang][k];
const LIMIT = [.6, .5, .5, .5, .55, .55, .5, .5], HZ = 5, RATE = .5, calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const DIM = { car: [1.9, 1.55, 4.6], van: [2.1, 2.4, 5.6], truck: [2.6, 3.4, 8.2], semi: [2.7, 4.1, 16.4], bus: [2.7, 3.3, 12.2], person: [.8, 1.85, .8], cyclist: [.8, 1.9, 1.9] };
const KIND = ['person', 'car', 'truck', 'van', 'cyclist', 'cyclist', 'bus', 'truck'];
const lerp = (a, b, t) => a + (b - a) * t, clamp = (v, a, b) => Math.min(b, Math.max(a, v));

let data, scene, renderer, camera, controls, drone, props = [], led, models = {}, n = 0, t = 0, playing = false, inside = false, movers = [], boxes = [], last = 0, hudKey = '', rest = 0;
const small = matchMedia('(max-width:760px)').matches;

/* ---------- models ---------- */
async function loadModels() {
  const L = new T.GLTFLoader(), get = (f) => L.loadAsync(`models/${f}.glb`).then((g) => g.scene);
  const names = ['drone', 'car_hatch', 'car_estate', 'car_sedan', 'van', 'truck', 'semi', 'bus', 'person', 'cyclist'];
  await Promise.all(names.map(async (f) => { models[f] = await get(f); models[f].traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } }); }));
}

function paintOf(rgb, kind) {   // colour measured in the image, freed from the haze of a small crop
  const top = Math.max(...rgb), low = Math.min(...rgb), mid = (top + low) / 510, c = new T.Color().setRGB(...rgb.map((v) => v / 255), T.SRGBColorSpace), h = {}; c.getHSL(h, T.SRGBColorSpace);
  if (top - low < 34) return c.setHSL(h.h, .04, mid > .6 ? .93 : mid > .5 ? .68 : mid > .4 ? .42 : mid * .5, T.SRGBColorSpace);
  return c.setHSL(h.h, clamp(h.s * 1.7, 0, .9), mid > .5 ? mid : mid * .7, T.SRGBColorSpace);
}

function vehicle(kind, rgb, id) {
  const src = kind === 'car' ? models[['car_hatch', 'car_estate', 'car_sedan'][id % 3]] : models[kind], o = src.clone(true), paint = rgb && paintOf(rgb, kind), done = new Map();
  o.traverse((m) => {
    if (!m.isMesh || !m.material.name.startsWith('paint') || !paint) return;
    if (!done.has(m.material)) { const c = m.material.clone(); c.color.copy(paint); done.set(m.material, c); }
    m.material = done.get(m.material);
  });
  return o;
}

function parked() {
  const tone = ['#c9cbcc', '#2a2d31', '#7d1f20', '#e9e9e6', '#26466d', '#5b6064', '#8d9296', '#1d1f21'];
  const add = (e, k, h, i) => { const c = new T.Color(tone[(i * 5) % 8]), o = vehicle('car', [c.r, c.g, c.b].map((v) => 255 * (v <= .0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - .055)), i); o.position.set(e, 0, -k); o.rotation.y = -h; scene.add(o); };
  // where the detector found cars standing in the car park, averaged over the flights
  [[14.4, 25.9], [13.8, 28.9], [13.3, 31.7], [11.3, 34.9], [13.1, 38.2], [20.5, 25.1], [23, 29.6], [22.5, 32.6], [21.7, 36.7]].forEach(([e, k], i) => add(e, k, i < 5 ? 1.72 : -1.42, i));
}

/* ---------- 3D frames around the detections ---------- */
const MAT = { seen: new T.MeshBasicMaterial({ color: '#1f7bf0', toneMapped: false }), weak: new T.MeshBasicMaterial({ color: '#f2541b', toneMapped: false }) };
const bar = new T.BoxGeometry(1, 1, 1);
class Frame {
  constructor() {
    this.g = new T.Group(); this.b = Array.from({ length: 20 }, () => { const m = new T.Mesh(bar, MAT.seen); this.g.add(m); return m; }); this.g.visible = false; scene.add(this.g);
    this.el = document.createElement('span'); $('labels').append(this.el);
    this.box = document.createElement('div'); $('frame').append(this.box);
  }
  size([w, h, d], thick) {   // full outline on the ground and open corners at the top
    let i = 0; const put = (x, y, z, a, b, c) => { const m = this.b[i++]; m.position.set(x, y, z); m.scale.set(a, b, c); }; w += .5; d += .5; h += .25;
    const k = thick, s = Math.min(w, d, h) * .32;
    for (const y of [.06]) { put(-w / 2, y, 0, k, k, d); put(w / 2, y, 0, k, k, d); put(0, y, -d / 2, w, k, k); put(0, y, d / 2, w, k, k); }
    for (const x of [-1, 1]) for (const z of [-1, 1]) { put(x * w / 2, h / 2, z * d / 2, k, h, k); put(x * w / 2, h, z * (d / 2 - s / 2), k, k, s); put(x * (w / 2 - s / 2), h, z * d / 2, s, k, k); }
    while (i < 20) this.b[i++].scale.setScalar(0);
  }
  hide() { this.g.visible = false; this.el.style.display = this.box.style.display = 'none'; }
}

/* ---------- one flight ---------- */
function openScene(k) {
  n = k; t = 0; hudKey = ''; rest = 0; for (const m of movers) scene.remove(m.o);
  movers = data.scenes[k].tracks.map((r) => { const o = vehicle(r.kind, r.rgb, r.id + k); scene.add(o); return { r, o }; });
  $('seek').max = data.scenes[k].frames.length - 1; drawTape(); placeOutside(); names();
}
const at = (r, x) => { const p = r.path, i = clamp(x - r.from, 0, p.length - 1), a = Math.floor(i), b = Math.min(a + 1, p.length - 1), f = i - a; return [0, 1, 2].map((m) => lerp(p[a][m], p[b][m], f)); };

function pose(x) {
  const F = data.scenes[n].frames, i = Math.min(Math.floor(x), F.length - 1), j = Math.min(i + 1, F.length - 1), f = x - i, a = F[i], b = F[j], mix = (k) => lerp(a[k], b[k], f);
  return { p: a.p.map((v, m) => lerp(v, b.p[m], f)), yaw: mix('yaw'), tilt: mix('tilt'), roll: mix('roll'), pitch: mix('pitch'), i, j, f };
}

const dockH = () => document.querySelector('.dock').getBoundingClientRect().height;
let view = {};
function placeOutside(x = 0) {   // the drone stays in the lower left of the picture, the roundabout behind it
  const q = pose(x), D = new T.Vector3(q.p[0], q.p[2], -q.p[1]), to = new T.Vector3(D.x * .1, 0, D.z * .1), tall = innerWidth < innerHeight;
  const turn = new T.Quaternion().setFromRotationMatrix(new T.Matrix4().lookAt(D, to, new T.Vector3(0, 1, 0)));
  camera.position.copy(D).sub(new T.Vector3(tall ? -.12 : -.95, tall ? -.95 : -.42, tall ? -3.3 : -2.7).applyQuaternion(turn));
  controls.target.copy(to); controls.update(); view.base = D;
}
function fit() {
  const W = innerWidth, H = innerHeight, d = dockH(), Ha = H - d; renderer.setSize(W, H, false); camera.aspect = W / H;
  const s = Math.min(W / 1280, Ha / 720); view.s = s; view.W = W; view.Ha = Ha;
  camera.fov = inside ? 2 * Math.atan(H / 2 / (847.95 * s)) * 180 / Math.PI : (W < H ? 58 : 46);
  camera.setViewOffset(W, H, 0, d / 2, W, H); camera.updateProjectionMatrix(); drawTape(); $('frame').className = inside ? 'on' : '';
  Object.assign($('frame').style, { left: `${W / 2 - 640 * s}px`, top: `${Ha / 2 - 360 * s}px`, width: `${1280 * s}px`, height: `${720 * s}px` });
}

/* ---------- panel ---------- */
const num = (v, d) => v.toFixed(d).replace('.', lang === 'tr' ? ',' : '.');
function reason(f) {
  const w = f.why.find((q) => q[0] === 'altitude_agl_m' && !q[3]) || f.why.find((q) => q[0] === 'altitude_agl_m') || [...f.why].sort((a, b) => a[1] - b[1])[0];
  if (!w) return f.hold ? tx('stay') : tx('fine');
  const [lo, hi] = JSON.parse(w[2]); let s;
  if (w[0] === 'altitude_agl_m') s = w[1] > hi ? tx('high')(num(w[1], 1), hi) : tx('low')(num(w[1], 1), lo);
  else if (w[0] === 'min_confidence') s = tx('sure')(tx('cls')[data.classes.indexOf(w[3])], Math.floor(w[1] * 100), Math.round(lo * 100));
  else s = tx('other_')(w[0], num(w[1], 1));
  return f.hold ? s : `${s} ${tx('brief')}`;
}
function hud(i) {
  const f = data.scenes[n].frames[i], key = `${n}/${i}/${lang}`; if (key === hudKey) return; hudKey = key;
  $('verdict').className = f.hold ? 'verdict stop' : 'verdict'; $('state').textContent = f.hold ? tx('stop') : tx('go'); $('why').textContent = reason(f);
  $('alt').textContent = `${num(f.alt, 1)} m`; $('speed').textContent = `${num(f.v, 1)} m/s`; $('found').textContent = `${f.seen.filter((d) => d.s >= LIMIT[d.c]).length} / ${f.seen.length}`; $('seek').value = i;
  $('seek').setAttribute('aria-valuetext', `${f.hold ? tx('stop') : tx('go')}, ${reason(f)}`); if (led) led.material.color.set(f.hold ? '#ffb300' : '#2dff7a'), led.material.emissive?.set(f.hold ? '#ffb300' : '#2dff7a');
}
function drawTape() {
  const c = $('bars'), r = c.getBoundingClientRect(), k = devicePixelRatio || 1; if (!r.width || !data) return; c.width = r.width * k; c.height = r.height * k; const x = c.getContext('2d'), F = data.scenes[n].frames, w = c.width / F.length;
  F.forEach((f, i) => { x.fillStyle = f.hold ? '#ffc329' : '#b9cbc4'; x.fillRect(i * w, 0, w + 1, c.height); if (f.why.length) { x.fillStyle = '#17302f'; x.fillRect(i * w + w * .3, c.height * .62, w * .4, c.height * .38); } });
}
function names() {
  document.documentElement.lang = lang; for (const e of document.querySelectorAll('[data-t]')) e.textContent = tx(e.dataset.t);
  $('lang').textContent = tx('other'); $('lang').lang = lang === 'tr' ? 'en' : 'tr'; $('play').textContent = tx(playing ? 'pause' : 'play'); $('view').textContent = tx(inside ? 'out' : 'cam'); $('seek').setAttribute('aria-label', tx('seek'));
  $('flight').replaceChildren(...tx('names').map((s, i) => new Option(s, i, i === n, i === n))); hudKey = '';
}

/* ---------- drawing ---------- */
const v3 = new T.Vector3();
function draw(now) {
  const q = pose(t), D = new T.Vector3(q.p[0], q.p[2], -q.p[1]);
  drone.position.copy(D); drone.rotation.set(q.pitch * .5, -q.yaw, -q.roll * .5, 'YXZ'); drone.visible = !inside; if (!calm) props.forEach((p, i) => { p.rotation.y = (i % 2 ? 1 : -1) * now * .031; });
  for (const m of movers) { const k = t - m.r.from; m.o.visible = k > -.5 && k < m.r.path.length - .5; if (m.o.visible) { const [e, no, h] = at(m.r, t); m.o.position.set(e, 0, -no); m.o.rotation.y = -h; } }
  if (inside) { camera.position.copy(D); camera.rotation.set(-q.tilt, -q.yaw, 0, 'YXZ'); }
  else if (view.base) { const d = D.clone().sub(view.base); camera.position.add(d); view.base = D; controls.update(); }
  const F = data.scenes[n].frames, cur = F[q.f > .5 ? q.j : q.i]; hud(q.f > .5 ? q.j : q.i);
  const best = new Map(); cur.seen.forEach((d, i) => { const k = d.t ?? `x${i}`; if (!best.has(k) || best.get(k).s < d.s) best.set(k, d); });
  let i = 0; const taken = [];
  for (const d of [...best.values()].sort((a, b) => b.s - a.s)) {
    const f = boxes[i] ??= new Frame(), ok = d.s >= LIMIT[d.c], label = `${tx('cls')[d.c]} ${lang === 'tr' ? '%' : ''}${Math.floor(d.s * 100)}${lang === 'tr' ? '' : '%'}`; let X, Y;
    if (inside) {
      const nx = F[q.f > .5 ? q.i : q.j].seen.find((o) => d.t !== null && o.t === d.t), w = q.f > .5 ? 1 - q.f : q.f, b = d.b.map((v, m) => (nx ? lerp(v, nx.b[m], w) : v)), W = 1280 * view.s, H = 720 * view.s;
      Object.assign(f.box.style, { display: 'block', left: `${b[0] * W}px`, top: `${b[1] * H}px`, width: `${(b[2] - b[0]) * W}px`, height: `${(b[3] - b[1]) * H}px` }); f.box.className = ok ? '' : 'weak'; f.g.visible = false;
      X = view.W / 2 - W / 2 + b[0] * W; Y = view.Ha / 2 - H / 2 + b[1] * H - 20;
    } else {
      f.box.style.display = 'none'; const mv = d.t !== null && movers.find((m) => m.r.id === d.t && m.o.visible); if (!mv && (!d.p || Math.hypot(...d.p) > 62)) continue;
      const kind = mv ? mv.r.kind : KIND[d.c], dim = DIM[kind]; f.g.visible = true;
      if (mv) { f.g.position.copy(mv.o.position); f.g.rotation.y = mv.o.rotation.y; } else { f.g.position.set(d.p[0], 0, -d.p[1]); f.g.rotation.y = -Math.atan2(-d.p[1], d.p[0]); }
      const far = camera.position.distanceTo(f.g.position); f.size(dim, clamp(far * .0034, .05, .3)); f.b.forEach((m) => { m.material = ok ? MAT.seen : MAT.weak; });
      v3.set(f.g.position.x, dim[1] + .7, f.g.position.z).project(camera); if (v3.z > 1) { f.hide(); continue; } X = (v3.x + 1) / 2 * innerWidth; Y = (1 - v3.y) / 2 * innerHeight - 22;
    }
    i++; const w = label.length * 7.6 + 12, clash = taken.some((r) => Math.abs(r[0] - X) < (r[2] + w) / 2 && Math.abs(r[1] - Y) < 21); if (!clash) taken.push([X, Y, w]);
    if (f.text !== label) f.el.textContent = f.text = label; f.el.className = ok ? '' : 'weak'; f.el.style.display = clash || Y < 2 || Y > view.Ha - 18 ? 'none' : 'block'; f.el.style.transform = `translate(${X.toFixed(1)}px,${Y.toFixed(1)}px)${inside ? '' : ' translateX(-50%)'}`;
  }
  for (; i < boxes.length; i++) boxes[i].hide();
  renderer.render(scene, camera);
}
function loop(now) {
  const dt = Math.min(.1, (now - last) / 1000); last = now;
  if (playing) { const end = data.scenes[n].frames.length - 1; if (t >= end) { rest += dt; if (rest > 1.6) { t = 0; rest = 0; } } else t = Math.min(end, t + dt * HZ * RATE); }
  draw(now); requestAnimationFrame(loop);
}
const setPlay = (v) => { playing = v; $('play').textContent = tx(v ? 'pause' : 'play'); };

/* ---------- start ---------- */
async function start() {
  $('wait').firstElementChild.textContent = tx('load');
  renderer = new T.WebGLRenderer({ canvas: $('scene'), antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, small ? 1.6 : 2)); renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFShadowMap; renderer.toneMapping = T.ACESFilmicToneMapping; renderer.toneMappingExposure = .82;
  scene = new T.Scene(); camera = new T.PerspectiveCamera(46, 1, .1, 1500);
  controls = new T.OrbitControls(camera, $('scene')); Object.assign(controls, { enableDamping: true, dampingFactor: .08, minDistance: 9, maxDistance: 110, maxPolarAngle: 1.5, enablePan: false });
  const [d, world] = await Promise.all([fetch('data/replay.json').then((r) => r.json()), buildWorld(scene, renderer), loadModels()]); data = d; if (small) world.sun.shadow.mapSize.set(2048, 2048);
  drone = models.drone; scene.add(drone); drone.traverse((o) => { if (/^prop_(fl|fr|bl|br)$/.test(o.name)) props.push(o); if (o.name === 'led' && o.isMesh) { led = o; o.material = o.material.clone(); } });
  if (!calm) props.forEach((p) => { const d = new T.Mesh(new T.CircleGeometry(.112, 40), new T.MeshBasicMaterial({ color: '#23272a', transparent: true, opacity: .16, side: T.DoubleSide, depthWrite: false })); d.rotation.x = -Math.PI / 2; p.add(d); });
  parked(); names(); openScene(clamp(+(Q.get('scene') ?? 1) || 0, 0, data.scenes.length - 1)); inside = Q.get('view') === 'cam'; t = clamp(+Q.get('t') || 0, 0, 24);
  names(); fit(); if (!inside) placeOutside(t); setPlay(!calm && !Q.has('t'));
  addEventListener('resize', fit); $('play').onclick = () => setPlay(!playing); $('seek').oninput = (e) => { setPlay(false); t = +e.target.value; };
  $('flight').onchange = (e) => { openScene(+e.target.value); if (inside) fit(); }; $('lang').onclick = () => { lang = lang === 'tr' ? 'en' : 'tr'; names(); fit(); };
  $('view').onclick = () => { inside = !inside; controls.enabled = !inside; if (!inside) placeOutside(t); names(); fit(); }; document.querySelector('details').ontoggle = fit; controls.enabled = !inside;
  draw(0); $('wait').remove(); document.body.dataset.ready = '1'; requestAnimationFrame((q) => { last = q; loop(q); });
}
names_static(); function names_static() { document.documentElement.lang = lang; for (const e of document.querySelectorAll('[data-t]')) e.textContent = tx(e.dataset.t); }
start().catch((e) => { console.error(e); const w = $('wait'); if (w) { w.className = 'fail'; w.firstElementChild.textContent = tx(document.createElement('canvas').getContext('webgl2') ? 'broken' : 'fail'); } });
