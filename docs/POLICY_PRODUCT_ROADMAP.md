# KineGraph policy product roadmap

Working draft for joint review, 21 November 2026.

## Product intent

Help people improve policies before publication, find the rule that applies to them, and revisit decisions when a commitment comes due or new evidence warrants attention. A finding earns its place when a person uses it to edit a policy, record a clarification, or request a review or amendment.

Measure the share of reviewed findings that lead to one of those actions. Count each finding once and show the underlying counts for draft and published policies separately. Keep unseen findings, dismissed suggestions, requested reviews, and completed changes distinguishable. Use accuracy, freshness, latency, availability, and cost to explain and improve the experience.

## High-level work

| Work | Intent and observable outcome |
|---|---|
| 1. Define examples and establish the baseline | Together, describe what the author, employee, and policy owner should see for a temporary change, a scheduled replacement, and an emergency override. Include cases where the system should stay quiet. Reuse the [HR policy demo](../use-cases/hr-policy-assistant/README.md) and its Vector and Hybrid comparisons. Record which behaviors are demonstrated and which still need evidence. |
| 2. Deliver the publication workflow | Support Validate → Clarify → Update → Publish. Tie each finding to the source clause and each accepted change to a revision. Capture scope, effective time, and explicit replacements. For temporary changes, distinguish an expiry from a commitment to review. Future rules become applicable on schedule. The first query after an emergency publication can find and cite the applicable change through vector and graph retrieval while broader clustering catches up. |
| 3. Deliver retrieval with clarification | Answer from the policy applicable to the question's date and scope. Cite the clause and show the relevant version or latest applicable change. Ask the person using KineGraph when their circumstances determine the answer. If two applicable sources still conflict, show both and explain the unresolved precedence. |
| 4. Deliver the changes and findings dashboard | Let people see what changed, who is affected, and when it takes effect. Give owners a way to act on due reviews, source-backed findings, and later evidence such as employee feedback. Connect each action or dismissal to the original finding. Start with recorded commitments, then assess inferred suggestions against human-reviewed examples. |
| 5. Prove where graph expansion earns its cost | Compare tuned vector-only, current hybrid, and budgeted lazy retrieval on the same frozen cases. Look for better cited evidence coverage within the same query-cost and p95 latency limits. Test frequent document updates first, then concurrent queries during updates. Check results by document type, including amendments, tables, and scans. Record update-to-searchable time as well as answer latency. |
| 6. Turn corrections into verified improvements | Trace a confirmed mistake to its source, such as extraction, policy selection, retrieval, or interpretation. Add a regression case and check the fix on unseen documents. Review missed useful findings alongside dismissed suggestions so low alert volume cannot hide poor coverage. |

## How we develop together

For each increment, the product owner brings a real decision and describes what a good outcome looks like. The agent proposes the smallest useful change, an acceptance example, a counterexample, and the assumption most likely to matter. We review the example together, implement the agreed behavior, and compare the result with the intent. New ideas can revise the intent or become a later increment. Record the reason when a product decision changes.

## Proposed first increment

An author submits “Breakfast options will be reduced temporarily to cut costs.” KineGraph points to “temporarily” and asks when the decision should be reviewed. The author adds a review date and publishes. An employee can retrieve the effective policy with its citation. On the review date, the dashboard resurfaces the original decision and its rationale. The accepted finding links to the actual edit. A draft that already includes a clear review date passes without a duplicate prompt, and reaching the review date leaves the published rule in force until an authorized change takes effect.

This example connects all three features. It can exercise the product outcome while the lazy retrieval benchmark proceeds independently.
