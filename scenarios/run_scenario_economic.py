"""
scenarios/run_scenario_economic.py

Orchestrator (Economic Shock domain). Structurally identical to
scenarios/run_scenario.py — same wiring order, same tick loop shape,
same CSV output contract. The ONLY substitutions relative to the
Public Health orchestrator are:

    agents.agent            -> agents.economic_agent   (Agent layer)
    environment.grid        -> environment.market       (Environment layer)

policy.policy_layer.PolicyLayer and analytics.telemetry.{TelemetryBuffer,
Aggregator} are imported with ZERO modification — this is the concrete,
running evidence for the cross-domain reuse claim in Table I / Fig. 4,
extending the architectural-inspection method already used for H1
(Tables III/IV) to a second, independently implemented domain.

Usage:
    python scenarios/run_scenario_economic.py config/economic_s1_baseline.yaml
"""

import sys
import os
import csv
import yaml
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# --- UNCHANGED core imports (byte-identical files; see diff in README) ---
from policy.policy_layer import PolicyLayer
from domains.economic_shock import levers as domain_levers, indicators as domain_indicators
from analytics.telemetry import TelemetryBuffer, Aggregator

# --- Domain-specific imports (the only thing that differs from run_scenario.py) ---
from agents.economic_agent import FirmPopulation, build_initial_firms
from environment.market import Market


def run(config_path: str):
    with open(config_path, "r") as f:
        cfg = yaml.safe_load(f)

    market_cfg = cfg["grid"]        # same config key names as Public Health domain
    pop_cfg = cfg["population"]
    run_cfg = cfg["run"]

    policy = PolicyLayer(domain_levers(cfg), cfg)  # core class unchanged; the domain declares its levers
    market = Market(
        width=market_cfg["width"],
        height=market_cfg["height"],
        transmission_rate=market_cfg["transmission_rate"],
        recovery_rate=market_cfg["recovery_rate"],
        quadrant_size=market_cfg.get("quadrant_size", 5),
    )
    firms = build_initial_firms(
        n_agents=pop_cfg["n_agents"],
        market_width=market_cfg["width"],
        market_height=market_cfg["height"],
        n_seed_distressed=pop_cfg.get("n_seed_distressed", 3),
        seed=pop_cfg.get("seed"),
    )
    population = FirmPopulation(firms, seed=pop_cfg.get("seed"))
    buffer = TelemetryBuffer()   # <-- unchanged core class
    aggregator = Aggregator(domain_indicators(cfg), buffer, interval_ticks=run_cfg.get("aggregate_interval", 10))

    history = []
    n_ticks = run_cfg["n_ticks"]
    print(f"Running '{cfg.get('scenario_name', 'unnamed')}' for {n_ticks} ticks...")
    start_time = time.perf_counter()

    for tick in range(n_ticks):
        market.refresh_occupancy(population.agents)
        state = policy.get_state(tick)
        events = population.step_all(state, market)

        for e in events:
            buffer.push(e)
        aggregator.collect(buffer.drain())

        snapshot = aggregator.maybe_aggregate(tick)
        if snapshot:
            history.append(snapshot)

        if tick % 10 == 0:
            c = population.counts()
            print(f"  Tick {tick}/{n_ticks} | S={c['S']} I={c['I']} R={c['R']}")

    history.append({"tick": n_ticks - 1, **population.counts()})
    elapsed = time.perf_counter() - start_time
    print(f"Done in {elapsed:.2f}s | Final: {history[-1]}")
    return history, cfg.get("scenario_name", "unnamed")


def write_csv(history, scenario_name, out_dir="outputs"):
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"{scenario_name}.csv")
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["tick", "S", "I", "R"])
        writer.writeheader()
        for row in history:
            writer.writerow(row)
    return out_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scenarios/run_scenario_economic.py <config.yaml>")
        sys.exit(1)

    history, name = run(sys.argv[1])
    out_path = write_csv(history, name)
    print(f"Output written to: {out_path}")
