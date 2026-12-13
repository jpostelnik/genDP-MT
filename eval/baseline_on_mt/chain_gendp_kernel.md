First 20 reads of GenDP's Chain data (10000 anchors), GenDP-MT (/mnt/r/code/570/wt_batched, 1 context) running a kernel that computes GenDP's Chain; every anchor's score checked against GenDP's golden output. L2 latency 200. Reads with a wrong result or failure: 0

| design | PEs | reads | cells | cycles (one array, reads in sequence) | cells/cycle/PE | cycles/anchor |
|---|---|---|---|---|---|---|
| GenDP (its simulator) | 64 (one array) | 20 | 640000 | 166100 | 0.060 | 16.6 |
| GenDP-MT (RTL, GenDP's Chain) | 4 | 20 | 640000 | 6919460 | 0.023 | 691.9 |
| GenDP-MT (RTL, GenDP's Chain) | 16 | 20 | 640000 | 3487580 | 0.011 | 348.8 |
| GenDP-MT (RTL, GenDP's Chain) | 64 | 20 | 640000 | 4888540 | 0.002 | 488.9 |

GenDP runs Chain on its whole 64-PE array, one read at a time, so its chip time is 166100 cycles.
