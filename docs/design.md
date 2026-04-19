# MTTR スキル 設計ドキュメント

## 概要

DoRA (DevOps Research and Assessment) メトリクスのひとつである **MTTR（Mean Time To Recovery）** を PagerDuty インシデントデータから算出する Claude Code エージェントスキル。

## スキル起動方法

```
/mttr
```

## アーキテクチャ

```
.claude/commands/mttr.md        # /mttr スキル定義
skills/
└── mttr/
    ├── __init__.py
    └── mttr.py                 # コアロジック
tests/
└── skills/
    └── mttr/
        ├── __init__.py
        └── test_mttr.py        # ユニットテスト
docs/
├── design.md                   # 本ドキュメント
└── coverage/                   # カバレッジレポート (HTML)
```

## モジュール設計

### `PagerDutyClient` (ABC)

外部HTTP依存を抽象化したインターフェース。テスト時はスタブに差し替え可能。

| メソッド | 説明 |
|---|---|
| `get_incidents(since, until, offset, limit)` | インシデント一覧を取得 |

### `HttpPagerDutyClient`

`PagerDutyClient` の本番実装。`requests.Session` を使用し、認証ヘッダを付与して PagerDuty REST API v2 を呼び出す。

### 主要関数

| 関数 | 説明 |
|---|---|
| `load_api_key()` | `$NEKOKAN_CONF_DIR/pagerduty/API/PAGERDUTY_API_KEY` から API キーを読み込む |
| `fetch_resolved_incidents(client, since, until)` | ページネーションを処理しながら resolved なインシデントを全件取得 |
| `calculate_mttr(incidents)` | `created_at` → `last_status_change_at` の平均秒数を算出 |
| `format_duration(seconds)` | 秒数を `1h 2m 3s` 形式に整形 |
| `run()` | エントリポイント。過去30日を対象に MTTR を表示 |

## データフロー

```
PagerDuty API
    │  GET /incidents?statuses[]=resolved&since=...&until=...
    ▼
fetch_resolved_incidents()   ← ページネーション処理 (limit=100)
    │  status=="resolved" のみ通過
    ▼
calculate_mttr()
    │  duration = last_status_change_at - created_at
    │  MTTR = mean(durations)
    ▼
format_duration() → 標準出力
```

## 認証

| 項目 | 詳細 |
|---|---|
| 認証方式 | API トークン (`Authorization: Token token=<key>`) |
| API キー格納場所 | `$NEKOKAN_CONF_DIR/pagerduty/API/PAGERDUTY_API_KEY` |
| PagerDuty API バージョン | v2 (`Accept: application/vnd.pagerduty+json;version=2`) |

## テスト

- テストフレームワーク: `pytest`
- カバレッジツール: `pytest-cov`
- テスト数: 25 件
- カバレッジ: **94.59%**（目標 90% 以上）
- 静的解析: `ruff` (エラーなし)

## 依存ライブラリ

| ライブラリ | バージョン | 用途 |
|---|---|---|
| `requests` | >=2.32.0 | HTTP クライアント |
| `pytest` | >=8.3.0 | テストフレームワーク |
| `pytest-cov` | >=6.1.0 | カバレッジ計測 |
| `pytest-mock` | >=3.14.0 | モック支援 |
| `ruff` | >=0.9.0 | 静的コード解析 |
