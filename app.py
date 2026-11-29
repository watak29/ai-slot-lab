from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from storage import Database

JST = timezone(timedelta(hours=9))

st.set_page_config(page_title="AI SLOT LAB", page_icon="🎰", layout="wide")
st.title("🎰 AI SLOT LAB")
st.caption("台データの変化を保存し、台別履歴と店舗傾向を分析する個人用ツール")

DB_PATH = os.environ.get("AI_SLOT_LAB_DB", "data/ai_slot_lab.sqlite3")
db = Database(DB_PATH)

# Import bundled, previously reviewed CSV files automatically on app startup.
# Event-hash deduplication makes this safe across Streamlit reruns/restarts.
AUTO_IMPORT_DIR = Path(__file__).parent / "data" / "imports"
auto_import_summary = {"inserted": 0, "duplicates": 0, "files": 0}
if AUTO_IMPORT_DIR.exists():
    try:
        from provider_adapter import read_csv_records
        from provider_adapter import is_estimated_source
        for csv_path in sorted(AUTO_IMPORT_DIR.glob("*.csv")):
            records = list(read_csv_records(csv_path))
            # Estimated/demo rows are retained as reference files but never
            # silently mixed into measured-data dashboards.
            measured_records = [r for r in records if not is_estimated_source(r.get("source"))]
            if measured_records:
                result = db.save_snapshots(measured_records)
                auto_import_summary["inserted"] += result["inserted"]
                auto_import_summary["duplicates"] += result["duplicates"]
                auto_import_summary["files"] += 1
    except Exception as exc:
        st.error(f"同梱CSVの自動取込に失敗しました：{type(exc).__name__}: {exc}")
if AUTO_IMPORT_DIR.exists():
    from provider_adapter import is_estimated_source, read_csv_records
    estimated_rows = 0
    for csv_path in sorted(AUTO_IMPORT_DIR.glob("*.csv")):
        try:
            estimated_rows += sum(1 for row in read_csv_records(csv_path) if is_estimated_source(row.get("source")))
        except Exception:
            pass
    if estimated_rows:
        st.warning(f"推定・サンプル扱いのデータ {estimated_rows}件は、実測データの集計から除外しています。")
if auto_import_summary["files"]:
    st.caption(
        f"同梱CSV自動取込：新規 {auto_import_summary['inserted']}件 / "
        f"重複スキップ {auto_import_summary['duplicates']}件"
    )

with st.sidebar:
    st.header("分析メニュー")
    page = st.radio("メニュー", ["ホーム", "東京喰種分析", "データ取込", "台別履歴", "ランキング", "店舗傾向", "データ品質", "収集状況", "設定・バックアップ"])
    st.caption("対象：SUPER COSMO PREMIUM茨木インター店 / L東京喰種")
    st.caption("実際に取り込んだデータのみ表示します。")
    st.caption("対象データ：許可されたデータ提供元から取得した実データのみ")
    st.caption("自動確認間隔：5分（collector.py を別プロセスで起動）")

runs = db.collection_runs(limit=1)
latest_run = runs[0] if runs else None
if latest_run:
    status_label = "正常" if latest_run["status"] == "success" else "エラー"
    st.caption(f"最終収集：{latest_run['finished_at']} / {status_label} / {latest_run.get('message') or ''}")
else:
    st.info("まだ収集履歴がありません。データ取得元は未接続です。")

stores = db.list_stores()
if page == "ホーム":
    st.subheader("今日の状況")
    st.caption("SUPER COSMO PREMIUM茨木インター店｜保存済み実データ")
    if not stores:
        st.info("データがまだありません。まずは「データ取込」からCSVを追加してください。")
        st.download_button(
            "CSVテンプレートをダウンロード",
            data="source,store,machine,unit_no,business_date,observed_at,games,diff,bb,rb,art\\n",
            file_name="ai_slot_lab_template.csv",
            mime="text/csv",
        )
    else:
        preferred_store = next((name for name in stores if "茨木" in name), stores[0])
        selected_store = st.selectbox(
            "店舗", stores, index=stores.index(preferred_store), key="home_store"
        )
        machines = db.list_machines(selected_store)
        ghoul_index = next((i for i, name in enumerate(machines) if "東京喰種" in name), 0)
        selected_machine = st.selectbox(
            "機種", machines, index=ghoul_index, key="home_machine"
        )
        if "東京喰種" not in selected_machine:
            st.info(
                "この店舗の東京喰種データはまだありません。現在は登録済みの別機種データを表示しています。"
                "東京喰種の実測CSVを取り込むと、機種を選択して分析できます。"
            )
        home_frame = pd.DataFrame(db.latest_per_unit(selected_store, selected_machine))
        if home_frame.empty:
            st.info("選択した機種の台データはまだありません。")
        else:
            diff_values = home_frame["diff"].dropna()
            game_values = home_frame["games"].dropna()
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("登録台数", f"{len(home_frame)}台")
            c2.metric("平均差枚", f"{diff_values.mean():+.0f}枚" if not diff_values.empty else "未取得")
            c3.metric("平均回転数", f"{game_values.mean():,.0f}G" if not game_values.empty else "未取得")
            c4.metric("差枚プラス", f"{int((diff_values > 0).sum())}台" if not diff_values.empty else "未取得")
            st.subheader("最新の台データ")
            cols = [col for col in [
                "unit_no", "business_date", "observed_at", "games", "diff", "bb", "rb", "art"
            ] if col in home_frame]
            labels = {
                "unit_no": "台番号", "business_date": "営業日", "observed_at": "観測時刻",
                "games": "回転数", "diff": "差枚", "bb": "BB", "rb": "RB", "art": "AT/ART",
            }
            st.dataframe(
                home_frame[cols].rename(columns=labels),
                use_container_width=True,
                hide_index=True,
            )
            if not diff_values.empty:
                st.subheader("差枚ランキング")
                ranked = home_frame.dropna(subset=["diff"]).sort_values("diff", ascending=False)
                st.bar_chart(ranked.set_index("unit_no")["diff"])
            st.caption("表示内容は保存済みデータの集計です。設定推測や翌日の予測とは区別しています。")

elif page == "データ取込" or page == "CSVデータ取込":
    st.subheader("CSVデータを取り込む")
    st.write("データ提供元から正規の方法で取得したCSVを選択してください。取り込んだ実測値はSQLiteに保存され、台別履歴・ランキングに反映されます。")
    st.caption("必須列：source, store, machine, unit_no, business_date, observed_at。未取得の数値は空欄のままで保存します。")
    template = "source,store,machine,unit_no,business_date,observed_at,games,diff,bb,rb,art,max_medals,total_starts,combined_probability,art_probability,payout_rate\n"
    st.download_button("入力用CSVテンプレートをダウンロード", data=template, file_name="ai_slot_lab_import_template.csv", mime="text/csv")
    uploaded = st.file_uploader("台データCSVを選択", type=["csv"], help="UTF-8またはUTF-8 BOM付きCSV")
    if uploaded is not None:
        st.caption(f"選択ファイル：{uploaded.name}（{uploaded.size:,} bytes）")
        try:
            preview = pd.read_csv(uploaded, encoding="utf-8-sig")
            st.caption(f"読み込みプレビュー：{len(preview):,}行")
            st.dataframe(preview.head(8), use_container_width=True, hide_index=True)
            uploaded.seek(0)
        except Exception as exc:
            st.error(f"CSVをプレビューできません：{type(exc).__name__}: {exc}")
        if st.button("このCSVをデータベースに取り込む", type="primary"):
            try:
                from provider_adapter import read_csv_records
                with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as temp_file:
                    temp_file.write(uploaded.getvalue())
                    temp_path = Path(temp_file.name)
                try:
                    records = list(read_csv_records(temp_path))
                    if not records:
                        st.warning("CSVに取り込めるデータ行がありません。")
                    else:
                        result = db.save_snapshots(records)
                        st.success(f"取込完了：新規 {result['inserted']:,}件 / 重複 {result['duplicates']:,}件")
                        st.info("左側の「ダッシュボード」で店舗・機種を選ぶと、取り込んだ台データを確認できます。")
                finally:
                    temp_path.unlink(missing_ok=True)
            except Exception as exc:
                st.error(f"取込に失敗しました：{type(exc).__name__}: {exc}")

if page == "設定・バックアップ" or page == "DBメンテナンス":
    st.subheader("データベースの保全")
    checks = db.integrity_check()
    if checks == ["ok"]:
        st.success("SQLite整合性チェック：正常")
    else:
        st.error("SQLite整合性チェックで問題を検出しました")
        st.code("\n".join(checks))

    st.caption(f"DBスキーマバージョン：{db.schema_version()}")
    st.caption("バックアップはSQLiteのオンラインバックアップ機能で作成します。アプリを閉じずに実行できます。")
    if st.button("最新のデータベースをバックアップ", type="primary"):
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                backup_path = db.backup_to(Path(temp_dir) / "ai_slot_lab_backup.sqlite3")
                st.session_state["slotlab_backup_bytes"] = backup_path.read_bytes()
            st.session_state["slotlab_backup_filename"] = (
                f"ai_slot_lab_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sqlite3"
            )
            st.success(f"バックアップを作成しました（{len(st.session_state['slotlab_backup_bytes']):,} bytes）。下のボタンから保存できます。")
        except Exception as exc:
            st.error(f"バックアップに失敗しました：{type(exc).__name__}: {exc}")

    if st.session_state.get("slotlab_backup_bytes"):
        st.download_button(
            "SQLiteバックアップをダウンロード",
            data=st.session_state["slotlab_backup_bytes"],
            file_name=st.session_state.get("slotlab_backup_filename", "ai_slot_lab_backup.sqlite3"),
            mime="application/vnd.sqlite3",
        )

    st.caption("バックアップファイルは安全な場所に保管してください。復元する場合は、アプリを停止してからDBファイルを置き換えてください。")

elif page == "収集状況":
    st.subheader("データ収集ログ")
    active_lease = db.collector_lease_status()
    if active_lease:
        expires = datetime.fromisoformat(active_lease["expires_at"].replace("Z", "+00:00")).astimezone(JST)
        st.warning(f"別の収集プロセスが実行中です。リース期限：{expires:%Y-%m-%d %H:%M:%S} JST")
    else:
        st.success("現在、収集プロセスは実行中ではありません。")
    log_rows = db.collection_runs(limit=100)
    if log_rows:
        st.dataframe(pd.DataFrame(log_rows), use_container_width=True, hide_index=True)
    else:
        st.info("収集ログはありません。")
    st.code("python collector.py --interval 300", language="bash")
    st.caption("このコマンドは別プロセスで実行します。許可済みの adapter がない状態では取得エラーを記録し、外部サイトにはアクセスしません。")

elif page == "データ品質":
    st.subheader("データ品質・観測時刻")
    if not stores:
        st.warning("品質を確認できる実データはまだありません。架空データは作成していません。")
    else:
        with st.sidebar:
            quality_store = st.selectbox("品質確認 店舗", stores, key="quality_store")
            quality_machines = db.list_machines(quality_store)
            quality_machine = st.selectbox("品質確認 機種", quality_machines, key="quality_machine")
        quality = db.quality_summary(quality_store, quality_machine)
        q1, q2, q3 = st.columns(3)
        q1.metric("保存レコード", f"{quality['total_rows']:,}件")
        q2.metric("対象台数", f"{quality['units']:,}台")
        diff_info = quality["fields"]["diff"]
        q3.metric("差枚の取得率", f"{diff_info['known'] / quality['total_rows'] * 100:.1f}%" if quality['total_rows'] else "—")

        labels = {
            "games": "回転数", "diff": "差枚", "bb": "BB", "rb": "RB", "art": "ART",
            "max_medals": "最大獲得", "total_starts": "総スタート数",
            "combined_probability": "合算確率", "art_probability": "ART確率", "payout_rate": "出玉率",
        }
        quality_rows = []
        for field, values in quality["fields"].items():
            known = values["known"]
            total = quality["total_rows"]
            quality_rows.append({
                "項目": labels[field], "取得済み": known, "未取得": values["missing"],
                "取得率": f"{known / total * 100:.1f}%" if total else "—",
            })
        st.dataframe(pd.DataFrame(quality_rows), use_container_width=True, hide_index=True)

        latest = quality.get("latest_observed_at")
        if latest:
            latest_dt = datetime.fromisoformat(latest.replace("Z", "+00:00"))
            now_utc = datetime.now(timezone.utc)
            age_seconds = (now_utc - latest_dt.astimezone(timezone.utc)).total_seconds()
            local_text = latest_dt.astimezone(JST).strftime("%Y-%m-%d %H:%M:%S JST")
            if age_seconds >= 0:
                age_minutes = int(age_seconds // 60)
                st.info(f"最終観測：{local_text} / 観測から {age_minutes:,} 分経過")
            else:
                st.warning(f"最終観測：{local_text} / 観測時刻が現在時刻より未来です。時刻設定を確認してください。")
        else:
            st.info("観測時刻はまだありません。")
        st.caption("取得率は保存済みレコードに対する値です。未取得項目を0として扱わず、鮮度の合否もしきい値で勝手に判定しません。")

elif page == "東京喰種分析" or page == "東京喰種専用":
    st.subheader("🩸 L東京喰種 専用分析")
    st.caption("東京喰種の実測データだけを抽出します。データがない場合、他機種の数値を混ぜません。")
    if not stores:
        st.warning("東京喰種の実データはまだ登録されていません。")
    else:
        ghoul_matches = {}
        for store_name in stores:
            matched = [name for name in db.list_machines(store_name) if "東京喰種" in name]
            if matched:
                ghoul_matches[store_name] = matched
        if not ghoul_matches:
            st.warning("現在のデータベースにL東京喰種の台データがありません。")
            st.info("登録済みCSVは他機種のデータです。東京喰種の実測CSVを取り込むと、この画面に台番号別の分析が表示されます。")
            template = "source,store,machine,unit_no,business_date,observed_at,diff,games,bb,rb,art,combined_probability,art_probability,payout_rate,max_medals,total_starts\n"
            st.download_button("東京喰種データ用CSVテンプレート", data=template, file_name="tokyo_ghoul_data_template.csv", mime="text/csv")
            st.caption("CSV取込メニューから実測値を入力して取り込めます。未取得項目は空欄でOKです。")
        else:
            ghoul_store = st.selectbox("店舗", list(ghoul_matches.keys()), key="ghoul_store")
            ghoul_machine = st.selectbox("機種", ghoul_matches[ghoul_store], key="ghoul_machine")
            rows = db.latest_per_unit(ghoul_store, ghoul_machine)
            frame = pd.DataFrame(rows)
            if not frame.empty:
                a, b, c, d = st.columns(4)
                a.metric("登録台数", f"{len(frame)}台")
                known_diff = frame["diff"].dropna()
                b.metric("平均差枚", f"{known_diff.mean():+.0f}枚" if not known_diff.empty else "未取得")
                known_games = frame["games"].dropna()
                c.metric("平均回転数", f"{known_games.mean():,.0f}G" if not known_games.empty else "未取得")
                d.metric("差枚プラス", f"{int((known_diff > 0).sum())}台" if not known_diff.empty else "未取得")
                display_cols = ["unit_no", "business_date", "observed_at", "games", "diff", "bb", "rb", "art", "max_medals", "combined_probability"]
                st.dataframe(frame[[col for col in display_cols if col in frame]].rename(columns={"unit_no":"台番号", "business_date":"営業日", "observed_at":"観測時刻", "games":"回転数", "diff":"差枚", "bb":"BB", "rb":"RB", "art":"AT/ART", "max_medals":"最大獲得", "combined_probability":"合算確率"}), use_container_width=True, hide_index=True)
                st.subheader("台番号別・差枚ランキング")
                ranked = frame.dropna(subset=["diff"]).sort_values("diff", ascending=False)
                if not ranked.empty:
                    st.dataframe(ranked[["unit_no", "games", "diff"]].rename(columns={"unit_no":"台番号", "games":"回転数", "diff":"差枚"}), use_container_width=True, hide_index=True)
                    st.bar_chart(ranked.set_index("unit_no")["diff"])
                else:
                    st.info("差枚データがないため、ランキングはまだ作成できません。")
                st.subheader("営業日別の台データ推移")
                from analytics import summarize_daily_machine
                daily_rows = db.latest_daily_snapshots(ghoul_store, ghoul_machine)
                daily_summary = summarize_daily_machine(daily_rows)
                if daily_summary:
                    daily_frame = pd.DataFrame(daily_summary)
                    st.caption("各営業日・各台の最終観測値を集計。未取得値は平均・プラス率の分母から除外しています。")
                    trend_cols = ["business_date", "units", "diff_known_units", "average_diff", "positive_units", "positive_rate", "average_games"]
                    trend_labels = {
                        "business_date": "営業日", "units": "対象台数",
                        "diff_known_units": "差枚取得台数", "average_diff": "平均差枚",
                        "positive_units": "プラス台数", "positive_rate": "プラス率",
                        "average_games": "平均回転数",
                    }
                    display_daily = daily_frame[trend_cols].rename(columns=trend_labels)
                    st.dataframe(display_daily, use_container_width=True, hide_index=True)
                    chart_frame = daily_frame.set_index("business_date")
                    st.markdown("**日別平均差枚（取得済み台のみ）**")
                    st.line_chart(chart_frame[["average_diff"]])
                    st.markdown("**日別プラス台率（差枚取得済み台のみ）**")
                    st.line_chart(chart_frame[["positive_rate"]])
                    st.markdown("**日別平均回転数（取得済み台のみ）**")
                    st.line_chart(chart_frame[["average_games"]])
                else:
                    st.info("営業日別の履歴がまだありません。複数日の実測CSVを取り込むと推移を確認できます。")
                st.caption("設定推測は実測値と機種別の公表スペックがそろってから追加します。現時点で設定を断定しません。")

elif not stores:
    st.warning("実データはまだ登録されていません。架空データは表示していません。")
    st.markdown(
        """
        **現在できること**
        - SQLiteへの永続保存
        - 同一内容の重複登録防止
        - 台別履歴・ランキング・収集エラーの記録
        - 許可されたデータ取得アダプターを接続後、5分間隔で新しい変化を保存

        **まだできないこと**
        - 台データオンラインからの自動取得（提供元の許可と正式な取得手段が未確認）
        """
    )
else:
    with st.sidebar:
        store = st.selectbox("店舗", stores)
        machines = db.list_machines(store)
        machine = st.selectbox("機種", machines) if machines else None

    if page == "ダッシュボード":
        st.subheader("最新データ")
        if machine:
            rows = db.latest_per_unit(store, machine)
            frame = pd.DataFrame(rows)
            if not frame.empty:
                c1, c2, c3 = st.columns(3)
                c1.metric("登録台数", f"{len(frame)}台")
                known_diff = frame["diff"].dropna()
                c2.metric("平均差枚", f"{known_diff.mean():+.0f}枚" if not known_diff.empty else "未取得")
                known_games = frame["games"].dropna()
                c3.metric("平均回転数", f"{known_games.mean():,.0f}G" if not known_games.empty else "未取得")
                show_cols = [c for c in ["unit_no", "business_date", "observed_at", "games", "diff", "bb", "rb", "art", "max_medals", "combined_probability"] if c in frame]
                st.dataframe(frame[show_cols].rename(columns={"unit_no":"台番号", "business_date":"営業日", "observed_at":"観測時刻", "games":"回転数", "diff":"差枚", "bb":"BB", "rb":"RB", "art":"ART", "max_medals":"最大獲得", "combined_probability":"合算確率"}), use_container_width=True, hide_index=True)
            else:
                st.info("この機種のデータはまだありません。")

    elif page == "台別履歴":
        st.subheader("台別の変化履歴")
        units = db.list_units(store, machine) if machine else []
        if units:
            unit = st.selectbox("台番号", units)
            history = db.query_snapshots(store, machine, unit, limit=1000)
            frame = pd.DataFrame(list(reversed(history)))
            if not frame.empty:
                st.caption(f"保存された変化：{len(frame)}件")
                if frame["diff"].notna().any():
                    st.line_chart(frame.set_index("observed_at")["diff"], y_label="差枚")
                st.dataframe(frame[[c for c in ["business_date", "observed_at", "games", "diff", "bb", "rb", "art", "max_medals", "combined_probability", "art_probability"] if c in frame]], use_container_width=True, hide_index=True)
        else:
            st.info("台別履歴はまだありません。")

    elif page == "ランキング" or page == "台ランキング":
        st.subheader("台ランキング（保存済みデータ）")
        rows = db.latest_per_unit(store, machine) if machine else []
        frame = pd.DataFrame(rows)
        if not frame.empty and frame["diff"].notna().any():
            ranked = frame.dropna(subset=["diff"]).sort_values("diff", ascending=False)
            st.dataframe(ranked[["unit_no", "business_date", "games", "diff"]].rename(columns={"unit_no":"台番号", "business_date":"営業日", "games":"回転数", "diff":"最新差枚"}), use_container_width=True, hide_index=True)
            st.bar_chart(ranked.set_index("unit_no")["diff"])
        else:
            st.info("差枚データがそろっていないため、ランキングは表示できません。")

    elif page == "店舗傾向":
        st.subheader("店舗の日別傾向")
        daily_rows = db.latest_daily_snapshots(store, machine) if machine else []
        daily_frame = pd.DataFrame(daily_rows)
        if not daily_frame.empty:
            daily_frame["business_date"] = pd.to_datetime(daily_frame["business_date"])
            summary = daily_frame.groupby("business_date").agg(
                登録台数=("unit_no", "nunique"),
                平均差枚=("diff", "mean"),
                合計差枚=("diff", lambda values: values.sum(min_count=1)),
                プラス台数=("diff", lambda values: int((values.dropna() > 0).sum())),
                差枚判明台数=("diff", "count"),
                平均回転数=("games", "mean"),
            )
            summary["プラス台割合"] = (
                summary["プラス台数"] / summary["差枚判明台数"].replace(0, pd.NA) * 100
            )
            c1, c2, c3 = st.columns(3)
            c1.metric("分析日数", f"{len(summary)}日")
            c2.metric("最新日の登録台数", f"{int(summary.iloc[-1]['登録台数'])}台")
            latest_rate = summary.iloc[-1]["プラス台割合"]
            c3.metric("最新日のプラス台割合", f"{latest_rate:.1f}%" if pd.notna(latest_rate) else "未取得")
            chart_cols = [col for col in ["平均差枚", "合計差枚"] if summary[col].notna().any()]
            if chart_cols:
                st.line_chart(summary[chart_cols])
            st.dataframe(summary.reset_index().rename(columns={"business_date": "営業日"}),
                         use_container_width=True, hide_index=True)
            st.caption("各営業日・各台の最後に観測した値を使い、5分ごとの途中経過を重複カウントしません。")
        else:
            st.info("店舗傾向を分析するデータがまだありません。")

st.divider()
st.caption("AI SLOT LAB v1.1 | 未取得・不明な数値はゼロに置き換えず、空欄のまま扱います。")
