// ASAP7 mapping of the single-port SRAM wrapper (spec 13.5). This is the physical setup's copy of
// rtl/gmt_sram_1rw.sv: syn/asap7/run.sh reads it instead. Same contract: one access per cycle, read
// data valid the next cycle and held until the next read, MASK_W write-enable groups.
//
// ASAP7 srambank macros hold 256, 512, or 1024 words of 16 to 80 bits. They have no write mask, and
// they hold their output until their own next read, which is what this wrapper promises. So each mask
// group gets its own column of macros, memories deeper than 1024 words tile in depth, and memories
// shallower than MIN_WORDS stay flops, because a macro would be mostly empty.
module gmt_sram_1rw #(
  parameter int WORDS  = 512,
  parameter int WIDTH  = 32,
  parameter int MASK_W = 1
) (
  input  logic                     clk_i,
  input  logic                     en_i,
  input  logic                     we_i,
  input  logic [MASK_W-1:0]        wmask_i,
  input  logic [$clog2(WORDS)-1:0] addr_i,
  input  logic [WIDTH-1:0]         wdata_i,
  output logic [WIDTH-1:0]         rdata_o
);
  localparam int MIN_WORDS = 256;
  localparam int G = WIDTH / MASK_W;

  if (WORDS < MIN_WORDS) begin : g_flops
    logic [WIDTH-1:0] mem [WORDS];
    always_ff @(posedge clk_i) begin
      if (en_i) begin
        if (we_i) begin
          for (int k = 0; k < MASK_W; k++) begin
            if (wmask_i[k]) mem[addr_i][k*G +: G] <= wdata_i[k*G +: G];
          end
        end else begin
          rdata_o <= mem[addr_i];
        end
      end
    end
  end else begin : g_macros
    localparam int AW  = $clog2(WORDS);
    localparam int MD  = (WORDS <= 256) ? 256 : (WORDS <= 512) ? 512 : 1024;  // macro depth
    localparam int MAW = $clog2(MD);
    localparam int ND  = (WORDS + MD - 1) / MD;                                // macros in depth
    localparam int TW  = (ND > 1) ? $clog2(ND) : 1;
    // Macro width: the narrowest that holds a mask group, or 64-bit pieces for wider groups
    localparam int PW  = (G <= 16) ? 16 : (G <= 18) ? 18 : (G <= 20) ? 20 : (G <= 32) ? 32 : (G <= 34) ? 34 : (G <= 36) ? 36 : (G <= 40) ? 40 : (G <= 48) ? 48 : (G <= 64) ? 64 : (G <= 72) ? 72 : (G <= 74) ? 74 : (G <= 80) ? 80 : 64;
    localparam int NP  = (G + PW - 1) / PW;                                    // pieces per group

    logic [MAW-1:0] maddr;
    logic [TW-1:0]  tile, rd_tile_q;
    logic [ND*WIDTH-1:0] qt;  // flat: Yosys cannot part-select a 2-D array from nested generates
    assign maddr = addr_i[MAW-1:0];
    if (ND > 1) begin : g_tile
      assign tile = addr_i[AW-1:MAW];
    end else begin : g_one
      assign tile = '0;
    end
    // Each macro holds its last read, so remember which tile that was
    always_ff @(posedge clk_i) if (en_i && !we_i) rd_tile_q <= tile;

    for (genvar t = 0; t < ND; t++) begin : g_t
      for (genvar k = 0; k < MASK_W; k++) begin : g_k
        for (genvar p = 0; p < NP; p++) begin : g_p
          localparam int LO = k * G + p * PW;
          localparam int N  = (G - p * PW < PW) ? (G - p * PW) : PW;
          logic [PW-1:0] wd, q;
          assign wd = PW'(wdata_i[LO +: N]);
          gmt_asap7_srambank #(.WORDS(MD), .WIDTH(PW)) u_bank (
            .clk(clk_i), .ADDRESS(maddr), .wd(wd), .banksel(en_i && (tile == TW'(t))),
            .read(!we_i), .write(we_i && wmask_i[k]), .dataout(q));
          assign qt[t * WIDTH + LO +: N] = q[N-1:0];
        end
      end
    end
    assign rdata_o = qt[rd_tile_q * WIDTH +: WIDTH];
  end
endmodule

// Picks the ASAP7 srambank macro of one shape. srambank_RRRx4xWW holds 4 * RRR words of WW bits.
module gmt_asap7_srambank #(
  parameter int WORDS = 512,
  parameter int WIDTH = 32
) (
  input  logic                     clk,
  input  logic [$clog2(WORDS)-1:0] ADDRESS,
  input  logic [WIDTH-1:0]         wd,
  input  logic                     banksel,
  input  logic                     read,
  input  logic                     write,
  output logic [WIDTH-1:0]         dataout
);
  if (WORDS == 256 && WIDTH == 16) begin : g_64x16
    srambank_64x4x16_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 18) begin : g_64x18
    srambank_64x4x18_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 20) begin : g_64x20
    srambank_64x4x20_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 32) begin : g_64x32
    srambank_64x4x32_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 34) begin : g_64x34
    srambank_64x4x34_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 36) begin : g_64x36
    srambank_64x4x36_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 40) begin : g_64x40
    srambank_64x4x40_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 48) begin : g_64x48
    srambank_64x4x48_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 64) begin : g_64x64
    srambank_64x4x64_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 72) begin : g_64x72
    srambank_64x4x72_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 74) begin : g_64x74
    srambank_64x4x74_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 256 && WIDTH == 80) begin : g_64x80
    srambank_64x4x80_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 16) begin : g_128x16
    srambank_128x4x16_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 18) begin : g_128x18
    srambank_128x4x18_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 20) begin : g_128x20
    srambank_128x4x20_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 32) begin : g_128x32
    srambank_128x4x32_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 34) begin : g_128x34
    srambank_128x4x34_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 36) begin : g_128x36
    srambank_128x4x36_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 40) begin : g_128x40
    srambank_128x4x40_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 48) begin : g_128x48
    srambank_128x4x48_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 64) begin : g_128x64
    srambank_128x4x64_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 72) begin : g_128x72
    srambank_128x4x72_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 74) begin : g_128x74
    srambank_128x4x74_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 512 && WIDTH == 80) begin : g_128x80
    srambank_128x4x80_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 16) begin : g_256x16
    srambank_256x4x16_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 18) begin : g_256x18
    srambank_256x4x18_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 20) begin : g_256x20
    srambank_256x4x20_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 32) begin : g_256x32
    srambank_256x4x32_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 34) begin : g_256x34
    srambank_256x4x34_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 36) begin : g_256x36
    srambank_256x4x36_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 40) begin : g_256x40
    srambank_256x4x40_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 48) begin : g_256x48
    srambank_256x4x48_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 64) begin : g_256x64
    srambank_256x4x64_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 72) begin : g_256x72
    srambank_256x4x72_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 74) begin : g_256x74
    srambank_256x4x74_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else if (WORDS == 1024 && WIDTH == 80) begin : g_256x80
    srambank_256x4x80_6t122 u_m (.clk, .ADDRESS, .wd, .banksel, .read, .write, .dataout);
  end else begin : g_none
    initial $fatal(1, "gmt_asap7_srambank: no ASAP7 macro of %0d x %0d", WORDS, WIDTH);
  end
endmodule
