## ctx

Makespan of a task list with `N_CTX` 1 and 2 across L2 latency, N_PE = 16. Gain is cycles(1) / cycles(2).

| Mix | L2 latency | N_CTX = 1 | N_CTX = 2 | Gain |
|---|---|---|---|---|
| pairhmm + poa + chain + bsw | 50 | 420140 | 418740 | 1.00x |
| pairhmm + poa + chain + bsw | 200 | 463540 | 461510 | 1.00x |
| pairhmm + poa + chain + bsw | 400 | 521290 | 515200 | 1.01x |
| pairhmm + poa + chain + bsw | 800 | 640640 | 626290 | 1.02x |
| policy F16 + chain + policy I32 + poa | 50 | 416010 | 410690 | 1.01x |
| policy F16 + chain + policy I32 + poa | 200 | 458500 | 445340 | 1.03x |
| policy F16 + chain + policy I32 + poa | 400 | 519960 | 506380 | 1.03x |
| policy F16 + chain + policy I32 + poa | 800 | 647640 | 608300 | 1.06x |
| nussinov + policy F16 | 50 | 102970 | 99330 | 1.04x |
| nussinov + policy F16 | 200 | 108990 | 103600 | 1.05x |
| nussinov + policy F16 | 400 | 125720 | 118440 | 1.06x |
| nussinov + policy F16 | 800 | 213010 | 208810 | 1.02x |

<!-- 825 s -->

