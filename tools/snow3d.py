"""1/1「もしも雪の結晶に乗って、雲から地面まで行けたら？」の舞台（ドット絵風・画面いっぱいの密度）。
scene: snowsky（雪雲の中〜町の上空。無数の結晶と、人が乗った大きな結晶）／ lattice（氷の中：水の分子が六角形に並ぶ）／ landing（雪の町の手袋の上）

単位：snowsky は「人が1.65m の世界」に結晶を拡大している（結晶の直径は約12m として描く。画面で人が乗れることを見せるため）。"""
import math, random

ICE = (0.72, 0.88, 1.0); ICE_DK = (0.45, 0.66, 0.92); CLOUD = (0.78, 0.8, 0.88)


def ice_mat(b, col=ICE, name='ice'):
    m = b.bpy.data.materials.get(name)
    if m: return m
    m = b.mat(col, emit=0.15); m = m.copy(); m.name = name; return m


def flake_mesh(b, R=6.0, th=0.12, seed=0, name='flake'):
    """雪の結晶（樹枝状）の形を1つのメッシュで作る：中心の六角板＋6本の枝＋枝の左右の小枝。戻り値は mesh"""
    import bmesh
    bpy = b.bpy; rnd = random.Random(seed); bm = bmesh.new()

    def bar(x0, y0, x1, y1, w):
        dx, dy = x1 - x0, y1 - y0; L = math.hypot(dx, dy) or 1e-4; nx, ny = -dy / L * w / 2, dx / L * w / 2
        vs = [bm.verts.new((x, y, z)) for z in (-th / 2, th / 2) for (x, y) in ((x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny))]
        for f in ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)): bm.faces.new([vs[i] for i in f])

    def hexplate(r, z0=0.0, t=th * 1.4):
        top = [bm.verts.new((r * math.cos(k * math.pi / 3), r * math.sin(k * math.pi / 3), z0 + t / 2)) for k in range(6)]
        bot = [bm.verts.new((r * math.cos(k * math.pi / 3), r * math.sin(k * math.pi / 3), z0 - t / 2)) for k in range(6)]
        bm.faces.new(top); bm.faces.new(bot[::-1])
        for k in range(6): bm.faces.new((top[k], top[(k + 1) % 6], bot[(k + 1) % 6], bot[k]))

    hexplate(R * 0.16)
    hexplate(R * 0.1, th * 0.9, th * 0.6)                       # 中心の2段目（立体感）
    nb = 5 + seed % 3; side = [rnd.uniform(0.5, 1.0) for _ in range(nb)]   # 6本とも同じ形（6回対称）
    for k in range(6):
        a = k * math.pi / 3; ca, sa = math.cos(a), math.sin(a)
        bar(0, 0, R * ca, R * sa, R * 0.07)
        for j in range(nb):
            t = 0.25 + 0.68 * j / nb; px, py = R * t * ca, R * t * sa; L = R * 0.32 * (1 - t * 0.75) * side[j]
            for s in (-1, 1):
                b2 = a + s * math.pi / 3; bar(px, py, px + L * math.cos(b2), py + L * math.sin(b2), R * 0.045)
        tip = R * 1.0; bar(R * 0.92 * ca, R * 0.92 * sa, tip * ca, tip * sa, R * 0.1)   # 先の小さな板
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); return me


def noline_coll(b):
    """輪郭線を引かない物の入れ物（遠くの小さな物に線を引くと、黒いかたまりになるため）"""
    bpy = b.bpy; c = bpy.data.collections.get('noline')
    if c is None: c = bpy.data.collections.new('noline'); bpy.context.scene.collection.children.link(c)
    return c


def place(b, me, loc, rot, s, mat, noline=False):
    bpy = b.bpy; o = bpy.data.objects.new('fl', me); (noline_coll(b) if noline else bpy.context.collection).objects.link(o)
    o.location = loc; o.rotation_euler = rot; o.scale = (s, s, s)
    if not me.materials: me.materials.append(mat)
    if b.parent is not None: o.parent = b.parent; o.matrix_parent_inverse = b.parent.matrix_world.inverted()
    return o


def snowsky(b, v):
    """雪雲の中〜町の上空。人が乗った大きな結晶（group 'hero'）、まわりに無数の結晶、下に雪の町、上に雪雲"""
    import detail3d, scene3d
    b.reset(sky=(0.55, 0.64, 0.82), sky_strength=0.8)
    rnd = random.Random(3); mat = ice_mat(b); mat2 = ice_mat(b, ICE_DK, 'ice2')
    hero = flake_mesh(b, 6.0, 0.14, seed=1, name='hero')
    b.group('hero', (0, 0, 0))
    place(b, hero, (0, 0, 0), (0, 0, 0), 1.0, mat)
    if v.get('mina'):
        scene3d.person(b, tuple(v.get('mina_at', [0.0, 0.0, 0.1])), (0.95, 0.45, 0.35), v['mina'], rz=math.radians(v.get('mina_rz', 200)))
    b.end()
    # まわりの結晶（同じ形を使い回す＝軽い。大きさ・向きを変える）
    shapes = [flake_mesh(b, 6.0, 0.14, seed=s, name=f'f{s}') for s in (2, 3, 4, 5)]
    for i in range(int(v.get('n', 420))):
        r = rnd.uniform(14, 260); a = rnd.uniform(0, 6.28); z = rnd.uniform(-160, 120)
        place(b, rnd.choice(shapes), (r * math.cos(a), r * math.sin(a) + 40, z),
              (rnd.uniform(-0.9, 0.9), rnd.uniform(-0.9, 0.9), rnd.uniform(0, 6.28)), rnd.uniform(0.5, 1.2), mat if i % 3 else mat2, noline=True)
    # 雪雲（上）：でこぼこの大きな球を並べる
    cm = detail3d.leaf_mat(b, CLOUD, 7)
    for i in range(70):
        detail3d.bump_ball(b, (rnd.uniform(-500, 500), rnd.uniform(-200, 700), rnd.uniform(170, 260)), rnd.uniform(40, 90), cm, i)
    # 雪の町（下）：白い地面・屋根に雪の家・街灯の明かり
    z0 = -1000.0
    b.box((0, 400, z0 - 2), (3000, 3000, 2), (0.9, 0.92, 0.98))
    for i in range(260):
        x, y = rnd.uniform(-900, 900), rnd.uniform(-500, 1300); w = rnd.uniform(8, 16); d = rnd.uniform(8, 14); h = rnd.uniform(6, 12)
        b.box((x, y, z0 + h / 2), (w / 2, d / 2, h / 2), rnd.choice([(0.85, 0.6, 0.45), (0.6, 0.7, 0.85), (0.9, 0.82, 0.6), (0.75, 0.5, 0.5)]))
        b.box((x, y, z0 + h + 1.2), (w / 2 + 0.6, d / 2 + 0.6, 1.2), (0.97, 0.98, 1.0))       # 屋根の雪
        if i % 3 == 0: b.box((x + w / 2 + 0.05, y, z0 + h * 0.45), (0.1, 1.2, 1.0), (1.0, 0.85, 0.45), emit=3.0)   # 窓の明かり
    b.sun((0.9, 0.2, 2.3), 2.0, (1, 0.95, 0.9))
    cams = {'hero': ((2.6, -7.0, 6.8), (0.3, -0.2, 0.4), 32), 'rider': ((2.2, -3.2, 1.6), (0, 0, 1.0), 35), 'arm': ((4.2, -1.2, 0.9), (4.8, 0.2, 0.0), 30),
            'down': ((3, -14, 6), (0, 30, -600), 24), 'wide': ((40, -70, 30), (0, 0, 0), 30)}
    _cam(b, v, cams, 'hero')


def lattice(b, v):
    """氷の中：水の分子（赤い酸素・白い水素）が六角形の網になって何層も重なる（模式図）。単位 nm。
    同じ形（球・棒）を使い回して置く＝数千個でも速い"""
    import scene3d
    from mathutils import Vector
    bpy = b.bpy
    b.reset(sky=(0.1, 0.16, 0.32), sky_strength=0.6)
    a = 0.452; n = int(v.get('n', 9)); dz = 0.276
    pts = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            x0 = a * (i + j * 0.5); y0 = a * j * math.sqrt(3) / 2
            for L in range(int(v.get('layers', 2))):
                for (dx, dy, pz) in ((0, a / math.sqrt(3), 0.0), (a / 2, a / (2 * math.sqrt(3)), 0.092)):
                    p = (x0 + dx, y0 + dy, L * dz + pz)
                    if math.hypot(p[0], p[1]) < a * n * 0.95: pts.append(p)
    bpy.ops.mesh.primitive_ico_sphere_add(radius=1, subdivisions=3); sph = bpy.context.object.data; bpy.data.objects.remove(bpy.context.object)
    for pl in sph.polygons: pl.use_smooth = True
    bpy.ops.mesh.primitive_cylinder_add(radius=1, depth=1, vertices=8); cyl = bpy.context.object.data; bpy.data.objects.remove(bpy.context.object)
    oM, hM, bM = sph.copy(), sph.copy(), cyl.copy()
    oM.materials.append(b.mat((0.92, 0.3, 0.32))); hM.materials.append(b.mat((0.97, 0.97, 1.0))); bM.materials.append(b.mat((0.55, 0.8, 1.0), emit=0.6))
    col = bpy.context.collection; nl = noline_coll(b)
    def put(me, loc, sc, rot=None, line=True):
        o = bpy.data.objects.new('m', me); (col if line else nl).objects.link(o); o.location = loc; o.scale = sc
        if rot is not None: o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = rot
    grid = {}
    for p in pts: grid.setdefault(tuple(round(c / 0.3) for c in p), []).append(p)
    for p in pts:
        put(oM, p, (0.075,) * 3)
        k = tuple(round(c / 0.3) for c in p)
        for ddx in (-1, 0, 1):
            for ddy in (-1, 0, 1):
                for ddz in (-1, 0, 1):
                    for q in grid.get((k[0] + ddx, k[1] + ddy, k[2] + ddz), []):
                        if q <= p: continue
                        d = math.dist(p, q)
                        if not 0.24 < d < 0.3: continue
                        P, Q = Vector(p), Vector(q); D = Q - P
                        put(bM, (P + Q) / 2, (0.014, 0.014, d), Vector((0, 0, 1)).rotation_difference(D), line=False)   # 水素結合（線は引かない）
                        put(hM, P + D * 0.36, (0.042,) * 3, line=False)                                                   # 水素
    cams = {'in': ((0.5, -1.5, 2.2), (0.0, 0.0, 0.1), 30), 'top': ((0.0, -0.3, 4.0), (0.0, 0.0, 0.2), 35), 'far': ((3, -7, 6), (0, 0, 1), 30)}
    _cam(b, v, cams, 'in')


def landing(b, v):
    """雪の町の道。手袋をした手のひら（group 'palm'）に、結晶（group 'hero'）が降りる。単位 m（結晶は実際より大きく描く）"""
    import detail3d, scene3d
    b.reset(sky=(0.62, 0.7, 0.86), sky_strength=0.9)
    rnd = random.Random(9); snow = b.vary((0.93, 0.95, 1.0), 2.0, 0.05, force=True)
    b.box((0, 10, -0.05), (60, 60, 0.05), snow)
    for i in range(30):
        x = rnd.choice([-1, 1]) * rnd.uniform(5, 14); y = rnd.uniform(-2, 40); h = rnd.uniform(4, 8); w = rnd.uniform(3, 6)
        b.box((x, y, h / 2), (w / 2, 2.5, h / 2), rnd.choice([(0.85, 0.6, 0.45), (0.6, 0.7, 0.85), (0.9, 0.82, 0.6)]), bevel=0.05)
        b.box((x, y, h + 0.25), (w / 2 + 0.3, 2.8, 0.25), (0.97, 0.98, 1.0), bevel=0.15)
        b.box((x - math.copysign(w / 2 + 0.03, x), y, h * 0.55), (0.04, 0.7, 0.55), (1.0, 0.85, 0.45), emit=2.5)
    for i in range(8):
        y = i * 5; b.cyl((3.2, y, 1.6), 0.06, 3.2, (0.25, 0.25, 0.3), verts=12); b.ball((3.2, y, 3.25), 0.18, (1.0, 0.9, 0.6), emit=3.0)
    # 手袋の手のひら（上向き）
    b.group('palm', (0, 0, 1.0))
    mt = (0.85, 0.25, 0.3)
    b.ball((0, 0, 1.0), 0.07, mt, scale=(1.0, 1.25, 0.38), subdiv=3)                 # 手のひら（上向き）
    b.ball((0, 0.105, 1.0), 0.05, mt, scale=(1.05, 1.0, 0.45), subdiv=3)               # ミトンの指先
    b.limb((0.065, 0.0, 1.0), (0.1, 0.05, 1.03), 0.022, mt)                            # 親指
    b.limb((0, -0.07, 0.99), (0.0, -0.4, 0.9), 0.055, mt)                              # 手首から腕
    b.cyl((0, -0.1, 0.988), 0.062, 0.03, (0.95, 0.95, 0.92), rot=(math.pi / 2, 0, 0), verts=24)   # 手首の白いふち
    b.end()
    me = flake_mesh(b, 0.012, 0.0006, seed=1, name='hero_s')
    b.group('hero', (0, 0.01, 1.03)); place(b, me, (0, 0.01, 1.03), (0.1, 0.05, 0.3), 1.0, ice_mat(b), noline=True); b.end()
    for i in range(200):   # 降っている雪（小さな白い点）
        b.ball((rnd.uniform(-6, 6), rnd.uniform(-1, 30), rnd.uniform(0.2, 6)), rnd.uniform(0.01, 0.025), (1, 1, 1), subdiv=1)
    b.sun((0.9, 0.2, 2.3), 1.6, (1, 0.95, 0.9))
    cams = {'palm': ((0.02, -0.22, 1.24), (0.0, 0.02, 1.02), 45), 'macro': ((0.005, -0.05, 1.09), (0.0, 0.01, 1.03), 50), 'street': ((0.6, -2.5, 1.6), (0, 6, 1.2), 30)}
    _cam(b, v, cams, 'palm')


def _bar(b, a, c, r, mat):
    return b.limb(a, c, r, mat)


def _cam(b, v, cams, default):
    import scene3d
    return scene3d._cam(b, v, cams, default)


SCENES = {'snowsky': snowsky, 'lattice': lattice, 'landing': landing}
