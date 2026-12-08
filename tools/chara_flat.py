"""しんりラボのキャラクター v4（フラットイラスト調・線なし・3/4向き、関節リグつき）。
- hakase（ハカセ）：白衣・丸メガネ・グレーの髪と口ひげ。説明役。
- mina（ミナ）：ボブヘア・ミントのニット・ネイビーのスカート。視聴者の代わりに悩みを言う役。
- takumi（タクミ）：黒髪・ネイビーのジャケット・ベージュのパンツ。会話の相手役。

絵柄のルール（フラットイラスト）
- 輪郭線は描かない。形は色の差と「影の色（1段暗い色）」で見せる。
- 奥の手足は1段暗く、手前の手足は胴体の上に重ねる（重なりには薄い影を落とす）。
- 頭身は約5頭身。顔は 3/4 向き（標準は右向き、flip=True で左向き）。

動き（2Dアニメのリグと同じ考え方）
- 手足は 2 関節の IK（手先・足先の目標位置から肘・膝の角度を解く）なので、どのポーズでも関節が自然に曲がる。
- ポーズは手先の目標位置で定義し、prev_pose → pose を blend（0→1）でなめらかに補間する。
- 呼吸・まばたき・話すときのうなずきと身ぶり・歩き（足が前後に振れて、振り出す足は上がる）。

draw_chara(im, who, cx, cy, scale, mood='normal', t=0, talking=False, tilt=0, pose='down', flip=False,
           prev_pose=None, blend=1.0, jump=0.0)
  (cx, cy) は頭の中心（足元は cy + 690*scale）
  mood: normal / happy / sad / wow / think
  pose: down / walk / point / think / phone / cheer / shrug / hands_face / wave"""
import math
from PIL import Image, ImageDraw

SS = 2
HEAD_H = 690          # 頭の中心から足元まで（単位）
NECK_Y = 96
SHOULDER_Y = 140
HIP_Y = 372
UPPER, FORE = 120, 112
THIGH, SHIN = 160, 150
ROOT = (0, 0)


def shade(c, f=0.86):
    return tuple(int(v * f) for v in c[:3])


def light(c, f=0.2):
    return tuple(int(v + (255 - v) * f) for v in c[:3])


def mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def lerp(a, b, k):
    return a + (b - a) * k


def ease(k):
    k = max(0.0, min(1.0, k)); return k * k * (3 - 2 * k)


def bez(pts, n=14):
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
        pts += s if (not pts or len(s) == 1) else s[1:]
    return pts


def rot(pt, c, deg):
    a = math.radians(deg); x, y = pt[0] - c[0], pt[1] - c[1]
    return (c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a))


def ellpts(cx, cy, rx, ry, a0=0, a1=360, n=40):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


class Pen:
    """単位座標（頭の中心が原点・下が+）を、変形 tf を通して画像のピクセルに描く"""
    def __init__(self, d, s, ox, oy, tf=None):
        self.d, self.s, self.ox, self.oy, self.tf = d, s, ox, oy, (tf or (lambda p: p))

    def P(self, pts):
        out = []
        for p in pts:
            x, y = self.tf(p); out.append((self.ox + x * self.s, self.oy + y * self.s))
        return out

    def poly(self, pts, fill):
        self.d.polygon(self.P(pts), fill=fill)

    def ell(self, cx, cy, rx, ry, fill, n=40):
        self.poly(ellpts(cx, cy, rx, ry, n=n)[:-1], fill)

    def line(self, pts, col, w):
        q = self.P(pts); ww = max(1, int(w * self.s))
        self.d.line(q, fill=col, width=ww, joint='curve')
        r = ww / 2
        for x, y in (q[0], q[-1]):  # 丸い線端
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=col)

    def arc(self, cx, cy, rx, ry, a0, a1, col, w):
        self.line(ellpts(cx, cy, rx, ry, a0, a1, 20), col, w)


def capsule(p, a, b, wa, wb, col):
    """太さが変わる手足のひと区間（端は丸）。線なしなので関節で重ねても継ぎ目が出ない"""
    dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy) or 1
    nx, ny = -dy / L, dx / L
    p.poly([(a[0] + nx * wa / 2, a[1] + ny * wa / 2), (b[0] + nx * wb / 2, b[1] + ny * wb / 2),
            (b[0] - nx * wb / 2, b[1] - ny * wb / 2), (a[0] - nx * wa / 2, a[1] - ny * wa / 2)], col)
    p.ell(a[0], a[1], wa / 2, wa / 2, col, 24); p.ell(b[0], b[1], wb / 2, wb / 2, col, 24)


def ik(s, t, l1, l2, bend):
    """2関節のIK。肩(股) s から手(足)先 t へ。bend=+1/-1 で肘(膝)の曲がる向き"""
    dx, dy = t[0] - s[0], t[1] - s[1]; d = math.hypot(dx, dy)
    d = max(1e-3, min(d, l1 + l2 - 0.5))
    base = math.atan2(dy, dx)
    c = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))
    a = base - bend * math.acos(c)
    e = (s[0] + math.cos(a) * l1, s[1] + math.sin(a) * l1)
    ang = math.atan2(t[1] - e[1], t[0] - e[0])
    w = (e[0] + math.cos(ang) * l2, e[1] + math.sin(ang) * l2)
    return e, w


# ---------------- キャラクター設定 ----------------
SKIN = (247, 213, 189)
SKIN_SH = (232, 186, 160)
CHEEK = (243, 168, 150)
INKF = (58, 46, 46)       # 目・眉など（線ではなく小さな形として使う）
LIP = (196, 96, 92)

C = {
    'hakase': dict(top=(250, 250, 252), sleeve=(244, 245, 250), shirt=(168, 200, 236), tie=(230, 96, 78), pants=(96, 100, 120),
                   shoe=(110, 78, 62), hair=(214, 214, 222), hair_sh=(178, 178, 192), eye=INKF, sh_w=74, hip_w=60,
                   coat=True),
    'mina': dict(top=(126, 205, 186), sleeve=(126, 205, 186), skirt=(58, 72, 120), pants=(70, 64, 78), shoe=(150, 92, 72),
                 hair=(84, 58, 50), hair_sh=(62, 42, 38), eye=INKF, sh_w=64, hip_w=54),
    'takumi': dict(top=(58, 78, 128), sleeve=(58, 78, 128), shirt=(250, 250, 250), pants=(196, 178, 146), shoe=(245, 245, 245),
                   hair=(42, 40, 50), hair_sh=(28, 26, 34), eye=INKF, sh_w=76, hip_w=58),
}

# 手先の目標（体の座標。x は「向いている方向が+」）。bend：肘の曲がる向き（+1＝肘が後ろ/下）
# near＝手前の腕（画面では体の後ろ側＝向きと逆側の肩）、far＝奥の腕
POSE_DEF = {
    'down': {'near': (-50, 384), 'far': (52, 384), 'lean': 0, 'head': 0, 'look': 0},
    'walk': {'near': (-50, 384), 'far': (52, 384), 'lean': 2, 'head': 0, 'look': 0},
    'point': {'near': (-48, 384), 'far': (262, 128), 'lean': 3, 'head': -3, 'look': 0},
    'think': {'near': (30, 92), 'far': (44, 268), 'lean': -2, 'head': 6, 'look': -1},
    'phone': {'near': (58, 230), 'far': (76, 226), 'lean': 2, 'head': 9, 'look': 1},
    'cheer': {'near': (-118, -122), 'far': (126, -128), 'lean': -3, 'head': -6, 'look': 0},
    'shrug': {'near': (-150, 238), 'far': (150, 236), 'lean': 0, 'head': -6, 'look': 0},
    'hands_face': {'near': (-26, 62), 'far': (70, 236), 'lean': 3, 'head': 3, 'look': 0},
    'wave': {'near': (-48, 384), 'far': (148, -56), 'lean': -2, 'head': -4, 'look': 0},
}
BEND = {'down': (-1, -1), 'walk': (-1, -1), 'point': (-1, -1), 'think': (-1, -1), 'phone': (-1, -1), 'cheer': (1, -1),
        'shrug': (1, -1), 'hands_face': (-1, -1), 'wave': (-1, -1)}


def solve_pose(pose, prev_pose, blend, t, talking):
    a = POSE_DEF.get(pose, POSE_DEF['down']); b = POSE_DEF.get(prev_pose, a) if prev_pose else a
    k = ease(blend)
    J = {key: (lerp(b[key][0], a[key][0], k), lerp(b[key][1], a[key][1], k)) for key in ('near', 'far')}
    for key in ('lean', 'head', 'look'):
        J[key] = lerp(b[key], a[key], k)
    J['bend'] = BEND.get(pose if k > 0.5 else (prev_pose or pose), (1, 1))
    J['bob'] = 0.0; J['footN'] = (-22, HEAD_H); J['footF'] = (28, HEAD_H)
    br = math.sin(2 * math.pi * 0.42 * t)
    J['bob'] += 2.5 * br
    J['near'] = (J['near'][0], J['near'][1] - 3 * br); J['far'] = (J['far'][0], J['far'][1] - 3 * br)
    J['head'] += 1.2 * math.sin(2 * math.pi * 0.25 * t + 1)
    if talking:
        J['head'] += 2.6 * math.sin(2 * math.pi * 1.8 * t)
        J['bob'] += 1.5 * abs(math.sin(2 * math.pi * 1.8 * t))
        g = math.sin(2 * math.pi * 1.0 * t)
        if pose in ('point', 'wave'):
            J['far'] = (J['far'][0] + 10 * g, J['far'][1] + 8 * g)
        elif pose == 'down':
            gg = 0.5 + 0.5 * g  # 話しながら手を胸の前に上げる
            J['far'] = (lerp(J['far'][0], 96, gg * k), lerp(J['far'][1], 250, gg * k))
        elif pose == 'shrug':
            J['near'] = (J['near'][0], J['near'][1] - 10 * abs(g)); J['far'] = (J['far'][0], J['far'][1] - 10 * abs(g))
    if pose == 'wave':
        J['far'] = (J['far'][0] + 26 * math.sin(2 * math.pi * 2.2 * t) * k, J['far'][1])
    if pose == 'walk' or prev_pose == 'walk':
        w = k if pose == 'walk' else 1 - k
        ph = 2 * math.pi * 1.6 * t
        sw = math.sin(ph)
        stride = 70 * w
        # 足：前後に振る。前へ振り出している足だけ上がる
        nF = (-22 + stride * sw, HEAD_H - 34 * max(0.0, math.cos(ph)) * w * (1 if sw > -0.2 else 0.4))
        fF = (28 - stride * sw, HEAD_H - 34 * max(0.0, -math.cos(ph)) * w * (1 if sw < 0.2 else 0.4))
        J['footN'], J['footF'] = nF, fF
        J['bob'] += (-9 * abs(math.cos(ph)) + 4) * w
        # 腕：足と逆に振る
        J['near'] = (J['near'][0] - 46 * sw * w, J['near'][1] - 10 * abs(sw) * w)
        J['far'] = (J['far'][0] + 46 * sw * w, J['far'][1] - 10 * abs(sw) * w)
    return J


# ---------------- 部品 ----------------
def head_shape():
    """3/4 向き（右向き）の顔の形：おでこは丸く、右側（顔の前）にほおとあご"""
    return path(bez([(-70, -4), (-74, -88), (40, -100), (70, -36)]),
                bez([(70, -36), (82, 4), (80, 40), (64, 70)]),
                bez([(64, 70), (44, 100), (14, 104), (-14, 92)]),
                bez([(-14, 92), (-50, 76), (-66, 44), (-70, -4)]))


def eye_shape(p, x, y, mood, blink, look, far, col, lash):
    sx = 0.78 if far else 1.0
    if blink:
        p.line([(x - 13 * sx, y + 2), (x + 13 * sx, y + 2)], col, 5); return
    if mood == 'happy':
        p.arc(x, y + 8, 14 * sx, 12, 200, 340, col, 6); return
    rx, ry = (11 if mood == 'wow' else 9.5) * sx, (14 if mood == 'wow' else 12.5)
    ox, oy = look * 3 + 2, (-3 if mood == 'think' else 0)
    p.ell(x + ox, y + oy, rx, ry, col, 24)
    p.ell(x + ox + 3 * sx, y + oy - 5, 3.4, 3.4, (255, 255, 255), 12)
    if lash:
        p.line([(x + ox + 8 * sx, y + oy - 9), (x + ox + 15 * sx, y + oy - 14)], col, 4)


def brow_shape(p, x, y, mood, far, col):
    sx = 0.8 if far else 1.0
    dy = {'wow': -9, 'sad': 0, 'think': -4 if not far else 2}.get(mood, 0)
    tilt = {'sad': 7, 'think': -4 if not far else 3}.get(mood, 0) * (1 if not far else -1)
    p.line([(x - 15 * sx, y + dy + tilt), (x + 15 * sx, y + dy - tilt)], col, 5.5)


def mouth_shape(p, x, y, mood, mo):
    if mood == 'wow':
        p.ell(x, y + 6, 9, 12, LIP, 20); return
    if mo > 0.12 or mood == 'happy':
        o = max(mo, 0.65 if mood == 'happy' else 0)
        h = 6 + 14 * o
        p.poly(path(bez([(x - 16, y), (x, y + 3), (x + 16, y - 2)]), bez([(x + 16, y - 2), (x + 10, y + h), (x - 8, y + h), (x - 16, y)])), LIP)
        p.poly(bez([(x - 8, y + h * 0.75), (x + 1, y + h * 0.35), (x + 9, y + h * 0.7)]), (240, 150, 150))
    elif mood == 'sad':
        p.arc(x, y + 9, 11, 7, 200, 340, LIP, 4.5)
    else:
        p.arc(x, y - 6, 12, 8, 30, 150, LIP, 4.5)


FACELESS = True   # 顔のパーツを描かない（シンプルな人型）。気持ちは姿勢と効果で見せる
# 気持ちごとの姿勢：頭の傾き（+で下を向く）・体の傾き（+で前のめり）・沈み込み
MOOD_BODY = {'normal': (0, 0, 0), 'talk': (0, 0, 0), 'happy': (-7, -2, -4), 'sad': (18, 5, 3), 'wow': (-10, -6, -6), 'think': (6, 0, 0)}


def face_simple(p, who):
    p.ell(-62, 8, 15, 21, SKIN_SH, 24)             # 耳
    p.poly(head_shape(), SKIN)
    p.poly(path(bez([(-70, -4), (-66, 44), (-50, 76), (-14, 92)]), bez([(-14, 92), (-40, 64), (-52, 30), (-58, -4)])), SKIN_SH)


def face(p, who, mood, blink, mo, look):
    c = C[who]
    if FACELESS:
        face_simple(p, who); return
    p.ell(-62, 8, 15, 21, SKIN_SH, 24)             # 耳
    p.ell(-61, 9, 8, 12, shade(SKIN_SH, 0.92), 20)
    p.poly(head_shape(), SKIN)
    p.poly(path(bez([(-70, -4), (-66, 44), (-50, 76), (-14, 92)]), bez([(-14, 92), (-40, 64), (-52, 30), (-58, -4)])), SKIN_SH)  # ほおの影
    for x in (-10, 54):
        p.ell(x - 2, 46, 13, 7, CHEEK, 20)
    lash = who == 'mina'
    eye_shape(p, 2, 16, mood, blink, look, False, c['eye'], lash)
    eye_shape(p, 50, 16, mood, blink, look, True, c['eye'], lash)
    bc = c['hair_sh'] if who != 'hakase' else (150, 150, 164)
    brow_shape(p, 2, -16, mood, False, bc); brow_shape(p, 51, -16, mood, True, bc)
    p.poly(path(bez([(70, 22), (78, 36), (74, 44)]), bez([(74, 44), (68, 46), (64, 42)])), SKIN_SH)  # 鼻
    mouth_shape(p, 34, 66, mood, mo)


def neck(p, col=SKIN):
    p.poly([(-24, 60), (24, 60), (26, 140), (-28, 140)], col)
    p.poly(path(bez([(-24, 86), (0, 104), (24, 92)]), [(25, 118)], bez([(25, 118), (0, 122), (-26, 114)])), SKIN_SH)


def torso_shape(sw, hw, top=SHOULDER_Y - 18, hem=HIP_Y + 30, flare=0):
    # 右が胸側。肩は丸く、腰に向けて細く、裾はやや広がる
    return path(bez([(-sw + 6, top + 6), (-sw - 6, top + 30), (-hw - 4, top + 140), (-hw - flare, hem)]),
                bez([(-hw - flare, hem), (0, hem + 8), (hw + flare + 4, hem)]),
                bez([(hw + flare + 4, hem), (hw + 8, top + 150), (sw + 10, top + 60), (sw - 4, top + 4)]),
                bez([(sw - 4, top + 4), (20, top - 18), (-20, top - 16), (-sw + 6, top + 6)]))


def shoe(p, x, y, col, lift):
    k = 1.2
    def T(q): return rot((x + (q[0] - x) * k, y + (q[1] - y) * k), (x, y), -12 * lift)
    pts = path(bez([(x - 20, y - 22), (x - 26, y - 4), (x - 22, y + 2)]), [(x + 30, y + 2)],
               bez([(x + 30, y + 2), (x + 46, y), (x + 42, y - 14), (x + 18, y - 22)]))
    p.poly([T(q) for q in pts], col)
    p.poly([T(q) for q in [(x - 22, y - 2), (x + 40, y - 2), (x + 38, y + 3), (x - 22, y + 3)]], shade(col, 0.75))


def hand(p, e, w, col, far, pose):
    ang = math.atan2(w[1] - e[1], w[0] - e[0])
    cx, cy = w[0] + math.cos(ang) * 16, w[1] + math.sin(ang) * 16
    sk = shade(col, 0.9) if far else col
    p.ell(cx, cy, 17, 19, sk, 24)
    tx, ty = cx + math.cos(ang - 1.3) * 14, cy + math.sin(ang - 1.3) * 14
    p.ell(tx, ty, 8, 8, sk, 16)
    if pose == 'point' and far:
        fx, fy = cx + math.cos(ang) * 26, cy + math.sin(ang) * 26
        p.line([(cx, cy), (fx, fy)], sk, 10)


# ---------------- 各キャラクター ----------------
def hair_back(p, who):
    c = C[who]
    if who == 'mina':
        p.poly(path(bez([(-84, -20), (-100, -120), (60, -136), (84, -40)]), bez([(84, -40), (94, 10), (88, 60), (78, 84)]),
                    [(40, 86)], bez([(40, 86), (-20, 110), (-70, 104), (-92, 80)]), bez([(-92, 80), (-96, 40), (-88, 0), (-84, -20)])), c['hair_sh'])
    elif who == 'hakase':
        p.poly(path(bez([(-78, -10), (-96, 30), (-90, 70), (-58, 70)]), bez([(-58, 70), (-50, 20), (-60, -10), (-78, -10)])), c['hair'])
    else:
        p.poly(path(bez([(-76, 20), (-92, -40), (-70, -100), (0, -106)]), bez([(0, -106), (-40, -40), (-60, 10), (-56, 50)]), [(-70, 46)]), c['hair_sh'])


def hair_front(p, who, t):
    c = C[who]
    if who == 'mina':
        # ボブ：頭頂からほおの横へ。前髪は目の上で斜めに流れる
        p.poly(path(bez([(-90, 70), (-104, -40), (-60, -118), (12, -114)]), bez([(12, -114), (78, -110), (96, -50), (86, 10)]),
                    bez([(86, 10), (70, -30), (40, -40), (20, -34)]), bez([(20, -34), (-10, -26), (-40, -50), (-50, -60)]),
                    bez([(-50, -60), (-60, -20), (-64, 30), (-58, 78)]), [(-90, 70)]), c['hair'])
        p.poly(path(bez([(-30, -98), (4, -110), (36, -102)]), bez([(36, -102), (4, -100), (-26, -92)])), light(c['hair'], 0.14))  # つや
        p.poly(path(bez([(86, 10), (96, 40), (92, 70), (76, 88)]), bez([(76, 88), (80, 50), (78, 30), (72, 4)])), c['hair'])  # 顔の前の毛束
        p.ell(-62, -50, 8, 8, (255, 210, 80), 16)  # ヘアピン
        p.poly([(-70, -46), (-40, -64), (-38, -58), (-68, -40)], (255, 210, 80))
    elif who == 'takumi':
        # 短髪：頭の形に沿い、前髪はギザギザに右へ流れる。もみあげの後ろに耳を出す
        tips = [(86, -34), (72, -52), (64, -28), (48, -54), (34, -30), (16, -56), (0, -36), (-14, -58), (-28, -40), (-38, -56), (-46, -28)]
        fr = [tips[0]]
        for a, b in zip(tips, tips[1:]):
            fr += bez([a, ((a[0] + b[0]) / 2 + 5, (a[1] + b[1]) / 2 - 4), b], 6)[1:]
        p.poly(path([(-60, 14)], bez([(-60, 14), (-84, -10), (-86, -70), (-40, -110)]), bez([(-40, -110), (10, -130), (80, -110), (90, -56)]),
                    fr, [(-48, 2)], [(-54, 16)]), c['hair'])
        p.poly(path(bez([(-30, -96), (10, -114), (56, -98)]), bez([(56, -98), (14, -104), (-22, -88)])), light(c['hair'], 0.16))
        p.ell(-62, 8, 15, 21, SKIN_SH, 24); p.ell(-61, 9, 8, 12, shade(SKIN_SH, 0.92), 20)  # 耳（髪の上）
    else:  # hakase：頭頂は薄く、横と後ろにふわっとした白髪
        p.poly(path(bez([(-70, -30), (-76, -86), (-20, -104), (16, -100)]), bez([(16, -100), (20, -92), (-30, -78), (-52, -20)])), c['hair'])
        for hx, hy, r in [(-74, -20, 26), (-82, 16, 24), (-64, 46, 22), (-58, -66, 20), (-30, -92, 16)]:
            p.ell(hx, hy, r, r * 0.9, c['hair'], 24)
        p.ell(-70, -6, 14, 12, c['hair_sh'], 20); p.ell(-72, 34, 12, 10, c['hair_sh'], 20)


def accessories(p, who, mood):
    c = C[who]
    if who == 'hakase' and FACELESS:  # メガネだけ残す（ハカセの目印）
        for x, r in ((2, 22), (50, 18)):
            p.arc(x + 2, 16, r, 20, 0, 360, (70, 66, 72), 4)
        p.line([(24, 14), (32, 14)], (70, 66, 72), 4); p.line([(-20, 12), (-58, 4)], (70, 66, 72), 4)
    elif who == 'hakase':
        for x, r in ((2, 22), (50, 18)):
            p.arc(x + 2, 16, r, 20, 0, 360, (70, 66, 72), 4)
        p.line([(24, 14), (32, 14)], (70, 66, 72), 4); p.line([(-20, 12), (-58, 4)], (70, 66, 72), 4)
        p.poly(path(bez([(10, 54), (30, 44), (50, 46), (62, 56)]), bez([(62, 56), (48, 64), (36, 58), (30, 60)]),
                    bez([(30, 60), (20, 64), (8, 62), (10, 54)])), c['hair'])


def body(p, who):
    c = C[who]
    sw, hw = c['sh_w'], c['hip_w']
    if who == 'mina':
        p.poly(path(bez([(-hw - 2, HIP_Y - 10), (-hw - 30, HIP_Y + 80), (-hw - 36, HIP_Y + 120)]),
                    bez([(-hw - 36, HIP_Y + 120), (0, HIP_Y + 134), (hw + 40, HIP_Y + 118)]),
                    bez([(hw + 40, HIP_Y + 118), (hw + 30, HIP_Y + 70), (hw + 4, HIP_Y - 10)])), c['skirt'])
        p.poly([(-hw + 4, HIP_Y + 112), (-hw + 14, HIP_Y + 40), (-hw + 24, HIP_Y + 120)], shade(c['skirt'], 0.8))
        p.poly(torso_shape(sw, hw, hem=HIP_Y + 6), c['top'])
        p.poly(path(bez([(-hw - 2, HIP_Y - 16), (0, HIP_Y - 6), (hw + 6, HIP_Y - 16)]), [(hw + 6, HIP_Y + 6)],
                    bez([(hw + 6, HIP_Y + 6), (0, HIP_Y + 16), (-hw - 2, HIP_Y + 6)])), shade(c['top'], 0.9))  # 裾のリブ
        p.poly(path(bez([(-24, SHOULDER_Y - 30), (0, SHOULDER_Y - 6), (26, SHOULDER_Y - 30)]), [(30, SHOULDER_Y - 26)],
                    bez([(30, SHOULDER_Y - 26), (0, SHOULDER_Y + 8), (-28, SHOULDER_Y - 26)])), shade(c['top'], 0.88))  # えり
        p.poly(path(bez([(-sw + 4, SHOULDER_Y), (-sw - 6, SHOULDER_Y + 60), (-hw - 2, HIP_Y - 20)]), [(-hw + 18, HIP_Y - 20)],
                    bez([(-hw + 18, HIP_Y - 20), (-sw + 20, SHOULDER_Y + 80), (-sw + 30, SHOULDER_Y)])), shade(c['top'], 0.9))
    elif who == 'takumi':
        p.poly(torso_shape(sw, hw, hem=HIP_Y + 36), c['top'])
        p.poly(path([(-6, SHOULDER_Y - 26)], [(34, SHOULDER_Y - 26)], bez([(34, SHOULDER_Y - 26), (36, 260), (30, HIP_Y + 34)]), [(10, HIP_Y + 38)],
                    bez([(10, HIP_Y + 38), (6, 260), (-6, SHOULDER_Y - 26)])), c['shirt'])  # 中のTシャツ
        p.poly(path([(-18, SHOULDER_Y - 28)], bez([(-18, SHOULDER_Y - 28), (-20, 200), (4, 250)]), [(-8, HIP_Y + 38)], [(-30, HIP_Y + 36)],
                    bez([(-30, HIP_Y + 36), (-40, 240), (-34, SHOULDER_Y - 20)])), shade(c['top'], 0.82))  # えり・前身ごろの影
        p.poly(path([(38, SHOULDER_Y - 26)], bez([(38, SHOULDER_Y - 26), (50, 190), (34, 240)]), [(44, HIP_Y + 34)], [(58, HIP_Y + 32)],
                    bez([(58, HIP_Y + 32), (60, 240), (52, SHOULDER_Y - 18)])), shade(c['top'], 0.9))
        p.poly(path(bez([(-sw + 4, SHOULDER_Y), (-sw - 6, SHOULDER_Y + 60), (-hw - 2, HIP_Y + 30)]), [(-hw + 16, HIP_Y + 30)],
                    bez([(-hw + 16, HIP_Y + 30), (-sw + 20, SHOULDER_Y + 80), (-sw + 30, SHOULDER_Y)])), shade(c['top'], 0.88))
    else:  # hakase：シャツとネクタイの上に、ひざ上まである白衣
        p.poly(torso_shape(sw - 6, hw - 6, hem=HIP_Y + 20), c['shirt'])
        p.poly(path([(14, SHOULDER_Y - 26)], [(30, SHOULDER_Y - 26)], [(28, SHOULDER_Y - 10)], [(36, 290)], [(22, 312)], [(10, 290)], [(18, SHOULDER_Y - 10)]), c['tie'])
        coat = path(bez([(-sw + 6, SHOULDER_Y - 12), (-sw - 8, SHOULDER_Y + 40), (-hw - 6, 300), (-hw - 24, HIP_Y + 140)]),
                    [(-4, HIP_Y + 148)], bez([(-4, HIP_Y + 148), (-8, 300), (-6, 220), (8, SHOULDER_Y - 22)]),
                    bez([(8, SHOULDER_Y - 22), (-20, SHOULDER_Y - 28), (-sw + 6, SHOULDER_Y - 12)]))
        p.poly(coat, c['top'])
        coat2 = path([(40, SHOULDER_Y - 24)], bez([(40, SHOULDER_Y - 24), (sw + 6, SHOULDER_Y - 10), (sw + 14, 240)]),
                     bez([(sw + 14, 240), (hw + 14, 320), (hw + 28, HIP_Y + 140)]), [(22, HIP_Y + 146)], bez([(22, HIP_Y + 146), (24, 300), (46, 230)]),
                     [(40, SHOULDER_Y - 24)])
        p.poly(coat2, c['top'])
        p.poly(path([(8, SHOULDER_Y - 22)], [(-14, 200)], [(-4, 216)], [(-8, 300)], [(-4, HIP_Y + 148)], [(-20, HIP_Y + 146)],
                    bez([(-20, HIP_Y + 146), (-30, 300), (-24, 200)]), [(8, SHOULDER_Y - 22)]), (226, 228, 236))  # 白衣の影
        p.poly(path(bez([(-sw + 4, SHOULDER_Y), (-sw - 10, SHOULDER_Y + 80), (-hw - 22, HIP_Y + 138)]), [(-hw, HIP_Y + 142)],
                    bez([(-hw, HIP_Y + 142), (-sw + 14, SHOULDER_Y + 100), (-sw + 30, SHOULDER_Y)])), (230, 232, 240))
        p.poly([(sw - 28, 330), (sw + 4, 330), (sw + 6, 376), (sw - 26, 376)], (230, 232, 240))  # ポケット
        p.poly([(sw - 22, 310), (sw - 16, 310), (sw - 16, 334), (sw - 22, 334)], (230, 96, 78))
        p.poly([(sw - 12, 314), (sw - 6, 314), (sw - 6, 334), (sw - 12, 334)], (80, 130, 220))
        for y in (250, 310, 370):
            p.ell(-14, y, 4, 4, (200, 202, 214), 12)


PARTS_ORDER = ('hakase', 'mina', 'takumi')


def render(who, scale, mood='normal', t=0.0, talking=False, pose='down', prev_pose=None, blend=1.0, squash=0.0):
    """キャラクター（全身）を透過画像で返す。足元は画像の (w/2, h-40*scale)。右向き"""
    s = scale * SS
    W_, H_ = 760, 1000
    w, h = int(W_ * s), int(H_ * s)
    lay = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(lay, 'RGBA')
    ox, oy = w / 2, h - 40 * s - HEAD_H * s
    J = solve_pose(pose, prev_pose, blend, t, talking)
    hd, ln, sl = MOOD_BODY.get(mood, (0, 0, 0))
    J['head'] += hd; J['lean'] += ln; J['bob'] -= sl
    c = C[who]
    blink = (t % 3.3) < 0.11
    mo = (0.5 + 0.5 * math.sin(t * 2 * math.pi * 4.2)) if talking else 0.0
    m = mood if mood != 'talk' else 'normal'
    sq = 1 - 0.07 * squash
    hip_c = (0, HIP_Y)

    def body_tf(q):
        x, y = rot(q, hip_c, J['lean'])
        return (x, HIP_Y + (y - HIP_Y) * sq - J['bob'])
    neck_c = body_tf((0, NECK_Y))

    def head_tf(q):
        x, y = body_tf(q)
        return rot((x, y), neck_c, J['head'])
    pb, ph, pl = Pen(d, s, ox, oy, body_tf), Pen(d, s, ox, oy, head_tf), Pen(d, s, ox, oy)

    sw = c['sh_w']; hipN, hipF = body_tf((-24, HIP_Y - 6)), body_tf((26, HIP_Y - 6))
    pants = c['pants']
    # 脚（奥 → 手前）。膝は前（+x）に曲がる
    for far, hp, ft in ((True, hipF, J['footF']), (False, hipN, J['footN'])):
        col = shade(pants, 0.84) if far else pants
        k, a = ik(hp, (ft[0], ft[1] - 14), THIGH, SHIN, 1)
        capsule(pl, hp, k, 54, 40, col); capsule(pl, k, a, 40, 30, col)
        lift = max(0.0, (HEAD_H - ft[1]) / 34)
        shoe(pl, a[0] - 2, ft[1] - 2, shade(c['shoe'], 0.86) if far else c['shoe'], lift)
    # 奥の腕（胴体の後ろ）
    shF = body_tf((sw - 30, SHOULDER_Y))
    shN = body_tf((-sw + 18, SHOULDER_Y))
    lean = J['lean']
    tgtF = body_tf(J['far']); tgtN = body_tf(J['near'])
    sleeve = c['sleeve']
    eF, wF = ik(shF, tgtF, UPPER, FORE, J['bend'][1])
    colF = shade(sleeve, 0.82)
    capsule(pl, shF, eF, 36, 32, colF); capsule(pl, eF, wF, 32, 28, colF)
    hand(pl, eF, wF, SKIN, True, pose)
    hair_back(ph, who)
    bl = Image.new('RGBA', lay.size, (0, 0, 0, 0)); pbb = Pen(ImageDraw.Draw(bl, 'RGBA'), s, ox, oy, body_tf)
    neck(pbb)
    body(pbb, who)
    eN, wN = ik(shN, tgtN, UPPER, FORE, J['bend'][0])
    # 手前の腕が胴体に落とす影（胴体の上だけ）
    mk = Image.new('L', lay.size, 0); pm = Pen(ImageDraw.Draw(mk), s, ox + 8 * s, oy + 7 * s)
    capsule(pm, shN, eN, 38, 32, 255); capsule(pm, eN, wN, 32, 28, 255)
    from PIL import ImageChops
    mk = ImageChops.multiply(mk, bl.getchannel('A')).point(lambda v: v * 70 // 255)
    bl.paste(Image.new('RGBA', lay.size, shade(c['top'], 0.55) + (255,)), (0, 0), mk)
    lay.alpha_composite(bl)
    # 頭
    face(ph, who, m, blink, mo, J['look'])
    hair_front(ph, who, t)
    accessories(ph, who, m)
    # 手前の腕（胴体の上。重なりに薄い影）
    if pose == 'phone' and blend > 0.6:
        px, py = (wN[0] + wF[0]) / 2 + 6, (wN[1] + wF[1]) / 2 - 22
        pl.poly(path(ellpts(px - 12, py - 30, 6, 6, 180, 270, 6), ellpts(px + 12, py - 30, 6, 6, 270, 360, 6),
                     ellpts(px + 12, py + 30, 6, 6, 0, 90, 6), ellpts(px - 12, py + 30, 6, 6, 90, 180, 6)), (44, 46, 60))
        pl.poly([(px - 13, py - 28), (px + 13, py - 28), (px + 13, py + 26), (px - 13, py + 26)], (150, 200, 240))
    capsule(pl, shN, eN, 38, 32, sleeve); capsule(pl, eN, wN, 32, 28, sleeve)
    pl.ell(wN[0], wN[1], 15, 15, shade(sleeve, 0.9), 20)  # 袖口
    hand(pl, eN, wN, SKIN, False, pose)
    return lay


# ---------------- ピクトグラム型（特徴をすべて削いだシンプルな人型） ----------------
PICT = True   # True：髪・服・顔・靴なし。丸い頭と体だけ。人物は色で見分ける（テロップの名前の色と同じ）
PICT_COL = {'hakase': (242, 178, 44), 'mina': (88, 192, 168), 'takumi': (92, 128, 214),
            'extra': (182, 184, 198), 'hi': (255, 108, 78)}  # extra＝その他大勢、hi＝群衆の中で目立たせる人


def render_pict(who, scale, mood='normal', t=0.0, talking=False, pose='down', prev_pose=None, blend=1.0, squash=0.0):
    s = scale * SS
    W_, H_ = 760, 1000
    w, h = int(W_ * s), int(H_ * s)
    lay = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(lay, 'RGBA')
    ox, oy = w / 2, h - 40 * s - HEAD_H * s
    J = solve_pose(pose, prev_pose, blend, t, talking)
    hd, ln, sl = MOOD_BODY.get(mood, (0, 0, 0))
    J['head'] += hd; J['lean'] += ln; J['bob'] -= sl
    col = PICT_COL.get(who, (120, 120, 140)); far = shade(col, 0.8)
    sq = 1 - 0.07 * squash
    hip_c = (0, HIP_Y)

    def body_tf(q):
        x, y = rot(q, hip_c, J['lean'])
        return (x, HIP_Y + (y - HIP_Y) * sq - J['bob'])
    neck_c = body_tf((0, NECK_Y + 20))

    def head_tf(q):
        x, y = body_tf(q)
        return rot((x, y), neck_c, J['head'])
    pb, ph, pl = Pen(d, s, ox, oy, body_tf), Pen(d, s, ox, oy, head_tf), Pen(d, s, ox, oy)
    sw = 66
    hipN, hipF = body_tf((-22, HIP_Y - 10)), body_tf((24, HIP_Y - 10))
    # 脚：奥 → 手前（先は丸く、つま先を少し前へ）
    for isfar, hp, ft in ((True, hipF, J['footF']), (False, hipN, J['footN'])):
        c_ = far if isfar else col
        k, a = ik(hp, (ft[0], ft[1] - 22), 152, 156, 1)
        capsule(pl, hp, k, 50, 44, c_); capsule(pl, k, a, 44, 40, c_)
        capsule(pl, a, (a[0] + 22, a[1] + 4), 40, 36, c_)
    shF, shN = body_tf((sw - 34, SHOULDER_Y + 6)), body_tf((-sw + 24, SHOULDER_Y + 6))
    tgtF, tgtN = body_tf(J['far']), body_tf(J['near'])
    eF, wF = ik(shF, tgtF, UPPER, FORE + 18, J['bend'][1])
    capsule(pl, shF, eF, 38, 34, far); capsule(pl, eF, wF, 34, 34, far)
    # 胴体：肩が丸く、腰に向けて少し細い
    top = SHOULDER_Y - 26
    pb.poly(path(bez([(-sw + 20, top), (-sw - 4, top + 4), (-sw - 2, top + 40)]), bez([(-sw - 2, top + 40), (-sw + 8, top + 160), (-50, HIP_Y + 10)]),
                 bez([(-50, HIP_Y + 10), (0, HIP_Y + 34), (52, HIP_Y + 10)]), bez([(52, HIP_Y + 10), (sw - 6, top + 160), (sw + 2, top + 40)]),
                 bez([(sw + 2, top + 40), (sw + 4, top + 4), (sw - 20, top)])), col)
    # 頭：首のすき間をあけた丸
    ph.ell(4, 6, 64, 66, col, 48)
    if pose == 'phone' and blend > 0.6:
        eN, wN = ik(shN, tgtN, UPPER, FORE + 18, J['bend'][0])
        px, py = (wN[0] + wF[0]) / 2 + 8, (wN[1] + wF[1]) / 2 - 26
        pl.poly(path(ellpts(px - 12, py - 30, 6, 6, 180, 270, 6), ellpts(px + 12, py - 30, 6, 6, 270, 360, 6),
                     ellpts(px + 12, py + 30, 6, 6, 0, 90, 6), ellpts(px - 12, py + 30, 6, 6, 90, 180, 6)), (44, 46, 60))
        pl.poly([(px - 13, py - 28), (px + 13, py - 28), (px + 13, py + 26), (px - 13, py + 26)], (190, 225, 250))
    # 手前の腕（胴体と同じ色なので、重なる所に細いすき間の色を入れて形を見せる）
    eN, wN = ik(shN, tgtN, UPPER, FORE + 18, J['bend'][0])
    gap = (255, 255, 255, 0)
    mk = Image.new('L', lay.size, 0); pm = Pen(ImageDraw.Draw(mk), s, ox, oy)
    capsule(pm, shN, eN, 38 + 12, 34 + 12, 255); capsule(pm, eN, wN, 34 + 12, 34 + 12, 255)
    sh_ = body_tf((-sw + 24, SHOULDER_Y + 6))
    pm.ell(sh_[0], sh_[1], 40, 40, 0, 24)  # 肩の付け根はつなげる
    from PIL import ImageChops
    a = ImageChops.subtract(lay.getchannel('A'), mk)
    lay.putalpha(a)
    capsule(pl, shN, eN, 38, 34, col); capsule(pl, eN, wN, 34, 34, col)
    return lay


def draw_chara(im, who, cx, cy, scale, mood='normal', t=0.0, talking=False, tilt=0.0, pose='down', flip=False,
               prev_pose=None, blend=1.0, jump=0.0):
    """(cx, cy)＝頭の中心。flip=True で左向き。jump（0〜1）で跳ねる"""
    hop = math.sin(math.pi * min(1, jump)) if 0 < jump < 1 else 0.0
    squash = max(0.0, 1 - abs(jump - 1) * 6) if jump > 0.8 else 0.0
    lay = (render_pict if PICT else render)(who, scale, mood, t, talking, pose, prev_pose, blend, squash)
    small = lay.resize((lay.width // SS, lay.height // SS), Image.LANCZOS)
    if flip:
        small = small.transpose(Image.FLIP_LEFT_RIGHT)
    if tilt:
        small = small.rotate(tilt, resample=Image.BICUBIC, center=(small.width / 2, small.height - 40 * scale))
    foot_y = cy + HEAD_H * scale - hop * 70 * scale
    # 足元の影
    sh = Image.new('RGBA', (int(260 * scale), int(40 * scale)), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((0, 0, sh.width - 1, sh.height - 1), fill=(0, 0, 0, int(46 * (1 - 0.5 * hop))))
    im.alpha_composite(sh, (int(cx - sh.width / 2), int(cy + HEAD_H * scale - sh.height / 2)))
    im.alpha_composite(small, (int(cx - small.width / 2), int(foot_y - (small.height - 40 * scale))))
