"""Procedural model pack: drone, cars, van, truck, semi, bus, pedestrian, cyclist.

Run headless (all models, or only the names given after --):
  Blender -b -P build_models.py -- [--out DIR] [car_hatch drone ...]

All geometry is generated here; nothing is downloaded. Authoring axes: X right,
Y forward, Z up, metres. The glTF exporter turns that into +Y up, front = -Z.
"""
import bpy, bmesh, math, sys, os
from math import sin, cos, pi, radians, sqrt, atan2, exp
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------------------ materials
#        name: (base colour linear, metallic, roughness, extras)
MATS = {
    'paint':       ((1.0, 1.0, 1.0), 0.0, 0.38, dict(coat=1.0, coat_rough=0.04)),
    'glass':       ((0.012, 0.017, 0.02), 0.0, 0.04, dict(alpha=0.80)),
    'tyre':        ((0.018, 0.018, 0.019), 0.0, 0.88, {}),
    'rim':         ((0.52, 0.53, 0.55), 0.9, 0.32, {}),
    'light_front': ((0.80, 0.84, 0.88), 0.15, 0.08, dict(emit=(1, 1, 1), emit_s=0.12)),
    'light_rear':  ((0.36, 0.008, 0.01), 0.0, 0.12, dict(emit=(1, .02, .01), emit_s=0.05)),
    'trim':        ((0.022, 0.023, 0.025), 0.0, 0.52, {}),
    'interior':    ((0.05, 0.05, 0.055), 0.0, 0.85, {}),
    'plate':       ((0.80, 0.80, 0.78), 0.0, 0.45, {}),
    'metal':       ((0.42, 0.43, 0.45), 0.85, 0.42, {}),
    'cargo':       ((0.80, 0.81, 0.82), 0.0, 0.42, {}),
    'indicator':   ((0.75, 0.22, 0.01), 0.0, 0.25, {}),
    # people
    'skin':        ((0.52, 0.29, 0.20), 0.0, 0.55, {}),
    'hair':        ((0.055, 0.032, 0.02), 0.0, 0.70, {}),
    'jacket':      ((0.05, 0.10, 0.19), 0.0, 0.85, {}),
    'trousers':    ((0.055, 0.058, 0.07), 0.0, 0.90, {}),
    'shoes':       ((0.55, 0.54, 0.52), 0.0, 0.65, {}),
    'helmet':      ((0.85, 0.85, 0.83), 0.0, 0.35, {}),
    'bike':        ((0.05, 0.20, 0.17), 0.1, 0.35, dict(coat=0.8, coat_rough=0.08)),
    # drone
    'shell':       ((0.60, 0.61, 0.61), 0.0, 0.42, dict(coat=0.25, coat_rough=0.25)),
    'shell_dark':  ((0.040, 0.043, 0.048), 0.0, 0.46, {}),
    'rubber':      ((0.014, 0.014, 0.015), 0.0, 0.80, {}),
    'alu':         ((0.60, 0.61, 0.63), 1.0, 0.30, {}),
    'copper':      ((0.62, 0.27, 0.11), 1.0, 0.38, {}),
    'accent':      ((0.90, 0.17, 0.02), 0.0, 0.40, {}),
    'prop':        ((0.030, 0.031, 0.034), 0.0, 0.36, {}),
    'lens':        ((0.006, 0.007, 0.012), 0.0, 0.03, dict(coat=1.0, coat_rough=0.0)),
    'led':         ((0.1, 1.0, 0.35), 0.0, 0.3, dict(emit=(0.05, 1.0, 0.25), emit_s=4.0)),
}


def material(name):
    m = bpy.data.materials.get(name)
    if m:
        return m
    col, metal, rough, ex = MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    if 'coat' in ex:
        b.inputs['Coat Weight'].default_value = ex['coat']
        b.inputs['Coat Roughness'].default_value = ex['coat_rough']
    if 'emit' in ex:
        b.inputs['Emission Color'].default_value = (*ex['emit'], 1)
        b.inputs['Emission Strength'].default_value = ex['emit_s']
    if 'alpha' in ex:
        b.inputs['Alpha'].default_value = ex['alpha']
        try:
            m.surface_render_method = 'BLENDED'
        except Exception:
            pass
    m.use_backface_culling = True
    m.diffuse_color = (*col, 1)
    return m


# --------------------------------------------------------------- mesh builder
class MB:
    """Collects vertices/faces with per-face material names; builds one object."""

    def __init__(self):
        self.v, self.f, self.m = [], [], []

    def mark(self):
        return len(self.v), len(self.f)

    def add(self, verts, faces, mat, ref=None):
        """ref: a point 'inside' the part; the whole part is flipped if needed."""
        o = len(self.v)
        verts = [Vector(p) for p in verts]
        mats = mat if isinstance(mat, list) else [mat] * len(faces)
        if ref is not None:
            ref = Vector(ref)
            s = 0.0
            for f in faces:
                p = [verts[i] for i in f]
                n = Vector((0, 0, 0))
                for i in range(1, len(p) - 1):
                    n += (p[i] - p[0]).cross(p[i + 1] - p[0])
                c = sum(p, Vector()) / len(p)
                s += n.dot(c - ref)
            if s < 0:
                faces = [tuple(reversed(f)) for f in faces]
        self.v += verts
        self.f += [tuple(i + o for i in f) for f in faces]
        self.m += mats

    def grid(self, rows, mat, ref=None, close=False, skip=None, matfn=None):
        """rows: list of equally long point lists."""
        nr, nc = len(rows), len(rows[0])
        verts = [p for r in rows for p in r]
        faces, mats = [], []
        for i in range(nr - 1):
            for j in range(nc if close else nc - 1):
                k = (j + 1) % nc
                if skip and skip(i, j):
                    continue
                f = (i * nc + j, i * nc + k, (i + 1) * nc + k, (i + 1) * nc + j)
                faces.append(f)
                mats.append(matfn(i, j) if matfn else mat)
        self.add(verts, faces, mats, ref)

    def mirror(self, mark):
        """Copy everything added since mark, mirrored in x."""
        v0, f0 = mark
        o = len(self.v) - v0
        self.v += [Vector((-p.x, p.y, p.z)) for p in self.v[v0:]]
        nf = [tuple(reversed([i + o for i in f])) for f in self.f[f0:]]
        self.m += self.m[f0:len(self.f)]
        self.f += nf

    def transform(self, mark, M):
        for i in range(mark[0], len(self.v)):
            self.v[i] = M @ self.v[i]

    # ---- primitives
    def box(self, c, s, mat, bevel=0.0, seg=1, M=None):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co = Vector((v.co.x * s[0], v.co.y * s[1], v.co.z * s[2]))
        if bevel:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=seg,
                            profile=0.5, affect='EDGES', clamp_overlap=True)
        T = Matrix.Translation(Vector(c))
        if M is not None:
            T = T @ M
        self.from_bm(bm, mat, T)

    def from_bm(self, bm, mat, T=Matrix()):
        bm.verts.index_update()
        o = len(self.v)
        self.v += [T @ v.co for v in bm.verts]
        for f in bm.faces:
            self.f.append(tuple(v.index + o for v in f.verts))
            self.m.append(mat)
        bm.free()

    def lathe(self, prof, seg, mat, M=Matrix(), mats=None, cap=True):
        """prof: (radius, height) going from bottom to top on the outside; axis +Z."""
        verts, faces, ms = [], [], []
        idx = []
        for r, h in prof:
            if r < 1e-6:
                idx.append([len(verts)] * seg)
                verts.append(M @ Vector((0, 0, h)))
            else:
                idx.append(list(range(len(verts), len(verts) + seg)))
                verts += [M @ Vector((r * cos(2 * pi * k / seg), r * sin(2 * pi * k / seg), h))
                          for k in range(seg)]
        for i in range(len(prof) - 1):
            for k in range(seg):
                q = [idx[i][k], idx[i][(k + 1) % seg], idx[i + 1][(k + 1) % seg], idx[i + 1][k]]
                q = [a for n, a in enumerate(q) if a not in q[:n]]
                if len(q) > 2:
                    faces.append(tuple(q))
                    ms.append(mats[i] if mats else mat)
        if M.determinant() < 0:
            faces = [tuple(reversed(f)) for f in faces]
        self.add(verts, faces, ms)

    def cyl(self, a, b, r, mat, seg=12, r2=None, bevel=0.0):
        a, b = Vector(a), Vector(b)
        d = b - a
        L = d.length
        r2 = r if r2 is None else r2
        q = d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        M = Matrix.Translation(a) @ q
        if bevel:
            p = [(0, 0), (r - bevel, 0), (r, bevel), (r2, L - bevel), (r2 - bevel, L), (0, L)]
        else:
            p = [(0, 0), (r, 0), (r2, L), (0, L)]
        self.lathe(p, seg, mat, M)

    def tube(self, pts, r, mat, seg=8, caps=True, flat=None):
        """Sweep a circle (or ellipse when flat=(rx, rz)) along points; r may be a list."""
        pts = [Vector(p) for p in pts]
        n = len(pts)
        rs = r if isinstance(r, (list, tuple)) else [r] * n
        rows = []
        up = Vector((0, 0, 1))
        for i, p in enumerate(pts):
            t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
            u = up if abs(t.dot(up)) < 0.95 else Vector((0, 1, 0))
            s = t.cross(u).normalized()
            w = s.cross(t).normalized()
            fx, fz = flat if flat else (1, 1)
            rows.append([p + (s * cos(2 * pi * k / seg) * fx + w * sin(2 * pi * k / seg) * fz) * rs[i]
                         for k in range(seg)])
        verts = [p for q in rows for p in q]
        faces = [(i * seg + k, (i + 1) * seg + k, (i + 1) * seg + (k + 1) % seg, i * seg + (k + 1) % seg)
                 for i in range(n - 1) for k in range(seg)]
        if caps:
            faces.append(tuple(range(seg)))
            faces.append(tuple(reversed(range((n - 1) * seg, n * seg))))
        # outward check on the first quad
        f = faces[0]
        nrm = (verts[f[1]] - verts[f[0]]).cross(verts[f[2]] - verts[f[0]])
        if nrm.dot(verts[f[0]] - pts[0]) < 0:
            faces = [tuple(reversed(f)) for f in faces]
        self.add(verts, faces, mat)

    def build(self, name, sharp=35, weld=2e-5):
        me = bpy.data.meshes.new(name)
        names = []
        for m in self.m:
            if m not in names:
                names.append(m)
        me.from_pydata(self.v, [], self.f)
        for n in names:
            me.materials.append(material(n))
        ix = {n: i for i, n in enumerate(names)}
        me.polygons.foreach_set('material_index', [ix[m] for m in self.m])
        me.update()
        bm = bmesh.new()
        bm.from_mesh(me)
        if weld:
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=weld)
        bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges[:])
        loose = [v for v in bm.verts if not v.link_faces]
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(me)
        bm.free()
        me.set_sharp_from_angle(angle=radians(sharp))
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


# ---------------------------------------------------------------- small maths
def lerp(a, b, t):
    return a + (b - a) * t


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def curve(knots):
    """Monotone cubic (PCHIP) through (x, y) knots, clamped outside."""
    k = sorted(knots)
    xs, ys = [a for a, _ in k], [b for _, b in k]
    n = len(xs)
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
    m = [0.0] * n
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0:
            h0, h1 = xs[i] - xs[i - 1], xs[i + 1] - xs[i]
            w1, w2 = 2 * h1 + h0, h1 + 2 * h0
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])

    def f(x):
        if x <= xs[0]:
            return ys[0]
        if x >= xs[-1]:
            return ys[-1]
        i = 0
        while x > xs[i + 1]:
            i += 1
        h = xs[i + 1] - xs[i]
        t = (x - xs[i]) / h
        return ((1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * h * m[i]
                + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * h * m[i + 1])
    return f


class Corner:
    """Quarter superellipse, arc-length parametrised: a=0 on the centreline, a=1 at the flank."""

    def __init__(self, n, W, L):
        self.e = 2.0 / n
        N = 400
        th = [pi / 2 * i / N for i in range(N + 1)]
        p = [(W * sin(t) ** self.e, L * cos(t) ** self.e if t < pi / 2 else 0) for t in th]
        s = [0.0]
        for i in range(N):
            s.append(s[-1] + math.hypot(p[i + 1][0] - p[i][0], p[i + 1][1] - p[i][1]))
        self.t = curve([(s[i] / s[-1], th[i]) for i in range(0, N + 1, 4)])

    def __call__(self, a):
        t = self.t(max(0.0, min(1.0, a)))
        return max(0.0, sin(t)) ** self.e, max(0.0, cos(t)) ** self.e


def plan(u, W, Yf, Yr, yf, yr, cf, cr):
    """Half outline. u 0..1 front centre->corner, 1..2 flank, 2..3 corner->rear centre."""
    if u <= 1:
        sx, sy = cf(u)
        return W * sx, yf + (Yf - yf) * sy
    if u < 2:
        return W, lerp(yf, yr, u - 1)
    sx, sy = cr(3 - u)
    return W * sx, yr + (Yr - yr) * sy


# ------------------------------------------------------------- vehicle shells
class Surface:
    """Parametric surface P(u, w); handles mirroring for u<0 and u>3."""

    def P(self, u, w):
        if u < 0:
            p = self._p(-u, w)
            return Vector((-p.x, p.y, p.z))
        if u > 3:
            p = self._p(6 - u, w)
            return Vector((-p.x, p.y, p.z))
        return self._p(u, w)

    def N(self, u, w, e=2e-3):
        du = self.P(u + e, w) - self.P(u - e, w)
        dw = self.P(u, w + e) - self.P(u, w - e)
        n = du.cross(dw)
        if n.length < 1e-12:
            return Vector((0, 0, 1))
        n.normalize()
        p = self.P(u, w)
        if n.dot(p - self.centre) < 0:
            n = -n
        return n

    def O(self, u, w, off):
        return self.P(u, w) + self.N(u, w) * off if off else self.P(u, w)

    # --- things that lie on the surface
    def patch(self, mb, uv, mat, na=8, nb=4, off=0.005, rnd=7.0, skirt=0.008, asamp=None):
        """uv(a, b), a and b in -1..1 -> (u, w). Rounded corners, small edge thickness."""
        A = asamp or edge_samples(na)
        B = edge_samples(nb)
        rows = []
        for b in B:
            rows.append([self.O(*uv(*round_sq(a, b, rnd)), off) for a in A])
        c = self.centre
        mb.grid(rows, mat, ref=c)
        if skirt:
            ring = [(a, B[0]) for a in A] + [(A[-1], b) for b in B[1:]] + \
                   [(a, B[-1]) for a in reversed(A[:-1])] + [(A[0], b) for b in reversed(B[1:-1])]
            top = [self.O(*uv(*round_sq(a, b, rnd)), off) for a, b in ring]
            bot = [self.O(*uv(*round_sq(a * 1.0, b * 1.0, rnd)), off - skirt) for a, b in ring]
            ctr = sum(top, Vector()) / len(top)
            mb.grid([top, bot], mat, ref=ctr, close=True)

    def seam(self, mb, uws, width=0.008, off=0.006, mat='trim', side=None):
        """Thin dark ribbon following (u, w) points: shut lines."""
        pts = [self.O(u, w, off) for u, w in uws]
        nr = [self.N(u, w) for u, w in uws]
        a, b = [], []
        for i, p in enumerate(pts):
            t = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
            s = t.cross(nr[i]).normalized() * width / 2
            a.append(p + s)
            b.append(p - s)
        mb.grid([a, b], mat, ref=self.centre)


def edge_samples(n):
    """-1..1, denser towards both ends."""
    return [sin(pi / 2 * (2 * i / n - 1)) * 0.55 + (2 * i / n - 1) * 0.45 for i in range(n + 1)]


def round_sq(a, b, m):
    r = max(abs(a), abs(b))
    if r < 1e-9 or not m:
        return a, b
    f = r / (abs(a) ** m + abs(b) ** m) ** (1 / m)
    f = lerp(1, f, r * r)
    return a * f, b * f


class Body(Surface):
    """Lower body: wall (w 0..1), rounded shoulder (1..2), bonnet/deck to the centreline (2..3)."""

    def __init__(s, **k):
        s.__dict__.update(k)
        s.cf = Corner(s.nf, s.W, s.Yf - s.yf)
        s.cr = Corner(s.nr, s.W, s.yr - s.Yr)
        s.centre = Vector((0, (s.Yf + s.Yr) / 2, s.z0 + 0.25))

    def ring(s, u, side_in, front_in, rear_in):
        return plan(u, s.W - side_in, s.Yf - front_in, s.Yr + rear_in, s.yf, s.yr, s.cf, s.cr)

    def taper(s, y):
        t = s.tap[0] * smooth((y - s.tap[1]) / (s.yf - s.tap[1]))
        t += s.tap[2] * smooth((s.tap[3] - y) / (s.tap[3] - s.yr))
        return t

    def _p(s, u, w):
        # height of the shoulder at this column
        _, yb = s.ring(u, 0, 0, 0)
        zs = s.zsh(yb)
        kf = 1 - u if u < 1 else 0          # 1 at the nose centre, 0 on the flank
        kr = u - 2 if u > 2 else 0
        kf, kr = smooth(kf * 1.6), smooth(kr * 1.6)
        ks = 1 - kf - kr
        rin = s.Rside * ks + s.Rfront * kf + s.Rrear * kr
        rz = s.Rz * ks + s.Rzf * kf + s.Rzr * kr
        if w <= 1:
            z = lerp(s.z0, zs, max(w, -0.05))
            x, y = s.ring(u, s.side(w), s.front(w), s.rear(w))
        elif w <= 2:
            ph = (w - 1) * pi / 2
            d = rin * (1 - cos(ph))
            z = zs + rz * sin(ph)
            x, y = s.ring(u, s.side(1) + d, s.front(1) + d, s.rear(1) + d)
        else:
            x1, y1 = s.ring(u, s.side(1) + rin, s.front(1) + rin, s.rear(1) + rin)
            x1 *= 1 - s.taper(y1)
            k = max(0.0, 3 - w)
            py = s.yf if u < 1 else (s.yr if u > 2 else y1)
            x, y = x1 * k, lerp(py, y1, k)
            ze = zs + rz
            # edge height at this y (for the fan parts use the local column)
            hc = s.top(y)
            z = hc + (ze - hc) * k ** 2.6 if u < 1 or u > 2 else hc + (ze - hc) * k ** 2.6
            z += s.crease(x, y) * smooth(k * 6) * smooth((1 - k) * 8)
            return Vector((x, y, z))
        x *= 1 - s.taper(y)
        for yw in s.axles:
            r = math.hypot(y - yw, z - s.rw)
            if z > s.rw * 0.6 and 0.9 < u < 2.1:
                x += s.flare * exp(-((r - s.ra - 0.01) / 0.075) ** 2)
        return Vector((x, y, z))

    crease = staticmethod(lambda x, y: 0.0)
    flare = 0.016

    def u_at(s, y):
        """u of the flank column at y (only between the corners)."""
        return 1 + (y - s.yf) / (s.yr - s.yf)

    def w_at(s, z, u=1.5):
        _, y = s.ring(u, 0, 0, 0)
        return (z - s.z0) / (s.zsh(y) - s.z0)

    def mesh(s, mb, nf=9, nr=6, rows=None, fil=2, top=(0.9, 0.68, 0.36, 0.0), arc=12,
             gaps=0.27, trim_z=0.27, trim_side=True, cut_top=None):
        """Wall with circular wheel arches (columns sit on the circle), shoulder and top."""
        cols = [(i / nf, None) for i in range(nf)]
        ys = []
        edges = [s.yf]
        for yw in sorted(s.axles, reverse=True):
            edges += [(yw + s.ra, yw - s.ra)]
        last = s.yf
        for yw in sorted(s.axles, reverse=True):
            hi, lo = yw + s.ra, yw - s.ra
            n = max(1, round((last - hi) / gaps))
            for i in range(n):
                ys.append((lerp(last, hi + 0.012, i / n), None))
            ys.append((hi + 0.012, None))
            for i in range(arc + 1):
                t = pi * i / arc
                ys.append((yw + s.ra * cos(t), s.rw + s.ra * sin(t)))
            ys.append((lo - 0.012, None))
            last = lo - 0.012
        n = max(1, round((last - s.yr) / gaps))
        for i in range(1, n + 1):
            ys.append((lerp(last, s.yr, i / n), None))
        cols += [(s.u_at(y), z) for y, z in ys]
        cols += [(2 + i / nr, None) for i in range(1, nr + 1)]
        W = rows or [0, 0.12, 0.27, 0.5, 0.70, 0.80, 0.87, 1.0]
        lip, table = [], []
        for u, za in cols:
            c = []
            wl = s.w_at(za, u) if za else 0.0
            wk = max(0.78, min(0.96, wl + 0.12))      # rows above wk keep their height
            for w in W:
                ww = w if (not za or w >= wk) else lerp(wl, wk, w / wk)
                c.append(s.P(u, ww))
            for i in range(1, fil + 1):
                c.append(s.P(u, 1 + i / fil))
            for k in top:
                c.append(s.P(u, 3 - k))
            e = c[0]
            lp = Vector((e.x * 0.955, e.y - (0.03 if u < 1 else -0.03 if u > 2 else 0), e.z + (0.0 if za else 0.004)))
            table.append([lp] + c)
        m = mb.mark()

        def matfn(i, j):
            c = (table[i][j] + table[i + 1][j + 1]) / 2
            if j == 0:
                return 'trim'
            if cols[i][1] and cols[i + 1][1]:
                return 'paint'
            return 'trim' if c.z < trim_z else 'paint'
        mb.grid(table, 'paint', ref=s.centre, matfn=matfn,
                skip=(lambda i, j: cut_top and j > len(W) + fil and cut_top(table[i][j])) if cut_top else None)
        # wheel wells
        for yw in s.axles:
            rowsw = []
            for x in (s.W * 0.965, s.W - 0.36):
                rowsw.append([Vector((x, yw + s.ra * cos(t), s.rw + s.ra * sin(t)))
                              for t in [-0.45 + (pi + 0.9) * i / 11 for i in range(12)]])
            m2 = mb.mark()
            mb.grid(rowsw, 'trim', ref=(s.W - 0.2, yw, s.rw))
            for q in range(m2[1], len(mb.f)):       # wells are seen from inside
                mb.f[q] = tuple(reversed(mb.f[q]))
            c = len(mb.v)
            mb.v += rowsw[1]
            mb.f.append(tuple(range(c, c + 12)))
            mb.m.append('trim')
            a, b, cc = (mb.v[i] for i in mb.f[-1][:3])
            if (b - a).cross(cc - a).x < 0:
                mb.f[-1] = tuple(reversed(mb.f[-1]))
        mb.mirror(m)

    def floor(s, mb, z=None):
        z = z or s.z0 + 0.02
        xs = s.W - 0.36
        # full-width between the axles, narrow at the wheels
        ax = sorted(s.axles, reverse=True)
        segs, last = [], s.Yf - 0.30
        for yw in ax:
            segs.append((last, yw + s.ra, s.W - 0.10))
            segs.append((yw + s.ra, yw - s.ra, xs))
            last = yw - s.ra
        segs.append((last, s.Yr + 0.28, s.W - 0.10))
        for a, b, x in segs:
            c = x * (0.80 if a > s.yf or b < s.yr else 1)
            mb.box((0, (a + b) / 2, z + 0.04), (2 * c, a - b, 0.08), 'trim')


class Cabin(Surface):
    """Greenhouse: base ring -> roof ring (w 0..1), roof to the centreline (1..2)."""

    def __init__(s, **k):
        s.__dict__.update(k)
        b, t = s.base, s.roof
        s.bf = Corner(b['nf'], b['W'], b['Yf'] - b['yf'])
        s.br = Corner(b['nr'], b['W'], b['yr'] - b['Yr'])
        s.tf = Corner(t['nf'], t['W'], t['Yf'] - t['yf'])
        s.tr = Corner(t['nr'], t['W'], t['yr'] - t['Yr'])
        s.centre = Vector((0, (t['yf'] + t['yr']) / 2, s.zc))

    def _roofz(s, x, y):
        return s.ztop(y) - s.drop * min(1.3, abs(x) / s.roof['W']) ** 3.2

    def _p(s, u, w):
        b, t = s.base, s.roof
        tx, ty = plan(u, t['W'], t['Yf'], t['Yr'], t['yf'], t['yr'], s.tf, s.tr)
        tx *= s.rtaper(ty)
        if w <= 1:
            bx, by = plan(u, b['W'], b['Yf'], b['Yr'], b['yf'], b['yr'], s.bf, s.br)
            bx *= s.btaper(by)
            bz, tz = s.zbelt(by), s._roofz(tx, ty)
            k = w + s.lean * w * (1 - w) * 0
            p = Vector((lerp(bx, tx, k), lerp(by, ty, k), lerp(bz, tz, k)))
            q = 4 * w * (1 - w) + 0.0
            kf, kr = (1 - u if u < 1 else 0), (u - 2 if u > 2 else 0)
            kf, kr = smooth(kf * 1.5), smooth(kr * 1.5)
            ks = 1 - kf - kr
            # barrel: push outwards and up
            p += Vector((s.barrel[0] * ks * (0.9 if bx > 0 else 0),
                         s.barrel[1] * kf - s.barrel[2] * kr,
                         0.5 * (s.barrel[1] * kf + s.barrel[2] * kr))) * q
            return p
        k = 2 - w
        py = t['yf'] if u < 1 else (t['yr'] if u > 2 else ty)
        x, y = tx * k, lerp(py, ty, k)
        return Vector((x, y, s._roofz(x, y)))

    lean = 0
    barrel = (0.03, 0.02, 0.02)
    rtaper = staticmethod(lambda y: 1.0)
    btaper = staticmethod(lambda y: 1.0)

    def u_of(s, y, top=False):
        r = s.roof if top else s.base
        return 1 + (y - r['yf']) / (r['yr'] - r['yf'])

    def cell(s, mb, u0, u1, win=None, na=8, nb=6, frame='paint', v=(0, 1), rim='trim',
             glass='glass', rimw=0.014, rnd=7.0, mirror=True, both=None):
        """One vertical strip between columns u0 and u1 (functions of w or numbers).
        win = (U0, U1, V0, V1) in cell fractions: rounded opening with a glass pane."""
        f0 = u0 if callable(u0) else (lambda w, c=u0: c)
        f1 = u1 if callable(u1) else (lambda w, c=u1: c)

        def uw(a, b):
            w = lerp(v[0], v[1], b)
            return lerp(f0(w), f1(w), a), w
        A = [(x + 1) / 2 for x in edge_samples(na)]
        B = [(x + 1) / 2 for x in edge_samples(nb)]
        m = mb.mark()
        if not win:
            mb.grid([[s.P(*uw(a, b)) for a in A] for b in B], frame, ref=s.centre)
        else:
            U0, U1, V0, V1 = win
            ring = [(i, 0) for i in range(na + 1)] + [(na, j) for j in range(1, nb + 1)] + \
                   [(i, nb) for i in range(na - 1, -1, -1)] + [(0, j) for j in range(nb - 1, 0, -1)]

            def inner(a, b, g=0.0, off=0.0):
                x, y = round_sq(2 * a - 1, 2 * b - 1, rnd)
                x, y = (x + 1) / 2, (y + 1) / 2
                aa = lerp(U0 - g / s.cw, U1 + g / s.cw, x)
                bb = lerp(V0 - g / s.ch, V1 + g / s.ch, y)
                return s.O(*uw(aa, bb), off)
            s.cw = (s.P(*uw(1, .5)) - s.P(*uw(0, .5))).length
            s.ch = (s.P(*uw(.5, 1)) - s.P(*uw(.5, 0))).length
            r0 = [s.P(*uw(A[i], B[j])) for i, j in ring]
            r1 = [inner(A[i], B[j], rimw) for i, j in ring]
            r2 = [inner(A[i], B[j], 0, -0.003) for i, j in ring]
            mb.grid([r0, r1], frame, ref=s.centre, close=True)
            mb.grid([r1, r2], rim, ref=s.centre, close=True)
            mb.grid([[inner(a, b, 0, -0.003) for a in A] for b in B], glass, ref=s.centre)
        if mirror:
            mb.mirror(m)

    def top(s, mb, us, ks=(1, 0.94, 0.82, 0.5, 0), mat='paint'):
        m = mb.mark()
        mb.grid([[s.P(u, 2 - k) for u in us] for k in ks], mat, ref=s.centre)
        mb.mirror(m)


# --------------------------------------------------------------------- wheels
def wheel_mesh(name, R=0.32, width=0.205, rim_r=0.225, style='car', seg=24):
    """Axis along X, outer face at +X, centred on the hub."""
    mb = MB()
    M = Matrix.Rotation(pi / 2, 4, 'Y')          # lathe Z axis -> +X
    h = width / 2
    s = 0.018 if style == 'car' else 0.03
    prof = [(rim_r, -h + 0.006), (R - 0.035, -h), (R, -h + s * 1.4),
            (R, h - s * 1.2), (rim_r + 0.014, h), (rim_r - 0.004, h - 0.012)]
    mb.lathe(prof, seg, 'tyre', M)
    if style == 'car':
        mb.lathe([(rim_r - 0.004, h - 0.012), (rim_r - 0.012, h - 0.008), 
                  (rim_r - 0.028, h - 0.09)], seg, 'rim', M)
        mb.lathe([(rim_r - 0.03, h - 0.09), (0.0, h - 0.09)], seg, 'trim', M)
        mb.lathe([(0.15, h - 0.08), (0.07, h - 0.08)], 16, 'metal', M)
        mb.lathe([(0.072, h - 0.06), (0.064, h - 0.020), (0.0, h - 0.014)], 12, 'rim', M)
        n = 5
        for i in range(n):
            for sd in (-1, 1):
                a0 = 2 * pi * i / n + sd * 0.17
                a1 = 2 * pi * i / n + sd * 0.27
                p0 = Vector((0, cos(a0) * 0.05, sin(a0) * 0.05))
                p1 = Vector((0, cos(a1) * (rim_r - 0.02), sin(a1) * (rim_r - 0.02)))
                t = (p1 - p0).normalized()
                c = Vector((0, -t.z, t.y))
                w0, w1 = 0.015, 0.012
                x0, x1 = h - 0.022, h - 0.024
                vs = [p0 + c * w0 + Vector((x0 - .012, 0, 0)), p0 + c * w0 * .55 + Vector((x0, 0, 0)),
                      p0 - c * w0 * .55 + Vector((x0, 0, 0)), p0 - c * w0 + Vector((x0 - .012, 0, 0)),
                      p1 + c * w1 + Vector((x1 - .012, 0, 0)), p1 + c * w1 * .55 + Vector((x1, 0, 0)),
                      p1 - c * w1 * .55 + Vector((x1, 0, 0)), p1 - c * w1 + Vector((x1 - .012, 0, 0))]
                vs += [vs[0] - Vector((.03, 0, 0)), vs[3] - Vector((.03, 0, 0)),
                       vs[4] - Vector((.03, 0, 0)), vs[7] - Vector((.03, 0, 0))]
                fs = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (8, 0, 4, 10), (3, 9, 11, 7)]
                mb.add(vs, fs, 'rim', ref=(p0 + p1) / 2 + Vector((x0 - .04, 0, 0)))
    else:                                        # commercial steel wheel, deep or raised hub
        d = -0.10 if style == 'dual' else 0.02
        mb.lathe([(rim_r - 0.004, h - 0.012), (rim_r - 0.02, h - 0.005), (rim_r - 0.03, h - 0.03),
                  (rim_r - 0.05, h - 0.06 + min(d, 0)), (rim_r * 0.62, h - 0.05 + d), (rim_r * 0.60, h - 0.03 + d),
                  (rim_r * 0.42, h - 0.03 + d), (rim_r * 0.40, h + 0.0 + d), (rim_r * 0.3, h + 0.02 + d), (0, h + 0.02 + d)],
                 seg, 'rim', M)
        for i in range(10):
            a = 2 * pi * i / 10
            c = Vector((h - 0.03 + d, cos(a) * rim_r * 0.52, sin(a) * rim_r * 0.52))
            mb.cyl(c, c + Vector((0.022, 0, 0)), 0.013, 'metal', 6)
    # inner side
    mb.lathe([(0.0, -h + 0.006), (rim_r, -h + 0.006)], seg // 2, 'trim', M)
    ob = mb.build(name, sharp=32)
    return ob.data, ob


def place_wheels(data, first, specs):
    """specs: (name, x, y, z); right side uses the mesh as is, left side is turned by 180 deg."""
    out = []
    for i, (n, x, y, z) in enumerate(specs):
        ob = first if i == 0 else bpy.data.objects.new(n, data)
        ob.name = n
        if i:
            bpy.context.scene.collection.objects.link(ob)
        ob.location = (x, y, z)
        ob.rotation_euler = (0, 0, 0 if x > 0 else pi)
        out.append(ob)
    return out


# ----------------------------------------------------------------------- cars
def seat(mb, x, y, z, w=0.50, bench=False):
    M = Matrix.Rotation(radians(-14), 4, 'X')
    mb.box((x, y, z + 0.07), (w, 0.50, 0.16), 'interior', 0.04)
    mb.box((x, y - 0.30, z + 0.40), (w, 0.14, 0.62), 'interior', 0.05, M=Matrix.Rotation(radians(14), 4, 'X'))
    for dx in ((0,) if not bench else (-0.38, 0.38)):
        mb.box((x + dx, y - 0.395, z + 0.79), (0.24, 0.09, 0.16), 'interior', 0.03)


def mirrors(mb, x, y, z, s=1.0):
    m = mb.mark()
    rows = []
    for k, (dy, sc) in enumerate([(-0.055, 0.86), (-0.03, 1.0), (0.03, 0.88), (0.062, 0.6), (0.078, 0.2)]):
        row = []
        for i in range(10):
            t = 2 * pi * i / 10
            cx, cz = cos(t), sin(t)
            cx = math.copysign(abs(cx) ** 0.7, cx) * 0.10 * sc
            cz = math.copysign(abs(cz) ** 0.7, cz) * 0.065 * sc
            row.append(Vector((x + (0.10 + cx) * s, y + (dy - 0.03 * (cx / 0.1)) * s, z + cz * s)))
        rows.append(row)
    c = (x + 0.10 * s, y, z)
    mb.grid(rows, 'paint', ref=c, close=True, matfn=lambda i, j: 'trim' if (i == 0 or 5 < j < 9) else 'paint')
    mb.add(rows[0], [tuple(range(10))], 'glass', ref=c)
    mb.add(rows[-1], [tuple(range(10))], 'paint', ref=c)
    mb.box((x + 0.01 * s, y - 0.0, z - 0.055 * s), (0.12 * s, 0.05 * s, 0.03 * s), 'trim', 0.008)
    mb.mirror(m)


def build_car(name, S):
    """S: dictionary of dimensions and profile curves (see CARS)."""
    B = Body(**S['body'])
    if 'crease' in S:
        B.crease = S['crease']
    C = Cabin(**S['cabin'])
    if 'rtaper' in S:
        C.rtaper = S['rtaper']
    if 'btaper' in S:
        C.btaper = S['btaper']
    C.barrel = S.get('barrel', C.barrel)
    mb = MB()
    cb = S['cabin']['base']

    def under(p):        # deck under the cabin is not needed
        return p.x < cb['W'] - 0.16 and cb['yr'] - 0.12 < p.y < cb['yf'] + 0.1
    B.mesh(mb, cut_top=under)
    B.floor(mb)

    # ---- greenhouse cells from the windscreen to the rear screen
    cells = S['cells']
    us = [0.0]
    ua = cells[0][1]
    C.cell(mb, -ua, ua, win=S['screen'], na=12, nb=4, mirror=False, rimw=0.02, rnd=9)
    for (u0, u1, win, frame) in cells[1:]:
        C.cell(mb, u0, u1, win=win, na=6 if win else 2, nb=4, frame=frame)
    ur = cells[-1][1] if not callable(cells[-1][1]) else cells[-1][1](1)
    C.cell(mb, ur, 6 - ur, win=S['rear_screen'], na=10, nb=4, mirror=False, rimw=0.02, rnd=8)
    A12 = [(x + 1) / 2 for x in edge_samples(12)]
    A10 = [(x + 1) / 2 for x in edge_samples(10)]
    A6, A2 = [(x + 1) / 2 for x in edge_samples(6)], [0, .5, 1]
    cols = [lerp(-ua, ua, a) for a in A12 if a >= 0.5]
    for (u0, u1, win, fr) in cells[1:]:
        a0 = u0(1) if callable(u0) else u0
        a1 = u1(1) if callable(u1) else u1
        cols += [lerp(a0, a1, a) for a in (A6 if win else A2)][1:]
    cols += [lerp(ur, 6 - ur, a) for a in A10 if 0 < a <= 0.5]
    C.top(mb, cols)

    # ---- interior
    yb, W = S['seats'], cb['W']
    zf = 0.32
    for x in (-0.36, 0.36):
        seat(mb, x, yb[0], zf)
    seat(mb, 0, yb[1], zf, w=1.22, bench=True)
    zc = S['body']['zsh'](yb[0])
    ycowl = cb['Yf']
    mb.box((0, ycowl - 0.42, zc - 0.10), (2 * W - 0.18, 0.62, 0.22), 'interior', 0.06)
    mb.lathe([(0.17, -0.012), (0.19, 0.0), (0.17, 0.012), (0.155, 0.0), (0.17, -0.012)], 16, 'trim',
             Matrix.Translation((-0.36, ycowl - 0.80, zc + 0.01)) @ Matrix.Rotation(radians(65), 4, 'X'))
    mb.box((0, (cb['yf'] + cb['yr']) / 2, 0.30), (2 * W - 0.1, cb['yf'] - cb['yr'], 0.04), 'interior')
    if S.get('shelf'):
        y0, y1, z = S['shelf']
        mb.box((0, (y0 + y1) / 2, z), (2 * W - 0.22, y0 - y1, 0.03), 'interior')

    S['details'](mb, B, C, S)
    mirrors(mb, *S['mirror'])
    body = mb.build('body')

    R, x = S['body']['rw'], S['body']['W'] - 0.012 - 0.1025
    d, o = wheel_mesh(name + '_wheel', R, 0.205, R - 0.088)
    yf, yr = S['body']['axles']
    place_wheels(d, o, [('wheel_fr', x, yf, R), ('wheel_fl', -x, yf, R), ('wheel_rr', x, yr, R), ('wheel_rl', -x, yr, R)])
    return body


def car_details(mb, B, C, S):
    D = S['d']
    # -------- front: lamps, grille, lower intake, plate
    m = mb.mark()

    def quad(u0, u1, lo0, lo1, hi0, hi1):
        def f(a, b):
            t = (a + 1) / 2
            lo, hi = lerp(lo0, lo1, t), lerp(hi0, hi1, t)
            return lerp(u0, u1, t), lerp(lo, hi, (b + 1) / 2)
        return f
    h = D['head']
    B.patch(mb, quad(*h), 'trim', 7, 2, off=0.005, rnd=6)
    u0, u1, a, b, c, d = h
    B.patch(mb, quad(u0 + .03, u1 - .02, lerp(a, c, .42), lerp(b, d, .35), c - .035, d - .03), 'light_front', 7, 2, off=0.008, rnd=5)
    t = D['tail']
    B.patch(mb, quad(*t), 'trim', 7, 2, off=0.005, rnd=6)
    u0, u1, a, b, c, d = t
    B.patch(mb, quad(u0 + .02, u1 - .03, lerp(a, c, .36), lerp(b, d, .42), lerp(a, c, .90), lerp(b, d, .90)), 'light_rear', 7, 2, off=0.010, rnd=6)
    B.patch(mb, quad(u0 + .06, lerp(u0, u1, .75), lerp(a, c, .10), lerp(b, d, .12), lerp(a, c, .26), lerp(b, d, .30)), 'indicator', 5, 1, off=0.010, rnd=6)
    fog = D['fog']
    B.patch(mb, quad(*fog), 'trim', 4, 2, off=0.004, rnd=4)
    mb.mirror(m)
    g = D['grille']
    B.patch(mb, lambda a, b: (a * g[0] * (1 - 0.12 * (1 - b) / 2 * g[3]), lerp(g[1], g[2], (b + 1) / 2)), 'trim', 10, 2, off=0.005, rnd=5)
    for k in range(1, 4):
        w = lerp(g[1], g[2], k / 4)
        B.seam(mb, [(g[0] * 0.92 * (i / 4 - 1), w) for i in range(9)], width=0.008, off=0.008, mat='metal' if g[4] else 'rim')
    lo = D['intake']
    B.patch(mb, lambda a, b: (a * lo[0] * (1 + .12 * (1 - b) / 2), lerp(lo[1], lo[2], (b + 1) / 2)), 'trim', 10, 2, off=0.005, rnd=5)
    p = D['plate_f']
    B.patch(mb, lambda a, b: (a * p[0], lerp(p[1], p[2], (b + 1) / 2)), 'plate', 4, 1, off=0.012, rnd=0)
    p = D['plate_r']
    B.patch(mb, lambda a, b: (3 + a * p[0], lerp(p[1], p[2], (b + 1) / 2)), 'plate', 4, 1, off=0.010, rnd=0)
    # rear bumper lower diffuser
    q = D['diff']
    B.patch(mb, lambda a, b: (3 + a * q[0], lerp(q[1], q[2], (b + 1) / 2)), 'trim', 10, 2, off=0.008, rnd=4)
    # tailgate / boot shut line on the wall
    if 'gate' in D:
        g = D['gate']
        pts = [(3 - g[0], 1.0)] + [(3 - g[0], lerp(1.0, g[1] + .04, i / 4)) for i in range(1, 5)]
        pts += [(3 - g[0] + g[0] * 2 * i / 12, g[1]) for i in range(0, 13)]
        pts += [(3 + g[0], lerp(g[1] + .04, 1.0, i / 4)) for i in range(5)]
        B.seam(mb, pts)
    # -------- shut lines
    m = mb.mark()
    for y0, y1, y2 in D['doors']:            # y at the sill, at mid height, at the belt
        f = curve([(0.12, y0), (0.5, y1), (1.0, y2)])
        B.seam(mb, [(B.u_at(f(w)), w) for w in [0.12 + 1.35 * i / 10 for i in range(11)]])
    for y in D['handles']:
        u, w = B.u_at(y), D['handle_w']
        B.patch(mb, lambda a, b: (u + a * 0.032, w + b * 0.016), 'paint', 5, 2, off=0.022, rnd=4, skirt=0.024)
    # bonnet shut line: along the wing top, then across the nose
    bn = D['bonnet']
    pts = [(B.u_at(lerp(bn[0], B.yf, i / 6)), 2.0 + bn[1]) for i in range(7)]
    pts += [(1 - i / 14, lerp(2.0 + bn[1], bn[2], smooth(i / 14))) for i in range(1, 15)]
    B.seam(mb, pts)
    mb.mirror(m)
    # wipers lying at the screen base
    for s0, s1 in ((-0.62, 0.02), (0.02, 0.60)):
        a, b = C.O(s0, 0.10, 0.015), C.O(s1, 0.15, 0.015)
        mid = C.O((s0 + s1) / 2, 0.115, 0.02)
        mb.tube([a, mid, b], 0.007, 'trim', 5)
    # cowl strip between bonnet and screen
    # shark-fin antenna
    ya = D['fin']
    z = C.P(C.u_of(ya, True), 2).z
    mb.add([(-0.018, ya + .07, z - .004), (0.018, ya + .07, z - .004), (0.022, ya - .07, z - .004), (-0.022, ya - .07, z - .004),
            (0, ya - .055, z + .055), (0, ya - .075, z + .05)],
           [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], 'trim', ref=(0, ya, z + .01))


def car_spec(kind):
    """Three cars share the scheme; the numbers differ."""
    if kind == 'hatch':
        Yf, Yr, W, ax, R = 2.10, -2.10, 0.90, (1.24, -1.36), 0.332
        zsh = curve([(-2.1, .925), (-1.4, .915), (-.5, .88), (.6, .85), (1.3, .81), (1.75, .755), (2.1, .69)])
        top = curve([(-2.1, .965), (-1.0, .97), (.5, .98), (.95, .945), (1.35, .885), (1.7, .805), (1.905, .735), (2.1, .66)])
    else:
        Yf, Yr, W, ax, R = 2.35, -2.35, 0.91, (1.47, -1.38), 0.342
        zsh = curve([(-2.35, .925), (-1.4, .90), (-.5, .87), (.7, .84), (1.5, .80), (2.0, .745), (2.35, .685)])
        if kind == 'sedan':
            zsh = curve([(-2.35, .955), (-1.9, .925), (-1.4, .90), (-.5, .87), (.7, .84), (1.5, .80), (2.0, .745), (2.35, .685)])
            top = curve([(-2.35, .99), (-2.225, 1.0), (-1.9, .995), (-1.5, .985), (.5, .975), (1.08, .94), (1.55, .875), (1.95, .795), (2.155, .73), (2.35, .66)])
        else:
            top = curve([(-2.35, .97), (-1.4, .97), (.5, .975), (1.08, .94), (1.55, .875), (1.95, .795), (2.155, .73), (2.35, .66)])
    side = curve([(0, .075), (.10, .040), (.22, .016), (.38, .004), (.52, .0), (.66, .009), (.76, .015), (.84, .004), (.88, .002), (1.0, .022)])
    front = curve([(0, .13), (.12, .045), (.28, .004), (.45, .0), (.62, .018), (.8, .05), (1.0, .095)])
    rear = curve([(0, .14), (.14, .035), (.3, .0), (.45, .008), (.55, .03), (.75, .045), (1.0, .075)])
    body = dict(W=W, Yf=Yf, Yr=Yr, yf=ax[0] + R + .075, yr=ax[1] - R - .075, nf=2.35, nr=2.9, z0=0.17, zsh=zsh, top=top,
                side=side, front=front, rear=rear, axles=ax, rw=R, ra=R + .04, tap=(.03, .5, .035, -.6),
                Rside=.055, Rz=.03, Rfront=.10, Rzf=.035, Rrear=.05, Rzr=.045)
    belt = lambda y: zsh(y) + .02
    S = dict(body=body)

    def bonnet_crease(x, y):
        x = abs(x)
        c = .40 + .10 * (y - 1.0)
        return .010 * exp(-((x - c) / .07) ** 2) * smooth((y - .8) / .4)
    S['crease'] = bonnet_crease
    if kind == 'hatch':
        base = dict(W=.81, Yf=1.02, yf=.58, nf=2.3, Yr=-1.99, yr=-1.62, nr=2.8)
        roof = dict(W=.615, Yf=.20, yf=.0, nf=2.5, Yr=-1.72, yr=-1.50, nr=3.0)
        ztop = curve([(-1.75, 1.375), (-1.4, 1.42), (-.7, 1.458), (-.2, 1.46), (.2, 1.415)])
        S['seats'] = (-.05, -.90)
        S['shelf'] = (-1.25, -1.80, .90)
        S['mirror'] = (.82, .52, 1.0)
        fin = -1.45
    elif kind == 'estate':
        base = dict(W=.82, Yf=1.16, yf=.70, nf=2.3, Yr=-2.24, yr=-1.90, nr=3.0)
        roof = dict(W=.62, Yf=.30, yf=.10, nf=2.5, Yr=-1.98, yr=-1.80, nr=3.2)
        ztop = curve([(-2.0, 1.375), (-1.6, 1.42), (-.8, 1.462), (-.2, 1.468), (.3, 1.425)])
        S['seats'] = (.05, -.90)
        S['shelf'] = (-1.30, -2.05, .88)
        S['mirror'] = (.83, .64, .99)
        fin = -1.7
    else:
        base = dict(W=.82, Yf=1.16, yf=.70, nf=2.3, Yr=-1.93, yr=-1.46, nr=2.4)
        roof = dict(W=.605, Yf=.30, yf=.10, nf=2.5, Yr=-1.16, yr=-.98, nr=2.6)
        ztop = curve([(-1.2, 1.36), (-.9, 1.41), (-.45, 1.445), (-.1, 1.45), (.3, 1.408)])
        S['seats'] = (.05, -.85)
        S['shelf'] = (-1.12, -1.65, .93)
        S['mirror'] = (.83, .64, .99)
        fin = -.98
    S['cabin'] = dict(base=base, roof=roof, zbelt=belt, ztop=ztop, drop=.075, zc=.9)
    S['btaper'] = lambda y: 1 - .06 * smooth((-y - .3) / 1.6)
    S['rtaper'] = lambda y: 1 - .07 * smooth((-y - .3) / 1.4)
    S['screen'] = (.035, .965, .045, .955)

    # cell borders: straight B pillar means equal y at belt and roof
    def at(yb, yt):
        b0, b1, t0, t1 = base['yf'], base['yr'], roof['yf'], roof['yr']

        def f(w):
            y0 = lerp(yb, yt, w)
            return 1 + (y0 - lerp(b0, t0, w)) / (lerp(b1, t1, w) - lerp(b0, t0, w))
        return f
    if kind == 'hatch':
        bp0, bp1 = at(-.38, -.42), at(-.47, -.51)
        cp0 = at(-1.52, -1.24)
        S['cells'] = [(0, .84), (.84, 1.02, None, 'paint'),
                      (1.02, bp0, (.02, .985, .09, .90), 'paint'), (bp0, bp1, None, 'trim'),
                      (bp1, cp0, (.015, .93, .09, .90), 'paint'), (cp0, 2.30, None, 'paint')]
        S['rear_screen'] = (.03, .97, .10, .86)
    elif kind == 'estate':
        bp0, bp1 = at(-.32, -.36), at(-.41, -.45)
        cp0, cp1 = at(-1.30, -1.27), at(-1.38, -1.35)
        S['cells'] = [(0, .84), (.84, 1.02, None, 'paint'),
                      (1.02, bp0, (.02, .985, .09, .90), 'paint'), (bp0, bp1, None, 'trim'),
                      (bp1, cp0, (.015, .985, .09, .90), 'paint'), (cp0, cp1, None, 'trim'),
                      (cp1, 2.06, (.03, .86, .10, .89), 'paint'), (2.06, 2.28, None, 'paint')]
        S['rear_screen'] = (.03, .97, .12, .86)
    else:
        bp0, bp1 = at(-.32, -.36), at(-.41, -.45)
        S['cells'] = [(0, .84), (.84, 1.02, None, 'paint'),
                      (1.02, bp0, (.02, .985, .09, .90), 'paint'), (bp0, bp1, None, 'trim'),
                      (bp1, 1.93, (.015, .93, .09, .89), 'paint'), (1.93, 2.22, None, 'paint')]
        S['rear_screen'] = (.03, .97, .07, .93)
    dy = 0 if kind == 'hatch' else .10
    D = dict(
        head=(.52, 1.02, .73, .80, .95, 1.0),
        tail=(1.94, 2.60, .74, .66, .98, .90),
        fog=(.62, .86, .16, .22, .34, .40),
        grille=(.40, .56, .82, 1, kind != 'estate'),
        intake=(.50, .10, .34),
        plate_f=(.165, .40, .53), plate_r=(.19, .52, .66) if kind != 'sedan' else (.19, .56, .70),
        diff=(.62, .0, .17),
        doors=[(ax[0] - R - .13, ax[0] - R - .10, ax[0] - R - .12), (-.42 + dy * .6, -.42 + dy * .6, -.42 + dy * .6),
               (ax[1] + R + .16, ax[1] + R + .05, ax[1] + .12)],
        handles=(-.27 + dy * .6, -1.06 + dy * .4), handle_w=.80,
        bonnet=(base['yf'] + .10, .09, 1.75), fin=fin,
        gate=(.36, .40) if kind != 'sedan' else (.36, .44))
    S['d'] = D

    def details(mb, B, C, S):
        car_details(mb, B, C, S)
        if kind == 'hatch':                       # roof spoiler
            spoiler(mb, C, .085)
        if kind == 'estate':
            spoiler(mb, C, .05)
            m = mb.mark()                         # roof rails
            pts = [C.O(C.u_of(lerp(.02, -1.68, i / 7), True), 1.10, .035 if 0 < i < 7 else -.005) for i in range(8)]
            mb.tube(pts, .013, 'metal', 5)
            mb.mirror(m)
            # panoramic roof glass
            C.patch(mb, lambda a, b: roof_uv(C, a * .40, lerp(-.95, .12, (b + 1) / 2)),
                    'glass', 6, 5, off=.006, rnd=9)
        if kind == 'sedan':                       # boot lid: shut lines across the deck
            m = mb.mark()
            pts = [(2 + .9 * 0, 2.12)]
            ys = [lerp(base['yr'] - .08, B.yr, i / 5) for i in range(6)]
            B.seam(mb, [(B.u_at(y), 2.10) for y in ys if y >= B.yr] + [(2 + .42 * i / 5, 2.10 - .10 * i / 5) for i in range(1, 6)])
            mb.mirror(m)
    S['details'] = details
    return S


def roof_uv(C, x, y):
    t = C.roof
    y = min(t['yf'], max(t['yr'], y))
    u = C.u_of(y, True)
    k = abs(x) / (t['W'] * C.rtaper(y))
    return (u if x >= 0 else -u), 2 - k


def spoiler(mb, C, L):
    """Lip that carries the roof line past the rear screen."""
    n = 14
    us = [lerp(2.25, 3.75, i / n) for i in range(n + 1)]
    top0 = [C.O(u, 1.10, .003) for u in us]
    top1, bot1, bot0 = [], [], []
    for i, u in enumerate(us):
        p = C.P(u, 1.0)
        e = sin(pi * i / n) ** .35
        q = Vector((p.x * .99, p.y - L * e, p.z - .012 * e + .006))
        top1.append(q)
        bot1.append(q + Vector((0, .006, -.018)))
        bot0.append(C.P(u, .93))
    mb.grid([top0, top1, bot1, bot0], 'paint', ref=(0, C.roof['Yr'] + .02, C.ztop(C.roof['Yr']) - .03))


# ---------------------------------------------------------------------- drone
class Fuselage(Surface):
    """P(y, phi): superellipse sections with rounded ends. phi = 90 deg is the top."""
    Y0, Y1 = -0.152, 0.128
    centre = Vector((0, -0.01, 0))
    hw = staticmethod(curve([(-.152, .036), (-.10, .047), (-.045, .051), (.02, .046), (.075, .042), (.128, .036)]))
    zt = staticmethod(curve([(-.152, .024), (-.10, .034), (-.03, .040), (.03, .036), (.08, .025), (.128, .016)]))
    zb = staticmethod(curve([(-.152, .020), (-.06, .028), (.03, .027), (.08, .019), (.128, .013)]))
    zc = staticmethod(curve([(-.152, .006), (-.04, .0), (.05, .0), (.128, -.003)]))

    def P(s, y, ph):
        t = (2 * y - s.Y0 - s.Y1) / (s.Y1 - s.Y0)
        cap = max(0.0, 1 - abs(t) ** 4.2) ** (1 / 2.6)
        c, k = cos(ph), sin(ph)
        e = 2 / 2.6
        x = math.copysign(abs(c) ** e, c) * s.hw(y) * cap
        z = math.copysign(abs(k) ** e, k) * (s.zt(y) if k > 0 else s.zb(y)) * cap + s.zc(y)
        return Vector((x, y, z))


def blade_prop(name, ccw, R=0.115):
    mb = MB()
    chord = curve([(.0, .011), (.12, .016), (.32, .0265), (.6, .021), (.85, .0145), (.96, .010), (1.0, .0035)])
    twist = curve([(.0, 26), (.2, 24), (.5, 14), (1.0, 7)])
    sweep = curve([(.0, 0), (.35, .002), (.75, -.001), (1.0, -.011)])
    dihed = curve([(.0, 0), (.6, .0012), (1.0, .0045)])
    st = [0, .06, .12, .2, .28, .36, .46, .56, .66, .76, .84, .90, .94, .97, .99, 1.0]
    sec = [(1.0, 0), (.75, .045), (.45, .085), (.2, .085), (.05, .045), (0, 0), (.05, -.022), (.2, -.028), (.45, -.018), (.75, -.004)]
    for b in range(2):
        m = mb.mark()
        rows = []
        for t in st:
            r = lerp(.0085, R, t)
            c, a = chord(t), radians(twist(t))
            th = 1.5 if t < .1 else 1.0
            row = []
            for u, v in sec:
                x, z = (u - .32) * c, v * c * th
                row.append(Vector((r, sweep(t) - (x * cos(a) + z * sin(a)) * -1, dihed(t) + z * cos(a) - x * sin(a))))
            rows.append(row)
        n = len(sec)
        for i in range(len(rows) - 1):
            mb.grid(rows[i:i + 2], 'accent' if st[i] >= .90 else 'prop', close=True,
                    ref=sum(rows[i], Vector()) / n * .5 + sum(rows[i + 1], Vector()) / n * .5)
        mb.add(rows[-1], [tuple(range(n))], 'accent', ref=(0, 0, 0))
        if b:
            mb.transform(m, Matrix.Rotation(pi, 4, 'Z'))
        # blade root clamp with a screw
        k = mb.mark()
        mb.cyl((.0105, 0, -.0035), (.0105, 0, .0035), .0052, 'prop', 14, bevel=.0008)
        mb.cyl((.0105, 0, .0035), (.0105, 0, .0043), .0022, 'alu', 8)
        if b:
            mb.transform(k, Matrix.Rotation(pi, 4, 'Z'))
    mb.lathe([(.0, -.004), (.0088, -.004), (.0095, -.003), (.0095, .002), (.0082, .0045), (.0045, .0062), (0, .0066)], 24, 'prop')
    if ccw:
        mb.v = [Vector((p.x, -p.y, p.z)) for p in mb.v]
        mb.f = [tuple(reversed(f)) for f in mb.f]
    return mb.build(name, sharp=40, weld=1e-6)


def motor(mb, c):
    """Brushless outrunner on its pod; c = centre of the propeller hub."""
    M = Matrix.Translation(c)
    z = -.0055
    mb.lathe([(0, z), (.0045, z), (.0050, z - .001), (.0115, z - .0018), (.0140, z - .0032), (.0147, z - .0050),
              (.0147, z - .0062)], 32, 'alu', M, mats=['alu', 'alu', 'shell_dark', 'shell_dark', 'alu', 'alu'][::1])
    # bell wall: ribs with openings, coils visible behind
    for i in range(14):
        a = 2 * pi * i / 14
        mb.box(Vector(c) + Vector((cos(a) * .0139, sin(a) * .0139, z - .0088)), (.0016, .0024, .0056), 'shell_dark',
               M=Matrix.Rotation(a, 4, 'Z'))
    for i in range(12):
        a = 2 * pi * (i + .5) / 12
        q = Vector(c) + Vector((cos(a) * .0088, sin(a) * .0088, z - .0088))
        mb.cyl(q - Vector((cos(a), sin(a), 0)) * .003, q + Vector((cos(a), sin(a), 0)) * .0035, .0022, 'copper', 7)
    mb.lathe([(.0147, z - .0114), (.0149, z - .0114), (.0149, z - .0172), (.0140, z - .0180), (.0, z - .0180)], 32, 'shell_dark', M)
    mb.lathe([(.0, z - .0113), (.0147, z - .0113)], 24, 'shell_dark', M)


def rounded_loft(mb, pts, sizes, mat, seg=20, e=2.6, split=None, up=Vector((0, 0, 1))):
    """Sweep superelliptic sections (half width, half height) along pts. split: material below."""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    rows = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        s = t.cross(up).normalized()
        w = s.cross(t).normalized()
        a, b = sizes[i]
        row = []
        for k in range(seg):
            ph = 2 * pi * (k + .5) / seg
            c, q = cos(ph), sin(ph)
            row.append(p + s * (math.copysign(abs(c) ** (2 / e), c) * a) + w * (math.copysign(abs(q) ** (2 / e), q) * b))
        rows.append(row)
    for i in range(n - 1):
        mb.grid(rows[i:i + 2], mat, ref=(pts[i] + pts[i + 1]) / 2, close=True,
                matfn=(lambda _i, j: split if (j + .5) / seg > .5 and (j + 1) / seg < 1 else mat) if split else None)
    for i, q in ((0, 1), (-1, -2)):
        mb.add(rows[i], [tuple(range(seg))], mat, ref=pts[q])


def ease(pts, n):
    """Catmull-Rom resampling of a tuple list."""
    out = []
    m = len(pts)
    for i in range(m - 1):
        p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, m - 1)]
        for k in range(n):
            t = k / n
            out.append(tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)
                             for a, b, c, d in zip(p0, p1, p2, p3)))
    out.append(tuple(pts[-1]))
    return out


def build_drone():
    F = Fuselage()
    mb, led = MB(), MB()
    # ---- fuselage: light upper shell, dark tray, recessed parting line
    NY = 44
    ys = [F.Y0 + (F.Y1 - F.Y0) * (.5 - .5 * cos(pi * i / NY)) * 1.0 for i in range(NY + 1)]
    sp = radians(-10)
    ph = [sp + (pi - 2 * sp) * i / 34 for i in range(35)]
    g = radians(2.2)
    top = [[F.P(y, a) for a in ph] for y in ys]
    mb.grid(top, 'shell', ref=F.centre)
    ph2 = [pi - sp + g + (pi + 2 * sp - 2 * g) * i / 26 for i in range(27)]
    mb.grid([[F.P(y, a) for a in ph2] for y in ys], 'shell_dark', ref=F.centre)
    for q in (1, -1):
        a0, a1 = (sp, sp - g) if q > 0 else (pi - sp, pi - sp + g)
        rows = []
        for y in ys:
            p0, p1 = F.P(y, a0), F.P(y, a1)
            mid = (p0 + p1) / 2
            d = (Vector((0, y * .96, F.zc(y))) - mid)
            d = d.normalized() * min(.0016, d.length) if d.length > 1e-6 else d
            rows.append([p0, p0 + d, p1 + d, p1])
        mb.grid(rows, 'rubber', ref=(-q * .2, 0, 0))
    # ---- battery hatch, dark, slightly proud
    hd = radians(90)

    def hatch(a, b):
        y = lerp(-.136, -.018, (b + 1) / 2)
        return y, hd - a * radians(47 - 7 * (b + 1) / 2)
    F.patch(mb, hatch, 'shell_dark', 16, 16, off=.0016, rnd=9, skirt=.003)
    F.patch(mb, lambda a, b: (-.124 + b * .0035, hd - a * radians(20)), 'rubber', 8, 2, off=.0026, rnd=5, skirt=.002)
    # power button and four charge dots
    p, n = F.O(-.040, hd, .0014), F.N(-.040, hd)
    mb.cyl(p, p + n * .0016, .0062, 'alu', 28, bevel=.0004)
    mb.cyl(p, p + n * .0020, .0046, 'shell_dark', 24, bevel=.0003)
    for i in range(4):
        x = (i - 1.5) * .0062
        a = hd - math.copysign(math.asin((abs(x) / F.hw(-.056)) ** 1.3), x)
        q = F.O(-.056, a, .0014)
        led.cyl(q, q + F.N(-.056, hd) * .0006, .0012, 'led', 10)
    # accent stripes in front of the hatch, following the skin
    for y0, y1 in ((-.0095, -.0065), (-.0045, -.0035)):
        F.patch(mb, lambda a, b: (lerp(y0, y1, (b + 1) / 2), hd - a * radians(40)), 'accent', 14, 1, off=.0007, rnd=0, skirt=.001)
    # nose visor with the two forward sensors
    def visor(a, b):
        return lerp(.1105, .1245, (1 - b) / 2 + .10 * a * a * (1 - (1 - b) / 2)), hd - a * radians(80)
    F.patch(mb, visor, 'lens', 22, 6, off=.0008, rnd=5, skirt=.0015)
    for sx in (-1, 1):
        c = Vector((sx * .0185, .1185, .0058))
        d = Vector((sx * .10, 1, .10)).normalized()
        M = Matrix.Translation(c) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        mb.lathe([(.0066, -.006), (.0066, .0030), (.0060, .0036), (.0050, .0036), (.0046, .0024)], 24, 'shell_dark', M)
        mb.lathe([(.0046, .0024), (.0030, .0032), (.0, .0036)], 24, 'lens', M)
    # side intakes: three slats each side; rear outlet grille
    m = mb.mark()
    for i in range(4):
        F.patch(mb, lambda a, b: (.030 + i * .0075 + b * .0019 + a * .004, radians(24) + a * radians(13)), 'rubber', 6, 2, off=.0005, rnd=5, skirt=.001)
    for i in range(3):
        F.patch(mb, lambda a, b: (-.1475 + .0016 * i + b * .0004, radians(56 - 3 * i) + a * radians(24)), 'rubber', 7, 1, off=.0006, rnd=4, skirt=.001)
    mb.mirror(m)
    # rear status bar
    F.patch(led, lambda a, b: (-.1480 + b * .0010, hd + a * radians(24)), 'led', 10, 2, off=.0009, rnd=4, skirt=.0015)
    # downward sensors
    for y in (-.070, -.045):
        for sx in (-1, 1):
            z = F.P(y, radians(-90)).z
            mb.cyl((sx * .011, y, z + .003), (sx * .011, y, z - .0014), .0058, 'rubber', 18, bevel=.0005)
            mb.cyl((sx * .011, y, z), (sx * .011, y, z - .0019), .0038, 'lens', 16)
    # shut lines of the front cover and along the spine of the battery
    def line(pts, w=.0008, off=.0004):
        F.seam(mb, pts, width=w, off=off, mat='rubber')
    line([(.062 + .010 * sin(pi * i / 24), radians(8 + 164 * i / 24)) for i in range(25)])
    for x in (-.017, .017):
        line([(lerp(-.112, -.066, i / 8), hd - math.copysign(math.asin((abs(x) / F.hw(-.09)) ** 1.3), x)) for i in range(9)], .0012, .0022)
    for sx in (-1, 1):                              # cover screws
        for y, deg in ((.078, 42), (.004, 30)):
            a = hd - sx * radians(90 - deg)
            q, n = F.O(y, a, -.0004), F.N(y, a)
            mb.cyl(q, q + n * .0009, .0021, 'alu', 12)

    # ---- arms, pods, legs (right side, then mirrored)
    motors = {'fr': Vector((.185, .150, .040)), 'br': Vector((.185, -.155, .052))}
    m = mb.mark()
    ml = led.mark()
    for key, H in motors.items():
        f = 1 if key == 'fr' else -1
        root = Vector((.030, .068 if f > 0 else -.088, .004 if f > 0 else .010))
        hinge = Vector((.056, .080 if f > 0 else -.098, .005 if f > 0 else .012))
        end = H + Vector((0, 0, -.034))
        # shoulder fairing growing out of the body
        rounded_loft(mb, ease([(root.x - .012, root.y - f * .010, root.z), tuple(root), tuple(hinge)], 5),
                     [(lerp(.031, .0165, smooth(i / 10)), lerp(.0205, .0135, smooth(i / 10))) for i in range(11)],
                     'shell', 26, split='shell_dark')
        # hinge barrel
        mb.lathe([(0, -.0150), (.0145, -.0150), (.0160, -.0135), (.0160, -.0012), (.0153, -.0008), (.0153, .0008), (.0160, .0012),
                  (.0160, .0135), (.0145, .0150), (.0062, .0150), (.0056, .0143), (0, .0143)], 32, 'shell_dark',
                 Matrix.Translation(hinge), mats=['shell_dark'] * 4 + ['rubber'] + ['shell_dark'] * 4 + ['alu', 'alu'])
        # arm: flat oval, waisted, swelling into the motor pod
        d = end - hinge
        cps = [tuple(hinge + d * t + Vector((0, f * .006 * sin(pi * t), .010 * sin(pi * t)))) for t in (.03, .16, .34, .55, .75, .90, 1.0)]
        path = ease(cps, 4)
        prof_w = curve([(0, .0125), (.15, .0118), (.5, .0088), (.8, .0092), (1, .0125)])
        prof_h = curve([(0, .0105), (.15, .0100), (.5, .0074), (.8, .0074), (1, .0088)])
        k = len(path) - 1
        rounded_loft(mb, path, [(prof_w(i / k), prof_h(i / k)) for i in range(k + 1)], 'shell', 24, split='shell_dark')
        # accent band
        i = int(k * .80)
        seg = path[i:i + 2]
        rounded_loft(mb, seg, [(prof_w(i / k) + .0006, prof_h(i / k) + .0006)] * 2, 'accent', 24)
        # pod under the motor
        P = Matrix.Translation(end)
        mb.lathe([(0, -.0165), (.0060, -.0160), (.0105, -.0135), (.0145, -.0070), (.0162, .0), (.0168, .0065), (.0166, .0095), (.0155, .0108), (0, .0108)],
                 36, 'shell', P, mats=['shell_dark'] * 3 + ['shell'] * 5)
        motor(mb, H)
        # landing leg: a slim swept blade with a rubber foot
        lp = ease([tuple(end + Vector((0, 0, -.006))), tuple(end + Vector((.002, -f * .002, -.027))),
                   tuple(end + Vector((.007, -f * .004, -.052))), tuple(end + Vector((.011, -f * .005, -.086 if f > 0 else -.098)))], 5)
        kk = len(lp) - 1
        rounded_loft(mb, lp, [(lerp(.0095, .0050, (i / kk) ** .7), lerp(.0060, .0034, (i / kk) ** .7)) for i in range(kk + 1)],
                     'shell_dark', 18, up=Vector((1, 0, 0)))
        foot = Vector(lp[-1])
        rounded_loft(mb, [foot + Vector((-.0006, 0, .008)), foot + Vector((0, 0, .001)), foot + Vector((0, 0, -.004)), foot + Vector((0, 0, -.006))],
                     [(.0060, .0044), (.0066, .0050), (.0064, .0048), (.0040, .0030)], 'rubber', 16, up=Vector((1, 0, 0)))
        # navigation light on the outside of the pod
        o = Vector((.75, f * .66, 0)).normalized()
        c = end + o * .0150
        rounded_loft(led, [c + Vector((0, 0, -.0045)), c + Vector((0, 0, -.003)), c + Vector((0, 0, .003)), c + Vector((0, 0, .0045))],
                     [(.0030, .0028), (.0050, .0040), (.0050, .0040), (.0030, .0028)], 'led', 14, up=o)
    mb.mirror(m)
    led.mirror(ml)

    # ---- gimbal: damper plate, yaw, roll and pitch axes
    G = Vector((0, .098, -.018))
    mb.box(G + Vector((0, -.006, .004)), (.050, .046, .0028), 'shell_dark', .0012, 2)
    mb.box(G + Vector((0, -.006, -.0045)), (.046, .042, .0022), 'alu', .001, 2)
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = G + Vector((sx * .0185, -.006 + sy * .0165, -.0002))
            mb.lathe([(.0022, -.004), (.0040, -.0022), (.0044, 0), (.0040, .0022), (.0022, .004)], 14, 'rubber', Matrix.Translation(c))
    mb.lathe([(0, -.0195), (.0095, -.0195), (.0110, -.0182), (.0110, -.0095), (.0116, -.0090), (.0116, -.0056), (0, -.0056)], 30, 'shell_dark',
             Matrix.Translation(G), mats=['alu', 'alu', 'shell_dark', 'alu', 'shell_dark', 'shell_dark'])
    cam = G + Vector((0, .010, -.0375))              # pitch axis / camera centre
    # yaw arm sweeps back and down to the roll motor
    rounded_loft(mb, ease([tuple(G + Vector((0, -.002, -.0165))), tuple(G + Vector((0, -.020, -.0185))),
                           tuple(G + Vector((0, -.0295, -.0265))), tuple(cam + Vector((0, -.040, 0)))], 5),
                 [(.0080, .0030)] * 16, 'shell', 18, up=Vector((0, 1, .3)))
    M = Matrix.Translation(cam + Vector((0, -.044, 0))) @ Matrix.Rotation(-pi / 2, 4, 'X')
    mb.lathe([(0, 0), (.0100, 0), (.0115, .0014), (.0115, .0095), (.0108, .0105), (0, .0105)], 30, 'shell_dark', M,
             mats=['alu', 'alu', 'shell_dark', 'alu', 'alu'])
    # roll arm: L-shaped to the pitch motor on the right
    rounded_loft(mb, ease([tuple(cam + Vector((0, -.0325, 0))), tuple(cam + Vector((.018, -.0315, 0))),
                           tuple(cam + Vector((.0300, -.0230, 0))), tuple(cam + Vector((.0318, -.004, 0))), tuple(cam + Vector((.0318, .004, 0)))], 5),
                 [(.0030, .0075)] * 21, 'shell', 18)
    M = Matrix.Translation(cam + Vector((.0235, 0, 0))) @ Matrix.Rotation(pi / 2, 4, 'Y')
    mb.lathe([(0, 0), (.0105, 0), (.0118, .0012), (.0118, .0105), (.0106, .0118), (0, .0118)], 30, 'shell_dark', M,
             mats=['alu', 'alu', 'shell_dark', 'alu', 'alu'])

    body = mb.build('drone_body', sharp=38, weld=1e-6)
    ledo = led.build('led', sharp=40, weld=1e-6)

    # ---- camera on its pitch axis (separate object, origin on the axis)
    cb = MB()
    rounded_loft(cb, [(0, y, 0) for y in (-.0230, -.0222, -.0195, -.012, .004, .0135, .0160, .0168)],
                 [(.0165, .0125), (.0190, .0150), (.0212, .0170), (.0225, .0182), (.0225, .0182), (.0214, .0172), (.0200, .0158), (.0180, .0140)],
                 'shell_dark', 32, e=4)
    R = Matrix.Rotation(-pi / 2, 4, 'X')
    cb.lathe([(.0158, .0150), (.0158, .0215), (.0150, .0225), (.0150, .0285), (.0143, .0295), (.0128, .0295), (.0118, .0262)], 40, 'shell_dark', R,
             mats=['alu', 'alu', 'shell_dark', 'accent', 'shell_dark', 'rubber'])
    cb.lathe([(.0118, .0262), (.0100, .0276), (.0066, .0287), (.0030, .0291), (0, .0292)], 40, 'lens', R)
    for z in (-.006, 0, .006):                      # cooling ribs at the back
        cb.box((0, -.0232, z), (.026, .0020, .0022), 'alu', .0006)
    co = cb.build('camera', sharp=38, weld=1e-6)
    co.location = cam
    co.rotation_euler = (radians(-18), 0, 0)
    for n, key, sx in (('prop_fr', 'fr', 1), ('prop_fl', 'fr', -1), ('prop_br', 'br', 1), ('prop_bl', 'br', -1)):
        o = blade_prop(n, n in ('prop_fr', 'prop_bl'))
        H = motors[key]
        o.location = (H.x * sx, H.y, H.z)
        o.rotation_euler = (0, 0, {'prop_fr': .5, 'prop_fl': -.35, 'prop_br': 1.1, 'prop_bl': 2.3}[n])
    return body


# ------------------------------------------------------------------- pipeline
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def export(name, out):
    path = os.path.join(out, name + '.glb')
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True, export_apply=True,
                              export_texcoords=False, export_normals=True, export_animations=False,
                              export_skins=False, export_morph=False, export_cameras=False, export_lights=False)
    return path


BUILD = {
    'drone': build_drone,
    'car_hatch': lambda: build_car('car_hatch', car_spec('hatch')),
    'car_estate': lambda: build_car('car_estate', car_spec('estate')),
    'car_sedan': lambda: build_car('car_sedan', car_spec('sedan')),
}


def stats():
    tris, lo, hi = 0, [1e9] * 3, [-1e9] * 3
    bpy.context.view_layer.update()
    for o in bpy.context.scene.objects:
        if o.type != 'MESH':
            continue
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
        for v in o.data.vertices:
            p = o.matrix_world @ v.co
            for i in range(3):
                lo[i], hi[i] = min(lo[i], p[i]), max(hi[i], p[i])
    return tris, lo, hi


def main():
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    out = HERE
    if '--out' in args:
        i = args.index('--out')
        out = args[i + 1]
        del args[i:i + 2]
    for n in (args or BUILD):
        reset()
        BUILD[n]()
        t, lo, hi = stats()
        p = export(n, out)
        print('MODEL %-11s tris %6d  size x %.2f y %.2f z %.2f  zmin %.3f  %.0f kB' % (
            n, t, hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2], lo[2], os.path.getsize(p) / 1024))


if __name__ == '__main__':
    main()
