"""v2 Analytics layer: indicator declarations and the generic Aggregator.
Run from the repository root:  python tests/test_analytics_v2.py"""
import importlib.util, json, math, os, random, sys, threading
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from analytics.indicators import IndicatorSpec, IndicatorError, validate_indicators
from analytics.telemetry import Aggregator, PlainListBuffer, TelemetryBuffer, read_field
from agents.agent import AgentEvent
from domains import public_health, economic_shock

spec = importlib.util.spec_from_file_location("v1tel", os.path.join(ROOT, "tests", "reference", "telemetry_v1.py"))
v1tel = importlib.util.module_from_spec(spec); spec.loader.exec_module(v1tel)
res = []


def check(name, ok, detail=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if not ok and detail else ""))


def raises(fn, exc=IndicatorError):
    try: fn()
    except exc: return True
    except Exception: return False
    return False


def _try(fn):
    try: fn()
    except Exception as e: return e
    return None


class Ev(dict):
    """A mapping event, as a domain might define."""


def agg(inds, interval=1): return Aggregator(inds, PlainListBuffer(), interval_ticks=interval)


# a made-up domain: not Public Health, no S/I/R
INDS = [
    IndicatorSpec("at_work", "state", "place", "count_of", category="work"),
    IndicatorSpec("on_road", "state", "place", "count_of", category="road"),
    IndicatorSpec("mean_time", "window", "duration", "mean"),
    IndicatorSpec("total_time", "window", "duration", "sum"),
    IndicatorSpec("done", "window", "duration", "count"),
    IndicatorSpec("failed", "window", "outcome", "count", category="failed"),
    IndicatorSpec("peak_load", "window", "load", "max", source="environment"),
]

# --- 1. a declaration that is wrong cannot be built -------------------------------------------------
mk = IndicatorSpec
check("bad or reserved names are refused", all(raises(lambda n=n: mk(n, "window", "x", "sum")) for n in ("tick", "", "a-b", "1x", "a b")))
check("unknown family or source is refused", raises(lambda: mk("a", "rolling", "x", "sum")) and raises(lambda: mk("a", "window", "x", "sum", source="sky")))
check("op must suit the family", raises(lambda: mk("a", "state", "x", "mean", category=1)) and raises(lambda: mk("a", "window", "x", "count_of")))
check("count_of needs a category; a category on mean/sum/max is refused",
      raises(lambda: mk("a", "state", "x", "count_of")) and raises(lambda: mk("a", "window", "x", "mean", category=1)))
check("a state indicator cannot read the environment", raises(lambda: mk("a", "state", "x", "count_of", category=1, source="environment")))
check("category 0 and False are real categories", mk("a", "state", "x", "count_of", category=0).category == 0 and mk("b", "state", "x", "count_of", category=False).category is False)
check("an unhashable category or a bad field is refused", raises(lambda: mk("a", "state", "x", "count_of", category=[1])) and raises(lambda: mk("a", "window", "x y", "sum")))
check("reference must be a finite number", all(raises(lambda v=v: mk("a", "window", "x", "sum", reference=v)) for v in (True, "1", math.nan, math.inf)))
check("duplicate names and an empty declaration are refused",
      raises(lambda: validate_indicators([mk("a", "window", "x", "sum"), mk("a", "window", "y", "sum")])) and raises(lambda: validate_indicators([])))
check("a bad interval is refused", all(raises(lambda i=i: agg(INDS, i)) for i in (0, -1, 1.5, True)))
check("a spec is immutable", raises(lambda: setattr(INDS[0], "name", "x"), Exception))

# --- 2. v1 equivalence on random streams (v1.0.0 Aggregator as reference) -------------------------------
def stream_equal(interval, seed, n_agents=40, ticks=200, labels="SIR"):
    rng = random.Random(seed); old = v1tel.Aggregator(v1tel.PlainListBuffer(), interval_ticks=interval)
    new = Aggregator(public_health.indicators({}), PlainListBuffer(), interval_ticks=interval)
    state = {a: rng.choice(labels) for a in range(n_agents)}
    for t in range(ticks):
        for a in range(n_agents):
            if rng.random() < 0.1: state[a] = rng.choice(labels)
        evs = [AgentEvent(t, a, 0, 0, state[a]) for a in range(n_agents)]
        old.collect(evs); new.collect(evs)
        so, sn = old.maybe_aggregate(t), new.maybe_aggregate(t)
        if so != sn or (so and list(so) != list(sn)) or old.latest_metrics != new.latest_metrics or list(old.latest_metrics) != list(new.latest_metrics):
            return False, t
    return True, None
ok_all = [stream_equal(i, s)[0] for i in (1, 5, 7, 10) for s in range(5)]
check("Public Health indicators reproduce the v1.0.0 Aggregator on 20 random streams (snapshot, key order, latest_metrics every tick)", all(ok_all), str(ok_all))
check("the initial snapshot is v1's plus tick=None (consistent shape, #5)",
      Aggregator(public_health.indicators({}), PlainListBuffer()).latest_metrics
      == {"tick": None, **v1tel.Aggregator(v1tel.PlainListBuffer()).latest_metrics})
e1 = Aggregator(economic_shock.indicators({}), PlainListBuffer())
check("Economic Shock keeps snapshot keys S, I, R and gives them its own labels",
      [i["name"] for i in e1.describe_indicators()] == ["S", "I", "R"] and [i["label"] for i in e1.describe_indicators()] == ["Solvent", "Distressed", "Restructured"])

# --- 3. interval rule and the empty case ------------------------------------------------------------
a = agg(INDS, interval=5)
a.collect([Ev(agent_id=1, place="work")])
check("no snapshot off the interval boundary", a.maybe_aggregate(3) is None and a.latest_metrics["at_work"] == 0)
check("a snapshot on the boundary", a.maybe_aggregate(5)["at_work"] == 1)
check("nothing pending means no snapshot, even on a boundary", a.maybe_aggregate(10) is None)

# --- 4. state indicators carry each agent forward ---------------------------------------------------
a = agg(INDS, 1)
a.collect([Ev(agent_id=1, place="work"), Ev(agent_id=2, place="road")]); s1 = a.maybe_aggregate(0)
a.collect([Ev(agent_id=2, place="work")]); s2 = a.maybe_aggregate(1)
check("an agent silent in an interval is still counted where it was", (s1["at_work"], s1["on_road"]) == (1, 1) and (s2["at_work"], s2["on_road"]) == (2, 0), str((s1, s2)))
a.collect([Ev(agent_id=1, duration=5.0)]); s3 = a.maybe_aggregate(2)
check("an event without the field does not wipe an agent's state", s3["at_work"] == 2, str(s3))
check("a state event with no agent_id is refused", raises(lambda: (lambda x: (x.collect([Ev(place="work")]), x.maybe_aggregate(0)))(agg(INDS, 1))))
u = agg(INDS, 1); u.collect([Ev(agent_id=1, place="work"), Ev(agent_id=2, place="orbit"), Ev(agent_id=3, place="orbit")]); us = u.maybe_aggregate(0)
check("an unknown category is reported in `unclassified`, not raised and not in the snapshot", u.unclassified == {"place": 2} and "orbit" not in str(us), str(u.unclassified))


# --- 4b. the incremental counts agree with a brute-force reading of the rule ----------------------------
def brute(events_by_tick, interval, field="place"):
    """Reference semantics: each agent's last value of `field` over all events so far, counted at each boundary."""
    last, out = {}, []
    for t, evs in enumerate(events_by_tick):
        for e in evs:
            if e.get(field) is not None and "agent_id" in e: last[e["agent_id"]] = e[field]
        if t % interval == 0 and any(evs for evs in events_by_tick[max(0, t - interval + 1):t + 1]):
            c = {}
            for v in last.values(): c[v] = c.get(v, 0) + 1
            out.append(c)
    return out
def mixed_stream(seed, ticks=120, agents=25):
    rng = random.Random(seed); evs = []
    for t in range(ticks):
        row = []
        for a in range(agents):
            r = rng.random()
            if r < 0.35: row.append(Ev(agent_id=a, place=rng.choice(["home", "road", "work", "gym"])))
            elif r < 0.6: row.append(Ev(agent_id=a, duration=float(rng.randint(1, 30))))          # no state field
            elif r < 0.7: row.append(Ev(agent_id=a, place=rng.choice(["home", "work"]), duration=3.0))
        evs.append(row)
    return evs
ok = True
for seed in range(6):
    for interval in (1, 3, 10):
        stream = mixed_stream(seed); ag2 = agg([mk("w", "state", "place", "count_of", category="work"), mk("h", "state", "place", "count_of", category="home"),
                                               mk("r", "state", "place", "count_of", category="road")], interval)
        got, want = [], brute(stream, interval)
        for t, evs in enumerate(stream):
            ag2.collect(evs); s = ag2.maybe_aggregate(t)
            if s is not None: got.append({"work": s["w"], "home": s["h"], "road": s["r"]})
        want = [{k: c.get(k, 0) for k in ("work", "home", "road")} for c in want]
        if got != want: ok = False; break
check("on random streams mixing state and non-state events, counts equal a brute-force reading of 'last known value' (18 streams)", ok)
e2 = agg([mk("w", "state", "place", "count_of", category="work")], 2)
e2.collect([Ev(agent_id=1, place="work")]); e2.maybe_aggregate(0); e2.collect([Ev(agent_id=1, place="home")]); e2.collect([Ev(agent_id=1, duration=2.0)])
check("an earlier event of the interval supplies the value when the agent's latest event lacks the field", e2.maybe_aggregate(2)["w"] == 0)
e3 = agg([mk("w", "state", "place", "count_of", category="work")], 1)
e3.collect([Ev(agent_id=1, place="work"), Ev(agent_id=1, place="road"), Ev(agent_id=1, place="work")])
check("an agent that changes value several times in one interval is counted once, at its last value", e3.maybe_aggregate(0)["w"] == 1 and sum(e3._count["place"].values()) == 1)

# --- 5. window indicators ---------------------------------------------------------------------------
w = agg(INDS, 1)
w.collect([Ev(agent_id=1, duration=10), Ev(agent_id=2, duration=20.0, outcome="ok"), Ev(agent_id=3, outcome="failed"), Ev(agent_id=4, duration=None)])
sw = w.maybe_aggregate(0)
check("mean, sum and count use only events that carry the field", (sw["mean_time"], sw["total_time"], sw["done"]) == (15.0, 30.0, 2), str(sw))
check("count with a category counts only that value", sw["failed"] == 1)
e = agg(INDS, 1); e.collect([Ev(agent_id=1, place="road")]); se = e.maybe_aggregate(0)
check("an interval with no value: mean is null, sum and count are 0", se["mean_time"] is None and se["total_time"] == 0 and se["done"] == 0 and se["failed"] == 0, str(se))
check("the snapshot is still written when a window is empty", se["tick"] == 0 and se["on_road"] == 1)
check("a bool, string or non-finite value is refused, naming the indicator",
      all(raises(lambda v=v: (lambda x: (x.collect([Ev(agent_id=1, duration=v)]), x.maybe_aggregate(0)))(agg(INDS, 1))) for v in (True, "7", math.nan, math.inf)))
m = agg([mk("m", "window", "x", "max")], 1); m.collect([Ev(x=-3), Ev(x=-1)])
check("max works for negative values", m.maybe_aggregate(0)["m"] == -1)


# --- 5b. min, the primary flag, and the constructor order ------------------------------------------------
mn = agg([mk("lo", "window", "x", "min"), mk("hi", "window", "x", "max")], 1); mn.collect([Ev(x=4), Ev(x=-2), Ev(x=9)]); smn = mn.maybe_aggregate(0)
check("min and max over a window", (smn["lo"], smn["hi"]) == (-2, 9), str(smn))
mn.collect([Ev(y=1)]); check("an empty window is null for min", mn.maybe_aggregate(1)["lo"] is None)
check("at most one indicator may be primary", raises(lambda: validate_indicators([mk("a", "window", "x", "sum", primary=True), mk("b", "window", "x", "sum", primary=True)])))
check("primary must be a bool", raises(lambda: mk("a", "window", "x", "sum", primary="yes")))
check("Public Health and Economic Shock each mark exactly one primary indicator, I",
      all([i["name"] for i in Aggregator(d.indicators({}), PlainListBuffer()).describe_indicators() if i["primary"]] == ["I"] for d in (public_health, economic_shock)))
check("the v1 argument order fails with a clear message", (lambda: (lambda e: isinstance(e, TypeError) and "IndicatorSpec list first" in str(e))(
      next(iter([ex for ex in [_try(lambda: Aggregator(PlainListBuffer(), INDS))] if ex]), None)))())

# --- 6. environment source --------------------------------------------------------------------------
v = agg(INDS, 2)
v.collect([Ev(agent_id=1, load=999)])           # an agent event with an environment field: ignored by the environment indicator
v.collect_environment([Ev(load=3), Ev(load=8), Ev(load=5)])
check("an environment indicator reads only environment events", v.maybe_aggregate(2)["peak_load"] == 8)
v.collect_environment([Ev(load=2)])
check("environment events alone trigger a snapshot", v.maybe_aggregate(4)["peak_load"] == 2)
v.collect([Ev(agent_id=1, place="work")])
check("an environment indicator is null when the environment sent nothing", v.maybe_aggregate(6)["peak_load"] is None)
check("environment events do not feed agent-source indicators", (lambda x: (x.collect_environment([Ev(duration=9)]), x.maybe_aggregate(0)["mean_time"])[1] is None)(agg(INDS, 1)))

# --- 7. reading a field -----------------------------------------------------------------------------
class Obj:
    def __init__(self, **k): self.__dict__.update(k)
    def __getitem__(self, k): return "from-key"
check("an attribute is read before a key", read_field(Obj(duration=4), "duration") == 4)
check("a key is read when there is no attribute", read_field(Obj(), "other") == "from-key")
check("a mapping field named like a dict method is read by key", read_field({"values": 3, "count": 4, "items": 5}, "values") == 3 and read_field({"count": 4}, "count") == 4)
check("a v1 AgentEvent is read unchanged", read_field(AgentEvent(0, 1, 2, 3, "I"), "health_state") == "I")
check("a missing field is not 0 and not None-valued",
      read_field({}, "x") is not None and read_field({"x": None}, "x") is read_field({}, "x"))

# --- 8. safe to read from another thread --------------------------------------------------------------
b = agg(INDS, 1); first = dict(b.latest_metrics)
bad, stop = [], threading.Event()
names = {i.name for i in INDS}
def reader():
    while not stop.is_set():
        snap = b.latest_metrics
        if not names <= set(snap): bad.append(dict(snap))
th = threading.Thread(target=reader); th.start()
for t in range(3000):
    b.collect([Ev(agent_id=t % 5, place="work" if t % 2 else "road", duration=float(t))]); b.collect_environment([Ev(load=t % 7)]); b.maybe_aggregate(t)
stop.set(); th.join()
check("a reader polling latest_metrics during 3000 aggregations never sees a partial snapshot", not bad and first == {"tick": None, **{i.name: i.initial() for i in INDS}}, str(bad[:1]))
before = b.latest_metrics; b.collect([Ev(agent_id=1, place="road")]); b.maybe_aggregate(3001)
check("a snapshot already handed out is never mutated", before is not b.latest_metrics and before["tick"] == 2999)
snap = b.maybe_aggregate(3002) if b.collect([Ev(agent_id=1, place="work")]) is None else None
snap["at_work"] = 999; b.latest_metrics["at_work"] = 999
check("mutating a handed-out snapshot cannot corrupt latest_metrics (#5)",
      b.latest_metrics["at_work"] != 999 and b.latest_metrics["tick"] == 3002)

# --- 9. serving ------------------------------------------------------------------------------------
d = agg(INDS, 1).describe_indicators()
check("describe_indicators is JSON-serialisable, in declaration order", [x["name"] for x in d] == [i.name for i in INDS] and json.loads(json.dumps(d)) == d)
check("the Aggregator accepts the real threaded buffer", Aggregator(INDS, TelemetryBuffer()) is not None)

print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
