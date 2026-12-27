"""Exercise failures, acceptance and corpus safety without paid provider calls."""
import json
import hashlib
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from scripts import quality_common, restore_snapshot, run_eval, summarize
from eval.experiment_validation import current_git_revision

TEST_CORPUS = {"source_sha256": {name: hashlib.sha256((quality_common.ROOT / name).read_bytes()).hexdigest()
    for name in ("README.md", "docs/FEATURE_REQUEST.md", "docs/QUICKSTART.md", "docs/API.md",
                 "docs/ARCHITECTURE.md", "docs/kinetic_graph_solution.md")},
    "corpus_sha256": "b" * 64, "audit_sha256": "a" * 64}


def accepted_output(score=0.8, count=20):
    corpus = TEST_CORPUS
    return {
        "schema_version": "kinegraph.regression-gate.v1",
        "ragas_composite_score": score,
        "working_tree_clean": True,
        "candidate_provenance_completeness": 1,
        "run_identity": {"git_revision": current_git_revision(quality_common.ROOT),
            "dataset_sha256": "d" * 64, "reference_audit_sha256": corpus["audit_sha256"],
            "corpus_sha256": corpus["corpus_sha256"], "profile": "hybrid",
            "models": {name: "test-model" for name in ("generation", "grounding_critic", "judge", "embedding")}},
        "cases": [{
            "query": f"Q-{i}",
            "answer": "A",
            "retrieved_chunks": ["C"],
            "citation_contexts": [{"id": "chunk-1", "text": "C"}],
            "ragas_composite_score": score,
            "ragas_failed": False,
        } for i in range(count)],
    }


def corpus_evidence(directory, monkeypatch):
    monkeypatch.setattr(restore_snapshot, "source_manifest", lambda: TEST_CORPUS)
    (directory / "corpus.json").write_text(json.dumps({"status": "passed", **TEST_CORPUS}))


def test_suite_selection_keeps_manual_smoke_offline_and_rejects_shell_inputs():
    assert run_eval.selected_profiles("smoke", "") == ()
    assert run_eval.selected_profiles("nightly", "") == ("hybrid", "vectorless")
    assert run_eval.selected_profiles("full", "hybrid_lexical") == ("hybrid_lexical",)
    with pytest.raises(ValueError):
        run_eval.selected_profiles("nightly", 'hybrid"; touch /tmp/injected; #')
    with pytest.raises(ValueError):
        run_eval.selected_profiles("smoke", "hybrid")


def test_child_failure_is_retained_and_secrets_are_redacted(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sensitive-test-token")
    log = tmp_path / "failed.log"
    row = quality_common.run_command([sys.executable, "-c", "import os; print(os.environ['OPENROUTER_API_KEY']); raise SystemExit(9)"], log, 10)
    assert row["exit_code"] == 9
    assert row["status"] == "failed"
    assert "sensitive-test-token" not in log.read_text()
    assert "[REDACTED]" in log.read_text()


def test_child_timeout_is_nonzero_and_keeps_partial_output(tmp_path):
    log = tmp_path / "timeout.log"
    row = quality_common.run_command([sys.executable, "-u", "-c", "import time; print('started'); time.sleep(10)"], log, 0.2)
    assert row["exit_code"] == 124
    assert "started" in log.read_text()
    assert "TIMEOUT" in log.read_text()


@pytest.mark.parametrize("score", [float("nan"), float("inf"), True, 0.331, 1.1, "0.9"])
def test_quality_gate_rejects_invalid_or_low_scores(score, tmp_path):
    (tmp_path / "run_output.json").write_text(json.dumps(accepted_output(score)))
    assert run_eval.quality_error(tmp_path, 0.75)


def test_quality_gate_requires_complete_output_and_accepts_passing_score(tmp_path):
    assert run_eval.quality_error(tmp_path, 0.75)
    path = tmp_path / "run_output.json"
    path.write_text(json.dumps(accepted_output(count=19)))
    assert "20" in run_eval.quality_error(tmp_path, 0.75)
    path.write_text(json.dumps(accepted_output()))
    assert run_eval.quality_error(tmp_path, 0.75) is None


def test_quality_gate_rejects_dirty_tree_or_missing_provenance(tmp_path):
    payload = accepted_output()
    payload["working_tree_clean"] = False
    (tmp_path / "run_output.json").write_text(json.dumps(payload))
    assert "clean working tree" in run_eval.quality_error(tmp_path, 0.75)
    payload["working_tree_clean"] = True
    payload["candidate_provenance_completeness"] = 0.0
    (tmp_path / "run_output.json").write_text(json.dumps(payload))
    assert "provenance" in run_eval.quality_error(tmp_path, 0.75)


@pytest.mark.parametrize("failure", ["citation", "ragas", "identity", "duplicate", "context"])
def test_release_quality_gate_rejects_false_acceptance(failure, tmp_path):
    payload = accepted_output()
    if failure == "citation":
        payload["cases"][0]["answer"] = "Unsupported [unknown-chunk]."
    elif failure == "ragas":
        payload["cases"][0]["ragas_failed"] = True
    elif failure == "identity":
        payload["run_identity"]["corpus_sha256"] = "unknown"
    elif failure == "duplicate":
        payload["cases"][1]["query"] = payload["cases"][0]["query"]
    else:
        payload["cases"][0]["citation_contexts"] = ["missing identity"]
    (tmp_path / "run_output.json").write_text(json.dumps(payload))
    assert run_eval.quality_error(tmp_path, 0.75)


def test_profile_runner_refuses_unverified_corpus_before_paid_calls(monkeypatch, tmp_path):
    child = MagicMock()
    monkeypatch.setattr(run_eval, "run_command", child)
    assert run_eval.main(["--suite", "nightly", "--slice", "hybrid", "--results", str(tmp_path)]) == 1
    child.assert_not_called()


def test_quality_gate_rejects_a_different_release_revision(tmp_path):
    (tmp_path / "run_output.json").write_text(json.dumps(accepted_output()))
    assert "does not match" in run_eval.quality_error(tmp_path, 0.75, {"git_revision": "0" * 40})


def test_profile_runner_continues_after_failure_and_returns_nonzero(monkeypatch, tmp_path):
    corpus_evidence(tmp_path, monkeypatch)
    calls = []
    def child(command, log, timeout):
        calls.append(command)
        return {"exit_code": 1, "status": "failed", "log": str(log)}
    monkeypatch.setattr(run_eval, "run_command", child)
    assert run_eval.main(["--suite", "full", "--results", str(tmp_path)]) == 1
    rows = json.loads((tmp_path / "eval.json").read_text())["runs"]
    assert len(rows) == len(calls) == 4
    assert "--enable-adaptive-routing" in calls[-1]
    assert all(row["status"] == "failed" for row in rows)


def test_zero_exit_without_evaluation_artifact_still_fails(monkeypatch, tmp_path):
    corpus_evidence(tmp_path, monkeypatch)
    monkeypatch.setattr(run_eval, "run_command", lambda command, log, timeout: {"exit_code": 0, "status": "passed", "log": str(log)})
    assert run_eval.main(["--suite", "nightly", "--slice", "hybrid", "--results", str(tmp_path)]) == 1
    row = json.loads((tmp_path / "eval.json").read_text())["runs"][0]
    assert "missing" in row["error"]


def test_passing_complete_artifact_is_accepted_but_never_reused(monkeypatch, tmp_path):
    corpus_evidence(tmp_path, monkeypatch)
    def child(command, log, timeout):
        (log.parent / "run_output.json").write_text(json.dumps(accepted_output()))
        return {"exit_code": 0, "status": "passed", "log": str(log)}
    monkeypatch.setattr(run_eval, "run_command", child)
    args = ["--suite", "nightly", "--slice", "hybrid", "--results", str(tmp_path)]
    assert run_eval.main(args) == 0
    assert run_eval.main(args) == 1
    assert "stale" in json.loads((tmp_path / "eval.json").read_text())["runs"][0]["error"]


def test_corpus_plan_pins_six_source_files_not_expected_answers(tmp_path):
    (tmp_path / "eval").mkdir()
    sources = []
    for number in range(6):
        name = "README.md" if number == 0 else f"source-{number}.md"
        (tmp_path / name).write_text(f"Audited source {number}")
        sources.append({"source_path": name, "source_sha256": hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()})
    (tmp_path / "eval/kinegraph_benchmark_v1.audit.json").write_text(json.dumps({
        "accepted_for_evaluation": True, "rows": [{"source_evidence": sources}]}))
    manifest = restore_snapshot.source_manifest(tmp_path)
    assert len(manifest["source_sha256"]) == 6
    assert "README.md" in manifest["source_sha256"]
    assert len(manifest["corpus_sha256"]) == 64
    assert "audited_reference" not in json.dumps(manifest)


def test_corpus_plan_rejects_changed_or_escaping_source(tmp_path):
    (tmp_path / "eval").mkdir()
    audit = {"accepted_for_evaluation": True, "rows": [{"source_evidence": [{"source_path": "../outside.md", "source_sha256": "wrong"}]}]}
    path = tmp_path / "eval/kinegraph_benchmark_v1.audit.json"
    path.write_text(json.dumps(audit))
    with pytest.raises(ValueError, match="unsafe"):
        restore_snapshot.source_manifest(tmp_path)
    (tmp_path / "source.md").write_text("changed")
    audit["rows"][0]["source_evidence"][0]["source_path"] = "source.md"
    path.write_text(json.dumps(audit))
    with pytest.raises(ValueError, match="hash mismatch"):
        restore_snapshot.source_manifest(tmp_path)


def test_corpus_rebuild_requires_explicit_local_opt_in(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert restore_snapshot.main(["--results", str(tmp_path)]) == 1
    assert "no database was modified" in json.loads((tmp_path / "restore.json").read_text())["error"]


@pytest.mark.parametrize("existing_nodes,cache_succeeds", [(1, True), (0, False), (0, True)])
def test_rebuild_guards_existing_graph_and_requires_lexical_cache(monkeypatch, tmp_path, existing_nodes, cache_succeeds):
    ingester = MagicMock()
    ingester.neo4j_driver.session.return_value.__enter__.return_value.run.return_value.single.return_value = {"count": existing_nodes}
    ingester.chroma_service.get_or_create_collection.return_value.count.return_value = 0
    ingester.ingest_file.return_value = {"status": "success", "document_id": "test-doc"}
    record = SimpleNamespace(text="source text", chunk_id="chunk", to_metadata=lambda: {})
    ingester.build_chunks.return_value = [record]
    cache = MagicMock(chunks_dir=tmp_path, docs_dir=tmp_path)
    cache.save_document_chunks.return_value = cache_succeeds
    monkeypatch.setattr("backend.graph_ingestion.ingest.IdempotentGraphIngester", lambda: ingester)
    monkeypatch.setattr("backend.services.vectorless_service.VectorlessService", lambda: cache)
    manifest = TEST_CORPUS
    monkeypatch.setattr("eval.benchmark_reference_audit.validate_reference_audit", MagicMock())
    if existing_nodes:
        with pytest.raises(ValueError, match="empty disposable"):
            restore_snapshot.rebuild(manifest)
        ingester.ingest_file.assert_not_called()
    elif not cache_succeeds:
        with pytest.raises(ValueError, match="lexical cache write failed"):
            restore_snapshot.rebuild(manifest)
    else:
        assert len(restore_snapshot.rebuild(manifest)) == 6
        assert cache.save_document_chunks.call_count == 6
    ingester.close.assert_called_once()
    ingester.chroma_service.close.assert_called_once()


def test_summary_includes_setup_failures_invalid_json_and_escapes_details(tmp_path):
    assert "No results were produced" in summarize.summarize(tmp_path)
    (tmp_path / "restore.json").write_text(json.dumps({"status": "failed", "error": "bad | <script>\nboom"}))
    report = summarize.summarize(tmp_path)
    assert "failed" in report
    assert "\\|" in report and "<script>" not in report
    (tmp_path / "eval.json").write_text("{")
    assert "Invalid result" in summarize.summarize(tmp_path)


@pytest.mark.parametrize("dedicated", [True, False])
def test_embedding_credentials_keep_generation_key_separate(dedicated):
    from backend.services.chroma_service import ChromaService
    config = SimpleNamespace(OPENAI_API_KEY="sk-or-generation-key", EMBEDDING_API_KEY="embedding-only-key" if dedicated else None,
        EMBEDDING_BASE_URL=None, EMBEDDING_MODEL="text-embedding-ada-002", CHROMA_HOST="localhost", CHROMA_PORT=8001, CHROMA_COLLECTION_NAME="kg_nodes")
    with patch("backend.services.chroma_service.settings", config), patch("backend.services.chroma_service.chromadb.HttpClient"), patch("backend.services.chroma_service.OpenAIEmbeddings") as embeddings:
        ChromaService()
    kwargs = embeddings.call_args.kwargs
    assert kwargs["openai_api_key"] == ("embedding-only-key" if dedicated else "sk-or-generation-key")
    assert kwargs.get("base_url") == (None if dedicated else "https://openrouter.ai/api/v1")
