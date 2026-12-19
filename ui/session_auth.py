from time import monotonic

import streamlit as st


IDLE_TIMEOUT_SECONDS = 30 * 60
MAX_SESSION_SECONDS = 8 * 60 * 60


def sign_in(user) -> None:
    now = monotonic()
    st.session_state["user"] = {"id": user.id, "full_name": user.full_name, "email": user.email}
    st.session_state["session_started_at"] = now
    st.session_state["session_active_at"] = now


def clear_session() -> None:
    st.session_state.clear()
    for name in ("session", "workspace", "tab"):
        if name in st.query_params:
            del st.query_params[name]


def current_user(*, activity: bool = False) -> dict | None:
    user = st.session_state.get("user")
    if not user:
        return None

    now = monotonic()
    started = st.session_state.get("session_started_at")
    active = st.session_state.get("session_active_at")
    if (
        started is None or active is None
        or now - started >= MAX_SESSION_SECONDS
        or now - active >= IDLE_TIMEOUT_SECONDS
    ):
        clear_session()
        st.session_state["notice"] = "Session expired. Please sign in again."
        return None

    if activity:
        st.session_state["session_active_at"] = now
    return user


@st.fragment(run_every=20)
def watch_session() -> None:
    if current_user() is None:
        st.rerun()
