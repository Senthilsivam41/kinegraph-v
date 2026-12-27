"""Render quality results as Markdown, including setup failures and no results."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def escape(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").replace("<", "&lt;").replace(">", "&gt;")


def summarize(directory: Path) -> str:
    lines = ["## KineGraph quality results", "", "| Check | Status | Detail |", "|---|---|---|"]
    found = False
    for path in sorted(directory.glob("*.json")):
        if path.name not in {"smoke.json", "eval.json", "corpus.json", "restore.json"}:
            continue
        found = True
        try:
            payload = json.loads(path.read_text())
            rows = payload.get("runs", [payload])
            for row in rows:
                detail = row.get("error", row.get("log", f"{len(row.get('documents', []))} source documents"))
                lines.append(f"| {escape(row.get('name', path.stem))} | {escape(row.get('status', 'unknown'))} | {escape(detail)} |")
        except (ValueError, OSError, TypeError, AttributeError) as error:
            lines.append(f"| {escape(path.name)} | failed | Invalid result: {escape(error)} |")
    if not found:
        lines.append("| Setup | failed / incomplete | No results were produced. Inspect installation and service logs. |")
    lines.extend(["", "Full tracebacks, logs, corpus hashes and available evaluation artifacts are in the workflow artifacts."])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(summarize(parser.parse_args().directory), end="")
