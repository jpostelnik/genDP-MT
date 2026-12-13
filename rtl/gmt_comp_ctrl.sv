// Compute engine control (spec 5.2, 5.7): bundle fetch, loop counters, interlock,
// IS/E1a/E1b/E2/WB. Signals named e1_* belong to E1a.
// Streams are popped at issue. Registers are read in E1a, with a bypass from WB, and registered
// into E1b, where a second bypass from WB refreshes them. The multiplier arrays use in0 and in1 in
// E1a, so a bundle that multiplies a result issues 3 cycles after its producer; everything else uses
// operands in E1b, 2 cycles after. E1b holds (LUT), and E1a waits behind it or for a result the
// bundle in E1b has not produced (e1_wait); nothing stalls past E1b. A bundle with two SPM writes to
// one bank retires the second a cycle later (WB2), with a one-cycle gap behind it at E1b, so WB
// never stalls.
import gmt_pkg::*;
module gmt_comp_ctrl (
  input  logic                 clk_i,
  input  logic                 rst_ni,
  input  logic [PE_W-1:0]      pe_id_i,
  input  gmt_pkg::ctx_t                 cur_ctx_i,
  input  logic                 freeze_i,
  input  logic [N_CTX-1:0]     ctx_clear_i,
  input  logic [15:0]          spm_base_i,
  input  logic [15:0]          spm_size_i,
  // image load
  input  logic [N_CTX-1:0]     ld_we_i,
  input  logic [COMP_A_W-1:0]  ld_addr_i,
  input  logic [127:0]         ld_data_i,
  // from the control engine
  input  logic                 cset_i,
  input  logic [15:0]          cset_pc_i,
  input  logic [7:0][31:0]     snap_i,      // a8..a15
  output logic                 active_cur_o,
  output logic [N_CTX-1:0]     active_o,
  output logic                 pipe_empty_o,
  // link
  input  logic                 sin_valid_i,
  input  logic [31:0]          sin_data_i,
  output logic                 sin_pop_o,
  input  logic                 lo_credit_i,
  output logic                 lo_rsv_o,
  output logic                 lo_push_o,
  output logic [31:0]          lo_data_o,
  // SQ
  input  logic                 sqr_valid_i,
  input  logic [31:0]          sqr_data_i,
  output logic                 sqr_pop_o,
  input  logic                 sqw_credit_i,
  output logic                 sqw_rsv_o,
  output logic                 sqw_push_o,
  output logic [31:0]          sqw_data_o,
  // register file
  output logic [11:0][4:0]     rf_raddr_o,
  input  logic [11:0][31:0]    rf_rdata_i,
  output logic [1:0]           rf_we_o,
  output logic [1:0][4:0]      rf_waddr_o,
  output logic [1:0][31:0]     rf_wdata_o,
  // compute units
  output gmt_pkg::slot_t       e1_s0_o,
  output gmt_pkg::slot_t       e1_s1_o,
  output logic [1:0]           e1_act_o,
  output logic                 e1b_adv_o,   // E1b not held: E1b moves to E2, E1a to E1b
  output logic [1:0][1:0][31:0] opnd_o,     // in0, in1 in E1a, for the multiplier
  output gmt_pkg::slot_t       e1b_s0_o,
  output gmt_pkg::slot_t       e1b_s1_o,
  output logic [1:0][5:0][31:0] opnd_b_o,   // in0..in5 in E1b, with the WB bypass
  input  logic [1:0]           cu_hold_i,
  input  logic [1:0][31:0]     z_i,
  input  logic [1:0][31:0]     accr_i,
  // SPM, per bank
  input  logic                 k_spm_i,     // the control engine uses SPM this cycle: no reads here
  output logic [1:0]           spm_en_o,
  output logic [1:0]           spm_we_o,
  output logic [1:0][1:0]      spm_mask_o,
  output logic [1:0][SPM_A_W-1:0] spm_addr_o,
  output logic [1:0][31:0]     spm_wdata_o,
  input  logic [1:0][31:0]     spm_q_i,
  // status
  output logic                 issued_o,
  output logic                 fault_o,
  output logic [3:0]           fault_code_o,
  output logic [15:0]          fault_pc_o
);
  // ---- banked state
  logic [N_CTX-1:0]               active;
  logic [N_CTX-1:0][COMP_A_W-1:0] cpc, spc;
  logic [N_CTX-1:0][31:0]         blk_left, repcnt, lrem;
  logic [N_CTX-1:0][15:0]         agu0, agu1, stride0, stride1, gbase;
  logic [N_CTX-1:0][16:0]         wptr0, wptr1;
  logic [N_CTX-1:0][31:0]         slast;

  assign active_o = active;
  assign active_cur_o = active[cur_ctx_i];

  // ---- fetch: one bank per context, read every cycle
  logic [N_CTX-1:0][127:0] imem_q;
  logic [COMP_A_W-1:0]     fetch_a;
  logic [127:0]            ir;
  assign ir = imem_q[cur_ctx_i];
  for (genvar c = 0; c < N_CTX; c++) begin : g_imem
    logic en;
    assign en = ld_we_i[c] | (cur_ctx_i == CTX_W'(c));
    gmt_sram_1rw #(.WORDS(COMP_WORDS), .WIDTH(128), .MASK_W(1)) u_ram (
      .clk_i(clk_i), .en_i(en), .we_i(ld_we_i[c]), .wmask_i(1'b1),
      .addr_i(ld_we_i[c] ? ld_addr_i : fetch_a), .wdata_i(ld_data_i), .rdata_o(imem_q[c]));
  end

  // ---- decode at IS
  gmt_pkg::slot_t s0, s1;
  logic           b_loop, b_fwd, b_end;
  assign s0 = ir[58:0];
  assign s1 = ir[117:59];
  assign b_loop = ir[118];
  assign b_fwd  = ir[119];
  assign b_end  = ir[120];

  logic [1:0]  act;
  logic [63:0] rm;
  logic        illegal, wr_sout, wr_sq, wr_sp0, wr_sp1, wr_sw0, wr_sw1, wr_slast;
  logic        rd_sin, rd_sq, rd_g, rd_sp0, rd_sp1;
  logic [1:0]  g_fmt;
  logic [63:0] rm0;
  assign act = {s1.op2 != OP_NOP, s0.op2 != OP_NOP};
  logic [63:0] rm1;
  logic        bad0, bad1;
  gmt_slot_dec u_dec0 (.slot_i(ir[58:0]), .rm_o(rm0), .bad_o(bad0));
  gmt_slot_dec u_dec1 (.slot_i(ir[117:59]), .rm_o(rm1), .bad_o(bad1));
  assign rm  = rm0 | rm1;
  assign rd_sin = rm[A_SIN];
  assign rd_sq  = rm[A_SQ];
  assign rd_g   = rm[A_SGW] | rm[A_SGV];
  assign rd_sp0 = rm[A_SP0];
  assign rd_sp1 = rm[A_SP1];
  assign g_fmt  = (rm0[A_SGW] | rm0[A_SGV]) ? s0.fmt : s1.fmt;

  function automatic logic wr_is(input logic [1:0] a, input logic [5:0] o0, input logic [5:0] o1,
                                 input logic [5:0] name);
    wr_is = (a[0] && (o0 == name)) || (a[1] && (o1 == name));
  endfunction
  assign wr_sout  = wr_is(act, s0.out, s1.out, A_SIN);
  assign wr_sq    = wr_is(act, s0.out, s1.out, A_SQ);
  assign wr_sp0   = wr_is(act, s0.out, s1.out, A_SP0);
  assign wr_sp1   = wr_is(act, s0.out, s1.out, A_SP1);
  assign wr_sw0   = wr_is(act, s0.out, s1.out, A_SW0);
  assign wr_sw1   = wr_is(act, s0.out, s1.out, A_SW1);
  assign wr_slast = wr_is(act, s0.out, s1.out, A_SLAST);

  logic fwd_push;
  assign fwd_push = b_fwd && rd_sin;

  logic lastpc;
  assign lastpc = (cpc[cur_ctx_i] == COMP_A_W'(COMP_WORDS - 1));

  // loop bookkeeping
  logic [31:0] leff;
  logic        skip, last_iter;
  assign leff = (lrem[cur_ctx_i] == 32'd0) ? repcnt[cur_ctx_i] : lrem[cur_ctx_i];
  assign skip = b_loop && (repcnt[cur_ctx_i] == 32'd0);
  assign last_iter = !b_loop || (leff == 32'd1);

  always_comb begin
    illegal = bad0 || bad1 || (ir[127:121] != 7'd0);
    if (rd_sq && rd_g) illegal = 1'b1;
    if (act == 2'b11 && s0.out == s1.out && s0.out != A_ZERO) illegal = 1'b1;
    if (fwd_push && wr_sout) illegal = 1'b1;   // two pushes, one link: not specified, rejected
    if (!b_end && lastpc && last_iter) illegal = 1'b1;  // would run past COMP_WORDS - 1
  end

  // ---- SPM address mapping for this bundle
  logic [SPM_A_W+1:0] m0, m1, m2, m2b, m2h, m2w, w0, w1;
  logic [31:0]        g_addr_b, g_addr_h, g_addr_w, sgw, sgv;
  logic [1:0]         e1_gfmt;
  logic [1:0]         e1_glane;
  logic [31:0]        rd2_val;
  gmt_gather u_gather (
    .entry_i(sqr_data_i), .fmt_i(g_fmt), .gbase_i(gbase[cur_ctx_i]), .addr_b_o(g_addr_b), .addr_h_o(g_addr_h), .addr_w_o(g_addr_w), .sgw_o(sgw),
    .word_i(rd2_val), .e1_fmt_i(e1_gfmt), .e1_lane_i(e1_glane), .sgv_o(sgv));
  gmt_spm_map u_map_m0 (.a_i({16'd0, agu0[cur_ctx_i]}), .base_i(spm_base_i), .size_i(spm_size_i), .r_o(m0));
  gmt_spm_map u_map_m1 (.a_i({16'd0, agu1[cur_ctx_i]}), .base_i(spm_base_i), .size_i(spm_size_i), .r_o(m1));
  // The gather address is mapped in all three index forms from the SQ head, beside slot decode, and
  // the reading slot's format picks one: the add and the window compare stay off the issue path.
  gmt_spm_map u_map_m2b (.a_i(g_addr_b), .base_i(spm_base_i), .size_i(spm_size_i), .r_o(m2b));
  gmt_spm_map u_map_m2h (.a_i(g_addr_h), .base_i(spm_base_i), .size_i(spm_size_i), .r_o(m2h));
  gmt_spm_map u_map_m2w (.a_i(g_addr_w), .base_i(spm_base_i), .size_i(spm_size_i), .r_o(m2w));
  assign m2 = (g_fmt == FMT_I32) ? m2w : ((g_fmt == FMT_I8) ? m2b : m2h);
  gmt_spm_map u_map_w0 (.a_i({16'd0, wptr0[cur_ctx_i][15:0]}), .base_i(spm_base_i), .size_i(spm_size_i), .r_o(w0));
  gmt_spm_map u_map_w1 (.a_i({16'd0, wptr1[cur_ctx_i][15:0]}), .base_i(spm_base_i), .size_i(spm_size_i), .r_o(w1));

  localparam int BADB = SPM_A_W + 1;
  localparam int BNKB = SPM_A_W;
  logic win_bad;
  assign win_bad = ((rd_sp0 | wr_sp0) & m0[BADB]) | ((rd_sp1 | wr_sp1) & m1[BADB]) |
                   (rd_g & m2[BADB]) | (wr_sw0 & w0[BADB]) | (wr_sw1 & w1[BADB]);

  // per-slot SPM write descriptor
  function automatic logic [SPM_A_W+3:0] spw(input logic a, input logic [5:0] o,
                                             input logic [SPM_A_W+1:0] p0,
                                             input logic [SPM_A_W+1:0] p1,
                                             input logic [SPM_A_W+1:0] q0,
                                             input logic [SPM_A_W+1:0] q1,
                                             input logic l0, input logic l1);
    // {valid, mask[1:0], bank, addr}
    logic [SPM_A_W+3:0] r;
    r = '0;
    if (a && o == A_SP0) r = {1'b1, 2'b11, p0[SPM_A_W:0]};
    if (a && o == A_SP1) r = {1'b1, 2'b11, p1[SPM_A_W:0]};
    if (a && o == A_SW0) r = {1'b1, l0 ? 2'b10 : 2'b01, q0[SPM_A_W:0]};
    if (a && o == A_SW1) r = {1'b1, l1 ? 2'b10 : 2'b01, q1[SPM_A_W:0]};
    spw = r;
  endfunction
  localparam int SPW_W = SPM_A_W + 4;
  logic [SPW_W-1:0] d0, d1;
  assign d0 = spw(act[0], s0.out, m0, m1, w0, w1, wptr0[cur_ctx_i][16], wptr1[cur_ctx_i][16]);
  assign d1 = spw(act[1], s1.out, m0, m1, w0, w1, wptr0[cur_ctx_i][16], wptr1[cur_ctx_i][16]);
  logic dbl;
  assign dbl = d0[SPW_W-1] && d1[SPW_W-1] && (d0[SPM_A_W] == d1[SPM_A_W]);

  // ---- pipeline registers
  logic [31:0] rd0_raw, rd1_raw, rd2_raw, rd0_val, rd1_val;
  logic        e1_v, e1b_v, e2_v, wb_v, wb2_v;
  gmt_pkg::slot_t e1_s0, e1_s1;
  logic [1:0]  e1_a, e1b_a, e2_a, wb_a;
  gmt_pkg::slot_t e1b_s0, e1b_s1;
  logic [5:0]  e2_o0, e2_o1, wb_o0, wb_o1;
  logic [31:0] e1_wm, e1b_wm, e1_rm;
  logic [1:0]  e1_racc;
  logic [1:0][5:0][31:0] opnd_a, e1b_op, opnd_b;
  logic [1:0][5:0][1:0]  e1b_bsel, bsel_d;   // E1b operand takes wb_z0 / wb_z1, registered
  logic [31:0] e1_sin, e1b_sin, e2_sin, wb_sin, e1_sq, e1_sgw, e1_slast;
  logic        e1_fwd, e1b_fwd, e2_fwd, wb_fwd;
  logic [2:1]  e1_use_pre;
  logic [2:0]  e1_rd_bank;
  logic [31:0] e1_pre1, e1_pre2, e1_h0, e1_h1, e1_h2;
  logic        e1_first;
  logic [SPW_W-1:0] e1_w0, e1_w1, e1b_w0, e1b_w1, e2_w0, e2_w1, wb_w0, wb_w1;
  logic        e1_dbl, e1b_dbl, e2_dbl, wb_dbl;
  logic [SPW_W-1:0] wb2_w;
  logic [31:0] wb_z0, wb_z1, wb2_z;

  assign e1_s0_o = e1_s0;
  assign e1_s1_o = e1_s1;
  assign e1b_s0_o = e1b_s0;
  assign e1b_s1_o = e1b_s1;

  // E1b holds for a CU (LUT), or for one cycle behind a bundle in E2 that has two SPM writes to
  // one bank: that bundle's second write takes WB2, the cycle the next bundle would reach WB.
  logic e1b_hold, e1_free, e1_wait;
  assign e1b_hold = e1b_v && ((cu_hold_i != 2'b00) || (e2_v && e2_dbl));
  assign e1b_adv_o = !e1b_hold;
  // E1a's bundle reads, in E1b, a result of the bundle now in E1b. Moving on would put the producer
  // in E2, past the WB bypass, so it waits a cycle and E1b takes a bubble. Issue does not catch
  // this alone: an E1b hold can close the gap between two bundles after they issue.
  assign e1_wait = e1_v && e1b_v && (((e1_rm & e1b_wm) != 32'd0) || (e1_racc[0] && e1b_a[0]) ||
                                     (e1_racc[1] && e1b_a[1]));
  assign e1_free = !(e1_v && (e1b_hold || e1_wait));
  assign e1_act_o = (e1_v && !e1_wait) ? e1_a : 2'b00;

  // pending-write checks (rules 1, 6)
  logic spw_pend, sl_pend;
  logic e1_spw, e1b_spw, e2_spw, wb_spw;
  assign e1_spw = e1_v && (e1_w0[SPW_W-1] | e1_w1[SPW_W-1]);
  assign e1b_spw = e1b_v && (e1b_w0[SPW_W-1] | e1b_w1[SPW_W-1]);
  assign e2_spw = e2_v && (e2_w0[SPW_W-1] | e2_w1[SPW_W-1]);
  assign wb_spw = wb_v && (wb_w0[SPW_W-1] | wb_w1[SPW_W-1]);
  assign spw_pend = e1_spw | e1b_spw | e2_spw | wb_spw | wb2_v;
  assign sl_pend = (e1_v && wr_is(e1_a, e1_s0.out, e1_s1.out, A_SLAST)) ||
                   (e1b_v && wr_is(e1b_a, e1b_s0.out, e1b_s1.out, A_SLAST)) ||
                   (e2_v && wr_is(e2_a, e2_o0, e2_o1, A_SLAST)) ||
                   (wb_v && wr_is(wb_a, wb_o0, wb_o1, A_SLAST));

  // Multiplier inputs (in0, in1 of a MUL slot) are used in E1a, so a producer in E1a or E1b blocks
  // a bundle that multiplies its result. Other operands are used in E1b: e1_wait covers them.
  function automatic logic [63:0] mul_rm(input gmt_pkg::slot_t s);
    logic [63:0] r;
    r = '0;
    if (s.op2 != OP_NOP && s.op0 == OP_MUL) begin
      r[s.in0] = 1'b1;
      r[s.in1] = 1'b1;
    end
    mul_rm = r;
  endfunction
  logic [63:0] rmm;
  assign rmm = mul_rm(s0) | mul_rm(s1);
  logic haz;
  assign haz = (e1_v && (((rmm[31:0] & e1_wm) != 32'd0) || (rmm[A_ACC0] && e1_a[0]) ||
                         (rmm[A_ACC1] && e1_a[1]))) ||
               (e1b_v && (((rmm[31:0] & e1b_wm) != 32'd0) || (rmm[A_ACC0] && e1b_a[0]) ||
                          (rmm[A_ACC1] && e1b_a[1])));

  // SPM read plan, with pre-reads for same-bank conflicts (spec 5.7: one more cycle per conflict)
  logic pre1_need, pre2_need, have1, have2, pcap1, pcap2, do_pre1, do_pre2, rd_any, reads_blocked;
  logic b0, b1, b2;
  logic [31:0] pre1_val, pre2_val;
  logic        pcap_bank;
  assign b0 = m0[BNKB];
  assign b1 = m1[BNKB];
  assign b2 = m2[BNKB];
  assign rd_any = rd_sp0 | rd_sp1 | rd_g;
  assign reads_blocked = rd_any && spw_pend;
  assign pre1_need = rd_sp1 && rd_sp0 && (b1 == b0);
  assign pre2_need = rd_g && ((rd_sp0 && b2 == b0) || (rd_sp1 && b2 == b1));

  logic is_act, can;
  assign is_act = active[cur_ctx_i];
  assign do_pre1 = is_act && !freeze_i && !reads_blocked && !pcap1 && !pcap2 && pre1_need && !have1 &&
                   !k_spm_i;
  assign do_pre2 = is_act && !freeze_i && !reads_blocked && !pcap1 && !pcap2 && !do_pre1 &&
                   pre2_need && !have2 && sqr_valid_i && !k_spm_i;

  always_comb begin
    can = is_act && !skip && !freeze_i && e1_free && !haz;
    if (rd_sin && !sin_valid_i) can = 1'b0;
    if ((wr_sout || fwd_push) && !lo_credit_i) can = 1'b0;
    if ((rd_sq || rd_g) && !sqr_valid_i) can = 1'b0;
    if (wr_sq && !sqw_credit_i) can = 1'b0;
    if (reads_blocked) can = 1'b0;
    if (rd_any && k_spm_i) can = 1'b0;   // the control engine has SPM this cycle
    if ((rm[A_SLAST] || (b_loop && rd_sin) || wr_slast) && sl_pend) can = 1'b0;
    if (do_pre1 || do_pre2 || pcap1 || pcap2) can = 1'b0;
  end

  logic issue, adv_pc, step_skip, blk_more;
  logic skip_bad;
  assign skip_bad = is_act && skip && !freeze_i && !b_end && lastpc;
  assign fault_o = (can && (illegal || win_bad)) || skip_bad;
  assign fault_code_o = (illegal || skip_bad) ? F_ILLEGAL_COMP : F_WINDOW;
  assign fault_pc_o = 16'(cpc[cur_ctx_i]);
  assign issue = can && !illegal && !win_bad;
  assign issued_o = issue;
  assign step_skip = is_act && skip && !freeze_i && !skip_bad;
  assign adv_pc = (issue && last_iter) || step_skip;
  assign blk_more = (blk_left[cur_ctx_i] > 32'd1);

  always_comb begin
    fetch_a = cpc[cur_ctx_i];
    if (cset_i) fetch_a = COMP_A_W'(cset_pc_i);
    else if (adv_pc) fetch_a = b_end ? spc[cur_ctx_i] : (cpc[cur_ctx_i] + 1'b1);
  end

  assign sin_pop_o = issue && rd_sin;
  assign sqr_pop_o = issue && (rd_sq || rd_g);
  assign lo_rsv_o  = issue && (wr_sout || fwd_push);
  assign sqw_rsv_o = issue && wr_sq;

  always_ff @(posedge clk_i) begin
    for (int c = 0; c < N_CTX; c++) begin
      if (!rst_ni || ctx_clear_i[c]) begin
        active[c] <= 1'b0;
        cpc[c] <= '0;
        spc[c] <= '0;
        blk_left[c] <= '0;
        repcnt[c] <= '0;
        lrem[c] <= '0;
        agu0[c] <= '0;
        agu1[c] <= '0;
        stride0[c] <= '0;
        stride1[c] <= '0;
        gbase[c] <= '0;
        wptr0[c] <= '0;
        wptr1[c] <= '0;
        slast[c] <= '0;
      end else if (CTX_W'(c) == cur_ctx_i) begin
        if (cset_i) begin
          active[c] <= 1'b1;
          cpc[c] <= COMP_A_W'(cset_pc_i);
          spc[c] <= COMP_A_W'(cset_pc_i);
          wptr0[c] <= snap_i[0][16:0];
          wptr1[c] <= snap_i[1][16:0];
          blk_left[c] <= (snap_i[2] == 32'd0) ? 32'd1 : snap_i[2];
          repcnt[c] <= snap_i[3];
          lrem[c] <= 32'd0;
          agu0[c] <= snap_i[4][15:0];
          agu1[c] <= snap_i[5][15:0];
          stride0[c] <= snap_i[6][15:0];
          stride1[c] <= snap_i[6][31:16];
          gbase[c] <= snap_i[7][15:0];
        end else begin
          if (issue) begin
            lrem[c] <= (b_loop && !last_iter) ? (leff - 32'd1) : 32'd0;
            if (rd_sp0 | wr_sp0) agu0[c] <= agu0[c] + stride0[c];
            if (rd_sp1 | wr_sp1) agu1[c] <= agu1[c] + stride1[c];
            if (b_loop && rd_sin) slast[c] <= sin_data_i;
          end
          if (adv_pc) begin
            if (b_end) begin
              if (blk_more) begin
                blk_left[c] <= blk_left[c] - 32'd1;
                cpc[c] <= spc[c];
              end else begin
                active[c] <= 1'b0;
              end
            end else begin
              cpc[c] <= cpc[c] + 1'b1;
            end
          end
        end
        if (wb_v && wr_is(wb_a, wb_o0, wb_o1, A_SLAST)) begin
          slast[c] <= (wb_a[0] && wb_o0 == A_SLAST) ? wb_z0 : wb_z1;
        end
      end
    end
  end

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      e1_v <= 1'b0;
      e1b_v <= 1'b0;
      e2_v <= 1'b0;
      wb_v <= 1'b0;
      wb2_v <= 1'b0;
      have1 <= 1'b0;
      have2 <= 1'b0;
      pcap1 <= 1'b0;
      pcap2 <= 1'b0;
      pcap_bank <= 1'b0;
      pre1_val <= '0;
      pre2_val <= '0;
      e1_first <= 1'b0;
      e1_a <= '0;
      e1b_a <= '0;
      e2_a <= '0;
      wb_a <= '0;
    end else begin
      // pre-reads
      pcap1 <= do_pre1;
      pcap2 <= do_pre2;
      if (do_pre1) pcap_bank <= b1;
      if (do_pre2) pcap_bank <= b2;
      if (pcap1) begin
        pre1_val <= spm_q_i[pcap_bank];
        have1 <= 1'b1;
      end
      if (pcap2) begin
        pre2_val <= spm_q_i[pcap_bank];
        have2 <= 1'b1;
      end
      if (issue || freeze_i) begin
        have1 <= 1'b0;
        have2 <= 1'b0;
      end
      // IS to E1a
      if (e1_free) begin
        e1_v <= issue;
      end
      e1_first <= issue;
      // E1a to E1b, E1b to E2, E2 to WB
      if (!e1b_hold) begin
        e1b_v <= e1_v && !e1_wait;
        e1b_a <= e1_a;
      end
      e2_v <= e1b_v && !e1b_hold;
      wb_v <= e2_v;
      wb2_v <= wb_v && wb_dbl;
      e2_a <= e1b_a;
      wb_a <= e2_a;
      if (issue) e1_a <= act;
    end
  end

  always_ff @(posedge clk_i) begin
    if (issue) begin
      e1_s0 <= s0;
      e1_s1 <= s1;
      e1_wm <= '0;
      if (act[0] && s0.out < 6'd32) e1_wm[s0.out[4:0]] <= 1'b1;
      if (act[1] && s1.out < 6'd32) e1_wm[s1.out[4:0]] <= 1'b1;
      e1_rm <= rm[31:0];
      e1_racc <= {rm[A_ACC1], rm[A_ACC0]};
      e1_sin <= sin_data_i;
      e1_fwd <= fwd_push;
      e1_sq  <= sqr_data_i;
      e1_sgw <= sgw;
      e1_slast <= slast[cur_ctx_i];
      e1_gfmt <= g_fmt;
      e1_glane <= (g_fmt == FMT_I8) ? sqr_data_i[1:0] : {1'b0, (g_fmt != FMT_I32) && sqr_data_i[0]};
      e1_use_pre <= {rd_g & pre2_need, rd_sp1 & pre1_need};
      e1_rd_bank <= {b2, b1, b0};
      e1_pre1 <= pre1_val;
      e1_pre2 <= pre2_val;
      e1_w0 <= d0;
      e1_w1 <= d1;
      e1_dbl <= dbl;
    end
    if (e1_first) begin
      e1_h0 <= rd0_raw;
      e1_h1 <= rd1_raw;
      e1_h2 <= rd2_raw;
    end
    // E1b operands: E1a's values when E1b moves, else refreshed through the WB bypass, since a
    // producer in WB this cycle has left it by the next.
    e1b_op <= e1b_hold ? opnd_b : opnd_a;
    if (!e1b_hold) begin
      e1b_s0 <= e1_s0;
      e1b_s1 <= e1_s1;
      e1b_wm <= e1_wm;
      e1b_sin <= e1_sin;
      e1b_fwd <= e1_fwd;
      e1b_w0 <= e1_w0;
      e1b_w1 <= e1_w1;
      e1b_dbl <= e1_dbl;
    end
    e2_o0 <= e1b_s0.out;
    e2_o1 <= e1b_s1.out;
    e2_sin <= e1b_sin;
    e2_fwd <= e1b_fwd;
    e2_w0 <= e1b_w0;
    e2_w1 <= e1b_w1;
    e2_dbl <= e1b_dbl;
    wb_o0 <= e2_o0;
    wb_o1 <= e2_o1;
    wb_sin <= e2_sin;
    wb_fwd <= e2_fwd;
    wb_w0 <= e2_w0;
    wb_w1 <= e2_w1;
    wb_dbl <= e2_dbl;
    wb_z0 <= z_i[0];
    wb_z1 <= z_i[1];
    wb2_w <= wb_w1;
    wb2_z <= wb_z1;
  end

  // ---- E1a operand read
  assign rd0_raw = spm_q_i[e1_rd_bank[0]];
  assign rd1_raw = spm_q_i[e1_rd_bank[1]];
  assign rd2_raw = spm_q_i[e1_rd_bank[2]];
  assign rd0_val = e1_first ? rd0_raw : e1_h0;
  assign rd1_val = e1_use_pre[1] ? e1_pre1 : (e1_first ? rd1_raw : e1_h1);
  assign rd2_val = e1_use_pre[2] ? e1_pre2 : (e1_first ? rd2_raw : e1_h2);

  logic [1:0] wb_rf;
  assign wb_rf = {wb_v && wb_a[1] && wb_o1 < 6'd32, wb_v && wb_a[0] && wb_o0 < 6'd32};

  for (genvar u = 0; u < 2; u++) begin : g_cu
    logic [SLOT_W-1:0] sw;
    assign sw = (u == 0) ? e1_s0 : e1_s1;
    for (genvar i = 0; i < 6; i++) begin : g_in
      logic [5:0]  a;
      logic [31:0] v;
      assign a = sw[41-6*i -: 6];
      assign rf_raddr_o[u*6+i] = a[4:0];
      always_comb begin
        v = 32'd0;
        if (a < 6'd32) begin
          v = rf_rdata_i[u*6+i];
          if (wb_rf[0] && wb_o0 == a) v = wb_z0;
          if (wb_rf[1] && wb_o1 == a) v = wb_z1;
        end else begin
          unique case (a)
            A_SIN:   v = e1_sin;
            A_SP0:   v = rd0_val;
            A_SP1:   v = rd1_val;
            A_SQ:    v = e1_sq;
            A_SGW:   v = e1_sgw;
            A_SGV:   v = sgv;
            A_SLAST: v = e1_slast;
            A_ACC0:  v = accr_i[0];
            A_ACC1:  v = accr_i[1];
            A_PEID:  v = 32'(pe_id_i);
            default: v = 32'd0;
          endcase
        end
      end
      assign opnd_a[u][i] = v;
    end
    assign opnd_o[u] = {opnd_a[u][1], opnd_a[u][0]};
  end

  // ---- E1b operands: a result in WB now is one its reader in E1b could not see in E1a. ACC0
  // and ACC1 are read here too, since ACCR changes at the end of E2.
  // The bypass select is computed a cycle early and registered (e1b_bsel): the bundle in E2 now is
  // the one in WB next cycle, since E2 never stalls, and the operand field in E1b next cycle is
  // E1a's if E1b moves, else its own. In E1b the select is then a flop, not a compare.
  for (genvar u = 0; u < 2; u++) begin : g_cub
    logic [SLOT_W-1:0] sw, sw_nx;
    assign sw = (u == 0) ? e1b_s0 : e1b_s1;
    assign sw_nx = e1b_hold ? sw : ((u == 0) ? e1_s0 : e1_s1);
    for (genvar i = 0; i < 6; i++) begin : g_inb
      logic [5:0]  a, a_nx;
      logic [31:0] v;
      assign a = sw[41-6*i -: 6];
      assign a_nx = sw_nx[41-6*i -: 6];
      assign bsel_d[u][i] = {e2_v && e2_a[1] && e2_o1 < 6'd32 && e2_o1 == a_nx,
                             e2_v && e2_a[0] && e2_o0 < 6'd32 && e2_o0 == a_nx};
      always_comb begin
        v = e1b_op[u][i];
        if (e1b_bsel[u][i][0]) v = wb_z0;
        if (e1b_bsel[u][i][1]) v = wb_z1;
        if (a == A_ACC0) v = accr_i[0];
        if (a == A_ACC1) v = accr_i[1];
      end
      assign opnd_b[u][i] = v;
    end
  end
  always_ff @(posedge clk_i) begin
    if (!rst_ni) e1b_bsel <= '0;
    else e1b_bsel <= bsel_d;
  end
  assign opnd_b_o = opnd_b;

  // ---- WB
  assign rf_we_o = wb_rf;
  assign rf_waddr_o = {wb_o1[4:0], wb_o0[4:0]};
  assign rf_wdata_o = {wb_z1, wb_z0};

  logic wb_sout0, wb_sout1, wb_sq0, wb_sq1;
  assign wb_sout0 = wb_v && wb_a[0] && wb_o0 == A_SIN;
  assign wb_sout1 = wb_v && wb_a[1] && wb_o1 == A_SIN;
  assign wb_sq0   = wb_v && wb_a[0] && wb_o0 == A_SQ;
  assign wb_sq1   = wb_v && wb_a[1] && wb_o1 == A_SQ;
  assign lo_push_o = (wb_v && wb_fwd) | wb_sout0 | wb_sout1;
  assign lo_data_o = (wb_v && wb_fwd) ? wb_sin : (wb_sout0 ? wb_z0 : wb_z1);
  assign sqw_push_o = wb_sq0 | wb_sq1;
  assign sqw_data_o = wb_sq0 ? wb_z0 : wb_z1;

  // SPM port drive: WB writes, then reads at issue
  function automatic logic [31:0] spw_data(input logic [1:0] mask, input logic [31:0] z);
    spw_data = (mask == 2'b11) ? z : {z[15:0], z[15:0]};
  endfunction
  always_comb begin
    spm_en_o = 2'b00;
    spm_we_o = 2'b00;
    spm_mask_o = '0;
    spm_addr_o = '0;
    spm_wdata_o = '0;
    // reads
    if (do_pre1) begin
      spm_en_o[b1] = 1'b1;
      spm_addr_o[b1] = m1[SPM_A_W-1:0];
    end
    if (do_pre2) begin
      spm_en_o[b2] = 1'b1;
      spm_addr_o[b2] = m2[SPM_A_W-1:0];
    end
    if (issue) begin
      if (rd_g && !pre2_need) begin
        spm_en_o[b2] = 1'b1;
        spm_addr_o[b2] = m2[SPM_A_W-1:0];
      end
      if (rd_sp1 && !pre1_need) begin
        spm_en_o[b1] = 1'b1;
        spm_addr_o[b1] = m1[SPM_A_W-1:0];
      end
      if (rd_sp0) begin
        spm_en_o[b0] = 1'b1;
        spm_addr_o[b0] = m0[SPM_A_W-1:0];
      end
    end
    // writes win, and are exclusive with reads by the pending-write rule
    if (wb2_v) begin
      spm_en_o[wb2_w[SPM_A_W]] = 1'b1;
      spm_we_o[wb2_w[SPM_A_W]] = 1'b1;
      spm_mask_o[wb2_w[SPM_A_W]] = wb2_w[SPM_A_W+2:SPM_A_W+1];
      spm_addr_o[wb2_w[SPM_A_W]] = wb2_w[SPM_A_W-1:0];
      spm_wdata_o[wb2_w[SPM_A_W]] = spw_data(wb2_w[SPM_A_W+2:SPM_A_W+1], wb2_z);
    end
    if (wb_v && wb_w1[SPW_W-1] && !wb_dbl) begin
      spm_en_o[wb_w1[SPM_A_W]] = 1'b1;
      spm_we_o[wb_w1[SPM_A_W]] = 1'b1;
      spm_mask_o[wb_w1[SPM_A_W]] = wb_w1[SPM_A_W+2:SPM_A_W+1];
      spm_addr_o[wb_w1[SPM_A_W]] = wb_w1[SPM_A_W-1:0];
      spm_wdata_o[wb_w1[SPM_A_W]] = spw_data(wb_w1[SPM_A_W+2:SPM_A_W+1], wb_z1);
    end
    if (wb_v && wb_w0[SPW_W-1]) begin
      spm_en_o[wb_w0[SPM_A_W]] = 1'b1;
      spm_we_o[wb_w0[SPM_A_W]] = 1'b1;
      spm_mask_o[wb_w0[SPM_A_W]] = wb_w0[SPM_A_W+2:SPM_A_W+1];
      spm_addr_o[wb_w0[SPM_A_W]] = wb_w0[SPM_A_W-1:0];
      spm_wdata_o[wb_w0[SPM_A_W]] = spw_data(wb_w0[SPM_A_W+2:SPM_A_W+1], wb_z0);
    end
  end

  assign pipe_empty_o = !(e1_v | e1b_v | e2_v | wb_v | wb2_v);

`ifdef GMT_TRACE
  // Hash of compute results, printed at each block end and compared with the ISS (spec 14.1).
  // Results are sequential by spec 5.7, so the hash is the same whatever the timing.
  logic e1_tend, e1b_tend, e2_tend, wb_tend;
  logic [N_CTX-1:0][31:0] th;
  always_ff @(posedge clk_i) begin
    if (issue) e1_tend <= b_end && last_iter;
    if (!e1b_hold) e1b_tend <= e1_tend;
    e2_tend <= e1b_tend;
    wb_tend <= e2_tend;
    if (!rst_ni) th <= '0;
    else begin
      for (int c = 0; c < N_CTX; c++) if (ctx_clear_i[c]) th[c] <= '0;
      if (wb_v) begin
        logic [31:0] h;
        h = th[cur_ctx_i];
        if (wb_a[0]) h = (h * 32'd31 + wb_z0) * 32'd31 + 32'(wb_o0);
        if (wb_a[1]) h = (h * 32'd31 + wb_z1) * 32'd31 + 32'(wb_o1);
        th[cur_ctx_i] <= h;
        if (wb_tend) $display("T %0d %0d %08x", pe_id_i, cur_ctx_i, h);
      end
    end
  end
`endif

`ifdef GMT_ASSERT
  always_ff @(posedge clk_i) if (rst_ni) begin
    assert (!(issue && freeze_i)) else $fatal(1, "bundle issued under freeze");
    assert (!(issue && win_bad)) else $fatal(1, "access outside the SPM window");
  end
`endif
endmodule
