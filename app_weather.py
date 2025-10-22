import streamlit as st
import pandas as pd
import requests

st.set_page_config(page_title="점심메뉴 추천기", page_icon="🍱", layout="centered")
st.title("점심메뉴 추천기 0.3 (실제 날씨 + CSV + TOP3) 🌦️")

# ── 날씨 가져오기 (Open-Meteo) ──────────────────────────────
@st.cache_data(show_spinner=False)
def fetch_weather(lat, lon):
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,precipitation"
        "&hourly=temperature_2m,precipitation_probability"
        "&timezone=auto"
    )
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    data = r.json()
    temp = data.get("current", {}).get("temperature_2m", 20.0)
    probs = data.get("hourly", {}).get("precipitation_probability", [])
    rain_prob = sum(probs[:6]) / min(6, len(probs)) if probs else 0.0
    return float(temp), float(rain_prob)

# ── 좌표 입력(서울 기본) ────────────────────────────────────
col1, col2 = st.columns(2)
with col1:
    lat = st.number_input("위도(°)", value=37.5665, format="%.6f")
with col2:
    lon = st.number_input("경도(°)", value=126.9780, format="%.6f")

# ── 메뉴 CSV 불러오기(업로드 없으면 기본 파일 사용) ──────────────
uploaded = st.file_uploader("메뉴 CSV 업로드(미업로드 시 기본 menus_sample.csv 사용)", type=["csv"])
if uploaded:
    menus = pd.read_csv(uploaded)
else:
    try:
        menus = pd.read_csv("menus_sample.csv")
    except FileNotFoundError:
        st.error("menus_sample.csv 파일이 없습니다. 먼저 CSV를 만들어 주세요.")
        st.stop()

st.caption("※ 컬럼 예시: name, category, spicy, hot, heaviness, soup, price (spicy/hot/heaviness/soup는 0~1 사이)")

st.write("메뉴 미리보기:")
st.dataframe(menus, use_container_width=True, height=240)

weekday = st.selectbox("요일", ["월","화","수","목","금","토","일"])
male_ratio = st.slider("남성 비율(%)", 0, 100, 50, 5)

# ── 추천 로직 ────────────────────────────────────────────────
def score_menu(row, temp, rain_prob):
    s = 0.0
    # 덥다(>=25): 시원/가벼움 선호 → hot/heaviness 낮을수록 가산
    if temp >= 25:
        s += (1 - float(row.get("hot", 0.5))) + (1 - float(row.get("heaviness", 0.5)))
    # 춥다(<=10) 또는 비(>=50%): 따뜻/국물/포만감 가산
    if temp <= 10 or rain_prob >= 50:
        s += float(row.get("hot", 0.5)) + float(row.get("soup", 0.5)) + float(row.get("heaviness", 0.5))
    # 가격 낮을수록 약간 가산 (결측값 보호)
    price = float(row.get("price", 10000) or 10000)
    s += (12000 - price) / 3000 * 0.3
    return s

if st.button("추천 보기"):
    try:
        temp, rain_prob = fetch_weather(lat, lon)
        df = menus.copy()
        df["score"] = df.apply(lambda r: score_menu(r, temp, rain_prob), axis=1)
        df = df.sort_values("score", ascending=False)

        st.success(f"날씨 기반 추천 (기온 {temp:.1f}°C / 비 {rain_prob:.0f}%)")

        # TOP 3 카드 표시
        top3 = df.head(3).reset_index(drop=True)
        st.subheader("오늘의 TOP 3 ✨")
        for i, row in top3.iterrows():
            with st.container(border=True):
                st.markdown(f"### {i+1}위 · {row['name']}")
                st.write(f"분류: {row.get('category','-')} · 가격: {int(row.get('price',0)):,}원")
                st.progress(min(max(row['score'] / (top3['score'].max() or 1), 0), 1))

        with st.expander("전체 순위표 보기"):
            st.dataframe(df, use_container_width=True)
    except Exception as e:
        st.error(f"오류 발생: {e}")
