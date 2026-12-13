// Cycle model of Nussinov on the elastic chain, with HS reading through the L1 cache.
// Adds to nuss_timing.c: tags with LRU, stream prefetch across queued HS descriptors, L2 latency,
// and the AXI read rate. Writes are write-through, no-allocate, so they do not change the tags.
// Usage: nuss_cache n N_PE LINK_DEPTH T_TAIL strip_gap L2_latency PF_DIST HS_QUEUE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define WAYS 4
#define SETS 1024
#define MAXL (1 << 20)
static long tag[SETS][WAYS], lru[SETS][WAYS];
static long stamp = 0;
static int inflight[MAXL];
static long aq_line[MAXL], aq_time[MAXL];
static int aq_h = 0, aq_t = 0;
static int present(long l, int touch) {
  int s = l % SETS;
  for (int w = 0; w < WAYS; w++)
    if (tag[s][w] == l) {
      if (touch) lru[s][w] = ++stamp;
      return 1;
    }
  return 0;
}
static void install(long l) {
  int s = l % SETS, v = 0;
  for (int w = 1; w < WAYS; w++)
    if (lru[s][w] < lru[s][v]) v = w;
  tag[s][v] = l;
  lru[s][v] = ++stamp;
}
static long colbase(long j) {
  long h = j / 2;
  return j % 2 == 0 ? h * (h + 1) : (h + 1) * (h + 1);
}
int main(int ac, char **av) {
  int n = atoi(av[1]), P = atoi(av[2]), D = atoi(av[3]), T = atoi(av[4]), B = atoi(av[5]);
  int LAT = atoi(av[6]), PF = atoi(av[7]), QD = atoi(av[8]);
  int R = 2 * P, npad = (n + R - 1) / R * R;
  long cycles = 0, misses = 0, reads = 0, stall = 0, axi_free = 0;
  memset(tag, -1, sizeof tag);
  int fifo[P + 1], ph[P], rem[P], col[P];
  for (int b = npad / R - 1; b >= 0; b--) {
    int itop = b * R, ibot = itop + R - 1, ncol = n - itop;
    if (ncol <= 0) continue;
#define AJ(c) ({ int j_ = itop + (c); j_ > ibot ? (j_ / 2 - (ibot + 1) / 2 + 1) : 0; })
#define LINE_OF(c, t) ((colbase(itop + (c)) + (t)) / 16)
    for (int p = 0; p <= P; p++) fifo[p] = 0;
    for (int p = 0; p < P; p++) { ph[p] = 0; rem[p] = 1; col[p] = 0; }
    int hc = 0, hoff = -1, done = 0;   // HS position: column hc, word hoff; -1 is the header
    int pc = 0, poff = 0;              // prefetch position
    while (done < P) {
      cycles++;
      while (aq_h != aq_t && aq_time[aq_h] <= cycles) {
        long l = aq_line[aq_h];
        aq_h = (aq_h + 1) % MAXL;
        inflight[l] = 0;
        install(l);
      }
      int pop[P + 1], push[P + 1];
      memset(pop, 0, sizeof pop);
      memset(push, 0, sizeof push);
      for (int p = P - 1; p >= 0; p--) {
        if (col[p] >= ncol) continue;
        int outok = (p == P - 1) || fifo[p + 1] < D;
        if (ph[p] == 0 || ph[p] == 1) {
          if (fifo[p] > 0 && outok) {
            pop[p] = 1; push[p + 1] = 1; rem[p]--;
            if (rem[p] == 0) {
              if (ph[p] == 0) {
                ph[p] = 1; rem[p] = AJ(col[p]) + p;
                if (rem[p] == 0) { ph[p] = 2; rem[p] = T; }
              } else { ph[p] = 2; rem[p] = T; }
            }
          }
        } else if (ph[p] == 2) {
          if (--rem[p] <= 0) ph[p] = 3;
        } else if (outok) {
          push[p + 1] = 1; col[p]++; ph[p] = 0; rem[p] = 1;
          if (col[p] >= ncol) done++;
        }
      }
      // Prefetch: at most one line per cycle, within PF lines of HS and QD descriptors of it.
      if (PF > 0) {
        if (pc < hc || (pc == hc && poff < hoff)) { pc = hc; poff = hoff < 0 ? 0 : hoff; }
        while (pc < ncol && pc < hc + QD && poff >= AJ(pc)) { pc++; poff = 0; }
        if (pc < ncol && pc < hc + QD && hc < ncol) {
          long l = LINE_OF(pc, poff);
          long ahead = poff - (hoff < 0 ? 0 : hoff);       // words between HS and prefetch
          for (int c = hc; c < pc; c++) ahead += AJ(c);
          if (ahead < 16L * PF) {
            if (!present(l, 0) && !inflight[l]) {
              long start = axi_free > cycles ? axi_free : cycles;
              axi_free = start + 4;
              aq_line[aq_t] = l; aq_time[aq_t] = start + 4 + LAT; aq_t = (aq_t + 1) % MAXL;
              inflight[l] = 1; misses++;
            }
            poff = (int)((l + 1) * 16 - colbase(itop + pc));
          }
        }
      }
      if (hc < ncol && fifo[0] < D) {
        if (hoff < 0) {
          push[0] = 1; hoff = 0;
        } else if (hoff < AJ(hc)) {
          long l = LINE_OF(hc, hoff);
          if (present(l, 1)) { push[0] = 1; hoff++; reads++; }
          else {
            stall++;
            if (!inflight[l]) {
              long start = axi_free > cycles ? axi_free : cycles;
              axi_free = start + 4;
              aq_line[aq_t] = l; aq_time[aq_t] = start + 4 + LAT; aq_t = (aq_t + 1) % MAXL;
              inflight[l] = 1; misses++;
            }
          }
        }
        if (hoff >= 0 && hoff >= AJ(hc)) { hc++; hoff = -1; }
      }
      for (int p = 0; p <= P; p++) fifo[p] += push[p] - pop[p];
      fifo[P] = 0;
    }
    cycles += B;
  }
  double macs = (double)n * ((double)n * n - 1) / 6.0;
  printf("n=%4d P=%2d L2=%3d PF=%2d QD=%d cycles=%9ld util=%5.1f%% head_stall=%8ld fills=%7ld L2_read_B/cyc=%.2f\n",
         n, P, LAT, PF, QD, cycles, 100 * macs / (cycles * 4.0 * P), stall, misses, misses * 64.0 / cycles);
}
