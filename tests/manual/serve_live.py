"""Serve a paced live run of Economic Shock or Urban Mobility with the API, for either dashboard (manual).

serve_demo.py does this for Public Health. This does it for the other two domains, through the same layers
as their orchestrators (scenarios/run_scenario_economic.py, record_run_mobility.py). Nothing is overridden:
the operator uses the dashboard. Used for the Shiny dashboard check (EVD-028); also works for Streamlit.

    python tests/manual/serve_live.py --domain mobility --delay 0.1
    python tests/manual/serve_live.py --domain economic --delay 0.3 --ticks 400
Then: shiny run dashboard/shiny_app.py --port 8001   (or: streamlit run dashboard/app.py)
"""
import argparse, os, sys, time, yaml
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
from dashboard.api_server import start_api_server_in_thread, update_tick

ap = argparse.ArgumentParser()
ap.add_argument("--domain", choices=["mobility", "economic"], required=True)
ap.add_argument("--delay", type=float, default=0.2); ap.add_argument("--ticks", type=int, default=None)
ap.add_argument("--seed", type=int, default=1000); ap.add_argument("--linger", type=float, default=60.0)
a = ap.parse_args()

if a.domain == "mobility":
    from record_run_mobility import setup, run
    from scenarios.run_scenario_mobility import load
    cfg = load(os.path.join(ROOT, "config", "mobility", "M1_baseline.yaml"))
    ctx = setup(cfg, a.seed); policy, agg = ctx[0], ctx[5]
    th = start_api_server_in_thread(policy, agg, host="127.0.0.1", port=8000, initial_tick=0)
    time.sleep(1.0); print("[live] mobility: API up", flush=True)
    run(cfg, a.seed, delay=a.delay, ctx=ctx)
else:
    from policy.policy_layer import PolicyLayer
    from domains.economic_shock import levers as domain_levers, indicators as domain_indicators
    from analytics.telemetry import TelemetryBuffer, Aggregator
    from agents.economic_agent import FirmPopulation, build_initial_firms
    from environment.market import Market
    cfg = yaml.safe_load(open(os.path.join(ROOT, "config", "economic_s1_baseline.yaml")))
    m, p, r = cfg["grid"], cfg["population"], cfg["run"]
    policy = PolicyLayer(domain_levers(cfg), cfg)
    market = Market(m["width"], m["height"], m["transmission_rate"], m["recovery_rate"], m.get("quadrant_size", 5))
    pop = FirmPopulation(build_initial_firms(p["n_agents"], m["width"], m["height"], p.get("n_seed_distressed", 3), seed=p.get("seed")), seed=p.get("seed"))
    buf = TelemetryBuffer(); agg = Aggregator(domain_indicators(cfg), buf, interval_ticks=r.get("aggregate_interval", 10))
    th = start_api_server_in_thread(policy, agg, host="127.0.0.1", port=8000, initial_tick=0)
    time.sleep(1.0); print("[live] economic: API up", flush=True)
    for tick in range(a.ticks or r["n_ticks"]):
        update_tick(tick); market.refresh_occupancy(pop.agents); state = policy.get_state(tick)
        for e in pop.step_all(state, market): buf.push(e)
        agg.collect(buf.drain()); agg.maybe_aggregate(tick); time.sleep(a.delay)
print("[live] run finished", flush=True); time.sleep(a.linger); th.stop()
