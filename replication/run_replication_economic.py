"""
replication/run_replication_economic.py

Economic Shock analogue of replication/run_replication.py. Runs S1
(baseline), S2 (sector shutdown), S3 (support campaign), and S4
(subsidy) across N_SEEDS independent random seeds each, recording the
FULL per-tick S/I/R trajectory for every run (not interval-aggregated
snapshots) — same rationale as the original: lets us compute a proper
mean trajectory + variance band per scenario and test whether an
observed difference at some tick is a stable pattern across seeds or
one lucky/unlucky draw.

Uses the byte-identical policy_layer.py; only the domain modules
(economic_agent.py, market.py) differ from the Public Health version.
"""

import sys
import os
import csv
import yaml
import statistics

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from policy.policy_layer import PolicyLayer
from domains.economic_shock import levers as domain_levers
from agents.economic_agent import FirmPopulation, build_initial_firms
from environment.market import Market

N_SEEDS = 30
SCENARIOS = {
    "S1": "config/economic_s1_baseline.yaml",
    "S2": "config/economic_s2_sector_shutdown.yaml",
    "S3": "config/economic_s3_support_campaign.yaml",
    "S4": "config/economic_s4_subsidy.yaml",
}


def run_single(config_path: str, seed: int):
    """Runs one scenario config with a SEED OVERRIDE, recording full
    per-tick S/I/R counts (no interval batching)."""
    with open(config_path, "r") as f:
        cfg = yaml.safe_load(f)

    market_cfg = cfg["grid"]
    pop_cfg = cfg["population"]
    run_cfg = cfg["run"]

    policy = PolicyLayer(domain_levers(cfg), cfg)
    market = Market(
        width=market_cfg["width"], height=market_cfg["height"],
        transmission_rate=market_cfg["transmission_rate"],
        recovery_rate=market_cfg["recovery_rate"],
        quadrant_size=market_cfg.get("quadrant_size", 5),
    )
    firms = build_initial_firms(
        n_agents=pop_cfg["n_agents"], market_width=market_cfg["width"],
        market_height=market_cfg["height"],
        n_seed_distressed=pop_cfg.get("n_seed_distressed", 3),
        seed=seed,  # OVERRIDE: this is the whole point of the sweep
    )
    population = FirmPopulation(firms, seed=seed)  # OVERRIDE here too

    n_ticks = run_cfg["n_ticks"]
    per_tick_counts = []
    for tick in range(n_ticks):
        market.refresh_occupancy(population.agents)
        state = policy.get_state(tick)
        population.step_all(state, market)
        per_tick_counts.append(dict(population.counts()))  # full S/I/R every tick

    return per_tick_counts


def main():
    os.makedirs("replication/outputs_economic", exist_ok=True)

    for scenario_name, config_path in SCENARIOS.items():
        print(f"Running {scenario_name} across {N_SEEDS} seeds...")
        all_runs = []
        for seed in range(N_SEEDS):
            per_tick = run_single(config_path, seed=seed)
            all_runs.append(per_tick)

        n_ticks = len(all_runs[0])

        raw_path = f"replication/outputs_economic/{scenario_name}_raw_I.csv"
        with open(raw_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["tick"] + [f"seed_{s}" for s in range(N_SEEDS)])
            for tick in range(n_ticks):
                row = [tick] + [all_runs[s][tick]["I"] for s in range(N_SEEDS)]
                writer.writerow(row)

        summary_path = f"replication/outputs_economic/{scenario_name}_summary.csv"
        with open(summary_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["tick", "I_mean", "I_std", "I_min", "I_max",
                              "S_mean", "R_mean"])
            for tick in range(n_ticks):
                i_vals = [all_runs[s][tick]["I"] for s in range(N_SEEDS)]
                s_vals = [all_runs[s][tick]["S"] for s in range(N_SEEDS)]
                r_vals = [all_runs[s][tick]["R"] for s in range(N_SEEDS)]
                writer.writerow([
                    tick,
                    round(statistics.mean(i_vals), 3),
                    round(statistics.stdev(i_vals), 3) if len(i_vals) > 1 else 0,
                    min(i_vals), max(i_vals),
                    round(statistics.mean(s_vals), 3),
                    round(statistics.mean(r_vals), 3),
                ])

        print(f"  Wrote {raw_path} and {summary_path}")

        peak_means = []
        for tick in range(n_ticks):
            i_vals = [all_runs[s][tick]["I"] for s in range(N_SEEDS)]
            peak_means.append(statistics.mean(i_vals))
        peak_tick = peak_means.index(max(peak_means))
        print(f"  Mean peak I = {max(peak_means):.2f} at tick {peak_tick}")

        tick30_vals = [all_runs[s][30]["I"] for s in range(N_SEEDS)]
        print(f"  At tick 30: I mean={statistics.mean(tick30_vals):.2f}, "
              f"std={statistics.stdev(tick30_vals):.2f}, "
              f"min={min(tick30_vals)}, max={max(tick30_vals)}")
        print()


if __name__ == "__main__":
    main()
