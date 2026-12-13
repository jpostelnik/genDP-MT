// Link FIFO, loop FIFO, and skid slice against shadow queues (spec 14.1), with random pressure.
// Pushes follow credits by a random delay, as a pipeline does. Contexts switch with nothing in flight.
#include "Vleaf_wrap.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <random>
static Vleaf_wrap* d;
static std::mt19937 rng(1);
static long bad = 0, moved_l = 0, moved_p = 0, moved_k = 0;
static const int LINK_DEPTH = 20, NC = 2;
#define CHECK(c, ...) do { if (!(c)) { if (bad++ < 10) { printf(__VA_ARGS__); printf("\n"); } } } while (0)

int main(int argc, char** argv) {
  long n = argc > 1 ? atol(argv[1]) : 2000000;
  d = new Vleaf_wrap;
  auto tick = [&]() { d->clk_i = 0; d->eval(); d->clk_i = 1; d->eval(); };
  d->rst_ni = 0; d->ctx_clear_i = 0; d->cur_ctx_i = 0;
  // base and size, 16 bits per context, packed into 32-bit words
  const uint32_t base[NC] = {0, 3072}, size[NC] = {37, 16};
  d->p_base_i = base[0] | base[1] << 16;
  d->p_size_i = size[0] | size[1] << 16;
  for (int i = 0; i < 8; i++) tick();
  d->rst_ni = 1;

  std::deque<uint32_t> l[NC], p[NC], k;
  struct Pend { int t; uint32_t v; };
  std::deque<Pend> pend;                // reserved, not yet pushed, in the current context
  int cur = 0, free_l[NC] = {LINK_DEPTH, LINK_DEPTH};
  uint32_t seq = 1;
  bool k_prev_stall = false; uint32_t k_prev = 0;
  int rate_in = 50, rate_out = 50, idle = 0;
  for (long t = 0; t < n; t++) {
    if (t % 5000 == 0) { rate_in = rng() % 101; rate_out = rng() % 101; }
    bool in_go = (int)(rng() % 100) < rate_in, out_go = (int)(rng() % 100) < rate_out;
    // ---- inputs that do not depend on combinational outputs
    d->l_rsv_i = 0; d->l_push_i = 0; d->l_pop_i = 0;
    d->p_in_valid_i = 0; d->p_out_pop_i = 0;
    d->k_s_valid_i = in_go; d->k_s_data_i = seq; d->k_m_ready_i = out_go;
    d->eval();
    // ---- link
    CHECK(d->l_credit_o == (free_l[cur] != 0), "link credit %d, shadow free %d", d->l_credit_o, free_l[cur]);
    CHECK(d->l_valid_o == !l[cur].empty(), "link valid %d, shadow %zu", d->l_valid_o, l[cur].size());
    if (d->l_valid_o && !l[cur].empty()) CHECK(d->l_head_o == l[cur].front(), "link head %x want %x", d->l_head_o, l[cur].front());
    bool l_res = in_go && d->l_credit_o;
    bool l_pop = out_go && d->l_valid_o;
    uint32_t lv = seq * 2654435761u;
    if (l_res) { d->l_rsv_i = 1; free_l[cur]--; pend.push_back({(int)(rng() % 4), lv}); }
    if (!pend.empty() && pend.front().t-- <= 0) {
      d->l_push_i = 1; d->l_data_i = pend.front().v; l[cur].push_back(pend.front().v); pend.pop_front();
    }
    if (l_pop) { d->l_pop_i = 1; l[cur].pop_front(); free_l[cur]++; moved_l++; }
    // ---- loop
    bool p_room = p[cur].size() < size[cur];
    if (!p_room) CHECK(!d->p_in_ready_o, "loop ready with %zu of %u", p[cur].size(), size[cur]);
    if (d->p_out_valid_o) {
      CHECK(!p[cur].empty(), "loop valid while empty");
      if (!p[cur].empty()) CHECK(d->p_out_data_o == p[cur].front(), "loop head %x want %x", d->p_out_data_o, p[cur].front());
    }
    bool p_pop = out_go && d->p_out_valid_o;
    if (p_pop) { d->p_out_pop_i = 1; p[cur].pop_front(); moved_p++; }
    d->p_in_valid_i = in_go; d->p_in_data_i = seq * 40503u;
    d->eval();
    if (in_go && d->p_in_ready_o) p[cur].push_back(seq * 40503u);
    // ---- skid
    if (k_prev_stall) CHECK(d->k_m_valid_o && d->k_m_data_o == k_prev, "skid output moved under stall");
    if (d->k_s_ready_o && d->k_s_valid_i) k.push_back(d->k_s_data_i);
    if (d->k_m_valid_o && d->k_m_ready_i) {
      CHECK(!k.empty() && k.front() == d->k_m_data_o, "skid data %x want %x", d->k_m_data_o, k.empty() ? 0 : k.front());
      if (!k.empty()) k.pop_front();
      moved_k++;
    }
    k_prev_stall = d->k_m_valid_o && !d->k_m_ready_i; k_prev = d->k_m_data_o;
    seq++;
    tick();
    // ---- context change: only with nothing in flight, as the switch protocol guarantees
    if (pend.empty() && rng() % 700 == 0) {
      int nx = (cur + 1) % NC;
      d->l_rsv_i = 0; d->l_push_i = 0; d->l_pop_i = 0; d->p_in_valid_i = 0; d->p_out_pop_i = 0;
      d->k_s_valid_i = 0; d->k_m_ready_i = 0;
      for (int i = 0; i < 3; i++) tick();     // read pipeline settles before the flip
      d->cur_ctx_i = nx; cur = nx;
      d->eval(); tick(); tick();
      k_prev_stall = false;
      // a context may be cleared while it is not running
      if (rng() % 8 == 0) {
        int o = (cur + 1) % NC;
        d->ctx_clear_i = 1 << o; tick(); d->ctx_clear_i = 0;
        l[o].clear(); p[o].clear(); free_l[o] = LINK_DEPTH;
      }
    }
  }
  printf("leaf fifo: link %ld, loop %ld, skid %ld words, %ld errors\n", moved_l, moved_p, moved_k, bad);
  delete d;
  return bad != 0;
}
