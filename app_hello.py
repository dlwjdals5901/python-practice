import streamlit as st

st.title("안녕, Streamlit! 🥳")
name = st.text_input("이름을 입력해보세요:")
if st.button("인사하기"):
    if name.strip():
        st.success(f"{name}님, 환영합니다!")
    else:
        st.warning("이름을 입력해주세요.")
