"""「明日使える心理学」会話劇リール（コンセプト dialog）。ミナ（悩む側）とハカセ（解説役）の掛け合い。
構成：①悩み・ハプニングから入る → ②ハカセが常識をひっくり返す一言 → ③証拠（図）→ ④明日使えるセリフ → ⑤冒頭に戻るオチ（ループ）
content = {
  "no": 1, "series": "明日使える心理学", "ref": "Boothby et al. (2018) ほか",
  "lines": [
    {"who": "mina", "mood": "sad", "dur": 2.2, "text": "初対面のあと毎回\n「嫌われたかも」って反省会…", "hl": "嫌われたかも"},
    {"who": "hakase", "mood": "normal", "dur": 2.0, "text": "その反省会\nだいたい間違ってるよ", "hl": "間違ってる"},
    {"who": "hakase", "mood": "normal", "dur": 3.0, "text": "...", "visual": {"type": "compare", "left": "あなたの予想", "right": "相手の本音", "winner": "right"}},
    {"who": "hakase", "mood": "happy", "dur": 3.0, "text": "...", "visual": {"type": "card", "title": "明日これ言って", "text": "「この前の話の続き聞かせて！」"}},
    {"who": "mina", "mood": "happy", "dur": 1.8, "text": "...（冒頭につながる一言）"}
  ],
  "end": "フォローで毎日1つ\n明日使える心理学"}"""
import os, sys, math, shutil, subprocess, zlib
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(__file__))
from design import font, HANDLE
from music import make_pop_bgm
from quiz_reel import sfx_track, write_wav, read_wav, back, ease, pop_layer
from chara import draw_chara

W, H, FPS = 1080, 1920, 30
BG1, BG2 = (22, 24, 38), (44, 40, 70)
WHITE = (255, 255, 255)
YEL = (255, 214, 64)
CORAL = (255, 92, 64)
MINT = (110, 214, 190)
GRAY = (160, 160, 180)
INK = (24, 24, 32)
NAME = {'mina': ('ミナ', MINT), 'hakase': ('ハカセ', YEL)}
SFX_GAIN = 0.45
END_DUR = 1.6

_bg_cache = {}


def background():
    if 'bg' not in _bg_cache:
        im = Image.new('RGB', (W, H), BG1); d = ImageDraw.Draw(im)
        for y in range(H):  # 縦グラデーション
            k = y / H; d.line((0, y, W, y), fill=tuple(int(BG1[i] + (BG2[i] - BG1[i]) * k) for i in range(3)))
        d.rectangle((0, 1560, W, H), fill=(30, 30, 46))  # 床
        _bg_cache['bg'] = im.convert('RGBA')
    return _bg_cache['bg'].copy()


def fit(dr, lines, size, maxw, sw=0):
    while size > 44 and any(dr.textlength(l, font=font(size)) + 2 * sw > maxw for l in lines):
        size -= 4
    return size


def telop(dr, text, hl, cy, size=92):
    """太字テロップ（黒ふち）。hl の語は黄色"""
    lines = text.split('\n'); size = fit(dr, lines, size, 960, 10)
    y = cy - (len(lines) - 1) * size * 1.25 / 2
    for ln in lines:
        f = font(size); x = W / 2 - dr.textlength(ln, font=f) / 2
        parts = [(ln, WHITE)]
        if hl and hl in ln:
            a, b = ln.split(hl, 1); parts = [(a, WHITE), (hl, YEL), (b, WHITE)]
        for seg, col in parts:
            if not seg: continue
            dr.text((x, y), seg, font=f, fill=col, anchor='lm', stroke_width=10, stroke_fill=INK)
            x += dr.textlength(seg, font=f)
        y += size * 1.25


def visual(im, dr, v, lt, cy):
    if v['type'] == 'compare':
        L, R = v['left'], v['right']; win = v.get('winner', 'right')
        base, top = cy + 150, cy - 170
        for i, (lab, x) in enumerate([(L, 330), (R, 750)]):
            hi = (win == 'left') == (i == 0)
            hgt = (top - base) * (0.95 if hi else 0.5) * ease((lt - 0.3 - i * 0.6) / 0.6)
            col = CORAL if hi else (90, 90, 110)
            dr.rounded_rectangle((x - 110, base + hgt, x + 110, base), radius=24, fill=col)
            dr.text((x, base + 45), lab, font=font(48), fill=WHITE, anchor='mm')
        if lt > 1.6:
            a = int(255 * ease((lt - 1.6) / 0.3))
            dr.text((W / 2, top - 45), v.get('caption', '実際のほうがずっと高い！'), font=font(58), fill=YEL + (a,), anchor='mm', stroke_width=6, stroke_fill=INK)
    elif v['type'] == 'card':
        k = back(lt / 0.3)
        def card(d, w, h):
            d.rounded_rectangle((10, 10, w - 10, h - 10), radius=40, fill=WHITE, outline=YEL, width=12)
            d.rounded_rectangle((w / 2 - 230, -0, w / 2 + 230, 90), radius=45, fill=CORAL)
            d.text((w / 2, 45), v['title'], font=font(50), fill=WHITE, anchor='mm')
            lines = v['text'].split('\n'); sz = fit(d, lines, 76, w - 100)
            yy = h / 2 + 30 - (len(lines) - 1) * sz * 0.65
            for ln in lines:
                d.text((w / 2, yy), ln, font=font(sz), fill=INK, anchor='mm'); yy += sz * 1.3
        pop_layer(im, card, (90, cy - 200, W - 90, cy + 200), k)
    elif v['type'] == 'number':
        k = back(lt / 0.3)
        def num(d, w, h):
            d.text((w / 2, h * 0.3), v.get('label', ''), font=font(56), fill=GRAY, anchor='mm')
            d.text((w / 2, h * 0.65), v['value'], font=font(170), fill=YEL, anchor='mm', stroke_width=8, stroke_fill=INK)
        pop_layer(im, num, (0, cy - 220, W, cy + 220), k)


def dialog_reel(c, out, tmp):
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    lines, t = [], 0.0
    for ln in c['lines']:
        lines.append((t, t + ln['dur'], ln)); t += ln['dur']
    DUR = t + END_DUR
    T_END = t

    def frame(t):
        im = background(); dr = ImageDraw.Draw(im, 'RGBA')
        band = f"{c.get('series', '明日使える心理学')} #{c.get('no', 1):02d}"
        dr.rounded_rectangle((W / 2 - 300, 120, W / 2 + 300, 200), radius=40, fill=YEL)
        dr.text((W / 2, 160), band, font=font(46), fill=INK, anchor='mm')
        dr.rectangle((0, 0, int(W * min(1, t / DUR)), 10), fill=YEL)
        if t < T_END:
            cur = next(l for l in lines if l[0] <= t < l[1])
            s0, s1, ln = cur; lt = t - s0
            speaker = ln['who']
            # キャラクター（話している方を大きく・明るく）
            for who, x in (('mina', 290), ('hakase', 790)):
                talking = who == speaker and lt < ln['dur'] - 0.3
                mood = ln.get('mood', 'normal') if who == speaker else ('think' if who == 'mina' else 'normal')
                sc = 0.62 if who == speaker else 0.55
                draw_chara(im, who, x, 1330 if who == speaker else 1350, sc, mood, t, talking)
                if who != speaker:
                    pass
            # 話者の名札と吹き出しのしっぽ
            nm, col = NAME[speaker]; nx = 290 if speaker == 'mina' else 790
            dr.rounded_rectangle((nx - 90, 1000, nx + 90, 1060), radius=30, fill=col)
            dr.text((nx, 1030), nm, font=font(40), fill=INK, anchor='mm')
            # 図（あれば上）＋テロップ
            v = ln.get('visual')
            if v:
                visual(im, dr, v, lt, 540)
                k = ease(lt / 0.15)
                telop(dr, ln['text'], ln.get('hl'), 895, 70)
            else:
                k = back(lt / 0.2)
                def tel(d, w, h):
                    telop(d, ln['text'], ln.get('hl'), h / 2, 100)
                pop_layer(im, tel, (0, 380, W, 860), k if s0 > 0 else 1.0)  # 1コマ目は即表示
        else:
            lt = t - T_END
            draw_chara(im, 'hakase', 790, 1330, 0.6, 'happy', t, False)
            draw_chara(im, 'mina', 290, 1330, 0.6, 'happy', t, False)
            k = back(lt / 0.3)
            def end(d, w, h):
                telop(d, c.get('end', 'フォローで毎日1つ\n明日使える心理学'), '明日使える心理学', h * 0.4, 96)
                d.rounded_rectangle((w / 2 - 300, h * 0.72, w / 2 + 300, h * 0.72 + 100), radius=50, fill=YEL)
                d.text((w / 2, h * 0.72 + 50), HANDLE, font=font(56), fill=INK, anchor='mm')
            pop_layer(im, end, (0, 380, W, 980), k)
        if c.get('ref'):
            dr.text((W / 2, 240), '出典: ' + c['ref'], font=font(28, False), fill=GRAY, anchor='mm')
        return im.convert('RGB')

    n = int(DUR * FPS)
    for i in range(n):
        frame(i / FPS).save(f'{tmp}/{i:04d}.png')
    bgm = f'{tmp}/bgm.wav'; make_pop_bgm(DUR, bgm, seed=zlib.crc32(out.encode()))
    b = read_wav(bgm) * 0.6
    ev = [('pop', s0) for s0, _, _ in lines[1:]] + [('chime', s0 + 1.6) for s0, _, ln in lines if ln.get('visual', {}).get('type') == 'compare'] \
         + [('chime', s0) for s0, _, ln in lines if ln.get('visual', {}).get('type') == 'card'] + [('pop', T_END)]
    sfx = sfx_track(ev, DUR); m = min(len(b), len(sfx)); mix = b[:m] + SFX_GAIN * sfx[:m]
    wav = f'{tmp}/mix.wav'; write_wav(wav, mix / max(1.0, np.abs(mix).max() / 0.95))
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', f'{tmp}/%04d.png', '-i', wav, '-shortest',
                    '-c:v', 'libx264', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-crf', '20', '-movflags', '+faststart',
                    '-af', 'loudnorm=I=-15:TP=-1.5:LRA=11', '-ar', '44100', '-c:a', 'aac', '-b:a', '160k', out], check=True)
    frame(0.5).save(out.replace('.mp4', '_cover.jpg'), quality=92)
    picks = [0.4] + [s0 + min(1.8, (s1 - s0) * 0.75) for s0, s1, _ in lines[1:]] + [DUR - 0.5]
    sheet = Image.new('RGB', (len(picks) * 270, 480))
    for j, p in enumerate(picks):
        sheet.paste(Image.open(f'{tmp}/{min(int(p * FPS), n - 1):04d}.png').resize((270, 480)), (j * 270, 0))
    sheet.save(out.replace('.mp4', '_preview.jpg'), quality=85)
    shutil.rmtree(tmp, ignore_errors=True)
    return DUR
