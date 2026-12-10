"""
SOVEREIGN AI - Login & Initial Administrator Setup Page

Streamlit login interface for local authentication.
Never hardcodes default passwords.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.auth import (
    Role,
    authenticate,
    create_session,
    create_user,
    ensure_admin_exists,
    register_user,
)
from backend.utils import get_logger
from frontend.styles import inject_css

_log = get_logger(__name__)


def _switch_auth_view(view: str) -> None:
    st.session_state["auth_view"] = view
    for key in (
        "login_email",
        "login_password",
        "login_error",
        "register_email",
        "register_username",
        "register_password",
    ):
        st.session_state.pop(key, None)


def _clear_login_error() -> None:
    st.session_state.pop("login_error", None)


def _handle_login() -> None:
    email = st.session_state.get("login_email", "").strip()
    password = st.session_state.get("login_password", "")

    if not email or not password:
        st.session_state["login_error"] = "Enter your email and password."
        return

    user = authenticate(email, password, email_only=True)
    if user is None:
        st.session_state["login_error"] = "Invalid email or password, or account disabled."
        return

    token = create_session(user.username)
    if not token:
        st.session_state["login_error"] = "Failed to create a session. Please try again."
        return

    st.session_state.authenticated = True
    st.session_state.user = user
    st.session_state.session_token = token
    st.session_state.login_time = datetime.now(timezone.utc).isoformat()
    st.session_state.pop("login_password", None)
    st.session_state.pop("login_error", None)
    _log.info("User logged in: %s", user.username)


def show_login_page():
    """Display login page (or secure initial admin setup if no admin exists yet)."""
    inject_css()

    col1, col2, col3 = st.columns([1, 2, 1])

    with col2:
        st.markdown("""
        <div class="sv-editorial-ribbon" style="margin-top:18px;">
            SOVEREIGN Enterprise &nbsp;·&nbsp; Air-Gapped On-Premise AI Infrastructure
        </div>
        <div class="sv-editorial-hero" style="text-align: center; padding: 28px 24px 24px 24px; margin-top: 10px; margin-bottom: 18px;">
            <div style="font-size:28px;font-weight:900;color:#1F1A14;letter-spacing:1.2px;margin-bottom:6px;">
                SV &nbsp;<span class="sv-brand-gold">SOVEREIGN</span>
            </div>
            <div class="sv-brand-sub" style="font-size: 0.82em; color:#7D705C;">
                ON-PREMISE MULTIMODAL AGENTIC AI WORKBENCH
            </div>
            <div style="margin-top: 14px; display:flex; justify-content:center; gap:8px; flex-wrap:wrap;">
                <span class="sv-badge sv-badge-green">AIR-GAPPED</span>
                <span class="sv-badge sv-badge-gold">LOCAL OLLAMA</span>
                <span class="sv-badge sv-badge-dark">0 EXTERNAL CALLS</span>
            </div>
        </div>
        """, unsafe_allow_html=True)

        has_admin = ensure_admin_exists()

        if not has_admin:
            st.warning(
                "No administrator account exists yet. The first registered account will be the administrator."
            )
            with st.form("initial_admin_setup_form"):
                st.markdown("#### Create Account")
                admin_user = st.text_input("Username")
                admin_email = st.text_input("Email")
                admin_password = st.text_input("Password", type="password")
                submitted = st.form_submit_button(
                    "Register",
                    use_container_width=True,
                    type="primary",
                )
                if submitted:
                    if not admin_user or len(admin_user.strip()) < 3 or not admin_user.strip().replace("_", "").isalnum():
                        st.error("Username must be 3-50 alphanumeric/underscore characters.")
                    else:
                        ok = create_user(
                            admin_user.strip(),
                            admin_password,
                            Role.ADMINISTRATOR,
                            email=admin_email,
                            minimum_password_length=1,
                        )
                        if ok:
                            st.success("Registration successful. Sign in with your email.")
                            st.rerun()
                        else:
                            st.error("Could not create account. Check the email and try again.")
        else:
            if st.session_state.get("auth_view") not in {"login", "register"}:
                st.session_state["auth_view"] = "login"

            if st.session_state["auth_view"] == "register":
                st.markdown("#### Create Your Account")
                with st.form("register_form", clear_on_submit=True):
                    username = st.text_input(
                        "Username",
                        help="3-50 characters; letters, numbers, and underscores.",
                    )
                    email = st.text_input("Email")
                    password = st.text_input("Password", type="password")
                    submitted = st.form_submit_button(
                        "Register",
                        use_container_width=True,
                        type="primary",
                    )

                if submitted:
                    ok, message = register_user(username, email, password)
                    if ok:
                        st.session_state["auth_view"] = "login"
                        st.session_state["auth_success"] = (
                            "Registration successful. Sign in with your email."
                        )
                        st.rerun()
                    else:
                        st.error(message)

                st.button(
                    "Back to Sign In",
                    on_click=_switch_auth_view,
                    args=("login",),
                )
            else:
                success_message = st.session_state.pop("auth_success", None)
                if success_message:
                    st.success(success_message)

                st.markdown("#### Sign In")
                st.text_input(
                    "Email",
                    placeholder="Enter your email",
                    key="login_email",
                    on_change=_clear_login_error,
                )
                st.text_input(
                    "Password",
                    type="password",
                    placeholder="Enter your password",
                    key="login_password",
                    on_change=_clear_login_error,
                )
                st.button(
                    "Login",
                    use_container_width=True,
                    type="primary",
                    on_click=_handle_login,
                )

                login_error = st.session_state.get("login_error")
                if login_error:
                    st.error(login_error)

                st.button(
                    "Register",
                    on_click=_switch_auth_view,
                    args=("register",),
                )

        st.markdown("""
        <div style="margin-top: 24px; text-align: center; color: #7D705C; font-size: 0.85em; border-top: 1px solid #E9DEC7; padding-top: 16px;">
            <p style="margin:0; font-weight:700; color:#1F1A14;">SOVEREIGN AI v1.0 · On-Premise Enterprise Edition</p>
            <p style="margin:4px 0 0 0;">Offline-first · SQLCipher 4 Encrypted · Zero Cloud Leakage</p>
        </div>
        """, unsafe_allow_html=True)


if __name__ == "__main__":
    st.set_page_config(
        page_title="SOVEREIGN | Login",
        page_icon="⚙",
        layout="centered",
        initial_sidebar_state="collapsed",
    )
    show_login_page()
