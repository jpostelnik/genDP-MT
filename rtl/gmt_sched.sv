// Context scheduler (spec 9): context state machines, switch triggers, switch protocol, task
// dispatch, performance counters, status record contents.
// Contexts are global, gctx(slice, context) (spec/batched.md). Each slice has its own switch engine
// over its own N_CTX contexts. With MODE.SPLIT clear the slices are joined: only slice 0's contexts
// take tasks, the other engines stay idle and frozen, and the array follows slice 0.
import gmt_pkg::*;
module gmt_sched (
  input  logic                    clk_i,
  input  logic                    rst_ni,
  // CSR
  input  logic                    enable_i,
  input  logic                    split_i,
  input  logic [31:0]             quantum_i,
  input  logic [31:0]             sw_thresh_i,
  input  logic [31:0]             watchdog_i,
  input  logic                    task_valid_i,
  input  logic [31:0]             task_addr_i,
  output logic                    task_pop_o,
  input  logic [NG_CTX-1:0]       abort_i,
  output logic [NG_CTX-1:0][3:0]  state_o,
  output logic [NG_CTX-1:0][3:0]  fault_code_o,
  output logic [NG_CTX-1:0]       irq_done_o,
  output logic [NG_CTX-1:0]       irq_fault_o,
  output logic                    busy_o,
  output logic [NG_CTX-1:0][63:0] perf_run_o,
  output logic [NG_CTX-1:0][31:0] perf_stall_o,
  output logic [NG_CTX-1:0][31:0] perf_switch_o,
  output logic [NG_CTX-1:0][31:0] perf_bundles_o,
  output logic [NG_CTX-1:0][31:0] perf_l2rd_o,
  output logic [NG_CTX-1:0][31:0] perf_l2wr_o,
  output logic [NG_CTX-1:0][31:0] perf_hit_o,
  output logic [NG_CTX-1:0][31:0] perf_miss_o,
  // loader
  output logic                    bind_req_o,
  output gmt_pkg::gctx_t          bind_ctx_o,
  output logic [31:0]             bind_addr_o,
  input  logic                    ld_busy_i,
  input  logic                    ld_done_i,
  input  gmt_pkg::gctx_t          ld_ctx_i,
  input  logic [3:0]              ld_fault_i,
  input  logic                    ld_nostatus_i,
  output logic                    st_req_o,
  output logic [31:0]             st_addr_o,
  output logic [255:0]            st_data_o,
  input  logic                    st_done_i,
  input  logic [NG_CTX-1:0][31:0] status_addr_i,
  input  logic [NG_CTX-1:0]       irq_on_done_i,
  // slices: array status after its trees, AC events
  output logic [N_SLICE-1:0]      freeze_o,
  output gmt_pkg::ctx_t [N_SLICE-1:0] cur_ctx_o,
  input  logic [N_SLICE-1:0]      issued_i,
  input  logic [N_SLICE-1:0][PE_W:0] bundles_i,
  input  logic [N_SLICE-1:0]      pipe_empty_i,
  input  logic [N_SLICE-1:0]      ac_issued_i,
  input  logic [N_SLICE-1:0]      ac_halt_i,
  input  logic [N_SLICE-1:0]      ac_yield_i,
  input  logic [N_SLICE-1:0]      moved_i,
  input  logic [N_SLICE-1:0]      fault_v_i,
  input  logic [N_SLICE-1:0][3:0] fault_code_i,
  input  logic [N_SLICE-1:0][15:0] fault_pc_i,
  input  logic [NG_CTX-1:0][31:0] result0_i,
  input  logic [NG_CTX-1:0][31:0] result1_i,
  input  logic [NG_CTX-1:0][31:0] result_code_i,
  input  logic [NG_CTX-1:0][2:0]  fp_i,
  output logic [NG_CTX-1:0]       ctx_cancel_o,
  output logic [NG_CTX-1:0]       drain_o,
  // L1
  input  logic [NG_CTX-1:0]       dm_any_i,
  input  logic [NG_CTX-1:0]       rd_busy_i,
  input  logic [NG_CTX-1:0]       wcb_busy_i,
  input  logic [NG_CTX-1:0]       ts_idle_i,
  input  logic [NG_CTX-1:0]       axi_err_i,
  input  logic [NG_CTX-1:0][BANK_C_W-1:0] l1_hit_i,
  input  logic [NG_CTX-1:0][BANK_C_W-1:0] l1_miss_i,
  input  logic [NG_CTX-1:0][BANK_C_W-1:0] l1_fill_i,
  input  logic                    wr_bytes_v_i,
  input  gmt_pkg::gctx_t          wr_bytes_ctx_i,
  input  logic [6:0]              wr_bytes_i,
  // switch latency measurement, per slice
  output logic [N_SLICE-1:0]      sw_done_o,
  output logic [N_SLICE-1:0][7:0] sw_lat_o
);
  function automatic gmt_pkg::gctx_t gctx(input int s, input gmt_pkg::ctx_t c);  // slice s, context c
    gctx = GCTX_W'(s * N_CTX + int'(c));
  endfunction
  function automatic gmt_pkg::ctx_t lctx(input gmt_pkg::gctx_t g);   // the context within its slice
    lctx = CTX_W'(int'(g) % N_CTX);
  endfunction
  function automatic int gslice(input gmt_pkg::gctx_t g);
    gslice = int'(g) / N_CTX;
  endfunction
  // ---- per slice: switch engine
  logic [N_SLICE-1:0][2:0]  sw;       // gmt_pkg::sw_e
  gmt_pkg::ctx_t [N_SLICE-1:0] cur;
  logic [N_SLICE-1:0]       freeze;
  logic [N_SLICE-1:0][3:0]  old_next;
  logic [N_SLICE-1:0][2:0]  wcnt;
  logic [N_SLICE-1:0][31:0] qcnt, idle_cnt, wd;
  logic [N_SLICE-1:0]       first_done;
  logic [N_SLICE-1:0][7:0]  sw_lat;
  logic [N_SLICE-1:0]       sw_direct;

  // ---- per global context
  logic [NG_CTX-1:0][3:0]  st;
  logic [NG_CTX-1:0]       pend, nostatus, st_wait, halt_pend;
  logic [NG_CTX-1:0][3:0]  pend_code;
  logic [NG_CTX-1:0][15:0] detail;
  logic [NG_CTX-1:0][1:0]  dr_age;   // cycles for the DRAIN cancel to reach the stream engines
  logic [NG_CTX-1:0][3:0]  fcode;

  assign state_o = st;
  assign fault_code_o = fcode;
  assign freeze_o = freeze;
  assign cur_ctx_o = cur;
  assign sw_lat_o = sw_lat;

  // ---- selection: round robin over a slice's READY contexts, starting after cur
  function automatic logic [CTX_W:0] pick(input logic [N_CTX-1:0] rdy, input gmt_pkg::ctx_t from);
    logic [CTX_W:0] r;
    r = '0;
    for (int i = N_CTX; i >= 1; i--) begin
      int k;
      k = (int'(from) + i) % N_CTX;
      if (rdy[k]) r = {1'b1, CTX_W'(k)};
    end
    pick = r;
  endfunction

  gmt_pkg::gctx_t [N_SLICE-1:0] gcur;   // the global context each engine has selected
  logic [N_SLICE-1:0][N_CTX-1:0] ready, ready_w;
  logic [N_SLICE-1:0] other_any, trig_fault, trig_end, trig_stall, trig_yield, trig_q, trig_any,
                      any_issue;
  logic [N_SLICE-1:0][CTX_W:0] nxt, nxt_idle;
  always_comb begin
    for (int s = 0; s < N_SLICE; s++) begin
      logic [N_CTX-1:0] other;
      gcur[s] = gctx(s, cur[s]);
      for (int c = 0; c < N_CTX; c++) begin
        ready[s][c] = (st[gctx(s, CTX_W'(c))] == CS_READY);
        other[c] = ready[s][c] && (CTX_W'(c) != cur[s]);
      end
      other_any[s] = |other;
      trig_fault[s] = pend[gcur[s]];
      trig_end[s]   = ac_halt_i[s] | halt_pend[gcur[s]];
      trig_stall[s] = dm_any_i[gcur[s]] && (idle_cnt[s] >= sw_thresh_i) && other_any[s];
      trig_yield[s] = ac_yield_i[s] && other_any[s];
      trig_q[s]     = (quantum_i != 32'd0) && first_done[s] && (qcnt[s] >= quantum_i) && other_any[s];
      trig_any[s]   = trig_fault[s] | trig_end[s] | trig_stall[s] | trig_yield[s] | trig_q[s];
      any_issue[s]  = issued_i[s] | ac_issued_i[s];
      // ready vector once the old context has settled
      ready_w[s] = ready[s];
      if (old_next[s] == CS_READY && !pend[gcur[s]]) ready_w[s][cur[s]] = 1'b1;
      nxt[s] = pick(ready_w[s], cur[s]);
      nxt_idle[s] = pick(ready[s], cur[s]);
    end
  end

  // ---- dispatch: context 0 of every slice before context 1 of any, so tasks spread over slices.
  // Joined, only slice 0's contexts take tasks.
  logic           free_v;
  gmt_pkg::gctx_t free_c;
  always_comb begin
    free_v = 1'b0;
    free_c = '0;
    for (int c = N_CTX - 1; c >= 0; c--) begin
      for (int s = N_SLICE - 1; s >= 0; s--) begin
        if (st[gctx(s, CTX_W'(c))] == CS_FREE && (split_i || s == 0)) begin
          free_v = 1'b1;
          free_c = gctx(s, CTX_W'(c));
        end
      end
    end
  end
  logic st_pending;
  always_comb begin
    st_pending = 1'b0;
    for (int c = 0; c < NG_CTX; c++) begin
      if ((st[c] == CS_DONE || st[c] == CS_FAULT) && !st_wait[c]) st_pending = 1'b1;
    end
  end
  assign bind_req_o = enable_i && task_valid_i && free_v && !ld_busy_i && !st_pending && !st_req_o;
  assign bind_ctx_o = free_c;
  assign bind_addr_o = task_addr_i;
  assign task_pop_o = bind_req_o;

  // ---- status record
  logic           st_v;
  gmt_pkg::gctx_t st_c;
  always_comb begin
    st_v = 1'b0;
    st_c = '0;
    for (int c = NG_CTX - 1; c >= 0; c--) begin
      if ((st[c] == CS_DONE || st[c] == CS_FAULT) && !st_wait[c] &&
          !wcb_busy_i[c] && !dm_any_i[c] && !rd_busy_i[c] && !nostatus[c]) begin
        st_v = 1'b1;
        st_c = GCTX_W'(c);
      end
    end
  end
  assign st_req_o = st_v && !ld_busy_i;
  assign st_addr_o = status_addr_i[st_c];
  always_comb begin
    logic [31:0] rc;
    rc = (st[st_c] == CS_FAULT) ? (32'd16 + 32'(fcode[st_c])) : result_code_i[st_c];
    st_data_o = {
      (st[st_c] == CS_FAULT && (fcode[st_c] == F_ILLEGAL_CTRL || fcode[st_c] == F_ILLEGAL_COMP ||
                                fcode[st_c] == F_WINDOW)) ? 32'(detail[st_c]) : 32'd0,
      perf_switch_o[st_c], perf_run_o[st_c][63:32], perf_run_o[st_c][31:0],
      29'd0, fp_i[st_c], result1_i[st_c], result0_i[st_c], rc};
  end

  assign busy_o = (st != '0) || ld_busy_i;
  always_comb begin
    for (int c = 0; c < NG_CTX; c++) begin
      drain_o[c] = (st[c] == CS_DRAIN) || (st[c] == CS_FAULT) || (st[c] == CS_DONE);
    end
  end

  always_ff @(posedge clk_i) begin
    irq_done_o <= '0;
    irq_fault_o <= '0;
    ctx_cancel_o <= '0;
    if (!rst_ni) begin
      sw <= '0;   // S_IDLE
      st <= '0;
      pend <= '0;
      dr_age <= '0;
      nostatus <= '0;
      st_wait <= '0;
      halt_pend <= '0;
      sw_lat <= '0;
      sw_direct <= '0;
      sw_done_o <= '0;
      cur <= '0;
      freeze <= '1;
      fcode <= '0;
      detail <= '0;
      pend_code <= '0;
      for (int s = 0; s < N_SLICE; s++) old_next[s] <= CS_READY;
      wcnt <= '0;
      qcnt <= '0;
      idle_cnt <= '0;
      wd <= '0;
      first_done <= '0;
      perf_run_o <= '0;
      perf_stall_o <= '0;
      perf_switch_o <= '0;
      perf_bundles_o <= '0;
      perf_l2rd_o <= '0;
      perf_l2wr_o <= '0;
      perf_hit_o <= '0;
      perf_miss_o <= '0;
    end else begin
      for (int s = 0; s < N_SLICE; s++) begin
        // ---- switch engine
        unique case (sw[s])
          S_IDLE: begin
            if (nxt_idle[s][CTX_W]) begin
              cur[s] <= CTX_W'(nxt_idle[s][CTX_W-1:0]);
              sw[s] <= S_FLIP;
              wcnt[s] <= 3'd1;
            end
          end
          S_FLIP: begin
            if (wcnt[s] != 3'd0) wcnt[s] <= wcnt[s] - 3'd1;
            else begin
              freeze[s] <= 1'b0;
              sw[s] <= S_RUN;
              st[gcur[s]] <= CS_RUNNING;
              qcnt[s] <= '0;
              idle_cnt[s] <= '0;
              wd[s] <= '0;
              first_done[s] <= 1'b0;
            end
          end
          S_RUN: begin
            perf_run_o[gcur[s]] <= perf_run_o[gcur[s]] + 64'd1;
            if (!any_issue[s]) perf_stall_o[gcur[s]] <= perf_stall_o[gcur[s]] + 32'd1;
            idle_cnt[s] <= any_issue[s] ? 32'd0 : idle_cnt[s] + 32'd1;
            if (any_issue[s]) first_done[s] <= 1'b1;
            if (first_done[s]) qcnt[s] <= qcnt[s] + 32'd1;
            if (any_issue[s] || moved_i[s] || dm_any_i[gcur[s]]) wd[s] <= '0;
            else wd[s] <= wd[s] + 32'd1;
            if (trig_any[s]) begin
              freeze[s] <= 1'b1;
              sw[s] <= S_WAIT;
              wcnt[s] <= 3'd6;
              if (trig_end[s]) old_next[s] <= CS_DRAIN;
              else if (trig_stall[s]) old_next[s] <= CS_BLOCKED;
              else old_next[s] <= CS_READY;
            end
          end
          S_WAIT: begin
            if (wcnt[s] != 3'd0) wcnt[s] <= wcnt[s] - 3'd1;
            else if (pipe_empty_i[s]) begin
              perf_switch_o[gcur[s]] <= perf_switch_o[gcur[s]] + 32'd1;
              if (pend[gcur[s]]) begin
                st[gcur[s]] <= CS_FAULT;
                fcode[gcur[s]] <= pend_code[gcur[s]];
                pend[gcur[s]] <= 1'b0;
                ctx_cancel_o[gcur[s]] <= 1'b1;
                st_wait[gcur[s]] <= 1'b0;
                irq_fault_o[gcur[s]] <= 1'b0;
              end else if (halt_pend[gcur[s]] || ac_halt_i[s] || old_next[s] == CS_DRAIN) begin
                // HS, TS, and SQ work left behind needs the array or would fetch forever: it ends here
                st[gcur[s]] <= CS_DRAIN;
                ctx_cancel_o[gcur[s]] <= 1'b1;
                dr_age[gcur[s]] <= 2'd3;
              end else begin
                st[gcur[s]] <= old_next[s];
              end
              halt_pend[gcur[s]] <= 1'b0;
              if (nxt[s][CTX_W]) begin
                cur[s] <= CTX_W'(nxt[s][CTX_W-1:0]);
                sw[s] <= S_FLIP;
                wcnt[s] <= 3'd1;
              end else begin
                sw[s] <= S_IDLE;
              end
            end
          end
          default: sw[s] <= S_IDLE;
        endcase

        // an AC HALT can commit while freeze is still on its way to the AC
        if (ac_halt_i[s] && sw[s] != S_RUN && !(sw[s] == S_WAIT && wcnt[s] == 3'd0 && pipe_empty_i[s])) begin
          halt_pend[gcur[s]] <= 1'b1;
        end

        // ---- switch latency, trigger to unfreeze, direct switches only
        sw_done_o[s] <= 1'b0;
        if (sw[s] == S_RUN && trig_any[s]) begin
          sw_lat[s] <= 8'd0;
          sw_direct[s] <= 1'b1;
        end else if (sw[s] != S_RUN) begin
          sw_lat[s] <= sw_lat[s] + 8'd1;
          if (sw[s] == S_IDLE) sw_direct[s] <= 1'b0;
        end
        if (sw[s] == S_FLIP && wcnt[s] == 3'd0 && sw_direct[s]) sw_done_o[s] <= 1'b1;

        // ---- fault capture
        if (fault_v_i[s] && sw[s] == S_RUN && !pend[gcur[s]]) begin
          pend[gcur[s]] <= 1'b1;
          pend_code[gcur[s]] <= fault_code_i[s];
          detail[gcur[s]] <= fault_pc_i[s];
        end
        if (sw[s] == S_RUN && watchdog_i != 32'd0 && wd[s] >= watchdog_i && !pend[gcur[s]]) begin
          pend[gcur[s]] <= 1'b1;
          pend_code[gcur[s]] <= F_WATCHDOG;
        end
      end

      for (int c = 0; c < NG_CTX; c++) begin
        logic live;
        int sl;
        sl = gslice(GCTX_W'(c));
        live = (st[c] == CS_RUNNING) || (st[c] == CS_READY) || (st[c] == CS_BLOCKED) ||
               (st[c] == CS_LOADING) || (st[c] == CS_DRAIN);
        if (live && !pend[c]) begin
          if (axi_err_i[c]) begin
            pend[c] <= 1'b1;
            pend_code[c] <= F_AXI_ERR;
          end else if (abort_i[c]) begin
            pend[c] <= 1'b1;
            pend_code[c] <= F_ABORT;
          end
        end
        // context state transitions outside the switch engine
        if (st[c] == CS_BLOCKED && !dm_any_i[c] && !pend[c]) st[c] <= CS_READY;
        if (pend[c] && (st[c] == CS_READY || st[c] == CS_BLOCKED || st[c] == CS_DRAIN) &&
            !(sw[sl] == S_FLIP && cur[sl] == lctx(GCTX_W'(c)))) begin
          st[c] <= CS_FAULT;
          fcode[c] <= pend_code[c];
          pend[c] <= 1'b0;
          ctx_cancel_o[c] <= 1'b1;
          st_wait[c] <= 1'b0;
        end
        if (st[c] == CS_DRAIN && dr_age[c] != 2'd0) dr_age[c] <= dr_age[c] - 2'd1;
        if (st[c] == CS_DRAIN && dr_age[c] == 2'd0 && !pend[c] && !wcb_busy_i[c] && ts_idle_i[c] &&
            !dm_any_i[c] && !rd_busy_i[c]) begin
          st[c] <= CS_DONE;
          st_wait[c] <= 1'b0;
        end
        // no status record possible: finish without one
        if (st[c] == CS_FAULT && nostatus[c] && !wcb_busy_i[c] && !dm_any_i[c] && !rd_busy_i[c]) begin
          st[c] <= CS_FREE;
          irq_fault_o[c] <= 1'b1;
          nostatus[c] <= 1'b0;
        end
      end

      // ---- bind and load
      if (bind_req_o) begin
        st[bind_ctx_o] <= CS_LOADING;
        fcode[bind_ctx_o] <= F_NONE;
        pend[bind_ctx_o] <= 1'b0;
        nostatus[bind_ctx_o] <= 1'b0;
        halt_pend[bind_ctx_o] <= 1'b0;
        detail[bind_ctx_o] <= '0;
        perf_run_o[bind_ctx_o] <= '0;
        perf_stall_o[bind_ctx_o] <= '0;
        perf_switch_o[bind_ctx_o] <= '0;
        perf_bundles_o[bind_ctx_o] <= '0;
        perf_l2rd_o[bind_ctx_o] <= '0;
        perf_l2wr_o[bind_ctx_o] <= '0;
        perf_hit_o[bind_ctx_o] <= '0;
        perf_miss_o[bind_ctx_o] <= '0;
      end
      if (ld_done_i) begin
        if (ld_fault_i != F_NONE || pend[ld_ctx_i]) begin
          st[ld_ctx_i] <= CS_FAULT;
          fcode[ld_ctx_i] <= (ld_fault_i != F_NONE) ? ld_fault_i : pend_code[ld_ctx_i];
          pend[ld_ctx_i] <= 1'b0;
          nostatus[ld_ctx_i] <= ld_nostatus_i;
          ctx_cancel_o[ld_ctx_i] <= 1'b1;
          st_wait[ld_ctx_i] <= 1'b0;
        end else begin
          st[ld_ctx_i] <= CS_READY;
        end
      end

      // ---- status record
      if (st_req_o && !st_wait[st_c]) st_wait[st_c] <= 1'b1;
      if (st_done_i) begin
        for (int c = 0; c < NG_CTX; c++) begin
          if (st_wait[c]) begin
            st_wait[c] <= 1'b0;
            st[c] <= CS_FREE;
            if (st[c] == CS_FAULT) irq_fault_o[c] <= 1'b1;
            else irq_done_o[c] <= irq_on_done_i[c];
          end
        end
      end

      // ---- counters
      // the count lags issue through the status tree, so it continues until the flip
      for (int s = 0; s < N_SLICE; s++) begin
        if (sw[s] == S_RUN || sw[s] == S_WAIT)
          perf_bundles_o[gcur[s]] <= perf_bundles_o[gcur[s]] + 32'(bundles_i[s]);
      end
      for (int c = 0; c < NG_CTX; c++) begin
        perf_hit_o[c] <= perf_hit_o[c] + 32'(l1_hit_i[c]);
        perf_miss_o[c] <= perf_miss_o[c] + 32'(l1_miss_i[c]);
        perf_l2rd_o[c] <= perf_l2rd_o[c] + 32'(l1_fill_i[c]) * 32'd64;
      end
      if (wr_bytes_v_i) perf_l2wr_o[wr_bytes_ctx_i] <= perf_l2wr_o[wr_bytes_ctx_i] + 32'(wr_bytes_i);
    end
  end

`ifdef GMT_ASSERT
  logic [N_SLICE-1:0][2:0] n_run;
  always_comb begin
    for (int s = 0; s < N_SLICE; s++) begin
      n_run[s] = 3'd0;
      for (int c = 0; c < N_CTX; c++) n_run[s] = n_run[s] + 3'(st[gctx(s, CTX_W'(c))] == CS_RUNNING);
    end
  end
  always_ff @(posedge clk_i) if (rst_ni) begin
    for (int s = 0; s < N_SLICE; s++) begin
      assert (n_run[s] <= 3'd1) else $fatal(1, "two contexts RUNNING in one slice");
      assert (!sw_done_o[s] || sw_lat[s] + 8'd3 <= 8'(SWITCH_LAT)) else $fatal(1, "switch over SWITCH_LAT");
      assert (split_i || s == 0 || sw[s] == S_IDLE) else $fatal(1, "a joined slice's engine left IDLE");
    end
    for (int c = 0; c < NG_CTX; c++) begin
      assert (!(st[c] == CS_DONE && dm_any_i[c])) else $fatal(1, "DM non-zero at DONE");
    end
  end
`endif
endmodule
