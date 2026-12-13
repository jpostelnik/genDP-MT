// Write-combining buffer (spec 8.5). Line entries, one context each, flushed in order through one
// AXI write ID. An entry stays pending until its B response, for rule O1.
import gmt_pkg::*;
module gmt_l1_wcb (
  input  logic                         clk_i,
  input  logic                         rst_ni,
  // insert, one store per cycle
  input  logic                         ins_probe_i,
  input  logic [31:0]                  ins_addr_i,
  input  gmt_pkg::gctx_t                         ins_ctx_i,
  output logic                         ins_ready_o,
  input  logic                         ins_fire_i,
  input  logic [31:0]                  ins_wdata_i,
  input  logic [3:0]                   ins_be_i,
  // pending-write lookups, one per bank
  input  logic [N_BANK-1:0][LINE_W-1:0] look_line_i,
  output logic [N_BANK-1:0]            look_pend_o,
  input  logic [N_BANK-1:0]            flush_req_i,
  // drain and status
  input  logic [NG_CTX-1:0]             drain_i,
  output logic [NG_CTX-1:0]             busy_o,
  output logic                         err_o,
  output gmt_pkg::gctx_t                         err_ctx_o,
  output logic                         wr_bytes_v_o,
  output gmt_pkg::gctx_t                         wr_bytes_ctx_o,
  output logic [6:0]                   wr_bytes_o,
  // AXI write client
  output logic                         aw_valid_o,
  output logic [31:0]                  aw_addr_o,
  input  logic                         aw_ready_i,
  output logic                         w_valid_o,
  output logic [127:0]                 w_data_o,
  output logic [15:0]                  w_strb_o,
  output logic                         w_last_o,
  input  logic                         w_ready_i,
  input  logic                         b_valid_i,
  input  logic                         b_err_i
);
  localparam logic [1:0] E_FREE = 2'd0, E_OPEN = 2'd1, E_QUEUED = 2'd2;
  localparam int E = WCB_ENTRIES;

  logic [E-1:0][1:0]        est;
  logic [E-1:0][LINE_W-1:0] eline;
  logic [E-1:0][GCTX_W-1:0]  ectx;
  logic [E-1:0][511:0]      edata;
  logic [E-1:0][63:0]       estrb;
  logic [E-1:0][6:0]        eidle;

  // Send ring. A data entry frees when its last beat leaves; its line stays pending in the
  // outstanding table until the B response, in order, because writes use one AXI ID.
  localparam int BO = 8;   // spec 8.7: writes outstanding
  logic [E-1:0][WCB_W-1:0]  sq;
  logic [WCB_W:0]           sq_n;
  logic [WCB_W-1:0]         sq_h, sq_t;
  logic [BO-1:0][LINE_W-1:0] bt_line;
  logic [BO-1:0][GCTX_W-1:0]  bt_ctx;
  logic [BO-1:0]             bt_v;
  logic [2:0]                bt_h, bt_t;
  logic [3:0]                bt_n;
  function automatic logic [WCB_W-1:0] rinc(input logic [WCB_W-1:0] p);
    rinc = (p == WCB_W'(E - 1)) ? '0 : p + 1'b1;
  endfunction

  // ---- sender state, read by the insertion lookup
  logic             snd_act, aw_done;
  logic [1:0]       beat;
  logic [WCB_W-1:0] snd_i;

  // ---- insertion lookup
  // Every search over the entries is a flag per entry and a find-first-set tree (gmt_ffs), lowest
  // entry first, and every reduction an OR tree: at 128 entries an entry-long priority chain was
  // the L1's worst path.
  logic                match_v, free_v, open_v;
  logic [WCB_W-1:0]    open_i;
  logic [E-1:0]        mt, fr, op, mt_oh, fr_oh, op_oh, ins_oh, ins_we;
  logic [LINE_W-1:0]   ins_line;
  logic [63:0]         ins_be64;
  assign ins_line = ins_addr_i[31:6];
  always_comb begin
    for (int i = 0; i < E; i++) begin
      // A queued entry still takes stores until the sender has it. If it did not, then with AXI
      // backed up each store would take a new entry and leave as a burst of one word, which backs
      // AXI up further, and the buffer never recovers.
      mt[i] = est[i] != E_FREE && !(snd_act && snd_i == WCB_W'(i)) && eline[i] == ins_line &&
              ectx[i] == GCTX_W'(ins_ctx_i);
      fr[i] = est[i] == E_FREE;
      op[i] = est[i] == E_OPEN;
    end
  end
  gmt_ffs #(.N(E), .W(WCB_W)) u_mt (.v_i(mt), .any_o(match_v), .oh_o(mt_oh), .idx_o());
  gmt_ffs #(.N(E), .W(WCB_W)) u_fr (.v_i(fr), .any_o(free_v), .oh_o(fr_oh), .idx_o());
  gmt_ffs #(.N(E), .W(WCB_W)) u_op (.v_i(op), .any_o(open_v), .oh_o(op_oh), .idx_o(open_i));
  assign ins_ready_o = match_v || free_v;
  // The entry a store writes, one-hot, so each entry decodes its own write enable: the matching
  // entry, else the lowest free one, else entry 0. gmt_l1 never fires without ins_ready_o, so the
  // last case does not happen, but it keeps the result of the indexed write this replaced.
  assign ins_oh = match_v ? mt_oh : (free_v ? fr_oh : E'(1));
  assign ins_we = ins_oh & {E{ins_fire_i}};
  // the store's byte strobes within the line, decoded rather than shifted
  always_comb begin
    for (int j = 0; j < 64; j++) ins_be64[j] = ins_be_i[j % 4] && (ins_addr_i[5:2] == 4'(j / 4));
  end

  // ---- pending lookups and busy
  always_comb begin
    for (int b = 0; b < N_BANK; b++) begin
      logic [E+BO-1:0] hit;
      for (int i = 0; i < E; i++) hit[i] = est[i] != E_FREE && eline[i] == look_line_i[b];
      for (int i = 0; i < BO; i++) hit[E + i] = bt_v[i] && bt_line[i] == look_line_i[b];
      look_pend_o[b] = |hit;
    end
    for (int c = 0; c < NG_CTX; c++) begin
      logic [E+BO-1:0] own;
      for (int i = 0; i < E; i++) own[i] = est[i] != E_FREE && ectx[i] == GCTX_W'(c);
      for (int i = 0; i < BO; i++) own[E + i] = bt_v[i] && bt_ctx[i] == GCTX_W'(c);
      busy_o[c] = |own;
    end
  end

  // ---- choose one open entry to queue this cycle
  logic             fl_v, fw_v;
  logic [WCB_W-1:0] fl_i, fw_i;
  logic [E-1:0]     fw, fw_oh, fl_oh;
  always_comb begin
    for (int i = 0; i < E; i++) begin
      logic [N_BANK-1:0] fq;
      for (int b = 0; b < N_BANK; b++) fq[b] = flush_req_i[b] && eline[i] == look_line_i[b];
      fw[i] = (est[i] == E_OPEN) && ((&estrb[i]) || (eidle[i] >= 7'd64) || drain_i[ectx[i]] || (|fq));
    end
  end
  gmt_ffs #(.N(E), .W(WCB_W)) u_fw (.v_i(fw), .any_o(fw_v), .oh_o(fw_oh), .idx_o(fw_i));
  always_comb begin
    fl_v = fw_v;
    fl_i = fw_i;
    fl_oh = fw_oh;
    // the WCB needs an entry
    if (!fw_v && ins_probe_i && !match_v && !free_v && open_v) begin
      fl_v = 1'b1;
      fl_i = open_i;
      fl_oh = op_oh;
    end
  end

  // ---- sender
  assign aw_valid_o = snd_act && !aw_done;
  assign aw_addr_o = {eline[snd_i], 6'd0};
  assign w_valid_o = snd_act && aw_done;   // W follows its AW
  logic [511:0] sdat;
  logic [63:0]  sstb;
  assign sdat = edata[snd_i];
  assign sstb = estrb[snd_i];
  assign w_data_o = sdat[128*beat +: 128];
  assign w_strb_o = sstb[16*beat +: 16];
  assign w_last_o = (beat == 2'd3);

  logic [6:0] nbytes;
  gmt_popcnt #(.N(64), .W(7)) u_nbytes (.v_i(sstb), .cnt_o(nbytes));

  logic w_fire, snd_done, snd_start;
  assign w_fire = w_valid_o && w_ready_i;
  assign snd_done = w_fire && w_last_o;
  assign snd_start = !snd_act && (sq_n != '0) && (bt_n != 4'(BO));
  assign wr_bytes_v_o = snd_done;
  assign wr_bytes_ctx_o = GCTX_W'(ectx[snd_i]);
  assign wr_bytes_o = nbytes;

  assign err_o = b_valid_i && b_err_i;
  assign err_ctx_o = GCTX_W'(bt_ctx[bt_h]);

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      est <= '0;
      sq_n <= '0;
      bt_n <= '0;
      bt_v <= '0;
      sq_h <= '0;
      sq_t <= '0;
      bt_h <= '0;
      bt_t <= '0;
      snd_act <= 1'b0;
      aw_done <= 1'b0;
      beat <= 2'd0;
      snd_i <= '0;
    end else begin
      for (int i = 0; i < E; i++) begin
        if (est[i] == E_OPEN && eidle[i] != 7'd127) eidle[i] <= eidle[i] + 7'd1;
        if (ins_we[i]) begin
          if (!match_v) begin
            est[i] <= E_OPEN;
            eline[i] <= ins_line;
            ectx[i] <= GCTX_W'(ins_ctx_i);
          end
          eidle[i] <= 7'd0;
          for (int j = 0; j < 64; j++) begin
            if (ins_be64[j]) edata[i][8*j +: 8] <= ins_wdata_i[8*(j % 4) +: 8];
          end
          estrb[i] <= match_v ? (estrb[i] | ins_be64) : ins_be64;
        end
      end
      // per-entry decodes, not indexed writes, which Yosys lowers to shifters with linear chains
      for (int i = 0; i < E; i++) begin
        if (fl_oh[i]) est[i] <= E_QUEUED;   // fl_oh is fl_i one-hot when fl_v, else 0
        if (fl_v && sq_t == WCB_W'(i)) sq[i] <= fl_i;
      end
      if (fl_v) sq_t <= rinc(sq_t);
      if (snd_start) begin
        snd_act <= 1'b1;
        aw_done <= 1'b0;
        beat <= 2'd0;
        snd_i <= sq[sq_h];
        sq_h <= rinc(sq_h);
      end
      sq_n <= sq_n + (WCB_W+1)'(fl_v) - (WCB_W+1)'(snd_start);
      if (aw_valid_o && aw_ready_i) aw_done <= 1'b1;
      if (w_fire) beat <= beat + 2'd1;
      if (snd_done) begin
        snd_act <= 1'b0;
        for (int i = 0; i < E; i++) begin
          if (snd_i == WCB_W'(i)) est[i] <= E_FREE;
        end
        bt_v[bt_t] <= 1'b1;
        bt_line[bt_t] <= eline[snd_i];
        bt_ctx[bt_t] <= ectx[snd_i];
        bt_t <= bt_t + 3'd1;
      end
      if (b_valid_i) begin
        bt_v[bt_h] <= 1'b0;
        bt_h <= bt_h + 3'd1;
      end
      bt_n <= bt_n + 4'(snd_done) - 4'(b_valid_i);
    end
  end
endmodule
