# Architecture overview

This describes the code as it is. (`scenarios/run_scenario.py` refers to a `CLASS_ARCHITECTURE.md` that was not part of
the supplied scaffold; this file is a replacement overview written from the code.)

## Layers and files

| Layer | Files | Responsibility |
|---|---|---|
| Policy | `policy/policy_layer.py` | Builds an immutable `PolicyState` snapshot for each tick from the configured schedule plus any runtime overrides. The only writer of policy state. Keeps an append-only audit log. |
| Agent | `agents/agent.py` (Public Health), `agents/economic_agent.py` (Economic Shock) | Each agent reads the snapshot and acts; `step_all(policy_state, environment)` returns telemetry events. |
| Environment | `environment/grid.py`, `environment/market.py` | Space / network, occupancy, which cells or sectors are open under the snapshot (`closed_quadrants`). |
| Analytics | `analytics/indicators.py`, `analytics/telemetry.py` | `TelemetryBuffer` collects events; `Aggregator(indicators, buffer, interval_ticks)` computes the indicators the domain declares (`IndicatorSpec`: state counts and window mean, sum, max, min or count) every `aggregate_interval` ticks. It knows no state label or measure; Public Health and Economic Shock declare S, I and R. |
| Interface | `dashboard/api_server.py` | FastAPI server in a thread of the simulation process: `GET /status`, `POST /override`, `GET /levers`, `GET /indicators`, `GET /events`, `GET /health`. |
| Dashboard | `dashboard/app.py` | Streamlit app, domain-agnostic: controls drawn from `/levers`, tiles and chart from `/indicators` (one indicator charted at a time: the primary by default, a selector when there are several); observe (`/status`), intervene (`/override`). |
| Orchestrator | `scenarios/run_scenario.py`, `scenarios/run_scenario_economic.py` | The only modules that import every layer. Run one scenario from a YAML config. |

The Economic Shock domain replaces the Agent and Environment layers (`economic_agent.py`, `market.py`) and reuses the
Policy and Analytics layers (`policy/`, `analytics/`).

## One tick

```
update_tick(t)                       # API learns the current tick (when --api is on)
environment.refresh_occupancy(...)
state = policy.get_state(t)          # immutable PolicyState for tick t; audit events recorded here
events = agents.step_all(state, environment)
buffer.push(events); aggregator.collect(buffer.drain()); aggregator.maybe_aggregate(t)
```

## Policy fields and what reads them

| Field | Read by |
|---|---|
| `closed_quadrants` | environment (`grid.is_open`, `market`): top-down restriction |
| `campaign_intensity` | agents: Public Health movement probability and Economic Shock reallocation probability are reduced by `campaign_intensity * compliance` |
| `resource_multiplier` | Economic Shock agents only: scales the restructuring rate (S4 subsidy) |

## Runtime override path

1. The dashboard POSTs `/override`; the API validates it (`campaign_intensity` 0-1, `resource_multiplier` >= 0).
2. `PolicyLayer.inject_override()` records it as pending and logs `override_issued` with the tick whose snapshot was last built.
3. The next `get_state(t+1)` merges the pending overrides (one consistent copy, under a lock) into a new snapshot and logs `override_applied` with that tick.
4. `GET /status` uses `peek_state()`, a pure read, so observing never counts as applying.

The agents are never rebuilt, so their state continues across the change. `GET /events` returns the log.

## Notes

- `aggregate_interval` only changes how often the dashboard sees a snapshot, not the simulation (checked: per-tick infected counts are identical at 5 and 10).
- Run scripts from the repository root: configs and output folders are relative paths.
