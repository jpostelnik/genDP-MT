nussinov on the batched design (/mnt/r/code/570/wt_batched), 1 context per array, 8 independent tasks per case, modes ['joined', '4x16', '8x8']. Every result checked against the golden model. Cases with a wrong result or failure: 0

Add-max operations per cycle per PE for the whole 64-PE chip (chip cycles = sum of task run counters / arrays).

| input | L2 latency | joined: chip cycles | joined: add-max/cycle/PE | 4x16: chip cycles | 4x16: add-max/cycle/PE | 8x8: chip cycles | 8x8: add-max/cycle/PE |
|---|---|---|---|---|---|---|---|
| random, n = 64 | 1 | 61716 | 0.09 | 13146 | 0.42 | 12692 | 0.43 |
| random, n = 64 | 200 | 66040 | 0.08 | 18344 | 0.30 | 22969 | 0.24 |
| random, n = 128 | 1 | 106766 | 0.41 | 43560 | 1.00 | 83319 | 0.52 |
| random, n = 128 | 200 | 111386 | 0.39 | 88178 | 0.50 | 123690 | 0.35 |
| random, n = 254 | 1 | 329192 | 1.04 | 177460 | 1.92 | 558926 | 0.61 |
| random, n = 254 | 200 | 346382 | 0.99 | 343874 | 0.99 | 614455 | 0.56 |
| random, n = 256 | 1 | 333534 | 1.05 | 181088 | 1.93 | 571877 | 0.61 |
| random, n = 256 | 200 | 350655 | 1.00 | 347925 | 1.00 | 623198 | 0.56 |
| tRNA_76 (real RNA), n = 76 | 1 | 69927 | 0.13 | 18018 | 0.51 | 20225 | 0.45 |
| tRNA_76 (real RNA), n = 76 | 200 | 74375 | 0.12 | 29748 | 0.31 | 37860 | 0.24 |
| 5S_rRNA_120 (real RNA), n = 120 | 1 | 101025 | 0.36 | 39244 | 0.92 | 69772 | 0.52 |
| 5S_rRNA_120 (real RNA), n = 120 | 200 | 105429 | 0.34 | 79005 | 0.46 | 108786 | 0.33 |
| RNaseP_bact_a_350 (real RNA), n = 350 | 1 | 623299 | 1.43 | 490713 | 1.82 | 1393337 | 0.64 |
| RNaseP_bact_a_350 (real RNA), n = 350 | 200 | 653331 | 1.37 | 709163 | 1.26 | 1459881 | 0.61 |
