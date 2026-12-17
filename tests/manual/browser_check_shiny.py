"""Real-browser check of the Shiny dashboard (manual; not part of tests/run_all.py).

Evidence EVD-028. It drives dashboard/shiny_app.py in Chrome through Playwright against a LIVE run of one
domain (Public Health, Economic Shock or Urban Mobility) and checks what an operator would see and what the
API recorded: tiles and controls drawn from the declarations, a slider override applied at the next tick with
only the changed lever sent, "no change" sending nothing, the chart-indicator selector redrawing the curve,
the policy tile and the status line following the override, and no page errors. Run it twice on the same run
with a different --lever: the second, fresh page must send only its own lever, not undo the first override. With --streamlit it also
opens the Streamlit dashboard on the same run and checks that it shows the same policy in force.

Start the pieces first (each in its own terminal, from the repository root):
    python serve_demo.py --delay 0.5 --ticks 400 --linger 200           (Public Health)
 or python tests/manual/serve_live.py --domain mobility --delay 0.1     (or --domain economic --delay 0.3)
    shiny run dashboard/shiny_app.py --port 8001
    streamlit run dashboard/app.py --server.headless true --server.port 8501      (only with --streamlit)
then run, early in the simulation:
    python tests/manual/browser_check_shiny.py --chrome /usr/bin/google-chrome --shots docs/programme/evidence --name public-health

Needs: pip install playwright requests   (and a Chrome or Chromium; --chrome points at it)
"""
import argparse, hashlib, os, sys, time
import requests
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--chrome", default=None, help="path to a Chrome/Chromium executable (default: Playwright's own)")
ap.add_argument("--shots", default="."); ap.add_argument("--name", default="run", help="used in the screenshot names")
ap.add_argument("--app", default="http://localhost:8001"); ap.add_argument("--api", default="http://localhost:8000")
ap.add_argument("--lever", default=None, help="the float lever to move (default: the first one with a range)")
ap.add_argument("--streamlit", default=None, help="URL of the Streamlit dashboard on the same run, e.g. http://localhost:8501")
a = ap.parse_args()
res, errors = [], []
def check(name, ok):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name)
def fmt(v): return f"{v:.2f}" if isinstance(v, float) else str(v)
def issued(): return [e for e in requests.get(f"{a.api}/events").json()["events"] if e["type"] == "override_issued"]

levers = requests.get(f"{a.api}/levers").json()["levers"]
inds = requests.get(f"{a.api}/indicators").json()["indicators"]
lever_names = [l["name"] for l in levers]
slider = next(l for l in levers if l["kind"] == "float" and l.get("lo") is not None and (a.lever in (None, l["name"])))

with sync_playwright() as p:
    kw = {"executable_path": a.chrome} if a.chrome else {}
    b = p.chromium.launch(headless=True, args=["--no-sandbox"], **kw)
    pg = b.new_page(viewport={"width": 1400, "height": 1300})
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" and "404" not in m.text else None)
    pg.goto(a.app); pg.wait_for_selector("[data-tile]", timeout=30000); time.sleep(3)
    tiles = [t.inner_text().split("\n")[0] for t in pg.locator("[data-tile]").all()]
    labels = [l.inner_text() for l in pg.locator(".sidebar label").all()]
    check("tiles are the declared indicators' labels, then Tick, then the declared levers",
          tiles == [i["label"] for i in inds] + ["Tick"] + lever_names)
    check("the sidebar has one control per declared lever" + (" and the chart selector" if len(inds) > 1 else ""),
          [l for l in labels if not l.endswith("(row,col; row,col)")] == lever_names + (["Chart indicator"] if len(inds) > 1 else []))
    box = pg.locator(f"#lever__{slider['name']}").locator("xpath=..").locator(".irs-line").bounding_box()
    pg.mouse.click(box["x"] + box["width"] * 0.8, box["y"] + box["height"] / 2)     # about 80% along the track
    time.sleep(1)
    shown = float(pg.locator(f"#lever__{slider['name']}").locator("xpath=..").locator(".irs-single").inner_text().replace(",", ""))
    check(f"the {slider['name']} slider moved off its default, inside its declared range",
          shown != slider["default"] and slider["lo"] <= shown <= slider["hi"])
    n0 = len(issued())
    pg.get_by_role("button", name="Apply policy override").click(); time.sleep(2.5)
    pg.screenshot(path=os.path.join(a.shots, f"EVD-028_shiny_{a.name}_override.png"))
    ev = requests.get(f"{a.api}/events").json()
    recs = [e for e in ev["events"] if e["type"] == "override_issued"]
    check(f"exactly one override recorded, with only {slider['name']} = {shown}",
          len(recs) == n0 + 1 and list(recs[-1]["fields"]) == [slider["name"]] and abs(recs[-1]["fields"][slider["name"]] - shown) < 1e-9)
    tr = ev["transitions"][-1]
    check("it was applied at the tick after it was issued", tr["applied_at_tick"] == tr["issued_during_tick"] + 1)
    check("the confirmation names the lever and value, and says when it applies",
          f"{slider['name']} = {fmt(shown)}" in pg.locator("#apply-note").inner_text() and "next tick" in pg.locator("#apply-note").inner_text())
    time.sleep(3)
    tile = pg.locator(f'[data-tile="{slider["name"]}"] .v').inner_text()
    check("the policy tile and the status line follow the override",
          tile == fmt(shown) and "Override in force since tick" in pg.locator("#policy-caption").inner_text())
    pg.get_by_role("button", name="Apply policy override").click(); time.sleep(1.5)
    check("applying again with nothing changed says so and sends nothing",
          pg.locator("#apply-note").inner_text().strip().startswith("No change") and len(issued()) == n0 + 1)
    if len(inds) > 1:
        before = hashlib.md5((pg.locator("#curve img").first.get_attribute("src") or "").encode()).hexdigest()
        other = next(i for i in inds if not i.get("primary"))
        pg.select_option("#chart_indicator", other["name"]); time.sleep(3)
        after = hashlib.md5((pg.locator("#curve img").first.get_attribute("src") or "").encode()).hexdigest()
        check(f"choosing '{other['label']}' redraws the curve", before != after)
        pg.screenshot(path=os.path.join(a.shots, f"EVD-028_shiny_{a.name}_chart-{other['name']}.png"))
    check("the curve is drawn (its override marks are checked in tests/test_shiny_dashboard.py)", pg.locator("#curve img").count() == 1)
    check("no page errors", not errors)
    if a.streamlit:
        st = b.new_page(viewport={"width": 1400, "height": 1100})
        st.goto(a.streamlit); st.wait_for_selector('[data-testid="stMetric"]', timeout=30000); time.sleep(3)
        metrics = {m.inner_text().split("\n")[0]: m.inner_text().split("\n")[-1] for m in st.locator('[data-testid="stMetric"]').all()}
        check("the Streamlit dashboard on the same run shows the same policy in force",
              metrics.get(slider["name"]) == fmt(shown))
    b.close()
print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
