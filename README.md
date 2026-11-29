# AI SLOT LAB

SQLiteを使ってスロット台データの観測履歴を保存・確認する個人用プロトタイプです。

## 現在の実装範囲

- Streamlitの分析画面（ダッシュボード、台別履歴、台ランキング、店舗傾向、データ品質、収集状況、DBメンテナンス）
- SQLite永続保存、WAL、トランザクション
- 観測イベントのハッシュによる重複登録防止
- 台別・営業日別の履歴参照
- 未取得値は0ではなくNULLとして保存
- 整数・有限数値の入力検証
- CSV列名の重複検出、営業日の形式検証、タイムゾーン付き観測時刻の検証
- SQLite整合性チェックとオンラインバックアップ
- unittestによる保存・重複防止・履歴・品質集計・バックアップの回帰テスト

## 起動

Python 3.10以上を推奨します。

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

DBの保存先は `AI_SLOT_LAB_DB` 環境変数で変更できます。既定値は `data/ai_slot_lab.sqlite3` です。

## テスト

```bash
python -m unittest discover -s tests -v
```

GitHub Actionsでも同じunittestを実行します。

## 実データ取得について

台データオンライン等の外部サービスからの自動取得は、利用規約・契約上の許可・公式APIまたは提供フィードを確認できていません。そのため現時点では接続していません。許可のないスクレイピング、ログイン情報の流用、CAPTCHAやアクセス制御の回避は行いません。

現在のリポジトリには、実データを返す取得アダプター／collectorの完成実装は含まれていません。外部データが未接続の間、アプリに実データや設定推測結果があるようには表示しません。

## 注意

- このプロトタイプは遊技結果の記録・集計用であり、設定や将来の勝敗を保証・断定するものではありません。
- Streamlit Community Cloudなど一時ファイルシステムではSQLiteの永続性が保証されません。長期運用では永続ディスクまたは外部DBを使用してください。
- バックアップには台データが含まれる可能性があるため、安全な場所に保管してください。
