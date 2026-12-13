// Array controller (spec 3.1, 6, 7): the task's top-level program, one instance, banked per context.
import gmt_pkg::*;
module gmt_ac (
  input  logic                        clk_i,
  input  logic                        rst_ni,
  input  logic                        split_i,   // slices split: ACSR N_PE reads the slice's PE count
  input  gmt_pkg::ctx_t                        cur_ctx_i,
  input  logic                        freeze_i,
  input  logic [N_CTX-1:0]            ctx_clear_i,
  input  logic [N_CTX-1:0]            ld_we_i,
  input  logic [AC_CTRL_A_W-1:0]      ld_addr_i,
  input  logic [63:0]                 ld_data_i,
  input  logic [N_CTX-1:0][6:0][31:0] args_i,
  input  logic [N_CTX-1:0][31:0]      mem_base_i,
  input  logic [N_CTX-1:0][31:0]      mem_size_i,
  // chain
  input  logic                        head_credit_i,
  output logic                        head_push_o,
  output logic [31:0]                 head_data_o,
  input  logic                        tail_valid_i,
  input  logic [31:0]                 tail_data_i,
  output logic                        tail_pop_o,
  output logic [N_CTX-1:0][1:0]       linkcfg_o,
  // loop FIFO
  input  logic                        loop_out_valid_i,
  input  logic [31:0]                 loop_out_data_i,
  output logic                        loop_out_pop_o,
  input  logic                        loop_in_ready_i,
  output logic                        loop_in_valid_o,
  output logic [31:0]                 loop_in_data_o,
  // stream engines
  output logic                        hs_push_o,
  output logic                        hs_hdr_o,
  output logic [31:0]                 hs_hdrw_o,
  output logic [31:0]                 hs_addr_o,
  output logic [31:0]                 hs_cnt_o,
  input  logic                        hs_full_i,
  output logic                        ts_push_o,
  output logic [31:0]                 ts_addr_o,
  output logic [31:0]                 ts_cnt_o,
  output logic [31:0]                 ts_skip_o,
  input  logic                        ts_full_i,
  input  logic [N_CTX-1:0]            hs_idle_i,
  input  logic [N_CTX-1:0]            ts_idle_i,
  // L1 through the HS requester
  output logic                        m_valid_o,
  output gmt_pkg::l1_req_t            m_req_o,
  input  logic                        m_ready_i,
  input  logic                        m_rsp_valid_i,
  input  gmt_pkg::ctx_t                        m_rsp_ctx_i,
  input  logic [127:0]                m_rsp_data_i,
  // PE control
  output logic                        pe_start_o,
  output gmt_pkg::ctx_t                        pe_start_ctx_o,
  output logic [15:0]                 pe_start_pc_o,
  input  logic [N_CTX-1:0]            all_halted_i,
  input  logic [N_CTX-1:0]            all_idle_i,
  input  logic [N_CTX-1:0]            l1_inq_st_i,   // an L1 request slice holds a store of the context
  input  logic [N_CTX-1:0][2:0]       fp_i,
  // scheduler
  output logic                        issued_o,
  output logic                        yield_o,
  output logic                        halt_o,
  output logic                        fault_o,
  output logic [3:0]                  fault_code_o,
  output logic [15:0]                 fault_pc_o,
  output logic [N_CTX-1:0][31:0]      pc_o,
  output logic [N_CTX-1:0][31:0]      result0_o,
  output logic [N_CTX-1:0][31:0]      result1_o,
  output logic [N_CTX-1:0][31:0]      result_code_o
);
  gmt_pkg::mv_t mv0, mv1;
  logic [1:0][31:0] src_data, wdata;
  logic [1:0]       src_rdy, dst_rdy;
  logic             mrd_req, mrd_ack, commit, sp_rdy, env_illegal, env_window;
  logic [3:0]       mrd_loc;
  logic [31:0]      mrd_addr, mrd_data;
  logic [4:0]       sp_op;
  logic [15:0]      sp_imm;
  logic [15:0][31:0] arf;
  logic [N_CTX-1:0] halted;

  gmt_ctrl_core #(.IS_AC(1'b1)) u_core (
    .clk_i, .rst_ni, .cur_ctx_i, .freeze_i, .ctx_clear_i, .ld_we_i, .ld_addr_i, .ld_data_i,
    .start_i(1'b0), .start_ctx_i('0), .start_pc_i(16'd0), .halted_o(halted), .pc_o(pc_o),
    .mv0_o(mv0), .mv1_o(mv1), .src_data_i(src_data), .src_rdy_i(src_rdy), .dst_rdy_i(dst_rdy),
    .dst_go_i(dst_rdy),
    .wdata_o(wdata), .mrd_req_o(mrd_req), .mrd_want_o(), .mrd_loc_o(mrd_loc), .mrd_addr_o(mrd_addr),
    .mrd_ack_i(mrd_ack), .mrd_data_i(mrd_data), .commit_o(commit), .go_o(), .sp_op_o(sp_op),
    .sp_imm_o(sp_imm), .sp_rdy_i(sp_rdy), .arf_o(arf), .env_illegal_i(env_illegal),
    .env_window_i(env_window), .env_comp_i(1'b0), .fault_o(fault_o), .fault_code_o(fault_code_o));

  assign issued_o = commit;
  assign fault_pc_o = 16'(pc_o[cur_ctx_i]);
  assign yield_o = commit && (sp_op == C_YIELD);
  assign halt_o = commit && (sp_op == C_HALT);

  // ---- banked environment state
  logic [N_CTX-1:0][1:0]  linkcfg;
  logic [N_CTX-1:0][31:0] res0, res1, resc;
  assign linkcfg_o = linkcfg;
  assign result0_o = res0;
  assign result1_o = res1;
  assign result_code_o = resc;
  logic head_loop, tail_loop;
  assign head_loop = linkcfg[cur_ctx_i][0];
  assign tail_loop = linkcfg[cur_ctx_i][1];

  // Do len words from byte a fit in the window [b, b + s)? As in gmt_pe: the length is compared
  // with the words left between a and the window top, so no length can wrap the check.
  function automatic logic win_ok(input logic [31:0] a, input logic [31:0] len, input logic [31:0] b,
                                  input logic [31:0] s);
    logic [32:0] top, room;
    top  = {1'b0, b} + {1'b0, s};
    room = (top - {1'b0, a}) >> 2;  // below 2^30 whenever b <= a <= top
    win_ok = (len == 32'd0) || ((a >= b) && ({1'b0, a} <= top) && ({1'b0, len} <= room));
  endfunction

  logic [2:0] fpc;
  assign fpc = fp_i[cur_ctx_i];
  function automatic logic [31:0] acsr_rd(input logic [5:0] r, input logic [6:0][31:0] a,
                                          input logic [1:0] lc, input logic [2:0] fl,
                                          input gmt_pkg::ctx_t cx);
    logic [31:0] v;
    v = 32'd0;
    if (r < 6'd7) v = a[r[2:0]];
    if (r == 6'd7) v = split_i ? 32'(SL_PE) : 32'(N_PE);
    if (r == 6'd8) v = {30'd0, lc};
    if (r == 6'd12) v = {29'd0, fl};
    if (r == 6'd13) v = 32'(cx);
    acsr_rd = v;
  endfunction

  // bundle-level views
  logic m0_tail, m1_tail, m0_loop, m1_loop, m0_head, m1_head, m0_lin, m1_lin, m0_st, m1_st, m0_cs, m1_cs;
  assign m0_tail = mv0.valid && mv0.src == L_TAIL;
  assign m1_tail = mv1.valid && mv1.src == L_TAIL;
  assign m0_loop = mv0.valid && mv0.src == L_LOOP;
  assign m1_loop = mv1.valid && mv1.src == L_LOOP;
  assign m0_head = mv0.valid && mv0.dst == L_HEAD;
  assign m1_head = mv1.valid && mv1.dst == L_HEAD;
  assign m0_lin  = mv0.valid && mv0.dst == L_LOOP;
  assign m1_lin  = mv1.valid && mv1.dst == L_LOOP;
  assign m0_st   = mv0.valid && mv0.dst == L_MEM;
  assign m1_st   = mv1.valid && mv1.dst == L_MEM;
  assign m0_cs   = mv0.valid && mv0.dst == L_ACSR;
  assign m1_cs   = mv1.valid && mv1.dst == L_ACSR;

  logic st_v;
  logic [31:0] st_addr, st_data;
  logic [3:0]  st_be;
  gmt_pkg::ctx_t        st_ctx;

  // barrier guard: wait out the registered PE start and status trees after PESTART
  logic [2:0] bar_wait;

  always_comb begin
    for (int s = 0; s < 2; s++) begin
      logic [3:0] sl, dl;
      logic [5:0] rr;
      sl = (s == 0) ? mv0.src : mv1.src;
      dl = (s == 0) ? mv0.dst : mv1.dst;
      rr = (s == 0) ? mv0.rreg : mv1.rreg;
      src_data[s] = 32'd0;
      src_rdy[s] = 1'b0;
      dst_rdy[s] = 1'b0;
      unique case (sl)
        L_TAIL: begin
          src_rdy[s] = tail_valid_i && ts_idle_i[cur_ctx_i];
          src_data[s] = tail_data_i;
        end
        L_LOOP: begin
          src_rdy[s] = loop_out_valid_i;
          src_data[s] = loop_out_data_i;
        end
        L_ACSR: begin
          src_rdy[s] = 1'b1;
          src_data[s] = acsr_rd(rr, args_i[cur_ctx_i], linkcfg[cur_ctx_i], fpc, cur_ctx_i);
        end
        default: ;
      endcase
      unique case (dl)
        L_HEAD: dst_rdy[s] = hs_idle_i[cur_ctx_i] && head_credit_i;
        L_LOOP: dst_rdy[s] = loop_in_ready_i;
        L_MEM:  dst_rdy[s] = !st_v;
        L_ACSR: dst_rdy[s] = 1'b1;
        default: ;
      endcase
    end
    sp_rdy = 1'b1;
    unique case (sp_op)
      // SYNC and PEWAIT need stores accepted by L1 (spec 8.8): out of the requesters and of the L1's
      // request slices (gmt_l1_inq).
      C_SYNC:    sp_rdy = hs_idle_i[cur_ctx_i] && ts_idle_i[cur_ctx_i] && !st_v && !l1_inq_st_i[cur_ctx_i];
      C_PESTART: sp_rdy = all_halted_i[cur_ctx_i] && (bar_wait == 3'd0);
      C_PEWAIT:  sp_rdy = all_idle_i[cur_ctx_i] && (bar_wait == 3'd0) && !l1_inq_st_i[cur_ctx_i];
      C_HS:      sp_rdy = !hs_full_i;
      C_TS:      sp_rdy = !ts_full_i;
      default:   sp_rdy = 1'b1;
    endcase
    env_illegal = 1'b0;
    if ((m0_head || m1_head || sp_op == C_HS) && head_loop) env_illegal = 1'b1;
    if ((m0_tail || m1_tail || sp_op == C_TS) && tail_loop) env_illegal = 1'b1;
    if (m0_cs && !(mv0.rreg >= 6'd8 && mv0.rreg <= 6'd11)) env_illegal = 1'b1;
    if (m1_cs && !(mv1.rreg >= 6'd8 && mv1.rreg <= 6'd11)) env_illegal = 1'b1;
    if (halted[cur_ctx_i]) env_illegal = 1'b0;
    env_window = 1'b0;
    if (mv0.valid && (mv0.src == L_MEM || mv0.dst == L_MEM) &&
        !win_ok(mv0.maddr, 32'd1, mem_base_i[cur_ctx_i], mem_size_i[cur_ctx_i])) env_window = 1'b1;
    if (mv1.valid && (mv1.src == L_MEM || mv1.dst == L_MEM) &&
        !win_ok(mv1.maddr, 32'd1, mem_base_i[cur_ctx_i], mem_size_i[cur_ctx_i])) env_window = 1'b1;
    if (sp_op == C_HS && !freeze_i && !halted[cur_ctx_i] &&
        !win_ok(arf[6], arf[7], mem_base_i[cur_ctx_i], mem_size_i[cur_ctx_i])) env_window = 1'b1;
    if (sp_op == C_TS && !freeze_i && !halted[cur_ctx_i] &&
        !win_ok(arf[8], arf[9], mem_base_i[cur_ctx_i], mem_size_i[cur_ctx_i])) env_window = 1'b1;
  end

  assign head_push_o = commit && (m0_head || m1_head);
  assign head_data_o = m0_head ? wdata[0] : wdata[1];
  assign tail_pop_o = commit && (m0_tail || m1_tail);
  assign loop_out_pop_o = commit && (m0_loop || m1_loop);
  assign loop_in_valid_o = commit && (m0_lin || m1_lin);
  assign loop_in_data_o = m0_lin ? wdata[0] : wdata[1];

  assign hs_push_o = commit && (sp_op == C_HS);
  assign hs_hdr_o = sp_imm[0];
  assign hs_hdrw_o = arf[5];
  assign hs_addr_o = arf[6];
  assign hs_cnt_o = arf[7];
  assign ts_push_o = commit && (sp_op == C_TS);
  assign ts_addr_o = arf[8];
  assign ts_cnt_o = arf[9];
  assign ts_skip_o = arf[10];
`ifdef GMT_TRACE
  always_ff @(posedge clk_i) if (rst_ni) begin
    if (hs_push_o) $display("A %0d %08x", cur_ctx_i,
      ((32'(sp_imm[0]) * 32'd31 + arf[5]) * 32'd31 + arf[6]) * 32'd31 + arf[7]);
    if (ts_push_o) $display("A %0d %08x", cur_ctx_i,
      ((32'd2 * 32'd31 + arf[8]) * 32'd31 + arf[9]) * 32'd31 + arf[10]);
  end
`endif
  assign pe_start_o = commit && (sp_op == C_PESTART);
  assign pe_start_ctx_o = cur_ctx_i;
  assign pe_start_pc_o = sp_imm;

  // ---- MEM port: one store buffer, per-context read state
  logic [N_CTX-1:0]        rp_pend, rv;
  logic [N_CTX-1:0][31:0]  rv_d;
  logic [N_CTX-1:0][1:0]   rsel;
  logic mem_rd_want;
  // No read for an access that faults on WINDOW (spec 14.4: it must not reach L1). The fault comes
  // from the same cycle's check, so without the guard the read is offered once, and a requester
  // slice that is ready (gmt_l1_inq) takes it.
  assign mem_rd_want = mrd_req && (mrd_loc == L_MEM) && !env_window && !st_v && !rp_pend[cur_ctx_i] &&
                       !rv[cur_ctx_i];
  always_comb begin
    m_valid_o = st_v || mem_rd_want;
    m_req_o = '0;
    if (st_v) begin
      m_req_o.write = 1'b1;
      m_req_o.addr = st_addr;
      m_req_o.wdata = st_data;
      m_req_o.be = st_be;
      m_req_o.ctx = GCTX_W'(st_ctx);
      m_req_o.tag = 6'b010000;
    end else begin
      m_req_o.addr = {mrd_addr[31:4], 4'd0};
      m_req_o.ctx = GCTX_W'(cur_ctx_i);
      m_req_o.tag = 6'b010000;
    end
  end
  assign mrd_ack = rv[cur_ctx_i] && !freeze_i;
  assign mrd_data = rv_d[cur_ctx_i];

  logic [1:0] st_half;
  assign st_half = m0_st ? mv0.half : mv1.half;

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      st_v <= 1'b0;
      bar_wait <= 3'd0;
    end else begin
      if (commit && sp_op == C_PESTART) bar_wait <= 3'd6;
      else if (bar_wait != 3'd0) bar_wait <= bar_wait - 3'd1;
      if (st_v && m_ready_i) st_v <= 1'b0;
      if (commit && (m0_st || m1_st)) begin
        st_v <= 1'b1;
        st_addr <= m0_st ? mv0.maddr : mv1.maddr;
        st_data <= (st_half == 2'b00) ? (m0_st ? wdata[0] : wdata[1])
                                      : {2{m0_st ? wdata[0][15:0] : wdata[1][15:0]}};
        st_be <= (st_half == 2'b01) ? 4'b0011 : ((st_half == 2'b10) ? 4'b1100 : 4'b1111);
        st_ctx <= cur_ctx_i;
      end
    end
    for (int c = 0; c < N_CTX; c++) begin
      if (!rst_ni || ctx_clear_i[c]) begin
        linkcfg[c] <= '0;
        res0[c] <= '0;
        res1[c] <= '0;
        resc[c] <= '0;
        rp_pend[c] <= 1'b0;
        rv[c] <= 1'b0;
      end else begin
        if (CTX_W'(c) == cur_ctx_i) begin
          if (commit) begin
            for (int s = 0; s < 2; s++) begin
              if ((s == 0) ? m0_cs : m1_cs) begin
                unique case ((s == 0) ? mv0.rreg : mv1.rreg)
                  6'd8:  linkcfg[c] <= wdata[s][1:0];
                  6'd9:  res0[c] <= wdata[s];
                  6'd10: res1[c] <= wdata[s];
                  6'd11: resc[c] <= wdata[s];
                  default: ;
                endcase
              end
            end
          end
          if (mem_rd_want && m_ready_i) begin
            rp_pend[c] <= 1'b1;
            rsel[c] <= mrd_addr[3:2];
          end
          if (mrd_ack) rv[c] <= 1'b0;
        end
        if (m_rsp_valid_i && (m_rsp_ctx_i == CTX_W'(c))) begin
          rp_pend[c] <= 1'b0;
          rv[c] <= 1'b1;
          rv_d[c] <= m_rsp_data_i[32*rsel[c] +: 32];
        end
      end
    end
  end
endmodule
