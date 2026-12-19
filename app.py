import logging
from collections import Counter
from contextlib import nullcontext
from html import escape

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database.connection import SessionLocal, init_db
from database.models import Workspace
from database.repository import (
    get_user_workspaces,
    create_workspace,
    update_workspace,
    delete_workspace,
)
from ui.auth_page import render_auth_page
from ui.workspace_page import render_workspace_page
from ui.network_page import render_network_page
from ui.impact_page import render_impact_page
from ui.history_page import render_history_page
from ui.session_auth import clear_session, current_user, watch_session

logger = logging.getLogger(__name__)

has_session = bool(st.session_state.get("user"))

st.set_page_config(
    page_title="AI RippleGuard | Change Impact Intelligence",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="auto" if has_session else "collapsed",
)

init_db()

NAV_ITEMS = [
    ("ingest", "Documents", ":material/description:"),
    ("graph", "Dependency graph", ":material/account_tree:"),
    ("impact", "Impact analysis", ":material/insights:"),
    ("history", "History", ":material/history:"),
]
VALID_NAV_KEYS = {key for key, _, _ in NAV_ITEMS}
VALID_THEMES = {"Light", "Dark", "System"}


def render_theme_picker(location: str):
    key = f"appearance_{location}"

    def apply_theme() -> None:
        mode = st.session_state[key]
        st.session_state["theme_mode"] = mode
        st.query_params["theme"] = mode

    st.segmented_control(
        "Appearance", ["Light", "Dark", "System"], required=True,
        default=st.session_state["theme_mode"], key=key, on_change=apply_theme,
        label_visibility="collapsed", width="stretch",
    )


LIGHT_THEME = {
    "color-scheme": "light",
    "page": "#EEF0F8",
    "page-wash": "radial-gradient(ellipse at 87% 2%, #DCE2F9 0%, transparent 55%), radial-gradient(ellipse at 4% 66%, #E7E0F4 0%, transparent 52%)",
    "sidebar": "linear-gradient(180deg, #EEF0FA, #E6EAF8)",
    "sidebar-control": "#F0F2FB",
    "widget-panel": "#F6F7FC",
    "widget-bg": "#EDF0FA",
    "layout-border": "#CED2E8",
    "panel-fill": "linear-gradient(145deg, rgba(255,255,255,0.82), rgba(233,238,252,0.68))",
    "panel-edge": "rgba(105,119,171,0.25)",
    "panel-highlight": "rgba(255,255,255,0.80)",
    "panel-inset": "rgba(213,222,248,0.34)",
    "widget-text": "#222644",
    "secondary-text": "#4A4A76",
    "widget-muted": "#505675",
    "widget-border": "#7882A8",
    "widget-accent": "#304997",
    "widget-selected": "#DCE5FB",
    "dataframe-filter": "none",
    "card-shadow": "0 6px 20px rgba(84, 55, 137, 0.09)",
    "banner": "linear-gradient(135deg, #1E1B4B 0%, #3730A3 50%, #7C3AED 100%)",
    "primary": "linear-gradient(135deg, #326EE6 0%, #5558E0 48%, #7C3AED 100%)",
    "hero": "radial-gradient(ellipse at 8% 0%, #E2E9FB 0%, transparent 60%), linear-gradient(138deg, #F5F6FD 4%, #E9E9FA 64%, #E4DCF5 100%)",
    "hero-border": "#C4C5E7",
    "hero-pill-bg": "rgba(91, 72, 163, 0.1)",
    "hero-pill-border": "rgba(91, 72, 163, 0.27)",
    "hero-box-bg": "rgba(248, 249, 255, 0.68)",
    "code-bg": "#E5E2F7",
    "code-text": "#4F3B96",
    "alert-bg": "#F4E8EF",
    "alert-text": "#762A49",
}

DARK_THEME = {
    "color-scheme": "dark",
    "page": "#0B0D1A",
    "page-wash": "radial-gradient(ellipse at 86% 3%, rgba(54,74,154,0.28) 0%, transparent 56%), radial-gradient(ellipse at 12% 68%, rgba(90,49,135,0.18) 0%, transparent 59%)",
    "sidebar": "linear-gradient(180deg, #0D0F21, #151836)",
    "sidebar-control": "#1B1F40",
    "widget-panel": "#121528",
    "widget-bg": "#1B1F38",
    "layout-border": "#2E335A",
    "panel-fill": "linear-gradient(145deg, rgba(36,46,82,0.72), rgba(19,23,44,0.83))",
    "panel-edge": "rgba(126,148,215,0.27)",
    "panel-highlight": "rgba(195,210,255,0.09)",
    "panel-inset": "rgba(108,128,206,0.12)",
    "widget-text": "#F8FAFC",
    "secondary-text": "#C7D2FE",
    "widget-muted": "#A9B5CF",
    "widget-border": "#707B9E",
    "widget-accent": "#C4B5FD",
    "widget-selected": "#30234F",
    "dataframe-filter": "invert(0.91) hue-rotate(180deg)",
    "card-shadow": "0 10px 26px rgba(48, 25, 84, 0.34)",
    "banner": "linear-gradient(135deg, #1E1B4B 0%, #312E81 48%, #7C3AED 100%)",
    "primary": "linear-gradient(135deg, #326EE6 0%, #5558E0 48%, #7C3AED 100%)",
    "hero": "radial-gradient(ellipse at 5% 0%, #273458 0%, transparent 60%), linear-gradient(145deg, #171B32 0%, #272146 62%, #3D2A61 100%)",
    "hero-border": "#544778",
    "hero-pill-bg": "rgba(162, 137, 231, 0.16)",
    "hero-pill-border": "rgba(162, 137, 231, 0.33)",
    "hero-box-bg": "rgba(228, 221, 255, 0.08)",
    "code-bg": "#352F5A",
    "code-text": "#DED0FF",
    "alert-bg": "#3B2640",
    "alert-text": "#F4BED8",
}


def inject_theme_css(theme_mode: str, logged_in: bool, compact_sidebar: bool = False):
    def theme_rule(palette: dict) -> str:
        declarations = "\n".join(f"--rg-{name}: {value};" for name, value in palette.items())
        return f":root {{ {declarations} }}"

    theme_styles = theme_rule(LIGHT_THEME if theme_mode == "Light" else DARK_THEME)
    if theme_mode == "System":
        theme_styles += f"@media (prefers-color-scheme: light) {{ {theme_rule(LIGHT_THEME)} }}"

    compact_styles = """
    @media (min-width: 769px) {
        section[data-testid="stSidebar"][data-collapsed="false"] {
            width: var(--rg-rail-width) !important;
            min-width: var(--rg-rail-width) !important;
            max-width: var(--rg-rail-width) !important;
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
            padding-inline: 0 !important;
            scrollbar-gutter: auto !important;
        }
        section[data-testid="stSidebar"] [data-testid="stSidebarResizeHandle"] { display: none !important; }
        section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
            padding-inline: 0.5rem !important;
        }
        [data-testid="stSidebarUserContent"] :is(.stButton, .stPopover) {
            display: grid;
            justify-items: center;
            width: 100% !important;
        }
        [data-testid="stSidebarUserContent"] :is(.stButton button, button[data-testid="stPopoverButton"]) {
            justify-content: center !important;
            align-items: center;
            padding: 0 !important;
            width: var(--rg-rail-control) !important;
            min-width: var(--rg-rail-control);
            min-height: var(--rg-rail-control);
            margin-inline: auto !important;
        }
        [data-testid="stSidebarUserContent"] button[data-testid="stPopoverButton"] > div {
            justify-content: center;
            gap: 0;
        }
        [data-testid="stSidebarUserContent"] button[data-testid="stPopoverButton"] > div > [aria-hidden="true"] {
            display: none;
        }
        [data-testid="stSidebarUserContent"] :is(.stButton button, button[data-testid="stPopoverButton"]) [data-testid="stMarkdownContainer"],
        section[data-testid="stSidebar"] .rg-sidebar-brand .rg-brand-text,
        section[data-testid="stSidebar"] .st-key-workspace_preferences [data-testid="stCaptionContainer"] {
            position: absolute;
            width: 1px;
            height: 1px;
            margin: -1px;
            overflow: hidden;
            clip-path: inset(50%);
            white-space: nowrap;
        }
        section[data-testid="stSidebar"] .rg-sidebar-brand { justify-content: center; }
        section[data-testid="stSidebar"] :is(.st-key-workspace_switcher, .st-key-workspace_preferences) {
            margin-inline: 0;
        }
    }
    """ if compact_sidebar else ""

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
        {theme_styles}
        :root {{
            color-scheme: var(--rg-color-scheme);
            --rg-panel-radius: 1rem;
            --rg-panel-padding: clamp(0.9rem, 1.55vw, 1.25rem);
            --rg-rail-width: 4.75rem;
            --rg-rail-control: 2.75rem;
        }}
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
            background: var(--rg-primary) !important;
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
            background-color: var(--rg-page) !important;
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stAppViewContainer"] {{ background-image: var(--rg-page-wash); }}

        :is(.block-container, [data-testid="stMainBlockContainer"]) {{
            padding: 2.35rem clamp(1.15rem, 3.2vw, 3.5rem) 2.5rem !important;
            max-width: 1340px;
        }}
        @media (max-width: 768px) {{
            :is(.block-container, [data-testid="stMainBlockContainer"]):has(.st-key-workspace_banner) {{
                padding: 3.65rem 1rem 1.75rem !important;
            }}
        }}
        .st-key-workspace_content [data-testid="stHeading"] :is(h2, h3) {{
            margin: 0;
            padding: 0;
        }}
        .st-key-workspace_content {{ gap: clamp(1rem, 1.6vw, 1.5rem) !important; }}

        .block-container h1, .block-container h2, .block-container h3,
        .block-container p, .block-container label, .block-container span {{
            color: var(--rg-widget-text) !important;
        }}
        .stCaption, [data-testid="stCaptionContainer"] p {{
            color: var(--rg-secondary-text) !important;
        }}
        [data-testid="stCaptionContainer"] {{
            opacity: 1 !important;
        }}

        /* Inline code pills (Dept: Finance, etc.) */
        code {{
            background-color: var(--rg-code-bg) !important;
            color: var(--rg-code-text) !important;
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
            background-color: var(--rg-alert-bg) !important;
            border-color: #EF4444 !important;
            border-radius: 12px !important;
        }}
        [data-testid="stException"] *,
        [data-testid="stAlert"] *,
        [data-testid="stAlertContainer"] *,
        div[role="alert"] * {{
            color: var(--rg-alert-text) !important;
        }}
        [data-testid="stException"] pre,
        [data-testid="stException"] pre *,
        [data-testid="stException"] code {{
            background-color: #0F1024 !important;
            color: #F8FAFC !important;
        }}

        /* Theme-Adaptive Auth Hero Showcase Card */
        .rg-hero-card {{
            background: var(--rg-hero) !important;
            border-radius: 20px;
            padding: 2.3rem 2.1rem;
            box-shadow: var(--rg-card-shadow);
            border: 1px solid var(--rg-hero-border) !important;
        }}
        .rg-hero-pill {{
            display: inline-block;
            background: var(--rg-hero-pill-bg);
            border: 1px solid var(--rg-hero-pill-border);
            color: var(--rg-widget-accent) !important;
            font-size: 0.75rem;
            font-weight: 700;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            padding: 0.35rem 0.85rem;
            border-radius: 999px;
            margin-bottom: 1.1rem;
        }}
        .rg-hero-card h1 {{
            color: var(--rg-widget-text) !important;
            font-size: 1.95rem;
            line-height: 1.22;
            font-weight: 800;
            margin: 0 0 0.85rem 0;
        }}
        .rg-hero-card p {{
            color: var(--rg-secondary-text) !important;
            font-size: 0.95rem;
            line-height: 1.6;
            margin-bottom: 1.5rem;
        }}
        .rg-hero-box {{
            background: var(--rg-hero-box-bg);
            border: 1px solid var(--rg-layout-border);
            border-radius: 12px;
            padding: 0.85rem 1.05rem;
        }}
        .rg-hero-box-title {{
            font-weight: 700;
            color: var(--rg-widget-text) !important;
            font-size: 0.92rem;
        }}
        .rg-hero-box-sub {{
            color: var(--rg-secondary-text) !important;
            font-size: 0.82rem;
            margin-top: 0.2rem;
        }}
        .rg-hero-tag {{
            background: var(--rg-widget-selected);
            color: var(--rg-widget-accent) !important;
            font-size: 0.74rem;
            font-weight: 600;
            padding: 0.3rem 0.7rem;
            border-radius: 6px;
        }}

        .st-key-workspace_banner {{
            background: var(--rg-banner);
            box-shadow: 0 12px 30px -14px rgba(108, 73, 166, 0.55);
            border: 1px solid rgba(155, 158, 248, 0.24);
            border-radius: var(--rg-panel-radius);
            padding: 1rem clamp(0.8rem, 2vw, 1.5rem);
            container: workspace-banner / inline-size;
        }}
        .st-key-workspace_banner [data-testid="stHorizontalBlock"] {{
            display: grid;
            grid-template-columns: minmax(0, 1fr) max-content;
            align-items: center;
            gap: 0.85rem;
        }}
        .st-key-workspace_banner [data-testid="stColumn"] {{ width: auto !important; min-width: 0; }}
        @container workspace-banner (max-width: 33rem) {{
            .st-key-workspace_banner [data-testid="stHorizontalBlock"] {{ grid-template-columns: minmax(0, 1fr); }}
            .st-key-workspace_banner .st-key-appearance_workspace {{ margin-inline-start: 0; }}
        }}
        .rg-workspace-heading {{
            display: flex;
            flex-direction: column;
            gap: 0.35rem;
            overflow-wrap: anywhere;
        }}
        .rg-workspace-heading > span {{
            color: #F5F0FF !important;
            font-size: 0.75rem;
            line-height: 1.25;
            font-weight: 650;
        }}
        .rg-workspace-heading h1 {{
            color: #F9F8FF !important;
            font-size: clamp(1.35rem, 2.7vw, 2rem);
            line-height: 1.2;
            margin: 0;
            padding: 0;
            letter-spacing: -0.025em;
        }}
        .rg-workspace-heading p {{
            color: #F5F0FF !important;
            margin: 0;
            font-size: 0.875rem;
            line-height: 1.4;
        }}
        .st-key-appearance_workspace {{
            --rg-widget-bg: #312B60;
            --rg-widget-text: #F2EEFF;
            --rg-widget-border: #9B8AD2;
            --rg-widget-accent: #F4EEFF;
            --rg-widget-selected: #6251A0;
        }}
        .st-key-appearance_workspace, .st-key-appearance_auth {{
            width: max-content;
            max-width: 100%;
            margin-left: auto;
        }}
        @media (max-width: 768px) {{
            .st-key-appearance_workspace, .st-key-appearance_auth {{ margin-left: 0; }}
            .st-key-sidebar_size {{ display: none !important; }}
        }}

        /* One surface treatment for the workspace panels, including native forms and expanders. */
        :is(.st-key-document_upload, .st-key-document_library, .st-key-dependency_inspector, .st-key-impact_prediction),
        .st-key-workspace_content [data-testid="stMetric"],
        [data-testid="stForm"], [data-testid="stExpander"] > details,
        [data-testid="stPlotlyChart"] {{
            background: var(--rg-panel-fill) !important;
            border: 1px solid var(--rg-panel-edge) !important;
            border-radius: var(--rg-panel-radius) !important;
            box-shadow: inset 0 1px 0 var(--rg-panel-highlight), var(--rg-card-shadow) !important;
            backdrop-filter: blur(14px);
            color: var(--rg-widget-text) !important;
        }}
        :is(.st-key-document_upload, .st-key-document_library, .st-key-dependency_inspector, .st-key-impact_prediction) {{
            padding: var(--rg-panel-padding);
        }}
        .st-key-document_upload {{ container: document-upload / inline-size; }}
        @container document-upload (max-width: 39rem) {{
            .st-key-document_upload_actions [data-testid="stHorizontalBlock"] {{
                display: grid;
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 0.65rem;
            }}
            .st-key-document_upload_actions [data-testid="stColumn"] {{ width: 100% !important; min-width: 0; }}
            .st-key-document_upload_actions [data-testid="stColumn"]:first-child {{ grid-column: 1 / -1; }}
        }}
        @container document-upload (max-width: 17rem) {{
            .st-key-document_upload_actions [data-testid="stHorizontalBlock"] {{ grid-template-columns: minmax(0, 1fr); }}
        }}
        .st-key-workspace_content [data-testid="stMetric"] {{
            padding: 0.85rem var(--rg-panel-padding) !important;
            min-height: 5.4rem;
        }}
        @media (max-width: 640px) {{
            .st-key-document_overview [data-testid="stHorizontalBlock"] {{
                display: grid;
                grid-template-columns: repeat(3, minmax(0, 1fr));
                gap: 0.45rem;
            }}
            .st-key-document_overview [data-testid="stColumn"] {{ width: 100% !important; min-width: 0; }}
            .st-key-workspace_content .st-key-document_overview [data-testid="stMetric"] {{
                padding: 0.55rem !important;
                min-height: 5.65rem;
            }}
            .st-key-document_overview [data-testid="stMetricLabel"] {{ min-height: 2.1rem; }}
            .st-key-document_overview [data-testid="stMetricLabel"] p {{
                font-size: 0.68rem !important;
                letter-spacing: 0;
                white-space: normal;
            }}
            .st-key-document_overview [data-testid="stMetricValue"] div {{ font-size: 1.4rem !important; }}
        }}
        .st-key-document_library [class*="st-key-document_row_"] {{
            padding: 0.55rem 0;
            border-top: 1px solid var(--rg-panel-edge);
        }}
        .st-key-document_library [class*="st-key-document_row_"] [data-testid="stHorizontalBlock"] {{
            display: grid;
            grid-template-columns: minmax(0, 1fr) auto auto;
            align-items: center;
            gap: 0.75rem;
        }}
        .st-key-document_library [class*="st-key-document_row_"] [data-testid="stColumn"] {{
            width: auto !important;
            min-width: 0;
            overflow-wrap: anywhere;
        }}
        @media (max-width: 640px) {{
            .st-key-document_library [class*="st-key-document_row_"] [data-testid="stHorizontalBlock"] {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }}
            .st-key-document_library [class*="st-key-document_row_"] [data-testid="stColumn"]:first-child {{
                grid-column: 1 / -1;
            }}
        }}
        .rg-document-name {{ font-weight: 650; }}
        .rg-document-meta {{
            margin-top: 0.2rem;
            color: var(--rg-widget-muted);
            font-size: 0.8rem;
        }}
        [data-testid="stExpander"] details[open] > summary {{
            border-bottom: 1px solid var(--rg-panel-edge) !important;
        }}
        [data-testid="stExpander"] summary {{
            background: var(--rg-panel-inset) !important;
            color: var(--rg-widget-text) !important;
            padding: 0.8rem var(--rg-panel-padding) !important;
            border-bottom: 0 !important;
        }}
        [data-testid="stExpander"] [data-testid="stForm"] {{
            background: transparent !important;
            border: 0 !important;
            box-shadow: none !important;
            backdrop-filter: none;
            padding: 0 !important;
        }}
        [data-testid="stExpander"] summary *,
        [data-testid="stExpander"] summary span,
        [data-testid="stExpander"] summary p,
        [data-testid="stExpander"] summary svg {{
            color: var(--rg-widget-text) !important;
            fill: var(--rg-widget-text) !important;
            font-weight: 600 !important;
        }}
        [data-testid="stMetricLabel"] p {{
            font-size: 0.8rem !important;
            font-weight: 700 !important;
            color: var(--rg-secondary-text) !important;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}
        [data-testid="stMetricValue"] div {{
            font-size: 1.85rem !important;
            font-weight: 800 !important;
            color: var(--rg-widget-text) !important;
        }}

        /* Tabs Active Indicator */
        [role="tab"][aria-selected="true"],
        [role="tab"][aria-selected="true"] [data-testid="stMarkdownContainer"] p {{
            color: var(--rg-widget-accent) !important;
        }}
        [data-baseweb="tab-highlight"], [data-testid="stTabHighlight"] {{
            background: var(--rg-widget-accent) !important;
        }}

        /* Deep Input, Selectbox & Password Eye Button Fix */
        [data-testid="stTextInputRootElement"],
        [data-baseweb="input"],
        [data-baseweb="input"] > div,
        [data-baseweb="base-input"],
        [data-baseweb="base-input"] > div {{
            background-color: var(--rg-widget-bg) !important;
            color: var(--rg-widget-text) !important;
        }}

        :is(.stTextInput, .stTextArea) :is(input, textarea) {{
            color-scheme: var(--rg-color-scheme);
        }}
        .stTextInput input:is(:autofill, :-webkit-autofill) {{
            -webkit-text-fill-color: var(--rg-widget-text) !important;
            caret-color: var(--rg-widget-text);
            box-shadow: inset 0 0 0 1000px var(--rg-widget-bg) !important;
        }}
        [data-testid="stTextInputRootElement"],
        [data-baseweb="input"] {{
            border: 1px solid var(--rg-layout-border) !important;
            border-radius: 10px !important;
            overflow: hidden !important;
        }}
        .stTextInput input {{
            background-color: var(--rg-widget-bg) !important;
            color: var(--rg-widget-text) !important;
            -webkit-text-fill-color: var(--rg-widget-text) !important;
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
            background-color: var(--rg-widget-bg) !important;
            color: var(--rg-widget-text) !important;
            border-color: var(--rg-layout-border) !important;
            border-radius: 10px !important;
        }}
        [data-testid="stSelectbox"] div[data-baseweb="select"] *,
        div[data-baseweb="select"] span,
        div[data-baseweb="select"] div {{
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stSelectbox"] div[data-baseweb="select"] svg,
        div[data-baseweb="select"] svg {{
            color: var(--rg-secondary-text) !important;
            fill: var(--rg-secondary-text) !important;
        }}
        .stTextInput input::placeholder,
        .stTextArea textarea::placeholder {{
            color: var(--rg-widget-muted) !important;
            -webkit-text-fill-color: var(--rg-widget-muted) !important;
            opacity: 1 !important;
        }}

        /* Password Eye Icon */
        [data-testid="stTextInputRootElement"] button,
        [data-baseweb="input"] button,
        [data-baseweb="base-input"] button {{
            background: transparent !important;
            color: var(--rg-secondary-text) !important;
            border: none !important;
            box-shadow: none !important;
        }}
        [data-testid="stTextInputRootElement"] button:hover,
        [data-baseweb="input"] button:hover {{
            background: transparent !important;
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stTextInputRootElement"] button svg,
        [data-baseweb="input"] button svg {{
            fill: var(--rg-secondary-text) !important;
        }}
        [data-testid="stTextInputRootElement"] button:hover svg,
        [data-baseweb="input"] button:hover svg {{
            fill: var(--rg-widget-text) !important;
        }}

        /* Dropdown Menus (Selectbox Popover) */
        [data-testid="stSelectboxVirtualDropdown"],
        ul[data-baseweb="menu"],
        div[data-baseweb="popover"] > div {{
            background-color: var(--rg-widget-panel) !important;
            border: 1px solid var(--rg-layout-border) !important;
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stSelectboxVirtualDropdown"] [role="option"],
        [data-testid="stSelectboxVirtualDropdown"] [role="option"] *,
        ul[data-baseweb="menu"] li,
        ul[data-baseweb="menu"] li * {{
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stSelectboxVirtualDropdown"] [role="option"] {{
            background-color: var(--rg-widget-panel) !important;
        }}
        [data-testid="stSelectboxVirtualDropdown"] [role="option"]:is(:hover, :focus-visible, [aria-selected="true"]),
        ul[data-baseweb="menu"] li:hover {{
            background-color: var(--rg-widget-selected) !important;
        }}

        /* File Uploader, Upload Button & Uploaded File Pill Fix */
        [data-testid="stFileUploaderDropzone"],
        [data-testid="stFileUploaderDropzone"] section {{
            background: var(--rg-panel-inset) !important;
            border: 1px dashed var(--rg-widget-border) !important;
            border-radius: 12px !important;
        }}
        [data-testid="stFileUploaderDropzone"] * {{
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stFileUploaderDropzone"] button {{
            background-color: var(--rg-widget-panel) !important;
            color: var(--rg-widget-text) !important;
            border: 1px solid var(--rg-layout-border) !important;
            border-radius: 8px !important;
        }}
        [data-testid="stFileUploaderDropzone"] button * {{
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stFileChip"],
        [data-testid="stFileUploaderFile"],
        [data-testid="stFileUploaderFile"] > div,
        [data-testid="stFileUploaderFileData"],
        .uploadedFile {{
            background-color: var(--rg-widget-panel) !important;
            border: 1px solid var(--rg-layout-border) !important;
            border-radius: 10px !important;
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stFileChipName"],
        [data-testid="stFileUploaderFileName"],
        [data-testid="stFileUploaderFileData"] *,
        [data-testid="stFileUploaderFile"] small,
        [data-testid="stFileUploaderFile"] span,
        [data-testid="stFileUploaderFile"] div {{
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stFileChipDeleteBtn"],
        [data-testid="stFileChip"] button,
        [data-testid="stFileUploaderDeleteBtn"] button,
        [data-testid="stFileUploaderFile"] button {{
            background-color: transparent !important;
            color: var(--rg-secondary-text) !important;
            border: none !important;
        }}
        [data-testid="stFileChipDeleteBtn"] svg,
        [data-testid="stFileUploaderDeleteBtn"] svg,
        [data-testid="stFileUploaderFile"] svg {{
            fill: var(--rg-secondary-text) !important;
            color: var(--rg-secondary-text) !important;
        }}

        /* Secondary Buttons */
        button[data-testid="stBaseButton-secondary"],
        .stButton > button:not([data-testid="stBaseButton-primary"]):not([kind="primary"]),
        .stDownloadButton > button {{
            background-color: var(--rg-widget-bg) !important;
            color: var(--rg-widget-text) !important;
            border: 1px solid var(--rg-layout-border) !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            font-size: 0.84rem !important;
            padding: 0.45rem 0.85rem !important;
        }}
        button[data-testid="stBaseButton-secondary"] *,
        .stButton > button:not([data-testid="stBaseButton-primary"]):not([kind="primary"]) *,
        .stDownloadButton > button * {{
            color: var(--rg-widget-text) !important;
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
            background: var(--rg-primary) !important;
            color: #FFFFFF !important;
            border: 1px solid #7C3AED !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            font-size: 0.86rem !important;
            padding: 0.5rem 1.1rem !important;
            box-shadow: 0 4px 16px rgba(124, 58, 237, 0.35) !important;
        }}
        section[data-testid="stSidebar"] {{
            background: var(--rg-sidebar) !important;
            color: var(--rg-widget-text) !important;
            border-right: 1px solid var(--rg-panel-edge) !important;
            color-scheme: inherit;
        }}
        section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{
            padding: 1.2rem 1rem 1.5rem !important;
        }}
        @media (min-width: 769px) {{
            section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {{ display: none !important; }}
            section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{
                padding-top: 2.25rem !important;
            }}
        }}
        section[data-testid="stSidebar"] [data-testid="stWidgetLabel"],
        section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {{
            color: var(--rg-widget-text) !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{
            color: var(--rg-widget-muted) !important;
        }}
        .rg-sidebar-brand {{
            display: flex;
            align-items: center;
            gap: 0.55rem;
            font-size: 1.05rem;
            font-weight: 750;
            color: var(--rg-widget-text);
            margin: 0.1rem 0 0.4rem;
        }}
        .rg-brand-icon {{
            display: grid;
            place-items: center;
            width: 2rem;
            height: 2rem;
            border-radius: 0.55rem;
            color: var(--rg-widget-accent);
            background: var(--rg-widget-selected);
        }}
        .st-key-workspace_switcher {{
            padding-bottom: 0.5rem;
            border-bottom: 1px solid var(--rg-panel-edge);
        }}
        .st-key-workspace_preferences {{
            padding-top: 0.65rem;
            border-top: 1px solid var(--rg-panel-edge);
        }}
        .st-key-workspace_navigation button,
        .st-key-workspace_switcher .stButton button,
        .st-key-signout_btn button {{
            justify-content: flex-start !important;
            text-align: left !important;
            min-height: 2.5rem;
            padding: 0.45rem 0.65rem !important;
        }}
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"] {{
            background: var(--rg-sidebar-control) !important;
            border-color: var(--rg-layout-border) !important;
        }}
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"],
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"] * {{
            color: var(--rg-widget-text) !important;
        }}
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]:hover {{
            background: var(--rg-widget-bg) !important;
            border-color: var(--rg-widget-border) !important;
        }}
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {{
            background: var(--rg-primary) !important;
            border-color: #7651D4 !important;
            box-shadow: 0 6px 18px -9px rgba(125, 68, 216, 0.8) !important;
        }}
        @media (min-width: 769px) {{
            [data-testid="stSidebarCollapseButton"] {{ display: none !important; }}
        }}
        [data-testid="stSidebarCollapseButton"] {{
            opacity: 1 !important;
            visibility: visible !important;
        }}
        [data-testid="stSidebarCollapseButton"] button {{
            color: var(--rg-widget-accent) !important;
        }}

        {compact_styles}

        button[data-testid="stBaseButton-primary"] *,
        .stButton > button[kind="primary"] *,
        .stFormSubmitButton > button * {{
            color: #FFFFFF !important;
        }}

        section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"],
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] * {{
            color: #FFFFFF !important;
        }}
        [data-testid="stDialog"] [role="dialog"], [data-testid="stDialog"][role="dialog"] {{
            background: var(--rg-panel-fill) !important;
            color: var(--rg-widget-text) !important;
            border: 1px solid var(--rg-panel-edge);
            border-radius: var(--rg-panel-radius);
            backdrop-filter: blur(22px);
        }}
        [data-testid="stDialog"] [role="dialog"] h2,
        [data-testid="stDialog"] [role="dialog"] [data-testid="stWidgetLabel"] p,
        [data-testid="stDialog"] button[aria-label="Close"] {{
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stDialog"] [data-testid="stForm"] {{
            padding: 0 !important;
            background: transparent !important;
            border: 0 !important;
            box-shadow: none !important;
        }}
        .st-key-cancel_workspace button, .st-key-confirm_workspace_delete button {{
            background: var(--rg-widget-bg) !important;
            border-color: var(--rg-layout-border) !important;
            box-shadow: none !important;
        }}
        .st-key-cancel_workspace button, .st-key-cancel_workspace button *,
        .st-key-confirm_workspace_delete button, .st-key-confirm_workspace_delete button * {{
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stPopoverBody"], [data-testid="stToast"], .stTooltipContent {{
            background: var(--rg-widget-panel) !important;
            color: var(--rg-widget-text) !important;
            border: 1px solid var(--rg-panel-edge) !important;
        }}
        [data-testid="stPopoverBody"]:has(.st-key-workspace_picker) {{
            min-width: min(17rem, calc(100vw - 2rem));
        }}
        [data-testid="stPopoverBody"] label, [data-testid="stPopoverBody"] label p,
        [data-testid="stToast"] p, .stTooltipContent p {{ color: var(--rg-widget-text) !important; }}
        [data-testid="stToastContainer"] {{
            top: auto !important;
            bottom: 1rem !important;
            pointer-events: none;
        }}
        [data-testid="stToast"] {{ pointer-events: none; }}
        [data-testid="stToast"] button {{ pointer-events: auto; }}
        [data-testid="stPopoverButton"] {{
            background: var(--rg-widget-bg) !important;
            border-color: var(--rg-layout-border) !important;
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] p,
        [data-testid="stPopoverButton"] [data-testid="stIconMaterial"] {{
            color: var(--rg-widget-text) !important;
        }}

        [data-testid="stTextInputRootElement"], .stTextArea textarea,
        [data-testid="stNumberInput"] input, [data-testid="stDateInputField"],
        [data-testid="stSelectbox"] [role="group"]:has([role="combobox"]),
        button[data-variant="segmented_control"] {{
            background-color: var(--rg-widget-bg) !important;
            border-color: var(--rg-widget-border) !important;
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stSelectbox"] [role="combobox"],
        [data-testid="stSelectbox"] button[aria-haspopup="listbox"],
        [data-testid="stDateInputCalendarButton"] {{
            background: transparent !important;
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stSelectbox"] [role="combobox"]::placeholder {{
            color: var(--rg-widget-muted) !important;
            opacity: 1 !important;
        }}
        [data-testid="stDateInputField"] span {{
            color: var(--rg-widget-text) !important;
        }}
        [data-testid="stTooltipIcon"] button,
        [data-testid="stTooltipIcon"] button svg {{
            color: var(--rg-widget-muted) !important;
        }}
        [data-testid="stSelectbox"] [role="combobox"] *,
        button[data-variant="segmented_control"] * {{
            color: inherit !important;
        }}
        button[data-variant="segmented_control"][aria-checked="true"] {{
            background-color: var(--rg-widget-selected) !important;
            border-color: var(--rg-widget-accent) !important;
            color: var(--rg-widget-accent) !important;
        }}
        .st-key-appearance_workspace button[data-variant="segmented_control"][aria-checked="true"],
        .st-key-appearance_auth button[data-variant="segmented_control"][aria-checked="true"] {{
            background: var(--rg-primary) !important;
            border-color: #7651D4 !important;
            color: #FFFFFF !important;
        }}
        button:focus-visible, input:focus-visible, textarea:focus-visible,
        summary:focus-visible, [data-testid="stDateInputField"] [role="spinbutton"]:focus-visible {{
            outline: 2px solid var(--rg-widget-accent) !important;
            outline-offset: 2px;
        }}
        [data-testid="stTextInputRootElement"]:focus-within,
        [data-testid="stDateInputField"]:focus-within,
        [data-testid="stSelectbox"] [role="group"]:focus-within {{
            border-color: var(--rg-widget-accent) !important;
        }}
        /* The dataframe grid paints its cells on a canvas using Streamlit's native theme. */
        [data-testid="stDataFrame"] .stDataFrameGlideDataEditor canvas {{
            filter: var(--rg-dataframe-filter);
        }}
        [data-testid="stDataFrameResizable"] {{
            border-color: var(--rg-panel-edge) !important;
        }}
        [data-testid="stPlotlyChart"] .modebar-btn path {{
            fill: var(--rg-widget-muted);
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.dialog("New workspace")
def render_create_workspace(user_id: int) -> None:
    user = current_user(activity=True)
    if user is None or user["id"] != user_id:
        st.rerun()
    st.caption("Keep related PDFs, dependency links and impact analyses together.")
    with st.form("create_workspace", border=False):
        name = st.text_input("Workspace name", placeholder="e.g., Vendor payments review", max_chars=150)
        description = st.text_area("Description (optional)", placeholder="What is this workspace for?", max_chars=500)
        cancel_col, submit_col = st.columns([1, 2])
        submitted = submit_col.form_submit_button("Create workspace", type="primary", width="stretch")
        cancelled = cancel_col.form_submit_button("Cancel", key="cancel_workspace", width="stretch")

    if cancelled:
        st.rerun()
    if not submitted:
        return
    if not name.strip():
        st.warning("Enter a workspace name.")
        return

    try:
        with SessionLocal() as db:
            workspace = create_workspace(db, user_id, name, description)
            workspace_id = workspace.id
    except SQLAlchemyError:
        logger.exception("Failed to create a workspace for user %s", user_id)
        st.error("The workspace could not be saved. Try again in a moment.")
        return

    st.session_state["new_workspace_id"] = workspace_id
    st.session_state["active_nav"] = "ingest"
    st.rerun()


@st.dialog("Manage workspace")
def render_manage_workspace(user_id: int, workspace_id: int, current_name: str, current_description: str) -> None:
    user = current_user(activity=True)
    if user is None or user["id"] != user_id:
        st.rerun()
    with st.form("edit_workspace", border=False):
        name = st.text_input("Workspace name", value=current_name, max_chars=150)
        description = st.text_area("Description (optional)", value=current_description, max_chars=500)
        save = st.form_submit_button("Save changes", type="primary", width="stretch")
    if save:
        if not name.strip():
            st.warning("Enter a workspace name.")
        else:
            try:
                with SessionLocal() as db:
                    saved = update_workspace(db, user_id, workspace_id, name, description)
            except SQLAlchemyError:
                logger.exception("Failed to update workspace %s", workspace_id)
                st.error("Changes could not be saved. Try again in a moment.")
            else:
                if saved:
                    st.session_state["notice"] = "Workspace changes saved."
                    st.rerun()
                st.error("This workspace is no longer available.")

    with st.expander("Delete workspace"):
        st.warning("Deleting this workspace permanently removes its documents, training data and analyses.")
        with st.form("delete_workspace", border=False):
            confirmed = st.checkbox("I want to permanently delete this workspace and its data.")
            remove = st.form_submit_button("Delete workspace", key="confirm_workspace_delete", width="stretch")
        if remove:
            if not confirmed:
                st.warning("Confirm the deletion before continuing.")
                return
            try:
                with SessionLocal() as db:
                    removed = delete_workspace(db, user_id, workspace_id)
            except SQLAlchemyError:
                logger.exception("Failed to delete workspace %s", workspace_id)
                st.error("The workspace could not be deleted. Try again in a moment.")
                return
            if not removed:
                st.error("This workspace is no longer available.")
                return
            st.session_state["notice"] = "Workspace deleted."
            st.session_state["active_nav"] = "ingest"
            st.rerun()


def render_workspace_sidebar(db: Session, user: dict) -> Workspace | None:
    compact = st.session_state.get("sidebar_compact", False)
    workspaces = {workspace.id: workspace for workspace in get_user_workspaces(db, user["id"])}
    created_id = st.session_state.pop("new_workspace_id", None)
    if created_id in workspaces:
        st.session_state["workspace_picker"] = created_id
    elif st.session_state.get("workspace_picker") not in workspaces:
        requested_id = st.query_params.get("workspace")
        st.session_state["workspace_picker"] = next(
            (workspace_id for workspace_id in workspaces if str(workspace_id) == requested_id),
            next(iter(workspaces), None),
        )

    name_counts = Counter(workspace.name for workspace in workspaces.values())
    names = {
        workspace.id: f"{workspace.name} · #{workspace.id}" if name_counts[workspace.name] > 1 else workspace.name
        for workspace in workspaces.values()
    }

    with st.sidebar:
        st.markdown(
            '<div class="rg-sidebar-brand"><span class="rg-brand-icon" aria-hidden="true">🛡</span>'
            '<span class="rg-brand-text">AI RippleGuard</span></div>',
            unsafe_allow_html=True,
        )
        toggle_label = "Expand sidebar" if compact else "Minimize sidebar"
        toggle_icon = ":material/left_panel_open:" if compact else ":material/left_panel_close:"
        if st.button(toggle_label, icon=toggle_icon, key="sidebar_size", help=toggle_label if compact else None, width="stretch"):
            st.session_state["sidebar_compact"] = not compact
            st.rerun()
        with st.container(key="workspace_switcher"):
            picker = st.popover("Switch workspace", icon=":material/folder_open:", width="stretch") if compact else nullcontext()
            with picker:
                selected_id = st.selectbox(
                    "Workspace", list(workspaces), key="workspace_picker", format_func=names.__getitem__,
                    placeholder="No workspaces yet",
                )
            if st.button("New workspace", icon=":material/add:", key="new_workspace", help="New workspace", width="stretch"):
                render_create_workspace(user["id"])
            selected = workspaces.get(selected_id)
            if st.button(
                "Manage workspace", icon=":material/settings:", key="manage_workspace",
                help="Edit or delete the selected workspace", disabled=selected is None, width="stretch",
            ) and selected is not None:
                render_manage_workspace(user["id"], selected.id, selected.name, selected.description or "")

        with st.container(key="workspace_navigation", gap="small"):
            for nav_key, nav_label, nav_icon in NAV_ITEMS:
                is_active = st.session_state["active_nav"] == nav_key
                if st.button(
                    nav_label, key=f"nav_btn_{nav_key}", icon=nav_icon, help=nav_label if compact else None,
                    type="primary" if is_active else "secondary", width="stretch",
                ) and not is_active:
                    st.session_state["active_nav"] = nav_key
                    st.query_params["tab"] = nav_key
                    st.rerun()

        with st.container(key="workspace_preferences"):
            st.caption(user["full_name"])
            if st.button("Sign out", icon=":material/logout:", key="signout_btn", help="Sign out" if compact else None, width="stretch"):
                clear_session()
                st.rerun()

    if selected_id is not None and st.query_params.get("workspace") != str(selected_id):
        st.query_params["workspace"] = selected_id
    elif selected_id is None and "workspace" in st.query_params:
        del st.query_params["workspace"]
    if created_id in workspaces:
        st.toast(f"{workspaces[created_id].name} is ready.", icon=":material/check_circle:")
    return workspaces.get(selected_id)


def main():
    if "session" in st.query_params:
        del st.query_params["session"]
    user = current_user(activity=True)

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
        inject_theme_css(st.session_state["theme_mode"], bool(user), st.session_state.get("sidebar_compact", False))
        if notice := st.session_state.pop("notice", None):
            st.toast(notice)

        if not user:
            render_auth_page(db, render_theme_picker)
            return

        watch_session()
        if st.query_params.get("tab") != st.session_state["active_nav"]:
            st.query_params["tab"] = st.session_state["active_nav"]
        if st.query_params.get("theme") != st.session_state["theme_mode"]:
            st.query_params["theme"] = st.session_state["theme_mode"]

        active_ws = render_workspace_sidebar(db, user)
        with st.container(key="workspace_banner"):
            workspace_col, appearance_col = st.columns([2, 1], vertical_alignment="center")
            with workspace_col:
                name = escape(active_ws.name) if active_ws is not None else "Workspaces"
                description = escape(active_ws.description) if active_ws is not None and active_ws.description else ""
                st.html(
                    f'<div class="rg-workspace-heading"><span>Workspace</span><h1>{name}</h1>'
                    + (f'<p>{description}</p>' if description else "") + "</div>"
                )
            with appearance_col:
                render_theme_picker("workspace")
        if active_ws is None:
            st.info("Create a workspace to start adding documents and running impact analysis.")
            return

        active_nav = st.session_state["active_nav"]
        with st.container(key="workspace_content", gap="medium"):
            if active_nav == "ingest":
                render_workspace_page(db, active_ws.id)
            elif active_nav == "graph":
                render_network_page(db, active_ws.id)
            elif active_nav == "impact":
                render_impact_page(db, active_ws.id)
            elif active_nav == "history":
                render_history_page(db, active_ws.id)
    finally:
        db.close()


if __name__ == "__main__":
    main()
