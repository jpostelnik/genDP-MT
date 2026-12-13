# Validation models

These are the models behind `spec/spec.md`. They produced the numbers marked "modelled" there and
the checks in its Section 17. They are design checks, not the RTL or the ISS from Section 13.4.

Run everything:

```bash
spec/models/run_all.sh
```

It needs a C compiler and a Python with NumPy. If it picks the wrong interpreter, set `PYTHON`:

```bash
PYTHON=/opt/homebrew/bin/python3.11 spec/models/run_all.sh
```

| File | What it does | Spec section |
|---|---|---|
| `spec_iss.py` | Executes the Nussinov and Policy Evaluation listings literally, bundle by bundle | 11.5, 11.6 |
| `nussinov_strip.py` | Strip mapping model; two independent golden recurrences | 2.2, 11.5 |
| `nuss_variants.py` | I32 and F16 Nussinov variants | 11.5 |
| `nuss_timing.c` | Cycle-level model of the elastic chain | 12.1 |
| `nuss_cache.c` | Same, reading through L1 with tags, prefetch, and L2 latency | 12.1 |
| `l1_ordering.py` | Randomized L1 ordering test against a shadow memory, with negative controls | 8.5 |
| `l1_contention.py` | Bank conflicts, and interference between contexts sharing L1 | 12.2, 12.3 |
| `sched_live.py` | Exhaustive scheduler liveness and starvation, with negative controls | 9.4 |
| `pe_numerics.py` | Precision modes for Policy Evaluation; library used by the files below | 4.6 |
| `floors.py` | Precision floors, stopping error, FP16 overflow | 2.3, 4.6 |
| `floors_spec.py` | Same floors in the normative summation order | 4.6 |
| `pe_vectors.py` | Gridworld vectors and sweep cost | 12.2, 14.2 |
| `vectors.py` | Nussinov vectors and the column store formula | 11.5, 14.2 |
| `validate_spec.py` | Structural checks: bit fields, opcodes, references, ASCII | 17.1 |
| `check_mermaid.mjs` | Parses the Mermaid diagrams | 17.1 |

`check_mermaid.mjs` is not part of `run_all.sh`, because it needs npm packages. To run it, work in a
temporary directory so that `node_modules` stays out of this repo:

```bash
d=$(mktemp -d) && cp spec/models/check_mermaid.mjs "$d" && (cd "$d" && npm i mermaid@10.9.1 jsdom@24.1.3 && node check_mermaid.mjs "$OLDPWD/spec/spec.md")
```

Limits:

- `spec_iss.py` runs the listings as a functional model. It does not model cycles, hazards, or
  context switches.
- `sched_live.py` and `l1_ordering.py` are abstract models, not the cycle-level design.
- `nuss_cache.c` treats writes as no-allocate and does not model their traffic.
- `nuss_timing.c` takes `T_TAIL` as an input; the value is an estimate until RTL exists.
- The four GenDP kernels are not modelled here.
