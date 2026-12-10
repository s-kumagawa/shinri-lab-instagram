"""「明日使える心理学」ストーリー型リール（コンセプト story）：話をシーンで演じるアニメーション。
各ショット＝背景＋キャラクター（全身・ポーズ・歩き・登場）＋小道具（心の声・吹き出し・スマホ・好感度メーター）
＋漫画的な効果（汗・ガーン線・集中線・キラキラ・！？）＋カメラ（ズーム・パン）＋テロップ。ショットの切り替えは横スライド。

content = {"no": 1, "series": "明日使える心理学", "ref": "...", "end": "フォローで毎日1つ\\n明日使える心理学",
 "shots": [
  {"dur": 2.6, "bg": "street_night", "cam": {"from": [1.0, 540, 960], "to": [1.15, 540, 900]},
   "actors": [{"who": "mina", "x": 540, "y": 820, "scale": 0.7, "mood": "sad", "pose": "walk", "move": [380, 700]}],
   "props": [{"type": "thought", "on": 0, "text": "さっきの会話\\n変じゃなかった…？"}],
   "fx": [{"type": "gloom", "on": 0}],
   "telop": {"who": "mina", "text": "初対面のあと\\n毎回反省会しちゃう…", "hl": "反省会"}}]}
  actors[].enter: "left"/"right"（0.4秒で画面外から登場）、talk: true で口パク、flip: true で左右反転
  props: thought（心の声）, say（吹き出し）, phone（スマホのチャット画面）, meter（好感度メーター）, card（明日使えるセリフ）,
         compare（予想と実際の棒グラフ）, crowd（大勢の人。hi 人だけ色がつく）
  ショットに "savecard": {"title","point","items":[...],"ref"} を書くと「保存カード」（見返す用の要点1画面）になる。最後から2番目に置く
  fx: gloom, sweat, sparkle, exclaim, question, hearts, speed（集中線）
  bg: street_night / street_day / room_night / cafe / lab"""
import os, sys, math, random, shutil, subprocess, zlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(__file__))
from design import font, HANDLE
from music import make_pop_bgm
from quiz_reel import sfx_track, write_wav, read_wav, back, ease, pop_layer
from chara_flat import draw_chara

W, H, FPS = 1080, 1920, 30
WHITE = (255, 255, 255); INK = (24, 24, 32); YEL = (255, 214, 64); CORAL = (255, 92, 64)
MINT = (110, 214, 190); GRAY = (160, 160, 180)
NAME = {'mina': ('ミナ', MINT), 'hakase': ('ハカセ', YEL), 'takumi': ('タクミ', (140, 170, 255))}
SFX_GAIN = 0.45
END_DUR = 1.6
SLIDE = 0.22  # ショット切り替えのスライド時間
CHARA_K = 1.3  # フラット絵柄は頭が小さいので、足元の位置はそのままで全体を大きく描く


def place(y, scale):
    """仕様の (頭の位置, 大きさ) → 実際の (頭の位置, 大きさ)。足元の高さは変えない"""
    return y + 690 * scale * (1 - CHARA_K), scale * CHARA_K

# ---------------- 背景 ----------------
_BG = {}


def _grad(d, top, bottom, y0=0, y1=H):
    for y in range(y0, y1):
        k = (y - y0) / max(1, y1 - y0)
        d.line((0, y, W, y), fill=tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)))


def background(name):
    if name in _BG: return _BG[name]
    im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im, 'RGBA'); rnd = random.Random(name)
    if name in ('street_night', 'street_day'):
        night = name == 'street_night'
        _grad(d, (20, 24, 56) if night else (120, 190, 255), (60, 50, 100) if night else (210, 235, 255), 0, 1300)
        if night:
            for _ in range(60):
                x, y = rnd.randint(0, W), rnd.randint(0, 700); d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(255, 255, 230, 180))
            d.ellipse((780, 160, 900, 280), fill=(255, 245, 200))
        else:
            for cx, cy in ((200, 260), (760, 180)):
                for dx, r in ((-60, 60), (0, 80), (70, 55)):
                    d.ellipse((cx + dx - r, cy - r * 0.7, cx + dx + r, cy + r * 0.7), fill=(255, 255, 255, 230))
        for i, (bx, bw, bh) in enumerate([(-40, 260, 640), (200, 220, 820), (400, 260, 560), (640, 200, 760), (820, 300, 620)]):
            col = (40, 42, 78) if night else (170, 185, 215)
            d.rectangle((bx, 1300 - bh, bx + bw, 1300), fill=col)
            for wy in range(1300 - bh + 40, 1280, 70):
                for wx in range(bx + 30, bx + bw - 30, 60):
                    lit = rnd.random() < (0.45 if night else 0.0)
                    d.rectangle((wx, wy, wx + 30, wy + 40), fill=(255, 220, 120) if lit else ((60, 64, 110) if night else (200, 215, 240)))
        d.rectangle((0, 1300, W, H), fill=(52, 52, 70) if night else (200, 200, 190))
        d.rectangle((0, 1300, W, 1340), fill=(80, 80, 100) if night else (225, 225, 215))
        if night:  # 街灯
            d.rectangle((900, 700, 916, 1300), fill=(80, 80, 96)); d.ellipse((860, 660, 960, 720), fill=(255, 230, 150))
            d.polygon([(870, 720), (950, 720), (1040, 1300), (780, 1300)], fill=(255, 230, 150, 40))
        else:  # 木
            for tx in (80, 980):
                d.rectangle((tx - 14, 1080, tx + 14, 1300), fill=(120, 90, 60)); d.ellipse((tx - 110, 900, tx + 110, 1110), fill=(110, 190, 120))
    elif name == 'room_night':
        _grad(d, (60, 56, 96), (86, 76, 120), 0, 1320)
        d.rectangle((620, 300, 960, 700), fill=(28, 34, 70), outline=(200, 190, 230), width=14)
        d.line((790, 300, 790, 700), fill=(200, 190, 230), width=10); d.ellipse((830, 360, 910, 440), fill=(255, 245, 200))
        d.rectangle((0, 1320, W, H), fill=(110, 90, 80))
        d.rounded_rectangle((60, 1180, 620, 1400), radius=30, fill=(150, 170, 230)); d.rounded_rectangle((60, 1330, 620, 1400), radius=30, fill=(126, 146, 206))  # ベッド
        d.rounded_rectangle((80, 1120, 260, 1200), radius=30, fill=WHITE); d.rounded_rectangle((80, 1170, 260, 1200), radius=30, fill=(226, 228, 238))
        d.ellipse((780, 1000, 920, 1060), fill=(255, 220, 140, 90)); d.rectangle((840, 1050, 860, 1300), fill=(90, 80, 90))
    elif name == 'cafe':
        _grad(d, (255, 226, 190), (240, 200, 160), 0, 1300)
        d.rectangle((80, 300, 1000, 820), fill=(200, 230, 245), outline=(150, 110, 80), width=20)
        d.line((540, 300, 540, 820), fill=(150, 110, 80), width=14)
        for lx in (270, 810):
            d.line((lx, 0, lx, 200), fill=(80, 60, 50), width=6); d.chord((lx - 80, 170, lx + 80, 330), 180, 360, fill=(255, 190, 90))
            d.ellipse((lx - 140, 230, lx + 140, 400), fill=(255, 230, 150, 50))
        d.rectangle((0, 1300, W, H), fill=(150, 105, 75))
        for px, ph in ((60, 160), (1000, 200)):
            d.rectangle((px - 40, 1300 - ph + 80, px + 40, 1300), fill=(190, 110, 80)); d.ellipse((px - 90, 1300 - ph - 40, px + 90, 1300 - ph + 120), fill=(100, 170, 110))
    elif name == 'lab':
        _grad(d, (200, 220, 240), (170, 195, 225), 0, 1320)
        d.rounded_rectangle((120, 300, 960, 760), radius=20, fill=WHITE, outline=(120, 130, 150), width=16)
        for i in range(5):
            y = 380 + i * 70; d.line((180, y, 180 + rnd.randint(250, 650), y), fill=(120, 140, 200), width=8)
        d.ellipse((700, 560, 880, 700), outline=CORAL, width=8)
        d.rectangle((0, 1320, W, H), fill=(150, 160, 180))
        d.rectangle((40, 900, 300, 920), fill=(140, 120, 100))
        for fx_, col in ((80, (120, 200, 255)), (160, (255, 140, 160)), (240, (150, 230, 150))):
            d.polygon([(fx_ - 18, 840), (fx_ + 18, 840), (fx_ + 34, 900), (fx_ - 34, 900)], fill=col)
    elif name == 'classroom':
        _grad(d, (236, 228, 212), (226, 216, 198), 0, 1300)
        d.rectangle((110, 250, 970, 700), fill=(52, 92, 74)); d.rectangle((110, 690, 970, 712), fill=(150, 112, 80))
        for i in range(3):
            y = 340 + i * 90; d.line((180, y, 180 + rnd.randint(300, 600), y), fill=(220, 236, 226), width=8)
        d.rectangle((0, 1300, W, H), fill=(196, 160, 120)); d.rectangle((0, 1300, W, 1320), fill=(176, 140, 100))
        d.rectangle((40, 760, 170, 1240), fill=(220, 206, 186)); d.rectangle((910, 760, 1040, 1240), fill=(220, 206, 186))
    elif name == 'stage':
        _grad(d, (34, 30, 60), (60, 44, 80), 0, 1300)
        for x0, x1 in ((0, 170), (910, W)):
            d.rectangle((x0, 0, x1, 1300), fill=(170, 50, 70))
            for k in range(x0 + 20, x1, 40): d.line((k, 0, k, 1300), fill=(146, 40, 60), width=8)
        d.rectangle((0, 0, W, 90), fill=(150, 40, 60))
        d.polygon([(470, 0), (610, 0), (900, 1320), (180, 1320)], fill=(255, 240, 200, 46))
        d.rectangle((0, 1300, W, H), fill=(120, 80, 60)); d.rectangle((0, 1300, W, 1330), fill=(150, 104, 76))
        d.ellipse((240, 1280, 840, 1360), fill=(255, 240, 200, 60))
    elif name == 'office':
        _grad(d, (226, 234, 242), (210, 220, 232), 0, 1300)
        for wx in (120, 600):
            d.rectangle((wx, 240, wx + 360, 720), fill=(176, 214, 244)); d.rectangle((wx + 172, 240, wx + 188, 720), fill=(240, 244, 248))
            d.rectangle((wx, 470, wx + 360, 486), fill=(240, 244, 248))
        d.rectangle((0, 1300, W, H), fill=(150, 156, 170)); d.rectangle((0, 1300, W, 1322), fill=(170, 176, 190))
        d.rectangle((760, 1020, 1080, 1060), fill=(196, 160, 120)); d.rectangle((800, 880, 1000, 1010), fill=(60, 64, 80))
        d.rectangle((890, 1010, 910, 1022), fill=(60, 64, 80)); d.ellipse((60, 1100, 200, 1300), fill=(100, 170, 110)); d.rectangle((110, 1200, 150, 1300), fill=(190, 110, 80))
    _BG[name] = im.convert('RGBA'); return _BG[name]


# ---------------- 小道具・効果 ----------------
def fit(d, lines, size, maxw):
    while size > 36 and any(d.textlength(l, font=font(size)) > maxw for l in lines):
        size -= 4
    return size


def bubble_text(d, box, text, size, color=INK):
    x0, y0, x1, y1 = box; lines = text.split('\n'); size = fit(d, lines, size, x1 - x0 - 50)
    y = (y0 + y1) / 2 - (len(lines) - 1) * size * 0.62
    for ln in lines:
        d.text(((x0 + x1) / 2, y), ln, font=font(size), fill=color, anchor='mm'); y += size * 1.24


def prop(im, d, p, lt, anchor):
    ax, ay = anchor  # 対象キャラの頭の位置
    a = int(255 * ease(lt / 0.25)); typ = p['type']
    if typ == 'thought':
        bx, by = p.get('pos', (ax + (180 if ax < W / 2 else -180), ay - 330))
        w, h = p.get('size', (560, 210))
        for i, r in enumerate((14, 22, 32)):
            t_ = (i + 1) / 4; cx = ax + (bx - ax) * t_; cy = ay - 120 + (by + h / 2 - (ay - 120)) * t_
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, a), outline=INK + (a,), width=4)
        x0, y0 = bx - w / 2, by - h / 2
        for k in range(7):  # もこもこの縁
            ang = 2 * math.pi * k / 7; cx = bx + math.cos(ang) * w * 0.42; cy = by + math.sin(ang) * h * 0.36
            d.ellipse((cx - 70, cy - 60, cx + 70, cy + 60), fill=(255, 255, 255, a), outline=INK + (a,), width=5)
        d.ellipse((x0 + 20, y0 + 20, x0 + w - 20, y0 + h - 20), fill=(255, 255, 255, a))
        bubble_text(d, (x0 + 10, y0, x0 + w - 10, y0 + h), p['text'], 50, INK + (a,))
    elif typ == 'say':
        w, h = p.get('size', (620, 170))
        bx, by = p.get('pos', (ax + (210 if ax < W / 2 else -210), ay - 300))
        x0, y0 = bx - w / 2, by - h / 2
        d.polygon([(bx - 40, y0 + h - 4), (bx + 30, y0 + h - 4), (ax, ay - 130)], fill=(255, 255, 255, a), outline=INK + (a,))
        d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=50, fill=(255, 255, 255, a), outline=(CORAL if p.get('hl') else INK) + (a,), width=10 if p.get('hl') else 6)
        bubble_text(d, (x0, y0, x0 + w, y0 + h), p['text'], 56, INK + (a,))
    elif typ == 'phone':
        px, py = p.get('pos', (ax, ay + 260))
        k = back(lt / 0.3); w, h = 220 * k, 380 * k
        d.rounded_rectangle((px - w / 2, py - h / 2, px + w / 2, py + h / 2), radius=34 * k, fill=(30, 30, 40), outline=INK, width=6)
        if k > 0.9:
            d.rounded_rectangle((px - 95, py - 165, px + 95, py + 165), radius=22, fill=(235, 240, 250))
            for i, (side, txt) in enumerate(p.get('chat', [])):
                f = font(26); tw = d.textlength(txt, font=f) + 30; yy = py - 130 + i * 70
                x0 = px - 85 if side == 'L' else px + 85 - tw
                d.rounded_rectangle((x0, yy, x0 + tw, yy + 52), radius=22, fill=(255, 255, 255) if side == 'L' else (140, 230, 140))
                d.text((x0 + tw / 2, yy + 26), txt, font=f, fill=INK, anchor='mm')
            if p.get('status'):
                d.text((px + 80, py - 50), p['status'], font=font(24), fill=GRAY, anchor='rm')
    elif typ == 'meter':
        x, y = p['pos']; n = p.get('value', 3); lab = p.get('label', '')
        d.rounded_rectangle((x - 230, y - 70, x + 230, y + 70), radius=30, fill=(255, 255, 255, 230), outline=INK, width=5)
        d.text((x, y - 35), lab, font=font(34), fill=INK, anchor='mm')
        shown = min(n, int(lt / 0.18) + 1)
        for i in range(5):
            hx = x - 160 + i * 80; full = i < shown
            heart(d, hx, y + 22, 26, CORAL if full else (210, 210, 220))
    elif typ == 'compare':  # 予想と実際などを棒グラフで比べる（1本ずつ伸びる）
        x0, y0, x1, y1 = p.get('box', (90, 360, W - 90, 760)); items = p['items']; unit = p.get('unit', '')
        k = back(lt / 0.3); vmax = p.get('max', max(v for _, v in items))
        def panel(dd, w, h):
            dd.rounded_rectangle((0, 0, w, h), radius=36, fill=WHITE)
            top = 30
            if p.get('title'):
                dd.text((w / 2, 60), p['title'], font=font(46), fill=INK, anchor='mm'); top = 110
            rh = (h - top - 30) / len(items)
            for i, (lab, v) in enumerate(items):
                cy = top + rh * (i + 0.5)
                g = ease((lt - 0.35 - i * 0.55) / 0.5)
                dd.text((40, cy), lab, font=font(44), fill=INK, anchor='lm')
                bx0, bx1 = 300, w - 190; bw = (bx1 - bx0) * v / vmax * g
                dd.rounded_rectangle((bx0, cy - 32, bx1, cy + 32), radius=32, fill=(236, 236, 242))
                hl = i == p.get('hl', len(items) - 1)
                if bw > 8: dd.rounded_rectangle((bx0, cy - 32, bx0 + max(bw, 64), cy + 32), radius=32, fill=CORAL if hl else (170, 172, 188))
                if g > 0.05:
                    num = v * g; txt = (f"{num:.0f}" if float(v).is_integer() else f"{num:.1f}") + unit
                    dd.text((w - 40, cy), txt, font=font(58 if hl else 50), fill=CORAL if hl else INK, anchor='rm')
        pop_layer(im, panel, (int(x0), int(y0), int(x1), int(y1)), k)
    elif typ == 'crowd':  # 大勢の人（実験の参加者など）。hi 人だけ色がつく
        x0, y0, x1, y1 = p.get('box', (100, 700, W - 100, 1280)); n = p.get('n', 10); cols = p.get('cols', 5)
        rows = (n + cols - 1) // cols; sc = p.get('scale', 0.2); hi = p.get('hi', 0)
        order = p.get('order') or list(range(n))
        lit = set(order[:min(hi, int(max(0.0, lt - p.get('reveal', 0.6)) / 0.18) + (1 if lt >= p.get('reveal', 0.6) else 0))])
        for r in range(rows):
            for c_ in range(cols):
                i = r * cols + c_
                if i >= n: break
                fx_ = x0 + (x1 - x0) * (c_ + 0.5 + (0.25 if r % 2 else 0)) / (cols + 0.25)
                fy = y0 + (y1 - y0) * (r + 1) / rows
                if lt < i * 0.04: continue
                img = figure('hi' if i in lit else 'extra', sc, flip=fx_ > W / 2)
                im.alpha_composite(img, (int(fx_ - img.width / 2), int(fy - img.height)))
        for j, txt in enumerate(p.get('thoughts', [])):
            if lt < 0.5 + j * 0.35: continue
            i = p.get('thinkers', list(range(n)))[j]; r, c_ = divmod(i, cols)
            fx_ = x0 + (x1 - x0) * (c_ + 0.5 + (0.25 if r % 2 else 0)) / (cols + 0.25); fy = y0 + (y1 - y0) * (r + 1) / rows
            fs = int(max(30, min(52, 110 * sc))); ty = fy - 780 * sc - fs; tw = d.textlength(txt, font=font(fs)) + fs * 1.2
            d.rounded_rectangle((fx_ - tw / 2, ty - fs, fx_ + tw / 2, ty + fs), radius=fs, fill=(255, 255, 255, 240), outline=INK, width=3)
            d.text((fx_, ty), txt, font=font(fs), fill=INK, anchor='mm')
        if p.get('label') and lt >= p.get('reveal', 0.6):
            ly = p.get('label_y', y0 - 70); lw = d.textlength(p['label'], font=font(48)) / 2 + 50
            d.rounded_rectangle((W / 2 - lw, ly - 44, W / 2 + lw, ly + 44), radius=44, fill=CORAL)
            d.text((W / 2, ly), p['label'], font=font(48), fill=WHITE, anchor='mm')
    elif typ == 'card':
        k = back(lt / 0.3)
        def card(dd, w, h):
            dd.rounded_rectangle((10, 40, w - 10, h - 10), radius=40, fill=WHITE, outline=YEL, width=12)
            dd.rounded_rectangle((w / 2 - 230, 0, w / 2 + 230, 86), radius=43, fill=CORAL)
            dd.text((w / 2, 43), p.get('title', '明日使えるセリフ'), font=font(48), fill=WHITE, anchor='mm')
            bubble_text(dd, (20, 80, w - 20, h - 20), p['text'], 70)
        pop_layer(im, card, p.get('box', (90, 330, W - 90, 700)), k)


_FIG = {}


def figure(who, sc, flip=False, pose='down'):
    """群衆用の小さな人型（毎フレーム描かないようにキャッシュ）"""
    key = (who, round(sc, 3), flip, pose)
    if key not in _FIG:
        w, h = int(760 * sc), int(1000 * sc)
        cv = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        draw_chara(cv, who, w / 2, h - 40 * sc - 690 * sc, sc, 'normal', 0.0, False, pose=pose, flip=flip)
        _FIG[key] = cv.crop(cv.getbbox() or (0, 0, w, h))
    return _FIG[key]


def heart(d, x, y, r, col):
    d.ellipse((x - r, y - r, x, y), fill=col); d.ellipse((x, y - r, x + r, y), fill=col)
    d.polygon([(x - r, y - r / 2), (x + r, y - r / 2), (x, y + r)], fill=col)


def fx(d, f, lt, t, anchor):
    ax, ay = anchor; typ = f['type']
    if typ == 'gloom':
        cx, cy = ax - 20, ay - 150 + 4 * math.sin(t * 3)  # 頭のすぐ上の小さな雨雲（吹き出しと重ならない高さ）
        for dx, r in ((-52, 44), (0, 60), (52, 44)):
            d.ellipse((cx + dx - r, cy - r * 0.6, cx + dx + r, cy + r * 0.6), fill=(110, 110, 140, 230))
        for i in range(4):
            x = ax - 80 + i * 50; d.line((x, ay - 112, x, ay - 86), fill=(90, 100, 170), width=6)
    elif typ == 'sweat':
        x, y = ax + 140, ay - 60 + (lt * 40) % 30
        d.polygon([(x, y - 40), (x - 22, y + 10), (x + 22, y + 10)], fill=(150, 210, 255)); d.ellipse((x - 22, y - 10, x + 22, y + 32), fill=(150, 210, 255))
    elif typ == 'sparkle':
        for i, (dx, dy) in enumerate(((-200, -180), (190, -160), (220, 40), (-230, 30))):
            s = 26 + 10 * math.sin(t * 8 + i)
            x, y = ax + dx, ay + dy
            d.polygon([(x, y - s), (x + s * 0.3, y - s * 0.3), (x + s, y), (x + s * 0.3, y + s * 0.3), (x, y + s), (x - s * 0.3, y + s * 0.3), (x - s, y), (x - s * 0.3, y - s * 0.3)], fill=YEL)
    elif typ in ('exclaim', 'question'):
        k = back(lt / 0.2); ch = '！' if typ == 'exclaim' else '？'
        d.text((ax + 150, ay - 200), ch, font=font(int(150 * max(k, 0.05))), fill=CORAL, anchor='mm', stroke_width=8, stroke_fill=WHITE)
    elif typ == 'hearts':
        for i in range(5):
            ph = (lt * 0.8 + i * 0.2) % 1.0
            heart(d, ax - 160 + i * 80, ay - 150 - ph * 220, 22, CORAL + (int(255 * (1 - ph)),))
    elif typ == 'speed':
        cx, cy = f.get('center', (W / 2, H * 0.42)); rnd = random.Random(int(t * 15))
        for _ in range(70):
            a = rnd.uniform(0, 2 * math.pi); r0 = rnd.uniform(380, 520); r1 = 1400
            d.line((cx + math.cos(a) * r0, cy + math.sin(a) * r0, cx + math.cos(a) * r1, cy + math.sin(a) * r1), fill=(255, 255, 255, 150), width=rnd.randint(3, 10))


def telop(d, tel, lt, cy=1430):
    nm, col = NAME.get(tel.get('who'), ('', WHITE))
    lines = tel['text'].split('\n'); size = fit(d, lines, 76, 940)
    h = len(lines) * size * 1.25 + 50
    d.rounded_rectangle((40, cy - h / 2, W - 40, cy + h / 2), radius=36, fill=(20, 20, 30, 200))
    if nm:
        d.rounded_rectangle((70, cy - h / 2 - 34, 70 + 190, cy - h / 2 + 26), radius=28, fill=col)
        d.text((165, cy - h / 2 - 4), nm, font=font(40), fill=INK, anchor='mm')
    y = cy - (len(lines) - 1) * size * 1.25 / 2; hl = tel.get('hl')
    for ln in lines:
        f = font(size); x = W / 2 - d.textlength(ln, font=f) / 2
        parts = [(ln, WHITE)]
        if hl and hl in ln:
            a, b = ln.split(hl, 1); parts = [(a, WHITE), (hl, YEL), (b, WHITE)]
        for seg, c in parts:
            if seg:
                d.text((x, y), seg, font=f, fill=c, anchor='lm'); x += d.textlength(seg, font=f)
        y += size * 1.25


# ---------------- 本体 ----------------
def savecard(im, sc, lt):
    """見返す用の「保存カード」：1画面で要点がわかり、スクショ・保存して後で使える形にする。
    sc = {"title": "...", "point": "...", "items": ["...", ...], "ref": "...", "tag": "保存して見返そう"}"""
    d = ImageDraw.Draw(im, 'RGBA'); k = back(lt / 0.3)
    d.rectangle((0, 0, W, H), fill=(246, 241, 233))  # 背景は無地にして、要点だけに目が行くようにする
    for i in range(0, W + H, 60):
        d.line((i, 0, i - H, H), fill=(240, 233, 222), width=18)
    def card(dd, w, h):
        dd.rounded_rectangle((0, 0, w, h), radius=44, fill=WHITE)
        dd.rounded_rectangle((0, 0, w, 210), radius=44, fill=YEL); dd.rectangle((0, 160, w, 210), fill=YEL)
        dd.text((w / 2, 105), sc['title'], font=font(fit(dd, [sc['title']], 64, w - 120)), fill=INK, anchor='mm')
        y = 260
        pl = sc['point'].split('\n'); ps = fit(dd, pl, 62, w - 120)
        for ln in pl:
            dd.text((w / 2, y + ps / 2), ln, font=font(ps), fill=CORAL, anchor='mm'); y += ps * 1.3
        y += 24; dd.line((60, y, w - 60, y), fill=(230, 226, 214), width=4); y += 40
        for i, it in enumerate(sc.get('items', [])):
            if lt < 0.45 + i * 0.3: break
            lines = it.split('\n'); fs = fit(dd, lines, 52, w - 190)
            dd.ellipse((56, y + 6, 116, y + 66), fill=MINT)
            dd.line((72, y + 36, 84, y + 50), fill=WHITE, width=8); dd.line((84, y + 50, 102, y + 22), fill=WHITE, width=8)
            for ln in lines:
                dd.text((140, y + 36), ln, font=font(fs), fill=INK, anchor='lm'); y += fs * 1.3
            y += 30
        if sc.get('ref'):
            dd.text((w / 2, h - 50), '出典：' + sc['ref'], font=font(28, False), fill=(120, 120, 130), anchor='mm')
    pop_layer(im, card, (70, 290, W - 70, 1325), k)
    # 右上の「保存」しるし（しおり）
    if lt > 0.3:
        tag = sc.get('tag', '保存して見返そう'); tw = d.textlength(tag, font=font(36))
        x1, by = W - 90, 250; x0 = x1 - tw - 120
        d.rounded_rectangle((x0, by - 42, x1, by + 42), radius=42, fill=CORAL)
        d.text((x0 + 36 + tw / 2, by), tag, font=font(36), fill=WHITE, anchor='mm')
        bx = x1 - 62
        d.polygon([(bx, by - 26), (bx + 28, by - 26), (bx + 28, by + 26), (bx + 14, by + 13), (bx, by + 26)], fill=WHITE)


def render_shot(sh, lt, t):
    im = background(sh['bg']).copy(); d = ImageDraw.Draw(im, 'RGBA')
    if sh.get('savecard'):
        savecard(im, sh['savecard'], lt)
        return im
    anchors = {}
    for f in sh.get('fx', []):
        if f['type'] == 'speed' and lt >= f.get('at', 0): fx(d, f, lt - f.get('at', 0), t, (W / 2, H / 2))
    for i, a in enumerate(sh.get('actors', [])):
        x, y = a['x'], a['y']
        if 'move' in a:
            x0, x1 = a['move']; x = x0 + (x1 - x0) * min(1, lt / sh['dur'])
        ENTER = 0.55
        pose, prev, blend = a.get('pose', 'down'), None, 1.0
        flip = a.get('flip', x > W / 2 + 40)  # 右向きが標準。画面右側の人は左（中央）を向く
        if 'move' in a and a['move'][1] != a['move'][0]: flip = a['move'][1] < a['move'][0]
        if a.get('enter') and lt < ENTER:  # 画面外から歩いて登場（減速して止まる）
            off = (1 - ease(lt / ENTER)) * (620 if a['enter'] == 'right' else -620); x += off
            pose = 'walk'; flip = a['enter'] == 'right'
        elif a.get('enter') and lt < ENTER + 0.35:  # 歩き → 目的のポーズへなめらかに
            prev, blend = 'walk', (lt - ENTER) / 0.35
        y, sc = place(y, a.get('scale', 0.6))
        anchors[i] = (x, y)
        mood = a.get('mood', 'normal')
        for ch in a.get('change', []):  # 途中で表情・ポーズを変える（0.35秒で補間）
            if lt >= ch['at']:
                mood = ch.get('mood', mood)
                if ch.get('pose') and ch['pose'] != pose:
                    prev, pose, blend = pose, ch['pose'], (lt - ch['at']) / 0.35
        jump = lt / 0.45 if a.get('jump') and lt < 0.45 else 0.0
        if sh.get('_vlen'):  # 声があるショットは、話している人だけ口を動かす（うなずき・身ぶり）
            talking = a['who'] == sh['telop'].get('who') and VOICE_AT <= lt < VOICE_AT + sh['_vlen']
        else:
            talking = a.get('talk', False) and lt < sh['dur'] - 0.2
        draw_chara(im, a['who'], x, y, sc, mood, t, talking,
                   pose=pose, flip=flip, prev_pose=prev, blend=min(1.0, blend), jump=jump)
    for fg in sh.get('fg', []):  # 手前に置く物（カフェのテーブルなど）
        if fg == 'table':
            d.rounded_rectangle((60, 1180, W - 60, 1260), radius=20, fill=(176, 122, 86)); d.rounded_rectangle((60, 1236, W - 60, 1260), radius=12, fill=(150, 100, 70))
            d.rectangle((140, 1260, 180, 1500), fill=(140, 95, 65)); d.rectangle((W - 180, 1260, W - 140, 1500), fill=(140, 95, 65))
            for cx in (330, 750):
                d.rounded_rectangle((cx - 45, 1110, cx + 45, 1190), radius=12, fill=WHITE); d.rectangle((cx - 45, 1110, cx - 25, 1190), fill=(228, 230, 238)); d.ellipse((cx - 40, 1102, cx + 40, 1122), fill=(140, 90, 60))
    for p in sh.get('props', []):
        if lt >= p.get('at', 0): prop(im, d, p, lt - p.get('at', 0), anchors.get(p.get('on', 0), (W / 2, 800)))
    for f in sh.get('fx', []):
        if f['type'] != 'speed' and lt >= f.get('at', 0) and lt < f.get('until', 99):
            fx(d, f, lt - f.get('at', 0), t, anchors.get(f.get('on', 0), (W / 2, 800)))
    # カメラ
    cam = sh.get('cam')
    if cam:
        k = ease(lt / sh['dur']); z0, x0, y0 = cam['from']; z1, x1, y1 = cam.get('to', cam['from'])
        z = z0 + (z1 - z0) * k; cx = x0 + (x1 - x0) * k; cy = y0 + (y1 - y0) * k
        if abs(z - 1) > 0.01 or cx != W / 2 or cy != H / 2:
            w, h = W / z, H / z; cx = min(max(cx, w / 2), W - w / 2); cy = min(max(cy, h / 2), H - h / 2)
            im = im.crop((int(cx - w / 2), int(cy - h / 2), int(cx + w / 2), int(cy + h / 2))).resize((W, H), Image.BILINEAR)
    return im


VOICE_AT = 0.25   # ショットが始まってからセリフを読み始めるまで（秒）


def voice_clips(c):
    """テロップのセリフを VOICEVOX で読み上げ、ショットの長さを声に合わせて伸ばす。content に "voice": false で声なし。
    ショットごとに "voice": false で読まない、"voice_text" で読み方だけ変えられる。"""
    clips = {}
    if c.get('voice', True) is False: return clips
    import tts
    for k, sh in enumerate(c['shots']):
        tel = sh.get('telop')
        if not tel or not tel.get('who') or sh.get('voice') is False: continue
        x = tts.synth(sh.get('voice_text', tel['text']), tel['who'])
        x = x / max(1e-6, np.abs(x).max()) * 0.85
        sh['_vlen'] = len(x) / 44100; clips[k] = x
        sh['dur'] = max(sh['dur'], VOICE_AT + sh['_vlen'] + 0.4)
    c['_credits'] = list(tts.CREDITS)
    return clips


def story_reel(c, out, tmp):
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    clips = voice_clips(c)
    shots, t = [], 0.0
    for sh in c['shots']:
        shots.append((t, t + sh['dur'], sh)); t += sh['dur']
    T_END = t; DUR = t + END_DUR
    HAS_CARD = any(sh.get('savecard') for sh in c['shots'])
    last = {}

    def frame(t):
        if t < T_END:
            idx = next(i for i, s in enumerate(shots) if s[0] <= t < s[1])
            s0, s1, sh = shots[idx]; lt = t - s0
            im = render_shot(sh, lt, t)
            if idx > 0 and lt < SLIDE:  # 横スライドで切り替え
                p0, p1, psh = shots[idx - 1]
                prev = render_shot(psh, p1 - p0 - 0.01, t)
                k = ease(lt / SLIDE); off = int(W * k)
                canvas = Image.new('RGBA', (W, H)); canvas.alpha_composite(prev, (-off, 0)); canvas.alpha_composite(im, (W - off, 0)); im = canvas
            d = ImageDraw.Draw(im, 'RGBA')
            if sh.get('telop'): telop(d, sh['telop'], lt)
        else:
            lt = t - T_END
            im = background('street_day').copy(); d = ImageDraw.Draw(im, 'RGBA')
            draw_chara(im, 'mina', 330, *place(820, 0.62), 'happy', t, pose='cheer')
            draw_chara(im, 'hakase', 750, *place(820, 0.62), 'happy', t, pose='point', flip=True)
            k = back(lt / 0.3)
            def end(dd, w, h):
                dd.rounded_rectangle((40, 0, w - 40, h), radius=40, fill=(20, 20, 30, 220))
                lines = c.get('end', 'フォローで毎日1つ\n明日使える心理学').split('\n')
                for i, ln in enumerate(lines):
                    dd.text((w / 2, 90 + i * 110), ln, font=font(84), fill=YEL if i == len(lines) - 1 else WHITE, anchor='mm')
                dd.rounded_rectangle((w / 2 - 280, h - 130, w / 2 + 280, h - 40), radius=45, fill=YEL)
                dd.text((w / 2, h - 85), HANDLE, font=font(52), fill=INK, anchor='mm')
            pop_layer(im, end, (0, 1250, W, 1640), k)
            if c.get('_credits'):
                d.text((W / 2, 1700), '音声：' + '／'.join('VOICEVOX:' + n for n in c['_credits']), font=font(30, False),
                       fill=(255, 255, 255, 230), anchor='mm', stroke_width=3, stroke_fill=INK)
        # 共通の帯（シリーズ名・出典・進行）
        d.rounded_rectangle((W / 2 - 300, 120, W / 2 + 300, 200), radius=40, fill=YEL)
        d.text((W / 2, 160), f"{c.get('series', '明日使える心理学')} #{c.get('no', 1):02d}", font=font(46), fill=INK, anchor='mm')
        if c.get('ref') and not (HAS_CARD and t < 3.2): d.text((W / 2, 236), '出典: ' + c['ref'], font=font(28, False), fill=(255, 255, 255, 200), anchor='mm', stroke_width=3, stroke_fill=INK)
        d.rectangle((0, 0, int(W * min(1, t / DUR)), 10), fill=YEL)
        if HAS_CARD and t < 3.2:  # 冒頭で「最後に保存用まとめがある」と予告（最後まで見る理由・保存する理由）
            a_ = int(255 * min(1, t / 0.2, (3.2 - t) / 0.3)); tag = '最後に保存用まとめあり'
            tw = d.textlength(tag, font=font(34)); y0 = 212
            d.rounded_rectangle((W / 2 - tw / 2 - 70, y0, W / 2 + tw / 2 + 30, y0 + 64), radius=32, fill=CORAL + (a_,))
            bx = W / 2 - tw / 2 - 48
            d.polygon([(bx, y0 + 14), (bx + 24, y0 + 14), (bx + 24, y0 + 50), (bx + 12, y0 + 40), (bx, y0 + 50)], fill=(255, 255, 255, a_))
            d.text((W / 2 - 20, y0 + 32), tag, font=font(34), fill=(255, 255, 255, a_), anchor='mm')
        return im.convert('RGB')

    n = int(DUR * FPS)
    for i in range(n):
        frame(i / FPS).save(f'{tmp}/{i:04d}.png')
    bgm = f'{tmp}/bgm.wav'; make_pop_bgm(DUR, bgm, seed=zlib.crc32(out.encode()))
    b = read_wav(bgm) * 0.55
    ev = [('swish', s0) for s0, _, _ in shots[1:]] + [('pop', T_END)]
    for s0, _, sh in shots:
        for f in sh.get('fx', []):
            if f['type'] in ('exclaim', 'question', 'speed'): ev.append(('pop', s0 + f.get('at', 0)))
            if f['type'] in ('sparkle', 'hearts'): ev.append(('chime', s0 + f.get('at', 0)))
        for p in sh.get('props', []):
            if p['type'] in ('card', 'meter'): ev.append(('chime', s0 + p.get('at', 0)))
    sfx = sfx_track(ev, DUR); m = min(len(b), len(sfx)); b, sfx = b[:m], sfx[:m]
    voice = np.zeros(m); duck = np.ones(m)
    for k, x in clips.items():
        i = int((shots[k][0] + VOICE_AT) * 44100); j = min(m, i + len(x))
        if i < m:
            voice[i:j] += x[:j - i]
            a0, a1 = max(0, i - 4410), min(m, j + 6615); duck[a0:a1] = 0.38  # 話している間は BGM を下げる
    if clips:
        k_ = np.ones(2205) / 2205; duck = np.convolve(duck, k_, mode='same')
    mix = b * duck + SFX_GAIN * (0.7 if clips else 1.0) * sfx + voice
    wav = f'{tmp}/mix.wav'; write_wav(wav, mix / max(1.0, np.abs(mix).max() / 0.95))
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', f'{tmp}/%04d.png', '-i', wav, '-shortest',
                    '-c:v', 'libx264', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-crf', '20', '-movflags', '+faststart',
                    '-af', 'loudnorm=I=-15:TP=-1.5:LRA=11', '-ar', '44100', '-c:a', 'aac', '-b:a', '160k', out], check=True)
    frame(0.6).save(out.replace('.mp4', '_cover.jpg'), quality=92)
    picks = [0.6] + [s0 + min(1.6, (s1 - s0) * 0.7) for s0, s1, _ in shots[1:]] + [DUR - 0.5]
    sheet = Image.new('RGB', (len(picks) * 270, 480))
    for j, p in enumerate(picks):
        sheet.paste(Image.open(f'{tmp}/{min(int(p * FPS), n - 1):04d}.png').resize((270, 480)), (j * 270, 0))
    sheet.save(out.replace('.mp4', '_preview.jpg'), quality=85)
    shutil.rmtree(tmp, ignore_errors=True)
    return DUR
