"""3D の場面素材を Blender（bpy、Cycles・CPU）で静止画として描く。
もしも型（whatif3d_reel.py）が、場面・カメラ・人物のポーズを指定して呼ぶ。描いた絵はキャッシュして使い回す。

render(spec, path)  spec = {"scene": "bedroom", "cam": "clock", "mina": "lie", "lit": 0.0, ...}
scene: bedroom / house / street / city / nature / earth
人物は「しんりラボ」のピクトグラム型（顔なし・色で見分ける）を3Dにしたもの。

入っていなければ `pip install bpy` を自動で行う（約300MB、30秒ほど）。"""
import os, math, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

RES = (720, 1280)
STYLE = {'name': 'smooth', 'hq': False, 'detail': False, 'pixel': False, 'real': False}  # hq：spec['hq']=True で高画質（光・空・地面のむら・線の強弱）。既存の動画は変わらない／ spec['style']：smooth（従来）/ lowpoly（ローポリ）/ lowline（ローポリ＋輪郭線）
VERSION = 6  # 見た目を変えたら上げる（キャッシュの作り直し）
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
        self.bpy = _bpy(); self.mats = {}; self.parent = None; self.tags = {}

    def group(self, name, loc=(0, 0, 0)):
        """ここから end() までに作る物を、名前つきの親（空オブジェクト）にまとめる＝アニメで動かせる"""
        self.bpy.ops.object.empty_add(location=loc); e = self.bpy.context.object; e.name = name
        self.tags[name] = e; self.parent = e; return e

    def end(self):
        self.parent = None

    def reset(self, sky=(0.75, 0.83, 0.95), sky_strength=0.9):
        bpy = self.bpy
        bpy.ops.wm.read_factory_settings(use_empty=True); self.mats = {}; self.parent = None; self.tags = {}; self._lsd = None
        sc = bpy.context.scene
        sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = SAMPLES
        sc.cycles.use_denoising = True; sc.cycles.max_bounces = 4
        sc.render.resolution_x, sc.render.resolution_y = RES
        sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'  # 色を鮮やかに（アニメ調）
        sc.view_settings.exposure = 0.0
        if STYLE['name'] != 'smooth':  # ローポリ：面がはっきり出る分、サンプル少なめでもきれい＝軽い
            sc.cycles.samples = 4; sc.cycles.max_bounces = 2; sc.render.resolution_x, sc.render.resolution_y = (1080, 1920)  # 投稿サイズのまま描く（12/21 オーナー：解像度が低く見える）
        if STYLE['name'] == 'lowline':  # 輪郭線（Freestyle）
            sc.render.use_freestyle = True; sc.render.line_thickness_mode = 'ABSOLUTE'; sc.render.line_thickness = 1.4 if STYLE.get('detail') else 2.2
            fs = bpy.context.view_layer.freestyle_settings
            ls = fs.linesets[0] if len(fs.linesets) else fs.linesets.new('l'); ls.select_by_visibility = True
            if ls.linestyle is None: ls.linestyle = bpy.data.linestyles.new('ls')
            ls.select_silhouette = True; ls.select_border = True; ls.select_crease = False
            ls.linestyle.color = (0.12, 0.1, 0.16)
        w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
        bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (*sky, 1); bg.inputs[1].default_value = sky_strength
        self.sc = sc
        if STYLE.get('hq'): self._hq(sky, sky_strength)

    def _hq(self, sky, sky_strength):
        """高画質：ノイズを減らす・色に深み・地平線がかすむ空・遠くの輪郭線は細く"""
        bpy = self.bpy; sc = self.sc
        sc.cycles.samples = 12; sc.cycles.max_bounces = 3; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
        sc.view_settings.look = 'Medium High Contrast'; sc.view_settings.exposure = -0.2
        sc.cycles.use_fast_gi = True; sc.world.light_settings.ao_factor = 1.0; sc.world.light_settings.distance = 0.6  # すみ・接地面に影（AO）
        if STYLE['name'] == 'lowline':
            ls = bpy.context.view_layer.freestyle_settings.linesets[0].linestyle
            md = ls.thickness_modifiers.new('d', 'DISTANCE_FROM_CAMERA'); md.mapping = 'LINEAR'; md.blend = 'MULTIPLY'
            md.range_min, md.range_max = 0.0, 1.0; md.value_min, md.value_max = 1.25, 0.45; self._lsd = md
        if max(sky) > 0.2:  # 昼の空：カメラに映る空だけ、地平線は白っぽく・上は濃く（照明は今まで通り）
            nt = sc.world.node_tree; N = nt.nodes; L = nt.links; bg = N['Background']; out = N['World Output']
            tc = N.new('ShaderNodeTexCoord'); sp = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Generated'], sp.inputs[0])
            cr = N.new('ShaderNodeValToRGB'); L.new(sp.outputs['Z'], cr.inputs[0]); e = cr.color_ramp
            hz = tuple(min(1, c * 0.55 + 0.45) for c in sky); zn = tuple(c * 0.75 for c in sky)
            e.elements[0].position = 0.0; e.elements[0].color = (*hz, 1); e.elements[1].position = 0.45; e.elements[1].color = (*zn, 1)
            b2 = N.new('ShaderNodeBackground'); L.new(cr.outputs[0], b2.inputs[0]); b2.inputs[1].default_value = max(0.9, sky_strength * 1.6)
            lp = N.new('ShaderNodeLightPath'); mx = N.new('ShaderNodeMixShader')
            L.new(lp.outputs['Is Camera Ray'], mx.inputs[0]); L.new(bg.outputs[0], mx.inputs[1]); L.new(b2.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], out.inputs[0])

    def vary(self, col, scale, amt=0.18, force=False):
        """高画質：地面などの大きな面に、色のむら（芝生のはげ・まだら）をつける。hq でなければ普通の色"""
        if not (STYLE.get('hq') or force): return col
        m = self.mat(tuple(col)).copy(); nt = m.node_tree; N = nt.nodes; L = nt.links; p = N['Principled BSDF']
        g = N.new('ShaderNodeNewGeometry'); nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale; nz.inputs['Detail'].default_value = 3
        L.new(g.outputs['Position'], nz.inputs['Vector']); cr = N.new('ShaderNodeValToRGB'); L.new(nz.outputs['Fac'], cr.inputs[0])
        c = p.inputs['Base Color'].default_value
        cr.color_ramp.elements[0].position = 0.35; cr.color_ramp.elements[0].color = (c[0] * (1 - amt), c[1] * (1 - amt), c[2] * (1 - amt), 1)
        cr.color_ramp.elements[1].position = 0.65; cr.color_ramp.elements[1].color = (min(1, c[0] * (1 + amt)), min(1, c[1] * (1 + amt)), min(1, c[2] * (1 + amt * 0.5)), 1)
        L.new(cr.outputs[0], p.inputs['Base Color']); return m

    def mat(self, col, emit=0.0, rough=0.75, metal=0.0):
        if STYLE['name'] != 'smooth':  # ローポリ：少し鮮やかに、つやを消す
            import colorsys
            h_, s_, v_ = colorsys.rgb_to_hsv(*col); col = colorsys.hsv_to_rgb(h_, min(1, s_ * 1.25), min(1, v_ * 1.05)); rough = max(rough, 0.85)
        key = (tuple(round(c, 3) for c in col), emit, rough, metal)
        if key in self.mats: return self.mats[key]
        m = self.bpy.data.materials.new('m'); m.use_nodes = True
        p = m.node_tree.nodes['Principled BSDF']
        p.inputs['Base Color'].default_value = (*col, 1); p.inputs['Roughness'].default_value = rough; p.inputs['Metallic'].default_value = metal
        if emit:
            p.inputs['Emission Color'].default_value = (*col, 1); p.inputs['Emission Strength'].default_value = emit
        self.mats[key] = m; return m

    def _fin(self, o, col, emit=0.0, rough=0.75, smooth=False):
        if self.parent is not None:
            self.bpy.context.view_layer.update()
            o.parent = self.parent; o.matrix_parent_inverse = self.parent.matrix_world.inverted()
        o.data.materials.append(col if not isinstance(col, tuple) and not isinstance(col, list) else self.mat(col, emit, rough))
        if smooth and STYLE['name'] == 'smooth': self.bpy.ops.object.shade_smooth()
        elif smooth and STYLE.get('detail'): self.bpy.ops.object.shade_smooth_by_angle(angle=0.7)   # 細部モード：丸い物はなめらか
        return o

    def box(self, loc, size, col, rot=(0, 0, 0), emit=0.0, rough=0.75, bevel=0.0):
        bpy = self.bpy; bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot); o = bpy.context.object; o.scale = size
        if bevel:
            md = o.modifiers.new('b', 'BEVEL'); md.width = bevel; md.segments = 3 if STYLE['name'] == 'smooth' else (2 if STYLE.get('detail') else 1)
        return self._fin(o, col, emit, rough)

    def cyl(self, loc, r, depth, col, rot=(0, 0, 0), verts=24, emit=0.0):
        if STYLE.get('detail'): verts = max(verts, 16)
        elif STYLE['name'] != 'smooth': verts = min(verts, 7)
        bpy = self.bpy; bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, location=loc, rotation=rot, vertices=verts)
        return self._fin(bpy.context.object, col, emit, smooth=verts > 12)

    def ball(self, loc, r, col, emit=0.0, scale=(1, 1, 1), subdiv=None):
        bpy = self.bpy
        if STYLE['name'] != 'smooth': bpy.ops.mesh.primitive_ico_sphere_add(radius=r, location=loc, subdivisions=(subdiv or (1 if r < 0.4 else 2)) + (2 if STYLE.get('detail') else 0))
        else: bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=32, ring_count=16)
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
        if STYLE.get('hq'): l.angle = 0.06; l.energy = energy * 1.25   # 影をくっきり・日なたを明るく＝立体感

    def point(self, loc, energy=200, col=(1, 0.9, 0.7), r=0.3):
        self.bpy.ops.object.light_add(type='POINT', location=loc); l = self.bpy.context.object.data; l.energy = energy; l.color = col; l.shadow_soft_size = r

    def camera(self, loc, target, lens=35):
        bpy = self.bpy; bpy.ops.object.camera_add(location=loc); cam = bpy.context.object; cam.data.lens = lens; cam.data.clip_start = 0.002; cam.data.clip_end = max(400.0, 3 * math.dist(loc, target))  # 遠すぎる描画距離は輪郭線のメモリを食う
        bpy.ops.object.empty_add(location=target); t = bpy.context.object
        c = cam.constraints.new('TRACK_TO'); c.target = t; c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'
        self.sc.camera = cam; self.cam = cam; self.cam_t = t
        if getattr(self, '_lsd', None) is not None:  # 注視点より手前は太く、その2倍より遠くは細く
            d = math.dist(loc, target); self._lsd.range_min, self._lsd.range_max = d * 0.5, d * 2.0

    def render(self, path):
        self.sc.render.filepath = path
        self.bpy.ops.render.render(write_still=True)
        if STYLE.get('pixel'):
            import pixel3d; pixel3d.upscale(path)
        if STYLE.get('real'):
            import real3d; real3d.post(path)


# ---------------- 人物（ピクトグラム型を3Dに） ----------------
def person(b, loc, col, pose='stand', rz=0.0, s=1.0):
    """足元 loc、高さ約1.7*s。pose: stand / lie / sit / cheer / ears / stretch / walk / show
    ローポリのときは、人に見える human()（服・髪・顔なし）で描く（2026-12-21 オーナー）"""
    if STYLE.get('detail') and pose != 'lie':  # 細部モード（12/25 オーナー）：顔・指・服のある人物
        import detail3d
        return detail3d.human(b, loc, rz, {'ears': 'stand'}.get(pose, pose), top=col, s=s)
    if STYLE['name'] != 'smooth' and pose != 'lie':
        return human(b, loc, rz, {'ears': 'stand'}.get(pose, pose), top=col, s=s, look='dressed')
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
            'stretch': ((-0.3, 0.0, 2.05), (0.3, 0.0, 2.05)), 'show': ((-0.36, 0.05, 0.72), (0.22, 0.48, 1.12))}[pose]
    for side, hand in zip((-1, 1), arms):
        sh = P(side * 0.2, 0, 1.25); el = P(side * 0.3, 0.05, 1.0 if pose in ('stand', 'walk', 'show') else 1.45)
        if pose == 'show' and side == 1: el = P(0.3, 0.22, 1.02)  # 右手を前に出して、手のひらの物を見せる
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


def earth_mat(b, marble=False):
    """地球の模様（海と陸）。marble=True でビー玉のようなつや"""
    m = b.bpy.data.materials.new('earth'); m.use_nodes = True; nt = m.node_tree; p = nt.nodes['Principled BSDF']
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.6; nz.inputs['Detail'].default_value = 8
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].position = 0.52; ramp.color_ramp.elements[0].color = (0.05, 0.2, 0.55, 1)
    ramp.color_ramp.elements[1].position = 0.54; ramp.color_ramp.elements[1].color = (0.2, 0.45, 0.2, 1)
    nt.links.new(nz.outputs['Fac'], ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'], p.inputs['Base Color'])
    p.inputs['Roughness'].default_value = 0.08 if marble else 0.6
    if marble: p.inputs['Coat Weight'].default_value = 1.0; nt.links.new(ramp.outputs['Color'], p.inputs['Emission Color']); p.inputs['Emission Strength'].default_value = 0.25
    return m


def band_mat(b, cols, scale=6.0):
    """横じまの惑星（木星など）"""
    m = b.bpy.data.materials.new('band'); m.use_nodes = True; nt = m.node_tree; p = nt.nodes['Principled BSDF']
    w = nt.nodes.new('ShaderNodeTexWave'); w.wave_type = 'BANDS'; w.bands_direction = 'Z'; w.inputs['Scale'].default_value = scale
    w.inputs['Distortion'].default_value = 2.0; w.inputs['Detail'].default_value = 2
    ramp = nt.nodes.new('ShaderNodeValToRGB'); el = ramp.color_ramp.elements
    el[0].position = 0.35; el[0].color = (*cols[0], 1); el[1].position = 0.65; el[1].color = (*cols[1], 1)
    nt.links.new(w.outputs['Fac'], ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'], p.inputs['Base Color'])
    p.inputs['Roughness'].default_value = 0.85
    return m


def earth(b, v):
    bpy = b.bpy; b.reset(sky=(0.0, 0.0, 0.01), sky_strength=1.0)
    b.group('planet', (0, 0, 0)); e = b.ball((0, 0, 0), 10, earth_mat(b), subdiv=4); b.end()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=10.157 if v.get('spike') is not None else 10.35, segments=128 if v.get('spike') is not None else 64, ring_count=64 if v.get('spike') is not None else 32); a = bpy.context.object; bpy.ops.object.shade_smooth()  # spike：大気の光る縁＝高さ100km（宇宙の入り口）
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
    if v.get('spike') is not None:  # 北極から上へのびる1円玉の柱（地球の半径10＝6,371km。太さは強調）
        km = float(v['spike']); h = km / 637.1
        b.group('spike', (0, 0, 9.98)); b.cyl((0, 0, 9.98 + (h + 0.02) / 2), 0.02, h + 0.02, (1.0, 0.86, 0.35), verts=8, emit=2.0); b.end()
        b.camera(*{'limb': ((0, -1.0, 10.1), (0, 0, 10.02), 30), 'far': ((0, -4.2, 10.75), (0, 0, 10.0), 30)}[v.get('cam', 'limb')])
        return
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


# ---------------- 材質（ガラス・木目） ----------------
def glass_mat(b, col=(0.85, 0.95, 1.0)):
    m = b.bpy.data.materials.new('glass'); m.use_nodes = True; p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*col, 1); p.inputs['Roughness'].default_value = 0.02
    p.inputs['Transmission Weight'].default_value = 1.0; p.inputs['IOR'].default_value = 1.33
    return m


def wood_mat(b, col=(0.62, 0.42, 0.26), bands=40):
    m = b.bpy.data.materials.new('wood'); m.use_nodes = True; nt = m.node_tree; p = nt.nodes['Principled BSDF']
    wv = nt.nodes.new('ShaderNodeTexWave'); wv.inputs['Scale'].default_value = bands; wv.inputs['Distortion'].default_value = 1.2; wv.inputs['Detail Scale'].default_value = 0.6
    wv.inputs['Detail'].default_value = 3
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (col[0] * 0.75, col[1] * 0.72, col[2] * 0.7, 1); ramp.color_ramp.elements[1].color = (*col, 1)
    nt.links.new(wv.outputs['Fac'], ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'], p.inputs['Base Color'])
    p.inputs['Roughness'].default_value = 0.45
    return m


# ---------------- 生き物 ----------------
def ant(b, loc, rz=0.0, s=1.0, carry=False):
    """ローポリのアリ（体長 約1.6*s）。+y が前。group で包めば動かせる。"""
    x0, y0, z0 = loc; c, sn = math.cos(rz), math.sin(rz); col = (0.13, 0.07, 0.05)
    def P(x, y, z):
        x, y, z = x * s, y * s, z * s
        return (x0 + x * c - y * sn, y0 + x * sn + y * c, z0 + z)
    m = b.mat(col, rough=0.25)
    b.ball(P(0, 0.62, 0.42), 0.2 * s, m, scale=(1, 1.1, 0.95))            # 頭
    b.ball(P(0, 0.2, 0.4), 0.17 * s, m, scale=(0.9, 1.5, 0.9))            # 胸
    b.ball(P(0, -0.45, 0.48), 0.33 * s, m, scale=(0.95, 1.35, 0.9))       # おなか
    for sx in (-1, 1):
        for fy in (0.32, 0.18, 0.04):
            knee = P(sx * 0.38, fy + 0.05, 0.55); foot = P(sx * 0.62, fy + (fy - 0.18) * 1.6, 0.0)
            b.limb(P(sx * 0.08, fy, 0.38), knee, 0.035 * s, col); b.limb(knee, foot, 0.03 * s, col)
        b.limb(P(sx * 0.08, 0.76, 0.55), P(sx * 0.2, 0.95, 0.8), 0.025 * s, col); b.limb(P(sx * 0.2, 0.95, 0.8), P(sx * 0.32, 1.18, 0.62), 0.022 * s, col)
    if carry:
        b.ball(P(0, 1.05, 0.55), 0.32 * s, (0.86, 0.66, 0.38), scale=(1.1, 0.9, 0.8))   # くわえたクッキーのかけら


# ---------------- 場面：キッチン（ふつうの大きさ） ----------------
def kitchen(b, v):
    b.reset(sky=(0.95, 0.9, 0.82), sky_strength=0.6)
    b.box((0, 0, -0.02), (4, 4, 0.02), wood_mat(b, (0.7, 0.52, 0.34), 120))      # 床
    b.box((0, 2.2, 1.5), (4, 0.03, 1.5), (0.93, 0.9, 0.84))                         # 壁
    b.box((-1.6, 2.15, 1.6), (0.6, 0.02, 0.5), (1.0, 0.92, 0.75), emit=2.5)        # 窓
    b.box((-0.6, 1.95, 0.45), (1.2, 0.25, 0.45), (0.85, 0.86, 0.88), bevel=0.02)  # 流し台
    tw = wood_mat(b, (0.6, 0.4, 0.24), 30)
    b.box((0.2, 0.5, 0.72), (0.7, 0.45, 0.025), tw, bevel=0.01)                     # テーブル
    for lx in (-0.42, 0.82):
        for ly in (0.12, 0.88): b.box((lx, ly, 0.36), (0.03, 0.03, 0.36), tw)
    b.cyl((0.0, 0.6, 0.795), 0.045, 0.1, (0.97, 0.97, 0.98))                       # コップ
    b.cyl((0.35, 0.45, 0.748), 0.1, 0.006, (0.98, 0.98, 1.0), verts=40)           # お皿
    b.cyl((0.35, 0.45, 0.757), 0.03, 0.01, (0.82, 0.6, 0.34), verts=24)           # クッキー
    sc = v.get('mina_s', 1.0)
    b.group('mina', (1.25, 0.1, 0.0)); person(b, (1.25, 0.1, 0.0), MINT, v.get('pose', 'stand'), rz=math.radians(155), s=1.0); b.end()
    b.tags['mina'].scale = (sc, sc, sc)
    b.point((0.4, 0.2, 2.4), 150, (1, 0.93, 0.82), 0.8); b.sun((0.9, 0.2, 2.2), 2.0, (1, 0.88, 0.72))
    cams = {'wide': ((-0.9, -3.9, 1.6), (0.7, 0.3, 0.8), 30), 'feet': ((1.6, -0.45, 0.12), (1.25, 0.1, 0.05), 50)}
    b.camera(*cams[v.get('cam', 'wide')])


# ---------------- 場面：テーブルの上（アリの大きさから見た世界、1cm＝3.2） ----------------
def tabletop(b, v):
    night = v.get('night')
    b.reset(sky=(0.3, 0.36, 0.6) if night else (0.95, 0.9, 0.82), sky_strength=0.3 if night else 0.55)
    tw = wood_mat(b, (0.62, 0.42, 0.26), 70)
    b.box((0, 20, -5), (80, 60, 5), tw)                                             # 天板（上面 z=0、手前のふち y=-40）
    b.box((0, 20, -230), (400, 400, 2), wood_mat(b, (0.68, 0.5, 0.33), 200))       # 床（70cm 下）
    b.box((0, 260, 0), (400, 2, 300), (0.93, 0.9, 0.84))                            # 奥の壁
    ck = (0.84, 0.62, 0.36)
    b.cyl((10, 16, 1.6), 9.6, 3.2, ck, verts=64)                                    # クッキー（直径6cm）
    rnd = random.Random(3)
    for _ in range(9):
        a = rnd.uniform(0, 6.28); r = rnd.uniform(1, 7.5)
        b.ball((10 + r * math.cos(a), 16 + r * math.sin(a), 3.2), rnd.uniform(0.7, 1.2), (0.28, 0.16, 0.1), scale=(1, 1, 0.5))
    for _ in range(10):  # かけら
        x, y = rnd.uniform(-7, 4), rnd.uniform(-2, 5)
        if abs(x) < 1.6 and abs(y) < 1.6: x += 3.2  # 人物の足元はあける
        b.box((x, y, 0.3), (rnd.uniform(0.2, 0.6),) * 2 + (0.3,), ck, rot=(0, 0, rnd.uniform(0, 3)), bevel=0.08)
    b.cyl((-26, 52, 15), 13, 30, glass_mat(b, (0.92, 0.97, 1.0)), verts=64)           # コップ（直径8cm）
    b.cyl((-26, 52, 8), 12.6, 15, (0.55, 0.78, 0.95), verts=64)                      # コップの水
    if v.get('crumb_up'):
        b.group('crumb', (0, 0, 2.3)); b.box((0, 0.05, 2.4), (0.9, 0.7, 0.55), ck, rot=(0.2, 0.1, 0.4), bevel=0.15); b.end()
    if v.get('mina', 'stand'):
        mx, my = v.get('mina_at', [0, 0])
        if v.get('mina', 'stand') == 'sit':  # クッキーのかけらに腰かける
            b.box((mx, my - 0.15, 0.25), (0.45, 0.4, 0.25), ck, rot=(0, 0, 0.2), bevel=0.06)
        b.group('mina', (mx, my, 0)); person(b, (mx, my, 0), MINT, v.get('mina', 'stand'), rz=math.radians(v.get('mina_rz', 200))); b.end()
    if v.get('drop'):
        dx, dy, dz = v['drop']
        b.group('drop', (dx, dy, dz)); o = b.ball((dx, dy, dz), 1.1, glass_mat(b), scale=(1, 1, 0.82)); b.end()
    if v.get('ant'):
        ax, ay = v['ant'][:2]; arz = v['ant'][2] if len(v['ant']) > 2 else 90
        b.group('ant', (ax, ay, 0)); ant(b, (ax, ay, 0), math.radians(arz), 1.0, carry=v.get('ant_carry', False)); b.end()
    if night:
        b.point((-20, -15, 30), 14000, (0.65, 0.75, 1.0), 6); b.sun((0.9, 0.3, 2.5), 0.4, (0.6, 0.7, 1.0))
    else:
        b.point((10, -20, 60), 9000, (1, 0.92, 0.8), 8); b.sun((0.85, 0.25, 2.4), 2.2, (1, 0.88, 0.72))
    cams = {'low': ((3.5, -7.5, 1.6), (0, 2, 1.1), 28), 'hero': ((2.2, -4.2, 0.4), (0, 0, 1.4), 24),
            'high': ((6, -14, 9), (2, 6, 0), 30), 'edge': ((2, -52, 6), (0, -38, -4), 30),
            'side': ((14, -70, -10), (0, -41, -10), 32), 'ant': ((-4, -8, 1.4), (1, 1, 0.8), 26)}
    b.camera(*cams[v.get('cam', 'low')])


# ---------------- アニメーション（見せ場のカットを連番で描く） ----------------
def _lerp(a, b_, k):
    if isinstance(a, (list, tuple)): return [x + (y - x) * k for x, y in zip(a, b_)]
    return a + (b_ - a) * k


def _ease(k, kind):
    if kind == 'in': return k * k
    if kind == 'out': return 1 - (1 - k) ** 2
    if kind == 'linear': return k
    return k * k * (3 - 2 * k)


def _style(spec):
    # real（12/28 オーナーの参考動画の12の工夫）は、なめらかな形＋細部モードを土台にして tools/real3d.py で描く
    real = spec.get('style') == 'real'; STYLE['real'] = real; STYLE['name'] = 'smooth' if real else spec.get('style', 'smooth')
    STYLE['hq'] = bool(spec.get('hq')) and not real; STYLE['detail'] = bool(spec.get('detail')) or real; STYLE['pixel'] = bool(spec.get('pixel')) and not real


def _build(b, spec):
    if STYLE['real']:
        import real3d; real3d._more()
        if spec['scene'] in real3d.SCENES: return real3d.SCENES[spec['scene']](b, spec)
        SCENES[spec['scene']](b, spec); return real3d.dress(b)
    b.auto_objs = {}; SCENES[spec['scene']](b, spec)


def render_anim(spec, dur, outdir, fps=12, res=(540, 960), samples=8):
    """spec['anim'] = {"ease": "inout", "cam": {"loc": [a, b], "target": [a, b], "lens": [a, b]},
                        "objs": {"mina": {"loc": [a, b], "scale": [a, b], "rz": [a, b], "rx": [a, b], "hop": 高さ, "ease": "in"}}}
    場面を1回だけ組み、オブジェクトとカメラを動かしながら連番 PNG を描く。戻り値はファイルのリスト。"""
    global _b
    _b = _b or B(); b = _b; _style(spec); b.nframes = max(2, int(round(dur * fps)))
    _build(b, spec)
    if spec.get('phone'):
        ph = spec['phone']; phone(b, tuple(ph['at']), float(ph['h']), math.radians(ph.get('rz', 0)))
    if STYLE.get('pixel'):
        import pixel3d; pixel3d.setup(b); pixel3d.toonify(b)
    sc = b.sc
    if STYLE['name'] == 'smooth' and not STYLE['real']: sc.render.resolution_x, sc.render.resolution_y = res; sc.cycles.samples = samples  # ローポリは reset() の設定（1080x1920）のまま
    an = spec.get('anim', {}); ek = an.get('ease', 'inout'); n = max(2, int(round(dur * fps)))
    os.makedirs(outdir, exist_ok=True); files = []; track = []
    base = {name: tuple(e.location) for name, e in b.tags.items()}  # 動かす前の位置（hop の基準）
    cm = dict(an.get('cam', {}))
    if an.get('auto') and not any(k in cm for k in ('loc', 'orbit')):  # 指定がないカットも必ず動かす：ゆっくり回り込みながら寄る
        a = float(an['auto']); cm['orbit'] = {'deg': [-a / 2, a / 2], 'dist': [1.0, 0.9]}
    objs = {**getattr(b, 'auto_objs', {}), **an.get('objs', {})}
    real = STYLE['real']; keyed = [b.cam, b.cam_t] + [b.tags[n_] for n_ in b.tags if n_ in objs or n_ == 'mina']
    if real:  # モーションブラー：全コマの動きを先に記録してから描く
        b.bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'; sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.5
        sc.frame_start, sc.frame_end = 0, n - 1
    if 'planet' in b.tags and 'planet' not in objs: objs['planet'] = {'spin': 25, 'ease': 'linear'}   # 地球は回し続ける
    if 'mina' in b.tags and 'mina' not in objs: objs['mina'] = {'sway': 6}                           # 人物は少しきょろきょろ
    L0 = tuple(b.cam.location); T0 = tuple(b.cam_t.location); hand = an.get('handheld', 0.004)
    for f in range(n):
        k0 = f / (n - 1); k = _ease(k0, ek)
        if 'target' in cm: b.cam_t.location = _lerp(*cm['target'], k)
        if 'orbit' in cm:  # 注視点のまわりを回る（deg：角度、dist：距離の倍率、rise：高さの変化）
            ob = cm['orbit']; T = tuple(b.cam_t.location); a = math.radians(_lerp(*ob.get('deg', [0, 0]), k))
            dx, dy, dz = L0[0] - T0[0], L0[1] - T0[1], L0[2] - T0[2]; m = _lerp(*ob.get('dist', [1, 1]), k)
            rx, ry = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
            b.cam.location = (T[0] + rx * m, T[1] + ry * m, T[2] + dz * m + _lerp(*ob.get('rise', [0, 0]), k))
        elif 'loc' in cm: b.cam.location = _lerp(*cm['loc'], k)
        if 'lens' in cm: b.cam.data.lens = _lerp(*cm['lens'], k)
        if hand:  # 手持ちカメラのような小さなゆれ
            d = math.dist(tuple(b.cam.location), tuple(b.cam_t.location)) * hand; t = f / fps
            b.cam.location = (b.cam.location[0] + d * math.sin(t * 2.1), b.cam.location[1], b.cam.location[2] + d * math.sin(t * 1.7 + 1))
        for name, o in objs.items():
            e = b.tags.get(name)
            if e is None: continue
            kk = _ease(k0, o.get('ease', ek))
            e.location = _lerp(*o['loc'], kk) if 'loc' in o else base[name]
            if 'scale' in o: sv = _lerp(*o['scale'], kk); e.scale = (sv, sv, sv)
            if 'sz' in o: e.scale[2] = _lerp(*o['sz'], kk)   # 縦だけのびる（積み上がる柱）
            if 'rz' in o: e.rotation_euler[2] = math.radians(_lerp(*o['rz'], kk))
            if 'rx' in o: e.rotation_euler[0] = math.radians(_lerp(*o['rx'], kk))
            if 'spin' in o: e.rotation_euler[2] = math.radians(o['spin'] * kk)
            if 'circle' in o:  # 中心のまわりを回る（月が地球のまわりを回る など）
                cx, cy = o['circle']['center']; a = math.radians(_lerp(*o['circle']['deg'], kk)); bx, by, bz = base[name]
                rx, ry = bx - cx, by - cy; e.location = (cx + rx * math.cos(a) - ry * math.sin(a), cy + rx * math.sin(a) + ry * math.cos(a), e.location[2])
            if 'sway' in o: e.rotation_euler[2] = math.radians(o['sway'] * math.sin(k0 * math.pi * 2))
            if o.get('bob'): e.location[2] += math.sin(k0 * math.pi * 2 * o.get('bobs', 2)) * o['bob']
            if o.get('hop'): e.location[2] += abs(math.sin(k0 * math.pi * o.get('hops', 3))) * o['hop']
        if real:
            for e in keyed:
                for ch in ('location', 'rotation_euler', 'scale'): e.keyframe_insert(ch, frame=f)
            if 'lens' in cm: b.cam.data.keyframe_insert('lens', frame=f)
            continue
        path = os.path.join(outdir, f'f{f:03d}.png')
        if not os.path.exists(path): b.render(path)  # 途中で止まっても、描けたコマから再開できる
        files.append(path)
        track.append(_screen(b, spec))
    only = spec.get('_only')   # 下見：このコマだけ描く
    for f in (range(n) if real else ()):
        sc.frame_set(f); path = os.path.join(outdir, f'f{f:03d}.png')
        if not os.path.exists(path) and (only is None or f in only): b.render(path)
        files.append(path); track.append(_screen(b, spec))
    import json as _j
    open(os.path.join(outdir, 'track.json'), 'w').write(_j.dumps(track))  # 物の画面上の位置（ラベル・効果を物に合わせる）
    return files


def _screen(b, spec):
    """名前つきの物（group）と spec['points'] の、画面上の位置（0〜1、左上が原点）"""
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    b.bpy.context.view_layer.update(); out = {}
    pts = {n: tuple(e.matrix_world.translation) for n, e in b.tags.items()}
    pts.update({n: tuple(p) for n, p in spec.get('points', {}).items()})
    for n, p in pts.items():
        co = world_to_camera_view(b.sc, b.cam, Vector(p))
        if co.z > 0: out[n] = [round(co.x, 4), round(1 - co.y, 4)]
    return out


# ---------------- 場面：学校のグラウンド（実寸 m。ミニチュアの宇宙を置く） ----------------
def _cam(b, v, cams, default):
    c = v.get('cam', default)
    if isinstance(c, list): b.camera(tuple(c[0]), tuple(c[1]), c[2] if len(c) > 2 else 35)  # [位置, 注視点, レンズ] を直接指定
    else: b.camera(*cams[c])
    if v.get('dof'):  # 接写：注視点にピントを合わせて背景をぼかす（値は F 値）
        d = b.cam.data.dof; d.use_dof = True; d.focus_object = b.cam_t; d.aperture_fstop = float(v['dof'])


def field(b, v):
    b.reset(sky=(0.32, 0.58, 1.0), sky_strength=0.55)
    b.box((0, 2500, -0.05), (6000, 6000, 0.05), b.vary((0.22, 0.42, 0.18), 0.5, 0.12, force=STYLE.get('detail')))                                  # 芝生
    o = b.cyl((0, 90, 0.01), 75, 0.02, (0.72, 0.45, 0.32), verts=96); o.scale[1] = 0.62       # トラック
    o = b.cyl((0, 90, 0.02), 63, 0.02, (0.36, 0.56, 0.3), verts=96); o.scale[1] = 0.55
    for i in range(5): b.box((-40 + i * 2.2, 43.5, 0.025), (0.05, 6, 0.01), (0.96, 0.96, 0.96))   # 白線
    rnd = random.Random(7)
    if STYLE.get('detail'):  # 細部モード：窓わく・さく・時計のある校舎、枝と葉のかたまりのある木
        import detail3d
        detail3d.school(b, 0, 200, 120, 20, 18)
        for i in range(40):
            x = rnd.choice([-1, 1]) * rnd.uniform(90, 160); y = rnd.uniform(-60, 230)
            detail3d.tree(b, (x, y, 0), rnd.uniform(7, 10), seed=i)
    else:
        b.box((0, 210, 9), (60, 10, 9), (0.9, 0.88, 0.82))                                         # 校舎
        for fx in range(-9, 10):
            for fz in (4, 9, 14): b.box((fx * 6, 199.9, fz), (2, 0.1, 1.2), (0.45, 0.6, 0.8))
        b.box((0, 199.8, 19.5), (5, 0.3, 2), (0.95, 0.95, 0.95)); b.cyl((0, 199.6, 19.5), 1.3, 0.2, (0.2, 0.2, 0.2), rot=(math.pi / 2, 0, 0))  # 時計
        for _ in range(40):
            x = rnd.choice([-1, 1]) * rnd.uniform(90, 160); y = rnd.uniform(-60, 230)
            b.cyl((x, y, 2), 0.3, 4, (0.45, 0.32, 0.22), verts=8); b.ball((x, y, 6), rnd.uniform(2.5, 3.5), (0.25, 0.48, 0.25))
    kinds = {'earth': (0.0075, (0.15, 0.4, 0.85), 0.9), 'moon': (0.002, (0.75, 0.75, 0.72), 0.6), 'sun': (0.82, (1.0, 0.55, 0.12), 3.5),
             'jupiter': (0.082, (0.85, 0.7, 0.52), 0), 'neptune': (0.029, (0.3, 0.45, 0.95), 0)}
    for it in v.get('objs', []):
        k, x, y = it[0], it[1], it[2]; r, col, em = kinds[k]
        z = it[3] if len(it) > 3 else (0.9 if r < 0.2 else r)
        if r < 0.2:  # 小さい物は細い棒の台にのせる
            b.cyl((x, y, (z - r) / 2), 0.004, z - r, (0.9, 0.9, 0.92), verts=8)
        if v.get('cam') == 'map':  # 上空から見ても分かる、大きな色の円（地図のピン）
            b.cyl((x, y, 0.3), 110 if k != 'earth' else 60, 0.6, {'earth': (0.2, 0.5, 1.0), 'sun': (1.0, 0.6, 0.15), 'jupiter': (0.85, 0.65, 0.45), 'neptune': (0.3, 0.45, 0.95), 'moon': (0.8, 0.8, 0.8)}[k], verts=24)
        if v.get('flags'):  # 遠くからでも場所が分かる旗
            b.cyl((x + 2, y, 5), 0.12, 10, (0.95, 0.95, 0.95), verts=8); b.box((x + 3.6, y, 9), (1.6, 0.05, 1.0), (0.95, 0.22, 0.18))
        mat_ = earth_mat(b, marble=True) if k == 'earth' else band_mat(b, ((0.62, 0.45, 0.32), (0.93, 0.86, 0.72)), 3.0) if k == 'jupiter' else col
        b.group(k, (x, y, z)); b.ball((x, y, z), r, mat_, emit=em, subdiv=3); b.end()
        if k == 'sun': b.point((x, y, z), 4000, (1, 0.7, 0.35), 1.0)
    if v.get('mina'):
        mx, my = v.get('mina_at', [0, 0]); rz = math.radians(v.get('mina_rz', 180))
        b.group('mina', (mx, my, 0)); palm = person(b, (mx, my, 0), MINT, v['mina'], rz=rz)
        if v['mina'] == 'sit': b.box((mx, my - 0.02, 0.22), (0.32, 0.26, 0.22), (0.62, 0.6, 0.58), bevel=0.05)   # すわる石
        if v.get('hold') and palm:  # ローポリ：human の手のひらにのせる（名前 'marble' で位置を追える）
            b.end(); b.group('marble', (palm[0], palm[1], palm[2] - 0.002)); b.ball((palm[0], palm[1], palm[2] - 0.002), 0.0075, earth_mat(b, marble=True), subdiv=3)
            b.hand = ((palm[0] + 0.25 * math.cos(rz + 1.2), palm[1] + 0.25 * math.sin(rz + 1.2), palm[2] + 0.12), palm)
        elif v.get('hold'):  # 右手にビー玉の地球
            R = lambda lx, ly: (mx + lx * math.cos(rz) - ly * math.sin(rz), my + lx * math.sin(rz) + ly * math.cos(rz))
            hx, hy = R(0.22, 0.48); b.ball((hx, hy, 1.19), 0.0075, (0.15, 0.4, 0.85), emit=0.3)
            cx, cy = R(0.1, 0.8); b.hand = ((cx, cy, 1.45), (hx, hy, 1.18))
        b.end()
    if v.get('stack'): coin_stack(b, v['stack'])
    b.sun((0.9, 0.2, 2.3), 3.2, (1, 0.93, 0.8))
    cams = {'wide': ((4, -9, 2.2), (0, 2, 1.0), 28), 'hand': (*getattr(b, 'hand', ((0.2, -0.5, 0.9), (0.36, 0.1, 0.79))), 50),
            'sun': ((1.5, -6, 1.6), (0, 176, 1.2), 80), 'aerial': ((-30, -60, 45), (0, 70, 0), 30), 'map': ((0, -2500, 3000), (0, 1200, 0), 35)}
    _cam(b, v, cams, 'wide')


# ---------------- 場面：浮かぶ島（ジオラマ風。ローポリ見本） ----------------
def island(b, v):
    b.reset(sky=(0.62, 0.78, 1.0), sky_strength=0.7)
    b.cyl((0, 0, -0.6), 6.5, 1.2, (0.42, 0.72, 0.3), verts=9)                          # 芝の島
    b.cone((0, 0, -3.2), 6.2, 1.2, 4.0, (0.55, 0.38, 0.26), verts=9, rot=(math.pi, 0, 0))  # 土の部分（下にとがる）
    for x, y, h in ((-3.6, 2.2, 2.6), (-4.4, -0.8, 2.0), (3.8, 2.8, 3.0), (4.6, 0.2, 2.2)):
        b.cyl((x, y, h * 0.25), 0.18, h * 0.5, (0.5, 0.33, 0.22)); b.cone((x, y, h * 0.75), h * 0.38, 0, h * 0.8, (0.28, 0.6, 0.32), verts=6)
    b.box((1.6, 3.4, 0.9), (1.2, 1.0, 0.9), (0.98, 0.9, 0.78), bevel=0.06)             # 小さな家
    b.cone((1.6, 3.4, 2.35), 1.75, 0, 1.0, (0.92, 0.42, 0.35), verts=4, rot=(0, 0, math.pi / 4))
    b.box((1.6, 2.39, 0.5), (0.25, 0.02, 0.45), (0.5, 0.35, 0.25))
    for x, y in ((-1.8, -2.8), (2.8, -2.2), (-2.5, 3.8)): b.ball((x, y, 0.15), 0.35, (0.72, 0.72, 0.7), scale=(1.2, 1, 0.6))  # 石
    b.cyl((0.0, 0.2, 0.45), 0.04, 0.9, (0.95, 0.95, 0.95)); b.ball((0.0, 0.2, 0.98), 0.09, earth_mat(b, marble=True))   # 台の上のビー玉の地球（見本なので大きめ）
    person(b, (-1.0, -0.4, 0), MINT, v.get('mina', 'show'), rz=math.radians(v.get('mina_rz', 150)))
    for x, y, z in ((-5, 4, 6), (4.5, 5, 7.5), (0, 8, 9)):  # 雲
        for dx, r in ((0, 1.0), (1.0, 0.75), (-0.9, 0.7)): b.ball((x + dx, y, z), r, (1, 1, 1), scale=(1, 0.8, 0.7))
    b.sun((0.85, 0.2, 2.1), 3.2, (1, 0.92, 0.8))
    cams = {'iso': ((14, -14, 11), (0, 0.5, 0.4), 32), 'low': ((3.0, -6.0, 1.6), (-0.4, 0.5, 1.0), 26)}
    _cam(b, v, cams, 'iso')


# ---------------- 見て分かるローポリの模型（2026-12-21 オーナー：人やリンゴに見えない → 作り直し） ----------------
SKIN = (0.96, 0.8, 0.66); HAIR = (0.18, 0.14, 0.12)


def human(b, loc, rz=0.0, pose='stand', top=MINT, bottom=(0.22, 0.27, 0.4), s=1.0, look='plain'):
    """人に見える人物（顔なし）。肩・首・ひじ・ひざ・手・くつがある。look='plain'＝1色＋くつ、'dressed'＝はだ・かみ・服。
    pose: stand / walk / cheer / show / point / sit / stretch"""
    x0, y0, z0 = loc; c, sn = math.cos(rz), math.sin(rz)
    def P(x, y, z):
        x, y, z = x * s, y * s, z * s
        return (x0 + x * c - y * sn, y0 + x * sn + y * c, z0 + z)
    plain = look == 'plain'
    skin = top if plain else SKIN; pants = tuple(v * 0.8 for v in top) if plain else bottom; shoe = (0.2, 0.2, 0.24)
    sit = pose == 'sit'; hip_z = 0.5 if sit else 0.92
    # 胴（肩が広く、腰で細い）
    b.cone(P(0, 0, hip_z + 0.3), 0.15 * s, 0.21 * s, 0.6 * s, top, verts=8)
    b.ball(P(-0.2, 0, hip_z + 0.55), 0.085 * s, top, subdiv=2); b.ball(P(0.2, 0, hip_z + 0.55), 0.085 * s, top, subdiv=2)   # 肩
    b.cyl(P(0, 0, hip_z + 0.66), 0.055 * s, 0.1 * s, skin, verts=8)                                                          # 首
    b.ball(P(0, 0.0, hip_z + 0.83), 0.135 * s, skin, scale=(0.92, 1.0, 1.12), subdiv=2)                                       # 頭
    if not plain:
        b.ball(P(0, -0.025, hip_z + 0.88), 0.142 * s, HAIR, scale=(0.95, 1.02, 0.95), subdiv=2)                               # かみ（後ろと上）
    b.ball(P(0, 0, hip_z), 0.15 * s, pants, scale=(1.15, 0.85, 0.6), subdiv=2)                                                # 腰
    # 脚
    for side in (-1, 1):
        hip = P(side * 0.09, 0, hip_z - 0.02)
        if sit: knee, ank = P(side * 0.1, 0.42, hip_z), P(side * 0.1, 0.45, 0.08)
        elif pose == 'walk': knee, ank = P(side * 0.09, 0.14 * side, 0.48), P(side * 0.09, 0.2 * side - 0.04, 0.08)
        else: knee, ank = P(side * 0.095, 0.02, 0.48), P(side * 0.1, 0, 0.08)
        b.limb(hip, knee, 0.068 * s, pants); b.limb(knee, ank, 0.058 * s, pants)
        fx, fy, fz = ank; b.box(P(side * 0.1, (0.45 if sit else (0.2 * side - 0.04 if pose == 'walk' else 0)) + 0.06, 0.04), (0.06 * s, 0.12 * s, 0.04 * s), shoe, rot=(0, 0, rz), bevel=0.02 * s)
    # 腕（肩→ひじ→手）
    arms = {'stand': ((-0.27, 0.02, hip_z + 0.27), (-0.29, 0.04, hip_z + 0.0)), 'walk': ((-0.25, -0.12, hip_z + 0.28), (-0.24, -0.2, hip_z + 0.03)),
            'cheer': ((-0.34, 0.0, hip_z + 0.78), (-0.4, 0.02, hip_z + 1.08)), 'show': ((-0.27, 0.02, hip_z + 0.27), (-0.29, 0.04, hip_z + 0.0)),
            'point': ((-0.27, 0.02, hip_z + 0.27), (-0.29, 0.04, hip_z + 0.0)), 'sit': ((-0.25, 0.12, hip_z + 0.3), (-0.22, 0.32, hip_z + 0.12)),
            'stretch': ((-0.3, 0.05, hip_z + 0.8), (-0.32, 0.1, hip_z + 1.1))}[pose]
    for side in (-1, 1):
        el, hd = arms
        el = (el[0] * -side if side == 1 else el[0], el[1], el[2]); hd = (hd[0] * -side if side == 1 else hd[0], hd[1], hd[2])
        if side == 1 and pose == 'walk': el, hd = (0.25, 0.12, hip_z + 0.28), (0.24, 0.2, hip_z + 0.03)
        if side == 1 and pose == 'show': el, hd = (0.26, 0.18, hip_z + 0.3), (0.2, 0.42, hip_z + 0.42)
        if side == 1 and pose == 'point': el, hd = (0.3, 0.25, hip_z + 0.5), (0.34, 0.6, hip_z + 0.62)
        sh_ = P(side * 0.22, 0, hip_z + 0.55)
        b.limb(sh_, P(*el), 0.055 * s, top); b.limb(P(*el), P(*hd), 0.048 * s, skin)
        b.ball(P(hd[0], hd[1], hd[2] - 0.02), 0.058 * s, skin, subdiv=2)                                                        # 手
    return P(0.2, 0.42, hip_z + 0.47)   # show の手のひらの位置


def apple(b, loc, r=0.12, col=(0.86, 0.1, 0.12)):
    x, y, z = loc
    b.ball((x, y, z), r, col, scale=(1, 1, 0.88), subdiv=2)
    b.ball((x, y, z + r * 0.78), r * 0.32, tuple(v * 0.7 for v in col), scale=(1, 1, 0.35), subdiv=1)     # 上のくぼみ
    b.cyl((x, y, z + r * 0.95), r * 0.06, r * 0.45, (0.4, 0.26, 0.14), rot=(0.25, 0, 0), verts=5)        # 軸
    b.ball((x + r * 0.22, y, z + r * 1.05), r * 0.25, (0.3, 0.62, 0.25), scale=(1.6, 0.7, 0.2), subdiv=1)  # 葉


def strawberry(b, loc, r=0.07):
    x, y, z = loc
    b.cone((x, y, z), r, r * 0.25, r * 1.6, (0.92, 0.12, 0.2), verts=8, rot=(math.pi, 0, 0))
    b.ball((x, y, z + r * 0.75), r * 0.98, (0.92, 0.12, 0.2), scale=(1, 1, 0.45), subdiv=2)
    for k in range(5):
        a = k * 1.2566; b.ball((x + r * 0.55 * math.cos(a), y + r * 0.55 * math.sin(a), z + r * 0.95), r * 0.35, (0.25, 0.6, 0.25), scale=(1.4, 0.5, 0.25), subdiv=1)
    for k in range(6):
        a = k * 1.05; b.ball((x + r * 0.62 * math.cos(a), y + r * 0.62 * math.sin(a), z + r * 0.1), r * 0.08, (1, 0.9, 0.4), subdiv=1)


def bee(b, loc, s=1.0, rz=0.0):
    x, y, z = loc; c, sn = math.cos(rz), math.sin(rz)
    def P(dx, dy, dz): return (x + (dx * c - dy * sn) * s, y + (dx * sn + dy * c) * s, z + dz * s)
    b.ball(P(0, -0.05, 0), 0.1 * s, (1.0, 0.78, 0.08), scale=(0.85, 1.3, 0.85), subdiv=2)                       # おなか
    for dy in (-0.02, -0.11):
        b.cyl(P(0, dy, 0), 0.088 * s, 0.03 * s, (0.1, 0.08, 0.06), rot=(math.pi / 2, 0, rz), verts=10)           # しま
    b.ball(P(0, 0.1, 0.01), 0.06 * s, (0.15, 0.12, 0.08), subdiv=2)                                              # 頭
    wm = b.mat((0.92, 0.96, 1.0), emit=0.3)
    for side in (-1, 1):
        b.ball(P(side * 0.09, 0.0, 0.08), 0.07 * s, wm, scale=(1.4, 0.7, 0.15), subdiv=1)                        # はね
        b.limb(P(side * 0.02, 0.15, 0.04), P(side * 0.05, 0.22, 0.09), 0.006 * s, (0.1, 0.08, 0.06))              # 触角


def flower(b, loc, col=(0.98, 0.55, 0.7), h=0.45):
    x, y, z = loc
    b.cyl((x, y, z + h / 2), 0.015, h, (0.3, 0.55, 0.25), verts=5)
    b.ball((x + 0.04, y, z + h * 0.45), 0.04, (0.3, 0.6, 0.28), scale=(1.6, 0.6, 0.2), subdiv=1)
    for k in range(5):
        a = k * 1.2566; b.ball((x + 0.06 * math.cos(a), y + 0.06 * math.sin(a), z + h), 0.05, col, scale=(1.3, 1.3, 0.35), subdiv=1)
    b.ball((x, y, z + h + 0.015), 0.033, (1.0, 0.82, 0.2), subdiv=1)


def tree(b, loc, h=3.0, fruit=None, blossom=False, seed=0):
    """広葉樹（幹＋枝＋3つの葉のかたまり）。fruit=色 で実をつける、blossom=True で白い花"""
    x, y, z = loc; rnd = random.Random(seed)
    b.cone((x, y, z + h * 0.3), h * 0.07, h * 0.045, h * 0.6, (0.45, 0.3, 0.19), verts=7)
    for dx, dy, dz, r in ((0, 0, 0.72, 0.34), (-0.22, 0.1, 0.62, 0.26), (0.22, -0.05, 0.64, 0.27), (0.05, 0.18, 0.82, 0.24)):
        b.ball((x + dx * h, y + dy * h, z + dz * h), r * h, (0.27 + rnd.uniform(-0.04, 0.04), 0.56 + rnd.uniform(-0.05, 0.05), 0.27), subdiv=2)
    if fruit or blossom:
        for k in range(16):
            a = rnd.uniform(0, 6.28); e = rnd.uniform(-0.5, 0.9); R = 0.36 * h
            px, py, pz = x + R * math.cos(a) * math.cos(e), y + R * math.sin(a) * math.cos(e) - 0.05 * h, z + 0.7 * h + R * 0.8 * math.sin(e)
            if fruit: apple(b, (px, py, pz), r=0.055 * h, col=fruit)
            else: b.ball((px, py, pz), 0.035 * h, (1, 0.95, 0.96), subdiv=1)


# ---------------- 場面：農場（花・果樹・イチゴ・麦・巣箱・ハチ） ----------------
def farm(b, v):
    b.reset(sky=(0.4, 0.65, 1.0), sky_strength=0.45)
    b.box((0, 0, -0.05), (3000, 3000, 0.05), (0.3, 0.52, 0.24))
    rnd = random.Random(11); bloom = v.get('bloom', True)
    lp = STYLE['name'] != 'smooth'
    for i in range(70 if not lp else 130):  # 花畑（x<0 の手前）
        x, y = rnd.uniform(-9, -1), rnd.uniform(-3, 4); h = rnd.uniform(0.3, 0.6) * (1.0 if not lp else 0.75)
        col = rnd.choice([(0.98, 0.55, 0.7), (1.0, 0.85, 0.25), (0.98, 0.98, 0.98), (0.75, 0.55, 0.95)])
        if lp: flower(b, (x, y, 0), col if bloom else (0.5, 0.45, 0.3), h); continue
        b.cyl((x, y, h / 2), 0.02, h, (0.3, 0.55, 0.25))
        if bloom: b.ball((x, y, h), 0.09, col)
    for i, (tx, ty) in enumerate(((2.5, 3), (5.5, 3.5), (8.5, 2.5), (3.5, 7), (7, 7.5)) if lp else ()):
        tree(b, (tx, ty, 0), 3.2, fruit=(0.86, 0.1, 0.12) if v.get('apples') else None, blossom=bloom and not v.get('apples'), seed=i)
    for tx, ty in (((2.5, 3), (5.5, 3.5), (8.5, 2.5), (3.5, 7), (7, 7.5)) if not lp else ()):  # リンゴの木
        b.cyl((tx, ty, 0.9), 0.15, 1.8, (0.48, 0.32, 0.2)); b.ball((tx, ty, 2.3), 1.1, (0.3, 0.6, 0.3), scale=(1, 1, 0.85))
        for k in range(14):
            a = k * 0.45 + 3.6; ax, ay, az = tx + 1.0 * math.cos(a), ty + 0.9 * math.sin(a), 1.9 + 0.5 * math.sin(k * 1.7)
            if v.get('apples'): b.ball((ax, ay, az), 0.17, (0.9, 0.12, 0.12))
            elif bloom: b.ball((ax, ay, az + 0.1), 0.08, (1, 0.95, 0.95))
    for r_ in range(4):  # イチゴの畝
        for k in range(10):
            x, y = 1.5 + k * 0.7, -1.5 - r_ * 0.9
            b.ball((x, y, 0.12), 0.18, (0.25, 0.55, 0.28), scale=(1, 1, 0.6))
            if v.get('berries'):
                if lp: strawberry(b, (x + 0.12, y - 0.16, 0.1), 0.06)
                else: b.cone((x + 0.1, y - 0.12, 0.08), 0.07, 0, 0.14, (0.95, 0.15, 0.2), verts=6, rot=(math.pi, 0, 0))
    for k in range(120):  # 麦畑（奥）
        x, y = rnd.uniform(-14, 14), rnd.uniform(12, 20)
        if lp:  # 麦：細い茎＋穂
            h = rnd.uniform(0.8, 1.0); b.cyl((x, y, h / 2), 0.015, h, (0.85, 0.75, 0.4), verts=4)
            b.ball((x, y, h + 0.1), 0.05, (0.95, 0.8, 0.35), scale=(1, 1, 3.2), subdiv=1)
        else: b.cone((x, y, 0.45), 0.18, 0, 0.9, (0.92, 0.78, 0.35), verts=5)
    b.box((-3, 6, 0.35), (0.4, 0.35, 0.35), (0.97, 0.97, 0.94)); b.box((-3, 6, 0.75), (0.45, 0.4, 0.05), (0.9, 0.85, 0.7))  # 巣箱
    b.box((-22, 26, 2.5), (3, 2.5, 2.5), (0.82, 0.25, 0.2)); b.cone((-22, 26, 6), 4.2, 0, 2, (0.4, 0.3, 0.28), verts=4, rot=(0, 0, math.pi / 4))  # 納屋
    if v.get('bees'):
        b.group('bees', (-5, 0.5, 0.9))
        for k in range(v['bees'] if isinstance(v['bees'], int) else 7):
            bx, by, bz = -5 + 2.2 * math.cos(k * 0.9), 0.5 + 1.6 * math.sin(k * 1.3), 0.8 + 0.3 * math.sin(k)
            if lp: bee(b, (bx, by, bz), 1.1, k * 0.9 + 1.6); continue
            b.ball((bx, by, bz), 0.12, (1.0, 0.8, 0.1), scale=(1.4, 1, 1)); b.box((bx - 0.05, by, bz), (0.02, 0.125, 0.125), (0.1, 0.08, 0.05))
            b.box((bx, by + 0.09, bz + 0.12), (0.08, 0.03, 0.07), (0.95, 0.97, 1.0), rot=(0.4, 0, 0)); b.box((bx, by - 0.09, bz + 0.12), (0.08, 0.03, 0.07), (0.95, 0.97, 1.0), rot=(-0.4, 0, 0))
        b.end()
    if v.get('mina'):
        mx, my = v.get('mina_at', [-1, -4]); b.group('mina', (mx, my, 0)); person(b, (mx, my, 0), MINT, v['mina'], rz=math.radians(v.get('mina_rz', 160))); b.end()
    b.sun((0.9, 0.2, 2.2), 3.0, (1, 0.94, 0.82))
    cams = {'flowers': ((-5.8, -1.8, 1.15), (-5.0, 0.8, 0.35), 28), 'orchard': ((1, -3, 1.6), (5, 4, 2.0), 28),
            'wide': ((-12, -14, 9), (0, 3, 0.5), 30), 'berries': ((3.2, -5.6, 0.9), (4, -2.4, 0.1), 32), 'wheat': ((0, 6, 1.4), (0, 16, 0.8), 30),
            'hive': ((-1.6, 4.0, 0.9), (-3, 6, 0.55), 30)}
    _cam(b, v, cams, 'wide')


# ---------------- 場面：スーパーの売り場 ----------------
def market(b, v):
    b.reset(sky=(0.9, 0.9, 0.9), sky_strength=0.25)
    b.box((0, 0, -0.02), (12, 12, 0.02), (0.7, 0.72, 0.7)); b.box((0, 6, 2), (12, 0.05, 2), (0.96, 0.95, 0.92))
    rnd = random.Random(4); fruit = v.get('fruit', 1.0)  # 0〜1：フルーツ・野菜の残り
    cols = [(0.9, 0.15, 0.15), (1.0, 0.6, 0.1), (0.98, 0.85, 0.2), (0.4, 0.75, 0.3), (0.95, 0.2, 0.35), (0.6, 0.85, 0.4)]
    for ci in range(6):  # 青果の台（手前）
        x = -3.75 + ci * 1.5
        b.box((x, 1.0, 0.45), (0.68, 0.5, 0.45), (0.55, 0.4, 0.28)); b.box((x, 1.0, 0.92), (0.65, 0.47, 0.03), (0.85, 0.75, 0.55))
        for k in range(22):
            if rnd.random() > fruit: continue
            px, py, pz = x + rnd.uniform(-0.5, 0.5), 1.0 + rnd.uniform(-0.35, 0.35), 1.06 + rnd.uniform(0, 0.12)
            if STYLE['name'] != 'smooth' and ci in (0, 4): apple(b, (px, py, pz), 0.1, cols[ci])
            elif STYLE['name'] != 'smooth' and ci == 3: b.ball((px, py, pz), 0.13, (0.35, 0.65, 0.3), scale=(1, 1, 0.85), subdiv=2)   # キャベツ
            else: b.ball((px, py, pz), 0.11, cols[ci], subdiv=2)
        b.box((x, 0.48, 1.1), (0.25, 0.01, 0.1), (1, 1, 0.98))  # 値札
    for sx in (-2.3, 2.3):  # 米とパンの棚（奥）：背板・側板・棚板
        b.box((sx, 5.8, 1.2), (1.6, 0.04, 1.2), (0.75, 0.75, 0.78))
        for ex in (-1.6, 1.6): b.box((sx + ex, 5.45, 1.2), (0.04, 0.4, 1.2), (0.7, 0.7, 0.74))
        for sh_ in (0.4, 1.1, 1.8):
            b.box((sx, 5.45, sh_), (1.6, 0.4, 0.025), (0.82, 0.82, 0.85))
            for k in range(6):
                xx = sx - 1.3 + k * 0.52
                if sx < 0:   # 米袋（白い袋に赤い帯）
                    b.box((xx, 5.35, sh_ + 0.22), (0.19, 0.11, 0.2), (0.96, 0.95, 0.9), bevel=0.04)
                    b.box((xx, 5.235, sh_ + 0.24), (0.15, 0.01, 0.07), (0.85, 0.15, 0.15))
                else:        # パン（山形の食パン）
                    b.box((xx, 5.35, sh_ + 0.1), (0.2, 0.11, 0.08), (0.93, 0.78, 0.5), bevel=0.03)
                    b.ball((xx, 5.35, sh_ + 0.18), 0.12, (0.78, 0.5, 0.22), scale=(1.6, 0.9, 0.6), subdiv=2)
    b.box((-2.3, 5.0, 2.65), (1.0, 0.02, 0.18), (0.2, 0.45, 0.85)); b.box((2.3, 5.0, 2.65), (1.0, 0.02, 0.18), (0.9, 0.45, 0.2))  # 売り場の札
    if v.get('mina'):
        mx, my = v.get('mina_at', [0.3, -1.2]); b.group('mina', (mx, my, 0)); person(b, (mx, my, 0), MINT, v['mina'], rz=math.radians(v.get('mina_rz', 160))); b.end()
    for lx in (-3, 0, 3): b.box((lx, 2.5, 3.9), (1.2, 0.15, 0.03), (1, 1, 0.95), emit=2.0)
    b.point((0, 1, 3.5), 350, (1, 0.97, 0.92), 2.0); b.sun((0.8, 0.2, 2.0), 0.8)
    cams = {'aisle': ((0.5, -4.5, 1.8), (0, 2.5, 1.0), 28), 'fruit': ((-1, -1.2, 1.7), (-1.5, 1.0, 1.0), 30), 'staple': ((0, 0.2, 1.9), (0, 5.3, 1.15), 22)}
    _cam(b, v, cams, 'aisle')


# ---------------- 場面：朝ごはん ----------------
def breakfast(b, v):
    b.reset(sky=(0.98, 0.94, 0.86), sky_strength=0.6)
    b.box((0, 0, -0.02), (3, 3, 0.02), wood_mat(b, (0.7, 0.5, 0.33), 12))
    b.cone((-0.25, 0.05, 0.045), 0.05, 0.11, 0.09, (0.2, 0.28, 0.5), verts=16)                                   # 茶わん（上が広い）
    b.ball((-0.25, 0.05, 0.088), 0.1, (1, 1, 0.97), scale=(1, 1, 0.42), subdiv=3)                              # ごはん（山盛り）
    b.cyl((0.2, 0.0, 0.004), 0.16, 0.008, (0.97, 0.97, 0.97), verts=16)                                          # 皿
    b.box((0.2, 0.0, 0.02), (0.1, 0.1, 0.012), (0.98, 0.9, 0.72), bevel=0.012)                                  # 食パン（白い中身）
    b.ball((0.2, 0.1, 0.02), 0.1, (0.75, 0.48, 0.22), scale=(1.05, 0.45, 0.14), subdiv=2)                       # 山形の耳
    if v.get('jam', True):
        b.box((0.2, -0.005, 0.034), (0.085, 0.085, 0.004), (0.85, 0.08, 0.18))                                  # パンにジャム
        b.cyl((0.45, 0.2, 0.06), 0.055, 0.12, (0.8, 0.06, 0.16)); b.cyl((0.45, 0.2, 0.13), 0.06, 0.025, (0.95, 0.78, 0.2))   # ジャムのびん＋ふた
        b.box((0.45, 0.143, 0.06), (0.04, 0.004, 0.03), (1, 1, 0.96)); strawberry(b, (0.45, 0.138, 0.06), 0.018)  # ラベル（イチゴの絵）
    else:
        b.cyl((0.45, 0.2, 0.06), 0.055, 0.12, glass_mat(b)); b.cyl((0.45, 0.2, 0.13), 0.06, 0.025, (0.75, 0.75, 0.75))  # からっぽのびん
    if v.get('fruit', True):
        b.cyl((0.0, 0.38, 0.005), 0.11, 0.01, (0.97, 0.97, 0.97), verts=16)
        for fx, fy in ((-0.04, 0.36), (0.04, 0.38), (0.0, 0.43)): strawberry(b, (fx, fy, 0.04), 0.035)
    b.cyl((-0.6, 0.3, 0.06), 0.05, 0.12, glass_mat(b))  # コップ
    b.point((0.3, -0.5, 1.2), 60, (1, 0.94, 0.82), 0.5); b.sun((0.9, 0.3, 2.0), 2.0)
    cams = {'table': ((0.1, -0.9, 0.55), (0, 0.15, 0.03), 30), 'close': ((0.08, -0.85, 0.5), (0.1, 0.12, 0.03), 24)}
    _cam(b, v, cams, 'table')


# ---------------- 1円玉（2026-12-24 企画：1円玉を積み上げたら宇宙まで届く？） ----------------
COIN = (0.8, 0.82, 0.86)


def coin(b, loc, r=1.0, t=0.15, rot=(0, 0, 0)):
    """1円玉1枚（直径2cm・厚さ約1.5mm、単位 cm）。輪郭線が出るよう16角形"""
    bpy = b.bpy; bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=t, location=loc, rotation=rot, vertices=16)
    o = bpy.context.object; b._fin(o, b.mat(COIN, 0.15, 0.5)); return o


def coin_stack(b, st):
    """st = [x, y, 高さ, 太さ(半径)]：根元を原点にした名前 'stack' の柱。anim の sz で下からのびる"""
    x, y, h, r = st[:4]
    b.group('stack', (x, y, 0)); b.cyl((x, y, h / 2), r, h, COIN, verts=8, emit=0.35)
    b.cyl((x, y, h + r * 0.06), r * 1.25, r * 0.12, (0.95, 0.85, 0.35), verts=8, emit=0.6); b.end()   # てっぺんの目印


def bar(b, a, c, r, col, emit=0.8):
    """a から c への細い棒（高さの目印の線）"""
    ax, ay, az = a; cx, cy, cz = c; dx, dy, dz = cx - ax, cy - ay, cz - az; L = math.sqrt(dx * dx + dy * dy + dz * dz)
    o = b.cyl(((ax + cx) / 2, (ay + cy) / 2, (az + cz) / 2), r, L, col, verts=8, emit=emit)
    o.rotation_euler = (math.acos(max(-1, min(1, dz / L))), 0, math.atan2(dy, dx) + math.pi / 2)
    return o


def desk(b, v):
    """机の上（単位 cm）：ぶたの貯金箱と、積み上げた1円玉"""
    b.reset(sky=(0.95, 0.9, 0.82), sky_strength=0.55)
    b.box((0, 20, -5), (80, 60, 5), wood_mat(b, (0.62, 0.42, 0.26), 70))       # 天板（上面 z=0）
    b.box((0, 20, -230), (400, 400, 2), wood_mat(b, (0.68, 0.5, 0.33), 200))
    b.box((0, 160, 0), (400, 2, 300), (0.93, 0.9, 0.84))                        # 奥の壁
    n = int(v.get('n', 40)); t = 0.15
    b.group('stack', (0, 0, 0))
    rnd = random.Random(5)
    for i in range(n): coin(b, (rnd.uniform(-0.04, 0.04), rnd.uniform(-0.04, 0.04), t / 2 + i * t), rot=(0, 0, rnd.uniform(0, 1)))
    b.end()
    if v.get('drop'):  # いまから積む1枚（名前 'coin'）
        b.group('coin', (0, 0, n * t + 4)); coin(b, (0, 0, n * t + 4), rot=(0.25, 0.1, 0)); b.end()
    for x, y, a in ((-5, -3, 0.3), (4, -4, 1.0), (6, 2, 2.0), (-7, 3, 0.7), (3, -7, 2.5), (-3, -8, 1.4)):  # 散らばった1円玉
        coin(b, (x, y, t / 2), rot=(0, 0, a))
    pk = (0.98, 0.62, 0.7); px, py = v.get('pig', [-14, 12])                    # ぶたの貯金箱
    b.ball((px, py, 7), 6.5, pk, scale=(1.3, 1, 1), subdiv=2)
    b.cyl((px + 8.2, py, 7), 2.2, 1.6, (0.95, 0.5, 0.6), rot=(0, math.pi / 2, 0), verts=12)
    for dy in (-0.8, 0.8): b.ball((px + 9.05, py + dy, 7.1), 0.4, (0.4, 0.2, 0.25))
    for dy in (-2.6, 2.6):
        b.cone((px + 5, py + dy, 12.2), 1.6, 0, 2.6, pk, verts=4); b.ball((px + 7, py + dy, 9.2), 0.5, (0.12, 0.1, 0.12))
        for dx in (-4, 4): b.cyl((px + dx, py + dy, 1.0), 1.0, 2.0, pk, verts=8)
    b.box((px - 1, py, 13.4), (2.0, 0.35, 0.3), (0.3, 0.15, 0.2))              # お金を入れる口
    b.point((10, -20, 60), 9000, (1, 0.92, 0.8), 8); b.sun((0.85, 0.25, 2.4), 2.2, (1, 0.88, 0.72))
    cams = {'macro': ((5, -14, 4), (0, 0, 3), 35), 'up': ((3, -9, 1.5), (0, 0, 6), 24), 'top': ((2, -6, 14), (0, 0, 6), 30)}
    _cam(b, v, cams, 'macro')


def skyline(b, v):
    """街と東京スカイツリー（634m）と富士山（3,776m）。単位 m。1円玉の柱は太さを強調して描く"""
    b.reset(sky=(0.42, 0.64, 1.0), sky_strength=0.7)
    b.box((0, 20000, -1), (80000, 80000, 1), b.vary((0.36, 0.55, 0.3), 0.0015))                  # 地面
    rnd = random.Random(11)
    for _ in range(260):                                                       # 街のビル
        x, y = rnd.uniform(-1500, 1500), rnd.uniform(-900, 2200)
        if abs(x) < 120 and abs(y) < 120: continue
        if abs(x + 350) < 60 and abs(y - 150) < 60: continue
        h = rnd.choice([12, 20, 30, 45, 60, 90]); w = rnd.uniform(14, 30)
        b.box((x, y, h / 2), (w / 2, w / 2, h / 2), rnd.choice([(0.85, 0.86, 0.9), (0.78, 0.8, 0.86), (0.92, 0.88, 0.8), (0.7, 0.76, 0.84)]))
    st = (0.86, 0.92, 1.0)                                                      # スカイツリー（白っぽい青）
    b.group('skytree', (0, 0, 0))
    b.cone((0, 0, 175), 40, 9, 350, st, verts=3)                               # 足元は三角形
    b.cyl((0, 0, 400), 9, 100, st, verts=8)
    b.cyl((0, 0, 350), 20, 16, (0.72, 0.8, 0.9), verts=12)                      # 第1展望台（350m）
    b.cyl((0, 0, 450), 14, 8, (0.72, 0.8, 0.9), verts=12)                       # 第2展望台（450m）
    b.cone((0, 0, 542), 7, 2.5, 184, st, verts=8)                               # 上の細い部分〜634m
    b.end(); b.group('skytree_top', (0, 0, 634)); b.end()
    fy = 26000; fu = (0.22, 0.3, 0.52)                                         # 富士山
    b.group('fuji', (0, fy, 3776))   # 高さ 3,776m は実寸。縦長の画面に入るよう横はばは約半分に縮める
    for r1, r2, z1, z2, col in ((5400, 2350, 0, 1300, fu), (2350, 950, 1300, 2700, fu), (950, 200, 2700, 3776, fu), (745, 205, 3050, 3776, (0.96, 0.97, 1.0))):
        if col != fu: r1 *= 1.03
        b.cone((0, fy, (z1 + z2) / 2), r1, r2, z2 - z1, col, verts=16)
    b.end()
    if v.get('stack'): coin_stack(b, v['stack'])
    if v.get('level'):  # 富士山のてっぺんの高さに横線
        sx, sy = v['stack'][:2]; bar(b, (sx, sy, 3776), (0, fy, 3776), 25, (1.0, 0.85, 0.2))
    b.sun((0.9, 0.2, 2.3), 3.2, (1, 0.93, 0.8))
    cams = {'tree': ((-900, -1500, 120), (-170, 0, 620), 26), 'fuji': ((-2600, 9000, 300), (-2600, 26000, 2600), 42)}
    _cam(b, v, cams, 'tree')


SCENES = {'desk': desk, 'skyline': skyline, 'farm': farm, 'market': market, 'breakfast': breakfast, 'island': island, 'field': field, 'kitchen': kitchen, 'tabletop': tabletop, 'bedroom': bedroom, 'house': house, 'city': city, 'nature': nature, 'earth': earth}
try:  # 回ごとの舞台（別ファイル）
    import snow3d; SCENES.update(snow3d.SCENES)
except ImportError:
    pass
_b = None


def render(spec, path):
    global _b
    _b = _b or B(); _style(spec)
    _build(_b, spec)
    if spec.get('phone'):  # {"at": [x, y, z], "h": 高さ, "rz": 向き(度)}：大きくなっていくスマホ
        ph = spec['phone']; phone(_b, tuple(ph['at']), float(ph['h']), math.radians(ph.get('rz', 0)))
    if STYLE.get('pixel'):
        import pixel3d; pixel3d.setup(_b); pixel3d.toonify(_b)
    _b.render(path)
    return path
