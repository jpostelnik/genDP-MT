// SQ side port (spec 5.9): per-context read and write queues into L1, with stream prefetch (8.6).
// Requests, fills, and write drain continue whatever context owns the array.
import gmt_pkg::*;
module gmt_sq (
  input  logic               clk_i,
  input  logic               rst_ni,
  input  gmt_pkg::ctx_t               cur_ctx_i,
  input  logic [N_CTX-1:0]   ctx_clear_i,     // reset banked state
  input  logic [N_CTX-1:0]   ctx_cancel_i,    // fault: stop all work
  // array side, cur_ctx
  output logic               rd_valid_o,
  output logic [31:0]        rd_data_o,
  input  logic               rd_pop_i,
  output logic               wr_credit_o,
  input  logic               wr_rsv_i,
  input  logic               wr_push_i,
  input  logic [31:0]        wr_data_i,
  // SQCFG writes, cur_ctx
  input  logic               cfg_we_i,
  input  logic [2:0]         cfg_idx_i,
  input  logic [31:0]        cfg_data_i,
  output logic               wr_idle_cur_o,   // write queue empty, for WR_LEN stall
  output logic [31:0]        rd_base_cur_o,
  output logic [31:0]        wr_base_cur_o,
  output logic               pack16_cur_o,
  // barrier, all contexts
  output logic [N_CTX-1:0]   wr_idle_o,
  // L1 port
  output logic               req_valid_o,
  output gmt_pkg::l1_req_t   req_o,
  input  logic               req_ready_i,
  input  logic               rsp_valid_i,     // addressed to this PE
  input  gmt_pkg::ctx_t               rsp_ctx_i,
  input  logic [2:0]         rsp_slot_i,
  input  logic [127:0]       rsp_data_i
);
  localparam logic [1:0] S_FREE = 2'd0, S_PEND = 2'd1, S_FULL = 2'd2, S_STALE = 2'd3;

  // ---- read queue state, per context
  logic [N_CTX-1:0][SQ_SLOTS-1:0][1:0]   st;
  logic [N_CTX-1:0][SQ_SLOTS-1:0][127:0] sd;
  logic [N_CTX-1:0][SQ_SLOTS-1:0][1:0]   s_first, s_last;
  logic [N_CTX-1:0][SQ_SLOT_W-1:0]       hd, tl;
  logic [N_CTX-1:0][1:0]                 hw;
  logic [N_CTX-1:0][31:0]                rd_base, rd_addr, rd_left;
  logic [N_CTX-1:0][25:0]                pf_line, end_line, cur_line;
  logic [N_CTX-1:0]                      pf_on;
  // ---- write queue state, per context
  logic [N_CTX-1:0][SQ_DEPTH-1:0][31:0]  wq;
  logic [N_CTX-1:0][SQ_WP_W-1:0]         wq_h, wq_t;
  logic [N_CTX-1:0][SQ_CNT_W-1:0]        wq_cnt, wq_free;
  logic [N_CTX-1:0][31:0]                wr_base, wr_addr, wr_left;
  logic [N_CTX-1:0]                      pack16, pk_have;
  logic [N_CTX-1:0][15:0]                pk_lo;
  logic [N_CTX-1:0]                      dead;

  // ---- array side
  logic [1:0] h_st;
  assign h_st = st[cur_ctx_i][hd[cur_ctx_i]];
  assign rd_valid_o = (h_st == S_FULL);
  logic [127:0] h_data;
  assign h_data = sd[cur_ctx_i][hd[cur_ctx_i]];
  assign rd_data_o = h_data[32*hw[cur_ctx_i] +: 32];
  assign wr_credit_o = (wq_free[cur_ctx_i] != '0);
  assign wr_idle_cur_o = wr_idle_o[cur_ctx_i];
  assign rd_base_cur_o = rd_base[cur_ctx_i];
  assign wr_base_cur_o = wr_base[cur_ctx_i];
  assign pack16_cur_o = pack16[cur_ctx_i];

  // ---- request selection, per context
  logic [N_CTX-1:0]        c_st_v, c_st_absorb, c_rd_v, c_pf_v;
  logic [N_CTX-1:0][31:0]  c_st_data;
  logic [N_CTX-1:0][3:0]   c_st_be;
  always_comb begin
    for (int c = 0; c < N_CTX; c++) begin
      wr_idle_o[c] = (wq_cnt[c] == '0) && (wq_free[c] == SQ_CNT_W'(SQ_DEPTH)) && !pk_have[c];
      c_st_v[c] = 1'b0;
      c_st_absorb[c] = 1'b0;
      c_st_data[c] = wq[c][wq_h[c]];
      c_st_be[c] = 4'hf;
      if (wq_cnt[c] != '0 && !dead[c]) begin
        if (wr_left[c] == 32'd0) begin
          c_st_absorb[c] = 1'b1;            // extra word: program error, dropped
        end else if (pack16[c]) begin
          if (pk_have[c]) begin
            c_st_v[c] = 1'b1;
            c_st_data[c] = {wq[c][wq_h[c]][15:0], pk_lo[c]};
          end else if (wr_left[c] == 32'd1) begin
            c_st_v[c] = 1'b1;
            c_st_be[c] = 4'b0011;
            c_st_data[c] = {16'd0, wq[c][wq_h[c]][15:0]};
          end else begin
            c_st_absorb[c] = 1'b1;
          end
        end else begin
          c_st_v[c] = 1'b1;
        end
      end
      c_rd_v[c] = (rd_left[c] != 32'd0) && (st[c][tl[c]] == S_FREE) && !dead[c];
      c_pf_v[c] = pf_on[c] && !dead[c] && (pf_line[c] <= end_line[c]) &&
                  ((pf_line[c] - cur_line[c]) <= 26'(SQ_PF_LINES));
    end
  end

  // round robin over contexts; store beats demand beats prefetch within a context
  gmt_pkg::ctx_t rr;
  logic sel_v;
  gmt_pkg::ctx_t sel;
  logic [1:0] sel_k;      // 0 store, 1 demand, 2 prefetch
  always_comb begin
    sel_v = 1'b0;
    sel = rr;
    sel_k = 2'd0;
    for (int k = 2; k >= 0; k--) begin
      for (int i = N_CTX - 1; i >= 0; i--) begin
        int c;
        c = (int'(rr) + i) % N_CTX;
        if ((k == 0 && c_st_v[c]) || (k == 1 && c_rd_v[c]) || (k == 2 && c_pf_v[c])) begin
          sel_v = 1'b1;
          sel = CTX_W'(c);
          sel_k = 2'(k);
        end
      end
    end
    req_valid_o = sel_v;
    req_o = '0;
    req_o.ctx = GCTX_W'(sel);
    req_o.tag = {3'b000, 3'(tl[sel])};
    if (sel_k == 2'd0) begin
      req_o.write = 1'b1;
      req_o.addr  = wr_addr[sel];
      req_o.wdata = c_st_data[sel];
      req_o.be    = c_st_be[sel];
    end else if (sel_k == 2'd1) begin
      req_o.addr = {rd_addr[sel][31:4], 4'd0};
    end else begin
      req_o.pf   = 1'b1;
      req_o.addr = {pf_line[sel], 6'd0};
    end
  end

  logic acc;
  assign acc = req_valid_o && req_ready_i;

  logic [1:0]  first_w, last_w;
  logic [2:0]  avail;
  logic [31:0] left_s;
  always_comb begin
    first_w = rd_addr[sel][3:2];
    avail   = 3'd4 - {1'b0, first_w};
    left_s  = rd_left[sel];
    last_w  = (left_s >= {29'd0, avail}) ? 2'd3 : (first_w + left_s[1:0] - 2'd1);
  end

  function automatic logic [SQ_SLOT_W-1:0] slot_inc(input logic [SQ_SLOT_W-1:0] p);
    slot_inc = (p == SQ_SLOT_W'(SQ_SLOTS - 1)) ? '0 : p + 1'b1;
  endfunction

  // Slot states, next value per slot. Written as indexed updates in the block below, they formed
  // one chain per bit in program order (fill, demand, RD_LEN, cancel, pop), and an SQCFG write,
  // late from the control engine's commit, entered at its head. Here each slot decodes its own
  // updates, with the same precedence, and the late terms only reach the last selects.
  logic [N_CTX-1:0][SQ_SLOTS-1:0][1:0] st_n;
  always_comb begin
    for (int c = 0; c < N_CTX; c++) begin
      logic dem, restart, pop_free;
      dem = acc && (CTX_W'(c) == sel) && (sel_k == 2'd1);
      // RD_LEN, cancel, and clear all retire the slots: PEND to STALE, FULL to FREE
      restart = ((CTX_W'(c) == cur_ctx_i) && cfg_we_i && (cfg_idx_i == 3'd1)) ||
                ctx_cancel_i[c] || ctx_clear_i[c];
      // the pop frees the head slot, unless the demand just made it the tail again or a restart
      // already retired it
      pop_free = (CTX_W'(c) == cur_ctx_i) && rd_pop_i && (hw[c] == s_last[c][hd[c]]) &&
                 !(dem && (tl[c] == hd[c])) &&
                 !(restart && ((st[c][hd[c]] == S_PEND) || (st[c][hd[c]] == S_FULL)));
      for (int s = 0; s < SQ_SLOTS; s++) begin
        logic [1:0] o, v;
        o = st[c][s];
        v = o;
        if (rsp_valid_i && (rsp_ctx_i == CTX_W'(c)) && (SQ_SLOT_W'(rsp_slot_i) == SQ_SLOT_W'(s))) begin
          if (o == S_PEND) v = S_FULL;
          else if (o == S_STALE) v = S_FREE;
        end
        if (dem && (tl[c] == SQ_SLOT_W'(s))) v = S_PEND;
        if (restart && (o == S_PEND)) v = S_STALE;
        if (restart && (o == S_FULL)) v = S_FREE;
        if (pop_free && (hd[c] == SQ_SLOT_W'(s))) v = S_FREE;
        st_n[c][s] = v;
      end
    end
  end

  always_ff @(posedge clk_i) begin
    if (!rst_ni) rr <= '0;
    else if (acc) rr <= (int'(sel) == N_CTX - 1) ? '0 : sel + 1'b1;
    for (int c = 0; c < N_CTX; c++) begin
      logic is_cur, is_sel;
      is_cur = (CTX_W'(c) == cur_ctx_i);
      is_sel = (CTX_W'(c) == sel);
      if (!rst_ni) begin
        st[c] <= '0;
        hd[c] <= '0;
        tl[c] <= '0;
        hw[c] <= '0;
        rd_base[c] <= '0;
        rd_addr[c] <= '0;
        rd_left[c] <= '0;
        pf_line[c] <= '0;
        end_line[c] <= '0;
        cur_line[c] <= '0;
        pf_on[c] <= 1'b0;
        wq_h[c] <= '0;
        wq_t[c] <= '0;
        wq_cnt[c] <= '0;
        wq_free[c] <= SQ_CNT_W'(SQ_DEPTH);
        wr_base[c] <= '0;
        wr_addr[c] <= '0;
        wr_left[c] <= '0;
        pack16[c] <= 1'b0;
        pk_have[c] <= 1'b0;
        pk_lo[c] <= '0;
        dead[c] <= 1'b0;
      end else begin
        st[c] <= st_n[c];   // every slot-state update is in st_n, above
        // fill
        if (rsp_valid_i && (rsp_ctx_i == CTX_W'(c)) && (st[c][SQ_SLOT_W'(rsp_slot_i)] == S_PEND))
          sd[c][SQ_SLOT_W'(rsp_slot_i)] <= rsp_data_i;
        // pop: applied last, below
        // demand request
        if (acc && is_sel && sel_k == 2'd1) begin
          s_first[c][tl[c]] <= first_w;
          s_last[c][tl[c]] <= last_w;
          // slot becomes the head: the queue is empty (here), or its last word pops this cycle
          // (in the pop block below)
          if (tl[c] == hd[c]) hw[c] <= first_w;
          if (pf_line[c] <= rd_addr[c][31:6]) pf_line[c] <= rd_addr[c][31:6] + 26'd1;
          tl[c] <= slot_inc(tl[c]);
          rd_left[c] <= (left_s >= {29'd0, avail}) ? (left_s - {29'd0, avail}) : 32'd0;
          rd_addr[c] <= {rd_addr[c][31:4] + 28'd1, 4'd0};
          cur_line[c] <= rd_addr[c][31:6];
        end
        // prefetch
        if (acc && is_sel && sel_k == 2'd2) pf_line[c] <= pf_line[c] + 26'd1;
        // write queue
        if (is_cur && wr_push_i) begin
          wq[c][wq_t[c]] <= wr_data_i;
          wq_t[c] <= (wq_t[c] == SQ_WP_W'(SQ_DEPTH - 1)) ? '0 : wq_t[c] + 1'b1;
        end
        begin
          logic deq;
          deq = (acc && is_sel && sel_k == 2'd0) || c_st_absorb[c];
          if (deq) begin
            wq_h[c] <= (wq_h[c] == SQ_WP_W'(SQ_DEPTH - 1)) ? '0 : wq_h[c] + 1'b1;
          end
          wq_cnt[c] <= wq_cnt[c] + SQ_CNT_W'(is_cur && wr_push_i) - SQ_CNT_W'(deq);
          wq_free[c] <= wq_free[c] + SQ_CNT_W'(deq) - SQ_CNT_W'(is_cur && wr_rsv_i);
          if (c_st_absorb[c] && pack16[c] && wr_left[c] != 32'd0) begin
            pk_have[c] <= 1'b1;
            pk_lo[c] <= wq[c][wq_h[c]][15:0];
            wr_left[c] <= wr_left[c] - 32'd1;
          end
          if (acc && is_sel && sel_k == 2'd0) begin
            pk_have[c] <= 1'b0;
            wr_addr[c] <= wr_addr[c] + 32'd4;
            wr_left[c] <= wr_left[c] - 32'd1;
          end
        end
        // SQCFG
        if (is_cur && cfg_we_i) begin
          unique case (cfg_idx_i)
            3'd0: rd_base[c] <= cfg_data_i;
            3'd1: begin
              rd_left[c] <= cfg_data_i;
              rd_addr[c] <= rd_base[c];
              hd[c] <= tl[c];
              hw[c] <= rd_base[c][3:2];
              pf_line[c] <= rd_base[c][31:6] + 26'd1;
              cur_line[c] <= rd_base[c][31:6];
              end_line[c] <= 26'((rd_base[c] + (cfg_data_i << 2) - 32'd4) >> 6);
              pf_on[c] <= (cfg_data_i != 32'd0);
            end
            3'd2: wr_base[c] <= cfg_data_i;
            3'd3: begin
              wr_left[c] <= cfg_data_i;
              wr_addr[c] <= wr_base[c];
              pk_have[c] <= 1'b0;
            end
            3'd4: pack16[c] <= cfg_data_i[0];
            default: ;
          endcase
        end
        // fault cancels the context's work; bind clears it
        if (ctx_cancel_i[c]) dead[c] <= 1'b1;
        if (ctx_cancel_i[c] || ctx_clear_i[c]) begin
          rd_left[c] <= '0;
          pf_on[c] <= 1'b0;
          wq_h[c] <= '0;
          wq_t[c] <= '0;
          wq_cnt[c] <= '0;
          wq_free[c] <= SQ_CNT_W'(SQ_DEPTH);
          wr_left[c] <= '0;
          pk_have[c] <= 1'b0;
          hd[c] <= tl[c];
        end
        if (ctx_clear_i[c]) begin
          dead[c] <= 1'b0;
          pack16[c] <= 1'b0;
          rd_base[c] <= '0;
          wr_base[c] <= '0;
        end
        // pop, last in program order: rd_pop_i comes from compute issue, late in the cycle, so it
        // only drives the final select here. Each update is guarded by "nothing above writes this
        // too", which gives the precedence it had at the top of the block, where everything below
        // overrode it. The guards do not depend on the pop, so they are ready early.
        begin
          logic pop, last, dem, rst_rd, hd_keep;
          pop = is_cur && rd_pop_i;
          last = (hw[c] == s_last[c][hd[c]]);
          dem = acc && is_sel && (sel_k == 2'd1);
          rst_rd = is_cur && cfg_we_i && (cfg_idx_i == 3'd1);          // RD_LEN restarts the queue
          hd_keep = rst_rd || ctx_cancel_i[c] || ctx_clear_i[c];      // these set hd to tl
          if (pop && last && !hd_keep) hd[c] <= slot_inc(hd[c]);
          if (pop && !rst_rd) begin
            if (dem && last && (tl[c] == slot_inc(hd[c]))) hw[c] <= first_w;
            else if (!(dem && (tl[c] == hd[c]))) hw[c] <= last ? s_first[c][slot_inc(hd[c])] : hw[c] + 2'd1;
          end
        end
      end
    end
  end
endmodule
