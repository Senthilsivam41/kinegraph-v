# Graph Report - kinegraph-v  (2026-11-08)

## Corpus Check
- 272 files · ~464,996 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2543 nodes · 4570 edges · 152 communities (136 shown, 16 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 139 edges (avg confidence: 0.6)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `9072ce59`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- 2026-10-27_DRIFT_REPORT.md
- corrective_rag.py
- properties
- properties
- models.py
- Neo4jService
- test_warning_hardening.py
- HybridRAGWorkflow
- store.py
- KineGraph Chat UI
- QueryTelemetry
- ContextRanker
- objects.py
- config.py
- Blue Professional — Frame (video / frame layer)
- TraversalStrategy
- test_retrieval_precision.py
- type
- test_quality_workflow.py
- test_bounded_ingest.py
- $defs
- Reflexion-guided query recovery — task checklist
- Northwind Analytics Employee Handbook (Synthetic Demo Corpus)
- revision
- build_ingestion_validation_report
- producer
- properties
- required
- Evidence Contract and Agent Lens extension
- graph_ingestion/ingest.py
- enum
- test_multi_hop.py
- MultiHopGraphRetriever
- Findings
- route
- Neo4j hybrid search simplification experiment
- app.mjs
- chunk_document
- status
- KineticGraph-Vectra
- LangChainEmbeddingWrapper
- properties
- tokens
- KineGraph test and use-case results — 24 October 2026
- get_chroma_vector_store
- backup_restore.py
- test_ingestion_publication.py
- provenance
- status
- KineGraph Frontend - Quick Start Guide
- Production ingestion and asynchronous jobs plan
- .retrieve_with_diagnostics
- recovery
- required
- Shared Evidence Contract and Agent Lens integration
- WorkflowState
- Neon-backed ingestion pilot deployment
- client.py
- langgraph_workflow.py
- required
- gates
- Evaluation Pipeline Guide
- Adaptive Chunking — Production Readiness Review
- MEDIUM
- KineticGraph-Vectra Hybrid RAG
- 🎯 Getting Started in 2 Minutes
- Kinegraph v1.0 Qwen 3.6 benchmark status
- HyperFrames Composition Project
- HyperFrames Composition Project
- SCRIPT — kineticgraph-layer-stack
- Benchmark v1 Coverage Audit
- STORYBOARD.md
- ChunkRecord
- RAGASEvaluator
- Deep-dive notes
- Adaptive Chunking
- PageParser
- test_backup_restore.py
- Ask HR policy demo
- Scheduled KineGraph quality checks
- README.md
- 🔧 Troubleshooting
- skill.md: FastAPI Project Guidelines
- RAGAS Evaluation Report
- summarize.py
- Milestone A — durable bounded ingestion
- Milestone B — staged processing and large files
- test_hr_policy_demo.py
- BRIEF.md
- 🎨 What You'll See
- 🚀 Advanced Usage
- 📝 Try These Examples
- ragas_evaluator.py
- 💡 Tips for Best Results
- Architecture
- Quick start
- Synthetic testset generation spike
- drafts/README.md
- dependency-audit.json
- conftest.py
- test_comparison_runs_every_case_and_retains_failures
- ingestion/__init__.py
- observability/__init__.py
- OBSERVABILITY.md
- use-cases/README.md
- OntologySchema
- testset_generation.py
- QueryRecoveryEngine
- NodeEnricher
- document_processor.py
- eval/regression_gate.py
- test_verification_framework.py
- app.js
- test_intent_routing.py
- NodeEnricher
- VectorlessService
- MultiHopGraphRetriever
- Hybrid RAG (KineticGraph-Vectra)
- Document Ingestion Pipeline
- assess_retrieval_benchmark
- PropertyGraphIndex
- Hybrid RAG Query Endpoint
- provenance.py
- test_grounding.py
- EntityResolver
- adaptive_routing.py
- Fusion Node (RRF)
- OpenResearch-Inspired Ratchet Policy
- benchmark_profiles.py
- validate_improvements.py
- ChromaService
- hyperframes.json
- scripts
- adaptive-chunking-production-readiness.canvas.tsx
- Settings
- Kinetic-V 2.0 Architectural Improvement Plan
- Multi-Hop Traversal Improvements Validation Report
- generate_benchmark_spider.py
- serve.py
- start_services.sh
- backend/__init__.py
- fix-api-key.sh
- run_validation_demo.sh
- scripts/start_services.sh
- start-ui.sh

## God Nodes (most connected - your core abstractions)
1. `HybridRAGWorkflow` - 83 edges
2. `ChromaService` - 51 edges
3. `RAGASEvaluator` - 44 edges
4. `Neo4jService` - 41 edges
5. `WorkflowState` - 31 edges
6. `QueryMode` - 28 edges
7. `QueryRecoveryEngine` - 27 edges
8. `IdempotentGraphIngester` - 27 edges
9. `TraversalStrategy` - 27 edges
10. `ContextRanker` - 24 edges

## Surprising Connections (you probably didn't know these)
- `process_stored_document()` --indirect_call--> `stage()`  [INFERRED]
  backend/workers/tasks.py → tests/integration/p0_worker.py
- `BenchmarkProfile` --uses--> `QueryMode`  [INFERRED]
  eval/benchmark_profiles.py → backend/app/models.py
- `RAGASEvaluator` --uses--> `QueryMode`  [INFERRED]
  eval/ragas_evaluator.py → backend/app/models.py
- `FakeTraversal` --uses--> `QueryRequest`  [INFERRED]
  tests/test_multi_hop.py → backend/app/models.py
- `test_precision_defaults_retrieve_wide_and_generate_narrow()` --calls--> `QueryRequest`  [EXTRACTED]
  tests/test_retrieval_precision.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Hybrid Retrieval Fusion Pipeline** — docs_architecture_vector_agent, docs_architecture_graph_agent, docs_architecture_vectorless_agent, docs_architecture_fusion_node, docs_api_reciprocal_rank_fusion [EXTRACTED 1.00]
- **Tri-Branch Document Ingestion** — docs_architecture_ingestion_pipeline, docs_architecture_chromadb_service, docs_architecture_neo4j_service, docs_architecture_bm25_lexical_cache, docs_architecture_celery_workers [EXTRACTED 1.00]
- **Controlled Benchmark Experiment Loop** — docs_experiment_validation_ratchet_policy, docs_experiment_validation_acceptance_contract, docs_experiment_validation_weighted_objective, docs_experiment_validation_manifest_artifacts, docs_benchmark_reference_audit_audit_sidecar [EXTRACTED 1.00]
- **Kinetic-V 2.0 Evidence Pipeline** — docs_architecture_adr_001_adaptive_routing_adaptiverouting, docs_architecture_adr_003_retrieval_orchestration_retrievalorchestration, docs_architecture_adr_004_verification_framework_verificationframework [EXTRACTED 1.00]
- **PropertyGraphIndex Dual-Store Flow** — docs_superpowers_plans_2026_07_03_propertygraphindex_propertygraphindex, docs_superpowers_specs_2026_07_03_propertygraphindex_design_dualstore, docs_superpowers_plans_2026_07_03_propertygraphindex_kg_nodes [EXTRACTED 1.00]
- **Multi-Hop Traversal Improvements** — docs_improvements_validation_report_enhanced_chunk_context, docs_improvements_validation_report_multihop_scoring_v2, docs_improvements_validation_report_query_relevance_filtering [EXTRACTED 1.00]

## Communities (152 total, 16 thin omitted)

### Community 0 - "2026-10-27_DRIFT_REPORT.md"
Cohesion: 0.04
Nodes (51): code-review/adaptive-chunking-production-review.md, docs/API.md, docs/architecture/ADR-001-Adaptive-Routing.md, docs/architecture/ADR-002-Adaptive-Chunking.md, docs/architecture/ADR-003-Retrieval-Orchestration.md, docs/architecture/ADR-004-Verification-Framework.md, docs/architecture/ARCHITECTURAL_IMPROVEMENT_PLAN.md, docs/ARCHITECTURE.md (+43 more)

### Community 1 - "corrective_rag.py"
Cohesion: 0.09
Nodes (46): _action_for(), apply_corrective_rag(), _copy_candidate(), correct_retrieval(), _coverage(), disabled_corrective_report(), distinctive_terms(), _grade_text() (+38 more)

### Community 2 - "properties"
Cohesion: 0.04
Nodes (49): type, $ref, $ref, $ref, $ref, $ref, items, maxItems (+41 more)

### Community 3 - "properties"
Cohesion: 0.04
Nodes (48): pattern, type, format, pattern, type, $ref, model_call, timing (+40 more)

### Community 4 - "models.py"
Cohesion: 0.08
Nodes (33): health_check(), Request, Health Check Endpoints, Health check endpoint that verifies all services are operational, Kubernetes readiness probe. Dependency failures are HTTP 503., readiness(), post, Request (+25 more)

### Community 5 - "Neo4jService"
Cohesion: 0.06
Nodes (27): _chunk_rows(), GraphWriteResult, _neo4j_properties(), Neo4jService, Any, Service for interacting with Neo4j Graph Database, Initialize Neo4j driver, Close the Neo4j driver (+19 more)

### Community 6 - "test_warning_hardening.py"
Cohesion: 0.08
Nodes (33): _allocate_upload_path(), get_document_status(), get_task_status(), ingest_document(), Path, post, Request, Document Ingestion Endpoints (+25 more)

### Community 7 - "HybridRAGWorkflow"
Cohesion: 0.09
Nodes (31): DocumentChunk, str, QueryMode, Document chunk result, HybridRAGWorkflow, _load_vectorless_document(), Convert reranked chunks to DocumentChunk objects., Improved LangGraph workflow with intent routing, parallel retrieval, reranking,… (+23 more)

### Community 8 - "store.py"
Cohesion: 0.11
Nodes (36): AdmissionCapacity, AdmissionConflict, check_connection(), claim_document(), clear_source(), completed_document_filter(), _engine(), expired_sources() (+28 more)

### Community 9 - "KineGraph Chat UI"
Cohesion: 0.05
Nodes (36): 1. Check System Health, 2. Upload Documents, 3. Chat with Your Documents, 4. Clear Chat History, API Endpoints Used, API URL, Architecture, Backend Connection Issues (+28 more)

### Community 10 - "QueryTelemetry"
Cohesion: 0.11
Nodes (19): _as_int(), estimate_cost_usd(), normalize_usage(), Any, BaseException, QueryObservation, QueryTelemetry, Low-cardinality OpenTelemetry metrics and traces for query execution. Query IDs… (+11 more)

### Community 11 - "ContextRanker"
Cohesion: 0.13
Nodes (15): ContextRanker, _keyword_score(), Any, Counter, Return (chunk, score) pairs sorted descending by relevance., Rerank *chunks* by relevance to *query* and return the top-k. Args: query: The…, Rerank once and emit deterministic survival reasons for ADR-003., Normalised keyword overlap score (TF-inspired, no external deps). (+7 more)

### Community 12 - "objects.py"
Cohesion: 0.12
Nodes (22): migrate(), Versioned PostgreSQL migrations. Run only with the direct Neon connection., Apply each migration atomically; never use a pooled connection here., _client(), delete_source(), download_source(), Path, Private, branch-scoped Neon Object Storage access via the S3 wire protocol. (+14 more)

### Community 13 - "config.py"
Cohesion: 0.08
Nodes (33): FastAPI Application Entry Point — KineticGraph-Vectra Includes observability…, Application Configuration, ChromaDB Service for Vector Storage, _mask_cypher_literals(), ValueError, Neo4j Service for Graph Storage, Validate an LLM query and add the only permitted result bound., Raised when generated Cypher exceeds the read-only query contract. (+25 more)

### Community 14 - "Blue Professional — Frame (video / frame layer)"
Cohesion: 0.08
Nodes (24): 1 · Cover (identity · move: diagonal accent · left), 2 · Dashboard (data · move: 3-up metric grid · the dense frame), 3 · Bar Ranking (data · move: cobalt bars · left), 4 · Pull Quote (quote · move: concentric rings · centered), 5 · Split + Highlight (content · move: asymmetric split · left), 6 · Closing / CTA (closer · move: centered rings + CTA), Approved Entities, Aspect-Ratio Behavior (+16 more)

### Community 15 - "TraversalStrategy"
Cohesion: 0.15
Nodes (16): LangGraphGraphRetrieverNode, Any, TraversalStrategy, Retrieves matching chunks and returns standard formatted dicts for LangGraph…, Return graph candidates and traversal diagnostics without shared mutable state., Wraps the ComposedGraphRetriever to match the interface contract expected by…, Enum, str (+8 more)

### Community 16 - "test_retrieval_precision.py"
Cohesion: 0.13
Nodes (21): _cosine_similarity(), deduplicate_results(), deduplicate_results_with_report(), Any, Counter, RRF fusion and retrieval-time near-duplicate filtering., Keep the highest-ranked representative of near-identical chunk text. Stored…, Deduplicate and report the exact survival decision for every candidate. (+13 more)

### Community 17 - "type"
Cohesion: 0.09
Nodes (23): maxLength, type, additionalProperties, properties, required, type, configuration, resolved (+15 more)

### Community 18 - "test_quality_workflow.py"
Cohesion: 0.13
Nodes (14): accepted_output(), corpus_evidence(), parametrize, Exercise failures, acceptance and corpus safety without paid provider calls., test_embedding_credentials_keep_generation_key_separate(), test_passing_complete_artifact_is_accepted_but_never_reused(), test_profile_runner_continues_after_failure_and_returns_nonzero(), test_quality_gate_rejects_a_different_release_revision() (+6 more)

### Community 19 - "test_bounded_ingest.py"
Cohesion: 0.10
Nodes (18): authorize_public_api(), Request, The edge is not the sole authorization boundary for bearer API calls., _jwks_client(), Request, Fail-closed authorization for the single-workspace ingestion API., Return the single workspace key after group authorization., require_workspace() (+10 more)

### Community 20 - "$defs"
Cohesion: 0.09
Nodes (21): additionalProperties, anyOf, anyOf, $defs, inputs, uuid, description, $id (+13 more)

### Community 21 - "Reflexion-guided query recovery — task checklist"
Cohesion: 0.09
Nodes (20): Current seams and baseline, Decisions required before promotion, Delivery sequence, Execution contract, Outcome and scope, Reflexion-guided query recovery — implementation and test plan, Risks and stop points, Test strategy and release gates (+12 more)

### Community 22 - "Northwind Analytics Employee Handbook (Synthetic Demo Corpus)"
Cohesion: 0.09
Nodes (21): 1. Employment Classifications, 2. Team Structure, 3.1 Standard Accrual, 3.2 Tenure-Based Increases, 3.3 Carryover, 3.4 PTO During a Notice Period, 3. Paid Time Off, 4.1 Team Transfers (+13 more)

### Community 23 - "revision"
Cohesion: 0.10
Nodes (21): pattern, type, revision, type, anyOf, commit, dirty, patch_sha256 (+13 more)

### Community 24 - "build_ingestion_validation_report"
Cohesion: 0.15
Nodes (13): build_ingestion_validation_report(), Additive, idempotent validation summary — never invents missing links., Any, Check a document-scoped chunk hash in the graph database., Build ADR-002 chunk records (adaptive when enabled)., Alias for build_chunks (structural-first when adaptive flag is on)., Filter already-ingested chunks and build LlamaIndex nodes with stable IDs., Ingests a single file (PDF or Markdown/text) into the PropertyGraphIndex.… (+5 more)

### Community 25 - "producer"
Cohesion: 0.10
Nodes (20): producer, pattern, type, enum, additionalProperties, properties, required, type (+12 more)

### Community 26 - "properties"
Cohesion: 0.10
Nodes (20): pattern, type, enum, pattern, type, evaluator, kind, metric (+12 more)

### Community 27 - "required"
Cohesion: 0.10
Nodes (20): required, accounting_complete, configuration, event_id, gates, inputs, model_calls, outcome (+12 more)

### Community 28 - "Evidence Contract and Agent Lens extension"
Cohesion: 0.11
Nodes (19): Current implementation checkpoint (2026-10-04), EVC-01 — Freeze shared contract and semantic fixtures, EVC-02 — Emit Kinegraph evidence on a correlated query trace, EVC-03 — Configure signal routing and bounded OTLP transport, EVC-04 — Validate and persist evidence in Agent Lens, EVC-05 — Expose evidence in the execution API and view, EVC-06 — Prove the real Kinegraph integration and failure behavior, EVC-07 — Reuse the unchanged contract in Dual Router (+11 more)

### Community 29 - "graph_ingestion/ingest.py"
Cohesion: 0.21
Nodes (12): SHA-256-derived stable chunk ID scoped to document + policy., stable_chunk_id(), IdempotentGraphIngester, Idempotent PropertyGraph ingestion with ADR-002 chunk contracts., Ingests files/folders into PropertyGraphIndex idempotently. Uses content…, Compute SHA-256 hash of a string., main(), patch (+4 more)

### Community 30 - "enum"
Cohesion: 0.14
Nodes (17): enum, enum, available, complete, estimated, exhausted, fail, measured (+9 more)

### Community 31 - "test_multi_hop.py"
Cohesion: 0.24
Nodes (13): MultiHopGraphRetriever, _edge(), FakeTraversal, _node(), parametrize, test_bfs_and_dfs_have_distinct_ordering(), test_community_strategy_stays_inside_seed_community(), test_empty_seeds_return_empty_results_with_explicit_diagnostics() (+5 more)

### Community 32 - "MultiHopGraphRetriever"
Cohesion: 0.25
Nodes (6): MultiHopGraphRetriever, Any, Compute adaptive depth penalty based on query complexity. Formula: 0.2 * (depth…, Enhanced multi-hop graph traversal with improved scoring and relevance. Key…, Extract meaningful terms from query (excluding stopwords)., Compute semantic relevance between query and node based on keyword overlap.…

### Community 33 - "Findings"
Cohesion: 0.12
Nodes (16): CRITICAL, F16 — Mutable default `metadata=None` and weak Dict typing, F17 — Duplicate chunking entry points still diverge, F18 — Feature flags good; no staged rollout knobs, F1 — Celery path: Chroma add + Neo4j retry creates stuck partial writes, F2 — Content-hash skip is global and fail-open, F3 — Directory ingest can stamp one `document_id` on every file, F4 — ADR claims Celery has hash idempotency + validation; code does not (+8 more)

### Community 34 - "route"
Cohesion: 0.13
Nodes (15): route, anyOf, effective, reason_code, requested, anyOf, pattern, type (+7 more)

### Community 35 - "Neo4j hybrid search simplification experiment"
Cohesion: 0.14
Nodes (12): Acceptance and decision gates, Controlled experiment sequence, Neo4j hybrid search simplification experiment, Verification of this review, Verified baseline and backlog correction, What Neo4j changes, Accepted gates, ADR-003/004 Acceptance Report (+4 more)

### Community 36 - "app.mjs"
Cohesion: 0.31
Nodes (12): api(), baseUrl(), delay(), errorView(), evidenceKeys, ingest(), init(), pollTask() (+4 more)

### Community 37 - "chunk_document"
Cohesion: 0.23
Nodes (11): chunk_document(), Produce versioned chunks. Default (adaptive_enabled=False) preserves recursive-…, Split text into overlapping chunks using the recursive fallback policy., ADR-002 adaptive chunking contract tests., test_adaptive_policy_emits_structural_table_and_image_chunks(), test_chunk_ids_differ_across_documents_with_identical_text(), test_chunk_metadata_is_chroma_flat_and_includes_provenance(), test_disabled_policy_uses_recursive_chunks_with_stable_ids() (+3 more)

### Community 38 - "status"
Cohesion: 0.15
Nodes (13): additionalProperties, allOf, properties, required, type, cost, anyOf, pricing_ref (+5 more)

### Community 39 - "KineticGraph-Vectra"
Cohesion: 0.15
Nodes (13): Current capabilities and defaults, Ingest a document, KineticGraph-Vectra, Learn more, Local development, Overview, Project status, Quality evaluation for contributors (+5 more)

### Community 40 - "LangChainEmbeddingWrapper"
Cohesion: 0.20
Nodes (4): LangChainEmbeddingWrapper, Any, BaseEmbedding, test_embedding_wrapper()

### Community 41 - "properties"
Cohesion: 0.17
Nodes (12): properties, anyOf, pattern, type, anyOf, comparator, id, metric_ref (+4 more)

### Community 42 - "tokens"
Cohesion: 0.17
Nodes (12): tokens, anyOf, anyOf, input, output, additionalProperties, allOf, properties (+4 more)

### Community 43 - "KineGraph test and use-case results — 24 October 2026"
Cohesion: 0.17
Nodes (10): DeepEval package fix — 24 October 2026, Verification, Approved benchmark profile attempts, Container startup evidence, Failed infrastructure and environment checks, Failed live HR requests, Failing automated test, KineGraph test and use-case results — 24 October 2026 (+2 more)

### Community 44 - "get_chroma_vector_store"
Cohesion: 0.15
Nodes (14): CustomNeo4jPropertyGraphStore, get_chroma_vector_store(), get_llm(), get_neo4j_graph_store(), Subclass of Neo4jPropertyGraphStore that overrides upsert_nodes to fix Cypher…, Get the Neo4j graph store instance., Get the ChromaDB vector store instance, pointing to the dedicated `kg_nodes`…, Get a configured LlamaIndex LLM instance, supporting OpenRouter fallback. (+6 more)

### Community 45 - "backup_restore.py"
Cohesion: 0.33
Nodes (11): checksum(), crypt(), encryption_key(), execute(), extract(), main(), Path, Encrypted cold backups; restore only into a fresh Compose project and database. (+3 more)

### Community 46 - "test_ingestion_publication.py"
Cohesion: 0.25
Nodes (7): metadata_matches(), Fail-closed metadata predicates shared by graph and lexical retrieval., Vectorless RAG Service — KineticGraph-Vectra Implements a pure-Python BM25…, test_completion_scope_cannot_be_widened_by_nested_caller_filters(), test_incomplete_document_cannot_be_marked_successful(), test_scoped_graph_uses_authoritative_chunks_instead_of_mixed_entity_text(), test_metadata_filter_removes_out_of_scope_graph_candidates_before_traversal()

### Community 47 - "provenance"
Cohesion: 0.18
Nodes (11): provenance, minimum, type, anyOf, anyOf, evidence_count, manifest_ref, manifest_sha256 (+3 more)

### Community 48 - "status"
Cohesion: 0.18
Nodes (11): required, required, required, attempts, checks, evidence_count, manifest_ref, manifest_sha256 (+3 more)

### Community 49 - "KineGraph Frontend - Quick Start Guide"
Cohesion: 0.18
Nodes (11): 📚 Additional Resources, 🎨 Keyboard Shortcuts, KineGraph Frontend - Quick Start Guide, 📱 Mobile Usage, 💬 Need Help?, 🎯 Next Steps, 📊 Performance Benchmarks, Result Cards Show: (+3 more)

### Community 50 - "Production ingestion and asynchronous jobs plan"
Cohesion: 0.18
Nodes (11): Architecture decisions, Current baseline (verified 2026-10-03), Decisions and dependency order, Delivery checkpoints, Delivery order and stop points, Evidence Contract and Agent Lens extension (2026-10-23), Outcome, Production ingestion and asynchronous jobs plan (+3 more)

### Community 51 - ".retrieve_with_diagnostics"
Cohesion: 0.29
Nodes (7): contextualize_graph_result(), Any, TraversalStrategy, Retrieve graph context together with bounded traversal diagnostics., Attach persisted evidence chunks to an entity result for grounded generation., Rehydrate scoped evidence; entity descriptions can mix source documents., test_contextualize_graph_result_includes_citable_chunk_text()

### Community 52 - "recovery"
Cohesion: 0.20
Nodes (10): anyOf, recovery, anyOf, pattern, type, attempts, policy_ref, additionalProperties (+2 more)

### Community 53 - "required"
Cohesion: 0.20
Nodes (10): quality, additionalProperties, allOf, required, evaluator, kind, metric, unit (+2 more)

### Community 54 - "Shared Evidence Contract and Agent Lens integration"
Cohesion: 0.22
Nodes (7): Canonicalization, availability, and semantic validity, Envelope and ownership, Inspected baseline and concrete gaps, OTel and Agent Lens mapping, Proof required to call the integration complete, Shared Evidence Contract and Agent Lens integration, Transport, privacy, and outage behavior

### Community 55 - "WorkflowState"
Cohesion: 0.08
Nodes (25): Any, TraversalStrategy, Drop reranked chunks that miss the question, then search once if needed., One follow-up search on the channels already selected for this request., Small seam for testing structured generation and critique., Remove semantically unsupported claims after citation-ID validation., Preserve provider-reported aggregate usage only; never retain content., Full state passed between LangGraph nodes. (+17 more)

### Community 56 - "Neon-backed ingestion pilot deployment"
Cohesion: 0.20
Nodes (8): Neon-backed ingestion pilot deployment, Release path, Required inputs, Verification still required before public release, Encrypted cold backup and restore, Evidence and remaining blockers, Implemented boundaries, Production P0 implementation and release gates

### Community 57 - "client.py"
Cohesion: 0.27
Nodes (8): build_artifact(), main(), query_case(), Small standalone HTTP client for the synthetic HR policy demo., Wrap an API response with the inputs needed to reproduce the run., build_report(), main(), Run every synthetic HR case in Hybrid and Vector modes.

### Community 58 - "langgraph_workflow.py"
Cohesion: 0.12
Nodes (29): Context Ranker — KineticGraph-Vectra Semantic-first, graph-aware reranker…, _candidate_identity(), LangGraph Workflow for Hybrid RAG System — v2 Improvements over v1: ① Query…, Merge results using stable-ID RRF, then deduplicate with reasons., Rerank and filter fused chunks. Returns top-k most relevant chunks (capped at…, Backward-compatible alias for the ADR-003 identity contract., annotate_channel_candidates(), build_candidate_lifecycle() (+21 more)

### Community 59 - "required"
Cohesion: 0.22
Nodes (9): additionalProperties, required, type, check, comparator, id, metric_ref, required (+1 more)

### Community 60 - "gates"
Cohesion: 0.22
Nodes (9): items, maxItems, type, gates, additionalProperties, properties, type, checks (+1 more)

### Community 61 - "Evaluation Pipeline Guide"
Cohesion: 0.22
Nodes (8): Acceptance and outputs, Accepted live benchmark, Evaluation Pipeline Guide, Preflight without databases or paid judge calls, Reproducible environment, Synthetic testset generation (RAGAS TestsetGenerator), Thin DeepEval regression gate, Troubleshooting

### Community 62 - "Adaptive Chunking — Production Readiness Review"
Cohesion: 0.25
Nodes (7): Adaptive Chunking — Production Readiness Review, Deeper work (multi-day), Prioritized action list, Quick wins (<1 day), Quick wins vs deeper work, Testing gaps, Verdict

### Community 63 - "MEDIUM"
Cohesion: 0.25
Nodes (8): F10 — Image caption heuristic steals following prose, F11 — No structured ingest metrics / correlation fields, F12 — Whole-document embed batch with no backpressure, F13 — `coordinates_json` is Python repr, not JSON, F14 — Untrusted document text injected into LLM prompts, F15 — UTF-8 decode can crash non-UTF text files, F9 — `document_id` tied to ephemeral upload path, MEDIUM

### Community 64 - "KineticGraph-Vectra Hybrid RAG"
Cohesion: 0.25
Nodes (8): Health Check Endpoints, KineticGraph-Vectra Hybrid RAG, Evidence-First Knowledge Retrieval, Architectural North Star, Retrieval Before Generation, Docker Compose Service Stack, Neo4j HTTP Healthcheck Fix, Ready Service Stack

### Community 65 - "🎯 Getting Started in 2 Minutes"
Cohesion: 0.25
Nodes (8): 🎯 Getting Started in 2 Minutes, Manual Launch, Option A: Docker (Recommended), Option B: Local Development, Quick Launch (From Project Root), Step 1: Start the Backend, Step 2: Start the Frontend, Step 3: Open Your Browser

### Community 66 - "Kinegraph v1.0 Qwen 3.6 benchmark status"
Cohesion: 0.25
Nodes (8): Artifacts, Current project stage, Decision, Diagnostic scores, Kinegraph v1.0 Qwen 3.6 benchmark status, Required baseline gate, What was captured, Why this run is not a valid baseline

### Community 67 - "HyperFrames Composition Project"
Cohesion: 0.25
Nodes (7): Commands, Documentation, HyperFrames Composition Project, Key Rules, Linting — ALWAYS RUN AFTER CHANGES, Project Structure, Skills — USE THESE FIRST

### Community 68 - "HyperFrames Composition Project"
Cohesion: 0.25
Nodes (7): Commands, Documentation, HyperFrames Composition Project, Key Rules, Linting — ALWAYS RUN AFTER CHANGES, Project Structure, Skills — USE THESE FIRST

### Community 69 - "SCRIPT — kineticgraph-layer-stack"
Cohesion: 0.25
Nodes (7): Line 1 — Hook (Frame 1), Line 2 — The stack (Frame 2), Line 3 — API layer (Frame 3), Line 4 — Orchestration (Frame 4), Line 5 — Stores (Frame 5), Line 6 — Fusion and land (Frame 6), SCRIPT — kineticgraph-layer-stack

### Community 70 - "Benchmark v1 Coverage Audit"
Cohesion: 0.29
Nodes (6): Acceptance boundary, Benchmark v1 Coverage Audit, Evidence sources, Existing v1 distribution, Outcome, Targeted additions

### Community 71 - "STORYBOARD.md"
Cohesion: 0.29
Nodes (6): Frame 1 — Hook, Frame 2 — The stack, Frame 3 — API layer, Frame 4 — Orchestration, Frame 5 — Stores, Frame 6 — Fusion and land

### Community 72 - "ChunkRecord"
Cohesion: 0.16
Nodes (16): _adaptive_chunk(), _chunk_recursive_records(), ChunkRecord, content_hash(), _is_table_row(), _make_record(), _parse_blocks(), Any (+8 more)

### Community 73 - "RAGASEvaluator"
Cohesion: 0.06
Nodes (55): DataFrame, publication_rejection(), Any, BaseException, RAGASEvaluator, Keep RAGAS text contexts and the citation id-to-text map together., Reasons an otherwise scored run must not publish accepted artifacts., Fail closed unless every evaluated row is a successful RAGAS result. (+47 more)

### Community 74 - "Deep-dive notes"
Cohesion: 0.33
Nodes (6): Chunk boundary edge cases (HIGH), Deep-dive notes, Dual ingest pipelines (CRITICAL), Idempotency semantics (CRITICAL), Operability & rollout (HIGH), Stack alignment

### Community 75 - "Adaptive Chunking"
Cohesion: 0.33
Nodes (6): ADAPTIVE_CHUNKING_ENABLED, Adaptive Chunking, ADR-002: Adaptive Chunking, IdempotentGraphIngester, kinegraph.adaptive-chunking.v1, Phase 3 — Adaptive Ingestion and Graph Evidence

### Community 76 - "PageParser"
Cohesion: 0.40
Nodes (3): HTMLParser, PageParser, test_browser_client_has_accessible_controls_and_result_states()

### Community 77 - "test_backup_restore.py"
Cohesion: 0.40
Nodes (3): parametrize, test_key_validation_does_not_echo_secret(), test_restore_rejects_escaping_paths_and_links()

### Community 78 - "Ask HR policy demo"
Cohesion: 0.33
Nodes (5): Ask HR policy demo, Run it, Run the complete comparison, Standalone browser client, What to look for

### Community 79 - "Scheduled KineGraph quality checks"
Cohesion: 0.40
Nodes (4): Corpus and acceptance, Failure evidence, Repository secrets, Scheduled KineGraph quality checks

### Community 81 - "🔧 Troubleshooting"
Cohesion: 0.40
Nodes (5): Backend Connection Failed, CORS Errors, No Results Returned, 🔧 Troubleshooting, Upload Fails

### Community 82 - "skill.md: FastAPI Project Guidelines"
Cohesion: 0.40
Nodes (4): Best Practices, Capabilities, Limitations, skill.md: FastAPI Project Guidelines

### Community 83 - "RAGAS Evaluation Report"
Cohesion: 0.40
Nodes (4): Actionable Recommendations, Per-Metric Average Scores, Quality Tier Distribution, RAGAS Evaluation Report

### Community 84 - "summarize.py"
Cohesion: 0.50
Nodes (4): escape(), Path, Render quality results as Markdown, including setup failures and no results., summarize()

### Community 85 - "Milestone A — durable bounded ingestion"
Cohesion: 0.40
Nodes (5): KGV-ASYNC-01 — Durable document and stage contract, KGV-ASYNC-02 — Bounded upload and `202` status API, KGV-ASYNC-03 — Idempotent vector and graph writes, KGV-ASYNC-04 — Worker-loss and reconciliation gate, Milestone A — durable bounded ingestion

### Community 86 - "Milestone B — staged processing and large files"
Cohesion: 0.40
Nodes (5): KGV-ASYNC-05 — Stage pipeline with durable artifacts, KGV-ASYNC-05A — UI stage progress and completion truth, KGV-ASYNC-06 — Queue isolation and backpressure, KGV-ASYNC-07 — Resumable direct upload after Neon feasibility gate, Milestone B — staged processing and large files

### Community 87 - "test_hr_policy_demo.py"
Cohesion: 0.60
Nodes (3): load_client(), test_hr_policy_client_builds_explicit_mode_request(), test_hr_policy_client_preserves_reproducibility_evidence()

### Community 88 - "BRIEF.md"
Cohesion: 0.40
Nodes (4): Assets, Customizations, Intent, Notes

### Community 89 - "🎨 What You'll See"
Cohesion: 0.50
Nodes (4): 1. System Status Check, 2. Sidebar Features, 3. Chat Interface, 🎨 What You'll See

### Community 90 - "🚀 Advanced Usage"
Cohesion: 0.50
Nodes (4): 🚀 Advanced Usage, Bulk Upload (Manual via API), Custom API Endpoint, Filters (Coming Soon)

### Community 91 - "📝 Try These Examples"
Cohesion: 0.50
Nodes (4): Example 1: Upload a Document, Example 2: Ask Questions, Example 3: Switch Query Modes, 📝 Try These Examples

### Community 92 - "ragas_evaluator.py"
Cohesion: 0.05
Nodes (90): liveness(), Kubernetes liveness probe, root(), bootstrap_mean_interval(), build_manifest(), changed_levers(), compare_manifests(), current_git_revision() (+82 more)

### Community 93 - "💡 Tips for Best Results"
Cohesion: 0.50
Nodes (4): Performance Tips, Query Tips, 💡 Tips for Best Results, Upload Tips

### Community 94 - "Architecture"
Cohesion: 0.50
Nodes (4): Architecture, Components, Ingestion path, Query path

### Community 95 - "Quick start"
Cohesion: 0.50
Nodes (4): Configure and start, Prerequisites, Quick start, Service endpoints

### Community 96 - "Synthetic testset generation spike"
Cohesion: 0.50
Nodes (3): Notes, Synthesizer mix observed, Synthetic testset generation spike

### Community 110 - "OntologySchema"
Cohesion: 0.10
Nodes (29): EntityResolutionExtractor, get_extractor_stack(), Any, TransformComponent that resolves and deduplicates entities across all nodes in-…, Construct the stacked extractor pipeline: 1. SchemaLLMPathExtractor: Strict,…, Subclass of SimpleLLMPathExtractor that tags all extracted relationships with…, TaggedSimpleLLMPathExtractor, audit_schema_coverage() (+21 more)

### Community 111 - "testset_generation.py"
Cohesion: 0.05
Nodes (80): Document, accept_reference_audit(), AuditValidation, build_draft_audit(), _canonical_sha(), load_reference_audit(), Any, Path (+72 more)

### Community 116 - "QueryRecoveryEngine"
Cohesion: 0.14
Nodes (18): FacetCoverage, Any, QueryRecoveryEngine, Conditional query decomposition, vocabulary expansion, and constrained HyDE., Plan recovery only after ordinary retrieval produces weak candidates., Measure whether each literal question facet appears in any candidate., RecoveryPlan, WeaknessAssessment (+10 more)

### Community 129 - "NodeEnricher"
Cohesion: 0.13
Nodes (17): ChromaChunkValidator, ContextChunkLink, KineticVNode, NodeEnricher, Any, Context-first graph-node enrichment with verified vector provenance (Enhanced…, Enrich Neo4j entities using graph evidence verified against Chroma.…, Compute relevance weights for each chunk based on multiple factors. (+9 more)

### Community 130 - "document_processor.py"
Cohesion: 0.06
Nodes (39): LiteParseClient, LiteParseUnavailableError, Any, RuntimeError, LiteParse HTTP client. Streams local documents to the self-hosted LiteParse…, Raised when the LiteParse container cannot be reached or times out., Thin HTTP wrapper around the local LiteParse parsing service., Perform a lightweight liveness probe. The versioned API endpoint is probed with… (+31 more)

### Community 134 - "eval/regression_gate.py"
Cohesion: 0.08
Nodes (50): _atomic_json(), build_ragas_composite_metric(), _case(), citation_contexts_from(), citation_membership_ok(), _context_texts(), default_gate_paths(), load_baseline_score() (+42 more)

### Community 155 - "test_verification_framework.py"
Cohesion: 0.16
Nodes (26): Apply ADR-004 only when explicitly enabled; scoring never overrides refusal., apply_response_policy(), _bounded(), build_verification_outcome(), calibrate_kinetic_score(), compute_kinetic_score(), _explicit_conflicts(), _metadata_link_consistency() (+18 more)

### Community 163 - "app.js"
Cohesion: 0.17
Nodes (25): addAssistantMessage(), addMessage(), chatHeaderTitles, checkSystemHealth(), clearChat(), createResultCard(), displaySystemStatus(), elements (+17 more)

### Community 167 - "test_intent_routing.py"
Cohesion: 0.14
Nodes (22): analyze_query_signals(), classify_intent(), extract_query_facets(), Any, Query Intent Classifier — KineticGraph-Vectra Classifies a query into intent…, Expand / rewrite the query to improve recall. Adds intent-specific context…, Extract observable routing signals without generating graph seeds., Match whole trigger phrases instead of arbitrary substrings. (+14 more)

### Community 168 - "NodeEnricher"
Cohesion: 0.16
Nodes (13): ChromaChunkValidator, ContextChunkLink, KineticVNode, NodeEnricher, Any, Context-first graph-node enrichment with verified vector provenance (Enhanced…, Enrich Neo4j entities using graph evidence verified against Chroma.…, Compute relevance weights for each chunk based on multiple factors. (+5 more)

### Community 173 - "VectorlessService"
Cohesion: 0.13
Nodes (13): BM25Retriever, Any, Service handling disk-based chunk caches, BM25 searching, and attachment…, Save chunk structures to a JSON cache and raw text to a text file., Load the raw text of a document from disk using its filename., Process and query an attachment. If it's small, returns the whole thing. If…, Standard Okapi BM25 implementation. Reference:…, Load cached JSON chunk files, filter them, and run BM25 search. (+5 more)

### Community 180 - "MultiHopGraphRetriever"
Cohesion: 0.18
Nodes (10): MultiHopGraphRetriever, Any, Enum, str, Enhanced multi-hop traversal with query-relevance scoring and semantic…, Compute adaptive depth penalty based on query complexity. Formula: 0.2 * (depth…, Enhanced multi-hop graph traversal with improved scoring and relevance. Key…, Extract meaningful terms from query (excluding stopwords). (+2 more)

### Community 182 - "Hybrid RAG (KineticGraph-Vectra)"
Cohesion: 0.12
Nodes (18): Reciprocal Rank Fusion, Adaptive Routing, ADR-001: Adaptive Routing, enable_adaptive_routing, kinegraph.adaptive-routing.v1, ADR-003: Retrieval Orchestration, kinegraph.retrieval-orchestration.v1, Retrieval Orchestration (+10 more)

### Community 188 - "Document Ingestion Pipeline"
Cohesion: 0.13
Nodes (18): BM25 Local Lexical Cache, Celery Worker Layer, ChromaDB Service, Graph Agent, Document Ingestion Pipeline, LangGraph Orchestration Layer, Neo4j Service, Vector and Graph Store Separation (+10 more)

### Community 191 - "assess_retrieval_benchmark"
Cohesion: 0.21
Nodes (17): assess_cross_encoder_experiment(), assess_retrieval_benchmark(), _lookup(), Any, Benchmark acceptance gates for ADR-003 and controlled reranker experiments., Require a one-lever, slice-level gain before cross-encoder promotion., Reject incomplete, heuristic, or provenance-poor ADR-003 benchmarks., RetrievalAcceptancePolicy (+9 more)

### Community 194 - "PropertyGraphIndex"
Cohesion: 0.12
Nodes (19): ChromaDB, Multi-Index Architecture, Neo4j, ComposedGraphRetriever, EntityResolver, kg_nodes (Chroma collection), OntologySchema, PropertyGraphIndex Dual-Store Integration Plan (+11 more)

### Community 202 - "Hybrid RAG Query Endpoint"
Cohesion: 0.20
Nodes (12): DocumentChunk Schema, Document Ingestion Endpoint, Grounding Critique, Hybrid RAG Query Endpoint, Query Modes (vector, graph, hybrid), FastAPI API Layer, Faithfulness Over Completeness, OpenAI Embedding API Key Requirement (+4 more)

### Community 209 - "provenance.py"
Cohesion: 0.20
Nodes (26): build_provenance_record(), _candidate_channels(), candidate_id(), _candidate_lifecycle(), candidate_snapshot(), diagnostic_summary(), _first_failure_stage(), _graph_path_audit() (+18 more)

### Community 220 - "test_grounding.py"
Cohesion: 0.12
Nodes (25): apply_critic_response(), assign_citation_ids(), build_citation_context(), format_grounded_claims(), _parse_json_object(), Any, Deterministic citation contracts for grounded answer generation., Allow the critic only to retain existing claims; it cannot add or rewrite. (+17 more)

### Community 221 - "EntityResolver"
Cohesion: 0.22
Nodes (9): cosine_similarity(), EntityResolver, Any, Deduplicates entity names using exact-match and semantic embedding similarity…, Deduplicates a list of entity names against each other and against cached…, Compute cosine similarity between two vectors., FakeEmbedModel, test_cosine_similarity() (+1 more)

### Community 249 - "adaptive_routing.py"
Cohesion: 0.29
Nodes (8): _alternatives(), build_execution_plan(), _channels(), ExecutionPlan, Any, Deterministic, provenance-first execution planning for ADR-001., Auditable retrieval plan; it never generates evidence or an answer., Build an execution plan while preserving explicit modes and weak signals.

### Community 250 - "Fusion Node (RRF)"
Cohesion: 0.29
Nodes (7): Fusion Node (RRF), Conditional Recovery Mechanisms, Context Recall Coverage Problem, Hybrid Retrieval Failure Path, Intent Classification and Routing, Silent Mode Downgrade, Stale Score Provenance

### Community 251 - "OpenResearch-Inspired Ratchet Policy"
Cohesion: 0.22
Nodes (10): Decision Gate for New Features, RAGAS Metric Targets, audit_benchmark_references.py, Benchmark Audit Sidecar v1.1.0-draft, Benchmark Human Review Workflow, Benchmark Acceptance Contract, RAGAS Manifest Artifacts, OpenResearch-Inspired Ratchet Policy (+2 more)

### Community 252 - "benchmark_profiles.py"
Cohesion: 0.30
Nodes (11): BenchmarkProfile, build_profile_dataset(), get_profile(), Any, _query_categories(), Explicit, non-default-changing benchmark execution profiles., Build comparable samples; Vectorless receives the same source contexts as…, _reference_contexts() (+3 more)

### Community 253 - "validate_improvements.py"
Cohesion: 0.27
Nodes (9): main(), Validation script to demonstrate and test the three improvements. Tests: 1.…, Demonstrate Improvement 2: Enhanced scoring formula., Demonstrate Improvement 1: Enhanced chunk context generation., Demonstrate Improvement 3: Query relevance filtering at each hop., Run all validation tests., test_improvement_1_chunk_context(), test_improvement_2_scoring() (+1 more)

### Community 262 - "ChromaService"
Cohesion: 0.07
Nodes (22): ChromaService, Any, RuntimeError, Delete the collection (useful for testing), Get the number of documents in the collection, Vector retrieval could not reach the vector store., Service for interacting with ChromaDB, Initialize ChromaDB client (+14 more)

### Community 270 - "hyperframes.json"
Cohesion: 0.22
Nodes (8): media, autoProxy, paths, assets, blocks, components, registry, $schema

### Community 271 - "scripts"
Cohesion: 0.22
Nodes (8): name, private, scripts, check, dev, publish, render, type

### Community 272 - "adaptive-chunking-production-readiness.canvas.tsx"
Cohesion: 0.36
Nodes (7): AdaptiveChunkingProductionReview(), countBySeverity(), Finding, FINDINGS, rowTone(), Severity, toneForSeverity()

### Community 286 - "Settings"
Cohesion: 0.14
Nodes (11): get_settings(), _LazySettings, Any, model_validator, Build settings on first use so imports remain side-effect free., Backward-compatible lazy proxy for modules that import ``settings``., Settings, BaseSettings (+3 more)

### Community 287 - "Kinetic-V 2.0 Architectural Improvement Plan"
Cohesion: 0.18
Nodes (14): ADR-004: Verification Framework, Grounding Critic, kinegraph.kinetic-score.v1, kinegraph.verification.v1, Kinetic Score, Verification Framework, Evidence-First Retrieval Platform, Kinetic-V 2.0 (+6 more)

### Community 288 - "Multi-Hop Traversal Improvements Validation Report"
Cohesion: 0.33
Nodes (7): Enhanced Chunk Context in Descriptions, enrichment_v2.py, multi_hop_v2.py, Enhanced Multi-Hop Scoring Formula, Query Relevance Filtering at Each Hop, RAGAS Benchmark Targets, Multi-Hop Traversal Improvements Validation Report

### Community 324 - "generate_benchmark_spider.py"
Cohesion: 0.60
Nodes (4): main(), Path, Render the persisted pre-v3 benchmark series against Kinegraph v3 targets., render()

## Ambiguous Edges - Review These
- `kg_nodes (Chroma collection)` → `kinetic_vectors (Chroma collection)`  [AMBIGUOUS]
  docs/v3_schema_audit.md · relation: semantically_similar_to

## Knowledge Gaps
- **615 isolated node(s):** `Severity`, `Finding`, `FINDINGS`, `$schema`, `$id` (+610 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **16 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `kg_nodes (Chroma collection)` and `kinetic_vectors (Chroma collection)`?**
  _Edge tagged AMBIGUOUS (relation: semantically_similar_to) - confidence is low._
- **Why does `ChromaService` connect `ChromaService` to `Neo4jService`, `test_warning_hardening.py`, `HybridRAGWorkflow`, `RAGASEvaluator`, `get_chroma_vector_store`, `config.py`, `TraversalStrategy`, `test_retrieval_precision.py`, `test_quality_workflow.py`, `test_bounded_ingest.py`, `WorkflowState`, `langgraph_workflow.py`, `ragas_evaluator.py`, `graph_ingestion/ingest.py`, `Settings`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._
- **Why does `HybridRAGWorkflow` connect `HybridRAGWorkflow` to `corrective_rag.py`, `models.py`, `Neo4jService`, `ChromaService`, `test_intent_routing.py`, `test_warning_hardening.py`, `RAGASEvaluator`, `ContextRanker`, `VectorlessService`, `TraversalStrategy`, `ragas_evaluator.py`, `test_retrieval_precision.py`, `QueryRecoveryEngine`, `WorkflowState`, `langgraph_workflow.py`, `test_verification_framework.py`, `test_grounding.py`?**
  _High betweenness centrality (0.036) - this node is a cross-community bridge._
- **Why does `$defs` connect `$defs` to `route`, `properties`, `status`, `tokens`, `provenance`, `type`, `recovery`, `required`, `revision`, `producer`, `required`, `gates`?**
  _High betweenness centrality (0.025) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `HybridRAGWorkflow` (e.g. with `DocumentChunk` and `QueryMode`) actually correct?**
  _`HybridRAGWorkflow` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Are the 13 inferred relationships involving `ChromaService` (e.g. with `HybridRAGWorkflow` and `WorkflowState`) actually correct?**
  _`ChromaService` has 13 INFERRED edges - model-reasoned connections that need verification._
- **Are the 5 inferred relationships involving `RAGASEvaluator` (e.g. with `QueryMode` and `HybridRAGWorkflow`) actually correct?**
  _`RAGASEvaluator` has 5 INFERRED edges - model-reasoned connections that need verification._