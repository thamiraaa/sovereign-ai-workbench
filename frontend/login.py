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
        "login_password",
        "login_show_password",
        "login_error",
        "register_full_name",
        "register_email",
        "register_username",
        "register_password",
        "register_confirm_password",
    ):
        st.session_state.pop(key, None)


def _clear_login_error() -> None:
    st.session_state.pop("login_error", None)


def _handle_login() -> None:
    identifier = st.session_state.get("login_identifier", "").strip()
    password = st.session_state.get("login_password", "")

    if not identifier or not password:
        st.session_state["login_error"] = "Enter your email or username and password."
        return

    user = authenticate(identifier, password)
    if user is None:
        st.session_state["login_error"] = "Invalid email/username or password, or account disabled."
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
                "No administrator account exists yet. Create the initial administrator "
                "account below to secure this SOVEREIGN deployment."
            )
            with st.form("initial_admin_setup_form"):
                st.markdown("#### Initial Administrator Setup")
                admin_user = st.text_input(
                    "Administrator Username",
                    placeholder="3-50 chars (alphanumeric + underscore)",
                )
                admin_pw1 = st.text_input(
                    "Password (min 12 characters)",
                    type="password",
                    placeholder="Enter a strong password",
                )
                admin_pw2 = st.text_input(
                    "Confirm Password",
                    type="password",
                    placeholder="Re-enter password",
                )
                submitted = st.form_submit_button(
                    "Create Administrator & Continue",
                    use_container_width=True,
                    type="primary",
                )
                if submitted:
                    if not admin_user or len(admin_user.strip()) < 3 or not admin_user.strip().replace("_", "").isalnum():
                        st.error("Username must be 3-50 alphanumeric/underscore characters.")
                    elif len(admin_pw1) < 12:
                        st.error("Password must be at least 12 characters.")
                    elif admin_pw1 != admin_pw2:
                        st.error("Passwords do not match.")
                    else:
                        ok = create_user(admin_user.strip(), admin_pw1, Role.ADMINISTRATOR)
                        if ok:
                            st.success(f"Administrator '{admin_user.strip()}' created. Please log in.")
                            st.rerun()
                        else:
                            st.error("Could not create administrator account. Check logs.")
        else:
            if st.session_state.get("auth_view") not in {"login", "register"}:
                st.session_state["auth_view"] = "login"

            if st.session_state["auth_view"] == "register":
                st.markdown("#### Create Your Account")
                with st.form("register_form", clear_on_submit=True):
                    full_name = st.text_input("Full Name", max_chars=120)
                    email = st.text_input("Email", max_chars=254)
                    username = st.text_input(
                        "Username",
                        help="3-50 characters; letters, numbers, and underscores.",
                    )
                    password = st.text_input(
                        "Password",
                        type="password",
                        help="At least 12 characters with uppercase, lowercase, a number, and a symbol.",
                    )
                    confirm_password = st.text_input("Confirm Password", type="password")
                    submitted = st.form_submit_button(
                        "Create Account",
                        use_container_width=True,
                        type="primary",
                    )

                if submitted:
                    if password != confirm_password:
                        st.error("Passwords do not match.")
                    else:
                        ok, message = register_user(full_name, email, username, password)
                        if ok:
                            st.session_state["auth_view"] = "login"
                            st.session_state["auth_success"] = (
                                "Registration successful. Sign in with your email or username."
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
                    "Email or Username",
                    placeholder="Enter your email or username",
                    key="login_identifier",
                    on_change=_clear_login_error,
                )
                show_password = st.checkbox("Show password", key="login_show_password")
                st.text_input(
                    "Password",
                    type="default" if show_password else "password",
                    placeholder="Enter your password",
                    key="login_password",
                    on_change=_clear_login_error,
                )
                st.button(
                    "Sign In",
                    use_container_width=True,
                    type="primary",
                    on_click=_handle_login,
                )

                login_error = st.session_state.get("login_error")
                if login_error:
                    st.error(login_error)

                st.button(
                    "Register Now",
                    on_click=_switch_auth_view,
                    args=("register",),
                )
                st.caption("Forgot your password? Contact your system administrator for a reset.")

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
