import streamlit as st


def render_task_card(task):
    status_class = (
        "completed"
        if task["is_completed"]
        else "active"
    )

    st.html(
        f"""
        <div class="task-card {status_class}">
            <div class="task-card-header">
                <h4>{task["title"]}</h4>
                <span
                    class="task-priority"
                    style="
                        background: {task["color"]}33;
                        color: {task["color"]};
                    "
                >
                    {task["priority"]}
                </span>
            </div>

            <div class="task-card-tags">
                <span class="tag">
                    {task["subject"]}
                </span>
                <span class="tag task-kind">
                    {task["kind"]}
                </span>
            </div>

            <div class="task-card-footer">
                <span>📅 {task["deadline"]}</span>
                <span>⏱️ {task["duration"]}</span>
            </div>
        </div>
        """
    )