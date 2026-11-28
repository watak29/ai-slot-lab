
import streamlit as st
import pandas as pd

st.set_page_config(
    page_title="AIスロット研究所",
    page_icon="🎰",
    layout="wide"
)

st.title("🎰 AI SLOT LAB")
st.subheader("スーパーコスモプレミアム茨木インター店")
st.caption("L東京喰種 データ分析システム")

st.sidebar.title("分析メニュー")
menu = st.sidebar.selectbox(
    "メニュー",
    ["データ分析", "台別ランキング", "店舗傾向"]
)

st.sidebar.info("対象機種：L東京喰種")

file = st.file_uploader("スロットデータCSVを読み込む", type=["csv"])

if file is not None:
    df = pd.read_csv(file)

    required = ["date", "unit", "games", "diff"]
    missing = [c for c in required if c not in df.columns]

    if missing:
        st.error("不足している列：" + ", ".join(missing))
        st.stop()

    for col in ["unit", "games", "diff"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["unit", "games", "diff"])

    if menu == "データ分析":
        st.header("日別データ分析")

        st.metric("登録台数", f"{len(df)}台")
        st.metric("平均差枚", f"{df['diff'].mean():+.0f}枚")
        st.metric(
            "プラス台割合",
            f"{(df['diff'] > 0).mean() * 100:.1f}%"
        )

        st.dataframe(df, use_container_width=True)

    elif menu == "台別ランキング":
        st.header("台別ランキング")

        ranking = df.groupby("unit").agg(
            平均回転数=("games", "mean"),
            平均差枚=("diff", "mean"),
            データ件数=("diff", "count")
        ).reset_index()

        ranking = ranking.sort_values(
            "平均差枚", ascending=False
        )

        st.dataframe(ranking, use_container_width=True)
        st.bar_chart(ranking.set_index("unit")["平均差枚"])

    elif menu == "店舗傾向":
        st.header("店舗データ分析")

        daily = df.groupby("date").agg(
            平均差枚=("diff", "mean"),
            平均回転数=("games", "mean")
        )

        st.line_chart(daily)
        st.dataframe(daily, use_container_width=True)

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

st.caption("AI SLOT LAB | Version 0.1")
