# Shared Evidence Contract and Agent Lens integration

**Status:** Draft for review, `portfolio.evidence.v0.1`, 2026-10-23. This is a proposed producer/consumer contract. No integration, deployment, or portfolio activation is proved by this document.

The first delivery is **Kinegraph → OTel GenAI telemetry → Agent Lens**. Dual Router then implements the same envelope. Each product remains independently runnable; integration uses OTLP and versioned data, without shared databases or cross-repository imports. Agent Synthetix is outside this delivery; changing its weekly portfolio status requires separate activity evidence.

The structural definition is [evidence-v0.1.schema.json](contracts/evidence-v0.1.schema.json). The [Kinegraph](contracts/examples/evidence-kinegraph.json) and [Dual Router](contracts/examples/evidence-dual-router.json) examples are invented **fixtures**, not benchmark results. Runtime semantic checks below are required in addition to JSON Schema validation. Implementation tasks extend [the existing plan](../tasks/plan.md#evidence-contract-and-agent-lens-extension-2026-10-23) and [checklist](../tasks/todo.md#evidence-contract-and-agent-lens-extension).

## Inspected baseline and concrete gaps

These observations come from local source inspection, not a running deployment. Revisions identify the inspected commits; local working changes were also present in Kinegraph and Agent Lens.

| Product / revision | Existing boundary | Gap for this delivery |
| --- | --- | --- |
| Kinegraph `1bdad585fe033801243386f80790e12d8dd84b98` | [Query route](../backend/app/api/routes/query.py), [telemetry](../backend/observability/telemetry.py), [workflow](../backend/core/langgraph_workflow.py) | Query UUID and requested/effective mode exist; root uses `start_span` without making it current. No shared envelope or correlated child stages. LLM usage captures generation, repair, and critic, which does not establish complete model-call accounting. |
| Agent Lens `03d0f1383b786a69913effd9a4882f6fa24acdee` | `services/stream-worker/src/agentlens_worker/{normalizer,assembly,durable}.py`, `packages/contracts/src/agentlens_contracts/models.py` | Normalizes OTLP spans and known GenAI token/model aliases; arbitrary span attributes survive normalization. No shared evidence validation or typed evidence view. Span events are not normalized into this contract. |
| Agent Lens collector / UI, same revision | `infra/otel/{edge-local-config,edge-config,platform-config}.yaml`, `apps/web/app/executions/[traceId]/page.tsx` | Inspected pipelines accept traces; Kinegraph configures trace and metric export together. UI shows execution/scoring summaries, not the proposed evidence fields. |
| Dual Router `22aeaa69cf1e19e8ebb3a8550776d7585ba80e19` | `evals/benchmark_runner.py:BenchmarkResult`, `BenchmarkRunner._execute_task` | Has task/variant, cost, duration, quality, and acceptance results. Missing provider key silently selects simulation; legacy costs default to zero. Adapter must explicitly preserve simulation and missing measurement status. |

Agent Lens source references above resolve relative to the sibling repository `../../agent-observability/agentlens` from this repository root. Its [ADR-003](https://github.com/Senthilsivam41/agentlens/blob/03d0f1383b786a69913effd9a4882f6fa24acdee/docs/adr/003-otlp-openinference-contract.md) requires OTLP/OpenInference, [ADR-005](https://github.com/Senthilsivam41/agentlens/blob/03d0f1383b786a69913effd9a4882f6fa24acdee/docs/adr/005-hash-only-durable-content.md) requires hash-only durable content, and `docs/openinference-attribute-addendum.md` defines identity/run aliases. The existing portfolio `Developer-First-Experience/tasks/todo.md` already covers DFX-06–11 contracts/telemetry; reconcile those tracker items before creating duplicates. Their remote status was not checked here.

## Envelope and ownership

One immutable envelope describes one terminal query or benchmark task execution. A batch benchmark uses a separate `run_id` per task/variant execution. The product adapter builds the envelope; Agent Lens validates and stores it under credential-derived tenant/cluster identity. The shared contract owner is the portfolio maintainer; each product maintains its adapter. Kinegraph holds the draft source pending promotion to a versioned portfolio contract release.

| Field | Required meaning |
| --- | --- |
| `schema_version`, `event_id`, `run_id` | Exact supported schema and UUID identities. Redelivery reuses IDs and payload. A fresh execution gets new IDs. |
| `trace_id`, `root_span_id`, `query_id` | Real OTel IDs for this execution; query ID is nullable outside query workloads. `run_id` is distinct from the OTel trace ID. |
| `producer` | Product, environment, and `execution_kind`: `live`, `simulated`, or `fixture`. Missing credentials never produce an implicit live result. |
| `revision` | Repository URL, full Git commit, dirty flag, and patch digest when dirty. Commit alone cannot identify modified source. |
| `inputs` | Separate dataset and corpus SHA-256 digests; unknown is null. At least one is known for a promotion candidate. |
| `configuration` | SHA-256 of resolved allowlisted settings, plus those settings. Include routing, retrieval/chunk policy, feature flags, model selection, evaluator and pricing policy refs as applicable. Exclude secrets, query text, file names, and private filters. |
| `route` | Requested and effective route and a bounded reason code. Unknown effective route remains null. Model routing and retrieval modes retain product-specific values. |
| `timing`, `outcome` | Nonnegative wall duration in milliseconds, UTC completion time, and `success`, `failure`, or `cancelled`. Successful execution does not imply a quality gate pass. |
| `model_calls` | One record per actual provider attempt, including operation, provider, requested/effective model, token availability, duration, retry index, and cost provenance. Unknown effective model/provider stays null. |
| `quality` | Named measurements with evaluator/version, kind (`proxy`, `deterministic`, `judge`), value/unit, and availability. Citation/grounding checks remain proxies; no conversion to a measured hallucination rate. |
| `provenance` | Completeness, evidence count, and hash/reference of a bounded manifest of evidence IDs/source digests. Reference is an opaque artifact ID, never a local path or signed URL. |
| `recovery` | Policy reference, attempts beyond the initial retrieval, and terminal recovery status. Retrieval recovery and provider retries are separate counts. |
| `gates` | Versioned policy reference, overall verdict, and named required/optional checks with metric refs and numeric thresholds where applicable. Missing or unavailable evidence never becomes pass. |

### Canonicalization, availability, and semantic validity

1. All schema fields are required; explicitly nullable fields carry unknown values. Empty quality/model-call lists mean no reported records, not proof of no calls. A producer unable to identify complete accounting must set `accounting_complete=false`.
2. Hash structured manifests/configuration as UTF-8 JSON with sorted keys, no whitespace, no NaN/Infinity, and no Unicode normalization. Use only integer/string/boolean/null values for resolved configuration. Hash datasets as an ordered manifest of stable case IDs and case-content digests; hash corpora as a manifest sorted by stable document ID containing document-content digest and parser/chunk-policy version. Changing ordering rules requires a policy/version change. Private source content uses tenant-keyed HMAC in manifests; do not export raw private-content hashes that permit guessing.
3. `dirty=true` requires a patch digest covering tracked diffs and an ordered manifest/digest of untracked source/config inputs used by the run, excluding secrets and generated runtime artifacts; `dirty=false` requires null patch digest. Dataset/corpus/config digests must be recomputable under the declared policy. This is reproducibility metadata, not authentication or signing.
4. Usage status `measured` requires both token counts; `missing` requires null counts. Never infer zero from missing metadata. Cost `unknown` requires null USD/pricing reference. Estimated cost requires measured usage and a versioned per-provider/model pricing reference; provider-reported cost requires an auditable billing reference. Report gateway identity separately from effective model; do not infer the upstream provider from an OpenAI-compatible API.
5. Derive execution tokens/cost only from unique `model_calls.call_id` records, once each; never add parent totals to child totals. If any call is missing usage/cost or `accounting_complete=false`, totals are partial/unknown. Never call a partial sum a full execution cost. Enforce unique call IDs and metric/check IDs. Attempts use zero-based `retry_index`; recovery attempts count additional retrieval rounds, not individual subqueries.
6. `available` quality requires a finite numeric value with declared unit; `missing` requires null. Each numeric gate names its measurement and comparator. `pass` requires at least one required check, all required checks passing, live execution, successful outcome, complete accounting/provenance, known dataset or corpus digest, and reproducible revision/configuration. Required `fail` forces overall `fail`; otherwise required `unknown`/`not_applicable`, missing evidence, or a non-live producer prevents pass and yields `unknown`. `not_applicable` overall is reserved for an explicitly non-evaluated policy with no required checks. Fixtures and simulations are always excluded from release promotion.
7. This draft rejects unknown fields and unsupported schema versions. Do not strip fields and claim successful validation. Version every structural change during v0.x; consumers explicitly advertise supported versions. Promote to v1.0 only after producer/consumer compatibility and live acceptance. A semantic-convention upgrade changes the mapping version independently of the evidence schema.

The JSON Schema enforces shape and local value constraints. Digest correctness, call/metric/check uniqueness, finite values, timestamp/trace correspondence, the gate truth table, UTF-8 byte limits, and cross-field completeness require the future semantic validator. Schema-valid fixtures alone do not establish conformance.

## OTel and Agent Lens mapping

Keep existing root `kinegraph.query` and add real current-span context. Retrieval/reranking and model attempts are children in the same trace; use OpenInference `CHAIN`, `RETRIEVER`, and `LLM` kinds where applicable, rather than a separate Agent Lens span taxonomy. Provider call spans use the applicable GenAI operation and model/provider attributes. Do not label the entire retrieval workflow as a single model call.

| Evidence / runtime value | OTLP destination |
| --- | --- |
| Product/version/environment | Resource `service.name`, `service.version`, `deployment.environment.name`; bridge Kinegraph's current `deployment.environment` during migration |
| Agent metadata | Resource `agentlens.agent.name`, `agentlens.agent.id`, `agentlens.agent.version`, `agentlens.framework=langgraph` for Kinegraph (`generic` for the benchmark adapter unless instrumented otherwise) |
| Tenant/cluster | Agent Lens credential/identity gateway stamps `agentlens.tenant_id`, `agentlens.cluster_id`, `agentlens.identity_source`; envelope contains no identity override |
| Execution correlation | `agentlens.run.id` on root and children; retain `kinegraph.query.id` on root, never metric labels |
| Full terminal envelope | Root span string attribute `portfolio.evidence.payload`: compact JSON, max **16 KiB UTF-8**, plus `portfolio.evidence.schema_version`, `portfolio.evidence.event_id`, and `portfolio.evidence.gate_verdict` |
| One provider attempt | Child `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model` where known; `gen_ai.usage.input_tokens` / `gen_ai.usage.output_tokens` only when measured |
| Retry / stage | Per-call `agentlens.retry_count=1` for a retry attempt, `0` for the initial attempt; `portfolio.model.retry_index` preserves the zero-based index. `graph.node.name` holds stage name; link child span ID to `model_calls.call_id`. |
| Failure | OTel ERROR plus bounded `error.type`; sanitized error codes only, no raw exception messages/stack text |

The envelope is on the root span because the inspected Agent Lens normalizer retains attributes but does not ingest span events. The consumer must parse/validate it explicitly before durable storage; generic attribute passthrough is insufficient. Reject mismatched envelope/root IDs, repeated event IDs with different content, unsupported versions, malformed JSON, or duplicate summaries within a tenant/cluster. Distinct tenants may reuse IDs without sharing records. A rejected envelope must not crash ingestion of unrelated spans; store a bounded validation reason and mark that execution's evidence invalid.

Keep root token/retry attributes absent; actual model children own usage and retry increments. Agent Lens currently sums `retry_count` over spans (`services/stream-worker/src/agentlens_worker/features.py`); sending attempt indices there would overcount successive retries. Keep retrieval recovery counts in the evidence envelope. Agent Lens must preserve missing-usage flags instead of interpreting its current default-zero fields as measured zeros. Its execution API and UI must expose evidence status, requested/effective routes, revision/digests, quality type, recovery, and gate verdict separately from Agent Lens's own structural/drift score. Content-free traces may legitimately have structural-only scoring; this does not fail the integration.

Limits are **32 model attempts, 32 quality metrics, 32 gate checks, and 16 KiB for the complete envelope**. Do not silently truncate arrays or JSON. Oversize output emits a bounded invalid-evidence diagnostic and remains ineligible for promotion; it must not turn a working query into an HTTP error. Detailed private evidence stays in the producer's access-controlled artifact store, addressed by an opaque manifest reference.

### Transport, privacy, and outage behavior

- Use OTLP/HTTP protobuf from Kinegraph to a configured local edge collector. Edge → Agent Lens uses its authenticated identity gateway; do not bypass that boundary in shared deployments. Local-demo identity stamping is a separately labelled test mode. No Agent Lens SDK dependency is required in Kinegraph.
- Split signal routing: send traces to Agent Lens and metrics to an explicitly configured metrics sink, or explicitly disable metric export in an integration profile. Pointing the existing combined exporter at a traces-only receiver is not a working configuration.
- Use bounded asynchronous producer export: proposed queue 2,048 spans, batch ≤512, export timeout ≤5 seconds, shutdown flush ≤5 seconds; measure and publish drops/queue pressure. A query never waits for export. Collector outage, queue exhaustion, bad envelopes, and Agent Lens downtime cannot change retrieval output or status. Telemetry loss remains visible and prevents claims of complete evaluation capture.
- Settle finite collector disk/queue/retry retention before pilot release; the inspected collector config retries without a maximum elapsed time. It is not proof of a bounded operational policy. Keep rollback to export-disabled standalone operation.
- Export no prompts, answers, attachments, document text, private paths, free-form errors, or credentials. The envelope uses strict allowlisted fields; secret-pattern redaction alone is inadequate for nested JSON. Validate before root attribute assignment and again before durable storage. Query failure telemetry records an allowlisted `error.type` and does not call `record_exception`. The future envelope must keep that rule.
- Evidence summary capture for the pilot is 100% for admitted runs, within explicit capacity limits. Deferred advanced sampling must preserve root summaries and disclose lost children; deduplication must persist beyond Agent Lens's in-memory trace assembly window. This pilot does not promise durable producer delivery or outage replay.

The GenAI mapping follows the [official OpenTelemetry GenAI span definitions](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-spans.md), checked 2026-10-23. Those conventions evolve; task EVC-01 pins an exact upstream revision and mapping fixture before implementation. The existing Python OTel dependency version is a separate compatibility concern.

## Proof required to call the integration complete

| Gate | Required evidence | Insufficient evidence |
| --- | --- | --- |
| Contract | Both adapters pass the same schema and semantic fixture suite, including missing/invalid values and simulation isolation | Merely matching JSON keys |
| Producer | A real Kinegraph query produces a parent/child trace and terminal envelope with recomputable revision/config/corpus identity | In-memory test exporter alone |
| Consumer | OTLP receipt → normalized/validated record → durable read → tenant-scoped execution API returns identical evidence IDs/digests/verdict | Collector receipt alone |
| Product | Browser execution view shows the same correlated query, route, provenance, and gates; structural-only scoring is honestly labelled | HTTP 200 or stored span alone |
| Resilience/privacy | Stop Agent Lens/collector and exhaust the producer queue; query still succeeds with equivalent result. Seed secrets/private text in requests/errors and prove absence from captured OTLP, logs, durable rows, and UI | Redaction config or an outage test without queue pressure |
| Second producer | One real Dual Router task, explicitly live, uses the unchanged schema and appears in the same evaluation view. Simulation remains labelled/excluded | Relabelled fixture or synthetic benchmark quality |

Artifacts for every gate record repository commits and dirty digests, configuration/dataset/corpus hashes, service/collector versions, trace/run IDs, commands, assertions, and outcome. None of these live gates has been run in this planning pass.
