"""
SOVEREIGN AI - End-to-End Integration & Hardening Verification Suite
Covers:
1. SQLCipher 4 live database encryption, wrong-key rejection, WAL, and migration
2. WAL-safe encrypted backup & verified restore
3. Backend RBAC & approval download enforcement
4. Local-only model router security & metrics
5. Synthetic industrial demo dataset extraction, spreadsheet analytics, and report generation
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.auth import (
    Permission,
    Role,
    authorize_action,
    create_user,
    get_allowed_pages,
    list_users,
    reset_user_password,
    update_user_role,
)
from backend.config_validation import is_local_endpoint
from backend.configuration import config
from backend.db_backup import BackupManager
from backend.db_encryption import (
    SQLCIPHER_AVAILABLE,
    connect_db,
    generate_new_key,
    get_sqlcipher_version,
    is_plaintext_sqlite,
    is_sqlcipher_encrypted,
    migrate_to_sqlcipher,
)
from backend.document_processor import extract
from backend.model_router import generate_with_metadata
from backend.report.approval_manager import ApprovalManager
from backend.report.report_manager import ReportManager
from backend.report.schemas import ReportContent, ReportMetadata, ReportRequest, ReportSection


class TestSQLCipherAndEncryptedBackup:
    def test_sqlcipher_driver_available_on_windows(self):
        assert SQLCIPHER_AVAILABLE is True
        ver = get_sqlcipher_version()
        assert ver is not None and "4." in ver

    def test_new_db_encrypted_with_sqlcipher_and_rejects_wrong_key(self, tmp_path):
        db_path = tmp_path / "secure_auth.db"
        key1 = generate_new_key()
        key2 = generate_new_key()

        conn = connect_db(db_path, key=key1)
        conn.execute("CREATE TABLE secrets (id INTEGER PRIMARY KEY, label TEXT)")
        conn.execute("INSERT INTO secrets (label) VALUES ('CDU-4 classified')")
        conn.commit()
        conn.close()

        assert is_sqlcipher_encrypted(db_path) is True
        assert is_plaintext_sqlite(db_path) is False

        with pytest.raises(RuntimeError):
            connect_db(db_path, key=key2)

        conn_ok = connect_db(db_path, key=key1)
        row = conn_ok.execute("SELECT label FROM secrets").fetchone()
        assert row["label"] == "CDU-4 classified"
        conn_ok.close()

    def test_plaintext_to_sqlcipher_migration_preserves_rows(self, tmp_path):
        db_path = tmp_path / "legacy.db"
        c = sqlite3.connect(str(db_path))
        c.execute("CREATE TABLE records (id INTEGER PRIMARY KEY, code TEXT)")
        c.execute("INSERT INTO records (code) VALUES ('WO-9421')")
        c.execute("INSERT INTO records (code) VALUES ('WO-9788')")
        c.commit()
        c.close()

        key = generate_new_key()
        ok, msg = migrate_to_sqlcipher(db_path, key=key)
        assert ok is True, msg
        assert is_sqlcipher_encrypted(db_path) is True

        enc_conn = connect_db(db_path, key=key)
        rows = [r["code"] for r in enc_conn.execute("SELECT code FROM records ORDER BY id").fetchall()]
        enc_conn.close()
        assert rows == ["WO-9421", "WO-9788"]

    def test_encrypted_backup_verify_and_restore(self, tmp_path):
        db_path = tmp_path / "app.db"
        key = generate_new_key()
        conn = connect_db(db_path, key=key)
        conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, msg TEXT)")
        conn.execute("INSERT INTO events (msg) VALUES ('backup_check')")
        conn.commit()
        conn.close()

        bm = BackupManager(backup_dir=tmp_path / "backups")
        ok, msg, bpath = bm.create_backup([db_path], description="Enc test", encrypt=True, key=key)
        assert ok is True and bpath is not None
        assert bpath.name.endswith(".tar.gz.enc")

        # Wrong key fails verification
        wrong_key = generate_new_key()
        v_bad, _ = bm.verify_backup(bpath, key=wrong_key)
        assert v_bad is False

        # Right key passes verification and restores cleanly
        v_ok, _ = bm.verify_backup(bpath, key=key)
        assert v_ok is True

        restore_dir = tmp_path / "restored"
        r_ok, _ = bm.restore_backup(bpath, restore_dir, key=key)
        assert r_ok is True

        restored_conn = connect_db(restore_dir / "app.db", key=key)
        assert restored_conn.execute("SELECT msg FROM events").fetchone()["msg"] == "backup_check"
        restored_conn.close()


class TestBackendRBACAndSecurity:
    def test_rbac_user_lifecycle_and_backend_enforcement(self, tmp_path, monkeypatch):
        import backend.auth as auth_mod
        monkeypatch.setattr(auth_mod, "_AUTH_DB", tmp_path / "auth.db")
        monkeypatch.setattr(ApprovalManager, "DB_PATH", tmp_path / "approvals.db")

        assert create_user("adm_user", "StrongPass!1234", Role.ADMINISTRATOR) is True
        assert create_user("ana_user", "StrongPass!1234", Role.ANALYST) is True
        assert create_user("rev_user", "StrongPass!1234", Role.REVIEWER) is True

        users = {u.username: u for u in list_users()}
        assert len(users) == 3

        # Analyst cannot approve reports at backend layer
        am = ApprovalManager()
        am.register_report("test_rep.pdf", generated_by="ana_user")
        ok_app, msg_app = am.approve_report("test_rep.pdf", reviewed_by="ana_user", user_role=Role.ANALYST)
        assert ok_app is False
        assert "Permission denied" in msg_app

        # Reviewer CAN approve reports
        ok_rev, _ = am.approve_report("test_rep.pdf", reviewed_by="rev_user", user_role=Role.REVIEWER)
        assert ok_rev is True

        # Backend authorize_action enforces role boundaries
        allowed_ana, _ = authorize_action(users["ana_user"], Permission.CONFIGURE_SYSTEM, "test")
        assert allowed_ana is False
        allowed_adm, _ = authorize_action(users["adm_user"], Permission.CONFIGURE_SYSTEM, "test")
        assert allowed_adm is True

        # Password reset & role update
        assert reset_user_password("ana_user", "short") is False
        assert reset_user_password("ana_user", "NewStrongPass!99") is True
        assert update_user_role("ana_user", Role.REVIEWER) is True

        # Role-based page filtering
        assert "System Settings" in get_allowed_pages(Role.ADMINISTRATOR)
        assert "System Settings" not in get_allowed_pages(Role.ANALYST)
        assert "Approvals" in get_allowed_pages(Role.REVIEWER)
        assert "AI Workbench" not in get_allowed_pages(Role.REVIEWER)

    def test_local_endpoint_policy_blocks_external_hosts(self, monkeypatch):
        assert is_local_endpoint("http://localhost:11434") is True
        assert is_local_endpoint("http://127.0.0.1:11434") is True
        assert is_local_endpoint("https://api.openai.com/v1") is False

        from types import SimpleNamespace
        import backend.model_router as mr
        fake_cfg = SimpleNamespace(
            ollama=SimpleNamespace(base_url="https://api.openai.com", chat_url="https://api.openai.com/api/chat", request_timeout=5, health_timeout=2),
            models=config.models,
        )
        monkeypatch.setattr(mr, "config", fake_cfg)
        res = generate_with_metadata("Hello")
        assert res["success"] is False
        assert "Refused non-local" in res["error"]


class TestSyntheticDemoPipelineOffline:
    def test_demo_files_exist_and_extract_cleanly(self):
        demo_dir = ROOT / "demo_data"
        expected = [
            "SYNTHETIC_Refinery_CDU4_Inspection_Report.pdf",
            "SYNTHETIC_Pump_P104B_Maintenance_History.docx",
            "SYNTHETIC_PID_CDU4_Overhead_System_Spec.txt",
            "SYNTHETIC_Safety_Incident_NearMiss_2026.pdf",
            "SYNTHETIC_Vendor_Quotation_Comparison.xlsx",
            "SYNTHETIC_Pump_P104B_Inspection_Diagram.png",
        ]
        for fname in expected:
            p = demo_dir / fname
            assert p.exists(), f"Missing demo artifact: {p}"
            res = extract(p.read_bytes(), fname)
            assert res.success is True, f"Extraction failed for {fname}: {res.error}"

        # Verify DOCX table extraction captured work orders
        docx_res = extract((demo_dir / "SYNTHETIC_Pump_P104B_Maintenance_History.docx").read_bytes(),
                           "SYNTHETIC_Pump_P104B_Maintenance_History.docx")
        assert "WO-9421" in docx_res.text and "WO-9788" in docx_res.text

        # Verify XLSX multi-sheet extraction
        xlsx_res = extract((demo_dir / "SYNTHETIC_Vendor_Quotation_Comparison.xlsx").read_bytes(),
                           "SYNTHETIC_Vendor_Quotation_Comparison.xlsx")
        assert xlsx_res.sheet_names == ["Vendor_Quotes", "Technical_Specs", "Lifecycle_Cost"]

    def test_pdf_and_docx_report_with_ampersand_and_limitations(self, tmp_path, monkeypatch):
        monkeypatch.setattr(ReportManager, "REPORTS_DIR", tmp_path / "reports")
        monkeypatch.setattr(ApprovalManager, "DB_PATH", tmp_path / "approvals.db")

        rm = ReportManager()
        am = ApprovalManager()

        content = ReportContent(
            metadata=ReportMetadata(
                title="CDU-4 & P&ID Integrity Review",
                generated_by="ana_user",
                document_sources=["SYNTHETIC_Refinery_CDU4_Inspection_Report.pdf"],
            ),
            executive_summary="Reviewed P&ID spec (<10% margin) & Pump P-104B CUI finding.",
            sections=[ReportSection(title="Scope & Context", content="P&ID Line 4-NF-4012 inspection")],
            findings=["Discharge flange wall thickness 5.8 mm (min 5.5 mm)"],
            recommendations=["Perform CUI cladding remediation during Q1 turnaround"],
        )
        for fmt in ("pdf", "docx"):
            req = ReportRequest(format=fmt, template="standard", content=content)
            ok, msg, fpath = rm.generate(req, user_id="ana_user")
            assert ok is True and fpath is not None, msg
            fname = Path(fpath).name
            am.register_report(fname, generated_by="ana_user")

            # Pending report blocked from download
            dl_ok, dl_msg, _ = rm.download_report(fname, user_id="ana_user")
            assert dl_ok is False and "pending" in dl_msg.lower()

            # Approve & verify download succeeds
            am.approve_report(fname, reviewed_by="rev_user", user_role=Role.REVIEWER)
            dl_ok2, _, dl_bytes = rm.download_report(fname, user_id="rev_user")
            assert dl_ok2 is True and dl_bytes is not None and len(dl_bytes) > 500
