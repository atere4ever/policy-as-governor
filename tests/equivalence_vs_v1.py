"""v1 -> v2 equivalence: every replication run reproduced exactly.

Re-runs Public Health (S1-S3) and Economic Shock (S1-S4) for all 30 seeds, in BOTH this tree and a
checkout of the v1.0.0 release. Each tree runs in its own process, so the two sets of modules never mix.

  Part 1 (Policy layer)    the full per-tick S/I/R series of each run, 210 runs.
  Part 2 (Analytics layer) the same 210 runs again with each tree's own Aggregator attached, at two
                           aggregation intervals (10, the shipped default, and 3, which puts the
                           boundaries elsewhere): every snapshot the Aggregator returns, and the
                           value of latest_metrics at every tick, 420 aggregated runs.

Run:  python tests/equivalence_vs_v1.py --v1 /path/to/v1.0.0/checkout
"""
import argparse, json, os, subprocess, sys

DRIVER = r'''
import importlib.util, json, os, sys
root = sys.argv[1]; sys.path.insert(0, root); os.chdir(root)
def load(path, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(root, path))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
out = {}
for dom, mod in (("publichealth", "replication/run_replication.py"), ("economic", "replication/run_replication_economic.py")):
    m = load(mod, dom)
    for s, cfg in m.SCENARIOS.items():
        for seed in range(30):
            out[f"{dom}/{s}/{seed}"] = [[c["S"], c["I"], c["R"]] for c in m.run_single(os.path.join(root, cfg), seed=seed)]
json.dump(out, sys.stdout)
'''

# Part 2. The loop is the one in scenarios/run_scenario*.py (events pushed to a buffer, collected, aggregated
# at the interval). Each tree builds its own Aggregator: v1 takes (buffer, interval_ticks), v2 also takes the
# domain's indicators, which the v1 tree does not have.
SNAP_DRIVER = r'''
import hashlib, json, os, sys, yaml
root = sys.argv[1]; sys.path.insert(0, root); os.chdir(root)
from analytics.telemetry import TelemetryBuffer, Aggregator
from policy.policy_layer import PolicyLayer
try:
    import domains.public_health as dph, domains.economic_shock as dec
    V2 = True
except ImportError:
    V2 = False
import agents.agent as A, environment.grid as G, agents.economic_agent as EA, environment.market as M
CASES = {
  "publichealth": ({"S1": "config/scenario_1_baseline.yaml", "S2": "config/scenario_2_topdown.yaml", "S3": "config/scenario_3_behavioural.yaml"}, "ph"),
  "economic": ({"S1": "config/economic_s1_baseline.yaml", "S2": "config/economic_s2_sector_shutdown.yaml",
                "S3": "config/economic_s3_support_campaign.yaml", "S4": "config/economic_s4_subsidy.yaml"}, "ec"),
}
def build(kind, cfg, seed):
    g, p = cfg["grid"], cfg["population"]
    if kind == "ph":
        env = G.Grid(width=g["width"], height=g["height"], transmission_rate=g["transmission_rate"],
                     recovery_rate=g["recovery_rate"], quadrant_size=g.get("quadrant_size", 5))
        ag = A.build_initial_agents(n_agents=p["n_agents"], grid_width=g["width"], grid_height=g["height"],
                                    n_seed_infected=p.get("n_seed_infected", 3), seed=seed)
        pop = A.AgentPopulation(ag, seed=seed); mod = dph if V2 else None
    else:
        env = M.Market(width=g["width"], height=g["height"], transmission_rate=g["transmission_rate"],
                       recovery_rate=g["recovery_rate"], quadrant_size=g.get("quadrant_size", 5))
        ag = EA.build_initial_firms(n_agents=p["n_agents"], market_width=g["width"], market_height=g["height"],
                                    n_seed_distressed=p.get("n_seed_distressed", 3), seed=seed)
        pop = EA.FirmPopulation(ag, seed=seed); mod = dec if V2 else None
    policy = PolicyLayer(mod.levers(cfg), cfg) if V2 else PolicyLayer(cfg)
    return env, pop, policy, mod
def run(kind, path, seed, interval):
    cfg = yaml.safe_load(open(path)); env, pop, policy, mod = build(kind, cfg, seed)
    buf = TelemetryBuffer()
    agg = Aggregator(mod.indicators(cfg), buf, interval_ticks=interval) if V2 else Aggregator(buf, interval_ticks=interval)
    snaps, h = [], hashlib.sha256()
    for tick in range(cfg["run"]["n_ticks"]):
        env.refresh_occupancy(pop.agents)
        events = pop.step_all(policy.get_state(tick), env)
        for e in events: buf.push(e)
        agg.collect(buf.drain())
        s = agg.maybe_aggregate(tick)
        if s is not None: snaps.append(s)
        h.update(json.dumps(agg.latest_metrics).encode())     # key order included
    return {"snapshots": snaps, "latest_sha": h.hexdigest(),
            "unclassified": getattr(agg, "unclassified", {})}
out = {}
for dom, (scen, kind) in CASES.items():
    for s, path in scen.items():
        for seed in range(30):
            for interval in (10, 3):
                out[f"{dom}/{s}/{seed}/i{interval}"] = run(kind, path, seed, interval)
json.dump(out, sys.stdout)
'''

def run_tree(root, driver=DRIVER):
    p = subprocess.run([sys.executable, "-c", driver, root], capture_output=True, text=True)
    if p.returncode: sys.exit(f"run failed in {root}:\n{p.stderr[-2000:]}")
    return json.loads(p.stdout)

ap = argparse.ArgumentParser(); ap.add_argument("--v1", required=True); a = ap.parse_args()
here = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
new, old = run_tree(here), run_tree(os.path.abspath(a.v1))
bad = [k for k in old if new.get(k) != old[k]]
print(f"Policy layer:    runs compared: {len(old)}   identical: {len(old) - len(bad)}   different: {len(bad)}")
for k in bad[:10]: print("DIFFERENT:", k)

snew, sold = run_tree(here, SNAP_DRIVER), run_tree(os.path.abspath(a.v1), SNAP_DRIVER)
sbad = [k for k in sold if (lambda n, o: n is None or n["snapshots"] != o["snapshots"] or n["latest_sha"] != o["latest_sha"])(snew.get(k), sold[k])]
n_snaps = sum(len(v["snapshots"]) for v in sold.values())
unclass = [k for k, v in snew.items() if v["unclassified"]]
print(f"Analytics layer: runs compared: {len(sold)}   identical: {len(sold) - len(sbad)}   different: {len(sbad)}"
      f"   ({n_snaps} snapshots, latest_metrics checked at every tick)")
for k in sbad[:10]: print("DIFFERENT:", k)
if unclass: print("UNCLASSIFIED agents in:", unclass[:5])
sys.exit(1 if bad or sbad or unclass or set(new) != set(old) or set(snew) != set(sold) else 0)
