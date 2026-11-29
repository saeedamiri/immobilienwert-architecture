# ImmobilienWert | Founder case study

ImmobilienWert helps people exploring Berlin-area property compare locations, save scenarios, and understand an apartment estimate with its uncertainty and coverage.

I founded and built the product, setting its scope and owning the React client, Express API, FastAPI inference, data pipelines, and deployment. This public repository shares architecture decisions and runnable contract samples; the application code and trained artifacts are private.

**Explore:** [Open Khoone](https://khoone.de/) · [Decisions and tradeoffs](#decisions-and-tradeoffs) · [Run the samples](#inspect-the-proof)

**Scope and evidence:** Berlin and roughly 10–15 km of the Brandenburg commuter belt. Supported Berlin apartments use a row-level model trained on synthetic rows anchored to official aggregate reports; houses and belt apartments use lower-confidence aggregate/factor routes. No achieved-sale validation set is available, so case-level market accuracy remains unmeasured.

## How the system answers a request

```mermaid
flowchart LR
    C["Web / mobile client"] --> A["Express API"]
    A --> M["FastAPI inference"]
    A -->|save / replay| D["PostgreSQL: history / replay"]
    A -->|issue report| P["PDF from valuation snapshot"]
    M --> R["Route: Berlin flat / belt flat / house"]
    R --> V["Price + interval + coverage + warnings + provenance"]
    V --> A
    A -->|respond| C
    O["Offline data / training"] --> G["Role and licence gates"]
    G --> F["Versioned artifacts / reference data"]
    F --> M
```

The API passes one authoritative valuation response to the client and report path; the client renders its price and confidence directly. [System architecture](docs/01-system-architecture.md) details request handling, replay, routing, and PDF issuance.

## Decisions and tradeoffs

- **Evidence before a headline.** A random-split score on synthetic rows could mislead a product decision. I assigned row roles before fitting and restricted the five fitting surfaces and final scoring by purpose. That requires explicit row access throughout the pipeline. See the [evidence design](docs/02-ml-evidence-and-safety.md) and runnable [row-access refusals](samples/row_access_guard/).
- **Routes matched to evidence.** Supported Berlin apartments use the row-level model; houses and belt apartments use labelled, lower-confidence aggregate/factor routes. Maintaining several routes costs more, but coverage and warnings remain visible in each answer. See [route responsibilities](docs/01-system-architecture.md#core-layer-responsibilities).
- **One feature contract.** Training and serving can disagree on aliases, missing booleans, and unknown categories. A shared normalization boundary preserves missing values and marks unseen categories as unknown. Some inputs therefore degrade explicitly. Try the [parity cases](samples/feature_contract/).
- **Licence and privacy gates.** Commercial, attribution, and share-alike terms differ across geographic sources; a query may concern a third-party address. A load guard can refuse a source. Exact replay inputs expire after 30 days, while coarsened history has a 180-day retention path. Read the [data and privacy design](docs/03-data-licensing-gdpr.md) and [load-guard refusals](samples/licence_guard/).
- **Small runtime, consistent screen.** Compact serving snapshots and a slim inference import path move work to build time. A single client input reducer drops stale lookups; multi-step journeys check the request against the rendered result. See [serving design](docs/01-system-architecture.md#architectural-decision-records) and [verification approach](docs/04-delivery-governance.md#frontend-verification-journeys-not-single-clicks).

The [smooth spatial basis](docs/02-ml-evidence-and-safety.md#adr-05-replacing-discrete-neighbourhood-tree-splits-with-a-smooth-spatial-basis-experimental-candidate) remains an experimental candidate. Production integration awaits missing-input and multi-year coverage work.

## Inspect the proof

The three [`samples/`](samples/) modules use tiny synthetic fixtures to demonstrate row, feature, and licence contracts. Run them from the repository root:

```bash
python -m venv .venv
# Activate .venv for your shell, then:
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Start with a denied evaluation-row access in [row-access tests](samples/row_access_guard/test_row_access_guard.py), an unknown category and missing boolean in [feature-contract tests](samples/feature_contract/test_feature_contract.py), and a non-commercial or unregistered source refusal in [licence-guard tests](samples/licence_guard/test_licence_guard.py). The [delivery notes](docs/04-delivery-governance.md) explain how the private product separates implementation, independent verification, and evidence gates.

Released under the [MIT License](LICENSE).
