import streamlit as st
import random
import time

# 페이지 설정
st.set_page_config(page_title="점심 메뉴 도트 게임", page_icon="🎮", layout="centered")

st.title("🎮 점심메뉴 도트게임 🍱")

# 메뉴 리스트
menus = [
    {"name": "🍛 카레", "desc": "따뜻한 일본식 카레"},
    {"name": "🍔 햄버거", "desc": "든든한 패티와 바삭한 감자튀김"},
    {"name": "🍣 초밥", "desc": "신선한 회 한입"},
    {"name": "🍜 라멘", "desc": "국물까지 완벽한 일본식 라멘"},
    {"name": "🍗 치킨", "desc": "바삭한 황금치킨"},
    {"name": "🍕 피자", "desc": "치즈 듬뿍 이탈리안 피자"},
    {"name": "🥗 샐러드", "desc": "건강하게 한끼"},
    {"name": "🥟 만두", "desc": "한입에 쏙! 따끈한 만두"},
    {"name": "🥩 돈까스", "desc": "겉바속촉 미하무 돈까스"},
    {"name": "🍜 칼국수", "desc": "따뜻한 국물 한입"},
]

# 캐릭터 (도트 스타일 이모지)
character = "🧍‍♂️"

# 게임 상태
if "started" not in st.session_state:
    st.session_state["started"] = False
if "current_menu" not in st.session_state:
    st.session_state["current_menu"] = None

# 게임 시작 버튼
if not st.session_state["started"]:
    st.markdown("도트 캐릭터가 메뉴판 앞에서 고민 중입니다 🤔")
    if st.button("게임 시작 🎲"):
        st.session_state["started"] = True
        st.rerun()  # ← 여기!
else:
    st.markdown("**⏳ 메뉴 선택 중...** (잠시 기다리세요!)")

    # 도트 캐릭터 움직이기 (간단한 애니메이션)
    placeholder = st.empty()
    for i in range(10):
        step = "👉" if i % 2 == 0 else "👈"
        placeholder.markdown(f"{step} {character} {step}")
        time.sleep(0.2)
    placeholder.empty()

    # 랜덤 메뉴 선택
    chosen = random.choice(menus)
    st.session_state["current_menu"] = chosen

    st.success(f"🎉 오늘의 점심은 **{chosen['name']}** 입니다!")
    st.caption(chosen["desc"])

    if st.button("다시 하기 🔁"):
        st.session_state["started"] = False
        st.session_state["current_menu"] = None
        st.rerun()  # ← 여기!
