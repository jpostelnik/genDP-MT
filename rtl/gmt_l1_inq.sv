// Request slices in front of the L1: one gmt_skid per requester, so no path runs from a requester's
// valid, through L1 arbitration, back to its ready in one cycle. Each request takes a cycle longer to
// reach the L1; throughput is unchanged.
//
// A request in a slice has left its requester but not reached the L1, so no L1 status counts it.
// rd_o and st_o cover it: gmt_top ORs them into rd_busy and wcb_busy, and SYNC and PEWAIT wait for
// st_o, since a store counts as accepted by L1 (spec 8.8) only once it leaves its slice.
import gmt_pkg::*;
module gmt_l1_inq (
  input  logic                           clk_i,
  input  logic                           rst_ni,
  input  logic [N_REQ-1:0]               s_valid_i,
  input  logic [N_REQ-1:0][L1_REQ_W-1:0] s_req_i,
  output logic [N_REQ-1:0]               s_ready_o,
  output logic [N_REQ-1:0]               m_valid_o,
  output logic [N_REQ-1:0][L1_REQ_W-1:0] m_req_o,
  input  logic [N_REQ-1:0]               m_ready_i,
  output logic [NG_CTX-1:0]               rd_o,   // some slice holds a read or prefetch of the context
  output logic [NG_CTX-1:0]               st_o    // some slice holds a store of the context
);
  logic [N_REQ-1:0]               b_v;
  logic [N_REQ-1:0][L1_REQ_W-1:0] b_q;
  for (genvar r = 0; r < N_REQ; r++) begin : g_slice
    gmt_skid #(.W(L1_REQ_W)) u_skid (
      .clk_i, .rst_ni, .s_valid_i(s_valid_i[r]), .s_ready_o(s_ready_o[r]), .s_data_i(s_req_i[r]),
      .m_valid_o(m_valid_o[r]), .m_ready_i(m_ready_i[r]), .m_data_o(m_req_o[r]), .buf_v_o(b_v[r]),
      .buf_o(b_q[r]));
  end

  // Per context, a reduction over both entries of every slice.
  for (genvar c = 0; c < NG_CTX; c++) begin : g_ctx
    logic [2*N_REQ-1:0] rd, st;
    always_comb begin
      for (int r = 0; r < N_REQ; r++) begin
        gmt_pkg::l1_req_t a, b;
        a = m_req_o[r];
        b = b_q[r];
        rd[2*r]   = m_valid_o[r] && !a.write && a.ctx == GCTX_W'(c);
        st[2*r]   = m_valid_o[r] &&  a.write && a.ctx == GCTX_W'(c);
        rd[2*r+1] = b_v[r] && !b.write && b.ctx == GCTX_W'(c);
        st[2*r+1] = b_v[r] &&  b.write && b.ctx == GCTX_W'(c);
      end
    end
    assign rd_o[c] = |rd;
    assign st_o[c] = |st;
  end
endmodule
