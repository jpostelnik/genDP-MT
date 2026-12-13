// Blackbox interfaces of the ASAP7 srambank macros, for synthesis. The macros' own liberty files
// declare inconsistent bus types that Yosys rejects, so the ports are restated here from the
// macro Verilog: clk, ADDRESS, wd, banksel, read, write, dataout. Timing comes from the liberty
// files in syn/asap7/sta.py.
(* blackbox *) module srambank_64x4x16_6t122 (input clk, input [7:0] ADDRESS, input [15:0] wd, input banksel, input read, input write, output [15:0] dataout); endmodule
(* blackbox *) module srambank_64x4x18_6t122 (input clk, input [7:0] ADDRESS, input [17:0] wd, input banksel, input read, input write, output [17:0] dataout); endmodule
(* blackbox *) module srambank_64x4x20_6t122 (input clk, input [7:0] ADDRESS, input [19:0] wd, input banksel, input read, input write, output [19:0] dataout); endmodule
(* blackbox *) module srambank_64x4x32_6t122 (input clk, input [7:0] ADDRESS, input [31:0] wd, input banksel, input read, input write, output [31:0] dataout); endmodule
(* blackbox *) module srambank_64x4x34_6t122 (input clk, input [7:0] ADDRESS, input [33:0] wd, input banksel, input read, input write, output [33:0] dataout); endmodule
(* blackbox *) module srambank_64x4x36_6t122 (input clk, input [7:0] ADDRESS, input [35:0] wd, input banksel, input read, input write, output [35:0] dataout); endmodule
(* blackbox *) module srambank_64x4x40_6t122 (input clk, input [7:0] ADDRESS, input [39:0] wd, input banksel, input read, input write, output [39:0] dataout); endmodule
(* blackbox *) module srambank_64x4x48_6t122 (input clk, input [7:0] ADDRESS, input [47:0] wd, input banksel, input read, input write, output [47:0] dataout); endmodule
(* blackbox *) module srambank_64x4x64_6t122 (input clk, input [7:0] ADDRESS, input [63:0] wd, input banksel, input read, input write, output [63:0] dataout); endmodule
(* blackbox *) module srambank_64x4x72_6t122 (input clk, input [7:0] ADDRESS, input [71:0] wd, input banksel, input read, input write, output [71:0] dataout); endmodule
(* blackbox *) module srambank_64x4x74_6t122 (input clk, input [7:0] ADDRESS, input [73:0] wd, input banksel, input read, input write, output [73:0] dataout); endmodule
(* blackbox *) module srambank_64x4x80_6t122 (input clk, input [7:0] ADDRESS, input [79:0] wd, input banksel, input read, input write, output [79:0] dataout); endmodule
(* blackbox *) module srambank_128x4x16_6t122 (input clk, input [8:0] ADDRESS, input [15:0] wd, input banksel, input read, input write, output [15:0] dataout); endmodule
(* blackbox *) module srambank_128x4x18_6t122 (input clk, input [8:0] ADDRESS, input [17:0] wd, input banksel, input read, input write, output [17:0] dataout); endmodule
(* blackbox *) module srambank_128x4x20_6t122 (input clk, input [8:0] ADDRESS, input [19:0] wd, input banksel, input read, input write, output [19:0] dataout); endmodule
(* blackbox *) module srambank_128x4x32_6t122 (input clk, input [8:0] ADDRESS, input [31:0] wd, input banksel, input read, input write, output [31:0] dataout); endmodule
(* blackbox *) module srambank_128x4x34_6t122 (input clk, input [8:0] ADDRESS, input [33:0] wd, input banksel, input read, input write, output [33:0] dataout); endmodule
(* blackbox *) module srambank_128x4x36_6t122 (input clk, input [8:0] ADDRESS, input [35:0] wd, input banksel, input read, input write, output [35:0] dataout); endmodule
(* blackbox *) module srambank_128x4x40_6t122 (input clk, input [8:0] ADDRESS, input [39:0] wd, input banksel, input read, input write, output [39:0] dataout); endmodule
(* blackbox *) module srambank_128x4x48_6t122 (input clk, input [8:0] ADDRESS, input [47:0] wd, input banksel, input read, input write, output [47:0] dataout); endmodule
(* blackbox *) module srambank_128x4x64_6t122 (input clk, input [8:0] ADDRESS, input [63:0] wd, input banksel, input read, input write, output [63:0] dataout); endmodule
(* blackbox *) module srambank_128x4x72_6t122 (input clk, input [8:0] ADDRESS, input [71:0] wd, input banksel, input read, input write, output [71:0] dataout); endmodule
(* blackbox *) module srambank_128x4x74_6t122 (input clk, input [8:0] ADDRESS, input [73:0] wd, input banksel, input read, input write, output [73:0] dataout); endmodule
(* blackbox *) module srambank_128x4x80_6t122 (input clk, input [8:0] ADDRESS, input [79:0] wd, input banksel, input read, input write, output [79:0] dataout); endmodule
(* blackbox *) module srambank_256x4x16_6t122 (input clk, input [9:0] ADDRESS, input [15:0] wd, input banksel, input read, input write, output [15:0] dataout); endmodule
(* blackbox *) module srambank_256x4x18_6t122 (input clk, input [9:0] ADDRESS, input [17:0] wd, input banksel, input read, input write, output [17:0] dataout); endmodule
(* blackbox *) module srambank_256x4x20_6t122 (input clk, input [9:0] ADDRESS, input [19:0] wd, input banksel, input read, input write, output [19:0] dataout); endmodule
(* blackbox *) module srambank_256x4x32_6t122 (input clk, input [9:0] ADDRESS, input [31:0] wd, input banksel, input read, input write, output [31:0] dataout); endmodule
(* blackbox *) module srambank_256x4x34_6t122 (input clk, input [9:0] ADDRESS, input [33:0] wd, input banksel, input read, input write, output [33:0] dataout); endmodule
(* blackbox *) module srambank_256x4x36_6t122 (input clk, input [9:0] ADDRESS, input [35:0] wd, input banksel, input read, input write, output [35:0] dataout); endmodule
(* blackbox *) module srambank_256x4x40_6t122 (input clk, input [9:0] ADDRESS, input [39:0] wd, input banksel, input read, input write, output [39:0] dataout); endmodule
(* blackbox *) module srambank_256x4x48_6t122 (input clk, input [9:0] ADDRESS, input [47:0] wd, input banksel, input read, input write, output [47:0] dataout); endmodule
(* blackbox *) module srambank_256x4x64_6t122 (input clk, input [9:0] ADDRESS, input [63:0] wd, input banksel, input read, input write, output [63:0] dataout); endmodule
(* blackbox *) module srambank_256x4x72_6t122 (input clk, input [9:0] ADDRESS, input [71:0] wd, input banksel, input read, input write, output [71:0] dataout); endmodule
(* blackbox *) module srambank_256x4x74_6t122 (input clk, input [9:0] ADDRESS, input [73:0] wd, input banksel, input read, input write, output [73:0] dataout); endmodule
(* blackbox *) module srambank_256x4x80_6t122 (input clk, input [9:0] ADDRESS, input [79:0] wd, input banksel, input read, input write, output [79:0] dataout); endmodule
