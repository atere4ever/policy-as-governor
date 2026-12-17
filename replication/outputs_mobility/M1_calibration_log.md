# Urban Mobility baseline calibration log (M5, 16 to 17 December 2026)

Rules, set before the first calibration run (DEC-033, DEC-034):

- Only the M1 baseline is run. No intervention scenario (M2 to M5) was run at any point
  before the freeze.
- Only baseline parameters change, only to meet the six sanity criteria in
  `replication/sanity_mobility.py`, and only on calibration seeds (1000 upwards), never
  on the experiment seeds 0 to 29.
- The experiment seeds are used only to confirm a setting already chosen.

The criteria are C1 no gridlock (at most 5% on the network at the end of any day after
warm-up), C2 trips complete, C3 congestion exists (car trips at least 1.25 times their
free-flow time), C4 both modes used, C5 no failures and C6 enough trips. The model
change that gave roads one lane per direction (DEC-035) was made before calibration. It
fixed a deadlock of opposing flows on one-cell bridges, seen on the first run.

Columns: `end%max` is the largest share still on the network at the end of a day, worst
seeds last. `cong` is the car-time to free-flow ratio (minimum to mean), `car` is car
share, `tq` and `rq` are mean peak transit and road queues, and `T` is mean final-window
trip time. `fail` lists the criteria not met on every seed.

## Round 1: calibration seeds 1000 to 1009

| Setting (changes from the line before it, or from the start) | Result |
|---|---|
| Start: road 6, bridge 6, transit 12, fare 4, peaks 15 and 65, spread 6 | end 21%; cong 1.09 to 1.11; fails C1, C3 |
| Peaks 12 and 55 | end 7.4%; cong 1.09 to 1.11; fails C1, C3 |
| plus road 4, bridge 4 | end 14.7%; cong 1.17 to 1.19; fails C1, C3 |
| plus road 4, bridge 3 | end 18.8%; cong 1.22 to 1.25; fails C1, C3 |
| plus road 3, bridge 3 | end 19.9%; cong 1.25 to 1.29; fails C1, C3 |
| Peaks 12 and 50, road 3, bridge 3, transit 18 | end 4.1%; cong 1.15 to 1.17; fails C3 |
| as above, bridge 2 | end 4.5%; cong 1.19 to 1.22; fails C3 |
| as above, road 4, bridge 2 | end 4.4%; cong 1.19 to 1.21; fails C3 |
| Road 3, bridge 3, transit 24 | end 2.5%; cong 1.09 to 1.11; fails C3 |
| Road 3, bridge 2, transit 18, spread 4 | end 5.1%; cong 1.24 to 1.28; fails C1, C3 |
| as above, fare 8 | end 6.3%; cong 1.32 to 1.39; fails C1 |
| as above, spread 5 | end 6.4%; cong 1.29 to 1.36; fails C1 |
| Peaks 10 and 45, spread 4, fare 8 | end 4.9%; cong 1.32 to 1.38; meets all |
| Peaks 10 and 45, spread 5, fare 8 | end 3.9%; cong 1.27 to 1.36; meets all |
| Peaks 10 and 40, spread 4, fare 8, transit 18 | end 3.9%; cong 1.31 to 1.38; meets all (**chosen in round 1**) |
| as above, transit 20 | end 3.9%; cong 1.28 to 1.35; meets all |

**Confirmation on the experiment seeds 0 to 29: failed.** C1 failed on seed 27, with
6.6% on the network at the end of one day, against the 5% limit. The other criteria
were met on all 30 seeds, and C1 on the other 29. The setting was therefore not frozen.
Seed 27 was looked at only to see what kind of failure it was: long car commutes in a
heavily congested run, not a deadlock. No parameter was chosen from it.

Round 1 also tried these, after the failure, still on seeds 1000 to 1009. Small changes
moved `end%max` between 3% and 9%, which showed that 10 seeds were too few to see the
tail:

| Setting (from the round 1 choice) | Result |
|---|---|
| bridge 3 | end 3.5%; cong 1.21 to 1.23; fails C3 |
| transit 22 | end 3.3%; cong 1.24 to 1.33; fails C3 |
| evening 35 | end 3.8%; cong 1.31 to 1.39; meets all |
| transit 22, fare 10 | end 6.3%; fails C1 |
| transit 22, fare 12 | end 9.0%; fails C1 |
| transit 24, fare 12 | end 9.2%; fails C1 |
| transit 22, fare 10, spread 3 | end 6.5%; fails C1 |
| transit 20 | end 3.9%; cong 1.28 to 1.35; meets all |
| transit 20, fare 9 | end 5.8%; fails C1 |
| transit 20, peaks 8 and 38 | end 3.4%; cong 1.29 to 1.34; meets all |
| transit 20, learning rate 0.2 | end 7.2%; fails C1 |
| road 4 | end 4.7%; cong 1.28 to 1.35; meets all |
| road 4, peaks 8 and 38 | end 4.9%; cong 1.30 to 1.35; meets all |
| road 5, peaks 8 and 38 | end 3.6%; cong 1.29 to 1.34; meets all |
| road 4, transit 16 | end 6.6%; fails C1 |

## Round 2: calibration seeds widened to 1000 to 1029

This round changes procedure, not criteria. Round 1 showed that a choice made on 10
seeds can meet the criteria there and still miss them on 30. So the calibration set
was made the same size as the experiment set, and the setting chosen had margin on both
C1 and C3.

| Setting (from the round 1 choice) | Result on 30 calibration seeds |
|---|---|
| unchanged | end 4.5%; cong 1.30 to 1.40; meets all, thin C1 margin |
| transit 20, peaks 8 and 38 | end 3.5%; cong 1.27 to 1.36; meets all, thin C3 margin |
| road 5, peaks 8 and 38 | end 3.9%; cong 1.27 to 1.35; meets all |
| transit 20 | end 3.9%; cong 1.28 to 1.36; meets all |
| transit 19, peaks 8 and 38 | end 4.0%; cong 1.30 to 1.38; meets all (**chosen**) |
| peaks 8 and 36 | end 4.2%; cong 1.31 to 1.40; meets all |
| transit 19, peaks 8 and 36 | end 4.1%; cong 1.28 to 1.38; meets all |

**Confirmation on the experiment seeds 0 to 29: all six criteria met on all 30 seeds.**
The day-end share peaked at 4.7% (limit 5%) and congestion was at least 1.29 (limit 1.25).
Per-seed figures are in `M1_sanity_experiment.csv` and `M1_sanity_calibration.csv`.

## Frozen baseline

Road capacity 3 per lane and bridge capacity 2. Transit 19 boardings per tick, fare 8.
Peaks at ticks 8 and 38 of each 100-tick day, spread 4. Every other parameter is as in
`config/mobility/M1_baseline.yaml`.
