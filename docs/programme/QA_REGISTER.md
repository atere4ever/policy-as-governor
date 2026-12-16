# QA and assurance register

Answers one question per component or output: has it been verified and
reviewed enough to rely on it, and what risk remains? It complements the
other two registers:

- `DECISIONS.md` records what was agreed.
- `EVIDENCE.md` records what supports each research claim.
- This register records whether the code, data and analysis behind those
  claims are fit to rely on.

Assurance is proportionate: the components that the journal paper's claims
rest on get the most. Activity types: **Verification** (built right: tests,
equivalence, reproduction), **Validation** (right model for the purpose),
**Review** (a second person or implementation examines it).

Status: Assured | Assured with conditions | In progress | Not started. `Evidence` lists the EVD IDs this row relies on, or `None`. A row can be Assured only if every EVD it cites is Verified or Verified, uncommitted (never Pending or Failed); `python tests/test_registers.py --release` additionally requires Verified with a commit.

| ID | Component or output | Assurance activity | Evidence | Type | Result | Residual risk | Status | Date | Assured by |
|---|---|---|---|---|---|---|---|---|---|
| QA-001 | Policy layer v2 (`policy/policy_layer.py`) | 45 contract tests; comparison with the v1.0.0 layer over 100 ticks (states and audit log); 3-second threaded stress test with a writer, a poller and the loop | EVD-004, EVD-007 | Verification | All pass; no torn snapshots; states and audit equal to v1.0.0 | Tested on Linux (CI, Python 3.13) and Windows (author machine, full suite passed 2026-12-16); macOS not tested | Assured with conditions | 2026-12-16 | Author tests |
| QA-002 | Policy layer v2, design | Two independent implementations written and compared; the stronger adopted with five fixes (DEC-010) | EVD-007 | Review | Five defects found and fixed, including the hash rule and unrun tests | No human code review yet | Assured with conditions | 2026-12-16 | Comparative review |
| QA-003 | v1 results on v2 | All 210 replication runs identical to a v1.0.0 checkout; 21 output files byte-identical to v1 regenerated in the same environment | EVD-002, EVD-003 | Verification | 210/210 and 21/21 identical | Byte check is manual until M4 (B-401) | Assured | 2026-12-16 | Author tests |
| QA-004 | API override and lever listing (`dashboard/api_server.py`) | 20 API tests, including refusals, multi-field atomicity and malformed bodies; seed-16 live demo re-recorded and compared | EVD-005, EVD-013 | Verification | All pass; demo identical | No authentication; binds to 127.0.0.1 only | Assured with conditions | 2026-12-16 | Author tests |
| QA-005 | Domain lever declarations (`domains/`) | Bounds derived from each scenario's grid; out-of-grid cells refused at load and at override | EVD-007 | Verification | Pass | Bound uses the larger grid axis, so it is slightly loose on non-square grids | Assured with conditions | 2026-12-16 | Author tests |
| QA-006 | Statistics reported in CW2026 (`replication/analyse.py`) | 18 checks reproduce the paper's means, t and p values and Bonferroni outcomes | None | Verification | All pass | Analysis code unchanged in v2 so far | Assured | 2026-12-16 | Author tests |
| QA-007 | Regeneration of v1 outputs from the tag | Regenerated files equal the committed ones after CRLF to LF normalisation | EVD-001 | Verification | Equal | Line endings differ by platform; must be normalised in every comparison | Assured with conditions | 2026-12-16 | Author check |
| QA-008 | Continuous integration (`.github/workflows/tests.yml`) | First run on the private repository at commit b778a2b: full suite and the 210-run v1.0.0 equivalence job | EVD-002 | Verification | Green (run 49892498677, 56 s) | Runs on Linux only | Assured | 2026-12-16 | GitHub Actions |
| QA-009 | Domain models (all three) | Face validity only; models are synthetic and uncalibrated by design | None | Validation | Fit for demonstrating the architecture, not for forecasts | Any reader may over-read the domain results; every output must say "synthetic, uncalibrated" | Assured with conditions | 2026-12-16 | Design decision |
| QA-010 | Independent re-run before v2.0.0 | A co-author clones the private repository on their own machine and runs the suite and the equivalence job | EVD-001, EVD-002, EVD-003 | Review |  | Not yet done | Not started |  |  |
| QA-011 | Human code review before v2.0.0 | A co-author reviews the shared core (`policy/`, `analytics/`, `dashboard/`) | EVD-006, EVD-007 | Review |  | Not yet done | Not started |  |  |

Release rule: v2.0.0 is not tagged while any row is "Not started" or "In
progress", or while any condition is unresolved without a recorded decision.
