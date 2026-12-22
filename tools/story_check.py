"""台本が「物語」になっているかを調べる（docs/story_scheme.md）。
使い方: python3 tools/story_check.py queue/052v_xxx.json  … 不合格なら終了コード 1"""
import json, sys

ORDER = ['question', 'want', 'small_win', 'therefore', 'but', 'guess', 'twist', 'answer', 'feeling']
LIST_WORDS = ('そして', 'さらに', 'また、')


def check(c):
    ng = []; st = c.get('story'); shots = c['shots']; n = len(shots)
    if not st: return ['content.story がない（問い・目的・答えを決める）']
    for k in ('question', 'want', 'answer'):
        if not st.get(k): ng.append(f'story.{k} がない')
    beats = [s.get('beat') for s in shots]
    if None in beats: ng.append(f'beat のないカット: {[i for i, b in enumerate(beats) if b is None]}')
    bad = [b for b in beats if b and b not in ORDER]
    if bad: ng.append(f'知らない beat: {bad}')
    if not ('？' in (shots[0].get('say') or '') or '?' in (shots[0].get('say') or '')): ng.append('冒頭のナレーションに問い（？）がない')
    if beats[:1] != ['question']: ng.append('最初のカットが question ではない')
    for k in ('want', 'guess', 'twist', 'answer', 'feeling'):
        if k not in beats: ng.append(f'beat {k} がない')
    if beats.count('but') < 2: ng.append(f'but（つまずき）が {beats.count("but")} 個（2つ以上）')
    if beats.count('therefore') + beats.count('small_win') < 1: ng.append('therefore / small_win（前進）がない')
    pos = {k: beats.index(k) for k in ORDER if k in beats}
    seq = [k for k in ('question', 'want', 'guess', 'twist', 'answer', 'feeling') if k in pos]
    if [pos[k] for k in seq] != sorted(pos[k] for k in seq): ng.append(f'順番が違う: {seq} の位置 {[pos[k] for k in seq]}')
    # 時間の位置（dur がないカットは 3.5 秒とみなす）
    durs = [s.get('dur') or 3.5 for s in shots]; tot = sum(durs); at = lambda i: sum(durs[:i]) / tot
    if 'twist' in pos and not 0.55 <= at(pos['twist']) <= 0.9: ng.append(f'twist の位置 {at(pos["twist"]):.0%}（60〜90%）')
    if 'answer' in pos and at(pos['answer']) < 0.6: ng.append(f'answer が早すぎる（{at(pos["answer"]):.0%}）')
    lst = [i for i, s in enumerate(shots) if (s.get('say') or '').startswith(LIST_WORDS)]
    if len(lst) > 1: ng.append(f'「そして／さらに／また」で始まるナレーションが {len(lst)} 個（カット {lst}）。でも／だから でつなぐ')
    if shots[-1].get('who') != 'mina': ng.append('最後のカットが主人公の声（who=mina）ではない')
    return ng


if __name__ == '__main__':
    bad = 0
    for f in sys.argv[1:]:
        c = json.load(open(f))['content']; ng = check(c)
        print(f, 'OK' if not ng else 'NG'); [print('  -', x) for x in ng]; bad |= bool(ng)
    sys.exit(bad)
