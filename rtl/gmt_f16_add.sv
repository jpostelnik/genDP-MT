// IEEE 754 binary16 add or subtract, round to nearest even (spec 4.4). Combinational.
//
// Two-path adder, written for depth. Only an effective subtraction whose exponents differ by at
// most 1 can cancel more than one leading bit, so normalization splits by that:
//   - Far path (an effective add, or exponents 2 or more apart): align, add or subtract, then shift
//     by at most one bit. Alignment and sticky are computed for both operand orders beside the
//     magnitude compare, which then only selects.
//   - Near path (effective subtraction, exponents within 1): the smaller operand moves by 0 or 1
//     bit and loses nothing, so four small subtractions come straight from the mantissas, beside
//     the far path. Then a 4-level leading-zero tree and the normalize shift. The subnormal clamp
//     (shift at most hi_e - 1) is a one-hot bit from hi_e OR-ed into the count's input.
//   - Both paths share rounding. The exponent plus one and both overflow tests are ready before the
//     rounding carry (an AND tree), which only selects.
// Results are bit-identical to the first, single-path version of this adder: a Yosys miter proves
// the two equal on all 2^33 inputs (spec/e1-split-results.md).
module gmt_f16_add (
  input  logic [15:0] a_i,
  input  logic [15:0] b_i,
  input  logic        sub_i,
  output logic [15:0] r_o,
  output logic        nv_o,
  output logic        of_o,
  output logic        uf_o
);
  // Leading zeros of x[15:0] as a tree: each node holds whether its half has a one, and how many
  // zeros lead it. x must be nonzero.
  function automatic logic [3:0] clz16(input logic [15:0] x);
    logic [7:0] v1, c1;
    logic [3:0] v2;
    logic [7:0] c2;   // 4 nodes x 2 bits
    logic [1:0] v3;
    logic [5:0] c3;   // 2 nodes x 3 bits
    for (int k1 = 0; k1 < 8; k1++) begin
      v1[k1] = x[2*k1+1] | x[2*k1];
      c1[k1] = !x[2*k1+1];
    end
    for (int k2 = 0; k2 < 4; k2++) begin
      v2[k2] = v1[2*k2+1] | v1[2*k2];
      c2[2*k2 +: 2] = v1[2*k2+1] ? {1'b0, c1[2*k2+1]} : {1'b1, c1[2*k2]};
    end
    for (int k3 = 0; k3 < 2; k3++) begin
      v3[k3] = v2[2*k3+1] | v2[2*k3];
      c3[3*k3 +: 3] = v2[2*k3+1] ? {1'b0, c2[2*(2*k3+1) +: 2]} : {1'b1, c2[2*(2*k3) +: 2]};
    end
    clz16 = v3[1] ? {1'b0, c3[5:3]} : {1'b1, c3[2:0]};
  endfunction

  // The smaller operand's mantissa, 3 bits up in a 14-bit word, shifted right by d, with the bits
  // shifted out folded into bit 0 (sticky). Bit j of m is lost when j + 3 < d, which also covers
  // d >= 14: everything is lost and the shift gives 0.
  function automatic logic [14:0] align(input logic [10:0] m, input logic [4:0] d);
    logic [13:0] sh;
    logic [10:0] lost;
    sh = {m, 3'b000} >> d;
    for (int j = 0; j < 11; j++) lost[j] = m[j] && (5'(j + 3) < d);
    align = {1'b0, sh[13:1], sh[0] | (lost != 11'd0)};
  endfunction

  logic        a_s, b_s, a_nan, b_nan, a_inf, b_inf, a_sn, b_sn, swap, same, hi_s, near;
  logic        n_eq, n_a1, n_b1, n0_neg, s_zero, rnd, m_ovf, g, st, inexact, tiny, ovf, ovf0, ovf1;
  logic [4:0]  a_e, b_e, ea, eb, hi_e, hi_en, d_ab, d_ba;
  logic [9:0]  a_f, b_f;
  logic [10:0] ma, mb, hi_m;
  logic [11:0] x0, y0;
  logic [13:0] clamp;
  logic [14:0] lo_xa, lo_xb, hi_x, lo_x, s_add, s_sub, s_far, sn_far;
  logic [14:0] n_ab1, n_ba1, n_0, s_near, sn_near, sn;
  logic [3:0]  sh_n;
  logic [5:0]  e_far, e_near, e_base, e_base1, e;
  logic [11:0] m;
  logic [15:0] res;

  always_comb begin
    // ---- unpack
    a_s = a_i[15];
    b_s = b_i[15] ^ sub_i;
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
    ea = (a_e == 5'd0) ? 5'd1 : a_e;
    eb = (b_e == 5'd0) ? 5'd1 : b_e;
    ma = {a_e != 5'd0, a_f};
    mb = {b_e != 5'd0, b_f};
    same = (a_s == b_s);
    d_ab = ea - eb;
    d_ba = eb - ea;

    // ---- order by magnitude. The compare only selects: both orders are aligned beside it.
    swap = {ea, ma} < {eb, mb};
    hi_e = swap ? eb : ea;
    hi_m = swap ? mb : ma;
    hi_s = swap ? b_s : a_s;
    lo_xa = align(mb, d_ab);   // a is the larger
    lo_xb = align(ma, d_ba);   // b is the larger

    // ---- far path: shift by at most one bit
    hi_x = {1'b0, hi_m, 3'b000};
    lo_x = swap ? lo_xb : lo_xa;
    s_add = hi_x + lo_x;
    s_sub = hi_x - lo_x;
    s_far = same ? s_add : s_sub;
    if (s_far[14]) begin
      sn_far = {1'b0, s_far[14:2], s_far[1] | s_far[0]};
      e_far  = {1'b0, hi_e} + 6'd1;
    end else if (s_far[13] || (hi_e < 5'd2)) begin
      sn_far = s_far;
      e_far  = {1'b0, hi_e};
    end else begin
      sn_far = s_far << 1;
      e_far  = {1'b0, hi_e} - 6'd1;
    end

    // ---- near path: effective subtraction, exponents within 1
    n_eq = (ea == eb);
    n_a1 = (d_ab == 5'd1);
    n_b1 = (d_ba == 5'd1);
    near = !same && (n_eq || n_a1 || n_b1);
    x0 = {1'b0, ma} - {1'b0, mb};
    y0 = {1'b0, mb} - {1'b0, ma};
    n0_neg = x0[11];
    n_0   = {1'b0, n0_neg ? y0[10:0] : x0[10:0], 3'b000};
    n_ab1 = {1'b0, ma, 3'b000} - {2'b00, mb, 2'b00};
    n_ba1 = {1'b0, mb, 3'b000} - {2'b00, ma, 2'b00};
    s_near = n_a1 ? n_ab1 : (n_b1 ? n_ba1 : n_0);
    hi_en  = n_b1 ? eb : ea;
    for (int i = 0; i < 14; i++) clamp[i] = (hi_en == 5'(14 - i));
    sh_n    = clz16({s_near[13:0] | clamp, 2'b11});
    sn_near = s_near << sh_n;
    e_near  = {1'b0, hi_en} - {2'b00, sh_n};

    // ---- select the path, then round to nearest even
    sn     = near ? sn_near : sn_far;
    e_base = near ? e_near : e_far;
    s_zero = near ? (s_near == 15'd0) : (s_far == 15'd0);
    e_base1 = e_base + 6'd1;
    ovf0 = e_base[5] | (&e_base[4:0]);
    ovf1 = e_base1[5] | (&e_base1[4:0]);
    g = sn[2];
    st = sn[1] | sn[0];
    inexact = g | st;
    rnd = g & (st | sn[3]);
    m = {1'b0, sn[13:3]} + {11'd0, rnd};
    m_ovf = rnd & (&sn[13:3]);
    e   = m_ovf ? e_base1 : e_base;
    ovf = m_ovf ? ovf1 : ovf0;
    tiny = !sn[13];

    // ---- result, then zero, NaN, and infinity
    nv_o = 1'b0;
    of_o = 1'b0;
    uf_o = 1'b0;
    if (s_zero) begin
      res = {a_s & b_s, 15'd0};
    end else if (ovf) begin
      res = {hi_s, 5'd31, 10'd0};
      of_o = 1'b1;
    end else begin
      // after a carry out, m is 2048: the hidden bit is m[11] and the fraction is 0
      res = {hi_s, (m[11] | m[10]) ? e[4:0] : 5'd0, m[9:0]};
      uf_o = tiny & inexact;
    end
    if (a_nan || b_nan) begin
      res = 16'h7E00;
      nv_o = a_sn | b_sn;
      of_o = 1'b0;
      uf_o = 1'b0;
    end else if (a_inf || b_inf) begin
      of_o = 1'b0;
      uf_o = 1'b0;
      if (a_inf && b_inf && (a_s != b_s)) begin
        res = 16'h7E00;
        nv_o = 1'b1;
      end else begin
        res = {a_inf ? a_s : b_s, 5'd31, 10'd0};
      end
    end
    r_o = res;
  end
endmodule
