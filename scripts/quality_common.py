"""Standard-library helpers shared by the quality workflow's entry points."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def redact(text: str) -> str:
    for name, value in os.environ.items():
        if value and len(value) >= 8 and any(word in name.upper() for word in ("KEY", "TOKEN", "PASSWORD", "SECRET")):
            text = text.replace(value, "[REDACTED]")
    return text


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(redact(json.dumps(payload, indent=2)) + "\n", encoding="utf-8")


def run_command(command: list[str], log: Path, timeout: int) -> dict:
    """Retain sanitized output and a nonzero result on failure or timeout."""
    started = time.monotonic()
    env = {**os.environ, "PYTHONPATH": str(ROOT), "DEEPEVAL_TELEMETRY_OPT_OUT": "YES"}
    try:
        result = subprocess.run(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=timeout)
        code, output = result.returncode, result.stdout
    except subprocess.TimeoutExpired as error:
        code = 124
        raw = error.stdout or b""
        output = raw.decode(errors="replace") if isinstance(raw, bytes) else raw
        output += f"\nQUALITY RUNNER TIMEOUT after {timeout} seconds\n"
    except OSError as error:
        code, output = 127, f"{type(error).__name__}: {error}\n"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(redact(output), encoding="utf-8")
    return {"exit_code": code, "status": "passed" if code == 0 else "failed",
            "seconds": round(time.monotonic() - started, 2), "log": str(log), "command": command}
