"""「もしも」エスカレーション型リール（type: "whatif"）。
日常のちょっとしたこと（ため息など）が「毎回100倍」になっていき、本物の数値（dB など）と身近なたとえで
どこまで行くと何が起きるかを見せる。1コマ目からお題を表示し、段階ごとに画面のゆれ・周りの反応・音が大きくなる。
最後は「何回目まで耐えられる？」とコメントで聞く。数値と出典はキャプションに必ず書く。

content = {"title": "もしも「ため息」が\\n毎回100倍になったら", "no": 1, "ref": "全国環境研協議会「騒音の目安」ほか",
  "bg": "office", "who": "mina", "action": "はぁ…",
  "steps": [{"label": "1回目", "value": "40dB", "note": "図書館くらいの静かさ", "voice": "40デシベル。図書館くらいじゃ"}, ...],
  "climax": {"value": "200dB", "note": "空気の限界（194dB）を超えて\\nため息が衝撃波に", "voice": "..."},
  "end": "何回目まで耐えられる？\\nコメントで教えて"}
段階の level は並び順（0から）。後ろほど激しくなる（3〜：周りが驚く、4〜：紙が飛ぶ・人が傾く、5〜：窓が割れる・人が倒れる、6〜：人が吹き飛ぶ）。"""
import os, sys, math, random, shutil, subprocess, zlib
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(__file__))
from design import font, HANDLE
from quiz_reel import write_wav, back, ease
from story_reel import background, place, telop, W, H, FPS, INK, YEL, CORAL, WHITE
from chara_flat import draw_chara

SR = 44100
SHAKE = [0, 0, 3, 8, 16, 28, 44, 64, 90]


def step_times(c, clips):
    """各段階の開始時刻と長さ（声の長さに合わせて伸びる）"""
    t, out = 0.0, []
    for i, st in enumerate(c['steps'] + [c['climax']]):
        base = 1.7 if i < len(c['steps']) else 3.0
        v = len(clips.get(i, [])) / SR
        d = max(base, 0.75 + v + 0.25)
        if i == 0 and '_title_len' in c: d = max(d, c['_title_len'] + 0.5)  # お題の読み上げが終わるまで1回目を見せる
        out.append((t, d)); t += d
    return out, t


def crack(d, cx, cy, r, seed, a):
    rnd = random.Random(seed)
    for _ in range(9):
        ang = rnd.uniform(0, 2 * math.pi); x, y = cx, cy
        for _ in range(4):
            ang += rnd.uniform(-0.5, 0.5); L = r * rnd.uniform(0.2, 0.4)
            nx, ny = x + math.cos(ang) * L, y + math.sin(ang) * L
            d.line((x, y, nx, ny), fill=(255, 255, 255, a), width=5); x, y = nx, ny


def frame(c, times, T_END, t, level_of):
    bg = background(c.get('bg', 'office')).copy(); d = ImageDraw.Draw(bg, 'RGBA')
    n = len(c['steps'])
    idx = max(i for i, (s0, _) in enumerate(times) if s0 <= t) if t < T_END else len(times) - 1
    s0, dur = times[idx]; lt = t - s0; L = idx  # 段階 = 激しさ
    climax = idx == n
    hit = max(0.0, 1 - lt / 0.9)  # ため息の瞬間からの減衰
    # 背景の被害（段階が上がるほど残る）
    if L >= 5:
        for k, (cx, cy) in enumerate(((300, 470), (760, 400), (900, 620))[:L - 4]):
            crack(d, cx, cy, 220, k, 230)
    # 周りの人（その他大勢）
    rnd = random.Random(idx * 7)
    extras = [(120, 820, 0.44), (960, 820, 0.44), (290, 860, 0.5), (790, 860, 0.5)]
    for j, (ex, ey, sc) in enumerate(extras):
        side = -1 if ex < 540 else 1
        y_, s_ = place(ey, sc)
        pose, mood, tilt, dx = 'down', 'normal', 0, 0
        if L >= 2 and lt > 0.15: pose, mood = 'hands_face', 'wow'
        if L >= 4: tilt = -side * min(25, 8 + 30 * (1 - hit)) * min(1, lt / 0.3)
        if L >= 5: tilt = -side * min(80, 20 + 70 * min(1, lt / 0.4)); pose = 'cheer'
        if L >= 6:
            fly = min(1.0, lt / 0.6); dx = side * fly * 700; y_ -= fly * 300; tilt = -side * fly * 200
        if abs(dx) > 650: continue
        draw_chara(bg, 'extra', ex + dx, y_, s_, mood, t, False, tilt=tilt, pose=pose, flip=ex > 540)
    # 紙が舞う
    if L >= 4:
        for k in range(10 + 6 * (L - 4)):
            px = (k * 137 + lt * 600 * (1 if k % 2 else -1)) % W; py = (k * 251 - lt * 900) % 1300
            d.rectangle((px, py, px + 34, py + 44), fill=(255, 255, 255, 230))
    # 主人公（ため息をつく）
    who = c.get('who', 'mina'); y_, s_ = place(900, 0.86)
    sigh = 0 < lt < 0.7
    draw_chara(bg, who, 540, y_, s_, 'sad' if not climax else 'wow', t, False, pose='down' if not climax else 'hands_face', jump=0.0)
    # 音の輪（ため息の大きさ）
    if lt < 1.1:
        k = lt / 1.1; base_r = 60 + 90 * L
        for r_i in range(min(1 + L, 6)):
            rr = base_r * k + r_i * 60
            a = int(220 * (1 - k))
            col = CORAL if L >= 4 else (255, 255, 255)
            d.ellipse((540 - rr, y_ - rr * 0.8, 540 + rr, y_ + rr * 0.8), outline=col + (a,), width=6 + 2 * L)
        if lt < 0.6:
            d.text((540 + 110, y_ - 120), c.get('action', 'はぁ…'), font=font(int(44 + 14 * L)), fill=WHITE, anchor='mm', stroke_width=6, stroke_fill=INK)
    # 画面のゆれ
    amp = SHAKE[min(L, len(SHAKE) - 1)] * hit
    if amp > 0.5:
        r2 = random.Random(int(t * 60))
        ox, oy = r2.uniform(-amp, amp), r2.uniform(-amp, amp)
        moved = Image.new('RGBA', (W, H), (0, 0, 0, 255)); moved.paste(bg, (int(ox), int(oy))); bg = moved
        d = ImageDraw.Draw(bg, 'RGBA')
    # クライマックス：白い光と衝撃波
    if climax:
        fl = max(0.0, 1 - lt / 0.8)
        if fl > 0: d.rectangle((0, 0, W, H), fill=(255, 255, 255, int(255 * fl)))
        rr = 200 + lt * 1400
        d.ellipse((540 - rr, y_ - rr, 540 + rr, y_ + rr), outline=(255, 240, 200, int(200 * max(0, 1 - lt / 1.5))), width=40)
    # お題（ずっと表示）
    d.rounded_rectangle((40, 110, W - 40, 330), radius=36, fill=(20, 20, 30, 225))
    tl = c['title'].split('\n')
    for i, ln in enumerate(tl):
        d.text((W / 2, 175 + i * 82), ln, font=font(66), fill=YEL if i == len(tl) - 1 else WHITE, anchor='mm')
    # 段階の数値
    st = c['steps'][idx] if not climax else c['climax']
    k = back(min(1, lt / 0.25))
    lab = st.get('label', '限界') if not climax else st.get('label', '最後')
    d.rounded_rectangle((W / 2 - 120, 370, W / 2 + 120, 440), radius=35, fill=CORAL)
    d.text((W / 2, 405), lab, font=font(44), fill=WHITE, anchor='mm')
    vs = int(160 * (0.6 + 0.4 * k)) if L < 5 else int(180 * (0.6 + 0.4 * k))
    d.text((W / 2, 560), st['value'], font=font(vs), fill=YEL if L < 5 else CORAL, anchor='mm', stroke_width=10, stroke_fill=INK)
    if lt > 0.25:
        nl = st['note'].split('\n')
        for i, ln in enumerate(nl):
            d.text((W / 2, 690 + i * 70), ln, font=font(56), fill=WHITE, anchor='mm', stroke_width=7, stroke_fill=INK)
    # 進み具合（段階のメーター）
    for i in range(n + 1):
        x = W / 2 - (n + 1) * 34 / 2 + i * 34 + 17
        d.ellipse((x - 11, 1560, x + 11, 1582), fill=(CORAL if i <= idx else (255, 255, 255)) + ((255,) if i <= idx else (150,)))
    return bg


def sigh_sound(level, rnd):
    """ため息の音（ノイズを声の帯域に絞り、段階ごとに大きく・歪ませる）"""
    n = int(SR * 0.75); t = np.arange(n) / SR
    x = rnd.standard_normal(n)
    # 簡単なバンドパス（移動平均の差）
    lo = np.convolve(x, np.ones(6) / 6, mode='same'); lo2 = np.convolve(x, np.ones(40) / 40, mode='same')
    s = lo - lo2
    env = np.minimum(1, t / 0.08) * np.exp(-t * 3.2)
    s = s * env; s = s / np.abs(s).max()
    g = [0.05, 0.1, 0.18, 0.3, 0.45, 0.6, 0.75, 0.85][min(level, 7)]
    drive = 1 + level * 1.5
    out = np.tanh(s * drive) / np.tanh(drive) * g
    if level >= 3:  # 低い衝撃音
        boom = np.sin(2 * np.pi * 55 * t * (1 - 0.3 * t)) * np.exp(-t * 4) * (0.15 * (level - 2))
        out += boom
    if level >= 5:  # ガラスが割れる音
        gl = rnd.standard_normal(n) * np.exp(-t * 6) * 0.25
        gl = gl - np.convolve(gl, np.ones(3) / 3, mode='same')
        out += gl
    return out


def whatif_reel(c, out, tmp):
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    import tts
    clips = {}
    tv = None
    if c.get('title_voice'):
        tv = tts.synth(c['title_voice'], c.get('narrator', 'hakase')); tv = tv / max(1e-6, np.abs(tv).max()) * 0.8
        c['_title_len'] = len(tv) / SR
    for i, st in enumerate(c['steps'] + [c['climax']]):
        if st.get('voice'):
            x = tts.synth(st['voice'], c.get('narrator', 'hakase')); clips[i] = x / max(1e-6, np.abs(x).max()) * 0.8
    times, T_END = step_times(c, clips)
    END = 2.6; DUR = T_END + END
    if c.get('end_voice'):
        ev = tts.synth(c['end_voice'], c.get('who', 'mina')); ev = ev / max(1e-6, np.abs(ev).max()) * 0.8
        END = max(END, 0.3 + len(ev) / SR + 0.5); DUR = T_END + END
    else:
        ev = None
    c['_credits'] = list(tts.CREDITS)
    nfr = int(DUR * FPS)
    for i in range(nfr):
        t = i / FPS
        if t < T_END:
            im = frame(c, times, T_END, t, None)
        else:
            im = frame(c, times, T_END, T_END - 0.01, None)
            lt = t - T_END; d = ImageDraw.Draw(im, 'RGBA')
            d.rectangle((0, 0, W, H), fill=(20, 20, 30, int(180 * min(1, lt / 0.3))))
            k = back(min(1, lt / 0.3))
            lines = c.get('end', '何回目まで耐えられる？\nコメントで教えて').split('\n')
            for j, ln in enumerate(lines):
                d.text((W / 2, 820 + j * 120), ln, font=font(int(84 * (0.7 + 0.3 * k))), fill=YEL if j == 0 else WHITE, anchor='mm')
            d.rounded_rectangle((W / 2 - 280, 1120, W / 2 + 280, 1210), radius=45, fill=YEL)
            d.text((W / 2, 1165), HANDLE, font=font(52), fill=INK, anchor='mm')
            foot = '出典：' + c.get('ref', '')
            if c['_credits']: foot += '\n音声：' + '／'.join('VOICEVOX:' + n for n in c['_credits'])
            for j, ln in enumerate(foot.split('\n')):
                d.text((W / 2, 1300 + j * 46), ln, font=font(30, False), fill=(230, 230, 240), anchor='mm')
        im.convert('RGB').save(f'{tmp}/{i:04d}.png')
    # 音
    rnd = np.random.default_rng(zlib.crc32(out.encode()))
    m = int(SR * (DUR + 0.5)); sfx = np.zeros(m); voice = np.zeros(m)
    def add(buf, sig, at):
        a = int(at * SR); b = min(m, a + len(sig))
        if a < m: buf[a:b] += sig[:b - a]
    for i, (s0, d_) in enumerate(times):
        lvl = i if i < len(c['steps']) else 7
        add(sfx, sigh_sound(lvl, rnd), s0)
        if i in clips: add(voice, clips[i], s0 + 0.75)
    if ev is not None: add(voice, ev, T_END + 0.3)
    if tv is not None: add(voice, tv, 0.05)
    # 緊張感の低い持続音（段階が上がるほど高く・大きく）
    tt = np.arange(m) / SR; lvl_t = np.interp(tt, [s for s, _ in times] + [T_END], list(range(len(times))) + [len(times)])
    drone = np.sin(2 * np.pi * (70 + 12 * lvl_t) * tt) * (0.02 + 0.012 * lvl_t) * (tt < T_END)
    duck = np.ones(m)
    for i, (s0, _) in enumerate(times):
        if i in clips:
            a = int((s0 + 0.7) * SR); b = min(m, a + len(clips[i]) + 4000); duck[a:b] = 0.35
    if ev is not None:
        a = int((T_END + 0.25) * SR); duck[a:a + len(ev) + 4000] = 0.35
    if tv is not None: duck[:len(tv) + 4000] = 0.35
    duck = np.convolve(duck, np.ones(2205) / 2205, mode='same')
    mix = (sfx + drone) * duck + voice
    mix = np.tanh(mix * 1.2) / np.tanh(1.2)
    wav = f'{tmp}/mix.wav'; write_wav(wav, mix / max(1.0, np.abs(mix).max() / 0.95))
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', f'{tmp}/%04d.png', '-i', wav, '-shortest',
                    '-c:v', 'libx264', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-crf', '20', '-movflags', '+faststart',
                    '-af', 'loudnorm=I=-14:TP=-1.0:LRA=18', '-ar', '44100', '-c:a', 'aac', '-b:a', '160k', out], check=True)
    Image.open(f'{tmp}/{int(times[min(3, len(times) - 1)][0] * FPS + 8):04d}.png').convert('RGB').save(out.replace('.mp4', '_cover.jpg'), quality=92)
    picks = [s0 + 0.5 for s0, _ in times] + [DUR - 0.5]
    sheet = Image.new('RGB', (len(picks) * 216, 384))
    for j, p in enumerate(picks):
        sheet.paste(Image.open(f'{tmp}/{min(int(p * FPS), nfr - 1):04d}.png').resize((216, 384)), (j * 216, 0))
    sheet.save(out.replace('.mp4', '_preview.jpg'), quality=85)
    shutil.rmtree(tmp, ignore_errors=True)
    return DUR
