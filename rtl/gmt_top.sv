// GenDP-MT top level (spec 3.1, 10.1).
import gmt_pkg::*;
module gmt_top (
  input  logic                clk_i,
  input  logic                rst_ni,
  // AXI4-Lite CSR slave
  input  logic [11:0]         s_axil_awaddr,
  input  logic                s_axil_awvalid,
  output logic                s_axil_awready,
  input  logic [31:0]         s_axil_wdata,
  input  logic                s_axil_wvalid,
  output logic                s_axil_wready,
  output logic [1:0]          s_axil_bresp,
  output logic                s_axil_bvalid,
  input  logic                s_axil_bready,
  input  logic [11:0]         s_axil_araddr,
  input  logic                s_axil_arvalid,
  output logic                s_axil_arready,
  output logic [31:0]         s_axil_rdata,
  output logic [1:0]          s_axil_rresp,
  output logic                s_axil_rvalid,
  input  logic                s_axil_rready,
  // AXI4 master to L2
  output logic [AXI_ID_W-1:0] m_axi_awid,
  output logic [31:0]         m_axi_awaddr,
  output logic [7:0]          m_axi_awlen,
  output logic [2:0]          m_axi_awsize,
  output logic [1:0]          m_axi_awburst,
  output logic [3:0]          m_axi_awcache,
  output logic [2:0]          m_axi_awprot,
  output logic                m_axi_awvalid,
  input  logic                m_axi_awready,
  output logic [127:0]        m_axi_wdata,
  output logic [15:0]         m_axi_wstrb,
  output logic                m_axi_wlast,
  output logic                m_axi_wvalid,
  input  logic                m_axi_wready,
  input  logic [AXI_ID_W-1:0] m_axi_bid,
  input  logic [1:0]          m_axi_bresp,
  input  logic                m_axi_bvalid,
  output logic                m_axi_bready,
  output logic [AXI_ID_W-1:0] m_axi_arid,
  output logic [31:0]         m_axi_araddr,
  output logic [7:0]          m_axi_arlen,
  output logic [2:0]          m_axi_arsize,
  output logic [1:0]          m_axi_arburst,
  output logic [3:0]          m_axi_arcache,
  output logic [2:0]          m_axi_arprot,
  output logic                m_axi_arvalid,
  input  logic                m_axi_arready,
  input  logic [AXI_ID_W-1:0] m_axi_rid,
  input  logic [127:0]        m_axi_rdata,
  input  logic [1:0]          m_axi_rresp,
  input  logic                m_axi_rlast,
  input  logic                m_axi_rvalid,
  output logic                m_axi_rready,
  output logic                irq_o,
  // observability for the testbench assertions
  output logic [7:0]          dbg_assert_o,
  output logic [7:0]          dbg_swlat_o
);
  function automatic gmt_pkg::gctx_t gctx(input int s, input gmt_pkg::ctx_t c);  // slice s, context c
    gctx = GCTX_W'(s * N_CTX + int'(c));
  endfunction
  function automatic gmt_pkg::ctx_t lctx(input gmt_pkg::gctx_t g);   // the context within its slice
    lctx = CTX_W'(int'(g) % N_CTX);
  endfunction

  // ---- reset tree: synchronous, registered, SOFT_RESET waits for AXI to go quiet
  logic soft_reset, soft_hold, axi_quiet, rst_b, rst_q1, rst_core;
  always_ff @(posedge clk_i) rst_b <= rst_ni;
  always_ff @(posedge clk_i) begin
    if (!rst_b) begin
      soft_hold <= 1'b0;
      rst_q1 <= 1'b0;
      rst_core <= 1'b0;
    end else begin
      if (soft_reset) soft_hold <= 1'b1;
      else if (soft_hold && axi_quiet) soft_hold <= 1'b0;
      rst_q1 <= !(soft_reset || soft_hold);
      rst_core <= rst_q1;
    end
  end

`ifdef GMT_ASSERT
  // Assertions are gated by this reset. With random initial state it could start high for the
  // cycles before rst_ni reaches it, and they would fire on state nobody has reset yet.
  initial begin
    rst_b = 1'b0;
    rst_q1 = 1'b0;
    rst_core = 1'b0;
  end
`endif

  // ---- CSR
  logic enable, task_valid, task_pop, busy, irq_c, split, mode_chg;
  logic [31:0] quantum, sw_thresh, watchdog, task_addr;
  logic [NG_CTX-1:0] abort, irq_done, irq_fault;
  logic [NG_CTX-1:0][3:0] state, fcode;
  logic [NG_CTX-1:0][31:0] ac_pc, desc_addr;
  logic [NG_CTX-1:0][63:0] p_run;
  logic [NG_CTX-1:0][31:0] p_stall, p_switch, p_bund, p_rd, p_wr, p_hit, p_miss;
  gmt_csr u_csr (
    .clk_i, .rst_ni(rst_b), .s_awaddr_i(s_axil_awaddr), .s_awvalid_i(s_axil_awvalid),
    .s_awready_o(s_axil_awready), .s_wdata_i(s_axil_wdata), .s_wvalid_i(s_axil_wvalid),
    .s_wready_o(s_axil_wready), .s_bresp_o(s_axil_bresp), .s_bvalid_o(s_axil_bvalid),
    .s_bready_i(s_axil_bready), .s_araddr_i(s_axil_araddr), .s_arvalid_i(s_axil_arvalid),
    .s_arready_o(s_axil_arready), .s_rdata_o(s_axil_rdata), .s_rresp_o(s_axil_rresp),
    .s_rvalid_o(s_axil_rvalid), .s_rready_i(s_axil_rready), .enable_o(enable),
    .soft_reset_o(soft_reset), .split_o(split), .mode_chg_o(mode_chg), .quantum_o(quantum),
    .sw_thresh_o(sw_thresh), .watchdog_o(watchdog),
    .task_valid_o(task_valid), .task_addr_o(task_addr), .task_pop_i(task_pop), .abort_o(abort),
    .irq_o(irq_c), .busy_i(busy), .state_i(state), .pc_i(ac_pc), .desc_i(desc_addr),
    .fault_i(fcode), .perf_run_i(p_run), .perf_stall_i(p_stall), .perf_switch_i(p_switch),
    .perf_bundles_i(p_bund), .perf_l2rd_i(p_rd), .perf_l2wr_i(p_wr), .perf_hit_i(p_hit),
    .perf_miss_i(p_miss), .irq_done_i(irq_done), .irq_fault_i(irq_fault));
  assign irq_o = irq_c;

  // ---- loader
  logic bind_req, ld_busy, ld_done, ld_nostatus, inval, st_req, st_done;
  gmt_pkg::gctx_t bind_ctx, ld_ctx;
  logic [31:0] bind_addr, st_addr;
  logic [3:0] ld_fault;
  logic [255:0] st_data;
  logic [NG_CTX-1:0] ctx_clear, ctx_cancel, irq_on_done;
  logic [NG_CTX-1:0][6:0][31:0] args;
  logic [NG_CTX-1:0][31:0] mem_base, mem_size, status_addr;
  logic [NG_CTX-1:0][15:0] spm_base, spm_size, loop_base, loop_size;
  logic [NG_CTX-1:0][L1_WAYS-1:0] waymask;
  logic [NG_CTX-1:0][9:0] kmode;
  logic [NG_CTX-1:0] ld_ac_we, ld_ctrl_we, ld_comp_we, ld_lut_we;
  logic [LD_A_W-1:0] ld_addr;
  logic [127:0] ld_data;

  logic [N_RDC-1:0] ar_v, ar_r, r_v, r_r;
  logic [N_RDC-1:0][31:0] ar_a;
  logic [N_RDC-1:0][7:0] ar_l;
  logic [127:0] r_d;
  logic r_last, r_err;
  logic [1:0] aw_v, aw_r, w_v, w_r, w_l, b_v;
  logic [1:0][31:0] aw_a;
  logic [1:0][7:0] aw_l;
  logic [1:0][127:0] w_d;
  logic [1:0][15:0] w_s;
  logic b_err;

  gmt_loader u_loader (
    .clk_i, .rst_ni(rst_core), .bind_req_i(bind_req), .bind_ctx_i(bind_ctx), .bind_addr_i(bind_addr),
    .flush_i(mode_chg),
    .busy_o(ld_busy), .done_o(ld_done), .done_ctx_o(ld_ctx), .done_fault_o(ld_fault),
    .done_nostatus_o(ld_nostatus), .inval_o(inval), .ctx_clear_o(ctx_clear), .st_req_i(st_req),
    .st_addr_i(st_addr), .st_data_i(st_data), .st_done_o(st_done), .desc_addr_o(desc_addr),
    .args_o(args), .mem_base_o(mem_base), .mem_size_o(mem_size), .spm_base_o(spm_base),
    .spm_size_o(spm_size), .loop_base_o(loop_base), .loop_size_o(loop_size), .waymask_o(waymask),
    .status_addr_o(status_addr), .irq_on_done_o(irq_on_done), .kmode_o(kmode),
    .ld_ac_we_o(ld_ac_we), .ld_ctrl_we_o(ld_ctrl_we), .ld_comp_we_o(ld_comp_we),
    .ld_lut_we_o(ld_lut_we), .ld_addr_o(ld_addr), .ld_data_o(ld_data),
    .ar_valid_o(ar_v[N_BANK]), .ar_addr_o(ar_a[N_BANK]), .ar_len_o(ar_l[N_BANK]),
    .ar_ready_i(ar_r[N_BANK]), .r_valid_i(r_v[N_BANK]), .r_data_i(r_d), .r_last_i(r_last),
    .r_err_i(r_err), .r_ready_o(r_r[N_BANK]), .aw_valid_o(aw_v[1]), .aw_addr_o(aw_a[1]),
    .aw_len_o(aw_l[1]), .aw_ready_i(aw_r[1]), .w_valid_o(w_v[1]), .w_data_o(w_d[1]),
    .w_strb_o(w_s[1]), .w_last_o(w_l[1]), .w_ready_i(w_r[1]), .b_valid_i(b_v[1]));

  // ---- scheduler
  logic [N_SLICE-1:0] freeze, freeze_t, pipe_empty, issued, ac_issued, ac_halt, ac_yield, moved;
  gmt_pkg::ctx_t [N_SLICE-1:0] cur, cur_t;
  logic [N_SLICE-1:0][PE_W:0] bundles;
  logic [N_SLICE-1:0] pe_fault, ac_fault, any_fault;
  logic [N_SLICE-1:0][3:0] pe_fcode, ac_fcode, any_code;
  logic [N_SLICE-1:0][15:0] pe_fpc, ac_fpc, any_pc;
  logic [NG_CTX-1:0][31:0] res0, res1, resc;
  logic [NG_CTX-1:0][2:0] fp;
  logic [NG_CTX-1:0] drain, dm_any, rd_busy, wcb_busy, ts_idle, axi_err;
  logic [NG_CTX-1:0][BANK_C_W-1:0] l1_hit, l1_miss, l1_fill;
  logic wr_bytes_v;
  gmt_pkg::gctx_t wr_bytes_ctx;
  logic [6:0] wr_bytes;
  logic [N_SLICE-1:0] sw_done;
  logic [N_SLICE-1:0][7:0] sw_lat;

  // per slice, per context: what the slices' AC, stream engines, and array report. Global context
  // gctx(s, c) = s * N_CTX + c, so [N_SLICE][N_CTX] and [NG_CTX] have the same bits.
  logic [N_SLICE-1:0][N_CTX-1:0][31:0] s_res0, s_res1, s_resc, s_pc;
  logic [N_SLICE-1:0][N_CTX-1:0][2:0] s_fp;
  logic [N_SLICE-1:0][N_CTX-1:0] s_ts_idle;
  assign res0 = s_res0;
  assign res1 = s_res1;
  assign resc = s_resc;
  assign ac_pc = s_pc;
  assign fp = s_fp;
  assign ts_idle = s_ts_idle;

  always_comb begin
    for (int s = 0; s < N_SLICE; s++) begin
      any_fault[s] = ac_fault[s] | pe_fault[s];
      any_code[s] = ac_fault[s] ? ac_fcode[s] : pe_fcode[s];
      any_pc[s] = ac_fault[s] ? ac_fpc[s] : pe_fpc[s];
    end
  end

  gmt_sched u_sched (
    .clk_i, .rst_ni(rst_core), .enable_i(enable), .split_i(split), .quantum_i(quantum),
    .sw_thresh_i(sw_thresh),
    .watchdog_i(watchdog), .task_valid_i(task_valid), .task_addr_i(task_addr), .task_pop_o(task_pop),
    .abort_i(abort), .state_o(state), .fault_code_o(fcode), .irq_done_o(irq_done),
    .irq_fault_o(irq_fault), .busy_o(busy), .perf_run_o(p_run), .perf_stall_o(p_stall),
    .perf_switch_o(p_switch), .perf_bundles_o(p_bund), .perf_l2rd_o(p_rd), .perf_l2wr_o(p_wr),
    .perf_hit_o(p_hit), .perf_miss_o(p_miss), .bind_req_o(bind_req), .bind_ctx_o(bind_ctx),
    .bind_addr_o(bind_addr), .ld_busy_i(ld_busy), .ld_done_i(ld_done), .ld_ctx_i(ld_ctx),
    .ld_fault_i(ld_fault), .ld_nostatus_i(ld_nostatus), .st_req_o(st_req), .st_addr_o(st_addr),
    .st_data_o(st_data), .st_done_i(st_done), .status_addr_i(status_addr),
    .irq_on_done_i(irq_on_done), .freeze_o(freeze), .cur_ctx_o(cur), .issued_i(issued),
    .bundles_i(bundles), .pipe_empty_i(pipe_empty), .ac_issued_i(ac_issued), .ac_halt_i(ac_halt),
    .ac_yield_i(ac_yield), .moved_i(moved), .fault_v_i(any_fault), .fault_code_i(any_code),
    .fault_pc_i(any_pc), .result0_i(res0), .result1_i(res1), .result_code_i(resc), .fp_i(fp),
    .ctx_cancel_o(ctx_cancel), .drain_o(drain), .dm_any_i(dm_any), .rd_busy_i(rd_busy), .wcb_busy_i(wcb_busy),
    .ts_idle_i(ts_idle), .axi_err_i(axi_err), .l1_hit_i(l1_hit), .l1_miss_i(l1_miss),
    .l1_fill_i(l1_fill), .wr_bytes_v_i(wr_bytes_v), .wr_bytes_ctx_i(wr_bytes_ctx),
    .wr_bytes_i(wr_bytes), .sw_done_o(sw_done), .sw_lat_o(sw_lat));

  // ---- per-slice views of the per-context state. A slice's PEs work for slice 0's contexts when
  // the slices are joined; its AC, stream engines, and loop FIFO always work for its own.
  logic [N_SLICE-1:0][N_CTX-1:0] pe_clear, pe_cancel, pe_ctrl_we, pe_comp_we, pe_lut_we;
  logic [N_SLICE-1:0][N_CTX-1:0][9:0] pe_kmode;
  logic [N_SLICE-1:0][N_CTX-1:0][15:0] pe_spm_base, pe_spm_size;
  logic [N_SLICE-1:0][N_CTX-1:0][31:0] pe_mem_base, pe_mem_size;
  for (genvar s = 0; s < N_SLICE; s++) begin : g_pev
    localparam int B = (s == 0) ? 0 : s * N_CTX;   // this slice's contexts: [B +: N_CTX]
    assign pe_clear[s]    = split ? ctx_clear[B +: N_CTX]  : ctx_clear[0 +: N_CTX];
    assign pe_cancel[s]   = split ? ctx_cancel[B +: N_CTX] : ctx_cancel[0 +: N_CTX];
    assign pe_ctrl_we[s]  = split ? ld_ctrl_we[B +: N_CTX] : ld_ctrl_we[0 +: N_CTX];
    assign pe_comp_we[s]  = split ? ld_comp_we[B +: N_CTX] : ld_comp_we[0 +: N_CTX];
    assign pe_lut_we[s]   = split ? ld_lut_we[B +: N_CTX]  : ld_lut_we[0 +: N_CTX];
    assign pe_kmode[s]    = split ? kmode[B +: N_CTX]      : kmode[0 +: N_CTX];
    assign pe_spm_base[s] = split ? spm_base[B +: N_CTX]   : spm_base[0 +: N_CTX];
    assign pe_spm_size[s] = split ? spm_size[B +: N_CTX]   : spm_size[0 +: N_CTX];
    assign pe_mem_base[s] = split ? mem_base[B +: N_CTX]   : mem_base[0 +: N_CTX];
    assign pe_mem_size[s] = split ? mem_size[B +: N_CTX]   : mem_size[0 +: N_CTX];
  end

  // ---- PE array
  logic [N_SLICE-1:0] head_credit, head_push, tail_valid, tail_pop;
  logic [N_SLICE-1:0][31:0] head_data, tail_data;
  logic [N_SLICE-1:0] pe_start;
  gmt_pkg::ctx_t [N_SLICE-1:0] pe_start_ctx;
  logic [N_SLICE-1:0][15:0] pe_start_pc;
  logic [N_SLICE-1:0][N_CTX-1:0] all_halted, all_idle;

  logic [N_BANK-1:0] g_req_v, g_req_r, g_rsp_v;
  logic [N_BANK-1:0][L1_REQ_W-1:0] g_req;
  logic [N_BANK-1:0][L1_RSP_W-1:0] g_rsp;

  gmt_pe_array u_array (
    .clk_i, .rst_ni(rst_core), .split_i(split), .freeze_i(freeze), .cur_ctx_i(cur),
    .freeze_o(freeze_t), .cur_ctx_o(cur_t), .ctx_clear_i(pe_clear), .ctx_cancel_i(pe_cancel),
    .kmode_i(pe_kmode), .spm_base_i(pe_spm_base), .spm_size_i(pe_spm_size),
    .mem_base_i(pe_mem_base), .mem_size_i(pe_mem_size),
    .ld_ctrl_we_i(pe_ctrl_we), .ld_comp_we_i(pe_comp_we), .ld_lut_we_i(pe_lut_we),
    .ld_addr_i(ld_addr), .ld_data_i(ld_data), .start_i(pe_start), .start_ctx_i(pe_start_ctx),
    .start_pc_i(pe_start_pc), .head_credit_o(head_credit), .head_push_i(head_push),
    .head_data_i(head_data), .tail_valid_o(tail_valid), .tail_data_o(tail_data),
    .tail_pop_i(tail_pop), .req_valid_o(g_req_v), .req_o(g_req), .req_ready_i(g_req_r),
    .rsp_valid_i(g_rsp_v), .rsp_i(g_rsp), .issued_o(issued), .bundles_o(bundles),
    .pipe_empty_o(pipe_empty), .all_halted_o(all_halted), .all_idle_o(all_idle), .fp_o(s_fp),
    .fault_o(pe_fault), .fault_code_o(pe_fcode), .fault_pc_o(pe_fpc));

  // ---- L1 requesters: group ports, then per slice HS (with the AC) and TS
  logic [N_REQ-1:0] l1_req_v, l1_req_r, l1_rsp_v;
  logic [N_REQ-1:0][L1_REQ_W-1:0] l1_req;
  // requests after the slices (gmt_l1_inq), and what the slices hold per context
  logic [N_REQ-1:0] l1q_v, l1q_r;
  logic [N_REQ-1:0][L1_REQ_W-1:0] l1q;
  logic [NG_CTX-1:0] inq_rd, inq_st, l1_rd_busy, l1_wcb_busy;
  logic [N_REQ-1:0][L1_RSP_W-1:0] l1_rsp;
  logic [N_SLICE-1:0] hs_req_v, ts_req_v;
  logic [N_SLICE-1:0][L1_REQ_W-1:0] hs_req_g, ts_req_g;
  logic [N_SLICE-1:0][N_CTX-1:0][1:0] linkcfg;   // each slice's AC: loop FIFO routing per context

  // ---- per slice: loop FIFO, head and tail routing, stream engines, AC
  for (genvar s = 0; s < N_SLICE; s++) begin : g_sl
    localparam int RH = N_BANK + 2 * s;   // this slice's HS requester; RH + 1 is its TS

    logic ac_head_push, ac_tail_pop, h_valid, t_pop;
    logic [31:0] ac_head_data, h_data;
    logic head_loop, tail_loop;
    assign head_loop = linkcfg[s][cur_t[s]][0];
    assign tail_loop = linkcfg[s][cur_t[s]][1];

    // loop FIFO routing (spec 7.3)
    logic lp_in_v, lp_in_r, lp_out_v, lp_out_pop, ac_lp_in_v, ac_lp_pop;
    logic [31:0] lp_in_d, lp_out_d, ac_lp_in_d;
    logic auto_head, auto_tail;
    assign auto_head = !freeze_t[s] && head_loop && lp_out_v && head_credit[s];
    assign auto_tail = !freeze_t[s] && tail_loop && tail_valid[s] && lp_in_r;
    assign lp_in_v = auto_tail | ac_lp_in_v;
    assign lp_in_d = auto_tail ? tail_data[s] : ac_lp_in_d;
    assign lp_out_pop = auto_head | ac_lp_pop;
    gmt_loop_fifo u_loop (
      .clk_i, .rst_ni(rst_core), .cur_ctx_i(cur_t[s]), .ctx_clear_i(ctx_clear[s * N_CTX +: N_CTX]), .base_i(loop_base[s * N_CTX +: N_CTX]),
      .size_i(loop_size[s * N_CTX +: N_CTX]), .in_valid_i(lp_in_v), .in_ready_o(lp_in_r), .in_data_i(lp_in_d),
      .out_valid_o(lp_out_v), .out_data_o(lp_out_d), .out_pop_i(lp_out_pop));

    // head and tail muxes
    logic h_take_ready;
    assign h_take_ready = head_credit[s] && !head_loop && !ac_head_push;
    assign head_push[s] = ac_head_push | (h_valid && h_take_ready) | auto_head;
    assign head_data[s] = ac_head_push ? ac_head_data : (auto_head ? lp_out_d : h_data);
    assign tail_pop[s] = ac_tail_pop | t_pop | auto_tail;

    // stream engines
    logic hs_push, hs_hdr, hs_full, ts_push, ts_full;
    logic [31:0] hs_hdrw, hs_addr, hs_cnt, ts_addr, ts_cnt, ts_skip;
    logic m_valid, m_ready;
    gmt_pkg::l1_req_t m_req, hs_req, ts_req, hs_q, ts_q;
    logic [N_CTX-1:0] hs_idle;
    gmt_pkg::l1_rsp_t hs_rsp;
    assign hs_rsp = l1_rsp[RH];
    logic hs_is_ac;
    assign hs_is_ac = hs_rsp.tag[4];
    gmt_pkg::ctx_t hs_rsp_c;
    assign hs_rsp_c = lctx(hs_rsp.ctx);
    // requests leave with this slice's global context
    always_comb begin
      hs_q = hs_req;
      hs_q.ctx = gctx(s, lctx(hs_req.ctx));
      ts_q = ts_req;
      ts_q.ctx = gctx(s, lctx(ts_req.ctx));
    end
    assign hs_req_g[s] = hs_q;
    assign ts_req_g[s] = ts_q;

    gmt_hs_ts u_hs_ts (
      .clk_i, .rst_ni(rst_core), .cur_ctx_i(cur_t[s]), .freeze_i(freeze_t[s]), .ctx_clear_i(ctx_clear[s * N_CTX +: N_CTX]),
      .ctx_cancel_i(ctx_cancel[s * N_CTX +: N_CTX]), .hs_push_i(hs_push), .hs_hdr_i(hs_hdr), .hs_hdrw_i(hs_hdrw),
      .hs_addr_i(hs_addr), .hs_cnt_i(hs_cnt), .hs_full_o(hs_full), .ts_push_i(ts_push),
      .ts_addr_i(ts_addr), .ts_cnt_i(ts_cnt), .ts_skip_i(ts_skip), .ts_full_o(ts_full),
      .hs_idle_o(hs_idle), .ts_idle_o(s_ts_idle[s]), .h_valid_o(h_valid), .h_data_o(h_data),
      .h_ready_i(h_take_ready), .t_valid_i(tail_valid[s] && !tail_loop), .t_data_i(tail_data[s]),
      .t_pop_o(t_pop), .moved_o(moved[s]), .ac_valid_i(m_valid), .ac_req_i(m_req), .ac_ready_o(m_ready),
      .hs_req_valid_o(hs_req_v[s]), .hs_req_o(hs_req), .hs_req_ready_i(l1_req_r[RH]),
      .hs_rsp_valid_i(l1_rsp_v[RH] && !hs_is_ac), .hs_rsp_ctx_i(hs_rsp_c),
      .hs_rsp_slot_i(hs_rsp.tag[2:0]), .hs_rsp_data_i(hs_rsp.data), .ts_req_valid_o(ts_req_v[s]),
      .ts_req_o(ts_req), .ts_req_ready_i(l1_req_r[RH + 1]));

    gmt_ac u_ac (
      .clk_i, .rst_ni(rst_core), .split_i(split), .cur_ctx_i(cur_t[s]), .freeze_i(freeze_t[s]),
      .ctx_clear_i(ctx_clear[s * N_CTX +: N_CTX]), .ld_we_i(ld_ac_we[s * N_CTX +: N_CTX]), .ld_addr_i(ld_addr[AC_CTRL_A_W-1:0]),
      .ld_data_i(ld_data[63:0]), .args_i(args[s * N_CTX +: N_CTX]),
      .mem_base_i(mem_base[s * N_CTX +: N_CTX]), .mem_size_i(mem_size[s * N_CTX +: N_CTX]), .head_credit_i(head_credit[s]),
      .head_push_o(ac_head_push), .head_data_o(ac_head_data), .tail_valid_i(tail_valid[s]),
      .tail_data_i(tail_data[s]), .tail_pop_o(ac_tail_pop), .linkcfg_o(linkcfg[s]),
      .loop_out_valid_i(lp_out_v), .loop_out_data_i(lp_out_d), .loop_out_pop_o(ac_lp_pop),
      .loop_in_ready_i(lp_in_r && !auto_tail), .loop_in_valid_o(ac_lp_in_v), .loop_in_data_o(ac_lp_in_d),
      .hs_push_o(hs_push), .hs_hdr_o(hs_hdr), .hs_hdrw_o(hs_hdrw), .hs_addr_o(hs_addr),
      .hs_cnt_o(hs_cnt), .hs_full_i(hs_full), .ts_push_o(ts_push), .ts_addr_o(ts_addr),
      .ts_cnt_o(ts_cnt), .ts_skip_o(ts_skip), .ts_full_i(ts_full), .hs_idle_i(hs_idle),
      .ts_idle_i(s_ts_idle[s]), .m_valid_o(m_valid), .m_req_o(m_req), .m_ready_i(m_ready),
      .m_rsp_valid_i(l1_rsp_v[RH] && hs_is_ac), .m_rsp_ctx_i(hs_rsp_c),
      .m_rsp_data_i(hs_rsp.data), .pe_start_o(pe_start[s]), .pe_start_ctx_o(pe_start_ctx[s]),
      .pe_start_pc_o(pe_start_pc[s]), .all_halted_i(all_halted[s]), .all_idle_i(all_idle[s]),
      .l1_inq_st_i(inq_st[s * N_CTX +: N_CTX]), .fp_i(s_fp[s]),
      .issued_o(ac_issued[s]), .yield_o(ac_yield[s]), .halt_o(ac_halt[s]), .fault_o(ac_fault[s]),
      .fault_code_o(ac_fcode[s]), .fault_pc_o(ac_fpc[s]), .pc_o(s_pc[s]), .result0_o(s_res0[s]),
      .result1_o(s_res1[s]), .result_code_o(s_resc[s]));
  end

  // ---- L1
  always_comb begin
    for (int g = 0; g < N_BANK; g++) begin
      l1_req[g] = g_req[g];
      l1_req_v[g] = g_req_v[g];
    end
    for (int s = 0; s < N_SLICE; s++) begin
      l1_req[N_BANK + 2 * s] = hs_req_g[s];
      l1_req_v[N_BANK + 2 * s] = hs_req_v[s];
      l1_req[N_BANK + 2 * s + 1] = ts_req_g[s];
      l1_req_v[N_BANK + 2 * s + 1] = ts_req_v[s];
    end
  end
  assign g_req_r = l1_req_r[N_BANK-1:0];
  assign g_rsp_v = l1_rsp_v[N_BANK-1:0];
  always_comb for (int g = 0; g < N_BANK; g++) g_rsp[g] = l1_rsp[g];

  // A register slice per requester breaks the loop from a requester's valid through L1 arbitration
  // back to its ready. Requests in a slice count as L1 reads and stores in progress.
  gmt_l1_inq u_l1_inq (
    .clk_i, .rst_ni(rst_core), .s_valid_i(l1_req_v), .s_req_i(l1_req), .s_ready_o(l1_req_r),
    .m_valid_o(l1q_v), .m_req_o(l1q), .m_ready_i(l1q_r), .rd_o(inq_rd), .st_o(inq_st));
  assign rd_busy  = l1_rd_busy | inq_rd;
  assign wcb_busy = l1_wcb_busy | inq_st;

  logic [2:0] l1_assert;
  gmt_l1 u_l1 (
    .clk_i, .rst_ni(rst_core), .req_valid_i(l1q_v), .req_i(l1q), .req_ready_o(l1q_r),
    .rsp_valid_o(l1_rsp_v), .rsp_o(l1_rsp), .waymask_i(waymask), .inval_i(inval), .drain_i(drain),
    .dm_any_o(dm_any), .rd_busy_o(l1_rd_busy), .wcb_busy_o(l1_wcb_busy), .err_o(axi_err),
    .hit_o(l1_hit), .miss_o(l1_miss),
    .fill_o(l1_fill), .wr_bytes_v_o(wr_bytes_v), .wr_bytes_ctx_o(wr_bytes_ctx), .wr_bytes_o(wr_bytes),
    .assert_o(l1_assert), .ar_valid_o(ar_v[N_BANK-1:0]), .ar_addr_o(ar_a[N_BANK-1:0]),
    .ar_ready_i(ar_r[N_BANK-1:0]), .r_valid_i(r_v[N_BANK-1:0]), .r_data_i(r_d), .r_last_i(r_last),
    .r_err_i(r_err), .r_ready_o(r_r[N_BANK-1:0]), .aw_valid_o(aw_v[0]), .aw_addr_o(aw_a[0]),
    .aw_ready_i(aw_r[0]), .w_valid_o(w_v[0]), .w_data_o(w_d[0]), .w_strb_o(w_s[0]),
    .w_last_o(w_l[0]), .w_ready_i(w_r[0]), .b_valid_i(b_v[0]), .b_err_i(b_err));
  for (genvar b = 0; b < N_BANK; b++) begin : g_arl
    assign ar_l[b] = 8'd3;
  end
  assign aw_l[0] = 8'd3;

  // ---- AXI
  gmt_axi_m u_axi (
    .clk_i, .rst_ni(rst_b), .quiesce_i(!rst_core), .quiet_o(axi_quiet), .ar_valid_i(ar_v), .ar_addr_i(ar_a),
    .ar_len_i(ar_l), .ar_ready_o(ar_r), .r_valid_o(r_v), .r_data_o(r_d), .r_last_o(r_last),
    .r_err_o(r_err), .r_ready_i(r_r), .aw_valid_i(aw_v), .aw_addr_i(aw_a), .aw_len_i(aw_l),
    .aw_ready_o(aw_r), .w_valid_i(w_v), .w_data_i(w_d), .w_strb_i(w_s), .w_last_i(w_l),
    .w_ready_o(w_r), .b_valid_o(b_v), .b_err_o(b_err), .m_awid_o(m_axi_awid),
    .m_awaddr_o(m_axi_awaddr), .m_awlen_o(m_axi_awlen), .m_awsize_o(m_axi_awsize),
    .m_awburst_o(m_axi_awburst), .m_awcache_o(m_axi_awcache), .m_awprot_o(m_axi_awprot),
    .m_awvalid_o(m_axi_awvalid), .m_awready_i(m_axi_awready), .m_wdata_o(m_axi_wdata),
    .m_wstrb_o(m_axi_wstrb), .m_wlast_o(m_axi_wlast), .m_wvalid_o(m_axi_wvalid),
    .m_wready_i(m_axi_wready), .m_bid_i(m_axi_bid), .m_bresp_i(m_axi_bresp),
    .m_bvalid_i(m_axi_bvalid), .m_bready_o(m_axi_bready), .m_arid_o(m_axi_arid),
    .m_araddr_o(m_axi_araddr), .m_arlen_o(m_axi_arlen), .m_arsize_o(m_axi_arsize),
    .m_arburst_o(m_axi_arburst), .m_arcache_o(m_axi_arcache), .m_arprot_o(m_axi_arprot),
    .m_arvalid_o(m_axi_arvalid), .m_arready_i(m_axi_arready), .m_rid_i(m_axi_rid),
    .m_rdata_i(m_axi_rdata), .m_rresp_i(m_axi_rresp), .m_rlast_i(m_axi_rlast),
    .m_rvalid_i(m_axi_rvalid), .m_rready_o(m_axi_rready));

  logic [7:0] sw_lat_any;
  always_comb begin
    sw_lat_any = 8'd0;
    for (int s = N_SLICE - 1; s >= 0; s--) if (sw_done[s]) sw_lat_any = sw_lat[s];
  end
  always_ff @(posedge clk_i) begin
    dbg_assert_o <= {3'd0, |sw_done, freeze_t[0], l1_assert};
    dbg_swlat_o <= sw_lat_any;
  end

`ifdef GMT_ASSERT
  // Isolation (spec 14.4): a demand access or store that reaches L1 lies inside its context's
  // window. Demand reads are 16-byte beats, so the check is on the beat, not the word.
  logic [N_REQ-1:0] win_bad;
  always_comb begin
    for (int r = 0; r < N_REQ; r++) begin
      gmt_pkg::l1_req_t q;
      logic [32:0] lo, hi, top;
      q = l1_req[r];
      lo = {1'b0, q.addr};
      hi = q.write ? ({1'b0, q.addr} + 33'd3) : ({1'b0, q.addr} + 33'd15);
      top = {1'b0, mem_base[q.ctx]} + {1'b0, mem_size[q.ctx]};
      win_bad[r] = l1_req_v[r] && l1_req_r[r] && !q.pf && ((hi < {1'b0, mem_base[q.ctx]}) || (lo >= top));
    end
  end
  always_ff @(posedge clk_i) if (rst_core) begin
    assert (win_bad == '0) else $fatal(1, "L1 access outside the memory window");
    for (int c = 0; c < NG_CTX; c++) begin
      assert (!((ld_ac_we[c] | ld_ctrl_we[c] | ld_comp_we[c] | ld_lut_we[c]) && state[c] == CS_RUNNING))
        else $fatal(1, "loader wrote the running context");
    end
  end
`endif
endmodule
