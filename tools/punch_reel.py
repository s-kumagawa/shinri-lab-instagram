"""「ひとこと心理」リール（コンセプト punch）：最初の3秒で勝つための短尺（約8秒）。
1コマ目から画面いっぱいの一言、黒地に白と黄色の強いコントラスト、1.5〜2秒ごとに切り替え、最後は「送って」で終わる。
content = {
  "ref": "Gilovich et al. (2000)",
  "scenes": [
    {"kind": "hook",  "dur": 2.0, "text": "あなたの失敗\n誰も見てない", "hl": "誰も見てない"},
    {"kind": "big",   "dur": 2.0, "small": "恥ずかしいTシャツの実験", "big": "気づいたのは\n約2割"},
    {"kind": "big",   "dur": 1.8, "small": "本人の予想", "big": "約5割"},
    {"kind": "punch", "dur": 2.2, "text": "人は思うほど\nあなたを見ていない", "badge": "スポットライト効果"},
    {"kind": "cta",   "dur": 1.6, "text": "気にしすぎな友達に\n送ってあげて"}
  ]}"""
import os, sys, math, shutil, subprocess, zlib
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(__file__))
from design import font, HANDLE
from music import make_pop_bgm
from quiz_reel import hakase, sfx_track, write_wav, read_wav, back, ease, pop_layer

W, H, FPS = 1080, 1920, 30
BG = (18, 18, 24)
WHITE = (255, 255, 255)
YEL = (255, 214, 64)
CORAL = (255, 92, 64)
GRAY = (150, 150, 165)
SFX_GAIN = 0.45


def fit(dr, lines, size, maxw, sw=0):
    while size > 48 and any(dr.textlength(l, font=font(size)) + 2 * sw > maxw for l in lines):
        size -= 6
    return size


def block(dr, text, y_center, size, color, hl=None, maxw=960, lh=1.18, sw=0):
    lines = text.split('\n'); size = fit(dr, lines, size, maxw, sw)
    y = y_center - (len(lines) - 1) * size * lh / 2
    for ln in lines:
        c = YEL if hl and ln in hl.split('\n') else color
        dr.text((W / 2, y), ln, font=font(size), fill=c, anchor='mm', stroke_width=sw, stroke_fill=BG)
        y += size * lh
    return size


def punch_reel(c, out, tmp):
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    scenes, t = [], 0.0
    for s in c['scenes']:
        scenes.append((t, t + s['dur'], s)); t += s['dur']
    DUR = t

    def frame(t):
        im = Image.new('RGBA', (W, H), BG + (255,)); dr = ImageDraw.Draw(im, 'RGBA')
        for s0, s1, s in scenes:
            if not (s0 <= t < s1 or (s is scenes[-1][2] and t >= s0)): continue
            lt = t - s0; first = s0 == 0
            zoom = 1 + 0.05 * (lt / (s1 - s0))  # ゆっくり寄る
            kind = s['kind']
            def draw(d, w, h):
                if kind == 'hook':
                    block(d, s['text'], h * 0.42, 190, WHITE, hl=s.get('hl'))
                elif kind == 'big':
                    d.text((w / 2, h * 0.30), s['small'], font=font(64), fill=GRAY, anchor='mm')
                    block(d, s['big'], h * 0.47, 200, YEL)
                elif kind == 'punch':
                    sz = block(d, s['text'], h * 0.40, 150, WHITE)
                    if s.get('badge'):
                        f = font(66); tw = d.textlength(s['badge'], font=f)
                        y = h * 0.40 + sz * 2.0
                        d.rounded_rectangle((w / 2 - tw / 2 - 40, y - 56, w / 2 + tw / 2 + 40, y + 56), radius=56, fill=CORAL)
                        d.text((w / 2, y), s['badge'], font=f, fill=WHITE, anchor='mm')
                elif kind == 'cta':
                    block(d, s['text'], h * 0.36, 120, WHITE)
                    # 紙飛行機アイコン
                    cx, cy, r = w / 2, h * 0.52, 90
                    d.polygon([(cx - r, cy), (cx + r, cy - r * 0.8), (cx + r * 0.2, cy + r * 0.9), (cx - r * 0.05, cy + r * 0.2)], fill=YEL)
                    d.line([(cx + r, cy - r * 0.8), (cx - r * 0.05, cy + r * 0.2)], fill=BG, width=8)
                    d.text((w / 2, h * 0.62), HANDLE, font=font(58), fill=YEL, anchor='mm')
            # 1コマ目は即表示（ポップなし）。2場面目以降は素早く拡大して入る
            k = 1.0 if first else back(lt / 0.18)
            pop_layer(im, draw, (0, 0, W, H), k * zoom if k > 0.01 else 0.01)
            if not first and lt < 2 / FPS:  # 切り替えのフラッシュ
                dr.rectangle((0, 0, W, H), fill=(255, 255, 255, 120))
            mood = 'think' if kind in ('hook', 'big') else ('wow' if kind == 'punch' else 'happy')
            hakase(dr, 900, 1460, 0.55, mood, t)
        # ブランド（小さく固定）と出典
        dr.text((70, 150), 'しんりラボ｜根拠のある心理学', font=font(40), fill=GRAY)
        dr.rectangle((0, 0, int(W * min(1, t / DUR)), 10), fill=YEL)
        if c.get('ref'):
            dr.text((W / 2, 1600), '出典: ' + c['ref'], font=font(30, False), fill=GRAY, anchor='mm')
        return im.convert('RGB')

    n = int(DUR * FPS)
    for i in range(n):
        frame(i / FPS).save(f'{tmp}/{i:04d}.png')
    bgm = f'{tmp}/bgm.wav'; make_pop_bgm(DUR, bgm, seed=zlib.crc32(out.encode()))
    b = read_wav(bgm) * 0.6
    ev = [('swish', s0) for s0, _, _ in scenes[1:]] + [('chime', s0) for s0, _, s in scenes if s['kind'] == 'punch']
    sfx = sfx_track(ev, DUR); m = min(len(b), len(sfx)); mix = b[:m] + SFX_GAIN * sfx[:m]
    wav = f'{tmp}/mix.wav'; write_wav(wav, mix / max(1.0, np.abs(mix).max() / 0.95))
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', f'{tmp}/%04d.png', '-i', wav, '-shortest',
                    '-c:v', 'libx264', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-crf', '20', '-movflags', '+faststart',
                    '-af', 'loudnorm=I=-15:TP=-1.5:LRA=11', '-ar', '44100', '-c:a', 'aac', '-b:a', '160k', out], check=True)
    frame(0.5).save(out.replace('.mp4', '_cover.jpg'), quality=92)
    picks = [0.1] + [s0 + min(1.0, (s1 - s0) * 0.6) for s0, s1, _ in scenes[1:]]
    sheet = Image.new('RGB', (len(picks) * 270, 480))
    for j, p in enumerate(picks):
        sheet.paste(Image.open(f'{tmp}/{min(int(p * FPS), n - 1):04d}.png').resize((270, 480)), (j * 270, 0))
    sheet.save(out.replace('.mp4', '_preview.jpg'), quality=85)
    shutil.rmtree(tmp, ignore_errors=True)
    return DUR
