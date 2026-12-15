# Provenance

The paper's results were produced with the files as supplied (the *original* column). After submission the three files marked MODIFIED were changed; every other file is byte-identical to the original. The original `policy_layer.py` is kept in `tests/policy_layer_orig.py` (hash below).

## What changed and why

- `policy/policy_layer.py`: pending overrides are read as one consistent copy under a lock (a multi-field override can no longer be seen half-applied); schedule keys are normalised to integers; an append-only audit log records, for each override, the tick it was issued during and the tick of the first snapshot that contained it; new read-only `peek_state()`.
- `dashboard/api_server.py`: `/status` uses `peek_state()`; `/override` returns `issued_during_tick`; new `GET /events`; range-checked override fields; binds to 127.0.0.1 by default; the unsupported direct-run block was replaced with an explanatory message.
- `dashboard/app.py`: new wording and layout (system state and policy state shown separately; override status; marker at the issue tick), rewritten against the real API.

## Evidence that results are unchanged

With the modified policy layer, re-running the full 30-seed replication reproduced the shipped CSVs byte for byte (Public Health S1-S3 raw and summary files) and gave identical Economic Shock outputs to the original layer (S1-S4). `tests/test_reproducibility.py` re-checks a subset; `tests/test_paper_numbers.py` checks the statistics against the paper.

## SHA-256

| File | Status | Original | Packaged |
|---|---|---|---|
| `policy/policy_layer.py` | MODIFIED (audit trail, lock) | `c07d3db8e5cd3052…` | `d5b526b3fef3ed53…` |
| `dashboard/api_server.py` | MODIFIED | `1246175a182af581…` | `99c8b5022991fdb8…` |
| `dashboard/app.py` | MODIFIED | `0b548cf5fd068ee7…` | `2269664c37dfa5c8…` |
| `analytics/telemetry.py` | unchanged | `66241055d2c48e2d…` | `66241055d2c48e2d…` |
| `agents/agent.py` | unchanged | `d85c6be9e0a57a87…` | `d85c6be9e0a57a87…` |
| `agents/economic_agent.py` | unchanged | `5e2567bf5c992cd4…` | `5e2567bf5c992cd4…` |
| `environment/grid.py` | unchanged | `614c8d2f68166f00…` | `614c8d2f68166f00…` |
| `environment/market.py` | unchanged | `e0b7400947c2628a…` | `e0b7400947c2628a…` |
| `scenarios/run_scenario.py` | unchanged | `136fbb77b509c094…` | `136fbb77b509c094…` |
| `scenarios/run_scenario_economic.py` | unchanged | `7be4308fa5f4c667…` | `7be4308fa5f4c667…` |

Full hashes:

```
c07d3db8e5cd305234f11e7b021c4f7f7eba98c6d00378e6ad576879d40c9fe9  original  policy/policy_layer.py
d5b526b3fef3ed53701b267d7ddb5610b7cfc8de7c614fe7d05a096bc4927721  packaged  policy/policy_layer.py
1246175a182af581eeae35e657e7739d3bf886b7d61ccc49f73602dc81820880  original  dashboard/api_server.py
99c8b5022991fdb84b03b462c661da4d1c95210f6f0fa9ac1938fa78f34e4f6c  packaged  dashboard/api_server.py
0b548cf5fd068ee7c65419777c2baa81502e93d268ee44aae22233a81af08498  original  dashboard/app.py
2269664c37dfa5c88ec59ed98aea3ce7f07ad72938d592468cf8f779eef5ad6b  packaged  dashboard/app.py
66241055d2c48e2d5e84b68bb1f8e4307820abbcb7e130ee45a48b62f801159d  original  analytics/telemetry.py
66241055d2c48e2d5e84b68bb1f8e4307820abbcb7e130ee45a48b62f801159d  packaged  analytics/telemetry.py
d85c6be9e0a57a874cf1945ade9a792e0cb2733b365febaeb8798ff092f9e2c0  original  agents/agent.py
d85c6be9e0a57a874cf1945ade9a792e0cb2733b365febaeb8798ff092f9e2c0  packaged  agents/agent.py
5e2567bf5c992cd44e7dec26dfee4e1fc90ced4997aa336c644320488a5ca348  original  agents/economic_agent.py
5e2567bf5c992cd44e7dec26dfee4e1fc90ced4997aa336c644320488a5ca348  packaged  agents/economic_agent.py
614c8d2f68166f00d027e8458158f1d525d753cf3be98043f680fbe3e5a951ac  original  environment/grid.py
614c8d2f68166f00d027e8458158f1d525d753cf3be98043f680fbe3e5a951ac  packaged  environment/grid.py
e0b7400947c2628a61303b55b069507f70e0d36d1aa2bfeba1e9fb1387dc8493  original  environment/market.py
e0b7400947c2628a61303b55b069507f70e0d36d1aa2bfeba1e9fb1387dc8493  packaged  environment/market.py
136fbb77b509c094d9147a4d390fcad8124e25856a30cb3f2f5e964accdf4cbe  original  scenarios/run_scenario.py
136fbb77b509c094d9147a4d390fcad8124e25856a30cb3f2f5e964accdf4cbe  packaged  scenarios/run_scenario.py
7be4308fa5f4c6673fb320149f1f679463918e6c7b3ada7b336be237aa3695dd  original  scenarios/run_scenario_economic.py
7be4308fa5f4c6673fb320149f1f679463918e6c7b3ada7b336be237aa3695dd  packaged  scenarios/run_scenario_economic.py
```

Equal original and packaged hashes mean the file is unchanged. `tests/policy_layer_orig.py` has the same hash as the original `policy/policy_layer.py` above.

## Benchmark data

`benchmark/outputs/benchmark_results.csv` is the run behind the paper's Table VII. `benchmark_results_rerun.csv` is a later re-run kept for transparency; overhead ranges differ slightly (timings are machine-dependent).
