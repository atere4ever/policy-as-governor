"""v2 Policy layer against the v1.0.0 release layer (with its audit trail).
Same configs, same schedules and overrides, 100 ticks:
  * every PolicyState equal, lever for lever;
  * every audit event equal apart from wall_time, with override 'fields'
    compared in normalised form (decision DEC-009: v2 logs cleaned values,
    so cells are sorted lists and numbers are floats).
The reference file is tests/reference/policy_layer_v1.py, extracted from the
v1.0.0 tag. Run from the repository root:  python tests/test_policy_reference.py"""
import importlib.util, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
import policy.policy_layer as pl
from domains.economic_shock import levers as ECON
from domains.public_health import levers as PH

spec = importlib.util.spec_from_file_location("v1", os.path.join(ROOT, "tests", "reference", "policy_layer_v1.py"))
v1 = importlib.util.module_from_spec(spec); spec.loader.exec_module(v1)
res = []
def check(n, c, d=""):
    res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f"  [{d}]" if not c and d else ""))

LEVERS = ("closed_quadrants", "campaign_intensity", "resource_multiplier")
def flat_v1(s, keep=LEVERS):
    out = {"tick": s.tick}
    for k in keep: out[k] = getattr(s, k)
    return out
def flat_v2(s): return {"tick": s.tick, **dict(s.values)}

def norm_field(k, v):
    if k == "closed_quadrants": return sorted([list(c) for c in v])
    if isinstance(v, (int, float)) and not isinstance(v, bool): return float(v)
    return v
def norm_events(evs):
    out = []
    for e in evs:
        e = {k: v for k, v in e.items() if k != "wall_time"}
        if "fields" in e: e["fields"] = {k: norm_field(k, v) for k, v in e["fields"].items()}
        if "previous_in_force" in e: e["previous_in_force"] = {k: norm_field(k, v) for k, v in e["previous_in_force"].items()}
        out.append(e)
    return out

def drive(L):
    states = []
    for t in range(100):
        if t == 40: L.inject_override(campaign_intensity=1)
        if t == 50: L.inject_override(closed_quadrants=[(2, 2), (0, 1)], resource_multiplier=1.5)
        if t == 70: L.inject_override(closed_quadrants=[])
        states.append(L.get_state(t))
    return states

cfg = {"grid": {"width": 20, "height": 20, "quadrant_size": 5},
       "policy_schedule": {"30": {"campaign_intensity": 0.8, "closed_quadrants": [[0, 0], [0, 1]]},
                           "60": {"campaign_intensity": 0.2}, "75": {"resource_multiplier": 2.5}}}
a, b = v1.PolicyLayer(cfg), pl.PolicyLayer(ECON(cfg), cfg)
sa, sb = drive(a), drive(b)
check("Economic Shock levers: every PolicyState equal to v1.0.0 over 100 ticks",
      all(flat_v1(x) == flat_v2(y) for x, y in zip(sa, sb)))
check("Economic Shock levers: audit log equal to v1.0.0 (wall_time ignored, fields normalised)",
      norm_events(a.events()) == norm_events(b.events()))

cfg2 = {"grid": {"width": 20, "height": 20, "quadrant_size": 4},
        "policy_schedule": {"30": {"closed_quadrants": [[1, 1], [1, 2], [2, 1], [2, 2]]}}}
a, b = v1.PolicyLayer(cfg2), pl.PolicyLayer(PH(cfg2), cfg2)
ok = True
for t in range(100):
    if t == 45: a.inject_override(campaign_intensity=0.5); b.inject_override(campaign_intensity=0.5)
    ok &= flat_v1(a.get_state(t), LEVERS[:2]) == flat_v2(b.get_state(t))
check("Public Health levers: same states as v1.0.0 on a single-entry schedule (without resource_multiplier)", ok)

# Multi-entry schedules deliberately differ from v1 since #3: entries merge
# cumulatively, so the tick-30 closures persist past the tick-60 campaign
# entry instead of silently reverting.
cfg3 = {"grid": {"width": 20, "height": 20, "quadrant_size": 4},
        "policy_schedule": {"30": {"closed_quadrants": [[1, 1]]}, "60": {"campaign_intensity": 0.8}}}
b = pl.PolicyLayer(PH(cfg3), cfg3)
states = {t: b.get_state(t) for t in (59, 60, 99)}
check("multi-entry schedule merges cumulatively (#3)",
      states[59].closed_quadrants == frozenset({(1, 1)})
      and states[60].campaign_intensity == 0.8
      and states[99].closed_quadrants == frozenset({(1, 1)}))

print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
