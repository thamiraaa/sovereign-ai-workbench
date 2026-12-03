"""
SOVEREIGN AI - Phase 4 Real-World Verification
Runs the full RAG pipeline against real local services:
  nomic-embed-text via Ollama, ChromaDB on disk, local reasoning LLM.

Usage:
    python tests/verify_phase4.py          (from project root, venv active)

Prerequisites:
    - Ollama running with nomic-embed-text and a reasoning model installed.

Creates a synthetic industrial document, indexes it, retrieves it with a
natural-language query, generates a grounded answer, validates the source
reference, then verifies deletion and honest no-evidence behaviour.
Everything runs locally; nothing leaves the machine.
"""

from __future__ import annotations
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.configuration import config
from backend.document_store import (
    insert_document, get_document_by_id, delete_document,
)
from backend.rag import (
    check_embed_model, index_document, delete_from_index, ask,
    collection_stats, RAGResult, reindex_document, delete_document_everywhere,
)

PASS, FAIL = 0, 0


def step(name: str, ok: bool, detail: str = ""):
    global PASS, FAIL
    mark = "PASS" if ok else "FAIL"
    if ok:
        PASS += 1
    else:
        FAIL += 1
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))


# ── 0. Pre-flight ─────────────────────────────────────────────────────────────

print("=" * 72)
print("SOVEREIGN Phase 4 — REAL LOCAL RAG VERIFICATION")
print(f"Time: {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
print("=" * 72)

embed = check_embed_model()
step("Embedding model available",
     embed["available"], embed["message"])

if not embed["available"]:
    print("\nEmbedding model unavailable — cannot continue. "
          "Start Ollama and run: ollama pull nomic-embed-text")
    sys.exit(1)

# ── 1. Create a synthetic industrial document ─────────────────────────────────

SAMPLE = """\
MAINTENANCE PROCEDURE MP-2214
Centrifugal Pump Package CP-400 "Hydroliner"

1. SCOPE
This procedure covers the quarterly inspection and maintenance of the
CP-400 centrifugal pump package installed at the Wastewater Treatment
Plant, Building 7.

2. CRITICAL SPECIFICATIONS
- Flange bolt torque: 35 Nm (M16 bolts, cross-pattern tightening)
- Maximum discharge pressure: 12 bar at 60 Hz operation
- Mechanical seal clearance: 0.05 mm to 0.08 mm
- Bearing housing temperature alarm: 75 degrees Celsius
- Lubrication oil: ISO VG 46, 1.2 litres per sump

3. INSPECTION FINDINGS (Q3)
During the Q3 inspection, operators reported a recurring vibration
anomaly at 48 Hz on the drive-end bearing. Vibration severity was
measured at 6.2 mm/s RMS, exceeding the ISO 10816 Zone C threshold.
The impeller showed minor cavitation pitting on three vanes.

4. CORRECTIVE ACTIONS
- Replace drive-end bearing (part no. BRG-8821).
- Rebalance the rotor to G2.5 grade.
- Inspect the suction strainer for blockage every 200 operating hours.
- Re-torque the flange bolts after 24 hours of resumed operation.

5. APPROVAL
Approved by the Plant Engineering Committee on 2026-09-14.
Responsible engineer: J. Okafor.
"""

sample_path = ROOT / "uploads" / "verify_phase4_mp2214.txt"
sample_path.parent.mkdir(parents=True, exist_ok=True)
sample_path.write_text(SAMPLE, encoding="utf-8")

import hashlib
sha = hashlib.sha256(sample_path.read_bytes()).hexdigest()
doc_id = insert_document(
    filename="MP-2214_pump_maintenance.txt",
    safe_filename=sample_path.name,
    extension=".txt",
    size_bytes=sample_path.stat().st_size,
    sha256=sha,
    upload_path=str(sample_path),
    extraction_ok=True, word_count=len(SAMPLE.split()),
)
step("Synthetic document registered", doc_id is not None, f"doc_id={doc_id}")

# ── 2. Index with real embeddings ─────────────────────────────────────────────

t0 = time.time()
idx = reindex_document(doc_id, force=True)
elapsed = time.time() - t0
chunks_added = idx["chunks_added"]
step("Document indexed via sync pipeline (real embeddings)",
     idx["success"] and chunks_added > 0,
     f"{chunks_added} chunks in {elapsed:.1f}s")
idx = {"success": idx["success"], "chunks_added": chunks_added,
       "chunks_total": chunks_added, "error": idx["error"]}

stats = collection_stats()
step("Vectors persisted in ChromaDB", stats["count"] >= idx["chunks_added"],
     f"collection='{stats['collection']}' count={stats['count']} "
     f"path={stats['path']}")

# ── 3. Natural-language semantic retrieval ────────────────────────────────────

from backend.rag.embedder import embed_query
from backend.rag.vector_store import search_chunks

q = "What is the maximum allowed discharge pressure of the pump?"
t0 = time.time()
q_emb = embed_query(q)
results = search_chunks(q_emb, top_k=3)
elapsed = time.time() - t0
step("Real embedding generated for query", len(q_emb) == 768,
     f"dim={len(q_emb)} in {elapsed:.1f}s")

relevant = any("12 bar" in r.text for r in results)
step("Semantic retrieval found relevant passage", relevant,
     f"{len(results)} chunks, best distance="
     f"{results[0].distance:.4f}" if results else "no results")
if results:
    r = results[0]
    print(f"       top chunk: {r.filename} chunk {r.chunk_index}, "
          f"distance={r.distance:.4f}")
    snippet = " ".join(r.text.split())[:120]
    print(f"       text: {snippet}...")

# ── 4. RAG answer with the local LLM ─────────────────────────────────────────

model = config.models.reasoning
print(f"\nGenerating answer with {model} (this may take a while on CPU)...")
t0 = time.time()
rag: RAGResult = ask(q, top_k=3, model=model)
elapsed = time.time() - t0

step("RAG answer generated", rag.has_evidence and not rag.error,
     f"model={rag.model} chunks_used={rag.chunks_used} in {elapsed:.1f}s")
step("Answer contains the document fact", "12 bar" in rag.answer,
     "retrieved evidence grounded answer")
step("Source references returned", bool(rag.sources),
     f"{len(rag.sources)} source(s), first: "
     f"{rag.sources[0]['ref'] if rag.sources else 'none'}")

print("\n----- GENERATED ANSWER -----")
print(rag.answer)
if rag.sources:
    print("----- SOURCE REFERENCES -----")
    for i, s in enumerate(rag.sources, 1):
        print(f"  [{i}] {s['ref']}  (chunk {s['chunk_index']}, "
              f"distance {s['distance']})")

valid_ref = any("MP-2214" in s["filename"] for s in rag.sources)
step("Source reference points to the indexed document", valid_ref)

# ── 5. Honest no-evidence handling ───────────────────────────────────────────

off = ask("What is the capital of France?", top_k=3, model=model)
off_words = " ".join(off.answer.lower().split())
honest = ("not contain" in off_words or "insufficient" in off_words
          or "no relevant" in off_words or "cannot" in off_words
          or "cannot answer" in off_words)
step("Irrelevant question handled honestly", honest,
     "model must state the evidence is insufficient, not invent facts")
print("       off-topic answer (truncated): "
      + " ".join(off.answer.split())[:140])

# ── 6. Deletion removes vector entries ───────────────────────────────────────

before = collection_stats()["count"]
ok, msg, removed = delete_document_everywhere(doc_id)
after = collection_stats()["count"]
step("Deletion cascade removed vector entries, record and file",
     ok and after < before,
     f"removed {removed} chunks ({before} -> {after}); {msg}")

gone = search_chunks(embed_query("discharge pressure pump"), top_k=3)
step("Deleted document no longer retrieved",
     not any(r.doc_id == doc_id for r in gone))

import os
step("Sample file removed from disk", not os.path.exists(sample_path))

# ── Summary ────────────────────────────────────────────────────────────────────

print("=" * 72)
if FAIL == 0:
    print(f"RESULT: ALL {PASS} VERIFICATION STEPS PASSED")
    print("Phase 4 RAG pipeline is LIVE and locally verified.")
else:
    print(f"RESULT: {PASS} passed, {FAIL} FAILED")
sys.exit(0 if FAIL == 0 else 1)
