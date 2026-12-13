// ALU, multiplier, and FP16 flags against sw/gen_alu_vectors.py, 4-state: a result with X fails too.
module tb_alu;
  import gmt_pkg::*;
  logic [4:0]  op;
  logic [1:0]  fmt;
  logic        sat;
  logic [4:0]  qs;
  logic [31:0] a, b, c, d, want, r0, r1, r2, rm;
  logic [2:0]  wfl, f0, f1, f2;
  logic [15:0] rf;
  logic        fnv, fof, fuf;
  gmt_alu #(.POS(0)) u_a (.op_i(op), .fmt_i(fmt), .sat_i(sat), .a_i(a), .b_i(b), .c_i(c), .d_i(d), .r_o(r0), .fl_o(f0));
  gmt_alu #(.POS(1)) u_b (.op_i(op), .fmt_i(fmt), .sat_i(sat), .a_i(a), .b_i(b), .c_i(32'd0), .d_i(32'd0), .r_o(r1), .fl_o(f1));
  gmt_alu #(.POS(2)) u_c (.op_i(op), .fmt_i(fmt), .sat_i(sat), .a_i(a), .b_i(b), .c_i(32'd0), .d_i(32'd0), .r_o(r2), .fl_o(f2));
  gmt_mul u_m (.fmt_i(fmt), .sat_i(sat), .qshift_i(qs), .a_i(a), .b_i(b), .r_o(rm));
  gmt_f16_mul u_f (.a_i(a[15:0]), .b_i(b[15:0]), .r_o(rf), .nv_o(fnv), .of_o(fof), .uf_o(fuf));

  int fd, kind, n, bad, x, code;
  logic [31:0] got;
  logic [2:0]  gfl;
  initial begin
    fd = $fopen("build/alu_vectors.txt", "r");
    if (fd == 0) begin
      $display("no vectors");
      $finish;
    end
    n = 0; bad = 0; x = 0;
    while (1) begin
      code = $fscanf(fd, "%h %h %h %h %h %h %h %h %h %h %h\n", kind, op, fmt, sat, qs, a, b, c, d, want, wfl);
      if (code != 11) break;
      #1;
      unique case (kind)
        0: begin got = r0; gfl = f0; end
        1: begin got = r1; gfl = f1; end
        2: begin got = r2; gfl = f2; end
        3: begin got = rm; gfl = 3'd0; end
        default: begin got = {16'd0, rf}; gfl = {fuf, fof, fnv}; end
      endcase
      n++;
      if (^{got, gfl} === 1'bx) begin x++; if (x<6) $display("X kind %0d op %0d fmt %0d a %h b %h got %h fl %b want %h", kind, op, fmt, a, b, got, gfl, want); end
      else if (got !== want || gfl !== wfl) begin
        bad++;
        if (bad <= 8) $display("kind %0d op %0d fmt %0d sat %0d q %0d a %h b %h c %h d %h: got %h fl %b want %h fl %b",
                               kind, op, fmt, sat, qs, a, b, c, d, got, gfl, want, wfl);
      end
    end
    $display("alu vectors %0d, mismatches %0d, with X %0d", n, bad, x);
    if (bad != 0 || x != 0) $fatal(1, "alu failed");
    $finish;
  end
endmodule
