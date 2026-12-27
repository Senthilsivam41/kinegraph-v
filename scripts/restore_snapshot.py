"""Rebuild the audited source corpus in empty, disposable CI databases."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.quality_common import ROOT, redact, run_command, write_json


def source_manifest(root: Path = ROOT) -> dict:
    """Never seed expected answers: use only the audit's hash-pinned files."""
    audit_path = root / "eval/kinegraph_benchmark_v1.audit.json"
    audit = json.loads(audit_path.read_text())
    if audit.get("accepted_for_evaluation") is not True:
        raise ValueError("benchmark reference audit is not accepted")
    sources = {}
    for row in audit["rows"]:
        for evidence in row["source_evidence"]:
            relative = evidence["source_path"]
            path = (root / relative).resolve()
            if not path.is_relative_to(root.resolve()) or path.suffix not in (".md", ".txt"):
                raise ValueError(f"unsafe corpus source: {relative}")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != evidence["source_sha256"]:
                raise ValueError(f"source hash mismatch: {relative}")
            sources[relative] = digest
    if not sources:
        raise ValueError("audit has no source documents")
    identity = hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()
    return {"source_sha256": sources, "corpus_sha256": identity,
            "audit_sha256": hashlib.sha256(audit_path.read_bytes()).hexdigest()}


def rebuild(manifest: dict) -> list[dict]:
    from eval.benchmark_reference_audit import load_reference_audit, validate_reference_audit
    from backend.graph_ingestion.ingest import IdempotentGraphIngester
    from backend.services.vectorless_service import VectorlessService

    dataset = ROOT / "eval/kinegraph_benchmark_v1.csv"
    with dataset.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    validate_reference_audit(rows, load_reference_audit(ROOT / "eval/kinegraph_benchmark_v1.audit.json"), ROOT, dataset).require_accepted()
    ingester = IdempotentGraphIngester()
    try:
        # Guard against accidentally pointing this CI helper at populated stores.
        with ingester.neo4j_driver.session() as session:
            count = session.run("MATCH (n) RETURN count(n) AS count").single()["count"]
        if count or ingester.chroma_service.get_or_create_collection().count():
            raise ValueError("corpus rebuild requires empty disposable Neo4j and Chroma stores")
        cache = VectorlessService()
        if any(cache.chunks_dir.glob("*.json")) or any(cache.docs_dir.glob("*.txt")):
            raise ValueError("corpus rebuild requires an empty local lexical cache")
        restored = []
        for relative in sorted(manifest["source_sha256"]):
            path = ROOT / relative
            result = ingester.ingest_file(str(path), metadata={"source_path": relative, "corpus_sha256": manifest["corpus_sha256"]})
            if result.get("status") != "success":
                raise ValueError(f"ingestion did not complete for {relative}: {result.get('status')}")
            records = ingester.build_chunks(path.read_text(), document_id=result["document_id"])
            saved = cache.save_document_chunks(doc_id=result["document_id"], file_name=relative,
                chunks=[record.text for record in records], metadatas=[record.to_metadata() for record in records],
                ids=[record.chunk_id for record in records])
            if not saved:
                raise ValueError(f"lexical cache write failed for {relative}")
            restored.append({"source": relative, "sha256": manifest["source_sha256"][relative], **result})
        return restored
    finally:
        ingester.close()
        ingester.chroma_service.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--allow-local", action="store_true", help="Explicitly permit empty local test databases")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--results", type=Path, default=Path("results"))
    args = parser.parse_args(argv)
    output = args.results.resolve()
    try:
        if not args.plan_only and os.getenv("GITHUB_ACTIONS") != "true" and not args.allow_local:
            raise ValueError("Use CI disposable services or explicitly pass --allow-local; no database was modified")
        manifest = source_manifest()
        if args.plan_only:
            print(json.dumps(manifest, indent=2))
            return 0
        if args.worker:
            restored = rebuild(manifest)
            write_json(output / "corpus.json", {"status": "passed", **manifest, "documents": restored})
            return 0
        command = [sys.executable, "scripts/restore_snapshot.py", "--worker", "--results", str(output)]
        if args.allow_local:
            command.append("--allow-local")
        run = run_command(command, output / "restore.log", 1800)
        if run["exit_code"] or not (output / "corpus.json").is_file():
            write_json(output / "restore.json", {"status": "failed", **manifest, **run})
            return 1
        return 0
    except Exception as error:
        write_json(output / "restore.json", {"status": "failed", "error": f"{type(error).__name__}: {error}"})
        print(redact(str(error)), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
