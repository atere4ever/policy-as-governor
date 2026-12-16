# Decision log

Append-only. To change a decision, add a new entry that supersedes it.
Status: Agreed | Superseded | Open.

| ID | Date | Decision | Options considered | Rationale | Evidence | Status |
|---|---|---|---|---|---|---|
| D-01 | 2026-12-16 | Generalise the Policy and Analytics layers before adding a third domain (option B) | A: fit Urban Mobility into the v1 schema; B: generalise first | A would make a third relabelled contagion model; B makes the contract the contribution | v1 coupling analysis in the spec | Agreed |
| D-02 | 2026-12-16 | Test reuse by an empty `git diff` of the shared core in the Urban Mobility commit plus a domain-literal search, not by file hashes | Hash comparison across runners; diff plus search | Every runner imports the same files on disk, so a hash check cannot fail | Spec, equivalence test section | Agreed |
| D-03 | 2026-12-16 | The shared core is `policy/`, `analytics/`, `dashboard/api_server.py` and `dashboard/app.py` | Core without `app.py`; core with it | Leaving the dashboard out would let a domain edit it unnoticed | Spec, coupling section | Agreed |
| D-04 | 2026-12-16 | Keep `AgentEvent` and do not rename `health_state`; the Aggregator reads a field as an attribute, then a mapping key | Rename to `state`; keep | v1 agents run unchanged, so equivalence stays strict | Spec, analytics contract | Agreed |
| D-05 | 2026-12-16 | A window indicator is null, not zero, when no event in the interval carries its field | Zero; null | A zero trip time would be a false value | Spec, analytics contract | Agreed |
| D-06 | 2026-12-16 | Bonferroni is the primary correction for the four mobility comparisons (alpha = 0.0125); Holm is a pre-registered sensitivity check | Bonferroni; Holm | Consistent with the CW2026 paper | Spec, evaluation plan | Agreed |
| D-07 | 2026-12-16 | Urban Mobility network: a grid with a river and two or three bridges | Open grid; ring-and-radial; river grid | Chokepoints make closures matter; reuses the grid geometry | Spec, mobility sketch | Agreed |
| D-08 | 2026-12-16 | Release as v2.0.0 with a new Figshare version under the same item (DOI 10.6084/m9.figshare.35326270) | New item; new version | Keeps one citable record | | Agreed |
| D-09 | 2026-12-16 | The audit log's override `fields` records the cleaned values (cells as sorted lists, numbers as floats), not the raw input | Raw input as in v1; cleaned values | Records what was actually applied. The v1 equivalence check compares `fields` after normalisation | `tests/test_policy_reference.py` | Agreed |
| D-10 | 2026-12-16 | Milestone 2 is based on the reviewed `policy-as-governor_v2_policy-layer.patch`, with five fixes | That patch; the alternative patch | Self-validating `LeverSpec`, per-grid cell bounds, broader tests | Review of 16 Dec | Agreed |
| D-11 | 2026-12-16 | v2 is developed in a private repository until v2.0.0. The journal paper structure is never committed to the code repository | Public branch; public code with private paper; private repo | The journal extension stays unpublished until submission | | Agreed |
| D-12 | 2026-12-16 | A refused override is recorded in the audit log as `override_refused` and consumes no `override_id` | Refuse silently in the API (v1); log in the Policy layer | Refusals are part of the governance record | `tests/test_policy_v2.py`, `tests/test_api.py` | Agreed |
| D-13 | 2026-12-16 | Declared levers are served by both `GET /levers` and `GET /status` | `/levers` only; `/status` only; both | `/status` meets spec goal 5; `/levers` is cheap for clients that only need the schema | `tests/test_api.py` | Agreed |
| D-14 | 2026-12-16 | Cell lever bounds come from the scenario's grid (`levers(cfg)`) | Fixed bounds; unbounded; from config | An out-of-grid cell is refused at load or override | `domains/_quadrants.py`, `tests/test_policy_v2.py` | Agreed |
