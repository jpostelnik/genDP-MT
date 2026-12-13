// System testbench: host over AXI4-Lite, L2 and memory over AXI4 with random latency.
// Reads share a data snapshot taken at AR accept, writes land later, so reads and writes are
// unordered as in AXI (spec 8.5). Driven by a scenario file written by sw/rtl_run.py.
#include <algorithm>
#include "Vgmt_top.h"
#include "verilated.h"
#if VM_COVERAGE  // Verilator defines it as 0 when coverage is off, so #ifdef is always true
#include "verilated_cov.h"
#endif
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <map>
#include <random>
#include <sstream>
#include <string>
#include <vector>

static const uint32_t MEM_SIZE = 1u << 24;
static std::vector<uint8_t> mem(MEM_SIZE);
static Vgmt_top* d;
static uint64_t cyc = 0;
static std::mt19937 rng(1);
static int lat_min = 20, lat_max = 20, stall_pct = 0, wlat_min = -1, wlat_max = -1;
static uint32_t err_lo = 1, err_hi = 0;   // address range answering SLVERR on reads
static uint32_t werr_lo = 1, werr_hi = 0; // same, on writes
static int err_beat = -1;                 // -1: every beat of the burst, else that beat only
static long fail_axi4k = 0, a_o1 = 0, a_o2 = 0, a_o3 = 0;
static long sw_count = 0, sw_max = 0, sw_sum = 0, sw_cur = -1;
static long rd_bursts = 0, wr_bursts = 0, max_out_rd = 0, out_rd = 0;
static bool last_freeze = true;

static int rnd(int a, int b) { return a >= b ? a : a + rng() % (b - a + 1); }
static bool stall() { return stall_pct && (int)(rng() % 100) < stall_pct; }

struct Beat { uint8_t b[16]; };
struct RB { int id; int len; int i; uint64_t t; std::vector<Beat> data; int resp; };
static std::map<int, std::deque<RB>> rq;
static int r_cur = -1;
struct WB { uint32_t a; std::vector<uint8_t> data, strb; uint64_t t; int id; };
static std::deque<WB> wq;
static std::deque<std::pair<uint32_t,int>> aw_q;  // addr, id
static std::vector<Beat> w_d;
static std::vector<std::array<uint8_t,16>> w_s;
struct BR { int id; uint64_t t; int resp; };
static std::deque<BR> b_q;
static int b_cur = -1;

static void tick_axi_inputs() {
  d->m_axi_arready = !stall();
  d->m_axi_awready = !stall();
  d->m_axi_wready = !stall();
  // R
  if (r_cur < 0) {
    std::vector<int> ids;
    for (auto& kv : rq) if (!kv.second.empty() && kv.second.front().t <= cyc) ids.push_back(kv.first);
    if (!ids.empty()) r_cur = ids[rng() % ids.size()];
  }
  d->m_axi_rvalid = 0;
  if (r_cur >= 0 && !stall()) {
    RB& b = rq[r_cur].front();
    d->m_axi_rvalid = 1;
    d->m_axi_rid = b.id;
    memcpy(d->m_axi_rdata.data(), b.data[b.i].b, 16);
    d->m_axi_rresp = (err_beat < 0 || err_beat == b.i) ? b.resp : 0;
    d->m_axi_rlast = (b.i == b.len);
  }
  // B
  d->m_axi_bvalid = 0;
  if (!b_q.empty() && b_q.front().t <= cyc) {
    d->m_axi_bvalid = 1;
    d->m_axi_bid = b_q.front().id;
    d->m_axi_bresp = b_q.front().resp;
  }
}

static void sample_axi() {
  if (d->m_axi_arvalid && d->m_axi_arready) {
    uint32_t a = d->m_axi_araddr; int len = d->m_axi_arlen;
    if ((a >> 12) != ((a + 16 * (len + 1) - 1) >> 12)) fail_axi4k++;
    RB b; b.id = d->m_axi_arid; b.len = len; b.i = 0; b.t = cyc + rnd(lat_min, lat_max);
    b.resp = (a >= err_lo && a <= err_hi) ? 2 : 0;
    b.data.resize(len + 1);
    for (int i = 0; i <= len; i++) memcpy(b.data[i].b, &mem[(a + 16 * i) % MEM_SIZE], 16);
    rq[b.id].push_back(b);
    rd_bursts++; out_rd++; if (out_rd > max_out_rd) max_out_rd = out_rd;
  }
  if (d->m_axi_rvalid && d->m_axi_rready) {
    RB& b = rq[r_cur].front();
    if (b.i == b.len) { rq[r_cur].pop_front(); r_cur = -1; out_rd--; }
    else b.i++;
  }
  if (d->m_axi_awvalid && d->m_axi_awready) {
    uint32_t a = d->m_axi_awaddr; int len = d->m_axi_awlen;
    if ((a >> 12) != ((a + 16 * (len + 1) - 1) >> 12)) fail_axi4k++;
    aw_q.push_back({a, d->m_axi_awid});
    wr_bursts++;
  }
  if (d->m_axi_wvalid && d->m_axi_wready) {
    Beat b; memcpy(b.b, d->m_axi_wdata.data(), 16);
    std::array<uint8_t,16> s; uint32_t st = d->m_axi_wstrb;
    for (int i = 0; i < 16; i++) s[i] = (st >> i) & 1;
    w_d.push_back(b); w_s.push_back(s);
    if (d->m_axi_wlast) {
      WB w; w.a = 0; w.t = cyc + (wlat_min >= 0 ? rnd(wlat_min, wlat_max) : rnd(lat_min / 2, lat_max)); w.id = -1;
      w.data.resize(16 * w_d.size()); w.strb.resize(16 * w_d.size());
      for (size_t i = 0; i < w_d.size(); i++) { memcpy(&w.data[16*i], w_d[i].b, 16); memcpy(&w.strb[16*i], w_s[i].data(), 16); }
      w_d.clear(); w_s.clear();
      wq.push_back(w);
    }
  }
  // match write data to addresses in order, then apply when due
  for (auto& w : wq) {
    if (w.id < 0 && !aw_q.empty()) { w.a = aw_q.front().first; w.id = aw_q.front().second; aw_q.pop_front(); }
  }
  while (!wq.empty() && wq.front().id >= 0 && wq.front().t <= cyc) {
    WB& w = wq.front();
    for (size_t i = 0; i < w.data.size(); i++) if (w.strb[i]) mem[w.a + i] = w.data[i];
    b_q.push_back({w.id, cyc + rnd(1, 4), (w.a >= werr_lo && w.a <= werr_hi) ? 2 : 0});
    wq.pop_front();
  }
  if (d->m_axi_bvalid && d->m_axi_bready) b_q.pop_front();
}

static void tick() {
  tick_axi_inputs();
  d->eval();
  // A slave ignores the bus in reset. With random initial state VALID can be high until reset arrives.
  if (d->rst_ni) sample_axi();
  uint32_t dbg = d->rst_ni ? (uint32_t)d->dbg_assert_o : 0;
  if (dbg & 1) a_o1++;
  if (dbg & 2) a_o2++;
  if (dbg & 4) a_o3++;
  // switch latency, direct switches: scheduler trigger to unfreeze, plus 3 cycles of tree and fetch
  if (dbg & 16) {
    long l = (long)d->dbg_swlat_o + 3;
    sw_count++; sw_sum += l; if (l > sw_max) sw_max = l;
  }
  d->clk_i = 1; d->eval();
  d->clk_i = 0; d->eval();
  cyc++;
}

static void csr_write(uint32_t a, uint32_t v) {
  d->s_axil_awaddr = a; d->s_axil_awvalid = 1; d->s_axil_wdata = v; d->s_axil_wvalid = 1;
  d->s_axil_bready = 1;
  bool aw = false, w = false;
  for (int i = 0; i < 1000; i++) {
    d->eval();
    bool awr = d->s_axil_awready, wr = d->s_axil_wready, bv = d->s_axil_bvalid;
    if (d->s_axil_awvalid && awr) aw = true;
    if (d->s_axil_wvalid && wr) w = true;
    tick();
    if (aw) d->s_axil_awvalid = 0;
    if (w) d->s_axil_wvalid = 0;
    if (bv && aw && w) break;
  }
  d->s_axil_bready = 0;
}

static uint32_t csr_read(uint32_t a) {
  d->s_axil_araddr = a; d->s_axil_arvalid = 1; d->s_axil_rready = 1;
  uint32_t v = 0;
  for (int i = 0; i < 1000; i++) {
    d->eval();
    bool ar = d->s_axil_arready, rv = d->s_axil_rvalid;
    v = d->s_axil_rdata;
    tick();
    if (ar) d->s_axil_arvalid = 0;
    if (rv) break;
  }
  d->s_axil_rready = 0; d->s_axil_arvalid = 0;
  return v;
}

int main(int argc, char** argv) {
  Verilated::commandArgs(argc, argv);
  d = new Vgmt_top;
  std::ifstream f(argv[1]);
  d->rst_ni = 0; d->clk_i = 0;
  d->s_axil_awvalid = d->s_axil_wvalid = d->s_axil_arvalid = 0;
  d->s_axil_bready = d->s_axil_rready = 0;
  for (int i = 0; i < 8; i++) tick();
  d->rst_ni = 1;
  for (int i = 0; i < 8; i++) tick();

  std::string line;
  int rc = 0;
  while (std::getline(f, line)) {
    std::istringstream s(line);
    std::string op; s >> op;
    if (op == "mem") {
      uint32_t a; std::string fn; s >> std::hex >> a >> fn;
      std::ifstream b(fn, std::ios::binary);
      b.read((char*)&mem[a], MEM_SIZE - a);
    } else if (op == "csr") {
      uint32_t a, v; s >> std::hex >> a >> v; csr_write(a, v);
    } else if (op == "lat") {
      int seed; s >> std::dec >> lat_min >> lat_max >> stall_pct >> seed; rng.seed(seed);
    } else if (op == "wlat") {
      s >> std::dec >> wlat_min >> wlat_max;
    } else if (op == "err") {
      s >> std::hex >> err_lo >> err_hi;
    } else if (op == "werr") {
      s >> std::hex >> werr_lo >> werr_hi;
    } else if (op == "errbeat") {
      s >> std::dec >> err_beat;
    } else if (op == "wait") {
      long n; s >> std::dec >> n; for (long i = 0; i < n; i++) tick();
    } else if (op == "run") {
      uint64_t maxc; s >> std::dec >> maxc;
      uint64_t start = cyc; bool done = false;
      while (cyc - start < maxc) {
        for (int i = 0; i < 64; i++) tick();
        // Queue count first, then BUSY. The scheduler sets BUSY on the edge that pops the queue, so
        // once the count reads 0 any popped task shows in BUSY. Read the other way round, a task
        // popped between the two reads is missed: STATUS shows the old BUSY = 0, the count shows 0.
        uint32_t q = csr_read(0x1C), st = csr_read(0xC);
        if (!(st & 1) && (q & 0xf) == 0) { done = true; break; }
      }
      printf("run %s cycles=%llu\n", done ? "done" : "TIMEOUT", (unsigned long long)(cyc - start));
      if (!done) {
        rc = 2;
        uint32_t cfg = csr_read(0x4);   // every context: N_SLICE x N_CTX, at most 8
        int ng = ((cfg >> 8) & 0xf) * std::max(1u, (cfg >> 17) & 0xf);
        for (int c = 0; c < ng; c++)
          printf("ctx%d state=%u pc=%u fault=%u\n", c, csr_read(0x100 + 0x40 * c), csr_read(0x104 + 0x40 * c), csr_read(0x10C + 0x40 * c));
      }
    } else if (op == "runctx") {
      // run until one context is FREE again, the rest may still be busy
      int c; uint64_t maxc; s >> std::dec >> c >> maxc;
      uint64_t start = cyc; bool done = false, seen = false;
      while (cyc - start < maxc) {
        for (int i = 0; i < 16; i++) tick();
        uint32_t st = csr_read(0x100 + 0x40 * c);
        if (st != 0) seen = true;
        if (seen && st == 0) { done = true; break; }
      }
      printf("runctx %d %s cycles=%llu\n", c, done ? "done" : "TIMEOUT", (unsigned long long)(cyc - start));
      if (!done) rc = 2;
    } else if (op == "dump") {
      uint32_t a, n; std::string fn; s >> std::hex >> a >> n >> fn;
      std::ofstream o(fn, std::ios::binary); o.write((char*)&mem[a], n);
    } else if (op == "read") {
      uint32_t a; s >> std::hex >> a;
      printf("csr %03x = %08x\n", a, csr_read(a));
    }
  }
  fflush(stdout);
  printf("stats cycles=%llu rd_bursts=%ld wr_bursts=%ld max_out_rd=%ld switches=%ld sw_max=%ld sw_avg=%.1f axi4k=%ld o1=%ld o2=%ld o3=%ld\n",
         (unsigned long long)cyc, rd_bursts, wr_bursts, max_out_rd, sw_count, sw_max,
         sw_count ? (double)sw_sum / sw_count : 0.0, fail_axi4k, a_o1, a_o2, a_o3);
  if (!rc && (fail_axi4k || a_o1 || a_o2 || a_o3)) rc = 3;  // spec 14.4 checks fail the run, not just the log
  // The Python runner provides a unique, persistent filename for each scenario.
  // Writing on failures too makes debugging uncovered/error paths possible.
#if VM_COVERAGE  // Verilator defines it as 0 when coverage is off, so #ifdef is always true
  if (const char* cov_file = std::getenv("GMT_COV_FILE")) {
    Verilated::threadContextp()->coveragep()->write(cov_file);
  }
#endif
  delete d;
  return rc;
}
