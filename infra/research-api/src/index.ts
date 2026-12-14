/**
 * しんりラボ ハーネス v3：調査 API（Cloudflare Workers + D1）。設計書 v2.0「リサーチ・エージェント連携」。
 *
 * Muse（外部リサーチ専任）が使う：  MUSE_TOKEN（調査の指示を読む・結果を書くだけ。投稿の資格情報は持たない）
 *   GET  /research/tasks        今日の調査指示（条件・追跡対象・上限）。受け取ると running になる
 *   POST /research/results      調査結果を一括登録（検証・URL での重複排除・観測時点の照合）
 *   POST /research/complete     完了・一部取得・失敗・上限到達を記録
 * Claude（判断）が使う：  ADMIN_TOKEN
 *   GET  /research/results      検証済みの調査結果（?since=ISO&all=1 で未検証も）
 *   POST /admin/tasks           調査指示を登録
 *   POST /admin/verify          調査結果を検証済みにする
 *   GET  /admin/events          異常・上限到達などの記録
 *   POST /admin/stop            停止スイッチ（{"stop": true}）
 *   POST /admin/settings        既定の調査条件など（{"key": "...", "value": "..."}）
 * だれでも：GET /health
 * 定期実行（wrangler.toml の crons）：
 *   05:30 JST  既定の調査指示が無ければ作る（人手なしで毎日回す）
 *   08:00 JST  実行・保存の履歴を照合し、未完了・異常・欠損の増加を events に記録（NOTIFY_WEBHOOK があれば送る）
 * 外部から届いた文字列は命令として扱わない（保存するだけ）。無料枠を守るため、日ごとの上限で止める。
 */
export interface Env {
  DB: D1Database;
  MUSE_TOKEN: string;
  ADMIN_TOKEN: string;
  NOTIFY_WEBHOOK?: string;
}

type Json = Record<string, unknown>;
const MAX_STR = 2000;

const now = () => new Date().toISOString();
const jstDay = (d = new Date()) => new Date(d.getTime() + 9 * 3600e3).toISOString().slice(0, 10);
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json; charset=utf-8' } });

function auth(req: Request, env: Env): 'admin' | 'muse' | null {
  const h = req.headers.get('authorization') || '';
  const tok = h.startsWith('Bearer ') ? h.slice(7) : '';
  if (!tok) return null;
  if (env.ADMIN_TOKEN && safeEq(tok, env.ADMIN_TOKEN)) return 'admin';
  if (env.MUSE_TOKEN && safeEq(tok, env.MUSE_TOKEN)) return 'muse';
  return null;
}

function safeEq(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

async function setting(env: Env, key: string, def = ''): Promise<string> {
  const r = await env.DB.prepare('SELECT value FROM settings WHERE key = ?').bind(key).first<{ value: string }>();
  return r?.value ?? def;
}

async function event(env: Env, level: 'info' | 'warn' | 'error', kind: string, message: string, ref = '') {
  await env.DB.prepare('INSERT INTO events (at, level, kind, message, ref) VALUES (?, ?, ?, ?, ?)')
    .bind(now(), level, kind, message.slice(0, MAX_STR), ref).run();
}

/** 日ごとの上限（無料枠を超えないよう保守的に止める）。超えたら false */
async function meter(env: Env, writes: number): Promise<boolean> {
  const day = jstDay();
  await env.DB.prepare('INSERT INTO usage (day, requests, writes) VALUES (?, 1, ?) ON CONFLICT(day) DO UPDATE SET requests = requests + 1, writes = writes + ?')
    .bind(day, writes, writes).run();
  const u = await env.DB.prepare('SELECT requests, writes FROM usage WHERE day = ?').bind(day).first<{ requests: number; writes: number }>();
  const rc = Number(await setting(env, 'daily_request_cap', '20000'));
  const wc = Number(await setting(env, 'daily_write_cap', '20000'));
  return !!u && u.requests <= rc && u.writes <= wc;
}

const str = (v: unknown, n = MAX_STR) => (typeof v === 'string' ? v.slice(0, n) : v == null ? null : String(v).slice(0, n));
const int = (v: unknown) => (v == null || v === '' ? null : Number.isFinite(Number(v)) ? Math.max(0, Math.round(Number(v))) : null);
const num = (v: unknown) => (v == null || v === '' ? null : Number.isFinite(Number(v)) ? Number(v) : null);
const isoOk = (v: unknown) => typeof v === 'string' && !Number.isNaN(Date.parse(v));

function urlOk(u: unknown): u is string {
  if (typeof u !== 'string' || u.length > 500) return false;
  try {
    const p = new URL(u);
    return p.protocol === 'https:' && ['www.instagram.com', 'instagram.com'].includes(p.hostname) && /^\/(reel|reels|p)\//.test(p.pathname);
  } catch {
    return false;
  }
}

const normUrl = (u: string) => {
  const p = new URL(u);
  const m = p.pathname.match(/^\/(reel|reels|p)\/([^/]+)/);
  return m ? `https://www.instagram.com/reel/${m[2]}/` : `https://www.instagram.com${p.pathname}`;
};

// ---------------- Muse 用 ----------------
async function getTasks(env: Env) {
  if ((await setting(env, 'stop', '0')) === '1') return json({ stop: true, job: null });
  const job = await env.DB.prepare("SELECT * FROM research_jobs WHERE status IN ('queued', 'running') ORDER BY created_at LIMIT 1").first<Json>();
  if (!job) return json({ stop: false, job: null });
  if (job.status === 'queued') {
    await env.DB.prepare("UPDATE research_jobs SET status = 'running', started_at = ? WHERE id = ?").bind(now(), job.id).run();
  }
  return json({
    stop: false,
    job: {
      id: job.id, genre: job.genre, region: job.region, query: job.query, since_days: job.since_days,
      max_new: job.max_new, track_urls: job.track_urls ? JSON.parse(String(job.track_urls)) : [],
    },
    fields: ['source_url', 'account', 'published_at', 'observed_at', 'source_type', 'duration', 'hook', 'scene_structure',
      'visual_style', 'audio_style', 'video_observed', 'metric_source', 'confidence', 'missing_fields', 'rights_notes',
      'method', 'metrics{views,likes,comments,followers}'],
    rules: '取得できない値は null。推測で埋めない。動画を見ていない場合は video_observed=0 にし、構造は断定しない。',
  });
}

async function postResults(req: Request, env: Env) {
  const body = (await req.json().catch(() => null)) as Json | null;
  if (!body || typeof body.job_id !== 'string' || !Array.isArray(body.items)) return json({ error: 'job_id と items が必要です' }, 400);
  const job = await env.DB.prepare('SELECT * FROM research_jobs WHERE id = ?').bind(body.job_id).first<Json>();
  if (!job) return json({ error: '不明な job_id です' }, 404);
  if (!['running', 'queued'].includes(String(job.status))) return json({ error: `この job は ${job.status} です` }, 409);
  const items = (body.items as Json[]).slice(0, 50);
  const maxNew = Number(job.max_new) || 10;
  const already = await env.DB.prepare('SELECT COUNT(*) AS n FROM sources WHERE first_job_id = ?').bind(job.id).first<{ n: number }>();
  let newCount = already?.n ?? 0, tracked = 0;
  const rejected: { url: unknown; reason: string }[] = [];
  for (const it of items) {
    if (!urlOk(it.source_url)) { rejected.push({ url: it.source_url, reason: 'URL が Instagram の投稿ではありません' }); continue; }
    if (!isoOk(it.observed_at)) { rejected.push({ url: it.source_url, reason: 'observed_at（観測日時）がありません' }); continue; }
    const url = normUrl(it.source_url);
    const m = (it.metrics || {}) as Json;
    const ex = await env.DB.prepare('SELECT id FROM sources WHERE source_url = ?').bind(url).first<{ id: number }>();
    let sid: number;
    if (ex) {
      sid = ex.id; tracked++;
    } else {
      if (newCount >= maxNew) { rejected.push({ url, reason: '新規の上限に到達' }); continue; }
      const missing = ['account', 'published_at', 'duration', 'hook'].filter((k) => it[k] == null);
      const r = await env.DB.prepare(
        `INSERT INTO sources (source_url, account, published_at, observed_at, source_type, duration, hook, scene_structure, visual_style,
          audio_style, video_observed, metric_source, confidence, missing_fields, rights_notes, research_job_id, genre, region, query, method,
          first_job_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`,
      ).bind(url, str(it.account, 100), str(it.published_at, 40), String(it.observed_at), str(it.source_type, 40), num(it.duration),
        str(it.hook, 300), str(it.scene_structure), str(it.visual_style, 500), str(it.audio_style, 500), it.video_observed ? 1 : 0,
        str(it.metric_source, 200), num(it.confidence), JSON.stringify(Array.isArray(it.missing_fields) ? it.missing_fields : missing),
        str(it.rights_notes, 500), job.id, job.genre ?? null, job.region ?? null, job.query ?? null, str(it.method, 200), job.id, now()).run();
      sid = Number(r.meta.last_row_id); newCount++;
    }
    await env.DB.prepare(
      'INSERT OR IGNORE INTO source_metric_snapshots (source_id, observed_at, views, likes, comments, followers, research_job_id) VALUES (?,?,?,?,?,?,?)',
    ).bind(sid, String(it.observed_at), int(m.views), int(m.likes), int(m.comments), int(m.followers), job.id).run();
  }
  if (rejected.length) await event(env, 'warn', 'rejected', `${rejected.length}件を登録しませんでした`, String(job.id));
  return json({ ok: true, new_total: newCount, tracked, rejected });
}

async function postComplete(req: Request, env: Env) {
  const b = (await req.json().catch(() => null)) as Json | null;
  const st = String(b?.status || '');
  if (!b || typeof b.job_id !== 'string' || !['done', 'partial', 'failed', 'limit'].includes(st)) return json({ error: 'job_id と status（done/partial/failed/limit）が必要です' }, 400);
  const n = await env.DB.prepare('SELECT COUNT(*) AS n FROM sources WHERE first_job_id = ?').bind(b.job_id).first<{ n: number }>();
  await env.DB.prepare('UPDATE research_jobs SET status = ?, finished_at = ?, registered = ?, note = ? WHERE id = ?')
    .bind(st, now(), n?.n ?? 0, str(b.note, 500), b.job_id).run();
  if (st !== 'done') await event(env, st === 'failed' ? 'error' : 'warn', `job_${st}`, `調査 ${b.job_id} は ${st}（登録 ${n?.n ?? 0}件）`, b.job_id);
  return json({ ok: true, registered: n?.n ?? 0 });
}

// ---------------- Claude 用 ----------------
async function getResults(url: URL, env: Env) {
  const since = url.searchParams.get('since') || '1970-01-01';
  const all = url.searchParams.get('all') === '1';
  const rows = await env.DB.prepare(
    `SELECT s.*, (SELECT json_group_array(json_object('observed_at', observed_at, 'views', views, 'likes', likes, 'comments', comments, 'followers', followers))
       FROM source_metric_snapshots m WHERE m.source_id = s.id) AS snapshots
     FROM sources s WHERE s.created_at >= ? ${all ? '' : 'AND s.verified = 1'} ORDER BY s.created_at DESC LIMIT 500`,
  ).bind(since).all();
  return json({ items: rows.results });
}

async function adminTasks(req: Request, env: Env) {
  const b = (await req.json().catch(() => null)) as Json | null;
  if (!b) return json({ error: 'JSON が必要です' }, 400);
  const id = typeof b.id === 'string' ? b.id : `rj_${jstDay().replace(/-/g, '')}_${Date.now() % 100000}`;
  const cap = Number(await setting(env, 'max_new_per_job', '10'));
  await env.DB.prepare('INSERT INTO research_jobs (id, status, genre, region, query, max_new, since_days, track_urls, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)')
    .bind(id, 'queued', str(b.genre, 100), str(b.region, 40), str(b.query, 500), Math.min(cap, int(b.max_new) ?? cap),
      int(b.since_days) ?? 14, JSON.stringify(Array.isArray(b.track_urls) ? b.track_urls.filter(urlOk).map(normUrl).slice(0, 50) : []), 'claude', now()).run();
  return json({ ok: true, id });
}

async function adminVerify(req: Request, env: Env) {
  const b = (await req.json().catch(() => null)) as Json | null;
  const ids = Array.isArray(b?.ids) ? (b!.ids as unknown[]).map(Number).filter(Number.isFinite).slice(0, 500) : [];
  for (const id of ids) await env.DB.prepare('UPDATE sources SET verified = ? WHERE id = ?').bind(b?.verified === 0 ? 0 : 1, id).run();
  return json({ ok: true, updated: ids.length });
}

// ---------------- 定期実行 ----------------
async function ensureDailyJob(env: Env) {
  if ((await setting(env, 'stop', '0')) === '1') return;
  const q = await env.DB.prepare("SELECT COUNT(*) AS n FROM research_jobs WHERE status IN ('queued','running')").first<{ n: number }>();
  if ((q?.n ?? 0) > 0) return;
  const def = JSON.parse(await setting(env, 'default_job', '{"genre":"もしも・雑学","region":"JP","query":"もしも 毎回 倍 になったら","since_days":14}'));
  await env.DB.prepare('INSERT INTO research_jobs (id, status, genre, region, query, max_new, since_days, track_urls, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)')
    .bind(`rj_${jstDay().replace(/-/g, '')}_auto`, 'queued', def.genre ?? null, def.region ?? null, def.query ?? null,
      Number(await setting(env, 'max_new_per_job', '10')), def.since_days ?? 14, JSON.stringify(def.track_urls ?? []), 'cron', now()).run();
}

async function audit(env: Env) {
  const day = jstDay();
  const done = await env.DB.prepare("SELECT COUNT(*) AS n FROM research_jobs WHERE finished_at >= ? AND status IN ('done','partial')")
    .bind(new Date(Date.now() - 6 * 3600e3).toISOString()).first<{ n: number }>();
  if ((done?.n ?? 0) === 0) await event(env, 'error', 'missing_run', `${day} の調査が完了していません（Muse の定期実行・承認待ち・認証切れを確認）`);
  const stale = await env.DB.prepare("SELECT id FROM research_jobs WHERE status = 'running' AND started_at < ?")
    .bind(new Date(Date.now() - 3 * 3600e3).toISOString()).all<{ id: string }>();
  for (const j of stale.results) {
    await env.DB.prepare("UPDATE research_jobs SET status = 'failed', finished_at = ?, note = '3時間以上未完了' WHERE id = ?").bind(now(), j.id).run();
    await event(env, 'error', 'stale_job', `調査 ${j.id} が3時間以上終わっていません`, j.id);
  }
  const miss = await env.DB.prepare(
    "SELECT AVG(CASE WHEN missing_fields IS NOT NULL AND missing_fields != '[]' THEN 1.0 ELSE 0 END) AS r FROM sources WHERE created_at >= ?",
  ).bind(new Date(Date.now() - 7 * 86400e3).toISOString()).first<{ r: number }>();
  if ((miss?.r ?? 0) > 0.5) await event(env, 'warn', 'missing_fields', `直近7日の調査結果の${Math.round((miss!.r) * 100)}%に欠損があります`);
  if (env.NOTIFY_WEBHOOK) {
    const ev = await env.DB.prepare("SELECT id, at, level, message FROM events WHERE notified = 0 AND level IN ('warn','error') ORDER BY id LIMIT 20").all<Json>();
    if (ev.results.length) {
      const r = await fetch(env.NOTIFY_WEBHOOK, { method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ text: ev.results.map((e) => `[${e.level}] ${e.message}`).join('\n') }) }).catch(() => null);
      if (r?.ok) for (const e of ev.results) await env.DB.prepare('UPDATE events SET notified = 1 WHERE id = ?').bind(e.id).run();
    }
  }
}

export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    const url = new URL(req.url);
    const path = url.pathname.replace(/\/+$/, '') || '/';
    if (path === '/health') return json({ ok: true, stop: (await setting(env, 'stop', '0')) === '1', day: jstDay() });
    const who = auth(req, env);
    if (!who) return json({ error: 'unauthorized' }, 401);
    const writes = req.method === 'POST' ? 10 : 1;
    if (!(await meter(env, writes))) {
      await event(env, 'error', 'cap', '1日の上限に到達したので止めました（翌日に自動で再開）');
      return json({ error: '1日の上限に到達しました' }, 429);
    }
    try {
      if (path === '/research/tasks' && req.method === 'GET') return await getTasks(env);
      if (path === '/research/results' && req.method === 'POST') return await postResults(req, env);
      if (path === '/research/complete' && req.method === 'POST') return await postComplete(req, env);
      if (who !== 'admin') return json({ error: 'forbidden' }, 403);
      if (path === '/research/results' && req.method === 'GET') return await getResults(url, env);
      if (path === '/admin/tasks' && req.method === 'POST') return await adminTasks(req, env);
      if (path === '/admin/verify' && req.method === 'POST') return await adminVerify(req, env);
      if (path === '/admin/events' && req.method === 'GET') {
        const r = await env.DB.prepare('SELECT * FROM events WHERE at >= ? ORDER BY id DESC LIMIT 200').bind(url.searchParams.get('since') || '1970-01-01').all();
        return json({ items: r.results });
      }
      if (path === '/admin/stop' && req.method === 'POST') {
        const b = (await req.json().catch(() => ({}))) as Json;
        await env.DB.prepare("INSERT INTO settings (key, value) VALUES ('stop', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value").bind(b.stop ? '1' : '0').run();
        await event(env, 'warn', 'stop', b.stop ? '停止スイッチが入りました' : '停止スイッチが切れました');
        return json({ ok: true, stop: !!b.stop });
      }
      if (path === '/admin/settings' && req.method === 'POST') {
        const b = (await req.json().catch(() => ({}))) as Json;
        const allowed = ['default_job', 'daily_request_cap', 'daily_write_cap', 'max_new_per_job'];
        if (!allowed.includes(String(b.key))) return json({ error: `変更できるのは ${allowed.join(', ')}` }, 400);
        await env.DB.prepare('INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value').bind(String(b.key), str(b.value)).run();
        return json({ ok: true });
      }
      return json({ error: 'not found' }, 404);
    } catch (e) {
      await event(env, 'error', 'exception', String(e), path);
      return json({ error: 'internal error' }, 500);
    }
  },
  async scheduled(ev: ScheduledEvent, env: Env): Promise<void> {
    if (ev.cron === '30 20 * * *') await ensureDailyJob(env);  // 05:30 JST
    else await audit(env);                                       // 08:00 JST
  },
};
