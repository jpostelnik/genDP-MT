module f16_wrap(input logic [15:0] a, input logic [15:0] b, output logic [15:0] radd, output logic [15:0] rsub, output logic [15:0] rmul);
  logic [2:0] f0,f1,f2;
  gmt_f16_add u0(.a_i(a),.b_i(b),.sub_i(1'b0),.r_o(radd),.nv_o(f0[0]),.of_o(f0[1]),.uf_o(f0[2]));
  gmt_f16_add u1(.a_i(a),.b_i(b),.sub_i(1'b1),.r_o(rsub),.nv_o(f1[0]),.of_o(f1[1]),.uf_o(f1[2]));
  gmt_f16_mul u2(.a_i(a),.b_i(b),.r_o(rmul),.nv_o(f2[0]),.of_o(f2[1]),.uf_o(f2[2]));
endmodule
