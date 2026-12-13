// Control engine (spec 6): two-slot bundles, one PC, ARF, per-context banks. Shared by PEs and the
// AC. The environment (gmt_pe, gmt_ac) supplies non-ARF sources and destinations through the MV
// slot view. A bundle commits atomically; memory-source reads are collected first, and are
// non-architectural, so a freeze simply discards them.
import gmt_pkg::*;
module gmt_ctrl_core #(
  parameter bit IS_AC = 1'b0
) (
  input  logic                clk_i,
  input  logic                rst_ni,
  input  gmt_pkg::ctx_t                cur_ctx_i,
  input  logic                freeze_i,
  input  logic [N_CTX-1:0]    ctx_clear_i,
  input  logic [N_CTX-1:0]    ld_we_i,
  input  logic [(IS_AC ? AC_CTRL_A_W : CTRL_A_W)-1:0] ld_addr_i,
  input  logic [63:0]         ld_data_i,
  input  logic                start_i,
  input  gmt_pkg::ctx_t                start_ctx_i,
  input  logic [15:0]         start_pc_i,
  output logic [N_CTX-1:0]    halted_o,
  output logic [N_CTX-1:0][31:0] pc_o,
  output gmt_pkg::mv_t        mv0_o,
  output gmt_pkg::mv_t        mv1_o,
  input  logic [1:0][31:0]    src_data_i,
  input  logic [1:0]          src_rdy_i,
  input  logic [1:0]          dst_rdy_i,
  input  logic [1:0]          dst_go_i,     // dst_rdy_i with an SPM destination counted as ready
  output logic [1:0][31:0]    wdata_o,
  output logic                mrd_req_o,
  output logic                mrd_want_o,   // mrd_req_o without the legality check, for grants
  output logic [3:0]          mrd_loc_o,
  output logic [31:0]         mrd_addr_o,
  input  logic                mrd_ack_i,
  input  logic [31:0]         mrd_data_i,
  output logic                commit_o,
  output logic                go_o,         // commits this cycle unless an environment check faults
  output logic [4:0]          sp_op_o,
  output logic [15:0]         sp_imm_o,
  input  logic                sp_rdy_i,
  output logic [15:0][31:0]   arf_o,
  input  logic                env_illegal_i,
  input  logic                env_window_i,
  input  logic                env_comp_i,
  output logic                fault_o,
  output logic [3:0]          fault_code_o
);
  // Code memory depth: the AC and the PEs size theirs separately (spec 3.2)
  localparam int WORDS = IS_AC ? AC_CTRL_WORDS : CTRL_WORDS;
  localparam int AW    = $clog2(WORDS);
  logic [N_CTX-1:0][15:0][31:0]    arf;
  logic [N_CTX-1:0][AW-1:0]  pc;
  logic [N_CTX-1:0][31:0]          rep_left;
  logic [N_CTX-1:0]                rep_act, halted;

  assign arf_o = arf[cur_ctx_i];
  assign halted_o = halted;
  always_comb for (int c = 0; c < N_CTX; c++) pc_o[c] = 32'(pc[c]);

  // ---- fetch
  logic [N_CTX-1:0][63:0] imem_q;
  logic [AW-1:0]    fetch_a;
  logic [63:0]            ir;
  logic                   fet_ok;
  assign ir = imem_q[cur_ctx_i];
  for (genvar c = 0; c < N_CTX; c++) begin : g_imem
    logic en;
    assign en = ld_we_i[c] | (cur_ctx_i == CTX_W'(c));
    gmt_sram_1rw #(.WORDS(WORDS), .WIDTH(64), .MASK_W(1)) u_ram (
      .clk_i(clk_i), .en_i(en), .we_i(ld_we_i[c]), .wmask_i(1'b1),
      .addr_i(ld_we_i[c] ? ld_addr_i : fetch_a), .wdata_i(ld_data_i), .rdata_o(imem_q[c]));
  end

  function automatic logic is_mem(input logic [3:0] l);
    is_mem = (l == L_SPM) || (l == L_LUT) || (l == L_MEM);
  endfunction

  function automatic logic src_ok_loc(input logic [3:0] l);
    logic r;
    if (IS_AC) r = (l == L_ARF) || (l == L_TAIL) || (l == L_LOOP) || (l == L_MEM) || (l == L_ACSR);
    else r = (l == L_RF) || (l == L_ARF) || (l == L_SPM) || (l == L_LUT) || (l == L_LINK) ||
             (l == L_SQ) || (l == L_PECSR);
    src_ok_loc = r;
  endfunction
  function automatic logic dst_ok_loc(input logic [3:0] l);
    logic r;
    if (IS_AC) r = (l == L_ARF) || (l == L_HEAD) || (l == L_LOOP) || (l == L_MEM) || (l == L_ACSR);
    else r = (l == L_RF) || (l == L_ARF) || (l == L_SPM) || (l == L_LUT) || (l == L_LINK) ||
             (l == L_SQ) || (l == L_SQCFG);
    dst_ok_loc = r;
  endfunction

  // Legal operation for this engine, and legal in slot 1
  function automatic logic op_ok(input logic [4:0] o);
    logic r;
    r = (o <= C_HALT) || (o == C_AND) || (o == C_SRLI);
    if (o == C_CWAIT || o == C_CSET) r = !IS_AC;
    if (o == C_SYNC || o == C_YIELD || o == C_PESTART || o == C_PEWAIT || o == C_HS || o == C_TS) begin
      r = IS_AC;
    end
    op_ok = r;
  endfunction
  function automatic logic slot0_only(input logic [4:0] o);
    slot0_only = (o == C_BNE) || (o == C_BEQ) || (o == C_BGE) || (o == C_BLT) || (o == C_JMP) ||
                 (o == C_CSET) || (o == C_CWAIT) || (o == C_REP) || (o == C_HALT) ||
                 (o >= 5'd16 && o <= 5'd22);
  endfunction

  // ---- per-slot decode
  logic [1:0][4:0]  op;
  logic [1:0][3:0]  rd, rs1, rs2, areg, dstl, srcl;
  logic [1:0][5:0]  rreg;
  logic [1:0][14:0] imm15;
  logic [1:0][15:0] imm16;
  logic [1:0][1:0]  half;
  logic [1:0]       inc, fwd, is_mv;
  logic [1:0][4:0]  off;
  logic [1:0][31:0] a_rs1, a_rs2, a_rd, a_areg, alu_r, maddr, src_v;
  logic [1:0]       alu_we, arf_dst_we, src_is_mem;
  logic [1:0][3:0]  arf_dst_i, arf_src_i;
  logic [1:0]       bad;
  logic [15:0][31:0] av;
  assign av = arf[cur_ctx_i];

  for (genvar s = 0; s < 2; s++) begin : g_slot
    logic [31:0] w;
    assign w = ir[32*s +: 32];
    assign op[s]    = w[31:27];
    assign rd[s]    = w[26:23];
    assign rs1[s]   = w[22:19];
    assign rs2[s]   = w[18:15];
    assign imm15[s] = w[14:0];
    assign imm16[s] = w[15:0];
    assign dstl[s]  = w[26:23];
    assign srcl[s]  = w[22:19];
    assign areg[s]  = w[18:15];
    assign rreg[s]  = w[14:9];
    assign inc[s]   = w[8];
    assign half[s]  = w[7:6];
    assign fwd[s]   = w[5];
    assign off[s]   = w[4:0];
    assign is_mv[s] = (op[s] == C_MV);
    assign a_rs1[s] = av[rs1[s]];
    assign a_rs2[s] = av[rs2[s]];
    assign a_rd[s]  = av[rd[s]];
    assign a_areg[s] = av[areg[s]];
    assign maddr[s] = a_areg[s] + {{27{off[s][4]}}, off[s]};
    assign src_is_mem[s] = is_mv[s] && is_mem(srcl[s]);
    assign arf_dst_we[s] = is_mv[s] && (dstl[s] == L_ARF);
    assign arf_dst_i[s] = is_mem(srcl[s]) ? rreg[s][3:0] : areg[s];
    assign arf_src_i[s] = is_mem(dstl[s]) ? rreg[s][3:0] : areg[s];
    always_comb begin
      alu_we[s] = 1'b1;
      alu_r[s] = 32'd0;
      unique case (op[s])
        C_ADD:  alu_r[s] = a_rs1[s] + a_rs2[s];
        C_SUB:  alu_r[s] = a_rs1[s] - a_rs2[s];
        C_ADDI: alu_r[s] = a_rs1[s] + {{17{imm15[s][14]}}, imm15[s]};
        C_LUI:  alu_r[s] = {imm16[s], a_rd[s][15:0]};
        C_LI:   alu_r[s] = {{16{imm16[s][15]}}, imm16[s]};
        C_AND:  alu_r[s] = a_rs1[s] & a_rs2[s];
        C_SRLI: alu_r[s] = a_rs1[s] >> imm15[s][4:0];
        default: alu_we[s] = 1'b0;
      endcase
      bad[s] = !op_ok(op[s]);
      if (s == 1 && slot0_only(op[s])) bad[s] = 1'b1;
      if (is_mv[s]) begin
        if (!src_ok_loc(srcl[s]) || !dst_ok_loc(dstl[s])) bad[s] = 1'b1;
        if (is_mem(srcl[s]) && is_mem(dstl[s])) bad[s] = 1'b1;
        if (half[s] == 2'b11) bad[s] = 1'b1;
      end
    end
  end

  // Section 6.1 per-bundle limits
  logic illegal;
  always_comb begin
    illegal = bad[0] | bad[1];
    if (is_mv == 2'b11) begin
      if (srcl[0] == L_RF && srcl[1] == L_RF) illegal = 1'b1;
      if (dstl[0] == L_RF && dstl[1] == L_RF) illegal = 1'b1;
      if ((srcl[0] == L_SPM || dstl[0] == L_SPM) && (srcl[1] == L_SPM || dstl[1] == L_SPM)) illegal = 1'b1;
      if (srcl[0] == srcl[1] && (srcl[0] == L_LINK || srcl[0] == L_SQ || srcl[0] == L_TAIL ||
                                 srcl[0] == L_LOOP)) illegal = 1'b1;
      if (dstl[0] == dstl[1] && (dstl[0] == L_LINK || dstl[0] == L_SQ || dstl[0] == L_HEAD ||
                                 dstl[0] == L_LOOP || dstl[0] == L_MEM)) illegal = 1'b1;
      if ((fwd[0] && srcl[0] == L_LINK && (dstl[1] == L_LINK || (fwd[1] && srcl[1] == L_LINK))) ||
          (fwd[1] && srcl[1] == L_LINK && dstl[0] == L_LINK)) illegal = 1'b1;
    end
  end

  always_comb begin
    mv0_o = '0;
    mv1_o = '0;
    mv0_o.valid = is_mv[0] && fet_ok && !halted[cur_ctx_i] && !freeze_i;
    mv0_o.dst = dstl[0];
    mv0_o.src = srcl[0];
    mv0_o.maddr = maddr[0];
    mv0_o.rreg = rreg[0];
    mv0_o.half = half[0];
    mv0_o.fwd = fwd[0];
    mv1_o.valid = is_mv[1] && fet_ok && !halted[cur_ctx_i] && !freeze_i;
    mv1_o.dst = dstl[1];
    mv1_o.src = srcl[1];
    mv1_o.maddr = maddr[1];
    mv1_o.rreg = rreg[1];
    mv1_o.half = half[1];
    mv1_o.fwd = fwd[1];
  end

  // ---- memory-source collection
  logic [1:0]       hold_v;
  logic [1:0][31:0] hold_d;
  logic             pend1;
  assign pend1 = !(src_is_mem[0] && !hold_v[0]);
  logic ok;
  assign ok = fet_ok && !halted[cur_ctx_i] && !freeze_i;
  assign mrd_want_o = ok && ((src_is_mem[0] && !hold_v[0]) || (src_is_mem[1] && !hold_v[1]));
  // A bundle that faults must not start its memory read: an out-of-window address would otherwise
  // reach L1 in the cycle the fault is raised (spec 8.3, 14.4).
  assign mrd_req_o = mrd_want_o && !illegal && !env_illegal_i && !env_window_i;
  assign mrd_loc_o = pend1 ? srcl[1] : srcl[0];
  assign mrd_addr_o = pend1 ? maddr[1] : maddr[0];

  // ---- commit
  assign sp_op_o = op[0];
  assign sp_imm_o = imm16[0];
  logic blocking;
  assign blocking = (op[0] == C_CWAIT) || (op[0] == C_CSET) || (op[0] == C_SYNC) ||
                    (op[0] == C_PESTART) || (op[0] == C_PEWAIT) || (op[0] == C_HS) || (op[0] == C_TS);
  logic [1:0] s_ok, d_ok, d_go;
  always_comb begin
    for (int s = 0; s < 2; s++) begin
      s_ok[s] = !is_mv[s] || (srcl[s] == L_ARF) ||
                (src_is_mem[s] ? hold_v[s] : src_rdy_i[s]);
      // an ARF destination never waits, unless the word also forwards to link-out
      d_ok[s] = !is_mv[s] || ((dstl[s] == L_ARF) && !(fwd[s] && srcl[s] == L_LINK)) || dst_rdy_i[s];
      // for go_o an SPM destination counts as ready: its readiness waits on the address and bank,
      // so the environment supplies a separate dst_go_i that never looks at them
      d_go[s] = !is_mv[s] || ((dstl[s] == L_ARF) && !(fwd[s] && srcl[s] == L_LINK)) || dst_go_i[s];
      src_v[s] = (srcl[s] == L_ARF) ? av[arf_src_i[s]] :
                 (src_is_mem[s] ? hold_d[s] : src_data_i[s]);
    end
  end
  assign wdata_o = src_v;
  // go_o is commit without its slow parts: the legality and environment checks (decode and window
  // arithmetic on the moved data) and an SPM destination's readiness (which waits on the address
  // and its bank). gmt_pe uses it where commit would be too late. A fault ends the task; an SPM
  // destination is held only by a compute SPM write, in a cycle when compute cannot read SPM anyway.
  assign go_o = ok && (s_ok == 2'b11) && (d_go == 2'b11) && (!blocking || sp_rdy_i);
  assign commit_o = ok && !illegal && (s_ok == 2'b11) && (d_ok == 2'b11) && (!blocking || sp_rdy_i) &&
                    !env_illegal_i && !env_window_i && !env_comp_i;
  assign fault_o = ok && (illegal || env_illegal_i || env_window_i || env_comp_i);
  assign fault_code_o = (illegal || env_illegal_i) ? F_ILLEGAL_CTRL :
                        (env_comp_i ? F_ILLEGAL_COMP : F_WINDOW);

  // ---- next PC
  logic taken;
  logic [AW-1:0] br_tgt;
  logic rep_stay, rep_skip;
  logic [31:0] rep_val;
  logic [AW-1:0] cpc;
  assign cpc = pc[cur_ctx_i];
  always_comb begin
    taken = 1'b0;
    br_tgt = cpc + AW'(imm15[0]);
    unique case (op[0])
      C_BNE: taken = (a_rs1[0] != a_rs2[0]);
      C_BEQ: taken = (a_rs1[0] == a_rs2[0]);
      C_BGE: taken = ($signed(a_rs1[0]) >= $signed(a_rs2[0]));
      C_BLT: taken = ($signed(a_rs1[0]) < $signed(a_rs2[0]));
      C_JMP: taken = 1'b1;
      default: taken = 1'b0;
    endcase
    rep_val = (rd[0] == 4'd0 && imm16[0] != 16'd0) ? {16'd0, imm16[0]} : a_rd[0];
    rep_skip = (op[0] == C_REP) && (rep_val == 32'd0);
    rep_stay = rep_act[cur_ctx_i] && (rep_left[cur_ctx_i] > 32'd1);
  end

  always_comb begin
    fetch_a = cpc;
    if (commit_o && !taken && !rep_skip && !rep_stay) fetch_a = cpc + 1'b1;
  end

  logic redirect;
  assign redirect = commit_o && (taken || rep_skip);

  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      fet_ok <= 1'b0;
      hold_v <= 2'b00;
    end else begin
      fet_ok <= !redirect && !(start_i && (start_ctx_i == cur_ctx_i));
      if (commit_o || freeze_i) begin
        hold_v <= 2'b00;
      end else if (mrd_ack_i) begin
        hold_v[pend1] <= 1'b1;
        hold_d[pend1] <= mrd_data_i;
      end
    end
  end

  always_ff @(posedge clk_i) begin
    for (int c = 0; c < N_CTX; c++) begin
      if (!rst_ni || ctx_clear_i[c]) begin
        arf[c] <= '0;
        pc[c] <= '0;
        rep_left[c] <= '0;
        rep_act[c] <= 1'b0;
        halted[c] <= IS_AC ? ctx_clear_i[c] ? 1'b0 : 1'b1 : 1'b1;
      end else begin
        if (start_i && (start_ctx_i == CTX_W'(c))) begin
          pc[c] <= AW'(start_pc_i);
          halted[c] <= 1'b0;
        end
        if (commit_o && (CTX_W'(c) == cur_ctx_i)) begin
          // Each register takes the last enabled write, in program order: slot 0 ALU, increment,
          // MV, then slot 1. Decoded per register, not as dynamic-index writes, which Yosys builds
          // as a shifter over the whole bank for each write, chained.
          for (int r = 0; r < 16; r++) begin
            for (int s = 0; s < 2; s++) begin
              if (alu_we[s] && (rd[s] == 4'(r))) arf[c][r] <= alu_r[s];
              if (is_mv[s] && inc[s] && (areg[s] == 4'(r))) arf[c][r] <= a_areg[s] + 32'd1;
              if (arf_dst_we[s] && (arf_dst_i[s] == 4'(r))) arf[c][r] <= src_v[s];
            end
          end
          if (op[0] == C_HALT) halted[c] <= 1'b1;
          if (taken) pc[c] <= br_tgt;
          else if (rep_skip) pc[c] <= cpc + AW'(2);
          else if (!rep_stay) pc[c] <= cpc + 1'b1;
          if (op[0] == C_REP && !rep_skip) begin
            rep_act[c] <= 1'b1;
            rep_left[c] <= rep_val;
          end else if (rep_act[c]) begin
            rep_left[c] <= rep_left[c] - 32'd1;
            if (!rep_stay) rep_act[c] <= 1'b0;
          end
        end
      end
    end
  end
endmodule
