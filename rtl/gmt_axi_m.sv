// AXI4 master (spec 8.7). Read clients: banks, then loader. Write clients: WCB, loader.
// All outward channels pass through gmt_skid, so top-level AXI ports are registered.
// Runs from the hard reset. During SOFT_RESET it finishes open bursts and swallows responses.
import gmt_pkg::*;
module gmt_axi_m (
  input  logic                     clk_i,
  input  logic                     rst_ni,
  input  logic                     quiesce_i,
  output logic                     quiet_o,
  // read clients
  input  logic [N_RDC-1:0]         ar_valid_i,
  input  logic [N_RDC-1:0][31:0]   ar_addr_i,
  input  logic [N_RDC-1:0][7:0]    ar_len_i,
  output logic [N_RDC-1:0]         ar_ready_o,
  output logic [N_RDC-1:0]         r_valid_o,
  output logic [127:0]             r_data_o,
  output logic                     r_last_o,
  output logic                     r_err_o,
  input  logic [N_RDC-1:0]         r_ready_i,
  // write clients
  input  logic [1:0]               aw_valid_i,
  input  logic [1:0][31:0]         aw_addr_i,
  input  logic [1:0][7:0]          aw_len_i,
  output logic [1:0]               aw_ready_o,
  input  logic [1:0]               w_valid_i,
  input  logic [1:0][127:0]        w_data_i,
  input  logic [1:0][15:0]         w_strb_i,
  input  logic [1:0]               w_last_i,
  output logic [1:0]               w_ready_o,
  output logic [1:0]               b_valid_o,
  output logic                     b_err_o,
  // AXI4
  output logic [AXI_ID_W-1:0]      m_awid_o,
  output logic [31:0]              m_awaddr_o,
  output logic [7:0]               m_awlen_o,
  output logic [2:0]               m_awsize_o,
  output logic [1:0]               m_awburst_o,
  output logic [3:0]               m_awcache_o,
  output logic [2:0]               m_awprot_o,
  output logic                     m_awvalid_o,
  input  logic                     m_awready_i,
  output logic [127:0]             m_wdata_o,
  output logic [15:0]              m_wstrb_o,
  output logic                     m_wlast_o,
  output logic                     m_wvalid_o,
  input  logic                     m_wready_i,
  input  logic [AXI_ID_W-1:0]      m_bid_i,
  input  logic [1:0]               m_bresp_i,
  input  logic                     m_bvalid_i,
  output logic                     m_bready_o,
  output logic [AXI_ID_W-1:0]      m_arid_o,
  output logic [31:0]              m_araddr_o,
  output logic [7:0]               m_arlen_o,
  output logic [2:0]               m_arsize_o,
  output logic [1:0]               m_arburst_o,
  output logic [3:0]               m_arcache_o,
  output logic [2:0]               m_arprot_o,
  output logic                     m_arvalid_o,
  input  logic                     m_arready_i,
  input  logic [AXI_ID_W-1:0]      m_rid_i,
  input  logic [127:0]             m_rdata_i,
  input  logic [1:0]               m_rresp_i,
  input  logic                     m_rlast_i,
  input  logic                     m_rvalid_i,
  output logic                     m_rready_o
);
  assign m_awsize_o = 3'd4;
  assign m_awburst_o = 2'b01;
  assign m_awcache_o = AXI_CACHE;
  assign m_awprot_o = 3'b000;
  assign m_arsize_o = 3'd4;
  assign m_arburst_o = 2'b01;
  assign m_arcache_o = AXI_CACHE;
  assign m_arprot_o = 3'b000;

  // ---- AR: round robin
  localparam int RC_W = $clog2(N_RDC + 1);
  logic [RC_W-1:0] ar_rr, ar_sel;
  logic            ar_any, ar_s_ready;
  always_comb begin
    ar_any = 1'b0;
    ar_sel = ar_rr;
    for (int i = N_RDC - 1; i >= 0; i--) begin
      int k;
      k = (int'(ar_rr) + i) % N_RDC;
      if (ar_valid_i[k]) begin
        ar_any = 1'b1;
        ar_sel = RC_W'(k);
      end
    end
    for (int i = 0; i < N_RDC; i++) ar_ready_o[i] = ar_s_ready && ar_any && (ar_sel == RC_W'(i)) && !quiesce_i;
  end
  gmt_skid #(.W(AXI_ID_W + 32 + 8)) u_ar (
    .clk_i, .rst_ni, .s_valid_i(ar_any && !quiesce_i), .s_ready_o(ar_s_ready),
    .s_data_i({AXI_ID_W'(ar_sel), ar_addr_i[ar_sel], ar_len_i[ar_sel]}),
    .m_valid_o(m_arvalid_o), .m_ready_i(m_arready_i), .m_data_o({m_arid_o, m_araddr_o, m_arlen_o}),
    .buf_v_o(), .buf_o());

  // ---- R
  logic                r_v, r_rdy, r_last_i2;
  logic [AXI_ID_W-1:0] r_id;
  logic [1:0]          r_resp;
  gmt_skid #(.W(AXI_ID_W + 128 + 2 + 1)) u_r (
    .clk_i, .rst_ni, .s_valid_i(m_rvalid_i), .s_ready_o(m_rready_o),
    .s_data_i({m_rid_i, m_rdata_i, m_rresp_i, m_rlast_i}), .m_valid_o(r_v), .m_ready_i(r_rdy),
    .m_data_o({r_id, r_data_o, r_resp, r_last_i2}), .buf_v_o(), .buf_o());
  assign r_last_o = r_last_i2;
  assign r_err_o = r_resp[1];
  always_comb begin
    for (int i = 0; i < N_RDC; i++) r_valid_o[i] = r_v && (r_id == AXI_ID_W'(i)) && !quiesce_i;
    r_rdy = quiesce_i;
    for (int i = 0; i < N_RDC; i++) if (r_id == AXI_ID_W'(i) && r_ready_i[i]) r_rdy = 1'b1;
  end

  // ---- AW and W: one burst at a time per client, W follows its AW
  logic       w_lock, w_own, aw_s_ready, w_s_ready, wr_rr;
  logic       sel_w;
  logic [8:0] fill_left;
  always_comb begin
    sel_w = wr_rr;
    if (!aw_valid_i[wr_rr]) sel_w = !wr_rr;
    aw_ready_o = 2'b00;
    if (!w_lock && !quiesce_i) aw_ready_o[sel_w] = aw_s_ready && aw_valid_i[sel_w];
    w_ready_o = 2'b00;
    if (w_lock && !quiesce_i) w_ready_o[w_own] = w_s_ready;
  end
  logic aw_fire, w_in_v;
  assign aw_fire = |(aw_valid_i & aw_ready_o);
  gmt_skid #(.W(AXI_ID_W + 32 + 8)) u_aw (
    .clk_i, .rst_ni, .s_valid_i((|aw_ready_o)), .s_ready_o(aw_s_ready),
    .s_data_i({AXI_ID_W'(sel_w), aw_addr_i[sel_w], aw_len_i[sel_w]}),
    .m_valid_o(m_awvalid_o), .m_ready_i(m_awready_i), .m_data_o({m_awid_o, m_awaddr_o, m_awlen_o}),
    .buf_v_o(), .buf_o());
  // during quiesce, a burst cut short is completed with empty strobes
  logic [127:0] w_d;
  logic [15:0]  w_s;
  logic         w_l;
  assign w_in_v = quiesce_i ? w_lock : (w_lock && w_valid_i[w_own]);
  assign w_d = w_data_i[w_own];
  assign w_s = quiesce_i ? 16'd0 : w_strb_i[w_own];
  assign w_l = quiesce_i ? (fill_left == 9'd1) : w_last_i[w_own];
  gmt_skid #(.W(128 + 16 + 1)) u_w (
    .clk_i, .rst_ni, .s_valid_i(w_in_v), .s_ready_o(w_s_ready), .s_data_i({w_d, w_s, w_l}),
    .m_valid_o(m_wvalid_o), .m_ready_i(m_wready_i), .m_data_o({m_wdata_o, m_wstrb_o, m_wlast_o}),
    .buf_v_o(), .buf_o());

  // ---- B
  logic                b_v;
  logic [AXI_ID_W-1:0] b_id;
  logic [1:0]          b_resp;
  gmt_skid #(.W(AXI_ID_W + 2)) u_b (
    .clk_i, .rst_ni, .s_valid_i(m_bvalid_i), .s_ready_o(m_bready_o), .s_data_i({m_bid_i, m_bresp_i}),
    .m_valid_o(b_v), .m_ready_i(1'b1), .m_data_o({b_id, b_resp}), .buf_v_o(), .buf_o());
  assign b_err_o = b_resp[1];
  assign b_valid_o = (b_v && !quiesce_i) ? (b_id[0] ? 2'b10 : 2'b01) : 2'b00;

  // ---- bookkeeping
  logic [15:0] rd_out, wr_out;
  logic ar_fire, r_done, b_fire, w_step;
  assign ar_fire = |(ar_valid_i & ar_ready_o);
  assign r_done = r_v && r_rdy && r_last_i2;
  assign b_fire = b_v;
  assign w_step = w_in_v && w_s_ready;
  assign quiet_o = (rd_out == 16'd0) && (wr_out == 16'd0) && !w_lock;

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      ar_rr <= '0;
      wr_rr <= 1'b0;
      w_lock <= 1'b0;
      w_own <= 1'b0;
      fill_left <= '0;
      rd_out <= '0;
      wr_out <= '0;
    end else begin
      if (ar_fire) ar_rr <= (int'(ar_sel) == N_RDC - 1) ? '0 : ar_sel + 1'b1;
      if (aw_fire) begin
        w_lock <= 1'b1;
        w_own <= sel_w;
        wr_rr <= !sel_w;
        fill_left <= {1'b0, aw_len_i[sel_w]} + 9'd1;
      end
      if (w_step) begin
        fill_left <= fill_left - 9'd1;
        if (w_l) w_lock <= 1'b0;
      end
      rd_out <= rd_out + 16'(ar_fire) - 16'(r_done);
      wr_out <= wr_out + 16'(aw_fire) - 16'(b_fire);
    end
  end
endmodule
