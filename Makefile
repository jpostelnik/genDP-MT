# GenDP-MT build. make sim PE=4 CTX=2 builds build/pe4c2/Vgmt_top.
PE ?= 4
CTX ?= 2
# VAR names a build of other parameters, DEFS holds them: make sim VAR=w8 DEFS=-DGMT_L1_WAYS=8
VAR ?=
DEFS ?=
COVERAGE ?= 0
# Parallel C++ compile jobs. Lower it on machines short of memory: BUILD_JOBS=2
BUILD_JOBS ?= 8
BUILD = build/pe$(PE)c$(CTX)$(if $(TRACE),t)$(if $(filter 1,$(COVERAGE)),cov)$(VAR)
COVFLAGS = $(if $(filter 1,$(COVERAGE)),--coverage-line,)
# -O2 in CFLAGS also reaches Verilator's run-once setup code, which coverage fills with one huge
# function of counter registrations that clang takes tens of minutes to optimize. Coverage builds
# give -O2 to the per-cycle code only (OPT_FAST) and leave setup code unoptimized (OPT_SLOW).
CXXOPT = $(if $(filter 1,$(COVERAGE)),,-O2)
COVMAKE = $(if $(filter 1,$(COVERAGE)),-MAKEFLAGS OPT_FAST=-O2,)
RTL := $(addprefix rtl/,$(shell cat rtl/filelist.f))
TRACE ?=
VFLAGS = --cc --exe --build -j $(BUILD_JOBS) -O3 $(TRACE) $(COVFLAGS) --assert -DGMT_ASSERT --x-assign unique --x-initial unique -DGMT_N_PE=$(PE) -DGMT_N_CTX=$(CTX) $(DEFS) \
  -Wno-fatal -Wno-lint -Wno-style -Wno-UNOPTFLAT -Wno-IMPORTSTAR --top-module gmt_top
.PHONY: sim lint synth clean
sim: $(BUILD)/Vgmt_top
$(BUILD)/Vgmt_top: $(RTL) tb/tb_top.cpp
	mkdir -p $(BUILD)
	verilator $(VFLAGS) $(COVMAKE) --Mdir $(BUILD) $(RTL) tb/tb_top.cpp -CFLAGS "$(CXXOPT) -std=c++17" > $(BUILD)/build.log 2>&1 || { tail -20 $(BUILD)/build.log; exit 1; }
lint:
	cd rtl && verilator --lint-only -Wall --top-module gmt_top gmt_lint.vlt -f filelist.f
	cd rtl && verilator --lint-only -Wall -DGMT_N_PE=4 --top-module gmt_top gmt_lint.vlt -f filelist.f
synth:
	mkdir -p build
	yosys -q -l build/yosys.log tb/synth.ys
clean:
	rm -rf build
