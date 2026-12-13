## N_PE=16
## policy

Policy Evaluation, cycles per sweep in steady state at N_PE = 16: the difference between 8 and 4 sweeps, so the cold first sweep drops out. Results stay golden-exact.

| Format | States | D | Cycles per sweep | Spec model | Ratio | Nonzeros per cycle |
|---|---|---|---|---|---|---|
| F16 | 256 | 4 | 437 | 352 | 1.24x | 2.3 |
| F16 | 1024 | 4 | 1583 | 1168 | 1.36x | 2.6 |
| F16 | 1024 | 8 | 1850 | 1424 | 1.30x | 4.4 |
| I32 | 512 | 4 | 1401 | 912 | 1.54x | 1.5 |

<!-- 11 s -->


## N_PE=4
## policy

Policy Evaluation, cycles per sweep in steady state at N_PE = 4: the difference between 8 and 4 sweeps, so the cold first sweep drops out. Results stay golden-exact.

| Format | States | D | Cycles per sweep | Spec model | Ratio | Nonzeros per cycle |
|---|---|---|---|---|---|---|
| F16 | 256 | 4 | 765 | 748 | 1.02x | 1.3 |
| F16 | 1024 | 4 | 2877 | 2860 | 1.01x | 1.4 |
| F16 | 1024 | 8 | 3901 | 3884 | 1.00x | 2.1 |
| I32 | 512 | 4 | 2101 | 1836 | 1.14x | 1.0 |

<!-- 3 s -->


## N_PE=64
## policy

Policy Evaluation, cycles per sweep in steady state at N_PE = 64: the difference between 8 and 4 sweeps, so the cold first sweep drops out. Results stay golden-exact.

| Format | States | D | Cycles per sweep | Spec model | Ratio | Nonzeros per cycle |
|---|---|---|---|---|---|---|
| F16 | 256 | 4 | 465 | 388 | 1.20x | 2.2 |
| F16 | 1024 | 4 | 1203 | 880 | 1.37x | 3.4 |
| F16 | 1024 | 8 | 1236 | 944 | 1.31x | 6.6 |
| I32 | 512 | 4 | 1167 | 816 | 1.43x | 1.8 |

<!-- 41 s -->

