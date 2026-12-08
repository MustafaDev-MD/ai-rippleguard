import hmac
import hashlib
import streamlit as st
from database.connection import SessionLocal, init_db
from database.models import User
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

SESSION_SECRET = b"ai-rippleguard-session-secret-key-2026"


def make_session_token(user_id: int) -> str:
    sig = hmac.new(SESSION_SECRET, str(user_id).encode(), hashlib.sha256).hexdigest()[:24]
    return f"{user_id}.{sig}"


def verify_session_token(token: str) -> int | None:
    try:
        uid_str, sig = token.split(".", 1)
        expected = hmac.new(SESSION_SECRET, uid_str.encode(), hashlib.sha256).hexdigest()[:24]
        if hmac.compare_digest(sig, expected):
            return int(uid_str)
    except Exception:
        return None
    return None


has_session = bool(st.session_state.get("user") or st.query_params.get("session"))

st.set_page_config(
    page_title="AI RippleGuard | Change Impact Intelligence",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded" if has_session else "collapsed",
)

init_db()

NAV_ITEMS = [
    ("ingest", "📄  Document Ingestion"),
    ("graph", "🕸️  Dependency Graph"),
    ("impact", "⚡  Impact Analysis"),
    ("history", "🕒  Audit History"),
]
VALID_NAV_KEYS = {k for k, _ in NAV_ITEMS}
VALID_THEMES = {"Light", "Dark", "System"}


def render_theme_popover(key_suffix: str):
    """Compact icon pills in sidebar, full label pills on auth header."""
    current_mode = st.session_state.get("theme_mode", "Dark")
    is_sidebar = key_suffix == "sidebar"
    modes = [
        ("Light", "☀️" if is_sidebar else "☀️ Light"),
        ("Dark", "🌙" if is_sidebar else "🌙 Dark"),
        ("System", "💻" if is_sidebar else "💻 System"),
    ]
    cols = st.columns(3, gap="small")
    for col, (mode_val, label) in zip(cols, modes):
        is_active = current_mode == mode_val
        if col.button(
            label,
            key=f"theme_btn_{key_suffix}_{mode_val}",
            type="primary" if is_active else "secondary",
            use_container_width=True,
            help=f"{mode_val} Theme",
        ):
            if not is_active:
                st.session_state["theme_mode"] = mode_val
                st.query_params["theme"] = mode_val
                st.rerun()


def inject_theme_css(theme_mode: str, logged_in: bool):
    if theme_mode == "Light":
        bg_main = "#F5F3FF"
        bg_card = "#FFFFFF"
        bg_surface = "#F8F7FF"
        border_col = "#DDD6FE"
        text_primary = "#1E1B4B"
        text_secondary = "#4C1D95"
        placeholder_col = "#94A3B8"
        banner_grad = "linear-gradient(135deg, #1E1B4B 0%, #3730A3 50%, #7C3AED 100%)"
        card_shadow = "0 10px 28px rgba(76, 29, 149, 0.08)"
        hero_bg = "linear-gradient(145deg, #FFFFFF 0%, #EEF2FF 55%, #EDE9FE 100%)"
        hero_border = "#C4B5FD"
        hero_pill_bg = "rgba(124, 58, 237, 0.1)"
        hero_pill_border = "rgba(124, 58, 237, 0.28)"
        hero_pill_text = "#6D28D9"
        hero_h1 = "#1E1B4B"
        hero_p = "#3730A3"
        hero_box_bg = "rgba(255, 255, 255, 0.88)"
        hero_box_border = "#DDD6FE"
        hero_box_title = "#1E1B4B"
        hero_box_sub = "#4338CA"
        hero_tag_bg = "#EDE9FE"
        hero_tag_text = "#5B21B6"
        code_bg = "#EDE9FE"
        code_text = "#5B21B6"
        alert_bg = "#FEF2F2"
        alert_text = "#991B1B"
        system_media = ""
    else:
        bg_main = "#0B0D1A"
        bg_card = "#121528"
        bg_surface = "#1B1F38"
        border_col = "#2E335A"
        text_primary = "#F8FAFC"
        text_secondary = "#A5B4FC"
        placeholder_col = "#6B7280"
        banner_grad = "linear-gradient(135deg, #1E1B4B 0%, #312E81 48%, #7C3AED 100%)"
        card_shadow = "0 12px 32px rgba(15, 10, 40, 0.55)"
        hero_bg = "linear-gradient(145deg, #0F1024 0%, #1E1B4B 52%, #6D28D9 100%)"
        hero_border = "rgba(167, 139, 250, 0.25)"
        hero_pill_bg = "rgba(139, 92, 246, 0.22)"
        hero_pill_border = "rgba(167, 139, 250, 0.45)"
        hero_pill_text = "#DDD6FE"
        hero_h1 = "#FFFFFF"
        hero_p = "#E0E7FF"
        hero_box_bg = "rgba(255, 255, 255, 0.06)"
        hero_box_border = "rgba(167, 139, 250, 0.18)"
        hero_box_title = "#FFFFFF"
        hero_box_sub = "#C7D2FE"
        hero_tag_bg = "rgba(139, 92, 246, 0.22)"
        hero_tag_text = "#EDE9FE"
        code_bg = "#262B4D"
        code_text = "#DDD6FE"
        alert_bg = "#1E1B2E"
        alert_text = "#FCA5A5"
        system_media = ""
        if theme_mode == "System":
            system_media = """
            @media (prefers-color-scheme: light) {
                .stApp, [data-testid="stAppViewContainer"] {
                    background-color: #F5F3FF !important;
                    color: #1E1B4B !important;
                }
                .block-container h1, .block-container h2, .block-container h3,
                .block-container p, .block-container label, .block-container span {
                    color: #1E1B4B !important;
                }
                .stCaption, [data-testid="stCaptionContainer"] p {
                    color: #4C1D95 !important;
                }
                [data-testid="stMetric"],
                [data-testid="stExpander"],
                [data-testid="stExpander"] details,
                [data-testid="stForm"] {
                    background-color: #FFFFFF !important;
                    border-color: #DDD6FE !important;
                    color: #1E1B4B !important;
                }
                [data-testid="stExpander"] summary,
                [data-testid="stExpander"] summary * {
                    background-color: #F8F7FF !important;
                    color: #1E1B4B !important;
                }
                [data-testid="stTextInputRootElement"],
                [data-baseweb="input"],
                [data-baseweb="input"] > div,
                [data-baseweb="base-input"],
                .stTextInput input,
                .stTextArea textarea,
                [data-testid="stSelectbox"] div[data-baseweb="select"],
                [data-testid="stSelectbox"] div[data-baseweb="select"] > div,
                [data-testid="stSelectbox"] div[data-baseweb="select"] > div > div,
                div[data-baseweb="select"],
                div[data-baseweb="select"] > div,
                div[data-baseweb="select"] > div > div {
                    background-color: #F8F7FF !important;
                    color: #1E1B4B !important;
                    -webkit-text-fill-color: #1E1B4B !important;
                    border-color: #DDD6FE !important;
                }
                [data-testid="stSelectbox"] div[data-baseweb="select"] *,
                div[data-baseweb="select"] span,
                div[data-baseweb="select"] div {
                    color: #1E1B4B !important;
                }
                [data-testid="stFileUploaderDropzone"],
                [data-testid="stFileUploaderDropzone"] section,
                [data-testid="stFileUploaderDropzone"] button,
                [data-testid="stFileUploaderFile"],
                [data-testid="stFileUploaderFile"] > div,
                [data-testid="stFileUploaderFileData"],
                .block-container button[data-testid="stBaseButton-secondary"],
                .block-container .stButton > button:not([data-testid="stBaseButton-primary"]),
                .stDownloadButton > button {
                    background-color: #F8F7FF !important;
                    color: #1E1B4B !important;
                    border-color: #DDD6FE !important;
                }
                [data-testid="stFileUploaderFileName"],
                [data-testid="stFileUploaderFileData"] *,
                [data-testid="stFileUploaderFile"] small,
                [data-testid="stFileUploaderFile"] span,
                .block-container button[data-testid="stBaseButton-secondary"] *,
                .block-container .stButton > button:not([data-testid="stBaseButton-primary"]) * {
                    color: #1E1B4B !important;
                }
                code {
                    background-color: #EDE9FE !important;
                    color: #5B21B6 !important;
                }
                [data-testid="stException"],
                [data-testid="stException"] > div,
                [data-testid="stAlert"],
                [data-testid="stAlert"] > div,
                [data-testid="stAlertContainer"],
                div[role="alert"] {
                    background-color: #FEF2F2 !important;
                    border-color: #EF4444 !important;
                }
                [data-testid="stException"] *,
                [data-testid="stAlert"] *,
                [data-testid="stAlertContainer"] *,
                div[role="alert"] * {
                    color: #991B1B !important;
                }
                .rg-hero-card {
                    background: linear-gradient(145deg, #FFFFFF 0%, #EEF2FF 55%, #EDE9FE 100%) !important;
                    border-color: #C4B5FD !important;
                }
                .rg-hero-card h1, .rg-hero-box-title {
                    color: #1E1B4B !important;
                }
                .rg-hero-card p, .rg-hero-box-sub {
                    color: #3730A3 !important;
                }
                .rg-hero-box {
                    background: rgba(255, 255, 255, 0.88) !important;
                    border-color: #DDD6FE !important;
                }
                .rg-hero-tag {
                    background: #EDE9FE !important;
                    color: #5B21B6 !important;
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

        /* Crisp Sidebar Collapse/Expand Toggle (Blue-Purple Accent) */
        [data-testid="stExpandSidebarButton"],
        [data-testid="collapsedControl"] {{
            display: inline-flex !important;
            align-items: center !important;
            justify-content: center !important;
            background: linear-gradient(135deg, #1E1B4B 0%, #4F46E5 100%) !important;
            border: 1px solid #8B5CF6 !important;
            border-radius: 10px !important;
            padding: 6px 10px !important;
            margin: 8px !important;
            box-shadow: 0 4px 14px rgba(109, 40, 217, 0.35) !important;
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
            color: {text_primary} !important;
        }}
        .stCaption, [data-testid="stCaptionContainer"] p {{
            color: {text_secondary} !important;
        }}

        /* Inline code pills (Dept: Finance, etc.) */
        code {{
            background-color: {code_bg} !important;
            color: {code_text} !important;
            padding: 0.2rem 0.55rem !important;
            border-radius: 6px !important;
            font-weight: 600 !important;
        }}

        /* Error, Alert & Exception Boxes — Outer + Inner Containers High Contrast */
        [data-testid="stException"],
        [data-testid="stException"] > div,
        [data-testid="stAlert"],
        [data-testid="stAlert"] > div,
        [data-testid="stAlertContainer"],
        div[role="alert"] {{
            background-color: {alert_bg} !important;
            border-color: #EF4444 !important;
            border-radius: 12px !important;
        }}
        [data-testid="stException"] *,
        [data-testid="stAlert"] *,
        [data-testid="stAlertContainer"] *,
        div[role="alert"] * {{
            color: {alert_text} !important;
        }}
        [data-testid="stException"] pre,
        [data-testid="stException"] pre *,
        [data-testid="stException"] code {{
            background-color: #0F1024 !important;
            color: #F8FAFC !important;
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
            padding: 1.35rem 1.8rem;
            border-radius: 16px;
            margin-bottom: 1.5rem;
            box-shadow: 0 12px 28px -6px rgba(76, 29, 149, 0.3);
            display: flex;
            justify-content: space-between;
            align-items: center;
            border: 1px solid rgba(196, 181, 253, 0.2);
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
            color: #E0E7FF !important;
            margin-top: 0.25rem;
        }}
        .rg-badge {{
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid rgba(255, 255, 255, 0.28);
            padding: 0.45rem 0.95rem;
            border-radius: 999px;
            font-size: 0.82rem;
            font-weight: 600;
            color: #FFFFFF !important;
        }}

        /* Cards, Forms & Expander Header Fix */
        [data-testid="stMetric"],
        [data-testid="stExpander"],
        [data-testid="stExpander"] details,
        [data-testid="stForm"] {{
            background-color: {bg_card} !important;
            border: 1px solid {border_col} !important;
            border-radius: 14px !important;
            box-shadow: {card_shadow} !important;
            color: {text_primary} !important;
            overflow: hidden !important;
        }}
        [data-testid="stExpander"] summary {{
            background-color: {bg_surface} !important;
            color: {text_primary} !important;
            padding: 0.75rem 1rem !important;
            border-bottom: 1px solid {border_col} !important;
        }}
        [data-testid="stExpander"] summary *,
        [data-testid="stExpander"] summary span,
        [data-testid="stExpander"] summary p,
        [data-testid="stExpander"] summary svg {{
            color: {text_primary} !important;
            fill: {text_primary} !important;
            font-weight: 600 !important;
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

        /* Tabs Active Indicator */
        button[data-baseweb="tab"][aria-selected="true"] {{
            color: #7C3AED !important;
        }}
        div[data-baseweb="tab-highlight"] {{
            background: linear-gradient(90deg, #3B82F6 0%, #7C3AED 100%) !important;
        }}

        /* Deep Input, Selectbox & Password Eye Button Fix */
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
        .stTextArea textarea,
        [data-testid="stSelectbox"] div[data-baseweb="select"],
        [data-testid="stSelectbox"] div[data-baseweb="select"] > div,
        [data-testid="stSelectbox"] div[data-baseweb="select"] > div > div,
        div[data-baseweb="select"],
        div[data-baseweb="select"] > div,
        div[data-baseweb="select"] > div > div {{
            background-color: {bg_surface} !important;
            color: {text_primary} !important;
            border-color: {border_col} !important;
            border-radius: 10px !important;
        }}
        [data-testid="stSelectbox"] div[data-baseweb="select"] *,
        div[data-baseweb="select"] span,
        div[data-baseweb="select"] div {{
            color: {text_primary} !important;
        }}
        [data-testid="stSelectbox"] div[data-baseweb="select"] svg,
        div[data-baseweb="select"] svg {{
            color: {text_secondary} !important;
            fill: {text_secondary} !important;
        }}
        .stTextInput input::placeholder,
        .stTextArea textarea::placeholder {{
            color: {placeholder_col} !important;
            -webkit-text-fill-color: {placeholder_col} !important;
            opacity: 1 !important;
        }}

        /* Password Eye Icon */
        [data-testid="stTextInputRootElement"] button,
        [data-baseweb="input"] button,
        [data-baseweb="base-input"] button {{
            background: transparent !important;
            color: {text_secondary} !important;
            border: none !important;
            box-shadow: none !important;
        }}
        [data-testid="stTextInputRootElement"] button:hover,
        [data-baseweb="input"] button:hover {{
            background: transparent !important;
            color: {text_primary} !important;
        }}
        [data-testid="stTextInputRootElement"] button svg,
        [data-baseweb="input"] button svg {{
            fill: {text_secondary} !important;
        }}
        [data-testid="stTextInputRootElement"] button:hover svg,
        [data-baseweb="input"] button:hover svg {{
            fill: {text_primary} !important;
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

        /* File Uploader, Upload Button & Uploaded File Pill Fix */
        [data-testid="stFileUploaderDropzone"],
        [data-testid="stFileUploaderDropzone"] section {{
            background-color: {bg_surface} !important;
            border: 1.5px dashed #7C3AED !important;
            border-radius: 12px !important;
        }}
        [data-testid="stFileUploaderDropzone"] * {{
            color: {text_primary} !important;
        }}
        [data-testid="stFileUploaderDropzone"] button {{
            background-color: {bg_card} !important;
            color: {text_primary} !important;
            border: 1px solid {border_col} !important;
            border-radius: 8px !important;
        }}
        [data-testid="stFileUploaderDropzone"] button * {{
            color: {text_primary} !important;
        }}
        [data-testid="stFileUploaderFile"],
        [data-testid="stFileUploaderFile"] > div,
        [data-testid="stFileUploaderFileData"],
        .uploadedFile {{
            background-color: {bg_card} !important;
            border: 1px solid {border_col} !important;
            border-radius: 10px !important;
            color: {text_primary} !important;
        }}
        [data-testid="stFileUploaderFileName"],
        [data-testid="stFileUploaderFileData"] *,
        [data-testid="stFileUploaderFile"] small,
        [data-testid="stFileUploaderFile"] span,
        [data-testid="stFileUploaderFile"] div {{
            color: {text_primary} !important;
        }}
        [data-testid="stFileUploaderDeleteBtn"] button,
        [data-testid="stFileUploaderFile"] button {{
            background-color: transparent !important;
            color: {text_secondary} !important;
            border: none !important;
        }}
        [data-testid="stFileUploaderDeleteBtn"] svg,
        [data-testid="stFileUploaderFile"] svg {{
            fill: {text_secondary} !important;
            color: {text_secondary} !important;
        }}

        /* Secondary Buttons */
        button[data-testid="stBaseButton-secondary"],
        .stButton > button:not([data-testid="stBaseButton-primary"]):not([kind="primary"]),
        .stDownloadButton > button {{
            background-color: {bg_surface} !important;
            color: {text_primary} !important;
            border: 1px solid {border_col} !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            font-size: 0.84rem !important;
            padding: 0.45rem 0.85rem !important;
        }}
        button[data-testid="stBaseButton-secondary"] *,
        .stButton > button:not([data-testid="stBaseButton-primary"]):not([kind="primary"]) *,
        .stDownloadButton > button * {{
            color: {text_primary} !important;
        }}
        button[data-testid="stBaseButton-secondary"]:hover,
        .stButton > button:not([data-testid="stBaseButton-primary"]):not([kind="primary"]):hover,
        .stDownloadButton > button:hover {{
            border-color: #7C3AED !important;
        }}

        /* Primary CTA Buttons (Blue-to-Purple Gradient) */
        button[data-testid="stBaseButton-primary"],
        .stButton > button[kind="primary"],
        .stFormSubmitButton > button {{
            background: linear-gradient(135deg, #3B82F6 0%, #6366F1 48%, #7C3AED 100%) !important;
            color: #FFFFFF !important;
            border: 1px solid #7C3AED !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            font-size: 0.86rem !important;
            padding: 0.5rem 1.1rem !important;
            box-shadow: 0 4px 16px rgba(124, 58, 237, 0.35) !important;
        }}
        button[data-testid="stBaseButton-primary"] *,
        .stButton > button[kind="primary"] *,
        .stFormSubmitButton > button * {{
            color: #FFFFFF !important;
        }}

        /* Modern SaaS Left Sidebar & Full-Width Navigation Tabs */
        section[data-testid="stSidebar"] {{
            background: linear-gradient(180deg, #0D0F21 0%, #151836 100%) !important;
            border-right: 1px solid #2A2E57 !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{
            padding-top: 1.2rem !important;
            padding-bottom: 1.5rem !important;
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
            color: #A5B4FC !important;
        }}

        section[data-testid="stSidebar"] .stButton > button {{
            justify-content: flex-start !important;
            text-align: left !important;
            padding: 0.62rem 0.95rem !important;
            border-radius: 10px !important;
            font-size: 0.9rem !important;
            transition: all 0.18s ease !important;
        }}
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"],
        section[data-testid="stSidebar"] .stButton > button:not([data-testid="stBaseButton-primary"]) {{
            background-color: #1B1F40 !important;
            border: 1px solid #333866 !important;
            color: #E2E8F0 !important;
        }}
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"] *,
        section[data-testid="stSidebar"] .stButton > button:not([data-testid="stBaseButton-primary"]) * {{
            color: #E2E8F0 !important;
        }}
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]:hover,
        section[data-testid="stSidebar"] .stButton > button:not([data-testid="stBaseButton-primary"]):hover {{
            background-color: rgba(124, 58, 237, 0.28) !important;
            border-color: #8B5CF6 !important;
            color: #FFFFFF !important;
        }}

        /* Sidebar Theme Icon Buttons — Dark Indigo Surface */
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] .stButton > button {{
            justify-content: center !important;
            padding: 0.42rem 0.2rem !important;
        }}

        /* Sidebar Selectbox & Arrow Wrapper Fix */
        section[data-testid="stSidebar"] div[data-baseweb="select"],
        section[data-testid="stSidebar"] div[data-baseweb="select"] > div,
        section[data-testid="stSidebar"] div[data-baseweb="select"] > div > div,
        section[data-testid="stSidebar"] [data-testid="stExpander"],
        section[data-testid="stSidebar"] [data-testid="stExpander"] summary {{
            background-color: #1B1F40 !important;
            border-color: #333866 !important;
            color: #F8FAFC !important;
        }}
        section[data-testid="stSidebar"] div[data-baseweb="select"] svg {{
            fill: #A5B4FC !important;
            color: #A5B4FC !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stTextInputRootElement"],
        section[data-testid="stSidebar"] [data-baseweb="input"],
        section[data-testid="stSidebar"] [data-baseweb="input"] > div,
        section[data-testid="stSidebar"] input {{
            background-color: #0D0F21 !important;
            border-color: #333866 !important;
            color: #F8FAFC !important;
            -webkit-text-fill-color: #F8FAFC !important;
        }}

        {system_media}
        </style>
        """,
        unsafe_allow_html=True,
    )


def main():
    # Restore theme_mode from URL query param on refresh
    if "theme_mode" not in st.session_state:
        url_theme = st.query_params.get("theme", "Dark")
        st.session_state["theme_mode"] = url_theme if url_theme in VALID_THEMES else "Dark"

    # Restore active_nav tab from URL query param on refresh
    if "active_nav" not in st.session_state:
        url_tab = st.query_params.get("tab", "ingest")
        st.session_state["active_nav"] = url_tab if url_tab in VALID_NAV_KEYS else "ingest"

    db = SessionLocal()
    try:
        # Restore logged-in user across browser refreshes (F5) via signed query param
        if "user" not in st.session_state and "session" in st.query_params:
            uid = verify_session_token(st.query_params["session"])
            if uid:
                restored_user = db.query(User).filter(User.id == uid).first()
                if restored_user:
                    st.session_state["user"] = {
                        "id": restored_user.id,
                        "full_name": restored_user.full_name,
                        "email": restored_user.email,
                    }

        user = st.session_state.get("user")
        inject_theme_css(st.session_state["theme_mode"], logged_in=bool(user))

        if not user:
            render_auth_page(db, render_theme_popover)
            return

        # Keep signed session token, active tab & theme synced in URL across F5 refreshes
        expected_token = make_session_token(user["id"])
        if st.query_params.get("session") != expected_token:
            st.query_params["session"] = expected_token
        if st.query_params.get("tab") != st.session_state["active_nav"]:
            st.query_params["tab"] = st.session_state["active_nav"]
        if st.query_params.get("theme") != st.session_state["theme_mode"]:
            st.query_params["theme"] = st.session_state["theme_mode"]

        with st.sidebar:
            st.markdown(
                '<div style="display:flex;align-items:center;gap:0.55rem;margin-bottom:0.15rem;">'
                '<span style="font-size:1.5rem;">🛡️</span>'
                '<span style="font-size:1.25rem;font-weight:800;color:#FFFFFF;">AI RippleGuard</span>'
                '</div>',
                unsafe_allow_html=True,
            )
            st.caption(f"Analyst: **{user['full_name']}**")
            render_theme_popover("sidebar")

            st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)

            workspaces = get_user_workspaces(db, user["id"])
            ws_map = {ws.name: ws for ws in workspaces}
            selected_ws_name = st.selectbox("ACTIVE WORKSPACE", list(ws_map.keys()))
            active_ws = ws_map[selected_ws_name]

            with st.expander("➕ New Workspace"):
                new_ws_name = st.text_input("Workspace Name", key="new_ws_input", placeholder="e.g., HR & Compliance")
                if st.button("Create Workspace", key="create_ws_btn", type="primary", use_container_width=True):
                    if new_ws_name.strip():
                        create_workspace(db, user["id"], new_ws_name.strip())
                        st.rerun()

            st.markdown(
                "<div style='font-size:0.72rem;font-weight:700;letter-spacing:0.08em;"
                "color:#818CF8;margin:0.9rem 0 0.4rem 0.2rem;'>NAVIGATION</div>",
                unsafe_allow_html=True,
            )

            for nav_key, nav_label in NAV_ITEMS:
                is_active = st.session_state["active_nav"] == nav_key
                if st.button(
                    nav_label,
                    key=f"nav_btn_{nav_key}",
                    type="primary" if is_active else "secondary",
                    use_container_width=True,
                ):
                    if not is_active:
                        st.session_state["active_nav"] = nav_key
                        st.query_params["tab"] = nav_key
                        st.rerun()

            st.markdown("<div style='height:0.8rem;'></div>", unsafe_allow_html=True)
            docs_count = len(get_workspace_documents(db, active_ws.id))
            clauses_count = len(get_workspace_clauses(db, active_ws.id))
            edges_count = len(get_workspace_edges(db, active_ws.id))

            st.markdown(
                f"""
                <div style="background:rgba(124,58,237,0.12);border:1px solid rgba(139,92,246,0.28);
                            border-radius:10px;padding:0.65rem 0.85rem;margin-bottom:0.75rem;font-size:0.78rem;color:#DDD6FE;">
                    <strong>Workspace Index</strong><br/>
                    {docs_count} Docs · {clauses_count} Clauses · {edges_count} Links
                </div>
                """,
                unsafe_allow_html=True,
            )

            if st.button("🚪  Sign Out", key="signout_btn", type="secondary", use_container_width=True):
                st.query_params.clear()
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

        active_nav = st.session_state["active_nav"]
        if active_nav == "ingest":
            render_workspace_page(db, active_ws.id)
        elif active_nav == "graph":
            render_network_page(db, active_ws.id)
        elif active_nav == "impact":
            render_impact_page(db, active_ws.id, active_ws.name)
        elif active_nav == "history":
            render_history_page(db, active_ws.id)
    finally:
        db.close()


if __name__ == "__main__":
    main()