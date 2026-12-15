> **Note added November 2026.** The table below says the core files are byte-identical to the originals. That was true
> when the Economic Shock domain was added and remains true for `analytics/telemetry.py`, `scenarios/run_scenario.py`,
> `agents/agent.py` and `environment/grid.py`. `policy/policy_layer.py` has since been extended (an audit trail, a lock around
> override handling, `peek_state()`); the version the paper's results used is preserved as `tests/policy_layer_orig.py`.
> Both Public Health (S1-S3) and Economic Shock (S1-S4) outputs are identical under either version. See `PROVENANCE.md`.

# Economic Shock Domain — Second-Domain Architectural Evidence

This scaffold extends the CW2026 framework with an independently
implemented **Economic Shock** domain (firms + market network, financial
distress as the SIR-analogue), to support the paper's cross-domain
generality claim (Table I / Fig. 4) with a concrete second
implementation rather than an architectural assertion alone.

## What's unchanged (core framework)

Verified via `diff` against your original uploads — all three files are
byte-identical, zero modifications:

| File | Status |
|---|---|
| `policy/policy_layer.py` | IDENTICAL |
| `analytics/telemetry.py` | IDENTICAL |
| `scenarios/run_scenario.py` (Public Health orchestrator) | IDENTICAL |
| `agents/agent.py` (Public Health domain) | IDENTICAL |
| `environment/grid.py` (Public Health domain) | IDENTICAL |

## What's new (Economic Shock domain only)

| File | Role | Mirrors |
|---|---|---|
| `agents/economic_agent.py` | Firm agent + FirmPopulation | `agents/agent.py` |
| `environment/market.py` | Market environment (sector/tier grid) | `environment/grid.py` |
| `scenarios/run_scenario_economic.py` | Orchestrator | `scenarios/run_scenario.py` |
| `config/economic_s1_baseline.yaml` … `s4_subsidy.yaml` | Scenario configs | `config/scenario_*.yaml` |

## Domain mapping (for the paper's Table I / discussion)

| Concept | Public Health | Economic Shock |
|---|---|---|
| Agent | Citizen | Firm |
| Health state | S/I/R = Susceptible/Infected/Recovered | S/I/R = Solvent/Distressed/Restructured |
| Heterogeneity | compliance, risk_tolerance | regulatory_compliance, leverage_ratio |
| Environment | Spatial grid, quadrant closure | Sector/tier grid, sector shutdown |
| Top-down lever | `closed_quadrants` (lockdown) | `closed_quadrants` (sector shutdown) |
| Bottom-up lever | `campaign_intensity` (info campaign) | `campaign_intensity` (support/compliance campaign) |
| Economic-only lever | — | `resource_multiplier` (subsidy, scales restructuring rate) |

**Note on the `resource_multiplier` field:** this was declared in
`policy_layer.py` as "reserved for future module" and was never
exercised by the Public Health domain. Scenario S4 here is the first
use of it — it required no change to `PolicyState` or `PolicyLayer`.

**Note on health_state reuse:** Firms use literal `"S"/"I"/"R"` values
(not renamed) specifically so `analytics/telemetry.py`'s `Aggregator`
— which reads `event.health_state` — works unmodified. This is a
principled reuse, not a workaround: firm-distress contagion via shared
counterparty exposure is a standard SIR-style analogy in the systemic-
risk literature, so the categorical structure genuinely transfers, it
isn't just forced to fit.

## Verified run (all four scenarios, seed=42, N=150, 150 ticks)

```
S1 (baseline):          final S=92,  I=9,  R=49
S2 (sector shutdown):   final S=105, I=0,  R=45
S3 (support campaign):  final S=110, I=7,  R=33
S4 (subsidy, resource_multiplier=2.5): final S=132, I=0, R=18
```

This is a single-seed illustrative run only — treat exactly as
Section V-A's Fig. 5 is treated in the paper (qualitative shape, not
statistical evidence). A 30-seed replication script analogous to
`run_replication.py` is the natural next step before citing any
S1-vs-S2-vs-S3-vs-S4 comparison as a result.

## Suggested Table for the paper (replaces "future work" framing)

**Table VII: Cross-domain architectural reuse (Public Health vs Economic Shock)**

| Component | Public Health | Economic Shock | Changed? |
|---|---|---|---|
| Policy Layer (`policy_layer.py`) | ✓ | ✓ | No — byte-identical |
| Analytics Layer (`telemetry.py`) | ✓ | ✓ | No — byte-identical |
| Orchestrator pattern | `run_scenario.py` | `run_scenario_economic.py` | Structurally identical; only import targets differ |
| Agent layer | `agent.py` | `economic_agent.py` | Yes — new domain module |
| Environment layer | `grid.py` | `market.py` | Yes — new domain module |

This upgrades the "domain generality... has not yet been empirically
validated in a second domain" limitation from Section VI-D to a
demonstrated (if still illustrative/single-seed) result — you'd revise
that limitation line to note the architectural claim is now verified
in two domains, while the *statistical* replication (H4-style,
30-seed) for Economic Shock remains future work if you don't have time
to run it before the 12 July deadline.

## Next steps if you want to go further before the deadline

1. Run `run_replication.py`-style 30-seed sweep for S1-S4 here (I can
   build this next — same shape as your existing replication script).
2. Decide whether to include this as a full new subsection or a
   shorter "Cross-Domain Validation" paragraph + Table VII, given your
   page budget (you're at 8 pages IEEE format already).
