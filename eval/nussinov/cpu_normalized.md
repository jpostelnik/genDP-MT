Assumptions: clock 2.0 GHz for both accelerators; plain GenDP = 16 arrays x 4 PEs, one fold per array, 5.4 mm2 at 28 nm = 0.692 mm2 7nm-scaled (/7.8, GenDP's factor); CPU = 16 Zen 3 cores, 161.4 mm2 (2 CCDs, I/O die excluded); GenDP-MT = 16 PEs, area unknown.
Gops/s = billions of add-max steps per second. CPU numbers are measured; accelerator numbers are cycles x clock.

| RNA | n | CPU 1 core | CPU 16 threads, 1 fold | CPU 16 cores, 16 folds | GenDP chip (estimate) | GenDP-MT 16 PEs as 4x4 | GenDP-MT 16 PEs as 1x16 | CPU Gops/s/mm2 | GenDP Gops/s/mm2 (estimate) | ratio |
|---|---|---|---|---|---|---|---|---|---|---|
| tRNA_76 | 76 | 5.6 | 1.3 | 70.3 | 41.7 | 36.5 | 18.9 | 0.44 | 60.3 | 138x |
| 5S_rRNA_120 | 120 | 4.6 | 1.6 | 62.1 | 49.3 | 57.0 | 35.8 | 0.38 | 71.2 | 185x |
| RNaseP_bact_a_350 | 350 | 7.0 | 6.3 | 86.6 | 58.8 | 93.4 | 83.5 | 0.54 | 84.9 | 158x |
| SSU_rRNA_bacteria_1499 | 1499 | 7.8 | 35.0 | 106.0 | – | – | – | 0.66 | – | – |

Notes: '–' = not run (GenDP estimate limited to n <= 500; GenDP-MT can't take n > 1022).
CPU single-fold times at n = 76-120 are 13-74 us (best of 20), so the small-n CPU numbers are noisy.
Splitting ONE short fold across 16 threads is slower than 1 thread (sync per anti-diagonal); batching independent folds is the fair CPU mode.
