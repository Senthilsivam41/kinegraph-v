"""Export/restore ingestion tables and retained sources while the stack is stopped."""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url
from uuid import UUID

TABLES = ("ingest_documents", "ingest_stages", "ingest_outbox", "decision_events", "decision_outbox", "leave_amendments", "deleted_decision_evidence")


def source_path(directory: Path, item: dict) -> Path:
    doc_id = str(UUID(item["doc_id"]))
    if item["key"] != f"uploads/{doc_id}" or not re.fullmatch(r"[0-9a-f]{64}", item["digest"]):
        raise ValueError("Invalid source identity in backup")
    return directory / f"source-{doc_id}"


def connect():
    url = os.environ.get("INGEST_MIGRATION_DATABASE_URL")
    if not url or "-pooler" in (make_url(url).host or ""):
        raise ValueError("A direct INGEST_MIGRATION_DATABASE_URL is required")
    return psycopg.connect(make_url(url).set(drivername="postgresql").render_as_string(hide_password=False))


def snapshot(directory: Path, *, restore: bool = False) -> None:
    from backend.ingestion import objects
    from backend.ingestion.migrations import MIGRATIONS, migrate

    if restore:
        manifest = json.loads((directory / "ingestion.json").read_text())
        if manifest["versions"] != [version for version, _ in MIGRATIONS]:
            raise ValueError("Backup schema does not match this application revision")
        migrate()
    else:
        directory.mkdir(mode=0o700)
        manifest = {"versions": [], "columns": {}, "sources": []}

    with connect() as connection, connection.cursor() as cursor:
        if not restore:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            cursor.execute("SELECT version FROM ingest_schema_migrations ORDER BY version")
            manifest["versions"] = [row[0] for row in cursor]
            if manifest["versions"] != [version for version, _ in MIGRATIONS]:
                raise ValueError("Migrate before taking a backup")
        for table in TABLES:
            cursor.execute(sql.SQL("SELECT * FROM {} LIMIT 0").format(sql.Identifier(table)))
            columns = [column.name for column in cursor.description]
            if restore:
                if columns != manifest["columns"][table]:
                    raise ValueError("Backup table columns differ")
                cursor.execute(sql.SQL("SELECT EXISTS(SELECT 1 FROM {})").format(sql.Identifier(table)))
                if cursor.fetchone()[0]:
                    raise ValueError("Restore requires empty ingestion tables")
            else:
                manifest["columns"][table] = columns
                command = sql.SQL("COPY {} TO STDOUT").format(sql.Identifier(table))
                with gzip.open(directory / f"{table}.copy.gz", "wb") as target, cursor.copy(command) as copy:
                    for data in copy:
                        target.write(data)

        if restore:
            # Refuse an occupied bucket before any source upload or database insert.
            if objects._client().list_objects_v2(Bucket=objects.settings.NEON_S3_BUCKET, MaxKeys=1).get("Contents"):
                raise ValueError("Restore requires an empty destination source bucket")
            for item in manifest["sources"]:
                path = source_path(directory, item)
                from hashlib import file_digest

                with path.open("rb") as source:
                    if file_digest(source, "sha256").hexdigest() != item["digest"]:
                        raise ValueError("Source checksum mismatch")
                objects.upload_source(path, item["key"], path.stat().st_size, item["kind"])
            for table in TABLES:
                command = sql.SQL("COPY {} FROM STDIN").format(sql.Identifier(table))
                with gzip.open(directory / f"{table}.copy.gz", "rb") as source, cursor.copy(command) as copy:
                    for data in iter(lambda: source.read(1024 * 1024), b""):
                        copy.write(data)
        else:
            cursor.execute("SELECT doc_id, source_key, content_sha256, kind, state FROM ingest_documents WHERE source_key IS NOT NULL")
            for doc_id, key, digest, kind, state in cursor.fetchall():
                if key != f"uploads/{doc_id}":
                    raise ValueError("Unexpected source object key")
                path = directory / f"source-{doc_id}"
                try:
                    objects.download_source(key, path, digest)
                except Exception as error:
                    code = getattr(error, "response", {}).get("Error", {}).get("Code")
                    if state not in {"uploading", "failed"} or code not in {"NoSuchKey", "404"}:
                        raise
                    continue
                manifest["sources"].append({"doc_id": str(doc_id), "key": key, "digest": digest, "kind": kind})
    if not restore:
        (directory / "ingestion.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["backup", "restore"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        snapshot(args.directory, restore=args.operation == "restore")
    except Exception as error:
        # Driver messages can contain credentials, endpoint URLs or document data.
        raise SystemExit(f"Ingestion {args.operation} failed ({type(error).__name__}); destination must be inspected before retry") from None
