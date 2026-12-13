// AXI4-Lite CSR slave and task queue (spec 10.2, 10.5).
import gmt_pkg::*;
module gmt_csr (
  input  logic                    clk_i,
  input  logic                    rst_ni,
  // AXI4-Lite
  input  logic [11:0]             s_awaddr_i,
  input  logic                    s_awvalid_i,
  output logic                    s_awready_o,
  input  logic [31:0]             s_wdata_i,
  input  logic                    s_wvalid_i,
  output logic                    s_wready_o,
  output logic [1:0]              s_bresp_o,
  output logic                    s_bvalid_o,
  input  logic                    s_bready_i,
  input  logic [11:0]             s_araddr_i,
  input  logic                    s_arvalid_i,
  output logic                    s_arready_o,
  output logic [31:0]             s_rdata_o,
  output logic [1:0]              s_rresp_o,
  output logic                    s_rvalid_o,
  input  logic                    s_rready_i,
  // to the core
  output logic                    enable_o,
  output logic                    soft_reset_o,
  output logic                    split_o,       // MODE.SPLIT: slices run their own tasks
  output logic                    mode_chg_o,    // pulse: MODE.SPLIT changed
  output logic [31:0]             quantum_o,
  output logic [31:0]             sw_thresh_o,
  output logic [31:0]             watchdog_o,
  output logic                    task_valid_o,
  output logic [31:0]             task_addr_o,
  input  logic                    task_pop_i,
  output logic [NG_CTX-1:0]        abort_o,
  output logic                    irq_o,
  // from the core
  input  logic                    busy_i,
  input  logic [NG_CTX-1:0][3:0]   state_i,
  input  logic [NG_CTX-1:0][31:0]  pc_i,
  input  logic [NG_CTX-1:0][31:0]  desc_i,
  input  logic [NG_CTX-1:0][3:0]   fault_i,
  input  logic [NG_CTX-1:0][63:0]  perf_run_i,
  input  logic [NG_CTX-1:0][31:0]  perf_stall_i,
  input  logic [NG_CTX-1:0][31:0]  perf_switch_i,
  input  logic [NG_CTX-1:0][31:0]  perf_bundles_i,
  input  logic [NG_CTX-1:0][31:0]  perf_l2rd_i,
  input  logic [NG_CTX-1:0][31:0]  perf_l2wr_i,
  input  logic [NG_CTX-1:0][31:0]  perf_hit_i,
  input  logic [NG_CTX-1:0][31:0]  perf_miss_i,
  input  logic [NG_CTX-1:0]        irq_done_i,
  input  logic [NG_CTX-1:0]        irq_fault_i
);
  logic [31:0] irq_status, irq_enable;
  logic        irq_q;
  logic        q_overflow;
  logic [7:0][31:0] tq;
  logic [2:0]  tq_h, tq_t;
  logic [3:0]  tq_n;

  assign task_valid_o = (tq_n != 4'd0);
  assign task_addr_o = tq[tq_h];

  // ---- write channel: capture AW and W, then act
  logic        aw_got, w_got;
  logic [11:0] aw_a;
  logic [31:0] w_d;
  logic        wr_do;
  assign s_bresp_o = 2'b00;
  assign s_rresp_o = 2'b00;
  assign wr_do = aw_got && w_got;
  assign irq_o = irq_q;

  function automatic logic [31:0] w1c(input logic [31:0] v, input logic [31:0] clr);
    w1c = v & ~clr;
  endfunction

  // ---- reads
  logic [31:0] rdv;
  logic [11:0] ra;         // the address is registered first, so the decode is off the input path
  logic        ar_pend;
  logic [11:0] co;
  int          cidx;
  always_comb begin
    rdv = 32'd0;
    co = 12'd0;
    cidx = 0;
    unique case (ra)
      12'h000: rdv = 32'h474D5458;
      12'h004: rdv = {11'd0, 4'(N_SLICE), 5'(N_BANK), 4'(N_CTX), 8'(N_PE)};
      12'h008: rdv = {31'd0, enable_o};
      12'h00C: rdv = {30'd0, q_overflow, busy_i};
      12'h010: rdv = irq_status;
      12'h014: rdv = irq_enable;
      12'h01C: rdv = {23'd0, tq_n == 4'd8, 4'd0, tq_n};
      12'h020: rdv = quantum_o;
      12'h024: rdv = sw_thresh_o;
      12'h028: rdv = watchdog_o;
      12'h02C: rdv = {31'd0, split_o};
      default: rdv = 32'd0;
    endcase
    if (ra >= 12'h100 && ra < 12'(32'h100 + 32'h40 * NG_CTX)) begin
      co = ra - 12'h100;
      cidx = 32'(co[11:6]);
      unique case (co[5:0])
        6'h00: rdv = {28'd0, state_i[cidx]};
        6'h04: rdv = pc_i[cidx];
        6'h08: rdv = desc_i[cidx];
        6'h0C: rdv = {28'd0, fault_i[cidx]};
        6'h14: rdv = perf_run_i[cidx][31:0];
        6'h18: rdv = perf_run_i[cidx][63:32];
        6'h1C: rdv = perf_stall_i[cidx];
        6'h20: rdv = perf_switch_i[cidx];
        6'h24: rdv = perf_bundles_i[cidx];
        6'h28: rdv = perf_l2rd_i[cidx];
        6'h2C: rdv = perf_l2wr_i[cidx];
        6'h30: rdv = perf_hit_i[cidx];
        6'h34: rdv = perf_miss_i[cidx];
        default: rdv = 32'd0;
      endcase
    end
  end

  logic [NG_CTX-1:0] irq_set_done, irq_set_fault;
  assign irq_set_done = irq_done_i;
  assign irq_set_fault = irq_fault_i;

  // handshake state after this cycle: the ready outputs are registers (spec 13.5)
  logic aw_fire, w_fire, ar_fire, r_fire, b_fire, aw_got_n, w_got_n, bvalid_n, ar_pend_n, rvalid_n;
  assign aw_fire = s_awvalid_i && s_awready_o;
  assign w_fire = s_wvalid_i && s_wready_o;
  assign ar_fire = s_arvalid_i && s_arready_o;
  assign r_fire = s_rvalid_o && s_rready_i;
  assign b_fire = s_bvalid_o && s_bready_i;
  assign aw_got_n = (aw_got || aw_fire) && !wr_do;
  assign w_got_n = (w_got || w_fire) && !wr_do;
  assign bvalid_n = wr_do || (s_bvalid_o && !b_fire);
  assign ar_pend_n = ar_fire;
  assign rvalid_n = ar_pend || (s_rvalid_o && !r_fire);

  logic soft_now;          // this write asks for SOFT_RESET
  assign soft_now = wr_do && (aw_a == 12'h008) && w_d[1];

  always_ff @(posedge clk_i) begin
    soft_reset_o <= 1'b0;
    abort_o <= '0;
    mode_chg_o <= 1'b0;
    if (!rst_ni) begin
      enable_o <= 1'b0;
      split_o <= 1'b0;
      quantum_o <= 32'd65536;
      sw_thresh_o <= 32'd8;
      watchdog_o <= 32'd1048576;
      irq_status <= '0;
      irq_enable <= '0;
      irq_q <= 1'b0;
      q_overflow <= 1'b0;
      tq_h <= '0;
      tq_t <= '0;
      tq_n <= '0;
      aw_got <= 1'b0;
      w_got <= 1'b0;
      s_bvalid_o <= 1'b0;
      s_rvalid_o <= 1'b0;
      s_awready_o <= 1'b0;
      s_wready_o <= 1'b0;
      s_arready_o <= 1'b0;
      ar_pend <= 1'b0;
    end else begin
      logic push;
      push = 1'b0;
      // write path
      if (aw_fire) aw_a <= s_awaddr_i;
      if (w_fire) w_d <= s_wdata_i;
      aw_got <= aw_got_n;
      w_got <= w_got_n;
      s_bvalid_o <= bvalid_n;
      s_awready_o <= !aw_got_n && !bvalid_n;
      s_wready_o <= !w_got_n && !bvalid_n;
      irq_q <= (irq_status & irq_enable) != 32'd0;
      for (int c = 0; c < NG_CTX; c++) begin
        if (irq_set_done[c]) irq_status[c] <= 1'b1;
        if (irq_set_fault[c]) irq_status[8 + c] <= 1'b1;
      end
      if (wr_do) begin
        unique case (aw_a)
          12'h008: begin
            enable_o <= w_d[0];
            soft_reset_o <= w_d[1];
            q_overflow <= 1'b0;
          end
          12'h010: irq_status <= w1c(irq_status, w_d);
          12'h014: irq_enable <= w_d;
          12'h018: begin
            if (tq_n == 4'd8) q_overflow <= 1'b1;
            else begin
              tq[tq_t] <= w_d;
              tq_t <= tq_t + 3'd1;
              push = 1'b1;
            end
          end
          12'h020: quantum_o <= w_d;
          12'h024: sw_thresh_o <= w_d;
          12'h028: watchdog_o <= w_d;
          // MODE changes only with every context FREE and the queue empty, else the write is ignored
          12'h02C: if (N_SLICE > 1 && !busy_i && tq_n == 4'd0 && split_o != w_d[0]) begin
            split_o <= w_d[0];
            mode_chg_o <= 1'b1;
          end
          default: ;
        endcase
        if (aw_a >= 12'h100 && aw_a < 12'(32'h100 + 32'h40 * NG_CTX) && aw_a[5:0] == 6'h10 && w_d[0]) begin
          abort_o[32'(aw_a[11:6]) - 4] <= 1'b1;
        end
      end
      if (task_pop_i) tq_h <= tq_h + 3'd1;
      tq_n <= tq_n + 4'(push) - 4'(task_pop_i);
      // read path: capture the address, decode, then answer
      if (ar_fire) ra <= s_araddr_i;
      if (ar_pend) s_rdata_o <= rdv;
      ar_pend <= ar_pend_n;
      s_rvalid_o <= rvalid_n;
      s_arready_o <= !ar_pend_n && !rvalid_n;
      // spec 10.2: SOFT_RESET returns the CSRs and the queue to reset at once. The AXI4-Lite
      // handshake above carries on, so the write that asked for it still gets its response.
      if (soft_now) begin
        enable_o <= 1'b0;
        split_o <= 1'b0;
        quantum_o <= 32'd65536;
        sw_thresh_o <= 32'd8;
        watchdog_o <= 32'd1048576;
        irq_status <= '0;
        irq_enable <= '0;
        irq_q <= 1'b0;
        q_overflow <= 1'b0;
        tq_h <= '0;
        tq_t <= '0;
        tq_n <= '0;
      end
    end
  end
endmodule
