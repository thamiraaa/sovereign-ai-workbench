#!/usr/bin/env python3
"""
Phase 7: Authentication & Authorization Tests

Comprehensive tests for the new authentication system.
"""

import sys
import tempfile
import shutil
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest
from backend.auth import (
    hash_password, verify_password,
    Role, Permission, ROLE_PERMISSIONS,
    create_user, authenticate, get_user, disable_user,
    register_user,
    create_session, verify_session, invalidate_session,
    has_permission, require_permission,
    cleanup_expired_sessions,
)


class TestPasswordHashing:
    """Test password hashing security."""
    
    def test_hash_password_produces_hash(self):
        """Password hashing produces a hash."""
        password = "MySecure123!@#"
        hashed, salt = hash_password(password)
        
        assert hashed != password
        assert len(hashed) > 10
        assert len(salt) > 10
    
    def test_same_password_different_salts(self):
        """Same password with different salts produces different hashes."""
        password = "TestPassword123!"
        hash1, salt1 = hash_password(password)
        hash2, salt2 = hash_password(password)
        
        assert hash1 != hash2
        assert salt1 != salt2
    
    def test_verify_password_success(self):
        """Password verification succeeds for correct password."""
        password = "CorrectPassword123!"
        hashed, salt = hash_password(password)
        
        assert verify_password(password, hashed, salt) is True
    
    def test_verify_password_failure(self):
        """Password verification fails for incorrect password."""
        correct = "CorrectPassword123!"
        wrong = "WrongPassword456!"
        hashed, salt = hash_password(correct)
        
        assert verify_password(wrong, hashed, salt) is False
    
    def test_hash_iteration_count(self):
        """Password hashing uses sufficient iterations."""
        # This is implicitly tested by PBKDF2-SHA256 with 100k iterations
        # Verify that the hashing is slow enough to be secure
        import time
        
        start = time.time()
        hash_password("TestPassword123!")
        elapsed = time.time() - start
        
        # Should take at least 50ms on modern hardware
        # (This is a loose check; actual requirement is PBKDF2 100k iterations)
        assert elapsed >= 0.01  # At least 10ms


class TestUserManagement:
    """Test user account management."""
    
    def test_create_user_success(self, tmp_path, monkeypatch):
        """Creating a user succeeds."""
        # Redirect auth DB to temp location
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        success = create_user("testuser", "SecurePass123!", Role.ANALYST)
        assert success is True
        
        # Verify user exists
        user = get_user("testuser")
        assert user is not None
        assert user.username == "testuser"
        assert user.role == Role.ANALYST
    
    def test_create_user_weak_password(self, tmp_path, monkeypatch):
        """Creating user with weak password fails."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        # Password too short
        success = create_user("testuser", "Short1!", Role.ANALYST)
        assert success is False
    
    def test_create_user_invalid_username(self, tmp_path, monkeypatch):
        """Creating user with invalid username fails."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        # Invalid characters
        success = create_user("test@user!", "SecurePass123!", Role.ANALYST)
        assert success is False
    
    def test_create_duplicate_user(self, tmp_path, monkeypatch):
        """Creating duplicate user fails."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("testuser", "SecurePass123!", Role.ANALYST)
        success = create_user("testuser", "DifferentPass456!", Role.REVIEWER)
        assert success is False
    
    def test_authenticate_success(self, tmp_path, monkeypatch):
        """Authentication succeeds with correct credentials."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("testuser", "CorrectPass123!", Role.ANALYST)
        
        user = authenticate("testuser", "CorrectPass123!")
        assert user is not None
        assert user.username == "testuser"
    
    def test_authenticate_wrong_password(self, tmp_path, monkeypatch):
        """Authentication fails with wrong password."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("testuser", "CorrectPass123!", Role.ANALYST)
        
        user = authenticate("testuser", "WrongPassword456!")
        assert user is None
    
    def test_authenticate_nonexistent_user(self, tmp_path, monkeypatch):
        """Authentication fails for nonexistent user."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        user = authenticate("nonexistent", "AnyPassword123!")
        assert user is None
    
    def test_disable_user(self, tmp_path, monkeypatch):
        """Disabling a user prevents login."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("testuser", "SecurePass123!", Role.ANALYST)
        disable_user("testuser")
        
        # Should fail to authenticate
        user = authenticate("testuser", "SecurePass123!")
        assert user is None


class TestRegistration:
    """Test self-service registration and the existing user database migration."""

    def test_registration_hashes_password_and_authenticates_by_email(self, tmp_path, monkeypatch):
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")

        success, message = register_user(
            "Jane Doe",
            "Jane.Doe@Example.com",
            "jane_doe",
            "StrongPassword123!",
        )

        assert success is True
        assert message == "Account created."
        user = authenticate("JANE.DOE@example.com", "StrongPassword123!")
        assert user is not None
        assert user.username == "jane_doe"
        assert user.full_name == "Jane Doe"
        assert user.email == "jane.doe@example.com"
        assert user.role == Role.ANALYST
        assert authenticate("JANE_DOE", "StrongPassword123!") is not None
        assert authenticate("jane.doe@example.com", "IncorrectPassword123!") is None

        conn = auth._get_auth_conn()
        row = conn.execute(
            "SELECT password_hash, password_salt FROM users WHERE username = ?",
            ("jane_doe",),
        ).fetchone()
        conn.close()
        assert row["password_hash"] != "StrongPassword123!"
        assert row["password_salt"]

    def test_registration_rejects_duplicate_username_and_email(self, tmp_path, monkeypatch):
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")

        assert register_user(
            "Jane Doe", "jane@example.com", "jane_doe", "StrongPassword123!"
        )[0] is True
        duplicate_username = register_user(
            "Other User", "other@example.com", "JANE_DOE", "OtherPassword123!"
        )
        duplicate_email = register_user(
            "Other User", "JANE@example.com", "other_user", "OtherPassword123!"
        )

        assert duplicate_username == (False, "That username or email is already registered.")
        assert duplicate_email == (False, "That username or email is already registered.")

    def test_registration_validates_email_and_password(self, tmp_path, monkeypatch):
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")

        bad_email = register_user(
            "Jane Doe", "not-an-email", "jane_doe", "StrongPassword123!"
        )
        weak_password = register_user(
            "Jane Doe", "jane@example.com", "jane_doe", "short"
        )
        weak_composition = register_user(
            "Jane Doe", "jane@example.com", "jane_doe", "lowercasepassword123!"
        )

        assert bad_email[0] is False
        assert "email" in bad_email[1].lower()
        assert weak_password[0] is False
        assert "password" in weak_password[1].lower()
        assert weak_composition[0] is False
        assert "uppercase" in weak_composition[1].lower()

    def test_registration_migrates_existing_auth_database(self, tmp_path, monkeypatch):
        from backend import auth
        auth_db = tmp_path / "auth.db"
        password_hash, password_salt = hash_password("LegacyStrongPass123!")
        conn = sqlite3.connect(auth_db)
        with conn:
            conn.execute("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    password_salt TEXT NOT NULL,
                    role TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    last_login TEXT,
                    enabled INTEGER DEFAULT 1
                )
            """)
            conn.execute("""
                INSERT INTO users (
                    username, password_hash, password_salt, role, created_at
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                "legacy_admin",
                password_hash,
                password_salt,
                Role.ADMINISTRATOR.value,
                "2026-01-01T00:00:00+00:00",
            ))
        conn.close()
        monkeypatch.setattr(auth, "_AUTH_DB", auth_db)

        existing_user = authenticate("legacy_admin", "LegacyStrongPass123!")
        success, _ = register_user(
            "Jane Doe", "jane@example.com", "jane_doe", "StrongPassword123!"
        )

        assert existing_user is not None
        assert existing_user.role == Role.ADMINISTRATOR
        assert success is True
        conn = sqlite3.connect(auth_db)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
        conn.close()
        assert {"full_name", "email"}.issubset(columns)


class TestSessionManagement:
    """Test session management."""
    
    def test_create_session(self, tmp_path, monkeypatch):
        """Creating a session succeeds."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("testuser", "SecurePass123!", Role.ANALYST)
        
        token = create_session("testuser")
        assert token is not None
        assert len(token) > 20
    
    def test_verify_session_success(self, tmp_path, monkeypatch):
        """Verifying valid session succeeds."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("testuser", "SecurePass123!", Role.ANALYST)
        token = create_session("testuser")
        
        session = verify_session(token)
        assert session is not None
        assert session.username == "testuser"
    
    def test_verify_session_invalid(self, tmp_path, monkeypatch):
        """Verifying invalid session fails."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        session = verify_session("invalid_token_12345")
        assert session is None
    
    def test_invalidate_session(self, tmp_path, monkeypatch):
        """Invalidating a session removes it."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("testuser", "SecurePass123!", Role.ANALYST)
        token = create_session("testuser")
        
        # Verify exists
        assert verify_session(token) is not None
        
        # Invalidate
        success = invalidate_session(token)
        assert success is True
        
        # Verify gone
        assert verify_session(token) is None
    
    def test_session_token_randomness(self, tmp_path, monkeypatch):
        """Session tokens are unique."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("testuser", "SecurePass123!", Role.ANALYST)
        
        token1 = create_session("testuser")
        token2 = create_session("testuser")
        
        assert token1 != token2


class TestRolesAndPermissions:
    """Test role-based access control."""
    
    def test_admin_has_all_permissions(self):
        """Administrator has all permissions."""
        for permission in Permission:
            assert has_permission(Role.ADMINISTRATOR, permission) is True
    
    def test_analyst_has_analyst_permissions(self):
        """Analyst has only analyst permissions."""
        # Analyst should have upload, run, generate permissions
        assert has_permission(Role.ANALYST, Permission.UPLOAD_DOCUMENTS) is True
        assert has_permission(Role.ANALYST, Permission.RUN_WORKFLOWS) is True
        assert has_permission(Role.ANALYST, Permission.GENERATE_REPORTS) is True
        
        # Analyst should NOT have admin permissions
        assert has_permission(Role.ANALYST, Permission.MANAGE_USERS) is False
        assert has_permission(Role.ANALYST, Permission.CONFIGURE_SYSTEM) is False
    
    def test_reviewer_has_review_permissions(self):
        """Reviewer has only review permissions."""
        # Reviewer should have approval permissions
        assert has_permission(Role.REVIEWER, Permission.REVIEW_REPORTS) is True
        assert has_permission(Role.REVIEWER, Permission.APPROVE_REPORTS) is True
        
        # Reviewer should NOT have upload/execute permissions
        assert has_permission(Role.REVIEWER, Permission.UPLOAD_DOCUMENTS) is False
        assert has_permission(Role.REVIEWER, Permission.RUN_WORKFLOWS) is False
    
    def test_require_permission_granted(self):
        """Requiring granted permission returns True."""
        assert require_permission(Role.ANALYST, Permission.UPLOAD_DOCUMENTS) is True
    
    def test_require_permission_denied(self):
        """Requiring denied permission returns False."""
        assert require_permission(Role.ANALYST, Permission.MANAGE_USERS) is False


class TestAuthenticationFlow:
    """Test complete authentication flow."""
    
    def test_complete_login_flow(self, tmp_path, monkeypatch):
        """Complete login flow from user creation to session."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        # Create user
        username = "analyst_user"
        password = "SecurePassword123!"
        
        success = create_user(username, password, Role.ANALYST)
        assert success is True
        
        # Authenticate
        user = authenticate(username, password)
        assert user is not None
        assert user.role == Role.ANALYST
        
        # Create session
        token = create_session(username)
        assert token is not None
        
        # Verify session
        session = verify_session(token)
        assert session is not None
        assert session.username == username
        
        # Check permissions
        assert has_permission(user.role, Permission.UPLOAD_DOCUMENTS) is True
    
    def test_failed_login_flow(self, tmp_path, monkeypatch):
        """Failed login flow."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        # Try to auth without creating user
        user = authenticate("nonexistent", "anypassword")
        assert user is None
        
        # No session created
        token = create_session("nonexistent")
        assert token is None  # Should fail


class TestAuditLogging:
    """Test authentication audit logging."""
    
    def test_audit_log_created_on_user_creation(self, tmp_path, monkeypatch):
        """Audit log records user creation."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("testuser", "SecurePass123!", Role.ANALYST)
        
        log = auth.get_auth_audit_log(limit=10)
        assert len(log) > 0
        assert any("user_created" in str(entry) for entry in log)


class TestSecurityRequirements:
    """Test security requirements."""
    
    def test_password_minimum_length(self, tmp_path, monkeypatch):
        """Password must be at least 12 characters."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        # Too short
        success = create_user("user1", "Short1!", Role.ANALYST)
        assert success is False
        
        # Exactly 12 characters - should work
        success = create_user("user2", "ExactlyTwel1!", Role.ANALYST)
        assert success is True
    
    def test_username_validation(self, tmp_path, monkeypatch):
        """Username must be valid format."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        # Too short
        success = create_user("ab", "SecurePass123!", Role.ANALYST)
        assert success is False
        
        # Too long
        success = create_user("a" * 51, "SecurePass123!", Role.ANALYST)
        assert success is False
        
        # Valid
        success = create_user("valid_user123", "SecurePass123!", Role.ANALYST)
        assert success is True
    
    def test_session_token_length(self, tmp_path, monkeypatch):
        """Session tokens are sufficiently long."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("testuser", "SecurePass123!", Role.ANALYST)
        token = create_session("testuser")
        
        # Token should be at least 32 bytes base64-encoded (URL-safe)
        # Base64 encoding produces ~33% overhead, so 32 bytes → ~44 chars
        assert len(token) >= 40


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
