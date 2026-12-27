"""Encrypted cold backups; restore only into a fresh Compose project and database."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
import tempfile
from datetime import datetime, timezone

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

ROOT = Path(__file__).resolve().parents[1]
VOLUMES = ("chroma_data", "neo4j_data", "redis_data", "document_cache", "caddy_data", "caddy_config")
SERVICES = ("caddy", "oauth2-proxy", "app", "worker-ingest", "worker-control", "beat", "redis", "chroma", "neo4j")
MAGIC = b"KINEGRAPH-BACKUP1"


def run(command: list[str]) -> str:
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError("Backup command failed; check service availability and destination permissions")
    return result.stdout.strip()


def encryption_key() -> bytes:
    try:
        key = base64.b64decode(os.environ["BACKUP_ENCRYPTION_KEY"], validate=True)
    except (KeyError, ValueError) as error:
        raise ValueError("Set BACKUP_ENCRYPTION_KEY to a base64-encoded 32-byte key") from error
    if len(key) != 32:
        raise ValueError("BACKUP_ENCRYPTION_KEY must decode to 32 bytes")
    return key


def crypt(source: Path, target: Path, key: bytes, *, decrypt: bool = False) -> None:
    """Stream AES-256-GCM; authenticate before any archive extraction."""
    with source.open("rb") as reader, target.open("xb") as writer:
        os.chmod(target, 0o600)
        if decrypt:
            if reader.read(len(MAGIC)) != MAGIC:
                raise ValueError("Invalid backup format")
            nonce = reader.read(12)
            length = source.stat().st_size - len(MAGIC) - 12 - 16
            if length < 0:
                raise ValueError("Truncated backup")
            reader.seek(-16, os.SEEK_END)
            tag = reader.read(16)
            reader.seek(len(MAGIC) + 12)
            cipher = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
        else:
            nonce = os.urandom(12)
            writer.write(MAGIC + nonce)
            length = source.stat().st_size
            cipher = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
        cipher.authenticate_additional_data(MAGIC)
        while length:
            data = reader.read(min(length, 1024 * 1024))
            if not data:
                raise ValueError("Truncated backup")
            writer.write(cipher.update(data))
            length -= len(data)
        writer.write(cipher.finalize())
        if not decrypt:
            writer.write(cipher.tag)


def checksum(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def extract(archive: Path, directory: Path) -> None:
    with tarfile.open(archive) as source:
        for member in source.getmembers():
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts or not (member.isfile() or member.isdir()):
                raise ValueError("Unsafe backup archive member")
        source.extractall(directory, filter="data")


def source_hashes() -> dict[str, str]:
    return {str(path.relative_to(ROOT)): checksum(path)
            for folder in ("backend", "scripts", "infra") for path in sorted((ROOT / folder).rglob("*"))
            if path.is_file() and path.suffix in {".py", ".yml", ".yaml"}}


def execute(args) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", args.project):
        raise ValueError("Invalid Compose project name")
    key = encryption_key()
    compose = ["docker", "compose", "--env-file", str(args.env_file.resolve()),
               "-f", str(args.compose_file.resolve()), "-p", args.project]
    config = json.loads(run([*compose, "config", "--format", "json"]))
    volumes = {name: config["volumes"][name]["name"] for name in VOLUMES}
    helper_image = config["services"]["redis"]["image"]
    if args.archive.exists() and args.operation == "backup":
        raise ValueError("Refusing to overwrite an existing backup")
    with tempfile.TemporaryDirectory(prefix="kinegraph-backup-") as scratch:
        scratch = Path(scratch)
        content = scratch / "content"
        content.mkdir()
        if args.operation == "restore":
            crypt(args.archive, scratch / "bundle.tar.gz", key, decrypt=True)
            extract(scratch / "bundle.tar.gz", content)
            manifest = json.loads((content / "manifest.json").read_text())
            if manifest.get("schema") != "kinegraph.cold-backup.v1" or manifest.get("source_sha256") != source_hashes():
                raise ValueError("Restore requires the application's exact backed-up source files")
            files = {str(path.relative_to(content)): checksum(path) for path in content.rglob("*")
                     if path.is_file() and path.name != "manifest.json"}
            if files != manifest["files"]:
                raise ValueError("Backup file checksum mismatch")
            for name, image_id in manifest["store_images"].items():
                actual = run(["docker", "image", "inspect", config["services"][name]["image"], "--format", "{{.Id}}"])
                if actual != image_id:
                    raise ValueError("Pull the exact backed-up store images before restoring")
            if run([*compose, "ps", "--all", "--quiet"]):
                raise ValueError("Restore requires a fresh Compose project without containers")
            existing = set(run(["docker", "volume", "ls", "--format", "{{.Name}}"]).splitlines())
            if existing.intersection(volumes.values()):
                raise ValueError("Refusing to overwrite existing Docker volumes")
            # Validate all inner archives before creating any destination state.
            for name in VOLUMES:
                with tarfile.open(content / f"{name}.tar.gz") as archive:
                    for member in archive.getmembers():
                        if PurePosixPath(member.name).is_absolute() or ".." in PurePosixPath(member.name).parts or not (member.isfile() or member.isdir()):
                            raise ValueError("Unsafe volume archive member")
            for name, volume in volumes.items():
                run(["docker", "volume", "create", "--label", f"com.docker.compose.project={args.project}",
                     "--label", f"com.docker.compose.volume={name}", volume])
            run([*compose, "run", "--rm", "--no-deps", "-T", "--user", f"{os.getuid()}:{os.getgid()}",
                 "-v", f"{content}:/backup:ro", "app", "python", "-m", "scripts.ingest_snapshot", "restore", "/backup/ingestion"])
            for name, volume in volumes.items():
                run(["docker", "run", "--rm", "--network", "none", "--read-only",
                     "-v", f"{volume}:/data", "-v", f"{content}:/backup:ro", "--entrypoint", "tar",
                     helper_image, "-xzf", f"/backup/{name}.tar.gz", "-C", "/data"])
            print("Restore completed. Services remain stopped; verify readiness and recovery before opening traffic.")
            return

        for name, volume in volumes.items():
            details = json.loads(run(["docker", "volume", "inspect", volume]))[0]
            labels = details.get("Labels") or {}
            if labels.get("com.docker.compose.project") != args.project or labels.get("com.docker.compose.volume") != name:
                raise ValueError("Backup volume ownership does not match this project")
        managed = [name for name in SERVICES if name in config["services"]]
        running = [name for name in run([*compose, "ps", "--status", "running", "--services"]).splitlines()
                   if name in managed]
        # Stop gracefully: no API admission, worker writes, reconciliation or store writes during the snapshot.
        try:
            run([*compose, "stop", "--timeout", "120", *managed])
            run([*compose, "run", "--rm", "--no-deps", "-T", "--user", f"{os.getuid()}:{os.getgid()}",
                 "-v", f"{content}:/backup", "app", "python", "-m", "scripts.ingest_snapshot", "backup", "/backup/ingestion"])
            for name, volume in volumes.items():
                run(["docker", "run", "--rm", "--network", "none", "--read-only",
                     "-v", f"{volume}:/data:ro", "-v", f"{content}:/backup", "--entrypoint", "tar",
                     helper_image, "-czf", f"/backup/{name}.tar.gz", "-C", "/data", "."])
            manifest = {"schema": "kinegraph.cold-backup.v1", "created_at": datetime.now(timezone.utc).isoformat(),
                        "source_sha256": source_hashes(),
                        "store_images": {name: run(["docker", "inspect", run([*compose, "ps", "--all", "--quiet", name]),
                                                     "--format", "{{.Image}}"])
                                         for name in ("redis", "chroma", "neo4j")},
                        "images": {name: service.get("image") for name, service in config["services"].items()},
                        "files": {str(path.relative_to(content)): checksum(path) for path in content.rglob("*") if path.is_file()}}
            (content / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
            with tarfile.open(scratch / "bundle.tar.gz", "w:gz") as archive:
                for path in sorted(content.iterdir()):
                    archive.add(path, arcname=path.name)
            crypt(scratch / "bundle.tar.gz", args.archive, key)
        finally:
            if running:
                run([*compose, "start", *running])
        print("Encrypted backup completed. Copy it off-host and verify a restore before relying on it.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["backup", "restore"])
    parser.add_argument("--project", required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--compose-file", type=Path, default=ROOT / "infra/docker-compose.prod.yml")
    args = parser.parse_args(argv)
    try:
        execute(args)
    except Exception as error:
        reason = str(error) if isinstance(error, (ValueError, RuntimeError)) else type(error).__name__
        print(f"{args.operation.capitalize()} failed: {reason}. Inspect destination state before retrying.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
