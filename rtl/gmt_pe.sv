// Processing element (spec 5). All instances are identical; the index is an input (spec 13.5).
import gmt_pkg::*;
module gmt_pe (
  input  logic                    clk_i,
  input  logic                    rst_ni,
  input  logic                    split_i,   // slices split: PECSR N_PE reads the slice's PE count
  input  logic [PE_W-1:0]         pe_id_i,
  // The running context one cycle ahead: the first stage of the array's cur_ctx tree. The second
  // stage is cur_ctx below, one flop per PE, so the context-select fan-out starts inside the PE
  // (spec 13.5).
  input  gmt_pkg::ctx_t                    cur_ctx_nx_i,
  input  logic                    freeze_i,
  input  logic [N_CTX-1:0]        ctx_clear_i,
  input  logic [N_CTX-1:0]        ctx_cancel_i,
  input  logic [N_CTX-1:0][9:0]   kmode_i,
  input  logic [N_CTX-1:0][15:0]  spm_base_i,
  input  logic [N_CTX-1:0][15:0]  spm_size_i,
  input  logic [N_CTX-1:0][31:0]  mem_base_i,
  input  logic [N_CTX-1:0][31:0]  mem_size_i,
  // image load
  input  logic [N_CTX-1:0]        ld_ctrl_we_i,
  input  logic [N_CTX-1:0]        ld_comp_we_i,
  input  logic [N_CTX-1:0]        ld_lut_we_i,
  input  logic [LD_A_W-1:0]        ld_addr_i,
  input  logic [127:0]            ld_data_i,
  // PESTART
  input  logic                    start_i,
  input  gmt_pkg::ctx_t                    start_ctx_i,
  input  logic [15:0]             start_pc_i,
  // link in, producer side
  output logic                    li_credit_o,
  input  logic                    li_rsv_i,
  input  logic                    li_push_i,
  input  logic [31:0]             li_data_i,
  // link out
  input  logic                    lo_credit_i,
  output logic                    lo_rsv_o,
  output logic                    lo_push_o,
  output logic [31:0]             lo_data_o,
  // L1
  output logic                    req_valid_o,
  output gmt_pkg::l1_req_t        req_o,
  input  logic                    req_ready_i,
  input  logic                    rsp_valid_i,
  input  gmt_pkg::ctx_t                    rsp_ctx_i,
  input  logic [2:0]              rsp_slot_i,
  input  logic [127:0]            rsp_data_i,
  // status
  output logic                    issued_o,
  output logic                    bundle_o,
  output logic                    pipe_empty_o,
  output logic [N_CTX-1:0]        ctrl_halted_o,
  output logic [N_CTX-1:0]        idle_o,
  output logic                    fault_o,
  output logic [3:0]              fault_code_o,
  output logic [15:0]             fault_pc_o,
  output logic [N_CTX-1:0][2:0]   fp_o
);
  gmt_pkg::ctx_t cur_ctx;
  always_ff @(posedge clk_i) begin
    if (!rst_ni) cur_ctx <= '0;
    else cur_ctx <= cur_ctx_nx_i;
  end
  gmt_pkg::kmode_t kmode;
  assign kmode = kmode_i[cur_ctx];
  logic [15:0] spm_base, spm_size;
  logic [31:0] mem_base, mem_size;
  assign spm_base = spm_base_i[cur_ctx];
  assign spm_size = spm_size_i[cur_ctx];
  assign mem_base = mem_base_i[cur_ctx];
  assign mem_size = mem_size_i[cur_ctx];

  // ---- link in
  logic        sin_valid, sin_pop, c_sin_pop, k_sin_pop;
  logic [31:0] sin_data;
  assign sin_pop = c_sin_pop | k_sin_pop;
  gmt_link_fifo u_link (
    .clk_i, .rst_ni, .cur_ctx_i(cur_ctx), .nxt_ctx_i(cur_ctx_nx_i), .ctx_clear_i,
    .credit_o(li_credit_o), .rsv_i(li_rsv_i), .push_i(li_push_i), .data_i(li_data_i),
    .valid_o(sin_valid), .head_o(sin_data), .pop_i(sin_pop));

  // ---- SQ
  logic        sqr_valid, sqr_pop, c_sqr_pop, k_sqr_pop, sqw_credit, sqw_rsv, sqw_push, c_sqw_rsv, c_sqw_push;
  logic        k_sqw_push, cfg_we, wr_idle_cur, pack16_cur;
  logic [31:0] sqr_data, sqw_data, c_sqw_data, k_sqw_data, cfg_data, rd_base_cur, wr_base_cur;
  logic [2:0]  cfg_idx;
  logic [N_CTX-1:0] wr_idle;
  assign sqr_pop = c_sqr_pop | k_sqr_pop;
  assign sqw_rsv = c_sqw_rsv | k_sqw_push;
  assign sqw_push = c_sqw_push | k_sqw_push;
  assign sqw_data = c_sqw_push ? c_sqw_data : k_sqw_data;
  gmt_sq u_sq (
    .clk_i, .rst_ni, .cur_ctx_i(cur_ctx), .ctx_clear_i, .ctx_cancel_i,
    .rd_valid_o(sqr_valid), .rd_data_o(sqr_data), .rd_pop_i(sqr_pop),
    .wr_credit_o(sqw_credit), .wr_rsv_i(sqw_rsv), .wr_push_i(sqw_push), .wr_data_i(sqw_data),
    .cfg_we_i(cfg_we), .cfg_idx_i(cfg_idx), .cfg_data_i(cfg_data),
    .wr_idle_cur_o(wr_idle_cur), .rd_base_cur_o(rd_base_cur), .wr_base_cur_o(wr_base_cur),
    .pack16_cur_o(pack16_cur),
    .wr_idle_o(wr_idle),
    .req_valid_o, .req_o, .req_ready_i, .rsp_valid_i, .rsp_ctx_i, .rsp_slot_i, .rsp_data_i);

  // ---- register file
  logic [11:0][4:0]  rf_raddr;
  logic [11:0][31:0] rf_rdata;
  logic [1:0]        rf_we;
  logic [1:0][4:0]   rf_waddr;
  logic [1:0][31:0]  rf_wdata;
  logic [4:0]        k_rf_raddr, k_rf_waddr;
  logic [31:0]       k_rf_rdata, k_rf_wdata;
  logic              k_rf_we;
  gmt_rf u_rf (
    .clk_i, .rst_ni, .cur_ctx_i(cur_ctx), .ctx_clear_i, .raddr_i(rf_raddr), .rdata_o(rf_rdata),
    .we_i(rf_we), .waddr_i(rf_waddr), .wdata_i(rf_wdata), .c_raddr_i(k_rf_raddr),
    .c_rdata_o(k_rf_rdata), .c_we_i(k_rf_we), .c_waddr_i(k_rf_waddr), .c_wdata_i(k_rf_wdata));

  // ---- SPM
  logic [1:0]              spm_en, spm_we;
  logic [1:0][1:0]         spm_mask;
  logic [1:0][SPM_A_W-1:0] spm_addr;
  logic [1:0][31:0]        spm_wdata, spm_q;
  logic                    k_spm_req, k_spm_we, k_spm_bank, k_spm_gnt, k_spm_use;
  logic [1:0]              k_spm_mask;
  logic [SPM_A_W-1:0]      k_spm_addr;
  logic [31:0]             k_spm_wdata;
  gmt_spm u_spm (
    .clk_i, .c_en_i(spm_en), .c_we_i(spm_we), .c_mask_i(spm_mask), .c_addr_i(spm_addr),
    .c_wdata_i(spm_wdata), .q_o(spm_q), .k_req_i(k_spm_req), .k_we_i(k_spm_we),
    .k_bank_i(k_spm_bank), .k_mask_i(k_spm_mask), .k_addr_i(k_spm_addr), .k_wdata_i(k_spm_wdata),
    .k_gnt_o(k_spm_gnt));

  // ---- LUT and compute units
  logic [1:0]       lut_req;
  logic [1:0][7:0]  lut_addr;
  logic [1:0][15:0] lut_q;
  logic             k_lut_req, k_lut_we, lut_gnt;
  logic [7:0]       k_lut_addr;
  logic [15:0]      k_lut_wdata;
  gmt_lut u_lut (
    .clk_i, .cur_ctx_i(cur_ctx), .cu_req_i(lut_req), .cu_addr_i(lut_addr), .cu_q_o(lut_q),
    .k_req_i(k_lut_req), .k_we_i(k_lut_we), .k_addr_i(k_lut_addr), .k_wdata_i(k_lut_wdata),
    .ld_we_i(ld_lut_we_i), .ld_addr_i(ld_addr_i[7:0]), .ld_data_i(ld_data_i[15:0]));

  gmt_pkg::slot_t e1_s0, e1_s1, e1b_s0, e1b_s1;
  logic [1:0]           e1_act, cu_hold;
  logic                 e1b_adv;
  logic [1:0][1:0][31:0] opnd;
  logic [1:0][5:0][31:0] opnd_b;
  logic [1:0][31:0]     cu_z, accr;
  logic [1:0][2:0]      cu_fl;
  logic [1:0]           cu_e2;

  gmt_cu u_cu0 (
    .clk_i, .rst_ni, .cur_ctx_i(cur_ctx), .ctx_clear_i, .kmode_i(kmode), .e1_act_i(e1_act[0]),
    .e1b_adv_i(e1b_adv), .e1_slot_i(e1_s0), .opnd_i(opnd[0]), .e1b_slot_i(e1b_s0),
    .opnd_b_i(opnd_b[0]), .lut_gnt_i(lut_gnt),
    .lut_req_o(lut_req[0]), .lut_addr_o(lut_addr[0]), .lut_q_i(lut_q[0]), .hold_o(cu_hold[0]),
    .e2_act_o(cu_e2[0]), .z_o(cu_z[0]), .fl_o(cu_fl[0]), .accr_o(accr[0]));
  gmt_cu u_cu1 (
    .clk_i, .rst_ni, .cur_ctx_i(cur_ctx), .ctx_clear_i, .kmode_i(kmode), .e1_act_i(e1_act[1]),
    .e1b_adv_i(e1b_adv), .e1_slot_i(e1_s1), .opnd_i(opnd[1]), .e1b_slot_i(e1b_s1),
    .opnd_b_i(opnd_b[1]), .lut_gnt_i(lut_gnt),
    .lut_req_o(lut_req[1]), .lut_addr_o(lut_addr[1]), .lut_q_i(lut_q[1]), .hold_o(cu_hold[1]),
    .e2_act_o(cu_e2[1]), .z_o(cu_z[1]), .fl_o(cu_fl[1]), .accr_o(accr[1]));

  // FP sticky flags, banked
  logic [N_CTX-1:0][2:0] fp;
  assign fp_o = fp;
  always_ff @(posedge clk_i) begin
    for (int c = 0; c < N_CTX; c++) begin
      if (!rst_ni || ctx_clear_i[c]) fp[c] <= 3'b000;
      else if (CTX_W'(c) == cur_ctx) begin
        if (cu_e2[0]) fp[c] <= fp[c] | {cu_fl[0][2], cu_fl[0][1], cu_fl[0][0]};
        if (cu_e2[1]) fp[c] <= fp[c] | {cu_fl[1][2], cu_fl[1][1], cu_fl[1][0]} |
                               (cu_e2[0] ? cu_fl[0] : 3'b000);
      end
    end
  end

  // ---- compute engine
  logic cset;
  logic [15:0] cset_pc;
  logic [15:0][31:0] arf;
  logic [7:0][31:0] snap;
  always_comb for (int i = 0; i < 8; i++) snap[i] = arf[8 + i];
  logic active_cur;
  logic [N_CTX-1:0] active;
  logic pipe_empty, c_issued, c_fault;
  logic [3:0] c_fault_code;
  logic [15:0] c_fault_pc;
  logic c_lo_rsv, c_lo_push;
  logic [31:0] c_lo_data;
  gmt_comp_ctrl u_comp (
    .clk_i, .rst_ni, .pe_id_i, .cur_ctx_i(cur_ctx), .freeze_i, .ctx_clear_i, .spm_base_i(spm_base),
    .spm_size_i(spm_size), .ld_we_i(ld_comp_we_i), .ld_addr_i(ld_addr_i[COMP_A_W-1:0]),
    .ld_data_i(ld_data_i), .cset_i(cset), .cset_pc_i(cset_pc), .snap_i(snap),
    .active_cur_o(active_cur), .active_o(active), .pipe_empty_o(pipe_empty),
    .sin_valid_i(sin_valid), .sin_data_i(sin_data), .sin_pop_o(c_sin_pop),
    .lo_credit_i, .lo_rsv_o(c_lo_rsv), .lo_push_o(c_lo_push), .lo_data_o(c_lo_data),
    .sqr_valid_i(sqr_valid), .sqr_data_i(sqr_data), .sqr_pop_o(c_sqr_pop),
    .sqw_credit_i(sqw_credit), .sqw_rsv_o(c_sqw_rsv), .sqw_push_o(c_sqw_push),
    .sqw_data_o(c_sqw_data), .rf_raddr_o(rf_raddr), .rf_rdata_i(rf_rdata), .rf_we_o(rf_we),
    .rf_waddr_o(rf_waddr), .rf_wdata_o(rf_wdata), .e1_s0_o(e1_s0), .e1_s1_o(e1_s1),
    .e1_act_o(e1_act), .e1b_adv_o(e1b_adv), .opnd_o(opnd), .e1b_s0_o(e1b_s0),
    .e1b_s1_o(e1b_s1), .opnd_b_o(opnd_b), .cu_hold_i(cu_hold), .z_i(cu_z),
    .accr_i(accr), .k_spm_i(k_spm_use), .spm_en_o(spm_en), .spm_we_o(spm_we), .spm_mask_o(spm_mask),
    .spm_addr_o(spm_addr), .spm_wdata_o(spm_wdata), .spm_q_i(spm_q), .issued_o(c_issued),
    .fault_o(c_fault), .fault_code_o(c_fault_code), .fault_pc_o(c_fault_pc));

  // ---- control engine and its environment
  gmt_pkg::mv_t mv0, mv1;
  logic [1:0][31:0] src_data, wdata;
  logic [1:0] src_rdy, dst_rdy, dst_go;
  logic mrd_req, mrd_want, mrd_ack, commit, k_go, sp_rdy, env_illegal, env_window, env_comp, k_fault;
  logic [3:0] mrd_loc, k_fault_code;
  logic [31:0] mrd_addr, mrd_data;
  logic [4:0] sp_op;
  logic [15:0] sp_imm;
  logic [N_CTX-1:0] halted;
  logic [N_CTX-1:0][31:0] k_pc;

  gmt_ctrl_core #(.IS_AC(1'b0)) u_ctrl (
    .clk_i, .rst_ni, .cur_ctx_i(cur_ctx), .freeze_i, .ctx_clear_i, .ld_we_i(ld_ctrl_we_i),
    .ld_addr_i(ld_addr_i[CTRL_A_W-1:0]), .ld_data_i(ld_data_i[63:0]), .start_i, .start_ctx_i,
    .start_pc_i, .halted_o(halted), .pc_o(k_pc), .mv0_o(mv0), .mv1_o(mv1),
    .src_data_i(src_data), .src_rdy_i(src_rdy), .dst_rdy_i(dst_rdy), .dst_go_i(dst_go),
    .wdata_o(wdata),
    .mrd_req_o(mrd_req), .mrd_want_o(mrd_want), .mrd_loc_o(mrd_loc), .mrd_addr_o(mrd_addr),
    .mrd_ack_i(mrd_ack),
    .mrd_data_i(mrd_data), .commit_o(commit), .go_o(k_go), .sp_op_o(sp_op), .sp_imm_o(sp_imm),
    .sp_rdy_i(sp_rdy),
    .arf_o(arf), .env_illegal_i(env_illegal), .env_window_i(env_window), .env_comp_i(env_comp),
    .fault_o(k_fault), .fault_code_o(k_fault_code));

  assign cset = commit && (sp_op == C_CSET);
  assign cset_pc = sp_imm;
  always_comb begin
    sp_rdy = 1'b1;
    if (sp_op == C_CSET) sp_rdy = !active_cur;
    if (sp_op == C_CWAIT) sp_rdy = !active_cur && pipe_empty;
    env_comp = (sp_op == C_CSET) && (sp_imm >= 16'(COMP_WORDS)) && !halted[cur_ctx];
  end

  // MV sources and destinations
  logic [SPM_A_W+1:0] mp0, mp1, mpr;
  gmt_spm_map u_map_mp0 (.a_i(mv0.maddr), .base_i(spm_base), .size_i(spm_size), .r_o(mp0));
  gmt_spm_map u_map_mp1 (.a_i(mv1.maddr), .base_i(spm_base), .size_i(spm_size), .r_o(mp1));
  gmt_spm_map u_map_mpr (.a_i(mrd_addr), .base_i(spm_base), .size_i(spm_size), .r_o(mpr));

  // Do len words from byte a fit in the window [b, b + s)? The length is compared with the words
  // left between a and the window top, never added to a, so no length can wrap the check (spec
  // 14.4). With pack, len counts 16-bit values stored two to a word, and ceil(len / 2) <= room
  // exactly when len <= 2 * room.
  function automatic logic win_ok(input logic [31:0] a, input logic [31:0] len, input logic pack,
                                  input logic [31:0] b, input logic [31:0] s);
    logic [32:0] top, room;
    top  = {1'b0, b} + {1'b0, s};
    room = (top - {1'b0, a}) >> 2;  // below 2^30 whenever b <= a <= top
    win_ok = (len == 32'd0) || ((a >= b) && ({1'b0, a} <= top) &&
                                ({1'b0, len} <= (pack ? {room[31:0], 1'b0} : room)));
  endfunction

  logic cfg_any;
  logic [2:0] cfg_any_idx;
  logic [31:0] cfg_any_data;
  assign cfg_any = (mv0.valid && mv0.dst == L_SQCFG) || (mv1.valid && mv1.dst == L_SQCFG);
  assign cfg_any_idx = (mv0.valid && mv0.dst == L_SQCFG) ? mv0.rreg[2:0] : mv1.rreg[2:0];
  assign cfg_any_data = (mv0.valid && mv0.dst == L_SQCFG) ? wdata[0] : wdata[1];

  logic k_rd_bank;
  logic k_rd_q;     // SPM or LUT read data arrives this cycle
  logic k_rd_lut;
  logic rd_spm_now, rd_lut_now;
  assign rd_spm_now = mrd_req && (mrd_loc == L_SPM) && !k_rd_q;
  assign rd_lut_now = mrd_req && (mrd_loc == L_LUT) && !k_rd_q;

  logic wr_spm0, wr_spm1, wr_lut0, wr_lut1;
  assign wr_spm0 = mv0.valid && (mv0.dst == L_SPM);
  assign wr_spm1 = mv1.valid && (mv1.dst == L_SPM);
  assign wr_lut0 = mv0.valid && (mv0.dst == L_LUT);
  assign wr_lut1 = mv1.valid && (mv1.dst == L_LUT);

  function automatic logic [1:0] hmask(input logic [1:0] h);
    hmask = (h == 2'b01) ? 2'b01 : ((h == 2'b10) ? 2'b10 : 2'b11);
  endfunction
  function automatic logic [31:0] hdata(input logic [1:0] h, input logic [31:0] d);
    hdata = (h == 2'b00) ? d : {d[15:0], d[15:0]};
  endfunction

  always_comb begin
    // sources
    src_data = '0;
    src_rdy = 2'b00;
    k_rf_raddr = mv0.rreg[4:0];
    if (mv1.valid && mv1.src == L_RF) k_rf_raddr = mv1.rreg[4:0];
    for (int s = 0; s < 2; s++) begin
      logic [3:0] sl;
      logic [5:0] rr;
      sl = (s == 0) ? mv0.src : mv1.src;
      rr = (s == 0) ? mv0.rreg : mv1.rreg;
      unique case (sl)
        L_RF: begin
          src_rdy[s] = 1'b1;
          src_data[s] = k_rf_rdata;
        end
        L_LINK: begin
          src_rdy[s] = sin_valid;
          src_data[s] = sin_data;
        end
        L_SQ: begin
          src_rdy[s] = sqr_valid;
          src_data[s] = sqr_data;
        end
        L_PECSR: begin
          src_rdy[s] = 1'b1;
          src_data[s] = (rr == 6'd0) ? 32'(pe_id_i) : (split_i ? 32'(SL_PE) : 32'(N_PE));
        end
        default: ;
      endcase
    end
    // destinations
    dst_rdy = 2'b00;
    for (int s = 0; s < 2; s++) begin
      logic [3:0] dl, sl;
      logic [5:0] rr;
      logic       fw, bk;
      dl = (s == 0) ? mv0.dst : mv1.dst;
      sl = (s == 0) ? mv0.src : mv1.src;
      rr = (s == 0) ? mv0.rreg : mv1.rreg;
      fw = (s == 0) ? mv0.fwd : mv1.fwd;
      bk = (s == 0) ? mp0[SPM_A_W] : mp1[SPM_A_W];
      unique case (dl)
        L_RF, L_ARF, L_LUT: dst_rdy[s] = 1'b1;
        L_SPM:   dst_rdy[s] = !spm_we[bk];   // only a compute write (WB) holds the control engine
        L_LINK:  dst_rdy[s] = lo_credit_i;
        L_SQ:    dst_rdy[s] = sqw_credit;
        L_SQCFG: dst_rdy[s] = (rr != 6'd3) || wr_idle_cur;
        default: ;
      endcase
      if (fw && sl == L_LINK && !lo_credit_i) dst_rdy[s] = 1'b0;
    end
    // the same, with an SPM destination ready: for the control core's go_o, which must not wait on
    // the MV address and its bank
    dst_go = 2'b00;
    for (int s = 0; s < 2; s++) begin
      logic [3:0] dl, sl;
      logic [5:0] rr;
      logic       fw;
      dl = (s == 0) ? mv0.dst : mv1.dst;
      sl = (s == 0) ? mv0.src : mv1.src;
      rr = (s == 0) ? mv0.rreg : mv1.rreg;
      fw = (s == 0) ? mv0.fwd : mv1.fwd;
      unique case (dl)
        L_RF, L_ARF, L_LUT, L_SPM: dst_go[s] = 1'b1;
        L_LINK:  dst_go[s] = lo_credit_i;
        L_SQ:    dst_go[s] = sqw_credit;
        L_SQCFG: dst_go[s] = (rr != 6'd3) || wr_idle_cur;
        default: ;
      endcase
      if (fw && sl == L_LINK && !lo_credit_i) dst_go[s] = 1'b0;
    end
    // commit-side effects
    k_sin_pop = commit && ((mv0.valid && mv0.src == L_LINK) || (mv1.valid && mv1.src == L_LINK));
    k_sqr_pop = commit && ((mv0.valid && mv0.src == L_SQ) || (mv1.valid && mv1.src == L_SQ));
    k_sqw_push = commit && ((mv0.valid && mv0.dst == L_SQ) || (mv1.valid && mv1.dst == L_SQ));
    k_sqw_data = (mv0.valid && mv0.dst == L_SQ) ? wdata[0] : wdata[1];
    k_rf_we = commit && ((mv0.valid && mv0.dst == L_RF) || (mv1.valid && mv1.dst == L_RF));
    k_rf_waddr = (mv0.valid && mv0.dst == L_RF) ? mv0.rreg[4:0] : mv1.rreg[4:0];
    k_rf_wdata = (mv0.valid && mv0.dst == L_RF) ? wdata[0] : wdata[1];
    cfg_we = commit && ((mv0.valid && mv0.dst == L_SQCFG) || (mv1.valid && mv1.dst == L_SQCFG));
    cfg_idx = (mv0.valid && mv0.dst == L_SQCFG) ? mv0.rreg[2:0] : mv1.rreg[2:0];
    cfg_data = (mv0.valid && mv0.dst == L_SQCFG) ? wdata[0] : wdata[1];
    // SPM port. The control engine wins over compute reads: k_spm_use tells the compute engine
    // not to read SPM (issue or pre-read) this cycle. It uses go rather than commit, which waits on
    // the window checks; yielding in a cycle that faults costs nothing. Nothing here depends on
    // compute issue, which used to chain compute decode into this engine's commit.
    k_spm_req = rd_spm_now || (commit && (wr_spm0 || wr_spm1));
    k_spm_use = (mrd_want && (mrd_loc == L_SPM) && !k_rd_q) || (k_go && (wr_spm0 || wr_spm1));
    k_spm_we = wr_spm0 || wr_spm1;
    k_spm_bank = wr_spm0 ? mp0[SPM_A_W] : (wr_spm1 ? mp1[SPM_A_W] : mpr[SPM_A_W]);
    k_spm_addr = wr_spm0 ? mp0[SPM_A_W-1:0] : (wr_spm1 ? mp1[SPM_A_W-1:0] : mpr[SPM_A_W-1:0]);
    k_spm_mask = wr_spm0 ? hmask(mv0.half) : hmask(mv1.half);
    k_spm_wdata = wr_spm0 ? hdata(mv0.half, wdata[0]) : hdata(mv1.half, wdata[1]);
    // LUT port
    k_lut_we = commit && (wr_lut0 || wr_lut1);
    k_lut_req = rd_lut_now || k_lut_we;
    k_lut_addr = wr_lut0 ? mv0.maddr[7:0] : (wr_lut1 ? mv1.maddr[7:0] : mrd_addr[7:0]);
    k_lut_wdata = wr_lut0 ? wdata[0][15:0] : wdata[1][15:0];
    // mrd_want, not mrd_req: the legality check is slow, and holding compute in a cycle that faults
    // costs nothing
    lut_gnt = !(wr_lut0 || wr_lut1 || (mrd_want && mrd_loc == L_LUT));
    // windows
    env_illegal = 1'b0;
    env_window = 1'b0;
    if ((mv0.valid && (mv0.dst == L_SPM || mv0.src == L_SPM) && mp0[SPM_A_W+1]) ||
        (mv1.valid && (mv1.dst == L_SPM || mv1.src == L_SPM) && mp1[SPM_A_W+1])) env_window = 1'b1;
    if ((mv0.valid && (mv0.dst == L_LUT || mv0.src == L_LUT) && mv0.maddr >= 32'(LUT_ENTRIES)) ||
        (mv1.valid && (mv1.dst == L_LUT || mv1.src == L_LUT) && mv1.maddr >= 32'(LUT_ENTRIES))) env_window = 1'b1;
    if (cfg_any && cfg_any_idx == 3'd1 && !win_ok(rd_base_cur, cfg_any_data, 1'b0, mem_base, mem_size)) env_window = 1'b1;
    // WR_LEN counts values: with PACK16 two of them share a word
    if (cfg_any && cfg_any_idx == 3'd3 &&
        !win_ok(wr_base_cur, cfg_any_data, pack16_cur, mem_base, mem_size)) env_window = 1'b1;
  end

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      k_rd_q <= 1'b0;
      k_rd_lut <= 1'b0;
      k_rd_bank <= 1'b0;
    end else begin
      k_rd_q <= (rd_spm_now && k_spm_gnt) || rd_lut_now;
      k_rd_lut <= rd_lut_now;
      k_rd_bank <= k_spm_bank;
    end
  end
  assign mrd_ack = k_rd_q;
  assign mrd_data = k_rd_lut ? {{16{lut_q[0][15]}}, lut_q[0]} : spm_q[k_rd_bank];

  // ---- link out
  logic k_lo_push;
  logic [31:0] k_lo_data;
  assign k_lo_push = commit && ((mv0.valid && (mv0.dst == L_LINK || (mv0.fwd && mv0.src == L_LINK))) ||
                                (mv1.valid && (mv1.dst == L_LINK || (mv1.fwd && mv1.src == L_LINK))));
  assign k_lo_data = (mv0.valid && mv0.fwd && mv0.src == L_LINK) ? sin_data :
                     (mv1.valid && mv1.fwd && mv1.src == L_LINK) ? sin_data :
                     (mv0.valid && mv0.dst == L_LINK) ? wdata[0] : wdata[1];
  assign lo_rsv_o = c_lo_rsv | k_lo_push;
  assign lo_push_o = c_lo_push | k_lo_push;
  assign lo_data_o = c_lo_push ? c_lo_data : k_lo_data;

  // ---- status
  assign issued_o = c_issued | commit;
  assign bundle_o = c_issued;
  assign pipe_empty_o = pipe_empty;
  assign ctrl_halted_o = halted;
  always_comb begin
    for (int c = 0; c < N_CTX; c++) begin
      idle_o[c] = halted[c] && !active[c] && wr_idle[c] && ((CTX_W'(c) != cur_ctx) || pipe_empty);
    end
  end
  assign fault_o = c_fault | k_fault;
  assign fault_code_o = k_fault ? k_fault_code : c_fault_code;
  assign fault_pc_o = k_fault ? 16'(k_pc[cur_ctx]) : c_fault_pc;

`ifdef GMT_TRACE
  always_ff @(posedge clk_i) if (rst_ni && cset) begin
    logic [31:0] h;
    h = 32'd0;
    for (int i = 0; i < 8; i++) h = h * 32'd31 + snap[i];
    $display("C %0d %0d %08x", pe_id_i, cur_ctx, h * 32'd31 + 32'(cset_pc));
  end
`endif

`ifdef GMT_ASSERT
  always_ff @(posedge clk_i) if (rst_ni) begin
    assert (!(commit && (((wr_spm0 || (mv0.valid && mv0.src == L_SPM)) && mp0[SPM_A_W+1]) ||
                         ((wr_spm1 || (mv1.valid && mv1.src == L_SPM)) && mp1[SPM_A_W+1]))))
      else $fatal(1, "control SPM access outside the window");
  end
`endif
endmodule
