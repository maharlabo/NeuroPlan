import streamlit as st


def _schedule_markup(items):
    return "".join(f'<div class="timeline-row"><div class="timeline-time">{time}</div><div class="dot" style="--dot:{color}"></div><div><div class="item-title">{title}</div><div class="item-sub">{detail}</div></div><span class="pill" style="background:{color}">{kind}</span></div>' for time,title,detail,kind,color in items)


def _metric(icon, value, label):
    return f'<div class="metric"><div class="metric-icon">{icon}</div><div><div class="metric-value">{value}</div><div class="metric-label">{label}</div></div></div>'


def render():
    st.markdown('<div class="title">Добрый день! 👋</div><p class="subtitle">Вот что запланировано на сегодня.</p>', unsafe_allow_html=True)
    tasks, schedule = st.session_state.tasks, st.session_state.schedule
    metrics = _metric("▰",str(len(tasks)),"Заданий<br>всего") + _metric("✓","3","Выполнено<br>на этой неделе") + _metric("◷","4.5 ч","Плановая<br>нагрузка сегодня")
    deadlines = "".join(f'<div class="deadline" style="--deadline:{t["color"]}"><b>{t["title"]}</b><span>{t["deadline"]}</span></div>' for t in tasks[:3])
    bars = "".join(f'<div><div class="bar" style="height:{h}px"></div><div class="bar-label">{d}</div></div>' for d,h in zip(["Пн","Вт","Ср","Чт","Пт","Сб","Вс"],[28,42,46,28,36,50,25]))
    st.markdown(f'''<div class="dashboard-grid"><section><div class="metrics-grid">{metrics}</div><div class="panel plan-panel"><div class="panel-title">▣ &nbsp; План на сегодня <span class="ai-badge">AI оптимизировано ✨</span></div>{_schedule_markup(schedule)}<button class="fake-action">⟳ &nbsp; Пересчитать расписание</button></div><div class="bottom-grid"><div class="panel"><div class="panel-title">Нагрузка на неделю</div><div class="weekly">{bars}</div></div><div class="panel"><div class="panel-title">💡 &nbsp; Рекомендации от NeuroPlan</div><div class="tip">Попробуй сделать перерыв — ты уже учишься 2 часа подряд.</div><span class="detail-link">Показать детали&nbsp; →</span></div></div></section><aside><div class="bot-card"><div class="bot"><div class="bot-cap"></div><div class="bot-head"></div><div class="bot-screen"></div><i class="eye one"></i><i class="eye two"></i><div class="bot-body"></div></div><div class="bot-note">У тебя всё отлично!<br><b>Продолжай в том же духе 💪</b></div></div><div class="panel deadlines-panel"><div class="panel-title">🔔 &nbsp; Ближайшие дедлайны <span class="all-link">Все →</span></div>{deadlines}</div><div class="ask-card">Задай вопрос NeuroPlan...<span>➤</span></div></aside></div>''', unsafe_allow_html=True)
