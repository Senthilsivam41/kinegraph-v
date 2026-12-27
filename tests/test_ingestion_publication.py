import asyncio
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException, Request, UploadFile

from backend.app.api.routes import ingest, query
from backend.app.models import QueryRequest
from backend.core.metadata_filters import metadata_matches
from backend.graph_retrieval.retrievers import ComposedGraphRetriever
from backend.ingestion import store
from backend.services.vectorless_service import VectorlessService
from backend.workers import tasks


def test_completion_scope_cannot_be_widened_by_nested_caller_filters():
    filters = {"$and": [{"document_id": {"$in": ["done"]}},
                         {"$or": [{"document_id": "failed"}, {"file_name": "same.txt"}]}]}
    assert metadata_matches({"document_id": "done", "file_name": "same.txt"}, filters)
    assert not metadata_matches({"document_id": "failed", "file_name": "same.txt"}, filters)
    assert not metadata_matches({}, {"document_id": {"$ne": "done"}})
    assert not metadata_matches({"document_id": "done"}, {"$and": []})
    assert not metadata_matches({"document_id": "done"}, {"document_id": {"$in": "done"}})


def test_lexical_channel_excludes_partial_documents_before_ranking(tmp_path):
    service = VectorlessService.__new__(VectorlessService)
    service.chunks_dir = tmp_path / "chunks"
    service.docs_dir = tmp_path / "docs"
    service.chunks_dir.mkdir()
    service.docs_dir.mkdir()
    for doc, content in [("done", "alpha approved"), ("failed", "alpha SECRET-partial")]:
        assert service.save_document_chunks(doc, "same.txt", [content], [{"document_id": doc}], [doc])
    result = service.search_chunks("alpha", filters={"document_id": {"$in": ["done"]}})
    assert len(result) == 1
    assert result[0]["content"] == "alpha approved"


def test_scoped_graph_uses_authoritative_chunks_instead_of_mixed_entity_text():
    retriever = ComposedGraphRetriever.__new__(ComposedGraphRetriever)
    collection = MagicMock()
    retriever.chroma_service = MagicMock()
    retriever.chroma_service.get_or_create_collection.return_value = collection
    collection.get.return_value = {"ids": ["approved", "partial"],
        "documents": ["allowed evidence", "SECRET-partial"],
        "metadatas": [{"document_id": "done"}, {"document_id": "failed"}]}
    results = retriever._scoped_results([{"id": "entity", "content": "SECRET-mixed-description",
        "metadata": {"parent_context_chunk_ids": ["approved", "partial"],
                     "parent_context_chunks_json": "SECRET-mixed-context"}}], {"document_id": {"$in": ["done"]}})
    assert results == [{"id": "approved", "content": "allowed evidence", "metadata": {"document_id": "done"},
                        "score": 1.0, "source": "graph"}]
    assert "SECRET" not in str(results)


def test_query_applies_server_scope_before_any_workflow_call(monkeypatch):
    monkeypatch.setattr(query.settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(query.settings, "INGEST_DATABASE_URL", "postgresql+psycopg://test")
    scoped = {"$and": [{"document_id": {"$in": ["done"]}}, {"document_id": "failed"}]}
    workflow = MagicMock(execute_with_answer=AsyncMock(side_effect=RuntimeError("stop after checking scope")))
    request = SimpleNamespace(state=SimpleNamespace(workspace="workspace"),
        app=SimpleNamespace(state=SimpleNamespace(telemetry=MagicMock(), chroma=MagicMock(), neo4j=MagicMock())))
    with patch.object(store, "completed_document_filter", return_value=scoped) as publication, \
         patch.object(query, "HybridRAGWorkflow", return_value=workflow), pytest.raises(HTTPException):
        asyncio.run(query.query_system(QueryRequest(query="question", filters={"document_id": "failed"}), request))
    publication.assert_called_once_with("workspace", {"document_id": "failed"})
    assert workflow.execute_with_answer.call_args.kwargs["filters"] == scoped


@pytest.mark.parametrize("field", ["document_id", "chunk_id", "id", "parent_context_chunks_json"])
def test_upload_rejects_reserved_metadata_before_writing(field, tmp_path, monkeypatch):
    monkeypatch.setattr(ingest.settings, "INGEST_DATABASE_URL", None)
    monkeypatch.setattr(ingest.settings, "UPLOAD_DIR", tmp_path)
    import json

    with pytest.raises(HTTPException) as error:
        asyncio.run(ingest.ingest_document(Request({"type": "http", "headers": []}),
            UploadFile(filename="note.txt", file=BytesIO(b"content")), metadata=json.dumps({field: "forged"})))
    assert error.value.status_code == 400
    assert not list(tmp_path.iterdir())


def test_incomplete_document_cannot_be_marked_successful():
    with pytest.raises(ValueError, match="incomplete"):
        store.finish_document("document", validation={"complete": False}, success=True)


def test_superseded_worker_stops_without_retry_or_terminal_update():
    document = {"kind": "text", "source_key": "uploads/source", "content_sha256": "digest", "attempt": 2}
    with patch.object(store, "claim_document", return_value=document), \
         patch("backend.ingestion.objects.download_source"), \
         patch.object(store, "set_stage", side_effect=store.LeaseLost()), \
         patch.object(store, "fail_document") as fail, \
         patch.object(store, "release_retry") as retry, \
         patch.object(tasks, "_run_persist_document") as writes:
        assert tasks.process_stored_document.run("document")["status"] == "superseded"
    writes.assert_not_called()
    fail.assert_not_called()
    retry.assert_not_called()


def test_worker_loss_does_not_reset_total_attempt_budget():
    with patch.object(store, "claim_document", return_value={"attempt": 5}), \
         patch.object(store, "fail_document") as fail, \
         patch("backend.ingestion.objects.download_source") as download:
        assert tasks.process_stored_document.run("document")["status"] == "failed"
    fail.assert_called_once_with("document", "attempts_exhausted", attempt=5)
    download.assert_not_called()
