# 04 — Delivery & Verification Governance

Building an ML-backed product with strict data, legal, and UI invariants requires a delivery process that catches subtle regressions without grinding velocity to zero.

---

## Role Separation: Builder vs Independent Verifier

For any change that alters what a user, API consumer, or model sees:

```mermaid
flowchart LR
    Plan["Scoped Work Package (owned files + acceptance bars)"] --> Build["Builder (implement + focused regression tests)"]
    Build --> Verify["Independent Verifier (fresh context, own checks, behaviour review)"]
    Verify -->|"Blocking defect"| Build
    Verify -->|"Accepted"| Int["Integration & Full CI Gate"]
```

- **A builder never self-accepts behavioural changes.** The builder writes the implementation and focused regression tests, then hands off exact verification commands and counts.
- **An independent verifier inspects the built result without repairing it.** The verifier blocks only on broken behaviour, evidence-rule violations, legal/licence defects, or failing required checks—never on style nits.
- **Fast lane for non-behavioural changes:** Small CI, tooling, test-fixture, or documentation edits (<200 lines, zero change to user/model/API behaviour) bypass multi-round verification and are reviewed once at integration time.

---

## Guardrail Discipline: Avoid Check-Bloat

Early in complex projects, teams often over-invest in meta-tests that break on harmless edits. ImmobilienWert uses one simple rule:

> **Regression test per fix; registered CI guardrail only on recurrence.**

- Every behavioural bug fix ships with a focused regression test that executes the real path.
- A permanent repository-wide CI guardrail (custom lint script, negative fixture, or required-check registry entry) is added **only when the same class of defect occurs a second time**, citing both occurrences.
- Tests that merely compare prose to prose or assert that documentation IDs exist are prohibited.

---

## Pre-Registered Model Evaluations

Before running any candidate training or evaluation experiment:
1. Freeze the protocol, dataset SHA-256, split family, and pass/fail bars **before** computing numbers.
2. Score candidate and incumbent on the exact same ordered evaluation IDs.
3. Never relax a threshold, skip a failing test, or swap comparison pairs after seeing results. If a check fails due to missing input support, record it as `insufficient_evidence` / failed rather than quietly substituting rows.

---

## Frontend Verification: Journeys, Not Single Clicks

Single-click component tests miss the worst bugs in valuation UIs: stale async responses overwriting newer edits, postcode/coordinate contradictions, or discrepancies between what the API returned and what the UI rendered.

- Every stateful flow is verified by deterministic, multi-step browser journeys (network stubbed in CI; real stack driven during verification) that deliberately simulate user mistakes, corrections, and retries.
- Assertions verify **wire-vs-screen integrity**: the outbound request payload after the final user action must match the current form state, and the rendered price, interval, warnings, and citations must match the exact API response.
