# ADR-005 — Cost-aware adaptive retrieval with LazyGraphRAG

**Approved for evaluation and task planning on 2026-12-18.** Production adoption is pending.
[Decision record](https://chatgpt.com/space/page_6c53ff0693ac819186e5c0898065b06f) · [Implementation checklist](../../tasks/lazygraphrag-todo.md)

## Decision

Extend the [adaptive router](ADR-001-Adaptive-Routing.md) experimentally across all policy question types.
Evaluate LazyGraphRAG as an optional first route for questions that need evidence across documents.
Keep the current default until the comparison establishes a benefit. If simpler routing delivers the
savings without losing evidence, keep the simpler router.

The hypothesis is that selective search can avoid model-generated synonyms and repeated recovery
calls. Checking additional passages can also increase cost and latency. The [HR benchmark](../../reports/test-runs/2026-11-14/hr-policy/REPORT.md)
found complete evidence for 12 of 13 scored questions with Vector and 9 with Hybrid on one handbook.
It does not measure the benefit of lazy retrieval.

## What changes for a policy question

| Request | Proposed first route | Evidence requirement |
| --- | --- | --- |
| Define carryover | Vector | Find the applicable clause. |
| Who approves this transfer? | Graph or Hybrid | Cite the roster and approval rule. |
| Compare two rules or find a precise identifier | Hybrid | Preserve both facets and exact terms. |
| Which approvals recur across travel, expenses and procurement? | LazyGraphRAG candidate | Cover applicable rules and exceptions across policies. |
| Summarize this attachment | Vectorless when eligible | Stay within the supplied document. |

Reuse [intent signals](../../backend/core/intent_classifier.py) and measured route performance. Avoid an extra model call for routing.
Keep Hybrid for uncertain questions. Respect explicit modes and independent Vectorless controls.
Record the requested and actual routes, decision, fallback and evidence provenance.

1. **Index.** Link recurring noun phrases to revision-scoped source chunks in Neo4j. Group concepts by weighted co-occurrence without generating community summaries. Keep the existing typed graph available. Measure index and refresh overhead separately.
2. **Retrieve.** Start with authorized Chroma results. Explore related groups only when evidence is missing. Bound relevance tests, candidates, tokens, time and spend. Reuse [ranking and context selection](ADR-003-Retrieval-Orchestration.md). Cite source clauses and revisions. A concept link cannot establish policy precedence.
3. **Protect scope.** Apply workspace, caller, publication and effective-date restrictions at every stage, including recovery, model calls and citation. Exclude unverifiable evidence. Scheduled changes apply on time. An emergency publication must be retrievable on the first eligible query even while communities refresh.
4. **Stop safely.** If the index is stale or unavailable, use an allowed existing route within the remaining budget. Use sufficient verified evidence, request missing context or abstain. Show unresolved conflicts. Never silently substitute an inapplicable revision.

## Reference comparison

The supplied `ADR-NNN-lazy-concept-graph-retrieval.md` informed the experiment.
[Microsoft Research](https://www.microsoft.com/en-us/research/blog/lazygraphrag-setting-a-new-standard-for-quality-and-cost/)
compared global query costs against GraphRAG Global Search on 5,590 news articles. Those figures cannot predict KineGraph savings.

| Dimension | Reference approach | KineGraph decision and evidence needed |
| --- | --- | --- |
| Use case and rollout | Concept search for broad questions | Evaluate policy lookups through cross-document synthesis. Prove the cheaper controls first. |
| API and model | Route by query type and traverse communities | Preserve [caller controls](../../backend/app/models.py), typed relations, clause identity and revision boundaries. |
| Architecture | Vector seeds, concept groups and relevance checks | Isolate the lazy path behind an opt-in policy. Test source diversity before adding index complexity. |
| Performance and cost | Bound relevance tests | Bound all attempts. Measure mean retrieval cost and elapsed p95 against the current default. |
| Failure and privacy | Early stopping and access filtering | Exclude drafts and stale or unauthorized sources even on fallback. Verify freshness under updates. |
| Evaluation and governance | Compare budgets on a fixed corpus | Freeze versions, prices and cases. Compare with the lazy route disabled and use independent judging. |
| Operations and reproducibility | Concept extraction and community detection | Rehearse incremental refresh, replay and rollback. No dependency on a specific graph plugin or vendor release is assumed. |
| Alternatives and limits | Full GraphRAG would precompute summaries | Avoid adding summary refresh costs. Measure additional indexing work even if retrieval improves. |

## Budget and calibration

Measure the current default once on a separate calibration sample across all three workloads.
Review complete charges, elapsed times, timeouts and outliers. Agree on one maximum USD amount
and one maximum elapsed time in milliseconds per retrieval request. Freeze both before candidate testing.
These numbers are pending measurement. Dynamic allowances can grow within the ceilings when evidence is weak.

- Start at router entry and stop at final evidence selection. Use one deadline for concurrent branches.
- Reserve maximum charges before dispatch against one shared balance, including embedding, synonym, relevance, recovery, retry and fallback calls. Block work with an unknown upper bound. Keep unresolved charges reserved even after timeout.
- Count each actual attempt once. Use measured usage with versioned prices or auditable provider charges. Record unpriced compute separately. Incomplete accounting prevents a savings claim.
- Report indexing, answer generation, verification, judge expense and end-to-end latency separately. Billable inference needs separate approval.

## Comparison and adoption gates

Use a held-out multi-document policy corpus covering amendments, exceptions, emergency changes,
unseen documents, ambiguity and refusals. Keep the [Northwind handbook](../../use-cases/hr-policy-assistant/contract/benchmark.json)
as a single-document control. Test frequent updates before concurrent load.

Replay the same reviewed questions at different frequencies. These test weights do not estimate production traffic.

| Question type | Balanced | Lookup-heavy | Complex-heavy |
| --- | ---: | ---: | ---: |
| Lookups | 20% | 60% | 10% |
| Relationships and multi-hop | 20% | 10% | 20% |
| Comparisons and exact identifiers | 20% | 10% | 20% |
| Cross-document synthesis | 20% | 10% | 40% |
| Attachments | 20% | 10% | 10% |

Compare current default, pinned Hybrid, tuned Vector, Hybrid with per-source limits, existing adaptive routing,
and the proposed router with lazy search off, low and higher budgets. Hold corpus, filters, models, context
limit, cache, load and update schedule constant. Repeat paired runs and report uncertainty.
The denominator is the current default on the same held-out scenario under the same ceilings.

| Required result | Mean retrieval cost per submitted request | Retrieval p95 |
| --- | ---: | ---: |
| Balanced | At least 20% lower | At least 15% lower |
| Lookup-heavy | At most 5% higher | At most 5% higher |
| Complex-heavy | At most 5% higher | At most 5% higher |

Compute p95 from individual request durations within each workload. Both measures must pass independently.
No request may exceed either ceiling. Count failures and inappropriate abstentions. Missing evidence,
a zero denominator or inconclusive differences cannot establish improvement.

**Quality.** For every query type and scenario, preserve precision, recall, cited evidence coverage and judged correctness.
Require valid citations for every claim needing evidence. Reject unauthorized or inapplicable evidence
and incorrect precedence. Score appropriate refusals separately. Lazy search must measurably improve
cited coverage on eligible questions over the same router with lazy search disabled.

**Independent evaluation.** Check allowed revisions and evidence IDs deterministically. For every case,
give a distinct LLM judge the question, frozen references, expected outcome, retrieved evidence, answer
and citations. Hide route and cost. Check correctness, support, completeness, precedence, applicability
and clarification or refusal. Pin the rubric and verify actual model identities. Missing, failed or
malformed verdicts, model aliases that resolve to the generator and fallback scores block adoption.
A judge cannot override a deterministic failure.

**Rollback.** Disable lazy search to restore the comparison router. Disable the experimental router to
restore prior routing. Preserve source documents, published revisions and explicit modes. A benchmark
pass enables an adoption review. It does not authorize deployment.
