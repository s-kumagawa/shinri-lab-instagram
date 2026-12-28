"""「もしも」型 v3（type: "whatif3d"）：3Dの場面素材（tools/scene3d.py で描いた静止画）に、2Dの動きを重ねる。
参考動画の分析（reports/benchmark-whatif-2026-12-11.md）に合わせた作り：
- ずっと出ている計器：左上に「目覚ましの音 60dB」（数字が上がる）、右上に目的「ミナ：まだ寝てる（赤）→ 起きた！（緑）」
- 1〜3秒ごとのカット、カメラの寄り・パン・ゆれ、衝撃の輪、破片、白い光、叫び声（音の文字）がだんだん大きくなる
- 字幕は2段（上：出来事、下：小さく根拠）。ナレーション（VOICEVOX）
- 最後に根拠の説明と「※実際に〜ことはありません」、コメントで答えたくなる問い

content = {"title": "...", "hud": {"label": "目覚ましの音", "unit": "dB", "goal": "ミナ", "off": "まだ寝てる", "on": "起きた！"},
  "narrator": "takumi",
  "shots": [{"r": {"scene": "bedroom", "cam": "bed"}, "dur": 2.0, "zoom": [1.0, 1.1], "pan": [[0.5, 0.5], [0.5, 0.45]],
             "shake": 0, "ring": [0.6, 0.45], "debris": "glass", "flash": false, "callout": "ジリリリ！",
             "sub": "出来事", "small": "根拠", "say": "ナレーション", "who": "narrator", "value": 60, "step": "1回目", "goal": false}, ...],
  "end": {"facts": ["...", "..."], "note": "※...", "ask": "何回目で起きる？\\nコメントで教えて"}}"""
import os, sys, math, random, shutil, subprocess, zlib, json, hashlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(__file__))
from design import font, HANDLE
from quiz_reel import write_wav, back, ease

W, H, FPS, SR = 1080, 1920, 30, 44100
INK = (20, 20, 28); YEL = (255, 214, 64); RED = (255, 84, 84); GREEN = (80, 220, 120); WHITE = (255, 255, 255)
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.cache3d')


def plate(r):
    """3Dの場面を描く（同じ指定ならキャッシュを使う）"""
    os.makedirs(CACHE, exist_ok=True)
    import scene3d
    key = hashlib.md5((json.dumps(r, sort_keys=True) + (f'|v{scene3d.VERSION}' if scene3d.VERSION > 1 else '')).encode()).hexdigest()[:12]
    path = f'{CACHE}/{key}.png'
    if not os.path.exists(path):
        import scene3d
        scene3d.render(r, path)
    return Image.open(path).convert('RGB').resize((W, H), Image.LANCZOS)


def plate_anim(r, dur):
    """3Dのアニメカット（r に "anim" があるとき）。12fps の連番をキャッシュして、ファイルのリストを返す"""
    import scene3d
    key = hashlib.md5((json.dumps(r, sort_keys=True) + f'|{dur:.1f}|v{scene3d.VERSION}').encode()).hexdigest()[:12]
    d = f'{CACHE}/anim_{key}'
    if not os.path.exists(f'{d}/done'):
        import scene3d
        files = scene3d.render_anim(r, round(dur, 1), d, fps=24 if r.get('pixel') or r.get('style') == 'real' else 12)   # ドット絵風は軽いので 24fps
        open(f'{d}/done', 'w').write(str(len(files)))
    n = int(open(f'{d}/done').read())
    return [f'{d}/f{i:03d}.png' for i in range(n)]


_FR = {}


def track_of(pl, lt, d_):
    """そのコマでの物の画面上の位置 {名前: (x, y)}（px）"""
    if not isinstance(pl, list) or not pl: return {}
    d = os.path.dirname(pl[0]); tf = f'{d}/track.json'
    if tf not in _FR.get('_tracks', {}):
        _FR.setdefault('_tracks', {})[tf] = json.load(open(tf)) if os.path.exists(tf) else []
    tr = _FR['_tracks'][tf]
    if not tr: return {}
    i = min(len(tr) - 1, int(lt / d_ * len(tr)))
    return {k: (v[0] * W, v[1] * H) for k, v in tr[i].items()}


def at_xy(at, pos):
    if isinstance(at, (list, tuple)): return (at[0] * W, at[1] * H)
    return pos.get(at)


def labels(d, sh, lt, pos):
    """物の横に名前（引き出し線つき）。話している物を画面で指す（2026-12-21 オーナー：場面と話がつながっていない）"""
    for j, lb in enumerate(sh.get('labels', [])):
        p = at_xy(lb['at'], pos); t0 = lb.get('t', 0.3 + 0.25 * j)
        if p is None or lt < t0: continue
        k = back(min(1, (lt - t0) / 0.3)); x, y = p
        dx, dy = {'r': (1, -0.6), 'l': (-1, -0.6), 'u': (0.25, -1), 'd': (0.25, 1)}[lb.get('side', 'r')]; L = lb.get('dist', 170)
        tx, ty = x + dx * L * k, y + dy * L * k
        d.ellipse((x - 11, y - 11, x + 11, y + 11), fill=YEL, outline=INK, width=4)
        d.line((x, y, tx, ty), fill=INK, width=9); d.line((x, y, tx, ty), fill=YEL, width=4)
        f = font(int(fitf(d, lb['text'], 46, 520) * (0.6 + 0.4 * k))); tw = d.textlength(lb['text'], font=f)
        bx0 = tx - (tw + 36 if dx < 0 else 0) if lb.get('side', 'r') in ('r', 'l') else tx - tw / 2 - 18
        bx0 = max(16, min(W - tw - 52, bx0))
        d.rounded_rectangle((bx0, ty - 36, bx0 + tw + 36, ty + 36), radius=18, fill=WHITE, outline=INK, width=5)
        d.text((bx0 + 18, ty), lb['text'], font=f, fill=INK, anchor='lm')


def fx(d, sh, lt, pos, t):
    """話に合わせた効果：pollen（花粉）/ cross（バツ）/ wind（風）/ sparkle（きらり）/ circle（点線の円）/ arrow（下向き矢印）"""
    rnd = random.Random(7)
    for e in sh.get('fx', []):
        p = at_xy(e.get('at', [0.5, 0.5]), pos); t0 = e.get('t', 0.2)
        if p is None or lt < t0: continue
        x, y = p; k = min(1, (lt - t0) / 0.35); ty_ = e['type']
        if ty_ == 'pollen':
            for i in range(26):
                a = rnd.uniform(0, 6.28) + lt * rnd.uniform(0.5, 1.5); r = rnd.uniform(20, e.get('r', 160)); yy = y + r * math.sin(a) * 0.6 - (lt * 30 % 60)
                d.ellipse((x + r * math.cos(a) - 7, yy - 7, x + r * math.cos(a) + 7, yy + 7), fill=(255, 220, 60), outline=(200, 150, 20))
        elif ty_ == 'cross':
            r = e.get('r', 90) * back(k); w_ = 22
            for sx in (-1, 1):
                d.line((x - r, y - r * sx, x + r, y + r * sx), fill=INK, width=w_ + 10); d.line((x - r, y - r * sx, x + r, y + r * sx), fill=RED, width=w_)
        elif ty_ == 'wind':
            for i in range(9):
                yy = 300 + i * 150 + 30 * math.sin(i); xx = (lt * 900 + i * 260) % (W + 600) - 300; L = 260
                d.line((xx, yy, xx + L, yy), fill=(255, 255, 255, 190), width=7); d.arc((xx + L - 40, yy - 50, xx + L + 40, yy), 90, 300, fill=(255, 255, 255, 190), width=7)
        elif ty_ == 'sparkle':
            for i in range(6):
                a = i * 1.047 + lt * 2; r = e.get('r', 110) * k; sx, sy = x + r * math.cos(a), y + r * math.sin(a); z = 16 + 8 * math.sin(lt * 9 + i)
                d.polygon([(sx, sy - z), (sx + z / 3, sy), (sx, sy + z), (sx - z / 3, sy)], fill=YEL); d.polygon([(sx - z, sy), (sx, sy + z / 3), (sx + z, sy), (sx, sy - z / 3)], fill=YEL)
        elif ty_ == 'circle':
            r = e.get('r', 300); n = 40
            for i in range(int(n * k)):
                if i % 2: continue
                a0, a1 = i / n * 360, (i + 1) / n * 360; d.arc((x - r, y - r * e.get('flat', 1.0), x + r, y + r * e.get('flat', 1.0)), a0, a1, fill=YEL, width=9)
        elif ty_ == 'route':  # 道のり：点を順に点線でつなぎ、色の丸を置く（地図の上で「ここからここまで」）
            pts = [at_xy(n, pos) for n in e['pts']]; cols = e.get('cols', [YEL] * len(pts))
            if any(q is None for q in pts): continue
            prog = min(len(pts) - 1, (lt - t0) / e.get('per', 0.5))
            for i in range(len(pts) - 1):
                f_ = max(0, min(1, prog - i))
                if f_ <= 0: break
                (x0, y0), (x1, y1) = pts[i], pts[i + 1]; L = math.hypot(x1 - x0, y1 - y0) or 1; n = int(L / 28)
                for j in range(0, int(n * f_), 2):
                    u0, u1 = j / n, min((j + 1) / n, f_)
                    d.line((x0 + (x1 - x0) * u0, y0 + (y1 - y0) * u0, x0 + (x1 - x0) * u1, y0 + (y1 - y0) * u1), fill=YEL, width=10)
            for i, (q, c) in enumerate(zip(pts, cols)):
                if prog < i - 0.05: break
                r = 26; d.ellipse((q[0] - r, q[1] - r, q[0] + r, q[1] + r), fill=tuple(c), outline=INK, width=6)
        elif ty_ == 'arrow':
            yy = y - 140 - 20 * math.sin(lt * 6)
            d.polygon([(x, yy + 90), (x - 40, yy + 30), (x - 15, yy + 30), (x - 15, yy - 30), (x + 15, yy - 30), (x + 15, yy + 30), (x + 40, yy + 30)], fill=YEL, outline=INK, width=5)


def frame_of(pl, lt, d_):
    """静止画ならそのまま、連番なら経過時間に合う1枚（同じ絵は使い回す）"""
    if not isinstance(pl, list): return pl
    p = pl[min(len(pl) - 1, int(lt / d_ * len(pl)))]
    if p not in _FR:
        _FR.clear(); _FR[p] = Image.open(p).convert('RGB').resize((W, H), Image.LANCZOS)
    return _FR[p]


_VIG = None


def grade(im):
    """周辺を少し暗く＋暖かい色に（映画っぽく）"""
    global _VIG
    if _VIG is None:
        yy, xx = np.mgrid[0:H, 0:W]; d = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.7)) ** 2)
        _VIG = np.clip(1.0 - 0.55 * np.clip(d - 0.35, 0, 1) ** 1.5, 0, 1)[..., None]
    a = np.asarray(im, dtype=np.float32)
    a = a * _VIG; a[..., 0] *= 1.04; a[..., 2] *= 0.96
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


PIX = {'on': False}


def camera(im, z, px, py, shake, t):
    if shake > 0.5:
        r = random.Random(int(t * 60)); px += r.uniform(-shake, shake) / W; py += r.uniform(-shake, shake) / H; z = max(z, 1 + shake / 350)
    w, h = W / z, H / z; cx = min(max(px * W, w / 2), W - w / 2); cy = min(max(py * H, h / 2), H - h / 2)
    if abs(z - 1) < 0.002: return im
    return im.crop((int(cx - w / 2), int(cy - h / 2), int(cx + w / 2), int(cy + h / 2))).resize((W, H), Image.NEAREST if PIX['on'] else Image.BILINEAR)


def rings(d, x, y, lt, power):
    if lt > 1.3: return
    k = lt / 1.3
    for i in range(3 + power // 2):
        rr = (120 + 160 * power) * k + i * 70
        d.ellipse((x - rr, y - rr * 0.85, x + rr, y + rr * 0.85), outline=(255, 255, 255, int(220 * (1 - k))), width=8 + power)


def debris(d, lt, kind, seed, n=40):
    rnd = random.Random(seed)
    for _ in range(n):
        x0, y0 = rnd.uniform(0, W), rnd.uniform(300, 1200); vx, vy = rnd.uniform(-700, 700), rnd.uniform(-1000, -100)
        x = x0 + vx * lt; y = y0 + vy * lt + 1400 * lt * lt
        if y > H: continue
        a = rnd.uniform(0, 6.3) + lt * rnd.uniform(-9, 9); s = rnd.uniform(12, 30)
        if kind == 'glass':
            d.polygon([(x + math.cos(a + q) * s, y + math.sin(a + q) * s) for q in (0, 2.2, 4.1)], fill=(215, 238, 255, 220), outline=(255, 255, 255))
        else:
            d.polygon([(x + math.cos(a + q) * s, y + math.sin(a + q) * s * 0.7) for q in (0.6, 2.5, 3.7, 5.6)], fill=(250, 250, 245, 235))


def fitf(d, text, size, maxw, bold=True):
    """幅に収まるまで文字を小さくする"""
    while size > 18 and d.textlength(text, font=font(size, bold)) > maxw: size -= 2
    return size


def hud(d, c, sh, lt, prev_val, title_k):
    h = c.get('hud') or {}
    show = h.get('show', True) and h.get('label')  # 2026-12-21 オーナー：左上・右上の文字はいらない → "hud": {"show": false}
    # 左上：計器
    if show: d.text((50, 70), h['label'], font=font(34), fill=WHITE, stroke_width=4, stroke_fill=INK)
    v = sh.get('value'); pv = prev_val if prev_val is not None else v
    if show and v is not None:
        k = ease(min(1, lt / 0.4)); val = pv + (v - pv) * k
        shown = f'{val:.1f}' if (float(v) != int(v) and v < 100) else f'{int(round(val)):,}'
        hot = v >= h.get('hot', 160)
        fs = fitf(d, shown, 96, 560)  # 右上の目的表示とぶつからない幅
        d.text((48, 108 + (96 - fs)), shown, font=font(fs), fill=RED if hot else YEL, stroke_width=7, stroke_fill=INK)
        tw = d.textlength(shown, font=font(fs))
        d.text((60 + tw, 166), sh.get('unit', h.get('unit', 'dB')), font=font(40), fill=WHITE, stroke_width=4, stroke_fill=INK)
        if sh.get('step'): d.text((52, 232), sh['step'], font=font(34), fill=WHITE, stroke_width=4, stroke_fill=INK)
    # 右上：目的
    if show and h.get('goal'):
        d.text((W - 50, 70), h['goal'], font=font(34), fill=WHITE, anchor='ra', stroke_width=4, stroke_fill=INK)
        on = sh.get('goal', False)
        d.text((W - 48, 112), h['on'] if on else h['off'], font=font(58), fill=GREEN if on else RED, anchor='ra', stroke_width=6, stroke_fill=INK)
    # お題（最初は大きく）
    if title_k > 0:
        lines = c['title'].split('\n'); a = int(255 * title_k)
        y0 = 420
        d.rounded_rectangle((60, y0 - 30, W - 60, y0 + len(lines) * 96 + 10), radius=36, fill=(15, 15, 22, int(200 * title_k)))
        for i, ln in enumerate(lines):
            d.text((W / 2, y0 + 30 + i * 96), ln, font=font(74), fill=(YEL if i == len(lines) - 1 else WHITE) + (a,), anchor='mm')


def subtitle(d, sh, lt):
    if not sh.get('sub') or lt < 0.15: return
    y = 1500
    lines = sh['sub'].split('\n')
    for i, ln in enumerate(lines):
        d.text((W / 2, y + i * 78), ln, font=font(fitf(d, ln, 62, W - 80)), fill=WHITE, anchor='mm', stroke_width=8, stroke_fill=INK)
    if sh.get('small') and lt > 0.4:
        for i, ln in enumerate(sh['small'].split('\n')):
            d.text((W / 2, y + len(lines) * 78 + 20 + i * 50), ln, font=font(fitf(d, ln, 38, W - 80)), fill=(235, 235, 240), anchor='mm', stroke_width=5, stroke_fill=INK)


def callout(d, sh, lt, t):
    txt = sh.get('callout')
    if not txt or lt > sh['dur'] - 0.1: return
    p = sh.get('power', 2); k = back(min(1, lt / 0.18))
    r = random.Random(int(t * 30)); jx, jy = r.uniform(-1, 1) * p * 2, r.uniform(-1, 1) * p * 2
    fs = int((70 + 14 * p) * k)
    if fs < 8: return
    x, y = sh.get('callout_at', (0.5, 0.36)); x *= W; y *= H
    d.text((x + jx, y + jy), txt, font=font(fs), fill=YEL, anchor='mm', stroke_width=max(6, fs // 9), stroke_fill=INK)


# ---------------- 音 ----------------
def alarm_sound(level, dur, rnd):
    n = int(SR * dur); t = np.arange(n) / SR
    am = (np.sin(2 * np.pi * 16 * t) > 0).astype(float) * 0.8 + 0.2
    s = (np.sign(np.sin(2 * np.pi * 1050 * t)) * 0.5 + np.sin(2 * np.pi * 2100 * t) * 0.3) * am
    env = np.minimum(1, t / 0.02) * np.minimum(1, (dur - t) / 0.05)
    g = min(0.9, 0.05 * (1.45 ** level)); drive = 1 + level * 0.9
    out = np.tanh(s * env * drive) / np.tanh(drive) * g
    if level >= 4: out += np.sin(2 * np.pi * 45 * t) * np.exp(-t * 2.5) * min(0.6, 0.08 * (level - 3))
    if level >= 6: out += rnd.standard_normal(n) * np.exp(-t * 3) * min(0.4, 0.05 * (level - 5))
    return out


def gust_sound(level, dur, rnd):
    """くしゃみ・風の音（ノイズ。段階が上がるほど低く太く・大きく）"""
    n = int(SR * dur); t = np.arange(n) / SR; x = rnd.standard_normal(n)
    k = max(2, int(3 + level * 4)); y = np.convolve(x, np.ones(k) / k, mode='same')
    env = np.minimum(1, t / 0.03) * np.exp(-t * (4.0 - min(3.0, level * 0.35)))
    g = min(0.9, 0.12 * (1.35 ** level)); y = y / max(1e-6, np.abs(y).max()) * env
    out = np.tanh(y * (1 + level)) / np.tanh(1 + level) * g
    if level >= 4: out += np.sin(2 * np.pi * 40 * t) * np.exp(-t * 2.5) * min(0.5, 0.07 * (level - 3))
    return out


def ding_sound(level, rnd):
    """通知音（ピロン♪）。段階が上がるほど大きく・歪む"""
    n = int(SR * 0.7); t = np.arange(n) / SR
    s = np.where(t < 0.12, np.sin(2 * np.pi * 1320 * t), np.sin(2 * np.pi * 1760 * t)) * np.exp(-((t % 0.12 if False else t) * 4))
    s += 0.3 * np.sin(2 * np.pi * 3520 * t) * np.exp(-t * 6)
    g = min(0.9, 0.06 * (1.45 ** level)); drive = 1 + level * 0.9
    out = np.tanh(s * drive) / np.tanh(drive) * g
    if level >= 4: out += np.sin(2 * np.pi * 45 * t) * np.exp(-t * 2.5) * min(0.6, 0.08 * (level - 3))
    if level >= 6: out += rnd.standard_normal(n) * np.exp(-t * 3) * min(0.4, 0.05 * (level - 5))
    return out


def click(rnd):
    n = int(SR * 0.05); t = np.arange(n) / SR
    return rnd.standard_normal(n) * np.exp(-t * 120) * 0.4


def whoosh(rnd, dur=0.3):
    n = int(SR * dur); t = np.arange(n) / SR; x = np.convolve(rnd.standard_normal(n), np.ones(25) / 25, mode='same')
    return x / np.abs(x).max() * np.sin(np.pi * t / dur) ** 2 * 0.2


# ---------------- 本体 ----------------
def whatif3d_reel(c, out, tmp):
    global FPS
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    PIX['on'] = bool(c.get('pixel')); FPS = 24 if PIX['on'] or c.get('style') == 'real' else 30   # ドット絵風（2026-12-27 オーナー）：3Dは 24fps、2Dの寄りはぼかさない
    import tts
    shots = c['shots']
    # 声
    clips = {}
    for i, sh in enumerate(shots):
        if sh.get('say'):
            x = tts.synth(sh['say'], sh.get('who', c.get('narrator', 'takumi'))); clips[i] = x / max(1e-6, np.abs(x).max()) * 0.85
    endc = c.get('end', {})
    c['_credits'] = list(tts.CREDITS)
    # 長さ
    times, t0 = [], 0.0
    for i, sh in enumerate(shots):
        d_ = max(sh.get('dur', 1.8), 0.25 + len(clips.get(i, [])) / SR + 0.3)
        sh['dur'] = d_; times.append((t0, d_)); t0 += d_
    T_END = t0; END = 4.2; DUR = T_END + END
    TITLE_T = c.get('title_secs') or (times[0][1] + 0.2)
    for sh in shots:  # 動画全体のテイスト（例 "lowline"）を各場面に
        if c.get('style'): sh['r'].setdefault('style', c['style'])
        if c.get('pixel'): sh['r'].setdefault('pixel', True); sh['r'].setdefault('detail', True); sh.setdefault('zoom', [1.0, 1.0])   # 動きは3Dのカメラでつける
        if c.get('style') and not sh['r'].get('anim'): sh['r']['anim'] = {'auto': 14}  # ローポリ（軽い）なら全カットを動かす（オーナー 12/21）
    if c.get('style') == 'real':  # 動きは3Dのカメラでつける（2Dの寄りで絵をぼかさない）
        for sh in shots: sh['zoom'] = [1.0, 1.0]
    plates = [plate_anim(sh['r'], times[i][1]) if sh['r'].get('anim') else plate(sh['r']) for i, sh in enumerate(shots)]
    nfr = int(DUR * FPS)
    for fi in range(nfr):
        t = fi / FPS
        if t < T_END:
            i = max(k for k, (s0, _) in enumerate(times) if s0 <= t); s0, d_ = times[i]; lt = t - s0; sh = shots[i]
            z0, z1 = sh.get('zoom', [1.0, 1.08]); (px0, py0), (px1, py1) = sh.get('pan', [[0.5, 0.5], [0.5, 0.5]])
            k = ease(lt / d_)
            hit = max(0.0, 1 - lt / 0.7)
            im = camera(frame_of(plates[i], lt, d_), z0 + (z1 - z0) * k + 0.05 * hit * hit * (1 if sh.get('shake') else 0), px0 + (px1 - px0) * k, py0 + (py1 - py0) * k,
                        sh.get('shake', 0) * hit, t)
            im = grade(im).convert('RGBA'); d = ImageDraw.Draw(im, 'RGBA')
            if sh.get('ring'): rings(d, sh['ring'][0] * W, sh['ring'][1] * H, lt, sh.get('power', 2))
            if sh.get('debris'): debris(d, lt, sh['debris'], i)
            if sh.get('flash') and lt < 0.5: d.rectangle((0, 0, W, H), fill=(255, 255, 255, int(255 * (1 - lt / 0.5))))
            pos = track_of(plates[i], lt, d_)
            fx(d, sh, lt, pos, t); labels(d, sh, lt, pos)
            callout(d, sh, lt, t)
            u = lambda x: x.get('unit', (c.get('hud') or {}).get('unit'))
            prev_val = shots[i - 1].get('value') if i > 0 and u(shots[i - 1]) == u(sh) else None  # 単位が変わるときは数字を流さない
            title_k = 1.0 if t < TITLE_T - 0.3 else max(0.0, (TITLE_T - t) / 0.3)
            hud(d, c, sh, lt, prev_val, title_k)
            subtitle(d, sh, lt)
        else:  # 最後：根拠の説明と問い
            lt = t - T_END
            im = Image.new('RGBA', (W, H), (12, 12, 18, 255)); d = ImageDraw.Draw(im, 'RGBA'); a = int(255 * min(1, lt / 0.4))
            lines = c['title'].split('\n')
            for j, ln in enumerate(lines):
                d.text((W / 2, 400 + j * 90), ln, font=font(70), fill=(YEL if j == len(lines) - 1 else WHITE) + (a,), anchor='mm')
            for j, ln in enumerate(endc.get('facts', [])):
                d.text((W / 2, 400 + len(lines) * 90 + 60 + j * 62), ln, font=font(fitf(d, ln, 40, W - 90)), fill=(230, 230, 236, a), anchor='mm')
            if endc.get('note'): d.text((W / 2, 400 + len(lines) * 90 + 80 + len(endc.get('facts', [])) * 62), endc['note'], font=font(30, False), fill=(170, 170, 180, a), anchor='mm')
            if lt > 0.8:
                k = back(min(1, (lt - 0.8) / 0.3))
                for j, ln in enumerate(endc.get('ask', '').split('\n')):
                    d.text((W / 2, 1150 + j * 100), ln, font=font(int(fitf(d, ln, 72, W - 80) * (0.7 + 0.3 * k))), fill=YEL if j == 0 else WHITE, anchor='mm')
                d.rounded_rectangle((W / 2 - 250, 1380, W / 2 + 250, 1460), radius=40, fill=YEL)
                d.text((W / 2, 1420), HANDLE, font=font(46), fill=INK, anchor='mm')
            feet = ['出典：' + c.get('ref', '')] + (['音声：' + '／'.join('VOICEVOX:' + x for x in c['_credits'])] if c['_credits'] else [])
            for j, ln in enumerate(feet):  # 出典と音声のクレジットは別の行に（はみ出さないよう縮める）
                fs = 26
                while fs > 16 and d.textlength(ln, font=font(fs, False)) > W - 80: fs -= 1
                d.text((W / 2, 1770 + j * 40), ln, font=font(fs, False), fill=(170, 170, 180, a), anchor='mm')
        im.convert('RGB').save(f'{tmp}/{fi:04d}.jpg', quality=93)
    # 音
    rnd = np.random.default_rng(zlib.crc32(out.encode()))
    m = int(SR * (DUR + 0.5)); sfx = np.zeros(m); voice = np.zeros(m)
    def add(buf, sig, at):
        a = int(at * SR); b = min(m, a + len(sig))
        if a < m and b > a: buf[a:b] += sig[:b - a]
    for i, (s0, d_) in enumerate(times):
        sh = shots[i]
        if sh.get('alarm') is not None: add(sfx, alarm_sound(sh['alarm'], min(d_, sh.get('alarm_len', 1.4)), rnd), s0)
        if sh.get('ding') is not None: add(sfx, ding_sound(sh['ding'], rnd), s0 + sh.get('ding_at', 0.0))
        if sh.get('gust') is not None: add(sfx, gust_sound(sh['gust'], min(d_, 1.6), rnd), s0 + sh.get('gust_at', 0.0))
        if sh.get('click'): add(sfx, click(rnd), s0 + sh['click'])
        if i > 0 and shots[i - 1]['r'].get('scene') != sh['r'].get('scene'): add(sfx, whoosh(rnd), max(0, s0 - 0.08))
        if i in clips: add(voice, clips[i], s0 + 0.25)
    duck = np.ones(m)
    for i in clips:
        a = int((times[i][0] + 0.25) * SR); duck[max(0, a - 2000):min(m, a + len(clips[i]) + 3000)] = 0.45
    duck = np.convolve(duck, np.ones(2205) / 2205, mode='same')
    tt = np.arange(m) / SR
    bed = (np.sin(2 * np.pi * 55 * tt) + 0.4 * np.sin(2 * np.pi * 82.5 * tt)) * 0.02 * (tt < T_END)
    mix = (sfx + bed) * duck + voice
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    wav = f'{tmp}/mix.wav'; write_wav(wav, mix / max(1.0, np.abs(mix).max() / 0.95))
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', f'{tmp}/%04d.jpg', '-i', wav, '-shortest',
                    '-c:v', 'libx264', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-crf', '23' if c.get('style') == 'real' else '20', '-r', '30', '-movflags', '+faststart',
                    '-af', 'loudnorm=I=-14:TP=-1.0:LRA=14', '-ar', '44100', '-c:a', 'aac', '-b:a', '160k', out], check=True)
    Image.open(f'{tmp}/{int(1.0 * FPS):04d}.jpg').save(out.replace('.mp4', '_cover.jpg'), quality=92)
    picks = [s0 + min(1.0, d_ * 0.6) for s0, d_ in times] + [DUR - 0.5]
    cols = 10; rows = (len(picks) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * 216, rows * 384))
    for j, p in enumerate(picks):
        sheet.paste(Image.open(f'{tmp}/{min(int(p * FPS), nfr - 1):04d}.jpg').resize((216, 384)), ((j % cols) * 216, (j // cols) * 384))
    sheet.save(out.replace('.mp4', '_preview.jpg'), quality=85)
    shutil.rmtree(tmp, ignore_errors=True)
    return DUR
