# Policy-as-Governor: code for CW2026 paper 4484

Code accompanying *Policy-as-Governor: A Runtime Governance Architecture for Interactive Policy Experimentation in
Multi-Agent Cyberworlds* (O. Atere, T. Eldabi, I. Mehmood; University of Bradford; 2026 International Conference on
Cyberworlds). Policy is externalised as an immutable per-tick `PolicyState` snapshot, so it can change while a
multi-agent simulation is running, without restarting it and without touching agent or environment code.

The simulations are synthetic and uncalibrated proof-of-concept demonstrations, not forecasts.

## Layout

```
policy/        Policy layer: PolicyState snapshot, overrides, audit log
agents/        agent.py (Public Health), economic_agent.py (Economic Shock)
environment/   grid.py, market.py
analytics/     telemetry.py (buffer, interval-batched aggregator)
scenarios/     Orchestrators: run_scenario.py, run_scenario_economic.py  (the engine)
dashboard/     api_server.py (interface: /status /override /events), app.py (Streamlit)
config/        YAML scenarios (Public Health S1-S3, Economic Shock S1-S4, API test)
replication/   30-seed sweeps, analyse.py (paper statistics), outputs/, outputs_economic/
benchmark/     H3 decoupling-overhead benchmark and its results
tests/         Test scripts and the original policy layer (see PROVENANCE.md)
demo/          Replay pages (v2 and the revised interactive version) and the recorded run (seed 16) they replay
docs/          ARCHITECTURE.md
serve_demo.py  Paced live run for the dashboard      record_run.py  Log a run's /status readings
```

Run everything from the repository root (configs and output paths are relative). More detail: `docs/ARCHITECTURE.md`.

## Install

```
pip install -r requirements.txt        # Python 3.13 was used; see the file for tested versions
```

## Common tasks

| Task | Command |
|---|---|
| One scenario, batch | `python scenarios/run_scenario.py config/scenario_1_baseline.yaml` |
| Economic Shock scenario | `python scenarios/run_scenario_economic.py config/economic_s1_baseline.yaml` |
| 30-seed sweeps | `python replication/run_replication.py` and `python replication/run_replication_economic.py` |
| Paper statistics | `python replication/analyse.py` |
| Live dashboard demo | Terminal 1: `python serve_demo.py --wait` (paced; press Enter once the dashboard is open). Terminal 2: `streamlit run dashboard/app.py` |
| Same, unpaced | `python scenarios/run_scenario.py config/scenario_1_baseline.yaml --api` (finishes in seconds) |
| All tests | `python tests/run_all.py` |
| Benchmark | `python benchmark/run_benchmark.py` (long-running) |

In the live demo, drag the slider to 0.8 and press "Apply policy override" after the infected curve crosses the
dashed line. `GET http://127.0.0.1:8000/events` shows the audit trail. The API listens on localhost only and has no
authentication.

## Reproducibility

- Replications use seeds 0-29; the raw per-tick infected counts per seed are in `replication/outputs*/`.
- `replication/analyse.py` reproduces the paper's tables from those files (paired t-tests, Bonferroni).
  One last-digit difference: Public Health S2 vs S3 is reported in the paper as p = 0.045; the exact paired value is 0.0459.
- The Economic Shock CSVs in `replication/outputs_economic/` were regenerated for this package (they were not in the
  supplied scaffold); they match the paper's statistics and are identical under the original and the current policy layer.
- Scenarios S1 and S3 are numerically identical across the two domains by construction (same seed, size, rates and schedule).

## Changes after the paper's evaluation

Three files differ from the versions used for the paper's results: `policy/policy_layer.py`, `dashboard/api_server.py`,
`dashboard/app.py`. All outputs are unchanged. What changed, and the hashes of both versions, are in `PROVENANCE.md`.

## Limitations

Both domains are synthetic and use simple heuristic decision rules. The benchmark is single-process. `benchmark/outputs/benchmark_results.csv` is the run reported in the paper (Table VII, 4-7% overhead);
`benchmark_results_rerun.csv` is a later run on a different machine load (2.6-6.4%). Timings vary by machine; the picture is the same.
The benchmark was not re-run for this package. `demo/` holds one recorded run (seed 16), used to demonstrate the interaction, not evidence of an effect;
the statistical evidence is the 30-seed replication.

## Licence and citation

Licence: MIT (see `LICENSE`). To cite the paper, see `CITATION.cff` (GitHub's "Cite this repository" button reads it).
