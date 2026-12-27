"""Explicit disposable-store drill; never reads production connection settings."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("P0_RUN_LIVE_TESTS") != "1", reason="explicit disposable P0 drill only")
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def catalog(monkeypatch):
    from backend.core.config import settings
    from backend.ingestion import store
    from backend.ingestion.migrations import migrate
    from sqlalchemy.engine import make_url

    url = os.environ["P0_TEST_DATABASE_URL"]
    parsed = make_url(url)
    assert parsed.host == "127.0.0.1" and parsed.username == "p0" and parsed.database == "p0source"
    monkeypatch.setattr(settings, "INGEST_DATABASE_URL", url)
    store._engine.cache_clear()
    migrate(url)
    yield store
    store._engine().dispose()
    store._engine.cache_clear()


def admitted(catalog, key=None, digest="a" * 64):
    doc_id, created = catalog.reserve_document(owner_sub="workspace", idempotency_key=key or str(uuid4()),
        digest=digest, file_name="synthetic.txt", kind="text", size_bytes=45)
    assert created
    catalog.mark_accepted(doc_id)
    return doc_id


def test_state_replay_scope_fencing_and_retention(catalog):
    from sqlalchemy import text

    key = str(uuid4())
    doc_id = admitted(catalog, key)
    assert catalog.reserve_document(owner_sub="workspace", idempotency_key=key, digest="a" * 64,
        file_name="synthetic.txt", kind="text", size_bytes=45) == (doc_id, False)
    with pytest.raises(catalog.AdmissionConflict):
        catalog.reserve_document(owner_sub="workspace", idempotency_key=key, digest="b" * 64,
            file_name="synthetic.txt", kind="text", size_bytes=45)
    first = catalog.claim_document(doc_id)
    assert first["attempt"] == 1
    assert catalog.claim_document(doc_id) is None
    assert doc_id not in str(catalog.completed_document_filter("workspace"))
    with catalog._engine().begin() as connection:
        connection.execute(text("UPDATE ingest_documents SET lease_until=now()-interval '1 second' WHERE doc_id=CAST(:id AS uuid)"), {"id": doc_id})
    assert doc_id in catalog.stale_processing()
    assert any(str(event["doc_id"]) == doc_id for event in catalog.pending_dispatches())
    assert catalog.claim_document(doc_id)["attempt"] == 2
    with pytest.raises(catalog.LeaseLost):
        catalog.finish_document(doc_id, validation={"complete": True}, success=True, attempt=1)
    with pytest.raises(catalog.LeaseLost):
        catalog.set_stage(doc_id, "graph", attempt=1)
    catalog.fail_document(doc_id, "old_failure", attempt=1)
    assert catalog.get_document(doc_id)["state"] == "processing"
    catalog.finish_document(doc_id, validation={"complete": True}, success=True, attempt=2)
    assert doc_id in str(catalog.completed_document_filter("workspace"))
    assert doc_id not in str(catalog.completed_document_filter("other-workspace"))
    assert doc_id not in {str(row["doc_id"]) for row in catalog.expired_sources()}
    assert catalog.claim_document(doc_id) is None
    # This case tests state transitions without uploading an object.
    catalog.clear_source(doc_id)


def test_redis_publish_outage_retains_admission_and_outbox_then_recovers(catalog, monkeypatch):
    from celery import Celery
    from sqlalchemy import text
    from backend.workers import tasks

    doc_id = admitted(catalog)
    event = next(event for event in catalog.pending_dispatches() if str(event["doc_id"]) == doc_id)
    pending = catalog.pending_dispatches
    monkeypatch.setattr(catalog, "pending_dispatches", lambda: [row for row in pending() if str(row["doc_id"]) == doc_id])
    unavailable = Celery("p0-outage", broker="redis://127.0.0.1:1/0")
    unavailable.conf.update(task_publish_retry=False, broker_connection_timeout=1)
    monkeypatch.setattr(tasks, "celery_app", unavailable)
    assert tasks.dispatch_ingest_outbox.run() == 0
    assert catalog.get_document(doc_id)["state"] == "accepted"
    with catalog._engine().begin() as connection:
        row = connection.execute(text("SELECT state, attempts FROM ingest_outbox WHERE event_id=CAST(:id AS uuid)"), {"id": str(event["event_id"])}).one()
        assert tuple(row) == ("pending", 1)
        connection.execute(text("UPDATE ingest_outbox SET next_attempt_at=now() WHERE event_id=CAST(:id AS uuid)"), {"id": str(event["event_id"])})
    recovered = Celery("p0-recovered", broker=os.environ["P0_TEST_REDIS_URL"])
    recovered.conf.task_publish_retry = False
    monkeypatch.setattr(tasks, "celery_app", recovered)
    assert tasks.dispatch_ingest_outbox.run() == 1
    assert not catalog.pending_dispatches()
    catalog.fail_document(doc_id, "synthetic_fixture_cleanup")
    catalog.clear_source(doc_id)


@pytest.mark.parametrize("kill_stage", ["embedding", "extracting", "finalizing"])
def test_worker_death_and_partial_writes_converge(catalog, tmp_path, monkeypatch, kill_stage):
    import boto3
    from botocore.config import Config
    import chromadb
    from chromadb.config import Settings as ChromaSettings
    from neo4j import GraphDatabase
    from sqlalchemy import text

    content = b"alpha evidence from a synthetic document"
    doc_id = admitted(catalog, digest=hashlib.sha256(content).hexdigest())
    source = boto3.client("s3", endpoint_url=os.environ["P0_TEST_S3_ENDPOINT"],
        aws_access_key_id="p0-test-access-key", aws_secret_access_key="p0-disposable-object-password",
        verify=os.environ["P0_TEST_CA_BUNDLE"], config=Config(signature_version="s3v4", s3={"addressing_style": "path"}))
    try:
        source.create_bucket(Bucket="source")
    except source.exceptions.BucketAlreadyOwnedByYou:
        pass
    source.put_object(Bucket="source", Key=f"uploads/{doc_id}", Body=content)
    env = {**os.environ, "INGEST_DATABASE_URL": os.environ["P0_TEST_DATABASE_URL"],
        "NEON_S3_ENDPOINT": os.environ["P0_TEST_S3_ENDPOINT"], "NEON_S3_BUCKET": "source", "NEON_S3_REGION": "us-east-1",
        "AWS_ACCESS_KEY_ID": "p0-test-access-key", "AWS_SECRET_ACCESS_KEY": "p0-disposable-object-password",
        "AWS_CA_BUNDLE": os.environ["P0_TEST_CA_BUNDLE"], "CHROMA_HOST": "127.0.0.1",
        "CHROMA_PORT": os.environ["P0_TEST_CHROMA_PORT"], "CHROMA_COLLECTION_NAME": "p0_recovery",
        "NEO4J_URI": os.environ["P0_TEST_NEO4J_URI"], "NEO4J_PASSWORD": "p0-disposable-graph-password",
        "CELERY_BROKER_URL": os.environ["P0_TEST_REDIS_URL"], "CELERY_RESULT_BACKEND": os.environ["P0_TEST_REDIS_URL"],
        "OPENAI_API_KEY": "p0-no-provider-calls", "ANONYMIZED_TELEMETRY": "False", "TMPDIR": str(tmp_path),
        "P0_KILL_STAGE": kill_stage, "PYTHONPATH": str(ROOT)}
    command = [sys.executable, str(ROOT / "tests/integration/p0_worker.py"), doc_id]
    killed = subprocess.run(command, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert killed.returncode == 71, killed.stderr
    assert catalog.get_document(doc_id)["state"] == "processing"
    assert doc_id not in str(catalog.completed_document_filter("workspace"))
    with catalog._engine().begin() as connection:
        connection.execute(text("UPDATE ingest_documents SET lease_until=now()-interval '1 second' WHERE doc_id=CAST(:id AS uuid)"), {"id": doc_id})
    assert doc_id in catalog.stale_processing()
    recovered = subprocess.run(command, cwd=tmp_path, env={**env, "P0_KILL_STAGE": ""}, capture_output=True, text=True, timeout=120)
    assert recovered.returncode == 0, recovered.stderr
    assert catalog.get_document(doc_id)["state"] == "done"
    assert source.get_object(Bucket="source", Key=f"uploads/{doc_id}")["Body"].read() == content
    client = chromadb.HttpClient(host="127.0.0.1", port=int(env["CHROMA_PORT"]), settings=ChromaSettings(anonymized_telemetry=False))
    vectors = client.get_collection("p0_recovery").get(where={"document_id": doc_id})
    assert len(vectors["ids"]) == 1
    with GraphDatabase.driver(env["NEO4J_URI"], auth=("neo4j", env["NEO4J_PASSWORD"])) as driver, driver.session() as session:
        assert session.run("MATCH (c:Chunk {document_id:$id}) RETURN count(c) AS count", id=doc_id).single()["count"] == 1
