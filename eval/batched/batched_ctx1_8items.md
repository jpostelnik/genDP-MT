8 independent items at N_PE = 64, N_CTX = 1, L2 latency 200. Items sized for 16 PEs. Ceiling = 4 x (one item on 64) / (one item on 16).

<!-- nussinov: 967 s -->
<!-- policy F16: 177 s -->
<!-- policy I32: 113 s -->
<!-- bsw: 60 s -->
<!-- pairhmm: 104 s -->
<!-- poa: 359 s -->
| Kernel | One item, 1 x 64 | One item, 4 x 16 | 8 items, 1 x 64 | 8 items, 4 x 16 | Throughput gain | Ceiling |
|---|---|---|---|---|---|---|
| nussinov | 45290 | 84420 | 354900 | 355320 | 1.00x | 2.15x |
| policy F16 | 20510 | 21000 | 158550 | 125930 | 1.26x | 3.91x |
| policy I32 | 14770 | 14210 | 114730 | 61460 | 1.87x | 4.16x |
| bsw | 6300 | 16660 | 44380 | 43120 | 1.03x | 1.51x |
| pairhmm | 10920 | 30660 | 80780 | 69300 | 1.17x | 1.42x |
| poa | 32340 | 110250 | 252840 | 234710 | 1.08x | 1.17x |

