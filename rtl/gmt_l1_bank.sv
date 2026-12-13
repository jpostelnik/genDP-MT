// One L1 bank (spec 8.3-8.5): tags, data, tree pseudo-LRU, MSHRs, retry queue.
// Grant cycle: tag and data SRAM read. S1: compare, MSHR and WCB lookup. S2: into the response
// FIFO. A fill acts only with S1 empty, so a lookup never straddles an install.
import gmt_pkg::*;
module gmt_l1_bank (
  input  logic                         clk_i,
  input  logic                         rst_ni,
  // read requests
  input  logic                         rd_valid_i,
  input  gmt_pkg::l1_req_t             rd_req_i,
  input  logic [REQ_W-1:0]             rd_rid_i,
  output logic                         rd_ready_o,
  // stores
  input  logic                         st_valid_i,
  input  gmt_pkg::l1_req_t             st_req_i,
  output logic                         st_ready_o,
  input  logic [NG_CTX-1:0][L1_WAYS-1:0] waymask_i,
  input  logic                         inval_i,
  // responses
  output logic                         rsp_valid_o,
  output logic [REQ_W-1:0]             rsp_rid_o,
  output gmt_pkg::l1_rsp_t             rsp_o,
  input  logic                         rsp_pop_i,
  // WCB
  output logic [LINE_W-1:0]            look_line_o,
  input  logic                         look_pend_i,
  output logic                         flush_req_o,
  // AXI read client
  output logic                         ar_valid_o,
  output logic [31:0]                  ar_addr_o,
  input  logic                         ar_ready_i,
  input  logic                         r_valid_i,
  input  logic [127:0]                 r_data_i,
  input  logic                         r_last_i,
  input  logic                         r_err_i,
  output logic                         r_ready_o,
  // status
  output logic [NG_CTX-1:0][MSHR_W:0]   dm_o,
  output logic [NG_CTX-1:0]             rd_busy_o,  // a read in S1 or the retry queue
  output logic [NG_CTX-1:0]             hit_o,
  output logic [NG_CTX-1:0]             miss_o,
  output logic                         fill_o,
  output gmt_pkg::gctx_t                         fill_ctx_o,
  output logic [NG_CTX-1:0]             err_o,
  output logic                         a_o1_o,   // assertion: read miss to a line with write pending
  output logic                         a_o2_o,   // assertion: no-install fill set a valid bit
  output logic                         a_o3_o    // assertion: read joined a no-install fill
);
  localparam int W = L1_WAYS;
  localparam int M = MSHR_PER_BANK;
  localparam int NW = 4;       // waiters per MSHR
  localparam int RQ = 4;       // retry queue depth
  localparam int RF = 8;       // response FIFO depth

  function automatic logic [SET_W-1:0] set_of(input logic [31:0] a);
    set_of = a[6 + BANK_B +: SET_W];
  endfunction
  function automatic logic [L1_TAG_W-1:0] tag_of(input logic [31:0] a);
    tag_of = a[31 -: L1_TAG_W];
  endfunction

  // ---- pipeline state
  logic              s1_v, s1_retry;
  gmt_pkg::l1_req_t  s1;
  logic [REQ_W-1:0]  s1_rid;
  logic              s2_v;
  logic [REQ_W-1:0]  s2_rid;
  gmt_pkg::gctx_t              s2_ctx;
  logic [RTAG_W-1:0] s2_tag;
  logic [127:0]      s2_data;
  logic              s2_st_v;
  logic [WAY_W-1:0]  s2_st_way;
  logic [SET_W-1:0]  s2_st_set;
  logic [1:0]        s2_st_beat;
  logic [127:0]      s2_st_data;
  logic [15:0]       s2_st_mask;
  logic [1:0]        st_cool;
  logic [1:0]        st_run;      // stores granted in a row

  // ---- retry queue
  logic [RQ-1:0][L1_REQ_W-1:0] rq;
  logic [RQ-1:0][REQ_W-1:0]    rq_rid;
  logic [1:0]                  rq_h, rq_t;
  logic [2:0]                  rq_n;
  logic                        rq_turn;

  // ---- response FIFO
  logic [RF-1:0][L1_RSP_W-1:0] rf;
  logic [RF-1:0][REQ_W-1:0]    rf_rid;
  logic [2:0]                  rf_h, rf_t;
  logic [3:0]                  rf_n;

  // ---- fill
  logic         rb_v, rb_last, rb_err;
  logic [127:0] rb_data;
  logic [1:0]   fl_beat;
  logic [WAY_W-1:0] fl_way;
  logic         fl_ph;   // 0 write, 1 deliver
  logic         fl_bad;  // a beat of this fill answered with an error
  logic [NW-1:0] fl_wm;

  // ---- grant
  logic can_grant, sel_st, sel_rt, sel_rd, any_g;
  logic [31:0] g_addr;
  // the retry queue always drains, so new work waits for room but retries do not
  logic rq_room, st_yield;
  assign can_grant = !rb_v && (st_cool == 2'd0) && (rf_n < 4'd4) && !s2_st_v;
  assign rq_room = (rq_n < 3'(RQ - 1));
  // A read must wait out a store's data write, which is what st_cool does. A store reads only tags,
  // so stores run back to back. After four in a row, a waiting read gets its turn.
  assign st_yield = (st_run == 2'd3) && (rd_valid_i || (rq_n != 3'd0));
  assign sel_st = st_valid_i && !rb_v && !st_yield;
  assign sel_rt = !sel_st && can_grant && (rq_n != 3'd0) && (rq_turn || !rd_valid_i || !rq_room);
  assign sel_rd = !sel_st && !sel_rt && can_grant && rq_room && rd_valid_i;
  assign any_g = sel_st | sel_rt | sel_rd;
  assign st_ready_o = sel_st;
  assign rd_ready_o = sel_rd;
  gmt_pkg::l1_req_t rq_head;
  assign rq_head = rq[rq_h];
  assign g_addr = sel_st ? st_req_i.addr : (sel_rt ? rq_head.addr : rd_req_i.addr);

  // ---- MSHRs
  logic [M-1:0]               m_v, m_noinst, m_started;
  logic [M-1:0][LINE_W-1:0]   m_line;
  logic [M-1:0][GCTX_W-1:0]    m_ctx;
  logic [M-1:0][NG_CTX-1:0]    m_dm;
  logic [M-1:0][NW-1:0]       w_v;
  logic [M-1:0][NW-1:0][REQ_W-1:0]  w_rid;
  logic [M-1:0][NW-1:0][RTAG_W-1:0] w_tag;
  logic [M-1:0][NW-1:0][GCTX_W-1:0]  w_ctx;
  logic [M-1:0][NW-1:0][1:0]        w_beat;
  logic [M-1:0][MSHR_W-1:0]   ord;
  logic [MSHR_W-1:0]          o_w, o_a, o_r;
  logic [MSHR_W:0]            o_nar;   // allocated, AR not yet sent
  function automatic logic [MSHR_W-1:0] oinc(input logic [MSHR_W-1:0] p);
    oinc = (p == MSHR_W'(M - 1)) ? '0 : p + 1'b1;
  endfunction

  // ---- SRAMs
  logic [W*L1_TAG_W-1:0] tag_q;
  logic [W-1:0][127:0]   data_q;
  logic                  fill_wr, install, tag_we;
  logic [MSHR_W-1:0]     fi;
  logic [L1_TAG_W-1:0]   fl_tag;
  logic [SET_W-1:0]      fl_set;
  logic [31:0]           fl_addr;
  logic [WAY_W-1:0]      wr_way;
  assign fi = ord[o_r];
  assign fl_addr = {m_line[fi], 6'd0};
  assign fl_set = set_of(fl_addr);
  assign fl_tag = tag_of(fl_addr);

  logic [W*L1_TAG_W-1:0] tag_wdata;
  always_comb for (int w = 0; w < W; w++) tag_wdata[w*L1_TAG_W +: L1_TAG_W] = fl_tag;
  logic [W-1:0] tag_mask;
  always_comb begin
    tag_mask = '0;
    tag_mask[fl_way] = 1'b1;
  end
  gmt_sram_1rw #(.WORDS(L1_SETS), .WIDTH(W*L1_TAG_W), .MASK_W(W)) u_tag (
    .clk_i(clk_i), .en_i(any_g | tag_we), .we_i(tag_we), .wmask_i(tag_mask),
    .addr_i(tag_we ? fl_set : set_of(g_addr)), .wdata_i(tag_wdata), .rdata_o(tag_q));

  for (genvar w = 0; w < W; w++) begin : g_way
    logic st_w, fl_w, en, we;
    logic [SET_W+1:0] addr;
    logic [127:0] wd;
    logic [15:0]  mk;
    assign st_w = s2_st_v && (s2_st_way == WAY_W'(w));
    assign fl_w = fill_wr && (wr_way == WAY_W'(w));
    assign we = st_w | fl_w;
    assign en = we | any_g;
    assign addr = st_w ? {s2_st_set, s2_st_beat} :
                  (fl_w ? {fl_set, fl_beat} : {set_of(g_addr), g_addr[5:4]});
    assign wd = st_w ? s2_st_data : rb_data;
    assign mk = st_w ? s2_st_mask : 16'hffff;
    gmt_sram_1rw #(.WORDS(L1_SETS*4), .WIDTH(128), .MASK_W(16)) u_data (
      .clk_i(clk_i), .en_i(en), .we_i(we), .wmask_i(mk), .addr_i(addr), .wdata_i(wd),
      .rdata_o(data_q[w]));
  end

  // ---- valid bits and PLRU
  logic [L1_SETS-1:0][W-1:0]   valid;
  logic [L1_SETS-1:0][W-2:0]   plru;

  // ---- S1 compare
  logic [W-1:0] hit_w, s1_val;
  logic         s1_hit;
  logic [WAY_W-1:0] s1_way;
  logic [SET_W-1:0] s1_set;
  logic [L1_TAG_W-1:0] s1_tagv;
  assign s1_set = set_of(s1.addr);
  assign s1_tagv = tag_of(s1.addr);
  assign s1_val = valid[s1_set];
  always_comb begin
    s1_way = '0;
    for (int w = W - 1; w >= 0; w--) begin
      hit_w[w] = s1_val[w] && (tag_q[w*L1_TAG_W +: L1_TAG_W] == s1_tagv);
      if (hit_w[w]) s1_way = WAY_W'(w);
    end
  end
  assign s1_hit = |hit_w;
  assign look_line_o = s1.addr[31:6];

  logic             mm_v, fr_v, join_ok;
  logic [MSHR_W-1:0] mm_i, fr_i;
  logic [NW-1:0]    wfree;
  // MSHR searches as find-first-set trees, lowest entry first, as the loops they replaced. The
  // one-hot outputs decode the MSHR writes below: each write is gated by the search that found its
  // entry, so the one-hot is never empty when it is used.
  logic [M-1:0]  mt, fr, mt_oh, fr_oh;
  logic [NW-1:0] wf_oh;
  logic          wf_any;
  always_comb begin
    for (int i = 0; i < M; i++) begin
      mt[i] = m_v[i] && (m_line[i] == s1.addr[31:6]);
      fr[i] = !m_v[i];
    end
  end
  gmt_ffs #(.N(M), .W(MSHR_W)) u_mm (.v_i(mt), .any_o(mm_v), .oh_o(mt_oh), .idx_o(mm_i));
  gmt_ffs #(.N(M), .W(MSHR_W)) u_fr (.v_i(fr), .any_o(fr_v), .oh_o(fr_oh), .idx_o(fr_i));
  assign wfree = ~w_v[mm_i];
  gmt_ffs #(.N(NW), .W($clog2(NW))) u_wf (.v_i(wfree), .any_o(wf_any), .oh_o(wf_oh), .idx_o());
  assign join_ok = mm_v && !m_started[mm_i] && !m_noinst[mm_i] && wf_any;

  logic s1_rd, s1_st, s1_pf, s1_dem;
  assign s1_st = s1_v && s1.write;
  assign s1_rd = s1_v && !s1.write;
  assign s1_pf = s1_rd && s1.pf;
  assign s1_dem = s1_rd && !s1.pf;

  logic do_hit, do_join, do_alloc, do_retry, do_pfalloc;
  always_comb begin
    do_hit = s1_dem && s1_hit;
    do_join = s1_dem && !s1_hit && !look_pend_i && join_ok;
    do_alloc = s1_dem && !s1_hit && !look_pend_i && !mm_v && fr_v;
    do_retry = s1_dem && !do_hit && !do_join && !do_alloc;
    do_pfalloc = s1_pf && !s1_hit && !look_pend_i && !mm_v && fr_v;
  end
  assign flush_req_o = s1_dem && !s1_hit && look_pend_i;

  // ---- fill control
  assign r_ready_o = !rb_v;
  logic fill_go, fl_inst, fl_more, push_f, fl_end;
  logic [$clog2(NW)-1:0] fw_i;
  assign fill_go = rb_v && !fl_ph && !s1_v && !s2_st_v;
  assign fl_inst = !m_noinst[fi] && !rb_err && !fl_bad;
  assign fill_wr = fill_go && fl_inst;
  always_comb begin
    fw_i = '0;
    for (int k = NW - 1; k >= 0; k--) if (fl_wm[k]) fw_i = 2'(k);
  end
  assign fl_more = (fl_wm != '0);
  assign push_f = rb_v && fl_ph && fl_more && !s2_v && (rf_n != 4'(RF));
  assign fl_end = rb_v && fl_ph && !fl_more;
  assign install = fl_end && rb_last && fl_inst;
  assign tag_we = install;

  // victim: invalid allowed way first, else tree PLRU restricted to allowed ways
  function automatic logic [WAY_W-1:0] victim(input logic [W-1:0] val, input logic [W-2:0] tree,
                                              input logic [W-1:0] mask);
    logic [W-1:0]     allowed;
    logic [WAY_W-1:0] inv, plr;
    logic             found;
    logic [WAY_W:0]   lo, sz, h, node;
    logic             lany, rany, go_r;
    allowed = (mask == '0) ? '1 : mask;
    found = 1'b0;
    inv = '0;
    for (int w = W - 1; w >= 0; w--) begin
      if (allowed[w] && !val[w]) begin
        inv = WAY_W'(w);
        found = 1'b1;
      end
    end
    node = '0;
    lo = '0;
    sz = (WAY_W+1)'(W);
    for (int l = 0; l < WAY_W; l++) begin
      h = sz >> 1;
      lany = 1'b0;
      rany = 1'b0;
      for (int w = 0; w < W; w++) begin
        if (allowed[w] && (WAY_W+1)'(w) >= lo && (WAY_W+1)'(w) < lo + h) lany = 1'b1;
        if (allowed[w] && (WAY_W+1)'(w) >= lo + h && (WAY_W+1)'(w) < lo + sz) rany = 1'b1;
      end
      go_r = tree[node[WAY_W-1:0]];
      if (go_r && !rany) go_r = 1'b0;
      if (!go_r && !lany) go_r = 1'b1;
      if (go_r) lo = lo + h;
      node = (node << 1) + (go_r ? (WAY_W+1)'(2) : (WAY_W+1)'(1));
      sz = h;
    end
    plr = lo[WAY_W-1:0];
    victim = found ? inv : plr;
  endfunction

  // touch: point the tree away from way w
  function automatic logic [W-2:0] touch(input logic [W-2:0] tree, input logic [WAY_W-1:0] way);
    logic [W-2:0] t;
    logic [WAY_W:0] node;
    t = tree;
    node = '0;
    for (int l = WAY_W - 1; l >= 0; l--) begin
      t[node[WAY_W-1:0]] = !way[l];
      node = (node << 1) + (way[l] ? (WAY_W+1)'(2) : (WAY_W+1)'(1));
    end
    touch = t;
  endfunction

  logic [WAY_W-1:0] vic;
  assign vic = victim(valid[fl_set], plru[fl_set], waymask_i[GCTX_W'(m_ctx[fi])]);
  assign wr_way = (fl_beat == 2'd0) ? vic : fl_way;

  // Valid bits and PLRU trees, next value per set (and way), decoded from the set and way of each
  // update. Written as indexed updates (valid[fl_set][vic] <= ...), they became shifters whose
  // overflow tests are linear chains, behind the victim pick: the L1's slowest path. Precedence is the
  // program order of the updates this replaces: fill clears the victim, install sets the way,
  // invalidate clears all; a fill's PLRU touch wins over a hit's in the same set.
  logic [L1_SETS-1:0][W-1:0] valid_n;
  logic [L1_SETS-1:0][W-2:0] plru_n;
  always_comb begin
    for (int s = 0; s < L1_SETS; s++) begin
      logic fs;
      fs = (fl_set == SET_W'(s));
      for (int w = 0; w < W; w++) begin
        logic v;
        v = valid[s][w];
        if (fill_go && (fl_beat == 2'd0) && fl_inst && fs && (vic == WAY_W'(w))) v = 1'b0;
        if (install && fs && (fl_way == WAY_W'(w))) v = 1'b1;
        if (inval_i) v = 1'b0;
        valid_n[s][w] = v;
      end
      plru_n[s] = plru[s];
      if (do_hit && (s1_set == SET_W'(s))) plru_n[s] = touch(plru[s], s1_way);
      if (install && fs) plru_n[s] = touch(plru[s], fl_way);
    end
  end

  // MSHR state, next value per entry and waiter, decoded from the one-hot of each update. Written as
  // indexed updates (w_rid[mm_i][wf_i] <= ...), they became shifters whose overflow tests are linear
  // chains, behind the MSHR search: the L1's slowest path. Precedence is the program order of the
  // updates this replaces: a store marks its MSHR no-install, a join adds a waiter, an allocation
  // resets the entry (and adds its first waiter for a demand read), a fill marks its entry started,
  // its last beat frees it, and invalidate marks every entry no-install.
  logic [M-1:0]                     m_v_n, m_noinst_n, m_started_n;
  logic [M-1:0][LINE_W-1:0]         m_line_n;
  logic [M-1:0][GCTX_W-1:0]          m_ctx_n;
  logic [M-1:0][NG_CTX-1:0]          m_dm_n;
  logic [M-1:0][NW-1:0]             w_v_n;
  logic [M-1:0][NW-1:0][REQ_W-1:0]  w_rid_n;
  logic [M-1:0][NW-1:0][RTAG_W-1:0] w_tag_n;
  logic [M-1:0][NW-1:0][GCTX_W-1:0]  w_ctx_n;
  logic [M-1:0][NW-1:0][1:0]        w_beat_n;
  always_comb begin
    for (int i = 0; i < M; i++) begin
      logic jn, al, ad, fs, fe;
      jn = do_join && mt_oh[i];                   // a waiter joins entry i
      al = (do_alloc || do_pfalloc) && fr_oh[i];  // entry i is allocated
      ad = do_alloc && fr_oh[i];                  // with a first waiter
      fs = fill_go && (fi == MSHR_W'(i));
      fe = fl_end && rb_last && (fi == MSHR_W'(i));
      m_noinst_n[i] = m_noinst[i];
      if (s1_st && mt_oh[i]) m_noinst_n[i] = 1'b1;
      if (al) m_noinst_n[i] = 1'b0;
      if (inval_i) m_noinst_n[i] = 1'b1;
      m_v_n[i] = (m_v[i] || al) && !fe;
      m_line_n[i] = al ? s1.addr[31:6] : m_line[i];
      m_ctx_n[i] = al ? GCTX_W'(s1.ctx) : m_ctx[i];
      m_started_n[i] = (m_started[i] && !al) || fs;
      for (int c = 0; c < NG_CTX; c++) begin
        logic sc;
        sc = (s1.ctx == GCTX_W'(c));
        m_dm_n[i][c] = ((m_dm[i][c] || (jn && sc)) && !al) || (ad && sc);
      end
      for (int k = 0; k < NW; k++) begin
        logic wj, wa;
        wj = jn && wf_oh[k];
        wa = ad && (k == 0);
        w_v_n[i][k] = (((w_v[i][k] || wj) && !al) || wa) && !fe;
        w_rid_n[i][k] = (wj || wa) ? s1_rid : w_rid[i][k];
        w_tag_n[i][k] = (wj || wa) ? s1.tag : w_tag[i][k];
        w_ctx_n[i][k] = (wj || wa) ? GCTX_W'(s1.ctx) : w_ctx[i][k];
        w_beat_n[i][k] = (wj || wa) ? s1.addr[5:4] : w_beat[i][k];
      end
    end
  end

  // ---- response FIFO port
  gmt_pkg::l1_rsp_t rsp_in;
  logic [REQ_W-1:0] rsp_in_rid;
  logic             rsp_push;
  always_comb begin
    rsp_push = s2_v | push_f;
    rsp_in.ctx  = s2_v ? s2_ctx : GCTX_W'(w_ctx[fi][fw_i]);
    rsp_in.tag  = s2_v ? s2_tag : w_tag[fi][fw_i];
    rsp_in.data = s2_v ? s2_data : rb_data;
    rsp_in_rid  = s2_v ? s2_rid : w_rid[fi][fw_i];
  end
  assign rsp_valid_o = (rf_n != 4'd0);
  assign rsp_o = rf[rf_h];
  assign rsp_rid_o = rf_rid[rf_h];

  // ---- AXI AR
  assign ar_valid_o = (o_nar != '0);
  assign ar_addr_o = {m_line[ord[o_a]], 6'd0};

  // ---- status
  always_comb begin
    for (int c = 0; c < NG_CTX; c++) begin
      dm_o[c] = '0;
      for (int i = 0; i < M; i++) dm_o[c] = dm_o[c] + (MSHR_W+1)'(m_v[i] && m_dm[i][c]);
      hit_o[c] = do_hit && !s1_retry && (s1.ctx == GCTX_W'(c));
      miss_o[c] = s1_dem && !s1_hit && !s1_retry && (s1.ctx == GCTX_W'(c));
      err_o[c] = 1'b0;
      if (rb_v && rb_err && fl_end) begin
        for (int k = 0; k < NW; k++) begin
          if (w_v[fi][k] && w_ctx[fi][k] == GCTX_W'(c)) err_o[c] = 1'b1;
        end
      end
    end
  end
  logic [RQ-1:0][GCTX_W-1:0] rq_ctx;
  for (genvar i = 0; i < RQ; i++) begin : g_rq
    gmt_pkg::l1_req_t e;
    assign e = rq[i];
    assign rq_ctx[i] = GCTX_W'(e.ctx);
  end
  always_comb begin
    for (int c = 0; c < NG_CTX; c++) begin
      rd_busy_o[c] = s1_rd && (s1.ctx == GCTX_W'(c));
      for (int i = 0; i < RQ; i++) begin
        if (3'(i) < rq_n && rq_ctx[2'(rq_h + 2'(i))] == GCTX_W'(c)) rd_busy_o[c] = 1'b1;
      end
    end
  end
  assign fill_o = fl_end && rb_last;
  assign fill_ctx_o = GCTX_W'(m_ctx[fi]);
  assign a_o1_o = (do_alloc | do_pfalloc) && look_pend_i;
  assign a_o2_o = install && m_noinst[fi];
  assign a_o3_o = do_join && m_noinst[mm_i];

  logic [15:0] st_mask16;
  logic [127:0] st_data128;
  always_comb begin
    st_mask16 = 16'(s1.be) << {s1.addr[3:2], 2'b00};
    st_data128 = {4{s1.wdata}};
  end

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      s1_v <= 1'b0;
      s1_retry <= 1'b0;
      s2_v <= 1'b0;
      s2_st_v <= 1'b0;
      st_cool <= 2'd0;
      st_run <= 2'd0;
      rq_h <= '0;
      rq_t <= '0;
      rq_n <= '0;
      rq_turn <= 1'b0;
      rf_h <= '0;
      rf_t <= '0;
      rf_n <= '0;
      rb_v <= 1'b0;
      fl_beat <= '0;
      fl_ph <= 1'b0;
      fl_bad <= 1'b0;
      fl_wm <= '0;
      fl_way <= '0;
      m_v <= '0;
      w_v <= '0;
      o_w <= '0;
      o_a <= '0;
      o_r <= '0;
      o_nar <= '0;
      valid <= '0;
      plru <= '0;
    end else begin
      // grant to S1
      s1_v <= any_g;
      s1_retry <= sel_rt;
      if (sel_st) s1 <= st_req_i;
      else if (sel_rt) s1 <= rq_head;
      else if (sel_rd) s1 <= rd_req_i;
      if (sel_rt) s1_rid <= rq_rid[rq_h];
      else if (sel_rd) s1_rid <= rd_rid_i;
      if (sel_st) st_cool <= 2'd2;
      else if (st_cool != 2'd0) st_cool <= st_cool - 2'd1;
      if (sel_st) st_run <= (st_run == 2'd3) ? 2'd3 : st_run + 2'd1;
      else if (any_g || !st_valid_i) st_run <= 2'd0;
      if (any_g) rq_turn <= !rq_turn;

      // S1 outcomes
      s2_v <= do_hit;
      if (do_hit) begin
        s2_rid <= s1_rid;
        s2_ctx <= s1.ctx;
        s2_tag <= s1.tag;
        s2_data <= data_q[s1_way];
      end
      valid <= valid_n;   // every valid and PLRU update is in valid_n and plru_n, above
      plru <= plru_n;
      s2_st_v <= s1_st && s1_hit;
      s2_st_way <= s1_way;
      s2_st_set <= s1_set;
      s2_st_beat <= s1.addr[5:4];
      s2_st_data <= st_data128;
      s2_st_mask <= st_mask16;

      // retry queue
      if (do_retry) begin
        rq[rq_t] <= s1;
        rq_rid[rq_t] <= s1_rid;
        rq_t <= rq_t + 2'd1;
      end
      if (sel_rt) rq_h <= rq_h + 2'd1;
      rq_n <= rq_n + 3'(do_retry) - 3'(sel_rt);

      // MSHRs: every entry and waiter update is in the *_n signals, above
      m_v <= m_v_n;
      m_noinst <= m_noinst_n;
      m_started <= m_started_n;
      m_line <= m_line_n;
      m_ctx <= m_ctx_n;
      m_dm <= m_dm_n;
      w_v <= w_v_n;
      w_rid <= w_rid_n;
      w_tag <= w_tag_n;
      w_ctx <= w_ctx_n;
      w_beat <= w_beat_n;
      if (do_alloc || do_pfalloc) begin
        ord[o_w] <= fr_i;
        o_w <= oinc(o_w);
      end
      if (ar_valid_o && ar_ready_i) o_a <= oinc(o_a);
      o_nar <= o_nar + (MSHR_W+1)'(do_alloc || do_pfalloc) - (MSHR_W+1)'(ar_valid_o && ar_ready_i);

      // fill
      if (r_valid_i && r_ready_o) begin
        rb_v <= 1'b1;
        rb_data <= r_data_i;
        rb_last <= r_last_i;
        rb_err <= r_err_i;
      end
      if (fill_go) begin
        fl_ph <= 1'b1;
        if (rb_err) fl_bad <= 1'b1;
        for (int k = 0; k < NW; k++) fl_wm[k] <= w_v[fi][k] && (w_beat[fi][k] == fl_beat);
        if (fl_beat == 2'd0) fl_way <= vic;
      end
      if (push_f) fl_wm[fw_i] <= 1'b0;
      if (fl_end) begin
        rb_v <= 1'b0;
        fl_ph <= 1'b0;
        fl_beat <= fl_beat + 2'd1;
        if (rb_last) begin
          fl_beat <= 2'd0;
          fl_bad <= 1'b0;
          o_r <= oinc(o_r);
        end
      end

      // response FIFO
      if (rsp_push) begin
        rf[rf_t] <= rsp_in;
        rf_rid[rf_t] <= rsp_in_rid;
        rf_t <= rf_t + 3'd1;
      end
      if (rsp_pop_i) rf_h <= rf_h + 3'd1;
      rf_n <= rf_n + 4'(rsp_push) - 4'(rsp_pop_i);
    end
  end
endmodule
