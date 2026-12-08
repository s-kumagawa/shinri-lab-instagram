"""「明日使える心理学」リール（コンセプト tips）：見た人が“今日から使える行動”を持ち帰れる、価値先行の形式（約20秒）。
冒頭で「何が得られるか」を約束 → 3つの具体的な行動を、会話の吹き出しや場面で見せる → 研究の根拠を1行 → 保存とフォローの理由で締める。
content = {
  "no": 1, "series": "明日使える心理学",
  "hook": "会話が続く人が\nこっそりやってる3つ", "tag": "保存推奨",
  "items": [
    {"title": "深掘り質問で返す", "chat": [{"side": "L", "text": "休みは映画見てた"},
                                       {"side": "R", "text": "何見たの？どうだった？", "hl": true}],  # "ng": true でNG例,
     "proof": "質問、特に深掘り質問が多い人ほど好かれた｜Huang et al. (2017)"},
    {"title": "...", "thought": {"before": "嫌われたかも…", "after": "思ったより好かれてる"}, "proof": "..."}
  ],
  "end": "保存して、明日1つ試してみて"}"""
import os, sys, math, shutil, subprocess, zlib
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(__file__))
from design import font, HANDLE
from music import make_pop_bgm
from quiz_reel import hakase, sfx_track, write_wav, read_wav, back, ease, pop_layer

W, H, FPS = 1080, 1920, 30
BG = (18, 18, 24)
PANEL = (34, 34, 44)
WHITE = (255, 255, 255)
YEL = (255, 214, 64)
CORAL = (255, 92, 64)
GRAY = (150, 150, 165)
BUBL = (60, 60, 74)
SFX_GAIN = 0.45
T_HOOK, T_ITEM, T_END = 2.6, 5.2, 2.8


def fit(dr, lines, size, maxw):
    while size > 40 and any(dr.textlength(l, font=font(size)) > maxw for l in lines):
        size -= 4
    return size


def text_block(dr, text, cx, cy, size, color, maxw=960, lh=1.2):
    lines = text.split('\n'); size = fit(dr, lines, size, maxw)
    y = cy - (len(lines) - 1) * size * lh / 2
    for ln in lines:
        dr.text((cx, y), ln, font=font(size), fill=color, anchor='mm'); y += size * lh
    return size


def chat_bubble(dr, side, text, y, alpha, hl=False, ng=False):
    f = font(62); tw = dr.textlength(text, font=f); pad = 40
    w = min(tw + pad * 2, 840); h = 130
    x0 = 110 if side == 'L' else W - 110 - w
    fill = (BUBL if side == 'L' or ng else YEL) + (alpha,)
    dr.rounded_rectangle((x0, y, x0 + w, y + h), radius=46, fill=fill, outline=(CORAL + (alpha,)) if hl else None, width=8 if hl else 0)
    dr.text((x0 + w / 2, y + h / 2), text, font=f, fill=(WHITE if side == 'L' or ng else BG) + (alpha,), anchor='mm')
    if hl or ng:  # 吹き出しの上に「OK」「NG」の札
        lab, col = ('OK', CORAL) if hl else ('NG', GRAY)
        fl = font(40); lw = dr.textlength(lab, font=fl)
        dr.rounded_rectangle((x0 + 10, y - 44, x0 + 10 + lw + 36, y + 6), radius=24, fill=col + (alpha,))
        dr.text((x0 + 28 + lw / 2, y - 19), lab, font=fl, fill=WHITE + (alpha,), anchor='mm')


def tips_reel(c, out, tmp):
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    items = c['items']; n_it = len(items)
    DUR = T_HOOK + n_it * T_ITEM + T_END

    def frame(t):
        im = Image.new('RGBA', (W, H), BG + (255,)); dr = ImageDraw.Draw(im, 'RGBA')
        # 共通：シリーズ帯と進行
        band = f"{c.get('series', '明日使える心理学')} #{c.get('no', 1):02d}"
        dr.rounded_rectangle((W / 2 - 300, 120, W / 2 + 300, 200), radius=40, fill=YEL)
        dr.text((W / 2, 160), band, font=font(46), fill=BG, anchor='mm')
        dr.rectangle((0, 0, int(W * min(1, t / DUR)), 10), fill=YEL)
        if t < T_HOOK:  # 冒頭：1コマ目から「何が得られるか」を約束
            if c.get('tag'):
                dr.rounded_rectangle((W / 2 - 130, 330, W / 2 + 130, 400), radius=35, fill=CORAL)
                dr.text((W / 2, 365), c['tag'], font=font(44), fill=WHITE, anchor='mm')
            text_block(dr, c['hook'], W / 2, 640, 128, WHITE)
            # 3つの丸（中身はまだ見せない＝続きが気になる）
            for i in range(n_it):
                x = W / 2 + (i - (n_it - 1) / 2) * 190
                dr.ellipse((x - 70, 900, x + 70, 1040), outline=YEL, width=10)
                dr.text((x, 970), str(i + 1), font=font(80), fill=YEL, anchor='mm')
            hakase(dr, 540, 1330, 0.75, 'think', t)
        elif t < T_HOOK + n_it * T_ITEM:
            i = int((t - T_HOOK) // T_ITEM); it = items[i]; lt = t - T_HOOK - i * T_ITEM
            k = back(lt / 0.25)
            def head(d, w, h):
                d.ellipse((w / 2 - 70, 20, w / 2 + 70, 160), fill=YEL)
                d.text((w / 2, 90), str(i + 1), font=font(88), fill=BG, anchor='mm')
                text_block(d, it['title'], w / 2, 270, 104, WHITE)
            pop_layer(im, head, (0, 260, W, 700), k)
            dr.rounded_rectangle((70, 740, W - 70, 1260), radius=40, fill=PANEL)
            if it.get('chat'):
                for j, b in enumerate(it['chat']):
                    st = 0.5 + j * 0.9
                    if lt < st: continue
                    a = int(255 * ease((lt - st) / 0.25))
                    chat_bubble(dr, b['side'], b['text'], 840 + j * 200, a, b.get('hl'), b.get('ng'))
            elif it.get('thought'):
                th = it['thought']
                hakase(dr, 250, 1080, 0.6, 'think' if lt < 2.4 else 'happy', t)
                fs = fit(dr, [th['before'], th['after']], 60, 560); f = font(fs)
                dr.rounded_rectangle((420, 820, 1010, 950), radius=55, fill=BUBL)
                dr.text((715, 885), th['before'], font=f, fill=WHITE, anchor='mm')
                if lt >= 1.6:
                    dr.line((450, 885, 980, 885), fill=CORAL, width=10)
                if lt >= 2.4:
                    a = int(255 * ease((lt - 2.4) / 0.3))
                    dr.rounded_rectangle((420, 1030, 1010, 1160), radius=55, fill=YEL + (a,))
                    dr.text((715, 1095), th['after'], font=f, fill=BG + (a,), anchor='mm')
            if lt >= 2.6:
                a = int(255 * ease((lt - 2.6) / 0.3))
                text_block(dr, it['proof'].replace('｜', '\n'), W / 2, 1360, 42, GRAY + (a,), maxw=940)
        else:  # 締め：保存とフォローの理由
            lt = t - T_HOOK - n_it * T_ITEM
            text_block(dr, c.get('end', '保存して、明日1つ試してみて'), W / 2, 480, 84, WHITE)
            for i, it in enumerate(items):
                dr.text((170, 680 + i * 110), f"{i + 1}. {it['title'].replace(chr(10), '')}", font=font(56), fill=YEL)
            text_block(dr, 'フォローすると毎日1つ\n使える心理学が届きます', W / 2, 1120, 66, WHITE)
            dr.rounded_rectangle((W / 2 - 300, 1250, W / 2 + 300, 1350), radius=50, fill=YEL)
            dr.text((W / 2, 1300), HANDLE, font=font(56), fill=BG, anchor='mm')
            hakase(dr, 900, 1500, 0.5, 'happy', t)
        return im.convert('RGB')

    n = int(DUR * FPS)
    for i in range(n):
        frame(i / FPS).save(f'{tmp}/{i:04d}.png')
    bgm = f'{tmp}/bgm.wav'; make_pop_bgm(DUR, bgm, seed=zlib.crc32(out.encode()))
    b = read_wav(bgm) * 0.6
    ev = [('swish', T_HOOK + i * T_ITEM) for i in range(n_it)] + [('pop', T_HOOK + i * T_ITEM + 0.5 + j * 0.9) for i in range(n_it) for j in range(3)] + [('chime', DUR - T_END)]
    sfx = sfx_track(ev, DUR); m = min(len(b), len(sfx)); mix = b[:m] + SFX_GAIN * sfx[:m]
    wav = f'{tmp}/mix.wav'; write_wav(wav, mix / max(1.0, np.abs(mix).max() / 0.95))
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', f'{tmp}/%04d.png', '-i', wav, '-shortest',
                    '-c:v', 'libx264', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-crf', '20', '-movflags', '+faststart',
                    '-af', 'loudnorm=I=-15:TP=-1.5:LRA=11', '-ar', '44100', '-c:a', 'aac', '-b:a', '160k', out], check=True)
    frame(0.5).save(out.replace('.mp4', '_cover.jpg'), quality=92)
    picks = [0.5] + [T_HOOK + i * T_ITEM + 3.4 for i in range(n_it)] + [DUR - 1.0]
    sheet = Image.new('RGB', (len(picks) * 270, 480))
    for j, p in enumerate(picks):
        sheet.paste(Image.open(f'{tmp}/{min(int(p * FPS), n - 1):04d}.png').resize((270, 480)), (j * 270, 0))
    sheet.save(out.replace('.mp4', '_preview.jpg'), quality=85)
    shutil.rmtree(tmp, ignore_errors=True)
    return DUR
