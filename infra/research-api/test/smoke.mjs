// ローカルの wrangler dev（http://127.0.0.1:8787）に対する動作確認。`npm run dev` を別に起動してから `npm test`。
const B = process.env.API || 'http://127.0.0.1:8787';
// 本番で試すとき：API=https://… MUSE_TOKEN=… ADMIN_TOKEN=… node test/smoke.mjs（トークンは環境変数で渡す）
const M = { authorization: `Bearer ${process.env.MUSE_TOKEN || 'local-muse-token'}`, 'content-type': 'application/json' };
const A = { authorization: `Bearer ${process.env.ADMIN_TOKEN || 'local-admin-token'}`, 'content-type': 'application/json' };
let fail = 0;
const ok = (c, m) => { console.log((c ? 'OK  ' : 'NG  ') + m); if (!c) fail++; };
const j = async (p, o = {}) => { const r = await fetch(B + p, o); return [r.status, await r.json()]; };

let [s, b] = await j('/health'); ok(s === 200 && b.ok, 'health');
[s] = await j('/research/tasks'); ok(s === 401, 'トークンなしは401');
[s] = await j('/admin/tasks', { method: 'POST', headers: M, body: '{}' }); ok(s === 403, `Muse は管理APIを使えない（${s}）`);
[s, b] = await j('/admin/tasks', { method: 'POST', headers: A, body: JSON.stringify({ id: 'rj_test', genre: 'もしも', query: 'もしも 100倍', max_new: 2 }) });
ok(s === 200 && b.id === 'rj_test', '調査指示を登録');
[s, b] = await j('/research/tasks', { headers: M }); ok(s === 200 && b.job?.id === 'rj_test' && b.job.max_new === 2, 'Muse が指示を受け取る');
const item = (code, v) => ({ source_url: `https://www.instagram.com/reel/${code}/?igsh=x`, account: 'acc', observed_at: '2026-12-14T06:10:00+09:00', duration: 76, hook: 'もしも…', metrics: { views: v, likes: 10 } });
[s, b] = await j('/research/results', { method: 'POST', headers: M, body: JSON.stringify({ job_id: 'rj_test', items: [item('AAA', 100), item('BBB', 50), item('CCC', 5), { source_url: 'https://evil.example/x', observed_at: '2026-12-14T06:00:00Z' }] }) });
ok(s === 200 && b.new_total === 2 && b.rejected.length === 2, `上限2件＋不正URLは拒否（new=${b.new_total}, rejected=${b.rejected?.length}）`);
[s, b] = await j('/research/results', { method: 'POST', headers: M, body: JSON.stringify({ job_id: 'rj_test', items: [{ ...item('AAA', 300), observed_at: '2026-12-15T06:10:00+09:00' }] }) });
ok(s === 200 && b.tracked === 1, '同じURLは追跡として観測値だけ追記');
[s, b] = await j('/research/complete', { method: 'POST', headers: M, body: JSON.stringify({ job_id: 'rj_test', status: 'done' }) });
ok(s === 200 && b.registered === 2, '完了を記録');
[s, b] = await j('/research/results', { headers: A }); ok(s === 200 && b.items.length === 0, '未検証の結果は Claude に渡さない');
[s, b] = await j('/research/results?all=1', { headers: A }); ok(b.items.length === 2 && JSON.parse(b.items.find((x) => x.source_url.includes('AAA')).snapshots).length === 2, '観測値は上書きせず2件残る');
const ids = b.items.map((x) => x.id);
[s] = await j('/admin/verify', { method: 'POST', headers: A, body: JSON.stringify({ ids }) });
[s, b] = await j('/research/results', { headers: A }); ok(b.items.length === 2, '検証済みにすると読める');
[s] = await j('/admin/stop', { method: 'POST', headers: A, body: '{"stop":true}' });
[s, b] = await j('/research/tasks', { headers: M }); ok(b.stop === true && b.job === null, '停止スイッチ中は指示を出さない');
await j('/admin/stop', { method: 'POST', headers: A, body: '{"stop":false}' });
console.log(fail ? `\n${fail}件 NG` : '\nすべて OK'); process.exit(fail ? 1 : 0);
