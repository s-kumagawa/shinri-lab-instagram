"""しんりラボのキャラクター v2（オリジナル・アニメ調）。3倍の解像度で描いて縮小し、輪郭をなめらかにする。
- hakase（ハカセ）：白衣・丸メガネ・ふわふわの白髪と口ひげ。説明役。
- mina（ミナ）：ボブヘア・ミントのパーカー。視聴者の代わりに悩みを言う役。
- takumi（タクミ）：短い黒髪・ネイビーのジャケット。会話の相手役。
render(who, scale, mood, t, talking, pose) / draw_chara(im, who, cx, cy, scale, mood, t, talking, tilt, pose, flip)
  mood: normal / talk / happy / sad / wow / think
  pose: down / walk / point / think / phone / cheer / shrug / hands_face
  (cx, cy) は頭の中心。まばたき・口パク・歩き・呼吸の揺れは t から自動。"""
import math
from functools import lru_cache
from PIL import Image, ImageDraw

SS = 3
OUT = (58, 44, 44)
SKIN = (255, 230, 212)
SKIN_SH = (246, 200, 182)
WHITE = (255, 255, 255)
BLUSH = (255, 176, 176)


def shade(c, f=0.84):
    return tuple(int(v * f) for v in c[:3])


def light(c, f=0.35):
    return tuple(int(v + (255 - v) * f) for v in c[:3])


def bez(pts, n=16):
    """制御点（3点＝2次、4点＝3次）からなめらかな線の点列を作る"""
    out = []
    for i in range(n + 1):
        t = i / n
        if len(pts) == 3:
            (x0, y0), (x1, y1), (x2, y2) = pts
            out.append(((1 - t) ** 2 * x0 + 2 * (1 - t) * t * x1 + t * t * x2, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * y1 + t * t * y2))
        else:
            (x0, y0), (x1, y1), (x2, y2), (x3, y3) = pts
            a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
            out.append((a * x0 + b * x1 + c * x2 + d * x3, a * y0 + b * y1 + c * y2 + d * y3))
    return out


def path(*segs):
    pts = []
    for s in segs:
        pts += s if not pts else s[1:]
    return pts


class Pen:
    """原点を頭の中心にし、単位座標×s で描く"""
    def __init__(self, d, s, ox, oy):
        self.d, self.s, self.ox, self.oy = d, s, ox, oy

    def P(self, pts):
        return [(self.ox + x * self.s, self.oy + y * self.s) for x, y in pts]

    def B(self, x0, y0, x1, y1):
        return (self.ox + x0 * self.s, self.oy + y0 * self.s, self.ox + x1 * self.s, self.oy + y1 * self.s)

    def poly(self, pts, fill, outline=True, w=7):
        p = self.P(pts)
        self.d.polygon(p, fill=fill)
        if outline:
            self.d.line(p + [p[0]], fill=OUT, width=int(w * self.s), joint='curve')

    def line(self, pts, col=OUT, w=7):
        self.d.line(self.P(pts), fill=col, width=max(1, int(w * self.s)), joint='curve')

    def ell(self, x0, y0, x1, y1, fill, outline=True, w=7):
        self.d.ellipse(self.B(x0, y0, x1, y1), fill=fill, outline=OUT if outline else None, width=int(w * self.s) if outline else 0)

    def arc(self, x0, y0, x1, y1, a0, a1, col=OUT, w=7):
        self.d.arc(self.B(x0, y0, x1, y1), a0, a1, fill=col, width=max(1, int(w * self.s)))


# ---------------- 顔のパーツ ----------------
def face_path():
    pts = []
    for i in range(48):
        th = 2 * math.pi * i / 48
        c, s_ = math.cos(th), math.sin(th)
        if s_ < 0:
            pts.append((158 * c, 150 * s_))
        else:
            pts.append((158 * c * (1 - 0.22 * s_ ** 2), 150 * s_ * (1 + 0.12 * (1 - abs(c)))))
    return pts


def eye(p, x, y, iris, mood, blink, size=1.0):
    w, h = 40 * size, 52 * size
    if mood == 'happy' or blink:
        if blink:
            p.arc(x - w, y - 6, x + w, y + 34, 200, 340, w=9)
        else:
            p.arc(x - w * 0.9, y - h * 0.3, x + w * 0.9, y + h * 0.9, 200, 340, w=10)
        return
    if mood == 'wow':
        h *= 1.12
    p.ell(x - w, y - h, x + w, y + h, WHITE, outline=False)
    ir = 0.62 if mood == 'wow' else 0.82
    iw, ih = w * ir, h * ir * 0.98
    iy = y + h * 0.08
    p.ell(x - iw, iy - ih, x + iw, iy + ih, iris, outline=False)
    p.ell(x - iw * 0.85, iy - ih * 0.05, x + iw * 0.85, iy + ih * 0.95, light(iris, 0.35), outline=False)
    p.ell(x - iw * 0.45, iy - ih * 0.45, x + iw * 0.45, iy + ih * 0.35, shade(iris, 0.35), outline=False)
    p.ell(x - iw * 0.75, iy - ih * 0.85, x - iw * 0.05, iy - ih * 0.2, WHITE, outline=False)
    p.ell(x + iw * 0.2, iy + ih * 0.35, x + iw * 0.55, iy + ih * 0.7, WHITE, outline=False)
    p.arc(x - w * 1.05, y - h * 1.02, x + w * 1.05, y + h * 0.9, 200, 340, w=11)  # 上まつげ
    side = 1 if x > 0 else -1
    p.poly([(x + side * w * 0.95, y - h * 0.45), (x + side * w * 1.35, y - h * 0.75), (x + side * w * 1.0, y - h * 0.2)], OUT, outline=False)
    p.arc(x - w * 0.7, y + h * 0.55, x + w * 0.7, y + h * 1.05, 60, 120, w=4)


def brow(p, x, y, mood, col, side, thick=9):
    lift = -14 if mood == 'wow' else 0
    tilt = {'sad': -10, 'think': 6, 'happy': -2}.get(mood, 0) * side
    p.line(bez([(x - 30, y + lift + tilt), (x, y - 12 + lift), (x + 30, y + lift - tilt)]), col, w=thick)


def mouth(p, y, mood, mo, w=60):
    if mood == 'wow':
        p.ell(-16, y - 6, 16, y + 30, (150, 50, 60), w=6)
    elif mo > 0.15 or mood == 'happy':
        o = max(mo, 0.7 if mood == 'happy' else 0)
        hh = 18 + 30 * o
        pts = path(bez([(-w * 0.5, y), (0, y - 6), (w * 0.5, y)]), bez([(w * 0.5, y), (w * 0.3, y + hh), (-w * 0.3, y + hh), (-w * 0.5, y)]))
        p.poly(pts, (150, 50, 60), w=6)
        p.poly(bez([(-w * 0.28, y + hh * 0.8), (0, y + hh * 0.3), (w * 0.28, y + hh * 0.8)]), (255, 135, 140), outline=False)
    elif mood == 'sad':
        p.line(bez([(-22, y + 12), (-8, y + 2), (6, y + 10), (22, y + 4)]), w=6)
    else:
        p.line(bez([(-24, y), (0, y + 14), (24, y)]), w=6)


def blush(p, x, y):
    p.ell(x - 34, y - 16, x + 34, y + 16, BLUSH, outline=False)
    for i in range(3):
        p.line([(x - 18 + i * 14, y + 8), (x - 10 + i * 14, y - 8)], (240, 130, 130), w=4)


def neck(p):
    p.poly([(-40, 130), (40, 130), (38, 200), (-38, 200)], SKIN, w=6)
    p.poly([(-38, 150), (38, 150), (36, 175), (-36, 175)], SKIN_SH, outline=False)


def face(p, iris, mood, blink, mo, browcol):
    p.poly(face_path(), SKIN, w=8)
    for side in (-1, 1):
        eye(p, side * 64, 38, iris, mood, blink)
        brow(p, side * 64, -32, mood, browcol, side)
        blush(p, side * 108, 100)
    mouth(p, 128, mood, mo)


# ---------------- 体と手足 ----------------
STYLE = {  # 袖の色・ズボン・靴・肩幅
    'hakase': ((252, 252, 255), (100, 100, 122), (110, 76, 60), 150),
    'mina': ((118, 214, 192), (74, 88, 140), (244, 112, 92), 138),
    'takumi': ((64, 86, 146), (54, 54, 68), (44, 44, 52), 145),
}
POSES = {  # 腕：[(上腕の角度, 長さ), (前腕の角度, 長さ)] 真下=0、外側へ+、内側へ-
    'down': ([(10, 125), (4, 115)], [(10, 125), (4, 115)]),
    'point': ([(10, 125), (4, 115)], [(75, 125), (92, 125)]),
    'think': ([(10, 125), (4, 115)], [(-25, 115), (-172, 150)]),
    'phone': ([(-12, 125), (-125, 105)], [(-12, 125), (-125, 105)]),
    'cheer': ([(150, 125), (168, 115)], [(150, 125), (168, 115)]),
    'shrug': ([(55, 105), (125, 95)], [(55, 105), (125, 95)]),
    'hands_face': ([(-30, 115), (-176, 170)], [(-30, 115), (-176, 170)]),
}


def tapered(p, a, b, w0, w1, col):
    (x0, y0), (x1, y1) = a, b
    dx, dy = x1 - x0, y1 - y0; L = math.hypot(dx, dy) or 1
    nx, ny = -dy / L, dx / L
    pts = [(x0 + nx * w0 / 2, y0 + ny * w0 / 2), (x1 + nx * w1 / 2, y1 + ny * w1 / 2),
           (x1 - nx * w1 / 2, y1 - ny * w1 / 2), (x0 - nx * w0 / 2, y0 - ny * w0 / 2)]
    p.poly(pts, col, w=6)
    p.ell(x1 - w1 / 2, y1 - w1 / 2, x1 + w1 / 2, y1 + w1 / 2, col, outline=False)


def hand(p, x, y, ang):
    p.ell(x - 30, y - 28, x + 30, y + 32, SKIN, w=6)
    tx, ty = x + math.cos(ang) * 26, y + math.sin(ang) * 26
    p.ell(tx - 13, ty - 13, tx + 13, ty + 13, SKIN, w=5)


def legs(p, who, sw):
    _, pants, shoe, _ = STYLE[who]
    for side in (-1, 1):
        a = math.radians(22 * sw * side)
        x0, y0 = side * 58, 470
        x1, y1 = x0 + math.sin(a) * 190, y0 + math.cos(a) * 190
        tapered(p, (x0, y0), (x1, y1), 72, 58, pants)
        p.poly([(x1 - 50 + side * 8, y1 - 10), (x1 + 50 + side * 14, y1 - 10), (x1 + 58 + side * 14, y1 + 26), (x1 - 52 + side * 8, y1 + 26)], shoe, w=6)
        p.poly([(x1 - 50 + side * 8, y1 + 14), (x1 + 58 + side * 14, y1 + 14), (x1 + 58 + side * 14, y1 + 26), (x1 - 52 + side * 8, y1 + 26)], light(shoe, 0.6), outline=False)


def arms(p, who, pose, sw):
    sleeve, _, _, bw = STYLE[who]
    segs2 = POSES.get(pose, POSES['down']) if pose != 'walk' else (
        [(25 * sw, 125), (25 * sw + 12, 115)], [(-25 * sw, 125), (-25 * sw + 12, 115)])
    for side, segs in ((-1, segs2[0]), (1, segs2[1])):
        x, y = side * (bw - 18), 228
        pts = [(x, y)]
        for ang, ln in segs:
            a = math.radians(ang)
            x += side * math.sin(a) * ln; y += math.cos(a) * ln
            pts.append((x, y))
        tapered(p, pts[0], pts[1], 66, 56, sleeve)
        tapered(p, pts[1], pts[2], 56, 48, sleeve)
        (ex, ey), (wx, wy) = pts[1], pts[2]
        L = math.hypot(wx - ex, wy - ey) or 1
        cx, cy = wx - (wx - ex) / L * 12, wy - (wy - ey) / L * 12
        p.ell(cx - 28, cy - 28, cx + 28, cy + 28, shade(sleeve, 0.9), w=5)  # 袖口
        hand(p, wx + (wx - ex) / L * 18, wy + (wy - ey) / L * 18, math.atan2(wy - ey, wx - ex) - side * 1.2)


def torso(p, col, bw, hem=520, flare=12):
    pts = path(bez([(-bw, 205), (-bw - 20, 230), (-bw - flare, 420), (-bw - flare, hem)]),
               bez([(-bw - flare, hem), (0, hem + 22), (bw + flare, hem)]),
               bez([(bw + flare, hem), (bw + flare, 420), (bw + 20, 230), (bw, 205)]),
               bez([(bw, 205), (0, 176), (-bw, 205)]))
    p.poly(pts, col, w=8)
    p.poly(path(bez([(bw * 0.55, 215), (bw + 10, 300), (bw + flare - 4, hem - 4)]), [(bw * 0.55, hem + 8)]), shade(col, 0.9), outline=False)


# ---------------- 各キャラクター ----------------
def _mina(p, mood, blink, mo):
    hair, hl = (86, 58, 50), (140, 100, 86)
    p.poly(path(bez([(-184, -40), (-204, 110), (-182, 178), (-118, 170)]), bez([(-118, 170), (0, 120), (118, 170)]),
                bez([(118, 170), (182, 178), (204, 110), (184, -40)]), bez([(184, -40), (190, -250), (-190, -250), (-184, -40)])), hair, w=8)
    neck(p)
    c = STYLE['mina'][0]
    torso(p, c, 138)
    p.poly(path(bez([(-95, 205), (0, 250), (95, 205)]), bez([(95, 205), (60, 175), (-60, 175), (-95, 205)])), shade(c, 0.86), w=6)  # フード
    for side in (-1, 1):
        p.line([(side * 26, 236), (side * 30, 320)], (255, 255, 255), w=6)
        p.ell(side * 30 - 7, 316, side * 30 + 7, 334, (255, 214, 64), w=3)
    p.line(bez([(-80, 400), (-95, 470), (95, 470), (80, 400)]), shade(c, 0.7), w=6)  # ポケット
    face(p, (116, 76, 58), mood, blink, mo, (96, 66, 56))
    locks = [(-125, -6), (-72, 2), (-20, -4), (32, 4), (84, -4), (128, -8)]  # 前髪の房（頭の内側に収める）
    for x, yb in locks:
        p.poly(path(bez([(x - 40, -150), (x - 38, -60), (x - 4, yb)]), bez([(x - 4, yb), (x + 22, -70), (x + 34, -150)])), hair, w=6)
    p.poly(path(bez([(-170, -40), (-176, -222), (0, -226)]), bez([(0, -226), (176, -222), (170, -40)]), [(150, -90), (-150, -90)]), hair, outline=False)
    for side in (-1, 1):  # サイドの髪
        p.poly(path(bez([(side * 150, -60), (side * 182, 60), (side * 150, 150)]), bez([(side * 150, 150), (side * 140, 60), (side * 118, -40)])), hair, w=6)
    p.arc(-120, -190, 40, -100, 200, 300, hl, w=12)  # ツヤ
    p.line(bez([(10, -218), (40, -280), (70, -250), (50, -230)]), OUT, w=8)  # アホ毛
    p.line(bez([(10, -218), (40, -280), (70, -250), (50, -230)]), hair, w=4)
    cx, cy, r = 120, -120, 26  # 星のヘアピン
    star = [(cx + math.cos(-math.pi / 2 + k * math.pi / 5) * (r if k % 2 == 0 else r * 0.45),
             cy + math.sin(-math.pi / 2 + k * math.pi / 5) * (r if k % 2 == 0 else r * 0.45)) for k in range(10)]
    p.poly(star, (255, 214, 64), w=4)


def _takumi(p, mood, blink, mo):
    hair, hl = (40, 42, 58), (90, 96, 130)
    neck(p)
    c = STYLE['takumi'][0]
    torso(p, c, 145, flare=8)
    p.poly([(-62, 190), (62, 190), (40, 300), (-40, 300)], WHITE, w=6)  # Tシャツ
    for side in (-1, 1):  # 襟
        p.poly([(side * 66, 186), (side * 110, 230), (side * 60, 330), (side * 38, 300)], shade(c, 0.85), w=6)
    p.line([(0, 300), (0, 520)], shade(c, 0.65), w=5)
    face(p, (70, 70, 100), mood, blink, mo, (50, 50, 64))
    p.poly(path(bez([(-166, -30), (-186, -240), (186, -240), (166, -30)]), [(150, -60), (-150, -60)]), hair, w=8)
    tips = [(-130, -36), (-88, -54), (-44, -38), (0, -62), (44, -42), (90, -64), (130, -40)]
    for x, y in tips:
        p.poly([(x - 34, -120), (x, y), (x + 34, -120)], hair, outline=False)
    p.line([(-152, -70)] + tips + [(152, -70)], OUT, w=6)
    p.arc(-110, -200, 60, -120, 200, 320, hl, w=12)


def _hakase(p, mood, blink, mo):
    hair = (240, 240, 248)
    for hx, hy, r in [(-175, -30, 66), (175, -30, 66), (-160, -120, 62), (160, -120, 62), (-100, -190, 66), (0, -212, 70), (100, -190, 66),
                      (-185, 50, 50), (185, 50, 50)]:
        p.ell(hx - r, hy - r, hx + r, hy + r, hair, w=7)
        p.ell(hx - r * 0.7, hy + r * 0.1, hx + r * 0.6, hy + r * 0.85, (214, 214, 230), outline=False)
    neck(p)
    c = STYLE['hakase'][0]
    torso(p, c, 150, hem=560, flare=22)  # 白衣（長め）
    p.poly([(-58, 188), (58, 188), (30, 360), (-30, 360)], (176, 206, 255), w=6)  # シャツ
    p.poly([(-14, 196), (14, 196), (22, 300), (0, 330), (-22, 300)], (255, 92, 64), w=5)  # ネクタイ
    for side in (-1, 1):  # 襟
        p.poly([(side * 62, 184), (side * 120, 220), (side * 70, 300), (side * 30, 370)], (236, 238, 246), w=6)
        p.ell(side * 40 - 9, 420, side * 40 + 9, 438, (200, 200, 214), w=3)
    p.poly([(70, 330), (130, 330), (126, 380), (74, 380)], (236, 238, 246), w=5)  # 胸ポケット
    for i, col in enumerate(((255, 92, 64), (80, 130, 255))):
        p.poly([(80 + i * 18, 300), (92 + i * 18, 300), (92 + i * 18, 340), (80 + i * 18, 340)], col, w=3)
    face(p, (70, 96, 170), mood, blink, mo, (210, 210, 224))
    for hx, hy, r in [(-110, -120, 58), (-40, -150, 62), (40, -150, 62), (110, -120, 58)]:  # 前髪
        p.ell(hx - r, hy - r, hx + r, hy + r, hair, w=7)
    p.ell(-150, -150, 150, -60, hair, outline=False)
    for side in (-1, 1):  # 丸メガネ
        gx = side * 68
        p.d.ellipse(p.B(gx - 58, -16, gx + 58, 96), outline=OUT, width=int(10 * p.s))
        p.arc(gx - 44, -4, gx + 8, 50, 200, 260, WHITE, w=7)
    p.line([(-12, 36), (12, 36)], w=9)
    for side in (-1, 1):  # 口ひげ
        p.poly(bez([(0, 104), (side * 40, 88), (side * 76, 112), (side * 36, 124)], 10) + [(0, 116)], hair, w=5)


def render(who, scale, mood='normal', t=0.0, talking=False, pose='down'):
    """キャラクター（全身）を透過画像で返す。画像内の頭の中心は (w/2, 0.36*h)"""
    blink = (t % 3.1) < 0.12
    moq = round(4 * (0.5 + 0.5 * math.sin(t * 2 * math.pi * 4))) / 4 if talking else 0.0
    swq = round(8 * math.sin(t * 2 * math.pi * 1.8)) / 8 if pose == 'walk' else 0.0
    m = 'talk' if (talking and mood == 'normal') else mood
    return _render(who, round(scale, 3), m, blink, moq, pose, swq)


@lru_cache(maxsize=512)
def _render(who, scale, m, blink, mo, pose, sw):
    s = scale * SS
    w, h = int(1300 * s), int(1650 * s)
    lay = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    p = Pen(ImageDraw.Draw(lay, 'RGBA'), s, w / 2, h * 0.36)
    legs(p, who, sw)
    {'hakase': _hakase, 'mina': _mina, 'takumi': _takumi}[who](p, m, blink, mo)
    arms(p, who, pose, sw)
    return lay.resize((w // SS, h // SS), Image.LANCZOS)


def draw_chara(im, who, cx, cy, scale, mood='normal', t=0.0, talking=False, tilt=0.0, pose='down', flip=False):
    lay = render(who, scale, mood, t, talking, pose).copy()
    if flip:
        lay = lay.transpose(Image.FLIP_LEFT_RIGHT)
    bounce = (math.sin(t * 2 * math.pi * 1.2) * 6 + (abs(math.sin(t * 2 * math.pi * 4)) * 8 if talking else 0)
              + (abs(math.sin(t * 2 * math.pi * 1.8)) * 14 if pose == 'walk' else 0)) * scale
    if tilt:
        lay = lay.rotate(tilt, resample=Image.BICUBIC, center=(lay.width / 2, lay.height * 0.36))
    im.alpha_composite(lay, (int(cx - lay.width / 2), int(cy - lay.height * 0.36 - bounce)))
