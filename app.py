import streamlit as st
from database.connection import SessionLocal, init_db
from database.repository import (
    get_user_workspaces,
    create_workspace,
    get_workspace_documents,
    get_workspace_clauses,
    get_workspace_edges,
)
from ui.auth_page import render_auth_page
from ui.workspace_page import render_workspace_page
from ui.network_page import render_network_page
from ui.impact_page import render_impact_page
from ui.history_page import render_history_page

is_logged_in = bool(st.session_state.get("user"))

st.set_page_config(
    page_title="AI RippleGuard | Change Impact Intelligence",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded" if is_logged_in else "collapsed",
)

init_db()


def render_theme_popover(key_suffix: str):
    """Custom 3-pill theme bar with guaranteed high-contrast active/inactive states."""
    current_mode = st.session_state.get("theme_mode", "System")
    modes = [
        ("Light", "☀️ Light"),
        ("Dark", "🌙 Dark"),
        ("System", "💻 System"),
    ]
    cols = st.columns(3, gap="small")
    for col, (mode_val, label) in zip(cols, modes):
        is_active = current_mode == mode_val
        if col.button(
            label,
            key=f"theme_btn_{key_suffix}_{mode_val}",
            type="primary" if is_active else "secondary",
            use_container_width=True,
        ):
            if not is_active:
                st.session_state["theme_mode"] = mode_val
                st.rerun()


def inject_theme_css(theme_mode: str, logged_in: bool):
    if theme_mode == "Dark":
        bg_main = "#0B1120"
        bg_card = "#111827"
        bg_surface = "#1E293B"
        border_col = "#334155"
        text_primary = "#F8FAFC"
        text_secondary = "#94A3B8"
        placeholder_col = "#64748B"
        banner_grad = "linear-gradient(135deg, #1E293B 0%, #0F172A 55%, #1D4ED8 100%)"
        card_shadow = "0 10px 30px rgba(0, 0, 0, 0.45)"
        hero_bg = "linear-gradient(145deg, #0F172A 0%, #1E293B 60%, #1D4ED8 100%)"
        hero_border = "rgba(255, 255, 255, 0.12)"
        hero_pill_bg = "rgba(59, 130, 246, 0.22)"
        hero_pill_border = "rgba(96, 165, 250, 0.4)"
        hero_pill_text = "#93C5FD"
        hero_h1 = "#FFFFFF"
        hero_p = "#CBD5E1"
        hero_box_bg = "rgba(255, 255, 255, 0.06)"
        hero_box_border = "rgba(255, 255, 255, 0.1)"
        hero_box_title = "#FFFFFF"
        hero_box_sub = "#94A3B8"
        hero_tag_bg = "rgba(255, 255, 255, 0.1)"
        hero_tag_text = "#E2E8F0"
        system_media = ""
    elif theme_mode == "Light":
        bg_main = "#F1F5F9"
        bg_card = "#FFFFFF"
        bg_surface = "#F8FAFC"
        border_col = "#CBD5E1"
        text_primary = "#0F172A"
        text_secondary = "#475569"
        placeholder_col = "#94A3B8"
        banner_grad = "linear-gradient(135deg, #0F172A 0%, #1E293B 55%, #2563EB 100%)"
        card_shadow = "0 10px 25px rgba(15, 23, 42, 0.06)"
        hero_bg = "linear-gradient(145deg, #FFFFFF 0%, #EFF6FF 65%, #DBEAFE 100%)"
        hero_border = "#CBD5E1"
        hero_pill_bg = "rgba(37, 99, 235, 0.1)"
        hero_pill_border = "rgba(37, 99, 235, 0.25)"
        hero_pill_text = "#1D4ED8"
        hero_h1 = "#0F172A"
        hero_p = "#334155"
        hero_box_bg = "rgba(255, 255, 255, 0.85)"
        hero_box_border = "#E2E8F0"
        hero_box_title = "#0F172A"
        hero_box_sub = "#475569"
        hero_tag_bg = "#E2E8F0"
        hero_tag_text = "#1E293B"
        system_media = ""
    else:
        bg_main = "#F1F5F9"
        bg_card = "#FFFFFF"
        bg_surface = "#F8FAFC"
        border_col = "#CBD5E1"
        text_primary = "#0F172A"
        text_secondary = "#475569"
        placeholder_col = "#94A3B8"
        banner_grad = "linear-gradient(135deg, #0F172A 0%, #1E293B 55%, #2563EB 100%)"
        card_shadow = "0 10px 25px rgba(15, 23, 42, 0.06)"
        hero_bg = "linear-gradient(145deg, #FFFFFF 0%, #EFF6FF 65%, #DBEAFE 100%)"
        hero_border = "#CBD5E1"
        hero_pill_bg = "rgba(37, 99, 235, 0.1)"
        hero_pill_border = "rgba(37, 99, 235, 0.25)"
        hero_pill_text = "#1D4ED8"
        hero_h1 = "#0F172A"
        hero_p = "#334155"
        hero_box_bg = "rgba(255, 255, 255, 0.85)"
        hero_box_border = "#E2E8F0"
        hero_box_title = "#0F172A"
        hero_box_sub = "#475569"
        hero_tag_bg = "#E2E8F0"
        hero_tag_text = "#1E293B"
        system_media = """
        @media (prefers-color-scheme: dark) {
            .stApp, [data-testid="stAppViewContainer"] {
                background-color: #0B1120 !important;
                color: #F8FAFC !important;
            }
            .block-container h1, .block-container h2, .block-container h3,
            .block-container p, .block-container label, .block-container span {
                color: #F8FAFC !important;
            }
            .stCaption, [data-testid="stCaptionContainer"] p {
                color: #94A3B8 !important;
            }
            [data-testid="stMetric"],
            [data-testid="stExpander"],
            [data-testid="stForm"] {
                background-color: #111827 !important;
                border-color: #334155 !important;
            }
            [data-testid="stTextInputRootElement"],
            [data-baseweb="input"],
            [data-baseweb="input"] > div,
            [data-baseweb="base-input"],
            .stTextInput input,
            .stTextArea textarea,
            div[data-baseweb="select"] > div {
                background-color: #1E293B !important;
                color: #F8FAFC !important;
                -webkit-text-fill-color: #F8FAFC !important;
                border-color: #334155 !important;
            }
            .stButton > button[kind="secondary"],
            .stDownloadButton > button {
                background-color: #1E293B !important;
                color: #F8FAFC !important;
                border-color: #334155 !important;
            }
            .stButton > button[kind="secondary"] *,
            .stDownloadButton > button * {
                color: #F8FAFC !important;
            }
            .stButton > button[kind="secondary"]:hover,
            .stDownloadButton > button:hover {
                background-color: #273549 !important;
                border-color: #3B82F6 !important;
            }
            [data-testid="stTextInputRootElement"] button,
            [data-baseweb="input"] button,
            [data-baseweb="base-input"] button {
                background-color: transparent !important;
                color: #94A3B8 !important;
            }
            [data-testid="stTextInputRootElement"] button:hover,
            [data-baseweb="input"] button:hover,
            [data-baseweb="base-input"] button:hover {
                background-color: transparent !important;
                color: #F8FAFC !important;
            }
            [data-testid="stTextInputRootElement"] button svg,
            [data-baseweb="input"] button svg,
            [data-baseweb="base-input"] button svg {
                fill: #94A3B8 !important;
                color: #94A3B8 !important;
            }
            [data-testid="stTextInputRootElement"] button:hover svg,
            [data-baseweb="input"] button:hover svg,
            [data-baseweb="base-input"] button:hover svg {
                fill: #F8FAFC !important;
                color: #F8FAFC !important;
            }
            .rg-hero-card {
                background: linear-gradient(145deg, #0F172A 0%, #1E293B 60%, #1D4ED8 100%) !important;
                border-color: rgba(255, 255, 255, 0.12) !important;
            }
            .rg-hero-card h1, .rg-hero-box-title {
                color: #FFFFFF !important;
            }
            .rg-hero-card p {
                color: #CBD5E1 !important;
            }
            .rg-hero-box {
                background: rgba(255, 255, 255, 0.06) !important;
                border-color: rgba(255, 255, 255, 0.1) !important;
            }
            .rg-hero-box-sub {
                color: #94A3B8 !important;
            }
            .rg-hero-tag {
                background: rgba(255, 255, 255, 0.1) !important;
                color: #E2E8F0 !important;
            }
        }
        """

    hide_sidebar_on_auth = """
        section[data-testid="stSidebar"],
        [data-testid="stExpandSidebarButton"],
        [data-testid="collapsedControl"] {
            display: none !important;
        }
    """ if not logged_in else ""

    st.markdown(
        f"""
        <style>
        /* Hide Deploy button, MainMenu, heading anchor links & footer */
        .stAppDeployButton,
        [data-testid="stAppDeployButton"],
        [data-testid="stDecoration"],
        [data-testid="stHeaderActionElements"],
        #MainMenu,
        footer {{
            display: none !important;
            visibility: hidden !important;
        }}

        header[data-testid="stHeader"] {{
            background: transparent !important;
        }}

        /* Crisp Sidebar Collapse/Expand Toggle */
        [data-testid="stExpandSidebarButton"],
        [data-testid="collapsedControl"] {{
            display: inline-flex !important;
            align-items: center !important;
            justify-content: center !important;
            background-color: #1E293B !important;
            border: 1px solid #3B82F6 !important;
            border-radius: 10px !important;
            padding: 6px 10px !important;
            margin: 8px !important;
            box-shadow: 0 4px 12px rgba(15, 23, 42, 0.25) !important;
        }}
        [data-testid="stExpandSidebarButton"] *,
        [data-testid="collapsedControl"] * {{
            color: #FFFFFF !important;
            fill: #FFFFFF !important;
        }}

        {hide_sidebar_on_auth}

        /* Main Canvas */
        .stApp, [data-testid="stAppViewContainer"] {{
            background-color: {bg_main} !important;
            color: {text_primary} !important;
        }}

        .block-container {{
            padding-top: 1.4rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1340px;
        }}

        .block-container h1, .block-container h2, .block-container h3,
        .block-container p, .block-container label, .block-container span {{
            color: {text_primary};
        }}
        .stCaption, [data-testid="stCaptionContainer"] p {{
            color: {text_secondary} !important;
        }}

        /* Theme-Adaptive Auth Hero Showcase Card */
        .rg-hero-card {{
            background: {hero_bg} !important;
            border-radius: 20px;
            padding: 2.3rem 2.1rem;
            box-shadow: {card_shadow};
            border: 1px solid {hero_border} !important;
        }}
        .rg-hero-pill {{
            display: inline-block;
            background: {hero_pill_bg};
            border: 1px solid {hero_pill_border};
            color: {hero_pill_text} !important;
            font-size: 0.75rem;
            font-weight: 700;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            padding: 0.35rem 0.85rem;
            border-radius: 999px;
            margin-bottom: 1.1rem;
        }}
        .rg-hero-card h1 {{
            color: {hero_h1} !important;
            font-size: 1.95rem;
            line-height: 1.22;
            font-weight: 800;
            margin: 0 0 0.85rem 0;
        }}
        .rg-hero-card p {{
            color: {hero_p} !important;
            font-size: 0.95rem;
            line-height: 1.6;
            margin-bottom: 1.5rem;
        }}
        .rg-hero-box {{
            background: {hero_box_bg};
            border: 1px solid {hero_box_border};
            border-radius: 12px;
            padding: 0.85rem 1.05rem;
        }}
        .rg-hero-box-title {{
            font-weight: 700;
            color: {hero_box_title} !important;
            font-size: 0.92rem;
        }}
        .rg-hero-box-sub {{
            color: {hero_box_sub} !important;
            font-size: 0.82rem;
            margin-top: 0.2rem;
        }}
        .rg-hero-tag {{
            background: {hero_tag_bg};
            color: {hero_tag_text} !important;
            font-size: 0.74rem;
            font-weight: 600;
            padding: 0.3rem 0.7rem;
            border-radius: 6px;
        }}

        /* Top Banner */
        .rg-banner {{
            background: {banner_grad};
            padding: 1.4rem 1.8rem;
            border-radius: 16px;
            margin-bottom: 1.5rem;
            box-shadow: 0 12px 28px -6px rgba(15, 23, 42, 0.25);
            display: flex;
            justify-content: space-between;
            align-items: center;
            border: 1px solid rgba(255, 255, 255, 0.1);
        }}
        .rg-banner-title {{
            font-size: 1.6rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: #FFFFFF !important;
            margin: 0;
        }}
        .rg-banner-sub {{
            font-size: 0.92rem;
            color: #CBD5E1 !important;
            margin-top: 0.25rem;
        }}
        .rg-badge {{
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid rgba(255, 255, 255, 0.25);
            padding: 0.45rem 0.95rem;
            border-radius: 999px;
            font-size: 0.82rem;
            font-weight: 600;
            color: #FFFFFF !important;
        }}

        /* Cards & Containers */
        [data-testid="stMetric"],
        [data-testid="stExpander"],
        [data-testid="stForm"] {{
            background-color: {bg_card} !important;
            border: 1px solid {border_col} !important;
            border-radius: 14px !important;
            box-shadow: {card_shadow} !important;
            color: {text_primary} !important;
        }}
        [data-testid="stMetric"] {{
            padding: 1.1rem 1.3rem !important;
        }}
        [data-testid="stMetricLabel"] p {{
            font-size: 0.8rem !important;
            font-weight: 700 !important;
            color: {text_secondary} !important;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}
        [data-testid="stMetricValue"] div {{
            font-size: 1.85rem !important;
            font-weight: 800 !important;
            color: {text_primary} !important;
        }}
        [data-testid="stExpander"] summary,
        [data-testid="stExpander"] summary span,
        [data-testid="stExpander"] summary p {{
            color: {text_primary} !important;
            font-weight: 600 !important;
        }}

        /* Deep Input & Clean Password Eye Button */
        [data-testid="stTextInputRootElement"],
        [data-baseweb="input"],
        [data-baseweb="input"] > div,
        [data-baseweb="base-input"],
        [data-baseweb="base-input"] > div {{
            background-color: {bg_surface} !important;
            color: {text_primary} !important;
        }}
        [data-testid="stTextInputRootElement"],
        [data-baseweb="input"] {{
            border: 1px solid {border_col} !important;
            border-radius: 10px !important;
            overflow: hidden !important;
        }}
        .stTextInput input {{
            background-color: {bg_surface} !important;
            color: {text_primary} !important;
            -webkit-text-fill-color: {text_primary} !important;
            border: none !important;
            box-shadow: none !important;
        }}
        .stTextInput input:-webkit-autofill,
        .stTextInput input:-webkit-autofill:hover,
        .stTextInput input:-webkit-autofill:focus {{
            -webkit-box-shadow: 0 0 0 1000px {bg_surface} inset !important;
            -webkit-text-fill-color: {text_primary} !important;
        }}
        .stTextArea textarea,
        div[data-baseweb="select"] > div {{
            background-color: {bg_surface} !important;
            color: {text_primary} !important;
            border: 1px solid {border_col} !important;
            border-radius: 10px !important;
        }}
        div[data-baseweb="select"] span,
        div[data-baseweb="select"] svg {{
            color: {text_primary} !important;
            fill: {text_primary} !important;
        }}
        .stTextInput input::placeholder,
        .stTextArea textarea::placeholder {{
            color: {placeholder_col} !important;
            -webkit-text-fill-color: {placeholder_col} !important;
            opacity: 1 !important;
        }}

        /* Password Eye Icon — Completely Clean Transparent Surface & Crisp Hover */
        [data-testid="stTextInputRootElement"] button,
        [data-baseweb="input"] button,
        [data-baseweb="base-input"] button {{
            background: transparent !important;
            background-color: transparent !important;
            color: {text_secondary} !important;
            border: none !important;
            outline: none !important;
            box-shadow: none !important;
            padding: 0 12px !important;
            margin: 0 !important;
            transition: color 0.15s ease !important;
        }}
        [data-testid="stTextInputRootElement"] button:hover,
        [data-testid="stTextInputRootElement"] button:focus,
        [data-testid="stTextInputRootElement"] button:active,
        [data-baseweb="input"] button:hover,
        [data-baseweb="input"] button:focus,
        [data-baseweb="input"] button:active,
        [data-baseweb="base-input"] button:hover {{
            background: transparent !important;
            background-color: transparent !important;
            color: {text_primary} !important;
            border: none !important;
            outline: none !important;
            box-shadow: none !important;
        }}
        [data-testid="stTextInputRootElement"] button svg,
        [data-baseweb="input"] button svg,
        [data-baseweb="base-input"] button svg {{
            fill: {text_secondary} !important;
            color: {text_secondary} !important;
            background: transparent !important;
        }}
        [data-testid="stTextInputRootElement"] button:hover svg,
        [data-baseweb="input"] button:hover svg,
        [data-baseweb="base-input"] button:hover svg {{
            fill: {text_primary} !important;
            color: {text_primary} !important;
        }}

        /* Dropdown Menus (Selectbox Popover) */
        ul[data-baseweb="menu"],
        div[data-baseweb="popover"] > div {{
            background-color: {bg_card} !important;
            border: 1px solid {border_col} !important;
            color: {text_primary} !important;
        }}
        ul[data-baseweb="menu"] li,
        ul[data-baseweb="menu"] li * {{
            color: {text_primary} !important;
        }}
        ul[data-baseweb="menu"] li:hover {{
            background-color: {bg_surface} !important;
        }}

        /* File Uploader */
        [data-testid="stFileUploaderDropzone"] {{
            background-color: {bg_surface} !important;
            border: 1.5px dashed #3B82F6 !important;
            border-radius: 12px !important;
        }}
        [data-testid="stFileUploaderDropzone"] * {{
            color: {text_primary} !important;
        }}

        /* Secondary & Theme Pill Buttons */
        .stButton > button[kind="secondary"],
        .stDownloadButton > button {{
            background-color: {bg_surface} !important;
            color: {text_primary} !important;
            border: 1px solid {border_col} !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            font-size: 0.82rem !important;
            padding: 0.42rem 0.7rem !important;
        }}
        .stButton > button[kind="secondary"] *,
        .stDownloadButton > button * {{
            color: {text_primary} !important;
        }}
        .stButton > button[kind="secondary"]:hover,
        .stDownloadButton > button:hover {{
            border-color: #2563EB !important;
        }}
        .stButton > button[kind="secondary"]:hover *,
        .stDownloadButton > button:hover * {{
            color: #3B82F6 !important;
        }}

        /* Primary CTA & Active Theme Pill Buttons */
        .stButton > button[kind="primary"],
        .stFormSubmitButton > button {{
            background: linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%) !important;
            color: #FFFFFF !important;
            border: 1px solid #2563EB !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            font-size: 0.85rem !important;
            padding: 0.5rem 1.1rem !important;
            box-shadow: 0 4px 14px rgba(37, 99, 235, 0.3) !important;
        }}
        .stButton > button[kind="primary"] *,
        .stFormSubmitButton > button * {{
            color: #FFFFFF !important;
        }}

        /* Fixed High-Contrast Sidebar */
        section[data-testid="stSidebar"] {{
            background-color: #0F172A !important;
            border-right: 1px solid #1E293B !important;
        }}
        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3,
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span,
        section[data-testid="stSidebar"] label {{
            color: #F8FAFC !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{
            color: #94A3B8 !important;
        }}
        section[data-testid="stSidebar"] div[data-baseweb="select"] > div,
        section[data-testid="stSidebar"] [data-testid="stExpander"],
        section[data-testid="stSidebar"] .stButton > button[kind="secondary"] {{
            background-color: #1E293B !important;
            border: 1px solid #334155 !important;
            color: #F8FAFC !important;
            border-radius: 10px !important;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="secondary"] * {{
            color: #F8FAFC !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stTextInputRootElement"],
        section[data-testid="stSidebar"] [data-baseweb="input"],
        section[data-testid="stSidebar"] [data-baseweb="input"] > div,
        section[data-testid="stSidebar"] input {{
            background-color: #0F172A !important;
            border-color: #334155 !important;
            color: #F8FAFC !important;
            -webkit-text-fill-color: #F8FAFC !important;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {{
            background-color: #2563EB !important;
            border-color: #3B82F6 !important;
        }}

        {system_media}
        </style>
        """,
        unsafe_allow_html=True,
    )


def main():
    if "theme_mode" not in st.session_state:
        st.session_state["theme_mode"] = "System"

    user = st.session_state.get("user")
    inject_theme_css(st.session_state["theme_mode"], logged_in=bool(user))

    db = SessionLocal()
    try:
        if not user:
            render_auth_page(db, render_theme_popover)
            return

        with st.sidebar:
            st.markdown("## 🛡️ AI RippleGuard")
            st.caption(f"Signed in as **{user['full_name']}**")
            render_theme_popover("sidebar")

            st.divider()

            workspaces = get_user_workspaces(db, user["id"])
            ws_map = {ws.name: ws for ws in workspaces}
            selected_ws_name = st.selectbox("Active Workspace", list(ws_map.keys()))
            active_ws = ws_map[selected_ws_name]

            with st.expander("➕ Create New Workspace"):
                new_ws_name = st.text_input("Workspace Name", key="new_ws_input", placeholder="e.g., HR & Compliance")
                if st.button("Create Workspace", key="create_ws_btn", use_container_width=True):
                    if new_ws_name.strip():
                        create_workspace(db, user["id"], new_ws_name.strip())
                        st.rerun()

            st.divider()
            nav = st.radio(
                "PLATFORM MODULES",
                [
                    "📄 Document Ingestion",
                    "🕸️ Dependency Graph",
                    "⚡ Impact Analysis",
                    "🕒 Audit History",
                ],
            )

            st.divider()
            docs_count = len(get_workspace_documents(db, active_ws.id))
            clauses_count = len(get_workspace_clauses(db, active_ws.id))
            edges_count = len(get_workspace_edges(db, active_ws.id))
            st.caption(f"**Workspace Stats:** {docs_count} Docs · {clauses_count} Clauses · {edges_count} Links")

            if st.button("🚪 Sign Out", use_container_width=True):
                st.session_state.clear()
                st.rerun()

        st.markdown(
            f"""
            <div class="rg-banner">
                <div>
                    <div class="rg-banner-title">AI RippleGuard</div>
                    <div class="rg-banner-sub">Hidden Dependency Detection &amp; Change Impact Intelligence</div>
                </div>
                <div class="rg-badge">Workspace: {active_ws.name}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if nav == "📄 Document Ingestion":
            render_workspace_page(db, active_ws.id)
        elif nav == "🕸️ Dependency Graph":
            render_network_page(db, active_ws.id)
        elif nav == "⚡ Impact Analysis":
            render_impact_page(db, active_ws.id, active_ws.name)
        elif nav == "🕒 Audit History":
            render_history_page(db, active_ws.id)
    finally:
        db.close()


if __name__ == "__main__":
    main()