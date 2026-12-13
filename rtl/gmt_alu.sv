// One ALU of the compute unit (spec 5.3, 5.4). POS 0 = A, 1 = B, 2 = C. Formats I32, I16x2, F16x2, I8x4.
// Operands: a, b, and for CMPGT and CMPEQ c, d. LUT operations and MUL are handled in gmt_cu.
import gmt_pkg::*;
module gmt_alu #(
  parameter int POS = 0
) (
  input  logic [4:0]  op_i,
  input  logic [1:0]  fmt_i,
  input  logic        sat_i,
  input  logic [31:0] a_i,
  input  logic [31:0] b_i,
  input  logic [31:0] c_i,
  input  logic [31:0] d_i,
  output logic [31:0] r_o,
  output logic [2:0]  fl_o      // {UF, OF, NV}
);
  logic [1:0][15:0] fadd;
  logic [1:0][2:0]  fafl;
  logic        is_f16, is_i16, is_i8, is_sub;
  logic [31:0] ri;
  logic [2:0]  ffl;

  assign is_f16 = (fmt_i == FMT_F16);
  assign is_i16 = (fmt_i == FMT_I16);
  assign is_i8  = (fmt_i == FMT_I8);
  assign is_sub = (op_i == OP_SUB);

  for (genvar l = 0; l < 2; l++) begin : g_add
    gmt_f16_add u_add (
      .a_i  (a_i[16*l +: 16]),
      .b_i  (b_i[16*l +: 16]),
      .sub_i(is_sub),
      .r_o  (fadd[l]),
      .nv_o (fafl[l][0]),
      .of_o (fafl[l][1]),
      .uf_o (fafl[l][2])
    );
  end

  function automatic logic [15:0] addsub16(input logic [15:0] a, input logic [15:0] b,
                                           input logic sub, input logic sat);
    logic signed [16:0] s;
    logic [15:0] r;
    s = sub ? ($signed({a[15], a}) - $signed({b[15], b}))
            : ($signed({a[15], a}) + $signed({b[15], b}));
    r = s[15:0];
    if (sat && (s[16] != s[15])) r = s[16] ? 16'h8000 : 16'h7fff;
    addsub16 = r;
  endfunction

  function automatic logic [31:0] addsub32(input logic [31:0] a, input logic [31:0] b,
                                           input logic sub, input logic sat);
    logic signed [32:0] s;
    logic [31:0] r;
    s = sub ? ($signed({a[31], a}) - $signed({b[31], b}))
            : ($signed({a[31], a}) + $signed({b[31], b}));
    r = s[31:0];
    if (sat && (s[32] != s[31])) r = s[32] ? 32'h80000000 : 32'h7fffffff;
    addsub32 = r;
  endfunction

  function automatic logic [7:0] addsub8(input logic [7:0] a, input logic [7:0] b,
                                         input logic sub, input logic sat);
    logic signed [8:0] s;
    logic [7:0] r;
    s = sub ? ($signed({a[7], a}) - $signed({b[7], b}))
            : ($signed({a[7], a}) + $signed({b[7], b}));
    r = s[7:0];
    if (sat && (s[8] != s[7])) r = s[8] ? 8'h80 : 8'h7f;
    addsub8 = r;
  endfunction

  function automatic logic [7:0] abs8(input logic [7:0] a, input logic sat);
    logic [7:0] r;
    r = a[7] ? (8'd0 - a) : a;
    if (sat && (a == 8'h80)) r = 8'h7f;
    abs8 = r;
  endfunction

  function automatic logic [15:0] abs16(input logic [15:0] a, input logic sat);
    logic [15:0] r;
    r = a[15] ? (16'd0 - a) : a;
    if (sat && (a == 16'h8000)) r = 16'h7fff;
    abs16 = r;
  endfunction

  function automatic logic [31:0] abs32(input logic [31:0] a, input logic sat);
    logic [31:0] r;
    r = a[31] ? (32'd0 - a) : a;
    if (sat && (a == 32'h80000000)) r = 32'h7fffffff;
    abs32 = r;
  endfunction

  function automatic logic f_nan(input logic [15:0] a);
    f_nan = (a[14:10] == 5'd31) && (a[9:0] != 10'd0);
  endfunction

  // a > b for non-NaN binary16 values; +0 and -0 compare equal
  function automatic logic f_gt(input logic [15:0] a, input logic [15:0] b);
    logic r;
    if ((a[14:0] == 15'd0) && (b[14:0] == 15'd0)) r = 1'b0;
    else if (a[15] != b[15]) r = b[15];
    else if (a[15]) r = (a[14:0] < b[14:0]);
    else r = (a[14:0] > b[14:0]);
    f_gt = r;
  endfunction

  function automatic logic f_eq(input logic [15:0] a, input logic [15:0] b);
    f_eq = (a == b) || ((a[14:0] == 15'd0) && (b[14:0] == 15'd0));
  endfunction

  // MAX and MIN per the Section 4.4 table. Result {nv, value}.
  function automatic logic [16:0] f_mm(input logic [15:0] a, input logic [15:0] b,
                                       input logic is_max);
    logic [15:0] r;
    logic nv;
    nv = 1'b0;
    if (f_nan(a) && f_nan(b)) begin
      r = 16'h7E00;
      nv = 1'b1;
    end else if (f_nan(a)) r = b;
    else if (f_nan(b)) r = a;
    else if ((a[14:0] == 15'd0) && (b[14:0] == 15'd0)) begin
      r = is_max ? {a[15] & b[15], 15'd0} : {a[15] | b[15], 15'd0};
    end else if (f_gt(a, b) == is_max) r = a;
    else r = b;
    f_mm = {nv, r};
  endfunction

  function automatic logic [15:0] i_mm16(input logic [15:0] a, input logic [15:0] b,
                                         input logic is_max);
    i_mm16 = (($signed(a) > $signed(b)) == is_max) ? a : b;
  endfunction

  function automatic logic [7:0] i_mm8(input logic [7:0] a, input logic [7:0] b,
                                       input logic is_max);
    i_mm8 = (($signed(a) > $signed(b)) == is_max) ? a : b;
  endfunction

  logic [16:0] mm0, mm1, hm;
  logic [3:0][7:0] ba, bb, bc, bd, r8;   // I8x4 lanes of a, b, c, d, and the I8x4 result
  logic [7:0]  hm8;
  logic [15:0] l0a, l1a, l0b, l1b;
  logic        cmp_gt, c0, c1;
  logic [32:0] sum33;
  logic [16:0] sum0, sum1;

  always_comb begin
    l0a = a_i[15:0];
    l1a = a_i[31:16];
    l0b = b_i[15:0];
    l1b = b_i[31:16];
    cmp_gt = (op_i == OP_CMPGT);
    mm0 = f_mm(l0a, l0b, op_i == OP_MAX);
    mm1 = f_mm(l1a, l1b, op_i == OP_MAX);
    hm  = f_mm(l0b, l1b, 1'b1);
    sum33 = {1'b0, a_i} + {1'b0, b_i};
    sum0  = {1'b0, l0a} + {1'b0, l0b};
    sum1  = {1'b0, l1a} + {1'b0, l1b};
    ba = a_i;
    bb = b_i;
    bc = c_i;
    bd = d_i;
    r8 = '0;
    hm8 = i_mm8(i_mm8(bb[0], bb[1], 1'b1), i_mm8(bb[2], bb[3], 1'b1), 1'b1);
    ri = 32'd0;
    ffl = 3'b000;
    c0 = 1'b0;
    c1 = 1'b0;
    unique case (op_i)
      OP_ADD, OP_SUB: begin
        if (is_f16) begin
          ri = {fadd[1], fadd[0]};
          ffl = fafl[0] | fafl[1];
        end else if (is_i16) begin
          ri = {addsub16(l1a, l1b, op_i == OP_SUB, sat_i), addsub16(l0a, l0b, op_i == OP_SUB, sat_i)};
        end else if (is_i8) begin
          for (int k = 0; k < 4; k++) r8[k] = addsub8(ba[k], bb[k], op_i == OP_SUB, sat_i);
          ri = r8;
        end else begin
          ri = addsub32(a_i, b_i, op_i == OP_SUB, sat_i);
        end
      end
      OP_CARRY: begin
        if (is_i16) ri = {15'd0, sum1[16], 15'd0, sum0[16]};
        else if (is_i8) begin
          for (int k = 0; k < 4; k++) r8[k] = {7'd0, ({1'b0, ba[k]} + {1'b0, bb[k]}) > 9'd255};
          ri = r8;
        end else ri = {31'd0, sum33[32]};
      end
      OP_BORROW: begin
        if (is_i16) ri = {15'd0, l1a < l1b, 15'd0, l0a < l0b};
        else if (is_i8) begin
          for (int k = 0; k < 4; k++) r8[k] = {7'd0, ba[k] < bb[k]};
          ri = r8;
        end else ri = {31'd0, a_i < b_i};
      end
      OP_MAX, OP_MIN: begin
        if (is_f16) begin
          ri = {mm1[15:0], mm0[15:0]};
          ffl[0] = mm0[16] | mm1[16];
        end else if (is_i16) begin
          ri = {i_mm16(l1a, l1b, op_i == OP_MAX), i_mm16(l0a, l0b, op_i == OP_MAX)};
        end else if (is_i8) begin
          for (int k = 0; k < 4; k++) r8[k] = i_mm8(ba[k], bb[k], op_i == OP_MAX);
          ri = r8;
        end else begin
          ri = (($signed(a_i) > $signed(b_i)) == (op_i == OP_MAX)) ? a_i : b_i;
        end
      end
      OP_LSH16: ri = {a_i[15:0], 16'd0};
      OP_RSH16: ri = {16'd0, a_i[31:16]};
      OP_COPY:  ri = a_i;
      OP_ABS: begin
        if (is_f16) ri = {1'b0, a_i[30:16], 1'b0, a_i[14:0]};
        else if (is_i16) ri = {abs16(l1a, sat_i), abs16(l0a, sat_i)};
        else if (is_i8) begin
          for (int k = 0; k < 4; k++) r8[k] = abs8(ba[k], sat_i);
          ri = r8;
        end else ri = abs32(a_i, sat_i);
      end
      OP_CMPGT, OP_CMPEQ: begin
        if (POS == 0) begin
          if (is_f16) begin
            if (f_nan(l0a) || f_nan(l0b) || f_nan(l1a) || f_nan(l1b)) ffl[0] = 1'b1;
            c0 = !f_nan(l0a) && !f_nan(l0b) && (cmp_gt ? f_gt(l0a, l0b) : f_eq(l0a, l0b));
            c1 = !f_nan(l1a) && !f_nan(l1b) && (cmp_gt ? f_gt(l1a, l1b) : f_eq(l1a, l1b));
          end else if (is_i16) begin
            c0 = cmp_gt ? ($signed(l0a) > $signed(l0b)) : (l0a == l0b);
            c1 = cmp_gt ? ($signed(l1a) > $signed(l1b)) : (l1a == l1b);
          end else begin
            c0 = cmp_gt ? ($signed(a_i) > $signed(b_i)) : (a_i == b_i);
            c1 = c0;
          end
          ri = {c1 ? c_i[31:16] : d_i[31:16], c0 ? c_i[15:0] : d_i[15:0]};
          if (is_i8) begin
            for (int k = 0; k < 4; k++) begin
              r8[k] = (cmp_gt ? ($signed(ba[k]) > $signed(bb[k])) : (ba[k] == bb[k])) ? bc[k] : bd[k];
            end
            ri = r8;
          end
        end
      end
      OP_HMAX: begin
        if (POS == 2) begin
          if (is_f16) begin
            ri = {hm[15:0], hm[15:0]};
            ffl[0] = hm[16];
          end else if (is_i16) begin
            ri = {i_mm16(l0b, l1b, 1'b1), i_mm16(l0b, l1b, 1'b1)};
          end else if (is_i8) begin
            ri = {4{hm8}};
          end else begin
            ri = b_i;
          end
        end
      end
      OP_PACK: if (POS == 2) ri = {l0b, l0a};
      default: ri = 32'd0;
    endcase
    r_o  = ri;
    fl_o = ffl;
  end
endmodule
