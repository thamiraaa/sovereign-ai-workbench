"""
SOVEREIGN AI - Authentication & Authorization Module

Provides:
- User authentication (password-based, locally hashed)
- Session management (Streamlit-compatible)
- Role-based access control (RBAC)
- Permission checking
- Secure password hashing (using Python standard library)

Offline-only operation. No external authentication.
Passwords hashed with PBKDF2-SHA256 (stdlib hashlib).
"""

import hashlib
import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from enum import Enum
from typing import Optional

from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)

# ── Database Path ─────────────────────────────────────────────────────────────
_AUTH_DB = config.paths.logs / "auth.db"

# ── Password Hashing Constants ────────────────────────────────────────────────
# PBKDF2 with SHA256, 100,000 iterations (OWASP recommendation as of 2021)
_HASH_ITERATIONS = 100000
_HASH_ALGORITHM = "sha256"


class Role(Enum):
    """User roles in SOVEREIGN AI."""
    ADMINISTRATOR = "administrator"
    ANALYST = "analyst"
    REVIEWER = "reviewer"


class Permission(Enum):
    """Permissions that can be assigned to roles."""
    # Admin permissions
    MANAGE_USERS = "manage_users"
    VIEW_AUDIT_LOG = "view_audit_log"
    CONFIGURE_SYSTEM = "configure_system"
    
    # Analyst permissions
    UPLOAD_DOCUMENTS = "upload_documents"
    RUN_WORKFLOWS = "run_workflows"
    EXECUTE_TOOLS = "execute_tools"
    GENERATE_REPORTS = "generate_reports"
    
    # Reviewer permissions
    REVIEW_REPORTS = "review_reports"
    APPROVE_REPORTS = "approve_reports"
    VIEW_TIMELINE = "view_timeline"
    
    # Common permissions
    VIEW_SYSTEM_HEALTH = "view_system_health"


# Role-to-Permission mapping
ROLE_PERMISSIONS = {
    Role.ADMINISTRATOR: [
        Permission.MANAGE_USERS,
        Permission.VIEW_AUDIT_LOG,
        Permission.CONFIGURE_SYSTEM,
        Permission.UPLOAD_DOCUMENTS,
        Permission.RUN_WORKFLOWS,
        Permission.EXECUTE_TOOLS,
        Permission.GENERATE_REPORTS,
        Permission.REVIEW_REPORTS,
        Permission.APPROVE_REPORTS,
        Permission.VIEW_TIMELINE,
        Permission.VIEW_SYSTEM_HEALTH,
    ],
    Role.ANALYST: [
        Permission.UPLOAD_DOCUMENTS,
        Permission.RUN_WORKFLOWS,
        Permission.EXECUTE_TOOLS,
        Permission.GENERATE_REPORTS,
        Permission.VIEW_TIMELINE,
        Permission.VIEW_SYSTEM_HEALTH,
    ],
    Role.REVIEWER: [
        Permission.REVIEW_REPORTS,
        Permission.APPROVE_REPORTS,
        Permission.VIEW_TIMELINE,
        Permission.VIEW_SYSTEM_HEALTH,
    ],
}


@dataclass
class User:
    """User account."""
    username: str
    role: Role
    created_at: str
    last_login: Optional[str] = None
    enabled: bool = True
    full_name: Optional[str] = None
    email: Optional[str] = None


@dataclass
class Session:
    """User session."""
    username: str
    token: str
    created_at: str
    expires_at: str


# ── Password Hashing ──────────────────────────────────────────────────────────

def hash_password(password: str, salt: Optional[bytes] = None) -> tuple[str, str]:
    """
    Hash a password using PBKDF2-SHA256.
    
    Args:
        password: Plain text password
        salt: Optional salt bytes (generated if not provided)
        
    Returns:
        Tuple of (hashed_password, salt) both as hex strings
    """
    if salt is None:
        salt = secrets.token_bytes(32)
    elif isinstance(salt, str):
        salt = bytes.fromhex(salt)
    
    # PBKDF2-SHA256: 100,000 iterations
    hashed = hashlib.pbkdf2_hmac(
        _HASH_ALGORITHM,
        password.encode('utf-8'),
        salt,
        _HASH_ITERATIONS
    )
    
    return hashed.hex(), salt.hex()


def verify_password(password: str, hashed: str, salt: str) -> bool:
    """
    Verify a password against a hash.
    
    Args:
        password: Plain text password to verify
        hashed: Hashed password (hex string)
        salt: Salt used for hashing (hex string)
        
    Returns:
        True if password matches, False otherwise
    """
    computed, _ = hash_password(password, salt)
    # Constant-time comparison to prevent timing attacks
    return secrets.compare_digest(computed, hashed)


# ── Database Setup ────────────────────────────────────────────────────────────

def _init_auth_db():
    """Initialize authentication database schema."""
    from backend.db_encryption import connect_db
    _AUTH_DB.parent.mkdir(parents=True, exist_ok=True)
    
    conn = connect_db(_AUTH_DB, row_factory=None)
    c = conn.cursor()
    
    # Users table
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT NOT NULL,
            last_login TEXT,
            enabled INTEGER DEFAULT 1,
            full_name TEXT,
            email TEXT
        )
    """)

    user_columns = {row[1] for row in c.execute("PRAGMA table_info(users)")}
    if "full_name" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN full_name TEXT")
    if "email" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN email TEXT")
    c.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_unique
        ON users(email COLLATE NOCASE)
        WHERE email IS NOT NULL AND email != ''
    """)
    
    # Sessions table
    c.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            token TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            FOREIGN KEY(username) REFERENCES users(username) ON DELETE CASCADE
        )
    """)
    
    # Audit log for auth events
    c.execute("""
        CREATE TABLE IF NOT EXISTS auth_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            username TEXT,
            event TEXT NOT NULL,
            details TEXT
        )
    """)
    
    conn.commit()
    conn.close()


def _get_auth_conn():
    """Get authenticated database connection."""
    from backend.db_encryption import connect_db
    _init_auth_db()
    return connect_db(_AUTH_DB)


# ── User Management ──────────────────────────────────────────────────────────

def _create_user(
    username: str,
    password: str,
    role: Role,
    full_name: Optional[str] = None,
    email: Optional[str] = None,
    minimum_password_length: int = 12,
) -> tuple[bool, str]:
    if not username or not username.replace("_", "").isalnum():
        return False, "Username must contain only letters, numbers, and underscores."
    if len(username) < 3 or len(username) > 50:
        return False, "Username must be between 3 and 50 characters."
    if len(password) < minimum_password_length:
        return False, "Password is required."
    if email is not None:
        email = email.strip().casefold()
        if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            return False, "Enter a valid email address."

    hashed, salt = hash_password(password)
    conn = None
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        c.execute("BEGIN IMMEDIATE")
        query = "SELECT 1 FROM users WHERE username = ? COLLATE NOCASE"
        params: tuple[object, ...] = (username,)
        if email:
            query += " OR email = ? COLLATE NOCASE"
            params += (email,)
        if c.execute(query, params).fetchone():
            conn.rollback()
            return False, "That username or email is already registered."

        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        c.execute("""
            INSERT INTO users (
                username, password_hash, password_salt, role, created_at, full_name, email
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (username, hashed, salt, role.value, now, full_name, email))
        conn.commit()
    except Exception as e:
        if conn is not None:
            conn.rollback()
        from backend.db_encryption import DB_INTEGRITY_ERRORS
        if isinstance(e, DB_INTEGRITY_ERRORS):
            _log.warning("Duplicate account rejected for username: %s", username)
            return False, "That username or email is already registered."
        _log.error("Failed to create user %s: %s", username, e)
        return False, "Unable to create the account. Please try again."
    finally:
        if conn is not None:
            conn.close()

    _log.info("User created: %s (%s)", username, role.value)
    _auth_audit("user_created", username, {"role": role.value})
    return True, "Account created."


def create_user(
    username: str,
    password: str,
    role: Role,
    *,
    full_name: Optional[str] = None,
    email: Optional[str] = None,
    minimum_password_length: int = 12,
) -> bool:
    """
    Create a new user account.

    Args:
        username: Unique username (alphanumeric + underscore)
        password: Plain text password (should be validated for strength)
        role: User role

    Returns:
        True if successful, False otherwise
    """
    success, _ = _create_user(
        username,
        password,
        role,
        full_name,
        email,
        minimum_password_length,
    )
    return success


def register_user(username: str, email: str, password: str) -> tuple[bool, str]:
    """Register a self-service analyst account after validating profile fields."""
    email = email.strip().casefold()
    username = username.strip()

    if not email or len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return False, "Enter a valid email address."
    if not username or not username.replace("_", "").isalnum() or not 3 <= len(username) <= 50:
        return False, "Username must be 3-50 letters, numbers, or underscores."
    if not password:
        return False, "Password is required."

    return _create_user(
        username,
        password,
        Role.ANALYST,
        email=email,
        minimum_password_length=1,
    )


def authenticate(
    username: str,
    password: str,
    *,
    email_only: bool = False,
) -> Optional[User]:
    """
    Authenticate a user with username or email and password.
    
    Args:
        username: Username or email address
        password: Plain text password
        
    Returns:
        User object if authentication succeeds, None otherwise
    """
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        
        identifier = username.strip()
        query = """
            SELECT username, password_hash, password_salt, role, created_at,
                   last_login, enabled, full_name, email
            FROM users
            WHERE email = ? COLLATE NOCASE
        """
        params = (identifier.casefold(),)
        if not email_only:
            query += " OR username = ? COLLATE NOCASE"
            params += (identifier,)
        else:
            query += " OR (username = ? COLLATE NOCASE AND (email IS NULL OR email = ''))"
            params += (identifier,)
        c.execute(query, params)

        rows = c.fetchall()
        conn.close()

        if len(rows) != 1:
            _auth_audit("login_failed", None, {"reason": "user_not_found_or_ambiguous"})
            _log.warning("Login failed: no unique account matched the submitted identifier")
            return None

        row = rows[0]
        account_username = row["username"]
        
        if not row['enabled']:
            _auth_audit("login_failed", account_username, {"reason": "user_disabled"})
            _log.warning("Login failed: user disabled (%s)", account_username)
            return None
        
        # Verify password
        if not verify_password(password, row['password_hash'], row['password_salt']):
            _auth_audit("login_failed", account_username, {"reason": "invalid_password"})
            _log.warning("Login failed: invalid password (%s)", account_username)
            return None
        
        # Update last login
        conn = _get_auth_conn()
        c = conn.cursor()
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        c.execute("UPDATE users SET last_login = ? WHERE username = ?", (now, account_username))
        conn.commit()
        conn.close()
        
        _auth_audit("login_success", account_username, {})
        _log.info("User authenticated: %s", account_username)
        
        return User(
            username=account_username,
            role=Role(row['role']),
            created_at=row['created_at'],
            last_login=now,
            enabled=bool(row['enabled']),
            full_name=row["full_name"],
            email=row["email"],
        )
        
    except Exception as e:
        _log.error(f"Authentication error: {e}")
        return None


def get_user(username: str) -> Optional[User]:
    """Get user information."""
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        
        c.execute("""
            SELECT username, role, created_at, last_login, enabled, full_name, email
            FROM users WHERE username = ?
        """, (username,))
        
        row = c.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return User(
            username=row['username'],
            role=Role(row['role']),
            created_at=row['created_at'],
            last_login=row['last_login'],
            enabled=bool(row['enabled']),
            full_name=row["full_name"],
            email=row["email"],
        )
    except Exception as e:
        _log.error(f"Failed to get user {username}: {e}")
        return None


def disable_user(username: str) -> bool:
    """Disable a user account."""
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        c.execute("UPDATE users SET enabled = 0 WHERE username = ?", (username,))
        conn.commit()
        conn.close()
        
        _auth_audit("user_disabled", username, {})
        _log.info(f"User disabled: {username}")
        return True
    except Exception as e:
        _log.error(f"Failed to disable user {username}: {e}")
        return False


def enable_user(username: str) -> bool:
    """Re-enable a disabled user account."""
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        c.execute("UPDATE users SET enabled = 1 WHERE username = ?", (username,))
        conn.commit()
        conn.close()

        _auth_audit("user_enabled", username, {})
        _log.info(f"User enabled: {username}")
        return True
    except Exception as e:
        _log.error(f"Failed to enable user {username}: {e}")
        return False


def update_user_role(username: str, new_role: Role) -> bool:
    """Change a user's role."""
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        c.execute("UPDATE users SET role = ? WHERE username = ?", (new_role.value, username))
        changed = c.rowcount > 0
        conn.commit()
        conn.close()
        if changed:
            _auth_audit("user_role_updated", username, {"new_role": new_role.value})
            _log.info(f"User role updated: {username} -> {new_role.value}")
        return changed
    except Exception as e:
        _log.error(f"Failed to update role for {username}: {e}")
        return False


def reset_user_password(username: str, new_password: str) -> bool:
    """Reset a user's password (enforces >=12 char policy)."""
    if len(new_password) < 12:
        _log.warning(f"Password reset rejected: too short for {username}")
        return False
    hashed, salt = hash_password(new_password)
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        c.execute(
            "UPDATE users SET password_hash = ?, password_salt = ? WHERE username = ?",
            (hashed, salt, username),
        )
        changed = c.rowcount > 0
        conn.commit()
        conn.close()
        if changed:
            _auth_audit("password_reset", username, {})
        return changed
    except Exception as e:
        _log.error(f"Failed to reset password for {username}: {e}")
        return False


def list_users() -> list[User]:
    """List all user accounts ordered by username."""
    try:
        conn = _get_auth_conn()
        rows = conn.execute(
            "SELECT username, role, created_at, last_login, enabled, full_name, email "
            "FROM users ORDER BY username"
        ).fetchall()
        conn.close()
        return [
            User(
                username=r["username"],
                role=Role(r["role"]),
                created_at=r["created_at"],
                last_login=r["last_login"],
                enabled=bool(r["enabled"]),
                full_name=r["full_name"],
                email=r["email"],
            )
            for r in rows
        ]
    except Exception as e:
        _log.error(f"Failed to list users: {e}")
        return []


def authorize_action(user: Optional[User], permission: Permission, action_name: str = "") -> tuple[bool, str]:
    """
    Backend authorization guard. Enforces RBAC and audit-logs denials.
    Returns (allowed, reason_message).
    """
    if user is None:
        _auth_audit("permission_denied", None, {"permission": permission.value, "action": action_name, "reason": "unauthenticated"})
        return False, "Authentication required."
    if not user.enabled:
        _auth_audit("permission_denied", user.username, {"permission": permission.value, "action": action_name, "reason": "disabled"})
        return False, "Account is disabled."
    if not has_permission(user.role, permission):
        _auth_audit("permission_denied", user.username, {"role": user.role.value, "permission": permission.value, "action": action_name})
        _log.warning(f"Backend authorization denied for {user.username} ({user.role.value}): requires {permission.value}")
        return False, f"Permission denied: role '{user.role.value}' lacks '{permission.value}'."
    return True, "Authorized"


def get_allowed_pages(role: Role) -> list[str]:
    """Return ordered list of navigation pages permitted for a user role."""
    if role == Role.ADMINISTRATOR:
        return [
            "Dashboard",
            "AI Workbench",
            "Agentic Workspace",
            "Knowledge Base",
            "Document Intelligence",
            "Image Intelligence",
            "Spreadsheet Intelligence",
            "Reports",
            "Approvals",
            "Audit Logs",
            "Model Center",
            "System Settings",
        ]
    if role == Role.ANALYST:
        return [
            "Dashboard",
            "AI Workbench",
            "Agentic Workspace",
            "Knowledge Base",
            "Document Intelligence",
            "Image Intelligence",
            "Spreadsheet Intelligence",
            "Reports",
            "Model Center",
        ]
    # Role.REVIEWER
    return [
        "Dashboard",
        "Reports",
        "Approvals",
    ]


# ── Session Management ────────────────────────────────────────────────────────

def create_session(username: str, session_timeout_minutes: int = 480) -> Optional[str]:
    """
    Create a new session for a user.
    
    Args:
        username: Username
        session_timeout_minutes: Session timeout in minutes (default 8 hours)
        
    Returns:
        Session token if successful, None otherwise
    """
    try:
        # Check if user exists and is enabled
        conn = _get_auth_conn()
        c = conn.cursor()
        c.execute("SELECT enabled FROM users WHERE username = ?", (username,))
        user = c.fetchone()
        
        if not user:
            conn.close()
            _log.warning(f"Session creation failed: user not found ({username})")
            return None
        
        if not user['enabled']:
            conn.close()
            _log.warning(f"Session creation failed: user disabled ({username})")
            return None
        
        # Create session
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(minutes=session_timeout_minutes)).isoformat(timespec="seconds")
        created_at = now.isoformat(timespec="seconds")
        
        c.execute("""
            INSERT INTO sessions (username, token, created_at, expires_at)
            VALUES (?, ?, ?, ?)
        """, (username, token, created_at, expires_at))
        conn.commit()
        conn.close()
        
        _log.info(f"Session created for user: {username}")
        return token
        
    except Exception as e:
        _log.error(f"Failed to create session: {e}")
        return None


def verify_session(token: str) -> Optional[Session]:
    """
    Verify and return session information.
    
    Args:
        token: Session token
        
    Returns:
        Session object if valid, None otherwise
    """
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        
        c.execute("""
            SELECT username, token, created_at, expires_at FROM sessions
            WHERE token = ? AND expires_at > ?
        """, (token, now))
        
        row = c.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return Session(
            username=row['username'],
            token=row['token'],
            created_at=row['created_at'],
            expires_at=row['expires_at']
        )
        
    except Exception as e:
        _log.error(f"Session verification error: {e}")
        return None


def invalidate_session(token: str) -> bool:
    """
    Invalidate (logout) a session.
    
    Args:
        token: Session token
        
    Returns:
        True if successful
    """
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        c.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        conn.close()
        
        _log.info(f"Session invalidated: {token[:8]}...")
        return True
    except Exception as e:
        _log.error(f"Failed to invalidate session: {e}")
        return False


def cleanup_expired_sessions() -> int:
    """Remove expired sessions from database."""
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        c.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        
        rows_deleted = c.rowcount
        conn.commit()
        conn.close()
        
        if rows_deleted > 0:
            _log.info(f"Cleaned up {rows_deleted} expired sessions")
        
        return rows_deleted
    except Exception as e:
        _log.error(f"Session cleanup error: {e}")
        return 0


# ── Permission Checking ───────────────────────────────────────────────────────

def has_permission(user_role: Role, permission: Permission) -> bool:
    """
    Check if a user role has a specific permission.
    
    Args:
        user_role: User's role
        permission: Permission to check
        
    Returns:
        True if role has permission, False otherwise
    """
    return permission in ROLE_PERMISSIONS.get(user_role, [])


def require_permission(user_role: Role, permission: Permission) -> bool:
    """
    Require that a user has a permission, logging if denied.
    
    Args:
        user_role: User's role
        permission: Permission to check
        
    Returns:
        True if permitted, False otherwise (logs warning)
    """
    if has_permission(user_role, permission):
        return True
    
    _log.warning(f"Permission denied: {user_role.value} requires {permission.value}")
    return False


# ── Audit Logging ─────────────────────────────────────────────────────────────

def _auth_audit(event: str, username: Optional[str] = None, details: Optional[dict] = None):
    """Log authentication event to audit table."""
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        details_str = str(details) if details else ""
        
        c.execute("""
            INSERT INTO auth_audit (timestamp, username, event, details)
            VALUES (?, ?, ?, ?)
        """, (timestamp, username, event, details_str))
        
        conn.commit()
        conn.close()
    except Exception as e:
        _log.error(f"Audit logging error: {e}")


def get_auth_audit_log(limit: int = 100) -> list[dict]:
    """Get recent authentication audit log entries."""
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        
        c.execute("""
            SELECT * FROM auth_audit ORDER BY timestamp DESC LIMIT ?
        """, (limit,))
        
        rows = c.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    except Exception as e:
        _log.error(f"Failed to retrieve auth audit log: {e}")
        return []


# ── Initialization ────────────────────────────────────────────────────────────

def ensure_admin_exists() -> bool:
    """
    Ensure at least one administrator exists.
    
    Returns:
        True if admin exists or was created, False on error
        
    If no users exist, prompts for initial admin creation.
    """
    try:
        conn = _get_auth_conn()
        c = conn.cursor()
        c.execute("SELECT COUNT(*) as count FROM users WHERE role = ?", (Role.ADMINISTRATOR.value,))
        result = c.fetchone()
        conn.close()
        
        if result['count'] > 0:
            return True
        
        _log.warning("No administrator found in system")
        return False
        
    except Exception as e:
        _log.error(f"Admin check error: {e}")
        return False


# ── Streamlit Frontend Helpers ────────────────────────────────────────────────

def check_frontend_permission(user: Optional[User], permission: Permission) -> bool:
    """
    Check if user has permission (for Streamlit frontend).
    
    Returns True if user has permission, False otherwise.
    Logs the permission check result.
    
    Args:
        user: User object (from session state)
        permission: Permission to check
        
    Returns:
        True if permitted, False otherwise
    """
    if not user:
        _log.warning("Permission check failed: no user")
        return False
    
    return has_permission(user.role, permission)


def show_permission_denied(permission_name: str):
    """Display permission denied message in Streamlit UI."""
    import streamlit as st
    st.error(
        f"❌ **Permission Denied**\n\n"
        f"You do not have permission to access this feature: `{permission_name}`.\n\n"
        f"Please contact your administrator if you believe this is an error."
    )
    _log.warning(f"Permission denied UI shown for: {permission_name}")


def require_permission_ui(user: Optional[User], permission: Permission, feature_name: str = None) -> bool:
    """
    Require permission in Streamlit UI. Show error and return False if denied.
    
    Args:
        user: User object (from session state)
        permission: Permission to check
        feature_name: Descriptive name of the feature for error message
        
    Returns:
        True if permitted, False otherwise
    """
    import streamlit as st
    
    feature_name = feature_name or permission.value
    
    if not check_frontend_permission(user, permission):
        show_permission_denied(feature_name)
        return False
    
    return True
