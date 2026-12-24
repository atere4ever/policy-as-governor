# Changelog

## v2.1.1 (24 December 2026)

Patch release: post-review fixes, CI hardening and archiving metadata. No new domain, dashboard or
user-visible capability, and no change to published model semantics. Published single-entry schedule
results are unchanged: the v1.0.0 equivalence checks still pass exactly.

- Multi-entry policy schedules merge cumulatively; a later entry no longer reverts earlier levers (#3).
- Aggregator snapshots are copies, so callers cannot mutate `latest_metrics`; the initial snapshot
  carries `tick: None` for a consistent shape (#5).
- `analyse_mobility.py` asserts exactly the pre-registered seeds 0-29 per scenario (#8).
- `PolicyLayer.get_state` requires strictly increasing ticks (`allow_replay=True` for benchmarks),
  empty overrides are refused, and schedule parsing is strict (#9).
- The API refuses non-loopback binds without an explicit unsafe opt-in; CORS is tightened (#6).
- The Streamlit dashboard sends only levers moved on that page and warns about multiple operator
  pages (B-903, #7).
- Within-tick sequential update order in Public Health/Economic Shock is documented (#4).
- CI recomputes the Urban Mobility statistics from the shipped CSVs and diffs them (#2);
  Dependabot and a `pip-audit` job are added, Actions are pinned by SHA, and CI installs from the
  universal hashed `requirements.lock` (#1).
- Zenodo archiving metadata added (`.zenodo.json`, updated `CITATION.cff` with ORCID iDs);
  Figshare remains the CW2026 companion record and v2.1.0 is not duplicated on Zenodo.
- Post-release maintenance of freeze-listed files is recorded as DEC-049; the freeze manifest and
  tag remain the historical record and confirmatory re-runs on changed code are still refused.

## v2.1.0 (17 December 2026)

A second dashboard, written with Shiny for Python, as a client of the same API. Nothing in the shared core changed.

- **Shiny for Python dashboard** (`dashboard/shiny_app.py`). A second client of the same API, beside the Streamlit
  dashboard, which it does not replace: controls from `GET /levers`, tiles and chart from `GET /indicators`, live
  override. It names no domain concept and changes nothing in the shared core. It sends only the levers the operator
  moved on that page, so two pages on one run cannot undo each other's overrides, and it redraws its controls when a
  run with other levers starts. Checked on all three domains, in unit tests against the real API and in a real
  browser against live runs (`docs/programme/` EVD-028).
- `tests/manual/serve_live.py` serves a paced live run of Economic Shock or Urban Mobility for either dashboard
  (`serve_demo.py` does Public Health).
- **Known limitation (Streamlit dashboard).** A Streamlit page draws its controls at the declared defaults and sends
  every lever that differs from the policy in force. A second Streamlit page opened after another page's override
  would undo it on its next Apply. Use one Streamlit page per run, or set every control to the value shown under
  Policy state before applying (reloading does not help: it redraws the defaults). Fixing it changes
  the shared core, so it is left to a later release (B-903, DEC-048).

## v2.0.0 (17 December 2026)

Tagged on commit fb9f206; archived as version 2 of DOI 10.6084/m9.figshare.35326270.

A domain-agnostic governing contract, the v1 results reproduced on it, and a third domain.

- **Contract.** A domain declares its levers (`LeverSpec`: float, int, bool, choice, cells; with ranges) and its
  indicators (`IndicatorSpec`: state counts and window statistics). The Policy layer, the Aggregator, the API and the
  dashboard read those declarations and name no domain concept (`tests/test_core_domain_free.py`).
- **Refusal and audit.** Unknown levers, wrong types and out-of-range values are refused, at construction for
  schedules and at the API (422) for overrides, whole and atomically; a refusal is recorded as `override_refused`.
- **API and dashboard.** New `GET /levers` and `GET /indicators`; the Streamlit dashboard builds its controls, tiles
  and chart from them, so it needs no change for a new domain.
- **v1 reproduced.** Every v1.0.0 output, Aggregator snapshot, audit log and the seed-16 demo is reproduced exactly,
  checked against the v1.0.0 tag in CI on every push.
- **Urban Mobility.** A capacity-constrained commuting model: a river with three bridges, cars on road lanes with
  capacities, transit with its own queue, mode choice and learned travel times. Four levers (zone closure, congestion
  charge, transit capacity, off-peak campaign). Baseline calibrated against criteria fixed in advance; evaluation plan
  frozen and hashed before any intervention run; M1 to M5 on 30 paired seeds, every result reported.
- **Cross-domain checks.** The shared core is unchanged by the third domain (checked with git in CI); a live override
  in a running Urban Mobility simulation equals the pre-scheduled intervention; the decoupling overhead measured with
  v1.0.0 alongside.
- **Programme records.** `docs/programme/`: backlog, decision log, evidence register and QA register, linked by ID and
  checked in CI (`tests/test_registers.py`).

## v1.0.0

The code behind CW2026 paper 4484. See `PROVENANCE.md` for the three files changed after the paper's evaluation.
