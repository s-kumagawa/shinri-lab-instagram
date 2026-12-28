"""本物っぽい3D（tools/real3d.py）の、題材ごとの専用場面。SCENES に登録すると仕様の "scene" で呼べる。
hole（芝生にあいた縦穴）／tunnel（縦穴を落ちていく）／sea（海。日の出・海にあいた穴）／earth に "cut": true（地球の断面）"""
import math, random
import real3d as R
from real3d import start, env, sun, area, mat, pbr, glow_mat, dust, haze, enhance, _cam, MINT


def _mesh(b, name, V, F, m, smooth=True):
    bpy = b.bpy; me = bpy.data.meshes.new(name); me.from_pydata(V, [], F); me.materials.append(m)
    if smooth: me.shade_smooth()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    if b.parent is not None:
        bpy.context.view_layer.update(); o.parent = b.parent; o.matrix_parent_inverse = b.parent.matrix_world.inverted()
    return o


def _rock_tube(b, r, z0, z1, m, nz, na=72, rough=0.35, seed=0.0):
    """内側から見る、でこぼこの岩の筒"""
    from mathutils import noise as mn, Vector
    V, F = [], []
    for i in range(nz + 1):
        z = z0 + (z1 - z0) * i / nz
        for j in range(na):
            a = j / na * math.tau; c, s = math.cos(a), math.sin(a)
            n = mn.fractal(Vector((c * 1.6 + seed, s * 1.6, z * 0.45)), 0.9, 2.1, 5) * rough
            q = r + n * r * 0.35; V.append((q * c, q * s, z))
        if i: F += [((i - 1) * na + j, i * na + j, i * na + (j + 1) % na, (i - 1) * na + (j + 1) % na) for j in range(na)]
    return _mesh(b, 'tube', V, F, m)


def rock(b, heat=0.0, scale=1.0):
    """岩。heat 0＝ふつうの地層、1＝割れ目が光るマグマの近く"""
    m, g, p = mat(b, 'rock'); q = g.new('TexCoord').outputs['Object']; s = g.xyz(q)
    band = g.noise(g.vec(g.math('MULTIPLY', s[0], .12 * scale), g.math('MULTIPLY', s[1], .12 * scale), g.math('MULTIPLY', s[2], .9 * scale)), 1.0, 6, 0.6, 0.6)
    n = g.noise(q, 2.6 * scale, 9, 0.62)
    col = g.mix(g.math('MULTIPLY', n, 0.7), g.ramp(band, (0.3, (0.09, 0.05, 0.03)), (0.45, (0.34, 0.2, 0.11)), (0.55, (0.16, 0.12, 0.1)), (0.7, (0.42, 0.33, 0.24))), (0.05, 0.035, 0.03))
    if heat: col = g.mix(heat, col, (0.035, 0.018, 0.014))
    g.put(p.inputs['Base Color'], col); p.inputs['Roughness'].default_value = 0.82
    g.put(p.inputs['Normal'], g.bump(n, 0.9, 0.12))
    if heat:
        w = g.new('VectorMath', operation='ADD'); g.put(w.inputs[0], q); nn = g.noise(q, 1.1 * scale, 4); g.put(w.inputs[1], g.vec(nn, nn, nn))
        vo = g.new('TexVoronoi', feature='DISTANCE_TO_EDGE'); g.put(vo.inputs['Vector'], w.outputs[0]); vo.inputs['Scale'].default_value = 1.1 * scale
        k = g.math('POWER', g.math('SUBTRACT', 1.0, g.math('MULTIPLY', vo.outputs['Distance'], 7.0), True), 3.0)
        g.put(p.inputs['Emission Color'], g.ramp(k, (0.0, (0.5, 0.03, 0.0)), (0.6, (1.0, 0.2, 0.02)), (1.0, (1.0, 0.62, 0.2))))
        g.put(p.inputs['Emission Strength'], g.math('MULTIPLY', k, 2.0 * heat)); m.cycles.emission_sampling = 'NONE'
    return m


def hole(b, v):
    """夕方の校庭の芝生に、まっすぐ下へ続く丸い縦穴。v['hole']＝[x, y, 半径]"""
    R.field(b, v); bpy = b.bpy; hx, hy, r = v.get('hole', [1.2, 0.6, 0.9]); soil = None
    for o in list(bpy.data.objects):
        if o.type != 'MESH': continue
        if o.data.materials and o.data.materials[0] and o.data.materials[0].name.startswith('soil') and o.scale[0] > 1000: soil = o.data.materials[0]; bpy.data.objects.remove(o); continue
        if o.name.split('.')[0] == 'g' and math.hypot(o.location[0] - hx, o.location[1] - hy) < r + 0.35 + 0.45 * o.scale[0]: bpy.data.objects.remove(o)
    gr = [o for o in bpy.data.objects if o.name.split('.')[0] == 'g']; rnd = random.Random(12)      # 芝と土の境目：小さな株をまばらに
    for _ in range(260):
        a = rnd.uniform(0, 6.28); q = r + 0.45 + 1.5 * rnd.random() ** 0.6
        if rnd.random() > (q - r - 0.2) / 1.1: continue
        o = bpy.data.objects.new('g', rnd.choice(gr).data); bpy.context.collection.objects.link(o); k = rnd.uniform(0.2, 0.4)
        o.location = (hx + q * math.cos(a), hy + q * math.sin(a), 0); o.scale = (k, k, rnd.uniform(0.6, 1)); o.rotation_euler[2] = a
    na = 96; rings = [r, r + 0.12, r + 0.6, 6, 60, 6000]; V, F = [], []; rnd = random.Random(3)
    for i, q in enumerate(rings):
        for j in range(na):
            a = j / na * math.tau; w = (1 + 0.05 * math.sin(a * 5 + 1) + 0.03 * math.sin(a * 11)) if i < 3 else 1
            V.append((hx + q * w * math.cos(a), hy + q * w * math.sin(a), {0: -0.10, 1: 0.05, 2: 0.0}.get(i, 0.0)))
        if i: F += [((i - 1) * na + j, i * na + j, i * na + (j + 1) % na, (i - 1) * na + (j + 1) % na) for j in range(na)]
    dirt = pbr(b, (0.2, 0.115, 0.06), 0.95, scale=5, vary=0.5, bump=0.8, dist=0.04)
    ground = _mesh(b, 'ground', V, F, soil); g = R.G(soil.node_tree); bc = soil.node_tree.nodes['Principled BSDF'].inputs['Base Color']; old = bc.links[0].from_socket; q = g.new('NewGeometry').outputs['Position']
    ds = g.new('VectorMath', operation='DISTANCE'); g.put(ds.inputs[0], q); ds.inputs[1].default_value = (hx, hy, 0); n = g.noise(q, 5.0, 8, 0.65)      # 穴のまわりは、ほった土の色
    k = g.math('MULTIPLY', g.math('SUBTRACT', g.math('ADD', r + 0.95, g.math('MULTIPLY', n, 0.9)), ds.outputs['Value']), 2.5, True)
    g.put(bc, g.mix(k, old, g.mix(g.noise(q, 16, 6), (0.07, 0.035, 0.018), (0.27, 0.16, 0.085)))); g.put(soil.node_tree.nodes['Principled BSDF'].inputs['Normal'], g.bump(g.noise(q, 22, 7), 0.6, 0.03))
    m = rock(b, 0.0, 1.3); t = _rock_tube(b, r * 1.02, 0.0, -45, m, 220, rough=0.16); t.location = (hx, hy, -0.02)
    b.cyl((hx, hy, -45), r * 1.6, 0.1, glow_mat(b, (1.0, 0.33, 0.06), 9), verts=32)
    for _ in range(420):      # ほり出した土のかたまり
        a = rnd.uniform(0, 6.28); q = r * 1.04 + abs(rnd.gauss(0, 0.33)); k = rnd.uniform(0.012, 0.06)
        P = (hx + q * math.cos(a), hy + q * math.sin(a), k * 0.4)
        if _ == 0: first = b.ball(P, 1.0, dirt, subdiv=2); o = first
        else: o = first.copy(); bpy.context.collection.objects.link(o); o.location = P
        o.scale = (k, k * rnd.uniform(.6, 1.3), k * rnd.uniform(.5, 1)); o.rotation_euler = (0, 0, rnd.uniform(0, 3))
    area(b, (hx, hy, -7), (hx, hy, 0), r * 1.2, 260, (1.0, 0.4, 0.12))


def tunnel(b, v):
    """地球をつらぬく縦穴を、人が落ちていく（壁が上へ流れる）。heat 0〜1：深いほど熱い。単位 m"""
    from scene3d import person
    h = float(v.get('heat', 0)); start(b, 0.25 if h < 0.5 else 0.0); sp = float(v.get('speed', 60))
    env(b, (0.5, 0.68, 1.0) if h < 0.5 else (0.25, 0.07, 0.03), (0.2, 0.15, 0.12), (0, 0, 1), (1, 0.9, 0.8), 1.0, strength=0.6, ground=(0.35, 0.09, 0.03))
    b.group('wall', (0, 0, 0)); _rock_tube(b, 3.1, 40, -150 - sp, rock(b, h, 0.8), 700, rough=0.5); b.end()
    b.auto_objs['wall'] = {'loc': [(0, 0, 0), (0, 0, sp)], 'ease': 'linear'}
    b.cyl((0, 0, -148), 9, 0.1, glow_mat(b, (1.0, 0.38, 0.08) if h else (1.0, 0.5, 0.2), 14 if h else 4), verts=48)
    x, y, z = v.get('mina_at', [0, -0.85, 0]); b.group('mina', (x, y, z)); person(b, (x, y, z), MINT, v.get('mina', 'cheer'), rz=0); b.end(); enhance(b)
    b.auto_objs['mina'] = {'rx': [-64, -84], 'bob': 0.12, 'bobs': 2}
    area(b, (0.6, -1.5, 7.5), (0, 0, 0), 3.0, float(v.get('top_light', 900)) * (1 - 0.5 * h), (0.75, 0.86, 1.0) if h < 0.5 else (1.0, 0.75, 0.55))
    area(b, (0, 0, -11), (0, 0, 0), 4.5, 1500 + 1500 * h, (1.0, 0.42, 0.14))
    dust(b, (0, 0, -30), (4.2, 4.2, 70), 260, 0.012 + 0.012 * h, (1, 0.62, 0.3) if h else (1, 0.85, 0.65), 5, (0, 0, sp * 0.8))
    if h: haze(b, 110, (1.0, 0.2, 0.04), 0.5)
    else: haze(b, 60, (0.10, 0.055, 0.035), 0.6)
    _cam(b, v, ((1.3, -1.9, 3.4), (0, 0.1, -1.2), 24), {}); b.cam.data.clip_end = 1000


def _ocean(b, hole=None, size=260, n=330, amp=0.35, deep=(0.004, 0.03, 0.05), shallow=(0.02, 0.16, 0.17)):
    """海：近くは本当に波打つ形、遠くは細かい凹凸だけの平らな面"""
    from mathutils import noise as mn, Vector
    m, g, p = mat(b, 'ocean'); q = g.new('NewGeometry').outputs['Position']; z = g.xyz(q)[2]
    foam = g.math('MULTIPLY', g.math('MULTIPLY', g.math('SUBTRACT', z, amp * 0.62), 3.2 / amp, True), g.math('GREATER_THAN', g.noise(q, 1.7, 8, 0.7), 0.5))
    if hole:      # 穴のふちは、白くくだける泡（まだら）
        ds = g.new('VectorMath', operation='DISTANCE'); g.put(ds.inputs[0], q); ds.inputs[1].default_value = (hole[0], hole[1], 0)
        k = g.math('SUBTRACT', 1.0, g.math('MULTIPLY', g.math('ABSOLUTE', g.math('SUBTRACT', ds.outputs['Value'], hole[2] * 1.25)), 1.5 / hole[2]), True)
        foam = g.math('MULTIPLY', k, g.ramp(g.noise(q, 4.5, 10, 0.75, 0.6), (0.42, (0, 0, 0)), (0.62, (1, 1, 1))))
    g.put(p.inputs['Base Color'], g.mix(foam, g.mix(g.math('MULTIPLY', g.math('ADD', z, amp), 0.6 / amp, True), deep, shallow), (0.8, 0.85, 0.86)))
    g.put(p.inputs['Roughness'], g.math('ADD', g.math('MULTIPLY', foam, 0.6), 0.07)); p.inputs['IOR'].default_value = 1.33
    g.put(p.inputs['Normal'], g.bump(g.noise(q, 1.3, 9, 0.62, 0.4), 0.35, 0.16))
    h0 = lambda x, y: amp * (0.75 * mn.fractal(Vector((x * 0.05, y * 0.11, 1.3)), 0.8, 2.0, 6) + 0.45 * math.sin(y * 0.16 + 1.7 * mn.noise(Vector((x * 0.03, y * 0.03, 0)))))
    V, F = [], []; gr = lambda k: (abs(k) ** 1.7) * (1 if k > 0 else -1) * size / 2; cx, cy, r = hole or (0, 0, 0)
    for i in range(n + 1):
        for j in range(n + 1):
            x, y = cx + gr(2 * i / n - 1), cy + gr(2 * j / n - 1); d = math.hypot(x - cx, y - cy); f = max(0, 1 - d / (size / 2)) ** 0.5; hh = h0(x, y) * min(1, f * 1.6)
            if hole:
                if d < r * 1.5: q_ = max(d, 1e-3); t = r + (d / 1.5) * 0.34; x, y = cx + (x - cx) / q_ * max(d, t), cy + (y - cy) / q_ * max(d, t); d = max(d, t)
                hh = hh * min(1, max(0, (d - r) / 2.5)) + 0.24 * (1 + 0.5 * mn.noise(Vector((x * 1.4, y * 1.4, 0)))) * math.exp(-((d - r * 1.4) / (r * 0.3)) ** 2) - 0.35 * math.exp(-((d - r) / (r * 0.12)) ** 2)
            V.append((x, y, hh))
    for i in range(n):
        for j in range(n):
            a = i * (n + 1) + j; mx = cx + gr(2 * (i + .5) / n - 1); my = cy + gr(2 * (j + .5) / n - 1)
            if hole and math.hypot(mx - cx, my - cy) < r * 0.98: continue
            F.append((a, a + n + 1, a + n + 2, a + 1))
    _mesh(b, 'waves', V, F, m); V, F = [], []      # 遠くの海（近くの波の下には敷かない＝穴の中に見えない）
    for i, q in enumerate((size * 0.42, 600, 60000)): V += [(cx + q * math.cos(j / 96 * math.tau), cy + q * math.sin(j / 96 * math.tau), -0.25) for j in range(96)]; F += [((i - 1) * 96 + j, i * 96 + j, i * 96 + (j + 1) % 96, (i - 1) * 96 + (j + 1) % 96) for j in range(96)] if i else []
    _mesh(b, 'far', V, F, m)
    return m


def sea(b, v):
    """海。sky: 'dawn'（日の出）/ 'day'。hole＝[x, y, 半径] で海に穴。shore＝true で砂浜。単位 m"""
    from scene3d import person
    dawn = v.get('sky', 'dawn') == 'dawn'; el = float(v.get('sun', 0.035)); d = (0.02, 1, el) if dawn else (-0.7, 0.5, 0.55); start(b, 0.1)
    if dawn: env(b, (0.08, 0.18, 0.46), (0.95, 0.42, 0.2), d, (1, 0.6, 0.28), 1.6, cloud=0.5, strength=0.8, cloud_col=(1.0, 0.55, 0.4), ground=(0.5, 0.22, 0.12))
    else: env(b, (0.07, 0.25, 0.7), (0.62, 0.8, 0.95), d, (1, 0.95, 0.85), 3.0, cloud=0.55, strength=1.0, cloud_col=(1, 1, 1), ground=(0.2, 0.4, 0.5))
    ho = v.get('hole'); bpy = b.bpy
    if v.get('shore'): _shore(b)
    else: _ocean(b, ho)
    if ho:
        hx, hy, r = ho; m, g, p = mat(b, 'waterwall'); q = g.new('TexCoord').outputs['Object']; s = g.xyz(q)
        f = g.noise(g.vec(s[0], s[1], g.math('MULTIPLY', s[2], 0.18)), 3.2, 8, 0.65); g.put(p.inputs['Base Color'], g.ramp(f, (0.35, (0.004, 0.06, 0.09)), (0.6, (0.03, 0.3, 0.34)), (0.72, (0.85, 0.93, 0.95)))); p.inputs['Roughness'].default_value = 0.12
        g.put(p.inputs['Emission Color'], (0.02, 0.22, 0.27, 1)); p.inputs['Emission Strength'].default_value = 0.5
        t = _rock_tube(b, r * 1.25, 0.17, -26, m, 120, rough=0.12); t.location = (hx, hy, 0)
        b.cyl((hx, hy, -26), r * 1.5, 0.1, (0.002, 0.01, 0.015), verts=32)
        w = pbr(b, (0.9, 0.95, 0.97), 0.25, vary=0.05); rnd = random.Random(2)      # しぶき
        b.group('splash', (hx, hy, 0)); first = None
        for _ in range(520):
            a = rnd.uniform(0, 6.28); q = r * (0.75 + 0.75 * rnd.random()); h = abs(rnd.gauss(0, 1.0)) * (1.5 - q / r * 0.5); k = rnd.uniform(0.008, 0.034)
            P = (hx + q * math.cos(a), hy + q * math.sin(a), h)
            if first is None: first = b.ball(P, 1.0, w, subdiv=2); o = first
            else: o = first.copy(); bpy.context.collection.objects.link(o); o.location = P
            o.scale = (k, k, k * rnd.uniform(1, 1.8))
        b.end(); b.auto_objs['splash'] = {'loc': [(hx, hy, -0.9), (hx, hy, 0.5)], 'ease': 'out'}
    if v.get('mina'):
        x, y, z = (list(v.get('mina_at', [0, 0])) + [0])[:3]; b.group('mina', (x, y, z)); person(b, (x, y, z), MINT, v['mina'], rz=math.radians(v.get('mina_rz', 180))); b.end()
    enhance(b)
    if dawn:
        l = math.sqrt(1 + el * el); D = 9000.0; b.group('sun', (0.02 * D, D / l, D * el / l)); b.ball((0.02 * D, D / l, D * el / l), 150, glow_mat(b, (1.0, 0.62, 0.25), 16), subdiv=4); b.end()
        sun(b, (0.02, 1, max(el, 0.05)), 4.5, (1, 0.55, 0.25), 0.02); area(b, (3, -9, 7), (0, 0, 1), 7, 420, (0.55, 0.68, 1.0))
        haze(b, 5200, (1.0, 0.46, 0.22), 0.75, top=260)
    else: sun(b, d, 5.5, (1, 0.95, 0.86)); haze(b, 5200, (0.6, 0.78, 0.92), 0.8)
    _cam(b, v, ((3.2, -7.5, 2.4), (0, 0, 1.6), 28), {}); b.cam.data.clip_end = 1e5


def _shore(b):
    """波打ちぎわの砂浜（手前 y<2 が砂、奥が海）"""
    from mathutils import noise as mn, Vector
    _ocean(b, (0, 131, 0.01), size=258, n=260, amp=0.3)
    m, g, p = mat(b, 'sand'); q = g.new('NewGeometry').outputs['Position']; s = g.xyz(q); w = g.math('SUBTRACT', 1.0, g.math('MULTIPLY', g.math('SUBTRACT', s[2], 0.05), 7.0), True)      # 水ぎわほどぬれて暗く、空を映す
    dry = g.mix(g.noise(q, 9, 8, 0.7), (0.30, 0.2, 0.13), (0.52, 0.39, 0.27)); g.put(p.inputs['Base Color'], g.mix(w, dry, (0.10, 0.065, 0.045))); g.put(p.inputs['Roughness'], g.math('SUBTRACT', 0.92, g.math('MULTIPLY', w, 0.78)))
    g.put(p.inputs['Normal'], g.bump(g.math('ADD', g.noise(q, 60, 4), g.math('MULTIPLY', g.noise(q, 3.5, 6), 1.6)), 0.35, 0.03)); V, F, n = [], [], 200
    for i in range(n + 1):
        for j in range(n + 1):
            x, y = (i / n - 0.5) * 60, -22 + j / n * 30; e = y - 2.4 - 0.9 * math.sin(x * 0.21) - 0.5 * math.sin(x * 0.53 + 1); V.append((x, y, 0.06 - 0.075 * e * (1 if e < 0 else 1.4) + 0.05 * mn.fractal(Vector((x * .5, y * .5, 0)), 0.9, 2.1, 5)))
    for i in range(n):
        for j in range(n): a = i * (n + 1) + j; F.append((a, a + n + 1, a + n + 2, a + 1))
    _mesh(b, 'sand', V, F, m); fm, g, p = mat(b, 'foamline'); q = g.new('NewGeometry').outputs['Position']; p.inputs['Base Color'].default_value = (0.9, 0.9, 0.9, 1); p.inputs['Roughness'].default_value = 0.5      # 寄せる波の白いふち
    g.put(p.inputs['Alpha'], g.ramp(g.noise(q, 3.2, 10, 0.75, 0.6), (0.44, (0, 0, 0)), (0.6, (0.9, 0.9, 0.9)))); V, F = [], []
    for i in range(241):
        x = (i / 240 - 0.5) * 60; e = 2.4 + 0.9 * math.sin(x * 0.21) + 0.5 * math.sin(x * 0.53 + 1) + 0.25 * math.sin(x * 1.7)
        for k, (dy, z) in enumerate(((-0.25, 0.10), (0.15, 0.12), (0.9, 0.10), (1.9, 0.12))): V.append((x, e + dy, z))
        if i: F += [((i - 1) * 4 + k, i * 4 + k, i * 4 + k + 1, (i - 1) * 4 + k + 1) for k in range(3)]
    b.group('surf', (0, 0, 0)); _mesh(b, 'surf', V, F, fm); b.end(); b.auto_objs['surf'] = {'loc': [(0, 0.7, 0), (0, -0.35, 0.03)], 'ease': 'inout'}


SCENES = {'hole': hole, 'tunnel': tunnel, 'sea': sea}


# ---------------- 年越しそば（12/31） ----------------
def noodle_mat(b, k=1.0):
    m, g, p = mat(b, 'noodle'); q = g.new('TexCoord').outputs['Object']
    c = g.mix(g.noise(q, 7 * k, 6), (0.26, 0.17, 0.10), (0.50, 0.37, 0.24)); sp = g.ramp(g.noise(q, 55 * k, 3), (0.30, (0.45, 0.4, 0.36)), (0.40, (1, 1, 1)))      # そば殻のつぶ
    g.put(p.inputs['Base Color'], g.mix(1.0, c, sp, 'MULTIPLY')); p.inputs['Roughness'].default_value = 0.3; p.inputs['Coat Weight'].default_value = 0.7; p.inputs['Coat Roughness'].default_value = 0.08
    p.inputs['Subsurface Weight'].default_value = 0.12; p.inputs['Subsurface Scale'].default_value = 0.05 / k; return m


def curve(b, pts, r, m, square=False, name='strand'):
    """なめらかなひも。square＝そばのような四角い断面"""
    bpy = b.bpy; cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; sp = cu.splines.new('NURBS'); sp.points.add(len(pts) - 1)
    for q, w in zip(sp.points, pts): q.co = (*w, 1)
    sp.use_endpoint_u = True; sp.order_u = 4; cu.resolution_u = 4; cu.bevel_depth = r; cu.bevel_resolution = 0 if square else 4; cu.use_fill_caps = True; cu.materials.append(m)
    o = bpy.data.objects.new(name, cu); bpy.context.collection.objects.link(o)
    if b.parent is not None: bpy.context.view_layer.update(); o.parent = b.parent; o.matrix_parent_inverse = b.parent.matrix_world.inverted()
    return o


def soba(b, v):
    """どんぶりの年越しそば（単位 cm）。つゆ・ねぎ・かまぼこ・湯気。lift＝はしで持ち上げた麺"""
    start(b, 0.2); env(b, (0.08, 0.08, 0.13), (0.4, 0.27, 0.17), (-1, 0.6, 0.6), (1, 0.72, 0.45), 1.0, strength=0.5, ground=(0.1, 0.06, 0.035)); bpy = b.bpy; rnd = random.Random(4)
    b.box((0, 30, -1), (110, 75, 1), R.wood(b, 0.09, ((0.05, 0.018, 0.008), (0.22, 0.09, 0.035)), 0.7), bevel=0.4)
    b.box((0, 130, 30), (220, 2, 90), pbr(b, (0.33, 0.24, 0.17), 0.9, scale=0.02))
    wn = glow_mat(b, (0.02, 0.035, 0.09), 1.2); fr = pbr(b, (0.10, 0.05, 0.03), 0.6)      # 夜の窓と除夜の明かり
    b.box((-30, 127, 34), (26, 0.5, 20), wn); b.box((-30, 126, 34), (0.8, 0.8, 20), fr); b.box((-30, 126, 34), (26, 0.8, 0.8), fr)
    for x, z, r in ((22, 38, 3.4), (38, 44, 2.6), (52, 36, 3.0), (30, 24, 1.8)): b.ball((x, 118, z), r, glow_mat(b, (1.0, 0.5, 0.18), 8))
    before = {o.name for o in bpy.data.objects}
    prof = [(0, 0.4), (3.6, 0.4), (3.7, 0), (4.2, 0), (4.3, 0.9), (6.6, 2.6), (8.9, 5.4), (9.9, 8.6), (10.05, 8.75), (9.75, 8.7), (8.6, 5.6), (6.4, 3.1), (3.5, 1.7), (0, 1.5)]
    V, F, n = [], [], 128
    for i, (r, z) in enumerate(prof):
        for j in range(n): a = j / n * math.tau; V.append((r * math.cos(a), r * math.sin(a), z))
        if i: F += [((i - 1) * n + j, (i - 1) * n + (j + 1) % n, i * n + (j + 1) % n, i * n + j) for j in range(n)]
    m, g, p = mat(b, 'bowl'); z = g.xyz(g.new('TexCoord').outputs['Object'])[2]; q = g.new('TexCoord').outputs['Object']; band = g.math('MULTIPLY', g.math('GREATER_THAN', z, 6.9), g.math('LESS_THAN', z, 7.5))
    g.put(p.inputs['Base Color'], g.mix(band, g.mix(g.noise(q, 0.9, 6), (0.012, 0.03, 0.07), (0.03, 0.075, 0.15)), (0.75, 0.7, 0.6))); p.inputs['Roughness'].default_value = 0.14; p.inputs['Coat Weight'].default_value = 1.0
    b.group('bowl', (0, 0, 0)); _mesh(b, 'bowl', V, F, m).modifiers.new('s', 'SUBSURF').render_levels = 2; b.end()
    m, g, p = mat(b, 'broth'); q = g.new('NewGeometry').outputs['Position']; oil = g.new('TexVoronoi'); g.put(oil.inputs['Vector'], q); oil.inputs['Scale'].default_value = 1.1
    g.put(p.inputs['Base Color'], g.mix(g.math('LESS_THAN', oil.outputs['Distance'], 0.22), (0.045, 0.012, 0.003), (0.13, 0.05, 0.012))); p.inputs['Roughness'].default_value = 0.04; g.put(p.inputs['Normal'], g.bump(g.noise(q, 0.8, 3), 0.12, 0.08)); b.cyl((0, 0, 6.5), 9.05, 0.02, m, verts=96)
    nm = noodle_mat(b)
    for k in range(150):      # 麺：うねりながら、つゆから出入りする
        a, q0 = rnd.uniform(0, 6.28), rnd.uniform(0, 5.4); x, y = q0 * math.cos(a), q0 * math.sin(a); h = rnd.uniform(0, 6.28); P = []; top = 6.55 + rnd.random() ** 2 * 1.5
        for i in range(16):
            d = math.hypot(x, y); lim = 7.6
            if d > lim: h = math.atan2(-y, -x) + rnd.uniform(-0.9, 0.9)
            P.append((x, y, min(8.4, top + 0.5 * math.sin(i * 0.8 + k) - 0.012 * d * d * 1.0 - 0.1 + (0.5 if d < 4 else 0)))); h += rnd.gauss(0.15, 0.32); x += 1.0 * math.cos(h); y += 1.0 * math.sin(h)
        curve(b, P, 0.1, nm, True)
    gm = [pbr(b, c, 0.35, scale=3, vary=0.25, coat=0.5, sss=0.2, sss_r=0.1) for c in ((0.12, 0.36, 0.05), (0.42, 0.6, 0.2), (0.75, 0.82, 0.55))]
    for k in range(95):      # ねぎ
        a, q0 = rnd.uniform(0, 6.28), abs(rnd.gauss(0, 1.7)); bpy.ops.mesh.primitive_torus_add(major_radius=rnd.uniform(0.2, 0.36), minor_radius=0.075, major_segments=20, minor_segments=8, location=(3.1 + q0 * math.cos(a), -2.4 + q0 * math.sin(a), 8.15 + rnd.uniform(0, 0.55) - q0 * 0.12), rotation=(rnd.uniform(-.7, .7), rnd.uniform(-.7, .7), 0))
        o = bpy.context.object; o.scale[2] = 2.4; o.data.materials.append(rnd.choice(gm)); bpy.ops.object.shade_smooth()
    kw = pbr(b, (0.93, 0.9, 0.86), 0.35, vary=0.03, coat=0.4, sss=0.3, sss_r=0.3); kp = pbr(b, (0.9, 0.2, 0.32), 0.35, vary=0.05, coat=0.4, sss=0.2, sss_r=0.2)
    for i in range(2):      # かまぼこ
        x, y, rz = -4.6 + i * 1.1, 1.9 - i * 1.5, 0.5
        for rr, mm, hh in ((1.95, kp, 0.62), (1.72, kw, 0.66)):
            na = 40; A = [(rr * math.cos(t / na * math.pi), rr * 1.0 * math.sin(t / na * math.pi)) for t in range(na + 1)]; VV = [(ax, -hh / 2, az) for ax, az in A] + [(ax, hh / 2, az) for ax, az in A]; N = na + 1
            FF = [tuple(range(N)), tuple(range(2 * N - 1, N - 1, -1))] + [(j, j + 1, N + j + 1, N + j) for j in range(na)] + [(0, N, 2 * N - 1, N - 1)]
            o = _mesh(b, 'kama', VV, FF, mm, False); o.location = (x, y, 7.6 + i * 0.12); o.rotation_euler = (-0.45, 0, rz)
    if v.get('many'):      # 同じ丼を机いっぱいに並べる（形は使い回す）
        col = bpy.data.collections.new('set'); keep = [o for o in bpy.context.collection.objects if o.type in ('MESH', 'CURVE') and o.name not in before]
        for o in keep: col.objects.link(o)
        for ix in range(-3, 4):
            for iy in range(-1, 6):
                if (ix, iy) == (0, 0): continue
                e = bpy.data.objects.new('inst', None); e.instance_type = 'COLLECTION'; e.instance_collection = col; bpy.context.collection.objects.link(e); e.location = (ix * 24 + rnd.uniform(-1, 1), iy * 24 + rnd.uniform(-1, 1), 0); e.rotation_euler[2] = rnd.uniform(-0.5, 0.5)
    if v.get('lift'):      # はしで持ち上げた麺
        zz = 17.0; b.group('lift', (0, 0, 0)); lx, ly = 1.2, -1.6
        for k in range(26):
            ox, oy = rnd.gauss(0, 0.62), rnd.gauss(0, 0.3); s = rnd.choice([-1, 1]); low = 6.3
            curve(b, [(lx + ox * 1.9 + s * .5, ly + oy * 2.4 - 0.7, low), (lx + ox * 1.35 + s * .32, ly + oy * 1.5 - 0.62, 9.5), (lx + ox * 1.05, ly + oy - .5, 13), (lx + ox, ly + oy - 0.34, zz - 0.3), (lx + ox, ly + oy * .4, zz + 0.18 + abs(oy) * .4), (lx + ox, ly + oy + 0.34, zz - 0.4), (lx + ox * 1.1, ly + oy + .5, 13.2), (lx + ox * 1.5 + rnd.gauss(0, .2), ly + oy * 1.6 + .6, 9.4), (lx + ox * 2.0, ly + oy * 2.4 + 0.7, low)], 0.1, nm, True)
        ch = pbr(b, (0.28, 0.035, 0.02), 0.2, coat=1.0, vary=0.15)
        for dy, dz in ((-0.27, -0.12), (0.27, -0.12)):
            R._bar(b, (lx - 2.6, ly + dy * .6, zz + dz), (lx + 20, ly + dy * 2.2, zz + 4.4 + dz), 0.26, ch)
        b.end(); b.auto_objs['lift'] = {'loc': [(0, 0, -0.5), (0, 0, 0.7)], 'ease': 'inout'}
    for (x, y, h, w, s) in ((-2, 1, 17, 5.5, 1), (2.6, 0, 21, 5, 2), (0, 3, 25, 7, 3)): _steam(b, (x, y, 7.6), h, w, s)
    area(b, (-32, 26, 40), (0, 0, 6), 22, 42000, (1.0, 0.72, 0.42)); area(b, (32, -30, 34), (0, 0, 6), 34, 9000, (0.55, 0.68, 1.0)); area(b, (6, 40, 22), (0, 0, 10), 16, 15000, (1.0, 0.8, 0.6))
    dust(b, (0, 2, 16), (26, 22, 20), 40, 0.04, (1, 0.75, 0.45), 4, (0.8, 0.3, 0.9))
    _cam(b, v, ((3, -25, 21), (0, 0, 7.5), 40), {}, dof=9.0, unit=0.01)


def _steam(b, base, h, w, seed):
    """湯気：カメラに向く薄い面に、のぼるもやを描く"""
    m, g, p = mat(b, 'shaft'); g.N.remove(p); q = g.new('TexCoord').outputs['Object']; s = g.xyz(q)
    n = g.noise(g.vec(g.math('ADD', g.math('MULTIPLY', s[0], 0.42), seed * 3.7), 0.0, g.math('MULTIPLY', s[2], 0.17)), 1.0, 8, 0.6, 1.6); u = g.math('DIVIDE', s[2], h); e = g.math('SUBTRACT', 1.0, g.math('POWER', g.math('ABSOLUTE', g.math('DIVIDE', s[0], w)), 2.0), True)
    k = g.math('MULTIPLY', g.ramp(n, (0.46, (0, 0, 0)), (0.78, (1, 1, 1))), g.math('MULTIPLY', e, g.math('MULTIPLY', g.math('MULTIPLY', u, 5.0, True), g.math('SUBTRACT', 1.0, u, True))))
    em = g.new('Emission'); em.inputs[0].default_value = (1.0, 0.9, 0.8, 1); em.inputs[1].default_value = 0.75; mx = g.new('MixShader'); g.put(mx.inputs[0], g.math('MULTIPLY', k, 0.34)); g.L.new(g.new('BsdfTransparent').outputs[0], mx.inputs[1]); g.L.new(em.outputs[0], mx.inputs[2]); g.L.new(mx.outputs[0], g.N['Material Output'].inputs['Surface'])
    b.group(f'steam{seed}', base); o = _mesh(b, 'steam', [(-w, 0, 0), (w, 0, 0), (w, 0, h), (-w, 0, h)], [(0, 1, 2, 3)], m, False); o.matrix_parent_inverse.identity(); o.visible_shadow = o.visible_glossy = o.visible_diffuse = False
    b.end(); b.auto_objs[f'steam{seed}'] = {'loc': [base, (base[0] + 0.5, base[1], base[2] + 1.6)], 'ease': 'linear'}


def grow(b, o, k):
    """ひもがのびていく（カットの長さに合わせて、曲線の終わりを動かす）"""
    o.data.bevel_factor_mapping_end = 'SPLINE'; n = getattr(b, 'nframes', 96)
    for i in range(9): t = i / 8; o.data.bevel_factor_end = k[0] + (k[1] - k[0]) * t * t * (3 - 2 * t); o.data.keyframe_insert('bevel_factor_end', frame=int(t * (n - 1)))


def strand(b, v):
    """立ちのぼる1本の麺：v['strand']＝[x, y, 高さ, 太さ]。grow でのびる"""
    x, y, h, r = v['strand'][:4]; n = 26; w = v['strand'][4] if len(v['strand']) > 4 else r * 3.2
    o = curve(b, [(x + w * math.sin(i * 0.9) * min(1, i / 3), y + w * math.cos(i * 0.7) * min(1, i / 3), h * i / n) for i in range(n + 1)], r, noodle_mat(b, 0.4 / r)); grow(b, o, v.get('grow', [1, 1])); return o


def wrap(b, v):
    """地球の表面にそって置いた1本：v['wrap']＝{km, dir（度）, color: noodle/vessel}"""
    w = v['wrap']; km = w['km']; a = km / 6371.0; d = math.radians(w.get('dir', 0)); n = max(24, int(a * 26)); r = w.get('r', 0.07); m = noodle_mat(b, 0.5) if w.get('color') != 'vessel' else vessel_mat(b)
    P = []
    for i in range(n + 1):
        t = (i / n - w.get('from', 0.5)) * a; off = 0.05 * math.sin(i * 1.3) * (r / 0.07); q = 10.05 + r * 0.6; hx, hy = math.cos(d), math.sin(d)
        P.append((q * math.sin(t) * hx - off * hy, q * math.sin(t) * hy + off * hx, q * math.cos(t)))
    o = curve(b, P, r, m); grow(b, o, v.get('grow', [1, 1])); b.auto_objs['planet'] = {'spin': 0}; return o


def parallels(b, v):
    """緯度の輪（北ほど小さい）。v['parallels']＝[[緯度, 色], ...]。日本は +Z、北は +Y の側"""
    from mathutils import Vector
    t = math.radians(R.LAT_TURN); N = Vector((0, math.sin(t), math.cos(t)))
    for lat, col in v['parallels']:
        l = math.radians(lat); b.bpy.ops.mesh.primitive_torus_add(major_radius=10.03 * math.cos(l), minor_radius=0.035, major_segments=256, minor_segments=10, location=N * 10.03 * math.sin(l), rotation=N.to_track_quat('Z', 'Y').to_euler())
        o = b.bpy.context.object; o.data.materials.append(glow_mat(b, {'orange': (1.0, 0.42, 0.08), 'mint': (0.1, 0.9, 0.62)}[col], 4)); o.visible_shadow = False
    b.auto_objs['planet'] = {'spin': 0}


def vessel_mat(b):
    m, g, p = mat(b, 'vesselred'); p.inputs['Base Color'].default_value = (0.7, 0.03, 0.03, 1); p.inputs['Roughness'].default_value = 0.3; p.inputs['Coat Weight'].default_value = 0.8
    p.inputs['Emission Color'].default_value = (1, 0.05, 0.04, 1); p.inputs['Emission Strength'].default_value = 0.6; return m


def moonline(b, v):
    """地球から月へのびる1本のそば（距離は縮めて表示）。grow 0〜1 は anim の objs.line.scale で"""
    R.earth(b, dict(v, spike=None, scene='earth')); bpy = b.bpy
    M = (9.0, 30.0, 26.0); m, g, p = mat(b, 'moon'); q = g.new('TexCoord').outputs['Object']
    vo = g.new('TexVoronoi'); g.put(vo.inputs['Vector'], q); vo.inputs['Scale'].default_value = 1.6; vo2 = g.new('TexVoronoi'); g.put(vo2.inputs['Vector'], q); vo2.inputs['Scale'].default_value = 4.5
    sea_ = g.ramp(g.noise(q, 0.42, 5, 0.5), (0.45, (0.3, 0.3, 0.31)), (0.6, (0.92, 0.9, 0.86))); g.put(p.inputs['Base Color'], sea_); p.inputs['Roughness'].default_value = 0.95
    cr = lambda t, k: g.ramp(t.outputs['Distance'], (0.0, (0, 0, 0)), (k * .8, (0.25,) * 3), (k, (1, 1, 1)), (k * 1.5, (0.55,) * 3))
    g.put(p.inputs['Normal'], g.bump(g.math('ADD', g.math('ADD', cr(vo, 0.3), g.math('MULTIPLY', cr(vo2, 0.33), 0.4)), g.math('MULTIPLY', g.noise(q, 4, 9, 0.65), 0.6)), 0.9, 0.12))
    b.group('moon', M); bpy.ops.mesh.primitive_uv_sphere_add(radius=2.73, segments=192, ring_count=96, location=M); o = bpy.context.object; bpy.ops.object.shade_smooth(); o.data.materials.append(m); o.parent = b.parent; o.matrix_parent_inverse = b.parent.matrix_world.inverted(); b.end()
    A = (0, 0, 10.0); n = 28; nm = noodle_mat(b, 0.5); nm.node_tree.nodes['Principled BSDF'].inputs['Emission Color'].default_value = (0.9, 0.62, 0.36, 1); nm.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 0.35
    pts = []
    for i in range(n + 1):
        k = i / n; w = math.sin(math.pi * k); pts.append(tuple(a + (c - a) * k * 0.93 for a, c in zip(A, M))); x, y, z = pts[-1]; pts[-1] = (x + w * 1.7 * math.sin(k * 7.5), y + w * 0.8 * math.cos(k * 6), z + w * 1.0 * math.sin(k * 9 + 1))
    o = curve(b, pts, 0.12, nm); o.data.bevel_factor_end = 1.0
    if v.get('grow'):      # のびていく：曲線の終わりを動かす
        grow(b, o, v['grow'])
    _cam(b, v, ((-14, -30, 24), (3, 10, 15), 26), {}); b.cam.data.clip_end = 1000


SCENES.update({'soba': soba, 'moonline': moonline})


# ---------------- 初日の出（1/1） ----------------
def cloudsea(b, v):
    """雲の上：旅客機と朝日。単位 m。plane は auto で少しゆれ、雲が後ろへ流れる"""
    from mathutils import noise as mn, Vector
    start(b, 0.1); el = float(v.get('sun', 0.05)); az = float(v.get('az', 0.25)); d = (az, 1, el); bpy = b.bpy
    env(b, (0.05, 0.13, 0.42), (1.0, 0.46, 0.2), d, (1, 0.66, 0.3), 4.5, cloud=0.12, strength=0.8, cloud_col=(1.0, 0.6, 0.45), ground=(0.7, 0.34, 0.24))
    m, g, p = mat(b, 'cloudsea'); p.inputs['Base Color'].default_value = (0.97, 0.96, 0.97, 1); p.inputs['Roughness'].default_value = 1; p.inputs['Subsurface Weight'].default_value = 0.8; p.inputs['Subsurface Scale'].default_value = 30.0; p.inputs['Emission Color'].default_value = (1.0, 0.62, 0.5, 1); p.inputs['Emission Strength'].default_value = 0.12
    q = g.new('NewGeometry').outputs['Position']; g.put(p.inputs['Normal'], g.bump(g.noise(g.new('TexCoord').outputs['Object'], 0.09, 10, 0.75), 0.9, 6.0)); V, F, n = [], [], 340
    for i in range(n + 1):
        for j in range(n + 1):
            x = (i / n - 0.5) * 2600 * (1 + j / n * 2.4); y = -260 + (j / n) ** 1.5 * 6500; P = Vector((x * 0.0042, y * 0.0042, 0.7))
            h = 0; k_, am = 1.0, 1.0
            for o_ in range(6): h += am * (abs(mn.noise(P * k_ + Vector((o_ * 7.3, 0, 0)))) * 2) ** 0.8; k_ *= 2.13; am *= 0.5
            V.append((x, y, -108 + 62 * h))
    for i in range(n):
        for j in range(n): a = i * (n + 1) + j; F.append((a, a + n + 1, a + n + 2, a + 1))
    b.group('clouds', (0, 0, 0)); _mesh(b, 'clouds', V, F, m); b.end(); b.auto_objs['clouds'] = {'loc': [(0, 0, 0), (float(v.get('flow', 90)), 0, 0)], 'ease': 'linear'}
    b.box((0, 20000, -90), (60000, 14000, 1), m)
    if v.get('plane', True): airplane(b)
    enhance(b); l = math.sqrt(1 + az * az + el * el); D = 16000.0; b.ball(tuple(D * c / l for c in d), 260, glow_mat(b, (1.0, 0.66, 0.28), 18), subdiv=4)
    sun(b, (az, 1, max(el, 0.09)), 5.5, (1, 0.56, 0.28), 0.03); area(b, (30, -70, 60), (0, 0, 0), 70, 60000, (0.55, 0.68, 1.0)); haze(b, 5200, (1.0, 0.5, 0.27), 0.8, top=200)
    _cam(b, v, ((34, -52, 14), (0, 0, 0), 32), {}); b.cam.data.clip_end = 2e5


def airplane(b):
    """双発の旅客機（全長約60m。機首は -X＝西へ）"""
    w = pbr(b, (0.86, 0.87, 0.9), 0.22, scale=0.3, vary=0.04, coat=0.8); gr = pbr(b, (0.35, 0.37, 0.42), 0.35, metal=0.6, scale=0.5); dk = pbr(b, (0.015, 0.018, 0.025), 0.1, coat=1.0); tl = pbr(b, (0.05, 0.42, 0.36), 0.25, coat=0.8, vary=0.05); lit = glow_mat(b, (1.0, 0.78, 0.45), 3)
    b.group('plane', (0, 0, 0)); prof = [(-30, 0.05, -0.7), (-29.4, 0.75, -0.6), (-28, 1.55, -0.35), (-26, 2.25, -0.1), (-23, 2.8, 0), (-19, 2.95, 0), (12, 2.95, 0), (18, 2.55, 0.35), (24, 1.6, 1.1), (29, 0.6, 1.8), (30.5, 0.1, 2.0)]; V, F, n = [], [], 48
    for i, (x, r, z) in enumerate(prof):
        for j in range(n): a = j / n * math.tau; V.append((x, r * math.cos(a), z + r * math.sin(a)))
        if i: F += [((i - 1) * n + j, (i - 1) * n + (j + 1) % n, i * n + (j + 1) % n, i * n + j) for j in range(n)]
    _mesh(b, 'body', V, F, w).modifiers.new('s', 'SUBSURF').render_levels = 1
    def wing(root, tip, cr, ct, th, m, up=False):
        V = []
        for (x, y, z), c, t in ((root, cr, th), (tip, ct, th * 0.35)):
            for u, h in ((0, 0), (0.12, 0.5), (0.4, 0.62), (1, 0.03), (1, -0.03), (0.4, -0.4), (0.12, -0.35)): V.append((x + u * c, y + (h * t if up else 0), z + (0 if up else h * t)))
        F = [(i, (i + 1) % 7, 7 + (i + 1) % 7, 7 + i) for i in range(7)] + [tuple(range(7)), tuple(range(13, 6, -1))]; _mesh(b, 'wing', V, F, m, False)
    for s in (-1, 1):
        wing((-9, s * 2.2, -1.5), (9.5, s * 30, 1.4), 12.5, 2.6, 1.5, w); wing((9.5, s * 30, 1.4), (12, s * 31.2, 3.8), 2.6, 1.0, 0.4, tl); wing((22, s * 1.0, 1.6), (28, s * 10.5, 2.4), 5.6, 2.0, 0.6, w)
        c = (-4.2, s * 9.6, -3.0); b.cyl(c, 1.75, 5.6, w, rot=(0, math.pi / 2, 0), verts=40); b.cyl((c[0] - 2.72, c[1], c[2]), 1.5, 0.3, dk, rot=(0, math.pi / 2, 0), verts=40); b.cone((c[0] + 3.6, c[1], c[2]), 1.4, 0.5, 2.2, gr, verts=32, rot=(0, math.pi / 2, 0)); b.box((c[0] + 1, c[1], c[2] + 1.6), (2.6, 0.18, 0.8), w)
        for i in range(44):
            if i in (12, 28): continue
            b.box((-22.4 + i * 0.86, s * 2.9, 0.62), (0.15, 0.07, 0.22), lit if (i * 7 + 3) % 5 else dk, bevel=0.04)
        b.box((-27.35, s * 0.85, 0.95), (0.6, 0.55, 0.26), dk, rot=(0, -0.42, 0), bevel=0.08)
    wing((20, 0, 2.4), (27.5, 0, 11.5), 8.0, 3.2, 0.9, tl, True)
    b.end(); b.auto_objs['plane'] = {'bob': 0.5, 'bobs': 1, 'rx': [-2.5, 2.5]}


def bullet(b, v):
    """海ぞいの高架を走る新幹線ふうの列車（実在の車両の色や形は写さない）。単位 m。先頭は -X"""
    start(b, 0.15); d = (0.35, 1, 0.09); env(b, (0.09, 0.2, 0.5), (1.0, 0.47, 0.22), d, (1, 0.64, 0.3), 4.0, cloud=0.5, strength=0.85, cloud_col=(1.0, 0.58, 0.42), ground=(0.4, 0.2, 0.13)); bpy = b.bpy; rnd = random.Random(6)
    b.group('sea', (0, 60, -16)); _ocean(b, (0, 150, 0.01), size=300, n=220); b.end()
    con = pbr(b, (0.5, 0.49, 0.47), 0.85, scale=0.5, vary=0.2, bump=0.4, dist=0.03); st = pbr(b, (0.3, 0.27, 0.25), 0.3, metal=1.0); w = pbr(b, (0.88, 0.89, 0.9), 0.16, scale=0.2, vary=0.03, coat=1.0); tl = pbr(b, (0.03, 0.36, 0.3), 0.18, coat=1.0, vary=0.03); dk = pbr(b, (0.012, 0.015, 0.02), 0.06, coat=1.0); lit = glow_mat(b, (1.0, 0.74, 0.42), 2.6)
    b.box((0, 0, -0.9), (700, 5.4, 0.7), con)
    for s in (-1, 1): b.box((0, s * 5.2, 0.15), (700, 0.16, 0.55), con)
    for y in (-2.9, -1.45, 1.45, 2.9): b.box((0, y, -0.08), (700, 0.035, 0.08), st)
    b.group('ground', (0, 0, 0))      # 流れる景色：柱・まくら木・木
    for i in range(-14, 26): b.box((i * 25, 0, -9), (1.1, 2.2, 7.6), con); b.box((i * 25, 5.0, 3.0), (0.1, 0.1, 3.4), st); b.box((i * 25, 2.6, 6.2), (0.05, 2.5, 0.05), st)
    tie = b.box((0, -2.2, -0.17), (0.12, 1.1, 0.05), con) or bpy.context.object
    for i in range(-200, 420):
        o = tie.copy(); bpy.context.collection.objects.link(o); o.location[0] = i * 0.75
    gm = pbr(b, (0.10, 0.12, 0.035), 0.95, scale=0.2, vary=0.5, bump=0.6, dist=0.2); b.box((0, -260, -17), (900, 262, 1), gm); R.trees(b, [(rnd.uniform(-330, 600), -12 - abs(rnd.gauss(0, 34)), rnd.uniform(9, 15)) for _ in range(120)])
    for o in bpy.data.objects:
        if o.name.startswith('tree'): o.location[2] = -16; o.parent = b.parent; o.matrix_parent_inverse = b.parent.matrix_world.inverted()
    b.end(); sp = float(v.get('speed', 88)); b.auto_objs['ground'] = {'loc': [(-sp * 1.5, 0, 0), (sp * 1.5, 0, 0)], 'ease': 'linear'}
    b.group('train', (0, 2.2, 0)); n = 72
    def sec(t):      # 先頭 0 → 1 で断面が大きくなる（長い鼻）
        k = min(1, t); e = k ** 0.55; return 0.18 + 1.5 * e, 0.45 + 3.15 * (k ** 0.85)
    V, F = [], []; xs = [i / 60 for i in range(61)] + [1.2, 4.0]
    for i, t in enumerate(xs):
        hw, hh = sec(t)
        for j in range(n): a = j / n * math.tau; c, s = math.cos(a), math.sin(a); f = lambda u: abs(u) ** 0.62 * (1 if u > 0 else -1); V.append((-10 + t * 10, 2.2 + hw * f(c), 0.35 + hh * (f(s) * 0.5 + 0.5)))
        if i: F += [((i - 1) * n + j, (i - 1) * n + (j + 1) % n, i * n + (j + 1) % n, i * n + j) for j in range(n)]
    F.append(tuple(range(n))); no = _mesh(b, 'nose', V, F, w); no.data.materials.append(dk)
    for f in no.data.polygons:      # 運転席の窓（黒）
        c = f.center; t = (c[0] + 10) / 10
        if 0.50 < t < 0.80 and c[2] > 0.35 + sec(t)[1] * 0.80 and abs(c[1] - 2.2) < sec(t)[0] * 0.8: f.material_index = 1
    for k in range(9):
        x = 29.6 + k * 25.2 - (0 if k else 0); L = 12.4 if k else 10.0
        if k == 0: x = 30 + 10.0 - 9.8 + 0.0
        b.box((x + (0 if k else 0), 2.2, 2.15), (L, 1.66, 1.78), w, bevel=0.5); b.box((x, 2.2, 1.35), (L - 0.1, 1.675, 0.16), tl)
        for i in range(int(L * 2 / 1.55) - 1): b.box((x - L + 1.7 + i * 1.55, 0.54, 2.45), (0.46, 0.03, 0.34), lit if (i * 3 + k) % 7 else dk, bevel=0.08)
    for s in (-1, 1): b.ball((-8.7, 2.2 + s * 0.55, 1.0), 0.16, glow_mat(b, (1, 0.95, 0.85), 22), scale=(1.5, 1, 0.6))
    b.end(); b.auto_objs['train'] = {'bob': 0.015, 'bobs': 6}
    l = math.sqrt(1 + 0.35 ** 2 + 0.05 ** 2); b.ball((8000 * 0.35 / l, 8000 / l, 8000 * 0.05 / l), 130, glow_mat(b, (1.0, 0.64, 0.27), 16), subdiv=4)
    sun(b, d, 5.0, (1, 0.57, 0.28), 0.03); area(b, (-20, -30, 18), (0, 0, 2), 26, 9000, (0.6, 0.72, 1.0)); haze(b, 2600, (1.0, 0.5, 0.27), 0.75, top=300)
    _cam(b, v, ((-22, -9, 4.4), (4, 2.5, 1.8), 30), {}); b.cam.data.clip_end = 2e5


SCENES.update({'cloudsea': cloudsea, 'bullet': bullet})
