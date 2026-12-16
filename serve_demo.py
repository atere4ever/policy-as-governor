"""Run the real simulation with the real API for a LIVE dashboard recording.
Place in the repo root. Usage:  python serve_demo.py [--seed 16] [--delay 0.8] [--interval 5] [--ticks 150] [--wait]
Then, in a second terminal:    streamlit run dashboard/app.py
Same layers as scenarios/run_scenario.py, but throttled (--delay seconds per tick) so the dashboard is watchable,
and with a demo analytics refresh interval (--interval). Scenario YAML files and paper results are not touched.
Needs: pip install fastapi uvicorn requests pyyaml streamlit plotly pandas"""
import sys, os, time, argparse, yaml
ROOT = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, ROOT)
from policy.policy_layer import PolicyLayer
from domains.public_health import levers as domain_levers, indicators as domain_indicators
from agents.agent import AgentPopulation, build_initial_agents
from environment.grid import Grid
from analytics.telemetry import TelemetryBuffer, Aggregator
from dashboard.api_server import start_api_server_in_thread, update_tick
ap = argparse.ArgumentParser()
ap.add_argument("--seed", type=int, default=16); ap.add_argument("--delay", type=float, default=0.8)
ap.add_argument("--interval", type=int, default=5); ap.add_argument("--ticks", type=int, default=150)
ap.add_argument("--wait", action="store_true", help="start the API, then wait for Enter before tick 0")
ap.add_argument("--linger", type=float, default=15.0, help="seconds to keep the API up after the last tick")
a = ap.parse_args()
cfg = yaml.safe_load(open(os.path.join(ROOT, "config", "scenario_1_baseline.yaml")))
g, p = cfg["grid"], cfg["population"]
policy = PolicyLayer(domain_levers(cfg), cfg)
grid = Grid(g["width"], g["height"], g["transmission_rate"], g["recovery_rate"], g["quadrant_size"])
pop = AgentPopulation(build_initial_agents(p["n_agents"], g["width"], g["height"], p["n_seed_infected"], seed=a.seed), seed=a.seed)
buf = TelemetryBuffer(); agg = Aggregator(domain_indicators(cfg), buf, interval_ticks=a.interval)
th = start_api_server_in_thread(policy, agg, host="127.0.0.1", port=8000, initial_tick=0)
print(f"[demo] seed={a.seed} delay={a.delay}s interval={a.interval} ticks={a.ticks}. Start the dashboard: streamlit run dashboard/app.py", flush=True)
time.sleep(1.0)
if a.wait: input('[demo] API is up. Open the dashboard, then press Enter to start the run... ')
for tick in range(a.ticks):
    update_tick(tick); grid.refresh_occupancy(pop.agents); state = policy.get_state(tick)
    for e in pop.step_all(state, grid): buf.push(e)
    agg.collect(buf.drain()); agg.maybe_aggregate(tick)
    time.sleep(a.delay)
print("[demo] run finished", flush=True); time.sleep(a.linger); th.stop()
