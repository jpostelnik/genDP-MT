// Head and tail stream engines (spec 7.2, 8.6). Descriptor queues, HS prefetch, TS stores.
// Word movement happens only for the running context. Fetch and prefetch run for all contexts.
import gmt_pkg::*;
module gmt_hs_ts (
  input  logic               clk_i,
  input  logic               rst_ni,
  input  gmt_pkg::ctx_t               cur_ctx_i,
  input  logic               freeze_i,
  input  logic [N_CTX-1:0]   ctx_clear_i,
  input  logic [N_CTX-1:0]   ctx_cancel_i,
  // enqueue, cur_ctx
  input  logic               hs_push_i,
  input  logic               hs_hdr_i,
  input  logic [31:0]        hs_hdrw_i,
  input  logic [31:0]        hs_addr_i,
  input  logic [31:0]        hs_cnt_i,
  output logic               hs_full_o,
  input  logic               ts_push_i,
  input  logic [31:0]        ts_addr_i,
  input  logic [31:0]        ts_cnt_i,
  input  logic [31:0]        ts_skip_i,
  output logic               ts_full_o,
  output logic [N_CTX-1:0]   hs_idle_o,
  output logic [N_CTX-1:0]   ts_idle_o,
  // head and tail of the chain
  output logic               h_valid_o,
  output logic [31:0]        h_data_o,
  input  logic               h_ready_i,
  input  logic               t_valid_i,
  input  logic [31:0]        t_data_i,
  output logic               t_pop_o,
  output logic               moved_o,
  // AC memory port, shares the HS requester
  input  logic               ac_valid_i,
  input  gmt_pkg::l1_req_t   ac_req_i,
  output logic               ac_ready_o,
  // L1 ports
  output logic               hs_req_valid_o,
  output gmt_pkg::l1_req_t   hs_req_o,
  input  logic               hs_req_ready_i,
  input  logic               hs_rsp_valid_i,
  input  gmt_pkg::ctx_t               hs_rsp_ctx_i,
  input  logic [2:0]         hs_rsp_slot_i,
  input  logic [127:0]       hs_rsp_data_i,
  output logic               ts_req_valid_o,
  output gmt_pkg::l1_req_t   ts_req_o,
  input  logic               ts_req_ready_i
);
  localparam int HS_SLOTS = 4;
  localparam logic [1:0] S_FREE = 2'd0, S_PEND = 2'd1, S_FULL = 2'd2, S_STALE = 2'd3;

  // ---- HS descriptor ring and cursors
  logic [N_CTX-1:0][HS_QUEUE-1:0]       d_hdr;
  logic [N_CTX-1:0][HS_QUEUE-1:0][31:0] d_hw, d_addr, d_cnt;
  logic [N_CTX-1:0][HSQ_W-1:0]          q_tl, q_hd, q_fi, q_pi;
  logic [N_CTX-1:0][HSQ_C_W-1:0]        q_n, q_nf;       // queued, not yet fetched
  logic [N_CTX-1:0][15:0]               q_np;            // not yet prefetched
  logic [N_CTX-1:0]                     f_ld, f_first, p_ld, o_ld, o_hdr;
  logic [N_CTX-1:0][31:0]               f_addr, f_left, p_addr, p_left, o_left;
  logic [N_CTX-1:0][15:0]               ahead;           // two's complement: < 0 when demand leads
  // ---- HS beat slots
  logic [N_CTX-1:0][HS_SLOTS-1:0][1:0]   st;
  logic [N_CTX-1:0][HS_SLOTS-1:0][127:0] sd;
  logic [N_CTX-1:0][HS_SLOTS-1:0][1:0]   s_first, s_last;
  logic [N_CTX-1:0][1:0]                 sh, stl, hw;
  logic [N_CTX-1:0]                      dead;

  function automatic logic [HSQ_W-1:0] qinc(input logic [HSQ_W-1:0] p);
    qinc = (p == HSQ_W'(HS_QUEUE - 1)) ? '0 : p + 1'b1;
  endfunction

  assign hs_full_o = (q_n[cur_ctx_i] == HSQ_C_W'(HS_QUEUE));

  // ---- pop side, cur_ctx
  logic         run;
  logic [1:0]   hd_st;
  logic [127:0] hd_data;
  logic         o_word, o_take, o_retire, o_load;
  assign run = !freeze_i;
  assign hd_st = st[cur_ctx_i][sh[cur_ctx_i]];
  assign hd_data = sd[cur_ctx_i][sh[cur_ctx_i]];
  assign o_load = run && !o_ld[cur_ctx_i] && (q_n[cur_ctx_i] != '0);
  assign o_word = o_ld[cur_ctx_i] && !o_hdr[cur_ctx_i] && (o_left[cur_ctx_i] != 32'd0) &&
                  (hd_st == S_FULL);
  assign h_valid_o = run && o_ld[cur_ctx_i] && (o_hdr[cur_ctx_i] || o_word);
  assign h_data_o = o_hdr[cur_ctx_i] ? d_hw[cur_ctx_i][q_hd[cur_ctx_i]]
                                     : hd_data[32*hw[cur_ctx_i] +: 32];
  assign o_take = h_valid_o && h_ready_i;
  assign o_retire = run && o_ld[cur_ctx_i] &&
                    ((o_take && !o_hdr[cur_ctx_i] && (o_left[cur_ctx_i] == 32'd1)) ||
                     (o_take && o_hdr[cur_ctx_i] && (o_left[cur_ctx_i] == 32'd0)) ||
                     (!o_hdr[cur_ctx_i] && (o_left[cur_ctx_i] == 32'd0)));

  // ---- fetch and prefetch candidates
  logic [N_CTX-1:0]      c_rd, c_pf;
  always_comb begin
    for (int c = 0; c < N_CTX; c++) begin
      c_rd[c] = f_ld[c] && (st[c][stl[c]] == S_FREE) && !dead[c];
      // $signed is required: an element of a packed array is unsigned even if the array is signed
      c_pf[c] = p_ld[c] && ($signed(ahead[c]) < $signed(16'(HS_PF_LINES))) && !dead[c];
    end
  end

  gmt_pkg::ctx_t rr;
  logic sel_v;
  gmt_pkg::ctx_t sel;
  logic [1:0] sel_k;   // 0 AC, 1 demand, 2 prefetch
  always_comb begin
    sel_v = 1'b0;
    sel = rr;
    sel_k = 2'd0;
    for (int i = N_CTX - 1; i >= 0; i--) begin
      int c;
      c = (int'(rr) + i) % N_CTX;
      if (c_pf[c]) begin
        sel_v = 1'b1;
        sel = CTX_W'(c);
        sel_k = 2'd2;
      end
    end
    for (int i = N_CTX - 1; i >= 0; i--) begin
      int c;
      c = (int'(rr) + i) % N_CTX;
      if (c_rd[c]) begin
        sel_v = 1'b1;
        sel = CTX_W'(c);
        sel_k = 2'd1;
      end
    end
    if (ac_valid_i) begin
      sel_v = 1'b1;
      sel_k = 2'd0;
    end
    hs_req_valid_o = sel_v;
    hs_req_o = '0;
    hs_req_o.ctx = GCTX_W'(sel);
    hs_req_o.tag = {3'b000, 1'b0, stl[sel]};
    if (sel_k == 2'd0) hs_req_o = ac_req_i;
    else if (sel_k == 2'd1) hs_req_o.addr = {f_addr[sel][31:4], 4'd0};
    else begin
      hs_req_o.pf = 1'b1;
      hs_req_o.addr = {p_addr[sel][31:6], 6'd0};
    end
    ac_ready_o = hs_req_ready_i && ac_valid_i;
  end
  logic acc;
  assign acc = hs_req_valid_o && hs_req_ready_i;

  logic [1:0]  first_w, last_w;
  logic [2:0]  avail;
  logic [31:0] left_s;
  always_comb begin
    first_w = f_addr[sel][3:2];
    avail   = 3'd4 - {1'b0, first_w};
    left_s  = f_left[sel];
    last_w  = (left_s >= {29'd0, avail}) ? 2'd3 : (first_w + left_s[1:0] - 2'd1);
  end
  logic [31:0] f_nleft;
  assign f_nleft = (left_s >= {29'd0, avail}) ? (left_s - {29'd0, avail}) : 32'd0;

  // prefetch step
  logic [4:0]  p_wl;
  logic [31:0] p_rem;
  always_comb begin
    p_wl  = 5'd16 - {1'b0, p_addr[sel][5:2]};
    p_rem = (p_left[sel] > {27'd0, p_wl}) ? (p_left[sel] - {27'd0, p_wl}) : 32'd0;
  end

  always_ff @(posedge clk_i) begin
    if (!rst_ni) rr <= '0;
    else if (acc && sel_k != 2'd0) rr <= (int'(sel) == N_CTX - 1) ? '0 : sel + 1'b1;
    for (int c = 0; c < N_CTX; c++) begin
      logic is_cur, is_sel, retire_now, p_done, f_done;
      is_cur = (CTX_W'(c) == cur_ctx_i);
      is_sel = (CTX_W'(c) == sel);
      retire_now = is_cur && o_retire;
      p_done = 1'b0;
      f_done = 1'b0;
      if (!rst_ni) begin
        q_tl[c] <= '0;
        q_hd[c] <= '0;
        q_fi[c] <= '0;
        q_pi[c] <= '0;
        q_n[c] <= '0;
        q_nf[c] <= '0;
        q_np[c] <= '0;
        f_ld[c] <= 1'b0;
        f_first[c] <= 1'b0;
        p_ld[c] <= 1'b0;
        o_ld[c] <= 1'b0;
        o_hdr[c] <= 1'b0;
        f_addr[c] <= '0;
        f_left[c] <= '0;
        p_addr[c] <= '0;
        p_left[c] <= '0;
        o_left[c] <= '0;
        ahead[c] <= '0;
        st[c] <= '0;
        sh[c] <= '0;
        stl[c] <= '0;
        hw[c] <= '0;
        dead[c] <= 1'b0;
      end else begin
        // enqueue
        if (is_cur && hs_push_i) begin
          d_hdr[c][q_tl[c]] <= hs_hdr_i;
          d_hw[c][q_tl[c]] <= hs_hdrw_i;
          d_addr[c][q_tl[c]] <= hs_addr_i;
          d_cnt[c][q_tl[c]] <= hs_cnt_i;
          q_tl[c] <= qinc(q_tl[c]);
        end
        // pop-side load
        if (is_cur && o_load) begin
          o_ld[c] <= 1'b1;
          o_hdr[c] <= d_hdr[c][q_hd[c]];
          o_left[c] <= d_cnt[c][q_hd[c]];
        end
        if (is_cur && o_take) begin
          if (o_hdr[c]) begin
            o_hdr[c] <= 1'b0;
          end else begin
            o_left[c] <= o_left[c] - 32'd1;
            if (hw[c] == s_last[c][sh[c]]) begin
              st[c][sh[c]] <= S_FREE;
              sh[c] <= sh[c] + 2'd1;
              hw[c] <= s_first[c][sh[c] + 2'd1];
            end else begin
              hw[c] <= hw[c] + 2'd1;
            end
          end
        end
        if (retire_now) begin
          o_ld[c] <= 1'b0;
          q_hd[c] <= qinc(q_hd[c]);
        end
        // fetch cursor
        if (!f_ld[c] && q_nf[c] != '0) begin
          f_addr[c] <= d_addr[c][q_fi[c]];
          f_left[c] <= d_cnt[c][q_fi[c]];
          f_ld[c] <= (d_cnt[c][q_fi[c]] != 32'd0);
          f_first[c] <= 1'b1;
          q_fi[c] <= qinc(q_fi[c]);
          f_done = 1'b1;
        end
        if (acc && is_sel && sel_k == 2'd1) begin
          st[c][stl[c]] <= S_PEND;
          s_first[c][stl[c]] <= first_w;
          s_last[c][stl[c]] <= last_w;
          if ((stl[c] == sh[c]) ||
              (is_cur && o_take && !o_hdr[c] && (hw[c] == s_last[c][sh[c]]) &&
               (stl[c] == sh[c] + 2'd1))) begin
            hw[c] <= first_w;
          end
          stl[c] <= stl[c] + 2'd1;
          f_first[c] <= 1'b0;
          f_left[c] <= f_nleft;
          f_addr[c] <= {f_addr[c][31:4] + 28'd1, 4'd0};
          if (f_nleft == 32'd0) f_ld[c] <= 1'b0;
        end
        // prefetch cursor
        if (!p_ld[c] && q_np[c] != 16'd0) begin
          p_addr[c] <= d_addr[c][q_pi[c]];
          p_left[c] <= d_cnt[c][q_pi[c]];
          p_ld[c] <= (d_cnt[c][q_pi[c]] != 32'd0);
          q_pi[c] <= qinc(q_pi[c]);
          p_done = 1'b1;
        end
        if (acc && is_sel && sel_k == 2'd2) begin
          p_left[c] <= p_rem;
          p_addr[c] <= {p_addr[c][31:6] + 26'd1, 6'd0};
          if (p_rem == 32'd0) p_ld[c] <= 1'b0;
        end
        begin
          logic new_line;
          new_line = acc && is_sel && sel_k == 2'd1 && (f_addr[c][5:4] == 2'd0 || f_first[c]);
          ahead[c] <= ahead[c] + 16'(acc && is_sel && sel_k == 2'd2) - 16'(new_line);
          if (q_n[c] == '0) ahead[c] <= '0;
        end
        // queue counts
        q_n[c] <= q_n[c] + HSQ_C_W'(is_cur && hs_push_i) - HSQ_C_W'(retire_now);
        q_nf[c] <= q_nf[c] + HSQ_C_W'(is_cur && hs_push_i) - HSQ_C_W'(f_done);
        q_np[c] <= q_np[c] + 16'(is_cur && hs_push_i) - 16'(p_done);
        // fills
        if (hs_rsp_valid_i && (hs_rsp_ctx_i == CTX_W'(c))) begin
          if (st[c][2'(hs_rsp_slot_i)] == S_PEND) begin
            st[c][2'(hs_rsp_slot_i)] <= S_FULL;
            sd[c][2'(hs_rsp_slot_i)] <= hs_rsp_data_i;
          end else if (st[c][2'(hs_rsp_slot_i)] == S_STALE) begin
            st[c][2'(hs_rsp_slot_i)] <= S_FREE;
          end
        end
        if (ctx_cancel_i[c]) dead[c] <= 1'b1;
        if (ctx_clear_i[c]) dead[c] <= 1'b0;
        if (ctx_cancel_i[c] || ctx_clear_i[c]) begin
          q_tl[c] <= '0;
          q_hd[c] <= '0;
          q_fi[c] <= '0;
          q_pi[c] <= '0;
          q_n[c] <= '0;
          q_nf[c] <= '0;
          q_np[c] <= '0;
          f_ld[c] <= 1'b0;
          p_ld[c] <= 1'b0;
          o_ld[c] <= 1'b0;
          ahead[c] <= '0;
          sh[c] <= stl[c];
          for (int s = 0; s < HS_SLOTS; s++) begin
            if (st[c][s] == S_PEND) st[c][s] <= S_STALE;
            if (st[c][s] == S_FULL) st[c][s] <= S_FREE;
          end
        end
      end
    end
  end

  // ---- TS
  logic [N_CTX-1:0][HS_QUEUE-1:0][31:0] t_addr, t_cnt, t_skip;
  logic [N_CTX-1:0][HSQ_W-1:0]          t_tl, t_hd;
  logic [N_CTX-1:0][HSQ_C_W-1:0]        t_n;
  logic [N_CTX-1:0]                     a_ld;
  logic [N_CTX-1:0][31:0]               a_addr, a_left, a_skip;
  logic                                 sb_v;
  gmt_pkg::l1_req_t                     sb;

  assign ts_full_o = (t_n[cur_ctx_i] == HSQ_C_W'(HS_QUEUE));
  assign ts_req_valid_o = sb_v;
  assign ts_req_o = sb;

  logic a_skipping, a_storing, sb_free, t_take, t_retire, t_load;
  assign sb_free = !sb_v || ts_req_ready_i;
  assign a_skipping = a_ld[cur_ctx_i] && (a_skip[cur_ctx_i] != 32'd0);
  assign a_storing = a_ld[cur_ctx_i] && (a_skip[cur_ctx_i] == 32'd0) && (a_left[cur_ctx_i] != 32'd0);
  assign t_load = run && !a_ld[cur_ctx_i] && (t_n[cur_ctx_i] != '0);
  assign t_take = run && t_valid_i && (a_skipping || (a_storing && sb_free));
  assign t_pop_o = t_take;
  assign t_retire = run && a_ld[cur_ctx_i] &&
                    ((a_skip[cur_ctx_i] == 32'd0 && a_left[cur_ctx_i] == 32'd0) ||
                     (t_take && a_storing && a_left[cur_ctx_i] == 32'd1) ||
                     (t_take && a_skipping && a_skip[cur_ctx_i] == 32'd1 && a_left[cur_ctx_i] == 32'd0));
  assign moved_o = o_take | t_take;

  always_comb begin
    for (int c = 0; c < N_CTX; c++) begin
      hs_idle_o[c] = (q_n[c] == '0);
      ts_idle_o[c] = (t_n[c] == '0) && !(sb_v && (sb.ctx == GCTX_W'(c)));
    end
  end

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      sb_v <= 1'b0;
      sb <= '0;
    end else begin
      if (ts_req_ready_i) sb_v <= 1'b0;
      if (t_take && a_storing) begin
        sb_v <= 1'b1;
        sb <= '0;
        sb.write <= 1'b1;
        sb.addr <= a_addr[cur_ctx_i];
        sb.wdata <= t_data_i;
        sb.be <= 4'hf;
        sb.ctx <= GCTX_W'(cur_ctx_i);
      end
      if (sb_v && ctx_cancel_i[CTX_W'(sb.ctx)]) sb_v <= 1'b0;
    end
    for (int c = 0; c < N_CTX; c++) begin
      logic is_cur;
      is_cur = (CTX_W'(c) == cur_ctx_i);
      if (!rst_ni || ctx_clear_i[c] || ctx_cancel_i[c]) begin
        t_tl[c] <= '0;
        t_hd[c] <= '0;
        t_n[c] <= '0;
        a_ld[c] <= 1'b0;
        a_addr[c] <= '0;
        a_left[c] <= '0;
        a_skip[c] <= '0;
      end else begin
        if (is_cur && ts_push_i) begin
          t_addr[c][t_tl[c]] <= ts_addr_i;
          t_cnt[c][t_tl[c]] <= ts_cnt_i;
          t_skip[c][t_tl[c]] <= ts_skip_i;
          t_tl[c] <= qinc(t_tl[c]);
        end
        if (is_cur && t_load) begin
          a_ld[c] <= 1'b1;
          a_addr[c] <= t_addr[c][t_hd[c]];
          a_left[c] <= t_cnt[c][t_hd[c]];
          a_skip[c] <= t_skip[c][t_hd[c]];
        end
        if (is_cur && t_take) begin
          if (a_skipping) begin
            a_skip[c] <= a_skip[c] - 32'd1;
          end else begin
            a_left[c] <= a_left[c] - 32'd1;
            a_addr[c] <= a_addr[c] + 32'd4;
          end
        end
        if (is_cur && t_retire) begin
          a_ld[c] <= 1'b0;
          t_hd[c] <= qinc(t_hd[c]);
        end
        t_n[c] <= t_n[c] + HSQ_C_W'(is_cur && ts_push_i) - HSQ_C_W'(is_cur && t_retire);
      end
    end
  end
endmodule
