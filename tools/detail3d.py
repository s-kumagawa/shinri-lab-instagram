"""細部まで作り込んだ模型（spec['detail']=True のとき scene3d から使う）。2026-12-25 オーナー：
「影やシェーディングより、細部・ディテールを細かく。リアルとまではいかないが、それに近づけて」。

人物はメタボール（くっつき合う球やカプセル）で作る＝関節がなめらかにつながる。服・はだ・髪・くつは別の family にして色を分ける。
顔は、目・まゆ・鼻・耳だけ（表情は姿勢で見せる）。"""
import math, random

SKIN = (0.88, 0.66, 0.52); HAIR = (0.12, 0.09, 0.08); EYE = (0.06, 0.05, 0.05)
VIS = 0.67   # メタボールの見える半径 ÷ 設定の半径（しきい値 0.6・かたさ 2 のとき）

_n = [0]


def _V(t):
    from mathutils import Vector
    return Vector(t)


class Meta:
    """1つの family（同じ色でなめらかにつながる部分）"""
    def __init__(self, b, name, col, res=0.012, rough=0.75):
        bpy = b.bpy; _n[0] += 1
        self.mb = bpy.data.metaballs.new(f'{name}{_n[0]}'); self.mb.resolution = res; self.mb.render_resolution = res
        o = bpy.data.objects.new(f'{name}{_n[0]}', self.mb); bpy.context.collection.objects.link(o)
        b._fin(o, col, rough=rough); self.o = o
        if b.parent is not None:  # 親の変換を打ち消す（_fin と同じ）
            o.matrix_parent_inverse = b.parent.matrix_world.inverted()

    def mesh(self, b):
        """メタボールを普通の形（メッシュ）に変える＝コマごとに作り直さない・速い"""
        bpy = b.bpy; dg = bpy.context.evaluated_depsgraph_get(); ev = self.o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev); o = bpy.data.objects.new(self.o.name + 'm', me)
        bpy.context.collection.objects.link(o); o.parent = self.o.parent; o.matrix_parent_inverse = self.o.matrix_parent_inverse.copy()
        o.matrix_world = self.o.matrix_world.copy()
        for p in me.polygons: p.use_smooth = True
        bpy.data.objects.remove(self.o); self.o = o

    def ball(self, p, r, st=2.0):
        e = self.mb.elements.new(); e.type = 'BALL'; e.co = p; e.radius = r / VIS; e.stiffness = st; return e

    def ell(self, p, r, sx, sy, sz, st=2.0, rot=None):
        e = self.mb.elements.new(); e.type = 'ELLIPSOID'; e.co = p; e.radius = r / VIS; e.stiffness = st
        e.size_x, e.size_y, e.size_z = sx, sy, sz
        if rot is not None: e.rotation = rot
        return e

    def cap(self, a, c, r, st=2.0):
        """a から c へのカプセル（太さ r）"""
        A, C = _V(a), _V(c); d = C - A; L = d.length or 1e-4
        e = self.mb.elements.new(); e.type = 'CAPSULE'; e.co = (A + C) / 2; e.radius = r / VIS; e.stiffness = st
        e.size_x = L / 2; e.rotation = _V((1, 0, 0)).rotation_difference(d); return e


def human(b, loc, rz=0.0, pose='stand', top=(0.35, 0.75, 0.66), bottom=(0.22, 0.27, 0.4), s=1.0, hair=HAIR, skin=SKIN, shoe=(0.92, 0.92, 0.9)):
    """身長およそ1.65m（s=1）。前が +y。pose: stand / walk / cheer / show / point / sit / stretch。戻り値は show の手のひらの位置"""
    x0, y0, z0 = loc; c, sn = math.cos(rz), math.sin(rz)
    def P(x, y, z):
        x, y, z = x * s, y * s, z * s
        return (x0 + x * c - y * sn, y0 + x * sn + y * c, z0 + z)
    sit = pose == 'sit'; H = 0.5 if sit else 0.92
    from mathutils import Quaternion
    q = Quaternion((0, 0, 1), rz)
    R = lambda r: r * s
    sh = Meta(b, 'shirt', top, res=0.015); pa = Meta(b, 'pants', bottom, res=0.015); sk = Meta(b, 'skin', skin, res=0.007); hr = Meta(b, 'hair', hair, res=0.012)
    so = Meta(b, 'shoe', shoe, res=0.012)
    # 胴：胸・おなか・肩（シャツ）
    sh.ell(P(0, 0, H + 0.32), R(0.112), 1.4, 0.88, 1.25, rot=q)
    sh.ell(P(0, -0.012, H + 0.13), R(0.11), 1.2, 0.75, 1.1, rot=q)
    sh.cap(P(-0.14, 0, H + 0.435), P(0.14, 0, H + 0.435), R(0.05))
    # 腰（ズボン）
    pa.ell(P(0, 0, H - 0.01), R(0.115), 1.25, 0.9, 0.85, rot=q)
    # 首・頭・顔
    sk.cap(P(0, 0.0, H + 0.47), P(0, 0.01, H + 0.55), R(0.042))
    hc = (0, 0.012, H + 0.635)
    sk.ell(P(*hc), R(0.1), 0.92, 1.05, 1.18, rot=q)                       # 頭（たまご形）
    sk.ell(P(0, 0.03, H + 0.58), R(0.058), 1.2, 1.0, 0.85, rot=q)       # あご
    sk.ell(P(0, 0.1, H + 0.617), R(0.0105), 0.85, 0.9, 1.35, st=3, rot=q)  # 鼻
    for sd in (-1, 1):
        sk.ell(P(sd * 0.09, 0.0, H + 0.628), R(0.02), 0.55, 1.0, 1.4, st=3, rot=q)   # 耳
        b.ball(P(sd * 0.034, 0.088, H + 0.642), 0.0095 * s, EYE, scale=(1, 0.6, 1.2), subdiv=2)            # 目
        b.box(P(sd * 0.036, 0.093, H + 0.668), (0.016 * s, 0.004 * s, 0.0035 * s), hair, rot=(0, sd * -0.12, rz))  # まゆ
    b.box(P(0, 0.093, H + 0.588), (0.014 * s, 0.004 * s, 0.0025 * s), (0.62, 0.32, 0.3), rot=(0, 0, rz))  # 口
    # 髪：頭の上と後ろ、前髪、もみあげ
    hr.ell(P(0, -0.012, H + 0.675), R(0.104), 0.98, 1.06, 0.92, rot=q)
    hr.ell(P(0, -0.04, H + 0.63), R(0.095), 0.95, 0.9, 1.05, rot=q)
    for dx in (-0.045, 0.0, 0.045):
        hr.ell(P(dx, 0.065, H + 0.71), R(0.035), 1.3, 0.8, 0.7, rot=q)
    for sd in (-1, 1): hr.ell(P(sd * 0.083, 0.02, H + 0.65), R(0.022), 0.7, 1.0, 1.6, rot=q)
    # 脚
    for sd in (-1, 1):
        hip = (sd * 0.085, 0, H - 0.02)
        if sit: knee, ank = (sd * 0.1, 0.43, H + 0.02), (sd * 0.1, 0.46, 0.09)
        elif pose == 'walk': knee, ank = (sd * 0.09, 0.13 * sd, 0.49), (sd * 0.09, 0.2 * sd - 0.03, 0.09)
        else: knee, ank = (sd * 0.09, 0.015, 0.49), (sd * 0.095, 0, 0.09)
        pa.cap(P(*hip), P(*knee), R(0.07)); pa.cap(P(*knee), P(*ank), R(0.052))
        pa.ball(P(*knee), R(0.058))
        sk.cap(P(ank[0], ank[1], ank[2] + 0.02), P(ank[0], ank[1], ank[2] - 0.02), R(0.035))   # 足首
        fx, fy = ank[0], ank[1]
        so.ell(P(fx, fy + 0.05, 0.045), R(0.045), 1.0, 2.4, 0.95, rot=q)                    # くつ
        b.box(P(fx, fy + 0.05, 0.012), (0.048 * s, 0.13 * s, 0.012 * s), (0.25, 0.24, 0.26), rot=(0, 0, rz), bevel=0.01 * s)  # くつ底
    # 腕：肩→ひじ→手首（左 sd=-1 の値。右は x を反転）
    sh_z = H + 0.44
    A = {'stand': ((-0.2, 0.01, H + 0.17), (-0.215, 0.035, H - 0.07)), 'walk': ((-0.2, -0.1, H + 0.18), (-0.2, -0.16, H - 0.06)),
         'cheer': ((-0.29, 0.0, H + 0.7), (-0.34, 0.03, H + 0.95)), 'show': ((-0.2, 0.01, H + 0.17), (-0.215, 0.035, H - 0.07)),
         'point': ((-0.2, 0.01, H + 0.17), (-0.215, 0.035, H - 0.07)), 'sit': ((-0.21, 0.1, H + 0.2), (-0.19, 0.33, H + 0.1)),
         'stretch': ((-0.24, 0.04, H + 0.74), (-0.26, 0.08, H + 0.99))}[pose]
    palm = None
    for sd in (-1, 1):
        el, wr = A
        el = (el[0] * -sd if sd == 1 else el[0], el[1], el[2]); wr = (wr[0] * -sd if sd == 1 else wr[0], wr[1], wr[2])
        if sd == 1 and pose == 'walk': el, wr = (0.2, 0.1, H + 0.18), (0.2, 0.17, H - 0.05)
        if sd == 1 and pose == 'show': el, wr = (0.22, 0.12, H + 0.2), (0.2, 0.36, H + 0.3)
        if sd == 1 and pose == 'point': el, wr = (0.24, 0.2, H + 0.4), (0.27, 0.47, H + 0.5)
        shp = (sd * 0.19, 0, sh_z)
        mid = tuple(shp[i] + (el[i] - shp[i]) * 0.55 for i in range(3))   # 半そで：二の腕の途中まで
        sh.cap(P(*shp), P(*mid), R(0.05)); sh.ball(P(*shp), R(0.062))
        sk.cap(P(*mid), P(*el), R(0.04)); sk.cap(P(*el), P(*wr), R(0.034)); sk.ball(P(*el), R(0.038))
        # 手：手のひら＋4本の指＋親指（手首から前腕の向きにのばす）
        d = _V(wr) - _V(el); d.normalize()
        up = _V((0, 0, 1)) if abs(d.z) < 0.9 else _V((0, 1, 0))
        side = d.cross(up); side.normalize(); nrm = side.cross(d)
        if pose == 'show' and sd == 1: d = _V((0, 0.55, 0.2)).normalized(); side = _V((1, 0, 0)); nrm = _V((0, -0.3, 1)).normalized()
        W = _V(wr); pc = W + d * 0.045
        sk.ell(P(*pc), R(0.03), 1.3, 1.3, 0.55, rot=d.to_track_quat('Y', 'Z') if False else None)
        for i, o in enumerate((-0.022, -0.007, 0.008, 0.022)):
            base = pc + d * 0.035 + side * o * sd
            ln = (0.045, 0.052, 0.05, 0.04)[i]
            tip = base + d * ln - nrm * (0.0 if pose == 'show' and sd == 1 else 0.012)
            sk.cap(P(*base), P(*tip), R(0.0085))
        tb = pc + side * (-0.03 * sd) + d * 0.005; sk.cap(P(*tb), P(*(tb + d * 0.035 + side * (-0.015 * sd))), R(0.01))
        if sd == 1: palm = P(*(pc + nrm * 0.02))
    for m in (sh, pa, sk, hr, so): m.mesh(b)
    return palm


def school(b, cx=0.0, fy=200.0, w=120.0, d=20.0, h=18.0, floors=3, col=(0.92, 0.89, 0.82)):
    """校舎：窓わく・ガラス・窓の下の台・階ごとのでっぱり・屋上のさく・入口のひさし・時計・階段の塔"""
    dk = tuple(v * 0.82 for v in col); frame = (0.78, 0.8, 0.82); glass = glass_like(b)
    b.box((cx, fy + d / 2, h / 2), (w / 2, d / 2, h / 2), col, bevel=0.15)
    b.box((cx, fy - 0.05, 0.4), (w / 2 + 0.1, 0.15, 0.4), dk)                                  # 足元の帯
    fh = h / floors
    for k in range(1, floors):
        b.box((cx, fy - 0.25, k * fh), (w / 2 + 0.2, 0.3, 0.12), (0.96, 0.95, 0.92))           # 階のでっぱり
    b.box((cx, fy - 0.1, h + 0.35), (w / 2 + 0.3, 0.35, 0.35), (0.96, 0.95, 0.92))            # 屋上のふち
    for i in range(int(w / 3) + 1):                                                         # 屋上のさく
        b.cyl((cx - w / 2 + i * 3, fy + 0.3, h + 1.3), 0.04, 1.2, frame, verts=8)
    b.cyl((cx, fy + 0.3, h + 1.85), 0.05, w, frame, rot=(0, math.pi / 2, 0), verts=8)
    bays = int(w / 6)
    for f in range(floors):
        z0 = f * fh + fh * 0.45
        for i in range(bays):
            x = cx - w / 2 + 3 + i * 6
            if f == 0 and abs(x - cx) < 4: continue                                            # 入口
            b.box((x, fy - 0.02, z0), (2.1, 0.05, 1.15), glass)                                 # ガラス
            for dz in (-1.15, 1.15): b.box((x, fy - 0.08, z0 + dz), (2.15, 0.08, 0.06), frame)
            for dx in (-2.1, 0, 2.1): b.box((x + dx, fy - 0.08, z0), (0.06, 0.08, 1.15), frame)
            b.box((x, fy - 0.25, z0 - 1.3), (2.3, 0.25, 0.07), (0.85, 0.85, 0.85))             # 窓の下の台
    # 入口：ひさし・ガラス戸・階段
    b.box((cx, fy - 1.6, 3.4), (4.5, 1.6, 0.18), (0.95, 0.95, 0.95), bevel=0.05)
    for sx in (-4.2, 4.2): b.cyl((cx + sx, fy - 3.0, 1.7), 0.12, 3.4, frame, verts=12)
    b.box((cx, fy - 0.03, 1.3), (2.4, 0.05, 1.3), glass)
    for dx in (-2.4, -0.8, 0.8, 2.4): b.box((cx + dx, fy - 0.08, 1.3), (0.06, 0.08, 1.3), frame)
    for k in range(3): b.box((cx, fy - 0.6 - k * 0.35, 0.08 + k * 0.08 - 0.16 * 0), (3.2 - k * 0.0, 0.35 + k * 0.35, 0.08 * (3 - k)), (0.8, 0.8, 0.78))
    # 時計と階段の塔
    b.box((cx + w / 2 - 6, fy + 5, h + 2.5), (4, 4, 2.5), col, bevel=0.1)
    b.box((cx, fy - 0.15, h - 2.2), (2.2, 0.15, 2.2), (0.96, 0.96, 0.96), bevel=0.1)
    b.cyl((cx, fy - 0.35, h - 2.2), 1.6, 0.15, (0.98, 0.98, 0.98), rot=(math.pi / 2, 0, 0), verts=32)
    b.cyl((cx, fy - 0.4, h - 2.2), 1.62, 0.08, (0.2, 0.2, 0.22), rot=(math.pi / 2, 0, 0), verts=32)
    for k in range(12):
        a = k * math.pi / 6; b.box((cx + 1.35 * math.cos(a), fy - 0.45, h - 2.2 + 1.35 * math.sin(a)), (0.05, 0.02, 0.12 if k % 3 == 0 else 0.06), (0.15, 0.15, 0.15), rot=(0, -a + math.pi / 2, 0))
    b.box((cx + 0.35, fy - 0.5, h - 2.2 + 0.3), (0.05, 0.02, 0.7), (0.1, 0.1, 0.1), rot=(0, -0.5, 0))
    b.box((cx - 0.3, fy - 0.5, h - 2.2 - 0.15), (0.06, 0.02, 0.45), (0.1, 0.1, 0.1), rot=(0, 2.1, 0))


def glass_like(b):
    """窓ガラス：空を少し映す、こい青"""
    m = b.bpy.data.materials.get('dglass')
    if m: return m
    m = b.bpy.data.materials.new('dglass'); m.use_nodes = True; p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (0.16, 0.26, 0.36, 1); p.inputs['Roughness'].default_value = 0.08; p.inputs['Metallic'].default_value = 0.6
    return m


def tree(b, loc, h=6.0, seed=0, col=(0.24, 0.47, 0.22)):
    """広葉樹：曲がった幹と枝、もこもこした葉のかたまり（表面に凹凸）"""
    x, y, z = loc; rnd = random.Random(seed); bark = (0.38, 0.27, 0.19)
    b.cone((x, y, z + h * 0.25), h * 0.055, h * 0.035, h * 0.5, bark, verts=12)
    tops = []
    for k in range(4):
        a = k * 1.57 + rnd.uniform(-0.4, 0.4); L = h * rnd.uniform(0.22, 0.3)
        p0 = (x, y, z + h * rnd.uniform(0.38, 0.48)); p1 = (x + L * math.cos(a), y + L * math.sin(a), p0[2] + L * 0.9)
        b.limb(p0, p1, h * 0.018, bark); tops.append(p1)
    tops.append((x, y, z + h * 0.78))
    lm = leaf_mat(b, col, seed)
    for p in tops:
        for j in range(3):
            r = h * rnd.uniform(0.14, 0.2)
            q = (p[0] + rnd.uniform(-0.5, 0.5) * r, p[1] + rnd.uniform(-0.5, 0.5) * r, p[2] + rnd.uniform(-0.2, 0.4) * r)
            bump_ball(b, q, r, lm, seed * 10 + j)


def leaf_mat(b, col, seed):
    """葉：明るい緑と濃い緑のまだら"""
    key = f'leaf{seed % 3}'
    m = b.bpy.data.materials.get(key)
    if m: return m
    m = b.bpy.data.materials.new(key); m.use_nodes = True; N = m.node_tree.nodes; L = m.node_tree.links; p = N['Principled BSDF']
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 3.0; nz.inputs['Detail'].default_value = 4
    cr = N.new('ShaderNodeValToRGB'); L.new(nz.outputs['Fac'], cr.inputs[0])
    t = [0.9, 1.0, 1.1][seed % 3]
    cr.color_ramp.elements[0].color = (col[0] * 0.6 * t, col[1] * 0.65 * t, col[2] * 0.6 * t, 1); cr.color_ramp.elements[0].position = 0.35
    cr.color_ramp.elements[1].color = (col[0] * 1.35 * t, col[1] * 1.25 * t, col[2] * 1.1 * t, 1); cr.color_ramp.elements[1].position = 0.7
    L.new(cr.outputs[0], p.inputs['Base Color']); p.inputs['Roughness'].default_value = 0.9
    return m


def bump_ball(b, loc, r, mat, seed=0):
    """表面がでこぼこの球（葉のかたまり・岩）"""
    bpy = b.bpy; bpy.ops.mesh.primitive_ico_sphere_add(radius=r, location=loc, subdivisions=3); o = bpy.context.object
    tx = bpy.data.textures.get('bump') or bpy.data.textures.new('bump', 'VORONOI')
    tx.noise_scale = 0.35
    md = o.modifiers.new('d', 'DISPLACE'); md.texture = tx; md.strength = r * 0.35; md.mid_level = 0.5; md.texture_coords = 'GLOBAL'
    o.scale = (1, 1, 0.85); b._fin(o, mat); bpy.ops.object.shade_smooth()
    return o
