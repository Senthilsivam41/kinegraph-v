# Scheduled KineGraph quality checks

`.github/workflows/kinegraph-quality.yml` runs offline smoke checks on pull
requests and a nightly live evaluation at `20:30 UTC` (02:00 IST the following
day). GitHub schedules can be delayed and only activate once the workflow is
on the repository's default branch. Manual dispatch offers:

| Suite | Checks |
|---|---|
| `smoke` | All deterministic Python tests, browser-client unit tests, real DeepEval imports; no provider credentials |
| `nightly` | All smoke checks, corpus rebuild, Hybrid and Vectorless profiles |
| `full` | All smoke checks, corpus rebuild, Hybrid, Hybrid+lexical, Vectorless and adaptive Hybrid profiles |

`slice` is optional and selects one exact profile within the chosen suite.
For example, `full` with `hybrid_lexical` runs only that live profile after
smoke checks. Manual `smoke` skips the evaluation job entirely. Inputs are
passed through environment variables and validated; they are never shell code.

## Repository secrets

Set these in GitHub **Settings → Secrets and variables → Actions**:

- `OPENROUTER_API_KEY`: generation and RAGAS judge access.
- `EMBEDDING_API_KEY`: OpenAI embedding access, kept separate from generation.
- `NEO4J_TEST_PASSWORD`: a CI-only password of at least 16 characters for the
  disposable Neo4j service. Do not use a production database credential.
- `SLACK_WEBHOOK`: optional incoming webhook for scheduled failures.
- `LANGSMITH_API_KEY`: optional; tracing remains disabled by default.

Scheduled/manual live suites incur ingestion, embedding, generation and judge
charges. Pull-request jobs receive inert settings placeholders and no provider
secrets. Slack alerts include the failed Actions run URL and cover failures in
either the smoke or evaluation job. No Slack message is sent during local tests.

## Corpus and acceptance

`scripts/restore_snapshot.py` rebuilds rather than downloads a snapshot. It
validates the accepted benchmark reference audit, loads its six SHA-256-pinned
Markdown source files, and uses the existing idempotent graph ingestion path.
It also writes the local lexical cache for Vectorless queries. Expected answers
are not ingested. Corpus/file/audit hashes and ingestion outcomes are retained.

Evaluation uses new containers from `infra/docker-compose.ci.yml`, with no
production connections or reused database volumes. Both graph and vector
stores must be empty; the restore command does not delete existing data.
`--allow-local` is required to rebuild outside GitHub Actions, and must only be
used with disposable test stores. Inspect the corpus without services or paid
calls with:

```bash
python scripts/restore_snapshot.py --plan-only
```

`requirements-ci.txt` constrains Chroma to the server's `0.5.20` version and
NumPy to 1.x. CPU-only PyTorch avoids GPU downloads on hosted runners.
The evaluation job caches the judge embedding model and reranker locally.
`EMBEDDING_MODEL` defaults to `text-embedding-ada-002`;
`EMBEDDING_BASE_URL` can select another compatible embedding endpoint. Existing
generation-key fallback remains available when `EMBEDDING_API_KEY` is unset.

The canonical RAGAS evaluator retains its reference, profile, provenance and
all-rows-success gates. The workflow runner additionally requires an accepted
20-case artifact with a finite composite score of at least `0.75`. It never
changes the accepted baseline or loosens a threshold. Failures in one profile
do not prevent the other selected profiles from being attempted. Each profile
has a 20-minute timeout; corpus rebuild has a 30-minute timeout and the overall
evaluation job has a two-hour limit.

Before paid calls, the runner requires a successful `corpus.json` from the
audited rebuild matching the current pinned sources. Output must identify its
revision, dataset, corpus, audit, models and profile, and every case must pass
deterministic citation membership. The checked-in reference audit is currently
blocked pending review of `eval/drafts/production-p0-reference-audit.json`;
a passing offline smoke suite does not imply a passing live quality gate.

## Failure evidence

Each job adds a Markdown summary and uploads `results/`, even on failure, for
14 days. Artifacts include installation/service logs, pytest JUnit, subprocess
tracebacks, corpus identity, profile exit codes and available evaluation output.
Provider secrets are redacted from runner logs and JSON. A missing evaluation
artifact or timeout fails the job. If setup fails before results exist, the
summary explicitly reports incomplete setup. Service containers are removed
after the run.

Run the offline checks locally in the installed environment:

```bash
PYTHONPATH=. python scripts/run_eval.py --suite smoke
python scripts/summarize.py results/
```

Local unit/contract checks do not prove GitHub scheduling, secret availability,
fresh Linux installation, or live provider/corpus compatibility. Verify a
manual `smoke` run and then a single live profile after the workflow is merged
and the required repository secrets are configured.
