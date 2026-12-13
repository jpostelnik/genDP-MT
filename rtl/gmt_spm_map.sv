// Flat SPM address to window, bank, offset (spec 6.5). Result {bad, bank, offset}.
import gmt_pkg::*;
module gmt_spm_map (
  input  logic [31:0]        a_i,
  input  logic [15:0]        base_i,
  input  logic [15:0]        size_i,
  output logic [SPM_A_W+1:0] r_o
);
  logic [31:0] sz, off;
  assign sz  = {16'd0, size_i};
  assign off = {16'd0, base_i} + (a_i & (sz - 32'd1));
  assign r_o = {a_i >= (sz << 1), a_i >= sz, off[SPM_A_W-1:0]};
endmodule
