# H3 on v2: decoupling overhead, v1.0.0 and v2 measured together (windows)

Windows 11, Intel64 Family 6 Model 142 Stepping 12, GenuineIntel, Python 3.12.10, 4 logical CPUs. 12 trials per size, 100 ticks, aggregation every 10 ticks; cell order rotated per trial.
Overhead = decoupled / synchronous - 1, within each tree. 95% t intervals. CW2026 reported 4 to 7%.
Noise: coefficient of variation of the synchronous time across trials; a size above 3% in either tree is marked noisy and supports no conclusion.

| Agents | v1.0.0 overhead | v2 overhead | v2 minus v1 | Sync time CV (v1, v2) | Quiet enough |
|---|---|---|---|---|---|
| 100 | +6.5% ± 5.8 | +4.8% ± 5.5 | -1.7 points ± 9.1 | 3.8%, 11.0% | no (noisy) |
| 500 | +6.3% ± 4.4 | -2.9% ± 9.6 | -9.2 points ± 10.7 | 8.5%, 30.4% | no (noisy) |
| 1,000 | +21.4% ± 42.6 | +19.2% ± 25.0 | -2.1 points ± 51.7 | 8.3%, 8.3% | no (noisy) |
| 5,000 | +3.6% ± 3.5 | +6.7% ± 2.4 | +3.1 points ± 4.3 | 5.9%, 3.0% | no (noisy) |
| 10,000 | +8.9% ± 4.7 | +7.3% ± 4.8 | -1.6 points ± 8.3 | 3.1%, 7.1% | no (noisy) |

No size was quiet enough to read: repeat on a quieter machine.
