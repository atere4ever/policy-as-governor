# Evidence register

Every claim the journal paper will make, and what supports it.
Status: Verified | Pending | Failed. "Commit" is filled in when the evidence is committed.

| ID | Claim | Evidence | Artefact | Status | Date | Commit |
|---|---|---|---|---|---|---|
| E-01 | v1.0.0 outputs can be regenerated exactly from the tag | 21 output files regenerated; identical to the committed files after CRLF to LF normalisation | Manual check (automated in M4) | Verified | 2026-12-16 | |
| E-02 | The v2 Policy layer reproduces every v1 replication run | 210 runs (Public Health 3 x 30, Economic Shock 4 x 30): S, I and R series identical to a v1.0.0 checkout | `tests/equivalence_vs_v1.py` (CI job) | Verified | 2026-12-16 | |
| E-03 | The v2 Policy layer reproduces every v1 output file byte for byte | 21 files: single runs and replication CSVs, compared with v1 regenerated in the same environment | Manual check (automated in M4) | Verified | 2026-12-16 | |
| E-04 | v2 PolicyState and audit log equal the v1.0.0 layer's | 100 ticks with schedules and overrides; audit `fields` normalised (D-09) | `tests/test_policy_reference.py` | Verified | 2026-12-16 | |
| E-05 | The live seed-16 demo replays identically through the generic API | Re-recorded with `record_run.py 16`; every status and truth row equal to `demo/real_run_seed16.jsonl` | Manual check | Verified | 2026-12-16 | |
| E-06 | `policy/` and `dashboard/api_server.py` name no domain concept | Fixed-list literal search | `tests/test_core_domain_free.py`, `tests/test_policy_v2.py` section 7 | Verified | 2026-12-16 | |
| E-07 | The lever contract refuses invalid levers and values, atomically and with an audit record | 45 checks, including a made-up domain | `tests/test_policy_v2.py` | Verified | 2026-12-16 | |
| E-08 | v1 Analytics outputs reproduced on the v2 Analytics layer | | M3 / M4 | Pending | | |
| E-09 | H5: the shared core needs no change when Urban Mobility is added | Empty core diff in the mobility commit; literal search | M7 | Pending | | |
| E-10 | H6: mechanism differences in Urban Mobility | M1 to M5, 30 paired seeds, pre-registered | M6 | Pending | | |
| E-11 | H2 in a third domain: live override, no restart | Recorded live run | M7 | Pending | | |
| E-12 | H3 on v2: decoupling overhead | Benchmark re-run on v2 | M7 | Pending | | |
