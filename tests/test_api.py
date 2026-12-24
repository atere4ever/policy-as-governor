"""API contract: status, override (valid/invalid), audit events, local-only default binding.
Starts the real server in a thread on port 8765.  Run:  python tests/test_api.py"""
import inspect, os, sys, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
import requests
from policy.policy_layer import PolicyLayer
from analytics.telemetry import TelemetryBuffer, Aggregator
from dashboard import api_server
res = []
B = "http://127.0.0.1:8765"


def check(name, ok, detail=""):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if not ok and detail else ""))


check("default bind address is 127.0.0.1 (server thread)", inspect.signature(api_server._ServerThread.__init__).parameters["host"].default == "127.0.0.1")
check("default bind address is 127.0.0.1 (start function)", inspect.signature(api_server.start_api_server_in_thread).parameters["host"].default == "127.0.0.1")
def _raises(fn):
    try: fn(); return False
    except ValueError: return True
check("non-loopback binds are refused without an explicit unsafe opt-in (#6)",
      all(_raises(lambda h=h: api_server._check_bind_host(h)) for h in ("0.0.0.0", "192.168.1.10", "::", "example.com")))
check("loopback binds are allowed", all(api_server._check_bind_host(h) is None for h in ("127.0.0.1", "::1", "localhost")))
check("the unsafe opt-in is explicit and works",
      api_server._check_bind_host("0.0.0.0", allow_unsafe_bind=True) is None)

from domains.economic_shock import levers as ECON, indicators as ECON_IND
policy = PolicyLayer(ECON({}), {"policy_schedule": {}}); agg = Aggregator(ECON_IND({}), TelemetryBuffer(), interval_ticks=5)
th = api_server.start_api_server_in_thread(policy, agg, host="127.0.0.1", port=8765)
for _ in range(50):
    try: requests.get(B + "/health", timeout=1); break
    except Exception: time.sleep(0.1)
try:
    for t in range(31):
        api_server.update_tick(t); policy.get_state(t)
    s = requests.get(B + "/status").json()
    check("/status has kpis, policy, tick", set(s) >= {"kpis", "policy", "tick"} and s["tick"] == 30)
    for _ in range(20): requests.get(B + "/status")
    check("polling /status records no audit events", requests.get(B + "/events").json()["events"] == [])

    for bad in ({"campaign_intensity": 5}, {"campaign_intensity": -0.1}, {"resource_multiplier": -1}, {"campaign_intensity": "abc"}):
        r = requests.post(B + "/override", json=bad)
        check(f"rejects {bad} with 422", r.status_code == 422, str(r.status_code))
    evs = requests.get(B + "/events").json()["events"]
    check("rejected requests are logged as override_refused and change nothing",
          len(evs) == 4 and all(e["type"] == "override_refused" for e in evs) and policy.peek_state(30).campaign_intensity == 0.0 and policy.transitions() == [], str(evs))
    lv = requests.get(B + "/levers").json()["levers"]
    check("/status also lists the declared levers", [d["name"] for d in requests.get(B + "/status").json().get("levers", [])] == [d["name"] for d in lv])
    check("/levers lists the declared levers in order", [d["name"] for d in lv] == ["closed_quadrants", "campaign_intensity", "resource_multiplier"], str(lv))
    r = requests.post(B + "/override", json={"toll": 1.0})
    check("unknown lever rejected with 422 naming it", r.status_code == 422 and "toll" in r.text, r.text)
    r = requests.post(B + "/override", json={"campaign_intensity": 0.5, "resource_multiplier": -1})
    check("multi-field override with one bad field is refused whole", r.status_code == 422 and policy.peek_state(30).campaign_intensity == 0.0)
    check("a non-object body is rejected", requests.post(B + "/override", json=[1, 2]).status_code == 422)

    r = requests.post(B + "/override", json={"campaign_intensity": 0.8})
    j = r.json()
    check("valid override accepted", r.status_code == 200 and j["status"] == "success", str(j))
    check("response carries issued_during_tick = 30 and an override_id", j.get("issued_during_tick") == 30 and j.get("override_id") == 1, str(j))
    check("/status shows the pending value without applying it", requests.get(B + "/status").json()["policy"]["campaign_intensity"] == 0.8 and policy.transitions()[0]["applied_at_tick"] is None)
    api_server.update_tick(31); policy.get_state(31)
    tr = requests.get(B + "/events").json()["transitions"]
    check("/events: issued during 30, applied at 31, previous 0.0", tr and tr[0]["issued_during_tick"] == 30 and tr[0]["applied_at_tick"] == 31 and tr[0]["previous_in_force"] == {"campaign_intensity": 0.0}, str(tr))
    r = requests.post(B + "/override", json={"closed_quadrants": ["1,1", "[1, 2]"]})
    check("closed_quadrants accepted in both formats", r.status_code == 200, r.text)
    r = requests.post(B + "/override", json={"closed_quadrants": ["nonsense"]})
    check("bad quadrant rejected with 422", r.status_code == 422, str(r.status_code))
    # --- indicators (milestone 3) ---
    ind = requests.get(B + "/indicators").json()["indicators"]
    check("/indicators lists the declared indicators in order, with display hints",
          [i["name"] for i in ind] == ["S", "I", "R"] and [i["label"] for i in ind] == ["Solvent", "Distressed", "Restructured"]
          and all({"family", "field", "op", "category", "source", "primary"} <= set(i) for i in ind), str(ind))
    st = requests.get(B + "/status").json()
    check("/status carries the same indicators, and kpis keys are indicator names (plus tick once aggregated)",
          st["indicators"] == ind and set(st["kpis"]) <= {"tick", "S", "I", "R"} and {"S", "I", "R"} <= set(st["kpis"]), str(st["kpis"]))
    agg.collect([{"agent_id": 1, "health_state": "S"}, {"agent_id": 2, "health_state": "I"}]); agg.maybe_aggregate(35)
    check("/status kpis follow the Aggregator's latest snapshot", requests.get(B + "/status").json()["kpis"] == {"tick": 35, "S": 1, "I": 1, "R": 0})
finally:
    th.stop()
print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
