"""v2 Policy layer: lever declarations, validation, refusal, generic behaviour.
Run:  python tests/test_policy_v2.py"""
import dataclasses, json, os, re, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from policy.policy_layer import LeverSpec, LeverError, PolicyLayer, PolicyState, FrozenValues
res = []


def check(name, ok, detail=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if not ok and detail else ""))


def raises(fn, exc=LeverError):
    try: fn()
    except exc: return True
    except Exception: return False
    return False


# --- 1. a spec that is wrong cannot be constructed -------------------------------------------------
check("reserved or malformed lever names are refused",
      all(raises(lambda n=n: LeverSpec(n, "float", 0.0)) for n in ("tick", "values", "_x", "a-b", "class", "", "1x")))
check("unknown kind is refused", raises(lambda: LeverSpec("x", "complex", 0)))
check("a default outside its own range is refused", raises(lambda: LeverSpec("x", "float", 2.0, lo=0.0, hi=1.0)))
check("lo above hi is refused", raises(lambda: LeverSpec("x", "float", 0.5, lo=1.0, hi=0.0)))
check("choice needs choices; other kinds must not have them",
      raises(lambda: LeverSpec("x", "choice", "a")) and raises(lambda: LeverSpec("x", "float", 0.0, choices=("a",))))
check("bool and choice take no bounds", raises(lambda: LeverSpec("x", "bool", False, lo=0)) and raises(lambda: LeverSpec("x", "choice", "a", hi=1, choices=("a",))))

# --- 2. per-kind validation ---------------------------------------------------------------------------
f = LeverSpec("f", "float", 0.5, lo=0.0, hi=1.0)
check("float: int is accepted and normalised to float", f.validate(1) == 1.0 and type(f.validate(1)) is float)
check("float: bool, str, None, nan, inf, below and above are refused",
      all(raises(lambda v=v: f.validate(v)) for v in (True, "0.5", None, float("nan"), float("inf"), -0.01, 1.01)))
check("float: bounds are inclusive", f.validate(0.0) == 0.0 and f.validate(1.0) == 1.0)
i = LeverSpec("i", "int", 3, lo=0, hi=10)
check("int: accepts int; refuses float, bool, out of range",
      i.validate(4) == 4 and all(raises(lambda v=v: i.validate(v)) for v in (1.5, 2.0, True, 11, -1)))
b = LeverSpec("b", "bool", False)
check("bool: accepts bool only", b.validate(True) is True and all(raises(lambda v=v: b.validate(v)) for v in (1, 0, "true", None)))
c = LeverSpec("c", "choice", "a", choices=("a", "b", 3))
check("choice: exact members only (type-strict)", c.validate("b") == "b" and c.validate(3) == 3 and all(raises(lambda v=v: c.validate(v)) for v in ("z", 3.0, True, None)))
z = LeverSpec("z", "cells", (), lo=0, hi=4)
check("cells: lists, tuples and sets normalise to a frozenset of integer tuples",
      z.validate([[1, 2], (1, 2), (3, 4)]) == frozenset({(1, 2), (3, 4)}) and z.validate(set()) == frozenset() and z.default == frozenset())
check("cells: strings, wrong length, floats, bools and out-of-range cells are refused",
      all(raises(lambda v=v: z.validate(v)) for v in ("1,1", [[1]], [[1, 2, 3]], [[1.0, 2]], [[True, 1]], [[5, 0]], [[0, -1]], [["a", "b"]], 7, None)))

# --- 3. layer construction ----------------------------------------------------------------------------
LV = [LeverSpec("toll", "float", 0.0, lo=0.0), LeverSpec("gate_open", "bool", True),
      LeverSpec("mode", "choice", "peak", choices=("peak", "offpeak")), LeverSpec("zones", "cells", (), lo=0, hi=9)]
check("duplicate lever names are refused", raises(lambda: PolicyLayer([LV[0], LV[0]], {})))
check("a schedule naming an unknown lever fails at construction, before tick 0",
      raises(lambda: PolicyLayer(LV, {"policy_schedule": {"30": {"tool": 1.0}}})))
check("a schedule with an invalid value fails at construction",
      raises(lambda: PolicyLayer(LV, {"policy_schedule": {"30": {"toll": -1.0}}})) and raises(lambda: PolicyLayer(LV, {"policy_schedule": {"30": {"zones": [[99, 0]]}}})))
check("empty and missing schedules are fine", PolicyLayer(LV, {}).get_state(0).toll == 0.0 and PolicyLayer(LV, {"policy_schedule": None}).get_state(0).toll == 0.0)
check("string and int schedule keys behave the same",
      PolicyLayer(LV, {"policy_schedule": {"5": {"toll": 2.0}}}).get_state(5).toll == PolicyLayer(LV, {"policy_schedule": {5: {"toll": 2.0}}}).get_state(5).toll == 2.0)

# --- 4. a toy domain works with no change to the layer -------------------------------------------------
L = PolicyLayer(LV, {"policy_schedule": {"10": {"toll": 1.5, "zones": [[1, 1], [2, 2]]}}})
s0 = L.get_state(0)
check("defaults come from the specs", (s0.toll, s0.gate_open, s0.mode, s0.zones) == (0.0, True, "peak", frozenset()))
check("scheduled values apply from their tick and persist", L.get_state(9).toll == 0.0 and L.get_state(10).toll == 1.5 and L.get_state(50).zones == frozenset({(1, 1), (2, 2)}))
L.get_state(51)
ev = L.inject_override(mode="offpeak", gate_open=False)
check("override_issued carries only the validated fields", ev["type"] == "override_issued" and ev["fields"] == {"mode": "offpeak", "gate_open": False} and ev["previous_in_force"] == {"mode": "peak", "gate_open": True})
check("override is first seen at the next tick, all fields together", L.peek_state(51).mode == "offpeak" and (lambda s52: (s52.mode, s52.gate_open) == ("offpeak", False))(L.get_state(52)))
check("override outranks the schedule, which outranks the default", (lambda: (L.inject_override(toll=9.0), L.get_state(53).toll)[1])() == 9.0)
st = L.get_state(60)
check("state_dict lists levers in declaration order", list(L.state_dict(st)) == ["tick", "toll", "gate_open", "mode", "zones"], str(list(L.state_dict(st))))
check("audit log is JSON-serialisable and cells are sorted lists", bool(json.dumps(L.events())) and L.state_dict(st)["zones"] == [[1, 1], [2, 2]])
check("describe_levers gives the declaration", [d["name"] for d in L.describe_levers()] == ["toll", "gate_open", "mode", "zones"] and L.describe_levers()[3]["hi"] == 9)

# --- 5. refusal: logged, atomic, never queued ---------------------------------------------------------
L = PolicyLayer(LV, {})
for t in range(4): L.get_state(t)
n0 = len(L.events())
check("unknown lever is refused", raises(lambda: L.inject_override(tool=1.0)))
check("out-of-range value is refused", raises(lambda: L.inject_override(toll=-5.0)))
check("wrong type is refused", raises(lambda: L.inject_override(gate_open="yes")))
check("a multi-field override with one bad field is refused whole", raises(lambda: L.inject_override(toll=3.0, mode="nonsense")))
ref = [e for e in L.events() if e["type"] == "override_refused"]
check("each refusal is one override_refused event with reason and issued_during_tick",
      len(ref) == 4 and all(e["reason"] and e["issued_during_tick"] == 3 and "wall_time" in e for e in ref) and len(L.events()) == n0 + 4)
check("refusal reason names the problem and the declared levers", "unknown lever 'tool'" in ref[0]["reason"] and "toll" in ref[0]["reason"])
s = L.get_state(4)
check("a refused override never reaches a snapshot and nothing is applied", s.toll == 0.0 and s.mode == "peak" and not any(e["type"] == "override_applied" for e in L.events()))
ok_ev = L.inject_override(toll=2.0)
check("refusals consume no override_id", ok_ev["override_id"] == 1)
check("the refused log is JSON-serialisable even for odd values", (lambda: (raises(lambda: L.inject_override(toll=object())), bool(json.dumps(L.events())))[1])())
check("event ids stay strictly increasing", [e["event_id"] for e in L.events()] == list(range(1, len(L.events()) + 1)))

# --- 6. snapshot is immutable and behaves like v1's dataclass ------------------------------------------
st = PolicyLayer(LV, {}).get_state(3)
def _set(): st.toll = 9.0
check("PolicyState is frozen", raises(_set, dataclasses.FrozenInstanceError))
def _setv(): st.values["toll"] = 9.0
check("values mapping is read-only", raises(_setv, TypeError))
check("snapshots hash, compare and copy", hash(st) == hash(PolicyLayer(LV, {}).get_state(3)) and st == PolicyLayer(LV, {}).get_state(3) and dataclasses.asdict(st)["tick"] == 3)
check("equal value mappings hash equal whatever their order", hash(FrozenValues({"a": 1, "b": 2})) == hash(FrozenValues({"b": 2, "a": 1})) and FrozenValues({"a": 1, "b": 2}) == FrozenValues({"b": 2, "a": 1}))
check("attribute access and mapping access agree", all(getattr(st, k) == v for k, v in st.values.items()))
check("a lever that is not declared is not an attribute", not hasattr(st, "campaign_intensity"))

# --- 7. the layer and the API contain no lever or domain names -----------------------------------------
LEVER_WORDS = re.compile(r"closed_quadrants|campaign_intensity|resource_multiplier|quadrant|health_state|infect|recover|congestion|\btransit\b", re.I)
for rel in ("policy/policy_layer.py", "dashboard/api_server.py"):
    txt = open(os.path.join(ROOT, rel), encoding="utf8").read()
    hits = sorted(set(m.group(0).lower() for m in LEVER_WORDS.finditer(txt)))
    check(f"{rel} contains no lever or domain names", not hits, str(hits))

# --- 8. cumulative schedules, strict parsing, tick guard, empty override (#3, #9) ----------------------
L = PolicyLayer(LV, {"policy_schedule": {"10": {"zones": [[1, 1]]}, "20": {"toll": 2.0}}})
check("a later schedule entry does not revert an earlier lever",
      L.get_state(15).zones == frozenset({(1, 1)}) and (lambda s: s.toll == 2.0 and s.zones == frozenset({(1, 1)}))(L.get_state(25)))
L = PolicyLayer(LV, {"policy_schedule": {"10": {"toll": 1.0}, "20": {"toll": 2.0}}})
check("a later entry wins for the lever it names", L.get_state(25).toll == 2.0)
check("float schedule keys are refused, not truncated",
      raises(lambda: PolicyLayer(LV, {"policy_schedule": {30.9: {"toll": 1.0}}}))
      and raises(lambda: PolicyLayer(LV, {"policy_schedule": {30.0: {"toll": 1.0}}})))
check("duplicate schedule keys after normalisation are refused",
      raises(lambda: PolicyLayer(LV, {"policy_schedule": {"30": {"toll": 1.0}, 30: {"toll": 2.0}}})))
check("non-mapping schedule entries and schedules are refused",
      raises(lambda: PolicyLayer(LV, {"policy_schedule": {"30": []}}))
      and raises(lambda: PolicyLayer(LV, {"policy_schedule": {"30": None}}))
      and raises(lambda: PolicyLayer(LV, {"policy_schedule": [("30", {})]})))
L = PolicyLayer(LV, {}); L.get_state(5)
check("duplicate and backwards ticks are refused and record nothing",
      raises(lambda: L.get_state(5)) and raises(lambda: L.get_state(3)) and L._last_tick == 5)
check("allow_replay explicitly opts out of the tick guard", L.get_state(5, allow_replay=True).tick == 5)
check("an empty override is refused and logged, consuming no override_id",
      raises(lambda: L.inject_override())
      and L.events()[-1]["type"] == "override_refused"
      and L.inject_override(toll=1.0)["override_id"] == 1)

print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
