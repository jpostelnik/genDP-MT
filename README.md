# GenDP-MT

SystemVerilog accelerator built from `spec/spec.md`: one array of PEs, two hardware contexts, an L1
cache over AXI4, in Int8 (four lanes per word), Int16, Int32, and Float16. No reference program uses
Int8 yet.

Status: all six kernels (Nussinov, Policy Evaluation, BSW, PairHMM, POA, Chain) run end to end on the
RTL and match golden models bit for bit. Nussinov reaches 74.2% at n = 510 and L2 latency 200, against
the spec's modelled 74.1%. Policy Evaluation runs 1.24x to 1.54x the model's sweep time. Physical
closure (M9) was not attempted: it needs a library and sign-off flow that do not exist here.

## Layout

| Path | Contents |
|---|---|
| `rtl/` | The device, one module per file. `filelist.f` is the compile order |
| `docs/` | One page per RTL file, the [spec audit](docs/spec-audit.md), and the [evaluation](docs/evaluation.md) |
| `spec/` | The specification and the models behind it |
| `sw/gmt_asm.py` | Assembler and image packer |
| `sw/gmt_iss.py` | Instruction-set simulator, with race detection |
| `sw/golden.py` | Golden models for all six kernels |
| `sw/kernels/` | Reference programs |
| `sw/test_*.py` | Tests, listed below |
| `sw/eval.py` | Spec 14.4 measurements |
| `sw/coverage.py` | Which instructions the reference programs use |
| `tb/` | Verilator benches (system, L1 ordering, FP16, FIFOs), Icarus ALU and leaf tests, Yosys script |

## Running

Needs Verilator, Icarus, Yosys, and Python 3.11 with NumPy.

```bash
./run_all.sh quick
```

```bash
SKIP_SYNTH=1 ./run_all.sh
```

```bash
make synth
```

Full synthesis takes over an hour, so skip it unless RTL changed. `run_all.sh quick` elaborates only.

Gate-level synthesis on TSMC N22 with Cadence Genus, memory macros, blocks, and the whole chip:
[docs/synth-tsmcn22.md](docs/synth-tsmcn22.md).

```bash
/opt/homebrew/bin/python3.11 sw/eval.py all
```

Change a parameter with a define. Each variant builds in its own directory:

```bash
make sim PE=16 VAR=_w8 DEFS=-DGMT_L1_WAYS=8
```

## Results

| Check | Result |
|---|---|
| `verilator --lint-only -Wall`, 16 and 4 PEs | 0 warnings, with the waivers in `rtl/gmt_lint.vlt` |
| Yosys `synth`, 4 PEs, SRAMs as black boxes | `check -assert` clean, 1.28 million generic cells, 73 minutes |
| FP16 add, sub, mul | 103M pairs vs native binary16, 4M vs NumPy: 0 mismatches |
| ALUs, MUL, FP16 flags | 100000 vectors, 4-state, vs the ISS and exact rationals: 0 mismatches, 0 with X |
| FIFOs and skid slice | 1.7M words vs shadow queues, 0 errors |
| All kernels | Golden-exact at 4 and 16 PEs. Nussinov all 9 vectors in all 3 formats, Policy spec 14.2 gridworld |
| RTL vs ISS | Every block end, CSET, and HS or TS enqueue match on all reference programs |
| Random programs vs ISS | 5100 programs at 4 and 16 PEs, all operations, positions, and formats: 0 differences in results, memory, flags |
| Random initial state | 500 random programs and all kernels unchanged, with unreset state random |
| Parameters | Every limit in the spec 3.2 Legal column, N_PE 4 to 64, N_CTX 1 to 4 |
| Multithreading, spec 14.3 | All 66 kernel pairs equal their solo runs bit for bit, QUANTUM down to 1, random AXI |
| Switch at every bundle boundary | 1906 runs, one per boundary on 3 short programs: output unchanged |
| Thrashing competitor, QUANTUM = 1 | Every task finishes |
| Switch latency | Average 12.3, maximum 14, contract 16 |
| Fault isolation | 8 fault cases and 5 AXI error cases, neighbor task unaffected |
| L1 ordering | 0 stale reads. Removing O1, O2, O3 gives stale reads every time |
| Performance guards, 4 and 16 PEs | Nussinov at L2 latency 200: 1.07x and 1.10x. Policy at 800: 1.00x and 1.01x. Limit 1.25x |

All spec 14.4 assertions run in every system simulation (`-DGMT_ASSERT`), and a violation fails the run.

## Performance

Measured on RTL at 16 PEs. Full tables, including everything spec 14.4 asks for, are in
[docs/evaluation.md](docs/evaluation.md).

| Case | Measured | Spec model |
|---|---|---|
| Nussinov n = 510, L2 latency 200 | 465562 cycles, 74.2% | 466272 cycles, 74.1% |
| Nussinov n = 128, L2 latency 200 | 19599 cycles, 27.9% | 16288 cycles, 33.5%, assuming hits |
| Policy F16, 256 states, D = 4, per sweep | 437 cycles | 352 cycles |
| Policy F16, 1024 states, D = 8, per sweep | 1850 cycles | 1424 cycles |
| Policy I32, 512 states, D = 4, per sweep | 1401 cycles | 912 cycles |
| N_CTX = 2 against 1, three mixes, L2 latency 50 to 800 | 1.00x to 1.06x | Spec 12.3: small where prefetch works |

## Open issues

1. **Physical closure, M9.** Yosys reaches generic gates. Nothing has seen a real library, so clock
   frequency and the critical-path claims in spec 13.5 are still unknown.
2. **Policy Evaluation is 1.24x to 1.54x the model.** Results are exact. The model counts a row at
   `D + 5` cycles, and rows take longer in RTL, most of all in I32. Not investigated further.
3. **`LINK_DEPTH` looks oversized.** Nussinov keeps 74% down to 12 words, where the model expected 55%.
   Links are flops, 20 words per context per PE, so this may be a real area saving. Left at the spec's
   20 until it is checked on longer tails.
4. **N_PE = 4 is L2-bound on large Nussinov.** One bank means 64 KB of L1 and 8 MSHRs against a 261 KB
   table: 23% at n = 510. That is the configuration, not a defect.

## History worth keeping

- HS prefetch was dead until the compare on `ahead` was made signed. An element of a packed array is
  unsigned. `sw/test_perf.py` exists because of it.
- Nussinov was stuck at 65.5%, with the fixed cost per column growing as `3 * N_PE`. The L1 bank allowed
  one store per 3 cycles, and each column stores `N_PE` words. Reads need that wait, stores do not.
- Past L2 latency 400, the WCB fell into one-word bursts and stayed there, because a queued entry
  could not take stores: 12x per Policy sweep, 4x on POA, and two contexts ran slower than one.
  A cliff like that only shows in cycle counts, so `sw/test_perf.py` guards it as well.
- `make` on macOS compares whole seconds, so an edit just after a build keeps the old binary.
  `sw/rtl_run.py` compares nanoseconds and removes a stale binary.
- Yosys's SV frontend shaped the coding style: file-scope `import`, `gmt_pkg::` on types, no arrays of
  structs, no package functions, and no local struct variables in a loop. It mis-elaborates these
  silently or asserts, which `check -assert` in `tb/synth.ys` now catches.
