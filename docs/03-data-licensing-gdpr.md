# 03 — Data Licensing, Provenance & GDPR

## Licensing as Runtime Infrastructure, Not a Spreadsheet

Public-sector geospatial and real-estate data in Germany spans incompatible licensing regimes:
- **Open without attribution:** `DL-DE-ZERO-2.0` (e.g., Berlin Geoportal land values, address coordinates).
- **Open with mandatory attribution:** `DL-DE-BY-2.0` (Destatis Zensus 2022, Brandenburg land values/schools), `CC BY 4.0` (GTFS transit feeds).
- **Share-alike on derived databases:** `ODbL 1.0` (OpenStreetMap postcode polygons, places, walking tables).
- **Restricted / Unclear / Non-commercial:** Scraped portals, research PDFs with unclear redistribution rights, or institutional-only feeds.

A static spreadsheet inevitably drifts out of sync with what the code actually loads. Instead, ImmobilienWert enforces licensing **at runtime** through a central source registry and load guard (`samples/licence_guard/`):

```mermaid
flowchart TD
    Open["Loader requests registered data path"] --> Check{"Registry status & commercial_use"}
    Check -->|"accepted + shippable licence"| Allow["Allow load"]
    Check -->|"prohibited / non_commercial"| DenyPerm["Refuse permanently (no override allowed)"]
    Check -->|"quarantined / unclear"| Viol{"Owned, unexpired dated violation?"}
    Viol -->|"Yes (temporary tracking)"| AllowWarn["Allow until deadline"]
    Viol -->|"No / Expired"| Deny["Refuse load & record Refusal"]
```

### Two Enforcement Modes
- **Mandatory data (`require()`):** Raises `SourceNotLoadableError` immediately. A training pipeline never silently trains on fewer sources than declared.
- **Optional enrichments (`check()`):** Returns a structured `Refusal` naming the path, source, status, commercial state, and whether the refusal reaches a product surface, allowing the service to degrade transparently and report it on `/health`.

### ODbL Share-Alike Boundary
Where OpenStreetMap postcode geometries or nearby-place tables create a **Derivative Database** under ODbL 1.0, the architecture tracks those tables explicitly in the registry and exposes a dedicated open-data download endpoint with required attribution notices (`© OpenStreetMap contributors`), keeping ODbL obligations explicit and auditable.

### Automated Attribution & Licence Drift Checks
- Every user-facing surface (web data-sources page, mobile credits screen, PDF report footnotes, map credits) reads from the same registry metadata rather than hand-edited copy.
- CI regenerates and checks the licence report against `source_registry.json`, failing builds if a new file is introduced without a verified licence state or if attribution drifts.

---

## GDPR & Valuation-Specific Privacy Design

Property valuation carries subtle privacy duties under GDPR—particularly **buyer-initiated lookups of third-party addresses**, where the person requesting an estimate is not the property owner.

### ADR-07: Tiered-Retention, Identity-Free Prediction Replay Ledger

- **Context:** Dispute resolution and auditing require the ability to replay a past valuation and prove what inputs produced it. However, retaining exact third-party street coordinates indefinitely alongside user identifiers conflicts with GDPR data minimization.
- **Decision (implemented in the prediction ledger):**
  - Keep the prediction ledger **identity-free**: no `user_id`, session identifier, or client IP column is stored on prediction ledger rows.
  - Use a **two-column tiered-retention model**:
    1. `replay_input` stores the exact full-precision request payload needed for deterministic replay and is **automatically nulled after 30 days**, leaving only non-reversible SHA-256 integrity hashes (`replay_input_sha256` and `property_fingerprint`).
    2. `input` retains sanitized request attributes with coordinates coarsened to 3 decimal places for 180 days.
  - For explicit user-saved history/re-valuation workflows (opt-in account feature), tag stored coordinates with coordinate precision so degraded or legacy rows fail closed rather than silently re-valuing at a different location.
  - Keep shareable valuation links free of raw user coordinates; public/shared views show coarse locality/postcode context and clearly disclose when an address was not embedded.
- **Proposed future extension:** Replaying directly from an immutable encoded feature snapshot (eliminating even short-term raw coordinate retention for replay) is documented as a follow-up architectural option pending sign-off.

### German Valuation Law Disclaimers
- Every screen and downloadable PDF labels the output as an automated statistical estimate—never an official appraisal (*Verkehrswertgutachten* under § 194 BauGB)—and visibly states the evidence basis, limitations, and route confidence.
