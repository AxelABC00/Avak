// The roundabout: ground, markings, trees, poles, building, light. x = east, y = up, z = south, metres.
import * as T from './vendor/three.js';

let seed = 7;
const rnd = (a = 0, b = 1) => { seed = (seed * 16807) % 2147483647; return a + (seed / 2147483647) * (b - a); };
const SIZE = 240;
export const SUN = new T.Vector3(Math.sin(2.165) * Math.cos(.8), Math.sin(.8), -Math.cos(2.165) * Math.cos(.8));

const load = (path) => new T.TextureLoader().loadAsync(path);
async function tile(path, srgb) {
  const t = await load(path);
  t.wrapS = t.wrapT = T.RepeatWrapping; t.anisotropy = 8;
  if (srgb) t.colorSpace = T.SRGBColorSpace;
  return t;
}

/* ---------- ground ---------- */
async function groundMaterial() {
  const [layout, asphalt, asphaltN, grass, grassN, field] = await Promise.all([load('tex/layout.png'),
    tile('tex/asphalt.webp', 1), tile('tex/asphalt_n.webp'), tile('tex/grass.webp', 1), tile('tex/grass_n.webp'), tile('tex/field.webp', 1)]);
  layout.anisotropy = 8;
  const m = new T.MeshStandardMaterial({ roughness: 1 });
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, { plan: { value: layout }, asphalt: { value: asphalt }, asphaltN: { value: asphaltN }, grass: { value: grass }, grassN: { value: grassN }, field: { value: field } });
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vW;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvW=(modelMatrix*vec4(position,1.)).xyz;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
      varying vec3 vW; uniform sampler2D plan,asphalt,asphaltN,grass,grassN,field; vec3 zone; float rough_;
      float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
      float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);}
      float fbm(vec2 p){return vn(p)*.5+vn(p*2.1+7.)*.3+vn(p*4.3+3.)*.2;}
      float lum(vec3 c){return dot(c,vec3(.3,.6,.1));}`)
      .replace('#include <color_fragment>', `
      vec2 w=vW.xz; vec2 uvL=vec2(w.x/${SIZE}.+.5,.5-w.y/${SIZE}.); float r=length(w), far=smoothstep(105.,118.,max(abs(w.x),abs(w.y)));
      zone=mix(texture2D(plan,uvL).rgb,vec3(0.,.35,step(.52,vn(w*.004+3.))*.8),far); rough_=clamp(1.-zone.r-zone.g-zone.b,0.,1.);
      float big=fbm(w*.045), mid=fbm(w*.35), fine=vn(w*9.);
      // asphalt: light grey aggregate, darker patches, polished wheel tracks on the ring
      vec3 a=texture2D(asphalt,w/3.1).rgb; float g=lum(a)/.062; vec3 ca=vec3(.222,.226,.232)*mix(.86,1.14,big)*mix(.93,1.07,mid)*mix(.9,1.1,fine)*g;
      float track=exp(-pow((r-14.6)/.55,2.))+exp(-pow((r-16.5)/.55,2.)); ca*=1.-.10*track*step(r,20.); ca*=1.-.22*smoothstep(.62,.72,vn(w*.11+11.));
      // mown lawn with faint mower stripes
      float gl=lum(texture2D(grass,w/2.3).rgb)*.6+lum(texture2D(grass,w.yx/5.7+.3).rgb)*.4; float st=smoothstep(-.3,.3,sin(dot(w,vec2(.83,.56))*2.4));
      vec3 cg=mix(vec3(.050,.108,.018),vec3(.085,.150,.030),big)*(.45+2.6*gl)*mix(.93,1.05,st);
      cg=mix(cg,vec3(.13,.145,.05)*(.5+2.2*gl),smoothstep(.62,.85,mid)*.35);
      vec3 cr=mix(vec3(.075,.105,.028),vec3(.175,.16,.075),smoothstep(.3,.75,mid))*(.4+2.8*gl);
      // stubble field with drill rows
      vec3 fd=texture2D(field,w/4.1).rgb; float row=.5+.5*sin(dot(w,vec2(.97,.24))*8.5); vec3 cf=fd*vec3(.60,.52,.41)*mix(.72,1.,row)*mix(.85,1.1,big);
      vec3 col=ca*zone.r+cg*zone.g+cf*zone.b+cr*rough_;
      col*=1.-.35*smoothstep(.15,.5,zone.r)*(1.-smoothstep(.5,.85,zone.r));   // dirt along the kerb
      diffuseColor.rgb=col;`)
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor=mix(.98,.80,zone.r);')
      .replace('#include <normal_fragment_maps>', `
      vec3 nA=texture2D(asphaltN,vW.xz/3.1).xyz*2.-1., nG=texture2D(grassN,vW.xz/2.3).xyz*2.-1.;
      float fade=1.-smoothstep(25.,110.,length(vViewPosition)); vec2 nn=mix(nG.xy*1.25,nA.xy*.45,zone.r)*(.25+.75*fade);
      normal=normalize(normal+(viewMatrix*vec4(nn.x,0.,-nn.y,0.)).xyz);`);
  };
  return { material: m, layout };
}

/* ---------- small builders ---------- */
const mat = (color, roughness = .7, metalness = 0, o = {}) => new T.MeshStandardMaterial({ color, roughness, metalness, ...o });
const mesh = (g, m, x = 0, y = 0, z = 0, cast = true) => { const o = new T.Mesh(g, m); o.position.set(x, y, z); o.castShadow = cast; o.receiveShadow = true; return o; };

function markings() {
  const pos = [], quad = (a, b, c, d) => { for (const p of [a, b, c, a, c, d]) pos.push(p[0], .018, -p[1]); };
  const arc = (r, a0, a1, w, dash = 0, gap = 0) => {   // degrees, counted from east towards north
    a0 *= Math.PI / 180; a1 *= Math.PI / 180;
    const step = dash ? (dash + gap) / r : .03, len = dash ? dash / r : .03;
    for (let a = a0; a < a1 - 1e-6; a += step) for (let k = 0; k < 3; k++) {
      const p = a + len * k / 3, q = Math.min(a1, a + len * (k + 1) / 3), P = (R, t) => [R * Math.cos(t), R * Math.sin(t)];
      quad(P(r - w / 2, p), P(r + w / 2, p), P(r + w / 2, q), P(r - w / 2, q));
    }
  };
  const line = (pts, w, dash = 0, gap = 0) => {
    let left = dash, on = true;
    for (let i = 0; i + 1 < pts.length; i++) {
      const [a, b] = [pts[i], pts[i + 1]], L = Math.hypot(b[0] - a[0], b[1] - a[1]), u = [(b[0] - a[0]) / L, (b[1] - a[1]) / L], n = [-u[1] * w / 2, u[0] * w / 2];
      let s = 0;
      while (s < L - 1e-6) {
        const e = dash ? Math.min(L, s + left) : L, A = [a[0] + u[0] * s, a[1] + u[1] * s], B = [a[0] + u[0] * e, a[1] + u[1] * e];
        if (on) quad([A[0] - n[0], A[1] - n[1]], [B[0] - n[0], B[1] - n[1]], [B[0] + n[0], B[1] + n[1]], [A[0] + n[0], A[1] + n[1]]);
        if (dash) { left -= e - s; if (left < 1e-6) { on = !on; left = on ? dash : gap; } }
        s = e;
      }
    }
  };
  const teeth = (e0, n0, e1, n1, count, size, tilt) => {   // give-way triangles, points towards the driver
    for (let i = 0; i < count; i++) {
      const t = (i + .5) / count, x = e0 + (e1 - e0) * t, y = n0 + (n1 - n0) * t, c = Math.cos(tilt), s = Math.sin(tilt), p = (a, b) => [x + a * c - b * s, y + a * s + b * c];
      pos.push(...[p(-size * .42, 0), p(size * .42, 0), p(0, size)].flatMap(q => [q[0], .018, -q[1]]).reverse().reduce((o, _, i, a) => (i % 3 ? o : [...o, a[i + 2], a[i + 1], a[i]]), []));
    }
  };
  const R = 20.54;
  arc(R, 166, 216, .32); arc(R, 262, 274, .32); arc(R, 282, 318, .32); arc(R, 38, 74, .32); arc(R, 122, 146, .32);
  for (const [a, b] of [[146, 166], [216, 262], [274, 282], [318, 398], [74, 122]]) arc(R, a, b, .32, 1, .55);
  for (const [a, b] of [[143, 180], [214, 248], [262, 312], [-22, 40], [72, 124]]) arc(22.35, a, b, .34, .5, .5);
  teeth(8.6, -23.8, 13, -22, 5, .8, 3.3); teeth(-23.4, -17.8, -21.6, -13.6, 5, .8, 5.1); teeth(-23, 9.6, -20.6, 13.6, 4, .7, 4.4);
  teeth(23.6, 12.6, 21.6, 9.4, 4, .7, 1.9); teeth(-8.6, 24.2, -5.6, 24.8, 4, .7, .1);
  line([[-119, -18.2], [-70, -8.2], [-36, 2.9], [-26, 6.4]], .13, 3, 3);
  line([[-119, -44], [-60, -24], [-30, -16.6], [-25, -15.2]], .13, 3, 3);
  line([[-60, -26.8], [-30, -19.3], [-23.5, -17.8]], .13); line([[-60, -21.2], [-30, -13.9], [-24, -12.4]], .13);
  line([[7.2, -23.6], [10, -31], [16.8, -46], [34, -80], [51, -118]], .14); line([[7, -28.6], [12, -44], [31, -82], [47, -119]], .14);
  for (let i = 0; i < 7; i++) { const t = i / 7, x = 5.4 + t * 6, y = -30.4 - t * 14; line([[x, y], [x + 2.5 - t * 1.6, y - 3]], .55); }
  line([[-4.6, -24], [-1.2, -33], [6, -51], [24, -86]], .13); line([[14, -26], [18.4, -44], [36, -80]], .13);
  line([[24, 13.4], [44, 16.8], [80, 26.8], [119, 38]], .13, 1, 1); line([[24, -1.6], [34, .6], [60, 7.4], [119, 27]], .13, 1, 1);
  line([[40, 6.9], [60, 11.6], [90, 21.4], [119, 32]], .13); line([[40, 9.6], [80, 21], [119, 32.8]], .13);
  for (let i = 0; i < 8; i++) { const x = 39 + i * 2.6; line([[x, 7.2 + i * .62], [x + 1.4, 9.2 + i * .62]], .4); }
  line([[-1.4, 36], [-4.2, 46], [-5.8, 78], [-1.6, 119]], .13, 2, 2);
  for (let i = 0; i < 7; i++) { line([[10.6, 24.7 + i * 2.75], [15.4, 24.1 + i * 2.75]], .1); line([[19.6, 23.7 + i * 2.75], [24.4, 24.4 + i * 2.75]], .1); }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
  return mesh(g, mat('#dcdcd6', .62, 0, { side: T.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2 }), 0, 0, 0, false);
}

function leafTexture() {
  const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d');
  for (let i = 0; i < 260; i++) {
    const a = rnd(0, 7), r = Math.sqrt(rnd()) * 112, s = rnd(7, 13), l = rnd(36, 66);
    x.save(); x.translate(128 + r * Math.cos(a), 128 + r * Math.sin(a)); x.rotate(rnd(0, 7)); x.fillStyle = `hsl(${rnd(76, 104)} ${rnd(44, 62)}% ${l * .72}%)`;
    x.beginPath(); x.moveTo(0, -s); x.quadraticCurveTo(s * .75, 0, 0, s); x.quadraticCurveTo(-s * .75, 0, 0, -s); x.fill();
    x.strokeStyle = 'rgba(0,0,0,.16)'; x.lineWidth = 1; x.beginPath(); x.moveTo(0, -s); x.lineTo(0, s); x.stroke(); x.restore();
  }
  const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; return t;
}

// One crown: leaf cards on a few overlapping lumps, normals pointing outwards so the light rolls over it.
function crown(lumps, cards, size) {
  const P = [], N = [], U = [], C = [], n = new T.Vector3(), q = new T.Quaternion(), e = new T.Euler(), v = new T.Vector3();
  const base = Math.min(...lumps.map(l => l[1] - l[3] * .9)), top = Math.max(...lumps.map(l => l[1] + l[3]));
  for (let i = 0; i < cards; i++) {
    const l = lumps[Math.floor(rnd() * lumps.length)], a = rnd(0, 6.283), y = rnd(-.82, 1), s = Math.sqrt(1 - y * y), R = l[3] * rnd(.72, 1.05);
    n.set(Math.cos(a) * s, y, Math.sin(a) * s);
    const c = [l[0] + n.x * R, l[1] + n.y * R * .92, l[2] + n.z * R];
    if (lumps.some(m => m !== l && Math.hypot(c[0] - m[0], c[1] - m[1], c[2] - m[2]) < m[3] * .66)) { i -= rnd() < .9 ? 1 : 0; continue; }
    q.setFromEuler(e.set(rnd(-1.1, 1.1), rnd(0, 6.283), rnd(0, 6.283)));
    const z = size * rnd(.7, 1.25), k = (.42 + .58 * (c[1] - base) / (top - base)) * rnd(.82, 1.14), t = rnd(-.05, .06);
    n.y += .35; n.normalize();
    for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) {
      v.set(x * z / 2, y * z / 2, 0).applyQuaternion(q); P.push(c[0] + v.x, c[1] + v.y, c[2] + v.z); N.push(n.x, n.y, n.z); U.push((x + 1) / 2, (y + 1) / 2); C.push(k * (1 + t), k, k * (1 - t));
    }
  }
  const g = new T.BufferGeometry();
  for (const [k, a, s] of [['position', P, 3], ['normal', N, 3], ['uv', U, 2], ['color', C, 3]]) g.setAttribute(k, new T.Float32BufferAttribute(a, s));
  return g;
}

// A natural crown outline: small lumps spread over the surface of a big egg shape.
function lumps(x, y, z, w, h, count, r) {
  const out = [[x, y, z, Math.min(w, h) * .62]];
  for (let i = 0; i < count; i++) { const v = 1 - 1.75 * (i + .5) / count, a = i * 2.39996 + rnd(-.3, .3), s = Math.sqrt(1 - v * v), k = rnd(.62, .92); out.push([x + Math.cos(a) * s * w * k, y + v * h * k, z + Math.sin(a) * s * w * k, r * rnd(.75, 1.2)]); }
  return out;
}

function plants(scene) {
  const leaf = new T.MeshStandardMaterial({ map: leafTexture(), alphaTest: .45, side: T.DoubleSide, roughness: .9, envMapIntensity: .8, vertexColors: true });
  leaf.onBeforeCompile = (s) => { s.fragmentShader = s.fragmentShader.replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
    #if NUM_DIR_LIGHTS > 0
    reflectedLight.directDiffuse += diffuseColor.rgb * vec3(1.05,1.15,.45) * directionalLights[0].color * .06 * pow(clamp(dot(-geometryViewDir, directionalLights[0].direction), 0., 1.), 2.);
    #endif`).replace('#include <normal_fragment_begin>', 'vec3 normal = normalize(vNormal); vec3 nonPerturbedNormal = normal;'); };
  const bark = mat('#4b3f33', .95), dummy = new T.Object3D();
  const trunk = new T.CylinderGeometry(.13, .24, 1, 7); trunk.translate(0, .5, 0);
  const place = (g, list, height) => {   // list: [east, north, scale]
    const m = new T.InstancedMesh(g, leaf, list.length), tr = height ? new T.InstancedMesh(trunk, bark, list.length) : null;
    list.forEach(([e, n, s], i) => {
      dummy.position.set(e, 0, -n); dummy.rotation.set(0, rnd(0, 6.28), 0); dummy.scale.set(s * rnd(.92, 1.08), s, s * rnd(.92, 1.08)); dummy.updateMatrix(); m.setMatrixAt(i, dummy.matrix);
      const c = rnd(.82, 1.12); m.setColorAt(i, new T.Color(c * rnd(.94, 1.1), c, c * rnd(.8, 1)));
      if (tr) { dummy.scale.set(s, s * height, s); dummy.updateMatrix(); tr.setMatrixAt(i, dummy.matrix); }
    });
    for (const o of [m, tr]) if (o) { o.castShadow = o.receiveShadow = true; o.frustumCulled = false; scene.add(o); }
  };
  // the clump on the island
  place(crown([...lumps(0, 5.4, 0, 2.9, 3.6, 13, 1.25), ...lumps(2.5, 3.6, 1.1, 2.1, 2.6, 9, 1), ...lumps(-2.5, 4, .5, 2.2, 2.9, 9, 1.05), ...lumps(1.2, 3.3, -2.5, 2, 2.4, 8, 1), ...lumps(-1.3, 2.4, 2.6, 1.9, 1.9, 8, .9), ...lumps(1.9, 1.6, 3, 1.3, 1.3, 5, .7)], 9000, .62), [[0, 1.4, 1.2]], 3);
  const A = crown(lumps(0, 5.3, 0, 2.5, 3.1, 15, 1.05), 1900, .7), B = crown([...lumps(0, 5, 0, 2.1, 3.4, 12, .95), ...lumps(1.1, 4, .6, 1.5, 1.8, 6, .8)], 1700, .7);
  const near = [], far = [];
  for (let i = 0; i < 11; i++) { near.push([-12.5 + rnd(-1, 1), 33 + i * 8.4 + rnd(-1, 1), rnd(.95, 1.3)]); near.push([5.6 + rnd(-.8, .8), 37 + i * 8.4 + rnd(-1, 1), rnd(.95, 1.3)]); }
  for (let i = 0; i < 16; i++) near.push([rnd(-16, 6) - (i % 2 ? 6 : 0), rnd(78, 118), rnd(.9, 1.4)]);
  place(A, near.filter((_, i) => i % 2), 4); place(B, near.filter((_, i) => !(i % 2)), 4);
  for (let i = 0; i < 230; i++) { const a = rnd(0, 6.283), r = 175 + 360 * Math.pow(rnd(), .8); far.push([r * Math.cos(a), r * Math.sin(a), rnd(1.1, 2.1)]); }
  for (let k = 0; k < 9; k++) { const a = rnd(0, 6.283), r = rnd(190, 420), e = r * Math.cos(a), n = r * Math.sin(a), d = rnd(0, 3.14); for (let i = 0; i < 24; i++) far.push([e + i * 5.2 * Math.cos(d) + rnd(-3, 3), n + i * 5.2 * Math.sin(d) + rnd(-3, 3), rnd(1.1, 1.8)]); }
  const cheap = crown([[0, 4, 0, 2.8], [1, 5.6, .5, 2]], 130, 2); place(cheap, far, 3);
  const bush = crown([[0, .7, 0, 1.2], [1, .6, .5, .9], [-.8, .6, -.6, 1]], 300, .6), b = [];
  for (let i = 0; i < 26; i++) b.push([rnd(-19, -10.5), rnd(-41, -31), rnd(.7, 1.5)]);
  for (let i = 0; i < 26; i++) { const t = rnd(); b.push([-38 + t * 22 + rnd(-1, 1), 9.6 + t * 12 + rnd(0, 3), rnd(.35, .75)]); }
  for (let i = 0; i < 12; i++) b.push([-29 - rnd(0, 14), -7 + rnd(-4, 4), rnd(.5, 1)]);
  place(bush, b, 0);
}

function blades(scene, layout) {   // short grass near the ring, taller in the rough strips
  const c = document.createElement('canvas'); c.width = c.height = 1024; const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(layout.image, 0, 0, 1024, 1024);
  const px = x.getImageData(0, 0, 1024, 1024).data, P = [], N = [];
  for (let i = 0; i < 14; i++) { const a = i * .9, h = .5 + (i % 4) * .17, r = .05 + (i % 3) * .11, X = r * Math.cos(a * 2), Z = r * Math.sin(a * 2), w = .011, lx = Math.cos(a) * w, lz = Math.sin(a) * w; P.push(X - lx, 0, Z - lz, X + lx, 0, Z + lz, X + rnd(-.2, .2), h, Z + rnd(-.2, .2)); for (let k = 0; k < 3; k++) N.push(0, 1, 0); }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(N, 3));
  const list = [];
  for (let i = 0; i < 220000 && list.length < 60000; i++) {
    const a = rnd(0, 6.283), r = Math.sqrt(rnd()) * 54, e = r * Math.cos(a), n = r * Math.sin(a), o = 4 * (Math.floor((.5 - n / SIZE) * 1024) * 1024 + Math.floor((e / SIZE + .5) * 1024));
    if (px[o] > 25 || px[o + 2] > 60) continue; const mown = px[o + 1] > 128; if (mown && rnd() < .55) continue; list.push([e, n, mown ? rnd(.07, .12) : e < -23 ? rnd(.35, .8) : rnd(.14, .4)]);
  }
  const m = new T.InstancedMesh(g, new T.MeshStandardMaterial({ side: T.DoubleSide, roughness: .9 }), list.length), d = new T.Object3D(), col = new T.Color();
  list.forEach(([e, n, s], i) => { d.position.set(e, Math.hypot(e, n) < 11 ? dome(Math.hypot(e, n)) : 0, -n); d.rotation.y = rnd(0, 6.28); d.scale.set(1.2, s, 1.2); d.updateMatrix(); m.setMatrixAt(i, d.matrix); s < .13 ? col.setRGB(.06 * rnd(.8, 1.3), .125 * rnd(.8, 1.2), .02) : col.setRGB(.17 * rnd(.6, 1.3), .165 * rnd(.8, 1.2), .06); m.setColorAt(i, col); });
  m.receiveShadow = true; m.frustumCulled = false; scene.add(m);
}
const dome = (r) => .14 + .55 * (1 - (r / 11.2) ** 2);

function furniture(scene) {
  const steel = mat('#a9b0b3', .42, .75), white = mat('#e8e8e4', .5), concrete = mat('#a5a39b', .9), blue = mat('#1656a8', .45), red = mat('#b3201f', .5);
  const pole = new T.CylinderGeometry(.055, .1, 10, 10), arm = new T.CylinderGeometry(.04, .04, 1.5, 8), head = new T.BoxGeometry(.62, .1, .24);
  for (const [e, n, a] of [[-14.7, -19.8, .9], [2.4, -23.3, 1.6], [-23.6, -4.8, 0], [-21.4, 14.6, -.7], [20.6, -14, 2.4], [14.8, 18.4, -2.3], [-2.8, 24.2, -1.5], [24, 4.4, 3.1], [-46, -4.6, -1.2], [-40, -24, 1.6], [16, -58, 2.6], [44, 20, -1.5], [70, 27, -1.4], [70, 8, 1.6], [-10.8, 52, 0], [-10.8, 80, 0]]) {
    const g = new T.Group(), b = mesh(arm, steel, .72, 9.98, 0); b.rotation.z = 1.5; g.add(mesh(pole, steel, 0, 5, 0), b, mesh(head, steel, 1.6, 10.02, 0)); g.position.set(e, 0, -n); g.rotation.y = a; scene.add(g);
  }
  const stick = new T.CylinderGeometry(.03, .03, 2.3, 8), disc = new T.CylinderGeometry(.32, .32, .03, 24), tri = new T.CylinderGeometry(.46, .46, .03, 3);
  for (const [e, n, k, a] of [[-6, -8.8, 1, 2.6], [7.6, -8, 1, -2.5], [3.7, -27.5, 1, 0], [10.8, -24, 0, 0], [-24, -12, 0, 1.2], [23.4, 13, 0, 3.6], [23.4, 5, 1, 1.6]]) {
    const y = Math.hypot(e, n) < 11 ? dome(Math.hypot(e, n)) : 0, s = mesh(k ? disc : tri, k ? blue : red, e, y + (k ? 1.2 : 2.3), -n); s.rotation.set(Math.PI / 2, 0, a); s.rotation.order = 'YXZ'; s.rotation.set(Math.PI / 2, a, 0); scene.add(mesh(stick, steel, e, y + (k ? .1 : 1.1), -n), s);
  }
  const mast = new T.CylinderGeometry(.05, .08, 9, 10), cloth = new T.PlaneGeometry(1.1, 4.2, 6, 14), p = cloth.attributes.position;
  for (let i = 0; i < p.count; i++) p.setZ(i, Math.sin(p.getX(i) * 3.4 + p.getY(i) * 1.1) * .14 * (p.getX(i) + .55)); cloth.computeVertexNormals();
  [[34.7, -11.9, '#e9ebea'], [32.6, -16.1, '#e4e6e6'], [42.4, -12.8, '#2b5fa8'], [44.9, -9, '#e6e6e2'], [38.6, -7.4, '#2b5fa8']].forEach(([e, n, c]) => { const f = mesh(cloth, mat(c, .8, 0, { side: T.DoubleSide }), e + .6, 6.8, -n); scene.add(mesh(mast, white, e, 4.5, -n), f); });
  const board = mesh(new T.BoxGeometry(2.6, 1.7, .08), white, 24.5, 1.9, 21.2), board2 = mesh(new T.BoxGeometry(3, 1.6, .08), white, 29.6, 1.7, 14.6); board.rotation.y = board2.rotation.y = -.7; scene.add(board, board2);
  // kerbs
  const kerb = (r0, r1, h) => { const g = new T.LatheGeometry([[r0, 0], [r0, h], [r1 - .03, h], [r1, h - .03], [r1, 0]].map(([a, b]) => new T.Vector2(a, b)), 128); return mesh(g, concrete, 0, 0, 0, false); };
  scene.add(kerb(11.12, 11.36, .15));
  building(scene, concrete);
}

function facade(w, h, floors, step) {
  const c = document.createElement('canvas'); c.width = 1024; c.height = Math.round(1024 * h / w); const x = c.getContext('2d'), s = 1024 / w;
  x.fillStyle = '#c0a072'; x.fillRect(0, 0, 1024, c.height);
  for (let y = 0; y < c.height; y += 3) { x.fillStyle = `rgba(${y % 2 ? 70 : 255},${y % 2 ? 40 : 220},${y % 2 ? 10 : 160},.05)`; x.fillRect(0, y, 1024, 1); }
  for (let f = 0; f < floors; f++) for (let e = .8; e < w - 1.4; e += step) {
    const X = e * s, Y = (h - (f + 1) * 3.1 + .75) * s, W = 1.45 * s, H = 1.5 * s; x.fillStyle = '#e9e7df'; x.fillRect(X - 2, Y - 2, W + 4, H + 4);
    const g = x.createLinearGradient(0, Y, 0, Y + H); g.addColorStop(0, '#5a7288'); g.addColorStop(1, '#1f2a33'); x.fillStyle = g; x.fillRect(X, Y, W, H); x.fillStyle = '#e9e7df'; x.fillRect(X + W / 2 - 1, Y, 2, H);
  }
  const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8; return t;
}

function building(scene, concrete) {
  const g = new T.Group(), roof = mat('#3a3d40', .9), long = new T.MeshStandardMaterial({ map: facade(44, 6.8, 2, 2.2), roughness: .85 }), short = new T.MeshStandardMaterial({ map: facade(13, 6.8, 2, 2.2), roughness: .85 }), hall = mat('#d9d8d2', .65);
  g.add(mesh(new T.BoxGeometry(13, 6.8, 44), [long, long, roof, roof, short, short], 0, 3.4, -22), mesh(new T.BoxGeometry(14.4, .5, 45.4), mat('#d8bc86', .8), 0, 7.05, -22));
  g.add(mesh(new T.BoxGeometry(52, 6.6, 34), [hall, hall, roof, roof, hall, hall], 32.6, 3.3, -18), mesh(new T.BoxGeometry(52.5, .35, 34.5), mat('#8f9396', .6, .4), 32.6, 6.75, -18));
  for (let i = 0; i < 6; i++) g.add(mesh(new T.BoxGeometry(5, .8, 2), mat('#cfd3d4', .4, .3), 14 + i * 7.4, 7.2, -20));
  for (let i = 0; i < 24; i++) g.add(mesh(new T.BoxGeometry(.06, 6.5, .1), mat('#c2c1ba', .7), 8 + i * 2.1, 3.3, -.97, false));
  g.position.set(36, 0, -28); g.rotation.y = .16; scene.add(g);
  for (const [e, n, w, d, h, a] of [[-150, 60, 60, 26, 7, .2], [150, 92, 70, 30, 9, -.3], [-60, 190, 80, 34, 8, .1], [60, 205, 64, 40, 10, -.2], [205, 10, 50, 60, 8, .5], [120, -150, 56, 30, 8, .7], [-140, -140, 60, 26, 7, -.4]]) { const o = mesh(new T.BoxGeometry(w, h, d), [hall, hall, roof, roof, hall, hall], e, h / 2, -n); o.rotation.y = a; scene.add(o); }
}

/* ---------- all together ---------- */
export async function buildWorld(scene, renderer) {
  const [{ material, layout }, sky, env] = await Promise.all([groundMaterial(), load('sky/sky.webp'), new T.HDRLoader().loadAsync('sky/sky_512.hdr')]);
  sky.mapping = env.mapping = T.EquirectangularReflectionMapping; sky.colorSpace = T.SRGBColorSpace;
  // The sun is a light of its own below, so it is cut out of the sky light. Otherwise it would shine twice, once without shadows.
  const px = env.image.data, half = env.type === T.HalfFloatType, cap = half ? T.DataUtils.toHalfFloat(6) : 6;
  for (let i = 0; i < px.length; i += 4) for (let k = 0; k < 3; k++) if (px[i + k] > cap) px[i + k] = cap;
  const pm = new T.PMREMGenerator(renderer); scene.environment = pm.fromEquirectangular(env).texture; scene.environmentIntensity = .62; env.dispose();
  scene.background = sky; scene.backgroundIntensity = 1.9; scene.fog = new T.Fog('#c3d2de', 170, 1000);
  const sun = new T.DirectionalLight('#ffe9cb', 6.4); sun.position.copy(SUN).multiplyScalar(150); sun.castShadow = true;
  const c = sun.shadow.camera; c.left = c.bottom = -72; c.right = c.top = 72; c.near = 20; c.far = 300; sun.shadow.mapSize.set(4096, 4096); sun.shadow.bias = -.0004; sun.shadow.normalBias = .04; sun.shadow.radius = 2.2; scene.add(sun);
  const plane = new T.PlaneGeometry(2400, 2400, 1, 1); plane.rotateX(-Math.PI / 2); scene.add(mesh(plane, material, 0, 0, 0, false));
  const island = new T.LatheGeometry(Array.from({ length: 14 }, (_, i) => new T.Vector2(11.15 * (1 - i / 13), dome(11.15 * (1 - i / 13)))), 96); material.side = T.DoubleSide; island.computeVertexNormals(); const isl = mesh(island, material, 0, 0, 0, false); scene.add(isl);
  scene.add(markings()); furniture(scene); plants(scene); blades(scene, layout);
  return { sun };
}
