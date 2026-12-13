// SIMD VARIANT of gendp_microbench.cpp (same schedule, same instructions), run with GenDP's 8-bit SIMD mode on:
// every 32-bit word carries 4 packed signed 8-bit values (4 rows, one per lane), so each add-max instruction does 4.
// Question: can plain GenDP reach 4 add-max per 2 cycles per PE for Nussinov this way? Limits: signed 8-bit lanes hold
// scores up to 127 (Nussinov scores are <= n/2, so n <= 255 at most).
// Original header follows.
// Microbenchmark on GenDP's own cycle-level simulator (libsimulator.a, unmodified):
// how many cycles does ONE PE need per stream word for the Nussinov inner loop
//     acc = max(acc, row[m] + w_m)      and forward w_m to the next PE
// when it can only use GenDP's existing instructions?
//
// Why this is the question: in the strip/column-stream mapping (spec.md 11.5, AdaptiveGenDP nussinov/golden.py),
// each PE consumes a stream of column words, pairs each with a value from its own row store (SPM),
// does one add-max, and forwards the word. GenDP-MT adds "stream operands" so the compute unit can
// read the passing word directly. Plain GenDP's compute unit reads only its register file, so every
// word costs two control moves INTO the register file (in-port -> RF and SPM -> RF). GenDP's PE
// rejects two moves with the same destination in one cycle (pe.cpp, "dest position confliction"),
// so the bound is 2 cycles/word. This program checks whether 2 cycles/word is actually reachable,
// with the loop overhead, and that the result is correct.
//
// Schedule (period 8 cycles = 4 words; slot = one of the PE's two control instruction streams):
//   cycle  slot0            slot1              compute (CU0)
//   c0     W0 <- in         out <- W3(prev)    m3(prev): acc = max(acc, R3 + W3)
//   c1     R0 <- SPM[g1++]  out <- W0          halt
//   c2     W1 <- in         setPC 0            halt
//   c3     R1 <- SPM[g1++]  out <- W1          m0
//   c4     W2 <- in         nop                m1
//   c5     R2 <- SPM[g1++]  out <- W2          nop
//   c6     W3 <- in         bne (loop)         m2
//   c7     bne (loop)       R3 <- SPM[g1++]    nop
// The main controller pushes one word every 2 cycles (c0, c2, c4, c6).
//
// Test-only access: `private` is redefined to reach the PEs' SPM/register file/compute buffer, to
// preload them before cycle 1 and read the result afterwards. Nothing in the simulator is changed.
#include "sys_def.h"          // all std headers first, so the #define below only touches GenDP classes
#include <cstdint>
#include <random>
#include <algorithm>
#define private public
#include "pe_array.h"
#undef private

typedef unsigned long u64;
enum { REG = 0, GR = 1, SPMP = 2, IN_BUF = 5, IN_PORT = 7, OUT_PORT = 9 };
enum { MV = 5, BNE = 8, SET_PC = 13, NONE = 14, HALTC = 15 };

static u64 comp(int op0, int op1, int op2, int i0, int i1, int i2, int i3, int i4, int i5, int out) {
    u64 v = 0;
    int f[10] = {op0, op1, op2, i0, i1, i2, i3, i4, i5, out};
    for (int k = 0; k < 10; k++) v = (v << 5) | (u64)(f[k] & 31);
    return v;
}
static u64 dm(int dest, int src, int ib0, int ai0, int imm0, int r0, int ib1, int ai1, int imm1, int r1, int op) {
    u64 v = 0;
    v = (v << 4) | (dest & 15); v = (v << 4) | (src & 15);
    v = (v << 1) | ib0; v = (v << 1) | ai0; v = (v << 10) | (imm0 & 0x3ff); v = (v << 4) | (r0 & 15);
    v = (v << 1) | ib1; v = (v << 1) | ai1; v = (v << 10) | (imm1 & 0x3ff); v = (v << 4) | (r1 & 15);
    v = (v << 4) | (op & 15);
    return v;
}
static u64 mv(int dest, int dimm, int src, int simm, int sreg = 0, int sinc = 0) {
    return dm(dest, src, 0, 0, dimm, 0, 0, sinc, simm, sreg, MV);
}
static u64 bne_gr(int ga, int gb, int off) { return dm(0, 0, 0, 0, off, 0, 1, 0, ga, gb, BNE); }
static u64 setpc(int pc) { return dm(0, 0, 0, 0, pc, 0, 0, 0, 0, 0, SET_PC); }
static u64 none() { return dm(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, NONE); }
static u64 haltc() { return dm(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, HALTC); }

// RF registers
enum { ACC = 1, W0 = 2, R0 = 6, JUNK = 31 };

int main(int argc, char** argv) {
    int K = argc > 1 ? atoi(argv[1]) : 64;          // stream words, multiple of 4, <= 500 (SPM)
    int seed = argc > 2 ? atoi(argv[2]) : 1;
    bool conflict = argc > 3;                         // any 3rd argument: run the negative control
    if (K % 4 || K < 8 || K > 500) { fprintf(stderr, "K must be a multiple of 4 in [8, 500]\n"); return 1; }
    std::mt19937 rng(seed);
    std::vector<int> w(K), r(K);
    int8_t wl[512][4], rl[512][4];
    auto pack = [](int8_t* v) { uint32_t u = 0; for (int l = 3; l >= 0; l--) u = (u << 8) | (uint8_t)v[l]; return (int)u; };
    for (int k = 0; k < K; k++) {
        for (int l = 0; l < 4; l++) { wl[k][l] = (int8_t)(rng() % 40); rl[k][l] = (int8_t)(rng() % 40); }
        wl[k][0] = (int8_t)(k % 64); wl[k][3] = (int8_t)(k / 64);       // make every packed word unique (forwarding check)
        w[k] = pack(wl[k]); r[k] = pack(rl[k]);
    }
    for (int l = 0; l < 4; l++) rl[rng() % K][l] = (int8_t)(60 + l);   // unique per-lane maximum (60+l+63 <= 127: no 8-bit overflow) at a random word (check strength)
    for (int k = 0; k < K; k++) r[k] = pack(rl[k]);
    int want_l[4];
    for (int l = 0; l < 4; l++) { want_l[l] = -128; for (int k = 0; k < K; k++) want_l[l] = std::max(want_l[l], rl[k][l] + wl[k][l]); }

    pe_array* A = new pe_array(1024, 1024);
    A->buffer_reset(A->main_addressing_register, MAIN_ADDR_REGISTER_NUM);
    A->main_PC = 0;
    for (int i = 0; i < 4; i++) A->pe_unit[i]->reset();
    for (int k = 0; k < K; k++) A->input_buffer[k] = w[k];

    // ---- main controller: one word to PE0 every 2 cycles; gr1 = pointer, gr2 = K ----
    std::vector<u64> M;
    for (int k = 0; k < 4; k++) { M.push_back(mv(OUT_PORT, 0, IN_BUF, 0, 1, 1)); M.push_back(k < 3 ? none() : bne_gr(1, 2, -7)); }
    for (int k = 0; k < 24; k++) M.push_back(none());     // let PE0 finish the last words
    M.push_back(haltc());
    A->main_addressing_register[2] = K;
    for (size_t i = 0; i < M.size(); i++) { u64 d[2] = {none(), M[i]}; A->main_instruction_buffer_write_from_ddr(i, d); }

    // ---- PE0 ----
    pe* P = A->pe_unit[0];
    std::vector<u64> s0 = {
        mv(REG, W0 + 0, IN_PORT, 0), mv(REG, R0 + 0, SPMP, 0, 1, 1),
        mv(REG, W0 + 1, IN_PORT, 0), mv(REG, R0 + 1, SPMP, 0, 1, 1),
        mv(REG, W0 + 2, IN_PORT, 0), mv(REG, R0 + 2, SPMP, 0, 1, 1),
        mv(REG, W0 + 3, IN_PORT, 0), bne_gr(1, 3, -7),
        haltc()};
    std::vector<u64> s1 = {
        // prologue c0..c6 (first out <- W3 forwards a junk word)
        mv(OUT_PORT, 0, REG, W0 + 3), mv(OUT_PORT, 0, REG, W0 + 0), setpc(0), mv(OUT_PORT, 0, REG, W0 + 1),
        conflict ? mv(REG, JUNK, SPMP, 0) : none(),   // negative control: 2nd move into the RF in the same cycle as slot0's W2 <- in
        mv(OUT_PORT, 0, REG, W0 + 2), none(),
        // loop body c7, c0..c6
        mv(REG, R0 + 3, SPMP, 0, 1, 1),
        mv(OUT_PORT, 0, REG, W0 + 3), mv(OUT_PORT, 0, REG, W0 + 0), setpc(0), mv(OUT_PORT, 0, REG, W0 + 1),
        none(), mv(OUT_PORT, 0, REG, W0 + 2), bne_gr(1, 3, -7),
        haltc()};
    for (size_t i = 0; i < std::max(s0.size(), s1.size()); i++) {
        u64 d[2] = {i < s0.size() ? s0[i] : haltc(), i < s1.size() ? s1[i] : haltc()};
        P->ctrl_instr_load_from_ddr(i, d);
    }
    P->addr_regfile_unit->buffer[3] = K;   // gr3 = K (loop limit), gr1 = SPM pointer = 0
    for (int k = 0; k < K; k++) P->SPM_unit->buffer[k] = r[k];

    // compute block at 0: m0 m1 nop m2 nop m3 halt   (m_k: acc = max(COPY(acc), R_k + W_k))
    auto m = [&](int k) { return comp(COPY, ADDITION, MAXIMUM, ACC, 0, 0, 0, R0 + k, W0 + k, ACC); };
    u64 nop = comp(INVALID, INVALID, INVALID, 0, 0, 0, 0, 0, 0, JUNK);
    u64 hlt = comp(HALT, INVALID, INVALID, 0, 0, 0, 0, 0, 0, JUNK);
    std::vector<u64> cb = {m(0), m(1), nop, m(2), nop, m(3), hlt};
    for (int i = 0; i < COMP_INSTR_BUFFER_GROUP_NUM; i++) {
        P->comp_instr_buffer_unit->buffer[i][0] = i < (int)cb.size() ? cb[i] : hlt;
        P->comp_instr_buffer_unit->buffer[i][1] = nop;
    }
    P->comp_PC = cb.size() - 1;                     // start halted
    // initial acc = -1e6 (RF register ACC)
    { int8_t lo[4] = {-128, -128, -128, -128}; int a[3] = {0, 0, ACC}, d[3] = {0, 0, pack(lo)}; P->regfile_unit->write(a, d, 2); }

    // other PEs: halt
    for (int j = 1; j < 4; j++) {
        u64 d[2] = {haltc(), haltc()};
        A->pe_unit[j]->ctrl_instr_load_from_ddr(0, d);
        for (int i = 0; i < COMP_INSTR_BUFFER_GROUP_NUM; i++) {
            A->pe_unit[j]->comp_instr_buffer_unit->buffer[i][0] = hlt;
            A->pe_unit[j]->comp_instr_buffer_unit->buffer[i][1] = nop;
        }
        A->pe_unit[j]->comp_PC = 0;
    }

    // ---- run one cycle at a time, recording what PE0 puts on its out port ----
    std::vector<int> outs;
    int cycles = 0;
    fflush(stdout);
    FILE* saved = stdout; stdout = fopen("/dev/null", "w");   // run() prints "cycle N" every call
    while (true) {
        int pc_before = A->main_PC;
        A->run(1, 1, PE_4_SETTING, MAIN_INSTRUCTION_1);   // simd = 1: 4 x 8-bit
        cycles++;
        outs.push_back(P->store_data);
        if (A->main_PC == pc_before && pc_before == (int)M.size() - 1) break;   // main reached halt
        if (cycles > 100000) break;
    }
    fclose(stdout); stdout = saved;

    int ra[13] = {ACC}, rd[13];
    P->regfile_unit->read(ra, rd);
    int8_t gl[4]; memcpy(gl, &rd[0], 4);
    bool ok = true; for (int l = 0; l < 4; l++) ok = ok && gl[l] == want_l[l];
    // forwarded words: collapse repeats, then look for w[0..K-1] in order
    std::vector<int> seq;
    for (int v : outs) if (seq.empty() || seq.back() != v) seq.push_back(v);
    size_t pos = 0; int found = 0;
    for (int k = 0; k < K; k++) {
        while (pos < seq.size() && seq[pos] != w[k]) pos++;
        if (pos < seq.size()) { found++; pos++; }
    }
    int main_loop_cycles = 2 * K;   // main pushes one word per 2 cycles
    printf("K=%d words  total_cycles=%d  lanes acc=[%d %d %d %d] want=[%d %d %d %d] %s  forwarded_in_order=%d/%d  add-max done=%d\n",
           K, cycles, gl[0], gl[1], gl[2], gl[3], want_l[0], want_l[1], want_l[2], want_l[3], ok ? "OK" : "WRONG", found, K, 4 * K);
    printf("main pushes 1 word / 2 cycles (%d cycles for the stream); PE0 keeps up iff acc is right\n",
           main_loop_cycles);
    return (ok && found == K) ? 0 : 1;
}
