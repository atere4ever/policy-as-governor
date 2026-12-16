"""
benchmark/run_benchmark.py

H3 scalability benchmark: Synchronous vs. (interval-batched) Decoupled
analytics aggregation, across increasing agent population sizes.

DESIGN DECISIONS (read before re-running or extending):

1. Grid scales proportionally with population to hold agent density
   roughly constant (~0.35-0.37 agents/cell, matching the density
   used in the S1-S3 case study scenarios). Without this, a fixed
   grid size at N=10,000 would confound the benchmark: most of the
   measured time would be grid-collision/neighbour-lookup overhead
   from packing agents into too few cells, not analytics-architecture
   overhead, which is what this benchmark is supposed to isolate.

2. No policy intervention is scheduled during the benchmark (policy_
   schedule is empty for every run). The benchmark measures pure
   tick-execution + analytics overhead, not intervention-handling
   overhead, which is already covered by the S1-S3 case study.

3. Each (architecture, population) cell is run for N_TRIALS repeats
   with different random seeds, and both mean and standard deviation
   are reported. A single timing run is not trustworthy evidence on
   its own — OS scheduling noise, GC pauses, and warm-up effects can
   easily produce a misleading single data point.

4. transmission_rate is deliberately set low for the benchmark
   (unlike the S1-S3 case study) to avoid the population collapsing
   to all-Recovered early at large N, which would silently change
   how many agents take the "has neighbour" branch each tick as N
   grows, again confounding the population-size comparison.
"""

import sys
import os
import time
import math
import csv
import statistics

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from policy.policy_layer import PolicyLayer
from domains.public_health import levers as domain_levers
from agents.agent import AgentPopulation, build_initial_agents
from environment.grid import Grid
from benchmark.sync_analytics import SynchronousAggregator

# NOTE (post-pilot correction): an earlier pilot run of this benchmark
# used analytics.telemetry.TelemetryBuffer (queue.Queue-based) for the
# decoupled architecture and found it consistently SLOWER than the
# synchronous comparator. Profiling traced this to queue.Queue's
# internal locking overhead, paid every tick for no benefit, since
# nothing in this single-process benchmark is actually multi-threaded.
# That comparison was confounded by an implementation detail unrelated
# to the interval-batching pattern under test. PlainListBuffer below
# implements the IDENTICAL interval-batching logic without the
# unnecessary lock, isolating the architectural pattern itself. See
# the paper's Limitations section for how this is reported.


class PlainListBuffer:
    def __init__(self):
        self._items = []

    def push(self, e) -> None:
        self._items.append(e)

    def drain(self) -> list:
        out = self._items
        self._items = []
        return out


class PlainAggregator:
    def __init__(self, interval_ticks: int = 10):
        self.interval_ticks = interval_ticks
        self._pending: list = []

    def collect(self, events: list) -> None:
        self._pending.extend(events)

    def maybe_aggregate(self, tick: int):
        if tick % self.interval_ticks != 0 or not self._pending:
            return None
        counts = {"S": 0, "I": 0, "R": 0}
        latest_by_agent = {}
        for e in self._pending:
            latest_by_agent[e.agent_id] = e
        for e in latest_by_agent.values():
            counts[e.health_state] += 1
        self._pending = []
        return {"tick": tick, **counts}

# ---- Benchmark configuration ----
POPULATION_SIZES = [100, 500, 1000, 5000, 10000]
N_TICKS = 100
N_TRIALS = 5
TARGET_DENSITY = 150 / 400   # matches S1-S3 case study density
BENCHMARK_TRANSMISSION_RATE = 0.05  # low, to avoid early population collapse
BENCHMARK_RECOVERY_RATE = 0.02
AGGREGATE_INTERVAL = 10        # matches the real Aggregator's default


def grid_side_for(n_agents: int) -> int:
    """Proportional grid sizing to hold density ~constant across N
    (see design decision 1 above)."""
    cells_needed = n_agents / TARGET_DENSITY
    return math.ceil(math.sqrt(cells_needed))


def build_world(n_agents: int, seed: int):
    side = grid_side_for(n_agents)
    grid = Grid(
        width=side, height=side,
        transmission_rate=BENCHMARK_TRANSMISSION_RATE,
        recovery_rate=BENCHMARK_RECOVERY_RATE,
        quadrant_size=max(2, side // 5),
    )
    agents = build_initial_agents(
        n_agents=n_agents, grid_width=side, grid_height=side,
        n_seed_infected=max(1, n_agents // 50), seed=seed,
    )
    policy = PolicyLayer(domain_levers({}), {"policy_schedule": {}})
    return grid, agents, policy


def run_synchronous(n_agents: int, seed: int) -> float:
    grid, agents, policy = build_world(n_agents, seed)
    population = AgentPopulation(agents, seed=seed)
    sync_agg = SynchronousAggregator()

    t0 = time.perf_counter()
    for tick in range(N_TICKS):
        grid.refresh_occupancy(population.agents)
        state = policy.get_state(tick)
        population.step_all(state, grid)
        sync_agg.step(tick, population.agents)  # full aggregation EVERY tick
    elapsed = time.perf_counter() - t0
    return elapsed


def run_decoupled(n_agents: int, seed: int) -> float:
    grid, agents, policy = build_world(n_agents, seed)
    population = AgentPopulation(agents, seed=seed)
    buffer = PlainListBuffer()
    aggregator = PlainAggregator(interval_ticks=AGGREGATE_INTERVAL)

    t0 = time.perf_counter()
    for tick in range(N_TICKS):
        grid.refresh_occupancy(population.agents)
        state = policy.get_state(tick)
        events = population.step_all(state, grid)
        for e in events:
            buffer.push(e)
        aggregator.collect(buffer.drain())
        aggregator.maybe_aggregate(tick)  # only computes every interval_ticks
    elapsed = time.perf_counter() - t0
    return elapsed


def main():
    results = []
    print(f"{'N':>8} | {'Sync mean (s)':>14} | {'Sync std':>9} | "
          f"{'Decoupled mean (s)':>19} | {'Decoupled std':>14} | {'Speedup':>8}")
    print("-" * 90)

    for n in POPULATION_SIZES:
        sync_times = []
        decoupled_times = []
        for trial in range(N_TRIALS):
            seed = 1000 * n + trial  # distinct, reproducible seed per trial
            sync_times.append(run_synchronous(n, seed))
            decoupled_times.append(run_decoupled(n, seed))

        sync_mean = statistics.mean(sync_times)
        sync_std = statistics.stdev(sync_times) if len(sync_times) > 1 else 0.0
        dec_mean = statistics.mean(decoupled_times)
        dec_std = statistics.stdev(decoupled_times) if len(decoupled_times) > 1 else 0.0
        speedup = sync_mean / dec_mean if dec_mean > 0 else float("nan")

        print(f"{n:>8} | {sync_mean:>14.4f} | {sync_std:>9.4f} | "
              f"{dec_mean:>19.4f} | {dec_std:>14.4f} | {speedup:>7.2f}x")

        results.append({
            "n_agents": n,
            "grid_side": grid_side_for(n),
            "sync_mean_s": round(sync_mean, 5),
            "sync_std_s": round(sync_std, 5),
            "decoupled_mean_s": round(dec_mean, 5),
            "decoupled_std_s": round(dec_std, 5),
            "speedup": round(speedup, 4),
        })

    os.makedirs("benchmark/outputs", exist_ok=True)
    out_path = "benchmark/outputs/benchmark_results.csv"
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        for row in results:
            writer.writerow(row)
    print(f"\nResults written to {out_path}")
    return results


if __name__ == "__main__":
    main()
