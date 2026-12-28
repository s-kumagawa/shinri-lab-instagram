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
    if dawn: env(b, (0.10, 0.2, 0.48), (1.0, 0.45, 0.2), d, (1, 0.62, 0.28), 4.0, cloud=0.6, strength=0.8, cloud_col=(1.0, 0.55, 0.4), ground=(0.5, 0.22, 0.12))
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


def _shore(b): _ocean(b)


SCENES = {'hole': hole, 'tunnel': tunnel, 'sea': sea}
