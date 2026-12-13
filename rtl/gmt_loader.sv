// Descriptor fetch, image load, status writeback (spec 9.6, 10.3-10.6). Direct AXI, not through L1.
import gmt_pkg::*;
module gmt_loader (
  input  logic                        clk_i,
  input  logic                        rst_ni,
  // bind
  input  logic                        bind_req_i,
  input  gmt_pkg::gctx_t                        bind_ctx_i,
  input  logic [31:0]                 bind_addr_i,
  // MODE changed: an image loaded in one mode is not in every bank the other mode reads
  input  logic                        flush_i,
  output logic                        busy_o,
  output logic                        done_o,        // pulse: load finished
  output gmt_pkg::gctx_t                        done_ctx_o,
  output logic [3:0]                  done_fault_o,  // 0 ok, else fault code
  output logic                        done_nostatus_o,
  output logic                        inval_o,
  output logic [NG_CTX-1:0]            ctx_clear_o,
  // status write
  input  logic                        st_req_i,
  input  logic [31:0]                 st_addr_i,
  input  logic [255:0]                st_data_i,
  output logic                        st_done_o,
  // descriptor fields, per context
  output logic [NG_CTX-1:0][31:0]      desc_addr_o,
  output logic [NG_CTX-1:0][6:0][31:0] args_o,
  output logic [NG_CTX-1:0][31:0]      mem_base_o,
  output logic [NG_CTX-1:0][31:0]      mem_size_o,
  output logic [NG_CTX-1:0][15:0]      spm_base_o,
  output logic [NG_CTX-1:0][15:0]      spm_size_o,
  output logic [NG_CTX-1:0][15:0]      loop_base_o,
  output logic [NG_CTX-1:0][15:0]      loop_size_o,
  output logic [NG_CTX-1:0][L1_WAYS-1:0] waymask_o,
  output logic [NG_CTX-1:0][31:0]      status_addr_o,
  output logic [NG_CTX-1:0]            irq_on_done_o,
  output logic [NG_CTX-1:0][9:0]       kmode_o,
  // image write buses
  output logic [NG_CTX-1:0]            ld_ac_we_o,
  output logic [NG_CTX-1:0]            ld_ctrl_we_o,
  output logic [NG_CTX-1:0]            ld_comp_we_o,
  output logic [NG_CTX-1:0]            ld_lut_we_o,
  output logic [LD_A_W-1:0]           ld_addr_o,
  output logic [127:0]                ld_data_o,
  // AXI read client
  output logic                        ar_valid_o,
  output logic [31:0]                 ar_addr_o,
  output logic [7:0]                  ar_len_o,
  input  logic                        ar_ready_i,
  input  logic                        r_valid_i,
  input  logic [127:0]                r_data_i,
  input  logic                        r_last_i,
  input  logic                        r_err_i,
  output logic                        r_ready_o,
  // AXI write client
  output logic                        aw_valid_o,
  output logic [31:0]                 aw_addr_o,
  output logic [7:0]                  aw_len_o,
  input  logic                        aw_ready_i,
  output logic                        w_valid_o,
  output logic [127:0]                w_data_o,
  output logic [15:0]                 w_strb_o,
  output logic                        w_last_o,
  input  logic                        w_ready_i,
  input  logic                        b_valid_i
);
  function automatic gmt_pkg::ctx_t lctx(input gmt_pkg::gctx_t g);   // the context within its slice
    lctx = CTX_W'(int'(g) % N_CTX);
  endfunction
  gmt_pkg::ld_e state;

  gmt_pkg::gctx_t        cx;
  logic [31:0] daddr;
  logic [15:0][31:0] dw;   // descriptor words
  logic [7:0][31:0]  hw;   // image header words
  logic [2:0]  idx;        // beat index while reading small blocks
  logic [3:0]  fcode;
  logic        nostatus;
  logic        err_seen;

  // resident image per context
  logic [NG_CTX-1:0]        img_v;
  logic [NG_CTX-1:0][15:0]  img_kid;
  logic [NG_CTX-1:0][31:0]  img_addr;

  // ---- AR generator: bursts up to 16 beats, never crossing 4 KB
  logic [31:0] g_addr;
  logic [15:0] g_left;
  logic [8:0]  to4k;
  logic [15:0] g_burst;
  assign to4k = 9'd256 - {1'b0, g_addr[11:4]};
  always_comb begin
    g_burst = (g_left > 16'd16) ? 16'd16 : g_left;
    if ({7'd0, to4k} < g_burst) g_burst = {7'd0, to4k};
  end
  assign ar_valid_o = (g_left != 16'd0);
  assign ar_addr_o = g_addr;
  assign ar_len_o = 8'(g_burst - 16'd1);
  logic ar_fire;
  assign ar_fire = ar_valid_o && ar_ready_i;

  // ---- payload walker
  logic [1:0]  sec;
  logic [15:0] sec_left;
  logic [LD_A_W-1:0] sec_idx;
  logic [127:0] beat;
  logic        beat_v;
  logic [2:0]  beat_i;     // item within beat
  logic [15:0] n_ac, n_ctrl, n_comp, n_lut;
  logic [31:0] h_total;
  assign n_ac = hw[2][15:0];
  assign n_ctrl = hw[3][15:0];
  assign n_comp = hw[4][15:0];
  assign n_lut = hw[5][15:0];

  function automatic logic [31:0] pad16(input logic [31:0] n);
    pad16 = (n + 32'd15) & 32'hfffffff0;
  endfunction
  assign h_total = 32'd32 + pad16(hw[2] << 3) + pad16(hw[3] << 3) + (hw[4] << 4) + pad16(hw[5] << 1);

  logic hdr_ok;
  assign hdr_ok = (hw[0] == 32'h474D5449) && (hw[2] <= 32'(AC_CTRL_WORDS)) && (hw[3] <= 32'(CTRL_WORDS)) &&
                  (hw[4] <= 32'(COMP_WORDS)) && (hw[5] <= 32'(LUT_ENTRIES)) && (h_total == dw[3]) &&
                  (dw[2][3:0] == 4'd0);

  // items per beat by section: AC 2, CTRL 2, COMP 1, LUT 8
  logic [3:0] per_beat;
  always_comb begin
    unique case (sec)
      2'd0, 2'd1: per_beat = 4'd2;
      2'd2: per_beat = 4'd1;
      default: per_beat = 4'd8;
    endcase
  end
  logic emit;
  assign emit = (state == L_LOAD) && beat_v && (sec_left != 16'd0);

  assign r_ready_o = (state == L_DESC) || (state == L_HDR) || (state == L_DRAIN) ||
                     ((state == L_LOAD) && !beat_v);

  logic [127:0] item;
  always_comb begin
    unique case (sec)
      2'd0, 2'd1: item = {64'd0, beat_i[0] ? beat[127:64] : beat[63:0]};
      2'd2: item = beat;
      default: item = {112'd0, beat[16*beat_i +: 16]};
    endcase
  end

  assign busy_o = (state != L_IDLE);

  logic all_loaded;
  assign all_loaded = (sec == 2'd3) && (sec_left == 16'd0);

  // status write
  logic [1:0] st_beat;
  logic [255:0] st_q;
  assign aw_valid_o = (state == L_ST_AW);
  assign aw_addr_o = daddr;
  assign aw_len_o = 8'd1;
  assign w_valid_o = (state == L_ST_W);
  assign w_data_o = st_beat[0] ? st_q[255:128] : st_q[127:0];
  assign w_strb_o = 16'hffff;
  assign w_last_o = st_beat[0];

  always_ff @(posedge clk_i) begin
    done_o <= 1'b0;
    inval_o <= 1'b0;
    ctx_clear_o <= '0;
    st_done_o <= 1'b0;
    ld_ac_we_o <= '0;
    ld_ctrl_we_o <= '0;
    ld_comp_we_o <= '0;
    ld_lut_we_o <= '0;
    if (!rst_ni) begin
      state <= L_IDLE;
      g_left <= '0;
      img_v <= '0;
      beat_v <= 1'b0;
      err_seen <= 1'b0;
      kmode_o <= '0;
      irq_on_done_o <= '0;
      waymask_o <= '0;
      mem_base_o <= '0;
      mem_size_o <= '0;
      spm_base_o <= '0;
      spm_size_o <= '0;
      loop_base_o <= '0;
      loop_size_o <= '0;
      args_o <= '0;
      status_addr_o <= '0;
      desc_addr_o <= '0;
      fcode <= '0;
      nostatus <= 1'b0;
    end else begin
      if (ar_fire) begin
        g_addr <= g_addr + {12'd0, g_burst, 4'd0};
        g_left <= g_left - g_burst;
      end
      unique case (state)
        L_IDLE: begin
          err_seen <= 1'b0;
          if (st_req_i) begin
            daddr <= {st_addr_i[31:5], 5'd0};
            st_q <= st_data_i;
            state <= L_ST_AW;
            st_beat <= 2'd0;
          end else if (bind_req_i) begin
            cx <= bind_ctx_i;
            g_addr <= {bind_addr_i[31:6], 6'd0};   // a 64-byte burst must not cross 4 KB
            g_left <= 16'd4;
            desc_addr_o[bind_ctx_i] <= bind_addr_i;
            idx <= 3'd0;
            state <= L_DESC;
            fcode <= F_NONE;
            nostatus <= 1'b0;
          end
        end
        L_DESC: begin
          if (r_valid_i) begin
            dw[{idx[1:0], 2'd0} + 0] <= r_data_i[31:0];
            dw[{idx[1:0], 2'd0} + 1] <= r_data_i[63:32];
            dw[{idx[1:0], 2'd0} + 2] <= r_data_i[95:64];
            dw[{idx[1:0], 2'd0} + 3] <= r_data_i[127:96];
            idx <= idx + 3'd1;
            if (r_err_i) err_seen <= 1'b1;
            if (r_last_i) state <= L_CHECK;
          end
        end
        L_CHECK: begin
          if (err_seen) begin
            fcode <= F_AXI_ERR;
            nostatus <= 1'b1;
            state <= L_FAIL;
          end else if (dw[0] != 32'h474D5431) begin
            fcode <= F_IMAGE;
            nostatus <= 1'b1;
            state <= L_FAIL;
          end else begin
            for (int a = 0; a < 7; a++) args_o[cx][a] <= dw[8 + a];
            mem_base_o[cx] <= dw[4];
            mem_size_o[cx] <= dw[5];
            spm_base_o[cx] <= (dw[6][31:16] == 16'd0) ? 16'(int'(lctx(cx)) * (SPM_BANK_WORDS / N_CTX)) : dw[6][15:0];
            spm_size_o[cx] <= (dw[6][31:16] == 16'd0) ? 16'(SPM_BANK_WORDS / N_CTX) : dw[6][31:16];
            loop_base_o[cx] <= (dw[7][31:16] == 16'd0) ? 16'(int'(lctx(cx)) * (LOOP_WORDS / N_CTX)) : dw[7][15:0];
            loop_size_o[cx] <= (dw[7][31:16] == 16'd0) ? 16'(LOOP_WORDS / N_CTX) : dw[7][31:16];
            waymask_o[cx] <= L1_WAYS'(dw[1][23:20]);
            status_addr_o[cx] <= dw[15];
            irq_on_done_o[cx] <= dw[1][16];
            if (!dw[1][18]) inval_o <= 1'b1;
            if (img_v[cx] && (img_kid[cx] == dw[1][15:0]) && (img_addr[cx] == dw[2]) && !dw[1][17]) begin
              state <= L_FIN;
            end else begin
              g_addr <= dw[2];
              g_left <= 16'd2;
              idx <= 3'd0;
              img_v[cx] <= 1'b0;
              state <= L_HDR;
            end
          end
        end
        L_HDR: begin
          if (r_valid_i) begin
            hw[{idx[0], 2'd0} + 0] <= r_data_i[31:0];
            hw[{idx[0], 2'd0} + 1] <= r_data_i[63:32];
            hw[{idx[0], 2'd0} + 2] <= r_data_i[95:64];
            hw[{idx[0], 2'd0} + 3] <= r_data_i[127:96];
            idx <= idx + 3'd1;
            if (r_err_i) err_seen <= 1'b1;
            if (r_last_i && idx[0]) state <= L_HCHK;
          end
        end
        L_HCHK: begin
          if (err_seen) begin
            fcode <= F_AXI_ERR;
            state <= L_FAIL;
          end else if (!hdr_ok) begin
            fcode <= F_IMAGE;
            state <= L_FAIL;
          end else begin
            g_addr <= dw[2] + 32'd32;
            g_left <= 16'((dw[3] - 32'd32) >> 4);
            sec <= 2'd0;
            sec_left <= n_ac;
            sec_idx <= '0;
            beat_i <= '0;
            beat_v <= 1'b0;
            state <= L_LOAD;
          end
        end
        L_LOAD: begin
          if (r_valid_i && r_ready_o) begin
            beat <= r_data_i;
            beat_v <= 1'b1;
            beat_i <= '0;
            if (r_err_i) err_seen <= 1'b1;
          end
          if (emit) begin
            ld_addr_o <= sec_idx;
            ld_data_o <= item;
            unique case (sec)
              2'd0: ld_ac_we_o[cx] <= 1'b1;
              2'd1: ld_ctrl_we_o[cx] <= 1'b1;
              2'd2: ld_comp_we_o[cx] <= 1'b1;
              default: ld_lut_we_o[cx] <= 1'b1;
            endcase
            sec_idx <= sec_idx + 1'b1;
            sec_left <= sec_left - 16'd1;
            beat_i <= beat_i + 3'd1;
            if ((4'(beat_i) + 4'd1 == per_beat) || (sec_left == 16'd1)) beat_v <= 1'b0;
          end else if (sec_left == 16'd0 && !all_loaded) begin
            sec <= sec + 2'd1;
            sec_idx <= '0;
            unique case (sec)
              2'd0: sec_left <= n_ctrl;
              2'd1: sec_left <= n_comp;
              default: sec_left <= n_lut;
            endcase
          end
          if (all_loaded) begin
            beat_v <= 1'b0;
            state <= L_DRAIN;
          end
        end
        L_DRAIN: begin
          // padding beats, if any, have already been consumed by the walker
          if (g_left == 16'd0) begin
            if (err_seen) begin
              fcode <= F_AXI_ERR;
              state <= L_FAIL;
            end else begin
              img_v[cx] <= 1'b1;
              img_kid[cx] <= dw[1][15:0];
              img_addr[cx] <= dw[2];
              kmode_o[cx] <= hw[1][25:16];
              state <= L_FIN;
            end
          end
        end
        L_FIN: begin
          ctx_clear_o[cx] <= 1'b1;
          done_o <= 1'b1;
          done_ctx_o <= cx;
          done_fault_o <= F_NONE;
          done_nostatus_o <= 1'b0;
          state <= L_IDLE;
        end
        L_FAIL: begin
          if (g_left == 16'd0) begin
            done_o <= 1'b1;
            done_ctx_o <= cx;
            done_fault_o <= fcode;
            done_nostatus_o <= nostatus;
            state <= L_IDLE;
          end
        end
        L_ST_AW: if (aw_ready_i) state <= L_ST_W;
        L_ST_W: begin
          if (w_ready_i) begin
            st_beat <= st_beat + 2'd1;
            if (st_beat[0]) state <= L_ST_B;
          end
        end
        L_ST_B: begin
          if (b_valid_i) begin
            st_done_o <= 1'b1;
            state <= L_IDLE;
          end
        end
        default: state <= L_IDLE;
      endcase
      if (flush_i) img_v <= '0;
    end
  end
endmodule
