# Evidence register

Every claim the journal paper will make, and what supports it.
Status: Pending | Verified, uncommitted | Verified | Failed. Manual checks marked Verified were run on code identical to the cited commit (the patches applied without change). "Verified" requires a commit hash in the Commit column; "Verified, uncommitted" means the check passed but the code it covers is not yet committed. `Decisions` lists the DEC IDs the evidence bears on (or None).

| ID | Claim | Evidence | Artefact | Decisions | Status | Date | Commit |
|---|---|---|---|---|---|---|---|
| EVD-001 | v1.0.0 outputs can be regenerated exactly from the tag | 21 output files regenerated; identical to the committed files after CRLF to LF normalisation | Manual check (automated in M4) | None | Verified | 2026-12-16 | b778a2b |
| EVD-002 | The v2 Policy layer reproduces every v1 replication run | 210 runs (Public Health 3 x 30, Economic Shock 4 x 30): S, I and R series identical to a v1.0.0 checkout | `tests/equivalence_vs_v1.py` (CI job; green in run 49892498677) | DEC-001 | Verified | 2026-12-16 | b778a2b |
| EVD-003 | The v2 Policy layer reproduces every v1 output file byte for byte | 21 files: single runs and replication CSVs, compared with v1 regenerated in the same environment | Manual check (automated in M4) | None | Verified | 2026-12-16 | b778a2b |
| EVD-004 | v2 PolicyState and audit log equal the v1.0.0 layer's | 100 ticks with schedules and overrides; audit `fields` normalised (DEC-009) | `tests/test_policy_reference.py` | DEC-009, DEC-010 | Verified | 2026-12-16 | b778a2b |
| EVD-005 | The live seed-16 demo replays identically through the generic API | Re-recorded with `record_run.py 16`; every status and truth row equal to `demo/real_run_seed16.jsonl` | Manual check | None | Verified | 2026-12-16 | b778a2b |
| EVD-006 | `policy/` and `dashboard/api_server.py` name no domain concept | Literal search over the core; forbidden words derived from `domains/` plus a mobility safety net | `tests/test_core_domain_free.py`, `tests/test_policy_v2.py` section 7 | DEC-002 | Verified | 2026-12-16 | b778a2b |
| EVD-007 | The lever contract refuses invalid levers and values, atomically and with an audit record | 45 checks, including a made-up domain | `tests/test_policy_v2.py` | DEC-001, DEC-010, DEC-012, DEC-014 | Verified | 2026-12-16 | b778a2b |
| EVD-008 | v1 Analytics outputs reproduced on the v2 Analytics layer |  | M3 / M4 | DEC-004, DEC-005 | Pending |  |  |
| EVD-009 | H5: the shared core needs no change when Urban Mobility is added | Empty core diff in the mobility commit; literal search | M7 | DEC-002, DEC-003 | Pending |  |  |
| EVD-010 | H6: mechanism differences in Urban Mobility | M1 to M5, 30 paired seeds, pre-registered | M6 | DEC-006, DEC-007 | Pending |  |  |
| EVD-011 | H2 in a third domain: live override, no restart | Recorded live run | M7 | None | Pending |  |  |
| EVD-012 | H3 on v2: decoupling overhead | Benchmark re-run on v2 | M7 | None | Pending |  |  |
| EVD-013 | The API accepts any declared lever, refuses invalid input whole with 422, and lists levers on `/levers` and `/status` | 20 API checks, including unknown lever, atomic multi-field refusal and non-object body | `tests/test_api.py` | DEC-013 | Verified | 2026-12-16 | b778a2b |