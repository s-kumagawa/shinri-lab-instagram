-- しんりラボ ハーネス v3：共有DB（Cloudflare D1）。設計書 v2.0「主なDBテーブル」に対応。
-- 過去の観測値は上書きしない（*_snapshots は追記のみ）。

-- 調査（Muse が読む指示と、書き込む結果）
CREATE TABLE IF NOT EXISTS research_jobs (
  id TEXT PRIMARY KEY,                 -- 例: rj_20261215_0600
  status TEXT NOT NULL DEFAULT 'queued', -- queued / running / done / partial / failed / limit
  genre TEXT, region TEXT, query TEXT,  -- 調査条件
  max_new INTEGER NOT NULL DEFAULT 10,  -- 新規の上限（件）
  since_days INTEGER NOT NULL DEFAULT 14,
  track_urls TEXT,                      -- 追跡対象（JSON 配列）
  created_by TEXT, created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
  registered INTEGER DEFAULT 0, note TEXT
);
CREATE TABLE IF NOT EXISTS sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_url TEXT NOT NULL UNIQUE,      -- URL 一意キー（重複排除）
  account TEXT, published_at TEXT, observed_at TEXT NOT NULL, source_type TEXT,
  duration REAL, hook TEXT, scene_structure TEXT, visual_style TEXT, audio_style TEXT,
  video_observed INTEGER DEFAULT 0,     -- 動画を実際に見たか（0 なら構造を断定しない）
  metric_source TEXT, confidence REAL, missing_fields TEXT, rights_notes TEXT,
  research_job_id TEXT, genre TEXT, region TEXT, query TEXT, method TEXT,
  verified INTEGER DEFAULT 0,           -- 検証済み（Claude が読むのはこれだけ）
  first_job_id TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS source_metric_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_id INTEGER NOT NULL REFERENCES sources(id),
  observed_at TEXT NOT NULL, views INTEGER, likes INTEGER, comments INTEGER, followers INTEGER,
  research_job_id TEXT, UNIQUE(source_id, observed_at)
);
-- 制作
CREATE TABLE IF NOT EXISTS patterns (
  pattern_id TEXT PRIMARY KEY, name TEXT, status TEXT DEFAULT 'explore', -- explore / adopted / paused / retired
  score INTEGER, score_detail TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS pattern_versions (
  pattern_id TEXT NOT NULL, version TEXT NOT NULL, git_commit TEXT, config TEXT, asset_hash TEXT,
  test_result TEXT, created_at TEXT, PRIMARY KEY (pattern_id, version)
);
CREATE TABLE IF NOT EXISTS experiments (
  id TEXT PRIMARY KEY, pattern_id TEXT, hypothesis TEXT, variable TEXT, control TEXT, treatment TEXT,
  metric TEXT, min_n INTEGER DEFAULT 5, status TEXT, result TEXT, confidence TEXT, recheck_by TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS creatives (
  id TEXT PRIMARY KEY, pattern_id TEXT, pattern_version TEXT, experiment_id TEXT, vars TEXT,
  file_url TEXT, file_hash TEXT, qa_result TEXT, qa_status TEXT, created_at TEXT
);
-- 投稿と実績
CREATE TABLE IF NOT EXISTS publish_jobs (
  id TEXT PRIMARY KEY, creative_id TEXT NOT NULL, dedupe_key TEXT NOT NULL UNIQUE, -- 重複防止キー
  scheduled_at TEXT, status TEXT, attempts INTEGER DEFAULT 0, error TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS posts (
  media_id TEXT PRIMARY KEY, creative_id TEXT, permalink TEXT, published_at TEXT, duration REAL
);
CREATE TABLE IF NOT EXISTS metric_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT, media_id TEXT NOT NULL, checkpoint TEXT NOT NULL, -- 24h / 72h / 7d
  observed_at TEXT NOT NULL, metrics TEXT NOT NULL, UNIQUE(media_id, checkpoint)
);
CREATE TABLE IF NOT EXISTS knowledge (
  id INTEGER PRIMARY KEY AUTOINCREMENT, pattern_id TEXT, hypothesis TEXT, changed TEXT, post_ids TEXT,
  comparison TEXT, result TEXT, confidence TEXT, decision TEXT, recheck_by TEXT, created_at TEXT
);
-- 実行管理
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, ref TEXT, status TEXT, started_at TEXT, finished_at TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, level TEXT NOT NULL, kind TEXT, message TEXT, ref TEXT, notified INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, requests INTEGER DEFAULT 0, writes INTEGER DEFAULT 0);
INSERT OR IGNORE INTO settings (key, value) VALUES ('stop', '0'), ('daily_request_cap', '20000'), ('daily_write_cap', '20000'), ('max_new_per_job', '10');
CREATE INDEX IF NOT EXISTS idx_sources_verified ON sources(verified, observed_at);
CREATE INDEX IF NOT EXISTS idx_snap_source ON source_metric_snapshots(source_id, observed_at);
CREATE INDEX IF NOT EXISTS idx_events_at ON events(at);
