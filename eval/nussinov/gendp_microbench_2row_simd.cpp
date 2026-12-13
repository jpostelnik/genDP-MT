// TWO ROWS PER PE + 8-BIT SIMD (4 independent RNAs per word, one per lane; GenDP's BSW-style batching).
// Same schedule as gendp_microbench_2row.cpp, simd = 1: each add-max instruction does 4 lanes -> 8 add-max per 3 cycles.
// Lanes never exchange data (GenDP's 8-bit ALU has no cross-lane ops), so each lane is a separate RNA. Signed 8-bit: n <= 255.
// Base variant header follows.
// TWO-ROWS-PER-PE VARIANT of gendp_microbench.cpp (32-bit). Each stream word w_k serves two rows held by the PE:
//   accA = max(accA, a_k + w_k)  on CU0   and   accB = max(accB, b_k + w_k)  on CU1, and w_k is forwarded.
// Per word: 3 moves into the RF (w_k from the in-port, a_k and b_k from the SPM) at 1 RF write per cycle -> 3 cycles
// per word for 2 add-max = 1.5 cycles per add-max (vs 2 with one row per PE). Rows a, b interleaved in the SPM
// (SPM[2k] = a_k, SPM[2k+1] = b_k), so K <= 256 (2K words <= 512-word SPM; i.e. RNAs with n <= 256).
// Schedule, period 12 cycles = 4 words:
//   slot0: c0 W0<-in  c1 A0<-SPM  c2 B0<-SPM  c3 W1<-in ... c9 W3<-in  c10 A3<-SPM  c11 bne
//   slot1: c11 B3<-SPM  c0 out<-W3(prev)  c1 out<-W0  c2 setPC 0  c4 out<-W1  c7 out<-W2  c10 bne
//   compute (from setPC): c3 word0 (CU0 A, CU1 B), c6 word1, c9 word2, c0(next) word3, then halt.
// Main controller pushes one word every 3 cycles. Original header follows.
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
enum { ACCA = 1, W0 = 2, A0 = 6, B0 = 10, ACCB = 14, JUNK = 31 };

int main(int argc, char** argv) {
    int K = argc > 1 ? atoi(argv[1]) : 64;          // stream words, multiple of 4, <= 256 (2 rows in a 512-word SPM)
    int seed = argc > 2 ? atoi(argv[2]) : 1;
    bool conflict = argc > 3;                         // negative control: 2nd RF write in a cycle
    if (K % 4 || K < 8 || K > 255) { fprintf(stderr, "K must be a multiple of 4 in [8, 252]\n"); return 1; }
    std::mt19937 rng(seed);
    std::vector<int> w(K), a(K), b(K);
    int8_t wl[256][4], al[256][4], bl[256][4];
    auto pack = [](int8_t* v) { uint32_t u = 0; for (int l = 3; l >= 0; l--) u = (u << 8) | (uint8_t)v[l]; return (int)u; };
    int wantA_l[4], wantB_l[4];
    for (int k = 0; k < K; k++) for (int l = 0; l < 4; l++) { wl[k][l] = (int8_t)(rng() % 40); al[k][l] = (int8_t)(rng() % 40); bl[k][l] = (int8_t)(rng() % 40); }
    for (int l = 0; l < 4; l++) {   // a unique maximum per lane and row, at a random word: a mis-paired word would change it
        int ka = (int)(rng() % K), kb = (int)(rng() % K);
        al[ka][l] = (int8_t)(80 + l); bl[kb][l] = (int8_t)(70 + l);
        wantA_l[l] = -128; wantB_l[l] = -128;
        for (int k = 0; k < K; k++) { wantA_l[l] = std::max(wantA_l[l], al[k][l] + wl[k][l]); wantB_l[l] = std::max(wantB_l[l], bl[k][l] + wl[k][l]); }
    }
    for (int k = 0; k < K; k++) { wl[k][0] = (int8_t)(k % 40); wl[k][3] = (int8_t)(k / 40); }   // unique words for the forwarding check
    for (int l = 0; l < 4; l++) { wantA_l[l] = -128; wantB_l[l] = -128;
        for (int k = 0; k < K; k++) { wantA_l[l] = std::max(wantA_l[l], al[k][l] + wl[k][l]); wantB_l[l] = std::max(wantB_l[l], bl[k][l] + wl[k][l]); } }
    for (int k = 0; k < K; k++) { w[k] = pack(wl[k]); a[k] = pack(al[k]); b[k] = pack(bl[k]); }

    pe_array* A = new pe_array(1024, 1024);
    A->buffer_reset(A->main_addressing_register, MAIN_ADDR_REGISTER_NUM);
    A->main_PC = 0;
    for (int i = 0; i < 4; i++) A->pe_unit[i]->reset();
    for (int k = 0; k < K; k++) A->input_buffer[k] = w[k];

    // main controller: one word every 3 cycles
    std::vector<u64> M;
    for (int k = 0; k < 4; k++) { M.push_back(mv(OUT_PORT, 0, IN_BUF, 0, 1, 1)); M.push_back(none()); M.push_back(k < 3 ? none() : bne_gr(1, 2, -11)); }
    for (int k = 0; k < 36; k++) M.push_back(none());
    M.push_back(haltc());
    A->main_addressing_register[2] = K;
    for (size_t i = 0; i < M.size(); i++) { u64 d[2] = {none(), M[i]}; A->main_instruction_buffer_write_from_ddr(i, d); }

    pe* P = A->pe_unit[0];
    std::vector<u64> s0;
    for (int k = 0; k < 4; k++) {
        s0.push_back(mv(REG, W0 + k, IN_PORT, 0));
        s0.push_back(mv(REG, A0 + k, SPMP, 0, 1, 1));
        if (k < 3) s0.push_back(mv(REG, B0 + k, SPMP, 0, 1, 1));
    }
    s0.push_back(bne_gr(1, 3, -11));
    s0.push_back(haltc());
    std::vector<u64> s1 = {
        // prologue c0..c10
        mv(OUT_PORT, 0, REG, W0 + 3), mv(OUT_PORT, 0, REG, W0 + 0), setpc(0), conflict ? mv(REG, JUNK, SPMP, 0) : none(),
        mv(OUT_PORT, 0, REG, W0 + 1), none(), none(), mv(OUT_PORT, 0, REG, W0 + 2), none(), none(), none(),
        // loop body c11, c0..c10
        mv(REG, B0 + 3, SPMP, 0, 1, 1),
        mv(OUT_PORT, 0, REG, W0 + 3), mv(OUT_PORT, 0, REG, W0 + 0), setpc(0), none(),
        mv(OUT_PORT, 0, REG, W0 + 1), none(), none(), mv(OUT_PORT, 0, REG, W0 + 2), none(), none(), bne_gr(1, 3, -11),
        haltc()};
    for (size_t i = 0; i < std::max(s0.size(), s1.size()); i++) {
        u64 d[2] = {i < s0.size() ? s0[i] : haltc(), i < s1.size() ? s1[i] : haltc()};
        P->ctrl_instr_load_from_ddr(i, d);
    }
    P->addr_regfile_unit->buffer[3] = 2 * K;
    { int8_t lo[4] = {-128, -128, -128, -128}; for (int i = 0; i < SPM_ADDR_NUM; i++) P->SPM_unit->buffer[i] = pack(lo); }    // beyond the rows: harmless if read
    for (int k = 0; k < K; k++) { P->SPM_unit->buffer[2 * k] = a[k]; P->SPM_unit->buffer[2 * k + 1] = b[k]; }

    auto mA = [&](int k) { return comp(COPY, ADDITION, MAXIMUM, ACCA, 0, 0, 0, A0 + k, W0 + k, ACCA); };
    auto mB = [&](int k) { return comp(COPY, ADDITION, MAXIMUM, ACCB, 0, 0, 0, B0 + k, W0 + k, ACCB); };
    u64 nop = comp(INVALID, INVALID, INVALID, 0, 0, 0, 0, 0, 0, JUNK);
    u64 hlt = comp(HALT, INVALID, INVALID, 0, 0, 0, 0, 0, 0, JUNK);
    // compute block: index 0 at c3 (word 0), 3 (word 1), 6 (word 2), 9 (word 3), 10 halt
    std::vector<std::pair<u64, u64>> cb(11, {nop, nop});
    for (int k = 0; k < 4; k++) cb[3 * k] = {mA(k), mB(k)};
    cb[10] = {hlt, nop};
    for (int i = 0; i < COMP_INSTR_BUFFER_GROUP_NUM; i++) {
        P->comp_instr_buffer_unit->buffer[i][0] = i < (int)cb.size() ? cb[i].first : hlt;
        P->comp_instr_buffer_unit->buffer[i][1] = i < (int)cb.size() ? cb[i].second : nop;
    }
    P->comp_PC = cb.size() - 1;
    { int8_t lo[4] = {-128, -128, -128, -128}; int ad[3] = {0, 0, ACCA}, d[3] = {0, 0, pack(lo)}; P->regfile_unit->write(ad, d, 2); }
    { int8_t lo[4] = {-128, -128, -128, -128}; int ad[3] = {0, 0, ACCB}, d[3] = {0, 0, pack(lo)}; P->regfile_unit->write(ad, d, 2); }

    for (int j = 1; j < 4; j++) {
        u64 d[2] = {haltc(), haltc()};
        A->pe_unit[j]->ctrl_instr_load_from_ddr(0, d);
        for (int i = 0; i < COMP_INSTR_BUFFER_GROUP_NUM; i++) {
            A->pe_unit[j]->comp_instr_buffer_unit->buffer[i][0] = hlt;
            A->pe_unit[j]->comp_instr_buffer_unit->buffer[i][1] = nop;
        }
        A->pe_unit[j]->comp_PC = 0;
    }

    std::vector<int> outs;
    int cycles = 0;
    fflush(stdout);
    FILE* saved = stdout; stdout = fopen("/dev/null", "w");
    while (true) {
        int pc_before = A->main_PC;
        A->run(1, 1, PE_4_SETTING, MAIN_INSTRUCTION_1);   // simd = 1
        cycles++;
        outs.push_back(P->store_data);
        if (A->main_PC == pc_before && pc_before == (int)M.size() - 1) break;
        if (cycles > 100000) break;
    }
    fclose(stdout); stdout = saved;

    int ra[13] = {ACCA, ACCB}, rd[13];
    P->regfile_unit->read(ra, rd);
    std::vector<int> seq;
    for (int v : outs) if (seq.empty() || seq.back() != v) seq.push_back(v);
    size_t pos = 0; int found = 0;
    for (int k = 0; k < K; k++) {
        while (pos < seq.size() && seq[pos] != w[k]) pos++;
        if (pos < seq.size()) { found++; pos++; }
    }
    int8_t ga[4], gb[4]; memcpy(ga, &rd[0], 4); memcpy(gb, &rd[1], 4);
    bool ok = found == K;
    for (int l = 0; l < 4; l++) ok = ok && ga[l] == wantA_l[l] && gb[l] == wantB_l[l];
    printf("K=%d words  total_cycles=%d  A=[%d %d %d %d] want [%d %d %d %d]  B=[%d %d %d %d] want [%d %d %d %d] %s  forwarded_in_order=%d/%d  add-max done=%d\n",
           K, cycles, ga[0], ga[1], ga[2], ga[3], wantA_l[0], wantA_l[1], wantA_l[2], wantA_l[3], gb[0], gb[1], gb[2], gb[3],
           wantB_l[0], wantB_l[1], wantB_l[2], wantB_l[3], ok ? "OK" : "WRONG", found, K, 8 * K);
    return ok ? 0 : 1;
}
