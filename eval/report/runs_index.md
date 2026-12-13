| run | start | seconds | exit | description | full output |
|---|---|---|---|---|---|
| 0001 | 2026-11-12 12:25:07 | 16 | 0 | Inputs not regenerated: checksums of reference/input files used below | `logs/0001_Inputs_not_regenerated_checksums_of_refe.log` |
| 0002 | 2026-11-12 12:25:23 | 1 | 0 | Rfam download (not re-downloaded): checksum + licence | `logs/0002_Rfam_download_not_re_downloaded_checksum.log` |
| 0003 | 2026-11-12 12:25:24 | 0 | 0 | GenDP BSW: instruction generator | `logs/0003_GenDP_BSW_instruction_generator.log` |
| 0004 | 2026-11-12 12:25:24 | 168 | 0 | GenDP BSW: simulate 51,200 pairs | `logs/0004_GenDP_BSW_simulate_51_200_pairs.log` |
| 0005 | 2026-11-12 12:28:12 | 2 | 0 | GenDP BSW: correctness vs golden (empty = 0 mismatches) | `logs/0005_GenDP_BSW_correctness_vs_golden_empty_0.log` |
| 0006 | 2026-11-12 12:28:14 | 3 | 0 | GenDP BSW: cell count for the 51,200 pairs (reference kernel) | `logs/0006_GenDP_BSW_cell_count_for_the_51_200_pair.log` |
| 0007 | 2026-11-12 12:28:17 | 0 | 0 | GenDP BSW: summary (GenDP's throughput formula) | `logs/0007_GenDP_BSW_summary_GenDP_s_throughput_for.log` |
| 0008 | 2026-11-12 12:28:17 | 2627 | 0 | GenDP PairHMM: cut partial reference to 100,001 pairs, instruction generator, simulate, check | `logs/0008_GenDP_PairHMM_cut_partial_reference_to_1.log` |
| 0009 | 2026-11-12 12:32:36 | 0 | 0 | GenDP BSW: summary, redo (RUN 0007 failed: bad cell-count argument; its exit 0 was masked by | tee, wrapper now uses pipefail) | `logs/0009_GenDP_BSW_summary_redo_RUN_0007_failed_b.log` |
| 0010 | 2026-11-12 13:12:04 | 1 | 0 | GenDP PairHMM: summary (GenDP's throughput formula + cell/cycle sums) | `logs/0010_GenDP_PairHMM_summary_GenDP_s_throughput.log` |
| 0011 | 2026-11-12 13:12:05 |  | no end line (killed/interrupted) | GenDP POA: 100 tasks (reference kernel, simulate 8 at a time, check) | `logs/0011_GenDP_POA_100_tasks_reference_kernel_sim.log` |
| 0012 | 2026-11-18 15:20:35 |  | no end line (killed/interrupted) | GenDP POA: redo of RUN 0011 (interrupted by WSL crash on Nov 12), now 4 simulators at a time | `logs/0012_GenDP_POA_redo_of_RUN_0011_interrupted_b.log` |
| 0013 | 2026-11-18 15:23:50 | 4925 | 0 | GenDP POA: redo of RUN 0011 (interrupted by WSL crash on Nov 12), now 2 simulators at a time | `logs/0013_GenDP_POA_redo_of_RUN_0011_interrupted_b.log` |
| 0014 | 2026-11-18 16:45:56 | 1 | 0 | GenDP POA: summary | `logs/0014_GenDP_POA_summary.log` |
| 0015 | 2026-11-18 16:45:57 | 7 | 0 | GenDP profiling build (-DPROFILE, into eval/gendp_profile) | `logs/0015_GenDP_profiling_build_DPROFILE_into_eval.log` |
| 0016 | 2026-11-18 16:46:04 | 0 | 0 | GenDP BSW: regenerate instruction files before the profile run | `logs/0016_GenDP_BSW_regenerate_instruction_files_b.log` |
| 0017 | 2026-11-18 16:46:04 | 98 | 0 | GenDP BSW profile: first 64 pairs, per-cycle trace | `logs/0017_GenDP_BSW_profile_first_64_pairs_per_cyc.log` |
| 0018 | 2026-11-18 16:47:42 | 1 | 0 | GenDP BSW profile: tally control slots | `logs/0018_GenDP_BSW_profile_tally_control_slots.log` |
| 0019 | 2026-11-18 16:47:43 | 1 | 141 | GenDP profiling build gives same cycles as normal build (first 16 batches) | `logs/0019_GenDP_profiling_build_gives_same_cycles.log` |
| 0020 | 2026-11-18 16:47:44 | 1 | 0 | GenDP-MT: switch to the Nov 18 commit fc76142 (branch rtl/pe64-defaults-clock-gating; was d3c93b4) | `logs/0020_GenDP_MT_switch_to_the_Nov_18_commit_fc7.log` |
| 0022 | 2026-11-18 16:48:12 | 339 | 0 | GenDP-MT: core tests one by one (lint/yosys/icarus skipped: local tool versions) | `logs/0022_GenDP_MT_core_tests_one_by_one_lint_yosy.log` |
| 0023 | 2026-11-18 16:53:51 | 557 | 0 | GenDP-MT: design RTL tests at 64 PEs (Nussinov, Policy Eval, BSW, PairHMM, Chain, POA) | `logs/0023_GenDP_MT_design_RTL_tests_at_64_PEs_Nuss.log` |
| 0029 | 2026-11-18 17:07:06 | 2 | 0 | Nussinov: GenDP microbenchmark build (GenDP's unmodified libsimulator.a) | `logs/0029_Nussinov_GenDP_microbenchmark_build_GenD.log` |
| 0030 | 2026-11-18 17:07:08 | 0 | 0 | Nussinov: GenDP microbenchmark runs + negative control | `logs/0030_Nussinov_GenDP_microbenchmark_runs_negat.log` |
| 0031 | 2026-11-18 17:07:08 | 0 | 0 | Nussinov: GenDP estimate equation vs cycle model | `logs/0031_Nussinov_GenDP_estimate_equation_vs_cycl.log` |
| 0032 | 2026-11-18 17:07:08 | 1 | 0 | Nussinov: GenDP estimate (equation) table | `logs/0032_Nussinov_GenDP_estimate_equation_table.log` |
| 0034 | 2026-11-18 17:07:10 | 363 | 0 | Nussinov: GenDP-MT RTL sweep, random RNAs (n x PEs x L2 latency) | `logs/0034_Nussinov_GenDP_MT_RTL_sweep_random_RNAs.log` |
| 0037 | 2026-11-18 17:15:55 | 46 | 0 | GenDP-MT BSW cells/cycle/PE (its own BSW test) | `logs/0037_GenDP_MT_BSW_cells_cycle_PE_its_own_BSW.log` |
| 0038 | 2026-11-18 17:16:41 | 11 | 0 | GenDP-MT Policy Evaluation sweeps, 16 PEs (its eval.py, 200-cycle latency) | `logs/0038_GenDP_MT_Policy_Evaluation_sweeps_16_PEs.log` |
| 0039 | 2026-11-18 17:16:52 | 4 | 0 | GenDP-MT Policy Evaluation sweeps, 4 PEs (its eval.py, 200-cycle latency) | `logs/0039_GenDP_MT_Policy_Evaluation_sweeps_4_PEs.log` |
| 0040 | 2026-11-18 17:16:56 | 41 | 0 | GenDP-MT Policy Evaluation sweeps, 64 PEs (its eval.py, 200-cycle latency) | `logs/0040_GenDP_MT_Policy_Evaluation_sweeps_64_PEs.log` |
| 0041 | 2026-11-18 17:17:37 | 1 | 0 | Combine policy outputs into gendpmt_policy.md | `logs/0041_Combine_policy_outputs_into_gendpmt_poli.log` |
| 0042 | 2026-11-18 17:17:38 | 0 | 0 | Policy Evaluation: GenDP lower bound (analysis) vs GenDP-MT RTL | `logs/0042_Policy_Evaluation_GenDP_lower_bound_anal.log` |
| 0045 | 2026-11-18 17:17:41 | 16 | 0 | CPU baselines: random RNAs (1 thread, OpenMP 16/32, 16 pinned copies) | `logs/0045_CPU_baselines_random_RNAs_1_thread_OpenM.log` |
| 0046 | 2026-11-18 17:17:58 | 8 | 0 | CPU baselines: real Rfam RNAs | `logs/0046_CPU_baselines_real_Rfam_RNAs.log` |
| 0047 | 2026-11-18 17:18:06 | 0 | 0 | CPU vs accelerators normalization (assumptions printed in output) | `logs/0047_CPU_vs_accelerators_normalization_assump.log` |
| 0052 | 2026-11-18 17:18:55 | 5 | 0 | Redo RUN 0019 without head (its exit 141 was SIGPIPE from head under pipefail; output was correct) | `logs/0052_Redo_RUN_0019_without_head_its_exit_141.log` |
| 0055 | 2026-11-18 17:19:13 | 1497 | 0 | GenDP-MT utilization per kernel, one context, 16 and 64 PEs, L2 latency 1/50/200/800, + upper bound on 2-context gain | `logs/0055_GenDP_MT_utilization_per_kernel_one_cont.log` |
| 0056 | 2026-11-18 17:44:10 | 825 | 0 | GenDP-MT two-context gain (design's own eval.py ctx), 16 PEs | `logs/0056_GenDP_MT_two_context_gain_design_s_own_e.log` |
| 0058 | 2026-11-30 15:10:28 | 708 | 0 | Nussinov ablation steps 1-2 on GenDP-MT RTL (fc76142): 16-bit lanes off (I32 kernel), multithreading off (N_CTX=1); 4/16/64 PEs, L2 lat 1/200, n 64/128/254 | `logs/0058_Nussinov_ablation_steps_1_2_on_GenDP_MT.log` |
| 0059 | 2026-11-30 15:18:08 | 27 | 0 | Nussinov 1-row-per-PE variant (new, eval/nussinov/nussinov_1row.py): full-table correctness vs reference on RTL, n 1..128, 4 and 16 PEs, + design's I32 2-row on the same RNA | `logs/0059_Nussinov_1_row_per_PE_variant_new_eval_n.log` |
| 0060 | 2026-11-30 15:18:55 | 80 | 0 | Nussinov ablation step C: 1 row/PE (I32) variant, 4/16/64 PEs, L2 lat 1/200, n 64/128/254, 3 sims in parallel | `logs/0060_Nussinov_ablation_step_C_1_row_PE_I32_va.log` |
| 0062 | 2026-11-30 17:43:28 | 145 | 0 | Redo of RUN 0058's 'MT off' rows: GMT_CTX=1 so the kernel's SPM_SIZE matches the 1-context build (RUN 0058 passed 256 on a 512-word window); baseline rerun alongside | `logs/0062_Redo_of_RUN_0058_s_MT_off_rows_GMT_CTX_1.log` |
| 0064 | 2026-11-30 17:46:17 | 312 | 0 | MT best case: all7fit4 mix, 64 PEs, N_CTX=2, L2 latency 200 | `logs/0064_MT_best_case_all7fit4_mix_64_PEs_N_CTX_2.log` |
| 0065 | 2026-11-30 17:46:17 | 614 | 0 | MT best case: all7fit4 mix, 64 PEs, N_CTX=4, L2 latency 200 | `logs/0065_MT_best_case_all7fit4_mix_64_PEs_N_CTX_4.log` |
| 0066 | 2026-11-30 17:46:17 | 284 | 0 | MT best case: all7fit4 mix, 64 PEs, N_CTX=1, L2 latency 200 | `logs/0066_MT_best_case_all7fit4_mix_64_PEs_N_CTX_1.log` |
| 0067 | 2026-11-30 17:56:31 | 550 | 0 | MT best case: all7fit4 mix, 64 PEs, N_CTX=4, L2 latency 800 | `logs/0067_MT_best_case_all7fit4_mix_64_PEs_N_CTX_4.log` |
| 0068 | 2026-11-30 17:56:31 | 462 | 0 | MT best case: all7fit4 mix, 64 PEs, N_CTX=1, L2 latency 800 | `logs/0068_MT_best_case_all7fit4_mix_64_PEs_N_CTX_1.log` |
| 0069 | 2026-11-30 17:56:31 | 499 | 0 | MT best case: all7fit4 mix, 64 PEs, N_CTX=2, L2 latency 800 | `logs/0069_MT_best_case_all7fit4_mix_64_PEs_N_CTX_2.log` |
| 0070 | 2026-11-30 18:06:47 | 55 | 0 | MT best case 2: Policy-with-Policy pairs (pairs~'policy F16 + policy'), 64 PEs, N_CTX=1, L2 latency 800 | `logs/0070_MT_best_case_2_Policy_with_Policy_pairs.log` |
| 0071 | 2026-11-30 18:06:47 | 60 | 0 | MT best case 2: Policy-with-Policy pairs (pairs~'policy F16 + policy'), 64 PEs, N_CTX=2, L2 latency 800 | `logs/0071_MT_best_case_2_Policy_with_Policy_pairs.log` |
| 0072 | 2026-11-30 18:08:08 | 40 | 0 | MT check: same Policy pairs at L2 latency 200, N_CTX=2 (to reproduce the design's pairs table, which reports 1.085x for policy F16 + policy F16) | `logs/0072_MT_check_same_Policy_pairs_at_L2_latency.log` |
| 0073 | 2026-11-30 18:08:08 | 42 | 0 | MT check: same Policy pairs at L2 latency 200, N_CTX=1 (to reproduce the design's pairs table, which reports 1.085x for policy F16 + policy F16) | `logs/0073_MT_check_same_Policy_pairs_at_L2_latency.log` |
| 0075 | 2026-12-01 12:35:32 | 207 | 0 | Policy Evaluation ablation: F16 vs I16 vs I32 at the same sizes (S 256/512, D 4/8), 16 and 64 PEs, L2 lat 1/200 | `logs/0075_Policy_Evaluation_ablation_F16_vs_I16_vs.log` |
| 0079 | 2026-12-01 12:49:16 | 687 | 0 | MT per workload: 11 self-pairs, 64 PEs, N_CTX=2, L2 latency 200 | `logs/0079_MT_per_workload_11_self_pairs_64_PEs_N_C.log` |
| 0080 | 2026-12-01 12:49:17 | 1177 | 0 | MT per workload: 11 self-pairs, 64 PEs, N_CTX=2, L2 latency 800 | `logs/0080_MT_per_workload_11_self_pairs_64_PEs_N_C.log` |
| 0081 | 2026-12-01 12:49:17 | 676 | 0 | MT per workload: 11 self-pairs, 64 PEs, N_CTX=1, L2 latency 200 | `logs/0081_MT_per_workload_11_self_pairs_64_PEs_N_C.log` |
| 0082 | 2026-12-01 12:49:17 | 1215 | 0 | MT per workload: 11 self-pairs, 64 PEs, N_CTX=1, L2 latency 800 | `logs/0082_MT_per_workload_11_self_pairs_64_PEs_N_C.log` |
| 0083 | 2026-12-01 12:50:37 | 151 | 0 | Ablation, BSW 16-bit lanes: I16 (2 tables/PE) vs I32 (1 table/PE), 4/16/64 PEs, L2 lat 1/200, 4 random tasks each | `logs/0083_Ablation_BSW_16_bit_lanes_I16_2_tables_P.log` |
| 0094 | 2026-12-01 17:38:55 | 1 | 0 | Redo RUN 0092 (0092 failed: SyntaxError from an apostrophe added in a wording edit) | `logs/0094_Redo_RUN_0092_0092_failed_SyntaxError_fr.log` |
| 0102 | 2026-12-01 18:42:34 | 0 | 0 | GenDP Nussinov estimate: sensitivity to assumed constants and to 8-bit SIMD packing (analysis) | `logs/0102_GenDP_Nussinov_estimate_sensitivity_to_a.log` |
| 0109 | 2026-12-01 19:02:34 | 25 | 0 | Redo RUN 0059 with real random sequences (generator bug fixed): 1-row-per-PE kernel full-table correctness | `logs/0109_Redo_RUN_0059_with_real_random_sequences.log` |
| 0110 | 2026-12-01 19:03:06 | 30 | 0 | Redo RUN 0108 with real random sequences: Nussinov full-table readback n = 254, 350 (real), 510 | `logs/0110_Redo_RUN_0108_with_real_random_sequences.log` |
| 0111 | 2026-12-01 19:03:36 | 98 | 0 | Redo RUN 0036 with real random sequences: real vs random RNA cycle counts | `logs/0111_Redo_RUN_0036_with_real_random_sequences.log` |
| 0112 | 2026-12-01 19:05:14 | 34 | 0 | Redo RUN 0107 (syntax error): Nussinov on real Rfam RNAs at L2 latency 200, 4 and 16 PEs | `logs/0112_Redo_RUN_0107_syntax_error_Nussinov_on_r.log` |
| 0114 | 2026-12-01 19:12:20 | 24 | 0 | Nussinov on real Rfam RNAs, L2 latency 1, 4 and 16 PEs (rerun of RUN 0035 with the repaired script) | `logs/0114_Nussinov_on_real_Rfam_RNAs_L2_latency_1.log` |
| 0127 | 2026-12-01 19:19:10 | 1 | 255 | GenDP Nussinov microbenchmarks (one PE), all four variants, K = 8..252, seeds 1-3, negative controls (redo of RUN 0125) | `logs/0127_GenDP_Nussinov_microbenchmarks_one_PE_al.log` |
| 0128 | 2026-12-01 19:19:44 | 1 | 0 | GenDP Nussinov best-mapping estimates (1/2 rows per PE x 32-bit / 8-bit batch), from RUN 0127 per-word costs | `logs/0128_GenDP_Nussinov_best_mapping_estimates_1.log` |
| 0129 | 2026-12-01 19:19:45 | 0 | 0 | Policy GenDP lower bounds with the reward vector R also streamed in (one array and whole chip) | `logs/0129_Policy_GenDP_lower_bounds_with_the_rewar.log` |
| 0131 | 2026-12-01 19:22:21 | 0 | 0 | Area estimate: add scaling-factor sensitivity and the post-S2 multithreading memory cost | `logs/0131_Area_estimate_add_scaling_factor_sensiti.log` |
| 0133 | 2026-12-01 19:23:21 | 9 | 0 | CPU Nussinov on Rfam RNAs with 16-bit scores: 1 core, 16 cores, 32 hardware threads | `logs/0133_CPU_Nussinov_on_Rfam_RNAs_with_16_bit_sc.log` |
| 0135 | 2026-12-01 19:36:36 | 1193 | 0 | MT per workload, image-address fix: 11 self-pairs, 64 PEs, N_CTX=1, L2 latency 800 | `logs/0135_MT_per_workload_image_address_fix_11_sel.log` |
| 0136 | 2026-12-01 19:36:37 | 1163 | 0 | MT per workload, image-address fix: 11 self-pairs, 64 PEs, N_CTX=2, L2 latency 800 | `logs/0136_MT_per_workload_image_address_fix_11_sel.log` |
| 0137 | 2026-12-01 19:36:37 | 644 | 0 | MT per workload, image-address fix: 11 self-pairs, 64 PEs, N_CTX=1, L2 latency 200 | `logs/0137_MT_per_workload_image_address_fix_11_sel.log` |
| 0138 | 2026-12-01 19:36:37 | 663 | 0 | MT per workload, image-address fix: 11 self-pairs, 64 PEs, N_CTX=2, L2 latency 200 | `logs/0138_MT_per_workload_image_address_fix_11_sel.log` |
| 0139 | 2026-12-01 20:33:28 | 940 | 0 | GenDP's BSW workload on GenDP-MT with a kernel computing GenDP's BSW exactly (first 2,048 pairs, 4/16/64 PEs, checked vs GenDP golden) | `logs/0139_GenDP_s_BSW_workload_on_GenDP_MT_with_a.log` |
| 0140 | 2026-12-01 20:35:50 | 0 | 0 | Build GenDP PairHMM row-0 helper (functions copied verbatim from GenDP phmm.cpp), with GenDP's -O3 flags | `logs/0140_Build_GenDP_PairHMM_row_0_helper_functio.log` |
| 0141 | 2026-12-01 20:35:50 | 4 | 0 | Python model of GenDP's PairHMM vs GenDP golden output, first 300 records | `logs/0141_Python_model_of_GenDP_s_PairHMM_vs_GenDP.log` |
| 0142 | 2026-12-01 20:41:36 | 2485 | 0 | GenDP's PairHMM workload on GenDP-MT with a kernel computing GenDP's PairHMM bit-exactly (first 1,024 pairs, 4/16/64 PEs, checked vs GenDP golden) | `logs/0142_GenDP_s_PairHMM_workload_on_GenDP_MT_wit.log` |
| 0143 | 2026-12-01 20:51:27 | 11 | 0 | Python model of GenDP's POA vs GenDP's golden POA output (every move, best score/position), tasks 1-4 | `logs/0143_Python_model_of_GenDP_s_POA_vs_GenDP_s_g.log` |
| 0144 | 2026-12-01 20:51:38 | 1636 | 0 | GenDP's POA workload on GenDP-MT with a kernel computing GenDP's POA exactly (tasks 1-4, 4/16/64 PEs, every move + best checked vs GenDP) | `logs/0144_GenDP_s_POA_workload_on_GenDP_MT_with_a.log` |
| 0146 | 2026-12-01 20:52:23 | 3 | 0 | Negative controls (redo with BSW added): BSW, PairHMM and POA GenDP-matched kernels with one deliberate error must fail their checks (ISS) | `logs/0146_Negative_controls_redo_with_BSW_added_BS.log` |
| 0147 | 2026-12-01 20:53:01 | 0 | 0 | Area comparison redo: BSW work per mm2 now from the GenDP-matched BSW kernel (RUN 0139) instead of the design's own BSW kernel | `logs/0147_Area_comparison_redo_BSW_work_per_mm2_no.log` |
| 0149 | 2026-12-01 21:38:53 | 1 | 0 | BSW early stop: rows GenDP's zero-row stop skips on the 2,048 section-9 pairs (estimate, GenDP recurrence, batches of 4) | `logs/0149_BSW_early_stop_rows_GenDP_s_zero_row_sto.log` |
| 0151 | 2026-12-01 22:05:06 | 12 | 0 | Policy Evaluation CPU baseline (redo: fixed-point checked exactly against a model of the same integer arithmetic) | `logs/0151_Policy_Evaluation_CPU_baseline_redo_fixe.log` |
| 0152 | 2026-12-03 17:41:20 | 1782 | 0 | Batched design, NO multithreading: 1 context per slice, 64 PEs as 4x16 split vs 1x64 joined, 8 independent items per kernel, golden-checked (rtl/batched 9d93b54 worktree) | `logs/0152_Batched_design_NO_multithreading_1_conte.log` |
| 0153 | 2026-12-03 17:41:41 | 2245 | 0 | Batched design WITH multithreading (as built): 2 contexts per slice, 64 PEs as 4x16 split vs 1x64 joined (= today's design), 8 independent items per kernel, golden-checked (rtl/batched 9d93b54 worktree) | `logs/0153_Batched_design_WITH_multithreading_as_bu.log` |
| 0155 | 2026-12-04 18:05:39 | 414 | 0 | GenDP's bsw workload (same pairs/tasks as section 9) on batched design rtl/batched 9d93b54, 1 context/slice: 4x16 split vs 1x64 joined vs GenDP chip, golden-checked | `logs/0155_GenDP_s_bsw_workload_same_pairs_tasks_as.log` |
| 0156 | 2026-12-04 18:12:33 | 1097 | 0 | GenDP's phmm workload (same pairs/tasks as section 9) on batched design rtl/batched 9d93b54, 1 context/slice: 4x16 split vs 1x64 joined vs GenDP chip, golden-checked | `logs/0156_GenDP_s_phmm_workload_same_pairs_tasks_a.log` |
