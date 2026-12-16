import streamlit as st
from sqlalchemy.orm import Session
from database.repository import authenticate_user, create_user


def render_auth_page(db: Session, render_theme_popover=None):
    top_left, top_right = st.columns([5.2, 2.3])
    with top_left:
        st.markdown(
            '<div style="display:flex;align-items:center;gap:0.65rem;padding-top:0.25rem;">'
            '<span style="font-size:1.6rem;">🛡️</span>'
            '<span style="font-size:1.3rem;font-weight:800;letter-spacing:-0.02em;">AI RippleGuard</span>'
            '<span style="font-size:0.75rem;font-weight:600;padding:0.22rem 0.65rem;border-radius:999px;'
            'background:var(--rg-widget-selected);color:var(--rg-widget-accent);border:1px solid var(--rg-layout-border);">'
            'Enterprise Impact Engine</span></div>',
            unsafe_allow_html=True,
        )
    with top_right:
        if render_theme_popover:
            render_theme_popover("auth")

    st.markdown("<div style='height: 1.4rem;'></div>", unsafe_allow_html=True)

    left_col, spacer, right_col = st.columns([1.15, 0.1, 1.05])

    with left_col:
        hero_html = (
            '<div class="rg-hero-card">'
            '<div class="rg-hero-pill">Predictive Governance &amp; Dependency AI</div>'
            '<h1>See Every Ripple Before You Change a Single Rule.</h1>'
            '<p>Upload organizational policies, SOPs, and requirement PDFs. AI RippleGuard maps hidden '
            'cross-departmental dependencies and predicts downstream risk before rollout.</p>'
            '<div style="display:flex;flex-direction:column;gap:0.85rem;margin-bottom:1.5rem;">'
            '<div class="rg-hero-box">'
            '<div class="rg-hero-box-title">🔍 Cross-Document Clause Intelligence</div>'
            '<div class="rg-hero-box-sub">Semantic embeddings &amp; entity extraction uncover hidden links across departments.</div>'
            '</div>'
            '<div class="rg-hero-box">'
            '<div class="rg-hero-box-title">🕸️ Multi-Hop Ripple Graph Simulation</div>'
            '<div class="rg-hero-box-sub">Trace 1st and 2nd degree downstream impacts with High, Medium, and Low severity scoring.</div>'
            '</div>'
            '<div class="rg-hero-box">'
            '<div class="rg-hero-box-title">📑 Evidence-Backed Audit Reports</div>'
            '<div class="rg-hero-box-sub">Every predicted impact cites exact PDF clauses, page numbers, and mitigation steps.</div>'
            '</div>'
            '</div>'
            '<div style="display:flex;gap:0.5rem;flex-wrap:wrap;">'
            '<span class="rg-hero-tag">Sentence-Transformers</span>'
            '<span class="rg-hero-tag">NetworkX Graph</span>'
            '<span class="rg-hero-tag">PostgreSQL Audit Store</span>'
            '</div></div>'
        )
        st.markdown(hero_html, unsafe_allow_html=True)

    with right_col:
        st.markdown(
            '<div style="padding:0.3rem 0 0.8rem 0;">'
            '<h2 style="margin:0;font-size:1.65rem;font-weight:800;">Welcome Back</h2>'
            '<p style="opacity:0.75;font-size:0.92rem;margin-top:0.25rem;">'
            'Sign in to access your workspaces or create a new analyst account.</p></div>',
            unsafe_allow_html=True,
        )

        tab_login, tab_register = st.tabs(["🔐 Sign In", "✨ Create Account"])

        with tab_login:
            with st.form("login_form"):
                email = st.text_input("Work Email", placeholder="name@organization.com")
                password = st.text_input("Password", type="password", placeholder="Enter your password")
                st.markdown("<div style='height: 0.3rem;'></div>", unsafe_allow_html=True)
                submitted = st.form_submit_button("Continue to Workspace →", use_container_width=True)
                if submitted:
                    if not email or not password:
                        st.error("Please enter both email and password.")
                    else:
                        user = authenticate_user(db, email, password)
                        if user:
                            st.session_state["user"] = {
                                "id": user.id,
                                "full_name": user.full_name,
                                "email": user.email,
                            }
                            st.rerun()
                        else:
                            st.error("Invalid email or password.")

        with tab_register:
            with st.form("register_form"):
                full_name = st.text_input("Full Name", placeholder="Muhammad Mustafa")
                reg_email = st.text_input("Work Email", placeholder="name@organization.com")
                reg_password = st.text_input("Create Password", type="password", placeholder="Minimum 6 characters")
                st.markdown("<div style='height: 0.3rem;'></div>", unsafe_allow_html=True)
                reg_submitted = st.form_submit_button("Create Account & Launch →", use_container_width=True)
                if reg_submitted:
                    if not full_name or not reg_email or len(reg_password) < 6:
                        st.error("Please provide your name, valid email, and a password of at least 6 characters.")
                    else:
                        try:
                            user = create_user(db, full_name, reg_email, reg_password)
                            st.session_state["user"] = {
                                "id": user.id,
                                "full_name": user.full_name,
                                "email": user.email,
                            }
                            st.success("Account created successfully.")
                            st.rerun()
                        except Exception:
                            db.rollback()
                            st.error("An account with this email already exists.")
