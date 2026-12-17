# H3 on v2: decoupling overhead, v1.0.0 and v2 measured together (linux-sandbox-b)

Linux 6.18.44-fc-v2771, x86_64, Python 3.13.18, 2 logical CPUs. 10 trials per size, 100 ticks, aggregation every 10 ticks; cell order rotated per trial.
Overhead = decoupled / synchronous - 1, within each tree. 95% t intervals. CW2026 reported 4 to 7%.
Noise: coefficient of variation of the synchronous time across trials; a size above 3% in either tree is marked noisy and supports no conclusion.

| Agents | v1.0.0 overhead | v2 overhead | v2 minus v1 | Sync time CV (v1, v2) | Quiet enough |
|---|---|---|---|---|---|
| 100 | +3.0% ± 3.4 | +4.0% ± 1.9 | +0.9 points ± 3.7 | 5.1%, 4.8% | no (noisy) |
| 500 | +13.5% ± 7.7 | +1.4% ± 7.4 | -12.2 points ± 10.4 | 14.8%, 11.5% | no (noisy) |
| 1,000 | +6.4% ± 17.9 | +22.2% ± 12.5 | +15.8 points ± 25.1 | 21.5%, 16.9% | no (noisy) |
| 5,000 | -1.1% ± 10.5 | +14.1% ± 18.4 | +15.2 points ± 23.8 | 15.2%, 19.0% | no (noisy) |
| 10,000 | +12.8% ± 10.7 | +11.8% ± 6.0 | -1.0 points ± 13.5 | 10.9%, 5.9% | no (noisy) |

No size was quiet enough to read: repeat on a quieter machine.
