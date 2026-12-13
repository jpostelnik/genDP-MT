// IEEE 754 binary16 multiply, round to nearest even (spec 4.4). Combinational, in two halves so
// that gmt_cu can register between them (E1a, E1b):
//   gmt_f16_mul_pp   unpack and multiply the mantissas
//   gmt_f16_mul_rnd  normalize, round, and handle zero, infinity, and NaN
// gmt_f16_mul is the two halves back to back.
//
// pp, 33 bits: {rs, nan, snan, inf, zero, es[5:0], p[21:0]}
//   rs     sign of the result
//   nan    either input is NaN; snan: either is a signaling NaN
//   inf    either input is infinity; zero: either is zero
//   es     ea + eb, each biased exponent with subnormals taken as 1
//   p      product of the 11-bit mantissas
module gmt_f16_mul (
  input  logic [15:0] a_i,
  input  logic [15:0] b_i,
  output logic [15:0] r_o,
  output logic        nv_o,
  output logic        of_o,
  output logic        uf_o
);
  logic [32:0] pp;
  gmt_f16_mul_pp  u_pp  (.a_i, .b_i, .pp_o(pp));
  gmt_f16_mul_rnd u_rnd (.pp_i(pp), .r_o, .nv_o, .of_o, .uf_o);
endmodule

module gmt_f16_mul_pp (
  input  logic [15:0] a_i,
  input  logic [15:0] b_i,
  output logic [32:0] pp_o
);
  logic        rs, a_nan, b_nan, a_inf, b_inf, a_sn, b_sn, a_z, b_z;
  logic [4:0]  a_e, b_e, ea, eb;
  logic [9:0]  a_f, b_f;
  logic [10:0] ma, mb;
  logic [21:0] p;
  logic [5:0]  es;

  always_comb begin
    rs  = a_i[15] ^ b_i[15];
    a_e = a_i[14:10];
    b_e = b_i[14:10];
    a_f = a_i[9:0];
    b_f = b_i[9:0];
    a_nan = (a_e == 5'd31) && (a_f != 10'd0);
    b_nan = (b_e == 5'd31) && (b_f != 10'd0);
    a_inf = (a_e == 5'd31) && (a_f == 10'd0);
    b_inf = (b_e == 5'd31) && (b_f == 10'd0);
    a_sn  = a_nan && !a_f[9];
    b_sn  = b_nan && !b_f[9];
    a_z   = (a_e == 5'd0) && (a_f == 10'd0);
    b_z   = (b_e == 5'd0) && (b_f == 10'd0);
    ea = (a_e == 5'd0) ? 5'd1 : a_e;
    eb = (b_e == 5'd0) ? 5'd1 : b_e;
    ma = {a_e != 5'd0, a_f};
    mb = {b_e != 5'd0, b_f};
    p  = ma * mb;
    es = 6'(ea) + 6'(eb);
    pp_o = {rs, a_nan | b_nan, a_sn | b_sn, a_inf | b_inf, a_z | b_z, es, p};
  end
endmodule

module gmt_f16_mul_rnd (
  input  logic [32:0] pp_i,
  output logic [15:0] r_o,
  output logic        nv_o,
  output logic        of_o,
  output logic        uf_o
);
  // Written for depth. The leading-zero count of the product is a tree. A tiny result (below the
  // normal range) needs p << lz, then >> (lz + 15 - es): the two cancel to one shift of p by
  // es - 15, which needs no count, so the tiny case is shifted beside the count and selected by it.
  // Rounding carry-out is an AND tree, and the exponent plus one and both overflow tests are ready
  // before it. Bit-identical to the original multiplier: proved with a Yosys miter.

  // Leading zeros of x[31:0]; x must be nonzero.
  function automatic logic [4:0] clz32(input logic [31:0] x);
    logic [15:0] v1, c1;
    logic [7:0]  v2;
    logic [15:0] c2;  // 8 nodes x 2 bits
    logic [3:0]  v3;
    logic [11:0] c3;  // 4 nodes x 3 bits
    logic [1:0]  v4;
    logic [7:0]  c4;  // 2 nodes x 4 bits
    for (int k1 = 0; k1 < 16; k1++) begin
      v1[k1] = x[2*k1+1] | x[2*k1];
      c1[k1] = !x[2*k1+1];
    end
    for (int k2 = 0; k2 < 8; k2++) begin
      v2[k2] = v1[2*k2+1] | v1[2*k2];
      c2[2*k2 +: 2] = v1[2*k2+1] ? {1'b0, c1[2*k2+1]} : {1'b1, c1[2*k2]};
    end
    for (int k3 = 0; k3 < 4; k3++) begin
      v3[k3] = v2[2*k3+1] | v2[2*k3];
      c3[3*k3 +: 3] = v2[2*k3+1] ? {1'b0, c2[2*(2*k3+1) +: 2]} : {1'b1, c2[2*(2*k3) +: 2]};
    end
    for (int k4 = 0; k4 < 2; k4++) begin
      v4[k4] = v3[2*k4+1] | v3[2*k4];
      c4[4*k4 +: 4] = v3[2*k4+1] ? {1'b0, c3[3*(2*k4+1) +: 3]} : {1'b1, c3[3*(2*k4) +: 3]};
    end
    clz32 = v4[1] ? {1'b0, c4[7:4]} : {1'b1, c4[3:0]};
  endfunction

  logic        rs, nan, snan, inf, zero;
  logic [5:0]  es;
  logic [21:0] p;
  logic [4:0]  lz;
  logic signed [7:0] k, er, er1;
  logic [33:0] w, ws_n, ws_t, ws, lostm;
  logic [3:0]  rsh;
  logic        sticky_t, g, st, inexact, tiny, rnd, m_ovf, ovf, ovf0, ovf1;
  logic [11:0] m;
  logic [7:0]  ef;
  logic [15:0] res;

  always_comb begin
    {rs, nan, snan, inf, zero, es, p} = pp_i;
    w  = {p, 12'd0};
    lz = clz32({p, 10'h3ff});
    k  = 8'(es) - 8'sd15;          // net shift of a tiny result, from es alone
    // ---- normal: shift the leading one to bit 33. er is its biased exponent: 1.x * 2^(er-15)
    ws_n = w << lz;
    er   = 8'(es) - 8'sd14 - 8'(lz);
    er1  = er + 8'sd1;
    // ---- tiny: er < 1, which is lz > k. Shift p by k; lost bits fold into sticky.
    rsh  = 4'(8'sd0 - k);          // 15 - es, at most 13, used when k < 0
    lostm = ~(34'h3ffffffff << rsh);
    if (k < 8'sd0) begin
      ws_t     = w >> rsh;
      sticky_t = (w & lostm) != 34'd0;
    end else begin
      ws_t     = w << k[5:0];
      sticky_t = 1'b0;
    end
    tiny = ($signed({3'b000, lz}) > k);
    ws   = tiny ? ws_t : ws_n;
    // ---- round to nearest even
    g  = ws[22];
    st = (ws[21:0] != 22'd0) | (tiny & sticky_t);
    inexact = g | st;
    rnd = g & (st | ws[23]);
    m = {1'b0, ws[33:23]} + {11'd0, rnd};
    m_ovf = rnd & (&ws[33:23]);
    ovf0 = (er >= 8'sd31);
    ovf1 = (er1 >= 8'sd31);
    ef   = m_ovf ? er1 : er;
    ovf  = m_ovf ? ovf1 : ovf0;
    nv_o = 1'b0;
    of_o = 1'b0;
    uf_o = 1'b0;
    if (tiny) begin
      res = {rs, m[10] ? 5'd1 : 5'd0, m[9:0]};
      uf_o = inexact;
    end else if (ovf) begin
      res = {rs, 5'd31, 10'd0};
      of_o = 1'b1;
    end else begin
      // after a carry out, m is 2048: the hidden bit is m[11] and the fraction is 0
      res = {rs, ef[4:0], m[9:0]};
    end
    if (zero) begin
      res = {rs, 15'd0};
      of_o = 1'b0;
      uf_o = 1'b0;
    end
    if (inf) begin
      of_o = 1'b0;
      uf_o = 1'b0;
      if (zero) begin
        res = 16'h7E00;
        nv_o = 1'b1;
      end else begin
        res = {rs, 5'd31, 10'd0};
      end
    end
    if (nan) begin
      res = 16'h7E00;
      nv_o = snan;
      of_o = 1'b0;
      uf_o = 1'b0;
    end
    r_o = res;
  end
endmodule
