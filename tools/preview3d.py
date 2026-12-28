"""3Dアニメの下見：各カットの最初・まん中・最後のコマだけを描いて1枚に並べる（全部を描く前に絵を確認する）。
  python3 tools/preview3d.py queue/<ファイル>.json 出力.jpg [カット番号 ...]"""
import sys, os, json, time, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scene3d
from PIL import Image
c = json.load(open(sys.argv[1], encoding='utf-8'))['content']; ids = [int(x) for x in sys.argv[3:]] or range(len(c['shots'])); rows = []
for i in ids:
    sh = c['shots'][i]; r = dict(sh['r'], style=c.get('style', 'smooth')); r.setdefault('anim', {'auto': 14}); n = int(round(sh.get('dur', 4.0) * 24)); r['_only'] = [0, n // 2, n - 1]
    d = tempfile.mkdtemp(); t = time.time(); f = scene3d.render_anim(r, sh.get('dur', 4.0), d, fps=24); print('CUT', i, round((time.time() - t) / 3, 1), 's/frame', flush=True)
    rows.append([Image.open(f[k]).resize((360, 640)) for k in r['_only']])
s = Image.new('RGB', (1080 * min(2, len(rows)), 640 * ((len(rows) + 1) // 2)))
for j, row in enumerate(rows):
    for k, im in enumerate(row): s.paste(im, ((j % 2) * 1080 + k * 360, j // 2 * 640))
s.save(sys.argv[2], quality=90)
