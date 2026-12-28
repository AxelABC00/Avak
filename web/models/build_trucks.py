"""Procedural commercial vehicles: truck, semi, van, bus. Own design, no brands.

  Blender -b -P build_trucks.py -- [--out DIR] [truck semi van bus]

Uses the mesh builder, materials and exporter of build_models.py (not changed).
Authoring axes: X right, Y forward, Z up, metres; glTF gets +Y up, front = -Z.
Each body is a "shell": a rounded side profile swept over the width. Windows,
lamps and wheel arches are cut into the flat shell, then deform() bends it.
"""
import bpy, bmesh, math, sys, os
from math import sin, cos, pi, radians, sqrt
from mathutils import Vector, Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import build_models as B
from build_models import MB

NAMES = ['paint', 'glass', 'tyre', 'rim', 'light_front', 'light_rear', 'trim']
IX = {n: i for i, n in enumerate(NAMES)}


# ------------------------------------------------------------------ 2D helpers
def rpoly(pts, seg=3):
    """[(u, v[, radius[, seg]])] -> closed point list with filleted corners."""
    out, n = [], len(pts)
    for i, p in enumerate(pts):
        c = Vector(p[:2])
        r = p[2] if len(p) > 2 else 0
        k = p[3] if len(p) > 3 else seg
        a, b = Vector(pts[i - 1][:2]) - c, Vector(pts[(i + 1) % n][:2]) - c
        la, lb = a.length, b.length
        a, b = a / la, b / lb
        half = math.acos(max(-1, min(1, a.dot(b)))) / 2
        if r <= 0 or half > radians(89):
            out.append(c)
            continue
        t = min(r / math.tan(half), la * .49, lb * .49)
        r = t * math.tan(half)
        o = c + (a + b).normalized() * (r / sin(half))
        s, e = c + a * t - o, c + b * t - o
        ang = pi - 2 * half
        sg = 1 if s.x * e.y - s.y * e.x > 0 else -1
        for j in range(k + 1):
            w = sg * ang * j / k
            out.append(o + Vector((s.x * cos(w) - s.y * sin(w), s.x * sin(w) + s.y * cos(w))))
    return out


def rrect(u0, v0, u1, v1, r=0.05, seg=2):
    return rpoly([(u0, v0, r), (u1, v0, r), (u1, v1, r), (u0, v1, r)], seg)


def area(p):
    return sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p))) / 2


def sstep(a, b, x):
    t = max(0, min(1, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


# ----------------------------------------------------------------------- shell
class Shell:
    AX = {'x': (Vector((1, 0, 0)), 1, 2), 'y': (Vector((0, 1, 0)), 0, 2), 'z': (Vector((0, 0, 1)), 0, 1)}

    def __init__(self, profile, hw, r=0.08, cols=(0, .5, .8, 1), rseg=3, seg=3, zcut=()):
        # a corner tighter than the edge radius would fold over when the rim moves inwards
        P = rpoly([(p[0], p[1], max(p[2], r * 1.08), *p[3:]) if p[2] > 0 else p for p in profile], seg)
        if area(P) < 0:
            P.reverse()
        n = len(P)
        ins = []
        for i in range(n):
            d0, d1 = (P[i] - P[i - 1]).normalized(), (P[(i + 1) % n] - P[i]).normalized()
            a, b = Vector((d0.y, -d0.x)), Vector((d1.y, -d1.x))
            m = (a + b).normalized()
            ins.append(m / max(.6, m.dot(a)))
        half = [(c * (hw - r), 0) for c in cols] + \
               [(hw - r + r * sin(pi / 2 * k / rseg), r * (1 - cos(pi / 2 * k / rseg))) for k in range(1, rseg + 1)]
        xs = [(-x, d) for x, d in reversed(half) if x > 1e-6] + half
        self.bm = bm = bmesh.new()
        self.lay = bm.faces.layers.int.new('sel')
        rows = [[bm.verts.new((x, P[i].x - ins[i].x * d, P[i].y - ins[i].y * d)) for i in range(n)] for x, d in xs]
        for a, b in zip(rows, rows[1:]):
            for i in range(n):
                j = (i + 1) % n
                bm.faces.new((a[i], a[j], b[j], b[i]))
        bm.faces.new(rows[0])
        bm.faces.new(rows[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        self.hw, self.zcut, self.xcut = hw, zcut, [x for x, d in xs if d == 0]

    def _bisect(self, fs, co, no):
        geom = dict.fromkeys(fs)           # ordered, so that every rebuild gives the same file
        for f in fs:
            geom.update(dict.fromkeys(f.edges))
            geom.update(dict.fromkeys(f.verts))
        bmesh.ops.bisect_plane(self.bm, geom=list(geom), dist=1e-5, plane_co=co, plane_no=no)

    def clip(self, axis, poly, lim=0.5):
        """Cut a convex polygon into the faces that look along axis ('+x','-x','+y',...)."""
        sg = 1 if axis[0] == '+' else -1
        d, u, v = self.AX[axis[1]]
        poly = [Vector(p[:2]) for p in poly]
        if area(poly) < 0:
            poly.reverse()
        L = self.lay
        self.bm.normal_update()            # faces made by earlier cuts and insets have stale normals
        for f in self.bm.faces:
            f[L] = int(f.normal.dot(d) * sg > lim and f.calc_center_median().dot(d) * sg > 0)
        for a, b in zip(poly, poly[1:] + poly[:1]):
            t = b - a
            if t.length < 1e-6:
                continue
            no2 = Vector((t.y, -t.x)).normalized()
            co, no = Vector((0, 0, 0)), Vector((0, 0, 0))
            co[u], co[v], no[u], no[v] = a.x, a.y, no2.x, no2.y
            self._bisect([f for f in self.bm.faces if f[L]], co, no)
            for f in self.bm.faces:
                if f[L] and (f.calc_center_median() - co).dot(no) > 0:
                    f[L] = 0
        return [f for f in self.bm.faces if f[L]]

    def tidy(self, edges, verts):
        """Merge the flat slivers left by the cuts; keep the zcut bands and the bow columns."""
        self.bm.normal_update()
        for e in edges:
            a, b = e.verts[0].co, e.verts[1].co
            sd = any(abs(f.normal.x) > .3 for f in e.link_faces)
            fr = any(abs(f.normal.x) < .3 and abs(f.normal.y) > .15 for f in e.link_faces)
            e.seam = (sd and any(abs(a.z - z) < 1e-4 and abs(b.z - z) < 1e-4 for z in self.zcut)) or \
                     (fr and any(abs(abs(a.x) - x) < 1e-4 and abs(abs(b.x) - x) < 1e-4 for x in self.xcut if x > 0))
        bmesh.ops.dissolve_limit(self.bm, angle_limit=radians(.4), verts=verts, edges=edges, delimit={'MATERIAL', 'SEAM'})

    def panel(self, axis, poly, mat='glass', frame=0.03, depth=0.012, ring='trim', **k):
        fs = self.clip(axis, poly, **k)
        if not fs:
            print('EMPTY PANEL', axis, poly[0])
            return []
        if frame:                          # one clean region first: the inset moves only its border
            inner = dict.fromkeys(e for f in fs for e in f.edges if all(q[self.lay] for q in e.link_faces))
            self.tidy(list(inner), list(dict.fromkeys(v for e in inner for v in e.verts)))
            fs = [f for f in self.bm.faces if f[self.lay]]
            r = bmesh.ops.inset_region(self.bm, faces=fs, thickness=frame, depth=-depth,
                                       use_even_offset=True, use_boundary=True)
            for f in r['faces']:
                f.material_index = IX[ring]
        for f in fs:
            f.material_index = IX[mat]
        return fs

    def lamp(self, axis, poly, mat='light_front', k=.62, frame=.014, lim=.5):
        """Dark housing with a smaller lens inside, so the lamp does not read as a white sticker."""
        self.panel(axis, rpoly(poly), 'trim', frame=frame, depth=.008, lim=lim)
        q = rpoly(poly)
        c = sum((Vector(p) for p in q), Vector((0, 0))) / len(q)
        self.panel(axis, [c + Vector(((p[0] - c.x) * (k + .14), (p[1] - c.y) * k)) for p in q], mat, frame=.008, depth=-.004, lim=lim)

    def both(self, poly, mat='glass', **k):
        for s in ('+x', '-x'):
            self.panel(s, poly, mat, **k)

    def line(self, axis, u0, v0, u1, v1, w=0.014, mat='trim', **k):
        a, b = Vector((u0, v0)), Vector((u1, v1))
        n = (b - a).normalized()
        n = Vector((-n.y, n.x)) * w / 2
        for f in self.clip(axis, [a - n, b - n, b + n, a + n], **k):
            f.material_index = IX[mat]

    def lines(self, pts, w=0.014, axes=('+x', '-x'), **k):
        for ax in axes:
            for a, b in zip(pts, pts[1:]):
                self.line(ax, *a, *b, w=w, **k)

    def arch(self, y, z, R, seg=14):
        p = [(y + R, -1)] + [(y + R * cos(pi * k / seg), z + R * sin(pi * k / seg)) for k in range(seg + 1)] + [(y - R, -1)]
        for s in ('+x', '-x'):
            bmesh.ops.delete(self.bm, geom=self.clip(s, p, lim=.2), context='FACES')

    def open_bottom(self, z):
        fs = [f for f in self.bm.faces if f.normal.z < -.985 and f.calc_center_median().z < z]
        bmesh.ops.delete(self.bm, geom=fs, context='FACES')

    def into(self, mb, deform=None, backing=0.03):
        bm = self.bm
        for z in self.zcut:                # bands that let the flat faces follow deform()
            self._bisect([f for f in bm.faces if abs(f.normal.x) > .3], Vector((0, 0, z)), Vector((0, 0, 1)))
        self.tidy(bm.edges[:], bm.verts[:])
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])      # while still flat
        if deform:
            for v in bm.verts:
                v.co = deform(v.co.copy())
        bm.normal_update()
        bm.verts.index_update()
        bm.verts.ensure_lookup_table()
        o = len(mb.v)
        mb.v += [v.co.copy() for v in bm.verts]
        for f in bm.faces:
            mb.f.append(tuple(v.index + o for v in f.verts))
            mb.m.append(NAMES[f.material_index])
        if backing:                       # opaque dark layer behind the glass: hides the culled inside
            gl = [f for f in bm.faces if f.material_index == IX['glass']]
            ids = {}
            for f in gl:
                for v in f.verts:
                    if v.index not in ids:
                        nn = sum((q.normal for q in v.link_faces if q.material_index == IX['glass']), Vector()).normalized()
                        ids[v.index] = len(mb.v)
                        mb.v.append(v.co - nn * backing)
                mb.f.append(tuple(ids[v.index] for v in f.verts))
                mb.m.append('trim')
        bm.free()


# ----------------------------------------------------------------------- parts
def wheel(name, R, width, rim, style='steer', seg=20):
    """Axis along X, outer face +X. style: steer (raised hub), dual (two tyres, deep), van."""
    mb = MB()
    M = Matrix.Rotation(pi / 2, 4, 'Y')
    h = width / 2
    s = 0.03
    x0 = -h
    if style == 'dual':                    # inner tyre sits behind the outer one
        x0 = -h - width - 0.04
        mb.lathe([(R - s, x0), (R, x0 + s), (R, x0 + width - s), (R - s * 1.3, x0 + width)],
                 seg, 'tyre', M)
    mb.lathe([(R - s * 1.2, -h), (R, -h + s), (R, h - s), (R - s * 1.2, h - .004), (rim, h)], seg, 'tyre', M)
    d = {'dual': -.13, 'steer': .0, 'van': -.02}[style]
    lip = [(rim, h), (rim - .025, h - .006), (rim - .035, h - .05)]
    mb.lathe(lip, seg, 'rim', M)
    mb.lathe([(rim - .035, h - .05), (rim * .74, h - .075 + min(d, 0))], seg, 'trim', M)     # dark vent ring
    mb.lathe([(rim * .74, h - .07 + min(d, 0)), (rim * .56, h - .035 + d), (rim * .40, h - .035 + d),
              (rim * .34, h + .015 + d), (0, h + .022 + d)], seg, 'rim', M)
    mb.lathe([(0, x0 + .004), (R - s, x0 + .004)], seg // 2, 'trim', M)
    ob = mb.build(name, sharp=35)
    return ob.data, ob


def axle(specs, d, o):
    """specs: [(tag, x, y, z)] -> wheel_<tag>r / l nodes sharing one mesh."""
    out = []
    for t, x, y, z in specs:
        out += [('wheel_%sr' % t, x, y, z), ('wheel_%sl' % t, -x, y, z)]
    B.place_wheels(d, o, out)


def arch_liner(mb, x, y, z, R, depth, zlow, lip=0.0, seg=12, mat='trim', dfm=None):
    """Dark housing behind an arch cut at side x (mirrored), optional raised lip of width lip."""
    mk = mb.mark()
    a = [(y + R, zlow)] + [(y + R * cos(pi * k / seg), z + R * sin(pi * k / seg)) for k in range(seg + 1)] + [(y - R, zlow)]
    mb.grid([[(x, p, q) for p, q in a], [(x - depth, p, q) for p, q in a]], 'trim')
    f0 = mb.f[mk[1]]                       # must look at the wheel centre
    p = [mb.v[i] for i in f0]
    if (p[1] - p[0]).cross(p[2] - p[0]).dot(Vector((0, y, z)) - Vector((0, p[0].y, p[0].z))) < 0:
        mb.f[mk[1]:] = [tuple(reversed(f)) for f in mb.f[mk[1]:]]
    n = len(mb.v)
    mb.v += [Vector((x - depth, p, q)) for p, q in a]
    mb.f.append(tuple(range(n, len(mb.v))))
    mb.m.append('trim')
    if lip:
        o = [(y + (R + lip) * cos(pi * k / seg), z + (R + lip) * sin(pi * k / seg)) for k in range(seg + 1)]
        i = a[1:-1]
        o = [(o[0][0], zlow)] + o + [(o[-1][0], zlow)]
        i = [(i[0][0], zlow)] + i + [(i[-1][0], zlow)]
        e = .022
        mb.grid([[(x - .01, p, q) for p, q in o], [(x + e * .8, p, q) for p, q in o],
                 [(x + e, p * .75 + r * .25, q * .75 + s * .25) for (p, q), (r, s) in zip(o, i)],
                 [(x + e, p, q) for p, q in i], [(x - .02, p, q) for p, q in i]], mat, ref=(x - .4, y, z))
    if dfm:
        for i in range(mk[0], len(mb.v)):
            mb.v[i] = dfm(mb.v[i])
    mb.mirror(mk)


def mirror_arm(mb, x, y, z, h=0.5, w=0.2, arm=.16, d=.11):
    """Commercial mirror: housing in trim, glass faces back."""
    mk = mb.mark()
    c = x + arm + w / 2
    mb.box((c, y, z), (w, d, h), 'trim', bevel=.035)
    mb.box((c, y - d / 2 - .002, z), (w - .05, .008, h - .07), 'glass')
    for q in (z + h * .33, z - h * .33):
        mb.box((x + arm / 2 - .02, y + .01, q), (arm + .1, .035, .035), 'trim')
    mb.mirror(mk)


def visor(mb, hw, y, z, bow, HW, d=.20, drop=.07, mat='trim'):
    """Curved sun visor above the windscreen."""
    xs = [hw * t for t in (-1, -.8, -.5, 0, .5, .8, 1)]
    f = lambda x: y - bow * (abs(x) / HW) ** 3.2
    mb.grid([[(x, f(x) - .03, z) for x in xs], [(x, f(x) + d - .02, z - drop) for x in xs], [(x, f(x) + d, z - drop - .02) for x in xs],
             [(x, f(x) + d - .02, z - drop - .035) for x in xs], [(x, f(x) - .03, z - .04) for x in xs]], mat, ref=(0, y + d / 2 - .02, z - .05 - drop / 2))


def rail(mb, y0, y1, x, zs, h=.1, posts=()):
    mk = mb.mark()
    for z in zs:
        mb.box((x, (y0 + y1) / 2, z), (.03, y1 - y0, h), 'rim', bevel=.01)
    for y in posts:
        mb.box((x - .035, y, (zs[0] + zs[-1]) / 2 + .15), (.04, .06, zs[-1] - zs[0] + .5), 'trim')
    mb.mirror(mk)


def tail_lamps(mb, y, z, x, w=.38, h=.14):
    mk = mb.mark()
    mb.box((x, y, z), (w, .07, h), 'trim', bevel=.012)
    mb.box((x + w * .06, y - .036, z), (w * .8, .02, h * .68), 'light_rear', bevel=.008)
    mb.mirror(mk)


def cargo_doors(mb, y, z0, z1, hw):
    """Two rear leaves: centre gap, four lock bars, hinges."""
    mb.box((0, y, (z0 + z1) / 2), (.022, .012, z1 - z0), 'trim')
    mk = mb.mark()
    for x in (hw * .22, hw * .66):
        mb.cyl((x, y - .025, z0 - .02), (x, y - .025, z1 + .01), .016, 'rim', 6)
        mb.box((x, y - .02, z0 + .5), (.09, .05, .1), 'rim')
        mb.box((x + .12, y - .035, z0 + .45), (.26, .02, .035), 'rim')
    for k in range(4):
        mb.box((hw - .06, y - .012, z0 + (z1 - z0) * (k + .5) / 4), (.14, .03, .07), 'rim')
    mb.mirror(mk)


def finish(mb, name='body', sharp=38):
    ob = mb.build(name, sharp=sharp)
    bpy.data.materials['trim'].use_backface_culling = False      # thin mudguards and seals: seen from both sides
    m = ob.modifiers.new('wn', 'WEIGHTED_NORMAL')
    m.keep_sharp = True
    m.weight = 50
    m.mode = 'FACE_AREA'
    return ob


# ----------------------------------------------------------------------- truck
def build_truck():
    mb = MB()
    F, HW = 4.1, 1.15
    yf, yr, R = 2.82, -1.85, .44
    back = 2.02
    # cab
    S = Shell([(F - .06, .40, .06), (F, .62, .1), (F - .01, 1.12, .2), (F - .06, 1.40, .1), (F - .46, 2.42, .12), (F - .72, 2.60, .25),
               (back, 2.66, .12), (back, .58, .05)], HW, r=.10, cols=(0, .35, .65, .85, 1), zcut=(1.42, 1.9, 2.3))
    S.arch(yf, R + .03, R + .10)
    S.panel('+y', rpoly([(-1.10, 1.30, .06), (1.10, 1.30, .06), (1.10, 1.46, .02), (-1.10, 1.46, .02)]), 'trim', frame=0)
    S.panel('+y', rpoly([(-1.10, 1.45, .06), (1.10, 1.45, .06), (1.04, 2.38, .12), (-1.04, 2.38, .12)]), frame=.035)
    for z in (.98, 1.12):
        S.panel('+y', rrect(-.74, z, .74, z + .09, .03, 1), 'trim', frame=.012, depth=.02)
    S.panel('+y', rrect(-.60, .54, .60, .80, .04), 'trim', frame=.02, depth=.03)
    S.line('+y', -1.2, .885, 1.2, .885, w=.016)
    S.lines([(F - .72, .885), (F, .885)], w=.016)
    S.panel('+y', rrect(-1.2, .2, 1.2, .50, .001), 'trim', frame=0, lim=.3)
    for s in (-1, 1):
        S.lamp('+y', [(s * .68, .60, .04), (s * 1.11, .60, .05), (s * 1.12, .85, .05), (s * .72, .81, .04)])
    S.both(rpoly([(back + .60, 1.46, .05), (F - .24, 1.38, .06), (F - .24, 1.55, .05), (F - .54, 2.36, .1), (back + .60, 2.36, .08)]), frame=.03)
    S.lines([(back + .5, 1.06), (back + .5, 2.45)])
    S.lines([(back + .5, 2.45), (F - .62, 2.45)])
    S.lines([(F - .16, 1.05), (F - .16, 1.5)])
    S.open_bottom(.8)

    def dfm(p):
        w = sstep(back + .7, F - .2, p.y) if p.z > 1.3 else sstep(yf + R + .14, F - .05, p.y)
        p.y -= .20 * (abs(p.x) / HW) ** 3.2 * w
        p.x *= 1 - .075 * max(0, p.z - 1.42) / 1.2
        return p
    S.into(mb, dfm)
    arch_liner(mb, HW - .01, yf, R + .03, R + .10, .42, .45, lip=.05, dfm=dfm)
    for s in (-1, 1):
        mb.box((s * (HW + .004), back + .64, 1.26), (.025, .19, .045), 'trim')
    # roof deflector
    D = Shell([(F - .90, 2.30, .02), (F - 1.02, 2.74, .1), (back + .30, 3.24, .3), (back + .02, 3.27, .05), (back + .02, 2.30, .02)], .98, r=.10, cols=(0, .5, .85, 1))
    D.into(mb, lambda p: Vector((p.x * (1 - .05 * max(0, p.z - 2.6)), p.y - .16 * (abs(p.x) / .98) ** 3 * sstep(back, F - 1, p.y), p.z)))
    mirror_arm(mb, 1.10, F - .28, 2.0, h=.46, w=.18, arm=.04)
    for s in (-1, 1):
        mb.box((s * .42, F - .068, 1.43), (.62, .02, .022), 'trim', M=Matrix.Rotation(-s * .09, 4, 'Z') @ Matrix.Rotation(s * .06, 4, 'Y'))
        mb.box((s * 1.0, back + .28, .50), (.24, .36, .05), 'trim', bevel=.012)
    # cargo body
    y0, y1, z0, z1, hw = -F + .05, back - .12, 1.02, 3.385, 1.235
    yc, ly, zc = (y0 + y1) / 2, y1 - y0, (z0 + z1) / 2
    mb.box((0, yc, zc), (2 * hw, ly, z1 - z0), 'paint', bevel=.03, seg=2)
    t, e = .075, .013
    for s in (-1, 1):
        x = s * (hw - t / 2 + e)
        for z in (z0 + t * .7, z1 - t / 2 + e):
            mb.box((x, yc, z), (t, ly + 2 * e, t * (1.4 if z < 2 else 1)), 'rim', bevel=.022)
        for y in (y0 + t / 2 - e, y1 - t / 2 + e):
            mb.box((x, y, zc), (t - .004, t - .004, z1 - z0), 'rim', bevel=.02)
    for y in (y0 + t / 2 - e, y1 - t / 2 + e):
        for z in (z0 + t / 2, z1 - t / 2 + e):
            mb.box((0, y, z), (2 * hw - .02, t - .006, t - .006), 'rim', bevel=.02)
    cargo_doors(mb, y0 - .006, z0 + .1, z1 - .08, hw - .07)
    for k in range(1, 5):                                                       # roof and side panel joints
        y = y0 + ly * k / 5
        mb.box((0, y, z1), (2 * hw - .12, .022, .006), 'paint')
        for s in (-1, 1):
            mb.box((s * hw, y, zc), (.008, .05, z1 - z0 - .16), 'paint')
    for k in range(3):
        mk = mb.mark()
        mb.box((hw + .008, y1 - .5 - k * 2.4, z0 + .06), (.012, .1, .04), 'light_front')
        mb.mirror(mk)
    # chassis
    for s in (-1, 1):
        mb.box((s * .42, -.6, .80), (.09, 6.6, .24), 'trim')
    for k in range(6):
        mb.box((0, y0 + .4 + k * 1.05, z0 - .05), (2.3, .08, .1), 'trim')
    mb.cyl((.55, .9, .62), (.55, 1.75, .62), .24, 'rim', 14, bevel=.03)
    mb.box((-.82, 1.3, .62), (.5, .8, .42), 'trim', bevel=.03)
    rail(mb, yr + .72, yf - .85, 1.17, (.50, .76), h=.11, posts=(yr + 1.0, yf - 1.2))
    mb.box((0, yr, R), (1.7, .14, .14), 'trim')
    mb.box((0, yf, R), (1.7, .12, .12), 'trim')
    mk = mb.mark()                                         # rear mudguards
    a = [(yr + (R + .10) * cos(q), R + (R + .10) * sin(q)) for q in [radians(20 + 140 * k / 8) for k in range(9)]]
    mb.grid([[(x, p, min(q, z0 - .02)) for p, q in a] for x in (1.17, .60)], 'trim', ref=(.9, yr, R))
    mb.box((.92, yr - .72, .52), (.56, .012, .42), 'trim')
    mb.mirror(mk)
    mb.box((0, y0 + .10, .50), (2.3, .10, .12), 'rim', bevel=.02)
    for s in (-1, 1):
        mb.box((s * .5, y0 + .14, .72), (.08, .10, .45), 'trim')
    tail_lamps(mb, y0 + .06, .80, .92)
    mb.box((0, y0 + .02, .80), (.5, .012, .12), 'light_front')
    finish(mb)
    d, o = wheel('wheel_steer', R, .25, .27)
    axle([('f', HW - .15, yf, R)], d, o)
    d, o = wheel('wheel_dual', R, .24, .27, 'dual')
    axle([('r', 1.10, yr, R)], d, o)


# ------------------------------------------------------------------------ semi
def build_semi():
    mb = MB()
    F, HW, R = 8.2, 1.245, .51
    yf, yd = F - 1.42, F - 1.42 - 3.75
    back = F - 2.28
    S = Shell([(F - .08, .32, .06), (F, .55, .12), (F, 1.30, .25), (F - .07, 1.78, .12), (F - .40, 2.86, .15), (F - .66, 3.16, .3, 4),
               (back + .1, 3.60, .15), (back, 3.55, .05), (back, .70, .05)], HW, r=.10, cols=(0, .5, .85, 1), seg=2, zcut=(1.8, 2.4))
    S.arch(yf, R + .03, R + .11)
    S.panel('+y', rpoly([(-1.19, 1.68, .06), (1.19, 1.68, .06), (1.19, 1.85, .02), (-1.19, 1.85, .02)]), 'trim', frame=0)
    S.panel('+y', rpoly([(-1.19, 1.84, .06), (1.19, 1.84, .06), (1.13, 2.80, .12), (-1.13, 2.80, .12)]), frame=.04)
    for k in range(3):
        z, w = 1.22 + k * .145, .78 + k * .05
        S.panel('+y', rpoly([(-w, z, .03), (w, z, .03), (w + .03, z + .10, .03), (-w - .03, z + .10, .03)], 1), 'trim', frame=.012, depth=.025)
    S.panel('+y', rpoly([(-.62, .60, .05), (.62, .60, .05), (.70, 1.06, .06), (-.70, 1.06, .06)]), 'trim', frame=.02, depth=.03)
    S.line('+y', -1.3, 1.135, 1.3, 1.135, w=.018)
    S.lines([(F - .76, 1.135), (F, 1.135)], w=.018)
    S.panel('+y', rrect(-1.3, .1, 1.3, .42, .001), 'trim', frame=0, lim=.3)
    for s in (-1, 1):
        S.lamp('+y', [(s * .74, .64, .04), (s * 1.20, .70, .05), (s * 1.215, 1.06, .05), (s * .84, .92, .04)])
        S.panel('+y', rrect(s * .80, .47, s * 1.06, .56, .03, 1), 'light_front', frame=.012)
    S.both(rpoly([(back + .98, 1.86, .05), (F - .24, 1.76, .06), (F - .24, 1.94, .05), (F - .52, 2.80, .1), (back + .98, 2.80, .08)]), frame=.03)
    S.lines([(back + .9, 1.18), (back + .9, 2.90)])
    S.lines([(back + .9, 2.90), (F - .6, 2.90)])
    S.lines([(F - .17, 1.2), (F - .17, 1.9)])
    S.lines([(back + .05, 1.18), (back + .82, 1.18)], w=.02)
    S.panel('+z', rrect(-.36, back + .75, .36, back + 1.25, .06), 'glass', frame=.03)
    S.open_bottom(.8)

    def dfm(p):
        w = sstep(back + .8, F - .2, p.y) if p.z > 1.6 else sstep(yf + R + .15, F - .05, p.y)
        p.y -= .24 * (abs(p.x) / HW) ** 3.2 * w
        p.x *= 1 - .055 * max(0, p.z - 1.8) / 1.5
        return p
    S.into(mb, dfm)
    arch_liner(mb, HW - .01, yf, R + .03, R + .11, .45, .50, lip=.05, dfm=dfm)
    for s in (-1, 1):
        mb.box((s * (HW + .004), back + 1.06, 1.60), (.025, .20, .045), 'trim')
    # roof deflector and side fairings
    D = Shell([(F - 1.00, 2.95, .02), (F - 1.10, 3.38, .1), (back + .45, 3.90, .3), (back - .02, 3.95, .05), (back - .02, 2.95, .02)], 1.12, r=.14, cols=(0, .5, .85, 1), rseg=3, seg=2)
    D.into(mb, lambda p: Vector((p.x * (1 - .06 * max(0, p.z - 3.0)), p.y - .22 * (abs(p.x) / 1.12) ** 3 * sstep(back, F - 1.1, p.y), p.z)))
    mk = mb.mark()
    mb.box((HW - .075, back - .12, 2.28), (.04, .36, 2.75), 'paint', bevel=.015, M=Matrix.Rotation(-.034, 4, 'Y'))
    mb.box((HW - .10, yf - 1.28, .62), (.16, .50, .50), 'trim', bevel=.03)                 # steps
    for z in (.50, .78):
        mb.box((HW - .06, yf - 1.28, z), (.14, .42, .035), 'rim')
    mb.box((HW - .10, (yf - 1.6 + yd + .75) / 2, .68), (.10, yf - 1.6 - yd - .75, .62), 'paint', bevel=.05)   # side skirt
    mb.mirror(mk)
    visor(mb, 1.10, F - .42, 2.97, .22, HW)
    mirror_arm(mb, 1.18, F - .26, 2.35, h=.62, w=.2, arm=.02)
    for s in (-1, 1):
        mb.box((s * .45, F - .088, 1.80), (.75, .02, .024), 'trim', M=Matrix.Rotation(-s * .09, 4, 'Z') @ Matrix.Rotation(s * .06, 4, 'Y'))
        mb.box((s * .42, (yf + yd) / 2 - .3, .86), (.10, 5.6, .26), 'trim')
        mb.cyl((s * .72, yd + .95, .62), (s * .72, back - .1, .62), .27, 'rim', 12)
    mb.box((0, back - .55, 1.04), (1.5, .8, .04), 'rim')                                      # catwalk
    mb.box((0, yd + .5, 1.06), (.9, .95, .08), 'trim', bevel=.02)                             # fifth wheel
    for k, x in enumerate((-.12, 0, .12)):                                                    # air lines
        mb.tube([(x, back - .02, 1.7), (x * 1.5, back - .22, 1.38), (x * 1.2, back - .46, 1.7)], .016, 'light_rear' if k == 1 else 'trim', 4)
    mk = mb.mark()
    a = [(yd + (R + .09) * cos(q), R + (R + .09) * sin(q)) for q in [radians(10 + 160 * k / 10) for k in range(11)]]
    mb.grid([[(x, p, q) for p, q in a] for x in (1.24, .60)], 'trim', ref=(.9, yd, R))
    mb.mirror(mk)
    mb.box((0, yd, R), (1.7, .16, .16), 'trim')
    mb.box((0, yd - .85, .85), (1.6, .06, .10), 'trim')
    # trailer
    y0, y1, z0, z1, hw = -F + .05, F - 2.8, 1.12, 3.965, 1.265
    yc, ly = (y0 + y1) / 2, y1 - y0
    mb.box((0, yc, (z0 + z1) / 2 + .02), (2 * hw - .14, ly - .02, z1 - z0 - .10), 'paint', bevel=.02)
    n = 36                                                 # curtains: soft folds, straps
    ys = [y0 + .12 + (ly - .24) * k / n for k in range(n + 1)]
    mk = mb.mark()
    zz = (z0 + .04, z0 + .22, (z0 + z1) / 2, z1 - .20, z1 - .10)
    amp = (.020, .028, .026, .012, 0)
    mb.grid([[(hw - .032 + a * sin(2 * pi * k / 4 + .7 * sin(k * 1.7)), y, z) for k, y in enumerate(ys)] for z, a in zip(zz, amp)], 'paint', ref=(0, yc, 2.5))
    for k in range(22):
        y = y0 + .45 + (ly - .9) * k / 21
        mb.add([(hw + .012, y + a, z) for a, z in ((-.022, z0 - .02), (.022, z0 - .02), (.022, z0 + .30), (-.022, z0 + .30))], [(0, 1, 2, 3)], 'trim', ref=(0, y, z0))
    mb.box((hw - .03, yc, z1 - .05), (.07, ly, .12), 'rim', bevel=.02)
    mb.box((hw - .03, yc, z0 - .02), (.06, ly, .13), 'rim', bevel=.012)
    for y in (y0 + .05, y1 - .05):
        mb.box((hw - .045, y, (z0 + z1) / 2), (.10, .12, z1 - z0 + .02), 'rim', bevel=.03)
    mb.mirror(mk)
    # roof tarpaulin with bows
    m = 12
    rows = []
    for k in range(m * 2 + 1):
        y = y0 + .06 + (ly - .12) * k / (m * 2)
        rows.append([(x * (hw - .06), y, z1 - .004 + (.034 if k % 2 == 0 else .002) * (1 - x * x)) for x in (-1, -.6, 0, .6, 1)])
    mb.grid(rows, 'paint', ref=(0, yc, 2))
    for y in (y0 + .04, y1 - .04):
        mb.box((0, y, z1 - .05), (2 * hw - .1, .10, .13), 'rim', bevel=.02)
        mb.box((0, y, z0), (2 * hw - .1, .10, .16), 'rim', bevel=.02)
    cargo_doors(mb, y0 - .012, z0 + .1, z1 - .13, hw - .1)
    for s in (-1, 1):
        mb.box((s * .5, yc - 1.0, .98), (.12, ly - 2.4, .22), 'trim')
    mb.box((0, yc, z0 - .05), (2 * hw - .12, ly - .1, .05), 'trim')
    ax = (-2.55, -3.86, -5.17)
    for y in ax:
        mb.box((0, y, R), (1.8, .14, .14), 'trim')
        mk = mb.mark()
        a = [(y + (R + .06) * cos(q), R + (R + .06) * sin(q)) for q in [radians(35 + 110 * k / 6) for k in range(7)]]
        mb.grid([[(x, p, min(q, 1.06)) for p, q in a] for x in (1.24, .82)], 'trim', ref=(1, y, R))
        mb.mirror(mk)
    rail(mb, ax[0] + .75, 1.0, 1.22, (.52, .80), h=.12, posts=(-1.4, -.4, .7))
    mk = mb.mark()
    mb.box((.85, 1.75, .66), (.12, .12, .84), 'trim')
    mb.box((.85, 1.75, .27), (.26, .24, .04), 'trim')
    mb.box((1.05, -6.35, .74), (.36, .85, .46), 'trim', bevel=.03)
    for k in range(5):
        mb.box((hw + .004, y0 + .8 + k * 2.95, z0 - .02), (.012, .1, .045), 'light_front')
    mb.mirror(mk)
    mb.box((0, y0 + .10, .50), (2.35, .10, .13), 'rim', bevel=.02)
    for s in (-1, 1):
        mb.box((s * .5, y0 + .16, .76), (.09, .12, .55), 'trim')
    tail_lamps(mb, y0 + .06, .84, .95, w=.44, h=.15)
    mb.box((0, y0 + .02, .84), (.52, .012, .12), 'light_front')
    finish(mb)
    d, o = wheel('wheel_steer', R, .32, .30, seg=16)
    axle([('f', HW - .19, yf, R)], d, o)
    d, o = wheel('wheel_dual', R, .28, .30, 'dual', seg=16)
    axle([('d', 1.09, yd, R)], d, o)
    d, o = wheel('wheel_trailer', R, .37, .30, 'steer', seg=14)
    axle([('t%d' % (i + 1), 1.05, y, R) for i, y in enumerate(ax)], d, o)


# ------------------------------------------------------------------------- van
def build_van():
    mb = MB()
    F, HW, R = 2.8, 1.0, .35
    yf, yr = F - .98, F - .98 - 3.45
    S = Shell([(F - .10, .27, .05), (F, .48, .1), (F - .03, .82, .15), (F - .16, 1.03, .16, 4), (F - .88, 1.24, .3), (F - 1.72, 2.20, .22, 4),
               (F - 2.45, 2.385, .8, 4), (-1.2, 2.40, 0), (-F + .06, 2.36, .13, 4), (-F, 1.2, .3), (-F + .02, .36, .05)],
              HW, r=.13, cols=(0, .35, .65, .85, 1), rseg=4, zcut=(1.18, 1.5, 1.8, 2.1))
    for y in (yf, yr):
        S.arch(y, R + .02, R + .075)
    S.panel('+y', rpoly([(-.95, 1.245, .05), (.95, 1.245, .05), (.95, 1.33, .02), (-.95, 1.33, .02)]), 'trim', frame=0)
    S.panel('+y', rpoly([(-.95, 1.32, .06), (.95, 1.32, .06), (.90, 2.15, .10), (-.90, 2.15, .10)]), frame=.035)
    for z in (.70, .80, .90):
        S.panel('+y', rrect(-.54, z, .54, z + .07, .025, 1), 'trim', frame=.01, depth=.02, lim=.3)
    S.panel('+y', rrect(-1.1, .1, 1.1, .40, .001), 'trim', frame=0, lim=.3)
    S.panel('+y', rrect(-.62, .43, .62, .58, .04), 'trim', frame=.015, depth=.02)
    S.lines([(F - .60, .62), (F, .62)])
    for s in (-1, 1):
        S.lamp('+y', [(s * .59, .70, .04), (s * .97, .72, .05), (s * .985, 1.03, .06), (s * .72, .93, .05)], lim=.3)
        S.panel('-y', rpoly([(s * .10, 1.32, .05), (s * .80, 1.32, .06), (s * .74, 2.02, .07), (s * .10, 2.02, .05)]), frame=.025)
        S.panel('-y', rrect(s * .87, .80, s * .985, 1.50, .03), 'light_rear', frame=.01, lim=.3)
    S.both(rpoly([(.38, 1.24, .06), (F - .98, 1.19, .05), (F - 1.02, 1.30, .06), (F - 1.70, 2.07, .1), (.38, 2.12, .08)]), frame=.028)
    S.lines([(.30, .46), (.30, 2.18)])
    S.lines([(.30, 2.18), (.95, 2.18)])
    S.line('+x', 1.20, 1.2, 1.20, 2.07, w=.035)
    S.line('-x', 1.20, 1.2, 1.20, 2.07, w=.035)
    S.lines([(-.95, .46), (-.95, 2.16)], axes=('+x',))
    S.lines([(-.95, 2.16), (.32, 2.16)], axes=('+x',))
    S.lines([(-2.6, 1.42), (-.95, 1.42)], w=.03, axes=('+x',))
    S.lines([(-F + .3, .72), (yr - R - .1, .72)], w=.05)
    S.lines([(yr + R + .1, .72), (yf - R - .1, .72)], w=.05)
    S.line('-y', 0, .5, 0, 2.2, w=.016)
    S.panel('-y', rrect(-.9, .34, .9, .55, .03), 'trim', frame=.0)
    S.open_bottom(.6)

    def dfm(p):
        lo, hi = sstep(yf + R + .10, F - .02, p.y), sstep(F - 2.1, F - .3, p.y)
        q = sstep(.85, 1.2, p.z)
        w = lo * (1 - q) + hi * q
        p.y -= .24 * (abs(p.x) / HW) ** 3 * w
        p.y += .05 * (abs(p.x) / HW) ** 4 * (1 - sstep(-F, -F + .5, p.y))
        t = max(0, p.z - 1.15)
        p.x *= 1 - .085 * t - .03 * t * t
        p.x *= 1 - .05 * sstep(F - 1.4, F, p.y)
        return p
    S.into(mb, dfm)
    for y in (yf, yr):
        arch_liner(mb, HW - .012, y, R + .02, R + .075, .34, .34, lip=.0, dfm=dfm)
    for x in (-.52, -.26, 0, .26, .52):                                       # pressed roof beads
        mb.box((x, -1.15, 2.388), (.09, 2.3, .034), 'paint', bevel=.016)
    mk = mb.mark()
    mb.box((HW + .11, F - 1.22, 1.42), (.20, .10, .30), 'trim', bevel=.03)
    mb.box((HW + .11, F - 1.275, 1.42), (.15, .008, .24), 'glass')
    mb.box((HW - .01, F - 1.2, 1.32), (.12, .07, .06), 'trim')
    mb.box((HW + .005, .52, 1.12), (.02, .17, .035), 'trim', bevel=.008)
    mb.mirror(mk)
    mb.box((HW + .005, .18, 1.12), (.02, .17, .035), 'trim', bevel=.008)
    mb.box((0, 0, .36), (1.7, 4.9, .06), 'trim')
    mb.box((0, -F + .02, .44), (1.5, .10, .07), 'trim', bevel=.02)
    mb.box((.0, -F - .004, .95), (.52, .012, .11), 'light_front')
    for s in (-1, 1):
        mb.box((s * .40, F - .96, 1.325), (.60, .022, .02), 'trim', M=Matrix.Rotation(-s * .12, 4, 'Z'))
    finish(mb)
    d, o = wheel('wheel_van', R, .23, .225, 'van', seg=22)
    axle([('f', HW - .145, yf, R), ('r', HW - .145, yr, R)], d, o)


# ------------------------------------------------------------------------- bus
def build_bus():
    mb = MB()
    F, HW, R = 6.1, 1.275, .48
    yf, yr = F - 2.75, F - 2.75 - 5.95
    S = Shell([(F - .06, .30, .06), (F, .55, .15), (F, 1.05, .3), (F - .20, 2.68, .3, 4), (F - .42, 2.90, .25, 4), (F - 1.2, 2.95, .3),
               (-F + .1, 2.95, .16, 4), (-F, 2.2, .3), (-F, .75, .2), (-F + .06, .34, .05)], HW, r=.12, cols=(0, .35, .65, .85, 1), rseg=4,
              zcut=(1.1, 1.9, 2.5))
    for y in (yf, yr):
        S.arch(y, R + .02, R + .08)
    S.panel('+y', rpoly([(-1.22, 1.00, .10), (1.22, 1.00, .10), (1.22, 2.46, .02), (-1.22, 2.46, .02)]), frame=.035)
    S.panel('+y', rrect(-1.22, 2.45, 1.22, 2.77, .06), 'glass', frame=.02)
    S.panel('+y', rrect(-1.4, .1, 1.4, .46, .001), 'trim', frame=0, lim=.3)
    for s in (-1, 1):
        S.lamp('+y', [(s * .70, .60, .05), (s * 1.20, .60, .06), (s * 1.21, .86, .06), (s * .82, .80, .05)])
        S.panel('-y', rrect(s * 1.04, .85, s * 1.19, 1.75, .04), 'light_rear', frame=.014)
    S.panel('-y', rrect(-.95, 1.62, .95, 2.60, .1), frame=.03)
    S.panel('-y', rrect(-.80, .60, .80, 1.35, .05), 'trim', frame=.02)
    z0, z1, zd = 1.12, 2.62, .42
    fr = dict(frame=.022, depth=.008)
    doors = [(F - 1.62, F - .42), (-1.05, .30), (-5.05, -3.80)]

    def band(ax, ya, yb, n):
        w = (yb - ya) / n
        for k in range(n):
            S.panel(ax, rrect(ya + k * w, z0, ya + (k + 1) * w, z1, .04), **fr)
    # left: driver window lower, then the long band
    S.panel('-x', rpoly([(F - 1.62, 1.02, .05), (F - .34, 1.02, .08), (F - .46, z1, .1), (F - 1.62, z1, .05)]), **fr)
    band('-x', -F + .30, F - 1.62, 7)
    # right: bands between the doors
    band('+x', .30, F - 1.62, 3)
    band('+x', -3.80, -1.05, 2)
    S.panel('+x', rrect(-F + .3, z0, -5.05, z1, .05), **fr)
    for a, b in doors:
        m = (a + b) / 2
        for u, v in ((a, m), (m, b)):
            S.panel('+x', rrect(u, zd, v, z1, .04), frame=.045, depth=.014)
    for u in (yf - 1.6, yf + 0.0, -.2, -4.2, 1.4):
        S.line('-x', u, .36 if abs(u - yf) > .7 else 1.0, u, z0)
    S.open_bottom(.6)

    def dfm(p):
        w = sstep(F - 1.1, F - .1, p.y)
        p.y -= .26 * (abs(p.x) / HW) ** 3.2 * w
        p.y += .08 * (abs(p.x) / HW) ** 4 * (1 - sstep(-F, -F + .4, p.y))
        p.x *= 1 - .025 * max(0, p.z - 1.1)
        return p
    S.into(mb, dfm)
    for y in (yf, yr):
        arch_liner(mb, HW - .012, y, R + .02, R + .08, .45, .36, lip=.035, dfm=dfm)
    # roof: battery / air units on a plinth, hatches
    top = 2.94
    for y, l, w in ((3.0, 2.3, 1.75), (.35, 2.4, 1.75), (-3.9, 2.9, 1.85)):
        mb.box((0, y, top + .125), (w, l, .27), 'paint', bevel=.07, seg=3)
    for y in (2.45, 3.55):                                                     # fans
        mb.cyl((0, y, 3.19), (0, y, 3.202), .30, 'trim', 16)
    for k in range(5):
        mb.box((0, -4.9 + k * .16, 3.196), (1.35, .07, .012), 'trim')
    for y in (-3.0, -3.55):
        mb.box((0, y, 3.196), (1.4, .02, .008), 'trim')
    mb.box((0, .35, 3.196), (1.5, .02, .008), 'trim')
    for y in (1.75, -1.5):
        mb.box((0, y, top + .03), (.72, .72, .07), 'trim', bevel=.025)
    # mirrors on front arms
    mk = mb.mark()
    mb.tube([(1.10, F - .32, 2.72), (1.24, F + .0, 2.70), (1.34, F + .02, 2.52)], .03, 'trim', 6)
    mb.box((1.34, F + .0, 2.30), (.20, .11, .42), 'trim', bevel=.035)
    mb.box((1.34, F - .058, 2.30), (.15, .008, .34), 'glass')
    mb.mirror(mk)
    for s in (-1, 1):
        mb.box((s * .5, F - .035, 1.06), (.85, .02, .024), 'trim', M=Matrix.Rotation(-s * .09, 4, 'Z') @ Matrix.Rotation(s * .08, 4, 'Y'))
    mb.box((0, 0, .36), (2.2, 11.4, .06), 'trim')
    mb.box((0, -F - .004, .48), (.52, .012, .11), 'light_front')
    finish(mb)
    d, o = wheel('wheel_steer', R, .29, .29)
    axle([('f', HW - .18, yf, R)], d, o)
    d, o = wheel('wheel_dual', R, .27, .29, 'dual')
    axle([('r', HW - .17, yr, R)], d, o)


BUILD = {'truck': build_truck, 'semi': build_semi, 'van': build_van, 'bus': build_bus}


def main():
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    out = B.HERE
    if '--out' in args:
        i = args.index('--out')
        out = args[i + 1]
        del args[i:i + 2]
    for n in args or BUILD:
        B.reset()
        BUILD[n]()
        p = B.export(n, out)
        t, lo, hi = B.stats()
        print('   ', {o.name: len(o.data.loop_triangles) for o in bpy.context.scene.objects if o.name.endswith(('body', 'fr', 'rr', 't1r', 'dr'))})
        print('%-6s %6d tris  %4d KB  W %.2f  L %.2f  H %.2f  z0 %.3f' % (
            n, t, os.path.getsize(p) // 1024, hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2], lo[2]))


if __name__ == '__main__':
    main()
