GenDP's POA (23 alignments in 4 dependent chains) on the batched design (GMT_ROOT /mnt/r/code/570/wt_batched), N_CTX = 1, L2 latency 200. 6 groups of at most 8 tasks. Every result checked against GenDP's golden output. Groups with a wrong result or failure: 0

| design | mode | PEs | cycles | vs GenDP chip (higher = faster) |
|---|---|---|---|---|
| GenDP (its simulator) | one 4-PE array | 4 | 82357164 | 0.271x |
| GenDP (its simulator) | chip: 4 dependent chains on 4 arrays, same barrier rule (without the barrier: 22296008) | 64 | 22296008 | 1.000x |
| GenDP-MT batched (RTL) | 4 x 16 slices (split) | 64 | 10265640 | 2.172x |
| GenDP-MT batched (RTL) | 1 x 64 (joined) | 64 | 9965900 | 2.237x |
