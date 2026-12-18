
import json
from pathlib import Path
from urllib.parse import quote

import streamlit as st


def _load_appearance():
    path = Path(__file__).resolve().parents[2] / "data" / "appearance.json"

    try:
        with path.open("r", encoding="utf-8") as file:
            appearance = json.load(file)
    except (FileNotFoundError, json.JSONDecodeError):
        appearance = {}

    accents = {
        "Фиолетовый": ("#7c3aed", "#9d5bff", "#5120c4"),
        "Синий": ("#2563eb", "#60a5fa", "#1d4ed8"),
        "Зелёный": ("#059669", "#34d399", "#047857"),
        "Розовый": ("#db2777", "#f472b6", "#be185d"),
    }

    accent = accents.get(
        appearance.get("accent"),
        accents["Фиолетовый"],
    )

    return (
        appearance.get("theme", "Тёмная"),
        accent,
        appearance.get("density", "Обычный"),
    )


def inject_css():
    theme, accent, density = _load_appearance()

    light_css = """
    .stApp {
        color: #202235 !important;
        background: #f4f5fb !important;
    }

    [data-testid="stSidebar"] {
        background: #ffffff !important;
        border-right: 1px solid #e4e5ef !important;
    }

    .metric, .panel, .bot-card {
        background: #ffffff !important;
        border-color: #e3e4ee !important;
        box-shadow: 0 8px 22px rgba(30,35,70,.07) !important;
    }

    .title, .panel-title, .item-title,
    .deadline b, .task-card h4, .np-brand {
        color: #202235 !important;
    }

    .subtitle, .muted, .metric-label,
    .item-sub, .deadline span, .bar-label, .ask-card {
        color: #68708a !important;
    }

    .tip {
        background: #f0edff !important;
        color: #373052 !important;
    }

    .bot-note {
        background: #eee9ff !important;
        color: #30264f !important;
    }

    .task-card {
        background: #fff !important;
        border-color: #e3e4ee !important;
    }

    .stApp p, .stApp label,
    .stApp [data-testid="stMarkdownContainer"] {
        color: #202235;
    }

    .stTextInput input,
    .stTextArea textarea,
    .stSelectbox div[data-baseweb=select] > div,
    .stNumberInput input {
        background: #fff !important;
        color: #202235 !important;
        border-color: #d5d8e5 !important;
    }

    .stTextInput input::placeholder,
    .stTextArea textarea::placeholder {
        color: #858ba0 !important;
    }

    .dot {
        box-shadow: 0 0 0 4px #f0edff !important;
    }

    .weekly {
        border-bottom-color: #d9dce8 !important;
    }

    .stApp [data-testid="stSidebar"]
    [data-testid="stPageLink"] a {
        color: #34384d !important;
    }

    .stApp [data-testid="stSidebar"]
    [data-testid="stPageLink"] a:hover {
        background: #f0edff !important;
    }
    """ if theme == "Светлая" else ""

    density_css = (
        ".panel { padding:15px 18px !important; "
        "margin-top:14px !important; } "
        ".metric { min-height:94px !important; padding:15px !important; }"
        if density == "Компактный"
        else ""
    )

    accent_css = f"""
    .np-brand b {{
        color: {accent[0]} !important;
    }}

    .metric-icon {{
        background: linear-gradient(
            135deg, {accent[1]}, {accent[2]}
        ) !important;
    }}

    .bar {{
        background: linear-gradient(
            {accent[1]}, {accent[2]}
        ) !important;
    }}

    .stButton > button,
    .fake-action {{
        background: linear-gradient(
            105deg, {accent[0]}, {accent[2]}
        ) !important;
    }}

    .stApp [data-testid="stSidebar"]
    [data-testid="stPageLink"] a[aria-current="page"] {{
        background: linear-gradient(
            105deg, {accent[0]}, {accent[2]}
        ) !important;
    }}

    .ai-badge {{
        background: {accent[2]} !important;
    }}
    """

    st.html("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');

    * {
        font-family: Manrope, sans-serif;
    }

    .stApp {
        color: #f4f2ff;
        background: radial-gradient(
            ellipse 55% 35% at 62% -5%,
            #37237e 0%,
            transparent 70%
        ), #111023;
    }

    [data-testid="stSidebarNav"] {
        display: none !important;
    }

    [data-testid="stToolbar"] {
        visibility: visible !important;
    }

    [data-testid="stHeader"] {
        background: transparent !important;
        visibility: visible !important;
    }

    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #17142c, #141129);
        border-right: 1px solid #2c2850;
    }

    [data-testid="stSidebar"] > div:first-child {
        padding: 16px 14px;
    }

    [data-testid="stSidebarCollapseButton"],
    [data-testid="stSidebarCollapseButton"] button {
        display: flex !important;
        visibility: visible !important;
        opacity: 1 !important;
        pointer-events: auto !important;
    }

    [data-testid="stSidebarCollapsedControl"],
    [data-testid="stSidebarCollapsedControl"] button {
        display: flex !important;
        visibility: visible !important;
        opacity: 1 !important;
        pointer-events: auto !important;
    }

    [data-testid="stSidebar"] button[kind="header"],
    [data-testid="stSidebar"] button[kind="headerNoPadding"] {
        visibility: visible !important;
        opacity: 1 !important;
        pointer-events: auto !important;
    }

    .block-container {
        max-width: 1320px;
        padding: 30px 34px 38px;
    }

    /* Логотип */

    .np-logo-row {
        display: flex;
        align-items: center;
        gap: 12px;
        min-height: 108px;
        margin-bottom: 12px;
        padding: 0 4px;
    }

    .np-logo {
        width: 100px;
        height: 100px;
        flex-shrink: 0;
        display: block;
        pointer-events: none;
        user-select: none;
        -webkit-user-drag: none;
    }

    .np-brand {
        font-size: 23px;
        font-weight: 800;
        margin: 0;
        white-space: nowrap;
    }

    .np-brand b {
        font-size: 28px;
        color: #8d58ff;
        margin-right: 9px;
    }

    /* Навигационные иконки */

    .np-nav-icon-wrap {
        width: 62px;
        min-width: 62px;
        height: 62px;
        display: flex;
        justify-content: center;
        align-items: center;
    }

    .np-nav-icon {
        width: 52px;
        height: 52px;
        display: block;
        object-fit: contain;
        pointer-events: none;
        user-select: none;
        -webkit-user-drag: none;
        transform: translateY(-4px);
    }

    [data-testid="stSidebar"] [data-testid="stHorizontalBlock"] {
        gap: 7px;
        align-items: center;
    }

    [data-testid="stSidebar"] [data-testid="stPageLink"] {
        margin: 0 !important;
    }

    [data-testid="stSidebar"] [data-testid="stPageLink"] a {
        margin: 3px 0;
        min-height: 52px;
        padding: 12px 14px;
        border-radius: 12px;
        color: #e0dcf2 !important;
        font-weight: 600;
        display: flex;
        align-items: center;
        transition: background .2s ease, color .2s ease;
    }

    [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover {
        background: #29204f;
    }

    [data-testid="stSidebar"] [data-testid="stPageLink"]
    a[aria-current="page"] {
        background: linear-gradient(105deg,#7038e8,#5120bf);
        color: #fff !important;
        animation: nav-glow .25s ease-out;
    }

    .np-nav-spacer {
        height: 12px;
    }

    .title {
        font-size: 34px;
        font-weight: 800;
        line-height: 1.2;
    }

    .subtitle,
    .muted {
        color: #aaa5ca;
        font-weight: 500;
        margin: 3px 0 18px;
    }

    .metric,
    .panel,
    .bot-card {
        background: linear-gradient(
            135deg,
            rgba(35,32,64,.98),
            rgba(24,22,47,.98)
        );
        border: 1px solid #302b54;
        border-radius: 17px;
        box-shadow: 0 12px 27px rgba(0,0,0,.17);
    }

    .metric {
        min-height: 112px;
        padding: 20px;
        display: flex;
        align-items: center;
        gap: 16px;
    }

    .metric-icon {
        width: 43px;
        height: 43px;
        display: grid;
        place-items: center;
        border-radius: 11px;
        background: linear-gradient(135deg,#7040df,#4a25ad);
        font-size: 22px;
    }

    .metric-value {
        font-size: 31px;
        font-weight: 800;
        line-height: 1;
    }

    .metric-label {
        font-size: 13px;
        color: #aaa5ca;
        margin-top: 8px;
        white-space: pre-line;
    }

    .panel {
        padding: 20px 23px;
        margin-top: 19px;
    }

    .panel-title {
        font-size: 16px;
        font-weight: 800;
        margin-bottom: 12px;
    }

    .ai-badge,
    .pill {
        display: inline-block;
        border-radius: 999px;
        font-size: 11px;
        font-weight: 700;
        padding: 6px 10px;
        color: #fff;
    }

    .ai-badge {
        background: #17543f;
        color: #94f7c8;
        margin-left: 10px;
    }

    .timeline-row {
        display: grid;
        grid-template-columns: 150px 16px minmax(0,1fr) auto;
        align-items: center;
        gap: 13px;
        min-height: 69px;
    }

    .timeline-time {
        font-weight: 700;
        font-size: 14px;
    }

    .dot {
        width: 15px;
        height: 15px;
        border-radius: 50%;
        background: var(--dot);
        box-shadow: 0 0 0 4px #242044;
    }

    .item-title {
        font-weight: 700;
        font-size: 14px;
    }

    .item-sub {
        font-size: 12px;
        color: #aaa5ca;
        margin-top: 3px;
    }

    .bot-card {
        padding: 18px;
        min-height: 274px;
        overflow: hidden;
        background: radial-gradient(
            circle at 82% 3%,
            #5139bd,
            transparent 35%
        ), linear-gradient(135deg,#191641,#25164f);
    }

    .bot {
        position: relative;
        height: 166px;
        margin: 0 auto 3px;
        width: 235px;
    }

    .bot-head {
        position: absolute;
        left: 45px;
        top: 26px;
        width: 145px;
        height: 98px;
        border: 7px solid #9d8cff;
        border-radius: 43px;
        background: linear-gradient(140deg,#e9e9ff,#a495fb);
        box-shadow: 0 0 25px #7c4dff;
    }

    .bot-screen {
        position: absolute;
        left: 61px;
        top: 45px;
        width: 112px;
        height: 57px;
        border-radius: 27px;
        background: #171934;
    }

    .eye {
        position: absolute;
        top: 66px;
        width: 12px;
        height: 18px;
        border-radius: 50%;
        background: #50e5ff;
        box-shadow: 0 0 13px #50e5ff;
    }

    .eye.one {
        left: 88px;
    }

    .eye.two {
        left: 141px;
    }

    .bot-cap {
        position: absolute;
        left: 72px;
        top: 9px;
        width: 105px;
        height: 18px;
        background: #3f29a9;
        transform: rotate(-10deg);
        border-radius: 50%;
    }

    .bot-body {
        position: absolute;
        left: 76px;
        top: 121px;
        width: 90px;
        height: 55px;
        border-radius: 35px 35px 8px 8px;
        background: #b6abff;
    }

    .bot-note {
        position: relative;
        background: linear-gradient(120deg,#51318d,#372764);
        border-radius: 12px;
        padding: 13px;
        font-size: 13px;
    }

    .deadline {
        border-left: 5px solid var(--deadline);
        padding: 5px 0 5px 13px;
        margin: 13px 0;
    }

    .deadline b {
        font-size: 13px;
        display: block;
    }

    .deadline span {
        font-size: 12px;
        color: #aaa5ca;
    }

    .weekly {
        display: flex;
        align-items: stretch;
        justify-content: space-between;
        gap: 8px;
        min-height: 132px;
        border-bottom: 1px solid #383354;
        padding: 8px 4px 5px;
    }

    .weekly > div {
        flex: 1 1 0;
        min-width: 0;
        display: flex;
        flex-direction: column;
        justify-content: flex-end;
        align-items: center;
    }

    .bar {
        width: min(22px, 75%);
        min-height: 4px;
        flex: 0 0 auto;
        background: linear-gradient(#9d5bff,#5131c8);
        border-radius: 4px 4px 0 0;
    }

    .bar-label {
        width: 100%;
        font-size: 11px;
        line-height: 1.25;
        color: #aaa5ca;
        margin-top: 5px;
        text-align: center;
        white-space: nowrap;
    }

    .tip {
        background: linear-gradient(110deg,#261c50,#20183f);
        padding: 14px;
        border-radius: 12px;
        color: #d2cced;
        font-size: 13px;
    }

    .task-card {
        background: #201d3d;
        border: 1px solid #353057;
        border-radius: 14px;
        padding: 17px;
        margin: 11px 0;
    }

    .task-card h4 {
        margin: 0 0 7px;
    }

    .tag {
        display: inline-block;
        padding: 4px 8px;
        border-radius: 7px;
        margin-right: 5px;
        font-size: 11px;
        font-weight: 700;
    }

    .stButton > button {
        width: 100%;
        border: 0 !important;
        border-radius: 10px !important;
        background: linear-gradient(105deg,#6c37e3,#5120c4) !important;
        color: #fff !important;
        font-weight: 700 !important;
    }

    .stTextInput input,
    .stTextArea textarea,
    .stSelectbox div[data-baseweb=select] > div {
        background: #211e3d !important;
        color: #fff !important;
        border-color: #413a68 !important;
    }

    @keyframes page-enter {
        from {opacity:0;transform:translateY(10px)}
        to {opacity:1;transform:translateY(0)}
    }

    @keyframes nav-glow {
        from {filter:brightness(1)}
        to {filter:brightness(1.14)}
    }

    [data-testid="stMain"] .block-container {
        animation: page-enter .32s cubic-bezier(.22,.8,.3,1) both;
    }

    .block-container {
        max-width: 1280px !important;
    }

    .dashboard-grid {
        display: grid;
        grid-template-columns: minmax(0,2.08fr) minmax(270px,.85fr);
        gap: 20px;
        align-items: start;
    }

    .metrics-grid {
        display: grid;
        grid-template-columns: repeat(3,1fr);
        gap: 16px;
    }

    .metrics-grid .metric {
        margin: 0;
    }

    .dashboard-grid .panel {
        box-sizing: border-box;
    }

    .fake-action {
        width: 100%;
        border: 0;
        border-radius: 10px;
        background: linear-gradient(105deg,#6c37e3,#5120c4);
        color: #fff;
        font-weight: 700;
        font-size: 14px;
        padding: 13px;
        margin-top: 12px;
        cursor: pointer;
    }

    .bottom-grid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 16px;
    }

    .bottom-grid .panel {
        min-height: 150px;
    }

    .all-link {
        float: right;
        color: #ad8aff;
        font-size: 12px;
        font-weight: 600;
    }

    .detail-link {
        display: inline-block;
        margin-top: 12px;
        color: #cdb9ff;
        font-size: 12px;
        font-weight: 700;
    }

    .ask-card {
        margin-top: 19px;
        padding: 18px;
        color: #aaa5ca;
        border-radius: 17px;
        background: #201d3d;
        border: 1px solid #302b54;
        font-size: 13px;
    }

    .ask-card span {
        float: right;
        background: #6d37e4;
        color: #fff;
        border-radius: 8px;
        padding: 5px 8px;
        margin-top: -5px;
    }

    .stApp p,
    .stApp label,
    .stApp [data-testid="stMarkdownContainer"] {
        color: #f5f2ff;
    }

    .subtitle,
    .muted,
    .metric-label,
    .item-sub,
    .deadline span,
    .bar-label,
    .ask-card {
        color: #c3bddf !important;
    }

    .panel-title,
    .item-title,
    .deadline b,
    .task-card h4,
    .np-brand {
        color: #fff !important;
    }

    .stTextInput input,
    .stTextArea textarea {
        color: #f5f2ff !important;
    }

    .stTextInput input::placeholder,
    .stTextArea textarea::placeholder {
        color: #a9a3c5 !important;
        opacity: 1;
    }

    @media(max-width:900px) {
        .dashboard-grid {
            grid-template-columns: 1fr;
        }

        .bottom-grid {
            grid-template-columns: 1fr;
        }

        .metrics-grid {
            grid-template-columns: 1fr;
        }

        .timeline-row {
            grid-template-columns: 110px 16px minmax(0,1fr);
        }

        .timeline-row .pill {
            display: none;
        }
    }
    """ + light_css + accent_css + density_css + "</style>")


def _make_svg_icon(kind):
    icons = {
        "logo": """
            <path d="M50 12 C32 12 20 25 20 40
                     C10 43 9 58 18 64
                     C15 78 28 88 39 83
                     C48 94 63 91 69 81
                     C84 84 94 71 88 59
                     C98 46 88 32 78 30
                     C75 17 61 10 50 12Z"
                  fill="url(#g)" />

            <circle cx="53" cy="51" r="23"
                    fill="#17142c"
                    stroke="#fff"
                    stroke-width="5"/>

            <path d="M53 28 L64 51 L53 74 L42 51Z"
                  fill="#fff"/>

            <circle cx="53" cy="51" r="5" fill="#5131c8"/>
        """,

        "home": """
            <path d="M12 43 L50 12 L88 43 V85 H12Z"
                  fill="url(#g)"
                  stroke="#b7a5ff"
                  stroke-width="3"
                  stroke-linejoin="round"/>

            <rect x="28" y="52" width="12" height="22"
                  rx="4" fill="white"/>

            <rect x="45" y="42" width="12" height="32"
                  rx="4" fill="white"/>

            <rect x="62" y="30" width="12" height="44"
                  rx="4" fill="#62e2ff"/>
        """,

        "schedule": """
            <rect x="14" y="20" width="72" height="67"
                  rx="12"
                  fill="url(#g)"
                  stroke="#b7a5ff"
                  stroke-width="3"/>

            <path d="M14 39 H86"
                  stroke="white"
                  stroke-width="5"/>

            <path d="M32 12 V29 M68 12 V29"
                  stroke="#62e2ff"
                  stroke-width="7"
                  stroke-linecap="round"/>

            <path d="M32 57 L44 69 L69 46"
                  fill="none"
                  stroke="white"
                  stroke-width="7"
                  stroke-linecap="round"
                  stroke-linejoin="round"/>
        """,

        "assistant": """
            <rect x="15" y="27" width="70" height="57"
                  rx="19"
                  fill="url(#g)"
                  stroke="#b7a5ff"
                  stroke-width="4"/>

            <rect x="25" y="37" width="50" height="37"
                  rx="13"
                  fill="#17142c"/>

            <path d="M37 54 Q43 43 49 54
                     M58 54 Q64 43 70 54"
                  fill="none"
                  stroke="#62e2ff"
                  stroke-width="5"
                  stroke-linecap="round"/>

            <path d="M50 27 V15"
                  stroke="#62e2ff"
                  stroke-width="5"/>

            <circle cx="50" cy="11" r="6" fill="#62e2ff"/>
        """,
    }

    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg"
         viewBox="0 0 100 100">
        <defs>
            <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stop-color="#a477ff"/>
                <stop offset="55%" stop-color="#6335df"/>
                <stop offset="100%" stop-color="#246be8"/>
            </linearGradient>
        </defs>

        {icons[kind]}
    </svg>
    """

    return "data:image/svg+xml," + quote(svg)


def render_sidebar(pages):
    with st.sidebar:
        logo = _make_svg_icon("logo")

        st.markdown(
            f"""
            <div class="np-logo-row">
                <img
                    class="np-logo"
                    src="{logo}"
                    draggable="false"
                    alt="NeuroPlan"
                >
                <div class="np-brand">NeuroPlan</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        for label, icon_file, page in pages:
            icon_types = {
                "home.png": "home",
                "schedule.png": "schedule",
                "assistant.png": "assistant",
            }

            icon_type = icon_types.get(icon_file, "home")
            icon = _make_svg_icon(icon_type)

            icon_col, link_col = st.columns(
                [0.23, 0.77],
                vertical_alignment="center",
            )

            with icon_col:
                st.markdown(
                    f"""
                    <div class="np-nav-icon-wrap">
                        <img
                            class="np-nav-icon"
                            src="{icon}"
                            draggable="false"
                            alt=""
                        >
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            with link_col:
                st.page_link(
                    page,
                    label=label,
                    use_container_width=True,
                )

        st.markdown(
            '<div style="height:34px"></div>'
            '<div class="bot-note">Учись умнее<br>'
            'с NeuroPlan</div>',
            unsafe_allow_html=True,
        )
