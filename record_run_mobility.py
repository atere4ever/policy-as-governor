"""Record a live Urban Mobility run with one operator override (M7, H2 in a third domain, EVD-011).

Place in the repository root (next to record_run.py, which stays as the v1 Public Health recorder).
Usage:  python record_run_mobility.py [seed, default 1000] [out.jsonl, default demo/real_run_mobility_seed1000.jsonl]

What it does. The M1 baseline runs through the same layers as scenarios/run_scenario_mobility.py,
throttled to 0.1 s a tick, with the real API server in a thread of the same process. An operator
thread uses only the HTTP API: it polls /status and, once the dashboard shows the peak transit queue
above TRIGGER in cycle 3 or later, POSTs one override, transit_capacity = 2.0 (the frozen M4 setting,
DEC-036; nothing is tuned for the demo). Twenty ticks later it POSTs an invalid override
(transit_capacity = 9, above the lever's limit of 5) to show the API refusing it and the run carrying on.
The run is never restarted. The default seed is a calibration seed (DEC-033), not one of the
30 experiment seeds.

TRIGGER = 250 is 80% of the baseline's mean peak transit queue in the final window (312, EVD-010),
fixed here before the recording and not adjusted for the seed.

run() is also what tests/test_mobility_live_override.py drives, single-threaded, through the same code.
Needs: pip install fastapi uvicorn requests pyyaml"""
import json
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from policy.policy_layer import PolicyLayer
from analytics.telemetry import TelemetryBuffer, Aggregator
from domains.urban_mobility import levers as domain_levers, indicators as domain_indicators
from scenarios.run_scenario_mobility import load, build
from dashboard.api_server import initialise_api, start_api_server_in_thread, update_tick

TRIGGER = 250.0          # peak_transit_queue on the dashboard, in commuters
FIRST_TICK = 200         # first tick of cycle 3: not before the interventions' own start in M2 to M5
LEVER, VALUE = "transit_capacity", 2.0
BAD_VALUE = 9.0          # the lever's range is 0.1 to 5
REFUSE_AFTER = 20        # ticks after the valid override
PORT = 8000


def setup(cfg, seed):
    """The layers of one run, built exactly as scenarios/run_scenario_mobility.simulate builds them."""
    r = cfg["run"]
    policy = PolicyLayer(domain_levers(cfg), cfg)
    net, transit, pop = build(cfg, seed)
    buf = TelemetryBuffer()
    agg = Aggregator(domain_indicators(cfg), buf, interval_ticks=r["aggregate_interval"])
    return policy, net, transit, pop, buf, agg


def run(cfg, seed, delay=0.0, before_tick=None, ctx=None, on_truth=None):
    """The orchestrator loop of simulate(), with the API's tick kept current and a hook called at the
    start of each tick (after the previous tick's snapshot, before this tick's policy state is built).
    Returns the snapshots and the per-tick truth rows."""
    r = cfg["run"]
    n_ticks = r["cycle_ticks"] * r["n_cycles"]
    policy, net, transit, pop, buf, agg = ctx or setup(cfg, seed)
    snapshots, truth = [], []
    for tick in range(n_ticks):
        update_tick(tick)
        if before_tick:
            before_tick(tick)
        state = policy.get_state(tick)
        for e in pop.step_all(state, tick):
            buf.push(e)
        road_q, transit_q = pop.road_queued, len(transit.queue)
        agg.collect(buf.drain())
        agg.collect_environment([{"tick": tick, "queue_length": road_q, "transit_queue": transit_q}])
        snap = agg.maybe_aggregate(tick)
        if snap:
            snapshots.append(snap)
        truth.append({"type": "truth", "tick": tick, "road_queue": road_q, "transit_queue": transit_q,
                      "transit_capacity": state.transit_capacity})
        if on_truth:
            on_truth(truth[-1])
        if delay:
            time.sleep(delay)
    return {"snapshots": snapshots, "truth": truth, "policy": policy, "agg": agg}


def main():
    import requests
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "demo", "real_run_mobility_seed1000.jsonl")
    cfg = load(os.path.join(ROOT, "config", "mobility", "M1_baseline.yaml"))
    cfg["scenario_name"] = f"live_demo_mobility_seed{seed}"
    ctx = setup(cfg, seed)
    policy, agg = ctx[0], ctx[5]
    th = start_api_server_in_thread(policy, agg, host="127.0.0.1", port=PORT, initial_tick=0)
    base = f"http://127.0.0.1:{PORT}"
    log = open(out, "w", encoding="utf-8")
    lock, stop, step = threading.Lock(), threading.Event(), {"valid": None, "refused": False}

    def write(row):
        with lock:
            log.write(json.dumps(row) + "\n")
            log.flush()

    def operator():
        s, last = requests.Session(), None
        while not stop.is_set():
            try:
                j = s.get(base + "/status", timeout=2).json()
            except Exception:
                time.sleep(0.01)
                continue
            key = (j["tick"], j["kpis"].get("tick"))
            if key != last:
                if last is None:  # the declarations never change: write them once, not on every reading
                    write({"type": "declared", "levers": j["levers"], "indicators": j["indicators"]})
                last = key
                write({"type": "status", **{k: v for k, v in j.items() if k not in ("levers", "indicators")}})
            k = j["kpis"]
            if (step["valid"] is None and k.get("tick", -1) >= FIRST_TICK
                    and (k.get("peak_transit_queue") or 0) > TRIGGER):
                resp = s.post(base + "/override", json={LEVER: VALUE}, timeout=2).json()
                step["valid"] = j["tick"]
                write({"type": "override_post", "request": {LEVER: VALUE}, "response": resp,
                       "saw_kpis": k, "trigger": {"peak_transit_queue_above": TRIGGER}})
            elif step["valid"] is not None and not step["refused"] and j["tick"] >= step["valid"] + REFUSE_AFTER:
                r = s.post(base + "/override", json={LEVER: BAD_VALUE}, timeout=2)
                step["refused"] = True
                write({"type": "override_post_refused", "request": {LEVER: BAD_VALUE},
                       "status_code": r.status_code, "response": r.json()})
            time.sleep(0.01)

    time.sleep(1.0)
    ot = threading.Thread(target=operator, daemon=True)
    ot.start()
    run(cfg, seed, delay=0.1, ctx=ctx, on_truth=write)
    time.sleep(0.5)
    stop.set()
    ot.join(2)
    ev = requests.get(base + "/events", timeout=2).json()
    write({"type": "audit", "events": [{k: v for k, v in e.items() if k != "wall_time"} for e in ev["events"]],
           "transitions": ev["transitions"]})
    th.stop()
    log.close()
    print("done:", "override at tick", step["valid"], "| refused override posted:", step["refused"])


if __name__ == "__main__":
    main()
