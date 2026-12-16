"""
scenarios/run_scenario.py

Orchestrator. Wires PolicyLayer + AgentPopulation + Grid + Analytics
together for a single scenario run. This is intentionally the ONLY file
that imports from every layer — every other module only knows about its
immediate neighbours (see CLASS_ARCHITECTURE.md).

Optional dashboard integration:
    When enable_api=True (pass --api flag), starts the API server in a
    background thread of THIS process (see
    dashboard.api_server.start_api_server_in_thread) so the Streamlit
    dashboard can observe and intervene via the API server. This is
    disabled by default so that batch runs (replication sweep,
    benchmarks) are not affected.

    CORRECTION: earlier versions of this docstring instructed starting
    the API server via a separate `uvicorn dashboard.api_server:app`
    terminal command. That put the FastAPI app in a different OS
    process from the simulation loop, so the two never actually shared
    the PolicyLayer/Aggregator instances — /status and /override would
    503 indefinitely. The API server now starts in-thread, in-process,
    below. Only the dashboard needs a separate terminal.

Usage:
    # Batch run (no dashboard):
    python scenarios/run_scenario.py config/scenario_1_baseline.yaml

    # Interactive run (with dashboard):
    # Terminal 1: python scenarios/run_scenario.py config/scenario_1_baseline.yaml --api
    # Terminal 2: streamlit run dashboard/app.py
"""

import sys
import os
import csv
import yaml
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from policy.policy_layer import PolicyLayer
from domains.public_health import levers as domain_levers, indicators as domain_indicators
from agents.agent import AgentPopulation, build_initial_agents
from environment.grid import Grid
from analytics.telemetry import TelemetryBuffer, Aggregator

# Optional API integration — only imported if dashboard mode is requested.
# Using 'dashboard.api_server' because api_server.py lives in dashboard/.
try:
    from dashboard.api_server import start_api_server_in_thread, update_tick
    API_AVAILABLE = True
except ImportError:
    API_AVAILABLE = False


def run(config_path: str, enable_api: bool = False):
    """
    Run a single scenario from a YAML configuration file.

    Args:
        config_path: Path to the YAML configuration file.
        enable_api:  If True, initialise the API server for dashboard
                     integration. Defaults to False so batch runs
                     (replication sweep, benchmarks) are unaffected.

    Returns:
        tuple: (history, scenario_name)
    """
    with open(config_path, "r") as f:
        cfg = yaml.safe_load(f)

    grid_cfg = cfg["grid"]
    pop_cfg = cfg["population"]
    run_cfg = cfg["run"]

    policy = PolicyLayer(domain_levers(cfg), cfg)
    grid = Grid(
        width=grid_cfg["width"],
        height=grid_cfg["height"],
        transmission_rate=grid_cfg["transmission_rate"],
        recovery_rate=grid_cfg["recovery_rate"],
        quadrant_size=grid_cfg.get("quadrant_size", 5),
    )
    agents = build_initial_agents(
        n_agents=pop_cfg["n_agents"],
        grid_width=grid_cfg["width"],
        grid_height=grid_cfg["height"],
        n_seed_infected=pop_cfg.get("n_seed_infected", 3),
        seed=pop_cfg.get("seed"),
    )
    population = AgentPopulation(agents, seed=pop_cfg.get("seed"))
    buffer = TelemetryBuffer()
    aggregator = Aggregator(domain_indicators(cfg), buffer, interval_ticks=run_cfg.get("aggregate_interval", 10))

    api_thread = None
    if enable_api and API_AVAILABLE:
        api_thread = start_api_server_in_thread(policy, aggregator, initial_tick=0)
        print("[API] Server thread started (same process). Dashboard can connect at http://localhost:8000")
    elif enable_api and not API_AVAILABLE:
        print("[API] Warning: dashboard.api_server not found. Dashboard disabled.")

    history = []
    n_ticks = run_cfg["n_ticks"]
    print(f"Running '{cfg.get('scenario_name', 'unnamed')}' for {n_ticks} ticks...")
    start_time = time.perf_counter()

    for tick in range(n_ticks):
        if enable_api and API_AVAILABLE:
            update_tick(tick)

        grid.refresh_occupancy(population.agents)
        state = policy.get_state(tick)
        events = population.step_all(state, grid)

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

    if api_thread is not None:
        api_thread.stop()
        print("[API] Server thread stopped.")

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
        print("Usage: python scenarios/run_scenario.py <config.yaml> [--api]")
        sys.exit(1)

    config_path = sys.argv[1]
    enable_api = "--api" in sys.argv

    history, name = run(config_path, enable_api=enable_api)
    out_path = write_csv(history, name)
    print(f"Output written to: {out_path}")
