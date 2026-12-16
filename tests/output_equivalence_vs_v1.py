"""v1 -> v2 output equivalence (M4: B-401 to B-404).

Needs a checkout of the v1.0.0 release.  From the repository root:
    python tests/output_equivalence_vs_v1.py --v1 /path/to/v1.0.0/checkout

Both trees are copied to scratch folders first, so no committed file is ever overwritten.  Each copy runs in
its own process, so the two sets of modules never mix.

  B-401  Every output file the generator scripts write (single runs, replications, statistics) is
         regenerated in the v1.0.0 copy and in this tree, in the same environment.  The set of files
         that changed must be the same in both trees, and every file must be equal byte for byte.
  B-402  Every regenerated v1 file that v1.0.0 also commits equals the committed file once line endings
         are normalised (csv.writer writes CRLF, the repository stores LF: .gitattributes).
  B-403  The policy audit log of every replication configuration (7 configs, with and without an
         operator override), of overrides of every Economic Shock lever kind on the S3 schedule, and of
         the seed-16 demo equals v1.0.0's, apart from wall_time, with override 'fields' compared in
         normalised form (DEC-009).
  B-404  The seed-16 demo is replayed through the real API, tick by tick, in this tree and in v1.0.0.
         v1.0.0's replay must equal demo/real_run_seed16.jsonl apart from the two response fields the
         recording predates (this proves the harness); this tree's replay must equal v1.0.0's replay apart
         from the declared v2 differences, and so must equal the recording apart from both.

Differences, all declared (DEC-026):
  The recording predates v1.0.0's audit fields: override response keys issued_during_tick, override_id.
  v2 does not report a lever the domain does not declare.  Public Health declares two levers, and v1.0.0
  always carried a third, resource_multiplier, fixed at 1.0 and unused by that domain:
    status.policy.resource_multiplier is absent from v2's status, and from the 'state' of v2's audit events.
  v2 adds status.levers and status.indicators (the declarations the dashboard draws from).
"""
import argparse, concurrent.futures, hashlib, json, os, shutil, socket, subprocess, sys, tempfile

HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GOLD = os.path.join(HERE, "demo", "real_run_seed16.jsonl")

PH_CONFIGS = {"S1": "config/scenario_1_baseline.yaml", "S2": "config/scenario_2_topdown.yaml",
              "S3": "config/scenario_3_behavioural.yaml"}
EC_CONFIGS = {"S1": "config/economic_s1_baseline.yaml", "S2": "config/economic_s2_sector_shutdown.yaml",
              "S3": "config/economic_s3_support_campaign.yaml", "S4": "config/economic_s4_subsidy.yaml"}

# The generator scripts, exactly as the README runs them.
COMMANDS = ([["scenarios/run_scenario.py", c] for c in PH_CONFIGS.values()]
            + [["scenarios/run_scenario_economic.py", c] for c in EC_CONFIGS.values()]
            + [["replication/run_replication.py"], ["replication/run_replication_economic.py"],
               ["replication/analyse.py"]])
# 3 + 4 single runs, 3 + 4 replications (raw and summary), 2 statistics files: a guard against a silently
# shrinking generator set.  Update it, with the reason, if a generator is added.
EXPECTED_FILES = 3 + 4 + 2 * (3 + 4) + 2

REC_ADDED = {"override_post.response.issued_during_tick", "override_post.response.override_id"}
V2_REMOVED = {"status.policy.resource_multiplier"}
V2_ADDED = {"status.levers", "status.indicators"}
UNUSED_PH_LEVER = ("resource_multiplier", 1.0)


# ------------------------------------------------------------------ comparison helpers (unit-tested)
def norm_lines(b: bytes) -> bytes:
    """CRLF to LF, nothing else."""
    return b.replace(b"\r\n", b"\n")


def compare_row(expected, got, path="", removed=frozenset(), added=frozenset()):
    """Differences between a recorded v1 row and a v2 row.

    Every key of `expected` must be in `got` with an equal value, except the paths in `removed`; every key
    of `got` that `expected` lacks must be a path in `added`.  Paths are dotted, led by the row type for
    the parts that differ between row types (status.levers, override_post.response.override_id) and by the
    plain key for nested dicts (policy.resource_multiplier)."""
    if not isinstance(expected, dict) or not isinstance(got, dict):
        return [] if expected == got else [f"{path}: {expected!r} != {got!r}"]
    diffs = []
    for k in expected:
        p = f"{path}.{k}" if path else k
        if k not in got:
            if p not in removed: diffs.append(f"{p}: missing")
        else:
            diffs += compare_row(expected[k], got[k], p, removed, added)
    for k in got:
        p = f"{path}.{k}" if path else k
        if k not in expected and p not in added: diffs.append(f"{p}: unexpected key")
    return diffs


def compare_rows(expected_rows, got_rows, removed=frozenset(), added=frozenset()):
    """Rows of one recorded run against another run's, per row type, in order."""
    diffs = []
    for typ in sorted({r["type"] for r in expected_rows} | {r["type"] for r in got_rows}):
        a = [r for r in expected_rows if r["type"] == typ]; b = [r for r in got_rows if r["type"] == typ]
        if len(a) != len(b): diffs.append(f"{typ}: {len(a)} rows expected, {len(b)} got"); continue
        for i, (x, y) in enumerate(zip(a, b)):
            for d in compare_row(x, y, typ if typ != "truth" else "", removed, added):
                diffs.append(f"{typ}[{i}] {d}")
    return diffs


def _norm_field(k, v):
    if k == "closed_quadrants": return sorted([list(c) for c in v])
    if isinstance(v, (int, float)) and not isinstance(v, bool): return float(v)
    return v


def norm_events(evs, unused=None):
    """DEC-009: drop wall_time; compare override fields in cleaned form.

    `unused` is a (lever, value) pair that v1.0.0 always carried and the domain does not declare (see the
    module docstring).  It is dropped from an event's state only where it holds exactly that value, so a
    run that ever changed it still shows as a difference."""
    out = []
    for e in evs:
        e = {k: v for k, v in e.items() if k != "wall_time"}
        for key in ("fields", "previous_in_force", "state"):
            if key in e:
                e[key] = {k: _norm_field(k, v) for k, v in e[key].items()
                          if not (unused and key == "state" and k == unused[0] and v == unused[1])}
        out.append(e)
    return out


VENVS = (".venv", "venv")          # a local virtual environment is neither copied nor hashed


def snapshot(root):
    """relative path -> sha256 of every file under root, ignoring caches."""
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in (".git", "__pycache__", ".pytest_cache", *VENVS)]
        for f in files:
            if f.endswith(".pyc"): continue
            p = os.path.join(d, f)
            out[os.path.relpath(p, root).replace(os.sep, "/")] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


# ------------------------------------------------------------------ child programs (one per tree)
AUDIT_DRIVER = r'''
import json, os, sys, yaml
root = sys.argv[1]; sys.path.insert(0, root); os.chdir(root)
from policy.policy_layer import PolicyLayer
try:
    import domains.public_health as dph, domains.economic_shock as dec
    V2 = True
except ImportError:
    V2 = False
CASES = json.loads(sys.argv[2]); out = {}
for name, (dom, path) in CASES.items():
    cfg = yaml.safe_load(open(path))
    for override in (False, True):
        policy = PolicyLayer((dph if dom == "ph" else dec).levers(cfg), cfg) if V2 else PolicyLayer(cfg)
        for t in range(cfg["run"]["n_ticks"]):
            if override and t == 30: policy.inject_override(campaign_intensity=0.8)
            policy.get_state(t)
        out[f"{name}/{'override' if override else 'schedule'}"] = policy.events()
# Overrides of every Economic Shock lever kind on top of its S3 schedule: cells given out of order and as
# tuples, an int where a float is declared, a clearing of the cells. Exercises the DEC-009 normalisation
# against the tag, not only against the in-repository reference copy.
if "ec-S3" in CASES:
    cfg = yaml.safe_load(open(CASES["ec-S3"][1]))
    policy = PolicyLayer(dec.levers(cfg), cfg) if V2 else PolicyLayer(cfg)
    OVR = {40: dict(campaign_intensity=1), 50: dict(closed_quadrants=[(2, 2), (0, 1)], resource_multiplier=1.5),
           70: dict(closed_quadrants=[])}
    for t in range(cfg["run"]["n_ticks"]):
        if t in OVR: policy.inject_override(**OVR[t])
        policy.get_state(t)
    out["ec-S3/every-lever"] = policy.events()
json.dump(out, sys.stdout)
'''

# The loop of record_run.py without its sleeps and its polling thread: one tick, then one status request,
# then (once, when I first exceeds the reference) one override.  That is the order the recording shows.
DEMO_DRIVER = r'''
import json, os, sys, time, yaml, requests
root, port, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); sys.path.insert(0, root); os.chdir(root)
from policy.policy_layer import PolicyLayer
from agents.agent import AgentPopulation, build_initial_agents
from environment.grid import Grid
from analytics.telemetry import TelemetryBuffer, Aggregator
from dashboard.api_server import start_api_server_in_thread, update_tick
try:
    from domains.public_health import levers as LV, indicators as IND
    V2 = True
except ImportError:
    V2 = False
INTERVAL, REF, VAL = 5, 14.0, 0.8
cfg = yaml.safe_load(open("config/scenario_1_baseline.yaml"))
cfg["scenario_name"] = f"live_demo_seed{seed}"; cfg["population"]["seed"] = seed; cfg["run"]["aggregate_interval"] = INTERVAL
g, p, r = cfg["grid"], cfg["population"], cfg["run"]
policy = PolicyLayer(LV(cfg), cfg) if V2 else PolicyLayer(cfg)
grid = Grid(g["width"], g["height"], g["transmission_rate"], g["recovery_rate"], g["quadrant_size"])
pop = AgentPopulation(build_initial_agents(p["n_agents"], g["width"], g["height"], p["n_seed_infected"], seed=seed), seed=seed)
buf = TelemetryBuffer(); agg = Aggregator(IND(cfg), buf, interval_ticks=INTERVAL) if V2 else Aggregator(buf, interval_ticks=INTERVAL)
th = start_api_server_in_thread(policy, agg, host="127.0.0.1", port=port, initial_tick=0)
base = f"http://127.0.0.1:{port}"; s = requests.Session()
for _ in range(100):
    try: s.get(base + "/health", timeout=1); break
    except Exception: time.sleep(0.1)
rows, done = [], False
for tick in range(r["n_ticks"]):
    update_tick(tick); grid.refresh_occupancy(pop.agents); state = policy.get_state(tick)
    for e in pop.step_all(state, grid): buf.push(e)
    agg.collect(buf.drain()); agg.maybe_aggregate(tick)
    c = pop.counts(); rows.append({"type": "truth", "tick": tick, **c, "campaign_intensity": state.campaign_intensity})
    j = s.get(base + "/status", timeout=5).json(); rows.append({"type": "status", **j})
    if not done and j["kpis"].get("I", 0) > REF:
        resp = s.post(base + "/override", json={"campaign_intensity": VAL}, timeout=5).json(); done = True
        rows.append({"type": "override_post", "request": {"campaign_intensity": VAL}, "response": resp, "saw_kpis": j["kpis"]})
events = s.get(base + "/events", timeout=5).json()
th.stop()
json.dump({"rows": rows, "events": events}, sys.stdout)
'''


def child(root, code, *args):
    p = subprocess.run([sys.executable, "-c", code, root, *map(str, args)], capture_output=True, text=True)
    if p.returncode: sys.exit(f"child failed in {root}:\n{p.stderr[-3000:]}")
    return json.loads(p.stdout)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


def regenerate(src, dst):
    """Copy a tree, run every generator in the copy, return (committed bytes before, files changed or new)."""
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".pytest_cache", *VENVS))
    before = snapshot(dst)
    committed = {p: open(os.path.join(dst, p), "rb").read() for p in before}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for cmd in COMMANDS:
        r = subprocess.run([sys.executable, *cmd], cwd=dst, env=env, capture_output=True, text=True)
        if r.returncode: sys.exit(f"{' '.join(cmd)} failed in {dst}:\n{r.stderr[-2000:]}")
    after = snapshot(dst)
    changed = {p for p in after if before.get(p) != after[p]}
    return committed, {p: open(os.path.join(dst, p), "rb").read() for p in changed}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--v1", required=True); a = ap.parse_args()
    v1 = os.path.abspath(a.v1); fails = []
    def report(name, ok, detail=""):
        print(("PASS " if ok else "FAIL ") + name + (f"\n     {detail}" if detail and not ok else ""))
        if not ok: fails.append(name)

    with tempfile.TemporaryDirectory() as tmp:
        with concurrent.futures.ThreadPoolExecutor(2) as ex:
            f1 = ex.submit(regenerate, v1, os.path.join(tmp, "v1")); f2 = ex.submit(regenerate, HERE, os.path.join(tmp, "v2"))
            (v1_committed, v1_new), (v2_committed, v2_new) = f1.result(), f2.result()

    # B-401
    report(f"B-401 the generators write the expected {EXPECTED_FILES} files in both trees",
           len(v1_new) == EXPECTED_FILES and len(v2_new) == EXPECTED_FILES, f"v1 {len(v1_new)}, v2 {len(v2_new)}")
    report("B-401 the same files changed in both trees", set(v1_new) == set(v2_new),
           f"only v1: {sorted(set(v1_new) - set(v2_new))}; only v2: {sorted(set(v2_new) - set(v1_new))}")
    diff = sorted(p for p in v1_new if p in v2_new and v1_new[p] != v2_new[p])
    report(f"B-401 {len(v1_new) - len(diff)} of {len(v1_new)} regenerated files are identical byte for byte", not diff, f"different: {diff}")

    # B-402
    committed = [p for p in v1_new if p in v1_committed]
    bad = [p for p in committed if norm_lines(v1_committed[p]) != norm_lines(v1_new[p])]
    report(f"B-402 {len(committed) - len(bad)} of {len(committed)} regenerated v1 files equal v1.0.0's committed files "
           f"(line endings normalised); {len(v1_new) - len(committed)} are not committed in v1.0.0", not bad, f"different: {bad}")
    bad2 = [p for p in v2_new if p in v2_committed and norm_lines(v2_committed[p]) != norm_lines(v2_new[p])]
    report("B-402 this tree's committed outputs equal what its generators write now", not bad2, f"different: {bad2}")

    # B-403, replication schedules
    cases = {f"{d}-{s}": [d, c] for d, cfgs in (("ph", PH_CONFIGS), ("ec", EC_CONFIGS)) for s, c in cfgs.items()}
    old, new = child(v1, AUDIT_DRIVER, json.dumps(cases)), child(HERE, AUDIT_DRIVER, json.dumps(cases))
    def unused(k): return UNUSED_PH_LEVER if k.startswith("ph-") else None
    badk = [k for k in old if norm_events(old[k], unused(k)) != norm_events(new.get(k, []), unused(k))]
    n_ev = sum(len(v) for v in old.values())
    kinds = {k for e in old.get("ec-S3/every-lever", []) for k in e.get("fields", {})}
    report(f"B-403 audit logs of {len(old)} runs ({len(cases)} configs, with and without an override, plus every "
           f"Economic Shock lever kind overridden; {n_ev} events) equal v1.0.0's",
           not badk and set(old) == set(new) and n_ev > 0
           and kinds == {"campaign_intensity", "closed_quadrants", "resource_multiplier"}, f"different: {badk}; kinds {sorted(kinds)}")

    # B-404 and B-403 for the seed-16 demo
    gold = [json.loads(l) for l in open(GOLD)]
    r1, r2 = child(v1, DEMO_DRIVER, free_port(), 16), child(HERE, DEMO_DRIVER, free_port(), 16)
    d1 = compare_rows(gold, r1["rows"], added=REC_ADDED)
    d2 = compare_rows(r1["rows"], r2["rows"], V2_REMOVED, V2_ADDED)
    d3 = compare_rows(gold, r2["rows"], V2_REMOVED, V2_ADDED | REC_ADDED)
    report(f"B-404 harness: v1.0.0 replayed through its API equals demo/real_run_seed16.jsonl ({len(gold)} rows; "
           f"only the two response fields the recording predates differ)", not d1, "; ".join(d1[:5]))
    report("B-404 this tree's replay equals v1.0.0's replay apart from the declared v2 differences", not d2, "; ".join(d2[:5]))
    report("B-404 this tree's replay equals the recording apart from the declared differences", not d3, "; ".join(d3[:5]))
    report("B-404 the override was issued once, at the recorded tick",
           [r for r in r2["rows"] if r["type"] == "override_post"] != [] and
           [r["saw_kpis"]["tick"] for r in r2["rows"] if r["type"] == "override_post"] ==
           [r["saw_kpis"]["tick"] for r in gold if r["type"] == "override_post"])
    ev1 = norm_events(r1["events"]["events"], UNUSED_PH_LEVER); ev2 = norm_events(r2["events"]["events"], UNUSED_PH_LEVER)
    report(f"B-403 seed-16 demo: audit log ({len(ev1)} events) equals v1.0.0's", ev1 == ev2 and len(ev1) > 0, f"{ev1[:3]} vs {ev2[:3]}")

    print(f"\n{'ALL PASSED' if not fails else 'FAILED: ' + str(fails)}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
