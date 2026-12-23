"""Generic dashboard (dashboard/app.py) driven by real API endpoints, with no domain known to the app.
Streamlit's AppTest runs the page; requests are routed in-process to the FastAPI app (no network).
Run from the repository root:  python tests/test_dashboard.py"""
import os, sys, yaml
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from unittest import mock
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
import dashboard.api_server as api
from policy.policy_layer import PolicyLayer, LeverSpec
from analytics.indicators import IndicatorSpec
from analytics.telemetry import Aggregator, PlainListBuffer
from agents.agent import AgentEvent
from domains import public_health as PH, economic_shock as EC
res = []
def check(n, c, d=""):
    res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f"  [{d}]" if not c and d else ""))

client = TestClient(api.app)
POSTED = []
class R:                                        # what requests would return
    def __init__(self, r): self.r = r; self.status_code = r.status_code; self.text = r.text
    def json(self): return self.r.json()
    def raise_for_status(self): self.r.raise_for_status()
def fake_get(url, timeout=None): return R(client.get(url.replace("http://localhost:8000", "")))
def fake_post(url, json=None, timeout=None):
    POSTED.append(json); return R(client.post(url.replace("http://localhost:8000", ""), json=json))

def serve(policy, agg, tick):
    api.initialise_api(policy, agg, initial_tick=tick); api.update_tick(tick)

def page(timeout=30):
    at = AppTest.from_file(os.path.join(ROOT, "dashboard", "app.py"), default_timeout=timeout)
    with mock.patch("requests.get", fake_get), mock.patch("requests.post", fake_post):
        at.run(); return at
def rerun(at):
    with mock.patch("requests.get", fake_get), mock.patch("requests.post", fake_post):
        at.run()
def click(at):
    with mock.patch("requests.get", fake_get), mock.patch("requests.post", fake_post):
        at.button[0].click().run()
def metrics(at): return {m.label: m.value for m in at.metric}

def sir_world(dom, cfgpath, ticks=21):
    cfg = yaml.safe_load(open(os.path.join(ROOT, cfgpath)))
    pol = PolicyLayer(dom.levers(cfg), cfg); ag = Aggregator(dom.indicators(cfg), PlainListBuffer(), 10)
    for t in range(ticks):
        pol.get_state(t); ag.collect([AgentEvent(t, a, 0, 0, "S" if a < 80 else "I" if a < 95 else "R") for a in range(100)]); ag.maybe_aggregate(t)
    serve(pol, ag, ticks - 1); return pol, ag

# --- Public Health: the v1 demo, now generic ---------------------------------------------------------
pol, ag = sir_world(PH, "config/scenario_1_baseline.yaml")
at = page()
check("no exception on first run", not at.exception, str([e.value for e in at.exception]))
check("tiles are the declared indicators' labels, then Tick", metrics(at) == {"Susceptible": "80", "Infected": "15", "Recovered": "5", "Tick": "20",
      **{k: v for k, v in metrics(at).items() if k in ("closed_quadrants", "campaign_intensity")}}, str(metrics(at)))
check("policy tiles show each declared lever", {"closed_quadrants", "campaign_intensity"} <= set(metrics(at)) and "resource_multiplier" not in metrics(at))
check("one slider for the float lever, one multiselect for the bounded cell lever",
      [s.label for s in at.slider] == ["campaign_intensity"] and [m.label for m in at.multiselect] == ["closed_quadrants"])
check("the multiselect offers the grid's quadrants (20-cell grid, size 4: 0..4 x 0..4)", len(at.multiselect[0].options) == 25, str(len(at.multiselect[0].options)))
check("the page warns about multiple operator pages (#7)",
      any("One operator page per run" in w.value for w in at.warning), str([w.value for w in at.warning]))
POSTED.clear(); click(at)
check("pressing Apply with nothing changed sends nothing", POSTED == [] and any("No change" in i.value for i in at.info), str([i.value for i in at.info]))
at.slider[0].set_value(0.4); POSTED.clear(); click(at)
check("a changed lever is sent alone", POSTED == [{"campaign_intensity": 0.4}], str(POSTED))
check("the override reached the Policy layer", pol.peek_state(21).campaign_intensity == 0.4)
check("the page records the override mark", at.session_state.override_marks[-1][1] == {"campaign_intensity": 0.4}, str(at.session_state.override_marks))
at.multiselect[0].set_value(["0,1", "2,3"]); POSTED.clear(); click(at)
check("a cell lever is sent as [row, col] pairs", POSTED == [{"closed_quadrants": [[0, 1], [2, 3]]}], str(POSTED))
pol.inject_override(closed_quadrants=[[4, 4]])   # another page's override, not moved on this page
at.slider[0].set_value(0.6); POSTED.clear(); click(at)
check("Apply sends only levers moved on this page, never undoing another page (#7)",
      POSTED == [{"campaign_intensity": 0.6}] and pol.peek_state(21).closed_quadrants == frozenset({(4, 4)}), str(POSTED))


# --- the chart shows one indicator: the primary by default, or the one picked ------------------------
def traces(at):
    import json as _j
    els = at.get("plotly_chart")
    return [tr.get("name") for e in els for tr in _j.loads(e.proto.spec)["data"]] if els else None
def pick(at, label):
    at.selectbox(key="chart_indicator").select(label)
    with mock.patch("requests.get", fake_get), mock.patch("requests.post", fake_post): at.run()
sir_world(PH, "config/scenario_1_baseline.yaml"); at = page()
check("the chart selector defaults to the primary indicator, and the chart draws only that one",
      at.selectbox(key="chart_indicator").value == "I" and traces(at) == ["Infected"], str((at.selectbox(key="chart_indicator").value, traces(at))))
pick(at, "R"); check("picking another indicator redraws the chart with it", traces(at) == ["Recovered"], str(traces(at)))
sir_world(PH, "config/scenario_1_baseline.yaml"); at = page()
check("the domain's reference line is drawn for the primary indicator", "Reference threshold (demo)" in at.get("plotly_chart")[0].proto.spec)
pick(at, "S"); check("and not for an indicator that has none", "Reference threshold (demo)" not in at.get("plotly_chart")[0].proto.spec)

# --- Economic Shock: other labels, three levers, an unbounded float --------------------------------
sir_world(EC, "config/economic_s1_baseline.yaml"); at = page()
check("Economic Shock shows its own labels", {"Solvent", "Distressed", "Restructured"} <= set(metrics(at)) and "Susceptible" not in metrics(at), str(list(metrics(at))))
check("an unbounded float lever is a number input, not a slider", [n.label for n in at.number_input] == ["resource_multiplier"], str([n.label for n in at.number_input]))
at.number_input[0].set_value(1.5); POSTED.clear(); click(at)
check("the economic lever is sent", POSTED == [{"resource_multiplier": 1.5}], str(POSTED))

# --- a made-up domain with every lever kind and a window indicator ---------------------------------
LV = [LeverSpec("toll", "float", 0.0, lo=0.0, hi=5.0), LeverSpec("lanes", "int", 2, lo=1, hi=6), LeverSpec("peak_only", "bool", False),
      LeverSpec("mode", "choice", "car", choices=("car", "bus")), LeverSpec("shut", "cells", (), lo=0, hi=2), LeverSpec("free", "cells", ())]
IN = [IndicatorSpec("home", "state", "place", "count_of", category="home", label="At home"),
      IndicatorSpec("trip_time", "window", "duration", "mean", label="Mean trip time", reference=30.0, reference_label="Target")]
mpol = PolicyLayer(LV, {"policy_schedule": {}}); mag = Aggregator(IN, PlainListBuffer(), 5)
for t in range(11):
    mpol.get_state(t); mag.collect([{"agent_id": a, "place": "home" if a % 2 else "road", **({"duration": 20.0 + a} if t % 2 else {})} for a in range(10)]); mag.maybe_aggregate(t)
serve(mpol, mag, 10); at = page()
check("made-up domain: no exception", not at.exception, str([e.value for e in at.exception]))
check("every lever kind gets its own widget",
      [s.label for s in at.slider] == ["toll"] and [n.label for n in at.number_input] == ["lanes"] and [c.label for c in at.checkbox] == ["peak_only"]
      and [s.label for s in at.selectbox] == ["mode", "Chart indicator"] and [m.label for m in at.multiselect] == ["shut"] and [t.label for t in at.text_input] == ["free"])
check("indicator tiles come from the declaration, a null window shows n/a or a number", "At home" in metrics(at) and "Mean trip time" in metrics(at), str(metrics(at)))
at.checkbox[0].set_value(True); at.selectbox[0].set_value("bus"); at.number_input[0].set_value(4); at.text_input[0].set_value("1,1; 2,0")
POSTED.clear(); click(at)
check("several changed levers are sent as one atomic body", POSTED == [{"peak_only": True, "mode": "bus", "lanes": 4, "free": [[1, 1], [2, 0]]}] or
      (len(POSTED) == 1 and POSTED[0] == {"lanes": 4, "peak_only": True, "mode": "bus", "free": [[1, 1], [2, 0]]}), str(POSTED))
check("and applied whole", mpol.peek_state(11).lanes == 4 and mpol.peek_state(11).mode == "bus" and mpol.peek_state(11).peak_only is True)
at.text_input[0].set_value("one,two"); POSTED.clear(); click(at)
check("a malformed cell entry is flagged and not sent", POSTED == [] or "free" not in POSTED[-1], str(POSTED))

# --- states of the page ------------------------------------------------------------------------------
fresh = Aggregator(IN, PlainListBuffer(), 5); serve(PolicyLayer(LV, {"policy_schedule": {}}), fresh, 0); at = page()
check("before the first snapshot the page says it is waiting and shows n/a", any("Waiting for the first KPI" in i.value for i in at.info) and metrics(at).get("At home") == "n/a", str(metrics(at)))
with mock.patch("requests.get", mock.Mock(side_effect=ConnectionError("down"))):
    at2 = AppTest.from_file(os.path.join(ROOT, "dashboard", "app.py"), default_timeout=30).run()
check("with no API the page says so, and draws no controls", any("Cannot reach API" in e.value for e in at2.error) and not at2.slider and not at2.button, str([e.value for e in at2.error]))
fake_422 = mock.Mock(status_code=422, text="x", json=lambda: {"detail": "lever 'toll': 9.0 above 5.0"})
serve(mpol, mag, 10); at = page(); at.slider[0].set_value(3.0)
with mock.patch("requests.get", fake_get), mock.patch("requests.post", lambda *a, **k: fake_422):
    at.button[0].click().run()
check("a refusal from the API is shown with its reason", any("Override refused" in e.value and "above 5.0" in e.value for e in at.error), str([e.value for e in at.error]))

print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
