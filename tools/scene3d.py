"""3D の場面素材を Blender（bpy、Cycles・CPU）で静止画として描く。
もしも型（whatif3d_reel.py）が、場面・カメラ・人物のポーズを指定して呼ぶ。描いた絵はキャッシュして使い回す。

render(spec, path)  spec = {"scene": "bedroom", "cam": "clock", "mina": "lie", "lit": 0.0, ...}
scene: bedroom / house / street / city / nature / earth
人物は「しんりラボ」のピクトグラム型（顔なし・色で見分ける）を3Dにしたもの。

入っていなければ `pip install bpy` を自動で行う（約300MB、30秒ほど）。"""
import os, math, random, subprocess, sys

RES = (720, 1280)
SAMPLES = 12
MINT = (0.35, 0.75, 0.66); YELLOW = (0.95, 0.70, 0.17); BLUE = (0.36, 0.50, 0.84); GRAY = (0.70, 0.71, 0.76)


def _bpy():
    try:
        import bpy  # noqa
    except ImportError:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'bpy'], check=True)
    import bpy
    return bpy


# ---------------- 基本 ----------------
class B:
    def __init__(self):
        self.bpy = _bpy(); self.mats = {}

    def reset(self, sky=(0.75, 0.83, 0.95), sky_strength=0.9):
        bpy = self.bpy
        bpy.ops.wm.read_factory_settings(use_empty=True); self.mats = {}
        sc = bpy.context.scene
        sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = SAMPLES
        sc.cycles.use_denoising = True; sc.cycles.max_bounces = 4
        sc.render.resolution_x, sc.render.resolution_y = RES
        sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'  # 色を鮮やかに（アニメ調）
        sc.view_settings.exposure = 0.0
        w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
        bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (*sky, 1); bg.inputs[1].default_value = sky_strength
        self.sc = sc

    def mat(self, col, emit=0.0, rough=0.75, metal=0.0):
        key = (tuple(round(c, 3) for c in col), emit, rough, metal)
        if key in self.mats: return self.mats[key]
        m = self.bpy.data.materials.new('m'); m.use_nodes = True
        p = m.node_tree.nodes['Principled BSDF']
        p.inputs['Base Color'].default_value = (*col, 1); p.inputs['Roughness'].default_value = rough; p.inputs['Metallic'].default_value = metal
        if emit:
            p.inputs['Emission Color'].default_value = (*col, 1); p.inputs['Emission Strength'].default_value = emit
        self.mats[key] = m; return m

    def _fin(self, o, col, emit=0.0, rough=0.75, smooth=False):
        o.data.materials.append(self.mat(col, emit, rough))
        if smooth: self.bpy.ops.object.shade_smooth()
        return o

    def box(self, loc, size, col, rot=(0, 0, 0), emit=0.0, rough=0.75, bevel=0.0):
        bpy = self.bpy; bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot); o = bpy.context.object; o.scale = size
        if bevel:
            md = o.modifiers.new('b', 'BEVEL'); md.width = bevel; md.segments = 3
        return self._fin(o, col, emit, rough)

    def cyl(self, loc, r, depth, col, rot=(0, 0, 0), verts=24, emit=0.0):
        bpy = self.bpy; bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, location=loc, rotation=rot, vertices=verts)
        return self._fin(bpy.context.object, col, emit, smooth=verts > 12)

    def ball(self, loc, r, col, emit=0.0, scale=(1, 1, 1)):
        bpy = self.bpy; bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=32, ring_count=16)
        o = bpy.context.object; o.scale = scale; return self._fin(o, col, emit, smooth=True)

    def cone(self, loc, r1, r2, depth, col, verts=4, rot=(0, 0, 0)):
        bpy = self.bpy; bpy.ops.mesh.primitive_cone_add(radius1=r1, radius2=r2, depth=depth, location=loc, vertices=verts, rotation=rot)
        return self._fin(bpy.context.object, col)

    def limb(self, a, b, r, col):
        """a から b への丸い棒（手足）"""
        ax, ay, az = a; bx, by, bz = b
        dx, dy, dz = bx - ax, by - ay, bz - az; L = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-3
        o = self.cyl(((ax + bx) / 2, (ay + by) / 2, (az + bz) / 2), r, L, col, verts=16)
        o.rotation_euler = (math.acos(max(-1, min(1, dz / L))), 0, math.atan2(dy, dx) + math.pi / 2) if (dx or dy) else ((0 if dz > 0 else math.pi), 0, 0)
        self.ball(a, r, col); self.ball(b, r, col)
        return o

    def sun(self, rot=(0.9, 0.15, 0.7), energy=3.0, col=(1, 0.96, 0.9)):
        self.bpy.ops.object.light_add(type='SUN', rotation=rot); l = self.bpy.context.object.data; l.energy = energy; l.color = col; l.angle = 0.2

    def point(self, loc, energy=200, col=(1, 0.9, 0.7), r=0.3):
        self.bpy.ops.object.light_add(type='POINT', location=loc); l = self.bpy.context.object.data; l.energy = energy; l.color = col; l.shadow_soft_size = r

    def camera(self, loc, target, lens=35):
        bpy = self.bpy; bpy.ops.object.camera_add(location=loc); cam = bpy.context.object; cam.data.lens = lens
        bpy.ops.object.empty_add(location=target); t = bpy.context.object
        c = cam.constraints.new('TRACK_TO'); c.target = t; c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'
        self.sc.camera = cam

    def render(self, path):
        self.sc.render.filepath = path
        self.bpy.ops.render.render(write_still=True)


# ---------------- 人物（ピクトグラム型を3Dに） ----------------
def person(b, loc, col, pose='stand', rz=0.0, s=1.0):
    """足元 loc、高さ約1.7*s。pose: stand / lie / sit / cheer / ears / stretch / walk"""
    x0, y0, z0 = loc; c, sn = math.cos(rz), math.sin(rz)
    def P(x, y, z):  # 人物の座標（前が +y）→ 世界
        x, y, z = x * s, y * s, z * s
        return (x0 + x * c - y * sn, y0 + x * sn + y * c, z0 + z)
    if pose == 'lie':  # 仰向け（頭が -x 側）
        b.limb(P(-0.25, 0, 0.18), P(0.45, 0, 0.18), 0.17, col)        # 胴
        b.ball(P(-0.62, 0, 0.2), 0.19, col)                              # 頭
        b.limb(P(0.45, 0.09, 0.16), P(1.05, 0.12, 0.14), 0.075, col); b.limb(P(0.45, -0.09, 0.16), P(1.05, -0.12, 0.14), 0.075, col)
        b.limb(P(-0.2, 0.2, 0.2), P(0.2, 0.34, 0.16), 0.06, col); b.limb(P(-0.2, -0.2, 0.2), P(0.2, -0.34, 0.16), 0.06, col)
        return
    if pose == 'sit':
        b.limb(P(0, 0, 0.55), P(0, 0, 1.05), 0.17, col); b.ball(P(0, 0, 1.42), 0.19, col)
        for sx in (-0.09, 0.09):
            b.limb(P(sx, 0, 0.5), P(sx, 0.42, 0.5), 0.075, col); b.limb(P(sx, 0.42, 0.5), P(sx, 0.45, 0.05), 0.07, col)
        for sx in (-0.2, 0.2): b.limb(P(sx, 0, 1.05), P(sx * 1.2, 0.28, 0.75), 0.06, col)
        return
    b.limb(P(0, 0, 0.82), P(0, 0, 1.28), 0.17, col)     # 胴
    b.ball(P(0, 0, 1.62), 0.19, col)                     # 頭（首のすき間）
    lean = 0.0
    if pose == 'walk':
        b.limb(P(-0.09, 0, 0.8), P(-0.09, 0.25, 0.05), 0.075, col); b.limb(P(0.09, 0, 0.8), P(0.09, -0.22, 0.05), 0.075, col)
    else:
        b.limb(P(-0.09, 0, 0.8), P(-0.11, 0, 0.05), 0.075, col); b.limb(P(0.09, 0, 0.8), P(0.11, 0, 0.05), 0.075, col)
    arms = {'stand': ((-0.36, 0.05, 0.72), (0.36, 0.05, 0.72)), 'walk': ((-0.3, -0.2, 0.78), (0.3, 0.22, 0.78)),
            'cheer': ((-0.45, 0.05, 1.95), (0.45, 0.05, 1.95)), 'ears': ((-0.2, 0.05, 1.62), (0.2, 0.05, 1.62)),
            'stretch': ((-0.3, 0.0, 2.05), (0.3, 0.0, 2.05))}[pose]
    for side, hand in zip((-1, 1), arms):
        sh = P(side * 0.2, 0, 1.25); el = P(side * 0.3, 0.05, 1.0 if pose in ('stand', 'walk') else 1.45)
        b.limb(sh, el, 0.06, col); b.limb(el, P(*hand), 0.055, col)


# ---------------- 場面 ----------------
def bedroom(b, v):
    b.reset(sky=(0.55, 0.62, 0.8), sky_strength=0.15)
    W_ = (0.96, 0.9, 0.82)
    b.box((0, 0, -0.05), (3.2, 3.2, 0.05), (0.62, 0.48, 0.36))                   # 床
    b.box((0, 3.2, 1.5), (3.2, 0.05, 1.5), W_); b.box((-3.2, 0, 1.5), (0.05, 3.2, 1.5), (0.82, 0.84, 0.9))
    b.box((-1.0, 3.14, 1.7), (0.7, 0.04, 0.6), (0.98, 0.85, 0.6), emit=3.0 * (0.4 + v.get('dawn', 0.6)))  # 窓（朝の光）
    b.box((-1.0, 3.1, 1.7), (0.74, 0.02, 0.03), W_); b.box((-1.0, 3.1, 1.7), (0.03, 0.02, 0.64), W_)
    b.box((0.4, 1.6, 0.25), (1.1, 1.5, 0.25), (0.55, 0.4, 0.3), bevel=0.05)      # ベッド
    b.box((0.4, 1.6, 0.55), (1.05, 1.45, 0.12), (0.95, 0.95, 0.97), bevel=0.08)  # マットレス
    b.box((0.4, 2.7, 0.75), (0.7, 0.25, 0.1), (0.98, 0.98, 1.0), bevel=0.08)     # 枕
    if v.get('mina', 'lie') == 'lie':
        person(b, (0.4, 2.1, 0.62), MINT, 'lie', rz=-math.pi / 2, s=0.95)
        b.box((0.4, 1.15, 0.8), (1.08, 0.95, 0.12), (0.45, 0.62, 0.9), bevel=0.1)  # 布団
    b.box((1.95, 2.6, 0.32), (0.32, 0.32, 0.32), (0.6, 0.45, 0.32), bevel=0.03)  # 台
    # 目覚まし時計
    cx, cy, cz = 1.95, 2.55, 0.86
    b.cyl((cx, cy, cz), 0.17, 0.1, (0.9, 0.25, 0.22), rot=(math.pi / 2, 0, 0), verts=32)
    b.cyl((cx, cy - 0.055, cz), 0.14, 0.01, (0.98, 0.98, 0.96), rot=(math.pi / 2, 0, 0), verts=32)
    for sx in (-0.11, 0.11): b.ball((cx + sx, cy, cz + 0.19), 0.07, (0.95, 0.8, 0.3))
    b.box((cx, cy - 0.066, cz + 0.04), (0.008, 0.004, 0.09), (0.1, 0.1, 0.1)); b.box((cx + 0.04, cy - 0.066, cz), (0.05, 0.004, 0.008), (0.1, 0.1, 0.1))
    if v.get('mina') == 'sit':
        person(b, (0.9, 1.4, 0.45), MINT, 'sit', rz=math.pi / 2, s=0.95)
    if v.get('mina') == 'stretch':
        person(b, (1.2, 0.6, 0.0), MINT, 'stretch', rz=math.pi * 0.85)
    b.box((-2.3, 2.6, 0.9), (0.6, 0.4, 0.9), (0.85, 0.78, 0.65), bevel=0.03)  # 本棚
    for i in range(6): b.box((-2.7 + i * 0.15, 2.45, 1.25), (0.05, 0.2, 0.18), [(0.9, 0.3, 0.3), (0.3, 0.5, 0.9), (0.95, 0.8, 0.3)][i % 3])
    b.box((-2.2, 2.0, 2.4), (0.35, 0.02, 0.3), (1, 1, 1))  # カレンダー
    b.cyl((0.6, -0.4, 0.01), 1.3, 0.02, (0.95, 0.75, 0.55), verts=48)  # ラグ
    b.box((1.2, 3.13, 1.9), (0.45, 0.02, 0.6), (0.95, 0.6, 0.55)); b.box((1.2, 3.11, 1.9), (0.3, 0.02, 0.42), (1, 0.85, 0.4))  # ポスター
    b.cyl((1.75, 2.75, 1.25), 0.12, 0.2, (1, 0.9, 0.7), emit=2.0)  # ランプ
    if v.get('water'):  # 部屋にたまった水（高さ m）
        h = float(v['water']); b.box((0, 0, h / 2), (3.15, 3.15, h / 2), (0.32, 0.58, 0.9), rough=0.08)
    b.point((0.5, 0.5, 2.6), 120, (1, 0.92, 0.8), 1.0)
    b.sun((0.95, 0.2, 2.6), 1.5, (1, 0.85, 0.7))
    cams = {'clock': ((1.2, 1.4, 1.2), (1.95, 2.55, 0.88), 50), 'bed': ((2.3, 1.0, 1.7), (0.3, 2.3, 0.75), 26),
            'wide': ((2.9, -2.8, 2.6), (0, 1.3, 0.8), 26), 'face': ((1.7, 2.2, 1.15), (0.35, 2.7, 0.75), 38),
            'sit': ((2.6, -0.6, 1.9), (0.7, 1.6, 1.0), 30)}
    b.camera(*cams[v.get('cam', 'bed')])


def house_row(b, x0, y, n, rnd, lit, face=0):
    for i in range(n):
        x = x0 + i * 4.2; h = rnd.uniform(2.6, 3.4); col = rnd.choice([(0.92, 0.9, 0.86), (0.85, 0.88, 0.92), (0.95, 0.88, 0.8)])
        b.box((x, y, h / 2), (1.6, 1.4, h / 2), col, bevel=0.02)
        b.cone((x, y, h + 0.6), 2.2, 0.0, 1.2, rnd.choice([(0.55, 0.3, 0.28), (0.3, 0.36, 0.45), (0.4, 0.38, 0.36)]), verts=4, rot=(0, 0, math.pi / 4))
        for wx in (-0.8, 0.8):
            for wz in (1.0, 2.3):
                on = rnd.random() < lit
                b.box((x + wx, y - 1.42 * (1 if face == 0 else -1), wz), (0.35, 0.02, 0.32), (1.0, 0.85, 0.5) if on else (0.25, 0.3, 0.4), emit=4.0 if on else 0.0)


def house(b, v):
    b.reset(sky=(0.45, 0.62, 0.9), sky_strength=0.35)
    rnd = random.Random(2)
    b.box((0, 0, -0.05), (40, 40, 0.05), (0.42, 0.6, 0.38))
    b.box((0, -4, 0.0), (40, 2.0, 0.02), (0.35, 0.35, 0.38))
    house_row(b, -8.4, 0, 5, rnd, v.get('lit', 0.0))
    house_row(b, -10.5, 9, 6, rnd, v.get('lit', 0.0))
    for x in (-6, 2, 10): b.cyl((x, -2.3, 3), 0.12, 6, (0.5, 0.48, 0.45)); b.box((x, -2.3, 5.6), (0.9, 0.05, 0.05), (0.4, 0.4, 0.4))
    for i, pp in enumerate(v.get('people', [])):  # [x, 色] または [x, 色, ポーズ, 向き(度)]
        x, col = pp[0], pp[1]
        person(b, (x, -3.0, 0), col, pp[2] if len(pp) > 2 else v.get('pose', 'stand'), rz=math.radians(pp[3]) if len(pp) > 3 else math.pi)
    if v.get('water'):  # 街にたまった水（高さ m）
        h = float(v['water']); b.box((0, 0, h / 2), (40, 40, h / 2), (0.32, 0.58, 0.9), rough=0.08)
    b.sun((1.0, 0.1, -0.6), 4.5, (1, 0.84, 0.66))
    cams = {'front': ((0.5, -13, 3.0), (0, 0, 2.2), 32), 'low': ((3, -9, 1.2), (0, 0, 3.0), 24), 'high': ((-8, -16, 12), (0, 2, 1), 30)}
    b.camera(*cams[v.get('cam', 'front')])


def city(b, v):
    b.reset(sky=(0.42, 0.58, 0.9), sky_strength=0.35)
    rnd = random.Random(5); lit = v.get('lit', 0.0)
    b.box((0, 0, -0.05), (120, 120, 0.05), (0.5, 0.52, 0.55))
    for gx in range(-10, 11):
        for gy in range(-4, 14):
            if rnd.random() < 0.12: continue
            x = gx * 6 + rnd.uniform(-0.6, 0.6); y = gy * 6; h = rnd.uniform(3, 10) + (14 if rnd.random() < 0.08 else 0)
            col = rnd.choice([(0.78, 0.76, 0.72), (0.55, 0.62, 0.74), (0.72, 0.5, 0.42), (0.86, 0.84, 0.8), (0.45, 0.5, 0.58)])
            b.box((x, y, h / 2), (2.2, 2.2, h / 2), col)
            on = rnd.random() < lit  # 窓の明かり（点いている＝起きた）。窓は1枚の板にまとめて軽くする
            b.box((x, y - 2.22, h * 0.52), (1.9, 0.02, h * 0.42), (1, 0.8, 0.45) if on else (0.24, 0.3, 0.42), emit=1.8 if on else 0.0)
    if v.get('water'):
        h = float(v['water']); b.box((0, 20, h / 2), (120, 120, h / 2), (0.32, 0.58, 0.9), rough=0.08)
    b.sun((1.05, 0.1, -0.5), 2.4, (1, 0.8, 0.6))
    cams = {'aerial': ((0, -38, 30), (0, 20, 0), 30), 'high': ((0, -10, 80), (0, 30, 0), 35)}
    b.camera(*cams[v.get('cam', 'aerial')])


def nature(b, v):
    b.reset(sky=(0.5, 0.65, 0.95), sky_strength=0.5)
    b.box((0, 0, -0.05), (300, 300, 0.05), (0.2, 0.42, 0.65), rough=0.25)  # 海
    b.cone((0, 120, 22.5), 60, 0.0, 45, (0.32, 0.45, 0.35), verts=48)       # 山
    b.cone((0, 120, 39.5), 15.4, 0.0, 11.6, (0.97, 0.97, 1.0), verts=48)    # 雪（山の上の部分）
    for x, y in ((-70, 80), (80, 90)): b.cone((x, y, 9), 35, 0, 18, (0.3, 0.42, 0.33), verts=32)
    b.sun((1.2, 0.0, 0.3), 3.0, (1, 0.8, 0.6))
    b.camera((0, -60, 12), (0, 120, 18), 40)


def earth(b, v):
    bpy = b.bpy; b.reset(sky=(0.0, 0.0, 0.01), sky_strength=1.0)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=10, segments=96, ring_count=48); e = bpy.context.object; bpy.ops.object.shade_smooth()
    m = bpy.data.materials.new('earth'); m.use_nodes = True; nt = m.node_tree; p = nt.nodes['Principled BSDF']
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.6; nz.inputs['Detail'].default_value = 8
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].position = 0.52; ramp.color_ramp.elements[0].color = (0.05, 0.2, 0.55, 1)
    ramp.color_ramp.elements[1].position = 0.54; ramp.color_ramp.elements[1].color = (0.2, 0.45, 0.2, 1)
    nt.links.new(nz.outputs['Fac'], ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'], p.inputs['Base Color'])
    p.inputs['Roughness'].default_value = 0.6; e.data.materials.append(m)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=10.35, segments=64, ring_count=32); a = bpy.context.object; bpy.ops.object.shade_smooth()
    am = bpy.data.materials.new('atm'); am.use_nodes = True; an = am.node_tree; an.nodes.remove(an.nodes['Principled BSDF'])
    em = an.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (0.35, 0.6, 1, 1); em.inputs['Strength'].default_value = 0.6
    tr = an.nodes.new('ShaderNodeBsdfTransparent'); mix = an.nodes.new('ShaderNodeMixShader'); lw = an.nodes.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.25
    an.links.new(lw.outputs['Facing'], mix.inputs['Fac']); an.links.new(tr.outputs[0], mix.inputs[1]); an.links.new(em.outputs[0], mix.inputs[2])
    an.links.new(mix.outputs[0], an.nodes['Material Output'].inputs['Surface']); a.data.materials.append(am)
    rnd = random.Random(1)
    for _ in range(160):
        th, ph = rnd.uniform(0, 6.28), rnd.uniform(-1.2, 1.2); r = 200
        b.ball((r * math.cos(th) * math.cos(ph), 60 + r * math.sin(ph) * 0.3 + 120, r * math.sin(th) * math.cos(ph) * 0.6), 0.5, (1, 1, 1), emit=8)
    b.sun((0.6, -0.5, 0.9), 4.0)
    b.camera((0, -38, 6), (0, 0, 2), 50)


def phone(b, base, h, rz=0.0, tilt=0.0):
    """立てたスマホ（高さ h、画面は -y 向き）。base＝底の中心。画面に吹き出し2つ。"""
    x, y, z = base; w, d = h * 0.485, h * 0.06
    rot = (tilt, 0, rz); cz = z + h / 2
    def at(dx, dy, dz):  # 本体中心からのずれを回転させて置く（rz のみ考慮、tilt は小さい前提）
        c, s_ = math.cos(rz), math.sin(rz)
        return (x + dx * c - dy * s_, y + dx * s_ + dy * c, cz + dz)
    b.box((x, y, cz), (w / 2, d / 2, h / 2), (0.03, 0.03, 0.05), rot=rot, bevel=h * 0.04, rough=0.25)   # 黒い本体
    b.box(at(0, -d / 2 - h * 0.004, 0), (w * 0.43, h * 0.003, h * 0.45), (0.1, 0.22, 0.6), rot=rot, emit=0.5)  # 画面（濃い青で白飛びさせない）
    b.box(at(0, -d / 2 - h * 0.008, h * 0.42), (w * 0.12, h * 0.003, h * 0.012), (0.02, 0.02, 0.03), rot=rot)  # 上の切り欠き
    b.box(at(-w * 0.1, -d / 2 - h * 0.01, h * 0.22), (w * 0.24, h * 0.004, h * 0.045), (0.95, 0.95, 0.95), rot=rot, emit=0.35)
    b.box(at(w * 0.1, -d / 2 - h * 0.01, h * 0.06), (w * 0.22, h * 0.004, h * 0.045), (0.35, 0.85, 0.45), rot=rot, emit=0.35)
    b.box(at(-w * 0.08, -d / 2 - h * 0.01, -h * 0.1), (w * 0.26, h * 0.004, h * 0.045), (0.95, 0.95, 0.95), rot=rot, emit=0.35)


SCENES = {'bedroom': bedroom, 'house': house, 'city': city, 'nature': nature, 'earth': earth}
_b = None


def render(spec, path):
    global _b
    _b = _b or B()
    SCENES[spec['scene']](_b, spec)
    if spec.get('phone'):  # {"at": [x, y, z], "h": 高さ, "rz": 向き(度)}：大きくなっていくスマホ
        ph = spec['phone']; phone(_b, tuple(ph['at']), float(ph['h']), math.radians(ph.get('rz', 0)))
    _b.render(path)
    return path
