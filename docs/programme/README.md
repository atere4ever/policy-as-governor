# v2 programme: how the work is run

v2 extends the CW2026 code (paper 4484) to a domain-agnostic contract and a
third domain, Urban Mobility. It is run as a research and engineering
programme. Development happens in a private repository; the public repository
stays at v1.0.0 until v2.0.0 is released (decision DEC-011).

| Element | Where | Rule |
|---|---|---|
| Design spec | Private spec doc ("Policy-as-Governor v2: domain-agnostic contract design spec") | Changes are reviewed and recorded as decisions |
| Backlog | `BACKLOG.md` | Every item has acceptance criteria; an item closes only when they are met |
| Milestone gates | `BACKLOG.md`, milestone headers | A milestone closes only when every item is done and its gate tests pass in CI |
| Regression and equivalence tests | `tests/`, run by `.github/workflows/tests.yml` | Every push runs `tests/run_all.py` and the v1.0.0 equivalence check (210 runs; 420 with the Aggregator attached) |
| Decision log | `DECISIONS.md` | Append-only; a changed decision is a new entry that supersedes the old one |
| Evidence register | `EVIDENCE.md` | Every claim the journal paper will make points to a test, an output and a commit |
| QA and assurance register | `QA_REGISTER.md` | Every component and output the claims rest on is verified or reviewed before it is relied on; v2.0.0 is not tagged while any row is open |
| Release conditions | `RELEASE_CONDITIONS.md` | Each "Assured with conditions" row is accepted or resolved for v2.0.0, row by row, and ratified by the programme owner (DEC-044) before the tag |
| Linking | `DECISIONS.md`, `EVIDENCE.md`, `QA_REGISTER.md` | Three registers linked by IDs: `DEC-001` decision, `EVD-001` evidence, `QA-001` assurance. A decision cites its evidence, evidence cites its decisions, assurance cites the evidence it relies on. IDs are never reused. `tests/test_registers.py` checks every link in CI; `--release` is the M8 gate. Backlog items keep `B-` IDs because they are tasks, not records |
| Journal paper structure | Private spec doc, "Journal paper" tab | Never committed to this repository, so it cannot reach the public repo at release |

Before the v2.0.0 release, `docs/programme/` was reviewed for anything that
should not be public (EVD-027) and is published with the release (DEC-046).
