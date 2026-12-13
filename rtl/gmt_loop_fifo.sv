// Windowed loop FIFO (spec 7.1): one word in and one word out per cycle, two parity banks so a read
// and a write rarely collide. Per-context base, size, pointers. Output stage per context.
import gmt_pkg::*;
module gmt_loop_fifo (
  input  logic                   clk_i,
  input  logic                   rst_ni,
  input  gmt_pkg::ctx_t                   cur_ctx_i,
  input  logic [N_CTX-1:0]       ctx_clear_i,
  input  logic [N_CTX-1:0][15:0] base_i,
  input  logic [N_CTX-1:0][15:0] size_i,
  input  logic                   in_valid_i,
  output logic                   in_ready_o,
  input  logic [31:0]            in_data_i,
  output logic                   out_valid_o,
  output logic [31:0]            out_data_o,
  input  logic                   out_pop_i
);
  localparam int BW = $clog2(LOOP_WORDS / 2);
  logic [N_CTX-1:0][15:0]     wp, rp, total, stored;
  logic [N_CTX-1:0][3:0][31:0] om;
  logic [N_CTX-1:0][2:0]      ocnt;
  logic [N_CTX-1:0][1:0]      oh, ow;
  logic                       rd_pend;
  logic                       rd_bank_q;
  gmt_pkg::ctx_t                       rd_ctx_q;

  logic [15:0] size, wphys, rphys;
  logic [2:0]  occ;
  logic        rd_now, wr_bank, rd_bank;
  logic [1:0][31:0] q;
  assign size  = size_i[cur_ctx_i];
  assign wphys = base_i[cur_ctx_i] + wp[cur_ctx_i];
  assign rphys = base_i[cur_ctx_i] + rp[cur_ctx_i];
  assign wr_bank = wphys[0];
  assign rd_bank = rphys[0];
  assign occ = ocnt[cur_ctx_i] + 3'(rd_pend);
  assign rd_now = (stored[cur_ctx_i] != 16'd0) && (occ < 3'd3);
  assign in_ready_o = (total[cur_ctx_i] < size) && !(rd_now && (rd_bank == wr_bank));
  assign out_valid_o = (ocnt[cur_ctx_i] != 3'd0);
  assign out_data_o = om[cur_ctx_i][oh[cur_ctx_i]];

  logic wr_now;
  assign wr_now = in_valid_i && in_ready_o;

  for (genvar b = 0; b < 2; b++) begin : g_bank
    logic rd_b, wr_b;
    assign rd_b = rd_now && (rd_bank == 1'(b));
    assign wr_b = wr_now && (wr_bank == 1'(b));
    gmt_sram_1rw #(.WORDS(LOOP_WORDS / 2), .WIDTH(32), .MASK_W(1)) u_ram (
      .clk_i(clk_i), .en_i(rd_b | wr_b), .we_i(wr_b), .wmask_i(1'b1),
      .addr_i(wr_b ? wphys[BW:1] : rphys[BW:1]), .wdata_i(in_data_i), .rdata_o(q[b]));
  end

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      rd_pend <= 1'b0;
      rd_bank_q <= 1'b0;
      rd_ctx_q <= '0;
    end else begin
      rd_pend <= rd_now;
      rd_bank_q <= rd_bank;
      rd_ctx_q <= cur_ctx_i;
    end
    for (int c = 0; c < N_CTX; c++) begin
      if (!rst_ni || ctx_clear_i[c]) begin
        wp[c] <= '0;
        rp[c] <= '0;
        total[c] <= '0;
        stored[c] <= '0;
        ocnt[c] <= '0;
        oh[c] <= '0;
        ow[c] <= '0;
      end else begin
        logic is_cur, cap, pop;
        is_cur = (CTX_W'(c) == cur_ctx_i);
        cap = rd_pend && (rd_ctx_q == CTX_W'(c));
        pop = is_cur && out_pop_i;
        if (cap) begin
          om[c][ow[c]] <= q[rd_bank_q];
          ow[c] <= ow[c] + 2'd1;
        end
        if (pop) oh[c] <= oh[c] + 2'd1;
        ocnt[c] <= ocnt[c] + 3'(cap) - 3'(pop);
        if (is_cur) begin
          if (wr_now) wp[c] <= (wp[c] + 16'd1 == size) ? 16'd0 : wp[c] + 16'd1;
          if (rd_now) rp[c] <= (rp[c] + 16'd1 == size) ? 16'd0 : rp[c] + 16'd1;
          stored[c] <= stored[c] + 16'(wr_now) - 16'(rd_now);
          total[c] <= total[c] + 16'(wr_now) - 16'(pop);
        end
      end
    end
  end
endmodule
