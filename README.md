# Policy-as-Governor

Code accompanying *Policy-as-Governor: A Runtime Governance Architecture for Interactive Policy Experimentation in
Multi-Agent Cyberworlds* (O. Atere, T. Eldabi, I. Mehmood; University of Bradford; 2026 International Conference on
Cyberworlds, paper 4484), and its v2 extension. Policy is externalised as an immutable per-tick `PolicyState`
snapshot, so it can change while a multi-agent simulation is running, without restarting it and without touching
agent or environment code.

The simulations are synthetic and uncalibrated: demonstrations of the architecture, not forecasts.

## Versions

| Version | What it is |
|---|---|
| v1.0.0 | The code behind the CW2026 paper: two domains (Public Health, Economic Shock) on a shared Policy layer and Aggregator. |
| v2.0.0 | A domain-agnostic contract: a domain declares its levers (`LeverSpec`) and indicators (`IndicatorSpec`), and the shared core names no domain concept. Every v1.0.0 result is reproduced byte for byte, and a third, structurally different domain, Urban Mobility, runs on the same core with no change to it. |
| v2.1.0 | A second dashboard, `dashboard/shiny_app.py` (Shiny for Python), a client of the same API beside the Streamlit one. No change to the shared core. |

What changed in v2, and the evidence for each claim, is in `CHANGELOG.md`, `PROVENANCE.md` and `docs/programme/`.

## Layout

```
policy/        Policy layer: LeverSpec, PolicyState snapshot, overrides, refusals, audit log    (shared core)
analytics/     IndicatorSpec, telemetry buffer, interval-batched Aggregator                     (shared core)
dashboard/     api_server.py (/levers /indicators /status /override /events), app.py (Streamlit) (shared core)
               shiny_app.py (Shiny for Python: a second client of the same API; not core)
domains/       Domain declarations: public_health.py, economic_shock.py, urban_mobility.py
agents/        agent.py (Public Health), economic_agent.py (Economic Shock), commuter.py (Urban Mobility)
environment/   grid.py, market.py, road_network.py, transit.py
scenarios/     Orchestrators: run_scenario.py, run_scenario_economic.py, run_scenario_mobility.py
config/        YAML scenarios; config/mobility/ holds M1-M5 and the frozen evaluation plan (FREEZE.sha256)
replication/   30-seed sweeps and analyses: v1 (analyse.py) and Urban Mobility (*_mobility.py, outputs_mobility/)
benchmark/     H3 decoupling-overhead benchmark; h3_v2_vs_v1.py times v1.0.0 and v2 together
tests/         The test suite (tests/run_all.py), v1.0.0 equivalence checks, reference copies of v1 layers
demo/          Recorded runs: Public Health seed 16 (v1) and Urban Mobility seed 1000 (live override)
docs/          ARCHITECTURE.md (v1 design); programme/ (v2 backlog, decisions, evidence and QA registers)
serve_demo.py  Paced live run for the dashboard     record_run.py, record_run_mobility.py  Recorded live runs
```

The shared core is `policy/`, `analytics/`, `dashboard/api_server.py` and `dashboard/app.py`. Run everything from
the repository root (configs and output paths are relative).

## Install

```
pip install --require-hashes -r requirements.lock
```

Python 3.12 and 3.13 are tested. `requirements.lock` is the universal, hashed lockfile for reproducible installs across platforms; `requirements.txt` remains the readable list of direct dependencies and lower bounds.

## Common tasks

| Task | Command |
|---|---|
| One scenario, batch | `python scenarios/run_scenario.py config/scenario_1_baseline.yaml` |
| Economic Shock scenario | `python scenarios/run_scenario_economic.py config/economic_s1_baseline.yaml` |
| Urban Mobility scenario | `python scenarios/run_scenario_mobility.py config/mobility/M1_baseline.yaml` |
| 30-seed sweeps (v1 domains) | `python replication/run_replication.py` and `python replication/run_replication_economic.py` |
| CW2026 paper statistics | `python replication/analyse.py` |
| Urban Mobility: baseline sanity check | `python replication/sanity_mobility.py` |
| Urban Mobility: M1-M5 and analysis | `python replication/run_replication_mobility.py`, then `python replication/analyse_mobility.py` |
| Live dashboard demo | Terminal 1: `python serve_demo.py --wait`. Terminal 2: `streamlit run dashboard/app.py` |
| Live dashboard demo, Shiny for Python | Terminal 1: `python serve_demo.py --wait`. Terminal 2: `shiny run dashboard/shiny_app.py --port 8001`. Either dashboard can watch the same run |
| All tests | `python tests/run_all.py` |
| v1.0.0 equivalence | `python tests/equivalence_vs_v1.py --v1 <v1.0.0 checkout>` and `python tests/output_equivalence_vs_v1.py --v1 <v1.0.0 checkout>` |
| H3 benchmark, v1.0.0 alongside | `python benchmark/h3_v2_vs_v1.py --v1 <v1.0.0 checkout>` (minutes; close other applications) |

A v1.0.0 checkout: `git worktree add ../pag-v1 v1.0.0`. The Urban Mobility runner refuses to run unless every file of
the frozen evaluation plan matches `config/mobility/FREEZE.sha256` and, in a git checkout, the commit tagged
`m5-freeze`. In the live demo, drag the slider to 0.8 and press "Apply policy override" after the infected curve
crosses the dashed line; `GET http://127.0.0.1:8000/events` shows the audit trail. The API listens on localhost only
and has no authentication.

## Results in brief

- **CW2026 (v1.0.0):** as reported in the paper; `replication/analyse.py` reproduces its tables. Public Health S2 vs S3
  is reported in the paper as p = 0.045; the exact paired value is 0.0459.
- **v1 on v2:** all 210 replication runs, 23 output files, the audit logs and the seed-16 demo reproduce v1.0.0
  exactly, checked in CI on every push. So do the Aggregator's snapshots: 13,650 from the 210 runs at two aggregation
  intervals (in CI), and a further 40,950 from the runs' recorded event streams replayed at three intervals.
- **Urban Mobility (pre-registered, 30 paired seeds, every result reported):** mean trip time against the baseline:
  zone closure +0.86 ticks, congestion charge +5.45, doubled transit capacity -5.78, off-peak campaign -1.47. Three
  of the four moved as predicted; under the congestion charge, mean car trip time rose where a fall was predicted
  (`replication/outputs_mobility/results_mobility.md`; an exploratory account is in `exploratory_M3_legs.md`).
- **Decoupling overhead (H3):** on one quiet machine, v2's decoupled path costs about 2 to 3 percentage points more
  than v1.0.0's measured alongside (v1.0.0 7 to 8%, v2 10 to 11% at 1,000 to 10,000 agents); in absolute time v2 is
  1 to 2% slower on the synchronous path and about 4% on the decoupled path, so the extra cost is in the generic
  Aggregator (`benchmark/h3_absolute_times.py`). A run on a laptop was too noisy to read
  (`benchmark/outputs/h3_v2_vs_v1_*`). The paper's Table VII run is `benchmark/outputs/benchmark_results.csv`.

## Limitations

- All three domains are synthetic and uncalibrated, with simple heuristic rules: they compare mechanisms, not real
  systems, and support no forecast.
- Under the congestion charge (M3), mean car trip time rose where a fall was predicted, so M3 confirmed its prediction
  only in part. The leg-by-leg account of why is exploratory, not a tested result.
- The decoupling benchmark is single-process, and the v2 figure rests on one quiet run on one machine; a run on a
  laptop was too noisy to read.
- Tested on Linux (CI, Python 3.13) and Windows (Python 3.12); not on macOS.
- There was no independent code review; assurance rests on the automated suite, the v1.0.0 equivalence checks and CI.
- The API has no authentication and binds to 127.0.0.1: do not expose it to a network.
- The dashboard was checked in a real browser by hand, not in CI, and the automated checks of the live override are
  single-threaded; one recorded live run covers the threaded case.
- Streamlit dashboard: Apply sends only the levers moved on that page, so a page cannot silently undo another
  page's override; but its controls start at the declared defaults, not necessarily the policy in force. One
  operator page per run is still safest, and the page warns to check Policy state before applying.
- Public Health and Economic Shock updates are sequential within a tick, not synchronous: occupancy is last
  tick's positions, but health/distress state is read live from shared agent objects as agents step in list
  (ID) order. Infection or recovery can therefore propagate within the tick, and early-ID agents act on a
  different within-tick world from late-ID agents. This is the semantics the published runs used; it is
  documented, not changed, so results remain comparable.

Each limitation, and how it is disposed of for v2.0.0, is in `docs/programme/RELEASE_CONDITIONS.md` (DEC-044) and
`docs/programme/QA_REGISTER.md`.

## Licence and citation

Licence: MIT (see `LICENSE`). To cite, see `CITATION.cff` (GitHub's "Cite this repository" button reads it). The
archived releases are at DOI [10.6084/m9.figshare.35326270](https://doi.org/10.6084/m9.figshare.35326270).
