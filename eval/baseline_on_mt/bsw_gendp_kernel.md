First 2048 pairs of GenDP BSW data, GenDP-MT running a kernel that computes GenDP's BSW (score and gscore checked against GenDP's golden file, fields 0 and 4, as GenDP's own check does). L2 latency 200. Tasks with a wrong result or failure: 0

| design | PEs | pairs | cells (no padding) | cycles (one array, tasks in sequence) | cells/cycle/PE | cycles/pair |
|---|---|---|---|---|---|---|
| GenDP (its simulator) | 4 (one array) | 2048 | 2634223 | 2932313 | 0.225 | 1432 |
| GenDP-MT (RTL, GenDP's BSW) | 4 | 2048 | 5183717 | 13074060 | 0.099 | 6384 |
| GenDP-MT (RTL, GenDP's BSW) | 16 | 2048 | 5183717 | 4917894 | 0.066 | 2401 |
| GenDP-MT (RTL, GenDP's BSW) | 64 | 2048 | 5183717 | 3232007 | 0.025 | 1578 |

Whole chip, same 2048 pairs: GenDP = 16 arrays in parallel -> ~183270 cycles; GenDP-MT 64 PEs = one array -> 3232007 cycles.
