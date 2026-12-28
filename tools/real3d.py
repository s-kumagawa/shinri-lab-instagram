"""本物っぽい3D（spec['style']='real'）。2026-12-28 オーナーの参考動画「AIの3Dが本物っぽくなる12の言葉」の工夫を入れた描き方。
（参考動画のキャラクター・場面・文字は使わない。描き方の技法だけを取り入れる）

 1 HDRI                 → env()：空・太陽・雲の光を計算で作り、場面全体を照らす（画像素材は使わない）
 2 パーティクル         → dust()：光の中のほこり
 3 プロシージャル       → pbr() の色むら・木目・草・ビルの窓・雲
 4 ソフトシャドウ       → 太陽と窓の光に大きさを持たせる
 5 PBRマテリアル        → pbr()：金属・木・布・陶器を、粗さと金属感で描き分ける
 6 リフレクション       → 1円玉・ニスの机・川・海が、まわりを映す
 7 ノーマルマップ       → 1円玉の刻印・木目・布の細かい凹凸（bump）
 8 サブサーフェス       → はだ・陶器のぶた・草に光がにじむ
 9 ブルーム             → post()：明るい所がにじむ
10 ボリュームライト     → shaft()：窓からの光の筋／haze()：遠くのかすみ
11 モーションブラー     → scene3d.render_anim：動きを記録してから、シャッターを開けて描く
12 カラーグレーディング → AgX＋post()：影は青く、光は暖かく

場面を足すときは SCENES に関数を登録する。ここに無い場面は、scene3d の場面に材質と光だけを足して描く。"""
import math, os, random

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
RES = (720, 1280); SAMPLES = 5; FPS = 24
MINT = (0.2, 0.55, 0.47)


# ---------------- 土台 ----------------
def start(b, exposure=0.0):
    b.reset(sky=(0.5, 0.5, 0.5), sky_strength=0.3)
    sc = b.sc; cy = sc.cycles
    sc.render.resolution_x, sc.render.resolution_y = RES
    cy.samples = SAMPLES; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.06
    cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'
    cy.max_bounces = 4; cy.diffuse_bounces = 2; cy.glossy_bounces = 3; cy.transmission_bounces = 3; cy.transparent_max_bounces = 12
    cy.caustics_reflective = cy.caustics_refractive = False; cy.sample_clamp_indirect = 4.0
    sc.render.use_persistent_data = True
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.view_settings.exposure = exposure
    b.auto_objs = {}


class G:
    """材質の部品をつなぐ小さな道具"""
    def __init__(self, nt): self.nt = nt; self.N = nt.nodes; self.L = nt.links

    def new(self, kind, **kw):
        n = self.N.new('ShaderNode' + kind)
        for k, v in kw.items(): setattr(n, k, v)
        return n

    def put(self, sock, v):
        if hasattr(v, 'is_output'): self.L.new(v, sock)
        else: sock.default_value = v

    def math(self, op, a, b_=0.0, clamp=False):
        n = self.new('Math', operation=op, use_clamp=clamp); self.put(n.inputs[0], a); self.put(n.inputs[1], b_); return n.outputs[0]

    def ramp(self, f, *stops):
        n = self.new('ValToRGB'); self.put(n.inputs[0], f); el = n.color_ramp.elements
        while len(el) < len(stops): el.new(0.5)
        for e, (p, c) in zip(el, stops): e.position = p; e.color = (*c, 1) if len(c) == 3 else c
        return n.outputs[0]

    def noise(self, vec, scale, detail=3.0, rough=0.55, dist=0.0):
        n = self.new('TexNoise'); self.put(n.inputs['Vector'], vec); n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail; n.inputs['Roughness'].default_value = rough; n.inputs['Distortion'].default_value = dist
        return n.outputs['Fac'] if 'Fac' in n.outputs else n.outputs[0]

    def mix(self, f, a, b_, mode='MIX'):
        n = self.new('Mix', data_type='RGBA', blend_type=mode)
        s = [i for i in n.inputs if i.type == 'RGBA']; self.put(n.inputs[0], f)
        for k, v in zip(s, (a, b_)): self.put(k, (*v, 1) if isinstance(v, tuple) and len(v) == 3 else v)
        return [o for o in n.outputs if o.type == 'RGBA'][0]

    def bump(self, h, strength, dist, normal=None):
        n = self.new('Bump'); self.put(n.inputs['Height'], h); n.inputs['Strength'].default_value = strength; n.inputs['Distance'].default_value = dist
        if normal is not None: self.put(n.inputs['Normal'], normal)
        return n.outputs[0]

    def xyz(self, v):
        n = self.new('SeparateXYZ'); self.put(n.inputs[0], v); return n.outputs

    def vec(self, x, y, z):
        n = self.new('CombineXYZ')
        for s, v in zip(n.inputs, (x, y, z)): self.put(s, v)
        return n.outputs[0]


def mat(b, name):
    m = b.bpy.data.materials.new(name); m.use_nodes = True; g = G(m.node_tree); return m, g, m.node_tree.nodes['Principled BSDF']


def pbr(b, col, rough=0.5, metal=0.0, scale=8.0, vary=0.1, bump=0.0, dist=0.01, coat=0.0, sss=0.0, sss_r=0.05, emit=0.0):
    """色・粗さ・凹凸に自然なむらのある材質。scale：むらの細かさ（物の座標）"""
    m, g, p = mat(b, 'pbr'); co = g.new('TexCoord').outputs['Object']
    n1 = g.noise(co, scale, 4); dark = tuple(c * (1 - vary) for c in col); lite = tuple(min(1, c * (1 + vary)) for c in col)
    g.put(p.inputs['Base Color'], g.ramp(n1, (0.3, dark), (0.7, lite)))
    n2 = g.noise(co, scale * 3.1, 3); r = g.math('ADD', g.math('MULTIPLY', n2, 0.24), rough - 0.12, True); g.put(p.inputs['Roughness'], r)
    p.inputs['Metallic'].default_value = metal; p.inputs['Coat Weight'].default_value = coat; p.inputs['Coat Roughness'].default_value = 0.08
    if bump: g.put(p.inputs['Normal'], g.bump(g.noise(co, scale * 9, 3), bump, dist))
    if sss:
        p.inputs['Subsurface Weight'].default_value = sss; p.inputs['Subsurface Scale'].default_value = sss_r
    if emit: p.inputs['Emission Color'].default_value = (*col, 1); p.inputs['Emission Strength'].default_value = emit
    return m


def env(b, zenith, horizon, sun_dir, sun_col, glow=3.0, cloud=0.0, strength=1.0, ground=(0.2, 0.18, 0.15), cloud_col=(1, 0.95, 0.9)):
    """HDRI のかわり：方向ごとの色を計算した空。物の照り返し・映り込みもここから来る"""
    w = b.sc.world; nt = w.node_tree; g = G(nt); bg = nt.nodes['Background']
    d = g.new('TexCoord').outputs['Generated']; z = g.xyz(d)[2]
    sky = g.ramp(z, (0.0, ground), (0.001, horizon), (0.16, tuple((a + c) / 2 for a, c in zip(horizon, zenith))), (0.55, zenith))
    if cloud:
        s = g.xyz(d); den = g.math('ADD', g.math('MAXIMUM', s[2], 0.0), 0.16)
        cv = g.vec(g.math('DIVIDE', s[0], den), g.math('DIVIDE', s[1], den), 0.0)
        f = g.ramp(g.noise(cv, 1.1, 8, 0.6, 0.3), (0.62 - cloud * 0.3, (0, 0, 0)), (0.84 - cloud * 0.3, (1, 1, 1)))
        f = g.math('MULTIPLY', f, g.ramp(z, (0.01, (0, 0, 0)), (0.12, (1, 1, 1)))); sky = g.mix(f, sky, cloud_col)
    l = math.sqrt(sum(c * c for c in sun_dir)); dt = g.new('VectorMath', operation='DOT_PRODUCT'); g.put(dt.inputs[0], d); dt.inputs[1].default_value = tuple(c / l for c in sun_dir)
    hal = g.math('POWER', g.math('MAXIMUM', dt.outputs['Value'], 0.0), 24.0)
    sky = g.mix(g.math('MULTIPLY', hal, 0.75), sky, tuple(min(1.0, c) for c in sun_col))
    g.put(bg.inputs[0], sky); g.put(bg.inputs[1], g.math('ADD', g.math('MULTIPLY', hal, glow), strength))


def sun(b, d, energy, col, soft=0.035):
    """d：太陽のある方向。soft：光源の大きさ（大きいほど影のふちがやわらかい）"""
    from mathutils import Vector
    b.bpy.ops.object.light_add(type='SUN'); o = b.bpy.context.object; o.rotation_euler = Vector(d).to_track_quat('Z', 'Y').to_euler()
    o.data.energy = energy; o.data.color = col; o.data.angle = soft


def area(b, loc, target, size, energy, col):
    from mathutils import Vector
    b.bpy.ops.object.light_add(type='AREA', location=loc); o = b.bpy.context.object
    o.rotation_euler = (Vector(loc) - Vector(target)).to_track_quat('Z', 'Y').to_euler(); o.data.size = size; o.data.energy = energy; o.data.color = col


def glow_mat(b, col, power):
    m, g, p = mat(b, 'glow'); g.N.remove(p); e = g.new('Emission'); e.inputs[0].default_value = (*col, 1); e.inputs[1].default_value = power
    g.L.new(e.outputs[0], g.N['Material Output'].inputs['Surface'])
    m.cycles.emission_sampling = 'NONE'; return m   # 光源としては計算しない（見た目と映り込みだけ）＝速い


def shaft(b, a, c, r1, r2, col=(1, 0.8, 0.5), power=0.25):
    """光の筋：ふちと先がうすくなる、すける光の柱"""
    from mathutils import Vector
    A, C = Vector(a), Vector(c); d = C - A; bpy = b.bpy
    bpy.ops.mesh.primitive_cone_add(radius1=r1, radius2=r2, depth=d.length, location=(A + C) / 2, vertices=48, end_fill_type='NOTHING')
    o = bpy.context.object; o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler(); bpy.ops.object.shade_smooth()
    m, g, p = mat(b, 'shaft'); g.N.remove(p); L = d.length
    z = g.xyz(g.new('TexCoord').outputs['Object'])[2]; k = g.math('ADD', g.math('DIVIDE', z, L), 0.5)
    fade = g.math('MULTIPLY', g.math('SUBTRACT', 1.0, k, True), g.math('MULTIPLY', k, 6.0, True))
    lw = g.new('LayerWeight'); f = g.math('POWER', g.math('SUBTRACT', 1.0, lw.outputs['Facing'], True), 2.2)
    e = g.new('Emission'); e.inputs[0].default_value = (*col, 1); g.put(e.inputs[1], g.math('MULTIPLY', g.math('MULTIPLY', fade, f), power))
    ad = g.new('AddShader'); g.L.new(g.new('BsdfTransparent').outputs[0], ad.inputs[0]); g.L.new(e.outputs[0], ad.inputs[1])
    g.L.new(ad.outputs[0], g.N['Material Output'].inputs['Surface']); o.data.materials.append(m)
    o.visible_shadow = o.visible_glossy = o.visible_diffuse = False


def dust(b, center, spread, n, r, col=(1, 0.86, 0.6), power=3.0, drift=(0.6, 0.2, 0.5), seed=4):
    """光の中をただよう、ほこりの粒"""
    rnd = random.Random(seed); b.group('dust', center); m = glow_mat(b, col, power); first = None
    for _ in range(n):
        p = tuple(c + rnd.gauss(0, 0.5) * s for c, s in zip(center, spread)); k = rnd.uniform(0.4, 1.2)
        if first is None: first = b.ball(p, r, m)
        else:
            o = first.copy(); b.bpy.context.collection.objects.link(o); o.location = p
        (first if first and _ == 0 else o).scale = (k, k, k)
        (first if _ == 0 else o).visible_shadow = False
    b.end(); b.auto_objs['dust'] = {'loc': [tuple(center), tuple(c + d for c, d in zip(center, drift))], 'ease': 'linear'}


def haze(b, dist, col, power=1.0, top=None, skip=('glow', 'shaft', 'atm')):
    """遠くほど空気の色にかすむ（top：この高さから上はかすみにくい）"""
    for m in b.bpy.data.materials:
        if not m.use_nodes or m.name.split('.')[0] in skip or not m.users: continue
        g = G(m.node_tree); out = g.N.get('Material Output')
        if out is None or not out.inputs['Surface'].is_linked: continue
        src = out.inputs['Surface'].links[0].from_socket
        f = g.math('SUBTRACT', 1.0, g.math('EXPONENT', g.math('DIVIDE', g.new('CameraData').outputs['View Distance'], -dist)), True)
        if top: f = g.math('MULTIPLY', f, g.math('EXPONENT', g.math('DIVIDE', g.math('MAXIMUM', g.xyz(g.new('NewGeometry').outputs['Position'])[2], 0.0), -top)))
        e = g.new('Emission'); e.inputs[0].default_value = (*col, 1); e.inputs[1].default_value = power
        mx = g.new('MixShader'); g.put(mx.inputs[0], f); g.L.new(src, mx.inputs[1]); g.L.new(e.outputs[0], mx.inputs[2]); g.L.new(mx.outputs[0], out.inputs['Surface'])


def enhance(b):
    """scene3d / detail3d の部品（1色の材質）に、むら・凹凸・はだの光のにじみを足す"""
    for m in list(b.mats.values()):
        p = m.node_tree.nodes.get('Principled BSDF')
        if p is None or p.inputs['Base Color'].is_linked or p.inputs['Emission Strength'].default_value > 0.05: continue
        g = G(m.node_tree); c = tuple(p.inputs['Base Color'].default_value)[:3]; co = g.new('TexCoord').outputs['Object']
        g.put(p.inputs['Base Color'], g.ramp(g.noise(co, 5, 4), (0.3, tuple(x * 0.88 for x in c)), (0.7, tuple(min(1, x * 1.08) for x in c))))
        if abs(c[0] - 0.88) < 0.02 and abs(c[1] - 0.66) < 0.02:   # はだ
            p.inputs['Subsurface Weight'].default_value = 0.25; p.inputs['Subsurface Scale'].default_value = 0.03; p.inputs['Subsurface Radius'].default_value = (1, 0.35, 0.2)
            p.inputs['Roughness'].default_value = 0.48
        else: g.put(p.inputs['Normal'], g.bump(g.noise(co, 160, 2), 0.25, 0.004))


# ---------------- 1円玉 ----------------
def coin_face():
    """1円玉ふうの面の高さ（刻印）。本物の図柄は写さず、「1」とふち・点の輪だけ"""
    import tempfile
    from PIL import Image, ImageDraw, ImageFilter
    from design import font
    path = os.path.join(tempfile.gettempdir(), 'real3d_coin.png'); S = 1024
    im = Image.new('L', (S, S), 235); d = ImageDraw.Draw(im); c = S / 2
    d.ellipse((38, 38, S - 38, S - 38), fill=95)
    d.ellipse((215, 215, S - 215, S - 215), outline=190, width=16)
    d.text((c, c), '1', font=font(560), fill=225, anchor='mm', stroke_width=10, stroke_fill=225)
    for i in range(44):
        a = i / 44 * math.tau; x, y = c + 392 * math.cos(a), c + 392 * math.sin(a); d.ellipse((x - 11, y - 11, x + 11, y + 11), fill=190)
    im.filter(ImageFilter.GaussianBlur(4)).save(path); return path


def alu(b, face=None, ribs=0.0):
    """アルミ：まわりを映す金属。face＝刻印、ribs＝積み重なった段（1段の高さ）"""
    m, g, p = mat(b, 'alu'); p.inputs['Metallic'].default_value = 1.0; p.inputs['Emission Color'].default_value = (0.8, 0.85, 0.95, 1); p.inputs['Emission Strength'].default_value = 0.12 if ribs else 0.0; co = g.new('TexCoord').outputs['Object']
    g.put(p.inputs['Base Color'], g.ramp(g.noise(co, 2.2, 5), (0.3, (0.62, 0.63, 0.66)), (0.7, (0.86, 0.87, 0.89))))
    g.put(p.inputs['Roughness'], g.math('ADD', g.math('MULTIPLY', g.noise(co, 7, 5), 0.28), 0.12))
    nrm = g.bump(g.noise(co, 60, 2), 0.08, 0.01)
    if face:
        t = g.new('TexImage', extension='EXTEND'); t.image = b.bpy.data.images.load(face, check_existing=True); t.image.colorspace_settings.name = 'Non-Color'
        s = g.xyz(co); g.put(t.inputs[0], g.vec(g.math('ADD', g.math('MULTIPLY', s[0], 0.5), 0.5), g.math('ADD', g.math('MULTIPLY', s[1], 0.5), 0.5), 0.0))
        nrm = g.bump(t.outputs[0], 0.9, 0.045, nrm)
        ao = g.ramp(t.outputs[0], (0.3, (0.55, 0.55, 0.58)), (0.75, (1, 1, 1))); g.put(p.inputs['Base Color'], g.mix(1.0, (0.84, 0.85, 0.87), ao, 'MULTIPLY'))
    if ribs:
        z = g.xyz(g.new('NewGeometry').outputs['Position'])[2]; f = g.math('PINGPONG', z, ribs / 2)
        k = g.math('MULTIPLY', g.math('DIVIDE', f, ribs / 2), 2.2, True); g.put(p.inputs['Base Color'], g.ramp(k, (0.0, (0.05, 0.05, 0.06)), (0.75, (0.88, 0.89, 0.92))))
        nrm = g.bump(k, 0.6, ribs * 0.4, nrm)
    g.put(p.inputs['Normal'], nrm); return m


def coins(b):
    """1円玉（直径2cm・厚さ1.5mm、単位 cm）を置く関数を返す。形は1つを使い回す＝軽い"""
    bpy = b.bpy; m = alu(b, coin_face()); box = {}
    def put(loc, rot=(0, 0, 0)):
        if 'me' not in box:
            bpy.ops.mesh.primitive_cylinder_add(radius=1, depth=0.15, location=(0, 0, 0), vertices=96); o = bpy.context.object
            md = o.modifiers.new('b', 'BEVEL'); md.width = 0.022; md.segments = 3; md.limit_method = 'ANGLE'
            bpy.ops.object.modifier_apply(modifier='b'); bpy.ops.object.shade_smooth_by_angle(angle=0.6); o.data.materials.append(m)
            box['me'] = o.data; bpy.data.objects.remove(o)
        o = bpy.data.objects.new('coin', box['me']); bpy.context.collection.objects.link(o); o.location = loc; o.rotation_euler = rot
        if b.parent is not None:
            bpy.context.view_layer.update(); o.parent = b.parent; o.matrix_parent_inverse = b.parent.matrix_world.inverted()
        return o
    return put


def stack(b, st, glow=6.0):
    """1円玉の柱（根元が原点、名前 'stack'）。先は金色に光る目印"""
    x, y, h, r = st[:4]; b.group('stack', (x, y, 0))
    o = b.cyl((x, y, h / 2), r, h, alu(b, ribs=r * 0.9), verts=48)
    b.cyl((x, y, h + r * 0.06), r * 1.2, r * 0.25, glow_mat(b, (1.0, 0.72, 0.25), glow), verts=32); b.end()


def wood(b, scale=0.12, col=((0.10, 0.042, 0.018), (0.36, 0.18, 0.08)), coat=0.5):
    m, g, p = mat(b, 'wood'); s = g.xyz(g.new('NewGeometry').outputs['Position'])
    v = g.vec(g.math('MULTIPLY', s[0], 0.12), s[1], s[2]); n = g.noise(v, scale * 6, 8, 0.62, 1.2)
    f = g.noise(g.vec(g.math('MULTIPLY', s[0], 0.06), s[1], s[2]), scale * 60, 3)
    k = g.math('ADD', g.math('MULTIPLY', n, 0.75), g.math('MULTIPLY', f, 0.25)); g.put(p.inputs['Base Color'], g.ramp(k, (0.34, col[0]), (0.66, col[1])))
    g.put(p.inputs['Roughness'], g.math('ADD', g.math('MULTIPLY', f, 0.25), 0.25)); g.put(p.inputs['Normal'], g.bump(k, 0.25, 0.05))
    p.inputs['Coat Weight'].default_value = coat; p.inputs['Coat Roughness'].default_value = 0.14; return m


# ---------------- 場面 ----------------
def desk(b, v):
    """机の上（単位 cm）。夕方の窓の光・ニスの机・陶器のぶたの貯金箱"""
    start(b, 0.35); env(b, (0.10, 0.12, 0.2), (0.45, 0.33, 0.24), (-1, 0.5, 0.5), (1, 0.7, 0.4), 1.0, strength=0.55, ground=(0.12, 0.07, 0.04))
    b.box((0, 30, -2), (90, 60, 2), wood(b), bevel=0.6)
    b.box((0, 170, 20), (260, 2, 160), pbr(b, (0.42, 0.33, 0.27), 0.9, scale=0.02))
    win = glow_mat(b, (1.0, 0.5, 0.2), 1.7)
    for ix in (-1, 0):      # 窓（夕日）
        for iz in (0, 1): b.box((-34 + ix * 25, 166, 34 + iz * 30), (11.5, 0.5, 14), win)
    rnd = random.Random(8)
    for i in range(16):      # 奥の棚の本と小物（ピントの外）
        x = 12 + i * 4.4; h = rnd.uniform(15, 25); b.box((x, 150, 12 + h / 2), (1.9, 7, h / 2), pbr(b, rnd.choice([(0.5, 0.1, 0.08), (0.07, 0.2, 0.32), (0.6, 0.45, 0.2), (0.1, 0.27, 0.2), (0.7, 0.65, 0.55)]), 0.7))
    b.box((46, 150, 11), (40, 9, 1), wood(b, 0.1))
    for x, z, r in ((30, 52, 2.6), (44, 57, 2.2), (57, 51, 2.8), (17, 57, 2.0), (70, 56, 2.3)): b.ball((x, 140, z), r, glow_mat(b, (1.0, 0.6, 0.25), 9))   # 小さな電球
    put = coins(b); n = int(v.get('n', 40)); t = 0.15; rnd = random.Random(5)
    b.group('stack', (0, 0, 0))
    for i in range(n): put((rnd.uniform(-0.05, 0.05), rnd.uniform(-0.05, 0.05), t / 2 + i * t), (0, 0, rnd.uniform(0, 6) if i < n - 1 else 0.35))
    b.end()
    if v.get('drop'): b.group('coin', (0, 0, n * t + 4)); put((0, 0, n * t + 4), (0.25, 0.1, 0.4)); b.end()
    for i in range(46):      # 散らばった1円玉
        a = rnd.uniform(0, 6.28); r = 3.0 + 11 * rnd.random() ** 0.8; x, y = r * math.cos(a), r * math.sin(a) + 1
        if (x + 14) ** 2 / 110 + (y - 12) ** 2 / 70 < 1: continue
        put((x, y, t / 2 + (i % 3) * 0.004), (rnd.choice([0, 0, 0, math.pi]), 0, rnd.uniform(0, 6)))
    for x, y, k in ((4.2, 3.2, 13), (6.6, 2.0, 7), (-4.6, 4.5, 9)):
        for i in range(k): put((x + rnd.uniform(-.06, .06), y + rnd.uniform(-.06, .06), t / 2 + i * t), (0, 0, rnd.uniform(0, 6)))
    pk = pbr(b, (0.86, 0.33, 0.38), 0.22, scale=0.3, vary=0.05, coat=1.0, sss=0.3, sss_r=0.6); dk = pbr(b, (0.04, 0.02, 0.025), 0.15, coat=1.0)
    px, py = v.get('pig', [-14, 12]); b.group('pig', (px, py, 0))
    b.ball((px, py, 7.2), 6.5, pk, scale=(1.25, 1, 0.98)); b.cyl((px + 8, py, 7), 2.3, 2.2, pk, rot=(0, math.pi / 2, 0), verts=48).modifiers.new('b', 'BEVEL').width = 0.4
    for s in (-1, 1):
        b.ball((px + 9.15, py + s * 0.85, 7.1), 0.42, dk, scale=(0.4, 1, 1.3)); b.ball((px + 6.55, py + s * 2.9, 9.3), 0.55, dk)
        b.ball((px + 4.2, py + s * 3.6, 12.6), 1.7, pk, scale=(0.5, 0.9, 1.25))
        for dx in (-4, 4): b.cyl((px + dx, py + s * 3, 1.3), 1.35, 2.6, pk, verts=32)
    b.box((px - 1, py, 13.55), (2.0, 0.28, 0.12), dk); b.end()
    area(b, (-55, 45, 55), (0, 0, 3), 26, 95000, (1.0, 0.62, 0.32)); area(b, (45, -50, 45), (0, 0, 4), 50, 14000, (0.55, 0.7, 1.0))
    shaft(b, (-60, 60, 62), (12, -4, -6), 9, 15, (1, 0.62, 0.3), 0.12)
    dust(b, (0, 2, 8), (26, 22, 16), 70, 0.045, (1, 0.75, 0.45), 5, (1.2, 0.3, 0.9))
    _cam(b, v, ((5, -14, 4), (0, 0, 3), 35), {'macro': ((5, -14, 4), (0, 0, 3), 35), 'top': ((2.5, -17, 13), (-5, 4, 5), 30)}, dof=6.0, unit=0.01)


def grass(b, spots, half=5, seed=2):
    """草：1枚1枚の葉がある芝生のタイル（1m）を、カメラの近くにだけ敷きつめる"""
    bpy = b.bpy; rnd = random.Random(seed); tiles = []
    m, g, p = mat(b, 'grass'); inf = g.new('ObjectInfo').outputs['Random']; z = g.xyz(g.new('TexCoord').outputs['Object'])[2]
    g.put(p.inputs['Base Color'], g.mix(g.math('MULTIPLY', z, 9.0, True), (0.03, 0.07, 0.012), g.mix(inf, (0.13, 0.26, 0.035), (0.22, 0.3, 0.05))))
    p.inputs['Roughness'].default_value = 0.45; p.inputs['Subsurface Weight'].default_value = 0.15; p.inputs['Subsurface Scale'].default_value = 0.02
    for _ in range(3):
        V, F = [], []
        for _ in range(1500):
            x, y = rnd.uniform(-.55, .55), rnd.uniform(-.55, .55); a = rnd.uniform(0, 6.28); h = rnd.uniform(0.045, 0.12); w = rnd.uniform(0.003, 0.006); ln = rnd.uniform(0.01, 0.06)
            ca, sa = math.cos(a), math.sin(a); i = len(V)
            V += [(x - ca * w, y - sa * w, 0), (x + ca * w, y + sa * w, 0), (x + ca * w * .8 - sa * ln * .35, y + sa * w * .8 + ca * ln * .35, h * .6), (x - ca * w * .8 - sa * ln * .35, y - sa * w * .8 + ca * ln * .35, h * .6), (x - sa * ln, y + ca * ln, h)]
            F += [(i, i + 1, i + 2, i + 3), (i + 3, i + 2, i + 4)]
        me = bpy.data.meshes.new('gr'); me.from_pydata(V, [], F); me.materials.append(m); tiles.append(me)
    def lay(step, reach, seen=set()):      # 近くは細かく、遠くは大きなタイルで。ふちはまばらにして境目を見せない
        done = set()
        for cx, cy in spots:
            for i in range(-reach, reach + 1):
                for j in range(-reach, reach + 1):
                    k = (round(cx / step) + i, round(cy / step) + j); q = math.hypot(i, j) / reach
                    if k in done or q > 1 or rnd.random() < (q - 0.75) * 3: continue
                    done.add(k); o = bpy.data.objects.new('g', rnd.choice(tiles)); bpy.context.collection.objects.link(o)
                    o.location = (k[0] * step, k[1] * step, 0); o.rotation_euler[2] = rnd.randrange(4) * math.pi / 2; o.scale = (step, step, 1 + step * 0.12)
    lay(1.0, half); lay(3.0, 9)


def trees(b, spots):
    """木：葉を1枚ずつ付けた形を3種類だけ作り、置き場所ごとに使い回す"""
    bpy = b.bpy; rnd = random.Random(9); kinds = []
    lm, g, p = mat(b, 'leaf'); f = g.noise(g.new('TexCoord').outputs['Object'], 9, 3); inf = g.new('ObjectInfo').outputs['Random']
    g.put(p.inputs['Base Color'], g.mix(f, (0.035, 0.09, 0.015), g.mix(inf, (0.13, 0.24, 0.035), (0.24, 0.25, 0.05)))); p.inputs['Roughness'].default_value = 0.6
    bm = pbr(b, (0.12, 0.08, 0.05), 0.9, scale=6, vary=0.4)
    for _ in range(3):
        V, F, M = [], [], []
        def tube(a, c, r0, r1, n=7):
            i = len(V)
            for (x, y, z), r in ((a, r0), (c, r1)): V.extend((x + r * math.cos(k / n * math.tau), y + r * math.sin(k / n * math.tau), z) for k in range(n))
            F.extend((i + k, i + (k + 1) % n, i + n + (k + 1) % n, i + n + k) for k in range(n)); M.extend([1] * n)
        tube((0, 0, 0), (0.01, 0, 0.45), 0.03, 0.018); cl = []
        for k in range(16):
            a = rnd.uniform(0, 6.28); h = rnd.uniform(0.42, 0.95); w = 0.3 * math.sin(math.pi * min(1, (h - 0.3) / 0.75)) ** 0.7 * rnd.uniform(0.5, 1); c = (w * math.cos(a), w * math.sin(a), h)
            tube((0.01, 0, rnd.uniform(0.3, 0.5)), c, 0.01, 0.004, 5); cl.append((c, rnd.uniform(0.09, 0.15)))
        for (cx, cy, cz), R in cl:
            for _ in range(420):
                u = [rnd.gauss(0, 1) for _ in range(3)]; l = math.sqrt(sum(q * q for q in u)); q = R * rnd.random() ** 0.35 / l
                x, y, z = cx + u[0] * q, cy + u[1] * q, cz + u[2] * q * 0.8; e = rnd.uniform(0.018, 0.03); a, t = rnd.uniform(0, 6.28), rnd.uniform(-1, 1)
                A = (e * math.cos(a), e * math.sin(a), e * t * .5); B_ = (-e * .6 * math.sin(a), e * .6 * math.cos(a), e * .5); i = len(V)
                V += [(x + A[0], y + A[1], z + A[2]), (x + B_[0], y + B_[1], z + B_[2]), (x - A[0], y - A[1], z - A[2]), (x - B_[0], y - B_[1], z - B_[2])]; F.append((i, i + 1, i + 2, i + 3)); M.append(0)
        me = bpy.data.meshes.new('tree'); me.from_pydata(V, [], F); me.materials.append(lm); me.materials.append(bm); me.polygons.foreach_set('material_index', M); kinds.append(me)
    for x, y, h in spots:
        o = bpy.data.objects.new('tree', rnd.choice(kinds)); bpy.context.collection.objects.link(o); o.location = (x, y, 0); o.scale = (h * rnd.uniform(.9, 1.2), h * rnd.uniform(.9, 1.2), h); o.rotation_euler[2] = rnd.uniform(0, 6.28)


GOLD = dict(d=(-0.85, -0.3, 0.42), col=(1.0, 0.72, 0.42))


def field(b, v):
    """夕方の校庭（単位 m）。草・校舎・木・人物・1円玉の柱"""
    import detail3d
    from scene3d import person
    start(b, 0.1); env(b, (0.12, 0.27, 0.62), (0.92, 0.66, 0.45), GOLD['d'], (1, 0.8, 0.5), 5.0, cloud=0.55, strength=0.85, cloud_col=(1.0, 0.84, 0.72))
    m, g, p = mat(b, 'soil'); q = g.new('NewGeometry').outputs['Position']
    g.put(p.inputs['Base Color'], g.mix(g.noise(q, 0.35, 5), (0.045, 0.085, 0.018), (0.15, 0.2, 0.05))); p.inputs['Roughness'].default_value = 0.95
    b.box((0, 2500, -0.05), (6000, 6000, 0.05), m)
    tr = pbr(b, (0.42, 0.17, 0.09), 0.9, scale=0.4, vary=0.2)
    o = b.cyl((0, 90, 0.01), 75, 0.02, tr, verts=96); o.scale[1] = 0.62; o = b.cyl((0, 90, 0.02), 63, 0.02, m, verts=96); o.scale[1] = 0.55
    detail3d.school(b, 0, 200, 120, 20, 18); rnd = random.Random(7)
    if v.get('mina'):
        mx, my = v.get('mina_at', [0, 0]); b.group('mina', (mx, my, 0)); person(b, (mx, my, 0), MINT, v['mina'], rz=math.radians(v.get('mina_rz', 180)))
        if v['mina'] == 'sit': b.ball((mx, my - 0.02, 0.2), 0.34, pbr(b, (0.3, 0.29, 0.27), 0.85, scale=4, vary=0.3, bump=0.5, dist=0.03), scale=(1.1, 0.9, 0.78))
        b.end()
    if v.get('stack'): stack(b, v['stack'])
    if v.get('strand'): import real_scenes; real_scenes.strand(b, v)
    enhance(b); sun(b, GOLD['d'], 7.0, GOLD['col'])
    cam = _cam(b, v, ((4, -9, 2.2), (0, 2, 1.0), 28), {}, dof=v.get('dof', 0))
    spots = {tuple(v.get('mina_at', [0, 0]))}
    cm = v.get('anim', {}).get('cam', {})
    for a in cm.get('loc', [b.cam.location]):
        mx, my = v.get('mina_at', [0, 0]); spots |= {(a[0], a[1]), ((a[0] + mx) / 2, (a[1] + my) / 2)}
    grass(b, spots, 5)
    trees(b, [(rnd.choice([-1, 1]) * rnd.uniform(66, 140), rnd.uniform(20, 225), rnd.uniform(8, 14)) for _ in range(46)] + [(-58 + i * 9 + rnd.uniform(-2, 2), 226, rnd.uniform(19, 27)) for i in range(14)]
          + [(-54 + i * 13.5, 196.5, rnd.uniform(3.2, 4.4)) for i in range(9) if abs(-54 + i * 13.5 - v.get('stack', [99])[0]) > 6])
    x, y = v.get('mina_at', [0, 0]); haze(b, 1800, (0.95, 0.68, 0.46), 0.8); dust(b, (x, y, 1.2), (6, 5, 2.4), 60, 0.006, (1, 0.8, 0.5), 5, (0.25, 0.05, 0.1))


def tower(b):
    """東京スカイツリー（高さ634m・展望台350mと450m）の簡単な模型：骨組みの網目つき"""
    st = pbr(b, (0.62, 0.68, 0.74), 0.4, metal=0.5, scale=0.05); gl = pbr(b, (0.3, 0.38, 0.46), 0.15, metal=0.7, scale=0.05, emit=0.25)
    b.group('skytree', (0, 0, 0))
    b.cone((0, 0, 175), 11, 6, 350, st, verts=24); prev = None
    for k in range(0, 24):      # 三角→円にすぼまる外がわの骨組み
        z = k * 15.2; r = 34 - (34 - 11) * (z / 350) ** 0.7 if z else 34
        ring = [(r * math.cos(i / 12 * math.tau + (k % 2) * math.pi / 12), r * math.sin(i / 12 * math.tau + (k % 2) * math.pi / 12), z) for i in range(12)]
        if prev:
            for i in range(12):
                for j in ((i, i - 1) if k % 2 else (i, (i + 1) % 12)): _bar(b, prev[i], ring[j], 0.8, st)
        prev = ring
    b.cone((0, 0, 353), 13, 23, 22, gl, verts=48); b.cyl((0, 0, 368), 22, 8, st, verts=48); b.cyl((0, 0, 405), 8.5, 90, st, verts=32)
    b.cone((0, 0, 450), 12, 16, 16, gl, verts=48); b.cyl((0, 0, 475), 7, 40, st, verts=32); b.cone((0, 0, 564), 5, 1.6, 140, st, verts=24)
    for z in (366, 458): b.cyl((0, 0, z), 23.4 if z < 400 else 16.4, 1.6, glow_mat(b, (0.5, 0.75, 1), 5), verts=48)
    b.end(); b.group('skytree_top', (0, 0, 634)); b.end()


def _bar(b, a, c, r, m):
    from mathutils import Vector
    A, C = Vector(a), Vector(c); d = C - A; bpy = b.bpy
    me = getattr(b, '_barme', None)
    if me is None or me[0] is not m:
        bpy.ops.mesh.primitive_cylinder_add(radius=1, depth=1, vertices=6); o = bpy.context.object; o.data.materials.append(m); b._barme = me = (m, o.data); bpy.data.objects.remove(o)
    o = bpy.data.objects.new('bar', me[1]); bpy.context.collection.objects.link(o); o.location = (A + C) / 2; o.scale = (r, r, d.length); o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    if b.parent is not None: o.parent = b.parent


def facade(b, col, seed):
    """ビルの窓：明かりのついた部屋と、暗く空を映すガラス"""
    m, g, p = mat(b, 'bld'); s = g.xyz(g.new('NewGeometry').outputs['Position']); u = g.math('DIVIDE', g.math('ADD', s[0], s[1]), 4.0); w = g.math('DIVIDE', s[2], 4.0)
    a = g.math('MULTIPLY', g.math('GREATER_THAN', g.math('FRACT', u), 0.35), g.math('GREATER_THAN', g.math('FRACT', w), 0.45))
    up = g.math('LESS_THAN', g.math('ABSOLUTE', g.xyz(g.new('NewGeometry').outputs['Normal'])[2]), 0.5); a = g.math('MULTIPLY', a, up)
    wn = g.new('TexWhiteNoise', noise_dimensions='3D'); g.put(wn.inputs['Vector'], g.vec(g.math('FLOOR', u), g.math('FLOOR', w), float(seed)))
    lit = g.math('MULTIPLY', a, g.math('GREATER_THAN', wn.outputs['Value'], 0.84))
    g.put(p.inputs['Base Color'], g.mix(a, col, (0.05, 0.07, 0.1))); g.put(p.inputs['Roughness'], g.math('SUBTRACT', 0.8, g.math('MULTIPLY', a, 0.65)))
    p.inputs['Emission Color'].default_value = (1, 0.66, 0.32, 1); g.put(p.inputs['Emission Strength'], g.math('MULTIPLY', lit, 2.2)); return m


def skyline(b, v):
    """夕暮れの街とスカイツリー（634m）、富士山（3,776m）。単位 m"""
    from mathutils import noise as mn, Vector
    fuji_cut = bool(v.get('level')); start(b, 0.25); d = (-0.8, 0.55, 0.22) if not fuji_cut else (-0.8, -0.35, 0.34)
    if fuji_cut: env(b, (0.06, 0.18, 0.55), (0.95, 0.68, 0.55), d, (1, 0.8, 0.6), 3.0, cloud=0.25, strength=1.0, cloud_col=(1.0, 0.85, 0.8), ground=(0.6, 0.5, 0.52))
    else: env(b, (0.10, 0.17, 0.42), (0.98, 0.52, 0.3), d, (1, 0.72, 0.4), 5.0, cloud=0.6, strength=0.8, cloud_col=(1.0, 0.6, 0.45), ground=(0.75, 0.42, 0.3))
    m, g, p = mat(b, 'land'); q = g.new('NewGeometry').outputs['Position']
    g.put(p.inputs['Base Color'], g.mix(g.noise(q, 0.0012, 8), (0.02, 0.04, 0.022), (0.09, 0.1, 0.05)) if fuji_cut else g.mix(g.noise(q, 0.02, 4), (0.06, 0.06, 0.07), (0.13, 0.12, 0.12)))
    b.box((0, 20000, -1), (80000, 80000, 1), m)
    if not fuji_cut:
        riv = lambda y: -190 + 120 * math.sin(y / 700.0)           # 川：街の光と空を映す
        wm, wg, wp = mat(b, 'water'); wp.inputs['Base Color'].default_value = (0.01, 0.02, 0.03, 1); wp.inputs['Roughness'].default_value = 0.05
        wg.put(wp.inputs['Normal'], wg.bump(wg.noise(wg.new('NewGeometry').outputs['Position'], 0.05, 4), 0.12, 2.0))
        V, F = [], []
        for i in range(60): y = -1800 + i * 90; V += [(riv(y) - 62, y, 0.4), (riv(y) + 62, y, 0.4)]; F += [(2 * i - 2, 2 * i - 1, 2 * i + 1, 2 * i)] if i else []
        me = b.bpy.data.meshes.new('riv'); me.from_pydata(V, [], F); me.materials.append(wm); b.bpy.context.collection.objects.link(b.bpy.data.objects.new('riv', me))
        tower(b)
    fy = 26000; R = 5600; V, F = [], []; nr, na = 110, 320       # 富士山：すそ野が広がる形＋尾根のひだ（横はばは縮めて表示）
    for i in range(nr + 1):
        k = i / nr; r = R * (1 - k) + 210 * k; base = 3776 * k ** 1.75
        for j in range(na):
            a = j / na * math.tau; cx, cy = math.cos(a), math.sin(a)
            rid = mn.fractal(Vector((cx * 7, cy * 7, k * 1.3)), 0.8, 2.1, 6) * 210 * math.sin(math.pi * min(1, k * 1.02)) ** 0.6 if 0 < k < 0.985 else 0
            V.append((r * cx, fy + r * cy, base + rid * (1 - k * 0.55)))
        if i: F += [((i - 1) * na + j, (i - 1) * na + (j + 1) % na, i * na + (j + 1) % na, i * na + j) for j in range(na)]
    V.append((0, fy, 3690)); c = len(V) - 1; F += [(nr * na + j, nr * na + (j + 1) % na, c) for j in range(na)]
    me = b.bpy.data.meshes.new('fuji'); me.from_pydata(V, [], F); me.shade_smooth()
    m, g, p = mat(b, 'fujim'); q = g.new('NewGeometry').outputs['Position']; z = g.xyz(q)[2]
    e = g.math('ADD', z, g.math('MULTIPLY', g.math('SUBTRACT', g.noise(q, 0.0016, 8, 0.65), 0.5), 2600.0))
    f = g.math('DIVIDE', g.math('SUBTRACT', e, 2350.0), 260.0, True); g.put(p.inputs['Base Color'], g.mix(f, g.mix(g.noise(q, 0.004, 6), (0.035, 0.045, 0.06), (0.10, 0.085, 0.08)), (0.9, 0.92, 0.97)))
    p.inputs['Roughness'].default_value = 0.8; g.put(p.inputs['Normal'], g.bump(g.noise(q, 0.006, 8), 0.8, 60.0)); me.materials.append(m)
    b.bpy.context.collection.objects.link(b.bpy.data.objects.new('fujiobj', me)); b.group('fuji', (0, fy, 3776)); b.end()
    if v.get('stack'): stack(b, v['stack'], 8.0)
    if v.get('strand'): import real_scenes; real_scenes.strand(b, v)
    if v.get('level'): sx, sy = v['stack'][:2]; _bar(b, (sx, sy, 3776), (0, fy, 3776), 11, glow_mat(b, (1.0, 0.7, 0.25), 4))
    if fuji_cut:
        sun(b, d, 6.5, (1, 0.72, 0.5)); haze(b, 95000, (0.75, 0.62, 0.68), 0.8, top=3000)
        bpy = b.bpy; rnd = random.Random(3)      # 雲海：ふもとにたまる雲
        cm, g, p = mat(b, 'cloudsea'); q = g.new('NewGeometry').outputs['Position']; p.inputs['Base Color'].default_value = (1, 0.88, 0.8, 1); p.inputs['Roughness'].default_value = 1
        s = g.xyz(q); f = g.ramp(g.noise(g.vec(s[0], g.math('MULTIPLY', s[1], 0.5), 0.0), 0.00045, 9, 0.6), (0.44, (0, 0, 0)), (0.62, (0.92, 0.92, 0.92))); g.put(p.inputs['Alpha'], f); g.put(p.inputs['Normal'], g.bump(g.noise(q, 0.0009, 8), 1.0, 300.0))
        b.box((0, 14000, 620), (60000, 60000, 1), cm)      # カメラの手前まで敷く（切れ目が画面下に見えるため）
    else:
        rnd = random.Random(11); fm = [facade(b, c, i) for i, c in enumerate([(0.42, 0.4, 0.4), (0.3, 0.32, 0.36), (0.5, 0.42, 0.34), (0.24, 0.24, 0.27)])]
        cube = [None] * 4; bpy = b.bpy
        for k in range(4):
            bpy.ops.mesh.primitive_cube_add(size=1); o = bpy.context.object; o.data.materials.append(fm[k]); cube[k] = o.data; bpy.data.objects.remove(o)
        sx, sy = v.get('stack', [9e9, 0])[:2]
        for gx in range(-46, 47):
            for gy in range(-26, 74):
                x, y = gx * 44 + rnd.uniform(-7, 7), gy * 44 + rnd.uniform(-7, 7)
                if abs(x) < 70 and abs(y) < 70 or abs(x - sx) < 34 and abs(y - sy) < 34 or abs(x - riv(y)) < 86 or rnd.random() < 0.08: continue
                far = min(1.0, math.hypot(x, y) / 1500); h = rnd.choice([10, 13, 16, 20, 26, 34]) * (1.9 if rnd.random() < 0.1 else 1)
                o = bpy.data.objects.new('bd', cube[rnd.randrange(4)]); bpy.context.collection.objects.link(o); o.location = (x, y, h / 2); o.scale = (rnd.uniform(18, 32), rnd.uniform(18, 32), h)
        sun(b, d, 4.2, (1, 0.62, 0.36)); haze(b, 9000, (0.95, 0.52, 0.36), 0.7, top=900)
    _cam(b, v, ((-900, -1500, 120), (-170, 0, 620), 26), {'tree': ((-900, -1500, 320), (-190, 0, 640), 26), 'fuji': ((-2600, 9000, 300), (-2600, 26000, 2600), 42)})
    b.cam.data.clip_end = 2e5; b.cam.data.clip_start = 1.0


def earth(b, v):
    """本物の海岸線の地球（半径10＝6,371km）。北極の位置（+Z）に日本が来るよう回してある。大気の光る縁＝高さ100km"""
    bpy = b.bpy; start(b, 0.1); w = b.sc.world.node_tree; g = G(w); bg = w.nodes['Background']; d = g.new('TexCoord').outputs['Generated']
    vo = g.new('TexVoronoi'); g.put(vo.inputs['Vector'], d); vo.inputs['Scale'].default_value = 90      # 星：1区画に1つ、明るさはばらばら
    st = g.math('MULTIPLY', g.math('LESS_THAN', vo.outputs['Distance'], 0.07), g.math('POWER', g.xyz(vo.outputs['Color'])[0], 5.0)); mw = g.ramp(g.noise(d, 2.2, 8, 0.65), (0.45, (0, 0, 0)), (0.85, (0.035, 0.04, 0.09)))   # 星と天の川
    n = g.new('MixRGB', blend_type='ADD'); n.inputs[0].default_value = 1; g.put(n.inputs[1], mw); g.put(n.inputs[2], g.math('MULTIPLY', st, 3.0)); g.put(bg.inputs[0], n.outputs[0]); bg.inputs[1].default_value = 1.0
    def ball(r, name):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=384, ring_count=192); o = bpy.context.object; bpy.ops.object.shade_smooth(); o.name = name; o.parent = b.parent; return o
    b.group('planet', (0, 0, 0))
    m, g, p = mat(b, 'earth'); co = g.new('TexCoord').outputs['Object']
    def turned():
        r0 = g.new('VectorRotate', rotation_type='Z_AXIS'); g.put(r0.inputs['Vector'], co); r0.inputs['Angle'].default_value = math.pi / 2      # 奥（+Y）を北に
        r1 = g.new('VectorRotate', rotation_type='Y_AXIS'); g.put(r1.inputs['Vector'], r0.outputs[0]); r1.inputs['Angle'].default_value = math.radians(LAT_TURN)
        r2 = g.new('VectorRotate', rotation_type='Z_AXIS'); g.put(r2.inputs['Vector'], r1.outputs[0]); r2.inputs['Angle'].default_value = math.radians(LON_TURN)
        q = g.xyz(r2.outputs[0]); return g.vec(q[0], g.math('MULTIPLY', q[1], -1.0), q[2])      # 外から見る地球なので左右を戻す
    t = g.new('TexEnvironment', interpolation='Linear'); t.image = bpy.data.images.load(os.path.join(ASSETS, 'earth_land.png'), check_existing=True); t.image.colorspace_settings.name = 'Non-Color'; g.put(t.inputs[0], turned())
    land = g.ramp(t.outputs[0], (0.35, (0, 0, 0)), (0.65, (1, 1, 1))); n1 = g.noise(co, 1.6, 9, 0.62); n2 = g.noise(co, 9, 8, 0.6)
    lc = g.mix(g.ramp(n1, (0.4, (0, 0, 0)), (0.62, (1, 1, 1))), (0.05, 0.12, 0.03), (0.26, 0.2, 0.1)); lc = g.mix(g.math('MULTIPLY', n2, 0.6), lc, (0.02, 0.06, 0.02))
    oc = g.mix(g.noise(co, 0.8, 5), (0.004, 0.025, 0.09), (0.01, 0.07, 0.17)); g.put(p.inputs['Base Color'], g.mix(land, oc, lc))
    g.put(p.inputs['Roughness'], g.math('ADD', g.math('MULTIPLY', land, 0.5), 0.42)); p.inputs['Specular IOR Level'].default_value = 0.1; g.put(p.inputs['Normal'], g.bump(g.math('MULTIPLY', land, g.noise(co, 14, 8, 0.65)), 0.5, 0.05))
    ball(10, 'earthb').data.materials.append(m)
    m, g, p = mat(b, 'clouds'); co = g.new('TexCoord').outputs['Object']; p.inputs['Base Color'].default_value = (1, 1, 1, 1); p.inputs['Roughness'].default_value = 1
    f = g.math('MULTIPLY', g.noise(co, 0.75, 9, 0.62, 0.8), g.math('ADD', g.noise(co, 5.0, 8, 0.62, 0.5), 0.5)); g.put(p.inputs['Alpha'], g.ramp(f, (0.54, (0, 0, 0)), (0.78, (0.85, 0.85, 0.85)))); g.put(p.inputs['Normal'], g.bump(g.noise(co, 6, 8, 0.62), 0.5, 0.04))
    ball(10.016, 'cloudb').data.materials.append(m); b.end()
    m, g, p = mat(b, 'atm'); g.N.remove(p); lw = g.new('LayerWeight'); lw.inputs[0].default_value = 0.5      # 大気：地平線ほど青く光る
    k = g.math('POWER', lw.outputs['Facing'], 7.0); e = g.new('Emission'); e.inputs[0].default_value = (0.2, 0.48, 1, 1)
    dt = g.new('VectorMath', operation='DOT_PRODUCT'); g.put(dt.inputs[0], g.new('NewGeometry').outputs['Normal']); S = tuple(v.get('sundir', (-0.62, 0.35, 0.7))); dt.inputs[1].default_value = S
    g.put(e.inputs[1], g.math('MULTIPLY', g.math('MULTIPLY', k, 1.5), g.math('ADD', dt.outputs['Value'], 0.25, True)))
    ad = g.new('AddShader'); g.L.new(g.new('BsdfTransparent').outputs[0], ad.inputs[0]); g.L.new(e.outputs[0], ad.inputs[1]); g.L.new(ad.outputs[0], g.N['Material Output'].inputs['Surface'])
    a = ball(10.157 if v.get('spike') is not None else 10.3, 'atmb'); a.parent = None; a.data.materials.append(m); a.visible_shadow = a.visible_glossy = a.visible_diffuse = False
    if v.get('cut'): _cut(b)
    sun(b, S, 5.0, (1, 0.95, 0.88), 0.01); b.auto_objs['planet'] = {'spin': 0 if v.get('cut') else 3, 'ease': 'linear'}
    if v.get('cut') and v.get('fall') is not None:      # 穴と、落ちていく人（光る点）
        z0, z1 = v['fall']; b.group('me', (0, -0.12, z0)); b.ball((0, -0.12, z0), 0.2, glow_mat(b, (0.02, 0.62, 0.42), 1.5), subdiv=3); b.ball((0, 0.16, z0), 0.27, glow_mat(b, (0.01, 0.01, 0.01), 0.2), subdiv=3); b.end()
        b.auto_objs['me'] = {'loc': [(0, -0.12, z0), (0, -0.12, z1)], 'ease': v.get('fall_ease', 'inout')}
    if v.get('parallels'): import real_scenes; real_scenes.parallels(b, v)
    if v.get('sundir'): area(b, (-14, -16, 34), (0, 0, 8), 26, 9500, (0.42, 0.56, 1.0))      # 夜の側も、うっすら見える
    if v.get('wrap'): import real_scenes; real_scenes.wrap(b, v)
    if v.get('spike') is not None:
        h = float(v['spike']) / 637.1; b.group('spike', (0, 0, 9.995)); r = 0.012 if h > 0.05 else 0.004
        b.cyl((0, 0, 9.995 + h / 2), r, h + 0.01, glow_mat(b, (1.0, 0.62, 0.2), 5), verts=24); b.end()
    _cam(b, v, ((0, -38, 6), (0, 0, 2), 50), {'limb': ((0, -1.0, 10.1), (0, 0, 10.02), 30), 'far': ((0, -4.2, 10.75), (0, 0, 10.0), 30)})


def _cut(b):
    """地球を縦に半分に切って、中（マントル・外核・内核）を見せる。手前（-Y）側を外す"""
    import bmesh
    bpy = b.bpy
    for n in ('earthb', 'cloudb', 'atmb'):
        o = next(o for o in bpy.data.objects if o.name.split('.')[0] == n); bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 0), plane_no=(0, 1, 0), clear_inner=True); bm.to_mesh(o.data); bm.free()
    m, g, p = mat(b, 'core'); q = g.new('TexCoord').outputs['Object']; ln = g.new('VectorMath', operation='LENGTH'); g.put(ln.inputs[0], q); r = g.math('DIVIDE', ln.outputs['Value'], 10.0)
    n = g.noise(q, 0.55, 9, 0.62, 1.4); w = g.math('ADD', r, g.math('MULTIPLY', g.math('SUBTRACT', n, 0.5), 0.05)); n2 = g.noise(q, 1.6, 8, 0.65, 2.0)
    col = g.ramp(w, (0.0, (1.0, 0.86, 0.5)), (0.185, (1.0, 0.74, 0.32)), (0.2, (1.0, 0.4, 0.07)), (0.53, (0.9, 0.2, 0.025)), (0.55, (0.36, 0.05, 0.014)), (0.95, (0.13, 0.032, 0.014)), (0.985, (0.16, 0.09, 0.05)))
    col = g.mix(g.math('MULTIPLY', n2, 0.55), col, (0.03, 0.005, 0.002), 'MULTIPLY'); g.put(p.inputs['Base Color'], col); p.inputs['Roughness'].default_value = 0.7
    g.put(p.inputs['Emission Color'], col); g.put(p.inputs['Emission Strength'], g.ramp(w, (0.0, (3.2,) * 3), (0.19, (2.6,) * 3), (0.21, (1.7,) * 3), (0.53, (1.2,) * 3), (0.56, (0.55,) * 3), (0.97, (0.22,) * 3))); m.cycles.emission_sampling = 'NONE'
    g.put(p.inputs['Normal'], g.bump(n2, 0.5, 0.12))
    V = [(0, 0, 0)]; F = []; na, nr = 256, 24
    for i in range(1, nr + 1):
        for j in range(na): a = j / na * math.tau; V.append((10 * i / nr * math.cos(a), 0, 10 * i / nr * math.sin(a)))
    F = [(0, 1 + (j + 1) % na, 1 + j) for j in range(na)] + [(1 + (i - 1) * na + j, 1 + (i - 1) * na + (j + 1) % na, 1 + i * na + (j + 1) % na, 1 + i * na + j) for i in range(1, nr) for j in range(na)]
    me = bpy.data.meshes.new('disk'); me.from_pydata(V, [], F); me.materials.append(m); bpy.context.collection.objects.link(bpy.data.objects.new('disk', me))
    b.box((0, -0.02, 0), (0.07, 0.02, 10), (0.01, 0.006, 0.005))      # まっすぐな穴
    area(b, (-9, -22, 16), (0, 0, 0), 14, 2600, (0.75, 0.86, 1.0))


LAT_TURN, LON_TURN = 54.6, 138.7      # 日本（北緯35.4・東経138.7＝富士山）を +Z へ


def _cam(b, v, default, cams, dof=0, unit=1.0):
    c = v.get('cam'); c = c if isinstance(c, list) else cams.get(c, default); b.camera(tuple(c[0]), tuple(c[1]), c[2] if len(c) > 2 else 35)
    if isinstance(v.get('dof'), (int, float)): dof = v['dof']
    if dof:      # ピントの外をぼかす（unit：1単位が何mか）
        d = b.cam.data.dof; d.use_dof = True; d.focus_object = b.tags.get(v.get('focus')) or b.cam_t; d.aperture_fstop = dof * (unit if unit < 1 else 1) * v.get('dof_k', 1.0)


SCENES = {'desk': desk, 'field': field, 'skyline': skyline, 'earth': earth}


def _more():      # 題材ごとの場面（別ファイル。互いに読み込むので最後に登録する）
    import real_scenes
    for k, f in real_scenes.SCENES.items(): SCENES.setdefault(k, f)


def dress(b):
    """専用の場面がないとき：普通の場面に、やわらかい影・材質のむら・AgX を足す"""
    sc = b.sc; sc.render.resolution_x, sc.render.resolution_y = RES; sc.cycles.samples = SAMPLES; sc.render.use_persistent_data = True
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.view_settings.exposure = -0.9
    enhance(b); b.auto_objs = {}


# ---------------- 仕上げ（ブルーム・色） ----------------
def post(path):
    import numpy as np
    from PIL import Image, ImageFilter
    im = Image.open(path).convert('RGB'); a = np.asarray(im, np.float32) / 255; w, h = im.size
    lum = a.max(2, keepdims=True); hot = a * np.clip((lum - 0.72) / 0.28, 0, 1); s = Image.fromarray((hot * 255).astype(np.uint8)).resize((w // 4, h // 4), Image.BILINEAR)
    glow = sum(np.asarray(s.filter(ImageFilter.GaussianBlur(r)).resize((w, h), Image.BILINEAR), np.float32) / 255 * k for r, k in ((3, 0.28), (10, 0.26), (28, 0.22)))
    a = 1 - (1 - a) * (1 - np.clip(glow, 0, 1))
    y = a.mean(2, keepdims=True); a = a + (1 - y) ** 3 * np.array([-0.012, 0.0, 0.022], np.float32) + y ** 2 * np.array([0.02, 0.006, -0.02], np.float32)      # 影は青く・光は暖かく
    y = a.mean(2, keepdims=True); a = y + (a - y) * 1.12
    Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(path)
