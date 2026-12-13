// Scratchpad (spec 8.2): two single-port banks with lane write enables, windowing done by callers.
// Compute writes (WB, which never stalls) win. The control-engine port wins over compute reads:
// gmt_pe tells the compute engine not to read SPM in a cycle the control engine uses it, so the
// grant here depends only on compute writes, never on compute issue.
import gmt_pkg::*;
module gmt_spm (
  input  logic                         clk_i,
  // compute side, per bank
  input  logic [1:0]                   c_en_i,
  input  logic [1:0]                   c_we_i,
  input  logic [1:0][1:0]              c_mask_i,
  input  logic [1:0][SPM_A_W-1:0]      c_addr_i,
  input  logic [1:0][31:0]             c_wdata_i,
  output logic [1:0][31:0]             q_o,
  // control-engine port
  input  logic                         k_req_i,
  input  logic                         k_we_i,
  input  logic                         k_bank_i,
  input  logic [1:0]                   k_mask_i,
  input  logic [SPM_A_W-1:0]           k_addr_i,
  input  logic [31:0]                  k_wdata_i,
  output logic                         k_gnt_o
);
  assign k_gnt_o = k_req_i && !c_we_i[k_bank_i];

  for (genvar b = 0; b < 2; b++) begin : g_bank
    logic                k_here;
    logic                en, we;
    logic [1:0]          mask;
    logic [SPM_A_W-1:0]  addr;
    logic [31:0]         wdata;
    assign k_here = k_gnt_o && (k_bank_i == 1'(b));
    assign en    = c_en_i[b] | k_here;
    assign we    = c_en_i[b] ? c_we_i[b] : k_we_i;
    assign mask  = c_en_i[b] ? c_mask_i[b] : k_mask_i;
    assign addr  = c_en_i[b] ? c_addr_i[b] : k_addr_i;
    assign wdata = c_en_i[b] ? c_wdata_i[b] : k_wdata_i;
    gmt_sram_1rw #(.WORDS(SPM_BANK_WORDS), .WIDTH(32), .MASK_W(2)) u_ram (
      .clk_i(clk_i), .en_i(en), .we_i(we), .wmask_i(mask), .addr_i(addr), .wdata_i(wdata),
      .rdata_o(q_o[b]));
`ifdef GMT_ASSERT
    always_ff @(posedge clk_i)
      assert (!(k_here && c_en_i[b])) else $fatal(1, "SPM bank %0d: compute and control in one cycle", b);
`endif
  end
endmodule
