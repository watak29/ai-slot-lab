import streamlit as st
import pandas as pd

st.set_page_config(page_title="AI SLOT LAB", page_icon="🎰", layout="wide")

st.title("🎰 AI SLOT LAB")
st.subheader("スーパーコスモプレミアム茨木インター店")
st.caption("L東京喰種 データ分析システム")

st.sidebar.title("分析メニュー")
menu = st.sidebar.selectbox("メニュー", ["データ分析", "台別ランキング", "店舗傾向"])
st.sidebar.info("対象機種：L東京喰種")

file = st.file_uploader("スロットデータCSVを読み込む", type=["csv"])

if file is not None:
    try:
        df = pd.read_csv(file)
    except Exception as e:
        st.error(f"CSVを読み込めませんでした。ファイル形式を確認してください。詳細：{e}")
        st.stop()

    # CSVの「diff枚」を内部標準名「diff」に変換
    aliases = {
        "diff枚": "diff", "差枚": "diff", "差枚数": "diff",
        "台番号": "unit", "回転数": "games", "総回転数": "games",
        "日付": "date", "店舗": "store", "店舗名": "store",
        "機種": "machine", "機種名": "machine", "出玉率": "rate",
    }
    df = df.rename(columns={c: aliases[c] for c in df.columns if c in aliases})

    required = ["date", "unit", "games", "diff"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        st.error("不足している列：" + ", ".join(missing))
        st.write("読み込んだ列名：", list(df.columns))
        st.info("必要な列：date（日付）、unit（台番号）、games（回転数）、diff枚（差枚数）")
        st.stop()

    for col in ["unit", "games", "diff"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if "rate" in df.columns:
        df["rate"] = pd.to_numeric(df["rate"], errors="coerce")

    df = df.dropna(subset=["unit", "games", "diff"]).copy()
    if df.empty:
        st.warning("分析できるデータがありません。CSVの数値を確認してください。")
        st.stop()

    df["unit"] = df["unit"].astype(int)
    df["games"] = df["games"].astype(int)
    df["diff"] = df["diff"].astype(int)

    st.success(f"CSV読み込み成功：{len(df)}件")
    if "store" in df.columns and df["store"].notna().any():
        st.caption(f"店舗：{df['store'].dropna().iloc[0]}")
    if "machine" in df.columns and df["machine"].notna().any():
        st.caption(f"機種：{df['machine'].dropna().iloc[0]}")

    if menu == "データ分析":
        st.header("日別データ分析")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("登録台数", f"{len(df)}台")
        c2.metric("平均差枚", f"{df['diff'].mean():+.0f}枚")
        c3.metric("プラス台割合", f"{(df['diff'] > 0).mean() * 100:.1f}%")
        c4.metric("平均回転数", f"{df['games'].mean():,.0f}G")
        st.subheader("差枚数ランキング")
        st.dataframe(df.sort_values("diff", ascending=False), use_container_width=True, hide_index=True)
        st.bar_chart(df.sort_values("diff", ascending=False).set_index("unit")["diff"])

    elif menu == "台別ランキング":
        st.header("台別ランキング")
        ranking = df.groupby("unit").agg(
            平均回転数=("games", "mean"),
            平均差枚=("diff", "mean"),
            データ件数=("diff", "count")
        ).reset_index().sort_values("平均差枚", ascending=False)
        st.dataframe(ranking, use_container_width=True, hide_index=True)
        st.bar_chart(ranking.set_index("unit")["平均差枚"])

    elif menu == "店舗傾向":
        st.header("店舗データ分析")
        daily = df.groupby("date").agg(
            平均差枚=("diff", "mean"),
            平均回転数=("games", "mean"),
            プラス台数=("diff", lambda x: int((x > 0).sum())),
            登録台数=("diff", "count")
        ).sort_index()
        st.line_chart(daily[["平均差枚", "平均回転数"]])
        st.dataframe(daily, use_container_width=True)

    st.caption("※設定推測・狙い台は、実績データに基づく参考分析です。設定を確定するものではありません。")

else:
    st.info("CSVデータをアップロードしてください。")
    st.markdown("""
    ### 今後の開発予定
    - 毎日のデータ自動収集
    - 東京喰種の設定推測
    - 店舗の投入傾向分析
    - 狙い台ランキング
    - AI反省会
    """)

st.caption("AI SLOT LAB | Version 0.2")
