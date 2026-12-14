"""投稿前の品質ゲート（設計書 v2.0「品質ゲート」の技術検査＋機械で見られる内容検査）。
  python3 tools/qa.py posts/<日付>_<slug>      → posts/.../qa.json を書き、不合格なら終了コード 1
合格しない動画は投稿しない（OPERATIONS.md）。判断できない項目は「保留」にし、オーナーの承認なしでは投稿しない。

技術：1080x1920・9:16・30fps・H.264/AAC、長さ（3〜90秒）、音量（-18〜-10 LUFS）、無音、黒い画面、壊れていないか
内容：キャプションに出典があるか、声を使ったら VOICEVOX のクレジットがあるか、過去の投稿と同じ動画でないか（ハッシュ）、
      誇張の言い回し（必ず・絶対・100%・〜だけで治る など）が無いか"""
import sys, os, json, subprocess, hashlib, re, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HYPE = ['必ず', '絶対に', '100%', '誰でも', '確実に', 'だけで治る', '科学的に証明された', '医学的に']


def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', path], capture_output=True, text=True)
    return json.loads(r.stdout or '{}')


def loudness(path):
    r = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True)
    m = re.findall(r'I:\s+(-?[\d.]+) LUFS', r.stderr)
    return float(m[-1]) if m else None


def black_spans(path):
    r = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-vf', 'blackdetect=d=0.8:pix_th=0.08', '-an', '-f', 'null', '-'], capture_output=True, text=True)
    return [(float(a), float(b)) for a, b in re.findall(r'black_start:([\d.]+) black_end:([\d.]+)', r.stderr)]


def silence_ratio(path, dur):
    r = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'silencedetect=n=-45dB:d=1.0', '-vn', '-f', 'null', '-'], capture_output=True, text=True)
    total = sum(float(x) for x in re.findall(r'silence_duration: ([\d.]+)', r.stderr))
    return total / dur if dur else 1.0


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def qa(post_dir):
    man = json.load(open(f'{post_dir}/manifest.json', encoding='utf-8'))
    cap = man.get('caption', '')
    checks, hold = [], []
    def add(name, ok, detail=''):
        checks.append({'check': name, 'ok': bool(ok), 'detail': detail})
    media = man.get('media', [])
    if media and media[0].endswith('.mp4'):
        v = f'{post_dir}/{media[0]}'
        p = probe(v); vs = [s for s in p.get('streams', []) if s['codec_type'] == 'video']; au = [s for s in p.get('streams', []) if s['codec_type'] == 'audio']
        dur = float(p.get('format', {}).get('duration', 0))
        add('壊れていない（読める）', bool(vs), '')
        if vs:
            s = vs[0]; fr = s.get('r_frame_rate', '0/1'); n, d = fr.split('/'); fps = float(n) / float(d or 1)
            add('1080x1920・9:16', (s.get('width'), s.get('height')) == (1080, 1920), f"{s.get('width')}x{s.get('height')}")
            add('30fps', abs(fps - 30) < 0.5, f'{fps:.2f}')
            add('H.264', s.get('codec_name') == 'h264', s.get('codec_name'))
        add('AAC の音声がある', bool(au) and au[0].get('codec_name') == 'aac', au[0].get('codec_name') if au else 'なし')
        add('長さ 3〜90秒', 3 <= dur <= 90, f'{dur:.1f}秒')
        lu = loudness(v); add('音量 -18〜-10 LUFS', lu is not None and -18 <= lu <= -10, f'{lu} LUFS')
        sr = silence_ratio(v, dur); add('無音が長すぎない（全体の30%未満）', sr < 0.3, f'{sr:.0%}')
        bl = [b for b in black_spans(v) if b[0] < dur - 5]  # 最後の画面（暗い背景）は除く
        add('途中に黒い画面が無い', not bl, str(bl[:3]))
        h = sha(v)
        dup = []
        for m in glob.glob(f'{ROOT}/posts/*/qa.json'):
            if os.path.dirname(m) == os.path.abspath(post_dir): continue
            try:
                if json.load(open(m)).get('sha256') == h: dup.append(os.path.basename(os.path.dirname(m)))
            except Exception:
                pass
        add('過去の投稿と同じ動画ではない', not dup, ','.join(dup))
    else:
        h = None
    add('キャプションに出典がある', '出典' in cap)
    voiced = (man.get('vars') or {}).get('voice') == 'voicevox' or man.get('format') in ('story', 'whatif', 'whatif3d')
    add('声を使ったら VOICEVOX のクレジットがある', (not voiced) or 'VOICEVOX:' in cap)
    hype = [w for w in HYPE if w in cap]
    if hype: hold.append(f'誇張の言い回し：{hype}（意図を確認）')
    if len(cap) > 2200: hold.append('キャプションが 2,200 文字をこえる')
    ok = all(c['ok'] for c in checks)
    status = 'pass' if ok and not hold else ('hold' if ok else 'fail')
    out = {'status': status, 'checks': checks, 'hold': hold, 'sha256': h}
    json.dump(out, open(f'{post_dir}/qa.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return out


if __name__ == '__main__':
    r = qa(sys.argv[1].rstrip('/'))
    for c in r['checks']: print(('OK  ' if c['ok'] else 'NG  ') + c['check'] + (f"（{c['detail']}）" if c['detail'] else ''))
    for h in r['hold']: print('保留 ' + h)
    print('判定：', {'pass': '合格', 'hold': '保留（オーナーの承認が必要）', 'fail': '不合格'}[r['status']])
    sys.exit(0 if r['status'] == 'pass' else 1)
