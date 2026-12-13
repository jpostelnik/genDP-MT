| N_PE | L2 lat | n | config | cycles | add-max/cycle/PE | vs baseline | result vs reference |
|---|---|---|---|---|---|---|---|
| 4 | 1 | 64 | baseline (I16, 2 ctx) | 11605 | 0.94 | 1.00x | exact |
| 4 | 1 | 64 | MT off (I16, 1 ctx) | 12117 | 0.90 | 0.96x | exact |
| 4 | 1 | 128 | baseline (I16, 2 ctx) | 46709 | 1.87 | 1.00x | exact |
| 4 | 1 | 128 | MT off (I16, 1 ctx) | 47221 | 1.85 | 0.99x | exact |
| 4 | 1 | 254 | baseline (I16, 2 ctx) | 248861 | 2.74 | 1.00x | not read back |
| 4 | 1 | 254 | MT off (I16, 1 ctx) | 249373 | 2.74 | 1.00x | not read back |
| 4 | 200 | 64 | baseline (I16, 2 ctx) | 12842 | 0.85 | 1.00x | exact |
| 4 | 200 | 64 | MT off (I16, 1 ctx) | 13354 | 0.82 | 0.96x | exact |
| 4 | 200 | 128 | baseline (I16, 2 ctx) | 49862 | 1.75 | 1.00x | exact |
| 4 | 200 | 128 | MT off (I16, 1 ctx) | 50374 | 1.73 | 0.99x | exact |
| 4 | 200 | 254 | baseline (I16, 2 ctx) | 259923 | 2.63 | 1.00x | not read back |
| 4 | 200 | 254 | MT off (I16, 1 ctx) | 260435 | 2.62 | 1.00x | not read back |
| 16 | 1 | 64 | baseline (I16, 2 ctx) | 5467 | 0.50 | 1.00x | exact |
| 16 | 1 | 64 | MT off (I16, 1 ctx) | 5979 | 0.46 | 0.91x | exact |
| 16 | 1 | 128 | baseline (I16, 2 ctx) | 17845 | 1.22 | 1.00x | exact |
| 16 | 1 | 128 | MT off (I16, 1 ctx) | 18357 | 1.19 | 0.97x | exact |
| 16 | 1 | 254 | baseline (I16, 2 ctx) | 77790 | 2.19 | 1.00x | not read back |
| 16 | 1 | 254 | MT off (I16, 1 ctx) | 78302 | 2.18 | 0.99x | not read back |
| 16 | 200 | 64 | baseline (I16, 2 ctx) | 6497 | 0.42 | 1.00x | exact |
| 16 | 200 | 64 | MT off (I16, 1 ctx) | 7009 | 0.39 | 0.93x | exact |
| 16 | 200 | 128 | baseline (I16, 2 ctx) | 19599 | 1.11 | 1.00x | exact |
| 16 | 200 | 128 | MT off (I16, 1 ctx) | 20111 | 1.09 | 0.97x | exact |
| 16 | 200 | 254 | baseline (I16, 2 ctx) | 81216 | 2.10 | 1.00x | not read back |
| 16 | 200 | 254 | MT off (I16, 1 ctx) | 81728 | 2.09 | 0.99x | not read back |
| 64 | 1 | 64 | baseline (I16, 2 ctx) | 6682 | 0.10 | 1.00x | exact |
| 64 | 1 | 64 | MT off (I16, 1 ctx) | 7194 | 0.09 | 0.93x | exact |
| 64 | 1 | 128 | baseline (I16, 2 ctx) | 11854 | 0.46 | 1.00x | exact |
| 64 | 1 | 128 | MT off (I16, 1 ctx) | 12366 | 0.44 | 0.96x | exact |
| 64 | 1 | 254 | baseline (I16, 2 ctx) | 38720 | 1.10 | 1.00x | not read back |
| 64 | 1 | 254 | MT off (I16, 1 ctx) | 39232 | 1.09 | 0.99x | not read back |
| 64 | 200 | 64 | baseline (I16, 2 ctx) | 7232 | 0.09 | 1.00x | exact |
| 64 | 200 | 64 | MT off (I16, 1 ctx) | 7744 | 0.09 | 0.93x | exact |
| 64 | 200 | 128 | baseline (I16, 2 ctx) | 12458 | 0.44 | 1.00x | exact |
| 64 | 200 | 128 | MT off (I16, 1 ctx) | 12970 | 0.42 | 0.96x | exact |
| 64 | 200 | 254 | baseline (I16, 2 ctx) | 40396 | 1.06 | 1.00x | not read back |
| 64 | 200 | 254 | MT off (I16, 1 ctx) | 40908 | 1.04 | 0.99x | not read back |
