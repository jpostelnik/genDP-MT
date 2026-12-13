GenDP's POA (23 alignments in 4 dependent chains) on the batched design (GMT_ROOT /mnt/r/code/570/wt_batched), N_CTX = 1, L2 latency 200. 6 groups of at most 8 tasks. Every result checked against GenDP's golden output. Groups with a wrong result or failure: 0

| design | mode | PEs | cycles | vs GenDP chip (higher = faster) |
|---|---|---|---|---|
| GenDP (its simulator) | one 4-PE array | 4 | 82357164 | 0.271x |
| GenDP (its simulator) | chip: 4 dependent chains on 4 arrays, same barrier rule (without the barrier: 22296008) | 64 | 22296008 | 1.000x |
| GenDP-MT batched (RTL) | 4 x 16 slices (split) | 64 | 10265640 | 2.172x |
| GenDP-MT batched (RTL) | 1 x 64 (joined) | 64 | 9965900 | 2.237x |

Matched method: per-task run counters (setup excluded), chip = sum / number of arrays, as GenDP's chip = one array / 16.

| design | mode | arrays | sum of task run counters | chip cycles | vs GenDP chip (higher = faster) |
|---|---|---|---|---|---|
| GenDP (its simulator) | 16 x 4 | 16 | 82357164 | 5147323 | 1.000x |
| GenDP-MT batched (RTL) | 4 x 16 slices (split) | 4 | 38183111 | 9545778 | 0.539x |
| GenDP-MT batched (RTL) | 1 x 64 (joined) | 1 | 9923249 | 9923249 | 0.519x |

POA if only these 4 dependent tasks exist: chip time = the longest task (each task's alignments in order, one array each).

| design | mode | chip cycles (longest task) | vs GenDP (higher = faster) |
|---|---|---|---|
| GenDP (its simulator) | 4 of 16 arrays | 22296008 | 1.000x |
| GenDP-MT batched (RTL) | 4 x 16 slices (split), one task per array | 10223846 | 2.181x |
| GenDP-MT batched (RTL) | 1 x 64 (joined), all tasks on one array, in sequence | 9923249 | 2.247x |
