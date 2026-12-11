"""「もしも」エスカレーション型リール v2（type: "whatif"）。
日常のちょっとしたこと（ため息など）が「毎回100倍」になっていく。段階ごとに**場面が切り替わり、規模が広がる**
（デスク → オフィス全体 → ビルの外 → 通り → 街 → 上空 → 宇宙から見た地球）。カメラは毎回寄り・ドン（ため息の瞬間）・ゆれ、
場面が広がるときは前の場面が小さくなって消えるズームアウトで切り替える。破片・ガラス・衝撃波・鳥・車などが動き続ける。
数値（dB など）と身近なたとえは本物を使い、出典はキャプションに書く。ナレーション（VOICEVOX）と字幕つき。
最後は元の場面に戻ってオチ＋コメントで答えたくなる問い。

content = {"title": "もしも「ため息」が\\n毎回100倍になったら", "ref": "...", "who": "mina", "action": "はぁ…",
  "title_voice": "もしも、ため息が毎回100倍になったら？",
  "steps": [{"scene": "desk", "label": "1回目", "value": "40dB", "note": "図書館くらい", "say": "ナレーション（字幕にも出る）"}, ...],
  "climax": {"scene": "earth", "label": "9回目", "value": "200dB", "note": "...", "say": "..."},
  "end": {"say": "（主人公のひとこと）", "ask": "何回目まで耐えられる？\\nコメントで教えて"}}
scene: desk / office / building / street / city / aerial / earth"""
import os, sys, math, random, shutil, subprocess, zlib
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(__file__))
from design import font, HANDLE
from quiz_reel import write_wav, back, ease
from story_reel import background, place, W, H, FPS, INK, YEL, CORAL, WHITE, _grad
from chara_flat import draw_chara

SR = 44100
_CACHE = {}


# ---------------- 背景（場面） ----------------
def bg_building():
    if 'building' in _CACHE: return _CACHE['building']
    im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im, 'RGBA'); _grad(d, (120, 190, 250), (205, 232, 255), 0, 1400)
    for cx, cy in ((180, 240), (860, 330)):
        for dx, r in ((-60, 60), (0, 80), (70, 55)): d.ellipse((cx + dx - r, cy - r * 0.7, cx + dx + r, cy + r * 0.7), fill=(255, 255, 255, 235))
    for bx, bw, bh, col in ((-40, 260, 700, (176, 190, 214)), (820, 300, 760, (168, 182, 208))):
        d.rectangle((bx, 1400 - bh, bx + bw, 1400), fill=col)
    d.rectangle((250, 420, 830, 1400), fill=(96, 120, 160))  # 主人公のビル
    d.rectangle((250, 420, 280, 1400), fill=(80, 102, 140))
    for r in range(11):
        for c_ in range(5):
            x = 300 + c_ * 104; y = 470 + r * 82
            d.rectangle((x, y, x + 70, y + 54), fill=(200, 222, 248))
    d.rectangle((0, 1400, W, H), fill=(190, 190, 184)); d.rectangle((0, 1400, W, 1430), fill=(214, 214, 206))
    for tx in (90, 990):
        d.rectangle((tx - 14, 1250, tx + 14, 1400), fill=(120, 90, 60)); d.ellipse((tx - 100, 1090, tx + 100, 1280), fill=(110, 190, 120))
    _CACHE['building'] = im.convert('RGBA'); return _CACHE['building']


BUILDING_WIN = (300 + 2 * 104 + 35, 470 + 5 * 82 + 27)  # 主人公がいる窓


def bg_city():
    if 'city' in _CACHE: return _CACHE['city']
    im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im, 'RGBA'); _grad(d, (110, 175, 245), (220, 236, 255), 0, 1250)
    rnd = random.Random(3)
    for base, col, hmin, hmax in ((1100, (190, 202, 224), 250, 520), (1250, (150, 166, 198), 300, 700)):
        x = -30
        while x < W:
            bw = rnd.randint(70, 150); bh = rnd.randint(hmin, hmax)
            d.rectangle((x, base - bh, x + bw, base), fill=col)
            for wy in range(base - bh + 20, base - 20, 46):
                for wx in range(x + 12, x + bw - 18, 30): d.rectangle((wx, wy, wx + 16, wy + 24), fill=(225, 236, 252))
            x += bw + rnd.randint(4, 16)
    d.rectangle((0, 1250, W, H), fill=(120, 130, 146)); d.rectangle((0, 1250, W, 1275), fill=(150, 158, 172))
    _CACHE['city'] = im.convert('RGBA'); return _CACHE['city']


def bg_aerial():
    if 'aerial' in _CACHE: return _CACHE['aerial']
    im = Image.new('RGB', (W, H), (150, 196, 140)); d = ImageDraw.Draw(im, 'RGBA'); rnd = random.Random(5)
    d.polygon([(0, 1500), (300, 1380), (700, 1460), (1080, 1350), (1080, 1460), (700, 1560), (300, 1480), (0, 1600)], fill=(110, 170, 230))  # 川
    for gx in range(-40, W, 150):
        for gy in range(380, H, 150):
            if 1340 < gy < 1600: continue
            for k in range(rnd.randint(2, 4)):
                bx = gx + rnd.randint(8, 70); by = gy + rnd.randint(8, 70); s = rnd.randint(26, 54)
                d.rectangle((bx, by, bx + s, by + s), fill=rnd.choice([(220, 220, 228), (200, 206, 220), (236, 226, 214)]))
    for gx in range(-40, W, 150): d.rectangle((gx - 10, 0, gx + 4, H), fill=(108, 112, 124))
    for gy in range(380, H, 150): d.rectangle((0, gy - 10, W, gy + 4), fill=(108, 112, 124))
    _CACHE['aerial'] = im.convert('RGBA'); return _CACHE['aerial']


def bg_earth():
    if 'earth' in _CACHE: return _CACHE['earth']
    im = Image.new('RGB', (W, H), (8, 10, 28)); d = ImageDraw.Draw(im, 'RGBA'); rnd = random.Random(9)
    for _ in range(220):
        x, y, r = rnd.randint(0, W), rnd.randint(0, H), rnd.choice((1, 1, 2, 3)); d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, rnd.randint(120, 255)))
    cx, cy, R = 540, 1080, 420
    for k in range(30, 0, -1): d.ellipse((cx - R - k, cy - R - k, cx + R + k, cy + R + k), fill=(80, 150, 255, 3))
    d.ellipse((cx - R, cy - R, cx + R, cy + R), fill=(46, 112, 210))
    for px, py, rx, ry in ((-180, -120, 170, 120), (60, -220, 120, 80), (150, 40, 150, 200), (-120, 170, 120, 90), (-260, 60, 70, 110)):
        d.ellipse((cx + px - rx, cy + py - ry, cx + px + rx, cy + py + ry), fill=(86, 170, 110))
    d.ellipse((cx + R * 0.35 - 14, cy - R * 0.28 - 30, cx + R * 0.35 + 14, cy - R * 0.28 + 30), fill=(110, 190, 120))  # 日本のあたり
    _CACHE['earth'] = im.convert('RGBA'); return _CACHE['earth']


EARTH_PT = (540 + 420 * 0.35, 1080 - 420 * 0.28)


def scene_bg(name):
    return {'desk': lambda: background('office'), 'office': lambda: background('office'), 'building': bg_building,
            'street': lambda: background('street_day'), 'city': bg_city, 'aerial': bg_aerial, 'earth': bg_earth}[name]().copy()


# ---------------- 演出の部品 ----------------
def rings(d, cx, cy, lt, level, sx=1.0, col=None):
    """音（衝撃）の輪"""
    if lt > 1.4: return
    k = lt / 1.4; col = col or (CORAL if level >= 4 else (255, 255, 255))
    for i in range(min(2 + level, 7)):
        rr = (80 + 120 * level) * k * sx + i * 70 * sx
        a = int(230 * (1 - k))
        d.ellipse((cx - rr, cy - rr * 0.82, cx + rr, cy + rr * 0.82), outline=col + (a,), width=int((6 + 2 * level) * max(0.5, sx)))


def debris(d, lt, n, seed, origin=None, kind='paper'):
    rnd = random.Random(seed)
    for k in range(n):
        x0 = origin[0] if origin else rnd.uniform(0, W); y0 = origin[1] if origin else rnd.uniform(500, 1300)
        vx = rnd.uniform(-900, 900); vy = rnd.uniform(-1100, -200)
        x = x0 + vx * lt; y = y0 + vy * lt + 1300 * lt * lt
        if y > H + 50: continue
        a = rnd.uniform(0, 6.28) + lt * rnd.uniform(-8, 8); s = rnd.uniform(14, 34)
        if kind == 'paper':
            pts = [(x + math.cos(a + q) * s, y + math.sin(a + q) * s * 0.75) for q in (0.6, 2.5, 3.7, 5.6)]; d.polygon(pts, fill=(255, 255, 255, 235))
        else:  # ガラス片
            pts = [(x + math.cos(a + q) * s, y + math.sin(a + q) * s) for q in (0, 2.2, 4.1)]; d.polygon(pts, fill=(210, 236, 255, 220), outline=(255, 255, 255, 230))


def birds(d, t, lt, n=7):
    for k in range(n):
        x = 200 + k * 110 + lt * 500 * (1 + k % 3 * 0.3); y = 500 - lt * 400 - (k % 3) * 60
        f = math.sin(t * 20 + k) * 14
        d.line((x - 22, y + f, x, y, x + 22, y + f), fill=(40, 40, 50), width=5)


def car(d, x, y, col, alarm=False, t=0):
    d.rounded_rectangle((x - 90, y - 50, x + 90, y), radius=20, fill=col)
    d.rounded_rectangle((x - 55, y - 88, x + 50, y - 44), radius=18, fill=col)
    d.rectangle((x - 45, y - 80, x + 40, y - 52), fill=(200, 230, 250))
    for wx in (-55, 55): d.ellipse((x + wx - 22, y - 22, x + wx + 22, y + 22), fill=(40, 40, 48))
    if alarm and int(t * 6) % 2 == 0:
        for wx in (-80, 80): d.ellipse((x + wx - 16, y - 46, x + wx + 16, y - 14), fill=(255, 200, 60))


# ---------------- 場面ごとの描画 ----------------
def draw_scene(c, st, level, lt, t):
    sc = st['scene']; im = scene_bg(sc); d = ImageDraw.Draw(im, 'RGBA'); who = c.get('who', 'mina')
    hit = max(0.0, 1 - lt / 1.0)
    if sc in ('desk', 'office'):
        big = sc == 'desk'
        if level >= 5:
            for k, (cx, cy) in enumerate(((300, 450), (760, 420))):
                rnd = random.Random(k)
                for _ in range(8):
                    a = rnd.uniform(0, 6.28); L = rnd.uniform(60, 160); d.line((cx, cy, cx + math.cos(a) * L, cy + math.sin(a) * L), fill=(255, 255, 255, 230), width=5)
        exs = [(860, 820, 0.62)] if big else [(140, 800, 0.46), (940, 800, 0.46), (300, 850, 0.52), (780, 850, 0.52)]
        for j, (ex, ey, s_) in enumerate(exs):
            side = -1 if ex < 540 else 1; y_, ss = place(ey, s_)
            pose, mood, tilt = 'down', 'normal', 0
            if level >= 1 and lt > 0.2: pose, mood = ('think' if level == 1 else 'hands_face'), 'wow'
            if level >= 3: tilt = -side * 12 * min(1, lt / 0.3)
            draw_chara(im, 'extra', ex, y_, ss, mood, t + j, False, tilt=tilt, pose=pose, flip=ex > 540)
        if level >= 2: debris(d, lt, 8 + 6 * level, level, kind='paper')
        mx, my, ms = (420, 900, 0.95) if big else (540, 900, 0.8)
        y_, ss = place(my, ms)
        sigh = lt < 0.6
        draw_chara(im, who, mx, y_, ss, 'sad', t, False, pose='down', tilt=4 if sigh else 0)
        rings(d, mx + 30, y_ + 20, lt, level, 1.0 if big else 0.9)
        if sigh: d.text((mx + 170, y_ - 140), c.get('action', 'はぁ…'), font=font(54 + 10 * level), fill=WHITE, anchor='mm', stroke_width=7, stroke_fill=INK)
        if big:  # 手前の机
            d.rounded_rectangle((60, 1230, 760, 1300), radius=16, fill=(196, 160, 120)); d.rectangle((520, 1080, 740, 1220), fill=(60, 64, 80))
        origin = (mx, y_)
    elif sc == 'building':
        wx, wy = BUILDING_WIN
        d.rectangle((wx - 35, wy - 27, wx + 35, wy + 27), fill=(255, 226, 120))
        rings(d, wx, wy, lt, level, 0.8)
        if level >= 3:
            rnd = random.Random(1)
            for r in range(11):
                for c_ in range(5):
                    if rnd.random() < 0.15 * (level - 2) and lt > 0.2:
                        x = 300 + c_ * 104; y = 470 + r * 82; d.rectangle((x, y, x + 70, y + 54), fill=(60, 70, 96))
            debris(d, lt, 10 + 4 * level, level, origin=(wx, wy), kind='glass')
        birds(d, t, lt)
        for j, ex in enumerate((180, 420, 700, 930)):
            y_, ss = place(1340, 0.3)
            draw_chara(im, 'extra', ex + (0 if lt > 0.3 else 30 * math.sin(t * 3 + j)), y_, ss, 'wow' if lt > 0.25 else 'normal', t + j, False,
                       pose='hands_face' if lt > 0.25 else 'walk', flip=ex > 540)
        origin = (wx, wy)
    elif sc == 'street':
        ox, oy = 540, 760
        rings(d, ox, oy, lt, level, 1.2)
        for j, (cx, col) in enumerate(((220, (230, 90, 80)), (640, (80, 130, 220)), (1000, (250, 250, 250)))):
            jx = math.sin(t * 40 + j) * 6 * hit * level
            car(d, cx + jx - (lt * 200 if level >= 6 else 0), 1500, col, alarm=lt > 0.3, t=t)
        for j, ex in enumerate((120, 360, 760, 980)):
            side = -1 if ex < 540 else 1; y_, ss = place(1300, 0.42)
            fly = min(1.0, lt / 0.7) if level >= 5 else 0
            draw_chara(im, 'extra', ex + side * fly * 500, y_ - fly * 260, ss, 'wow', t + j, False, tilt=-side * (fly * 160 + 15 * min(1, lt / 0.3)),
                       pose='hands_face' if not fly else 'cheer', flip=ex > 540)
        debris(d, lt, 20 + 4 * level, level + 7, origin=(540, 700), kind='glass')
        origin = (ox, oy)
    elif sc == 'city':
        ox = -100 + lt * 1400; d.ellipse((ox - 260, 300, ox + 260, 1300), outline=(255, 255, 255, int(200 * max(0, 1 - lt / 1.6))), width=30)
        rnd = random.Random(7)
        for _ in range(60):  # 波が通った後の窓が光る
            x = rnd.uniform(0, W); y = rnd.uniform(500, 1240)
            if x < ox: d.rectangle((x, y, x + 16, y + 24), fill=(255, 240, 160, 230))
        debris(d, lt, 30, 21, origin=(min(ox, W - 50), 800), kind='glass')
        birds(d, t, lt, 9)
        origin = (60, 800)
    elif sc == 'aerial':
        cx, cy = 540, 1000
        for i in range(4):
            rr = (lt * 900 + i * 140)
            a = int(220 * max(0, 1 - rr / 1300))
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(255, 255, 255, a), width=24)
        d.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=CORAL)
        d.rounded_rectangle((cx + 40, cy - 40, cx + 230, cy + 30), radius=30, fill=(255, 255, 255, 230)); d.text((cx + 135, cy - 5), 'ミナの職場', font=font(34), fill=INK, anchor='mm')
        origin = (cx, cy)
    else:  # earth
        cx, cy = EARTH_PT
        for i in range(3):
            rr = lt * 520 + i * 90
            d.ellipse((cx - rr, cy - rr * 0.8, cx + rr, cy + rr * 0.8), outline=(255, 230, 180, int(220 * max(0, 1 - rr / 900))), width=18)
        d.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=CORAL)
        origin = (cx, cy)
    return im, origin


# ---------------- カメラ・文字 ----------------
def camera(im, z, cx, cy, shake, t):
    if shake > 0.5:
        r = random.Random(int(t * 60)); cx += r.uniform(-shake, shake); cy += r.uniform(-shake, shake)
    if abs(z - 1) < 0.003 and shake <= 0.5: return im
    z = max(z, 1.0 + shake / 400)  # ゆらすときは少し寄って、端に黒が出ないようにする
    w, h = W / z, H / z; cx = min(max(cx, w / 2), W - w / 2); cy = min(max(cy, h / 2), H - h / 2)
    return im.crop((int(cx - w / 2), int(cy - h / 2), int(cx + w / 2), int(cy + h / 2))).resize((W, H), Image.BILINEAR)


SHAKE = [0, 2, 6, 12, 22, 34, 48, 64, 90]


def ui(d, c, st, idx, n, lt, sub):
    d.rounded_rectangle((40, 110, W - 40, 330), radius=36, fill=(20, 20, 30, 225))
    tl = c['title'].split('\n')
    for i, ln in enumerate(tl):
        d.text((W / 2, 175 + i * 82), ln, font=font(66), fill=YEL if i == len(tl) - 1 else WHITE, anchor='mm')
    if st is not None:
        k = back(min(1, lt / 0.25))
        d.rounded_rectangle((W / 2 - 120, 370, W / 2 + 120, 440), radius=35, fill=CORAL)
        d.text((W / 2, 405), st['label'], font=font(44), fill=WHITE, anchor='mm')
        hot = idx >= 4
        d.text((W / 2, 545), st['value'], font=font(int(170 * (0.55 + 0.45 * k))), fill=CORAL if hot else YEL, anchor='mm', stroke_width=11, stroke_fill=INK)
        if lt > 0.2:
            for i, ln in enumerate(st['note'].split('\n')):
                d.text((W / 2, 670 + i * 66), ln, font=font(52), fill=WHITE, anchor='mm', stroke_width=7, stroke_fill=INK)
        for i in range(n):
            x = W / 2 - n * 34 / 2 + i * 34 + 17
            d.ellipse((x - 11, 1850, x + 11, 1872), fill=(CORAL if i <= idx else (255, 255, 255)) + ((255,) if i <= idx else (150,)))
    if sub:  # ナレーションの字幕
        lines = sub.split('\n'); fs = 50
        hh = len(lines) * fs * 1.3 + 50; y0 = 1690 - hh / 2
        d.rounded_rectangle((60, y0, W - 60, y0 + hh), radius=30, fill=(20, 20, 30, 210))
        for i, ln in enumerate(lines):
            d.text((W / 2, y0 + 25 + fs * 0.65 + i * fs * 1.3), ln, font=font(fs), fill=WHITE, anchor='mm')


def wrap(s, n=18):
    """字幕の改行：短ければ1行、長ければ真ん中に近い「、」で2行に分ける（1文字だけの行を作らない）"""
    s = s.replace('\n', '')
    if len(s) <= n: return s
    mid = len(s) / 2
    def score(k):  # 句読点のあと＞助詞のあと＞それ以外。数字の途中では切らない
        if s[k - 1].isdigit() and s[k].isdigit(): return 99
        pen = 0 if s[k - 1] in '、。！？…' else (2 if s[k - 1] in 'がをにはでとも' else 5)
        return abs(k - mid) + pen
    k = min(range(3, len(s) - 2), key=score)
    return s[:k] + '\n' + s[k:]


# ---------------- 音 ----------------
def sigh_sound(level, rnd):
    n = int(SR * 0.8); t = np.arange(n) / SR
    x = rnd.standard_normal(n)
    s = np.convolve(x, np.ones(6) / 6, mode='same') - np.convolve(x, np.ones(40) / 40, mode='same')
    env = np.minimum(1, t / 0.08) * np.exp(-t * 3.0); s = s * env; s = s / np.abs(s).max()
    g = [0.08, 0.13, 0.2, 0.3, 0.42, 0.55, 0.68, 0.8, 0.9][min(level, 8)]
    drive = 1 + level * 1.6
    out = np.tanh(s * drive) / np.tanh(drive) * g
    if level >= 3:
        out += np.sin(2 * np.pi * 50 * t * (1 - 0.3 * t)) * np.exp(-t * 3.5) * (0.16 * (level - 2))
    if level >= 4:
        gl = rnd.standard_normal(n) * np.exp(-t * 5) * 0.06 * (level - 3)
        out += gl - np.convolve(gl, np.ones(3) / 3, mode='same')
    return out


def whoosh(rnd, dur=0.35):
    n = int(SR * dur); t = np.arange(n) / SR; x = rnd.standard_normal(n)
    x = np.convolve(x, np.ones(20) / 20, mode='same'); env = np.sin(np.pi * t / dur) ** 2
    return x / np.abs(x).max() * env * 0.25


# ---------------- 本体 ----------------
def whatif_reel(c, out, tmp):
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    import tts
    nar = c.get('narrator', 'hakase')
    def vo(text, who=None):
        x = tts.synth(text, who or nar); return x / max(1e-6, np.abs(x).max()) * 0.85
    steps = c['steps'] + [c['climax']]
    tv = vo(c['title_voice']) if c.get('title_voice') else None
    clips = {i: vo(st['say']) for i, st in enumerate(steps) if st.get('say')}
    endc = c.get('end', {}) if isinstance(c.get('end'), dict) else {'ask': c.get('end')}
    ev = vo(endc['say'], c.get('who', 'mina')) if endc.get('say') else None
    c['_credits'] = list(tts.CREDITS)
    INTRO = (len(tv) / SR + 0.3) if tv is not None else 1.2
    times, t0 = [], INTRO
    for i, st in enumerate(steps):
        d_ = max(2.2, 0.7 + len(clips.get(i, [])) / SR + 0.35)
        if i == len(steps) - 1: d_ = max(d_, 3.2)
        times.append((t0, d_)); t0 += d_
    T_END = t0; EV = len(ev) / SR if ev is not None else 0.0
    END = 0.4 + EV + 2.0; DUR = T_END + END
    TR = 0.35
    n = len(steps); nfr = int(DUR * FPS)
    for fi in range(nfr):
        t = fi / FPS
        if t < INTRO:  # 導入：デスクの主人公に寄っていく（まだため息はつかない）
            im, org = draw_scene(c, {**steps[0], 'scene': 'desk'}, 0, 5.0, t)
            im = camera(im, 1.2 - 0.12 * (t / INTRO), 460, 1000, 0, t)
            d = ImageDraw.Draw(im, 'RGBA'); ui(d, c, None, -1, n, 0, wrap(c['title_voice']) if tv is not None else None)
        elif t < T_END:
            idx = max(i for i, (s0, _) in enumerate(times) if s0 <= t); s0, d_ = times[idx]; lt = t - s0
            st = steps[idx]
            im, org = draw_scene(c, st, idx, lt, t)
            hit = max(0.0, 1 - lt / 0.9)
            z = 1.0 + 0.05 * (lt / d_) + 0.06 * hit * hit  # ゆっくり寄る＋ため息の瞬間にドン
            im = camera(im, z, org[0], org[1], SHAKE[min(idx, 8)] * hit, t)
            if idx > 0 and lt < TR and steps[idx - 1]['scene'] != st['scene']:  # 前の場面が小さくなって消える＝規模が広がる
                p0, pd = times[idx - 1]
                prev, _ = draw_scene(c, steps[idx - 1], idx - 1, pd - 0.01, t)
                k = ease(lt / TR); s = 1 - 0.85 * k
                small = prev.resize((max(1, int(W * s)), max(1, int(H * s))), Image.BILINEAR)
                small.putalpha(Image.new('L', small.size, int(255 * (1 - k))))
                im.alpha_composite(small, (int(W / 2 - small.width / 2), int(H / 2 - small.height / 2)))
            d = ImageDraw.Draw(im, 'RGBA')
            if idx == n - 1:
                fl = max(0.0, 1 - lt / 0.9)
                if fl > 0: d.rectangle((0, 0, W, H), fill=(255, 255, 255, int(255 * fl)))
            ui(d, c, st, idx, n, lt, wrap(st['say']) if st.get('say') and lt > 0.6 else None)
        else:  # オチ：元のデスクに戻る
            lt = t - T_END
            im, org = draw_scene(c, {**steps[0], 'scene': 'desk'}, 0, 5.0, t)
            im = camera(im, 1.12, 460, 1000, 0, t)
            d = ImageDraw.Draw(im, 'RGBA')
            if lt < 0.4: d.rectangle((0, 0, W, H), fill=(255, 255, 255, int(255 * (1 - lt / 0.4))))
            ui(d, c, None, -1, n, 0, wrap(endc['say']) if ev is not None and lt < 0.4 + EV + 0.2 else None)
            if lt > 0.4 + EV:
                k = back(min(1, (lt - 0.4 - EV) / 0.3))
                d.rounded_rectangle((60, 1450, W - 60, 1900), radius=40, fill=(20, 20, 30, 230))
                for j, ln in enumerate((endc.get('ask') or '何回目まで耐えられる？\nコメントで教えて').split('\n')):
                    d.text((W / 2, 1530 + j * 100), ln, font=font(int(70 * (0.7 + 0.3 * k))), fill=YEL if j == 0 else WHITE, anchor='mm')
                d.rounded_rectangle((W / 2 - 250, 1720, W / 2 + 250, 1800), radius=40, fill=YEL)
                d.text((W / 2, 1760), HANDLE, font=font(46), fill=INK, anchor='mm')
                foot = '出典：' + c.get('ref', '') + ('　音声：' + '／'.join('VOICEVOX:' + x for x in c['_credits']) if c['_credits'] else '')
                d.text((W / 2, 1852), foot, font=font(24, False), fill=(220, 220, 230), anchor='mm')
        im.convert('RGB').save(f'{tmp}/{fi:04d}.png')
    # 音
    rnd = np.random.default_rng(zlib.crc32(out.encode()))
    m = int(SR * (DUR + 0.5)); sfx = np.zeros(m); voice = np.zeros(m)
    def add(buf, sig, at):
        a = int(at * SR); b = min(m, a + len(sig))
        if a < m: buf[a:b] += sig[:b - a]
    if tv is not None: add(voice, tv, 0.1)
    for i, (s0, _) in enumerate(times):
        add(sfx, sigh_sound(min(i, 8), rnd), s0)
        if i > 0 and steps[i - 1]['scene'] != steps[i]['scene']: add(sfx, whoosh(rnd), max(0, s0 - 0.05))
        if i in clips: add(voice, clips[i], s0 + 0.7)
    if ev is not None: add(voice, ev, T_END + 0.4)
    tt = np.arange(m) / SR
    lvl_t = np.interp(tt, [INTRO] + [s for s, _ in times] + [T_END], [0] + list(range(n)) + [n])
    drone = (np.sin(2 * np.pi * (60 + 10 * lvl_t) * tt) + 0.5 * np.sin(2 * np.pi * (90 + 15 * lvl_t) * tt)) * (0.015 + 0.01 * lvl_t) * (tt < T_END)
    ra = times[-1][0] - 2.0; kk = np.clip((tt - ra) / 2.0, 0, 1)
    riser = np.where((tt > ra) & (tt < times[-1][0]), np.sin(2 * np.pi * (200 + 800 * kk) * tt) * 0.06 * kk, 0)
    duck = np.ones(m)
    segs = ([(0.1, tv)] if tv is not None else []) + [(times[i][0] + 0.7, clips[i]) for i in clips] + ([(T_END + 0.4, ev)] if ev is not None else [])
    for st_, clip in segs:
        a = int(st_ * SR); duck[max(0, a - 2000):min(m, a + len(clip) + 4000)] = 0.32
    duck = np.convolve(duck, np.ones(2205) / 2205, mode='same')
    mix = (sfx + drone + riser) * duck + voice
    mix = np.tanh(mix * 1.2) / np.tanh(1.2)
    wav = f'{tmp}/mix.wav'; write_wav(wav, mix / max(1.0, np.abs(mix).max() / 0.95))
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', f'{tmp}/%04d.png', '-i', wav, '-shortest',
                    '-c:v', 'libx264', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-crf', '20', '-movflags', '+faststart',
                    '-af', 'loudnorm=I=-14:TP=-1.0:LRA=16', '-ar', '44100', '-c:a', 'aac', '-b:a', '160k', out], check=True)
    Image.open(f'{tmp}/{int((times[min(4, n - 1)][0] + 0.3) * FPS):04d}.png').convert('RGB').save(out.replace('.mp4', '_cover.jpg'), quality=92)
    picks = [INTRO * 0.6] + [s0 + 0.5 for s0, _ in times] + [DUR - 0.5]
    sheet = Image.new('RGB', (len(picks) * 216, 384))
    for j, p in enumerate(picks):
        sheet.paste(Image.open(f'{tmp}/{min(int(p * FPS), nfr - 1):04d}.png').resize((216, 384)), (j * 216, 0))
    sheet.save(out.replace('.mp4', '_preview.jpg'), quality=85)
    shutil.rmtree(tmp, ignore_errors=True)
    return DUR
