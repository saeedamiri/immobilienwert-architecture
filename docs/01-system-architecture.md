# 01 — System Architecture

## Runtime Topology

ImmobilienWert separates presentation, application orchestration, and statistical inference into distinct deployment units with explicit contracts between them:

```mermaid
sequenceDiagram
    participant Client as Web / Mobile Client
    participant API as Express API (TypeScript)
    participant DB as PostgreSQL
    participant ML as FastAPI ML Service (Python)

    Client->>API: Valuation request (canonical property fields + address)
    API->>API: Validate schema, enforce rate limit & auth/session
    API->>ML: Forward normalized request + end-user key
    ML->>ML: Resolve address, land value & geospatial context
    ML->>ML: Route (Berlin apartment / Belt apartment / House)
    ML-->>API: Price, calibrated interval, route, warnings, provenance
    API->>DB: Persist immutable replay ledger & usage event
    API-->>Client: Render authoritative response (zero client-side recalculation)
```

### Core Layer Responsibilities

1. **Clients (React Web + Cross-Platform Mobile — TypeScript core with Capacitor Android host):**
   - **Single-writer input state:** All user edits, postcode lookups, and map selections flow through one reducer. Fields that must agree (e.g., address + coordinate + precision) travel as one atomic value carrying the action that produced it; late async responses are dropped rather than overwriting newer intent.
   - **Zero price calculation in the client:** Prices, intervals, coverage labels, capability flags, and warnings are rendered strictly from the server response. Neither the frontend nor Express contains price multipliers or fallback formulas.

2. **Application API (Express + TypeScript + PostgreSQL):**
   - Owns authentication, anonymous session caps, rate limiting, prediction persistence, history replay, area exploration, and deterministic PDF issuance.
   - **One prediction path:** Single valuations, batch endpoints, and explanation requests share one transport and normalization pipeline so numbers shown on screen, in explanations, and in issued PDFs agree identically.

3. **ML Inference Service (FastAPI + Python):**
   - Artifact-driven: reads `active_model.json` at startup, loads the versioned artifact (`model.joblib`, `features.json`, `config.json`, `metrics.json`, `model_card.json`), and returns HTTP 200 on `/health` only once required reference tables pass licence and integrity checks (responding `503` degraded otherwise).
   - **Explicit route separation instead of one overclaimed model:**
     - **Berlin apartments (supported range):** Row-level gradient-boosted model (`log1p(EUR/m2)` target) with calibrated prediction intervals and explicit domain/warning metadata.
     - **Brandenburg commuter-belt apartments:** Separate aggregate-calibrated, lower-confidence route backed by published official market-report cells.
     - **Houses (Berlin and commuter belt):** Explicitly lower-confidence aggregate/factor routes calibrated from official valuation factors and reference cells, never misrepresented as a transaction-grade row-level AVM.

---

## Architectural Decision Records

### ADR-01: Fit Geospatial ML Serving Inside 512 MiB RAM

- **Context:** Cloud hosting on a 512 MiB container plan caused OOM risk when loading address registers, multi-vintage land-value polygons (`Bodenrichtwerte`), and training-time Python libraries at startup.
- **Decision:**
  1. Store serving address snapshots in compact columnar arrays rather than row-oriented dicts/frames.
  2. Load only the active land-value vintage needed by the promoted artifact family.
  3. Keep heavy training/experimentation dependencies (`optuna`, `catboost`, `shap`) strictly out of the serving import graph.
  4. Verify byte-identical prediction outputs before and after memory compaction via frozen reference-prediction regression tests.
- **Trade-off:** Slightly more preprocessing at build time to emit compact serving snapshots, in exchange for predictable low-memory startups and lower hosting costs.

### ADR-02: Deterministic Offline PDF Issuance

- **Context:** Users expect downloadable area briefs and valuation dossiers that match what they saw on screen and carry proper German valuation disclaimers and data credits.
- **Decision:**
  - Render real PDFs deterministically offline from an immutable valuation snapshot (never browser "print-to-PDF" HTML downloads).
  - Bind every issued document to the answering model artifact version, evidence tier, and pre-checked source citations; refuse issuance server-side if required metadata or competence/release gates fail.
  - Keep issued bytes immutable once generated.

### ADR-03: One Distance Implementation, One-Metre Decisions

- **Context:** Subtle floating-point or projection differences across geocoding, land-value polygon lookup, and nearby-place matching caused non-deterministic boundary ties.
- **Decision:**
  - Standardize on one shared geodesic/projected distance helper across the repository.
  - Make spatial inclusion and nearest-match comparisons at one-metre resolution; refuse exact residual ties by name rather than breaking ties by arbitrary list order.
