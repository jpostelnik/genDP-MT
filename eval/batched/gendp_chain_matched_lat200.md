GenDP's Chain (20 reads, 10000 anchors (first20x500)) on the batched design (GMT_ROOT /mnt/r/code/570/wt_batched), N_CTX = 1, L2 latency 200. 3 groups of at most 8 tasks. Every result checked against GenDP's golden output. Groups with a wrong result or failure: 0

| design | mode | PEs | cycles | vs GenDP chip (higher = faster) |
|---|---|---|---|---|
| GenDP (its simulator) | one 4-PE array | 4 | 166100 | 1.000x |
| GenDP (its simulator) | chip: one 64-PE array (GenDP runs Chain on all 64 PEs) | 64 | 166100 | 1.000x |
| GenDP-MT batched (RTL) | 4 x 16 slices (split) | 64 | 904540 | 0.184x |
| GenDP-MT batched (RTL) | 1 x 64 (joined) | 64 | 4899230 | 0.034x |

Matched method: per-task run counters (setup excluded), chip = sum / number of arrays, as GenDP's chip = one array / 16.

| design | mode | arrays | sum of task run counters | chip cycles | vs GenDP chip (higher = faster) |
|---|---|---|---|---|---|
| GenDP (its simulator) | 1 x 64 | 1 | 166100 | 166100 | 1.000x |
| GenDP-MT batched (RTL) | 4 x 16 slices (split) | 4 | 3557580 | 889395 | 0.187x |
| GenDP-MT batched (RTL) | 1 x 64 (joined) | 1 | 4888796 | 4888796 | 0.034x |
