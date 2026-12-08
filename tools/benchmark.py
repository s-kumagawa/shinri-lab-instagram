"""外部ベンチマーク：同じジャンルで伸びているアカウントの投稿を取得し、「何が伸びているか」を自分の数字と比べる。
  python3 tools/benchmark.py            # config.json の benchmark_accounts を全部取得
  python3 tools/benchmark.py user1 user2
Instagram Graph API の business_discovery を使う（相手がビジネス／クリエイターアカウントの場合のみ取得できる）。
出力: state/benchmark/<日付>.json と reports/benchmark.md（伸びた投稿の上位と、種類・長さ・冒頭の一言の傾向）
取得できる指標は公開値（いいね・コメント数・フォロワー数）だけ。リーチや保存は取れないので「いいね/フォロワー」で比べる。"""
import sys, os, json, statistics as st, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
import ig_api as a

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JST = dt.timezone(dt.timedelta(hours=9))


def fetch(username, n=30):
    f = (f'business_discovery.username({username}){{username,followers_count,media_count,'
         f'media.limit({n}){{id,caption,media_type,media_product_type,like_count,comments_count,timestamp,permalink}}}}')
    return a.call('GET', a.ig_id(), fields=f)['business_discovery']


def main(names):
    if not names:
        names = json.load(open(f'{ROOT}/config.json')).get('benchmark_accounts', [])
    if not names:
        sys.exit('config.json の benchmark_accounts にアカウント名を入れてください')
    out, rows = {}, []
    for u in names:
        try:
            d = fetch(u)
        except a.ApiError as e:
            print(f'{u}: 取得できません（個人アカウントか名前違いの可能性） {str(e)[:120]}'); continue
        out[u] = d
        fc = d.get('followers_count') or 1
        for m in d.get('media', {}).get('data', []):
            eng = (m.get('like_count') or 0) + (m.get('comments_count') or 0)
            rows.append({'user': u, 'followers': fc, 'type': m.get('media_product_type'), 'eng': eng,
                         'eng_per_1k_followers': round(1000 * eng / fc, 1), 'date': m['timestamp'][:10],
                         'hook': (m.get('caption') or '').split('\n')[0][:60], 'url': m.get('permalink')})
    day = dt.datetime.now(JST).strftime('%Y-%m-%d')
    os.makedirs(f'{ROOT}/state/benchmark', exist_ok=True)
    json.dump({'taken': day, 'accounts': out}, open(f'{ROOT}/state/benchmark/{day}.json', 'w'), ensure_ascii=False, indent=1)
    L = [f'# ベンチマーク（{day}）', '', '指標は公開値のみ：エンゲージメント（いいね+コメント）÷フォロワー×1000。', '']
    L.append('| アカウント | フォロワー | 投稿の種類の比率 | エンゲージ/1kフォロワー（中央値） |')
    L.append('|---|---|---|---|')
    for u in out:
        r = [x for x in rows if x['user'] == u]
        if not r: continue
        types = {}
        for x in r: types[x['type']] = types.get(x['type'], 0) + 1
        L.append(f"| {u} | {r[0]['followers']} | {', '.join(f'{k}:{v}' for k, v in types.items())} | {st.median(x['eng_per_1k_followers'] for x in r)} |")
    L += ['', '## 伸びた投稿 上位20（アカウント内の中央値の何倍か）', '', '| 倍率 | アカウント | 種類 | 冒頭の一言 | URL |', '|---|---|---|---|---|']
    meds = {u: st.median([x['eng'] for x in rows if x['user'] == u] or [1]) or 1 for u in out}
    for x in rows: x['lift'] = round(x['eng'] / meds[x['user']], 1)
    for x in sorted(rows, key=lambda x: -x['lift'])[:20]:
        L.append(f"| {x['lift']} | {x['user']} | {x['type']} | {x['hook'].replace('|', '／')} | {x['url']} |")
    L += ['', '→ 上位の投稿の「冒頭の一言・形式・テーマ」の共通点を learning_log に書き、仮説（experiments.json の backlog）にする。']
    open(f'{ROOT}/reports/benchmark.md', 'w', encoding='utf-8').write('\n'.join(L))
    print('\n'.join(L[:12])); print('→ reports/benchmark.md')


if __name__ == '__main__':
    main(sys.argv[1:])
