// Chain of PEs (spec 7): head and tail routing, group ports, barrier and status trees.
// freeze, cur_ctx, reset of PE status, and the barrier travel through registered trees of 2 stages
// (spec 13.5). Each PE holds its own copy of cur_ctx's second stage, so its context-select fan-out
// starts at a flop inside the PE. Every status tree (issue, pipeline empty, halted, idle, FP flags,
// bundles, fault) takes its first stage per PE, before the reduction over the chain: the reduction
// spans the die, so it gets a cycle of its own.
//
// Slices (spec/batched.md): the chain is N_SLICE slices of SL_PE PEs, each with its own head, tail
// FIFO, trees, and status. With split_i set each slice runs alone. With it clear the slices are
// joined: the last PE of a slice feeds the first of the next, every PE follows slice 0's freeze,
// cur_ctx, and start, slice 0's head feeds PE0, the last slice's tail FIFO is slice 0's tail, and
// slice 0's status covers every PE. freeze_o and cur_ctx_o are each slice's own tree, for its AC,
// stream engines, and loop FIFO, which a joined slice other than 0 never unfreezes.
import gmt_pkg::*;
module gmt_pe_array (
  input  logic                     clk_i,
  input  logic                     rst_ni,
  input  logic                     split_i,
  input  logic [N_SLICE-1:0]       freeze_i,
  input  gmt_pkg::ctx_t [N_SLICE-1:0] cur_ctx_i,
  output logic [N_SLICE-1:0]       freeze_o,
  output gmt_pkg::ctx_t [N_SLICE-1:0] cur_ctx_o,
  // per slice, as that slice's PEs see them (joined: slice 0's for every slice)
  input  logic [N_SLICE-1:0][N_CTX-1:0]       ctx_clear_i,
  input  logic [N_SLICE-1:0][N_CTX-1:0]       ctx_cancel_i,
  input  logic [N_SLICE-1:0][N_CTX-1:0][9:0]  kmode_i,
  input  logic [N_SLICE-1:0][N_CTX-1:0][15:0] spm_base_i,
  input  logic [N_SLICE-1:0][N_CTX-1:0][15:0] spm_size_i,
  input  logic [N_SLICE-1:0][N_CTX-1:0][31:0] mem_base_i,
  input  logic [N_SLICE-1:0][N_CTX-1:0][31:0] mem_size_i,
  input  logic [N_SLICE-1:0][N_CTX-1:0]       ld_ctrl_we_i,
  input  logic [N_SLICE-1:0][N_CTX-1:0]       ld_comp_we_i,
  input  logic [N_SLICE-1:0][N_CTX-1:0]       ld_lut_we_i,
  input  logic [LD_A_W-1:0]         ld_addr_i,
  input  logic [127:0]             ld_data_i,
  input  logic [N_SLICE-1:0]       start_i,
  input  gmt_pkg::ctx_t [N_SLICE-1:0] start_ctx_i,
  input  logic [N_SLICE-1:0][15:0] start_pc_i,
  // head and tail, per slice
  output logic [N_SLICE-1:0]       head_credit_o,
  input  logic [N_SLICE-1:0]       head_push_i,
  input  logic [N_SLICE-1:0][31:0] head_data_i,
  output logic [N_SLICE-1:0]       tail_valid_o,
  output logic [N_SLICE-1:0][31:0] tail_data_o,
  input  logic [N_SLICE-1:0]       tail_pop_i,
  // L1 group ports: requests carry global contexts
  output logic [N_BANK-1:0]        req_valid_o,
  output logic [N_BANK-1:0][L1_REQ_W-1:0] req_o,
  input  logic [N_BANK-1:0]        req_ready_i,
  input  logic [N_BANK-1:0]        rsp_valid_i,
  input  logic [N_BANK-1:0][L1_RSP_W-1:0] rsp_i,
  // status per slice, after the trees
  output logic [N_SLICE-1:0]       issued_o,
  output logic [N_SLICE-1:0][PE_W:0] bundles_o,
  output logic [N_SLICE-1:0]       pipe_empty_o,
  output logic [N_SLICE-1:0][N_CTX-1:0] all_halted_o,
  output logic [N_SLICE-1:0][N_CTX-1:0] all_idle_o,
  output logic [N_SLICE-1:0][N_CTX-1:0][2:0] fp_o,
  output logic [N_SLICE-1:0]       fault_o,
  output logic [N_SLICE-1:0][3:0]  fault_code_o,
  output logic [N_SLICE-1:0][15:0] fault_pc_o
);
  function automatic gmt_pkg::gctx_t gctx(input int s, input gmt_pkg::ctx_t c);  // slice s, context c
    gctx = GCTX_W'(s * N_CTX + int'(c));
  endfunction
  function automatic gmt_pkg::ctx_t lctx(input gmt_pkg::gctx_t g);   // the context within its slice
    lctx = CTX_W'(int'(g) % N_CTX);
  endfunction
  // ---- global signal trees: each slice's own, and the one its PEs follow
  logic [N_SLICE-1:0] freeze_q, pe_freeze;
  gmt_pkg::ctx_t [N_SLICE-1:0] cur_q, pe_cq, pe_cur;
  logic [N_SLICE-1:0] start_q, start_q2;
  gmt_pkg::ctx_t [N_SLICE-1:0] start_ctx_q, start_ctx_q2;
  logic [N_SLICE-1:0][15:0] start_pc_q, start_pc_q2;
  always_ff @(posedge clk_i) begin
    for (int s = 0; s < N_SLICE; s++) begin
      int f;
      f = (split_i || s == 0) ? s : 0;
      if (!rst_ni) begin
        freeze_q[s] <= 1'b1;
        freeze_o[s] <= 1'b1;
        cur_q[s] <= '0;
        cur_ctx_o[s] <= '0;
        start_q[s] <= 1'b0;
        start_q2[s] <= 1'b0;
      end else begin
        freeze_q[s] <= freeze_i[s];
        freeze_o[s] <= freeze_q[s];
        cur_q[s] <= cur_ctx_i[s];
        cur_ctx_o[s] <= cur_q[s];
        start_q[s] <= start_i[f];
        start_q2[s] <= start_q[s];
      end
      start_ctx_q[s] <= start_ctx_i[f];
      start_ctx_q2[s] <= start_ctx_q[s];
      start_pc_q[s] <= start_pc_i[f];
      start_pc_q2[s] <= start_pc_q[s];
    end
  end
  // slice 0's PEs follow its own tree; a joined slice's PEs follow slice 0's
  assign pe_freeze[0] = freeze_o[0];
  assign pe_cq[0] = cur_q[0];
  assign pe_cur[0] = cur_ctx_o[0];
  for (genvar s = 1; s < N_SLICE; s++) begin : g_follow
    logic fq, fo;
    gmt_pkg::ctx_t cq, co;
    always_ff @(posedge clk_i) begin
      if (!rst_ni) begin
        fq <= 1'b1;
        fo <= 1'b1;
        cq <= '0;
        co <= '0;
      end else begin
        fq <= split_i ? freeze_i[s] : freeze_i[0];
        fo <= fq;
        cq <= split_i ? cur_ctx_i[s] : cur_ctx_i[0];
        co <= cq;
      end
    end
    assign pe_freeze[s] = fo;
    assign pe_cq[s] = cq;
    assign pe_cur[s] = co;
  end

  // ---- chain. i_*: into a PE's link FIFO; o_*: out of a PE; t_*: into a slice's tail FIFO.
  logic [N_PE-1:0]       i_credit, i_rsv, i_push, o_credit, o_rsv, o_push;
  logic [N_PE-1:0][31:0] i_data, o_data;
  logic [N_SLICE-1:0]       t_credit, t_rsv, t_push;
  logic [N_SLICE-1:0][31:0] t_data;

  for (genvar p = 0; p < N_PE; p++) begin : g_link
    localparam int S = p / SL_PE;
    localparam int K = p % SL_PE;
    // into PE p
    if (K != 0) begin : g_mid
      assign i_rsv[p] = o_rsv[p-1];
      assign i_push[p] = o_push[p-1];
      assign i_data[p] = o_data[p-1];
    end else if (S == 0) begin : g_head0
      assign i_rsv[p] = head_push_i[0];
      assign i_push[p] = head_push_i[0];
      assign i_data[p] = head_data_i[0];
      assign head_credit_o[0] = i_credit[p];
    end else begin : g_join_in
      assign i_rsv[p] = split_i ? head_push_i[S] : o_rsv[p-1];
      assign i_push[p] = split_i ? head_push_i[S] : o_push[p-1];
      assign i_data[p] = split_i ? head_data_i[S] : o_data[p-1];
      assign head_credit_o[S] = split_i && i_credit[p];
    end
    // out of PE p
    if (K != SL_PE - 1) begin : g_next
      assign o_credit[p] = i_credit[p+1];
    end else if (S == N_SLICE - 1) begin : g_tail_last
      assign o_credit[p] = t_credit[S];
      assign t_rsv[S] = o_rsv[p];
      assign t_push[S] = o_push[p];
      assign t_data[S] = o_data[p];
    end else begin : g_join_out
      assign o_credit[p] = split_i ? t_credit[S] : i_credit[p+1];
      assign t_rsv[S] = split_i && o_rsv[p];
      assign t_push[S] = split_i && o_push[p];
      assign t_data[S] = o_data[p];
    end
  end

  logic [N_PE-1:0]                 p_issued, p_bundle, p_empty, p_fault;
  logic [N_PE-1:0][N_CTX-1:0]      p_halted, p_idle;
  logic [N_PE-1:0][N_CTX-1:0][2:0] p_fp;
  logic [N_PE-1:0][3:0]            p_code;
  logic [N_PE-1:0][15:0]           p_pc;
  logic [N_PE-1:0]                 p_req_v, p_req_r;
  logic [N_PE-1:0][L1_REQ_W-1:0]   p_req;

  for (genvar p = 0; p < N_PE; p++) begin : g_pe
    localparam int S = p / SL_PE;
    gmt_pkg::l1_req_t rq;
    gmt_pkg::l1_rsp_t rs;
    logic rs_v;
    logic [PE_W-1:0] id;
    gmt_pkg::ctx_t rs_c;
    assign rs = rsp_i[p / 4];
    assign rs_c = lctx(rs.ctx);
    assign rs_v = rsp_valid_i[p / 4] && (rs.tag[5:4] == 2'(p % 4));
    assign p_req[p] = rq;
    assign id = split_i ? PE_W'(p % SL_PE) : PE_W'(p);
    gmt_pe u_pe (
      .clk_i, .rst_ni, .split_i, .pe_id_i(id), .cur_ctx_nx_i(pe_cq[S]), .freeze_i(pe_freeze[S]),
      .ctx_clear_i(ctx_clear_i[S]), .ctx_cancel_i(ctx_cancel_i[S]), .kmode_i(kmode_i[S]),
      .spm_base_i(spm_base_i[S]), .spm_size_i(spm_size_i[S]), .mem_base_i(mem_base_i[S]),
      .mem_size_i(mem_size_i[S]), .ld_ctrl_we_i(ld_ctrl_we_i[S]), .ld_comp_we_i(ld_comp_we_i[S]),
      .ld_lut_we_i(ld_lut_we_i[S]), .ld_addr_i, .ld_data_i,
      .start_i(start_q2[S]), .start_ctx_i(start_ctx_q2[S]), .start_pc_i(start_pc_q2[S]),
      .li_credit_o(i_credit[p]), .li_rsv_i(i_rsv[p]), .li_push_i(i_push[p]), .li_data_i(i_data[p]),
      .lo_credit_i(o_credit[p]), .lo_rsv_o(o_rsv[p]), .lo_push_o(o_push[p]),
      .lo_data_o(o_data[p]),
      .req_valid_o(p_req_v[p]), .req_o(rq), .req_ready_i(p_req_r[p]),
      .rsp_valid_i(rs_v), .rsp_ctx_i(rs_c), .rsp_slot_i(rs.tag[2:0]), .rsp_data_i(rs.data),
      .issued_o(p_issued[p]), .bundle_o(p_bundle[p]), .pipe_empty_o(p_empty[p]),
      .ctrl_halted_o(p_halted[p]), .idle_o(p_idle[p]), .fault_o(p_fault[p]),
      .fault_code_o(p_code[p]), .fault_pc_o(p_pc[p]), .fp_o(p_fp[p]));
  end

  // ---- tail FIFOs, one after each slice's last PE
  logic [N_SLICE-1:0]       tv, tp;
  logic [N_SLICE-1:0][31:0] td;
  for (genvar s = 0; s < N_SLICE; s++) begin : g_tail
    gmt_link_fifo u_tail (
      .clk_i, .rst_ni, .cur_ctx_i(pe_cur[s]), .nxt_ctx_i(pe_cq[s]), .ctx_clear_i(ctx_clear_i[s]),
      .credit_o(t_credit[s]), .rsv_i(t_rsv[s]), .push_i(t_push[s]), .data_i(t_data[s]),
      .valid_o(tv[s]), .head_o(td[s]), .pop_i(tp[s]));
  end
  if (N_SLICE == 1) begin : g_tail1
    assign tail_valid_o[0] = tv[0];
    assign tail_data_o[0] = td[0];
    assign tp[0] = tail_pop_i[0];
  end else begin : g_tailn
    // joined, the last slice's tail FIFO is slice 0's tail
    assign tail_valid_o[0] = split_i ? tv[0] : tv[N_SLICE-1];
    assign tail_data_o[0] = split_i ? td[0] : td[N_SLICE-1];
    assign tp[0] = split_i && tail_pop_i[0];
    for (genvar s = 1; s < N_SLICE; s++) begin : g_t
      assign tail_valid_o[s] = split_i && tv[s];
      assign tail_data_o[s] = td[s];
      if (s == N_SLICE - 1) begin : g_last
        assign tp[s] = split_i ? tail_pop_i[s] : tail_pop_i[0];
      end else begin : g_mid
        assign tp[s] = split_i && tail_pop_i[s];
      end
    end
  end

  // ---- group ports: 4 PEs, round robin. A request's context becomes global here.
  for (genvar g = 0; g < N_BANK; g++) begin : g_grp
    localparam int S = g / SL_BANK;
    logic [1:0] rr, sel;
    logic       any;
    always_comb begin
      sel = rr;
      any = 1'b0;
      for (int i = 3; i >= 0; i--) begin
        logic [1:0] k;
        k = rr + 2'(i);
        if (p_req_v[g*4 + 32'(k)]) begin
          sel = k;
          any = 1'b1;
        end
      end
    end
    gmt_pkg::l1_req_t q;
    always_comb begin
      q = p_req[g*4 + 32'(sel)];
      q.tag = {sel, 1'b0, q.tag[2:0]};
      q.ctx = gctx(split_i ? S : 0, lctx(q.ctx));
      for (int i = 0; i < 4; i++) p_req_r[g*4 + i] = req_ready_i[g] && any && (sel == 2'(i));
    end
    assign req_valid_o[g] = any;
    assign req_o[g] = q;
    always_ff @(posedge clk_i) begin
      if (!rst_ni) rr <= 2'd0;
      else if (any && req_ready_i[g]) rr <= sel + 2'd1;
    end
  end

  // ---- status trees, 2 stages
  // First stage per PE, so a PE's issue, fault, or pipeline logic does not chain into a reduction
  // over the chain in one cycle. The second stage is the output register after the reduction: over
  // each slice, and for slice 0 when the slices are joined, over all of them.
  logic [N_PE-1:0]                 p_issued_q, p_bundle_q, p_empty_q, p_fault_q;
  logic [N_PE-1:0][N_CTX-1:0]      p_halted_q, p_idle_q;
  logic [N_PE-1:0][N_CTX-1:0][2:0] p_fp_q;
  logic [N_PE-1:0][3:0]            p_code_q;
  logic [N_PE-1:0][15:0]           p_pc_q;
  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      p_issued_q <= '0;
      p_bundle_q <= '0;
      p_empty_q <= '0;
      p_fault_q <= '0;
      p_halted_q <= '0;
      p_idle_q <= '0;
      p_fp_q <= '0;
    end else begin
      p_issued_q <= p_issued;
      p_bundle_q <= p_bundle;
      p_empty_q <= p_empty;
      p_fault_q <= p_fault;
      p_halted_q <= p_halted;
      p_idle_q <= p_idle;
      p_fp_q <= p_fp;
    end
    p_code_q <= p_code;
    p_pc_q <= p_pc;
  end
  logic [N_SLICE-1:0][N_CTX-1:0] halted_c, idle_c;
  logic [N_SLICE-1:0][N_CTX-1:0][2:0] fp_c;
  logic [N_SLICE-1:0][PE_W:0] bund_c;
  logic [N_SLICE-1:0] fault_c, issued_c, empty_c;
  logic [N_SLICE-1:0][3:0] code_c;
  logic [N_SLICE-1:0][15:0] pc_c;
  always_comb begin
    for (int s = 0; s < N_SLICE; s++) begin
      halted_c[s] = '1;
      idle_c[s] = '1;
      fp_c[s] = '0;
      bund_c[s] = '0;
      fault_c[s] = 1'b0;
      issued_c[s] = 1'b0;
      empty_c[s] = 1'b1;
      code_c[s] = 4'd0;
      pc_c[s] = 16'd0;
      for (int k = SL_PE - 1; k >= 0; k--) begin
        int p;
        p = s * SL_PE + k;
        for (int c = 0; c < N_CTX; c++) begin
          halted_c[s][c] = halted_c[s][c] & p_halted_q[p][c];
          idle_c[s][c] = idle_c[s][c] & p_idle_q[p][c];
          fp_c[s][c] = fp_c[s][c] | p_fp_q[p][c];
        end
        issued_c[s] = issued_c[s] | p_issued_q[p];
        empty_c[s] = empty_c[s] & p_empty_q[p];
        bund_c[s] = bund_c[s] + (PE_W+1)'(p_bundle_q[p]);
        if (p_fault_q[p]) begin
          fault_c[s] = 1'b1;
          code_c[s] = p_code_q[p];
          pc_c[s] = p_pc_q[p];
        end
      end
    end
  end
  // joined: slice 0 reports every PE. The fault of the lowest-numbered PE wins, as within a slice.
  logic [N_CTX-1:0] halted_j, idle_j;
  logic [N_CTX-1:0][2:0] fp_j;
  logic issued_j, empty_j;
  logic [PE_W:0] bund_j;
  logic fault_j;
  logic [3:0] code_j;
  logic [15:0] pc_j;
  always_comb begin
    halted_j = '1;
    idle_j = '1;
    fp_j = '0;
    issued_j = 1'b0;
    empty_j = 1'b1;
    bund_j = '0;
    fault_j = 1'b0;
    code_j = 4'd0;
    pc_j = 16'd0;
    for (int s = N_SLICE - 1; s >= 0; s--) begin
      halted_j = halted_j & halted_c[s];
      idle_j = idle_j & idle_c[s];
      for (int c = 0; c < N_CTX; c++) fp_j[c] = fp_j[c] | fp_c[s][c];
      issued_j = issued_j | issued_c[s];
      empty_j = empty_j & empty_c[s];
      bund_j = bund_j + bund_c[s];
      if (fault_c[s]) begin
        fault_j = 1'b1;
        code_j = code_c[s];
        pc_j = pc_c[s];
      end
    end
  end
  always_ff @(posedge clk_i) begin
    for (int s = 0; s < N_SLICE; s++) begin
      logic j;
      j = (s == 0) && !split_i && (N_SLICE > 1);
      if (!rst_ni) begin
        issued_o[s] <= 1'b0;
        pipe_empty_o[s] <= 1'b0;
        fault_o[s] <= 1'b0;
        all_halted_o[s] <= '0;
        all_idle_o[s] <= '0;
        fp_o[s] <= '0;
        bundles_o[s] <= '0;
      end else begin
        issued_o[s] <= j ? issued_j : issued_c[s];
        pipe_empty_o[s] <= j ? empty_j : empty_c[s];
        fault_o[s] <= j ? fault_j : fault_c[s];
        all_halted_o[s] <= j ? halted_j : halted_c[s];
        all_idle_o[s] <= j ? idle_j : idle_c[s];
        fp_o[s] <= j ? fp_j : fp_c[s];
        bundles_o[s] <= j ? bund_j : bund_c[s];
      end
      fault_code_o[s] <= j ? code_j : code_c[s];
      fault_pc_o[s] <= j ? pc_j : pc_c[s];
    end
  end

`ifdef GMT_ASSERT
  gmt_pkg::ctx_t [N_SLICE-1:0] cur_prev;
  always_ff @(posedge clk_i) begin
    for (int s = 0; s < N_SLICE; s++) begin
      logic emp;
      emp = 1'b1;
      for (int k = 0; k < SL_PE; k++) emp = emp & p_empty[s * SL_PE + k];
      cur_prev[s] <= pe_cur[s];
      if (rst_ni) begin
        assert (cur_prev[s] == pe_cur[s] || (emp && pe_freeze[s])) else $fatal(1, "cur_ctx flipped with a pipeline busy");
      end
    end
  end
`endif
endmodule
