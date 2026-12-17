# Urban Mobility: expected directions (pre-registered, non-binding)

Written before any intervention run and frozen with the configurations (DEC-036).
They are predictions to report against, not pass conditions. H6 has no pass threshold.
Each is stated against M1 on the 30 paired seeds, in the final window (cycle 6), in
terms of the indicators that `replication/analyse_mobility.py` reports.

| Scenario | Lever (from tick 200) | Expected direction |
|---|---|---|
| M2 zone closure | `closed_zones` = (3, 2), the north end of the middle bridge | Mean trip time longer. Trips failed may rise, because commuters who live or work in the closed zone lose both modes. A lower mean trip time together with fewer completed trips is not read as an improvement. |
| M3 congestion charge | `congestion_charge` = 20 into the business district | Car share lower. Mean car trip time shorter. Peak transit queue longer. |
| M4 transit capacity | `transit_capacity` = 2.0 | Peak transit queue shorter. Mean transit trip time shorter. Through mode shift toward transit, mean car trip time shorter. |
| M5 off-peak campaign | `offpeak_campaign` = 0.8 | Peak road queue and peak transit queue lower. A smaller effect on mean trip time. |

The primary test is mean trip time (all modes) against M1, for each of M2 to M5 (paired t,
d_z, Bonferroni alpha = 0.0125, Holm as a check). Every other indicator above is
descriptive only and carries no test.
