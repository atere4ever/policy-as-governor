"""
dashboard/app.py

Streamlit dashboard for the Policy-as-Governor ADL demonstration.
Talks to the API server running in-thread inside the simulation process.

Run:  streamlit run dashboard/app.py
Needs Streamlit >= 1.37 for st.fragment(run_every=...). On an older version
the page falls back to a full-page refresh loop, which can interrupt clicks
on the sidebar controls.

Wording follows the paper (policy override, campaign intensity, Observe ->
Interpret -> Intervene, queued and applied atomically at the next tick). The
API contract is unchanged: the POST body still carries `campaign_intensity`.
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
POLICY_LABEL = "Campaign intensity"
POLICY_FIELD = "campaign_intensity"            # API / PolicyState field name
BUTTON_LABEL = "Apply policy override"
APPLY_NOTE = "Applied atomically at the next tick boundary."

# Demo reference line (a demo threshold, not a paper result). Checked against
# the 30-seed S1 mean trajectory (replication/outputs/S1_summary.csv): its peak
# is 14.4 at tick 38, so 14.0 is a rounded value near that peak. This is the
# peak of the MEAN curve; Table IV's 20.3 is the mean of the per-seed peaks, a
# different statistic. A single run may or may not cross the line.
REFERENCE_PEAK = 14.0
REFERENCE_LABEL = "Reference threshold (demo)"


def _stretch(fn):
    """Full-width kwarg for whichever Streamlit is installed.

    Newer versions use width="stretch" and are removing use_container_width;
    older versions only know use_container_width.
    """
    if "width" in inspect.signature(fn).parameters:
        return {"width": "stretch"}
    return {"use_container_width": True}


st.set_page_config(page_title="Policy-as-Governor", layout="wide")
st.title(TITLE)
st.caption(TAGLINE)

# Observed snapshots, keyed by tick. Rebuilt if an older session left a list.
if not isinstance(st.session_state.get("history"), dict):
    st.session_state.history = {}
# (tick, value) for each override issued from this page.
if not isinstance(st.session_state.get("override_marks"), list):
    st.session_state.override_marks = []

# ---------------- Sidebar: the Intervene step ----------------
with st.sidebar:
    st.header("Intervention")
    campaign = st.slider(POLICY_LABEL, 0.0, 1.0, 0.0, 0.05,
                         help=f"Policy field: {POLICY_FIELD}")
    st.caption(f"Policy field: `{POLICY_FIELD}`")

    if st.button(BUTTON_LABEL, type="primary", **_stretch(st.button)):
        try:
            r = requests.post(
                f"{API_BASE}/override",
                json={POLICY_FIELD: campaign},
                timeout=2,
            )
            r.raise_for_status()
            # Mark the tick the API reports. Prefer issued_during_tick (the last
            # snapshot the simulation built, so it cannot be off by one) over
            # the older "tick"; fall back to the latest observed tick.
            try:
                body = r.json()
            except Exception:
                body = {}
            issued_tick = None
            for key in ("issued_during_tick", "tick"):
                v = body.get(key)
                if isinstance(v, int) and not isinstance(v, bool):
                    issued_tick = v
                    break
            if issued_tick is None:
                hist_now = st.session_state.history
                issued_tick = max(hist_now) if hist_now else None
            if issued_tick is not None:
                st.session_state.override_marks.append((issued_tick, campaign))
            # Neutral wording: this box does not refresh, so it must stay true
            # after the override becomes active. Live status is in Policy state.
            st.success(f"Override submitted: {POLICY_LABEL.lower()} = {campaign:g}")
            st.caption(APPLY_NOTE)
        except Exception as e:
            st.error(f"Override failed: {e}")


def _num(value):
    """Return value if it is a real number, else None (never invent a zero)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _show(value):
    return "n/a" if value is None else value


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
    """Poll /status, update the history and draw the tiles and the curve.

    Runs as a fragment, so only this part of the page refreshes and the
    sidebar controls are never re-rendered mid-click.
    """
    history = st.session_state.history

    status, error = None, None
    try:
        r = requests.get(f"{API_BASE}/status", timeout=2)
        r.raise_for_status()
        status = r.json()
    except Exception as e:
        error = e

    if status:
        kpis, pol, tick = status["kpis"], status["policy"], status["tick"]

        # Tick went backwards: a new run started, so start a fresh curve.
        if history and tick < max(history):
            history.clear()
            st.session_state.override_marks.clear()

        S, I, R = (_num(kpis.get(k)) for k in ("S", "I", "R"))

        # Before the first analytics snapshot the API reports zeros for S, I
        # and R. A real population is never empty, so treat that as "waiting".
        if not kpis or all(v == 0 for v in (S, I, R)):
            st.info("Waiting for the first KPI snapshot from the simulation…")
            S = I = R = None            # show n/a, not placeholder zeros
        else:
            history[tick] = {"tick": tick, "S": S, "I": I, "R": R}
            missing = [k for k, v in (("S", S), ("I", I), ("R", R)) if v is None]
            if missing:
                st.warning(
                    f"KPI keys not found in /status: {', '.join(missing)}. "
                    f"Keys available: {sorted(kpis)}"
                )

        intensity = _num(pol.get(POLICY_FIELD))

        # System state (Analytics layer) and Policy state (Policy layer) are
        # shown separately, mirroring the architecture.
        st.subheader("System state")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Susceptible", _show(S))
        c2.metric("Infected", _show(I))
        c3.metric("Recovered", _show(R))
        c4.metric("Tick", tick)

        st.subheader("Policy state")
        p1, p2 = st.columns([1, 3])
        p1.metric(POLICY_LABEL, "n/a" if intensity is None else f"{intensity:.2f}")
        p2.caption(f"{_policy_status(tick)}  ·  field `{POLICY_FIELD}`")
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
        hist = pd.DataFrame(sorted(history.values(), key=lambda row: row["tick"]))
        last_tick = int(hist["tick"].max())

        fig = go.Figure()
        fig.add_trace(
            go.Scatter(x=hist["tick"], y=hist["I"],
                       mode="lines", name="Infected (I)")
        )
        fig.add_hline(
            y=REFERENCE_PEAK,
            line_dash="dash",
            line_color="grey",
            annotation_text=REFERENCE_LABEL,
            annotation_position="top left",
        )
        marks = sorted(st.session_state.override_marks)
        for i, (mark_tick, mark_value) in enumerate(marks):
            # Light band while this override is the policy in force.
            end = marks[i + 1][0] + 1 if i + 1 < len(marks) else last_tick
            if end > mark_tick + 1:
                fig.add_vrect(x0=mark_tick + 1, x1=end, fillcolor="#c0392b",
                              opacity=0.06, line_width=0, layer="below")
            fig.add_vline(
                x=mark_tick,
                line_dash="dot",
                line_color="#c0392b",
                annotation_text=(f"Override issued: "
                                 f"{POLICY_LABEL.lower()} = {mark_value:g}"),
                annotation_position="top left",
            )
        fig.update_layout(
            height=420,
            xaxis_title="Tick",
            yaxis_title="Infected agents (I)",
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
