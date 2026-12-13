GenDP POA tasks [1, 2, 3, 4]: 23 alignments (each task's last record skipped, as GenDP's simulator does). GenDP-MT running a kernel that computes GenDP's POA; every cell's move and the best score and position checked against GenDP's (golden moves reproduced exactly by poa_gendp_model.py). L2 latency 200. Alignments with a wrong result or failure: 0

| design | PEs | alignments | cells | cycles (one array, in sequence) | cells/cycle/PE | cycles/alignment |
|---|---|---|---|---|---|---|
| GenDP (its simulator) | 4 (one array) | 23 | 6571092 | 82357164 | 0.020 | 3580746 |
| GenDP-MT (RTL, GenDP's POA) | 4 | 23 | 6571092 | 142722951 | 0.012 | 6205346 |
| GenDP-MT (RTL, GenDP's POA) | 16 | 23 | 6571092 | 36516625 | 0.011 | 1587679 |
| GenDP-MT (RTL, GenDP's POA) | 64 | 23 | 6571092 | 9913268 | 0.010 | 431012 |

Whole chip, same alignments: GenDP = 16 arrays in parallel -> ~5147323 cycles (perfect balance); GenDP-MT 64 PEs = one array -> 9913268 cycles.
