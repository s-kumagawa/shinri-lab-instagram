# 調査 API（Cloudflare Workers Free + D1 Free）

設計書 v2.0「リサーチ・エージェント連携」の Workers + D1 部分。Muse が調査指示を読み、結果を書き込む。Claude は検証済みの結果だけを読む。

## 中身
- `src/index.ts`：API 本体（認証・検証・URL での重複排除・観測値の追記・日ごとの上限・停止スイッチ・定期照合）
- `migrations/0001_init.sql`：共有DB（設計書の主なテーブルすべて）
- `test/smoke.mjs`：ローカル動作確認（12項目）。`npm run dev` を起動してから `npm test`

## デプロイ（初回だけ。オーナーの Cloudflare アカウントが必要）
1. `npm install`
2. `npx wrangler login`（または API トークン）
3. `npx wrangler d1 create shinri-harness` → 出てきた `database_id` を `wrangler.toml` に書く
4. `npx wrangler d1 migrations apply shinri-harness --remote`
5. トークンを2つ作って入れる（チャットに貼らない）：
   `npx wrangler secret put MUSE_TOKEN` / `npx wrangler secret put ADMIN_TOKEN`
6. `npx wrangler deploy` → `https://shinri-research-api.<サブドメイン>.workers.dev`
7. `curl https://…/health` で `{"ok":true}` を確認

## 無料枠を守るしくみ
- 1日のリクエスト・書き込みに上限（settings の `daily_request_cap` / `daily_write_cap`、初期 20,000）。超えたら 429 で止め、翌日（JST）に自動で再開。
- 1回の調査で新規は最大10件（`max_new_per_job`）。
- 停止スイッチ：`POST /admin/stop {"stop": true}`。調査指示を出さなくなる。
- 有料プランへの切り替えはしない（コードからはできない）。
