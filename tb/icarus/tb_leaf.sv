// Spec 13.3 cross-check: leaf modules under 4-state simulation. Any X on an output is a failure.
module tb_leaf;
  logic [15:0] a, b;
  logic [31:0] wa, wb;
  logic [4:0] op;
  logic [1:0] fmt;
  logic [15:0] radd, rmul;
  logic [31:0] ralu, rmulq;
  logic [2:0] fl, fa, fm;
  logic nv, of, uf, nv2, of2, uf2;
  integer i, bad;
  gmt_f16_add u_add (.a_i(a), .b_i(b), .sub_i(1'b0), .r_o(radd), .nv_o(nv), .of_o(of), .uf_o(uf));
  gmt_f16_mul u_mul (.a_i(a), .b_i(b), .r_o(rmul), .nv_o(nv2), .of_o(of2), .uf_o(uf2));
  gmt_mul u_imul (.fmt_i(fmt), .sat_i(1'b1), .qshift_i(5'd15), .a_i(wa), .b_i(wb), .r_o(rmulq));
  initial begin
    bad = 0;
    for (i = 0; i < 20000; i = i + 1) begin
      a = $random; b = $random; wa = $random; wb = $random; fmt = (i % 2) ? 2'd1 : 2'd0;
      #1;
      if (^{radd, rmul, nv, of, uf, nv2, of2, uf2, rmulq} === 1'bx) bad = bad + 1;
    end
    $display("icarus leaf: 20000 vectors, %0d with X", bad);
    if (bad != 0) $fatal(1);
    $finish;
  end
endmodule
