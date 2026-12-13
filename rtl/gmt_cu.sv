// Compute unit (spec 5.3).
//   E1a: the multiplier product arrays, on in0 and in1.
//   E1b: multiplier round and normalize, ALU A, ALU B, LUT index and read, x select.
//   E2:  ALU C, ACCR.
// gmt_comp_ctrl registers the E1b slot and operands (opnd_b_i, with the WB bypass applied); the
// products, the E1b-to-E2 register, and ACCR live here. Only E1b holds (LUT); E2 never stalls.
import gmt_pkg::*;
module gmt_cu (
  input  logic                 clk_i,
  input  logic                 rst_ni,
  input  gmt_pkg::ctx_t                 cur_ctx_i,
  input  logic [N_CTX-1:0]     ctx_clear_i,
  input  gmt_pkg::kmode_t      kmode_i,
  // E1a
  input  logic                 e1_act_i,    // slot active, bundle in E1a and moving to E1b
  input  gmt_pkg::slot_t       e1_slot_i,
  input  logic [1:0][31:0]     opnd_i,      // in0, in1 in E1a, for the multiplier
  // E1b
  input  logic                 e1b_adv_i,   // E1b not held: E1b moves to E2, E1a to E1b
  input  gmt_pkg::slot_t       e1b_slot_i,
  input  logic [5:0][31:0]     opnd_b_i,    // in0..in5 in E1b
  input  logic                 lut_gnt_i,
  output logic                 lut_req_o,
  output logic [7:0]           lut_addr_o,
  input  logic [15:0]          lut_q_i,
  output logic                 hold_o,      // this CU needs E1b to stay
  // E2
  output logic                 e2_act_o,
  output logic [31:0]          z_o,
  output logic [2:0]           fl_o,        // {UF, OF, NV}, valid with e2_act_o
  output logic [31:0]          accr_o       // ACCR of cur_ctx
);
  logic [N_CTX-1:0][31:0] accr;
  assign accr_o = accr[cur_ctx_i];

  // ---- E1a: product arrays
  logic [63:0] m_p;
  logic [32:0] mf_p0, mf_p1;
  gmt_mul_pp u_mul (.fmt_i(e1_slot_i.fmt), .a_i(opnd_i[0]), .b_i(opnd_i[1]), .p_o(m_p));
  gmt_f16_mul_pp u_fm0 (.a_i(opnd_i[0][15:0]), .b_i(opnd_i[1][15:0]), .pp_o(mf_p0));
  gmt_f16_mul_pp u_fm1 (.a_i(opnd_i[0][31:16]), .b_i(opnd_i[1][31:16]), .pp_o(mf_p1));

  // ---- E1a to E1b register
  logic        e1b_act;
  logic [63:0] e1b_mp;
  logic [32:0] e1b_fp0, e1b_fp1;
  always_ff @(posedge clk_i) begin
    if (!rst_ni) e1b_act <= 1'b0;
    else if (e1b_adv_i) e1b_act <= e1_act_i;
  end
  always_ff @(posedge clk_i) begin
    if (e1b_adv_i) begin
      e1b_mp  <= m_p;
      e1b_fp0 <= mf_p0;
      e1b_fp1 <= mf_p1;
    end
  end

  // ---- E1b datapath
  logic [31:0] a_r, b_r, m_r;
  logic [2:0]  a_fl, b_fl;
  logic [15:0] mf0, mf1;
  logic [2:0]  mf_fl0, mf_fl1;
  logic [4:0]  op0, op1;
  logic [1:0]  fmt;
  logic        is_lut, is_mul, lut2, lut4;
  logic [1:0]  lastph;
  assign op0 = e1b_slot_i.op0;
  assign op1 = e1b_slot_i.op1;
  assign fmt = e1b_slot_i.fmt;
  assign is_mul = (op0 == OP_MUL);
  assign is_lut = (op0 == OP_MATCH) || (op0 == OP_LOG2) || (op0 == OP_LOGSUM);
  assign lut2 = is_lut && (fmt == FMT_I16);   // two lanes, two lookups
  assign lut4 = is_lut && (fmt == FMT_I8);    // four lanes, four lookups (MATCH only)
  assign lastph = lut4 ? 2'd3 : (lut2 ? 2'd1 : 2'd0);

  gmt_alu #(.POS(0)) u_alu_a (
    .op_i(op0), .fmt_i(fmt), .sat_i(kmode_i.sat), .a_i(opnd_b_i[0]), .b_i(opnd_b_i[1]),
    .c_i(opnd_b_i[2]), .d_i(opnd_b_i[3]), .r_o(a_r), .fl_o(a_fl));
  gmt_alu #(.POS(1)) u_alu_b (
    .op_i(op1), .fmt_i(fmt), .sat_i(kmode_i.sat), .a_i(opnd_b_i[4]), .b_i(opnd_b_i[5]),
    .c_i(32'd0), .d_i(32'd0), .r_o(b_r), .fl_o(b_fl));
  gmt_mul_rnd u_mul_rnd (
    .fmt_i(fmt), .sat_i(kmode_i.sat), .qshift_i(kmode_i.qshift), .p_i(e1b_mp), .r_o(m_r));
  gmt_f16_mul_rnd u_fr0 (.pp_i(e1b_fp0), .r_o(mf0),
    .nv_o(mf_fl0[0]), .of_o(mf_fl0[1]), .uf_o(mf_fl0[2]));
  gmt_f16_mul_rnd u_fr1 (.pp_i(e1b_fp1), .r_o(mf1),
    .nv_o(mf_fl1[0]), .of_o(mf_fl1[1]), .uf_o(mf_fl1[2]));

  // ---- Section 5.6 LUT index
  function automatic logic [7:0] match_idx(input logic [15:0] a, input logic [15:0] b);
    match_idx = {2'b00, a[2:0], b[2:0]};
  endfunction
  function automatic logic [7:0] log2_idx(input logic [31:0] a);
    logic [4:0] e;
    logic       f;
    e = 5'd0;
    f = 1'b0;
    for (int i = 1; i < 32; i++) begin
      if (a[i]) begin
        e = 5'(i);
        f = a[i-1];
      end
    end
    log2_idx = 8'd64 + {2'b00, e, f};
  endfunction
  function automatic logic [7:0] logsum_idx(input logic [31:0] a, input logic [3:0] sh);
    logic [31:0] s;
    logic [7:0]  r;
    s = a >> sh;
    r = (s > 32'd127) ? 8'd127 : s[7:0];
    if (a[31]) r = 8'd0;
    logsum_idx = 8'd128 + r;
  endfunction

  // ph is the lane being looked up. Each lane but the last is captured the cycle after its read
  // (cap, capl); the last lane's data arrives in E2.
  logic [1:0]  ph, capl;
  logic        cap;
  logic [15:0] lut_l0;
  logic [7:0]  lut_l1, lut_l2;    // I8x4 lanes 1 and 2
  logic [3:0][7:0] a8, b8;        // I8x4 lanes of in0, in1
  assign a8 = opnd_b_i[0];
  assign b8 = opnd_b_i[1];
  always_comb begin
    lut_req_o = e1b_act && is_lut && lut_gnt_i;
    if (op0 == OP_MATCH) begin
      if (lut4) begin
        lut_addr_o = match_idx({8'd0, a8[ph]}, {8'd0, b8[ph]});
      end else begin
        lut_addr_o = (lut2 && ph[0]) ? match_idx(opnd_b_i[0][31:16], opnd_b_i[1][31:16])
                                     : match_idx(opnd_b_i[0][15:0], opnd_b_i[1][15:0]);
      end
    end else if (op0 == OP_LOG2) begin
      lut_addr_o = log2_idx(opnd_b_i[0]);
    end else begin
      lut_addr_o = logsum_idx(opnd_b_i[0], kmode_i.lshift);
    end
    hold_o = e1b_act && is_lut && (!lut_gnt_i || (ph != lastph));
  end

  // ---- E1b to E2 register
  logic        e2_act, e2_lut, e2_lut2, e2_lut4, e2_acc;
  logic [31:0] e2_x, e2_y;
  logic [4:0]  e2_op2;
  logic [1:0]  e2_fmt;
  logic [2:0]  e2_fl;
  logic [31:0] x_e1;
  logic [2:0]  x_fl;

  always_comb begin
    x_e1 = a_r;
    x_fl = a_fl;
    if (is_mul) begin
      if (fmt == FMT_F16) begin
        x_e1 = {mf1, mf0};
        x_fl = mf_fl0 | mf_fl1;
      end else begin
        x_e1 = m_r;
        x_fl = 3'b000;
      end
    end
    if (op0 == OP_NOP) x_e1 = 32'd0;
  end

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      e2_act <= 1'b0;
      ph     <= 2'd0;
      capl   <= 2'd0;
      cap    <= 1'b0;
      lut_l0 <= 16'd0;
      lut_l1 <= 8'd0;
      lut_l2 <= 8'd0;
      e2_lut <= 1'b0;
      e2_lut2 <= 1'b0;
      e2_lut4 <= 1'b0;
      e2_acc <= 1'b0;
      e2_x   <= 32'd0;
      e2_y   <= 32'd0;
      e2_op2 <= OP_NOP;
      e2_fmt <= FMT_I32;
      e2_fl  <= 3'b000;
    end else begin
      cap <= 1'b0;
      if (cap) begin
        if (capl == 2'd0) lut_l0 <= lut_q_i;
        if (capl == 2'd1) lut_l1 <= lut_q_i[7:0];
        if (capl == 2'd2) lut_l2 <= lut_q_i[7:0];
      end
      if (e1b_act && is_lut && (ph != lastph) && lut_gnt_i) begin
        ph   <= ph + 2'd1;
        cap  <= 1'b1;
        capl <= ph;
      end
      if (e1b_adv_i) ph <= 2'd0;
      e2_act <= e1b_adv_i && e1b_act;
      if (e1b_adv_i) begin
        e2_lut  <= is_lut;
        e2_lut2 <= lut2;
        e2_lut4 <= lut4;
        e2_acc  <= (op1 == OP_ACC);
        e2_x    <= x_e1;
        e2_y    <= (op1 == OP_NOP) ? 32'd0 : b_r;
        e2_op2  <= e1b_slot_i.op2;
        e2_fmt  <= fmt;
        e2_fl   <= x_fl | b_fl;
      end
    end
  end

  // ---- E2
  logic [31:0] x, y, z;
  logic [2:0]  c_fl;
  always_comb begin
    x = e2_x;
    if (e2_lut) begin
      x = e2_lut2 ? {lut_q_i, cap ? lut_q_i : lut_l0} : {{16{lut_q_i[15]}}, lut_q_i};
      // I8x4: each lane takes bits [7:0] of its entry
      if (e2_lut4) x = {lut_q_i[7:0], lut_l2, lut_l1, lut_l0[7:0]};
    end
    y = e2_acc ? accr[cur_ctx_i] : e2_y;
  end
  gmt_alu #(.POS(2)) u_alu_c (
    .op_i(e2_op2), .fmt_i(e2_fmt), .sat_i(kmode_i.sat), .a_i(x), .b_i(y), .c_i(32'd0), .d_i(32'd0),
    .r_o(z), .fl_o(c_fl));

  assign e2_act_o = e2_act;
  assign z_o  = z;
  assign fl_o = e2_fl | c_fl;

  always_ff @(posedge clk_i) begin
    for (int c = 0; c < N_CTX; c++) begin
      if (!rst_ni || ctx_clear_i[c]) accr[c] <= 32'd0;
      else if (e2_act && (CTX_W'(c) == cur_ctx_i)) accr[c] <= z;
    end
  end
endmodule
