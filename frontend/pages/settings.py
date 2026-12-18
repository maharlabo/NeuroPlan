import json
from pathlib import Path

import streamlit as st

APPEARANCE_FILE = (
    Path(__file__).resolve().parents[2] / "data" / "appearance.json"
)
DEFAULT_APPEARANCE = {
    "theme": "Тёмная",
    "accent": "Фиолетовый",
    "density": "Обычный",
}


def _load_appearance() -> dict[str, str]:
    try:
        with APPEARANCE_FILE.open("r", encoding="utf-8") as file:
            saved = json.load(file)
    except (FileNotFoundError, json.JSONDecodeError):
        return DEFAULT_APPEARANCE.copy()

    return {
        key: saved.get(key, value)
        for key, value in DEFAULT_APPEARANCE.items()
    }


def _save_appearance(appearance: dict[str, str]) -> None:
    APPEARANCE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = APPEARANCE_FILE.with_suffix(".tmp")

    with temporary_file.open("w", encoding="utf-8") as file:
        json.dump(appearance, file, ensure_ascii=False, indent=4)

    temporary_file.replace(APPEARANCE_FILE)


def render() -> None:
    st.markdown(
        '<div class="title">Настройки</div>'
        '<p class="subtitle">Настрой внешний вид NeuroPlan.</p>',
        unsafe_allow_html=True,
    )

    appearance = _load_appearance()

    st.markdown(
        '<div class="panel-title">Внешний вид</div>',
        unsafe_allow_html=True,
    )

    with st.form("appearance_settings_form"):
        theme = st.radio(
            "Тема приложения",
            options=["Тёмная", "Светлая"],
            index=["Тёмная", "Светлая"].index(appearance["theme"])
            if appearance["theme"] in ["Тёмная", "Светлая"] else 0,
            horizontal=True,
        )

        accent_options = ["Фиолетовый", "Синий", "Зелёный", "Розовый"]
        accent = st.selectbox(
            "Акцентный цвет",
            options=accent_options,
            index=accent_options.index(appearance["accent"])
            if appearance["accent"] in accent_options else 0,
        )

        density_options = ["Обычный", "Компактный"]
        density = st.radio(
            "Плотность интерфейса",
            options=density_options,
            index=density_options.index(appearance["density"])
            if appearance["density"] in density_options else 0,
            horizontal=True,
        )

        submitted = st.form_submit_button(
            "Сохранить настройки",
            use_container_width=True,
        )

    if submitted:
        _save_appearance({
            "theme": theme,
            "accent": accent,
            "density": density,
        })
        st.success("Настройки внешнего вида сохранены.")
        st.rerun()

    st.caption(
        "Изменения применяются ко всему приложению и сохраняются "
        "между запусками."
    )
