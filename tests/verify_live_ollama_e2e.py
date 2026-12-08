"""
Live End-to-End Local Ollama Verification Script (Demos 1-7).
Uses isolated temporary directories so existing user databases/uploads are untouched,
while exercising REAL local Ollama models on http://localhost:11434.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.configuration import config
from backend.document_processor import extract
from backend.model_router import check_model_availability, generate_with_metadata, get_model_status_panel
from backend.rag.embedder import check_embed_model, embed_query, embed_texts
from backend.rag.rag_manager import ask, index_document
from backend.report.approval_manager import ApprovalManager
from backend.report.report_manager import ReportManager
from backend.vision_manager import analyze_image, check_vision_status
from backend.agent.orchestrator import resume_after_approval, start_agent
from backend.agent.state import RunStatus


def main() -> int:
    print("=" * 72)
    print("SOVEREIGN LIVE END-TO-END OLLAMA VERIFICATION")
    print("=" * 72)

    avail = check_model_availability()
    print("Model availability:", avail)
    if not any(avail.values()):
        print("BLOCKED: Ollama is unreachable or no models installed.")
        return 2

    # 1. Text generation across reasoning/general/coding
    for task, prompt in [
        ("general", "Reply with exactly: GENERAL MODEL READY"),
        ("reasoning", "Explain why Corrosion Under Insulation (CUI) is critical in one sentence."),
        ("coding", "Write a one-line Python function square(x) returning x*x."),
    ]:
        res = generate_with_metadata(prompt, task_type=task, timeout=120)
        print(f"[TEXT:{task}] success={res['success']} model={res['model']} ms={res['duration_ms']} err={res['error']}")
        assert res["success"], f"Text generation failed for {task}: {res['error']}"

    # 2. Embeddings check
    emb_status = check_embed_model()
    print(f"[EMBED] {emb_status}")
    assert emb_status["available"], f"Embeddings failed: {emb_status}"

    # 3. Vision check with synthetic industrial diagram
    vis_status = check_vision_status()
    print(f"[VISION STATUS] {vis_status}")
    assert vis_status.available
    img_bytes = (ROOT / "demo_data" / "SYNTHETIC_Pump_P104B_Inspection_Diagram.png").read_bytes()
    vis_res = analyze_image(img_bytes, prompt="Describe the industrial equipment diagram and any alert text shown.")
    print(f"[VISION] success={vis_res['success']} verified={vis_res['verified']} model={vis_res['model']}")
    print("  Vision output:", vis_res["text"][:220].replace("\n", " "))
    assert vis_res["success"] and vis_res["verified"]

    # 4. Isolated RAG + Spreadsheet + Agentic Workflow (Demo 1, 2, 4, 5, 6)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tdir = Path(tmp)
        import backend.document_store as ds
        import backend.rag.vector_store as vs
        import backend.agent.state as st_mod
        import backend.agent.tools as tools_mod

        # Point isolated stores to temp dir
        orig_ds_db = ds._DB
        orig_vs_client = vs._client
        orig_vs_col = vs._collection
        orig_chroma_path = config.rag.chroma_path
        orig_st_db = st_mod._DB
        orig_uploads = config.paths.uploads
        orig_outputs = config.paths.outputs
        orig_rm_dir = ReportManager.REPORTS_DIR
        orig_am_db = ApprovalManager.DB_PATH

        try:
            ds._DB = tdir / "documents.db"
            vs._client = None
            vs._collection = None
            object.__setattr__(config.rag, "chroma_path", tdir / "chroma")
            object.__setattr__(config.paths, "uploads", tdir / "uploads")
            object.__setattr__(config.paths, "outputs", tdir / "outputs")
            config.paths.uploads.mkdir(parents=True, exist_ok=True)
            config.paths.outputs.mkdir(parents=True, exist_ok=True)
            tools_mod._SAFE_DIRS = (tdir / "uploads", tdir / "outputs", config.paths.knowledge_base)
            st_mod._DB = tdir / "agents.db"
            ReportManager.REPORTS_DIR = tdir / "outputs" / "reports"
            ApprovalManager.DB_PATH = tdir / "report_approvals.db"

            # Upload & index inspection report + maintenance history + spreadsheet
            from backend.upload_manager import process_upload
            from backend.rag.sync import reindex_document

            insp_path = ROOT / "demo_data" / "SYNTHETIC_Refinery_CDU4_Inspection_Report.pdf"
            maint_path = ROOT / "demo_data" / "SYNTHETIC_Pump_P104B_Maintenance_History.docx"
            xlsx_path = ROOT / "demo_data" / "SYNTHETIC_Vendor_Quotation_Comparison.xlsx"

            u1 = process_upload(insp_path.read_bytes(), insp_path.name)
            u2 = process_upload(maint_path.read_bytes(), maint_path.name)
            u3 = process_upload(xlsx_path.read_bytes(), xlsx_path.name)
            assert u1["success"] and u2["success"] and u3["success"]

            r1 = reindex_document(u1["doc_id"], force=True)
            r2 = reindex_document(u2["doc_id"], force=True)
            print(f"[INDEX] inspection={r1['chunks_added']} chunks, maintenance={r2['chunks_added']} chunks")
            assert r1["success"] and r2["success"]

            # Demo 2: RAG retrieval
            rag_ans = ask("What inspection findings are documented in this report?", model=config.models.general)
            print(f"[RAG] has_evidence={rag_ans.has_evidence} chunks={rag_ans.chunks_used} sources={[s['ref'] for s in rag_ans.sources]}")
            assert rag_ans.has_evidence and len(rag_ans.sources) > 0

            # Demo 4: Spreadsheet tool analysis
            sp_res = tools_mod.registry.execute("analyse_spreadsheet", {"doc_id": u3["doc_id"]})
            print(f"[SPREADSHEET] success={sp_res['success']} sheets={sp_res['result'].get('sheet_names')}")
            assert sp_res["success"] and sp_res["result"]["sheet_names"] == ["Vendor_Quotes", "Technical_Specs", "Lifecycle_Cost"]

            # Demo 5 & 6: Agentic workflow + approval + report generation
            objective = (
                "Search the knowledge base for Pump P-104B inspection findings and maintenance history, "
                "then generate a summary report."
            )
            state = start_agent(objective)
            print(f"[AGENT] initial status={state.status} plan_len={len(state.plan)} steps={len(state.steps)}")
            if state.status == RunStatus.AWAITING_APPROVAL:
                print(f"[AGENT] approval gate hit for tool={state.pending_approval.get('tool')}")
                state = resume_after_approval(state.run_id, approved=True)
                print(f"[AGENT] resumed status={state.status} steps={len(state.steps)}")

            assert state.status == RunStatus.COMPLETED, f"Agent failed: {state.error}"
            print("[AGENT] validation:", state.validation)

            # Verify generated report exists and approval workflow blocks/allows download
            am = ApprovalManager()
            rm = ReportManager()
            reps = am.get_all_reports()
            print(f"[REPORTS] registered count={len(reps)}")
            if reps:
                fname = reps[0]["filename"]
                dl_pending, msg_p, _ = rm.download_report(fname, user_id="ana")
                assert not dl_pending, "Pending report should be blocked"
                from backend.auth import Role
                ok_app, _ = am.approve_report(fname, reviewed_by="rev", user_role=Role.REVIEWER)
                assert ok_app
                dl_app, _, b = rm.download_report(fname, user_id="rev")
                assert dl_app and b is not None and len(b) > 500
                print(f"[REPORT VERIFIED] {fname} ({len(b)} bytes) approved & downloaded")

        finally:
            ds._DB = orig_ds_db
            vs._client = orig_vs_client
            vs._collection = orig_vs_col
            object.__setattr__(config.rag, "chroma_path", orig_chroma_path)
            object.__setattr__(config.paths, "uploads", orig_uploads)
            object.__setattr__(config.paths, "outputs", orig_outputs)
            st_mod._DB = orig_st_db
            ReportManager.REPORTS_DIR = orig_rm_dir
            ApprovalManager.DB_PATH = orig_am_db

    print("=" * 72)
    print("ALL LIVE LOCAL OLLAMA E2E CHECKS PASSED")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
