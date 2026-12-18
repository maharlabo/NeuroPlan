import streamlit as st

from backend.service import process_message


def render():
    st.markdown(
        '<div class="title">ИИ-помощник</div>'
        '<p class="subtitle">'
        'Спроси о приоритетах, нагрузке или расписании.'
        '</p>',
        unsafe_allow_html=True,
    )

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    if "pending_operation" not in st.session_state:
        st.session_state.pending_operation = None

    if "draft_intent" not in st.session_state:
        st.session_state.draft_intent = None

    if "mode" not in st.session_state:
        st.session_state.mode = "conversation"

    st.markdown(
        '<div class="tip">'
        '✨ Я помогу разобраться с заданиями, '
        'дедлайнами и распределением учебной нагрузки.'
        '</div>',
        unsafe_allow_html=True,
    )

    for message in st.session_state.chat_history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input("Спроси NeuroPlan...")

    if question:
        with st.chat_message("user"):
            st.markdown(question)

        try:
            result = process_message(
                message=question,
                conversation_history=st.session_state.chat_history,
                pending_operation=st.session_state.pending_operation,
                draft_intent=st.session_state.draft_intent,
                mode=st.session_state.mode,
            )

            answer = result["response"]

            st.session_state.chat_history.append({
                "role": "user",
                "content": question,
            })

            st.session_state.chat_history.append({
                "role": "assistant",
                "content": answer,
            })

            st.session_state.pending_operation = (
                result.get("pending_operation")
            )

            st.session_state.draft_intent = (
                result.get("draft_intent")
            )

            st.session_state.mode = (
                result.get("mode", "conversation")
            )

            with st.chat_message("assistant"):
                st.markdown(answer)

        except Exception as error:
            st.error(
                f"Не удалось получить ответ: {error}"
            )
