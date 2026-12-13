// The elastic leaf modules side by side, for tb/leaf/tb_fifo.cpp (spec 14.1).
import gmt_pkg::*;
module leaf_wrap (
  input  logic                   clk_i,
  input  logic                   rst_ni,
  input  gmt_pkg::ctx_t          cur_ctx_i,
  input  logic [N_CTX-1:0]       ctx_clear_i,
  // link FIFO
  output logic                   l_credit_o,
  input  logic                   l_rsv_i,
  input  logic                   l_push_i,
  input  logic [31:0]            l_data_i,
  output logic                   l_valid_o,
  output logic [31:0]            l_head_o,
  input  logic                   l_pop_i,
  // loop FIFO
  input  logic [N_CTX-1:0][15:0] p_base_i,
  input  logic [N_CTX-1:0][15:0] p_size_i,
  input  logic                   p_in_valid_i,
  output logic                   p_in_ready_o,
  input  logic [31:0]            p_in_data_i,
  output logic                   p_out_valid_o,
  output logic [31:0]            p_out_data_o,
  input  logic                   p_out_pop_i,
  // skid
  input  logic                   k_s_valid_i,
  output logic                   k_s_ready_o,
  input  logic [31:0]            k_s_data_i,
  output logic                   k_m_valid_o,
  input  logic                   k_m_ready_i,
  output logic [31:0]            k_m_data_o
);
  // As in a PE, the link FIFO sees cur_ctx one flop after the bench's (the second tree stage) and
  // the bench's as its next context. The bench flips contexts idle and waits before using the FIFO.
  gmt_pkg::ctx_t l_cur;
  always_ff @(posedge clk_i) l_cur <= rst_ni ? cur_ctx_i : '0;
  gmt_link_fifo u_link (
    .clk_i, .rst_ni, .cur_ctx_i(l_cur), .nxt_ctx_i(cur_ctx_i), .ctx_clear_i, .credit_o(l_credit_o),
    .rsv_i(l_rsv_i), .push_i(l_push_i), .data_i(l_data_i), .valid_o(l_valid_o), .head_o(l_head_o),
    .pop_i(l_pop_i));
  gmt_loop_fifo u_loop (
    .clk_i, .rst_ni, .cur_ctx_i, .ctx_clear_i, .base_i(p_base_i), .size_i(p_size_i), .in_valid_i(p_in_valid_i),
    .in_ready_o(p_in_ready_o), .in_data_i(p_in_data_i), .out_valid_o(p_out_valid_o), .out_data_o(p_out_data_o),
    .out_pop_i(p_out_pop_i));
  gmt_skid #(.W(32)) u_skid (
    .clk_i, .rst_ni, .s_valid_i(k_s_valid_i), .s_ready_o(k_s_ready_o), .s_data_i(k_s_data_i),
    .m_valid_o(k_m_valid_o), .m_ready_i(k_m_ready_i), .m_data_o(k_m_data_o), .buf_v_o(), .buf_o());
endmodule
