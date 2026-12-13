// Block-timing wrapper for flow/genus_block.tcl: gmt_l1 behind its request slices (gmt_l1_inq),
// wired as gmt_top wires them, so the request loop the slices break is not an input-to-output path.
// The slices' rd_o and st_o come out as ports so Genus keeps that logic.
import gmt_pkg::*;
module gmt_l1_sliced (
  input  logic                          clk_i,
  input  logic                          rst_ni,
  input  logic [N_REQ-1:0]              req_valid_i,
  input  logic [N_REQ-1:0][L1_REQ_W-1:0] req_i,
  output logic [N_REQ-1:0]              req_ready_o,
  output logic [N_REQ-1:0]              rsp_valid_o,
  output logic [N_REQ-1:0][L1_RSP_W-1:0] rsp_o,
  input  logic [NG_CTX-1:0][L1_WAYS-1:0] waymask_i,
  input  logic                          inval_i,
  input  logic [NG_CTX-1:0]              drain_i,
  output logic [NG_CTX-1:0]              dm_any_o,
  output logic [NG_CTX-1:0]              rd_busy_o,
  output logic [NG_CTX-1:0]              wcb_busy_o,
  output logic [NG_CTX-1:0]              err_o,
  output logic [NG_CTX-1:0][BANK_C_W-1:0] hit_o,
  output logic [NG_CTX-1:0][BANK_C_W-1:0] miss_o,
  output logic [NG_CTX-1:0][BANK_C_W-1:0] fill_o,
  output logic                          wr_bytes_v_o,
  output gmt_pkg::gctx_t                wr_bytes_ctx_o,
  output logic [6:0]                    wr_bytes_o,
  output logic [2:0]                    assert_o,
  output logic [N_BANK-1:0]             ar_valid_o,
  output logic [N_BANK-1:0][31:0]       ar_addr_o,
  input  logic [N_BANK-1:0]             ar_ready_i,
  input  logic [N_BANK-1:0]             r_valid_i,
  input  logic [127:0]                  r_data_i,
  input  logic                          r_last_i,
  input  logic                          r_err_i,
  output logic [N_BANK-1:0]             r_ready_o,
  output logic                          aw_valid_o,
  output logic [31:0]                   aw_addr_o,
  input  logic                          aw_ready_i,
  output logic                          w_valid_o,
  output logic [127:0]                  w_data_o,
  output logic [15:0]                   w_strb_o,
  output logic                          w_last_o,
  input  logic                          w_ready_i,
  input  logic                          b_valid_i,
  input  logic                          b_err_i
);
  logic [N_REQ-1:0] q_v, q_r;
  logic [N_REQ-1:0][L1_REQ_W-1:0] q;
  logic [NG_CTX-1:0] inq_rd, inq_st, l1_rd_busy, l1_wcb_busy;

  gmt_l1_inq u_l1_inq (
    .clk_i, .rst_ni, .s_valid_i(req_valid_i), .s_req_i(req_i), .s_ready_o(req_ready_o),
    .m_valid_o(q_v), .m_req_o(q), .m_ready_i(q_r), .rd_o(inq_rd), .st_o(inq_st));
  assign rd_busy_o  = l1_rd_busy | inq_rd;
  assign wcb_busy_o = l1_wcb_busy | inq_st;

  gmt_l1 u_l1 (
    .clk_i, .rst_ni, .req_valid_i(q_v), .req_i(q), .req_ready_o(q_r),
    .rsp_valid_o, .rsp_o, .waymask_i, .inval_i, .drain_i,
    .dm_any_o, .rd_busy_o(l1_rd_busy), .wcb_busy_o(l1_wcb_busy), .err_o,
    .hit_o, .miss_o, .fill_o, .wr_bytes_v_o, .wr_bytes_ctx_o, .wr_bytes_o,
    .assert_o, .ar_valid_o, .ar_addr_o, .ar_ready_i, .r_valid_i, .r_data_i, .r_last_i,
    .r_err_i, .r_ready_o, .aw_valid_o, .aw_addr_o, .aw_ready_i, .w_valid_o, .w_data_o,
    .w_strb_o, .w_last_o, .w_ready_i, .b_valid_i, .b_err_i);
endmodule
