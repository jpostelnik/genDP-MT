| N_PE | L2 lat | n | config | cycles | add-max/cycle/PE | result vs reference |
|---|---|---|---|---|---|---|
| 4 | 1 | 64 | 1 row/PE (I32, 2 ctx) | 27786 | 0.39 | exact |
| 4 | 1 | 128 | 1 row/PE (I32, 2 ctx) | 144722 | 0.60 | exact |
| 4 | 1 | 254 | 1 row/PE (I32, 2 ctx) | 909135 | 0.75 | not read back |
| 4 | 200 | 64 | 1 row/PE (I32, 2 ctx) | 30996 | 0.35 | exact |
| 4 | 200 | 128 | 1 row/PE (I32, 2 ctx) | 151033 | 0.58 | exact |
| 4 | 200 | 254 | 1 row/PE (I32, 2 ctx) | 2349244 | 0.29 | not read back |
| 16 | 1 | 64 | 1 row/PE (I32, 2 ctx) | 10202 | 0.27 | exact |
| 16 | 1 | 128 | 1 row/PE (I32, 2 ctx) | 44020 | 0.50 | exact |
| 16 | 1 | 254 | 1 row/PE (I32, 2 ctx) | 243988 | 0.70 | not read back |
| 16 | 200 | 64 | 1 row/PE (I32, 2 ctx) | 11460 | 0.24 | exact |
| 16 | 200 | 128 | 1 row/PE (I32, 2 ctx) | 46219 | 0.47 | exact |
| 16 | 200 | 254 | 1 row/PE (I32, 2 ctx) | 248130 | 0.69 | not read back |
| 64 | 1 | 64 | 1 row/PE (I32, 2 ctx) | 6788 | 0.10 | exact |
| 64 | 1 | 128 | 1 row/PE (I32, 2 ctx) | 21518 | 0.25 | exact |
| 64 | 1 | 254 | 1 row/PE (I32, 2 ctx) | 88501 | 0.48 | not read back |
| 64 | 200 | 64 | 1 row/PE (I32, 2 ctx) | 7412 | 0.09 | exact |
| 64 | 200 | 128 | 1 row/PE (I32, 2 ctx) | 22319 | 0.24 | exact |
| 64 | 200 | 254 | 1 row/PE (I32, 2 ctx) | 89721 | 0.48 | not read back |
