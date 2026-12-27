"""Synthetic worker process used by the explicit P0 fault-injection drill."""
import os
from pathlib import Path
import sys
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.ingestion import store
from backend.workers import tasks
from backend.services.chroma_service import ChromaService


class SyntheticEmbeddings:
    def embed_documents(self, texts):
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


def chroma():
    service = ChromaService()
    service.embeddings = SyntheticEmbeddings()
    return service


original_stage = store.set_stage


def stage(doc_id, name, **kwargs):
    original_stage(doc_id, name, **kwargs)
    if name == os.environ.get("P0_KILL_STAGE"):
        os._exit(71)


with patch.object(store, "set_stage", stage), \
     patch.object(tasks, "ChromaService", chroma), \
     patch("backend.services.chroma_service.ChromaService", chroma), \
     patch.object(tasks, "extract_entities_and_relationships", AsyncMock(return_value=([], []))):
    tasks.process_stored_document.push_request(id="p0-worker", retries=0)
    try:
        result = tasks.process_stored_document.run(sys.argv[1])
        if result["status"] != "done":
            raise SystemExit(1)
    finally:
        tasks.process_stored_document.pop_request()
