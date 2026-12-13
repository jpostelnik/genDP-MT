// L1 cache (spec 8.3): crossbar, banks, write path. Reads arbitrate per bank, round robin, demand
// before prefetch. Stores go one per cycle through a single arbiter into the WCB and their bank.
import gmt_pkg::*;
module gmt_l1 (
  input  logic                          clk_i,
  input  logic                          rst_ni,
  input  logic [N_REQ-1:0]              req_valid_i,
  input  logic [N_REQ-1:0][L1_REQ_W-1:0] req_i,
  output logic [N_REQ-1:0]              req_ready_o,
  output logic [N_REQ-1:0]              rsp_valid_o,
  output logic [N_REQ-1:0][L1_RSP_W-1:0] rsp_o,
  input  logic [NG_CTX-1:0][L1_WAYS-1:0] waymask_i,
  input  logic                          inval_i,
  input  logic [NG_CTX-1:0]              drain_i,
  output logic [NG_CTX-1:0]              dm_any_o,
  output logic [NG_CTX-1:0]              rd_busy_o,
  output logic [NG_CTX-1:0]              wcb_busy_o,
  output logic [NG_CTX-1:0]              err_o,
  output logic [NG_CTX-1:0][BANK_C_W-1:0] hit_o,   // per cycle, summed over banks
  output logic [NG_CTX-1:0][BANK_C_W-1:0] miss_o,
  output logic [NG_CTX-1:0][BANK_C_W-1:0] fill_o,
  output logic                          wr_bytes_v_o,
  output gmt_pkg::gctx_t                          wr_bytes_ctx_o,
  output logic [6:0]                    wr_bytes_o,
  output logic [2:0]                    assert_o,
  // AXI, one read client per bank
  output logic [N_BANK-1:0]             ar_valid_o,
  output logic [N_BANK-1:0][31:0]       ar_addr_o,
  input  logic [N_BANK-1:0]             ar_ready_i,
  input  logic [N_BANK-1:0]             r_valid_i,
  input  logic [127:0]                  r_data_i,
  input  logic                          r_last_i,
  input  logic                          r_err_i,
  output logic [N_BANK-1:0]             r_ready_o,
  output logic                          aw_valid_o,
  output logic [31:0]                   aw_addr_o,
  input  logic                          aw_ready_i,
  output logic                          w_valid_o,
  output logic [127:0]                  w_data_o,
  output logic [15:0]                   w_strb_o,
  output logic                          w_last_o,
  input  logic                          w_ready_i,
  input  logic                          b_valid_i,
  input  logic                          b_err_i
);
  function automatic logic [BANK_W-1:0] bank_of(input logic [31:0] a);
    logic [BANK_W-1:0] b;
    b = '0;
    if (BANK_B > 0) b = BANK_W'(a >> 6);
    bank_of = b;
  endfunction

  // AND-OR muxes on one-hot selects (from gmt_rr_pick), so a select need not be encoded and
  // decoded again. An all-zero select gives 0. Each masks its inputs, then ORs them in a
  // word-wide tree in heap order (node i is nodes 2i and 2i+1), log2 N levels deep. Word-wide
  // matters: a per-bit loop gave the same tree but made Yosys's parse blow up with N_PE
  // (17 s at 16 PEs, 154 s at 32, over 13 hours unfinished at 64).
  localparam int RQ_NP = (N_REQ > 1) ? (1 << $clog2(N_REQ)) : 1;
  localparam int RS_NP = (N_BANK > 1) ? (1 << $clog2(N_BANK)) : 1;
  function automatic logic [L1_REQ_W-1:0] req_mux(input logic [N_REQ-1:0][L1_REQ_W-1:0] d,
                                                  input logic [N_REQ-1:0] oh);
    logic [2*RQ_NP-1:0][L1_REQ_W-1:0] t;
    t[0] = '0;
    for (int i = 0; i < RQ_NP; i++)
      t[RQ_NP + i] = (i < N_REQ) ? d[(i < N_REQ) ? i : 0] & {L1_REQ_W{oh[(i < N_REQ) ? i : 0]}} : '0;
    for (int i = RQ_NP - 1; i >= 1; i--) t[i] = t[2*i] | t[2*i+1];
    req_mux = t[1];
  endfunction
  function automatic logic [L1_RSP_W-1:0] rsp_mux(input logic [N_BANK-1:0][L1_RSP_W-1:0] d,
                                                  input logic [N_BANK-1:0] oh);
    logic [2*RS_NP-1:0][L1_RSP_W-1:0] t;
    t[0] = '0;
    for (int i = 0; i < RS_NP; i++)
      t[RS_NP + i] = (i < N_BANK) ? d[(i < N_BANK) ? i : 0] & {L1_RSP_W{oh[(i < N_BANK) ? i : 0]}} : '0;
    for (int i = RS_NP - 1; i >= 1; i--) t[i] = t[2*i] | t[2*i+1];
    rsp_mux = t[1];
  endfunction

  logic [N_REQ-1:0]             is_wr, is_pf;
  logic [N_REQ-1:0][BANK_W-1:0] rbank;
  for (genvar r = 0; r < N_REQ; r++) begin : g_dec
    gmt_pkg::l1_req_t q;
    assign q = req_i[r];
    assign is_wr[r] = q.write;
    assign is_pf[r] = q.pf;
    assign rbank[r] = bank_of(q.addr);
  end

  // ---- store arbiter
  // Round robin as two find-first-set trees (gmt_rr_pick). The loop it replaced took
  // (rr + i) % N_REQ, a divider for an N_REQ that is not a power of 2, ahead of an N_REQ-long
  // priority chain, and led the L1's worst path into the WCB.
  logic [REQ_W-1:0]  st_rr, st_sel;
  logic [N_REQ-1:0]  st_oh, st_m, st_mcur, st_mnxt;   // st_m: st_rr's mask, registered
  logic              st_any, ins_ready, st_acc;
  gmt_pkg::l1_req_t  st_q;
  logic [BANK_W-1:0] st_bank;
  gmt_rr_pick #(.N(N_REQ), .W(REQ_W)) u_st_pick (
    .v_i(req_valid_i & is_wr), .rr_i(st_rr), .mask_i(st_m), .any_o(st_any), .oh_o(st_oh),
    .sel_o(st_sel), .cur_o(st_mcur), .nxt_o(st_mnxt));
  assign st_q = req_mux(req_i, st_oh);
  assign st_bank = bank_of(st_q.addr);

  // ---- banks
  logic [N_BANK-1:0]             b_rd_ready, b_st_ready, b_rsp_v, b_rsp_pop, b_flush, b_fill;
  logic [N_BANK-1:0]             b_o1, b_o2, b_o3;
  logic [N_BANK-1:0][REQ_W-1:0]  b_rsp_rid;
  logic [N_BANK-1:0][L1_RSP_W-1:0] b_rsp;
  logic [N_BANK-1:0][LINE_W-1:0] b_line;
  logic [N_BANK-1:0]             b_pend, b_any;
  logic [N_BANK-1:0][NG_CTX-1:0][MSHR_W:0] b_dm;
  logic [N_BANK-1:0][NG_CTX-1:0]  b_hit, b_miss, b_err, b_rdb;
  logic [N_BANK-1:0][GCTX_W-1:0]  b_fillc;

  logic [N_BANK-1:0][N_REQ-1:0]  b_oh;
  for (genvar b = 0; b < N_BANK; b++) begin : g_bank
    logic [REQ_W-1:0] rr, sel, d_sel, p_sel;
    logic [N_REQ-1:0] dv, pv, d_oh, p_oh, oh, m, d_mcur, d_mnxt, p_mnxt;   // m: rr's mask, registered
    logic             any, d_any, p_any, st_here;
    gmt_pkg::l1_req_t rq, sq_i;
    gmt_pkg::l1_rsp_t rs;
    gmt_pkg::gctx_t             fc;
    // demand reads before prefetches, round robin within each
    always_comb begin
      for (int k = 0; k < N_REQ; k++) begin
        dv[k] = req_valid_i[k] && !is_wr[k] && rbank[k] == BANK_W'(b) && !is_pf[k];
        pv[k] = req_valid_i[k] && !is_wr[k] && rbank[k] == BANK_W'(b) && is_pf[k];
      end
    end
    gmt_rr_pick #(.N(N_REQ), .W(REQ_W)) u_dem (
      .v_i(dv), .rr_i(rr), .mask_i(m), .any_o(d_any), .oh_o(d_oh), .sel_o(d_sel), .cur_o(d_mcur),
      .nxt_o(d_mnxt));
    gmt_rr_pick #(.N(N_REQ), .W(REQ_W)) u_pf (   // shares rr, so its cur_o is d_mcur
      .v_i(pv), .rr_i(rr), .mask_i(m), .any_o(p_any), .oh_o(p_oh), .sel_o(p_sel), .cur_o(),
      .nxt_o(p_mnxt));
    assign any = d_any || p_any;
    assign sel = d_any ? d_sel : p_sel;
    assign oh = d_any ? d_oh : p_oh;
    assign rq = req_mux(req_i, oh);
    assign b_any[b] = any;
    assign b_oh[b] = oh;
    assign st_here = st_any && ins_ready && (st_bank == BANK_W'(b));
    assign sq_i = st_q;
    assign b_rsp[b] = rs;
    assign b_fillc[b] = GCTX_W'(fc);
    gmt_l1_bank u_bank (
      .clk_i, .rst_ni, .rd_valid_i(any), .rd_req_i(rq), .rd_rid_i(sel), .rd_ready_o(b_rd_ready[b]),
      .st_valid_i(st_here), .st_req_i(sq_i), .st_ready_o(b_st_ready[b]),
      .waymask_i, .inval_i, .rsp_valid_o(b_rsp_v[b]), .rsp_rid_o(b_rsp_rid[b]), .rsp_o(rs),
      .rsp_pop_i(b_rsp_pop[b]), .look_line_o(b_line[b]), .look_pend_i(b_pend[b]),
      .flush_req_o(b_flush[b]), .ar_valid_o(ar_valid_o[b]), .ar_addr_o(ar_addr_o[b]),
      .ar_ready_i(ar_ready_i[b]), .r_valid_i(r_valid_i[b]), .r_data_i, .r_last_i, .r_err_i,
      .r_ready_o(r_ready_o[b]), .dm_o(b_dm[b]), .rd_busy_o(b_rdb[b]), .hit_o(b_hit[b]), .miss_o(b_miss[b]),
      .fill_o(b_fill[b]), .fill_ctx_o(fc), .err_o(b_err[b]), .a_o1_o(b_o1[b]), .a_o2_o(b_o2[b]),
      .a_o3_o(b_o3[b]));
    always_ff @(posedge clk_i) begin
      if (!rst_ni) begin
        rr <= '0;
        m  <= '1;
      end else begin
        if (b_rd_ready[b] && any) rr <= (int'(sel) == N_REQ - 1) ? '0 : sel + 1'b1;
        m <= (b_rd_ready[b] && any) ? (d_any ? d_mnxt : p_mnxt) : d_mcur;
      end
    end
  end
  assign st_acc = |b_st_ready;
  assign assert_o = {|b_o3, |b_o2, |b_o1};

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      st_rr <= '0;
      st_m  <= '1;
    end else begin
      if (st_acc) st_rr <= (int'(st_sel) == N_REQ - 1) ? '0 : st_sel + 1'b1;
      st_m <= st_acc ? st_mnxt : st_mcur;
    end
  end

  always_comb begin
    for (int r = 0; r < N_REQ; r++) begin
      logic [N_BANK:0] g;
      for (int b = 0; b < N_BANK; b++) g[b] = b_rd_ready[b] && b_any[b] && b_oh[b][r];
      g[N_BANK] = st_acc && st_oh[r];
      req_ready_o[r] = |g;
    end
  end

  // ---- response arbitration, per requester
  logic [N_REQ-1:0][BANK_W-1:0] p_rr;
  logic [N_REQ-1:0][BANK_W-1:0] p_sel;
  logic [N_REQ-1:0][N_BANK-1:0] p_oh, p_m, p_mcur, p_mnxt;   // p_m: p_rr's masks, registered
  for (genvar r = 0; r < N_REQ; r++) begin : g_rsp
    logic [N_BANK-1:0] v;
    always_comb begin
      for (int k = 0; k < N_BANK; k++) v[k] = b_rsp_v[k] && b_rsp_rid[k] == REQ_W'(r);
    end
    gmt_rr_pick #(.N(N_BANK), .W(BANK_W)) u_pick (
      .v_i(v), .rr_i(p_rr[r]), .mask_i(p_m[r]), .any_o(rsp_valid_o[r]), .oh_o(p_oh[r]),
      .sel_o(p_sel[r]), .cur_o(p_mcur[r]), .nxt_o(p_mnxt[r]));
    assign rsp_o[r] = rsp_mux(b_rsp, p_oh[r]);
  end
  always_comb begin
    for (int k = 0; k < N_BANK; k++) begin
      logic [N_REQ-1:0] pp;
      for (int r = 0; r < N_REQ; r++) pp[r] = rsp_valid_o[r] && p_oh[r][k];
      b_rsp_pop[k] = |pp;
    end
  end
  always_ff @(posedge clk_i) begin
    for (int r = 0; r < N_REQ; r++) begin
      if (!rst_ni) begin
        p_rr[r] <= '0;
        p_m[r]  <= '1;
      end else begin
        if (rsp_valid_o[r]) p_rr[r] <= (int'(p_sel[r]) == N_BANK - 1) ? '0 : BANK_W'(p_sel[r] + 1'b1);
        p_m[r] <= rsp_valid_o[r] ? p_mnxt[r] : p_mcur[r];
      end
    end
  end

  // ---- WCB
  logic w_err;
  gmt_pkg::gctx_t w_err_ctx;
  gmt_l1_wcb u_wcb (
    .clk_i, .rst_ni, .ins_probe_i(st_any), .ins_addr_i(st_q.addr), .ins_ctx_i(st_q.ctx),
    .ins_ready_o(ins_ready), .ins_fire_i(st_acc), .ins_wdata_i(st_q.wdata), .ins_be_i(st_q.be),
    .look_line_i(b_line), .look_pend_o(b_pend), .flush_req_i(b_flush), .drain_i, .busy_o(wcb_busy_o),
    .err_o(w_err), .err_ctx_o(w_err_ctx), .wr_bytes_v_o, .wr_bytes_ctx_o, .wr_bytes_o,
    .aw_valid_o, .aw_addr_o, .aw_ready_i, .w_valid_o, .w_data_o, .w_strb_o, .w_last_o, .w_ready_i,
    .b_valid_i, .b_err_i);

  // ---- per-context status: OR trees and adder trees over the banks
  for (genvar c = 0; c < NG_CTX; c++) begin : g_cstat
    logic [N_BANK-1:0] h, m, f, rb, e, d;
    always_comb begin
      for (int b = 0; b < N_BANK; b++) begin
        h[b] = b_hit[b][c];
        m[b] = b_miss[b][c];
        f[b] = b_fill[b] && (b_fillc[b] == GCTX_W'(c));
        rb[b] = b_rdb[b][c];
        e[b] = b_err[b][c];
        d[b] = (b_dm[b][c] != '0);
      end
    end
    gmt_popcnt #(.N(N_BANK), .W(BANK_C_W)) u_hit (.v_i(h), .cnt_o(hit_o[c]));
    gmt_popcnt #(.N(N_BANK), .W(BANK_C_W)) u_miss (.v_i(m), .cnt_o(miss_o[c]));
    gmt_popcnt #(.N(N_BANK), .W(BANK_C_W)) u_fill (.v_i(f), .cnt_o(fill_o[c]));
    assign rd_busy_o[c] = |rb;
    assign err_o[c] = (w_err && (w_err_ctx == GCTX_W'(c))) || (|e);
    assign dm_any_o[c] = |d;
  end
endmodule
