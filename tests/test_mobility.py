"""Urban Mobility domain (M5: B-501 to B-506).

Mechanisms are tested on a small toy city, never by running M2 to M5: no
intervention scenario is run before the evaluation plan is frozen and committed
(DEC-036). The baseline itself is checked by replication/sanity_mobility.py.
Run from the repository root:  python tests/test_mobility.py"""
import copy, csv, os, random, sys, tempfile
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
import yaml
from policy.policy_layer import PolicyLayer, LeverError
from analytics.telemetry import TelemetryBuffer, Aggregator
from domains.urban_mobility import levers, indicators, zone_bounds
from environment.road_network import RoadNetwork, UNREACHABLE
from environment.transit import Transit
from agents.commuter import CommuterPopulation, HOME, WORK, TRAVELLING, QUEUED, NEVER
from scenarios.run_scenario_mobility import load, simulate, build
import replication.mobility_freeze as freeze
import replication.analyse_mobility as analyse
from replication.sanity_mobility import criteria

res = []
def check(n, c, d=""):
    res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f"  [{d}]" if not c and d else ""))

CFG_DIR = os.path.join(ROOT, "config", "mobility")
M1 = load(os.path.join(CFG_DIR, "M1_baseline.yaml"))
TOY = copy.deepcopy(M1)
TOY["city"].update(width=10, height=10, zone_size=5, river_rows=[4, 5], bridge_columns=[2, 7],
                   cbd_zones=[[0, 0]], charged_zones=[[0, 0]])
TOY["population"]["n_agents"] = 60
TOY["run"].update(n_cycles=2, warmup_cycles=1)

def policy(cfg, schedule=None):
    c = copy.deepcopy(cfg); c["policy_schedule"] = schedule or {}
    return PolicyLayer(levers(c), c)

# -- declarations (B-505) ---------------------------------------------------------------------
check("four levers, as the spec lists them",
      [l.name for l in levers(M1)] == ["closed_zones", "congestion_charge", "transit_capacity", "offpeak_campaign"])
check("zone bounds follow the city: 30 x 30 in zones of 5 gives 0..5", zone_bounds(M1) == (0, 5))
p = policy(M1)
try:
    p.inject_override(closed_zones=[[6, 0]]); refused = False
except LeverError:
    refused = True
check("a zone outside the city is refused", refused)
names = [i.name for i in indicators(M1)]
check("state and window indicators, including trips failed and the peak queues",
      {"at_home", "travelling", "held_up", "at_work", "mean_trip_time", "trips_completed", "trips_failed",
       "peak_road_queue", "peak_transit_queue"} <= set(names))
check("mean trip time is the primary indicator", [i.name for i in indicators(M1) if i.primary] == ["mean_trip_time"])

# -- network and route cache (B-501) ----------------------------------------------------------
net = RoadNetwork(30, 30, 5, [14, 15], [5, 15, 25], 3, 2)
river_open = [x for x in range(30) if net.passable[net.cell(x, 14)]]
check("the river is impassable except at the three bridges", river_open == [5, 15, 25], str(river_open))
check("bridges have their own capacity", net.capacity[net.cell(15, 14)] == 2 and net.capacity[net.cell(15, 20)] == 3)
a, b = net.cell(15, 22), net.cell(15, 5)
n0 = net.routes_computed
d1 = net.route_length(a, b, frozenset()); d2 = net.route_length(net.cell(3, 27), b, frozenset())
check("routes are computed once per destination and set of closed zones (cached)", net.routes_computed == n0 + 1)
d3 = net.route_length(a, b, frozenset({(3, 2)}))
check("closing the zone at the north end of the middle bridge lengthens a route across it",
      d1 == 17 and d3 is not None and d3 > d1, f"{d1} -> {d3}")
check("a new set of closed zones gets its own cached routes", net.routes_computed == n0 + 2)
cut = RoadNetwork(30, 30, 5, [14, 15], [15], 3, 2)
check("closing the only bridge disconnects the banks: no route", cut.route_length(a, b, frozenset({(3, 2)})) is None)
check("lanes: opposite directions into a cell use different lanes",
      net.lane(net.cell(5, 5), net.cell(5, 4)) != net.lane(net.cell(5, 3), net.cell(5, 4)))

# -- movement, capacity and failure (B-504) -----------------------------------------------------
def run_toy(cfg, ticks, schedule=None, seed=3, watch=None):
    pol = policy(cfg, schedule); net, tr, pop = build(cfg, seed)
    evs = []
    for t in range(ticks):
        e = pop.step_all(pol.get_state(t), t); evs += e
        if watch: watch(t, net, pop)
    return net, tr, pop, evs

over = []
def watch_cap(t, net, pop):
    for ln, n in enumerate(pop.occ):
        if n > net.capacity[ln // 4] or n < 0: over.append((t, ln, n))
net_m1, _, pop_m1, ev_m1 = run_toy(M1, 200, seed=1000, watch=watch_cap)
check("capacity is never exceeded in any lane (M1, calibration seed, two cycles)", not over, str(over[:3]))
check("state counts always cover every commuter", sum(pop_m1.counts().values()) == 1000)
s1 = simulate(TOY, 5, keep_snapshots=False)["summary"]; s2 = simulate(TOY, 5, keep_snapshots=False)["summary"]
check("same seed, same run", s1 == s2)
check("a different seed gives a different run", simulate(TOY, 6, keep_snapshots=False)["summary"] != s1)
# close the zone of some homes from the start: their trips fail, are counted, and are not retried that cycle
tnet, ttr, tpop = build(TOY, 3)
victim = tpop.agents[0]
z = list(tnet.zone_of_cell[victim.home])
tnet2, _, tpop2, evs = run_toy(TOY, 100, {"0": {"closed_zones": [z]}})
fails = [e for e in evs if e.get("trip_failed") and e["agent_id"] == 0]
check("a commuter whose home zone is closed fails its trip, counted once, with no retry that cycle",
      len(fails) == 1 and fails[0]["trip_mode"] == "none", str(fails))
others = [e for e in evs if e.get("trip_failed") and tnet2.zone_of_cell[tpop2.agents[e["agent_id"]].home] != tuple(z)
          and tnet2.zone_of_cell[tpop2.agents[e["agent_id"]].work] != tuple(z)]
check("commuters outside the closed zone do not fail", not others, str(others[:2]))

# -- transit (B-503) ---------------------------------------------------------------------------
tr = Transit(18, 3, 4)
check("transit boards its base capacity at multiplier 1 and twice that at 2",
      tr.capacity(1.0) == 18 and tr.capacity(2.0) == 36 and tr.capacity(0.01) == 1)
tr.queue.extend(range(40))
check("the station queue is first come, first served", tr.board(1.0) == list(range(18)) and len(tr.queue) == 22)
check("in-vehicle time grows with distance only", tr.in_vehicle_ticks((0, 0), (9, 0)) == 7 and tr.in_vehicle_ticks((0, 0), (0, 9)) == 7)

# -- mode choice and the off-peak campaign (B-502) -------------------------------------------
pol = policy(TOY); net_t, tr_t, pop_t = build(TOY, 4)
cand = [a for a in pop_t.agents if net_t.zone_of_cell[a.work] in pop_t.charged]
a = cand[0]
def choose(charge, u):
    st = policy(TOY, {"0": {"congestion_charge": charge}}).get_state(0)
    a.place, a.trip_mode, a.u_m = HOME, None, u
    pop_t.on_road.pop(a.id, None); tr_t.queue.clear()
    pop_t._start_trip(a, st, 0, [])
    return a.trip_mode
check("the congestion charge moves a driver into the charged zone to transit",
      choose(0.0, 0.0001) == "car" and choose(100.0, 0.5) == "transit")
rng_a, rng_b = copy.deepcopy(pop_t.rng_day), None
pop_t._draw_day(0, 0.0); deps0 = [(x.dep_m, x.dep_e) for x in pop_t.agents]; state0 = pop_t.rng_day.getstate()
pop_t.rng_day = rng_a
pop_t._draw_day(0, 1.0); deps1 = [(x.dep_m, x.dep_e) for x in pop_t.agents]; state1 = pop_t.rng_day.getstate()
moved = sum(d0 != d1 for d0, d1 in zip(deps0, deps1))
check("the off-peak campaign moves departures, scaled by compliance", 0 < moved < len(deps0), f"{moved} of {len(deps0)}")
check("common random numbers: the campaign does not change how many random numbers a day uses", state0 == state1)

# -- Aggregator integration ---------------------------------------------------------------------
r = simulate(TOY, 7)
snaps = r["snapshots"]
check("every snapshot carries every declared indicator", all(set(names) <= set(s) for s in snaps))
check("the four state counts add up to the population in every snapshot",
      all(s["at_home"] + s["travelling"] + s["held_up"] + s["at_work"] == 60 for s in snaps))
check("trips complete in the toy city", sum(s["trips_completed"] for s in snaps) > 0)

# -- configurations and the freeze (B-506) ------------------------------------------------------
cfgs = {n: load(os.path.join(CFG_DIR, f"{n}.yaml")) for n in analyse.SCENARIOS}
strip = lambda c: {k: v for k, v in c.items() if k not in ("scenario_name", "description", "policy_schedule")}
check("M2 to M5 copy every M1 parameter unchanged", all(strip(c) == strip(M1) for c in cfgs.values()))
start = M1["run"]["warmup_cycles"] * M1["run"]["cycle_ticks"]
check("each intervention sets one lever, at the first tick after warm-up (200)",
      all(list(c["policy_schedule"]) == [str(start)] and len(c["policy_schedule"][str(start)]) == 1
          for n, c in cfgs.items() if n != "M1_baseline"))
check("each intervention is accepted by the Policy layer", all(policy(c, c["policy_schedule"]) for c in cfgs.values()))
check("the pre-registered minimum of completed trips is 80% of two trips a day", M1["run"]["min_final_trips"] == 1600)
check("the freeze manifest matches the frozen plan at the m5-freeze tag (DEC-049)",
      freeze.differences() == [], "; ".join(freeze.differences()))
real_manifest = freeze.read_manifest
freeze.read_manifest = lambda: {**real_manifest(), "config/mobility/M3_congestion_charge.yaml": "0" * 64}
check("a tampered manifest entry is detected",
      freeze.differences() == ["config/mobility/M3_congestion_charge.yaml in the manifest differs from the commit tagged m5-freeze"]
      or freeze.differences() == ["config/mobility/M3_congestion_charge.yaml differs from the freeze"],
      "; ".join(freeze.differences()))
freeze.read_manifest = real_manifest
check("the freeze covers the shared Policy and Analytics layers and the freeze script itself",
      {"policy/policy_layer.py", "analytics/indicators.py", "analytics/telemetry.py", "replication/mobility_freeze.py"} <= set(freeze.FROZEN)
      and len(freeze.FROZEN) == 19)
check("the expected directions are part of the freeze", "config/mobility/EXPECTED_DIRECTIONS.md" in freeze.FROZEN)
freeze.read_manifest = lambda: {**real_manifest(), "replication/mobility_freeze.py": "0" * 64}
check("a tampered freeze-script entry is detected", len(freeze.differences()) == 1, "; ".join(freeze.differences()))
freeze.read_manifest = real_manifest
import shutil, subprocess
def gitrun(d, *a): return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True)
with tempfile.TemporaryDirectory() as d:
    check("outside a git checkout the manifest alone applies", freeze.git_differences(d, "m5-freeze", ["a.txt"]) == [])
    if shutil.which("git"):
        gitrun(d, "init", "-q"); open(os.path.join(d, "a.txt"), "w").write("1"); open(os.path.join(d, "b.txt"), "w").write("1")
        gitrun(d, "add", "-A"); gitrun(d, "commit", "-qm", "freeze")
        no_tag = freeze.git_differences(d, "m5-freeze", ["a.txt", "b.txt"])
        check("in a git checkout the missing tag is reported", len(no_tag) == 1 and "no tag m5-freeze" in no_tag[0], str(no_tag))
        gitrun(d, "tag", "m5-freeze")
        rel = os.path.relpath(freeze.PINNED, freeze.ROOT)
        unpinned = freeze.git_differences(d, "m5-freeze", ["a.txt", "b.txt"])
        check("with the tag but no recorded freeze commit, the runner is told to record it",
              len(unpinned) == 1 and "no recorded freeze commit" in unpinned[0], str(unpinned))
        os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
        open(os.path.join(d, rel), "w").write("# freeze commit\n" + gitrun(d, "rev-parse", "m5-freeze^{commit}").stdout)
        check("with the tag, unchanged frozen files give no difference", freeze.git_differences(d, "m5-freeze", ["a.txt", "b.txt"]) == [])
        open(os.path.join(d, "a.txt"), "w").write("2")
        check("a frozen file edited after the tag is reported, an unfrozen one is not",
              freeze.git_differences(d, "m5-freeze", ["a.txt", "b.txt"]) == ["a.txt differs from the commit tagged m5-freeze"]
              and freeze.git_differences(d, "m5-freeze", ["b.txt"]) == [])
        gitrun(d, "commit", "-qam", "edit after freeze")
        check("and still reported once that edit is committed", freeze.git_differences(d, "m5-freeze", ["a.txt"]) != [])
        gitrun(d, "tag", "-f", "m5-freeze")
        moved = freeze.git_differences(d, "m5-freeze", ["a.txt"])
        check("a tag moved with git tag -f onto the edited commit is caught", any("has been moved" in m for m in moved), str(moved))
    if os.name != "nt":
        env_path = os.environ.get("PATH", "")
        try:
            os.environ["PATH"] = "/nonexistent"
            nogit = freeze.git_differences(ROOT, "m5-freeze", ["a.txt"])
        finally:
            os.environ["PATH"] = env_path
        check("in a git checkout with no git program, the check reports it instead of passing",
              os.path.isdir(os.path.join(ROOT, ".git")) is False or (len(nogit) == 1 and "git was not found" in nogit[0]), str(nogit))
import replication.run_replication_mobility as runner
with tempfile.TemporaryDirectory() as d:
    saved = (runner.plan_differences, runner.OUT); runner.plan_differences = lambda: ["x differs from the freeze"]; runner.OUT = os.path.join(d, "out")
    try:
        runner.main(); msg = None
    except SystemExit as e:
        msg = str(e.code)
    runner.plan_differences, runner.OUT = saved
    check("the runner refuses to run on any difference, and writes nothing", msg is not None and "refusing to run" in msg and not os.path.exists(os.path.join(d, "out")), str(msg))
ok_c = criteria(M1, {"post_max_on_network_at_cycle_end": 0.05, "post_share_within_cycle": 0.95, "post_trips_completed": 7200,
                     "post_congestion_ratio": 1.25, "post_peak_transit_queue": 1, "post_car_share": 0.25,
                     "post_trips_failed": 0, "final_trips_completed": 1600})
check("sanity criteria pass exactly at their thresholds", all(ok_c.values()), str(ok_c))
bad_c = criteria(M1, {"post_max_on_network_at_cycle_end": 0.051, "post_share_within_cycle": 0.94, "post_trips_completed": 7199,
                      "post_congestion_ratio": 1.24, "post_peak_transit_queue": 0, "post_car_share": 0.76,
                      "post_trips_failed": 1, "final_trips_completed": 1599})
check("and fail just beyond them", not any(bad_c.values()), str(bad_c))

# -- the pre-registered analysis, on made-up numbers ---------------------------------------------
check("Holm: step-down at 0.05 over 4", analyse.holm([0.01, 0.04, 0.012, 0.03]) == [True, False, True, False]
      and analyse.holm([0.001, 0.2, 0.002, 0.003]) == [True, False, True, True])
with tempfile.TemporaryDirectory() as d:
    rnd = random.Random(1)
    for k, n in enumerate(analyse.SCENARIOS):
        with open(os.path.join(d, f"{n}_runs.csv"), "w", newline="") as f:
            w = csv.writer(f); cols = ["scenario", "seed", analyse.PRIMARY] + analyse.BESIDE + analyse.SECONDARY
            w.writerow(cols)
            for s in range(30):
                w.writerow([n, s, 20 + rnd.gauss(0, 1) + (3 if n == "M2_zone_closure" else 0), 1900 if s else 1500, 0, 50, 60, 0.4, 20, 21])
    old = analyse.OUT; analyse.OUT = d
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        analyse.main()
    analyse.OUT = old
    st = list(csv.DictReader(open(os.path.join(d, "stats_mobility.csv"))))
    md = open(os.path.join(d, "results_mobility.md"), encoding="utf-8").read()
check("analysis: a real shift is found, noise is not",
      st[0]["significant_bonferroni"] == "True" and all(r["significant_bonferroni"] == "False" for r in st[1:]), str([r["p"] for r in st]))
check("analysis: runs below the minimum are listed and kept", "M1_baseline seed 0" in md and "Kept in every figure" in md)

# -- seed-set assertions (#8): truncated/duplicated inputs fail loudly -------
def _read_fails(rows):
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "M1_baseline_runs.csv"), "w", newline="") as f:
            w = csv.writer(f); w.writerow(["seed", analyse.PRIMARY]); w.writerows(rows)
        try:
            analyse.read("M1_baseline", out_dir=d); return False
        except SystemExit:
            return True
check("analysis refuses a truncated seed set", _read_fails([[s, 20.0] for s in range(29)]))
check("analysis refuses duplicate seeds", _read_fails([[s, 20.0] for s in list(range(30)) + [0]]))
check("analysis refuses extra seeds and missing primary values",
      _read_fails([[s, 20.0] for s in range(31)]) and _read_fails([[s, "" if s == 3 else 20.0] for s in range(30)]))

print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
