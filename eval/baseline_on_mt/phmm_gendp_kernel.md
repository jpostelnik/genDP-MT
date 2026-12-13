First 1024 pairs of GenDP PairHMM data, GenDP-MT running a kernel that computes GenDP's PairHMM (result checked against GenDP's golden output, exact match, as GenDP's own check does). L2 latency 200. Pairs with a wrong result or failure: 0

| design | PEs | pairs | cells | cycles (one array, pairs in sequence) | cells/cycle/PE | cycles/pair |
|---|---|---|---|---|---|---|
| GenDP (its simulator) | 4 (one array) | 1024 | 9062560 | 24827172 | 0.091 | 24245 |
| GenDP-MT (RTL, GenDP's PairHMM) | 4 | 1024 | 8843524 | 66302960 | 0.033 | 64749 |
| GenDP-MT (RTL, GenDP's PairHMM) | 16 | 1024 | 8843524 | 19784872 | 0.028 | 19321 |
| GenDP-MT (RTL, GenDP's PairHMM) | 64 | 1024 | 8843524 | 9402324 | 0.015 | 9182 |

Whole chip, same 1024 pairs: GenDP = 16 arrays in parallel -> ~1551698 cycles; GenDP-MT 64 PEs = one array -> 9402324 cycles.
