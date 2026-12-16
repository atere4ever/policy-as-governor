"""
replication/run_replication.py

Runs S1 (baseline), S2 (top-down), and S3 (bottom-up) across N_SEEDS
different random seeds each, capturing the FULL per-tick S/I/R
trajectory for every run (not just the interval-aggregated snapshots
used in the single-seed case study). This is what lets us compute a
proper mean trajectory + variance band per scenario, and answer the
replication question directly: was tick-60's infection count one
lucky/unlucky draw, or a stable pattern across seeds?

IMPORTANT: this intentionally does NOT reuse run_scenario.py's
aggregate_interval=10 snapshotting, because that would force
interpolation when averaging across runs. Every tick's exact S/I/R
counts are recorded directly from the agent population, every run.
"""

import sys
import os
import csv
import yaml
import statistics

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from policy.policy_layer import PolicyLayer
from domains.public_health import levers as domain_levers
from agents.agent import AgentPopulation, build_initial_agents
from environment.grid import Grid

N_SEEDS = 30
SCENARIOS = {
    "S1": "config/scenario_1_baseline.yaml",
    "S2": "config/scenario_2_topdown.yaml",
    "S3": "config/scenario_3_behavioural.yaml",
}


def run_single(config_path: str, seed: int):
    """Runs one scenario config with a SEED OVERRIDE, recording full
    per-tick S/I/R counts (no interval batching)."""
    with open(config_path, "r") as f:
        cfg = yaml.safe_load(f)

    grid_cfg = cfg["grid"]
    pop_cfg = cfg["population"]
    run_cfg = cfg["run"]

    policy = PolicyLayer(domain_levers(cfg), cfg)
    grid = Grid(
        width=grid_cfg["width"], height=grid_cfg["height"],
        transmission_rate=grid_cfg["transmission_rate"],
        recovery_rate=grid_cfg["recovery_rate"],
        quadrant_size=grid_cfg.get("quadrant_size", 5),
    )
    agents = build_initial_agents(
        n_agents=pop_cfg["n_agents"], grid_width=grid_cfg["width"],
        grid_height=grid_cfg["height"],
        n_seed_infected=pop_cfg.get("n_seed_infected", 3),
        seed=seed,  # OVERRIDE: this is the whole point of the sweep
    )
    population = AgentPopulation(agents, seed=seed)  # OVERRIDE here too

    n_ticks = run_cfg["n_ticks"]
    per_tick_counts = []
    for tick in range(n_ticks):
        grid.refresh_occupancy(population.agents)
        state = policy.get_state(tick)
        population.step_all(state, grid)
        per_tick_counts.append(dict(population.counts()))  # full S/I/R every tick

    return per_tick_counts


def main():
    os.makedirs("replication/outputs", exist_ok=True)

    for scenario_name, config_path in SCENARIOS.items():
        print(f"Running {scenario_name} across {N_SEEDS} seeds...")
        all_runs = []  # list of (per-tick list of dicts), one per seed
        for seed in range(N_SEEDS):
            per_tick = run_single(config_path, seed=seed)
            all_runs.append(per_tick)

        n_ticks = len(all_runs[0])

        # Write raw per-seed, per-tick infected counts (I) for transparency
        raw_path = f"replication/outputs/{scenario_name}_raw_I.csv"
        with open(raw_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["tick"] + [f"seed_{s}" for s in range(N_SEEDS)])
            for tick in range(n_ticks):
                row = [tick] + [all_runs[s][tick]["I"] for s in range(N_SEEDS)]
                writer.writerow(row)

        # Write summary: mean/std/min/max of I (and S, R) at each tick
        summary_path = f"replication/outputs/{scenario_name}_summary.csv"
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

        # Quick console sanity check: peak I, and I at the trigger tick (30)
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
