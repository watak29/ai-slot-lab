# AI SLOT LAB — Fly.io デプロイ手順（フェーズ1）

## 1. 公開方針・構成

- アプリ名：`ai-slot-lab`（Fly.io上で名前が空いている場合）
- リージョン：`nrt`（東京）
- Machine：shared CPU 1、メモリ512MB
- 永続ボリューム：1GB、`/data` にマウント
- SQLite：`/data/ai_slot_lab.sqlite3`
- MCP：内部8000番、外部HTTPS 443番、`/mcp`
- Streamlit：内部8501番。同じMachine内で起動するが、**フェーズ1では外部サービスに登録しない**。認証なしの個人用ダッシュボードを公開しないため、外部から直接アクセスできない。
- MCPとStreamlitは同一コンテナ・同一Machineで動かす。Fly.ioのprocess groupsを分けない（SQLiteボリュームを別VMに分離しないため）。
- MCPで公開するツールは `get_lab_catalog`、`get_latest_machine_data`、`get_unit_history`、`get_daily_machine_history` の4つだけ。

`fly.toml` は意図的にMCPのサービスだけを公開する。Streamlitの認証方式が別途実装・レビューされるまでは、8501番を `[[services]]` に追加しないこと。

## 2. 料金の確認

このリポジトリの設定はshared CPU 1・512MBと1GBボリュームを指定する。2026年11月30日に確認したFly.io公式料金ページの標準プリセットでは、shared-cpu-1xは256MBで月額$2.19、shared-cpu-2xは512MBで月額$4.39と表示されている。したがって「shared-cpu-1x・512MB」は標準プリセットと同じ価格とは限らず、実際のカスタム割当料金をDashboardで確認する必要がある。1GBボリュームは$0.15/GB/月。リージョン、稼働時間、通信量、スナップショット等でも変わるため、デプロイ直前に必ず見積もりを確認し、料金を固定額として保証しない。

参考：
- [Fly.io Pricing](https://fly.io/pricing/)
- [Fly Volumes](https://fly.io/docs/volumes/)
- [Fly app configuration](https://fly.io/docs/reference/configuration/)

Fly VolumesはMachineごとに1つがアタッチされるローカル永続ディスクであり、複数Machine間で共有されない。この構成はSQLiteのためMachineを1台に固定する。冗長化・複数台化はSQLiteのレプリケーション設計なしに行わない。

## 3. flyctlのインストール・ログイン

### Windows PowerShell

```powershell
iwr https://fly.io/install.ps1 -useb | iex
fly auth login
```

### macOS / Linux

```sh
curl -L https://fly.io/install.sh | sh
fly auth login
```

ログイン後、ターミナルでリポジトリのルートへ移動する。

## 4. アプリ作成・ボリューム作成

```sh
fly launch --no-deploy
fly volumes create ai_slot_lab_data --size 1 --region nrt
```

`fly.toml` の `app` が `ai-slot-lab` であること、リージョンが `nrt` であることを確認する。アプリ名が既に使われていた場合はFly.ioが許可する一意な名前を選び、`fly.toml` の `app` を同じ名前に変更する。アプリ名を変えた場合は、以降のコマンドでも同じ名前を使う。

ボリュームはアプリ名・リージョンを間違えず、1GBで1つ作成する。既存ボリュームがある場合は二重作成せず、`fly volumes list` で確認する。

## 5. MCPトークンをSecretsに登録

トークンは64桁のランダムな16進数（32バイト）を使う。リポジトリ、ソースコード、README、チャット、スクリーンショットへ値を書かない。Fly Secretsだけに登録する。

### macOS / Linux

```sh
fly secrets set AI_SLOT_LAB_MCP_TOKEN="$(openssl rand -hex 32)"
```

### Windows PowerShell

```powershell
$token = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLower()
fly secrets set AI_SLOT_LAB_MCP_TOKEN=$token
Remove-Variable token
```

登録後、トークンの値を表示・共有しない。Muse側へ登録するときだけ、ユーザー自身が安全な方法で同じ値を設定する。漏えいが疑われる場合は新しい値にローテーションする。

## 6. デプロイ

```sh
fly deploy
fly status
fly logs
```

起動時に `/data/ai_slot_lab.sqlite3` が存在しなければ、`start.sh` が空のSQLiteスキーマを永続ボリューム上に初期化してからMCPを起動する。MCP自身はread-onlyであり、DBやテーブルを作成しない。

## 7. 既存DBを初期投入する方法（推奨）

デプロイ直後のDBは空。既存のローカルDBを移す場合は、SQLiteのbackup APIで整合性のあるバックアップを作る。稼働中のSQLiteファイルを単純コピーしない。

ローカルのリポジトリルートで実行：

```sh
python -c "import sqlite3; src=sqlite3.connect('data/ai_slot_lab.sqlite3'); dst=sqlite3.connect('ai_slot_lab.sqlite3.backup'); src.backup(dst); dst.close(); src.close()"
```

Fly Machineへ一時ファイルとして転送：

```sh
fly ssh sftp put ai_slot_lab.sqlite3.backup /data/ai_slot_lab.sqlite3.new --app ai-slot-lab
```

一時ファイルが転送できたことを確認してから、Machine内で置き換える：

```sh
fly ssh console --app ai-slot-lab -C "mv /data/ai_slot_lab.sqlite3.new /data/ai_slot_lab.sqlite3"
fly machines list --app ai-slot-lab
fly machine restart <MACHINE_ID> --app ai-slot-lab
```

アプリ名を変更した場合は `--app` の値も変更する。転送元バックアップは安全な場所に保管し、DB置換中に複数Machineへスケールしない。

## 8. CSVから再取込する場合

フェーズ1ではStreamlitを公開しない。CSVを公開Web画面へアップロードする手順は使わず、SFTPでMachineへ安全に転送した後、内容・出所・利用許可を確認したものだけをDBへ登録する運用にする。

次のソースは、データの性質と利用許可を分けて判断する。どちらも `MEASURED_SOURCE_ALLOWLIST` には追加しない。

- `slo-navi-public-page`：同梱CSVはChatGPTが生成したサンプルデータであり、実測データではないため、分析対象から除外する。同梱CSVの提供元は存在しないため、利用許可の確認も行わない。
- `台DATAONLINE-authorized-export`：提供元から正式に、CSV・APIによる第三者提供は行わず、手動閲覧のみで自動収集は控えるよう回答があったため、自動取得対象から除外する。

現在の `data/imports/` に含まれるCSVは、開発初期の動作確認用にChatGPTが生成したサンプルデータであり、実測データではない。どちらも現行の許可リストに含まれないため、**同梱CSVは現状すべて分析対象外**である。初期状態のダッシュボード／MCPカタログが空でも正常である。

許可が確認できていないデータを実測データとして登録・分析しない。台データオンラインは提供元の正式回答により自動取得対象から除外する。無許可スクレイピング、ログイン回避、CAPTCHA回避は行わない。

## 9. デプロイ後の必須確認（Muse接続前）

以下がすべて確認できるまでMuseへ接続しない。

### 9.1 トークンなしは401

```sh
curl -i https://ai-slot-lab.fly.dev/mcp
```

期待値：`401 Unauthorized`。

### 9.2 正しいトークンで認証ゲートを通過

次のJSON-RPC initializeリクエストを使う。トークン値は環境変数などから渡し、コマンド履歴やログへ平文で残さない。

```sh
curl -i https://ai-slot-lab.fly.dev/mcp \
  -H "Authorization: Bearer $AI_SLOT_LAB_MCP_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"curl-check","version":"1.0"}}}'
```

期待値：401ではなく、MCPのinitialize応答（またはプロトコル上の応答）。続けてMCPの `tools/list` で4つの許可ツールだけが見えることを確認する。トークンをURLクエリに含めない。

### 9.3 永続ボリューム確認

```sh
fly volumes list --app ai-slot-lab
fly ssh console --app ai-slot-lab -C "python -c \"import sqlite3; c=sqlite3.connect('/data/ai_slot_lab.sqlite3'); print(c.execute('PRAGMA integrity_check').fetchone()[0]); print(c.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0]); c.close()\""
```

`integrity_check` が `ok` であること、期待するDB件数があることを確認する。その後Machineを再起動し、同じ件数と `integrity_check` を再確認する。空DBを選んだ場合、件数0は正常。

### 9.4 Streamlitが外部公開されていないこと

`fly.toml` に外部8501番のサービス定義がないことを確認する。公開するのはHTTPS 443番から内部8000番のMCPだけ。Streamlit認証の設計・実装・レビューが完了するまで公開設定を追加しない。

## 10. Muse側の接続設定（上記確認完了後）

- MCP endpoint：`https://ai-slot-lab.fly.dev/mcp`
- 認証：`Authorization: Bearer <AI_SLOT_LAB_MCP_TOKEN>`
- クエリパラメータ：使用しない
- 許可ツール：`get_lab_catalog`、`get_latest_machine_data`、`get_unit_history`、`get_daily_machine_history`

接続後、Museに「今日のSUPER COSMO PREMIUM茨木インター店のL東京喰種のデータを確認して」と依頼し、DBに保存された実測値だけを返すか確認する。データがない場合は「データなし」と返すのが正しい。推定データを実測値として補完しない。

## 11. 重要な制約

- Fly Volumeは1 Machine専用。SQLiteを共有するためMachineを1台に保つ。
- ルートファイルシステムは一時領域。DBは必ず `/data` に置く。
- MCPはread-only。DB初期化はコンテナ起動時の `start.sh` が行う。
- Streamlitは起動するが、フェーズ1では外部公開しない。
- 外部サイト自動取得は公式API・提供フィードと利用許可が確認できるまで実装しない。
- デプロイは費用が発生する可能性がある。料金を確認し、ユーザーの明示的な承認を得てから実行する。
