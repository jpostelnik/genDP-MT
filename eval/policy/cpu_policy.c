// Policy Evaluation CPU baseline: Jacobi sweeps V'(s) = R(s) + sum_d w(s,d) * V(idx(s,d)) on the problems of report section 8.
// Two formats: float32, and 32-bit fixed point with 16 fraction bits (64-bit products). Threads: OpenMP, one parallel region,
// one barrier per sweep. Time per sweep = best of REPS runs of K sweeps (wall clock). Prints the final V checksum for checking.
// usage: cpu_policy <problem file> <threads> <sweeps K>   problem file: "S D", then S lines "R idx_0 .. idx_{D-1} w" (w same per row)
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <omp.h>
int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "r"); int T = atoi(argv[2]); long K = atol(argv[3]);
    int S, D; if (fscanf(f, "%d %d", &S, &D) != 2) return 1;
    int *idx = malloc(sizeof(int) * S * D); float *R = malloc(4 * S), *w = malloc(4 * S);
    for (int s = 0; s < S; s++) {
        if (fscanf(f, "%f", &R[s]) != 1) return 1;
        for (int d = 0; d < D; d++) if (fscanf(f, "%d", &idx[s * D + d]) != 1) return 1;
        if (fscanf(f, "%f", &w[s]) != 1) return 1;
    }
    float *a = calloc(S, 4), *b = calloc(S, 4);
    int32_t *ai = calloc(S, 4), *bi = calloc(S, 4), *Ri = malloc(4 * S), *wi = malloc(4 * S);
    for (int s = 0; s < S; s++) { Ri[s] = (int32_t)(R[s] * 65536.0f); wi[s] = (int32_t)(w[s] * 65536.0f); }
    omp_set_num_threads(T);
    double best_f = 1e30, best_i = 1e30; const int REPS = 7;
    for (int rep = 0; rep < REPS; rep++) {
        for (int s = 0; s < S; s++) a[s] = b[s] = 0, ai[s] = bi[s] = 0;
        double t0 = omp_get_wtime();
        #pragma omp parallel
        for (long k = 0; k < K; k++) {
            float *src = (k & 1) ? b : a, *dst = (k & 1) ? a : b;
            #pragma omp for schedule(static)
            for (int s = 0; s < S; s++) {
                float acc = 0; for (int d = 0; d < D; d++) acc += src[idx[s * D + d]];
                dst[s] = R[s] + w[s] * acc;
            }
        }
        double t1 = omp_get_wtime();
        #pragma omp parallel
        for (long k = 0; k < K; k++) {
            int32_t *src = (k & 1) ? bi : ai, *dst = (k & 1) ? ai : bi;
            #pragma omp for schedule(static)
            for (int s = 0; s < S; s++) {
                int64_t acc = 0; for (int d = 0; d < D; d++) acc += (int64_t)wi[s] * src[idx[s * D + d]];
                dst[s] = Ri[s] + (int32_t)(acc >> 16);
            }
        }
        double t2 = omp_get_wtime();
        if (t1 - t0 < best_f) best_f = t1 - t0;
        if (t2 - t1 < best_i) best_i = t2 - t1;
    }
    float *vf = (K & 1) ? b : a; int32_t *vi = (K & 1) ? bi : ai;
    double cf = 0, ci = 0; for (int s = 0; s < S; s++) cf += vf[s], ci += vi[s] / 65536.0;
    printf("S %d D %d threads %d sweeps %ld  float32 %.1f ns/sweep  fixed32 %.1f ns/sweep  sumV_float %.6f sumV_fixed %.6f\n",
           S, D, T, K, 1e9 * best_f / K, 1e9 * best_i / K, cf, ci);
    return 0;
}
