// Gather unit (spec 5.8). Forms the SPM index from the entry at the head of the SQ read queue, and
// after the SPM read returns, the SGW and SGV values. The read happens at issue, so an entry is
// popped exactly when a bundle naming SGW or SGV issues, at one entry per cycle.
// All three index forms are output (addr_b_o for I8x4, addr_h_o for I16x2 and F16x2, addr_w_o for
// I32), so the caller can map them while the bundle is still being decoded and pick one with the
// reading slot's format.
import gmt_pkg::*;
module gmt_gather (
  input  logic [31:0] entry_i,
  input  logic [1:0]  fmt_i,
  input  logic [15:0] gbase_i,
  output logic [31:0] addr_b_o,    // flat SPM address, I8x4: GBASE + col / 4
  output logic [31:0] addr_h_o,    // flat SPM address, 16-bit formats: GBASE + col / 2
  output logic [31:0] addr_w_o,    // flat SPM address, I32: GBASE + col
  output logic [31:0] sgw_o,
  input  logic [31:0] word_i,      // SPM word read for this entry, one cycle later
  input  logic [1:0]  e1_fmt_i,
  input  logic [1:0]  e1_lane_i,   // lane of the SPM word: col[0] in 16-bit formats, col[1:0] in I8x4
  output logic [31:0] sgv_o
);
  logic [15:0] col, w;
  assign col = entry_i[15:0];
  assign w   = entry_i[31:16];
  assign addr_w_o = {16'd0, gbase_i} + {16'd0, col};
  assign addr_h_o = {16'd0, gbase_i} + {17'd0, col[15:1]};
  assign addr_b_o = {16'd0, gbase_i} + {18'd0, col[15:2]};
  always_comb begin
    if (fmt_i == FMT_I32) sgw_o = {{16{w[15]}}, w};
    else if (fmt_i == FMT_I8) sgw_o = {24'd0, w[7:0]};
    else sgw_o = {16'd0, w};
    if (e1_fmt_i == FMT_I32) sgv_o = word_i;
    else if (e1_fmt_i == FMT_I8) sgv_o = {24'd0, word_i[8*e1_lane_i +: 8]};
    else sgv_o = {16'd0, e1_lane_i[0] ? word_i[31:16] : word_i[15:0]};
  end
endmodule
