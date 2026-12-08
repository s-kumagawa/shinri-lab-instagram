"""しんりラボのキャラクター v3（オリジナル・アニメ調、関節リグつき）。
- hakase（ハカセ）：白衣・丸メガネ・ふわふわの白髪と口ひげ。説明役。
- mina（ミナ）：ボブヘア・ミントのパーカー。視聴者の代わりに悩みを言う役。
- takumi（タクミ）：短い黒髪・ネイビーのジャケット。会話の相手役。

仕組み（一般的な2Dアニメのリグと同じ考え方）
- 骨格：足元（地面）を原点に、腰→胴→首→頭、肩→肘→手首、股→膝→足首 の関節を角度で動かす。
- 継ぎ目なし：手足は「輪郭線を先に描く → 胴体 → 中の色を塗る」の順で描くため、肘・膝・肩に線が出ない。
- ポーズ切り替え：prev_pose から pose へ blend（0→1）でなめらかに補間（呼ぶ側でイージングした値を渡す）。
- 二次的な動き：呼吸・小さな揺れ（いつでも）、話すときのうなずきと身ぶり、歩き（4コマのサイクル：接地・沈み・すれ違い・伸び）。
- 足は地面に固定（体の上下動は腰から上だけ）。jump（0〜1）で小さく跳ねて着地で少し縮む。

draw_chara(im, who, cx, cy, scale, mood='normal', t=0, talking=False, tilt=0, pose='down', flip=False,
           prev_pose=None, blend=1.0, jump=0.0)
  (cx, cy) は頭の中心（足元は cy + 690*scale）
  mood: normal / happy / sad / wow / think
  pose: down / walk / point / think / phone / cheer / shrug / hands_face / wave"""
import math
from PIL import Image, ImageDraw

SS = 2
OUT = (58, 44, 44)
SKIN = (255, 230, 212)
SKIN_SH = (246, 200, 182)
WHITE = (255, 255, 255)
BLUSH = (255, 176, 176)
HEAD_H = 690       # 足元から頭の中心までの高さ（単位）
HIP_Y = 470        # 頭の中心から腰の関節まで
NECK_Y = 150       # 頭の中心から首まで
SHOULDER_Y = 228
OL = 7             # 輪郭線の太さ


def shade(c, f=0.84):
    return tuple(int(v * f) for v in c[:3])


def light(c, f=0.35):
    return tuple(int(v + (255 - v) * f) for v in c[:3])


def lerp(a, b, k):
    return a + (b - a) * k


def ease(k):
    k = max(0.0, min(1.0, k)); return k * k * (3 - 2 * k)


def bez(pts, n=16):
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


def rot(pt, c, deg):
    a = math.radians(deg); x, y = pt[0] - c[0], pt[1] - c[1]
    return (c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a))


class Pen:
    """単位座標（頭の中心が原点・下が+）を、変形 tf を通して画像のピクセルに描く"""
    def __init__(self, d, s, ox, oy, tf=None):
        self.d, self.s, self.ox, self.oy, self.tf = d, s, ox, oy, (tf or (lambda p: p))

    def P(self, pts):
        out = []
        for p in pts:
            x, y = self.tf(p); out.append((self.ox + x * self.s, self.oy + y * self.s))
        return out

    def poly(self, pts, fill, outline=True, w=OL):
        q = self.P(pts)
        if fill is not None:
            self.d.polygon(q, fill=fill)
        if outline:
            self.d.line(q + [q[0], q[1]], fill=OUT, width=int(w * self.s), joint='curve')

    def line(self, pts, col=OUT, w=OL):
        self.d.line(self.P(pts), fill=col, width=max(1, int(w * self.s)), joint='curve')

    def _ellpts(self, x0, y0, x1, y1, a0=0, a1=360, n=36):
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
        return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]

    def ell(self, x0, y0, x1, y1, fill, outline=True, w=OL):
        self.poly(self._ellpts(x0, y0, x1, y1)[:-1], fill, outline, w)

    def arc(self, x0, y0, x1, y1, a0, a1, col=OUT, w=OL):
        self.line(self._ellpts(x0, y0, x1, y1, a0, a1, 18), col, w)


# ---------------- 顔 ----------------
def face_path():
    pts = []
    for i in range(48):
        th = 2 * math.pi * i / 48; c, s_ = math.cos(th), math.sin(th)
        pts.append((158 * c, 150 * s_) if s_ < 0 else (158 * c * (1 - 0.22 * s_ ** 2), 150 * s_ * (1 + 0.12 * (1 - abs(c)))))
    return pts


def eye(p, x, y, iris, mood, blink):
    w, h = 40, 52
    if blink:
        p.arc(x - w, y - 6, x + w, y + 34, 200, 340, w=9); return
    if mood == 'happy':
        p.arc(x - w * 0.9, y - h * 0.3, x + w * 0.9, y + h * 0.9, 200, 340, w=10); return
    if mood == 'wow': h *= 1.12
    p.ell(x - w, y - h, x + w, y + h, WHITE, outline=False)
    ir = 0.62 if mood == 'wow' else 0.82
    iw, ih, iy = w * ir, h * ir * 0.98, y + h * 0.08
    p.ell(x - iw, iy - ih, x + iw, iy + ih, iris, outline=False)
    p.ell(x - iw * 0.85, iy - ih * 0.05, x + iw * 0.85, iy + ih * 0.95, light(iris, 0.35), outline=False)
    p.ell(x - iw * 0.45, iy - ih * 0.45, x + iw * 0.45, iy + ih * 0.35, shade(iris, 0.35), outline=False)
    p.ell(x - iw * 0.75, iy - ih * 0.85, x - iw * 0.05, iy - ih * 0.2, WHITE, outline=False)
    p.ell(x + iw * 0.2, iy + ih * 0.35, x + iw * 0.55, iy + ih * 0.7, WHITE, outline=False)
    p.arc(x - w * 1.05, y - h * 1.02, x + w * 1.05, y + h * 0.9, 200, 340, w=11)
    side = 1 if x > 0 else -1
    p.poly([(x + side * w * 0.95, y - h * 0.45), (x + side * w * 1.35, y - h * 0.75), (x + side * w * 1.0, y - h * 0.2)], OUT, outline=False)


def brow(p, x, y, mood, col, side):
    lift = -14 if mood == 'wow' else 0
    tilt = {'sad': -10, 'think': 6, 'happy': -2}.get(mood, 0) * side
    p.line(bez([(x - 30, y + lift + tilt), (x, y - 12 + lift), (x + 30, y + lift - tilt)]), col, w=9)


def mouth(p, y, mood, mo, w=60):
    if mood == 'wow':
        p.ell(-16, y - 6, 16, y + 30, (150, 50, 60), w=6)
    elif mo > 0.15 or mood == 'happy':
        o = max(mo, 0.7 if mood == 'happy' else 0); hh = 18 + 30 * o
        p.poly(path(bez([(-w * 0.5, y), (0, y - 6), (w * 0.5, y)]), bez([(w * 0.5, y), (w * 0.3, y + hh), (-w * 0.3, y + hh), (-w * 0.5, y)])), (150, 50, 60), w=6)
        p.poly(bez([(-w * 0.28, y + hh * 0.8), (0, y + hh * 0.3), (w * 0.28, y + hh * 0.8)]), (255, 135, 140), outline=False)
    elif mood == 'sad':
        p.line(bez([(-22, y + 12), (-8, y + 2), (6, y + 10), (22, y + 4)]), w=6)
    else:
        p.line(bez([(-24, y), (0, y + 14), (24, y)]), w=6)


def face(p, iris, mood, blink, mo, browcol):
    p.poly(face_path(), SKIN, w=8)
    for side in (-1, 1):
        eye(p, side * 64, 38, iris, mood, blink)
        brow(p, side * 64, -32, mood, browcol, side)
        p.ell(side * 108 - 34, 84, side * 108 + 34, 116, BLUSH, outline=False)
        for i in range(3):
            p.line([(side * 108 - 18 + i * 14, 108), (side * 108 - 10 + i * 14, 92)], (240, 130, 130), w=4)
    mouth(p, 128, mood, mo)


# ---------------- 体の部品 ----------------
STYLE = {  # 袖・ズボン・靴・肩幅
    'hakase': ((252, 252, 255), (100, 100, 122), (110, 76, 60), 150),
    'mina': ((118, 214, 192), (74, 88, 140), (244, 112, 92), 138),
    'takumi': ((64, 86, 146), (54, 54, 68), (44, 44, 52), 145),
}
# 腕：(上腕の角度, 前腕の角度) 真下=0、外側へ+、内側（体の前）へ-。左＝画面左の腕。lean：体の傾き、head：首のかしげ
POSE_DEF = {
    'down': {'armL': (14, 6), 'armR': (14, 6), 'lean': 0, 'head': 0},
    'walk': {'armL': (14, 0), 'armR': (14, 0), 'lean': 0, 'head': 0},
    'point': {'armL': (14, 6), 'armR': (78, 92), 'lean': 3, 'head': 4},
    'think': {'armL': (6, -40), 'armR': (-22, -168), 'lean': 0, 'head': 7},
    'phone': {'armL': (-14, -122), 'armR': (-14, -122), 'lean': 0, 'head': -6},
    'cheer': {'armL': (148, 166), 'armR': (148, 166), 'lean': 0, 'head': 0},
    'shrug': {'armL': (52, 120), 'armR': (52, 120), 'lean': 0, 'head': -5},
    'hands_face': {'armL': (-28, -172), 'armR': (-28, -172), 'lean': 0, 'head': 0},
    'wave': {'armL': (14, 6), 'armR': (130, 170), 'lean': -2, 'head': 4},
}
UPPER, FORE, THIGH, SHIN = 125, 112, 108, 100


def solve_pose(pose, prev_pose, blend, t, talking):
    """関節の角度と体の上下動を求める（ポーズの補間＋呼吸＋話す動き＋歩き）"""
    a = POSE_DEF.get(pose, POSE_DEF['down']); b = POSE_DEF.get(prev_pose, a) if prev_pose else a
    k = ease(blend)
    J = {'armL': tuple(lerp(b['armL'][i], a['armL'][i], k) for i in range(2)),
         'armR': tuple(lerp(b['armR'][i], a['armR'][i], k) for i in range(2)),
         'lean': lerp(b['lean'], a['lean'], k), 'head': lerp(b['head'], a['head'], k),
         'bob': 0.0, 'liftL': 0.0, 'liftR': 0.0}
    br = math.sin(2 * math.pi * 0.45 * t)  # 呼吸
    J['bob'] += 3 * br
    J['armL'] = (J['armL'][0] + 2 * br, J['armL'][1] + 2 * br)
    J['armR'] = (J['armR'][0] + 2 * br, J['armR'][1] + 2 * br)
    J['head'] += 1.5 * math.sin(2 * math.pi * 0.27 * t + 1)
    if talking:  # うなずき＋身ぶり
        J['head'] += 3.5 * math.sin(2 * math.pi * 1.9 * t)
        J['bob'] += 2 * abs(math.sin(2 * math.pi * 1.9 * t))
        if pose in ('point', 'wave'):
            J['armR'] = (J['armR'][0] + 5 * math.sin(2 * math.pi * 2 * t), J['armR'][1] + 9 * math.sin(2 * math.pi * 2 * t))
        elif pose == 'down':
            g = 0.5 + 0.5 * math.sin(2 * math.pi * 0.9 * t)
            J['armR'] = (lerp(J['armR'][0], 16, g), lerp(J['armR'][1], -62, g))  # 手を胸の前に上げて話す
    if pose == 'walk' or prev_pose == 'walk':
        w = k if pose == 'walk' else 1 - k
        ph = 2 * math.pi * 1.7 * t
        sL, sR = max(0.0, math.sin(ph)), max(0.0, -math.sin(ph))
        J['liftL'], J['liftR'] = sL * w, sR * w
        J['bob'] += -11 * abs(math.sin(ph)) * w      # すれ違いで伸び、接地で沈む
        J['lean'] += 2.5 * math.sin(ph) * w           # 体の左右の重心移動
        J['armL'] = (J['armL'][0] - 16 * math.sin(ph) * w, J['armL'][1] - 16 * math.sin(ph) * w - 14 * sR * w)
        J['armR'] = (J['armR'][0] + 16 * math.sin(ph) * w, J['armR'][1] + 16 * math.sin(ph) * w - 14 * sL * w)
    return J


def limb_pts(start, a1, a2, l1, l2, side):
    x, y = start
    e = (x + side * math.sin(math.radians(a1)) * l1, y + math.cos(math.radians(a1)) * l1)
    w = (e[0] + side * math.sin(math.radians(a2)) * l2, e[1] + math.cos(math.radians(a2)) * l2)
    return [start, e, w]


def stroke(p, pts, widths, col, outline):
    """関節を丸くつないだ太線。outline=True は輪郭だけ（太め・暗色）"""
    for i in range(len(pts) - 1):
        w = widths[i] + (2 * OL if outline else 0)
        p.line([pts[i], pts[i + 1]], OUT if outline else col, w=w)
    for i, q in enumerate(pts):
        w = widths[min(i, len(widths) - 1)] + (2 * OL if outline else 0)
        p.ell(q[0] - w / 2, q[1] - w / 2, q[0] + w / 2, q[1] + w / 2, OUT if outline else col, outline=False)


def hand(p, wx, wy, ang, side):
    hx, hy = wx + math.cos(ang) * 16, wy + math.sin(ang) * 16
    p.ell(hx - 30, hy - 28, hx + 30, hy + 30, SKIN, w=6)
    tx, ty = hx + math.cos(ang - side * 1.3) * 26, hy + math.sin(ang - side * 1.3) * 26
    p.ell(tx - 13, ty - 13, tx + 13, ty + 13, SKIN, w=5)


def leg_geo(side, lift):
    hip = (side * 58, HIP_Y)
    foot_y = HIP_Y + THIGH + SHIN - 62 * lift
    foot = (side * (62 + 6 * lift), foot_y)
    knee = ((hip[0] + foot[0]) / 2 + side * 16 * lift, (hip[1] + foot[1]) / 2 - 8 * lift)
    return [hip, knee, foot]


def shoe(p, x, y, col, side, lift):
    tilt = 14 * lift * side
    pts = [(x - 48, y - 12), (x + 48, y - 12), (x + 56, y + 24), (x - 50, y + 24)]
    pts = [rot(q, (x, y), tilt) for q in pts]
    p.poly(pts, col, w=6)
    p.line([rot((x - 48, y + 14), (x, y), tilt), rot((x + 54, y + 14), (x, y), tilt)], light(col, 0.6), w=8)


def torso(p, col, bw, hem=520, flare=12):
    pts = path(bez([(-bw, 205), (-bw - 20, 230), (-bw - flare, 420), (-bw - flare, hem)]),
               bez([(-bw - flare, hem), (0, hem + 22), (bw + flare, hem)]),
               bez([(bw + flare, hem), (bw + flare, 420), (bw + 20, 230), (bw, 205)]),
               bez([(bw, 205), (0, 176), (-bw, 205)]))
    p.poly(pts, col, w=8)
    p.poly(path(bez([(bw * 0.55, 215), (bw + 10, 300), (bw + flare - 4, hem - 4)]), [(bw * 0.55, hem + 8)]), shade(col, 0.9), outline=False)


def neck(p):
    p.poly([(-40, 120), (40, 120), (38, 205), (-38, 205)], SKIN, w=6)
    p.poly([(-38, 140), (38, 140), (36, 170), (-36, 170)], SKIN_SH, outline=False)


# ---------------- 各キャラクター（後ろ髪 / 体 / 顔と前髪） ----------------
def mina_back(p):
    p.poly(path(bez([(-184, -40), (-204, 110), (-182, 178), (-118, 170)]), bez([(-118, 170), (0, 120), (118, 170)]),
                bez([(118, 170), (182, 178), (204, 110), (184, -40)]), bez([(184, -40), (190, -250), (-190, -250), (-184, -40)])), (86, 58, 50), w=8)


def mina_body(p):
    c = STYLE['mina'][0]
    neck(p); torso(p, c, 138)
    p.poly(path(bez([(-95, 205), (0, 250), (95, 205)]), bez([(95, 205), (60, 175), (-60, 175), (-95, 205)])), shade(c, 0.86), w=6)
    for side in (-1, 1):
        p.line([(side * 26, 236), (side * 30, 320)], WHITE, w=6)
        p.ell(side * 30 - 7, 316, side * 30 + 7, 334, (255, 214, 64), w=3)
    p.line(bez([(-80, 400), (-95, 470), (95, 470), (80, 400)]), shade(c, 0.7), w=6)


def mina_front(p, mood, blink, mo):
    hair, hl = (86, 58, 50), (140, 100, 86)
    face(p, (116, 76, 58), mood, blink, mo, (96, 66, 56))
    for x, yb in [(-125, -6), (-72, 2), (-20, -4), (32, 4), (84, -4), (128, -8)]:
        p.poly(path(bez([(x - 40, -150), (x - 38, -60), (x - 4, yb)]), bez([(x - 4, yb), (x + 22, -70), (x + 34, -150)])), hair, w=6)
    p.poly(path(bez([(-170, -40), (-176, -222), (0, -226)]), bez([(0, -226), (176, -222), (170, -40)]), [(150, -90), (-150, -90)]), hair, outline=False)
    for side in (-1, 1):
        p.poly(path(bez([(side * 150, -60), (side * 182, 60), (side * 150, 150)]), bez([(side * 150, 150), (side * 140, 60), (side * 118, -40)])), hair, w=6)
    p.arc(-120, -190, 40, -100, 200, 300, hl, w=12)
    p.line(bez([(10, -218), (40, -280), (70, -250), (50, -230)]), OUT, w=8)
    p.line(bez([(10, -218), (40, -280), (70, -250), (50, -230)]), hair, w=4)
    cx, cy, r = 120, -120, 26
    p.poly([(cx + math.cos(-math.pi / 2 + k * math.pi / 5) * (r if k % 2 == 0 else r * 0.45),
             cy + math.sin(-math.pi / 2 + k * math.pi / 5) * (r if k % 2 == 0 else r * 0.45)) for k in range(10)], (255, 214, 64), w=4)


def takumi_back(p):
    pass


def takumi_body(p):
    c = STYLE['takumi'][0]
    neck(p); torso(p, c, 145, flare=8)
    p.poly([(-62, 190), (62, 190), (40, 300), (-40, 300)], WHITE, w=6)
    for side in (-1, 1):
        p.poly([(side * 66, 186), (side * 110, 230), (side * 60, 330), (side * 38, 300)], shade(c, 0.85), w=6)
    p.line([(0, 300), (0, 520)], shade(c, 0.65), w=5)


def takumi_front(p, mood, blink, mo):
    hair, hl = (40, 42, 58), (90, 96, 130)
    face(p, (70, 70, 100), mood, blink, mo, (50, 50, 64))
    p.poly(path(bez([(-166, -30), (-186, -240), (186, -240), (166, -30)]), [(150, -60), (-150, -60)]), hair, w=8)
    tips = [(-130, -36), (-88, -54), (-44, -38), (0, -62), (44, -42), (90, -64), (130, -40)]
    for x, y in tips:
        p.poly([(x - 34, -120), (x, y), (x + 34, -120)], hair, outline=False)
    p.line([(-152, -70)] + tips + [(152, -70)], OUT, w=6)
    p.arc(-110, -200, 60, -120, 200, 320, hl, w=12)


def hakase_back(p):
    hair = (240, 240, 248)
    for hx, hy, r in [(-175, -30, 66), (175, -30, 66), (-160, -120, 62), (160, -120, 62), (-100, -190, 66), (0, -212, 70), (100, -190, 66),
                      (-185, 50, 50), (185, 50, 50)]:
        p.ell(hx - r, hy - r, hx + r, hy + r, hair, w=7)
        p.ell(hx - r * 0.7, hy + r * 0.1, hx + r * 0.6, hy + r * 0.85, (214, 214, 230), outline=False)


def hakase_body(p):
    c = STYLE['hakase'][0]
    neck(p); torso(p, c, 150, hem=560, flare=22)
    p.poly([(-58, 188), (58, 188), (30, 360), (-30, 360)], (176, 206, 255), w=6)
    p.poly([(-14, 196), (14, 196), (22, 300), (0, 330), (-22, 300)], (255, 92, 64), w=5)
    for side in (-1, 1):
        p.poly([(side * 62, 184), (side * 120, 220), (side * 70, 300), (side * 30, 370)], (236, 238, 246), w=6)
        p.ell(side * 40 - 9, 420, side * 40 + 9, 438, (200, 200, 214), w=3)
    p.poly([(70, 330), (130, 330), (126, 380), (74, 380)], (236, 238, 246), w=5)
    for i, col in enumerate(((255, 92, 64), (80, 130, 255))):
        p.poly([(80 + i * 18, 300), (92 + i * 18, 300), (92 + i * 18, 340), (80 + i * 18, 340)], col, w=3)


def hakase_front(p, mood, blink, mo):
    hair = (240, 240, 248)
    face(p, (70, 96, 170), mood, blink, mo, (210, 210, 224))
    for hx, hy, r in [(-110, -120, 58), (-40, -150, 62), (40, -150, 62), (110, -120, 58)]:
        p.ell(hx - r, hy - r, hx + r, hy + r, hair, w=7)
    p.ell(-150, -150, 150, -60, hair, outline=False)
    for side in (-1, 1):
        gx = side * 68
        p.ell(gx - 58, -16, gx + 58, 96, None, w=10)
        p.arc(gx - 44, -4, gx + 8, 50, 200, 260, WHITE, w=7)
    p.line([(-12, 36), (12, 36)], w=9)
    for side in (-1, 1):
        p.poly(bez([(0, 104), (side * 40, 88), (side * 76, 112), (side * 36, 124)], 10) + [(0, 116)], hair, w=5)


PARTS = {'mina': (mina_back, mina_body, mina_front), 'takumi': (takumi_back, takumi_body, takumi_front),
         'hakase': (hakase_back, hakase_body, hakase_front)}


def render(who, scale, mood='normal', t=0.0, talking=False, pose='down', prev_pose=None, blend=1.0, squash=0.0):
    """キャラクター（全身）を透過画像で返す。足元は画像の (w/2, h-40*scale)"""
    s = scale * SS
    W_, H_ = 1100, 1150
    w, h = int(W_ * s), int(H_ * s)
    lay = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(lay, 'RGBA')
    ox, oy = w / 2, h - 40 * s - HEAD_H * s   # 頭の中心のピクセル位置（体は頭の中心基準の単位座標で描く）
    J = solve_pose(pose, prev_pose, blend, t, talking)
    blink = (t % 3.1) < 0.12
    mo = (0.5 + 0.5 * math.sin(t * 2 * math.pi * 4)) if talking else 0.0
    m = mood if mood != 'talk' else 'normal'
    hip_c = (0, HIP_Y)
    sq = 1 - 0.08 * squash
    def body_tf(q):  # 腰を中心に傾け、上下にはずむ（足は動かさない）
        x, y = rot(q, hip_c, J['lean'])
        return (x, HIP_Y + (y - HIP_Y) * sq - J['bob'])
    neck_c = body_tf((0, NECK_Y))
    def head_tf(q):
        x, y = body_tf(q)
        return rot((x, y), neck_c, J['head'])
    pb, ph, pl = Pen(d, s, ox, oy, body_tf), Pen(d, s, ox, oy, head_tf), Pen(d, s, ox, oy)
    sleeve, pants, shoe_c, bw = STYLE[who]
    back, body, front = PARTS[who]
    # 脚：輪郭 → 塗り（腰は胴体の下に隠れる）
    legs = [(side, leg_geo(side, J['liftL'] if side < 0 else J['liftR'])) for side in (-1, 1)]
    for side, g in legs:
        stroke(pl, g, [70, 62], pants, True)
    for side, g in legs:
        stroke(pl, g, [70, 62], pants, False)
        shoe(pl, g[2][0] + side * 10, g[2][1] + 4, shoe_c, side, J['liftL'] if side < 0 else J['liftR'])
    back(ph)
    # 腕：輪郭（胴体の下）→ 胴体 → 腕の塗り（肩の継ぎ目が出ない）
    arms = []
    for side, key in ((-1, 'armL'), (1, 'armR')):
        a1, a2 = J[key]
        sh = body_tf((side * (bw - 22), SHOULDER_Y))
        a1b, a2b = a1 - side * J['lean'], a2 - side * J['lean']
        arms.append((side, limb_pts(sh, a1b, a2b, UPPER, FORE, side), a2b))
    for side, g, _ in arms:
        stroke(pl, g, [64, 54], sleeve, True)
    body(pb)
    for side, g, a2 in arms:
        stroke(pl, g, [64, 54], sleeve, False)
        # 肩から少し下より先には細い輪郭をつけ、胴体と重なっても腕の形が見えるようにする（肩はなじませたまま）
        sx, sy = g[0]; ex_, ey_ = g[1]
        pa = (sx + (ex_ - sx) * 0.45, sy + (ey_ - sy) * 0.45)
        seg = [pa, g[1], g[2]]
        for i in range(2):
            pl.line([seg[i], seg[i + 1]], OUT, w=[64, 54][i] + 6)
        for q, wd in zip(seg[1:], (64, 54)):
            pl.ell(q[0] - (wd + 6) / 2, q[1] - (wd + 6) / 2, q[0] + (wd + 6) / 2, q[1] + (wd + 6) / 2, OUT, outline=False)
        stroke(pl, seg, [64, 54], sleeve, False)
        pl.ell(pa[0] - 33, pa[1] - 33, pa[0] + 33, pa[1] + 33, sleeve, outline=False)
        (ex, ey), (wx, wy) = g[1], g[2]
        ang = math.atan2(wy - ey, wx - ex)
        pl.ell(wx - 29, wy - 29, wx + 29, wy + 29, shade(sleeve, 0.9), w=5)   # 袖口
        hand(pl, wx, wy, ang, side)
    front(ph, m, blink, mo)
    return lay


def draw_chara(im, who, cx, cy, scale, mood='normal', t=0.0, talking=False, tilt=0.0, pose='down', flip=False,
               prev_pose=None, blend=1.0, jump=0.0):
    """(cx, cy)＝頭の中心。jump（0〜1）で跳ねる（上がって着地で縮む）"""
    hop = math.sin(math.pi * min(1, jump)) if 0 < jump < 1 else 0.0
    squash = max(0.0, 1 - abs(jump - 1) * 6) if jump > 0.8 else 0.0
    lay = render(who, scale, mood, t, talking, pose, prev_pose, blend, squash)
    small = lay.resize((lay.width // SS, lay.height // SS), Image.LANCZOS)
    if flip:
        small = small.transpose(Image.FLIP_LEFT_RIGHT)
    if tilt:
        small = small.rotate(tilt, resample=Image.BICUBIC, center=(small.width / 2, small.height - 40 * scale))
    foot_y = cy + HEAD_H * scale - hop * 70 * scale
    im.alpha_composite(small, (int(cx - small.width / 2), int(foot_y - (small.height - 40 * scale))))
