import base64
import io
import json
from pathlib import Path
import tarfile
from types import SimpleNamespace
from unittest.mock import MagicMock

from cryptography.exceptions import InvalidTag
import pytest

from scripts import backup_restore as backup


def test_encrypted_backup_roundtrip_and_tamper_detection(tmp_path):
    source, encrypted, restored = [tmp_path / name for name in ("source", "encrypted", "restored")]
    source.write_bytes(b"sensitive source contents\n" * 70000)
    key = b"k" * 32
    backup.crypt(source, encrypted, key)
    assert b"sensitive source contents" not in encrypted.read_bytes()
    assert encrypted.stat().st_mode & 0o777 == 0o600
    backup.crypt(encrypted, restored, key, decrypt=True)
    assert restored.read_bytes() == source.read_bytes()
    damaged = bytearray(encrypted.read_bytes())
    damaged[50] ^= 1
    encrypted.write_bytes(damaged)
    with pytest.raises(InvalidTag):
        backup.crypt(encrypted, tmp_path / "tampered-output", key, decrypt=True)


@pytest.mark.parametrize("key", ["", "invalid base64", base64.b64encode(b"short").decode()])
def test_key_validation_does_not_echo_secret(key, monkeypatch):
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", key)
    with pytest.raises(ValueError, match="BACKUP_ENCRYPTION_KEY"):
        backup.encryption_key()


@pytest.mark.parametrize("name,kind", [("../escape", "file"), ("/absolute", "file"), ("link", "symlink")])
def test_restore_rejects_escaping_paths_and_links(tmp_path, name, kind):
    archive = tmp_path / "unsafe.tar.gz"
    with tarfile.open(archive, "w:gz") as target:
        item = tarfile.TarInfo(name)
        if kind == "symlink":
            item.type, item.linkname = tarfile.SYMTYPE, "/etc"
        target.addfile(item, io.BytesIO())
    with pytest.raises(ValueError, match="Unsafe"):
        backup.extract(archive, tmp_path / "output")


def test_backup_restarts_only_previously_running_services_after_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", base64.b64encode(b"k" * 32).decode())
    volumes = {name: {"name": f"pilot_{name}"} for name in backup.VOLUMES}
    calls = []
    def command(args):
        calls.append(args)
        if "config" in args:
            return json.dumps({"volumes": volumes, "services": {"redis": {"image": "redis:7-alpine"}, "app": {}}})
        if args[:3] == ["docker", "volume", "inspect"]:
            return json.dumps([{"Labels": {"com.docker.compose.project": "pilot",
                "com.docker.compose.volume": args[-1].removeprefix("pilot_")}}])
        if "ps" in args:
            return "app\nredis"
        if "run" in args:
            raise RuntimeError("injected snapshot failure")
        return ""
    monkeypatch.setattr(backup, "run", command)
    args = SimpleNamespace(project="pilot", env_file=tmp_path / ".env", compose_file=tmp_path / "compose.yml",
                           archive=tmp_path / "backup.enc", operation="backup")
    with pytest.raises(RuntimeError):
        backup.execute(args)
    assert calls[-1][-3:] == ["start", "app", "redis"]
    assert not args.archive.exists()
