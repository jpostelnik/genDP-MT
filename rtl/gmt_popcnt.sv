// Count of set bits in v_i, modulo 2^W, as a balanced adder tree (log2 N levels) instead of an
// N-long chain of adds. Same result as  c = 0; for (i = 0; i < N; i++) c = c + W'(v[i]);
module gmt_popcnt #(
  parameter int N = 8,
  parameter int W = 4
) (
  input  logic [N-1:0] v_i,
  output logic [W-1:0] cnt_o
);
  localparam int NP = (N > 1) ? (1 << $clog2(N)) : 1;   // leaves, a power of 2
  logic [2*NP-1:0][W-1:0] t;   // heap order: node i sums nodes 2i and 2i+1, leaves at NP..2NP-1
  always_comb begin
    t[0] = '0;
    for (int i = 0; i < NP; i++) t[NP + i] = (i < N) ? W'(v_i[(i < N) ? i : 0]) : '0;
    for (int i = NP - 1; i >= 1; i--) t[i] = t[2*i] + t[2*i+1];
  end
  assign cnt_o = t[1];
endmodule
