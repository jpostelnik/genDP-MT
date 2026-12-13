GenDP's PairHMM (1024 pairs) on the batched design (GMT_ROOT /mnt/r/code/570/wt_batched), N_CTX = 1, L2 latency 200. 128 groups of at most 8 tasks. Every result checked against GenDP's golden output. Groups with a wrong result or failure: 0

| design | mode | PEs | cycles | vs GenDP chip (higher = faster) |
|---|---|---|---|---|
| GenDP (its simulator) | one 4-PE array | 4 | 24827172 | 0.062x |
| GenDP (its simulator) | chip: perfect split over 16 arrays | 64 | 1551698 | 1.000x |
| GenDP-MT batched (RTL) | 8 x 8 slices (split) | 64 | 6336050 | 0.245x |
