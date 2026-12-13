// Lowest set bit of v_i, as a tree (find first set). Same result as the priority loop
//   for (i = N-1; i >= 0; i--) if (v[i]) idx = i;
// with idx 0 and oh 0 when no bit is set. A parallel-prefix OR (log2 N levels) marks every bit that
// has a set bit below it, which leaves the lowest set bit one-hot, and each index bit is an OR tree
// over the one-hot bits whose index has that bit set.
module gmt_ffs #(
  parameter int N = 8,
  parameter int W = (N > 1) ? $clog2(N) : 1
) (
  input  logic [N-1:0] v_i,
  output logic         any_o,
  output logic [N-1:0] oh_o,
  output logic [W-1:0] idx_o
);
  localparam int LV = (N > 1) ? $clog2(N) : 0;
  logic [N-1:0] q;       // after level l, q[i]: some bit of v[i : i - 2^l + 1] is set
  logic [N-1:0] below;
  always_comb begin
    q = v_i;
    // in place, high bits first, so each level reads the previous level's value
    for (int l = 0; l < LV; l++) begin
      for (int i = N - 1; i >= 1; i--) begin
        if (i >= (1 << l)) q[i] = q[i] | q[(i >= (1 << l)) ? i - (1 << l) : 0];
      end
    end
    for (int i = 0; i < N; i++) below[i] = (i == 0) ? 1'b0 : q[(i == 0) ? 0 : i - 1];
    oh_o = v_i & ~below;
    for (int j = 0; j < W; j++) begin
      logic [N-1:0] m;
      for (int i = 0; i < N; i++) m[i] = oh_o[i] & (((i >> j) & 1) == 1);
      idx_o[j] = |m;
    end
  end
  assign any_o = |v_i;
endmodule
