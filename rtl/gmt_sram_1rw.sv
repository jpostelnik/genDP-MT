// Single-port SRAM wrapper, the only memory primitive (spec 13.5). One access per cycle, read
// data valid the next cycle and held until the next read. MASK_W write-enable groups.
//
// With GMT_MACROS defined (flow/genus.tcl and flow/genus_block.tcl define it), each geometry of the
// default config is an ARM CLN22ULL macro from flow/gen_macros.sh, and any other geometry stays
// flops. Without it (Verilator, Yosys) every instance is flops. The macros keep the same contract:
// their controls are active low, q changes only on a read (a write or an idle cycle holds it), and
// they have only a bit-write mask, so each group drives its G bits. A write with every group masked
// off disables the macro, so it is neither a write nor a read, as here.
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
  localparam int G = WIDTH / MASK_W;

`ifdef GMT_MACROS
  // Margin and assist pins at the compilers' 0.8 V defaults (their READMEs): EMA 100, EMAW 01,
  // EMAS 0, RAWL 0, RAWLM 00, WABL 1; WABLM 01 on the register files, 00 on the SRAM.
  localparam logic [2:0] EMA  = 3'b100;
  localparam logic [1:0] EMAW = 2'b01;
  logic             cen_n, we_n;
  logic [WIDTH-1:0] bwen_n;
  assign cen_n = !(en_i && (!we_i || (|wmask_i)));
  assign we_n  = !we_i;
  for (genvar k = 0; k < MASK_W; k++) begin : g_bw
    assign bwen_n[k*G +: G] = {G{!wmask_i[k]}};
  end

  if (WORDS == 256 && WIDTH == 128 && MASK_W == 16) begin : g_mac          // L1 data
    gmt_rf256x128wm u_mac (.clk(clk_i), .cen(cen_n), .gwen(we_n), .wen(bwen_n), .a(addr_i),
      .d(wdata_i), .q(rdata_o), .ema(EMA), .emaw(EMAW), .emas(1'b0), .ret1n(1'b1), .wabl(1'b1),
      .wablm(2'b01), .rawl(1'b0), .rawlm(2'b00));
  end else if (WORDS == 64 && WIDTH == 64 && MASK_W == 4) begin : g_mac     // L1 tags
    gmt_rf64x64wm u_mac (.clk(clk_i), .cen(cen_n), .gwen(we_n), .wen(bwen_n), .a(addr_i),
      .d(wdata_i), .q(rdata_o), .ema(EMA), .emaw(EMAW), .emas(1'b0), .ret1n(1'b1), .wabl(1'b1),
      .wablm(2'b01), .rawl(1'b0), .rawlm(2'b00));
  end else if (WORDS == 512 && WIDTH == 32 && MASK_W == 2) begin : g_mac    // PE SPM
    gmt_rf512x32wm u_mac (.clk(clk_i), .cen(cen_n), .gwen(we_n), .wen(bwen_n), .a(addr_i),
      .d(wdata_i), .q(rdata_o), .ema(EMA), .emaw(EMAW), .emas(1'b0), .ret1n(1'b1), .wabl(1'b1),
      .wablm(2'b01), .rawl(1'b0), .rawlm(2'b00));
  end else if (WORDS == 256 && WIDTH == 64 && MASK_W == 1) begin : g_mac    // PE control code
    gmt_rf256x64 u_mac (.clk(clk_i), .cen(cen_n), .wen(we_n), .a(addr_i), .d(wdata_i),
      .q(rdata_o), .ema(EMA), .emaw(EMAW), .emas(1'b0), .ret1n(1'b1), .wabl(1'b1), .wablm(2'b01),
      .rawl(1'b0), .rawlm(2'b00));
  end else if (WORDS == 32 && WIDTH == 128 && MASK_W == 1) begin : g_mac    // PE compute code
    gmt_rf32x128 u_mac (.clk(clk_i), .cen(cen_n), .wen(we_n), .a(addr_i), .d(wdata_i),
      .q(rdata_o), .ema(EMA), .emaw(EMAW), .emas(1'b0), .ret1n(1'b1), .wabl(1'b1), .wablm(2'b01),
      .rawl(1'b0), .rawlm(2'b00));
  end else if (WORDS == 256 && WIDTH == 16 && MASK_W == 1) begin : g_mac    // PE LUT
    gmt_rf256x16 u_mac (.clk(clk_i), .cen(cen_n), .wen(we_n), .a(addr_i), .d(wdata_i),
      .q(rdata_o), .ema(EMA), .emaw(EMAW), .emas(1'b0), .ret1n(1'b1), .wabl(1'b1), .wablm(2'b01),
      .rawl(1'b0), .rawlm(2'b00));
  end else if (WORDS == 512 && WIDTH == 64 && MASK_W == 1) begin : g_mac    // AC control code
    gmt_rf512x64 u_mac (.clk(clk_i), .cen(cen_n), .wen(we_n), .a(addr_i), .d(wdata_i),
      .q(rdata_o), .ema(EMA), .emaw(EMAW), .emas(1'b0), .ret1n(1'b1), .wabl(1'b1), .wablm(2'b01),
      .rawl(1'b0), .rawlm(2'b00));
  end else if (WORDS == 3072 && WIDTH == 32 && MASK_W == 1) begin : g_mac   // loop FIFO
    gmt_sp3072x32 u_mac (.clk(clk_i), .cen(cen_n), .gwen(we_n), .a(addr_i), .d(wdata_i),
      .q(rdata_o), .stov(1'b0), .ema(EMA), .emaw(EMAW), .emas(1'b0), .ret1n(1'b1), .wabl(1'b1),
      .wablm(2'b00), .rawl(1'b0), .rawlm(2'b00));
  end else
`endif
  if (1) begin : g_flops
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
  end
endmodule
