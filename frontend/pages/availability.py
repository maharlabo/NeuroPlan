import streamlit as st


def render():
    st.markdown('<div class="title">Моя доступность</div><p class="subtitle">NeuroPlan не назначит задачи на часы занятий.</p>',unsafe_allow_html=True)
    for day,value in [("Понедельник","09:00 – 15:00"),("Вторник","10:00 – 13:00"),("Среда","Свободный день"),("Четверг","09:00 – 15:00"),("Пятница","10:00 – 14:00")]:
        a,b=st.columns([1,3]); a.markdown(f"**{day}**"); b.text_input("Занят",value=value,key=day,label_visibility="collapsed")
    if st.button("Сохранить доступность"): st.success("Доступность сохранена.")
