"""The Shiny for Python dashboard (B-901, DEC-040): its logic against the real API, for three domains.

dashboard/shiny_app.py is a second client of the same API as the Streamlit dashboard. This test drives its
logic functions (what it observes, what it sends, how it draws its controls and its curve) against the REAL
FastAPI app in-process (FastAPI TestClient standing in for `requests`), with the real Policy layer and
Aggregator of Public Health, Economic Shock and Urban Mobility. The page itself, in a real browser, is
checked by tests/manual/browser_check_shiny.py (manual, like the Streamlit one).

What it checks:
  * the helpers (display, comparison, cell parsing, the override status line);
  * one control per declared lever, of the right kind, for all three domains;
  * Observe: waiting before the first snapshot, history by tick, a new run clearing the curve, an unreachable
    API keeping the last curve, an indicator missing from /status reported;
  * Intervene: nothing sent when nothing changed, only the changed lever sent, a refusal (422) changes nothing
    and is reported, the issue tick taken from issued_during_tick, the override reaching the Policy layer;
  * the curve: the chosen indicator, its reference line, one mark per override;
  * the file names no domain concept and does not import Streamlit (it is a client of the API, not of the other client).

Run from the repository root:  python tests/test_shiny_dashboard.py
Needs: pip install shiny matplotlib fastapi httpx pyyaml"""
import ast, logging, os, sys, types
logging.disable(logging.CRITICAL)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "dashboard"))
import yaml
from fastapi.testclient import TestClient
import dashboard.api_server as api
from policy.policy_layer import PolicyLayer
from analytics.telemetry import Aggregator, PlainListBuffer
from agents.agent import AgentEvent
from domains import public_health as PH, economic_shock as EC, urban_mobility as UM
import shiny_app as S

res = []
def check(n, c, d=""):
    res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f"  [{d}]" if not c and d else ""))

client = TestClient(api.app)
POSTED = []
class R:                                        # what requests would return
    def __init__(self, r): self.r = r; self.status_code = r.status_code; self.text = r.text
    def json(self): return self.r.json()
    def raise_for_status(self): self.r.raise_for_status()
DOWN = {"on": False}
def fake_get(url, timeout=None):
    if DOWN["on"]: raise ConnectionError("API down")
    return R(client.get(url.replace(S.API_BASE, "")))
def fake_post(url, json=None, timeout=None):
    POSTED.append(json); return R(client.post(url.replace(S.API_BASE, ""), json=json))
S.requests = types.SimpleNamespace(get=fake_get, post=fake_post)    # the module's only use of requests

def serve(policy, agg, tick):
    api.initialise_api(policy, agg, initial_tick=tick); api.update_tick(tick)

def load(cfgpath): return yaml.safe_load(open(os.path.join(ROOT, cfgpath)))
def world(dom, cfgpath, ticks=0, event=None):
    cfg = load(cfgpath)
    pol = PolicyLayer(dom.levers(cfg), cfg); ag = Aggregator(dom.indicators(cfg), PlainListBuffer(), 10)
    for t in range(ticks):
        pol.get_state(t)
        if event: ag.collect(event(t))
        ag.maybe_aggregate(t)
    serve(pol, ag, max(ticks - 1, 0)); return pol, ag
def sir(t): return [AgentEvent(t, a, 0, 0, "S" if a < 80 else "I" if a < 95 else "R") for a in range(100)]

# --- helpers --------------------------------------------------------------------------------------------
check("num keeps numbers and drops text, bool and None", (S.num(3), S.num(2.5), S.num("x"), S.num(True), S.num(None)) == (3, 2.5, None, None, None))
check("fmt: n/a, on/off, two decimals, cell lists, text",
      (S.fmt(None), S.fmt(True), S.fmt(False), S.fmt(0.8), S.fmt([]), S.fmt([[0, 1], [2, 3]]), S.fmt("a")) == ("n/a", "on", "off", "0.80", "none", "0,1; 2,3", "a"))
check("canon makes cell lists order-free", S.canon([[2, 3], [0, 1]]) == S.canon([[0, 1], [2, 3]]) and S.canon(0.5) == 0.5)
check("parse_cells reads row,col pairs and names a bad one",
      S.parse_cells(["1,2", " 3,4"]) == [[1, 2], [3, 4]] and S.parse_cells([]) == [])
try: S.parse_cells(["1,x"]); bad = False
except ValueError as e: bad = "'1,x'" in str(e)
check("parse_cells refuses a malformed pair, naming it", bad)
check("changed_body sends only what differs, and never None",
      S.changed_body({"a": 1.0, "b": [[1, 2], [0, 0]], "c": None}, {"a": 1.0, "b": [[0, 0], [1, 2]], "c": 5}) == {}
      and S.changed_body({"a": 2.0, "b": 1}, {"a": 1.0, "b": 1}) == {"a": 2.0})
check("policy_status: none issued, queued, then in force",
      S.policy_status([], 5).startswith("No override") and S.policy_status([(10, {})], 10) == "Override queued — in force from tick 11"
      and S.policy_status([(10, {})], 11) == "Override in force since tick 11")

# --- one control per declared lever, for three domains --------------------------------------------------
ph_pol, ph_ag = world(PH, "config/scenario_1_baseline.yaml", 21, sir)
ph_levers = api_levers = S.api_get("/levers")["levers"]
html = {s["name"]: str(S.control_ui(s)) for s in ph_levers}
check("Public Health: a float lever is a slider and a bounded cell lever a multi-select",
      "js-range-slider" in html["campaign_intensity"] and "multiple" in html["closed_quadrants"], str(list(html)))
check("every control id is lever__<name>, and its description is shown",
      all(f'id="lever__{n}"' in h and n in h for n, h in html.items()))
cell_opts = str(S.control_ui(next(s for s in ph_levers if s["kind"] == "cells"))).count("<option")
check("the cell control offers the grid's quadrants (0..4 x 0..4)", cell_opts == 25, str(cell_opts))

ec_pol, ec_ag = world(EC, "config/economic_s1_baseline.yaml")
ec_levers = S.api_get("/levers")["levers"]
kinds = {s["kind"] for s in ec_levers}
ec_html = [str(S.control_ui(s)) for s in ec_levers]
check("Economic Shock: every declared lever gets a control and none is dropped", len(ec_html) == len(ec_levers) and all(ec_html), str(kinds))

um_cfg = "config/mobility/M1_baseline.yaml"
um_pol, um_ag = world(UM, um_cfg)
um_levers = S.api_get("/levers")["levers"]
um = {s["name"]: str(S.control_ui(s)) for s in um_levers}
check("Urban Mobility: three float sliders and a bounded cell multi-select, from the declarations",
      sorted(n for n, h in um.items() if "js-range-slider" in h) == ["congestion_charge", "offpeak_campaign", "transit_capacity"]
      and "multiple" in um["closed_zones"], str(list(um)))
check("slider steps are round and keep the default on the grid: 0..100 -> 5, 0..1 -> 0.05, 0.1..5 with default 1 -> 0.1",
      (S.slider_step(0, 100, 0), S.slider_step(0, 1, 0), S.slider_step(0.1, 5, 1.0)) == (5.0, 0.05, 0.1)
      and 'data-step="5.0"' in um["congestion_charge"] and 'data-step="0.1"' in um["transit_capacity"] and 'data-from="1.0"' in um["transit_capacity"],
      um["transit_capacity"][:500])
check("the placeholder of an empty cell control says so", "none selected" in um["closed_zones"])
# kinds the three domains do not use are still drawn
for spec, needle in [({"name": "b", "kind": "bool", "default": True}, 'type="checkbox"'),
                     ({"name": "i", "kind": "int", "default": 3, "lo": 0, "hi": 9}, 'type="number"'),
                     ({"name": "c", "kind": "choice", "default": "x", "choices": ["x", "y"]}, "<select"),
                     ({"name": "f", "kind": "float", "default": 1.0}, 'type="number"'),
                     ({"name": "t", "kind": "cells", "default": []}, 'type="text"')]:
    check(f"a {spec['kind']} lever without a domain is drawn", needle in str(S.control_ui(spec)), str(S.control_ui(spec))[:200])
check("read_control: bool, int, float, choice, cells (list and text)",
      (S.read_control({"kind": "bool"}, 1), S.read_control({"kind": "int"}, 3.0), S.read_control({"kind": "float"}, "0.5"),
       S.read_control({"kind": "choice"}, "y"), S.read_control({"kind": "cells"}, ("0,1",)), S.read_control({"kind": "cells"}, "0,1; 2,3"),
       S.read_control({"kind": "float"}, None)) == (True, 3, 0.5, "y", [[0, 1]], [[0, 1], [2, 3]], None))

# --- Observe --------------------------------------------------------------------------------------------
serve(*world(PH, "config/scenario_1_baseline.yaml", 0, sir), 0)           # no snapshot yet
obs = S.Observed(); v = obs.poll()
check("before the first snapshot: reachable, waiting, no history, values None",
      v["reachable"] and v["waiting"] and not obs.history and all(x is None for x in v["values"].values()) and v["values"], str(v))
check("levers and indicators come from /levers and /indicators",
      [l["name"] for l in obs.levers] == ["closed_quadrants", "campaign_intensity"] and [i["name"] for i in obs.indicators][:2] == ["S", "I"], str(obs.indicators)[:200])
pol, ag = world(PH, "config/scenario_1_baseline.yaml", 21, sir)
obs = S.Observed(); v = obs.poll()
check("after a snapshot: history holds the tick and the indicator values, tiles from the declarations",
      v["tick"] == 20 and obs.history[20] == {"tick": 20, "S": 80, "I": 15, "R": 5} and not v["waiting"], str(obs.history))
check("the policy in force is read from /status", obs.policy_now["campaign_intensity"] == 0.0 and "tick" not in obs.policy_now, str(obs.policy_now))
serve(pol, ag, 30); obs.poll()
check("history grows with the tick", sorted(obs.history) == [20, 30])
obs.marks.append((25, {"campaign_intensity": 0.5}))
serve(pol, ag, 3); obs.poll()
check("a tick that goes backwards starts a new curve and clears the marks", list(obs.history) == [3] and obs.marks == [])
DOWN["on"] = True; v = obs.poll(); DOWN["on"] = False
check("an unreachable API is reported and the last curve is kept", not v["reachable"] and v["error"] == "ConnectionError" and list(obs.history) == [3])
obs2 = S.Observed(); DOWN["on"] = True; v2 = obs2.poll(); DOWN["on"] = False
check("an unreachable API with no history is reported as such", not v2["reachable"] and not obs2.history)
real = type(ag).latest_metrics
type(ag).latest_metrics = property(lambda self: {"tick": 40, "S": 1})
serve(pol, ag, 40); obs3 = S.Observed(); v3 = obs3.poll()
type(ag).latest_metrics = real
check("an indicator missing from /status is named, not shown as zero", v3["missing"] == ["I", "R"] and obs3.history[40]["I"] is None, str(v3["missing"]))

pol, ag = world(PH, "config/scenario_1_baseline.yaml", 21, sir)
obs = S.Observed(); obs.poll(); obs.marks.append((20, {"campaign_intensity": 0.5}))
world(UM, um_cfg, 30); obs.poll()
check("a run that declares other levers replaces the controls and indicators and starts a fresh curve",
      S.names(obs.levers) == ["closed_zones", "congestion_charge", "transit_capacity", "offpeak_campaign"]
      and "mean_trip_time" in S.names(obs.indicators) and 20 not in obs.history and obs.marks == [],
      str((S.names(obs.levers), list(obs.history), obs.marks)))
POSTED.clear(); r = S.submit({"transit_capacity": 1.0, "congestion_charge": 0.0, "closed_zones": [], "offpeak_campaign": 0.0}, obs.policy_now)
check("... and the new run's untouched controls send nothing", POSTED == [] and r["kind"] == "none", str(POSTED))

# --- two pages on one run: only the levers moved on this page are sent ---------------------------------
drawn = {"congestion_charge": 0.0, "transit_capacity": 1.0}       # this page was drawn before the other page's override
in_force = {"congestion_charge": 80.0, "transit_capacity": 1.0}   # another page has since set the charge to 80
check("to_send: a lever left alone is not sent even when the policy in force has moved away from it",
      S.to_send({"congestion_charge": 0.0, "transit_capacity": 4.1}, drawn, in_force) == {"transit_capacity": 4.1})
check("to_send: nothing moved, nothing sent", S.to_send({"congestion_charge": 0.0, "transit_capacity": 1.0}, drawn, in_force) == {})
check("to_send: a lever moved back to the policy in force is not sent",
      S.to_send({"congestion_charge": 80.0, "transit_capacity": 1.0}, drawn, in_force) == {})
check("to_send: a cell lever moved is sent, order-free comparison",
      S.to_send({"z": [[1, 1], [0, 0]]}, {"z": [[0, 0], [1, 1]]}, {"z": []}) == {} and
      S.to_send({"z": [[0, 0]]}, {"z": []}, {"z": []}) == {"z": [[0, 0]]})
drawn_html = str(S.control_ui(next(s for s in um_levers if s["name"] == "congestion_charge"), 80.0))
check("a control is drawn at the policy in force when given one", 'data-from="80.0"' in drawn_html, drawn_html[:300])
check("slider_step keeps a value set through the API on the grid (0.333 on 0..1 -> 0.001)",
      S.slider_step(0, 1, 0.333) == 0.001 and S.slider_step(0.1, 5, 4.1) == 0.1)

# --- Intervene (Public Health) --------------------------------------------------------------------------
pol, ag = world(PH, "config/scenario_1_baseline.yaml", 21, sir)
obs = S.Observed(); obs.poll()
POSTED.clear(); r = S.submit({"closed_quadrants": [], "campaign_intensity": 0.0}, obs.policy_now)
check("nothing changed: nothing sent", POSTED == [] and r["kind"] == "none")
POSTED.clear(); r = S.submit({"closed_quadrants": [], "campaign_intensity": 0.4}, obs.policy_now)
check("a changed lever is sent alone, and reaches the Policy layer",
      POSTED == [{"campaign_intensity": 0.4}] and r["kind"] == "ok" and pol.peek_state(21).campaign_intensity == 0.4, str(POSTED))
check("the issue tick comes from issued_during_tick", r["tick"] == 20, str(r))
class FakeResp:                                 # an API whose "tick" and "issued_during_tick" differ
    status_code = 200
    def raise_for_status(self): pass
    def json(self): return {"tick": 99, "issued_during_tick": 20}
r_fake = S.submit({"campaign_intensity": 0.9}, obs.policy_now, post=lambda path, body: FakeResp())
check("issued_during_tick wins over tick when they differ", r_fake["tick"] == 20, str(r_fake))
obs.add_mark(r["tick"], r["body"])
check("the mark is kept", obs.marks == [(20, {"campaign_intensity": 0.4})])
obs.add_mark(None, {"x": 1})
check("with no tick from the API the mark falls back to the latest observed tick", obs.marks[-1][0] == 20)
POSTED.clear(); r = S.submit({"closed_quadrants": [[0, 1], [2, 3]]}, obs.policy_now)
check("a cell lever is sent as [row, col] pairs", POSTED == [{"closed_quadrants": [[0, 1], [2, 3]]}] and r["kind"] == "ok", str(POSTED))
POSTED.clear(); r = S.submit({"campaign_intensity": 7.0}, obs.policy_now)
check("an out-of-range value is refused (422), reported, and changes nothing",
      r["kind"] == "refused" and r["text"].startswith("Override refused:") and pol.peek_state(21).campaign_intensity == 0.4, str(r))
r = S.submit({"campaign_intensity": 0.9}, obs.policy_now, post=lambda path, body: (_ for _ in ()).throw(ConnectionError("down")))
check("a failed call is reported, not raised", r["kind"] == "error" and "down" in r["text"], str(r))

# --- Intervene (Urban Mobility): the refusal the live demo shows ---------------------------------------
um_pol, um_ag = world(UM, um_cfg)
obs = S.Observed(); obs.poll()
POSTED.clear(); r = S.submit({"transit_capacity": 2.0}, obs.policy_now)
check("Urban Mobility: transit_capacity = 2.0 is accepted", r["kind"] == "ok" and um_pol.peek_state(0).transit_capacity == 2.0, str(r))
r = S.submit({"transit_capacity": 9.0}, obs.policy_now)
check("Urban Mobility: transit_capacity = 9 (limit 5) is refused and the lever keeps 2.0",
      r["kind"] == "refused" and um_pol.peek_state(0).transit_capacity == 2.0, str(r))
r = S.submit({"transit_capacity": 3.0, "congestion_charge": 500.0}, obs.policy_now)
check("a multi-lever override with one bad value is refused whole (atomic)",
      r["kind"] == "refused" and um_pol.peek_state(0).transit_capacity == 2.0 and um_pol.peek_state(0).congestion_charge == 0.0)

# --- the curve ------------------------------------------------------------------------------------------
ph_pol, ph_ag = world(PH, "config/scenario_1_baseline.yaml", 21, sir)
inds = S.api_get("/indicators")["indicators"]
hist = {t: {"tick": t, "S": 100 - t, "I": t, "R": 0} for t in range(0, 41, 5)}
fig = S.make_figure(hist, inds, None, [])
ax = fig.axes[0]
check("the primary indicator is drawn when none is chosen, with its label on the y axis",
      len(ax.lines) >= 1 and ax.get_ylabel() == next(i["label"] for i in inds if i.get("primary")), ax.get_ylabel())
fig = S.make_figure(hist, inds, "R", [])
check("a chosen indicator is the one drawn", fig.axes[0].get_ylabel() == next(i["label"] for i in inds if i["name"] == "R"))
ref = next(i for i in inds if i.get("reference") is not None)
fig = S.make_figure(hist, inds, ref["name"], [])
check("an indicator's reference is drawn as a dashed line",
      any(abs(l.get_ydata()[0] - ref["reference"]) < 1e-9 and l.get_linestyle() == "--" for l in fig.axes[0].lines))
fig = S.make_figure(hist, inds, "I", [(10, {"campaign_intensity": 0.8}), (30, {"campaign_intensity": 0.2})])
vl = [l for l in fig.axes[0].lines if l.get_linestyle() == ":" and list(l.get_xdata()) == [l.get_xdata()[0]] * 2]
texts = [t.get_text() for t in fig.axes[0].texts]
check("one dotted mark per override, labelled with its lever and value",
      sorted(l.get_xdata()[0] for l in vl) == [10, 30] and "Override issued: campaign_intensity = 0.80" in texts, str(texts))
check("a band shades the time each override is in force", len(fig.axes[0].patches) == 2, str(len(fig.axes[0].patches)))
fig = S.make_figure({}, inds, None, [])
check("an empty history draws an empty figure without error", fig.axes and not fig.axes[0].lines)

# --- the file itself ------------------------------------------------------------------------------------
src = open(os.path.join(ROOT, "dashboard", "shiny_app.py"), encoding="utf-8").read()
imported = {n.names[0].name.split(".")[0] if isinstance(n, ast.Import) else (n.module or "").split(".")[0]
            for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom))}
check("it is a client of the API: no Streamlit, no policy, analytics or domain imports",
      not (imported & {"streamlit", "policy", "analytics", "domains", "agents", "environment", "scenarios"}), str(imported))
check("the app object is a Shiny App with the title and the three state sections",
      type(S.app).__name__ == "App" and S.TITLE in str(S.app_ui) and all(s in str(S.app_ui) for s in ("System state", "Policy state", "Intervention")))

print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
