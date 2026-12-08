"""しんりラボのキャラクター（オリジナル）。3倍の解像度で描いて縮小し、輪郭をなめらかにする。
- hakase（ハカセ）：白衣・丸メガネ・ふわふわの白髪。説明役。
- mina（ミナ）：ボブヘア・ミントのパーカー。視聴者の代わりに悩みを言う役。
draw_chara(im, who, cx, cy, scale, mood, t, talking)
  mood: normal / talk / happy / sad / wow / think
  talking=True で口パク（約8回/秒）。まばたき・呼吸の揺れは t から自動。"""
import math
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


def render(who, scale, mood='normal', t=0.0, talking=False):
    """キャラクターを透過画像で返す（中心は頭の中心付近）"""
    s = scale * SS
    size = int(1100 * s)
    lay = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay, 'RGBA')
    # 原点を中央に
    class D:
        def __getattr__(self, n):
            f = getattr(d, n)
            def g(*a, **k):
                def sh(v):
                    if isinstance(v, (list, tuple)) and v and isinstance(v[0], (list, tuple)):
                        return [(p[0] + size / 2, p[1] + size / 2) for p in v]
                    if isinstance(v, (list, tuple)) and len(v) == 4 and all(isinstance(q, (int, float)) for q in v):
                        return (v[0] + size / 2, v[1] + size / 2, v[2] + size / 2, v[3] + size / 2)
                    if isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(q, (int, float)) for q in v):
                        return (v[0] + size / 2, v[1] + size / 2)
                    return v
                return f(sh(a[0]), *a[1:], **k)
            return g
    dd = D()
    blink = (t % 3.1) < 0.12
    mo = (0.5 + 0.5 * math.sin(t * 2 * math.pi * 4)) if talking else 0.0
    m = 'talk' if (talking and mood == 'normal') else mood
    (_hakase if who == 'hakase' else _mina)(dd, s, m, blink, mo, t)
    out = lay.resize((size // SS, size // SS), Image.LANCZOS)
    return out


def draw_chara(im, who, cx, cy, scale, mood='normal', t=0.0, talking=False, tilt=0.0):
    lay = render(who, scale, mood, t, talking)
    bounce = (math.sin(t * 2 * math.pi * 1.2) * 6 + (abs(math.sin(t * 2 * math.pi * 4)) * 8 if talking else 0)) * scale
    if tilt:
        lay = lay.rotate(tilt, resample=Image.BICUBIC)
    im.alpha_composite(lay, (int(cx - lay.width / 2), int(cy - lay.height / 2 - bounce)))
