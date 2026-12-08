"""Report Approval Manager - SQLite-backed persistence for approval workflows."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple, List
from backend.configuration import config
from backend.audit_logger import log_event


class ApprovalManager:
    """Manage report approval status with SQLite persistence.
    
    LIMITATION: The reviewed_by field captures reviewer identity as free-text input
    for audit purposes only. No authentication is performed. For production systems,
    integrate external authentication to verify reviewer identity.
    
    Approval status is persisted to SQLite and survives app restarts. Only explicitly
    approved reports can be downloaded via download_report() enforcement.
    """
    
    DB_PATH = Path(config.paths.logs) / "report_approvals.db"
    
    def __init__(self):
        """Initialize approval manager and ensure database exists."""
        self.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _get_conn(self):
        """Get a database connection."""
        from backend.db_encryption import connect_db
        return connect_db(self.DB_PATH)
    
    def _init_db(self) -> None:
        """Initialize database schema."""
        try:
            with self._get_conn() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS report_approvals (
                        id                INTEGER PRIMARY KEY AUTOINCREMENT,
                        filename          TEXT UNIQUE NOT NULL,
                        status            TEXT NOT NULL DEFAULT 'pending',
                        generated_by      TEXT,
                        reviewed_by       TEXT,
                        reviewed_at       TEXT,
                        rejection_reason  TEXT,
                        created_at        TEXT NOT NULL
                    )
                """)
                conn.commit()
        except Exception as e:
            # Log but don't crash
            log_event(
                category="approval_system",
                action="db_init_failed",
                detail={"error": str(e)},
                status="error"
            )
    
    def register_report(
        self,
        filename: str,
        generated_by: str = "system"
    ) -> Tuple[bool, str]:
        """Register a newly generated report as pending approval.
        
        Args:
            filename: Report filename
            generated_by: User/system that generated the report
            
        Returns:
            Tuple of (success, message)
        """
        try:
            with self._get_conn() as conn:
                conn.execute(
                    """
                    INSERT INTO report_approvals (filename, status, generated_by, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        filename,
                        "pending",
                        generated_by,
                        datetime.now(timezone.utc).isoformat(timespec="seconds")
                    )
                )
                conn.commit()
            
            log_event(
                category="report_approval",
                action="report_registered",
                detail={"filename": filename, "generated_by": generated_by},
                status="ok"
            )
            
            return True, "Report registered for approval"
            
        except Exception as e:
            from backend.db_encryption import DB_INTEGRITY_ERRORS
            if isinstance(e, DB_INTEGRITY_ERRORS):
                return False, "Report already registered"
            log_event(
                category="report_approval",
                action="register_failed",
                detail={"filename": filename, "error": str(e)},
                status="error"
            )
            return False, f"Registration failed: {str(e)}"
    
    def get_approval_status(self, filename: str) -> Optional[dict]:
        """Get approval status for a report.
        
        Args:
            filename: Report filename
            
        Returns:
            Approval status dict or None if not found
        """
        try:
            with self._get_conn() as conn:
                row = conn.execute(
                    """
                    SELECT id, filename, status, generated_by, reviewed_by, 
                           reviewed_at, rejection_reason, created_at
                    FROM report_approvals WHERE filename = ?
                    """,
                    (filename,)
                ).fetchone()
            
            if row:
                return {
                    "id": row["id"],
                    "filename": row["filename"],
                    "status": row["status"],
                    "generated_by": row["generated_by"],
                    "reviewed_by": row["reviewed_by"],
                    "reviewed_at": row["reviewed_at"],
                    "rejection_reason": row["rejection_reason"],
                    "created_at": row["created_at"],
                }
            
            return None
            
        except Exception as e:
            log_event(
                category="report_approval",
                action="status_query_failed",
                detail={"filename": filename, "error": str(e)},
                status="error"
            )
            return None
    
    def approve_report(
        self,
        filename: str,
        reviewed_by: str = "unknown",
        user_role=None,
    ) -> Tuple[bool, str]:
        """Approve a report. Enforces APPROVE_REPORTS when user_role is provided."""
        try:
            if user_role is not None:
                from backend.auth import Permission, has_permission
                if not has_permission(user_role, Permission.APPROVE_REPORTS):
                    log_event(
                        category="report_approval",
                        action="approval_denied",
                        detail={"filename": filename, "reviewed_by": reviewed_by, "role": user_role.value},
                        status="error"
                    )
                    return False, f"Permission denied: role '{user_role.value}' cannot approve reports."

            status = self.get_approval_status(filename)
            
            if not status:
                return False, "Report not found"
            
            if status["status"] == "approved":
                return False, "Report already approved"
            
            if status["status"] == "rejected":
                return False, "Cannot approve a rejected report"
            
            with self._get_conn() as conn:
                conn.execute(
                    """
                    UPDATE report_approvals
                    SET status = ?, reviewed_by = ?, reviewed_at = ?
                    WHERE filename = ?
                    """,
                    (
                        "approved",
                        reviewed_by,
                        datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        filename
                    )
                )
                conn.commit()
            
            log_event(
                category="report_approval",
                action="report_approved",
                detail={"filename": filename, "reviewed_by": reviewed_by},
                status="ok"
            )
            
            return True, "Report approved"
            
        except Exception as e:
            log_event(
                category="report_approval",
                action="approval_failed",
                detail={"filename": filename, "reviewed_by": reviewed_by, "error": str(e)},
                status="error"
            )
            return False, f"Approval failed: {str(e)}"
    
    def reject_report(
        self,
        filename: str,
        reviewed_by: str = "unknown",
        reason: str = "",
        user_role=None,
    ) -> Tuple[bool, str]:
        """Reject a report. Enforces APPROVE_REPORTS when user_role is provided."""
        try:
            if user_role is not None:
                from backend.auth import Permission, has_permission
                if not has_permission(user_role, Permission.APPROVE_REPORTS):
                    log_event(
                        category="report_approval",
                        action="rejection_denied",
                        detail={"filename": filename, "reviewed_by": reviewed_by, "role": user_role.value},
                        status="error"
                    )
                    return False, f"Permission denied: role '{user_role.value}' cannot reject reports."

            status = self.get_approval_status(filename)
            
            if not status:
                return False, "Report not found"
            
            if status["status"] == "approved":
                return False, "Cannot reject an approved report"
            
            if status["status"] == "rejected":
                return False, "Report already rejected"
            
            with self._get_conn() as conn:
                conn.execute(
                    """
                    UPDATE report_approvals
                    SET status = ?, reviewed_by = ?, reviewed_at = ?, rejection_reason = ?
                    WHERE filename = ?
                    """,
                    (
                        "rejected",
                        reviewed_by,
                        datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        reason,
                        filename
                    )
                )
                conn.commit()
            
            log_event(
                category="report_approval",
                action="report_rejected",
                detail={
                    "filename": filename,
                    "reviewed_by": reviewed_by,
                    "reason": reason
                },
                status="ok"
            )
            
            return True, "Report rejected"
            
        except Exception as e:
            log_event(
                category="report_approval",
                action="rejection_failed",
                detail={"filename": filename, "reviewed_by": reviewed_by, "error": str(e)},
                status="error"
            )
            return False, f"Rejection failed: {str(e)}"
    
    def is_approved(self, filename: str) -> bool:
        """Check if report is approved.
        
        Args:
            filename: Report filename
            
        Returns:
            True if approved, False otherwise
        """
        status = self.get_approval_status(filename)
        return status is not None and status["status"] == "approved"
    
    def is_rejected(self, filename: str) -> bool:
        """Check if report is rejected.
        
        Args:
            filename: Report filename
            
        Returns:
            True if rejected, False otherwise
        """
        status = self.get_approval_status(filename)
        return status is not None and status["status"] == "rejected"
    
    def is_pending(self, filename: str) -> bool:
        """Check if report is pending approval.
        
        Args:
            filename: Report filename
            
        Returns:
            True if pending, False otherwise
        """
        status = self.get_approval_status(filename)
        return status is not None and status["status"] == "pending"
    
    def get_pending_reports(self, limit: int = 20) -> List[dict]:
        """Get list of reports pending approval.
        
        Args:
            limit: Maximum number of reports to return
            
        Returns:
            List of pending report metadata
        """
        try:
            with self._get_conn() as conn:
                rows = conn.execute(
                    """
                    SELECT id, filename, status, generated_by, reviewed_by,
                           reviewed_at, rejection_reason, created_at
                    FROM report_approvals
                    WHERE status = 'pending'
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (limit,)
                ).fetchall()
            
            return [
                {
                    "id": row["id"],
                    "filename": row["filename"],
                    "status": row["status"],
                    "generated_by": row["generated_by"],
                    "reviewed_by": row["reviewed_by"],
                    "reviewed_at": row["reviewed_at"],
                    "rejection_reason": row["rejection_reason"],
                    "created_at": row["created_at"],
                }
                for row in rows
            ]
            
        except Exception as e:
            log_event(
                category="report_approval",
                action="pending_query_failed",
                detail={"error": str(e)},
                status="error"
            )
            return []
    
    def get_all_reports(self, limit: int = 50) -> List[dict]:
        """Get list of all reports with approval status.
        
        Args:
            limit: Maximum number of reports to return
            
        Returns:
            List of all report metadata
        """
        try:
            with self._get_conn() as conn:
                rows = conn.execute(
                    """
                    SELECT id, filename, status, generated_by, reviewed_by,
                           reviewed_at, rejection_reason, created_at
                    FROM report_approvals
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (limit,)
                ).fetchall()
            
            return [
                {
                    "id": row["id"],
                    "filename": row["filename"],
                    "status": row["status"],
                    "generated_by": row["generated_by"],
                    "reviewed_by": row["reviewed_by"],
                    "reviewed_at": row["reviewed_at"],
                    "rejection_reason": row["rejection_reason"],
                    "created_at": row["created_at"],
                }
                for row in rows
            ]
            
        except Exception as e:
            log_event(
                category="report_approval",
                action="all_reports_query_failed",
                detail={"error": str(e)},
                status="error"
            )
            return []
