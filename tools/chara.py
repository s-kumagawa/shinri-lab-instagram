"""しんりラボのキャラクター（オリジナル）。3倍の解像度で描いて縮小し、輪郭をなめらかにする。
- hakase（ハカセ）：白衣・丸メガネ・ふわふわの白髪。説明役。
- mina（ミナ）：ボブヘア・ミントのパーカー。視聴者の代わりに悩みを言う役。
- takumi（タクミ）：短い黒髪・ネイビーのジャケット。会話の相手役。
pose: down / walk / point / think / phone / cheer / shrug / hands_face
draw_chara(im, who, cx, cy, scale, mood, t, talking)
  mood: normal / talk / happy / sad / wow / think
  talking=True で口パク（約8回/秒）。まばたき・呼吸の揺れは t から自動。"""
import math
from functools import lru_cache
from PIL import Image, ImageDraw

SS = 3  # スーパーサンプリング倍率
OUT = (38, 36, 48)
SKIN = (255, 228, 206)
BLUSH = (255, 190, 190)
WHITE = (255, 255, 255)


def _eye(d, x, y, r, mood, blink, look=(0, 0)):
    if blink or mood == 'happy':
        d.arc((x - r, y - r * 0.6, x + r, y + r * 0.9), 200, 340, fill=OUT, width=int(r * 0.32))
        return
    rx, ry = r * 0.82, r * (1.15 if mood == 'wow' else 1.0)
    lx, ly = look
    d.ellipse((x - rx + lx, y - ry + ly, x + rx + lx, y + ry + ly), fill=OUT)
    d.ellipse((x - rx * 0.45 + lx + r * 0.2, y - ry * 0.65 + ly, x + rx * 0.15 + lx + r * 0.2, y - ry * 0.05 + ly), fill=WHITE)
    d.ellipse((x - r * 0.35 + lx, y + ry * 0.35 + ly, x - r * 0.1 + lx, y + ry * 0.6 + ly), fill=WHITE)


def _mouth(d, x, y, w, mood, open_amt):
    if mood == 'wow':
        d.ellipse((x - w * 0.35, y - w * 0.2, x + w * 0.35, y + w * 0.55), fill=(120, 40, 50), outline=OUT, width=int(w * 0.08))
    elif open_amt > 0.15 or mood == 'happy':
        h = w * (0.25 + 0.4 * max(open_amt, 0.6 if mood == 'happy' else 0))
        d.chord((x - w * 0.5, y - h * 0.6, x + w * 0.5, y + h), 0, 180, fill=(140, 45, 55), outline=OUT, width=int(w * 0.08))
        d.chord((x - w * 0.28, y + h * 0.15, x + w * 0.28, y + h * 0.95), 0, 180, fill=(255, 130, 140))
    elif mood == 'sad':
        d.arc((x - w * 0.4, y, x + w * 0.4, y + w * 0.5), 200, 340, fill=OUT, width=int(w * 0.09))
    else:
        d.arc((x - w * 0.4, y - w * 0.3, x + w * 0.4, y + w * 0.25), 20, 160, fill=OUT, width=int(w * 0.09))


def _brows(d, x, y, w, mood, side):
    tilt = {'sad': -0.35, 'wow': 0.0, 'think': 0.2, 'happy': 0.0}.get(mood, 0.05) * side
    lift = -w * 0.25 if mood == 'wow' else 0
    d.line((x - w / 2, y + lift + tilt * w, x + w / 2, y + lift - tilt * w), fill=OUT, width=int(w * 0.16))


def _hakase(d, s, mood, blink, mo, t):
    # 体（白衣）
    d.rounded_rectangle((-190 * s, 170 * s, 190 * s, 520 * s), radius=120 * s, fill=WHITE, outline=OUT, width=int(10 * s))
    d.polygon([(-70 * s, 175 * s), (0, 300 * s), (70 * s, 175 * s)], fill=(120, 170, 255), outline=OUT, width=int(8 * s))  # シャツ
    d.polygon([(-20 * s, 200 * s), (20 * s, 200 * s), (0, 240 * s)], fill=(255, 92, 64))  # ネクタイ
    d.line((-90 * s, 180 * s, -10 * s, 330 * s), fill=OUT, width=int(8 * s)); d.line((90 * s, 180 * s, 10 * s, 330 * s), fill=OUT, width=int(8 * s))
    d.rounded_rectangle((95 * s, 340 * s, 150 * s, 380 * s), radius=8 * s, fill=(255, 214, 64), outline=OUT, width=int(5 * s))  # 胸ポケットのペン
    # 頭
    d.ellipse((-175 * s, -200 * s, 175 * s, 175 * s), fill=SKIN, outline=OUT, width=int(10 * s))
    # 白髪（もこもこ）
    for i, (hx, hy, r) in enumerate([(-170, -40, 62), (170, -40, 62), (-150, -120, 60), (150, -120, 60), (-90, -185, 62), (0, -205, 66), (90, -185, 62)]):
        d.ellipse(((hx - r) * s, (hy - r) * s, (hx + r) * s, (hy + r) * s), fill=(236, 236, 246), outline=OUT, width=int(8 * s))
    d.ellipse((-150 * s, -165 * s, 150 * s, 60 * s), fill=(236, 236, 246))
    d.chord((-160 * s, -150 * s, 160 * s, 175 * s), 0, 180, fill=SKIN)
    d.rectangle((-160 * s, 0, 160 * s, 15 * s), fill=SKIN)
    # メガネ
    for side in (-1, 1):
        gx = side * 72 * s
        d.ellipse((gx - 62 * s, -40 * s, gx + 62 * s, 84 * s), fill=(225, 240, 255, 255), outline=OUT, width=int(11 * s))
        _eye(d, gx, 22 * s, 26 * s, mood, blink)
        d.arc((gx - 48 * s, -28 * s, gx + 10 * s, 30 * s), 200, 260, fill=WHITE, width=int(7 * s))
        _brows(d, gx, -62 * s, 70 * s, mood, side)
    d.line((-12 * s, 20 * s, 12 * s, 20 * s), fill=OUT, width=int(10 * s))
    for side in (-1, 1):
        d.ellipse((side * 120 * s - 30 * s, 85 * s, side * 120 * s + 30 * s, 115 * s), fill=BLUSH)
    _mouth(d, 0, 110 * s, 90 * s, mood, mo)


def _mina(d, s, mood, blink, mo, t):
    # 体（パーカー）
    d.rounded_rectangle((-170 * s, 170 * s, 170 * s, 520 * s), radius=110 * s, fill=(110, 214, 190), outline=OUT, width=int(10 * s))
    d.ellipse((-110 * s, 150 * s, 110 * s, 250 * s), fill=(90, 190, 168), outline=OUT, width=int(8 * s))  # フード
    d.line((-30 * s, 240 * s, -30 * s, 320 * s), fill=OUT, width=int(6 * s)); d.line((30 * s, 240 * s, 30 * s, 320 * s), fill=OUT, width=int(6 * s))
    # 後ろ髪
    d.rounded_rectangle((-190 * s, -190 * s, 190 * s, 150 * s), radius=150 * s, fill=(80, 56, 48), outline=OUT, width=int(10 * s))
    # 顔
    d.ellipse((-160 * s, -165 * s, 160 * s, 170 * s), fill=SKIN, outline=OUT, width=int(10 * s))
    # 前髪
    d.chord((-178 * s, -200 * s, 178 * s, 60 * s), 180, 360, fill=(80, 56, 48))
    for bx in (-110, -40, 30, 100):
        d.polygon([(bx * s - 45 * s, -70 * s), (bx * s + 45 * s, -70 * s), (bx * s + 10 * s, -15 * s)], fill=(80, 56, 48))
    d.arc((-178 * s, -200 * s, 178 * s, 60 * s), 180, 360, fill=OUT, width=int(10 * s))
    d.ellipse((90 * s, -120 * s, 140 * s, -70 * s), fill=(255, 214, 64), outline=OUT, width=int(6 * s))  # ヘアピン
    for side in (-1, 1):
        ex = side * 68 * s
        _eye(d, ex, 30 * s, 34 * s, mood, blink)
        _brows(d, ex, -38 * s, 60 * s, mood, side)
        d.ellipse((side * 112 * s - 32 * s, 85 * s, side * 112 * s + 32 * s, 115 * s), fill=BLUSH)
    _mouth(d, 0, 110 * s, 70 * s, mood, mo)


def _takumi(d, s, mood, blink, mo, t):
    # 体（ネイビーのジャケット）
    d.rounded_rectangle((-175 * s, 170 * s, 175 * s, 520 * s), radius=110 * s, fill=(62, 84, 140), outline=OUT, width=int(10 * s))
    d.polygon([(-60 * s, 175 * s), (0, 280 * s), (60 * s, 175 * s)], fill=WHITE, outline=OUT, width=int(7 * s))
    # 顔
    d.ellipse((-160 * s, -165 * s, 160 * s, 170 * s), fill=SKIN, outline=OUT, width=int(10 * s))
    # 短い黒髪
    d.chord((-172 * s, -195 * s, 172 * s, 40 * s), 180, 360, fill=(40, 40, 52))
    for bx in (-120, -60, 0, 60, 120):
        d.polygon([(bx * s - 40 * s, -90 * s), (bx * s + 40 * s, -90 * s), (bx * s + 20 * s, -40 * s)], fill=(40, 40, 52))
    d.arc((-172 * s, -195 * s, 172 * s, 40 * s), 180, 360, fill=OUT, width=int(10 * s))
    for side in (-1, 1):
        ex = side * 66 * s
        _eye(d, ex, 30 * s, 30 * s, mood, blink)
        _brows(d, ex, -34 * s, 62 * s, mood, side)
    _mouth(d, 0, 110 * s, 70 * s, mood, mo)


STYLE = {  # 袖・ズボン・靴・体の幅
    'hakase': ((255, 255, 255), (96, 96, 118), (70, 56, 56), 190),
    'mina': ((110, 214, 190), (72, 84, 130), (240, 110, 90), 170),
    'takumi': ((62, 84, 140), (52, 52, 64), (40, 40, 48), 175),
}
POSES = {  # 腕：[(上腕の角度, 長さ), (前腕の角度, 長さ)] 角度は真下=0、外側へ+、内側へ-
    'down': ([(8, 130), (4, 120)], [(8, 130), (4, 120)]),
    'point': ([(8, 130), (4, 120)], [(75, 130), (95, 130)]),
    'think': ([(8, 130), (4, 120)], [(-25, 120), (-172, 150)]),
    'phone': ([(-12, 130), (-125, 110)], [(-12, 130), (-125, 110)]),
    'cheer': ([(150, 130), (168, 120)], [(150, 130), (168, 120)]),
    'shrug': ([(55, 110), (125, 100)], [(55, 110), (125, 100)]),
    'hands_face': ([(-30, 120), (-176, 175)], [(-30, 120), (-176, 175)]),
}


def _limbs(d, who, s, pose, sw, layer):
    sleeve, pants, shoe, bw = STYLE[who]
    walk = pose == 'walk'
    if layer == 'legs':
        for side in (-1, 1):
            a = math.radians(22 * sw * side)
            x0, y0 = side * 70 * s, 470 * s
            x1, y1 = x0 + math.sin(a) * 200 * s, y0 + math.cos(a) * 200 * s
            d.line((x0, y0, x1, y1), fill=OUT, width=int(84 * s)); d.line((x0, y0, x1, y1), fill=pants, width=int(66 * s))
            d.ellipse((x1 - 62 * s + side * 10 * s, y1 - 26 * s, x1 + 62 * s + side * 10 * s, y1 + 34 * s), fill=shoe, outline=OUT, width=int(8 * s))
        return
    arms = POSES.get(pose, POSES['down']) if not walk else (
        [(25 * sw, 130), (25 * sw + 12, 120)], [(-25 * sw, 130), (-25 * sw + 12, 120)])
    for side, segs in ((-1, arms[0]), (1, arms[1])):
        x, y = side * (bw - 25) * s, 235 * s
        pts = [(x, y)]
        for ang, ln in segs:
            a = math.radians(ang)
            x += side * math.sin(a) * ln * s; y += math.cos(a) * ln * s
            pts.append((x, y))
        for w_, c in ((int(76 * s), OUT), (int(58 * s), sleeve)):
            d.line(pts, fill=c, width=w_, joint='curve')
            for p in pts[:-1]:
                d.ellipse((p[0] - w_ / 2, p[1] - w_ / 2, p[0] + w_ / 2, p[1] + w_ / 2), fill=c)
        hx, hy = pts[-1]
        d.ellipse((hx - 36 * s, hy - 36 * s, hx + 36 * s, hy + 36 * s), fill=SKIN, outline=OUT, width=int(8 * s))


def render(who, scale, mood='normal', t=0.0, talking=False, pose='down'):
    """キャラクター（全身）を透過画像で返す。原点＝頭の中心。画像内の原点位置は (w/2, 0.36*h)"""
    blink = (t % 3.1) < 0.12
    moq = round(4 * (0.5 + 0.5 * math.sin(t * 2 * math.pi * 4))) / 4 if talking else 0.0
    swq = round(8 * math.sin(t * 2 * math.pi * 1.8)) / 8 if pose == 'walk' else 0.0
    m = 'talk' if (talking and mood == 'normal') else mood
    return _render(who, round(scale, 3), m, blink, moq, pose, swq)


@lru_cache(maxsize=512)
def _render(who, scale, m, blink, mo, pose, sw):
    s = scale * SS
    w, h = int(1300 * s), int(1650 * s)
    ox, oy = w / 2, h * 0.36
    lay = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay, 'RGBA')
    class D:
        def __getattr__(self, n):
            f = getattr(d, n)
            def g(*a, **k):
                def sh(v):
                    if isinstance(v, (list, tuple)) and v and isinstance(v[0], (list, tuple)):
                        return [(p[0] + ox, p[1] + oy) for p in v]
                    if isinstance(v, (list, tuple)) and len(v) == 4 and all(isinstance(q, (int, float)) for q in v):
                        return (v[0] + ox, v[1] + oy, v[2] + ox, v[3] + oy)
                    if isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(q, (int, float)) for q in v):
                        return (v[0] + ox, v[1] + oy)
                    return v
                return f(sh(a[0]), *a[1:], **k)
            return g
    dd = D()
    _limbs(dd, who, s, pose, sw, 'legs')
    {'hakase': _hakase, 'mina': _mina, 'takumi': _takumi}[who](dd, s, m, blink, mo, 0)
    _limbs(dd, who, s, pose, sw, 'arms')
    return lay.resize((w // SS, h // SS), Image.LANCZOS)


def draw_chara(im, who, cx, cy, scale, mood='normal', t=0.0, talking=False, tilt=0.0, pose='down', flip=False):
    """(cx, cy) に頭の中心が来るように描く"""
    lay = render(who, scale, mood, t, talking, pose).copy()
    if flip:
        lay = lay.transpose(Image.FLIP_LEFT_RIGHT)
    bounce = (math.sin(t * 2 * math.pi * 1.2) * 6 + (abs(math.sin(t * 2 * math.pi * 4)) * 8 if talking else 0)
              + (abs(math.sin(t * 2 * math.pi * 1.8)) * 14 if pose == 'walk' else 0)) * scale
    if tilt:
        lay = lay.rotate(tilt, resample=Image.BICUBIC, center=(lay.width / 2, lay.height * 0.36))
    im.alpha_composite(lay, (int(cx - lay.width / 2), int(cy - lay.height * 0.36 - bounce)))
