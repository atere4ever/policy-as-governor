# Urban Mobility results (M1 to M5, 30 paired seeds)

Synthetic and uncalibrated. Pre-registered plan: DEC-006 and DEC-036; every result reported.

## Primary: final_mean_trip_time (paired t-tests against M1; Bonferroni alpha = 0.0125; Holm as a check)

| Comparison | Mean difference | SD | t (df) | p | d_z | Bonferroni | Holm |
|---|---|---|---|---|---|---|---|
| M2_zone_closure vs M1_baseline | +0.856 | 0.217 | 21.56 (29) | 2.137e-19 | +3.94 | yes | yes |
| M3_congestion_charge vs M1_baseline | +5.454 | 0.567 | 52.72 (29) | 2.346e-30 | +9.63 | yes | yes |
| M4_transit_capacity vs M1_baseline | -5.778 | 0.427 | -74.05 (29) | 1.326e-34 | -13.52 | yes | yes |
| M5_offpeak_campaign vs M1_baseline | -1.467 | 0.410 | -19.58 (29) | 2.912e-18 | -3.57 | yes | yes |

## Every scenario: mean (SD) over 30 seeds, final window

| Scenario | final_mean_trip_time | final_trips_completed | final_trips_failed | final_peak_road_queue | final_peak_transit_queue | final_car_share | final_mean_car_trip_time | final_mean_transit_trip_time |
|---|---|---|---|---|---|---|---|---|
| M1_baseline | 21.813 (0.546) | 2003.100 (8.946) | 0.000 (0.000) | 79.300 (10.505) | 311.700 (13.651) | 0.375 (0.012) | 22.896 (0.922) | 21.154 (0.694) |
| M2_zone_closure | 22.668 (0.510) | 1950.633 (15.882) | 25.833 (5.325) | 66.333 (10.233) | 340.300 (15.466) | 0.330 (0.011) | 23.329 (0.995) | 22.332 (0.716) |
| M3_congestion_charge | 27.267 (0.494) | 2033.933 (23.186) | 0.000 (0.000) | 120.367 (13.932) | 485.167 (16.250) | 0.315 (0.008) | 29.355 (2.018) | 26.300 (0.517) |
| M4_transit_capacity | 16.035 (0.223) | 1999.933 (0.785) | 0.000 (0.000) | 34.333 (7.194) | 181.233 (14.306) | 0.299 (0.015) | 18.272 (0.652) | 15.077 (0.214) |
| M5_offpeak_campaign | 20.345 (0.624) | 2001.933 (7.124) | 0.000 (0.000) | 53.400 (11.038) | 204.667 (18.858) | 0.375 (0.013) | 21.342 (0.945) | 19.732 (0.887) |

## Runs below the pre-registered minimum of 1600 completed trips in the final window

None.
