# 02 — ML Evidence Discipline & Spatial Design

## The Core Problem: Honest Valuation Without an Open Transaction Register

Germany does not publish an open, individual achieved-sale register. Many real-estate ML prototypes quietly hide this gap by training on scraped asking prices or synthetic data and quoting random-split accuracy as "market accuracy."

ImmobilienWert enforces the opposite posture: **structural evidence discipline**, enforced in code and CI rather than left to conventions.

---

## Five-Surface Leakage Prevention

A common ML failure mode is guarding `model.fit()` against test rows while leaking those same rows through preprocessing or calibration. Every row carries exactly one immutable role assigned by stable ID **before anything is fitted**:

| Purpose | Permitted Roles |
|---|---|
| Model fitting | `train` |
| Encoder vocabulary & numeric range fitting | `train` |
| Outcome-derived prior & comparable compilation | `train` |
| Hyperparameter selection & early stopping | `train`, `validation` |
| Conformal / prediction-interval calibration | `calibration` |
| Final scoring & reported metrics | `evaluation` |
| Training-vs-serving wiring parity check | `evaluation` |

See [`samples/row_access_guard/`](../samples/row_access_guard/) for a runnable extraction of this boundary:
- Rows travel wrapped in `RoleRows` with an immutable, name-mangled record store (`_RoleRows__records`) and no `.records` / `.frame` shortcut.
- Callers must declare an explicit purpose (`rows.for_purpose(MODEL_FIT)`), which validates against a whitelist matrix and refuses unknown purposes by default.
- Evaluation-only columns (such as noise-free synthetic targets) are refused anywhere a feature or training frame is constructed.
- Candidate-vs-incumbent comparisons assert identical ordered row IDs and dataset hashes before scoring.

---

## Tiered Evidence Reporting

Every reported metric is tagged with its evidence tier and never merged into a single headline:

| Evidence Tier | Meaning | What It Can Support |
|---|---|---|
| `real_golden` | Untouched, rights-cleared achieved-sale rows | Market accuracy claims (not currently held in the repository) |
| `real_listing_holdout` | Untouched asking-price rows | Asking-price alignment only, never sale-price accuracy |
| `official_aggregate_silver` | Comparison against published official segment cells | Level and trend agreement, never case-level accuracy |
| `synthetic_silver` | Held-out rows from an independent synthetic world | Contract, generalization, and behavioural diagnostics |
| `engineering_contract` | Fixed-input / mechanical invariance checks | Correctness of serving/encoding mechanics only |

Similarly, **random splits** are treated as diagnostic-only. Because nearby coordinates share neighbourhood priors, **leave-neighbourhood-out (`leave-Ortsteil-out`)** and **forward temporal holdouts** are required to measure true spatial and temporal generalization.

---

## Architectural Decision Records

### ADR-04: Fail Closed, Never Invent Favourable Defaults

- **Context:** Defaulting a missing building condition to `"good"`, coercing an unstated boolean (`has_lift: None`) to `False`, or snapping an unseen category to the nearest known label silently biases valuations upward or hides missing evidence.
- **Decision:**
  - Unknown categories normalize to explicit `"unknown"` (never silently dropped or mapped to a priced category).
  - Missing booleans stay `None` / `NaN` across both training and serving (`samples/feature_contract/`).
  - No hard-coded EUR or percentage modifiers exist in preprocessing or serving; every price effect must come through a versioned artifact or an explicitly labelled, published official factor route.
  - Missing land values or out-of-coverage coordinates yield explicit warnings or named refusals rather than falling back to a neighbouring jurisdiction.

### ADR-05: Replacing Discrete Neighbourhood Tree Splits With a Smooth Spatial Basis (Experimental Candidate)

- **Context:** Diagnostic matched-pair testing across adjacent streets straddling Berlin `Ortsteil` boundaries revealed sharp, unsupported price jumps when identical flats sat on opposite sides of an administrative border with similar land values (`Bodenrichtwert`) and neighbourhood grades (`Wohnlage`). Removing the discrete `ortsteil` input isolated most of the jump directly to hard tree splits on neighbourhood IDs and raw coordinates. The active production apartment artifact still uses LightGBM with `ortsteil` and raw coordinates while the replacement candidate is under development.
- **Proposed architecture (validated in bounded single-year `leave-Ortsteil-out` experiments):**
  1. Remove `ortsteil`, raw `(latitude, longitude)`, and `land_value` from the main tree model so the tree learns structural and amenity effects without overfitting administrative borders.
  2. Fit a smooth, train-only radial basis function (RBF) coordinate surface plus a continuous `log(land_value)` ridge residual on the tree's residuals.
  3. Calibrate prediction intervals strictly on the disjoint `calibration` role.
- **Observed diagnostic findings (bounded single-year synthetic diagnostic, `leave-Ortsteil-out`; not yet promoted):**
  - Substantially lower grouped error and narrower calibrated 90% intervals compared to a control tree with `ortsteil`/coordinates.
  - The original frozen-flat pair gate failed with `insufficient_evidence` because the local prototype refused unstated optional fields; in a separate **hypothetical fixed-profile replay** with complete attributes, the smooth candidate reduced the cross-border jump on all supported comparable pairs while preserving within-neighbourhood variation by land value and `Wohnlage` (descriptive fixed-scenario response only; no causal BRW or `Wohnlage` effect is claimed).
  - **Open engineering requirements before production rollout:** Extending the smooth spatial candidate to handle missing/unstated optional attributes cleanly, unifying multi-year temporal handling without violating forward holdout seals, and wiring full production interval calibration.

### ADR-06: No Monotonic Constraints on Size (`EUR/m2`) or Build Year

- **Context:** Tempting heuristics like forcing `price/m2` to increase monotonically with living area or build year fail economic reality in German cities.
- **Decision:** Explicitly forbid monotonic constraints on `living_area` (per-m2 prices typically curve downward for larger flats) and `year_built` (German urban markets exhibit non-monotonic vintage curves such as pre-war *Altbau* vs post-war blocks).
