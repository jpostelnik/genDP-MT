// Per-context elastic link FIFO (spec 7.1). Producers reserve a credit at issue and push later.
// credit_o comes from a flop: the producer is the previous PE, so a credit computed from cur_ctx
// would chain that PE's issue onto this PE's context-select fan-out in one cycle. nxt_ctx_i is
// cur_ctx_i one cycle ahead (the first stage of the cur_ctx tree), so the flop holds the credit of
// the context that runs next cycle, after this cycle's reserve and pop.
import gmt_pkg::*;
module gmt_link_fifo (
  input  logic              clk_i,
  input  logic              rst_ni,
  input  gmt_pkg::ctx_t              cur_ctx_i,
  input  gmt_pkg::ctx_t              nxt_ctx_i,
  input  logic [N_CTX-1:0]  ctx_clear_i,
  output logic              credit_o,
  input  logic              rsv_i,
  input  logic              push_i,
  input  logic [31:0]       data_i,
  output logic              valid_o,
  output logic [31:0]       head_o,
  input  logic              pop_i
);
  logic [N_CTX-1:0][LINK_DEPTH-1:0][31:0] mem;
  logic [N_CTX-1:0][LINK_P_W-1:0]         wp, rp;
  logic [N_CTX-1:0][LINK_C_W-1:0]         cnt, free, free_nx;
  logic                                   credit_q;

  always_comb begin
    for (int c = 0; c < N_CTX; c++) begin
      if (!rst_ni || ctx_clear_i[c]) free_nx[c] = LINK_C_W'(LINK_DEPTH);
      else if (CTX_W'(c) == cur_ctx_i) free_nx[c] = free[c] + LINK_C_W'(pop_i) - LINK_C_W'(rsv_i);
      else free_nx[c] = free[c];
    end
  end
  always_ff @(posedge clk_i) begin
    free <= free_nx;
    credit_q <= (free_nx[nxt_ctx_i] != '0);
  end
  assign credit_o = credit_q;
  assign valid_o  = (cnt[cur_ctx_i] != '0);
  assign head_o   = mem[cur_ctx_i][rp[cur_ctx_i]];

  function automatic logic [LINK_P_W-1:0] inc(input logic [LINK_P_W-1:0] p);
    inc = (p == LINK_P_W'(LINK_DEPTH - 1)) ? '0 : p + 1'b1;
  endfunction

  always_ff @(posedge clk_i) begin
    for (int c = 0; c < N_CTX; c++) begin
      if (!rst_ni || ctx_clear_i[c]) begin
        wp[c]   <= '0;
        rp[c]   <= '0;
        cnt[c]  <= '0;
      end else if (CTX_W'(c) == cur_ctx_i) begin
        if (push_i) begin
          mem[c][wp[c]] <= data_i;
          wp[c] <= inc(wp[c]);
        end
        if (pop_i) rp[c] <= inc(rp[c]);
        cnt[c]  <= cnt[c] + LINK_C_W'(push_i) - LINK_C_W'(pop_i);
      end
    end
  end

`ifdef GMT_ASSERT
  always_ff @(posedge clk_i) if (rst_ni) begin
    assert (!(pop_i && cnt[cur_ctx_i] == '0)) else $fatal(1, "link FIFO underflow");
    assert (!(push_i && cnt[cur_ctx_i] == LINK_C_W'(LINK_DEPTH))) else $fatal(1, "link FIFO overflow");
    assert (!(rsv_i && free[cur_ctx_i] == '0)) else $fatal(1, "link credit overrun");
    assert (credit_o == (free[cur_ctx_i] != '0)) else $fatal(1, "link credit flop out of step (nxt_ctx_i is not next cycle's cur_ctx_i)");
  end
`endif
endmodule
