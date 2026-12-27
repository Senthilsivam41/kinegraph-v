"""Run offline smoke checks or fixed, fail-closed RAGAS profile suites."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.quality_common import ROOT, run_command, write_json

PROFILES = ("hybrid", "hybrid_lexical", "vectorless", "adaptive_hybrid")
SUITES = {"nightly": ("hybrid", "vectorless"), "full": PROFILES}


def selected_profiles(suite: str, slice_name: str) -> tuple[str, ...]:
    if suite == "smoke":
        if slice_name:
            raise ValueError("smoke does not accept a profile slice")
        return ()
    if suite not in SUITES:
        raise ValueError(f"Unknown suite: {suite}")
    if slice_name:
        if slice_name not in SUITES[suite]:
            raise ValueError(f"Slice must be one of {', '.join(SUITES[suite])}")
        return (slice_name,)
    return SUITES[suite]


def quality_error(directory: Path, floor: float, expected_identity: dict | None = None) -> str | None:
    """A zero process exit alone is insufficient acceptance evidence."""
    try:
        output = json.loads((directory / "run_output.json").read_text())
        score = output["ragas_composite_score"]
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            return "composite score must be finite and numeric"
        if not floor <= score <= 1:
            return f"composite score {score} is below floor {floor} or outside [0, 1]"
        cases = output.get("cases")
        if not isinstance(cases, list) or len(cases) != 20 or any(not isinstance(case, dict) for case in cases):
            return "expected exactly 20 accepted benchmark cases"
        if output.get("working_tree_clean") is not True:
            return "accepted run must come from a clean working tree"
        if output.get("candidate_provenance_completeness") != 1:
            return "candidate provenance is incomplete"
        if any(not isinstance(case.get("citation_contexts"), list) for case in cases):
            return "accepted cases must retain citation identities"
        from eval.regression_gate import citation_membership_ok, load_current_run

        load_current_run(directory / "run_output.json")
        if any(case.get("ragas_failed") is not False for case in cases):
            return "all benchmark cases must have successful RAGAS evaluation"
        if len({case["query"] for case in cases}) != 20:
            return "benchmark cases must have unique questions"
        for case in cases:
            contexts = case["citation_contexts"]
            if any(not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]
                   or not isinstance(item.get("text"), str) for item in contexts):
                return "citation context identities are invalid"
            if not citation_membership_ok(case["answer"], contexts):
                return "answer cites a chunk outside its retrieved evidence"
        identity = output.get("run_identity") or {}
        if not isinstance(identity, dict) or not isinstance(identity.get("models"), dict):
            return "run identity and model identities are required"
        for name, length in (("git_revision", 40), ("dataset_sha256", 64),
                             ("reference_audit_sha256", 64), ("corpus_sha256", 64)):
            if not re.fullmatch(r"[0-9a-f]{" + str(length) + "}", str(identity.get(name, ""))):
                return f"missing or invalid run identity: {name}"
        if identity.get("profile") not in PROFILES or any(
            not identity.get("models", {}).get(name) for name in ("generation", "grounding_critic", "judge", "embedding")
        ):
            return "run must identify its profile and all models"
        if expected_identity and any(identity.get(name) != value for name, value in expected_identity.items()):
            return "evaluation identity does not match the requested revision, profile or corpus"
    except (OSError, ValueError, KeyError, TypeError) as error:
        return f"accepted run output missing or invalid: {error}"
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("smoke", "nightly", "full"), default="nightly")
    parser.add_argument("--slice", default="", help="One exact profile name within the selected suite")
    parser.add_argument("--results", type=Path, default=Path("results"))
    args = parser.parse_args(argv)
    try:
        profiles = selected_profiles(args.suite, args.slice)
    except ValueError as error:
        parser.error(str(error))
    results = args.results.resolve()
    results.mkdir(parents=True, exist_ok=True)
    rows = []
    if args.suite == "smoke":
        commands = [
            ("python", [sys.executable, "-m", "pytest", "-m", "smoke", "-q", "-ra", f"--junitxml={results / 'pytest.xml'}"]),
            ("browser-client", ["node", "--test", "tests/hr_policy_web.test.mjs"]),
            ("deepeval-import", [sys.executable, "-c", "from regression_gate import _deepeval; _deepeval(); print('DeepEval imports passed')"]),
        ]
        for name, command in commands:
            rows.append({"name": name, **run_command(command, results / f"{name}.log", 600)})
            write_json(results / "smoke.json", {"suite": "smoke", "runs": rows})
    else:
        model = os.getenv("LLM_MODEL", "qwen/qwen3.6-27b")
        from scripts.restore_snapshot import source_manifest
        from eval.experiment_validation import current_git_revision

        try:
            corpus = json.loads((results / "corpus.json").read_text())
            expected = source_manifest()
            if corpus.get("status") != "passed" or any(corpus.get(key) != value for key, value in expected.items()):
                raise ValueError("corpus rebuild evidence does not match the audited sources")
        except (OSError, ValueError, TypeError) as error:
            write_json(results / "eval.json", {"suite": args.suite, "runs": [
                {"name": "corpus-preflight", "status": "failed", "error": str(error)}]})
            return 1
        for profile in profiles:
            directory = results / profile
            directory.mkdir(exist_ok=True)
            if any(directory.iterdir()):
                rows.append({"name": profile, "exit_code": 1, "status": "failed", "log": str(directory),
                             "error": "profile output directory is not empty; refusing stale evaluation artifacts"})
                write_json(results / "eval.json", {"suite": args.suite, "slice": args.slice, "runs": rows})
                continue
            command = [sys.executable, "eval/ragas_evaluator.py", "--profile", profile,
                       "--concurrency", "1", "--run-label", "quality", "--output-dir", str(directory),
                       "--regression-run-output", str(directory / "run_output.json"),
                       "--generation-model", model, "--judge-model", model, "--judge-provider", "openrouter"]
            command.extend(["--corpus-sha256", expected["corpus_sha256"]])
            if profile == "adaptive_hybrid":
                command.append("--enable-adaptive-routing")
            row = {"name": profile, **run_command(command, directory / "output.log", 1200)}
            if row["exit_code"] == 0:
                error = quality_error(directory, 0.75, {
                    "git_revision": current_git_revision(ROOT), "profile": profile,
                    "corpus_sha256": expected["corpus_sha256"], "reference_audit_sha256": expected["audit_sha256"],
                })
                if error:
                    row.update(status="failed", error=error)
            rows.append(row)
            write_json(results / "eval.json", {"suite": args.suite, "slice": args.slice, "runs": rows})
    for row in rows:
        print(f"{row['name']}: {row['status']} (exit {row['exit_code']}); {row['log']}")
    return int(any(row["status"] != "passed" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
