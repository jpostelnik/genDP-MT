// Flat-port wrapper around gmt_l1 for the randomized ordering test.
import gmt_pkg::*;
module l1_wrap (
  input  logic                    clk_i,
  input  logic                    rst_ni,
  input  logic [N_REQ-1:0]        v_i,
  input  logic [N_REQ-1:0]        wr_i,
  input  logic [N_REQ-1:0]        pf_i,
  input  logic [N_REQ-1:0][31:0]  addr_i,
  input  logic [N_REQ-1:0][31:0]  wdata_i,
  input  logic [N_REQ-1:0][5:0]   tag_i,
  output logic [N_REQ-1:0]        ready_o,
  output logic [N_REQ-1:0]        rv_o,
  output logic [N_REQ-1:0][5:0]   rtag_o,
  output logic [N_REQ-1:0][127:0] rdata_o,
  input  logic                    inval_i,
  input  logic [NG_CTX-1:0]       drain_i,
  output logic [NG_CTX-1:0]       dm_any_o,
  output logic [NG_CTX-1:0]       wcb_busy_o,
  output logic [2:0]              assert_o,
  output logic [N_BANK-1:0]       ar_valid_o,
  output logic [N_BANK-1:0][31:0] ar_addr_o,
  input  logic [N_BANK-1:0]       ar_ready_i,
  input  logic [N_BANK-1:0]       r_valid_i,
  input  logic [127:0]            r_data_i,
  input  logic                    r_last_i,
  output logic [N_BANK-1:0]       r_ready_o,
  output logic                    aw_valid_o,
  output logic [31:0]             aw_addr_o,
  input  logic                    aw_ready_i,
  output logic                    w_valid_o,
  output logic [127:0]            w_data_o,
  output logic [15:0]             w_strb_o,
  output logic                    w_last_o,
  input  logic                    w_ready_i,
  input  logic                    b_valid_i,
  output logic [7:0]              n_req_o,     // so the bench can check its NREQ and NBANK
  output logic [7:0]              n_bank_o
);
  logic [N_REQ-1:0][L1_REQ_W-1:0] req;
  logic [N_REQ-1:0][L1_RSP_W-1:0] rsp;
  for (genvar r = 0; r < N_REQ; r++) begin : g_r
    gmt_pkg::l1_req_t q;
    gmt_pkg::l1_rsp_t s;
    always_comb begin
      q = '0;
      q.write = wr_i[r];
      q.pf = pf_i[r];
      q.addr = addr_i[r];
      q.wdata = wdata_i[r];
      q.be = 4'hf;
      q.ctx = GCTX_W'(32'(addr_i[r][6:4]) % NG_CTX);   // a word belongs to one context, lines are shared
      q.tag = tag_i[r];
    end
    assign req[r] = q;
    assign s = rsp[r];
    assign rtag_o[r] = s.tag;
    assign rdata_o[r] = s.data;
  end
  assign n_req_o = 8'(N_REQ);
  assign n_bank_o = 8'(N_BANK);
  logic [NG_CTX-1:0][L1_WAYS-1:0] wm;
  assign wm = '0;
  /* verilator lint_off PINCONNECTEMPTY */
  gmt_l1 u (
    .clk_i, .rst_ni, .req_valid_i(v_i), .req_i(req), .req_ready_o(ready_o), .rsp_valid_o(rv_o),
    .rsp_o(rsp), .waymask_i(wm), .inval_i, .drain_i, .dm_any_o, .rd_busy_o(), .wcb_busy_o, .err_o(), .hit_o(),
    .miss_o(), .fill_o(), .wr_bytes_v_o(), .wr_bytes_ctx_o(), .wr_bytes_o(), .assert_o,
    .ar_valid_o, .ar_addr_o, .ar_ready_i, .r_valid_i, .r_data_i, .r_last_i, .r_err_i(1'b0), .r_ready_o,
    .aw_valid_o, .aw_addr_o, .aw_ready_i, .w_valid_o, .w_data_o, .w_strb_o, .w_last_o, .w_ready_i,
    .b_valid_i, .b_err_i(1'b0));
  /* verilator lint_on PINCONNECTEMPTY */
endmodule
