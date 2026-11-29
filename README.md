# ImmobilienWert | Founder case study

**Berlin-area property intelligence with estimates that state what the data can support.** ImmobilienWert helps people considering a property explore apartment estimates, compare areas, save scenarios, and take away a PDF report. The hard product question was how to offer a useful estimate when individual achieved-sale records are not openly available and some geographic data cannot be freely reused.

I founded the project and led the product and technical work across the web client, application API, inference service, data pipelines, and deployment. This repository shows the decisions behind that system and small runnable examples of its safeguards. The application code, trained artifacts, and curated datasets are private.

| At a glance | Current boundary |
| --- | --- |
| Geography | Berlin and roughly 10–15 km of the Brandenburg commuter belt. |
| Berlin apartments | A row-level model trained on **synthetic rows anchored to official aggregate market reports**, with route, interval, coverage, and warnings returned by the service. |
| Houses and belt apartments | Separate, explicitly lower-confidence aggregate/factor routes. They are not transaction-grade house or belt apartment models. |
| Evidence | Synthetic and official aggregate checks support engineering and segment-level claims, **not achieved-sale, case-level market accuracy**. No real achieved-sale golden set is present here. |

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

The API passes one authoritative valuation response to the client and report path; the client does not recalculate price or confidence. [System architecture](docs/01-system-architecture.md) details request handling, replay, routing, and PDF issuance.

## Decisions and tradeoffs

- **Evidence before a headline.** A random-split score on synthetic rows would be easy to mistake for market accuracy. I assigned row roles before fitting and restricted the five fitting surfaces and final scoring by purpose. That limits which claims we can make and requires explicit row access throughout the pipeline. See the [evidence design](docs/02-ml-evidence-and-safety.md) and runnable [row-access refusals](samples/row_access_guard/).
- **Routes matched to evidence.** Supported Berlin apartments use the row-level model; houses and belt apartments use labelled, lower-confidence aggregate/factor routes. Maintaining several routes costs more, but coverage and warnings remain visible in each answer. See [route responsibilities](docs/01-system-architecture.md#core-layer-responsibilities).
- **One feature contract.** Training and serving can disagree on aliases, missing booleans, and unknown categories. A shared normalization boundary preserves missing values and refuses to turn an unseen category into a known priced one. Some inputs therefore degrade explicitly. Try the [parity cases](samples/feature_contract/).
- **Licence and privacy gates.** Commercial, attribution, and share-alike terms differ across geographic sources; a query may concern a third-party address. A load guard can refuse a source, while exact replay inputs expire sooner than coarse history. This trades unlimited replay for bounded location retention. Read the [data and privacy design](docs/03-data-licensing-gdpr.md) and [load-guard refusals](samples/licence_guard/).
- **Small runtime, consistent screen.** Compact serving snapshots and a slim inference import path move work to build time. A single client input reducer drops stale lookups; multi-step journeys check the request against the rendered result. See [serving design](docs/01-system-architecture.md#architectural-decision-records) and [verification approach](docs/04-delivery-governance.md#frontend-verification-journeys-not-single-clicks).

The smooth spatial basis discussed in the [ML design](docs/02-ml-evidence-and-safety.md#adr-05-replacing-discrete-neighbourhood-tree-splits-with-a-smooth-spatial-basis-experimental-candidate) is an **experimental candidate**, not the active apartment route. Its bounded synthetic diagnostics do not establish Berlin market accuracy.

## Inspect the proof

The three [`samples/`](samples/) modules are self-contained teaching extracts with tiny synthetic fixtures. They demonstrate enforceable contracts, not the private application's end-to-end operation or valuation quality. From the repository root:

```bash
python -m venv .venv
# Activate .venv for your shell, then:
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Start with a denied evaluation-row access in [row-access tests](samples/row_access_guard/test_row_access_guard.py), an unknown category and missing boolean in [feature-contract tests](samples/feature_contract/test_feature_contract.py), and a non-commercial or unregistered source refusal in [licence-guard tests](samples/licence_guard/test_licence_guard.py). The [delivery notes](docs/04-delivery-governance.md) explain how the private product separates implementation, independent verification, and evidence gates.

This public repository contains no achieved-sale validation set or published artifact metric with which to substantiate a transaction-level accuracy claim. The design documents describe product architecture; the sample tests prove only their stated contracts.

Released under the [MIT License](LICENSE).
