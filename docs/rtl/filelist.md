# filelist.f

The compile order for Verilator, used by the `Makefile` and by `make lint`. One file per line, paths
relative to `rtl/`.

`gmt_pkg.sv` comes first because every other file imports it. Leaf modules come before their parents.
Verilator would accept other orders, but this order works in any tool.

`tb/synth.ys` lists files itself, since Yosys needs a `read_verilog` per file, and `tb/l1/run.sh` lists
the L1's files for its bench. A new RTL file must go in each place that compiles it.
