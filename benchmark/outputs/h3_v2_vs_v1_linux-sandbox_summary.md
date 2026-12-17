# H3 on v2: decoupling overhead, v1.0.0 and v2 measured together (linux-sandbox)

Linux 6.18.44-fc-v2771, x86_64, Python 3.13.18, 2 logical CPUs. 10 trials per size, 100 ticks, aggregation every 10 ticks; cell order rotated per trial.
Overhead = decoupled / synchronous - 1, within each tree. 95% t intervals. CW2026 reported 4 to 7%.
Noise: coefficient of variation of the synchronous time across trials; a size above 3% in either tree is marked noisy and supports no conclusion.

| Agents | v1.0.0 overhead | v2 overhead | v2 minus v1 | Sync time CV (v1, v2) | Quiet enough |
|---|---|---|---|---|---|
| 100 | +0.4% ± 3.4 | +4.0% ± 2.5 | +3.6 points ± 4.4 | 5.8%, 1.6% | no (noisy) |
| 500 | +5.9% ± 2.0 | +7.7% ± 1.7 | +1.8 points ± 1.0 | 0.8%, 0.6% | yes |
| 1,000 | +7.7% ± 0.8 | +10.4% ± 1.3 | +2.7 points ± 0.9 | 0.7%, 0.6% | yes |
| 5,000 | +7.3% ± 0.9 | +9.7% ± 0.8 | +2.3 points ± 1.2 | 1.6%, 1.7% | yes |
| 10,000 | +7.9% ± 1.2 | +10.8% ± 1.4 | +2.9 points ± 2.2 | 1.2%, 1.0% | yes |

4 of 5 sizes were quiet enough to read.
