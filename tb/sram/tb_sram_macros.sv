// Equivalence of rtl/gmt_sram_1rw.sv's macro mapping (GMT_MACROS) and its flops branch: each
// geometry of the default config, as an ARM model from flow/gen_macros.sh, against the flops
// branch renamed gmt_sram_1rw_ref, under the same random reads, writes, partial and empty masks,
// and idle cycles. A last instance checks that a geometry with no macro keeps flops. Run with
// tb/sram/run.sh.
`timescale 1ns/1ps
// Macro-mapped gmt_sram_1rw (ARM models) against the behavioral original, same random traffic.
module tb_one #(parameter int WORDS = 64, WIDTH = 32, MASK_W = 1, parameter int SEED = 1, CYCLES = 20000) (
  input logic clk, output int errors, output int reads, output logic done);
  localparam int AW = $clog2(WORDS);
  logic en, we; logic [MASK_W-1:0] mask; logic [AW-1:0] addr; logic [WIDTH-1:0] wd, q_mac, q_ref;
  gmt_sram_1rw     #(.WORDS(WORDS), .WIDTH(WIDTH), .MASK_W(MASK_W)) dut (.clk_i(clk), .en_i(en), .we_i(we), .wmask_i(mask), .addr_i(addr), .wdata_i(wd), .rdata_o(q_mac));
  gmt_sram_1rw_ref #(.WORDS(WORDS), .WIDTH(WIDTH), .MASK_W(MASK_W)) ref_ (.clk_i(clk), .en_i(en), .we_i(we), .wmask_i(mask), .addr_i(addr), .wdata_i(wd), .rdata_o(q_ref));
  int cyc; bit armed; int rng;
  function automatic logic [WIDTH-1:0] rnd_word(); logic [127:0] w; w = {$urandom(), $urandom(), $urandom(), $urandom()}; return w[WIDTH-1:0]; endfunction
  initial begin
    errors = 0; reads = 0; done = 0; armed = 0; rng = $urandom(SEED);
    en = 0; we = 0; mask = '1; addr = '0; wd = '0;
    // fill every word with a full write so neither side starts with X
    for (int a = 0; a < WORDS; a++) begin @(negedge clk); en = 1; we = 1; mask = '1; addr = AW'(a); wd = rnd_word(); end
    for (cyc = 0; cyc < CYCLES; cyc++) begin
      @(negedge clk);
      if (armed && q_mac !== q_ref) begin
        errors++;
        if (errors <= 5) $display("MISMATCH %0dx%0d m%0d cyc %0d: mac %h ref %h", WORDS, WIDTH, MASK_W, cyc, q_mac, q_ref);
      end
      en   = ($urandom % 10) < 8;
      we   = ($urandom % 2);
      case ($urandom % 4)
        0: mask = '0;               // every group off: no write, and no read either
        1: mask = '1;
        default: mask = MASK_W'($urandom);
      endcase
      addr = AW'($urandom % WORDS);
      wd   = rnd_word();
      if (en && !we) begin armed = 1; reads++; end
    end
    @(negedge clk); en = 0;
    @(negedge clk); if (q_mac !== q_ref) errors++;
    done = 1;
  end
endmodule

module tb;
  logic clk = 0; always #5 clk = ~clk;
  logic [7:0][31:0] e, r; logic [7:0] d;
  tb_one #(256, 128, 16, 11) t0 (clk, e[0], r[0], d[0]);
  tb_one #(64,  64,  4,  12) t1 (clk, e[1], r[1], d[1]);
  tb_one #(512, 32,  2,  13) t2 (clk, e[2], r[2], d[2]);
  tb_one #(256, 64,  1,  14) t3 (clk, e[3], r[3], d[3]);
  tb_one #(32,  128, 1,  15) t4 (clk, e[4], r[4], d[4]);
  tb_one #(256, 16,  1,  16) t5 (clk, e[5], r[5], d[5]);
  tb_one #(512, 64,  1,  17) t6 (clk, e[6], r[6], d[6]);
  tb_one #(3072,32,  1,  18) t7 (clk, e[7], r[7], d[7]);
  logic [31:0] e8, r8; logic d8;
  tb_one #(100, 24,  3,  19) t8 (clk, e8, r8, d8);   // no macro: stays flops
  // elaboration fails unless each of t0..t7 got its macro and t8 kept flops
  wire p0 = t0.dut.g_mac.u_mac.clk;
  wire p1 = t1.dut.g_mac.u_mac.clk;
  wire p2 = t2.dut.g_mac.u_mac.clk;
  wire p3 = t3.dut.g_mac.u_mac.clk;
  wire p4 = t4.dut.g_mac.u_mac.clk;
  wire p5 = t5.dut.g_mac.u_mac.clk;
  wire p6 = t6.dut.g_mac.u_mac.clk;
  wire p7 = t7.dut.g_mac.u_mac.clk;
  wire [23:0] p8 = t8.dut.g_flops.mem[0];
  initial begin
    wait (&d && d8);
    for (int i = 0; i < 8; i++) $display("geometry %0d: %0d reads compared, %0d mismatches", i, r[i], e[i]);
    $display("geometry 8 (flops, no macro): %0d reads compared, %0d mismatches", r8, e8);
    $display("TOTAL MISMATCHES %0d", e[0]+e[1]+e[2]+e[3]+e[4]+e[5]+e[6]+e[7]+e8);
    $finish;
  end
endmodule
