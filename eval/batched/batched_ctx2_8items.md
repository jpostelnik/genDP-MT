8 independent items at N_PE = 64, N_CTX = 2, L2 latency 200. Items sized for 16 PEs. Ceiling = 4 x (one item on 64) / (one item on 16).

<!-- nussinov: 1089 s -->
<!-- policy F16: 423 s -->
<!-- policy I32: 197 s -->
<!-- bsw: 78 s -->
<!-- pairhmm: 103 s -->
<!-- poa: 355 s -->
| Kernel | One item, 1 x 64 | One item, 4 x 16 | 8 items, 1 x 64 | 8 items, 4 x 16 | Throughput gain | Ceiling |
|---|---|---|---|---|---|---|
| nussinov | 44800 | 83860 | 345240 | 375620 | 0.92x | 2.14x |
| policy F16 | 20510 | 21000 | 174230 | 466900 | 0.37x | 3.91x |
| policy I32 | 14770 | 14210 | 110530 | 169330 | 0.65x | 4.16x |
| bsw | 6300 | 16660 | 61320 | 47460 | 1.29x | 1.51x |
| pairhmm | 10920 | 30660 | 81690 | 69160 | 1.18x | 1.42x |
| poa | 32340 | 110250 | 243740 | 233450 | 1.04x | 1.17x |

