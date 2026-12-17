# Changelog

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
