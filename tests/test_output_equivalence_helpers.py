"""The comparison helpers behind tests/output_equivalence_vs_v1.py (M4), tested on their own so that a
helper that quietly accepts everything cannot make the M4 gate pass.  The gate itself needs a v1.0.0
checkout and runs in CI and by hand:  python tests/output_equivalence_vs_v1.py --v1 <v1.0.0 checkout>
Run from the repository root:  python tests/test_output_equivalence_helpers.py"""
import importlib.util, os, sys, tempfile
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
spec = importlib.util.spec_from_file_location("m4", os.path.join(ROOT, "tests", "output_equivalence_vs_v1.py"))
m4 = importlib.util.module_from_spec(spec); spec.loader.exec_module(m4)
res = []
def check(n, c, d=""):
    res.append(bool(c)); print(("PASS " if c else "FAIL ") + n + (f"  [{d}]" if not c and d else ""))

check("line endings: CRLF equals LF, and nothing else is normalised",
      m4.norm_lines(b"a,b\r\n1,2\r\n") == b"a,b\n1,2\n" and m4.norm_lines(b"a \n") != m4.norm_lines(b"a\n")
      and m4.norm_lines(b"a\rb") == b"a\rb")

row = {"type": "status", "tick": 3, "kpis": {"tick": 0, "S": 1}, "policy": {"tick": 3, "resource_multiplier": 1.0, "campaign_intensity": 0.0}}
same = {"type": "status", "tick": 3, "kpis": {"tick": 0, "S": 1}, "policy": {"tick": 3, "resource_multiplier": 1.0, "campaign_intensity": 0.0}}
check("compare_row: equal rows give no difference", m4.compare_row(row, same, "status") == [])
bad = {**same, "kpis": {"tick": 0, "S": 2}}
check("compare_row: a changed nested value is reported with its path",
      m4.compare_row(row, bad, "status") == ["status.kpis.S: 1 != 2"], str(m4.compare_row(row, bad, "status")))
check("compare_row: a missing key is reported unless declared removed",
      m4.compare_row(row, {**same, "policy": {"tick": 3, "campaign_intensity": 0.0}}, "status") == ["status.policy.resource_multiplier: missing"]
      and m4.compare_row(row, {**same, "policy": {"tick": 3, "campaign_intensity": 0.0}}, "status", removed={"status.policy.resource_multiplier"}) == [])
check("compare_row: an extra key is reported unless declared added",
      m4.compare_row(row, {**same, "levers": []}, "status") == ["status.levers: unexpected key"]
      and m4.compare_row(row, {**same, "levers": []}, "status", added={"status.levers"}) == [])
check("compare_row: a declared removal does not excuse a changed value",
      m4.compare_row(row, {**same, "policy": {"tick": 3, "campaign_intensity": 0.5}}, "status", removed={"status.policy.resource_multiplier"})
      == ["status.policy.campaign_intensity: 0.0 != 0.5"])
check("compare_row: 1 and 1.0 are equal, True and 1 are not distinguished by ==, but None is not 0",
      m4.compare_row({"a": 1}, {"a": 1.0}) == [] and m4.compare_row({"a": None}, {"a": 0}) != [])

a = [{"type": "truth", "tick": 0, "S": 5}, {"type": "status", "tick": 0}, {"type": "truth", "tick": 1, "S": 4}]
check("compare_rows: equal runs, whatever the interleaving of row types", m4.compare_rows(a, [a[0], a[2], a[1]]) == [])
check("compare_rows: a missing row is reported", m4.compare_rows(a, a[:2]) != [])
check("compare_rows: a changed truth value is reported", m4.compare_rows(a, [a[0], a[1], {**a[2], "S": 3}]) != [])

ev = [{"event_id": 1, "type": "override_issued", "wall_time": 1.5, "fields": {"closed_quadrants": [(1, 0), (0, 1)], "campaign_intensity": 1},
       "previous_in_force": {"campaign_intensity": 0}},
      {"event_id": 2, "type": "override_applied", "state": {"tick": 4, "resource_multiplier": 1.0, "campaign_intensity": 1}}]
n = m4.norm_events(ev)
check("norm_events: wall_time dropped, cells sorted lists, numbers floats",
      "wall_time" not in n[0] and n[0]["fields"]["closed_quadrants"] == [[0, 1], [1, 0]]
      and n[0]["fields"]["campaign_intensity"] == 1.0 and isinstance(n[0]["fields"]["campaign_intensity"], float))
check("norm_events: v1's always-1.0 unused lever is dropped from state only when asked", "resource_multiplier" in n[1]["state"]
      and "resource_multiplier" not in m4.norm_events(ev, m4.UNUSED_PH_LEVER)[1]["state"])
ev2 = [ev[0], {**ev[1], "state": {**ev[1]["state"], "resource_multiplier": 2.0}}]
check("norm_events: the unused lever is kept if it ever left 1.0, so the difference shows",
      m4.norm_events(ev2, m4.UNUSED_PH_LEVER)[1]["state"]["resource_multiplier"] == 2.0)
ev3 = [{**ev[0], "fields": {**ev[0]["fields"], "resource_multiplier": 1.0}}]
check("norm_events: an override that sets the lever is never dropped",
      m4.norm_events(ev3, m4.UNUSED_PH_LEVER)[0]["fields"]["resource_multiplier"] == 1.0)

with tempfile.TemporaryDirectory() as d:
    os.makedirs(os.path.join(d, "sub")); os.makedirs(os.path.join(d, "__pycache__")); os.makedirs(os.path.join(d, ".git"))
    for p, b in (("a.csv", b"1"), ("sub/b.csv", b"2"), ("__pycache__/x.pyc", b"3"), (".git/h", b"4"), ("sub/c.pyc", b"5")):
        open(os.path.join(d, p), "wb").write(b)
    s1 = m4.snapshot(d); open(os.path.join(d, "a.csv"), "wb").write(b"9"); s2 = m4.snapshot(d)
check("snapshot: lists files with relative paths, ignores caches and .git, and sees a change",
      sorted(s1) == ["a.csv", "sub/b.csv"] and s1["sub/b.csv"] == s2["sub/b.csv"] and s1["a.csv"] != s2["a.csv"])
with tempfile.TemporaryDirectory() as d:
    for p in (".venv/Lib/x.py", "venv/bin/y", "a.csv"):
        os.makedirs(os.path.dirname(os.path.join(d, p)) or d, exist_ok=True); open(os.path.join(d, p), "wb").write(b"1")
    s3 = m4.snapshot(d)
check("snapshot: a virtual environment (.venv or venv) is not hashed", sorted(s3) == ["a.csv"], str(sorted(s3)))
check("declared differences are the ones in the module docstring (DEC-026)",
      m4.V2_REMOVED == {"status.policy.resource_multiplier"} and m4.V2_ADDED == {"status.levers", "status.indicators"}
      and len(m4.REC_ADDED) == 2 and m4.EXPECTED_FILES == 23)
print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
