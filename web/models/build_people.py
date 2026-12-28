"""Procedural people: person.glb (mid-stride) and cyclist.glb (on a city bicycle).

  Blender -b -P build_people.py -- [--out DIR] [person cyclist]

Everything is generated here. Authoring axes: X right, Y forward, Z up, metres;
the glTF exporter turns that into +Y up, front = -Z. Each garment is a set of
overlapping lofts fused by voxel remesh, smoothed, creased, then decimated;
the normals are taken from the dense surface.
"""
import bpy, bmesh, math, os, sys
from math import sin, cos, pi, radians, sqrt
from mathutils import Vector, Matrix, noise
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
V = Vector

MATS = {  # base colour (linear), metallic, roughness
    'paint': ((1.0, 1.0, 1.0), 0.0, 0.80),
    'cloth': ((0.030, 0.034, 0.048), 0.0, 0.92),
    'skin':  ((0.52, 0.29, 0.20), 0.0, 0.55),
    'hair':  ((0.040, 0.024, 0.016), 0.0, 0.70),
    'shoe':  ((0.070, 0.052, 0.042), 0.0, 0.60),
    'metal': ((0.42, 0.43, 0.45), 0.85, 0.40),
    'tyre':  ((0.018, 0.018, 0.019), 0.0, 0.85),
}


def material(name):
    m = bpy.data.materials.get(name)
    if m:
        return m
    col, metal, rough = MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    m.use_backface_culling = True
    return m


# ------------------------------------------------------------------- geometry
class Part:
    """Vertices + faces of one material."""

    def __init__(self):
        self.v, self.f = [], []

    def add(self, v, f):
        o = len(self.v)
        self.v += [V(p) for p in v]
        self.f += [tuple(i + o for i in q) for q in f]

    def loft(self, rings, close=False, caps=True):
        """rings: equally long point loops; the ends are capped unless close."""
        n, k = len(rings[0]), len(rings)
        v = [p for r in rings for p in r]
        f = []
        for i in range(k if close else k - 1):
            a, b = i * n, ((i + 1) % k) * n
            f += [(a + j, a + (j + 1) % n, b + (j + 1) % n, b + j) for j in range(n)]
        if caps and not close:
            f += [tuple(reversed(range(n))), tuple(range((k - 1) * n, k * n))]
        self.add(v, f)

    def ell(self, secs, n=16):
        """secs: (centre, half-axis vector a, half-axis vector b)."""
        self.loft([[V(c) + V(a) * cos(2 * pi * j / n) + V(b) * sin(2 * pi * j / n)
                    for j in range(n)] for c, a, b in secs])

    def tube(self, pts, r, n=8, caps=True):
        """Round tube through pts; r is a number or one radius per point."""
        pts = [V(p) for p in pts]
        rs = r if isinstance(r, (list, tuple)) else [r] * len(pts)
        rings, u = [], None
        for i, p in enumerate(pts):
            t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            if u is None:
                u = t.cross(V((0, 0, 1)) if abs(t.z) < 0.9 else V((1, 0, 0)))
            u = (u - t * u.dot(t)).normalized()
            w = t.cross(u)
            rings.append([p + (u * cos(2 * pi * j / n) + w * sin(2 * pi * j / n)) * rs[i]
                          for j in range(n)])
        self.loft(rings, caps=caps)

    def ball(self, c, r, n=12, m=8, M=None):
        r = V((r, r, r)) if isinstance(r, (int, float)) else V(r)
        v, c = [], V(c)
        for i in range(1, m):
            a = pi * i / m
            for j in range(n):
                b = 2 * pi * j / n
                v.append(V((r.x * sin(a) * cos(b), r.y * sin(a) * sin(b), r.z * cos(a))))
        v += [V((0, 0, r.z)), V((0, 0, -r.z))]
        t, bt = len(v) - 2, len(v) - 1
        f = [(i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n)
             for i in range(m - 2) for j in range(n)]
        f += [(t, j, (j + 1) % n) for j in range(n)]
        f += [(bt, (m - 2) * n + (j + 1) % n, (m - 2) * n + j) for j in range(n)]
        self.add([c + (M @ p if M else p) for p in v], f)

    def ring(self, c, R, prof, n, ax=V((1, 0, 0))):
        """Revolve prof [(radial offset, axial offset)] around the wheel axis."""
        c = V(c)
        self.loft([[c + V((ao, (R + ro) * cos(2 * pi * i / n), (R + ro) * sin(2 * pi * i / n)))
                    for ro, ao in prof] for i in range(n)], close=True)

    def limb(self, pts, rs, n=14):
        """Tube plus balls at the joints, for fusing by remesh."""
        self.tube(pts, rs, n)
        for p, r in zip(pts, rs):
            self.ball(p, r)


def emit(part, name, mat, smooth=True, sharp=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(part.v, [], part.f)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    me.materials.append(material(mat))
    me.shade_smooth()
    if sharp:
        me.set_sharp_from_angle(angle=radians(sharp))
    return ob


def apply_mods(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    ob.data = me


def fuse(part, name, mat, tris, voxel=0.009, smooth=8, crease=0.0, seed=0.0):
    """Voxel union -> smooth -> cloth creases -> decimate, dense normals kept."""
    ob = emit(part, name, mat)
    m = ob.modifiers.new('r', 'REMESH')
    m.mode, m.voxel_size = 'VOXEL', voxel
    if smooth:
        s = ob.modifiers.new('s', 'SMOOTH')
        s.factor, s.iterations = 0.5, smooth
    apply_mods(ob)
    me = ob.data
    if crease:
        ns = [v.normal.copy() for v in me.vertices]
        off = V((seed, seed * 1.7, 0))
        for v, n in zip(me.vertices, ns):
            p = v.co + off
            q = V((p.x * 9, p.y * 9, p.z * 17))
            v.co += n * crease * (noise.noise(q) + 0.5 * noise.noise(q * 2.1))
        me.update()
    bvh_v = [v.co.copy() for v in me.vertices]
    bvh_n = [v.normal.copy() for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    bvh = BVHTree.FromPolygons(bvh_v, polys)
    me.calc_loop_triangles()
    d = ob.modifiers.new('d', 'DECIMATE')
    d.ratio = min(1.0, tris / len(me.loop_triangles))
    d.use_collapse_triangulate = True
    apply_mods(ob)
    me = ob.data
    me.shade_smooth()
    out = []
    for v in me.vertices:
        i = bvh.find_nearest(v.co)[2]
        n, w = V(), 0
        for k in polys[i]:
            n += bvh_n[k]
        out.append(n.normalized())
    me.normals_split_custom_set_from_vertices(out)
    if not me.materials:
        me.materials.append(material(mat))
    return ob


# ----------------------------------------------------------------------- body
def ik(a, c, l1, l2, pole):
    """Middle joint of a two-bone chain a-c bending toward pole."""
    a, c = V(a), V(c)
    d = c - a
    L = min(d.length, (l1 + l2) * 0.999)
    u = d.normalized()
    x = (l1 * l1 - l2 * l2 + L * L) / (2 * L)
    p = V(pole)
    p = (p - u * p.dot(u)).normalized()
    return a + u * x + p * sqrt(max(l1 * l1 - x * x, 0))


THIGH, SHANK, UPPER, FORE = 0.43, 0.42, 0.29, 0.255
SOLE = 0.085   # ankle joint above the ground
BALL = 0.125   # ankle to ball of the foot


def shoe(part, ankle, pitch, bend, yaw):
    """pitch > 0: toe down; bend: toes turned back up at the ball."""
    secs = [  # y, half width, sole z, top z
        (-.078, .020, .012, .050), (-.068, .032, .001, .090), (-.045, .037, .0, .108),
        (.000, .038, .0, .112), (.045, .039, .004, .094), (.085, .045, .003, .073),
        (.125, .049, .0, .060), (.160, .046, .002, .052), (.188, .034, .007, .043),
        (.200, .016, .014, .033)]
    R = Matrix.Rotation(yaw, 3, 'Z') @ Matrix.Rotation(-pitch, 3, 'X')
    T = Matrix.Rotation(bend, 3, 'X')
    prof = [(1, .35), (.84, .78), (.32, 1), (-.32, 1), (-.84, .78), (-1, .35), (-.90, 0), (.90, 0)]
    rings = []
    for y, w, lo, hi in secs:
        r = []
        for px, pz in prof:
            q = V((px * w, y, lo + (hi - lo) * pz))
            if y > BALL:
                piv = V((0, BALL, 0))
                q = piv + T @ (q - piv)
            r.append(V(ankle) + R @ (q - V((0, 0, SOLE))))
        rings.append(r)
    part.loft(rings)


def hand(part, wrist, d, n, side, curl):
    """d: along the hand, n: palm normal, side: thumb direction sign, curl: finger bend."""
    d, n = V(d).normalized(), V(n)
    n = (n - d * n.dot(d)).normalized()
    w = d.cross(n)
    p, a = V(wrist) - d * 0.03, 0.0
    secs = []
    for step, hw, ht, da in [(0, .027, .021, 0), (.035, .029, .020, 0), (.035, .040, .017, 0),
                             (.035, .043, .016, .12), (.028, .041, .013, .35), (.028, .037, .012, .35),
                             (.024, .031, .010, .25), (.012, .018, .006, .1)]:
        a += da * curl
        t = d * cos(a) + n * sin(a)
        m = n * cos(a) - d * sin(a)
        p = p + t * step
        secs.append((p, w * hw, m * ht))
    part.ell(secs, 8)
    b = V(wrist) + d * 0.02 + w * side * 0.026
    part.tube([b, b + d * .035 + w * side * .018 + n * .010, b + d * .062 + w * side * .016 + n * .024],
              [.013, .012, .007], 6)


def head(skin_part, hair_part, c, R, neck_base):
    secs = [(-.115, .028, .028, .058), (-.098, .046, .053, .038), (-.062, .061, .079, .015),
            (-.020, .069, .091, .005), (.020, .074, .096, .0), (.055, .072, .090, -.004),
            (.085, .057, .070, -.007), (.102, .034, .040, -.008), (.110, .010, .012, -.008)]
    skin_part.ell([(c + R @ V((0, y, z)), R @ V((rx, 0, 0)), R @ V((0, ry, 0)))
                   for z, rx, ry, y in secs], 18)
    skin_part.ball(c + R @ V((0, .096, -.022)), (.012, .016, .022), 8, 6, R)
    for s in (-1, 1):
        skin_part.ball(c + R @ V((s * .074, -.008, -.012)), (.010, .019, .031), 8, 6, R)
    skin_part.limb([neck_base, c + R @ V((0, -.014, -.055))], [.060, .054])
    if hair_part:
        hair_part.ball(c + R @ V((0, -.013, .027)), (.083, .109, .099), 18, 12, R)
        hair_part.ball(c + R @ V((0, -.052, -.030)), (.064, .052, .060), 14, 10, R)


def zipper(jacket, J):
    """Dark front closure laid on the decimated jacket."""
    me = jacket.data
    bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
    fr, rows = J['torso_frames'], []
    n = 14
    for i in range(n + 1):
        t = .25 + (len(fr) - 1.35) * i / n
        k = min(int(t), len(fr) - 2)
        a, b, u = fr[k], fr[k + 1], t - int(t)
        c, X, Y = a[0].lerp(b[0], u), a[1].lerp(b[1], u), a[2].lerp(b[2], u)
        row = []
        for x in (-.007, .007):
            hit = bvh.ray_cast(c + X * x + Y * .4, -Y)[0]
            if hit:
                row.append(hit + Y * .006)
        if len(row) == 2:
            rows.append(row + [row[1] - Y * .012, row[0] - Y * .012])
    z = Part()
    z.loft(rows)
    emit(z, 'zipper', 'cloth', sharp=40)


def human(J, seated=False, budget=(2000, 1500, 560, 380)):
    """J: joints in world space (dict). Builds clothes, head, hands, shoes."""
    # --- jacket
    jk = Part()
    jk.ell([(c, a * rx, b * ry) for c, a, b, rx, ry in J['torso_frames']], 24)
    for s in ('R', 'L'):
        sh, el, wr = J['sh' + s], J['el' + s], J['wr' + s]
        jk.limb([J['chest'].lerp(sh, 0.45), sh, sh.lerp(el, .5), el, el.lerp(wr, .45), el.lerp(wr, .93)],
                [.078, .061, .057, .051, .047, .041])
        jk.limb([J['neck'].lerp(sh, .18), J['neck'].lerp(sh, .62), sh], [.056, .056, .058])  # trapezius
    zipper(fuse(jk, 'jacket', 'paint', budget[0], smooth=10, crease=.0055, seed=1.3), J)
    # --- trousers
    tr = Part()
    hc, X, Y, Z = J['hip'], J['hx'], J['hy'], J['hz']
    tr.ell([(hc + Z * z + Y * dy, X * rx, Y * ry) for z, rx, ry, dy in
            [(-.075, .10, .085, -.005), (-.04, .155, .115, -.01), (.03, .165, .120, -.008),
             (.10, .150, .110, 0), (.14, .14, .10, 0)]], 20)
    for s in ('R', 'L'):
        h, k, a = J['hj' + s], J['kn' + s], J['an' + s]
        e = a + (k - a).normalized() * .015
        tr.limb([h, h.lerp(k, .35), h.lerp(k, .75), k, k.lerp(e, .3), k.lerp(e, .7), e],
                [.086, .081, .067, .061, .060, .054, .054])
    fuse(tr, 'trousers', 'cloth', budget[1], smooth=8, crease=.008, seed=4.1)
    # --- head, hands, shoes
    sk, hr = Part(), None if seated else Part()
    head(sk, hr, J['head'], J['headR'], J['neck'])
    fuse(sk, 'head', 'skin', budget[2], voxel=.005, smooth=5)
    if hr:
        fuse(hr, 'hair', 'hair', budget[3], voxel=.005, smooth=2, crease=.0015, seed=2.)
    hd, sho = Part(), Part()
    for s, sg in (('R', 1), ('L', -1)):
        hand(hd, J['wr' + s], *J['hand' + s])
        shoe(sho, J['an' + s], *J['foot' + s])
    emit(hd, 'hands', 'skin')
    emit(sho, 'shoes', 'shoe', sharp=62)


def rot_about(ang, axis):
    return Matrix.Rotation(ang, 3, axis)


def spine(J, hip, prof, bend, twist0, twist1):
    """prof: (height along spine, half width, half depth, forward shift).
    bend(h) -> forward lean in radians at height h."""
    top = prof[-1][0]
    frames, p, h = [], V(hip), 0.0

    def at(hh):
        n, q = 24, V(hip)
        for i in range(n):
            a = bend(hh * (i + .5) / n)
            q = q + V((0, sin(a), cos(a))) * hh / n
        a = bend(hh)
        tw = twist0 + (twist1 - twist0) * max(0, min(1, hh / top))
        X = rot_about(tw, 'Z') @ V((1, 0, 0))
        Z = V((0, sin(a), cos(a)))
        Y = Z.cross(X).normalized()
        return q, Z.cross(X).normalized().cross(Z).normalized(), Y, Z

    for hh, rx, ry, dy in prof:
        q, X, Y, Z = at(hh)
        frames.append((q + Y * dy, X, Y, rx, ry))
    J['torso_frames'] = frames
    J['hip'] = V(hip)
    _, J['hx'], J['hy'], J['hz'] = at(0.0)
    return at


def build_person():
    J = {}
    hip = V((0, 0, .885))
    at = spine(J, hip, [(-.095, .194, .152, .012), (-.02, .191, .146, .004), (.10, .172, .128, .002),
                        (.20, .166, .122, .004), (.33, .176, .127, .008), (.43, .172, .117, .002),
                        (.505, .135, .092, -.006), (.550, .078, .072, -.008), (.595, .066, .070, .000)],
               lambda h: radians(3 + 3 * max(0, h) / .6), radians(-6), radians(9))
    c, X, Y, Z = at(.462)
    J['chest'] = c - Z * .02
    # right leg forward, left arm forward
    for s, sg, ay, az in (('R', 1, .335, .100), ('L', -1, -.325, .150)):
        J['hj' + s] = hip + J['hx'] * sg * .088 - V((0, 0, .015))
        J['an' + s] = V((sg * .075, ay, az))
        J['kn' + s] = ik(J['hj' + s], J['an' + s], THIGH, SHANK, (sg * .08, 1, .1))
        J['sh' + s] = c + X * sg * .172
    J['footR'] = (radians(-13), 0, radians(-6))
    J['footL'] = (radians(38), radians(34), radians(6))
    for s, sg, up, fo in (('R', 1, -27, -8), ('L', -1, 20, 48)):
        d = lambda a, out: V((sg * out, sin(radians(a)), -cos(radians(a)))).normalized()
        J['el' + s] = J['sh' + s] + d(up, .17) * UPPER
        J['wr' + s] = J['el' + s] + d(fo, .02) * FORE
        J['hand' + s] = (d(fo + 4, -.02), (-sg, .15, 0), 1 if s == 'L' else -1, .75)
    n, _, _, _ = at(.56)
    J['neck'] = n
    q, _, _, _ = at(.725)
    J['head'] = q + V((0, .012, .010))
    J['headR'] = rot_about(radians(2), 'Z') @ rot_about(radians(-3), 'X')
    human(J)


# -------------------------------------------------------------------- bicycle
WR, WB = 0.34, 1.05


def build_cyclist():
    ry, fy = -WB / 2, WB / 2
    bb = V((0, ry + .455, .285))
    sa = radians(72)
    sdir = V((0, -cos(sa), sin(sa)))
    ha = radians(70)
    hdir = V((0, -cos(ha), sin(ha)))
    hbase = V((0, fy, WR)) - V((0, sin(ha), cos(ha))) * .052     # steering axis beside the axle
    crown, htop, stem = hbase + hdir * .395, hbase + hdir * .545, hbase + hdir * .715
    seat = bb + sdir * .70
    metal, black = Part(), Part()

    # wheels
    for y in (ry, fy):
        c = V((0, y, WR))
        black.ring(c, WR - .018, [(.018, 0), (.009, .0165), (-.010, .015), (-.010, -.015), (.009, -.0165)], 32)
        metal.ring(c, WR - .032, [(.006, .012), (-.013, 0), (.006, -.012)], 32)
        metal.tube([c - V((.05, 0, 0)), c + V((.05, 0, 0))], .016, 8)
        for i in range(28):
            a = 2 * pi * i / 28
            s = 1 if i % 2 else -1
            b = a + s * (1 if i % 4 < 2 else -1) * .5
            metal.tube([c + V((s * .028, .024 * cos(b), .024 * sin(b))),
                        c + V((0, (WR - .040) * cos(a), (WR - .040) * sin(a)))], .0014, 3, caps=False)
    # mudguards
    for y, a0, a1 in ((ry, 20, 200), (fy, 35, 190)):
        rows, n = [], 12
        for i in range(n + 1):
            a = radians(a0 + (a1 - a0) * i / n)
            rows.append([V((x, y + (WR + r) * cos(a), WR + (WR + r) * sin(a)))
                         for x, r in ((-.027, .010), (0, .022), (.027, .010), (0, .017))])
        black.loft(rows)

    # frame
    lug = bb + sdir * .50
    metal.tube([bb, seat - sdir * .06], .0155, 8)
    metal.tube([crown - hdir * .005, htop], .020, 8)
    metal.tube([bb, crown + hdir * .035], .0175, 8)
    metal.tube([lug - sdir * .03, htop - hdir * .03], .0150, 8)
    metal.tube([bb - V((.036, 0, 0)), bb + V((.036, 0, 0))], .022, 8)
    for s in (-1, 1):
        ax = V((s * .062, ry, WR))
        metal.tube([bb + V((s * .025, -.01, 0)), V((s * .040, ry + .28, .305)), ax], [.010, .010, .008], 6)
        metal.tube([lug + V((s * .012, 0, -.02)), V((s * .045, ry + .10, .60)), ax], [.008, .008, .007], 6)
        fx = V((s * .055, fy, WR))
        metal.tube([crown + V((s * .015, 0, 0)), crown + V((s * .050, .004, -.03)),
                    hbase + hdir * .16 + V((s * .055, 0, 0)), fx], [.013, .013, .011, .008], 6)
        # rear rack
        metal.tube([V((s * .055, ry + .22, .735)), V((s * .055, ry - .16, .735))], .005, 4)
        metal.tube([V((s * .055, ry - .06, .735)), ax], .004, 4)
    for y in (.20, .08, -.04, -.16):
        metal.tube([V((-.055, ry + y, .735)), V((.055, ry + y, .735))], .005, 4)
    # chain case, cranks, pedals
    rows = []
    for x in (.043, .056):
        r = []
        for i in range(16):
            a = 2 * pi * i / 16
            front = cos(a) > 0
            cc, rr = (bb, .086) if front else (V((0, ry, WR)), .046)
            r.append(V((x, cc.y + rr * cos(a), cc.z + rr * sin(a))))
        rows.append(r)
    black.loft(rows)
    ca = radians(-22)
    ped = {}
    for s, sg in (('R', 1), ('L', -1)):
        e = bb + V((0, cos(ca), sin(ca))) * .17 * sg
        metal.tube([bb + V((sg * .068, 0, 0)), e + V((sg * .076, 0, 0))], [.013, .010], 6)
        p = e + V((sg * .128, 0, 0))
        black.loft([[p + V((x, y * .045, z * .011)) for y, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                    for x in (-.045, .045)])
        ped[s] = p
    # saddle
    sad = []
    for y, w, z, h in ((-.125, .045, .008, .020), (-.105, .085, .010, .030), (-.05, .080, .006, .032),
                       (.01, .045, .002, .028), (.08, .023, .0, .024), (.135, .016, -.006, .018)):
        sad.append((seat + V((0, y, z - .012)), V((w, 0, 0)), V((0, 0, h))))
    black.ell(sad, 10)
    # stem, bar, grips
    clamp = stem + V((0, .055, .02))
    metal.tube([htop, stem], .0125, 8)
    metal.tube([stem - hdir * .012, clamp], .014, 6)
    grip = {}
    for s in (-1, 1):
        g0, g1 = clamp + V((s * .205, -.030, .055)), clamp + V((s * .325, -.085, .050))
        metal.tube([clamp, clamp + V((s * .06, .004, .004)), clamp + V((s * .13, .0, .045)), g0, g1],
                   .0115, 6)
        black.tube([g0, g1], .0165, 8)
        grip[s] = (g0, g1)
        metal.tube([g0 + V((-s * .01, .02, -.005)), g0.lerp(g1, .75) + V((0, .050, -.018))], .0045, 4)
    # lamps
    metal.ell([(crown + V((0, .045 + y, .06)), V((r, 0, 0)), V((0, 0, r))) for y, r in
               ((-.04, .008), (0, .018), (.03, .032), (.05, .034))], 8)
    emit(metal, 'bike_metal', 'metal', sharp=50)
    emit(black, 'bike_black', 'tyre', sharp=50)

    # ---- rider
    J = {}
    hip = seat + V((0, .005, .098))
    at = spine(J, hip, [(-.055, .165, .125, -.010), (.02, .180, .132, -.004), (.11, .167, .130, 0),
                        (.21, .163, .124, .0), (.33, .177, .128, .002), (.43, .172, .117, .0),
                        (.505, .135, .092, -.006), (.550, .078, .072, -.006), (.590, .066, .070, .002)],
               lambda h: radians(8 + 19 * max(0, min(1, h / .5))), 0, 0)
    c, X, Y, Z = at(.462)
    J['chest'] = c - Z * .02
    for s, sg in (('R', 1), ('L', -1)):
        pit = radians(6 if s == 'R' else 14)
        ball = ped[s] + V((-sg * .008, 0, .012))
        J['an' + s] = ball + rot_about(-pit, 'X') @ V((0, -BALL, SOLE))
        J['foot' + s] = (pit, 0, radians(-3 * sg))
        J['hj' + s] = hip + V((sg * .088, .01, -.005))
        J['kn' + s] = ik(J['hj' + s], J['an' + s], THIGH, SHANK, (sg * .10, 1, .4))
        J['sh' + s] = c + X * sg * .172 + V((0, .015, 0))
        g0, g1 = grip[sg]
        g = g0.lerp(g1, .52)
        across = V((g1 - g0)).cross(V((0, 0, 1))) * sg
        across = (-across if across.y < 0 else across).normalized()
        J['wr' + s] = g - across * .070 + V((0, 0, .034))
        J['el' + s] = ik(J['sh' + s], J['wr' + s], UPPER, FORE, (sg * .65, -.35, -.8))
        J['hand' + s] = (across + V((0, 0, -.10)), (0, 0, -1), -1 if s == 'R' else 1, 1.9)
    J['neck'], _, _, _ = at(.56)
    J['headR'] = rot_about(radians(-6), 'X')
    J['head'] = at(.60)[0] + V((0, .040, .120))
    human(J, seated=True, budget=(1170, 850, 310, 0))
    helmet(J['head'], J['headR'])


def helmet(c, R):
    shell, dark = Part(), Part()
    O, nu, nv = V((0, -.012, .034)), 14, 8
    r = V((.096, .137, .106))
    vent = {2, 4, 6, 7, 9, 11}

    def P(i, j, k):
        u, v = -pi / 2 + pi * i / nu, pi * j / nv
        p = V((r.x * sin(u), r.y * cos(u) * cos(v), r.z * cos(u) * sin(v))) * k
        p.z -= .030 * max(0, -cos(v)) ** 2 * cos(u)      # lower at the nape
        return c + R @ (O + p)
    for i in range(nu):
        for j in range(nv):
            a = i in vent and 1 <= j <= 5
            q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            (dark if a else shell).add([P(x, y, .975 if a else 1) for x, y in q], [(0, 1, 2, 3)])
    # underside: rim folded inward
    rim = [P(i, 0, 1) for i in range(nu + 1)] + [P(i, nv, 1) for i in range(nu - 1, 0, -1)]
    mid = c + R @ (O + V((0, 0, .02)))
    n = len(rim)
    dark.add(rim + [mid], [(k, (k + 1) % n, n) for k in range(n)])
    for s in (-1, 1):
        chin = c + R @ V((s * .012, .045, -.122))
        for y in (.045, -.045):
            dark.tube([c + R @ V((s * .080, y, .035)), c + R @ V((s * .073, .012, -.055)), chin], .0035, 3)
    for p, nm, mt in ((shell, 'helmet', 'paint'), (dark, 'helmet_dark', 'tyre')):
        me = bpy.data.meshes.new(nm)
        me.from_pydata(p.v, [], p.f)
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-5)
        ctr = c + R @ (O + V((0, 0, .015)))
        bm.normal_update()
        for f in bm.faces:            # outward from the head centre
            d = f.calc_center_median() - ctr
            if f.normal.dot(d) < 0:
                f.normal_flip()
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(material(mt))
        me.shade_smooth()
        me.set_sharp_from_angle(angle=radians(50))
        bpy.context.collection.objects.link(bpy.data.objects.new(nm, me))


# --------------------------------------------------------------------- output
def ground():
    """Put the lowest point on z = 0."""
    lo = min(v.co.z for o in bpy.context.scene.objects for v in o.data.vertices)
    for o in bpy.context.scene.objects:
        for v in o.data.vertices:
            v.co.z -= lo


def join_by_material():
    by = {}
    for o in list(bpy.context.scene.objects):
        by.setdefault(o.data.materials[0].name, []).append(o)
    for name, obs in by.items():
        bpy.ops.object.select_all(action='DESELECT')
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        if len(obs) > 1:
            bpy.ops.object.join()
        obs[0].name = obs[0].data.name = name


def export(name, out):
    path = os.path.join(out, name + '.glb')
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True, export_apply=True,
                              export_texcoords=False, export_normals=True, export_animations=False,
                              export_skins=False, export_morph=False, export_cameras=False, export_lights=False)
    return path


def stats():
    tris, by = 0, {}
    pts = []
    for o in bpy.context.scene.objects:
        o.data.calc_loop_triangles()
        by[o.name] = len(o.data.loop_triangles)
        tris += by[o.name]
        pts += [o.matrix_world @ v.co for v in o.data.vertices]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return tris, by, lo, hi


BUILD = {'person': build_person, 'cyclist': build_cyclist}


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    out = HERE
    if '--out' in argv:
        i = argv.index('--out')
        out = argv[i + 1]
        del argv[i:i + 2]
    for n in argv or BUILD:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        BUILD[n]()
        ground()
        join_by_material()
        t, by, lo, hi = stats()
        p = export(n, out)
        print('MODEL %-8s tris %d %s' % (n, t, by))
        print('      x %.3f..%.3f  y %.3f..%.3f  z %.3f..%.3f  %.0f kB' % (
            lo[0], hi[0], lo[1], hi[1], lo[2], hi[2], os.path.getsize(p) / 1024))


if __name__ == '__main__':
    main()
