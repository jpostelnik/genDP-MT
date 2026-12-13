GenDP's BSW (2048 pairs) on the batched design (GMT_ROOT /mnt/r/code/570/wt_batched), N_CTX = 1, L2 latency 200. 128 groups of at most 8 tasks. Every result checked against GenDP's golden output. Groups with a wrong result or failure: 0

| design | mode | PEs | cycles | vs GenDP chip (higher = faster) |
|---|---|---|---|---|
| GenDP (its simulator) | one 4-PE array | 4 | 2932313 | 0.062x |
| GenDP (its simulator) | chip: perfect split over 16 arrays | 64 | 183270 | 1.000x |
| GenDP-MT batched (RTL) | 4 x 16 slices (split) | 64 | 2033360 | 0.090x |
| GenDP-MT batched (RTL) | 1 x 64 (joined) | 64 | 3963680 | 0.046x |

Matched method: per-task run counters (setup excluded), chip = sum / number of arrays, as GenDP's chip = one array / 16.

| design | mode | arrays | sum of task run counters | chip cycles | vs GenDP chip (higher = faster) |
|---|---|---|---|---|---|
| GenDP (its simulator) | 16 x 4 | 16 | 2932313 | 183270 | 1.000x |
| GenDP-MT batched (RTL) | 4 x 16 slices (split) | 4 | 5650372 | 1412593 | 0.130x |
| GenDP-MT batched (RTL) | 1 x 64 (joined) | 1 | 3455588 | 3455588 | 0.053x |
