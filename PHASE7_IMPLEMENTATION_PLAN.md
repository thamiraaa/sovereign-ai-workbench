# Phase 7: Production Hardening & Deployment — Implementation Plan

**Status**: IN PROGRESS
**Date**: 2026-12-07
**Baseline**: 637 tests passing, Phases 1-6 complete

---

## PHASE 7 OBJECTIVES

Transform SOVEREIGN AI into a secure, maintainable, enterprise-grade on-premise application.

### Success Criteria
- ✅ Secure authentication and RBAC implemented
- ✅ All sensitive operations protected
- ✅ Database hardened with backup capability
- ✅ Deployment-ready with startup scripts
- ✅ All existing tests passing (backward compatible)
- ✅ Comprehensive new tests for security features
- ✅ Production deployment documentation
- ✅ Zero new security vulnerabilities

---

## CURRENT BASELINE (from Security Audit)

### What Works ✅
- Local-only operation (no external APIs)
- Parameterized SQL (SQL injection prevented)
- Path traversal protection
- Report approval gate
- Audit logging
- Offline capability

### Critical Gaps ✗
1. **NO AUTHENTICATION** - Anyone can access all features
2. **NO AUTHORIZATION** - No user roles or permissions
3. **NO SESSION MANAGEMENT** - No concept of "logged in user"
4. **NO DATABASE ENCRYPTION** - SQLite unencrypted
5. **NO BACKUP/RECOVERY** - Data loss risk
6. **NO STARTUP HARDENING** - No security checks on startup

---

## IMPLEMENTATION PLAN

### STEP 1: Authentication & RBAC (STARTED ✅)

**Files Created**:
- ✅ backend/auth.py (650 lines) - Complete auth system
- ✅ setup_admin.py - Initial admin setup
- ✅ frontend/login.py - Streamlit login page

**Features Implemented**:
- ✅ PBKDF2-SHA256 password hashing (100k iterations)
- ✅ Session management with token-based auth
- ✅ Role-based access control (Admin, Analyst, Reviewer)
- ✅ Permission system tied to roles
- ✅ SQLite auth database with audit logging
- ✅ User account management
- ✅ Session expiration

**Remaining**:
- [ ] Integrate auth into frontend/app.py
- [ ] Add permission checks to all sensitive operations
- [ ] Create admin user management UI
- [ ] Add role-based UI filtering
- [ ] Test complete auth flow

### STEP 2: Authorization Checks (PENDING)

**Locations that need checks**:
- [ ] Document upload (analysts only)
- [ ] Tool execution (analysts only)
- [ ] Report generation (analysts only)
- [ ] Report approval (reviewers only)
- [ ] Admin functions (admins only)
- [ ] Audit log access (admins only)

**Implementation**:
- [ ] Decorator for permission checking
- [ ] Redirect to login for missing auth
- [ ] Deny page for insufficient permissions

### STEP 3: Database Hardening (PENDING)

**Tasks**:
- [ ] Add database encryption option (SQLCipher)
- [ ] Implement backup mechanism
- [ ] Implement recovery procedures
- [ ] Add data integrity checks
- [ ] Database migration script for existing data

### STEP 4: Configuration Hardening (PENDING)

**Tasks**:
- [ ] Validate sovereign.toml on startup
- [ ] Check Ollama availability
- [ ] Verify model presence
- [ ] Health check system
- [ ] Startup verification script

### STEP 5: Deployment Scripts (PENDING)

**Tasks**:
- [ ] Enhanced start.bat with security checks
- [ ] startup.py for pre-flight verification
- [ ] Model availability check
- [ ] Database initialization check
- [ ] Admin setup verification

### STEP 6: Testing (PENDING)

**Tests Needed**:
- [ ] Authentication tests (25+ tests)
- [ ] Authorization tests (30+ tests)
- [ ] Session management tests (15+ tests)
- [ ] Database security tests (10+ tests)
- [ ] Integration tests (20+ tests)
- [ ] Regression tests (all 637 existing tests)

### STEP 7: UI/UX (PENDING)

**Tasks**:
- [ ] Login page (started ✅)
- [ ] User management page (admin only)
- [ ] Role display in UI
- [ ] Permission denial messages
- [ ] Session status display
- [ ] Logout button
- [ ] Account settings page

### STEP 8: Documentation (PENDING)

**Documents**:
- [ ] PHASE7_ARCHITECTURE.md
- [ ] PHASE7_SECURITY.md
- [ ] PHASE7_DEPLOYMENT.md
- [ ] PHASE7_USER_GUIDE.md
- [ ] PHASE7_TEST_REPORT.md
- [ ] PHASE7_COMPLETION.md

### STEP 9: Security Verification (PENDING)

**Verification**:
- [ ] No hardcoded secrets
- [ ] No credentials in logs
- [ ] Session tokens are random and long
- [ ] Password hashing is secure
- [ ] Permissions enforced everywhere
- [ ] No privilege escalation possible
- [ ] Audit trail complete

---

## AUTHENTICATION SYSTEM DESIGN

### Password Hashing
- **Algorithm**: PBKDF2-SHA256
- **Iterations**: 100,000 (OWASP 2021 recommendation)
- **Salt**: 32-byte random salt per password
- **Comparison**: Constant-time comparison (prevents timing attacks)

### Session Management
- **Token**: 32-byte random URL-safe token
- **Timeout**: 8 hours default (configurable)
- **Storage**: SQLite sessions table
- **Cleanup**: Expired sessions removed automatically

### Role Hierarchy
1. **Administrator** - Full access to all features
   - User management
   - System configuration
   - Audit log access
   - All analyst and reviewer permissions

2. **Analyst** - Document analysis and workflow execution
   - Upload documents
   - Execute AI workflows
   - Run tools
   - Generate reports

3. **Reviewer** - Report review and approval
   - Review reports
   - Approve/reject reports
   - View execution timeline

### Permission Model
- Permissions assigned to roles, not users
- Permissions checked before sensitive operations
- Audit log captures all permission denials
- Two-tier: role and specific permission

---

## DATABASE SCHEMA ADDITIONS

### Users Table
```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    password_salt TEXT NOT NULL,
    role TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_login TEXT,
    enabled INTEGER DEFAULT 1
);
```

### Sessions Table
```sql
CREATE TABLE sessions (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL,
    token TEXT UNIQUE NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
```

### Auth Audit Table
```sql
CREATE TABLE auth_audit (
    id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL,
    username TEXT,
    event TEXT NOT NULL,
    details TEXT
);
```

---

## SECURITY REQUIREMENTS

### Authentication
- ✅ Passwords hashed with PBKDF2-SHA256 (100k iterations)
- ✅ Session tokens 32-byte random
- ✅ Session timeout after inactivity
- ✅ Audit log for all auth events
- [ ] Implement in frontend

### Authorization
- ✅ Role-based access control defined
- [ ] Permissions checked on all sensitive operations
- [ ] Redirect to login for unauthenticated access
- [ ] Permission denied pages
- [ ] Audit log for permission denials

### Data Protection
- [ ] Consider SQLite encryption (SQLCipher)
- [ ] Backup mechanism
- [ ] Recovery procedure
- [ ] No hardcoded secrets

### Operational
- [ ] Startup verification
- [ ] Health checks
- [ ] Model availability check
- [ ] Configuration validation

---

## INTEGRATION POINTS

### Frontend (frontend/app.py)
- Check session token on every page load
- Redirect to login if not authenticated
- Filter UI based on user role
- Show user info and logout button

### Document Processing
- Check UPLOAD_DOCUMENTS permission before accepting files
- Audit document uploads
- Associate documents with uploader

### Tool Execution
- Check EXECUTE_TOOLS permission
- Audit all tool executions
- Associate execution with user

### Report Generation
- Check GENERATE_REPORTS permission
- Associate reports with generator
- Track report history

### Report Approval
- Check APPROVE_REPORTS permission for approvers
- Audit all approvals/rejections
- Track approval by user

### Admin Functions
- Check MANAGE_USERS permission
- Audit all user/role changes
- Audit system configuration changes

---

## FILE STRUCTURE

```
backend/
  auth.py                           # Auth system (NEW)
  
frontend/
  login.py                          # Login page (NEW)
  
setup_admin.py                      # Admin setup (NEW)

start_secure.bat                    # Enhanced startup (TODO)

PHASE7_*.md                         # Documentation (TODO)
```

---

## TESTING STRATEGY

### Unit Tests
- Password hashing/verification
- Session token generation
- Permission checking
- User creation/retrieval
- Authentication flow

### Integration Tests
- Full login flow
- Session lifecycle
- Permission enforcement on operations
- Role-based UI filtering
- Audit logging

### Security Tests
- Timing attack resistance (password comparison)
- Session token randomness
- Password strength enforcement
- Unauthorized access attempts
- Privilege escalation attempts

### Regression Tests
- All 637 existing tests continue to pass
- No breaking changes to existing APIs
- Backward compatibility maintained

---

## DEPLOYMENT CHECKLIST

Before going to production:

- [ ] All tests passing (new + existing)
- [ ] Security audit passed
- [ ] No hardcoded secrets
- [ ] No credentials in logs
- [ ] Authentication working
- [ ] Authorization enforced
- [ ] Audit logging complete
- [ ] Backup/recovery tested
- [ ] Startup scripts validated
- [ ] Documentation complete
- [ ] User guide available
- [ ] Admin setup instructions clear

---

## NEXT PHASE

After Phase 7 Step 1 (Auth & RBAC) is complete:

1. Integrate auth into frontend
2. Add authorization checks everywhere
3. Database hardening
4. Deployment scripts
5. Comprehensive testing
6. Final security verification
7. Documentation
8. Production deployment

---

## NOTES

### Security Philosophy
- Offline-first (no cloud dependencies)
- Local authentication (no external auth)
- Strong password hashing (PBKDF2-SHA256)
- Session-based access control
- Complete audit trail
- No hardcoded secrets
- Fail-secure (deny by default)

### Enterprise Requirements
- Support for multiple users (analyst teams)
- Clear role separation (analyst vs reviewer)
- Admin controls for security
- Audit trail for compliance
- Secure password management
- Session security
- Data protection options

### Implementation Principles
- Preserve all existing functionality
- No breaking API changes
- Backward compatible
- Fail gracefully
- Log comprehensively
- Test thoroughly
- Document clearly

---

**Status**: Implementation started
**Next**: Complete auth integration into frontend
**Target Completion**: Phase 7 Step 1-9 sequential completion
