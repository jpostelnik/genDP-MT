| problem | CPU threads | float32 ns/sweep | fixed32 ns/sweep | reference check |
|---|---|---|---|---|
| 256 states, 4 nonzeros/row | 1 | 557 | 929 | OK (float sum V 1244.867 vs 1244.867; fixed 1244.372314 vs 1244.372314) |
| 256 states, 4 nonzeros/row | 4 | 450 | 505 | OK (float sum V 1244.867 vs 1244.867; fixed 1244.372314 vs 1244.372314) |
| 256 states, 4 nonzeros/row | 16 | 891 | 1039 | OK (float sum V 1244.867 vs 1244.867; fixed 1244.372314 vs 1244.372314) |
| 256 states, 4 nonzeros/row | 32 | 1448 | 1468 | OK (float sum V 1244.867 vs 1244.867; fixed 1244.372314 vs 1244.372314) |
| 512 states, 4 nonzeros/row | 1 | 894 | 1640 | OK (float sum V 2494.495 vs 2494.496; fixed 2493.503113 vs 2493.503113) |
| 512 states, 4 nonzeros/row | 4 | 539 | 752 | OK (float sum V 2494.495 vs 2494.496; fixed 2493.503113 vs 2493.503113) |
| 512 states, 4 nonzeros/row | 16 | 1013 | 1124 | OK (float sum V 2494.495 vs 2494.496; fixed 2493.503113 vs 2493.503113) |
| 512 states, 4 nonzeros/row | 32 | 1650 | 1729 | OK (float sum V 2494.495 vs 2494.496; fixed 2493.503113 vs 2493.503113) |
| 1024 states, 4 nonzeros/row | 1 | 1574 | 3086 | OK (float sum V 5042.187 vs 5042.189; fixed 5040.188797 vs 5040.188797) |
| 1024 states, 4 nonzeros/row | 4 | 851 | 1258 | OK (float sum V 5042.187 vs 5042.189; fixed 5040.188797 vs 5040.188797) |
| 1024 states, 4 nonzeros/row | 16 | 1417 | 1453 | OK (float sum V 5042.187 vs 5042.189; fixed 5040.188797 vs 5040.188797) |
| 1024 states, 4 nonzeros/row | 32 | 2236 | 2013 | OK (float sum V 5042.187 vs 5042.189; fixed 5040.188797 vs 5040.188797) |
| 1024 states, 8 nonzeros/row | 1 | 2643 | 5038 | OK (float sum V 5154.312 vs 5154.313; fixed 5149.131744 vs 5149.131744) |
| 1024 states, 8 nonzeros/row | 4 | 1099 | 1752 | OK (float sum V 5154.312 vs 5154.313; fixed 5149.131744 vs 5149.131744) |
| 1024 states, 8 nonzeros/row | 16 | 1357 | 1620 | OK (float sum V 5154.312 vs 5154.313; fixed 5149.131744 vs 5149.131744) |
| 1024 states, 8 nonzeros/row | 32 | 2134 | 2187 | OK (float sum V 5154.312 vs 5154.313; fixed 5149.131744 vs 5149.131744) |

Best CPU time vs accelerators (ns per sweep; accelerators at an assumed 2 GHz):

| problem | CPU best float32 | CPU best fixed32 | GenDP-MT 64 PEs (F16 / I32 as measured) | GenDP chip lower bound |
|---|---|---|---|---|
| 256 states, 4 nonzeros/row | 450 | 505 | F16 232 | 168 |
| 512 states, 4 nonzeros/row | 539 | 752 | I32 584 | 336 |
| 1024 states, 4 nonzeros/row | 851 | 1258 | F16 602 | n/a (does not fit) |
| 1024 states, 8 nonzeros/row | 1099 | 1620 | F16 618 | n/a (does not fit) |
