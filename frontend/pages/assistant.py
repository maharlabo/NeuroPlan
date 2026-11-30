import streamlit as st


def render():
    st.markdown('<div class="title">ИИ-помощник</div><p class="subtitle">Спроси о приоритетах, нагрузке или расписании.</p>',unsafe_allow_html=True)
    st.markdown('<div class="tip">✨ Я проанализировал твой план: на этой неделе нагрузка сбалансирована. Самое срочное — лабораторная по Python.</div>',unsafe_allow_html=True)
    question=st.text_input("Спроси NeuroPlan",placeholder="Успею ли я выполнить всё до пятницы?")
    if st.button("Отправить") and question: st.markdown('<div class="panel"><b>NeuroPlan</b><p>Рекомендую начать с лабораторной работы сегодня: у неё высокий приоритет и ближайший дедлайн.</p></div>',unsafe_allow_html=True)
