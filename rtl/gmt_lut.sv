// Lookup table (spec 5.6): per context, two copies for one read per CU per cycle.
// Control access stalls CU lookups (the caller drops cu_req). Loader writes both copies.
import gmt_pkg::*;
module gmt_lut (
  input  logic              clk_i,
  input  gmt_pkg::ctx_t              cur_ctx_i,
  input  logic [1:0]        cu_req_i,
  input  logic [1:0][7:0]   cu_addr_i,
  output logic [1:0][15:0]  cu_q_o,
  input  logic              k_req_i,
  input  logic              k_we_i,
  input  logic [7:0]        k_addr_i,
  input  logic [15:0]       k_wdata_i,
  input  logic [N_CTX-1:0]  ld_we_i,
  input  logic [7:0]        ld_addr_i,
  input  logic [15:0]       ld_data_i
);
  logic [N_CTX-1:0][1:0][15:0] q;
  assign cu_q_o = q[cur_ctx_i];

  for (genvar c = 0; c < N_CTX; c++) begin : g_ctx
    for (genvar k = 0; k < 2; k++) begin : g_copy
      logic       cur, en, we;
      logic [7:0] addr;
      logic [15:0] wdata;
      assign cur = (cur_ctx_i == CTX_W'(c));
      always_comb begin
        en = 1'b0;
        we = 1'b0;
        addr = cu_addr_i[k];
        wdata = k_wdata_i;
        if (ld_we_i[c]) begin
          en = 1'b1;
          we = 1'b1;
          addr = ld_addr_i;
          wdata = ld_data_i;
        end else if (cur && k_req_i && (k_we_i || (k == 0))) begin
          en = 1'b1;
          we = k_we_i;
          addr = k_addr_i;
        end else if (cur && cu_req_i[k]) begin
          en = 1'b1;
        end
      end
      gmt_sram_1rw #(.WORDS(LUT_ENTRIES), .WIDTH(16), .MASK_W(1)) u_ram (
        .clk_i(clk_i), .en_i(en), .we_i(we), .wmask_i(1'b1), .addr_i(addr), .wdata_i(wdata),
        .rdata_o(q[c][k]));
    end
  end
endmodule
