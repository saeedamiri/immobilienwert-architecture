# ImmobilienWert — System Architecture & ML Governance Showcase

Architectural documentation, decision records, and runnable governance primitives from **ImmobilienWert**, a full-stack real-estate valuation platform focused on **Berlin and its 10–15 km Brandenburg commuter belt**.

> **Scope & Honesty Note:** The production repository, trained model artifacts, and licensed/curated geospatial datasets remain private. This public repository contains only the architectural design, decision records, and three self-contained, runnable governance modules tested on tiny synthetic fixtures. Because Germany has no open individual achieved-sale register, the Berlin apartment model is trained on synthetic rows anchored to official aggregate market reports (`synthetic_silver` / `official_aggregate_silver`), while houses and belt apartments use explicitly lower-confidence aggregate/factor routes. None of the diagnostics described here claim transaction-level market accuracy.

---

## System at a Glance

```mermaid
flowchart LR
    Web["Web Client (React + TypeScript)"] --> API["Application API (Express + TypeScript)"]
    Mobile["Mobile Client (TypeScript + Capacitor)"] --> API
    API --> PG["PostgreSQL (Users, History, Replay Ledger)"]
    API --> PDF["Deterministic PDF Renderer"]
    API --> ML["ML Serving API (FastAPI + Python)"]
    ML --> Contract["Shared Feature Contract"]
    ML --> Guard["Runtime Licence Load Guard"]
    ML --> Art["Versioned Model Artifact + Calibrated Intervals"]
    Pipe["Offline ETL & Training Pipeline"] --> RowGuard["Role-Scoped Row Access Guard"]
    Pipe --> Contract
    Pipe --> Guard
    Pipe --> Art
```

### Key Architectural Constraints & Responses

| Domain | Hard Constraint | Architectural Response |
|---|---|---|
| **ML Integrity** | Leakage happens across 5 surfaces (model fit, encoder vocab, outcome priors, hyperparameter search, conformal calibration) — not just `model.fit()`. | A purpose-whitelisted `RoleRows` accessor that refuses to unwrap rows unless the caller declares a permitted purpose (`samples/row_access_guard/`). |
| **Train/Serve Parity** | Training pipelines and serving APIs quietly drift on aliases, missing booleans, and unknown categories. | A neutral `feature_contract` module imported by both layers without circular internals; unknown categories stay `"unknown"` and missing booleans stay `None`/`NaN` (`samples/feature_contract/`). |
| **Spatial Generalization** | Tree splits on discrete neighbourhood IDs (`Ortsteil`) caused sharp price cliffs across adjacent streets and failed on unseen neighbourhoods. | Experimental spatial architecture validated in bounded `leave-Ortsteil-out` diagnostics: removing discrete neighbourhood/coordinate tree splits in favour of a train-fitted smooth coordinate RBF basis plus a continuous `log(land_value)` residual (tracked for production integration after missing-input and multi-year coverage). |
| **Data Licensing & GDPR** | German public-sector datasets mix `DL-DE-ZERO-2.0`, `DL-DE-BY-2.0`, `CC BY 4.0`, `ODbL 1.0`, and non-commercial/unclear terms; third-party addresses are personal data. | A runtime `LoadGuard` enforces registry clearance before any file opens (`samples/licence_guard/`). The identity-free prediction ledger purges exact replay inputs after 30 days, retains coarsened inputs for 180 days, and keeps non-reversible SHA-256 fingerprints. |
| **Serving Footprint** | Geospatial enrichment + ML inference had to fit inside a **512 MiB** container budget without degrading answers. | Columnar address snapshots, compact polygon indices, single active land-value vintage, and excluding training-only ML libraries (`optuna`, `catboost`, `shap`) from the serving import graph. |
| **Client Reliability** | Async address lookups, map taps, and form edits caused out-of-order overwrites and mismatched price cards. | Single-writer client input state (one reducer discarding stale async writes) verified by deterministic multi-step Playwright journeys asserting outbound wire payloads against rendered UI. |

---

## Architecture Documents

1. **[01 — System Architecture](docs/01-system-architecture.md)**: Runtime topology, request/replay flow, route separation (apartments vs houses/belt), deterministic PDF issuance, and the 512 MiB memory architecture.
2. **[02 — ML Evidence Discipline & Spatial Design](docs/02-ml-evidence-and-safety.md)**: Evidence tiers, five-surface leakage prevention, fail-closed serving, conformal intervals, and the smooth spatial basis experiment.
3. **[03 — Data Licensing, Provenance & GDPR](docs/03-data-licensing-gdpr.md)**: Machine-enforced licence gating, ODbL derived-database boundary, attribution automation, and tiered-retention prediction replay.
4. **[04 — Delivery & Verification Governance](docs/04-delivery-governance.md)**: Independent builder/verifier separation, pre-registered evaluation gates, regression-test-per-fix vs recurrence guardrails, and journey-based E2E testing.

---

## Runnable Governance Samples

Every sample is self-contained, uses only tiny in-memory synthetic fixtures, and runs in under a second:

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows:     .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest -v
```

| Sample | What It Proves |
|---|---|
| [`samples/row_access_guard/`](samples/row_access_guard/) | Whitelist purpose matrix across all 5 fitting surfaces, immutable name-mangled row protection, evaluation-only column refusal, and exact ordered-ID comparison checks. |
| [`samples/feature_contract/`](samples/feature_contract/) | Neutral cross-layer schema normalization, fail-closed unknown category handling, missing-vs-false boolean separation, and strict training/serving parity assertions. |
| [`samples/licence_guard/`](samples/licence_guard/) | Path-normalized, fail-closed three-state runtime load gate (`allowed`, `permanently refused`, `refused unless owned & unexpired violation`), strict `require()` vs degradable `check()`, and refusal observability. |

---

## License

Released under the [MIT License](LICENSE).
