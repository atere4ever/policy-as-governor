"""
dashboard/shiny_app.py   (v2.1: a second client of the same API)

Shiny for Python dashboard for Policy-as-Governor. It talks to the API server
running in-thread inside the simulation process, exactly as dashboard/app.py
(the Streamlit dashboard) does, and it replaces nothing: both clients can watch
the same run at the same time (DEC-040, B-901).

Nothing here names a domain. The Intervene controls are drawn from GET /levers
(one control per declared lever, chosen by its kind and range), and the Observe
tiles and chart from GET /indicators (one tile per declared indicator; the chart
shows the indicator marked primary, or the one picked in the sidebar). A new
domain needs no change to this file, and the shared core (policy/, analytics/,
dashboard/api_server.py, dashboard/app.py) is not touched by it.

Run (the simulation starts the API on port 8000; Streamlit uses 8501):
    shiny run dashboard/shiny_app.py --port 8001
then open http://localhost:8001. Set PAG_API_BASE to point at another API address.

Needs: pip install shiny matplotlib requests

Each browser session keeps its own observed history and its own override marks,
as each Streamlit session does. The page polls the API once a second.

Wording follows the paper (policy override, Observe -> Interpret -> Intervene,
queued and applied atomically at the next tick).
"""

import os

import requests
from matplotlib.figure import Figure
from shiny import App, reactive, render, ui

API_BASE = os.environ.get("PAG_API_BASE", "http://localhost:8000")
POLL_SECONDS = 1.0
TIMEOUT = 2

# ---- Wording (the same terms as dashboard/app.py, slides and script)
TITLE = "Policy-as-Governor — Interactive Dashboard"
TAGLINE = ("Observe → Interpret → Intervene. "
           "Policy changes while simulation state persists.")
BUTTON_LABEL = "Apply policy override"
APPLY_NOTE = "Applied atomically at the next tick boundary."
TILES_PER_ROW = 4
RED = "#c0392b"


# ---------------- The API (two thin calls; tests replace `requests`) ----------------
def api_get(path):
    r = requests.get(f"{API_BASE}{path}", timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def api_post(path, body):
    return requests.post(f"{API_BASE}{path}", json=body, timeout=TIMEOUT)


# ---------------- Small helpers (pure) ----------------
def num(value):
    """Return value if it is a real number, else None (never invent a zero)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def fmt(value):
    """Short display of a lever or indicator value."""
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, float):
        return f"{value:.2f}"
    if isinstance(value, list):            # a cell lever: a list of [row, col]
        return "none" if not value else "; ".join(f"{c[0]},{c[1]}" for c in value)
    return str(value)


def canon(value):
    """Comparable form of a lever value (cell lists order-free)."""
    if isinstance(value, list) and all(isinstance(c, (list, tuple)) for c in value):
        return sorted([list(c) for c in value])
    return value


def parse_cells(items):
    """['1,2', '3,4'] -> [[1, 2], [3, 4]]; raises ValueError naming the bad item."""
    out = []
    for p in items:
        try:
            r, c = (int(x) for x in str(p).split(","))
        except ValueError:
            raise ValueError(f"'{p}' is not row,col")
        out.append([r, c])
    return out


def changed_body(controls, in_force):
    """The levers whose control differs from the policy in force (only these are sent)."""
    return {n: v for n, v in controls.items()
            if v is not None and canon(v) != canon(in_force.get(n, object()))}


def policy_status(marks, tick):
    """Plain-language state of the latest override, from the issue tick.

    /status already reports a newly submitted value at the issue tick (the
    policy layer merges pending overrides), but the simulation only builds the
    snapshot containing it at the next tick. So 'active' means tick > issue tick.
    """
    if not marks:
        return "No override issued (configured policy)"
    issued, _ = marks[-1]
    if tick <= issued:
        return f"Override queued — in force from tick {issued + 1}"
    return f"Override in force since tick {issued + 1}"


def names(specs):
    """The declared names, in order (to tell one run's declarations from another's)."""
    return [s["name"] for s in specs]


# ---------------- Observe: one object per browser session ----------------
class Observed:
    """What one session has seen: snapshots by tick, and the overrides it issued."""

    def __init__(self, get=None):
        self._get = get or api_get
        self.history = {}        # tick -> {"tick": t, <indicator>: value}
        self.marks = []          # (tick, {lever: value}) for each override issued here
        self.policy_now = {}
        self.levers = []
        self.indicators = []
        self.last_indicators = []

    def poll(self):
        """Read the API once; return a view for the page. Never raises."""
        if not self.levers:
            try:
                self.levers = self._get("/levers")["levers"]
            except Exception:
                pass
        if not self.indicators:
            try:
                self.indicators = self._get("/indicators")["indicators"]
            except Exception:
                pass
        view = {"reachable": False, "error": None, "tick": None, "waiting": False,
                "values": {}, "policy": {}, "missing": [], "keys": []}
        try:
            status = self._get("/status")
        except Exception as e:
            view["error"] = type(e).__name__
            return view
        view["reachable"] = True
        kpis, pol, tick = status["kpis"], status["policy"], status["tick"]
        # A run that declares other levers has started (another domain or scenario): take its
        # declarations and start a fresh curve, so the page never offers levers the run does not have.
        if status.get("levers") and names(status["levers"]) != names(self.levers):
            if self.levers:
                self.history.clear()
                self.marks.clear()
            self.levers = status["levers"]
            self.indicators = status.get("indicators") or []
        inds = self.indicators or status.get("indicators") or []
        if inds:
            self.indicators = inds
        self.policy_now = {k: v for k, v in pol.items() if k != "tick"}
        view["tick"], view["policy"] = tick, self.policy_now

        # Tick went backwards: a new run started, so start a fresh curve.
        if self.history and tick < max(self.history):
            self.history.clear()
            self.marks.clear()

        # Before the first analytics snapshot the API reports each indicator's
        # initial value and tick None; that is "waiting", not data.
        if kpis.get("tick") is None:
            view["waiting"] = True
            view["values"] = {i["name"]: None for i in inds}
        else:
            view["values"] = {i["name"]: num(kpis.get(i["name"])) for i in inds}
            self.history[tick] = {"tick": tick, **view["values"]}
            view["missing"] = [i["name"] for i in inds if i["name"] not in kpis]
            view["keys"] = sorted(kpis)
        return view

    def add_mark(self, issued_tick, body):
        if issued_tick is None and self.history:
            issued_tick = max(self.history)
        if issued_tick is not None:
            self.marks.append((issued_tick, body))


def to_send(controls, drawn, in_force):
    """The override body: the levers the operator moved on this page (control differs from the value it
    was drawn with or last sent) that also differ from the policy in force. A lever left alone is never
    sent, so a page opened before, or after, another page's override cannot undo it."""
    moved = {n: v for n, v in controls.items() if canon(v) != canon(drawn.get(n, object()))}
    return changed_body(moved, in_force)


def submit(controls, in_force, post=None):
    """POST the changed levers. Returns {"kind": none|ok|refused|error, "text", "tick", "body"}."""
    post = post or api_post
    body = changed_body(controls, in_force)
    if not body:
        return {"kind": "none", "text": "No change from the policy in force.", "tick": None, "body": {}}
    try:
        r = post("/override", body)
        if r.status_code == 422:
            try:
                detail = r.json().get("detail", r.text)
            except Exception:
                detail = r.text
            return {"kind": "refused", "text": f"Override refused: {detail}", "tick": None, "body": body}
        r.raise_for_status()
        try:
            resp = r.json()
        except Exception:
            resp = {}
        # Prefer issued_during_tick (the last snapshot the simulation built, so it
        # cannot be off by one) over the older "tick".
        issued = None
        for key in ("issued_during_tick", "tick"):
            v = resp.get(key)
            if isinstance(v, int) and not isinstance(v, bool):
                issued = v
                break
        text = "Override submitted: " + ", ".join(f"{k} = {fmt(v)}" for k, v in body.items())
        return {"kind": "ok", "text": text, "tick": issued, "body": body}
    except Exception as e:
        return {"kind": "error", "text": f"Override failed: {e}", "tick": None, "body": body}


# ---------------- Intervene: one control per declared lever ----------------
def control_id(name):
    return f"lever__{name}"


def control_ui(spec, value=None):
    """Draw the control for one lever (chosen by kind and range), set to `value` (the policy in force
    when the page draws it), or to the declared default when there is none."""
    name, kind = spec["name"], spec["kind"]
    lo, hi = spec.get("lo"), spec.get("hi")
    default = spec.get("default") if value is None else value
    cid = control_id(name)
    if kind == "bool":
        widget = ui.input_checkbox(cid, name, value=bool(default))
    elif kind == "choice":
        choices = list(spec.get("choices") or [])
        widget = ui.input_select(cid, name, choices,
                                 selected=default if default in choices else (choices[0] if choices else None))
    elif kind == "cells":
        if lo is not None and hi is not None:
            options = [f"{r},{c}" for r in range(int(lo), int(hi) + 1) for c in range(int(lo), int(hi) + 1)]
            start = [f"{c[0]},{c[1]}" for c in (default or [])]
            widget = ui.input_selectize(cid, name, options, selected=start, multiple=True,
                                        options={"placeholder": "none selected"})
        else:
            text = "; ".join(f"{c[0]},{c[1]}" for c in (default or []))
            widget = ui.input_text(cid, name + " (row,col; row,col)", value=text)
    elif kind == "int":
        widget = ui.input_numeric(cid, name, int(default),
                                  min=None if lo is None else int(lo),
                                  max=None if hi is None else int(hi), step=1)
    elif lo is not None and hi is not None:        # float with a range
        widget = ui.input_slider(cid, name, float(lo), float(hi), float(default),
                                 step=slider_step(lo, hi, default))
    else:                                           # float without one
        widget = ui.input_numeric(cid, name, float(default),
                                  min=None if lo is None else float(lo),
                                  max=None if hi is None else float(hi), step=0.1)
    doc = spec.get("doc")
    return ui.div(widget, ui.p(f"{name}: {doc}", class_="text-muted small mb-3") if doc else None)


def slider_step(lo, hi, default):
    """A round step (1, 2 or 5 times a power of ten) giving about twenty positions, chosen so that the
    default and the upper end sit exactly on the slider's grid; else a twentieth of the range."""
    span, k = float(hi) - float(lo), 10.0
    while k > span / 20.0:
        k /= 10.0
    cands = sorted({m * k * 10 ** e for m in (1, 2, 5) for e in (-1, 0, 1)}, reverse=True)
    cands = [c for c in cands if c <= span / 20.0 * 1.0001] or [span / 20.0]
    # A value set through the API (by another page, or a scenario) may be off every round grid near a
    # twentieth of the range; try finer round steps rather than let the slider move it.
    cands += [m * k * 10 ** -e for e in range(1, 6) for m in (5, 2, 1)]
    for step in cands:
        on_grid = lambda x: abs((x - float(lo)) / step - round((x - float(lo)) / step)) < 1e-6
        if on_grid(float(default)) and on_grid(float(hi)):
            return round(step, 10)
    return span / 20.0


def read_control(spec, value):
    """The lever value a control holds (None if it cannot be read)."""
    kind = spec["kind"]
    if kind == "bool":
        return bool(value)
    if kind == "int":
        return None if value is None else int(value)
    if kind == "cells":
        if isinstance(value, str):                 # free-text form
            value = [p.strip() for p in value.split(";") if p.strip()]
        return parse_cells(value or [])
    if kind == "choice":
        return value
    return None if value is None else float(value)


# ---------------- The curve ----------------
def make_figure(history, indicators, chosen, marks):
    """The observed curve of one indicator, its reference line and the override marks."""
    rows = sorted(history.values(), key=lambda row: row["tick"])
    plotted = [i for i in indicators if i["name"] == chosen and rows and i["name"] in rows[0]]
    if not plotted:       # nothing picked yet: the primary indicator, else the first
        plotted = [i for i in indicators if i.get("primary") and rows and i["name"] in rows[0]] or \
                  [i for i in indicators if rows and i["name"] in rows[0]][:1]
    fig = Figure(figsize=(9, 4.2), dpi=100)
    ax = fig.subplots()
    last_tick = rows[-1]["tick"] if rows else 0
    ticks = [row["tick"] for row in rows]
    for ind in plotted:
        ax.plot(ticks, [row[ind["name"]] for row in rows], color="#1f4e79", linewidth=2)
        if ind.get("reference") is not None:
            ax.axhline(ind["reference"], color="grey", linestyle="--", linewidth=1)
            ax.annotate(ind.get("reference_label") or f"{ind['label']} reference",
                        xy=(0.01, ind["reference"]), xycoords=("axes fraction", "data"),
                        va="bottom", fontsize=8, color="grey")
    marks = sorted(marks, key=lambda m: m[0])
    for i, (mark_tick, mark_fields) in enumerate(marks):
        end = marks[i + 1][0] + 1 if i + 1 < len(marks) else last_tick
        if end > mark_tick + 1:       # light band while this override is the policy in force
            ax.axvspan(mark_tick + 1, end, color=RED, alpha=0.06, linewidth=0)
        ax.axvline(mark_tick, color=RED, linestyle=":", linewidth=1.5)
        left_half = not ticks or mark_tick <= (ticks[0] + ticks[-1]) / 2
        ax.annotate("Override issued: " + ", ".join(f"{k} = {fmt(v)}" for k, v in mark_fields.items()),
                    xy=(mark_tick, 1.0), xycoords=("data", "axes fraction"),
                    xytext=(4 if left_half else -4, -14), textcoords="offset points",
                    ha="left" if left_half else "right", va="top", fontsize=8, color=RED)
    ax.set_xlabel("Tick")
    ax.set_ylabel(plotted[0]["label"] if plotted else "Value")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    return fig


# ---------------- The page ----------------
CSS = """
.pag-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:.75rem;margin-bottom:.5rem}
.pag-tile{border:1px solid #ddd;border-radius:.5rem;padding:.6rem .8rem;background:#fafafa}
.pag-tile .l{font-size:.8rem;color:#555}.pag-tile .v{font-size:1.6rem;font-weight:600}
"""


def tiles(items):
    return ui.div(*[ui.div(ui.div(label, class_="l"), ui.div(str(val), class_="v"),
                           class_="pag-tile", **{"data-tile": label}) for label, val in items],
                  class_="pag-grid")


app_ui = ui.page_sidebar(
    ui.sidebar(
        ui.h4("Intervention"),
        ui.output_ui("controls"),
        ui.output_ui("apply_note"),
        ui.output_ui("chart_selector"),
        width=330,
    ),
    ui.tags.style(CSS),
    ui.p(TAGLINE, class_="text-muted"),
    ui.output_ui("banner"),
    ui.h5("System state"),
    ui.output_ui("system_tiles"),
    ui.h5("Policy state"),
    ui.output_ui("policy_tiles"),
    ui.output_ui("policy_caption"),
    ui.output_plot("curve", height="420px"),
    title=TITLE,
)


def server(input, output, session):
    obs = Observed()
    view = reactive.Value(None)
    levers = reactive.Value([])
    declared = reactive.Value([])
    note = reactive.Value(None)
    drawn = {}                               # lever -> the value its control was drawn with, or last sent

    @reactive.effect
    def _poll():
        reactive.invalidate_later(POLL_SECONDS)
        v = obs.poll()
        with reactive.isolate():
            if obs.levers != levers():
                levers.set(list(obs.levers))
            if obs.indicators != declared():
                declared.set(list(obs.indicators))
        view.set(v)

    @reactive.effect
    @reactive.event(input.apply)
    def _apply():
        controls = {}
        for spec in obs.levers:
            try:
                controls[spec["name"]] = read_control(spec, input[control_id(spec["name"])]())
            except ValueError as e:
                note.set({"kind": "error", "text": f"{spec['name']}: {e}"})
                return
        res = submit(to_send(controls, drawn, obs.policy_now), obs.policy_now)
        if res["kind"] == "ok":
            obs.add_mark(res["tick"], res["body"])
            drawn.update(res["body"])
        note.set(res)

    @render.ui
    def controls():
        specs = levers()
        if not specs:
            return ui.p("Waiting for the simulation to declare its levers…")
        with reactive.isolate():             # drawn at the policy in force, not redrawn when it changes
            in_force = dict(obs.policy_now)
        drawn.clear()
        drawn.update({s["name"]: in_force.get(s["name"], s.get("default")) for s in specs})
        return ui.TagList(*[control_ui(s, drawn[s["name"]]) for s in specs],
                          ui.input_action_button("apply", BUTTON_LABEL, class_="btn-primary w-100"))

    @render.ui
    def apply_note():
        n = note()
        if n is None:
            return None
        cls = {"ok": "alert alert-success", "none": "alert alert-info"}.get(n["kind"], "alert alert-danger")
        return ui.div(n["text"], ui.p(APPLY_NOTE, class_="small mb-0") if n["kind"] == "ok" else None,
                      class_=cls, id="apply-note")

    @render.ui
    def chart_selector():
        inds = declared()
        if len(inds) < 2:
            return None
        default = next((i["name"] for i in inds if i.get("primary")), inds[0]["name"])
        return ui.div(ui.h4("Display"),
                      ui.input_select("chart_indicator", "Chart indicator",
                                      {i["name"]: i["label"] for i in inds}, selected=default))

    @render.ui
    def banner():
        v = view()
        if v is None:
            return None
        if not v["reachable"]:
            if obs.history:
                return ui.div("Simulation finished or the API is no longer reachable. "
                              "Showing the last observed curve.", class_="alert alert-info")
            return ui.div(f"Cannot reach API at {API_BASE}. Start the simulation first; "
                          f"it starts the API server. ({v['error']})", class_="alert alert-danger")
        if v["waiting"]:
            return ui.div("Waiting for the first KPI snapshot from the simulation…", class_="alert alert-info")
        if v["missing"]:
            return ui.div(f"Indicators not found in /status: {', '.join(v['missing'])}. "
                          f"Keys available: {v['keys']}", class_="alert alert-warning")
        return None

    @render.ui
    def system_tiles():
        v = view()
        if v is None or not v["reachable"]:
            return None
        items = [(i["label"], fmt(v["values"].get(i["name"]))) for i in obs.indicators]
        return tiles(items + [("Tick", v["tick"])])

    @render.ui
    def policy_tiles():
        v = view()
        if v is None or not v["reachable"]:
            return None
        return tiles([(s["name"], fmt(v["policy"].get(s["name"]))) for s in obs.levers])

    @render.ui
    def policy_caption():
        v = view()
        if v is None or not v["reachable"]:
            return None
        return ui.p(policy_status(obs.marks, v["tick"]), class_="text-muted small", id="policy-caption")

    @render.plot(alt="Observed curve of the chosen indicator, with override marks")
    def curve():
        view()                                   # redraw on every poll
        if not obs.history:
            return None
        try:
            chosen = input.chart_indicator()
        except Exception:                        # selector not drawn yet
            chosen = None
        inds = obs.indicators or obs.last_indicators
        obs.last_indicators = inds
        return make_figure(obs.history, inds, chosen, obs.marks)


app = App(app_ui, server)
