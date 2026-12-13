| N_PE | L2 lat | n | config | cycles | add-max/cycle/PE | vs baseline | result vs reference |
|---|---|---|---|---|---|---|---|
| 4 | 1 | 64 | baseline (I16, 2 ctx) | 11605 | 0.94 | 1.00x | exact |
| 4 | 1 | 64 | lanes off (I32, 2 ctx) | 17315 | 0.63 | 0.67x | exact |
| 4 | 1 | 64 | MT off (I16, 1 ctx) | 17360 | 0.63 | 0.67x | exact |
| 4 | 1 | 128 | baseline (I16, 2 ctx) | 46709 | 1.87 | 1.00x | exact |
| 4 | 1 | 128 | lanes off (I32, 2 ctx) | 80611 | 1.08 | 0.58x | exact |
| 4 | 1 | 128 | MT off (I16, 1 ctx) | 92480 | 0.94 | 0.51x | exact |
| 4 | 1 | 254 | baseline (I16, 2 ctx) | 248861 | 2.74 | 1.00x | not read back |
| 4 | 1 | 254 | lanes off (I32, 2 ctx) | 476499 | 1.43 | 0.52x | not read back |
| 4 | 1 | 254 | MT off (I16, 1 ctx) | 600340 | 1.14 | 0.41x | not read back |
| 4 | 200 | 64 | baseline (I16, 2 ctx) | 12842 | 0.85 | 1.00x | exact |
| 4 | 200 | 64 | lanes off (I32, 2 ctx) | 18237 | 0.60 | 0.70x | exact |
| 4 | 200 | 64 | MT off (I16, 1 ctx) | 18262 | 0.60 | 0.70x | exact |
| 4 | 200 | 128 | baseline (I16, 2 ctx) | 49862 | 1.75 | 1.00x | exact |
| 4 | 200 | 128 | lanes off (I32, 2 ctx) | 82483 | 1.06 | 0.60x | exact |
| 4 | 200 | 128 | MT off (I16, 1 ctx) | 94366 | 0.93 | 0.53x | exact |
| 4 | 200 | 254 | baseline (I16, 2 ctx) | 259923 | 2.63 | 1.00x | not read back |
| 4 | 200 | 254 | lanes off (I32, 2 ctx) | 1123821 | 0.61 | 0.23x | not read back |
| 4 | 200 | 254 | MT off (I16, 1 ctx) | 606179 | 1.13 | 0.43x | not read back |
| 16 | 1 | 64 | baseline (I16, 2 ctx) | 5467 | 0.50 | 1.00x | exact |
| 16 | 1 | 64 | lanes off (I32, 2 ctx) | 7898 | 0.35 | 0.69x | exact |
| 16 | 1 | 64 | MT off (I16, 1 ctx) | 7994 | 0.34 | 0.68x | exact |
| 16 | 1 | 128 | baseline (I16, 2 ctx) | 17845 | 1.22 | 1.00x | exact |
| 16 | 1 | 128 | lanes off (I32, 2 ctx) | 28886 | 0.76 | 0.62x | exact |
| 16 | 1 | 128 | MT off (I16, 1 ctx) | 32751 | 0.67 | 0.54x | exact |
| 16 | 1 | 254 | baseline (I16, 2 ctx) | 77790 | 2.19 | 1.00x | not read back |
| 16 | 1 | 254 | lanes off (I32, 2 ctx) | 140461 | 1.22 | 0.55x | not read back |
| 16 | 1 | 254 | MT off (I16, 1 ctx) | 178291 | 0.96 | 0.44x | not read back |
| 16 | 200 | 64 | baseline (I16, 2 ctx) | 6497 | 0.42 | 1.00x | exact |
| 16 | 200 | 64 | lanes off (I32, 2 ctx) | 8645 | 0.32 | 0.75x | exact |
| 16 | 200 | 64 | MT off (I16, 1 ctx) | 8779 | 0.31 | 0.74x | exact |
| 16 | 200 | 128 | baseline (I16, 2 ctx) | 19599 | 1.11 | 1.00x | exact |
| 16 | 200 | 128 | lanes off (I32, 2 ctx) | 29955 | 0.73 | 0.65x | exact |
| 16 | 200 | 128 | MT off (I16, 1 ctx) | 33904 | 0.64 | 0.58x | exact |
| 16 | 200 | 254 | baseline (I16, 2 ctx) | 81216 | 2.10 | 1.00x | not read back |
| 16 | 200 | 254 | lanes off (I32, 2 ctx) | 142397 | 1.20 | 0.57x | not read back |
| 16 | 200 | 254 | MT off (I16, 1 ctx) | 180267 | 0.95 | 0.45x | not read back |
| 64 | 1 | 64 | baseline (I16, 2 ctx) | 6682 | 0.10 | 1.00x | exact |
| 64 | 1 | 64 | lanes off (I32, 2 ctx) | 11340 | 0.06 | 0.59x | exact |
| 64 | 1 | 64 | MT off (I16, 1 ctx) | 14317 | 0.05 | 0.47x | exact |
| 64 | 1 | 128 | baseline (I16, 2 ctx) | 11854 | 0.46 | 1.00x | exact |
| 64 | 1 | 128 | lanes off (I32, 2 ctx) | 20938 | 0.26 | 0.57x | exact |
| 64 | 1 | 128 | MT off (I16, 1 ctx) | 27243 | 0.20 | 0.44x | exact |
| 64 | 1 | 254 | baseline (I16, 2 ctx) | 38720 | 1.10 | 1.00x | not read back |
| 64 | 1 | 254 | lanes off (I32, 2 ctx) | 69968 | 0.61 | 0.55x | not read back |
| 64 | 1 | 254 | MT off (I16, 1 ctx) | 93066 | 0.46 | 0.42x | not read back |
| 64 | 200 | 64 | baseline (I16, 2 ctx) | 7232 | 0.09 | 1.00x | exact |
| 64 | 200 | 64 | lanes off (I32, 2 ctx) | 11880 | 0.06 | 0.61x | exact |
| 64 | 200 | 64 | MT off (I16, 1 ctx) | 14883 | 0.05 | 0.49x | exact |
| 64 | 200 | 128 | baseline (I16, 2 ctx) | 12458 | 0.44 | 1.00x | exact |
| 64 | 200 | 128 | lanes off (I32, 2 ctx) | 21756 | 0.25 | 0.57x | exact |
| 64 | 200 | 128 | MT off (I16, 1 ctx) | 27753 | 0.20 | 0.45x | exact |
| 64 | 200 | 254 | baseline (I16, 2 ctx) | 40396 | 1.06 | 1.00x | not read back |
| 64 | 200 | 254 | lanes off (I32, 2 ctx) | 70726 | 0.60 | 0.57x | not read back |
| 64 | 200 | 254 | MT off (I16, 1 ctx) | 93829 | 0.45 | 0.43x | not read back |
