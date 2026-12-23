"""
dashboard/app.py   (v2: domain-agnostic)

Streamlit dashboard for the Policy-as-Governor ADL demonstration. Talks to the
API server running in-thread inside the simulation process.

Nothing here names a domain. The Intervene controls are drawn from GET /levers
(one widget per declared lever, chosen by its kind and range), and the Observe
tiles and chart from GET /indicators (one tile per declared indicator; the
chart shows the indicator marked primary, or the one picked in the sidebar). A
new domain needs no change to this file.

Run:  streamlit run dashboard/app.py
Needs Streamlit >= 1.37 for st.fragment(run_every=...). On an older version
the page falls back to a full-page refresh loop, which can interrupt clicks
on the sidebar controls.

Wording follows the paper (policy override, Observe -> Interpret -> Intervene,
queued and applied atomically at the next tick).
"""

import inspect
import time

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

API_BASE = "http://localhost:8000"
POLL_SECONDS = 1.0

# ---- Wording (one place, so the app, slides and script can use the same terms)
TITLE = "Policy-as-Governor — Interactive Dashboard"
TAGLINE = ("Observe → Interpret → Intervene. "
           "Policy changes while simulation state persists.")
BUTTON_LABEL = "Apply policy override"
APPLY_NOTE = "Applied atomically at the next tick boundary."
TILES_PER_ROW = 4


def _stretch(fn):
    """Full-width kwarg for whichever Streamlit is installed.

    Newer versions use width="stretch" and are removing use_container_width;
    older versions only know use_container_width.
    """
    if "width" in inspect.signature(fn).parameters:
        return {"width": "stretch"}
    return {"use_container_width": True}


def _get(path):
    r = requests.get(f"{API_BASE}{path}", timeout=2)
    r.raise_for_status()
    return r.json()


def _num(value):
    """Return value if it is a real number, else None (never invent a zero)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _show(value):
    return "n/a" if value is None else value


def _fmt(value):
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


def _canon(value):
    """Comparable form of a lever value (cell lists order-free)."""
    if isinstance(value, list) and all(isinstance(c, (list, tuple)) for c in value):
        return sorted([list(c) for c in value])
    return value


# ---------------- Intervene: one widget per declared lever ----------------
def _widget(spec):
    """Draw the control for one lever; return its current value."""
    name, kind = spec["name"], spec["kind"]
    lo, hi, default = spec.get("lo"), spec.get("hi"), spec.get("default")
    key, help_ = f"lever::{name}", spec.get("doc") or None
    if kind == "bool":
        return st.checkbox(name, value=bool(default), key=key, help=help_)
    if kind == "choice":
        choices = list(spec.get("choices") or [])
        return st.selectbox(name, choices, index=choices.index(default) if default in choices else 0,
                            key=key, help=help_)
    if kind == "cells":
        if lo is not None and hi is not None:
            options = [f"{r},{c}" for r in range(int(lo), int(hi) + 1) for c in range(int(lo), int(hi) + 1)]
            start = [f"{c[0]},{c[1]}" for c in (default or [])]
            picked = st.multiselect(name, options, default=start, key=key, help=help_)
        else:
            text = st.text_input(name, value="; ".join(f"{c[0]},{c[1]}" for c in (default or [])),
                                 key=key, help=(help_ or "") + " Format: row,col; row,col")
            picked = [p.strip() for p in text.split(";") if p.strip()]
        out = []
        for p in picked:
            try:
                r, c = (int(x) for x in p.split(","))
            except ValueError:
                st.warning(f"{name}: '{p}' is not row,col")
                return None
            out.append([r, c])
        return out
    if kind == "int":
        return int(st.number_input(name, min_value=None if lo is None else int(lo),
                                   max_value=None if hi is None else int(hi),
                                   value=int(default), step=1, key=key, help=help_))
    # float
    if lo is not None and hi is not None:
        return float(st.slider(name, float(lo), float(hi), float(default),
                               (float(hi) - float(lo)) / 20.0, key=key, help=help_))
    return float(st.number_input(name, min_value=None if lo is None else float(lo),
                                 max_value=None if hi is None else float(hi),
                                 value=float(default), step=0.1, key=key, help=help_))


def _to_send(controls, drawn, in_force):
    """The override body: only levers moved on THIS page (control differs
    from the value it was drawn with or last sent) that also differ from
    the policy in force. A lever left alone is never sent, so this page
    cannot silently undo another page's override (B-903, as in Shiny)."""
    moved = {n: v for n, v in controls.items()
             if v is not None and _canon(v) != _canon(drawn.get(n, object()))}
    return {n: v for n, v in moved.items()
            if _canon(v) != _canon(in_force.get(n, object()))}


def _apply(controls):
    """POST the levers moved on this page that differ from the policy in force."""
    if any(v is None for v in controls.values()):
        st.error("Fix the invalid control above before applying; nothing was sent.")
        return
    in_force = st.session_state.get("policy_now", {})
    drawn = st.session_state.get("drawn_controls", {})
    body = _to_send(controls, drawn, in_force)
    if not body:
        st.info("No change from the policy in force.")
        return
    try:
        r = requests.post(f"{API_BASE}/override", json=body, timeout=2)
        if r.status_code == 422:
            st.error(f"Override refused: {r.json().get('detail', r.text)}")
            return
        r.raise_for_status()
        # Mark the tick the API reports. Prefer issued_during_tick (the last
        # snapshot the simulation built, so it cannot be off by one) over
        # the older "tick"; fall back to the latest observed tick.
        try:
            resp = r.json()
        except Exception:
            resp = {}
        issued_tick = None
        for key in ("issued_during_tick", "tick"):
            v = resp.get(key)
            if isinstance(v, int) and not isinstance(v, bool):
                issued_tick = v
                break
        if issued_tick is None:
            hist_now = st.session_state.history
            issued_tick = max(hist_now) if hist_now else None
        if issued_tick is not None:
            st.session_state.override_marks.append((issued_tick, body))
        # What was sent is now this page's drawn baseline, so a second
        # Apply does not resend it and later moves are measured from here.
        st.session_state.drawn_controls = {
            **st.session_state.get("drawn_controls", {}), **body}
        # Neutral wording: this box does not refresh, so it must stay true
        # after the override becomes active. Live status is in Policy state.
        st.success("Override submitted: " + ", ".join(f"{k} = {_fmt(v)}" for k, v in body.items()))
        st.caption(APPLY_NOTE)
    except Exception as e:
        st.error(f"Override failed: {e}")


st.set_page_config(page_title="Policy-as-Governor", layout="wide")
st.title(TITLE)
st.caption(TAGLINE)

# Observed snapshots, keyed by tick. Rebuilt if an older session left a list.
if not isinstance(st.session_state.get("history"), dict):
    st.session_state.history = {}
# (tick, {lever: value}) for each override issued from this page.
if not isinstance(st.session_state.get("override_marks"), list):
    st.session_state.override_marks = []

# ---------------- Sidebar: the Intervene step ----------------
levers = []
try:
    levers = _get("/levers")["levers"]
except Exception:
    pass
declared = []
try:
    declared = _get("/indicators")["indicators"]
except Exception:
    pass
with st.sidebar:
    st.header("Intervention")
    st.warning(
        "One operator page per run is safest. Apply sends only the levers "
        "you moved on this page, but the controls start at the declared "
        "defaults, not necessarily the policy in force — check Policy "
        "state before applying.")
    if not levers:
        st.info("Waiting for the simulation to declare its levers…")
    controls = {spec["name"]: _widget(spec) for spec in levers}
    # The values the controls were first drawn with on this page. Apply
    # measures "moved" against these (updated to what was last sent).
    if not isinstance(st.session_state.get("drawn_controls"), dict):
        st.session_state.drawn_controls = {}
    for _name, _value in controls.items():
        st.session_state.drawn_controls.setdefault(_name, _value)
    for spec in levers:
        st.caption(f"`{spec['name']}`: {spec.get('doc', '')}".rstrip(": "))
    if levers and st.button(BUTTON_LABEL, type="primary", **_stretch(st.button)):
        _apply(controls)
    if len(declared) > 1:
        st.header("Display")
        names = [i["name"] for i in declared]
        default = next((i["name"] for i in declared if i.get("primary")), names[0])
        st.selectbox("Chart indicator", names, index=names.index(default), key="chart_indicator",
                     format_func=lambda n: next(i["label"] for i in declared if i["name"] == n))


def _policy_status(tick):
    """Plain-language state of the latest override, from the issue tick.

    /status already reports a newly submitted value at the issue tick (the
    policy layer merges pending overrides), but the simulation only builds the
    snapshot containing it at the next tick. So 'active' means tick > issue tick.
    """
    marks = st.session_state.override_marks
    if not marks:
        return "No override issued (configured policy)"
    issued, _ = marks[-1]
    if tick <= issued:
        return f"Override queued — in force from tick {issued + 1}"
    return f"Override in force since tick {issued + 1}"


# ---------------- Observe ----------------
def observe():
    """Poll /status, update the history and draw the tiles and the curves.

    Runs as a fragment, so only this part of the page refreshes and the
    sidebar controls are never re-rendered mid-click.
    """
    history = st.session_state.history

    status, error = None, None
    try:
        status = _get("/status")
    except Exception as e:
        error = e

    indicators = []
    if status:
        kpis, pol, tick = status["kpis"], status["policy"], status["tick"]
        indicators = status.get("indicators") or []
        st.session_state.policy_now = {k: v for k, v in pol.items() if k != "tick"}

        # The sidebar was drawn before the API was up: redraw once it is.
        if status.get("levers") and not levers:
            st.rerun()

        # Tick went backwards: a new run started, so start a fresh curve.
        if history and tick < max(history):
            history.clear()
            st.session_state.override_marks.clear()

        # Before the first analytics snapshot the API reports each indicator's
        # initial value and tick None; that is "waiting", not data.
        if kpis.get("tick") is None:
            st.info("Waiting for the first KPI snapshot from the simulation…")
            values = {i["name"]: None for i in indicators}
        else:
            values = {i["name"]: _num(kpis.get(i["name"])) for i in indicators}
            history[tick] = {"tick": tick, **values}
            missing = [i["name"] for i in indicators if i["name"] not in kpis]
            if missing:
                st.warning(f"Indicators not found in /status: {', '.join(missing)}. "
                           f"Keys available: {sorted(kpis)}")

        # System state (Analytics layer) and Policy state (Policy layer) are
        # shown separately, mirroring the architecture.
        st.subheader("System state")
        tiles = [(i["label"], _show(values[i["name"]])) for i in indicators] + [("Tick", tick)]
        for start in range(0, len(tiles), TILES_PER_ROW):
            row = tiles[start:start + TILES_PER_ROW]
            for col, (label, val) in zip(st.columns(len(row)), row):
                col.metric(label, val)

        st.subheader("Policy state")
        lev = status.get("levers") or []
        for start in range(0, len(lev), TILES_PER_ROW):
            row = lev[start:start + TILES_PER_ROW]
            for col, spec in zip(st.columns(len(row)), row):
                col.metric(spec["name"], _fmt(pol.get(spec["name"])))
        st.caption(_policy_status(tick))
    elif history:
        st.info(
            "Simulation finished or the API is no longer reachable. "
            "Showing the last observed curve."
        )
    else:
        st.error(
            f"Cannot reach API at {API_BASE}. Start the simulation first; "
            f"it starts the API server. ({type(error).__name__})"
        )

    # The curve is drawn from what has been observed, whether or not the API
    # is still up, so it stays on screen after the run ends.
    if history:
        if not indicators:
            indicators = st.session_state.get("last_indicators", [])
        st.session_state.last_indicators = indicators
        hist = pd.DataFrame(sorted(history.values(), key=lambda row: row["tick"]))
        last_tick = int(hist["tick"].max())
        chosen = st.session_state.get("chart_indicator")
        plotted = [i for i in indicators if i["name"] == chosen and i["name"] in hist]
        if not plotted:       # nothing picked yet: the primary indicator, else the first
            plotted = [i for i in indicators if i.get("primary") and i["name"] in hist] or \
                      [i for i in indicators if i["name"] in hist][:1]

        fig = go.Figure()
        for ind in plotted:
            fig.add_trace(go.Scatter(x=hist["tick"], y=hist[ind["name"]],
                                     mode="lines", name=ind["label"]))
            if ind.get("reference") is not None:
                fig.add_hline(
                    y=ind["reference"],
                    line_dash="dash",
                    line_color="grey",
                    annotation_text=ind.get("reference_label") or f"{ind['label']} reference",
                    annotation_position="top left",
                )
        marks = sorted(st.session_state.override_marks, key=lambda m: m[0])
        for i, (mark_tick, mark_fields) in enumerate(marks):
            # Light band while this override is the policy in force.
            end = marks[i + 1][0] + 1 if i + 1 < len(marks) else last_tick
            if end > mark_tick + 1:
                fig.add_vrect(x0=mark_tick + 1, x1=end, fillcolor="#c0392b",
                              opacity=0.06, line_width=0, layer="below")
            fig.add_vline(
                x=mark_tick,
                line_dash="dot",
                line_color="#c0392b",
                annotation_text="Override issued: " + ", ".join(
                    f"{k} = {_fmt(v)}" for k, v in mark_fields.items()),
                annotation_position="top left",
            )
        fig.update_layout(
            height=420,
            xaxis_title="Tick",
            yaxis_title=plotted[0]["label"] if plotted else "Value",
            margin=dict(l=40, r=20, t=30, b=40),
            showlegend=False,
        )
        st.plotly_chart(fig, **_stretch(st.plotly_chart))


if hasattr(st, "fragment"):
    st.fragment(run_every=POLL_SECONDS)(observe)()
else:
    observe()
    time.sleep(POLL_SECONDS)
    st.rerun()
