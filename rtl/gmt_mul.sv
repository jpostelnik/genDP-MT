// Integer multiplier (spec 4.3): I32, I16x2, and I8x4, rounding right shift, wrap or saturate.
// Combinational, in two halves so that gmt_cu can register between them (E1a, E1b):
//   gmt_mul_pp   signed products: I32 {p[63:0]}, I16x2 {p1[31:0], p0[31:0]},
//                I8x4 {p3[15:0], p2[15:0], p1[15:0], p0[15:0]}
//   gmt_mul_rnd  rounding right shift by QSHIFT, then wrap or saturate to the element width
// gmt_mul is the two halves back to back.
import gmt_pkg::*;
module gmt_mul (
  input  logic [1:0]  fmt_i,
  input  logic        sat_i,
  input  logic [4:0]  qshift_i,
  input  logic [31:0] a_i,
  input  logic [31:0] b_i,
  output logic [31:0] r_o
);
  logic [63:0] p;
  gmt_mul_pp  u_pp  (.fmt_i, .a_i, .b_i, .p_o(p));
  gmt_mul_rnd u_rnd (.fmt_i, .sat_i, .qshift_i, .p_i(p), .r_o);
endmodule

module gmt_mul_pp (
  input  logic [1:0]  fmt_i,
  input  logic [31:0] a_i,
  input  logic [31:0] b_i,
  output logic [63:0] p_o
);
  // An 8 x 8 signed product fits 16 bits, a 16 x 16 one 32, and a 32 x 32 one 64.
  logic signed [31:0] p0, p1;
  logic signed [63:0] p32;
  logic [3:0][15:0]   p8;
  always_comb begin
    p0  = 32'($signed(a_i[15:0])) * 32'($signed(b_i[15:0]));
    p1  = 32'($signed(a_i[31:16])) * 32'($signed(b_i[31:16]));
    p32 = 64'($signed(a_i)) * 64'($signed(b_i));
    for (int k = 0; k < 4; k++) p8[k] = 16'($signed(a_i[8*k +: 8])) * 16'($signed(b_i[8*k +: 8]));
    if (fmt_i == FMT_I16) p_o = {p1, p0};
    else if (fmt_i == FMT_I8) p_o = p8;
    else p_o = p32;
  end
endmodule

module gmt_mul_rnd (
  input  logic [1:0]  fmt_i,
  input  logic        sat_i,
  input  logic [4:0]  qshift_i,
  input  logic [63:0] p_i,
  output logic [31:0] r_o
);
  // Intermediates are 2 bits wider than the product, so the rounding add cannot overflow.
  function automatic logic [15:0] rnd16(input logic [31:0] pin, input logic [4:0] q,
                                        input logic sat);
    logic signed [33:0] p;
    logic signed [33:0] rnd;
    logic [15:0] r;
    p = 34'($signed(pin));
    rnd = (q == 5'd0) ? 34'sd0 : (34'sd1 <<< (q - 5'd1));
    p = (p + rnd) >>> q;
    r = p[15:0];
    if (sat) begin
      if (p > 34'sd32767) r = 16'h7fff;
      if (p < -34'sd32768) r = 16'h8000;
    end
    rnd16 = r;
  endfunction

  function automatic logic [7:0] rnd8(input logic [15:0] pin, input logic [4:0] q,
                                      input logic sat);
    logic signed [33:0] p;
    logic signed [33:0] rnd;
    logic [7:0] r;
    p = 34'($signed(pin));
    rnd = (q == 5'd0) ? 34'sd0 : (34'sd1 <<< (q - 5'd1));
    p = (p + rnd) >>> q;
    r = p[7:0];
    if (sat) begin
      if (p > 34'sd127) r = 8'h7f;
      if (p < -34'sd128) r = 8'h80;
    end
    rnd8 = r;
  endfunction

  function automatic logic [31:0] rnd32(input logic [63:0] pin, input logic [4:0] q,
                                        input logic sat);
    logic signed [65:0] p;
    logic signed [65:0] rnd;
    logic [31:0] r;
    p = 66'($signed(pin));
    rnd = (q == 5'd0) ? 66'sd0 : (66'sd1 <<< (q - 5'd1));
    p = (p + rnd) >>> q;
    r = p[31:0];
    if (sat) begin
      if (p > 66'sd2147483647) r = 32'h7fffffff;
      if (p < -66'sd2147483648) r = 32'h80000000;
    end
    rnd32 = r;
  endfunction

  always_comb begin
    if (fmt_i == FMT_I16) begin
      r_o = {rnd16(p_i[63:32], qshift_i, sat_i), rnd16(p_i[31:0], qshift_i, sat_i)};
    end else if (fmt_i == FMT_I8) begin
      for (int k = 0; k < 4; k++) r_o[8*k +: 8] = rnd8(p_i[16*k +: 16], qshift_i, sat_i);
    end else begin
      r_o = rnd32(p_i, qshift_i, sat_i);
    end
  end
endmodule
