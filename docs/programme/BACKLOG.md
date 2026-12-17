# Implementation backlog

Controlled list. Each item has acceptance criteria; it closes only when all are
met and CI is green. A milestone closes only when every item in it is closed
and its gate holds. Changes to scope are recorded in `DECISIONS.md`.

Status: Done | In progress | Ready | Blocked.

## M1 Spec agreed (Done, 2026-12-16)

Gate: the open decisions in the spec are answered (DEC-001 to DEC-008).

## M2 v2 Policy layer (Done, 2026-12-16, commit b778a2b)

Gate: `tests/run_all.py` green; `tests/equivalence_vs_v1.py` 210/210 identical; EVD-002 to EVD-007 verified.

| ID | Item | Acceptance criteria | Status |
|---|---|---|---|
| B-201 | `LeverSpec` and validation | Five kinds; a spec with an invalid name, kind, bounds, choices or default cannot be built | Done |
| B-202 | Generic `PolicyLayer(levers, config)` | No lever names in `policy/`; schedules validated at construction; overrides validated and refused whole | Done |
| B-203 | Refusal audit | `override_refused` event with fields, reason and tick; no `override_id` consumed (DEC-012) | Done |
| B-204 | Domain lever declarations | `domains/public_health.py`, `domains/economic_shock.py`; cell bounds from the grid (DEC-014) | Done |
| B-205 | Generic API override and lever listing | `/override` takes any declared lever; `/levers` and `/status` list them (DEC-013); 422 on refusal | Done |
| B-206 | Tests wired into the suite | `run_all.py` runs every test file, including `test_policy_v2.py` and `test_policy_reference.py` | Done |
| B-207 | CI | `.github/workflows/tests.yml` runs the suite and the v1.0.0 equivalence job on every push | Done (CI run 49892498677 green) |

## M3 v2 Analytics layer and generic dashboard (Done, 2026-12-16; commits 0c8db74 and a9eeed9, CI runs 49912359071 and 49915013788 green)

Gate: suite green; v1 Aggregator snapshots reproduced at every interval for all 210 runs; `analytics/` and `dashboard/app.py` pass the domain-literal search.

| ID | Item | Acceptance criteria | Status |
|---|---|---|---|
| B-301 | `IndicatorSpec` | State and window families; `source` agents or environment; a malformed spec cannot be built | Done |
| B-302 | Generic `Aggregator(indicators, buffer, interval_ticks)` | Indicators first (DEC-021); field read as attribute, then mapping key; state carry-over across intervals; window indicators only where the field is present; null for mean and max, 0 for sum and count when absent (DEC-016); no state names in `analytics/` | Done |
| B-303 | Domain indicator declarations | Public Health S, I, R and Economic Shock state counts reproduce the v1 snapshots exactly | Done |
| B-304 | Snapshot equivalence test | Every Aggregator snapshot at every interval equal to v1 for all 210 runs | Done |
| B-305 | `/status` and `/indicators` serve declared indicators | Indicator schema listed; snapshot keys are indicator names plus `tick` | Done |
| B-306 | Generic `dashboard/app.py` | Controls drawn from `/levers`, tiles from indicators, one chart with a selector and a `primary` default (DEC-022); no lever or state names in the file; checked in a real browser (EVD-018) | Done |
| B-307 | Extend the domain-literal test | Covers `analytics/` and `dashboard/app.py`; the safety-net word `queue` is narrowed (DEC-015) | Done |
| B-308 | Benchmark and demo scripts updated | `benchmark/`, `record_run.py`, `serve_demo.py` run on the v2 Aggregator | Done (the benchmark now uses the real Aggregator, not a local mirror; its H3 numbers are re-run in M7, EVD-012) |

## M4 v1 equivalence (Done, 2026-12-16; the work at 3e417a1, CI run 49929846486 green; the close-out at 7fc3b6b, CI run 49931177749 green)

Gate: every v1 output reproduced byte for byte on v2 against v1 regenerated from the v1.0.0 tag.

| ID | Item | Acceptance criteria | Status |
|---|---|---|---|
| B-401 | Automated byte-level equivalence | Script regenerates every file the generators write (23, DEC-027) from the tag and from v2 in scratch copies, same environment, and compares bytes; runs in CI (EVD-019) | Done |
| B-402 | Regenerated v1 equals committed v1 | Same files after line-ending normalisation (replaces EVD-001; 19 of the 23 are committed in v1.0.0) | Done |
| B-403 | Audit log equivalence | Audit logs equal to v1 with `fields` normalised (DEC-009), for the replication schedules and the seed-16 demo (EVD-020) | Done |
| B-404 | Seed-16 demo replay, automated | Status and truth rows equal to `demo/real_run_seed16.jsonl`, through a single-threaded replay proved on v1.0.0 (DEC-026, EVD-021) | Done |
| B-405 | M4 close-out | The gate skips a local virtual environment; audit compared with v1.0.0 for overrides of every lever kind; CI actions on Node.js 24 (`checkout@v5`, `setup-python@v6`); registers point the manual checks at the automated ones | Done pending CI |

## M5 Urban Mobility baseline (Done, 2026-12-17; commit 88555a6, tagged `m5-freeze`; CI runs 49977237085 and 49977253243 green)

Gate: sanity criteria met; parameters, lever settings and expected directions frozen and committed with their hash before any intervention run.

| ID | Item | Acceptance criteria | Status |
|---|---|---|---|
| B-501 | River-grid network and route cache | Two or three bridges; routes computed once per set of closed zones (DEC-007) | Done: three bridges (DEC-029), one lane per direction (DEC-035); `environment/road_network.py` |
| B-502 | Commuter agents and mode choice | Mode choice compares car cost (time plus charge, weighted by value of time) with transit time including its queue | Done: logit choice on learned times; common random numbers (DEC-032); `agents/commuter.py` |
| B-503 | Transit with finite capacity and its own queue | Transit queue length emitted by the environment | Done: own lanes (DEC-031); `environment/transit.py` |
| B-504 | Movement and failure rules | Seeded shuffled order; capacity counted at entry; disconnected trips fail and are counted | Done (EVD-022) |
| B-505 | Mobility levers and indicators | Four levers; state and window indicators, including `trips_failed` and peak queue | Done: `domains/urban_mobility.py`; the shared core unchanged (DEC-037) |
| B-506 | Sanity criteria and freeze | No gridlock; most trips complete in a cycle; minimum completed trips set; config hash committed | Done: criteria fixed first (DEC-034), met on 30 calibration and 30 experiment seeds (EVD-023); freeze manifest over 19 files, including the shared core and the expected directions, and the `m5-freeze` tag check (DEC-036, EVD-024); the hash is committed with this milestone, the commit is tagged `m5-freeze`, and the close-out records the tagged commit in `config/mobility/FREEZE.commit` |

## M6 Mobility experiments (Done, 2026-12-17; results committed at 06f9b8b, CI run 49985627681 green; wording and exploratory table at 18373bc)

Gate: M1 to M5 run on 30 paired seeds; every result reported, including nulls.

| ID | Item | Acceptance criteria | Status |
|---|---|---|---|
| B-601 | Run the frozen plan | The runner verifies the manifest, the `m5-freeze` tag and the recorded commit, then runs M1 to M5 on seeds 0 to 29 | Done (150 runs) |
| B-602 | Pre-registered analysis | Paired t, d_z, Bonferroni and Holm on mean trip time; every scenario's figures reported; runs below the minimum listed | Done (EVD-010) |
| B-603 | Reproduction | The same results on a second platform | Done: agreed to the printed precision on Windows and Linux; the freeze guard ran on Windows only (EVD-025) |
| B-604 | Unexpected direction explained, labelled exploratory | M3's rise in car trip time examined (leg split and learned expectations) without changing the plan | Done (DEC-038, EVD-026) |

## M7 Cross-domain checks (Done, 2026-12-17; commit b977109, CI run 49999598046 green)

Gate: EVD-009 to EVD-012 verified.

| ID | Item | Acceptance criteria | Status |
|---|---|---|---|
| B-701 | H2 in a third domain | A live override in a running Urban Mobility simulation, recorded; automated checks that it equals the scheduled intervention and that refusals change nothing (EVD-011, DEC-039) | Done at a50ddce (CI run 49992225015): `record_run_mobility.py`, `tests/test_mobility_live_override.py`, `demo/real_run_mobility_seed1000.jsonl` |
| B-702 | H5: no change to the shared core | Empty `git diff` of the shared core between the commit before Urban Mobility and the commit that adds it, with the domain-literal test, and all three domains running from one commit (EVD-009) | Done at a50ddce: `tests/test_h5_core_unchanged.py`, passed on the repository's own history in CI run 49992225015. Hardened in rev22 (untracked files, worktrees, the release tag; `tests/test_h5_selftest.py`), committed at b977109 |
| B-703 | H3 on v2 | The decoupling benchmark re-run on v2 against the DEC-025 comparator (EVD-012) | Done at b977109: v1.0.0 and v2 timed together (DEC-041), `benchmark/h3_v2_vs_v1.py`; one quiet run and one noisy run, with the noise report added in rev22 (DEC-042) |
| B-704 | H3 on a second machine | Run `benchmark/h3_v2_vs_v1.py --v1 <v1.0.0 checkout> --label windows` on the programme owner's machine with other applications closed (12 trials, DEC-042); the sizes marked quiet are read, the others are not | Done, inconclusive: run on 17 Dec, noisy at every size (synchronous time varying by 3.0% to 30.4%), so no size is read (EVD-012) |

## M8 Release (Done, 2026-12-17; v2.0.0 at fb9f206)

Gate: every row of `QA_REGISTER.md` assured (with any condition resolved or recorded as a decision); v2.0.0 tagged; public repository updated from the private one; new Figshare version; `PROVENANCE.md` updated; `docs/programme/` reviewed before publishing.

| ID | Item | Acceptance criteria | Status |
|---|---|---|---|
| B-801 | Conditions disposed of | Every "Assured with conditions" row accepted or resolved, row by row, in `RELEASE_CONDITIONS.md`, ratified by the programme owner; DEC-044 Agreed | Done: ratified 17 Dec, every row as proposed; DEC-044 Agreed; R1, R2 and R4 done; R2 and the release date re-checked by `--release`; R3 at the release commit |
| B-802 | Pre-publication review | Tracked files, screenshots and registers checked for anything not fit to publish; approved by the programme owner (DEC-046) | Done (EVD-027, at 14222bd, with the release files re-checked); approval given by committing |
| B-803 | Release documents | README for v2, `CHANGELOG.md`, `PROVENANCE.md` v2 section, `CITATION.cff` version and DOI | Done, uncommitted |
| B-804 | Tag and publish | `v2.0.0` tagged, the same day, on a commit where `tests/run_all.py` (R3, Windows) and `tests/test_registers.py --release` pass and CI is green; history and tags pushed to the public repository (DEC-045); CI green there; GitHub release created | Done: `v2.0.0` tagged on fb9f206 after `tests/run_all.py` passed on Windows at that commit (R3) and `--release` passed 12 of 12; the public `main` fast-forwarded from 52b1b4f (v1.0.0) to fb9f206 with the tags `m5-freeze` and `v2.0.0`; public CI green on `main` (run 50010356467), on `v2.0.0` (run 50010358386) and on `m5-freeze` (run 50010356141); GitHub release v2.0.0 created |
| B-805 | Figshare version | A new version under DOI 10.6084/m9.figshare.35326270 with the v2.0.0 release archive | Done: version 2 of the item, posted 2026-12-17 11:23. It holds two archives: `policy-as-governor-publish.zip` (v1.0.0, carried over from version 1) and `policy-as-governor-main.zip` (the `main` branch at fb9f206, identical in content to the v2.0.0 tag). The item DOI resolves to the latest version |
| B-806 | Release recorded | The release commit, the public CI run and the Figshare version DOI recorded in the registers | Done (this record) |

## After v2.0.0

| ID | Item | Acceptance criteria | Status |
|---|---|---|---|
| B-901 | Shiny for Python dashboard (DEC-040) | `dashboard/shiny_app.py`, a second client of the same API beside the Streamlit dashboard: controls from `/levers`, tiles and chart from `/indicators`, live override; works for all three domains; adds no change to the shared core (the H5 check stays green) | Done at 276b940 (EVD-028, QA-021); DEC-047 is open for the programme owner to agree |
| B-903 | Streamlit dashboard: send only moved levers (found in B-901) | `dashboard/app.py` draws its controls at the policy in force and sends only the levers moved on the page, as the Shiny dashboard does, so a second page cannot undo another's override; a change to the shared core after the release, so it needs a recorded decision first (DEC-043) and its own check | Not started |
| B-902 | Figshare file names (optional) | A later version holding only the v2.0.0 release archive under its tag name (`policy-as-governor-2.0.0.zip`), with a description saying which version holds which release | Not started |
| B-904 | v2.1.0 release documents (DEC-048) | `CHANGELOG.md` v2.1.0 entry with the known limitation, README versions and limitations, `PROVENANCE.md` v2.1.0 section (core unchanged), `CITATION.cff` version 2.1.0; `tests/test_registers.py --release` checks the date against the tag of the version `CITATION.cff` names | Done, uncommitted |
| B-905 | v2.1.0 tag and publish | `v2.1.0` tagged on a commit where `tests/run_all.py` (Windows) and `tests/test_registers.py --release` pass and CI is green; pushed to the private and public repositories, the public `main` fast-forwarded; GitHub release created | Not started |
| B-906 | Figshare version 3 | A new version under DOI 10.6084/m9.figshare.35326270 holding the v2.1.0 archive, named `policy-as-governor-2.1.0.zip`, with a description saying which version holds which release (covers B-902 from this version on) | Not started |
