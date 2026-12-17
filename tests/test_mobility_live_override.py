"""H2 in a third domain (M7, EVD-011): a live override through the real API changes a running Urban Mobility
simulation with no restart, and what it does is the same as the pre-scheduled intervention.

Single-threaded, so exact: the real FastAPI app is driven through TestClient at chosen ticks of the same
orchestrator loop that record_run_mobility.py uses. Seeds are calibration seeds (1000 and up), not the
experiment seeds. Also checks the recording demo/real_run_mobility_seed1000.jsonl.
Run from the repository root:  python tests/test_mobility_live_override.py"""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from fastapi.testclient import TestClient
from dashboard.api_server import app, initialise_api
from scenarios.run_scenario_mobility import load, simulate
import record_run_mobility as rec

res = []
def check(n, c, d=""):
    res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f"  [{d}]" if not c and d else ""))

CFG = os.path.join(ROOT, "config", "mobility")
M1, M4 = load(os.path.join(CFG, "M1_baseline.yaml")), load(os.path.join(CFG, "M4_transit_capacity.yaml"))
SEED = 1001
client = TestClient(app)


def live(seed, posts):
    """Run M1 with `posts` = {tick: body}: each body POSTed to /override at the start of that tick,
    after the previous tick's snapshot. Returns the run, the HTTP responses and the agents' identities."""
    ctx = rec.setup(M1, seed)
    initialise_api(ctx[0], ctx[5])
    answers, agents_before = {}, [id(a) for a in ctx[3].agents]
    def before(tick):
        if tick in posts:
            answers[tick] = client.post("/override", json=posts[tick])
    out = rec.run(M1, seed, before_tick=before, ctx=ctx)
    out["answers"], out["same_agents"] = answers, agents_before == [id(a) for a in ctx[3].agents]
    out["pop"] = ctx[3]
    return out


base = simulate(M1, SEED)["snapshots"]
sched = simulate(M4, SEED)["snapshots"]
check("the baseline and the scheduled M4 run differ (so a match below is not trivial)", base != sched)

# 1. a live override equals the scheduled intervention
a = live(SEED, {200: {"transit_capacity": 2.0}})
r = a["answers"][200]
check("a live override is accepted", r.status_code == 200 and r.json()["status"] == "success", r.text)
check("it was issued during tick 199, the last snapshot built", r.json()["issued_during_tick"] == 199, r.text)
check("the live run, overridden at tick 200 through the API, equals the scheduled M4 run: every snapshot",
      a["snapshots"] == sched)
check("and differs from the baseline, so the override acted", a["snapshots"] != base)
check("no restart: ticks 0 to 599 once each, and the same snapshot ticks as the baseline, without a gap",
      [t["tick"] for t in a["truth"]] == list(range(600)) and [s["tick"] for s in a["snapshots"]] == [s["tick"] for s in base])
check("no restart: the same agents, none rebuilt", a["same_agents"])
check("no restart: the learned expectations carried through the override (not reset to their start)",
      any(x.exp_car_delay != 0.0 for x in a["pop"].agents))
check("no restart: every snapshot accounts for all 1,000 commuters",
      all(s["at_home"] + s["travelling"] + s["held_up"] + s["at_work"] == 1000 for s in a["snapshots"]))
pol = a["policy"]
ev = [e["type"] for e in pol.events()]
check("the audit log holds override_issued then override_applied", ev == ["override_issued", "override_applied"], str(ev))
tr = pol.transitions()
check("one transition: transit_capacity 1.0 to 2.0, issued during 199, applied at tick 200",
      len(tr) == 1 and tr[0]["fields"] == {"transit_capacity": 2.0} and tr[0]["previous_in_force"] == {"transit_capacity": 1.0}
      and tr[0]["issued_during_tick"] == 199 and tr[0]["applied_at_tick"] == 200, str(tr))
check("the truth rows show the lever at 1.0 through tick 199 and 2.0 from tick 200",
      all(t["transit_capacity"] == (1.0 if t["tick"] < 200 else 2.0) for t in a["truth"]))

# 2. negative control and timing: one tick later is a different run
late = live(SEED, {201: {"transit_capacity": 2.0}})["snapshots"]
check("negative control: the same override one tick later does NOT equal the scheduled run", late != sched)
mid = live(SEED, {260: {"transit_capacity": 2.0}})
check("an override posted at the start of tick 260 (applied at 260) leaves every snapshot before tick 260 equal to the baseline's",
      [s for s in mid["snapshots"] if s["tick"] < 260] == [s for s in base if s["tick"] < 260])
check("and the run differs from the baseline afterwards", mid["snapshots"] != base)

# 3. refusals change nothing
bad = live(SEED, {200: {"transit_capacity": 9.0}})
check("an out-of-range override is refused with 422", bad["answers"][200].status_code == 422, bad["answers"][200].text)
check("the refusal is logged as override_refused and nothing is queued",
      [e["type"] for e in bad["policy"].events()] == ["override_refused"] and bad["policy"].transitions() == [])
check("a refused override leaves the whole run equal to the baseline", bad["snapshots"] == base)
atomic = live(SEED, {200: {"transit_capacity": 2.0, "congestion_charge": -5.0}})
check("a two-field override with one bad field is refused whole, and the run equals the baseline",
      atomic["answers"][200].status_code == 422 and atomic["snapshots"] == base)
unknown = live(SEED, {200: {"toll": 1.0}})
check("an unknown lever is refused with 422 naming it",
      unknown["answers"][200].status_code == 422 and "toll" in unknown["answers"][200].text)

# 4. the recording
REC = os.path.join(ROOT, "demo", "real_run_mobility_seed1000.jsonl")
rows = [json.loads(l) for l in open(REC, encoding="utf-8")]
by = lambda t: [x for x in rows if x["type"] == t]
truth, status, posts = by("truth"), by("status"), by("override_post")
check("recording: 600 ticks, once each, in order", [t["tick"] for t in truth] == list(range(600)))
check("recording: exactly one valid override, transit_capacity 2.0, issued after the trigger and in cycle 3 or later",
      len(posts) == 1 and posts[0]["request"] == {"transit_capacity": 2.0}
      and posts[0]["saw_kpis"]["tick"] >= rec.FIRST_TICK and posts[0]["saw_kpis"]["peak_transit_queue"] > rec.TRIGGER,
      str(posts[:1])[:300])
t0 = posts[0]["response"]["issued_during_tick"]
check("recording: the lever was 1.0 up to the issue tick and 2.0 from the next tick",
      all(t["transit_capacity"] == (1.0 if t["tick"] <= t0 else 2.0) for t in truth), f"issued during {t0}")
refused = by("override_post_refused")
check("recording: the invalid override was refused with 422 and the lever stayed 2.0",
      len(refused) == 1 and refused[0]["status_code"] == 422 and truth[-1]["transit_capacity"] == 2.0)
aud = by("audit")[0]
check("recording: the audit log shows issued, applied, refused; the transition applied at the tick after issue",
      [e["type"] for e in aud["events"]] == ["override_issued", "override_applied", "override_refused"]
      and aud["transitions"][0]["applied_at_tick"] == t0 + 1)
replay = live(1000, {t0 + 1: {"transit_capacity": 2.0}})
kp = {s["kpis"]["tick"]: s["kpis"] for s in status if s["kpis"].get("tick") is not None}
snaps = {s["tick"]: s for s in replay["snapshots"]}
common = [k for k in kp if k in snaps]
check("recording: every dashboard reading in it equals an offline replay of seed 1000 with the same override tick",
      len(common) >= 55 and all(kp[k] == snaps[k] for k in common), f"{len(common)} readings compared")

print(f"\n{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
