// Randomized L1 ordering test (spec 14.1): shadow memory of sequence numbers, unordered AXI, prefetch,
// invalidate. A read must return a word at least as new as the newest store accepted before the
// read was accepted. Each store writes (seq << 12) | word index.
#include "Vl1_wrap.h"
#include "verilated.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <map>
#include <random>
#include <vector>
static Vl1_wrap* d;
static std::mt19937 rng(1);
static uint64_t cyc = 0;
#ifndef NREQ
#define NREQ 6
#endif
#ifndef NBANK
#define NBANK 4
#endif
static const uint32_t MEMB = 1 << 24;
static std::vector<uint32_t> mem(MEMB / 4);
static std::vector<uint32_t> latest;      // newest accepted seq per word
static uint32_t seq = 1;
static int lat_lo = 5, lat_hi = 80;
struct Rd { int bank; uint32_t a; uint64_t t; uint32_t beats[16]; };
static std::deque<Rd> rq[NBANK];
static int rcur = -1, rbeat = 0;
struct Wr { uint32_t a; uint32_t data[16]; uint16_t strb[4]; uint64_t t; };
static std::deque<Wr> wq;
static std::deque<uint32_t> awq;
static Wr wcur; static int wbeat = 0;
static std::deque<uint64_t> bq;
static int rnd(int a, int b) { return a + rng() % (b - a + 1); }
// Requester vectors of 6-bit tags: a uint64_t up to 64 bits, a VlWide past that (12 requesters at 16 PEs).
static void put6(uint64_t& w, int r, uint32_t v) { int p = r * 6; w = (w & ~(0x3full << p)) | ((uint64_t)(v & 0x3f) << p); }
static uint32_t get6(uint64_t w, int r) { return (uint32_t)(w >> (r * 6)) & 0x3f; }
template <std::size_t N> static void put6(VlWide<N>& w, int r, uint32_t v) {
  for (int b = 0; b < 6; b++) { int p = r * 6 + b; uint32_t m = 1u << (p % 32); w[p / 32] = (w[p / 32] & ~m) | (((v >> b) & 1) ? m : 0); }
}
template <std::size_t N> static uint32_t get6(const VlWide<N>& w, int r) {
  uint32_t v = 0;
  for (int b = 0; b < 6; b++) { int p = r * 6 + b; v |= ((w[p / 32] >> (p % 32)) & 1u) << b; }
  return v;
}
static long loads = 0, stale = 0, stores = 0, pfs = 0, invals = 0, badw = 0;
struct Pend { uint32_t a; uint32_t need[4]; bool busy; };
static Pend pend[NREQ][64];
static bool want[NREQ]; static bool want_w[NREQ], want_pf[NREQ]; static uint32_t want_a[NREQ]; static int want_tag[NREQ];
// address pool: lines mapping to few sets, plus a spread
static uint32_t pick_addr() {
  int tagn = rnd(0, 11), set = rnd(0, 3), bank = rnd(0, NBANK - 1), beat = rnd(0, 3), w = rnd(0, 3);
  uint32_t line = (uint32_t)tagn * (256 * NBANK) + set * NBANK + bank;
  return line * 64 + beat * 16 + w * 4;
}
int main(int argc, char** argv) {
  long N = argc > 1 ? atol(argv[1]) : 200000;
  int seed = argc > 2 ? atoi(argv[2]) : 1;
  rng.seed(seed);
  latest.assign(MEMB / 4, 0);
  for (uint32_t i = 0; i < MEMB / 4; i++) mem[i] = i & 0xfff;
  d = new Vl1_wrap;
  if (d->n_req_o != NREQ || d->n_bank_o != NBANK) {  // constants, so they read right before any clock
    d->eval();
    if (d->n_req_o != NREQ || d->n_bank_o != NBANK) {
      printf("bench built for NREQ=%d NBANK=%d, model has %u and %u\n", NREQ, NBANK, d->n_req_o, d->n_bank_o);
      return 4;
    }
  }
  d->rst_ni = 0; d->clk_i = 0;
  auto clk = [&]() { d->clk_i = 1; d->eval(); d->clk_i = 0; d->eval(); cyc++; };
  for (int i = 0; i < 6; i++) clk();
  d->rst_ni = 1;
  long a1 = 0, a2 = 0, a3 = 0;
  long hang = 0;
  for (long t = 0; t < N + 20000; t++) {
    bool gen = t < N;
    // new requests
    uint32_t v = 0, wr = 0, pf = 0;
    for (int r = 0; r < NREQ; r++) {
      if (!want[r] && gen && rnd(0, 99) < 60) {
        int k = rnd(0, 99);
        want[r] = true; want_a[r] = pick_addr();
        want_w[r] = k < 25; want_pf[r] = k >= 90;
        if (!want_w[r] && !want_pf[r]) {
          int tg = -1;
          for (int i = 0; i < 64; i++) if (!pend[r][i].busy) { tg = i; break; }
          if (tg < 0) want[r] = false; else want_tag[r] = tg;
        }
      }
      if (want[r]) {
        v |= 1u << r; if (want_w[r]) wr |= 1u << r; if (want_pf[r]) pf |= 1u << r;
        uint32_t a = want_a[r];
        if (want_w[r]) { d->addr_i[r] = a & ~3u; d->wdata_i[r] = (seq << 12) | ((a >> 2) & 0xfff); }
        else d->addr_i[r] = want_pf[r] ? (a & ~63u) : (a & ~15u);
        put6(d->tag_i, r, want_tag[r]);
      }
    }
    d->v_i = v; d->wr_i = wr; d->pf_i = pf;
    d->inval_i = gen && rnd(0, 4999) == 0;
    if (d->inval_i) invals++;
    d->drain_i = 0;
    // AXI inputs
    uint32_t arr = 0;
    for (int b = 0; b < NBANK; b++) if (rnd(0, 3)) arr |= 1u << b;
    d->ar_ready_i = arr;
    d->aw_ready_i = rnd(0, 3) != 0;
    d->w_ready_i = rnd(0, 3) != 0;
    d->r_valid_i = 0; d->r_last_i = 0;
    if (rcur < 0) {
      std::vector<int> c;
      for (int b = 0; b < NBANK; b++) if (!rq[b].empty() && rq[b].front().t <= cyc) c.push_back(b);
      if (!c.empty()) { rcur = c[rng() % c.size()]; rbeat = 0; }
    }
    if (rcur >= 0 && rnd(0, 3)) {
      Rd& q = rq[rcur].front();
      d->r_valid_i = 1u << rcur;
      for (int i = 0; i < 4; i++) d->r_data_i[i] = q.beats[rbeat * 4 + i];
      d->r_last_i = rbeat == 3;
    }
    d->b_valid_i = !bq.empty() && bq.front() <= cyc;
    d->eval();
    // sample
    uint32_t ready = d->ready_o;
    uint32_t snap_need[NREQ][4];
    for (int r = 0; r < NREQ; r++) if ((v >> r) & 1 && !want_w[r] && !want_pf[r]) {
      uint32_t a = want_a[r] & ~15u;
      for (int i = 0; i < 4; i++) snap_need[r][i] = latest[a / 4 + i];
    }
    for (int r = 0; r < NREQ; r++) if (((v & ready) >> r) & 1) {
      if (want_w[r]) { latest[(want_a[r] & ~3u) / 4] = seq; seq++; stores++; }
      else if (want_pf[r]) pfs++;
      else {
        Pend& p = pend[r][want_tag[r]];
        p.a = want_a[r] & ~15u; p.busy = true;
        for (int i = 0; i < 4; i++) p.need[i] = snap_need[r][i];
      }
      want[r] = false;
    }
    uint32_t rv = d->rv_o;
    for (int r = 0; r < NREQ; r++) if ((rv >> r) & 1) {
      int tg = (int)get6(d->rtag_o, r);
      Pend& p = pend[r][tg];
      if (!p.busy) { printf("spurious response r%d tag %d\n", r, tg); return 3; }
      for (int i = 0; i < 4; i++) {
        uint32_t w = d->rdata_o[r * 4 + i];
        uint32_t idx = (p.a / 4 + i);
        if ((w & 0xfff) != (idx & 0xfff)) { badw++; if (badw < 5) printf("bad word %x at %x\n", w, idx * 4); }
        if ((w >> 12) < p.need[i]) { stale++; if (stale < 5) printf("STALE word %x seq %u need %u cyc %llu\n", idx * 4, w >> 12, p.need[i], (unsigned long long)cyc); }
      }
      p.busy = false; loads++;
    }
    for (int b = 0; b < NBANK; b++) if ((d->ar_valid_o >> b) & 1 && (arr >> b) & 1) {
      Rd q; q.bank = b; q.a = d->ar_addr_o[b]; q.t = cyc + rnd(lat_lo, lat_hi);
      for (int i = 0; i < 16; i++) q.beats[i] = mem[q.a / 4 + i];
      rq[b].push_back(q);
    }
    if (d->r_valid_i && ((d->r_ready_o >> rcur) & 1)) {
      if (++rbeat == 4) { rq[rcur].pop_front(); rcur = -1; }
    }
    if (d->aw_valid_o && d->aw_ready_i) awq.push_back(d->aw_addr_o);
    if (d->w_valid_o && d->w_ready_i) {
      for (int i = 0; i < 4; i++) wcur.data[wbeat * 4 + i] = d->w_data_o[i];
      wcur.strb[wbeat] = d->w_strb_o;
      if (++wbeat == 4) { wbeat = 0; wcur.t = cyc + rnd(lat_lo / 2, lat_hi); wq.push_back(wcur); }
    }
    while (!wq.empty() && !awq.empty() && wq.front().t <= cyc) {
      Wr& w = wq.front(); uint32_t a = awq.front(); awq.pop_front();
      for (int i = 0; i < 16; i++) {
        uint16_t st = w.strb[i / 4]; int sh = (i % 4) * 4;
        if ((st >> sh) & 0xf) mem[a / 4 + i] = w.data[i];
      }
      bq.push_back(cyc + rnd(1, 6));
      wq.pop_front();
    }
    if (d->b_valid_i) bq.pop_front();
    uint32_t as = d->assert_o;
    if (as & 1) a1++; if (as & 2) a2++; if (as & 4) a3++;
    clk();
  }
  long out = 0;
  for (int r = 0; r < NREQ; r++) for (int i = 0; i < 64; i++) if (pend[r][i].busy) out++;
  printf("l1 loads=%ld stores=%ld prefetch=%ld inval=%ld stale=%ld badword=%ld hung=%ld assert o1=%ld o2=%ld o3=%ld\n",
         loads, stores, pfs, invals, stale, badw, out, a1, a2, a3);
  return (stale || badw || out || a1 || a2 || a3) ? 1 : 0;
}
