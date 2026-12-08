"""
Phase 7: Authorization & Permission Tests

Tests for role-based access control (RBAC) enforcement.
Verifies that permission checks prevent unauthorized access to sensitive operations.
"""

import pytest
from pathlib import Path
import sys

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.auth import (
    Role, Permission, ROLE_PERMISSIONS,
    check_frontend_permission, 
    User, create_user, get_user
)
from backend.utils import get_logger

_log = get_logger(__name__)


class TestRoleBasedPermissions:
    """Test permission assignment to roles."""
    
    def test_admin_has_all_permissions(self):
        """Admin should have all permissions."""
        admin_perms = ROLE_PERMISSIONS[Role.ADMINISTRATOR]
        all_perms = list(Permission)
        
        # Admin should have all permissions
        for perm in all_perms:
            assert perm in admin_perms, f"Admin missing permission: {perm.value}"
    
    def test_analyst_has_analyst_permissions(self):
        """Analyst should have only analyst-level permissions."""
        analyst_perms = ROLE_PERMISSIONS[Role.ANALYST]
        
        # Analyst should have document/workflow permissions
        required_perms = [
            Permission.UPLOAD_DOCUMENTS,
            Permission.RUN_WORKFLOWS,
            Permission.EXECUTE_TOOLS,
            Permission.GENERATE_REPORTS,
        ]
        
        for perm in required_perms:
            assert perm in analyst_perms
        
        # Analyst should NOT have admin/reviewer permissions
        forbidden_perms = [
            Permission.MANAGE_USERS,
            Permission.CONFIGURE_SYSTEM,
            Permission.APPROVE_REPORTS,
        ]
        
        for perm in forbidden_perms:
            assert perm not in analyst_perms
    
    def test_reviewer_has_review_permissions(self):
        """Reviewer should have only review-level permissions."""
        reviewer_perms = ROLE_PERMISSIONS[Role.REVIEWER]
        
        # Reviewer should have approval permissions
        required_perms = [
            Permission.REVIEW_REPORTS,
            Permission.APPROVE_REPORTS,
        ]
        
        for perm in required_perms:
            assert perm in reviewer_perms


class TestFrontendPermissionChecks:
    """Test permission checking in Streamlit frontend context."""
    
    def test_check_frontend_permission_admin(self, tmp_path, monkeypatch):
        """Admin should have permission for sensitive operations."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("admin", "AdminPass123!", Role.ADMINISTRATOR)
        user = get_user("admin")
        
        # Admin should have all permissions
        assert check_frontend_permission(user, Permission.MANAGE_USERS) is True
        assert check_frontend_permission(user, Permission.UPLOAD_DOCUMENTS) is True
        assert check_frontend_permission(user, Permission.APPROVE_REPORTS) is True
        assert check_frontend_permission(user, Permission.CONFIGURE_SYSTEM) is True
    
    def test_check_frontend_permission_analyst(self, tmp_path, monkeypatch):
        """Analyst should have only analyst permissions."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("analyst", "AnalystPass123!", Role.ANALYST)
        user = get_user("analyst")
        
        # Analyst should have upload/execution permissions
        assert check_frontend_permission(user, Permission.UPLOAD_DOCUMENTS) is True
        assert check_frontend_permission(user, Permission.RUN_WORKFLOWS) is True
        assert check_frontend_permission(user, Permission.EXECUTE_TOOLS) is True
        assert check_frontend_permission(user, Permission.GENERATE_REPORTS) is True
        
        # Analyst should NOT have approval/admin permissions
        assert check_frontend_permission(user, Permission.APPROVE_REPORTS) is False
        assert check_frontend_permission(user, Permission.MANAGE_USERS) is False
        assert check_frontend_permission(user, Permission.CONFIGURE_SYSTEM) is False
    
    def test_check_frontend_permission_reviewer(self, tmp_path, monkeypatch):
        """Reviewer should have only review permissions."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("reviewer", "ReviewerPass123!", Role.REVIEWER)
        user = get_user("reviewer")
        
        # Reviewer should have approval permissions
        assert check_frontend_permission(user, Permission.REVIEW_REPORTS) is True
        assert check_frontend_permission(user, Permission.APPROVE_REPORTS) is True
        
        # Reviewer should NOT have upload/admin permissions
        assert check_frontend_permission(user, Permission.UPLOAD_DOCUMENTS) is False
        assert check_frontend_permission(user, Permission.EXECUTE_TOOLS) is False
        assert check_frontend_permission(user, Permission.MANAGE_USERS) is False
    
    def test_check_frontend_permission_none_user(self):
        """Should deny permission if no user is logged in."""
        result = check_frontend_permission(None, Permission.UPLOAD_DOCUMENTS)
        assert result is False


class TestAuthorizationScenarios:
    """Integration tests for authorization in real scenarios."""
    
    def test_document_upload_requires_permission(self, tmp_path, monkeypatch):
        """Document upload should require UPLOAD_DOCUMENTS permission."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("analyst", "AnalystPass123!", Role.ANALYST)
        create_user("reviewer", "ReviewerPass123!", Role.REVIEWER)
        analyst = get_user("analyst")
        reviewer = get_user("reviewer")
        
        # Analyst can upload
        assert check_frontend_permission(analyst, Permission.UPLOAD_DOCUMENTS) is True
        
        # Reviewer cannot upload
        assert check_frontend_permission(reviewer, Permission.UPLOAD_DOCUMENTS) is False
    
    def test_report_approval_requires_permission(self, tmp_path, monkeypatch):
        """Report approval should require APPROVE_REPORTS permission."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("analyst", "AnalystPass123!", Role.ANALYST)
        create_user("reviewer", "ReviewerPass123!", Role.REVIEWER)
        analyst = get_user("analyst")
        reviewer = get_user("reviewer")
        
        # Reviewer can approve
        assert check_frontend_permission(reviewer, Permission.APPROVE_REPORTS) is True
        
        # Analyst cannot approve
        assert check_frontend_permission(analyst, Permission.APPROVE_REPORTS) is False
    
    def test_audit_log_access_requires_admin(self, tmp_path, monkeypatch):
        """Audit log access should require admin permissions."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("analyst", "AnalystPass123!", Role.ANALYST)
        create_user("reviewer", "ReviewerPass123!", Role.REVIEWER)
        create_user("admin", "AdminPass123!", Role.ADMINISTRATOR)
        analyst = get_user("analyst")
        reviewer = get_user("reviewer")
        admin = get_user("admin")
        
        # Only admin
        assert check_frontend_permission(analyst, Permission.VIEW_AUDIT_LOG) is False
        assert check_frontend_permission(reviewer, Permission.VIEW_AUDIT_LOG) is False
        assert check_frontend_permission(admin, Permission.VIEW_AUDIT_LOG) is True
    
    def test_system_config_requires_admin(self, tmp_path, monkeypatch):
        """System configuration should require admin permissions."""
        from backend import auth
        monkeypatch.setattr(auth, "_AUTH_DB", tmp_path / "auth.db")
        
        create_user("analyst", "AnalystPass123!", Role.ANALYST)
        create_user("admin", "AdminPass123!", Role.ADMINISTRATOR)
        analyst = get_user("analyst")
        admin = get_user("admin")
        
        # Only admin
        assert check_frontend_permission(analyst, Permission.CONFIGURE_SYSTEM) is False
        assert check_frontend_permission(admin, Permission.CONFIGURE_SYSTEM) is True


class TestRoleHierarchy:
    """Test that role hierarchy is enforced correctly."""
    
    def test_admin_superset_principle(self):
        """Admin role should include all other role permissions."""
        admin_perms = set(ROLE_PERMISSIONS[Role.ADMINISTRATOR])
        analyst_perms = set(ROLE_PERMISSIONS[Role.ANALYST])
        reviewer_perms = set(ROLE_PERMISSIONS[Role.REVIEWER])
        
        # All analyst permissions should be in admin
        assert analyst_perms.issubset(admin_perms)
        
        # All reviewer permissions should be in admin
        assert reviewer_perms.issubset(admin_perms)
    
    def test_analyst_and_reviewer_disjoint(self):
        """Analyst and Reviewer permissions should be distinct."""
        analyst_perms = set(ROLE_PERMISSIONS[Role.ANALYST])
        reviewer_perms = set(ROLE_PERMISSIONS[Role.REVIEWER])
        
        # Analyst has UPLOAD but not APPROVE
        assert Permission.UPLOAD_DOCUMENTS in analyst_perms
        assert Permission.APPROVE_REPORTS not in analyst_perms
        
        # Reviewer has APPROVE but not UPLOAD
        assert Permission.APPROVE_REPORTS in reviewer_perms
        assert Permission.UPLOAD_DOCUMENTS not in reviewer_perms
