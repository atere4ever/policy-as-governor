# Release conditions (DEC-044, ratified 17 December 2026)

The release rule in `QA_REGISTER.md` says v2.0.0 is not tagged while any condition is unresolved without a
recorded decision. Fifteen rows are "Assured with conditions" (QA-020 was added with the pre-publication review). This table says what is done with each
one. The programme owner ratified every row as proposed on 17 December 2026 (the last column), and DEC-044 is
Agreed.

Dispositions:

- **Accept**: the condition stays, the register says so, and a reader is told where (the third column).
- **Resolve before release**: the condition is stale or checkable; the action is done and its check run first.

The three rows that are plain "Assured" (QA-003, QA-006, QA-008) carry no condition. QA-006's residual risk
("analysis code unchanged in v2 so far") is checked at the tag: see R2 below.

## Row by row

| QA row | Condition | Disposition | Why, and where a reader is told | Ratified |
|---|---|---|---|---|
| QA-001 | Tested on Linux (CI) and Windows; macOS not tested | Accept | Two platforms are tested. Add it to README Limitations (R4). R3 repeats the Windows run at the release commit | 2026-12-17, OA |
| QA-002 | No human code review | Accept | Already a recorded decision (DEC-023); no new decision needed. Add to README Limitations and `PROVENANCE.md` (R4) that there was no independent code review | 2026-12-17, OA |
| QA-004 | The API has no authentication | Accept | It binds to 127.0.0.1 by default (`start_api_server_in_thread`), and the README already says it listens on localhost only. Add "do not expose it to a network" (R4) | 2026-12-17, OA |
| QA-005 | The lever bound for cell levers uses the larger grid axis, so it is slightly loose on non-square grids | Accept | It only makes the check looser: a cell slightly off a non-square grid may be accepted. Note it in the lever's description | 2026-12-17, OA |
| QA-007 | Line endings differ by platform and must be normalised in comparisons | Accept | `.gitattributes` fixes LF in the repository, and every comparison normalises. No reader action needed | 2026-12-17, OA |
| QA-009 | The three domain models are synthetic and uncalibrated | Accept, permanently | This is the design. README Limitations (R4), every output header and the paper's limitations must say "synthetic, uncalibrated" | 2026-12-17, OA |
| QA-012 | (a) window operations and the environment source are exercised only by a made-up domain; (b) the fault injection was run by hand; (c) the overhead figures | (a) Resolve before release; (b), (c) Accept | (a) is stale: Urban Mobility now exercises both (EVD-022) and the sentence should go (R1). (b) is stated in the row. (c) is in EVD-012 and QA-019 | 2026-12-17, OA |
| QA-013 | The browser check covers Public Health only and is manual; one browser; one Streamlit version | Accept, with an optional upgrade | Running `tests/manual/browser_check.py` against the live Urban Mobility run would extend the coverage, but it is not needed to release. Say in README Limitations (R4) that the dashboard check is manual | 2026-12-17, OA |
| QA-014 | Audit logs checked for 7 configurations; the replay is single-threaded; Linux only; fault injection by hand | Accept | Stated in the row; the live dashboard run (EVD-018) and the live override (EVD-011) cover polling | 2026-12-17, OA |
| QA-015 | Synthetic model; thin margins on C1 and C3; the experiment seeds' baseline figures were known before M6 | Accept | All three are disclosed in the row, EVD-023 and the spec. The paper reports them | 2026-12-17, OA |
| QA-016 | Synthetic; the M3 result partly contradicts its prediction; the explanation is exploratory | Accept | The contradiction is reported as found (DEC-038). The paper and README (R4) must not describe M3 as confirming its prediction | 2026-12-17, OA |
| QA-017 | One lever and one seed; the recording's override tick depends on thread timing; fault injection by hand | Accept | Stated in the row. The recording is reproduced by replaying its tick (EVD-011) | 2026-12-17, OA |
| QA-018 | The check skips outside a git checkout; it shows the core files unchanged, not that no logic leaked another way | Accept | The literal test covers words. After the `v2.0.0` tag the check compares with the tag (DEC-043). The release archive is not a checkout, so the check cannot run there | 2026-12-17, OA |
| QA-019 | H3 rests on one quiet run on one machine; a second run on another host and the programme owner's laptop were noisy | Accept, with disclosure | The README (R4) can say H3 was measured once on a quiet machine and the laptop run was inconclusive. The journal paper should repeat it on quiet hardware before claiming more (optional B-705) | 2026-12-17, OA |
| QA-020 | The pre-publication review is a text search, which finds named terms, not every sensitivity | Accept | The programme owner approves what is published by committing it (DEC-046) | 2026-12-17, OA |

## Actions that must be done before the tag

| # | Action | Check |
|---|---|---|
| R1 | Edit QA-012's condition: remove the clause saying window operations and the environment source are exercised only by a made-up domain | Done in rev26: the clause is removed; `tests/test_mobility.py`, `tests/test_analytics_v2.py` and the register test pass |
| R2 | Confirm the analysis code of CW2026 is unchanged in v2 (QA-006) | Done in rev26: `git diff v1.0.0 HEAD -- replication/analyse.py` is empty. Re-checked automatically at the release commit: `tests/test_registers.py --release` fails if `replication/analyse.py` differs from v1.0.0, committed or not |
| R3 | Run the full suite on Windows at the release commit | `python tests/run_all.py` reports ALL PASSED on the programme owner's machine at the commit to be tagged, immediately before tagging; the result is recorded in the release record (B-806) |
| R4 | Update the README for v2: its Limitations section still describes two domains and says the benchmark was not re-run. Add the accepted conditions above (platforms, no independent review, local-only API, synthetic and uncalibrated models, manual dashboard check, the M3 result, H3 from one quiet run) | Done in rev26: the README's Limitations list states each accepted condition (synthetic and uncalibrated, M3 in part, H3 from one quiet run, platforms, no independent review, local-only API, manual dashboard check); `PROVENANCE.md` states there was no independent review. Re-read before ratifying |

## Release procedure

1. At the commit to be tagged: `python tests/run_all.py` (R3, on Windows) and `python tests/test_registers.py --release`.
   The release check also re-runs R2 and checks that `CITATION.cff`'s `date-released` is the release date (today,
   or the date of the `v2.0.0` tag once it exists), so a release that slips to another day fails until the date is
   corrected.
2. Tag `v2.0.0` on that commit the same day, and publish (B-804, B-805).
3. Record R3, the commit, the public CI run and the Figshare version in the release record (B-806).
