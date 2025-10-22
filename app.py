import datetime as dt
import streamlit as st

# 페이지 설정
st.set_page_config(page_title="우리의 100일", page_icon="💘", layout="centered")

# 💗 1) 하트 여러 개 만드는 코드
HEART_SPANS = "".join(
    f"<div class='heart' style='left:{i*8+3}vw; animation-delay:{i*0.8}s'>💗</div>"
    for i in range(12)
)

# 💗 2) 하트가 떨어지는 CSS 스타일
HEART_CSS = """
<style>
body {{
  background: linear-gradient(180deg, #fff6fb 0%%, #fdfdff 100%%);
}}
.heart {{ position: fixed; top: -10vh; font-size: 24px; animation: fall 8s linear infinite; opacity: .85 }}
@keyframes fall {{
  0%% {{ transform: translateY(-10vh) translateX(0) rotate(0deg); opacity: .9 }}
  100%% {{ transform: translateY(110vh) translateX(30px) rotate(360deg); opacity: 0 }}
}}
{hearts}
</style>
"""

# 💗 3) 위 두 가지를 화면에 표시
st.markdown(HEART_CSS.format(hearts=HEART_SPANS), unsafe_allow_html=True)

# 💗 4) 날짜 계산
first_date = st.sidebar.date_input("우리가 만난 날", value=dt.date.today() - dt.timedelta(days=100))
days = (dt.date.today() - first_date).days

# 💗 5) 제목 표시
st.markdown(
    f"<h1 style='text-align:center;'>우리의 <span style='color:#ff4b8a;'>{days}일</span> 이야기 💞</h1>",
    unsafe_allow_html=True
)

# 💗 6) 100일일 때 풍선 효과
if days == 100:
    st.success("🎉 오늘이 바로 100일! 함께여서 고마워 💖")
    st.balloons()
elif days > 100:
    st.info(f"100일을 넘은 지 {days - 100}일째 더 사랑 중 💕")
else:
    st.warning(f"100일까지 D-{100 - days} ✨ 기다리는 맛도 있지!")

# 💗 7) 사랑 이유
with st.expander("💌 내가 널 사랑하는 이유 5가지"):
    st.write("1. 네 웃음은 내 하루의 하이라이트")
    st.write("2. 함께 있을 때 시간이 가장 빨리 가")
    st.write("3. 사소한 것도 기억해주는 따뜻함")
    st.write("4. 힘들 때 내 편이 되어주는 든든함")
    st.write("5. 그냥 너라서 좋아 💗")

# 💗 8) 하단 문구
st.markdown("<div style='text-align:center; opacity:.6;'>Made with ❤️ by 정민</div>", unsafe_allow_html=True)
