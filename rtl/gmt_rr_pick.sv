// Round-robin pick: the first set bit of v_i at or after rr_i, wrapping past N-1 to 0. Same result
// as the loop it replaced, for every rr_i value the W bits can hold (all below 2N):
//   sel = rr; for (i = N-1; i >= 0; i--) if (v[(rr + i) % N]) sel = (rr + i) % N;
// Written as two find-first-set trees, one over the bits at or after rr and one over all bits, so
// no divider and no N-long priority chain. oh_o is sel one-hot (0 when sel >= N), for AND-OR muxes.
//
// The mask of bits at or after rr comes in registered (mask_i), since computing it from the
// binary pointer took a subtract and N compares at the head of the path. Keep it beside the
// pointer, reset to all ones (pointer 0), and load it every cycle:
//   mask <= advance ? nxt_o : cur_o;
// cur_o is the mask of rr_i; nxt_o is the mask of the pointer an advance loads,
// (sel_o == N-1) ? 0 : sel_o + 1 in W bits, the update every caller uses. Both are exact for every
// W-bit value, and the mask is loaded every cycle, not only on advance, so mask_i equals cur_o one
// cycle after any state. Equivalence proofs by induction then need no reachability argument.
module gmt_rr_pick #(
  parameter int N = 4,
  parameter int W = 2
) (
  input  logic [N-1:0] v_i,
  input  logic [W-1:0] rr_i,
  input  logic [N-1:0] mask_i,
  output logic         any_o,
  output logic [N-1:0] oh_o,
  output logic [W-1:0] sel_o,
  output logic [N-1:0] cur_o,
  output logic [N-1:0] nxt_o
);
  localparam int IW = (N > 1) ? $clog2(N) : 1;
  // Bits at or after pointer r. (r + i) % N equals (r - N + i) % N, so a value at or past N
  // starts at r - N.
  function automatic logic [N-1:0] mask_of(input logic [W-1:0] r);
    logic [W-1:0] e;
    e = (32'(r) >= N) ? W'(32'(r) - N) : r;
    for (int i = 0; i < N; i++) mask_of[i] = (i >= 32'(e));
  endfunction
  logic [N-1:0]  rr_oh, hi_oh, lo_oh;
  logic          hi_any, lo_any;
  logic [IW-1:0] hi_i, lo_i;
  always_comb begin
    for (int i = 0; i < N; i++) rr_oh[i] = (32'(rr_i) == i);
  end
  assign cur_o = mask_of(rr_i);
  gmt_ffs #(.N(N), .W(IW)) u_hi (.v_i(v_i & mask_i), .any_o(hi_any), .oh_o(hi_oh), .idx_o(hi_i));
  gmt_ffs #(.N(N), .W(IW)) u_lo (.v_i(v_i), .any_o(lo_any), .oh_o(lo_oh), .idx_o(lo_i));
  assign any_o = lo_any;
  assign oh_o  = !lo_any ? rr_oh : (hi_any ? hi_oh : lo_oh);
  assign sel_o = !lo_any ? rr_i : W'(hi_any ? hi_i : lo_i);
  assign nxt_o = mask_of((32'(sel_o) == N - 1) ? '0 : W'(32'(sel_o) + 1));
endmodule
