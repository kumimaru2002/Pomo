# Pomo CLI

ローカル環境で動作するポモドーロタイマー兼タスク管理 CLI です。SQLite で状態を共有するため、複数ターミナルから同じ DB にアクセスしても常に同期された状態を保ちます。

## 特徴

- デフォルト: 25 分集中 + 5 分休憩
- タスクの登録・変更・削除、想定ポモドーロセット数の管理
- セッション開始・一時停止・再開・停止（完了扱い）に対応
- Rich を用いた視覚的に分かりやすい表示
- 1 日のタスクと実績の集計表示

## セットアップ

- `python3 -m venv .venv`
- `source .venv/bin/activate`
- `pip install -e .`

`pomo` コマンド、もしくは `python -m pomo` で起動できます。

## 主なコマンド

### タスク操作

- タスク追加: `pomo tasks-add "資料作成" --target-sets 3 --notes "企画書"`
- タスク更新: `pomo tasks-edit 1 --title "企画書作成" --target-sets 4`
- タスク削除: `pomo tasks-delete 1`
- 当日のタスク一覧: `pomo tasks-list`

### タイマー操作

- 集中セッション開始: `pomo start --task-id 1`
- 休憩セッション開始（`--long` で長め休憩）: `pomo start --break`, `pomo start --break --long`
- 一時停止・再開: `pomo pause`, `pomo resume`
- 停止（完了扱い）: `pomo stop --complete`
- 現在のステータス: `pomo status`
- 当日の集計: `pomo today`

### TUI 操作

- Textual ベースの TUI 起動: `pomo tui`
  - q で終了、r で画面を再読み込み

## データ保存

データベースはデフォルトで `~/.local/share/pomo/pomo.db` を利用します。環境変数 `POMO_DB_PATH` を設定することで任意の場所に変更できます。

## 注意事項

- 同時に複数のアクティブセッションは保持できません。
- タイマーはリアルタイム更新を行いますが、他ターミナルで状態を変更した場合は `status` コマンドなどで再取得してください。
