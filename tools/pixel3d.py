"""ドット絵風の3D（spec['pixel']=True）。2026-12-27 オーナーの参考動画のテイスト：
ドットの粒が見える絵・はっきりした明暗の段（セル調）・白いハイライト・細い黒の輪郭・画面いっぱいの密度。
（参考動画のキャラクターや絵そのものは使わない。描き方の方向だけを参考にする）

仕組み：低い解像度（270x480）で、光を計算しない「段つきの色」で描き、色数をへらして規則的な粒（ディザ）を入れ、4倍に（ぼかさず）拡大する。
→ 1コマが数秒で描ける＝1秒24コマにできる。"""
import math

LIGHT = (-0.45, -0.55, 0.7)   # 光の向き（カメラがないとき）
CAM_LIGHT = (-0.55, 0.6, 0.6)   # カメラから見た光の向き（右が +x、上が +y、手前が +z）
LOW = (270, 480)   # ×4 で 1080x1920


def setup(b):
    """reset() のあと：解像度・サンプル・輪郭線を、ドット絵用にする"""
    sc = b.sc
    sc.render.resolution_x, sc.render.resolution_y = LOW
    sc.cycles.samples = 2; sc.cycles.use_denoising = False; sc.cycles.max_bounces = 1
    sc.render.filter_size = 0.01   # ぼかさない（ドットのふちがくっきり）
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0
    if sc.render.use_freestyle:
        sc.render.line_thickness = 1.0
        ls = b.bpy.context.view_layer.freestyle_settings.linesets[0].linestyle; ls.color = (0.16, 0.07, 0.1)
        nl = b.bpy.data.collections.get('noline')   # 遠くの小さな物には線を引かない
        if nl is not None:
            st = b.bpy.context.view_layer.freestyle_settings.linesets[0]
            st.select_by_collection = True; st.collection = nl; st.collection_negation = 'EXCLUSIVE'


def toonify(b):
    """場面のすべての材質を、段つきの色（影・中間・明るい・ハイライト）に置きかえる。色や模様の入力はそのまま使う"""
    bpy = b.bpy; L = _norm(LIGHT)
    if getattr(b, 'cam', None) is not None:  # 光はカメラから見て左上の手前から（どの向きから撮っても顔や正面が明るい）
        from mathutils import Vector
        bpy.context.view_layer.update(); v = b.cam.matrix_world.to_3x3() @ Vector(CAM_LIGHT); L = _norm(tuple(v))
    for m in list(bpy.data.materials):
        if not m.use_nodes or m.get('toon'): continue
        nt = m.node_tree; N = nt.nodes; K = nt.links
        p = next((n for n in N if n.type == 'BSDF_PRINCIPLED'), None)
        out = next((n for n in N if n.type == 'OUTPUT_MATERIAL'), None)
        if p is None or out is None: continue
        bc = p.inputs['Base Color']; src = bc.links[0].from_socket if bc.is_linked else None; dv = tuple(bc.default_value)
        es = p.inputs['Emission Strength'].default_value
        geo = N.new('ShaderNodeNewGeometry')
        dot = N.new('ShaderNodeVectorMath'); dot.operation = 'DOT_PRODUCT'; dot.inputs[1].default_value = L
        K.new(geo.outputs['Normal'], dot.inputs[0])
        ad = dot   # 明暗＝面の向きと光の向き（粒は upscale で規則的に入れる）
        mul = dot
        cr = N.new('ShaderNodeValToRGB'); cr.color_ramp.interpolation = 'CONSTANT'; e = cr.color_ramp.elements
        e[0].position = 0.0; e[0].color = (0.42, 0.36, 0.55, 1)                                      # 影（青紫に寄せる）
        e[1].position = 0.12; e[1].color = (0.7, 0.66, 0.8, 1)
        x = e.new(0.42); x.color = (0.97, 0.95, 0.97, 1)
        x = e.new(0.8); x.color = (1.2, 1.16, 1.08, 1)                                               # 明るい面
        K.new(dot.outputs['Value'], cr.inputs['Fac'])
        mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs['Factor'].default_value = 1.0
        if src is not None: K.new(src, mx.inputs['A'])
        else: mx.inputs['A'].default_value = dv
        K.new(cr.outputs['Color'], mx.inputs['B'])
        # ハイライト：光がまっすぐ当たる所に白い点
        hl = N.new('ShaderNodeMath'); hl.operation = 'GREATER_THAN'; hl.inputs[1].default_value = 0.955
        K.new(dot.outputs['Value'], hl.inputs[0])
        mh = N.new('ShaderNodeMix'); mh.data_type = 'RGBA'; mh.inputs['B'].default_value = (1, 0.97, 0.92, 1)
        hm = N.new('ShaderNodeMath'); hm.operation = 'MULTIPLY'; hm.inputs[1].default_value = 0.55; K.new(hl.outputs[0], hm.inputs[0])
        K.new(hm.outputs[0], mh.inputs['Factor']); K.new(mx.outputs['Result'], mh.inputs['A'])
        em = N.new('ShaderNodeEmission'); em.inputs['Strength'].default_value = 1.0 + (es if es else 0) * 0.3
        K.new(mh.outputs['Result'], em.inputs['Color'])
        K.new(em.outputs['Emission'], out.inputs['Surface']); m['toon'] = 1
    # 空：光ではなく色そのまま（上は濃く、下は明るく）
    w = b.sc.world
    if w and w.use_nodes:
        bg = w.node_tree.nodes.get('Background')
        if bg: bg.inputs[1].default_value = 1.0
    for o in bpy.data.objects:  # 光源は使わない（色は材質が決める）
        if o.type == 'LIGHT': o.hide_render = True


def upscale(path, k=4):
    """低い解像度の絵を、ぼかさずに k 倍へ（ドットがそのまま大きくなる）"""
    from PIL import Image
    import numpy as np
    im = Image.open(path).convert('RGB'); a = np.asarray(im).astype(np.float32) / 255.0
    bayer = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16.0 - 0.47
    h, w = a.shape[:2]; t = np.tile(bayer, (h // 4 + 1, w // 4 + 1))[:h, :w, None]
    lv = 12.0                                    # 1色あたりの段の数（少ないほどドット絵らしい）
    a = np.floor(np.clip(a * lv + 0.5 + t * 0.7, 0, lv)) / lv
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    im = im.resize((im.width * k, im.height * k), Image.NEAREST); im.save(path)


def _ao_dist(b):
    """場面の大きさに合わせた、すみの暗さの届く距離"""
    try: return max(0.02, min(50.0, math.dist(b.cam.location, b.cam_t.location) * 0.08))
    except Exception: return 0.3


def _norm(v):
    l = math.sqrt(sum(c * c for c in v)); return tuple(c / l for c in v)
