// Compute slot decode (spec 5.4, 5.5): operands read, and legality. Combinational.
// It sits at the head of the issue path, so it is written flat: the operand-use lookups are one
// case per code, and rm_o is six one-hot decoders and an OR tree, not a chain of shifts and ORs.
import gmt_pkg::*;
module gmt_slot_dec (
  input  logic [SLOT_W-1:0] slot_i,
  output logic [63:0]       rm_o,
  output logic              bad_o
);
  // Local, not in gmt_pkg: Yosys mis-sizes the result of a package function.
  // which of in0..in3 an ALU A operation reads
  function automatic logic [3:0] uses_a(input logic [4:0] op);
    case (op)
      OP_ADD, OP_SUB, OP_MUL, OP_CARRY, OP_BORROW, OP_MAX, OP_MIN, OP_MATCH: uses_a = 4'b0011;
      OP_LSH16, OP_RSH16, OP_COPY, OP_LOG2, OP_LOGSUM, OP_ABS:               uses_a = 4'b0001;
      OP_CMPGT, OP_CMPEQ:                                                    uses_a = 4'b1111;
      default:                                                               uses_a = 4'b0000;
    endcase
  endfunction

  // which of in4, in5 an ALU B operation reads
  function automatic logic [1:0] uses_b(input logic [4:0] op);
    case (op)
      OP_ADD, OP_SUB, OP_CARRY, OP_BORROW, OP_MAX, OP_MIN: uses_b = 2'b11;
      OP_LSH16, OP_RSH16, OP_COPY, OP_ABS:                 uses_b = 2'b01;
      default:                                             uses_b = 2'b00;
    endcase
  endfunction

  // Section 5.4 legality: pos 0 = ALU A, 1 = ALU B, 2 = ALU C
  function automatic logic op_legal(input logic [4:0] op, input logic [1:0] pos,
                                    input logic [1:0] fmt);
    logic ok;
    ok = 1'b0;
    if (op == OP_ADD || op == OP_SUB || op == OP_MAX || op == OP_MIN || op == OP_LSH16 ||
        op == OP_RSH16 || op == OP_COPY || op == OP_NOP || op == OP_ABS) ok = 1'b1;
    if (op == OP_MUL || op == OP_CMPGT || op == OP_CMPEQ) ok = (pos == 2'd0);
    if (op == OP_CARRY || op == OP_BORROW) ok = (fmt != FMT_F16);
    if (op == OP_MATCH) ok = (pos == 2'd0) && (fmt != FMT_F16);
    if (op == OP_LOG2 || op == OP_LOGSUM) ok = (pos == 2'd0) && (fmt == FMT_I32);
    if (op == OP_ACC) ok = (pos == 2'd1);
    if (op == OP_HMAX || op == OP_PACK) ok = (pos == 2'd2);
    op_legal = ok;
  endfunction

  // Section 5.5 legality
  function automatic logic wr_legal(input logic [5:0] a);
    wr_legal = (a <= A_SQ) || (a == A_SLAST) || (a == A_SW0) || (a == A_SW1);
  endfunction


  logic [4:0] op0, op1, op2;
  logic [1:0] fmt;
  logic [5:0] out;
  logic [3:0] ua;
  logic [1:0] ub;
  logic       on;
  logic [5:0][5:0] fld;   // in0..in5
  logic [5:0]      en;    // that operand is read
  assign fmt = slot_i[58:57];
  assign op0 = slot_i[56:52];
  assign op1 = slot_i[51:47];
  assign op2 = slot_i[46:42];
  assign out = slot_i[5:0];
  assign on  = (op2 != OP_NOP);
  always_comb begin
    ua = uses_a(op0);
    ub = uses_b(op1);
    fld = {slot_i[11:6], slot_i[17:12], slot_i[23:18], slot_i[29:24], slot_i[35:30], slot_i[41:36]};
    en  = {6{on}} & {ub, ua};
    for (int k = 0; k < 64; k++) begin
      rm_o[k] = ((en[0] && fld[0] == 6'(k)) || (en[1] && fld[1] == 6'(k))) ||
                ((en[2] && fld[2] == 6'(k)) || (en[3] && fld[3] == 6'(k))) ||
                ((en[4] && fld[4] == 6'(k)) || (en[5] && fld[5] == 6'(k)));
    end
    bad_o = 1'b0;
    if (on) begin
      if (!op_legal(op0, 2'd0, fmt) || !op_legal(op1, 2'd1, fmt) || !op_legal(op2, 2'd2, fmt)) bad_o = 1'b1;
      if (rm_o[63:43] != 21'd0) bad_o = 1'b1;
      if (!wr_legal(out)) bad_o = 1'b1;
    end
  end
endmodule
