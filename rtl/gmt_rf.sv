// Banked register file (spec 5.1, 9.2): 32 words per context, 13 read and 3 write ports.
import gmt_pkg::*;
module gmt_rf (
  input  logic              clk_i,
  input  logic              rst_ni,
  input  gmt_pkg::ctx_t              cur_ctx_i,
  input  logic [N_CTX-1:0]  ctx_clear_i,
  input  logic [11:0][4:0]  raddr_i,
  output logic [11:0][31:0] rdata_o,
  input  logic [1:0]        we_i,
  input  logic [1:0][4:0]   waddr_i,
  input  logic [1:0][31:0]  wdata_i,
  input  logic [4:0]        c_raddr_i,
  output logic [31:0]       c_rdata_o,
  input  logic              c_we_i,
  input  logic [4:0]        c_waddr_i,
  input  logic [31:0]       c_wdata_i
);
  logic [N_CTX-1:0][31:0][31:0] rf;

  always_comb begin
    for (int i = 0; i < 12; i++) rdata_o[i] = rf[cur_ctx_i][raddr_i[i]];
    c_rdata_o = rf[cur_ctx_i][c_raddr_i];
  end

  // Writes decoded per register: CU1 over CU0 over control, as the three indexed writes gave in
  // program order. Indexed, they became shifters chained in that order, with the control engine's
  // write, late from its commit, at the head. Here its hit, masked by the CU hits, picks the last
  // select.
  always_ff @(posedge clk_i) begin
    for (int c = 0; c < N_CTX; c++) begin
      if (!rst_ni || ctx_clear_i[c]) begin
        rf[c] <= '0;
      end else if (CTX_W'(c) == cur_ctx_i) begin
        for (int r = 0; r < 32; r++) begin
          logic h0, h1, hc;
          h1 = we_i[1] && (waddr_i[1] == 5'(r));
          h0 = we_i[0] && (waddr_i[0] == 5'(r));
          hc = c_we_i && (c_waddr_i == 5'(r)) && !h0 && !h1;
          if (hc) rf[c][r] <= c_wdata_i;
          else if (h1) rf[c][r] <= wdata_i[1];
          else if (h0) rf[c][r] <= wdata_i[0];
        end
      end
    end
  end
endmodule
