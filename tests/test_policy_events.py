"""Tests for the PolicyLayer audit trail. Put in tests/ and run: python tests/test_policy_events.py
Optional: drop the ORIGINAL policy_layer.py next to this file as policy_layer_orig.py to also run the
behaviour-equivalence and cost checks."""
import importlib.util, json, os, sys, threading, time, dataclasses
HERE=os.path.dirname(os.path.abspath(__file__)); ORIG=os.path.join(HERE,"policy_layer_orig.py")
spec=importlib.util.spec_from_file_location("pl",os.path.join(HERE,"..","policy","policy_layer.py")); pl=importlib.util.module_from_spec(spec); spec.loader.exec_module(pl)
sys.path.insert(0,os.path.join(HERE,".."))
from domains.economic_shock import levers as ECON
def mk(mod,cfg): return mod.PolicyLayer(ECON(cfg),cfg)
def flat(st):  # tick + lever values, comparable across the v1 dataclass and the v2 snapshot
    return {"tick":st.tick, **(dict(st.values) if hasattr(st,"values") else {k:getattr(st,k) for k in ("closed_quadrants","campaign_intensity","resource_multiplier")})}
res=[]
def check(n,c,d=""):
    res.append(bool(c)); print(("PASS " if c else "FAIL ")+n+(f"  [{d}]" if not c and d else ""))
def types(L): return [e["type"] for e in L.events()]

# 1. the normal case: override issued during tick 30 -> first in snapshot 31
L=mk(pl,{})
for t in range(31): L.get_state(t)
ev=L.inject_override(campaign_intensity=0.8)
check("issued event returned and logged", ev["type"]=="override_issued" and L.events()[0]["override_id"]==ev["override_id"])
check("issued_during_tick = last built tick (30)", ev["issued_during_tick"]==30, str(ev))
check("previous_in_force recorded (0.0)", ev["previous_in_force"]=={"campaign_intensity":0.0}, str(ev["previous_in_force"]))
check("not applied yet", L.transitions()[0]["applied_at_tick"] is None)
s31=L.get_state(31)
tr=L.transitions()[0]
check("applied_at_tick = 31, from the snapshot itself", tr["applied_at_tick"]==31 and s31.campaign_intensity==0.8, str(tr))
check("applied event carries the snapshot state", L.events()[-1]["state"]["campaign_intensity"]==0.8 and L.events()[-1]["state"]["tick"]==31)
L.get_state(32); L.get_state(33)
check("applied exactly once", types(L).count("override_applied")==1)

# 2. the section-4 timing case: override lands after the API stamped tick 30 but before the loop built snapshot 30
L=mk(pl,{})
for t in range(30): L.get_state(t)           # last built = 29; the loop has set _current_tick=30 but not yet built it
ev=L.inject_override(campaign_intensity=0.8)
s30=L.get_state(30)
tr=L.transitions()[0]
check("race window: effect is at tick 30 and the log says so", s30.campaign_intensity==0.8 and tr["applied_at_tick"]==30, str(tr))
check("race window: issued_during_tick is 29 (not the API's 30)", tr["issued_during_tick"]==29, str(tr))

# 3. peek_state is a pure read
L=mk(pl,{})
for t in range(10): L.get_state(t)
L.inject_override(campaign_intensity=0.5)
n=len(L.events()); lt=L._last_tick
for _ in range(100): p=L.peek_state(10)
check("peek_state shows the pending value", p.campaign_intensity==0.5)
check("peek_state records nothing, consumes nothing", len(L.events())==n and L._last_tick==lt and L.transitions()[0]["applied_at_tick"] is None)
check("polling peek_state does not move the applied tick", (L.get_state(10), L.transitions()[0]["applied_at_tick"])[1]==10)

# 4. before the first tick
L=mk(pl,{}); ev=L.inject_override(campaign_intensity=0.3); L.get_state(0)
check("override before tick 0: issued None, applied 0", ev["issued_during_tick"] is None and L.transitions()[0]["applied_at_tick"]==0)

# 5. two overrides in one tick: both applied at the same snapshot, later wins
L=mk(pl,{}); L.get_state(0)
L.inject_override(campaign_intensity=0.2); L.inject_override(campaign_intensity=0.9, resource_multiplier=1.5)
s=L.get_state(1); tr=L.transitions()
check("two overrides share the applied tick; last write wins", [t["applied_at_tick"] for t in tr]==[1,1] and s.campaign_intensity==0.9 and s.resource_multiplier==1.5)
check("second override's previous_in_force is the first's value", tr[1]["previous_in_force"]["campaign_intensity"]==0.2, str(tr[1]))

# 6. scheduled policy changes are logged once, at the first snapshot that uses them
L=mk(pl,{"policy_schedule":{"30":{"campaign_intensity":0.8},"60":{"campaign_intensity":0.2}}})
for t in range(90): L.get_state(t)
sch=[(e["schedule_tick"],e["first_state_tick"]) for e in L.events() if e["type"]=="schedule_active"]
check("schedule_active logged at 30 and 60, once each", sch==[(30,30),(60,60)], str(sch))

# 7. closed_quadrants round-trip and JSON
L=mk(pl,{}); L.get_state(0); L.inject_override(closed_quadrants=[(0,0),(1,1)]); L.get_state(1)
check("event log is JSON-serialisable", bool(json.dumps(L.events())))
check("closed_quadrants logged as sorted lists", L.events()[-1]["state"]["closed_quadrants"]==[[0,0],[1,1]], str(L.events()[-1]["state"]))

# 8. events() returns copies; the log is append-only
L=mk(pl,{}); L.get_state(0); L.inject_override(campaign_intensity=0.4)
e=L.events(); e[0]["fields"]["campaign_intensity"]=99; e.clear()
check("mutating a returned copy does not alter the log", L.events()[0]["fields"]["campaign_intensity"]==0.4 and len(L.events())==1)
ids=[x["event_id"] for x in (L.get_state(1) and L.events())]
check("event ids strictly increasing from 1", ids==list(range(1,len(ids)+1)), str(ids))

# 9. behaviour unchanged vs the original layer (runs only if policy_layer_orig.py is present)
HAVE_ORIG=os.path.exists(ORIG)
if HAVE_ORIG:
    class Old: pass
    spec2=importlib.util.spec_from_file_location("prev",ORIG); orig=importlib.util.module_from_spec(spec2); spec2.loader.exec_module(orig)
    # Single-entry schedule: identical to the original layer. (Multi-entry
    # schedules deliberately differ since #3: entries now merge cumulatively
    # instead of the latest entry reverting earlier levers.)
    cfg={"policy_schedule":{"30":{"campaign_intensity":0.8,"closed_quadrants":[[0,0],[0,1]]}}}
    a,b=orig.PolicyLayer(cfg),mk(pl,cfg)
    same=all(flat(a.get_state(t))==flat(b.get_state(t)) for t in range(100))
    a.inject_override(campaign_intensity=0.5); b.inject_override(campaign_intensity=0.5)
    same2=all(flat(a.get_state(t))==flat(b.get_state(t)) for t in range(100,200))
    check("identical PolicyState sequence to the original layer (single-entry schedule and override)", same and same2)


# 10. threaded: API-style writer + loop reader + status poller
def hammer(seconds=3.0):
    L=mk(pl,{}); stop=threading.Event(); issued=[]; torn=[0]; reads=[0]
    def writer():
        k=0
        while not stop.is_set():
            k+=1; v=(k%1000)/1000.0+0.001; issued.append(L.inject_override(campaign_intensity=v, resource_multiplier=v)["override_id"]); time.sleep(0.0005)  # both fields always equal; kept inside the declared range
    def poller():
        while not stop.is_set(): L.peek_state(L._last_tick or 0)
    def loop():
        t=0
        while not stop.is_set():
            s=L.get_state(t); reads[0]+=1
            if s.campaign_intensity!=s.resource_multiplier and not (s.campaign_intensity==0.0 and s.resource_multiplier==1.0): torn[0]+=1
            t+=1
    ts=[threading.Thread(target=f) for f in (writer,poller,loop)]; sys.setswitchinterval(1e-6)
    [x.start() for x in ts]; time.sleep(seconds); stop.set(); [x.join() for x in ts]
    L.get_state(10**6)  # flush anything still pending
    return L,issued,torn[0],reads[0]
L,issued,torn,reads=hammer()
tr=L.transitions(); ev=L.events()
check("threaded: no torn snapshots", torn==0, str(torn))
check("threaded: every issued override applied exactly once", sorted(t["override_id"] for t in tr)==sorted(issued) and all(t["applied_at_tick"] is not None for t in tr) and sum(e["type"]=="override_applied" for e in ev)==len(issued), f"{len(issued)} issued")
check("threaded: applied tick is never before the tick after it was issued", all((t["issued_during_tick"] is None and t["applied_at_tick"]>=0) or t["applied_at_tick"]>=t["issued_during_tick"]+1 for t in tr))
print(f"  ({len(issued)} overrides, {reads} snapshots)")

# 11. cost of the audit trail
def bench(mod,n=200000):
    cfg={"policy_schedule":{"30":{"campaign_intensity":0.8}}}; L=(mk(mod,cfg) if mod is pl else mod.PolicyLayer(cfg)); t0=time.perf_counter()
    for t in range(n): L.get_state(t % 150, allow_replay=True) if mod is pl else L.get_state(t % 150)
    return (time.perf_counter()-t0)/n*1e6
print(f"  get_state cost: {bench(pl):.2f} us/call with audit trail"+(f" (original {bench(orig):.2f})" if HAVE_ORIG else ""))
print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
