import calendar
import html
import sqlite3
from datetime import date
from pathlib import Path

import streamlit as st


DB_PATH = Path(__file__).resolve().with_name("todos.db")
WEEKDAYS_KO = ("일", "월", "화", "수", "목", "금", "토")

st.set_page_config(page_title="할 일", page_icon="✅", layout="wide")


def connect_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_db():
    with connect_db() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS todos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                due_date TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0
            )
            """
        )


def list_todos():
    with connect_db() as connection:
        return connection.execute(
            "SELECT id, title, due_date, completed FROM todos ORDER BY id"
        ).fetchall()


def set_selected_day(day: date):
    st.session_state.selected_day = day
    st.session_state.calendar_month = day.replace(day=1)
    st.session_state.due_date_input = day


def change_month(amount: int):
    current = st.session_state.calendar_month
    month_index = current.year * 12 + current.month - 1 + amount
    year, zero_based_month = divmod(month_index, 12)
    st.session_state.calendar_month = date(year, zero_based_month + 1, 1)


def toggle_todo(todo_id: int, state_key: str):
    completed = int(st.session_state[state_key])
    with connect_db() as connection:
        connection.execute(
            "UPDATE todos SET completed = ? WHERE id = ?", (completed, todo_id)
        )


def add_todo(title: str, due_day: date):
    with connect_db() as connection:
        connection.execute(
            "INSERT INTO todos (title, due_date) VALUES (?, ?)",
            (title, due_day.isoformat()),
        )


def submit_add_todo():
    title = st.session_state.todo_title_input.strip()
    if not title:
        st.session_state.add_title_error = True
        return

    due_day = st.session_state.due_date_input
    add_todo(title, due_day)
    st.session_state.todo_title_input = ""
    st.session_state.add_title_error = False
    set_selected_day(due_day)


def open_edit_dialog(todo_id: int):
    todo = next((item for item in list_todos() if item["id"] == todo_id), None)
    if todo is None:
        return
    st.session_state[f"edit_title_{todo_id}"] = todo["title"]
    st.session_state[f"edit_due_{todo_id}"] = date.fromisoformat(todo["due_date"])
    st.session_state[f"edit_error_{todo_id}"] = False
    st.session_state.edit_todo_id = todo_id


def save_edit(todo_id: int):
    title_key = f"edit_title_{todo_id}"
    due_key = f"edit_due_{todo_id}"
    title = st.session_state[title_key].strip()
    if not title:
        st.session_state[f"edit_error_{todo_id}"] = True
        return

    due_day = st.session_state[due_key]
    with connect_db() as connection:
        connection.execute(
            "UPDATE todos SET title = ?, due_date = ? WHERE id = ?",
            (title, due_day.isoformat(), todo_id),
        )
    st.session_state[f"edit_error_{todo_id}"] = False
    st.session_state.edit_todo_id = None
    set_selected_day(due_day)
    st.rerun()


def close_edit_dialog():
    st.session_state.edit_todo_id = None


def request_delete(todo_id: int):
    st.session_state.delete_todo_id = todo_id


def confirm_delete(todo_id: int):
    if st.session_state.delete_todo_id != todo_id:
        return

    with connect_db() as connection:
        connection.execute("DELETE FROM todos WHERE id = ?", (todo_id,))
    st.session_state.delete_todo_id = None
    st.rerun()


def cancel_delete():
    st.session_state.delete_todo_id = None
    st.rerun()


def month_grid(year: int, month: int):
    first_weekday, days_in_month = calendar.monthrange(year, month)
    sunday_offset = (first_weekday + 1) % 7
    return [None] * sunday_offset + list(range(1, days_in_month + 1))


def render_edit_dialog(todo_id: int):
    todo = next((item for item in list_todos() if item["id"] == todo_id), None)
    if todo is None:
        st.session_state.edit_todo_id = None
        return

    @st.dialog("할 일 수정")
    def edit_dialog():
        title_key = f"edit_title_{todo_id}"
        due_key = f"edit_due_{todo_id}"
        if title_key not in st.session_state:
            st.session_state[title_key] = todo["title"]
        if due_key not in st.session_state:
            st.session_state[due_key] = date.fromisoformat(todo["due_date"])

        st.text_input("할 일 제목", key=title_key)
        st.date_input("마감 날짜", key=due_key)
        if st.session_state.get(f"edit_error_{todo_id}", False):
            st.warning("할 일 제목을 적어 주세요.")
        save_col, cancel_col = st.columns(2)
        with save_col:
            st.button(
                "저장",
                key=f"save_edit_{todo_id}",
                use_container_width=True,
                on_click=save_edit,
                args=(todo_id,),
            )
        with cancel_col:
            st.button(
                "취소",
                key=f"cancel_edit_{todo_id}",
                use_container_width=True,
                on_click=close_edit_dialog,
            )

    edit_dialog()


def render_delete_dialog(todo_id: int):
    todo = next((item for item in list_todos() if item["id"] == todo_id), None)
    if todo is None:
        st.session_state.delete_todo_id = None
        return

    @st.dialog("할 일 삭제")
    def delete_dialog():
        st.write("이 할 일을 삭제할까요?")
        st.write(todo["title"])
        delete_col, cancel_col = st.columns(2)
        with delete_col:
            st.button(
                "삭제",
                key=f"confirm_delete_{todo_id}",
                use_container_width=True,
                on_click=confirm_delete,
                args=(todo_id,),
            )
        with cancel_col:
            st.button(
                "취소",
                key=f"cancel_delete_{todo_id}",
                use_container_width=True,
                on_click=cancel_delete,
            )

    delete_dialog()


initialize_db()
today = date.today()
if "selected_day" not in st.session_state:
    st.session_state.selected_day = today
if "calendar_month" not in st.session_state:
    st.session_state.calendar_month = st.session_state.selected_day.replace(day=1)
if "due_date_input" not in st.session_state:
    st.session_state.due_date_input = st.session_state.selected_day
if "todo_title_input" not in st.session_state:
    st.session_state.todo_title_input = ""
if "add_title_error" not in st.session_state:
    st.session_state.add_title_error = False
if "todo_filter" not in st.session_state:
    st.session_state.todo_filter = "전체"
if "edit_todo_id" not in st.session_state:
    st.session_state.edit_todo_id = None
if "delete_todo_id" not in st.session_state:
    st.session_state.delete_todo_id = None

st.markdown(
    """
    <style>
    html, body, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
        background: #ffffff !important;
        color: #292929 !important;
    }
    [data-testid="stAppViewContainer"] * { color-scheme: light; }
    [data-testid="stWidgetLabel"] p, label, [data-testid="stMarkdownContainer"] p {
        color: #292929;
    }
    [data-testid="stTextInput"] input, [data-testid="stDateInput"] input {
        color: #292929 !important;
        background: #ffffff !important;
    }
    [data-testid="stButton"] button {
        min-height: 2.7rem;
        height: auto;
        white-space: pre-wrap;
        overflow: visible;
        color: #292929;
        border-color: #d8d8d8;
    }
    [data-testid="stButton"] button p {
        white-space: pre-wrap;
        overflow: visible;
        text-overflow: clip;
        line-height: 1.35;
    }
    .todo-done { color: #858585; text-decoration: line-through; overflow-wrap: anywhere; }
    .todo-title { color: #292929; overflow-wrap: anywhere; white-space: normal; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("할 일")
with st.form("add_todo_form", clear_on_submit=False):
    title_col, due_col, add_col = st.columns([5, 2, 1])
    with title_col:
        st.text_input("할 일 제목", key="todo_title_input", placeholder="예: 3일차 실습 자료 미리 읽기")
    with due_col:
        st.date_input("마감 날짜", key="due_date_input")
    with add_col:
        st.write("")
        st.form_submit_button(
            "추가", use_container_width=True, on_click=submit_add_todo
        )
if st.session_state.add_title_error:
    st.warning("할 일 제목을 적어 주세요.")

todos = list_todos()
counts_by_day = {}
for todo in todos:
    counts_by_day[todo["due_date"]] = counts_by_day.get(todo["due_date"], 0) + 1

calendar_col, tasks_col = st.columns([1.15, 0.85], gap="large")
with calendar_col:
    previous_col, month_col, next_col = st.columns([1.1, 1.5, 1.1])
    with previous_col:
        st.button("‹ 이전 달", on_click=change_month, args=(-1,), use_container_width=True)
    with month_col:
        month = st.session_state.calendar_month
        st.markdown(f"### {month.year}년 {month.month}월")
    with next_col:
        st.button("다음 달 ›", on_click=change_month, args=(1,), use_container_width=True)

    for column, weekday in zip(st.columns(7), WEEKDAYS_KO):
        column.markdown(f"<div style='text-align:center;font-weight:700'>{weekday}</div>", unsafe_allow_html=True)

    cells = month_grid(month.year, month.month)
    cells.extend([None] * ((7 - len(cells) % 7) % 7))
    for row_start in range(0, len(cells), 7):
        row = st.columns(7, gap="small")
        for column, day_number in zip(row, cells[row_start : row_start + 7]):
            with column:
                if day_number is None:
                    st.markdown("&nbsp;", unsafe_allow_html=True)
                    continue
                day = date(month.year, month.month, day_number)
                label = str(day_number)
                if day == today:
                    label += "\n오늘"
                count = counts_by_day.get(day.isoformat(), 0)
                if count:
                    label += f"\n{count}개"
                selected = day == st.session_state.selected_day
                st.button(
                    label,
                    key=f"calendar_day_{day.isoformat()}",
                    type="primary" if selected else "secondary",
                    on_click=set_selected_day,
                    args=(day,),
                    use_container_width=True,
                )

with tasks_col:
    selected_day = st.session_state.selected_day
    weekday = WEEKDAYS_KO[(selected_day.weekday() + 1) % 7]
    st.subheader(f"{selected_day.month}월 {selected_day.day}일({weekday}) 할 일")
    selected_todos = [todo for todo in todos if todo["due_date"] == selected_day.isoformat()]
    completed_count = sum(int(todo["completed"]) for todo in selected_todos)
    st.write(f"완료 {completed_count}개 / 전체 {len(selected_todos)}개")

    filter_choice = st.radio(
        "보기",
        ("전체", "진행 중", "완료"),
        horizontal=True,
        key="todo_filter",
    )
    if not selected_todos:
        st.info("이 날짜에는 할 일이 없습니다.")
    else:
        if filter_choice == "진행 중":
            visible_todos = [todo for todo in selected_todos if not todo["completed"]]
        elif filter_choice == "완료":
            visible_todos = [todo for todo in selected_todos if todo["completed"]]
        else:
            visible_todos = selected_todos

        if not visible_todos:
            empty_message = "진행 중인 할 일이 없습니다." if filter_choice == "진행 중" else "완료한 할 일이 없습니다."
            st.info(empty_message)

        for todo in visible_todos:
            checkbox_col, title_display_col, edit_col, delete_col = st.columns([0.45, 4.8, 1.2, 1.2])
            with checkbox_col:
                checkbox_key = f"todo_completed_{todo['id']}"
                if checkbox_key not in st.session_state:
                    st.session_state[checkbox_key] = bool(todo["completed"])
                st.checkbox(
                    "",
                    key=checkbox_key,
                    label_visibility="collapsed",
                    on_change=toggle_todo,
                    args=(todo["id"], checkbox_key),
                )
            with title_display_col:
                css_class = "todo-done" if todo["completed"] else "todo-title"
                safe_title = html.escape(todo["title"])
                st.markdown(f"<div class='{css_class}'>{safe_title}</div>", unsafe_allow_html=True)
            with edit_col:
                st.button(
                    "수정",
                    key=f"edit_{todo['id']}",
                    use_container_width=True,
                    on_click=open_edit_dialog,
                    args=(todo["id"],),
                )
            with delete_col:
                st.button(
                    "삭제",
                    key=f"delete_{todo['id']}",
                    use_container_width=True,
                    on_click=request_delete,
                    args=(todo["id"],),
                )

if st.session_state.edit_todo_id is not None:
    render_edit_dialog(st.session_state.edit_todo_id)
if st.session_state.delete_todo_id is not None:
    render_delete_dialog(st.session_state.delete_todo_id)
