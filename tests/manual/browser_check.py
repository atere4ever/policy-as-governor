"""Real-browser check of the generic dashboard (manual; not part of tests/run_all.py).

Evidence EVD-018. It drives dashboard/app.py in Chrome through Playwright against a LIVE
Public Health run and checks what an operator would see and what the API recorded:
tiles and controls drawn from the declarations, a slider override applied at the next tick
with only the changed lever sent, "no change" sending nothing, the chart-indicator selector,
and no page errors.

Start the three pieces first (each in its own terminal, from the repository root):
    python serve_demo.py --delay 0.5 --ticks 400 --linger 200
    streamlit run dashboard/app.py --server.headless true --server.port 8501
then run, early in the simulation (the override is set at about tick 10 to 30):
    python tests/manual/browser_check.py --chrome /usr/bin/google-chrome --shots docs/programme/evidence

Needs: pip install playwright requests   (and a Chrome or Chromium; --chrome points at it)
"""
import argparse, os, sys, time
import requests
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--chrome", default=None, help="path to a Chrome/Chromium executable (default: Playwright's own)")
ap.add_argument("--shots", default=".", help="folder for screenshots")
ap.add_argument("--app", default="http://localhost:8501"); ap.add_argument("--api", default="http://localhost:8000")
a = ap.parse_args()
res, errors = [], []
def check(name, ok):
    res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + name)

with sync_playwright() as p:
    kw = {"executable_path": a.chrome} if a.chrome else {}
    b = p.chromium.launch(headless=True, args=["--no-sandbox"], **kw)
    pg = b.new_page(viewport={"width": 1400, "height": 1100}); pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(a.app); pg.wait_for_selector("text=System state", timeout=30000); time.sleep(3)
    tiles = [t.inner_text().replace("\n", " ") for t in pg.locator('[data-testid="stMetric"]').all()]
    labels = [l.inner_text() for l in pg.locator('[data-testid="stSidebar"] label').all()]
    check("tiles are the declared indicators, then Tick, then the declared levers",
          [t.split("  ")[0] for t in tiles] == ["Susceptible", "Infected", "Recovered", "Tick", "closed_quadrants", "campaign_intensity"])
    check("sidebar has one control per declared lever and the chart selector", labels == ["closed_quadrants", "campaign_intensity", "Chart indicator"])
    thumb = pg.locator('[data-testid="stSlider"] input[type="range"]').first; thumb.focus()
    for _ in range(16): pg.keyboard.press("ArrowRight")                  # 0.00 -> 0.80 in steps of 0.05
    check("the slider reaches 0.8", thumb.input_value() == "0.8")
    n0 = len(requests.get(f"{a.api}/events").json()["events"])
    pg.get_by_role("button", name="Apply policy override").click(); time.sleep(2.5)
    pg.screenshot(path=os.path.join(a.shots, "EVD-018_public-health_override.png"))
    ev = requests.get(f"{a.api}/events").json()
    issued = [e for e in ev["events"] if e["type"] == "override_issued"]
    check("exactly one override recorded, with only campaign_intensity = 0.8", len(issued) == 1 and issued[0]["fields"] == {"campaign_intensity": 0.8})
    tr = ev["transitions"][0]
    check("it was applied at the tick after it was issued", tr["applied_at_tick"] == tr["issued_during_tick"] + 1)
    pg.get_by_role("button", name="Apply policy override").click(); time.sleep(1.5)
    check("applying again with nothing changed says so and sends nothing",
          pg.locator('[data-testid="stAlert"]').last.inner_text().strip().startswith("No change")
          and len([e for e in requests.get(f"{a.api}/events").json()["events"] if e["type"] == "override_issued"]) == 1)
    pg.locator('[data-testid="stSidebar"] [data-testid="stSelectbox"]').first.click(); time.sleep(0.5)
    pg.get_by_role("option", name="Recovered").click(); time.sleep(2)
    pg.screenshot(path=os.path.join(a.shots, "EVD-018_public-health_chart-recovered.png"))
    check("the chart's axis title becomes the chosen indicator", (pg.locator('[data-testid="stPlotlyChart"] .g-ytitle').first.text_content() or "").strip() == "Recovered")
    check("no page errors", not errors)
    b.close()
print(f"\n{sum(res)}/{len(res)} passed"); sys.exit(0 if all(res) else 1)
