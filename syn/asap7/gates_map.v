// Direct map of Yosys's simple gates onto ASAP7 cells, for MAPPER=yosys in syn/asap7/run.sh: the
// mapping without ABC. Gate for gate, with no restructuring and no sizing, so timing from it is
// pessimistic. syn/asap7/buftree.py adds buffers on high-fanout nets afterwards.
// run.sh replaces @S@ with the threshold-voltage suffix: R, L, or SL.
module \$_NOT_ (input A, output Y);
  INVx2_ASAP7_6t_@S@ _TECHMAP_REPLACE_ (.A(A), .Y(Y));
endmodule

module \$_BUF_ (input A, output Y);
  BUFx2_ASAP7_6t_@S@ _TECHMAP_REPLACE_ (.A(A), .Y(Y));
endmodule

module \$_AND_ (input A, input B, output Y);
  AND2x2_ASAP7_6t_@S@ _TECHMAP_REPLACE_ (.A(A), .B(B), .Y(Y));
endmodule

module \$_OR_ (input A, input B, output Y);
  OR2x2_ASAP7_6t_@S@ _TECHMAP_REPLACE_ (.A(A), .B(B), .Y(Y));
endmodule

module \$_XOR_ (input A, input B, output Y);
  XOR2x2_ASAP7_6t_@S@ _TECHMAP_REPLACE_ (.A(A), .B(B), .Y(Y));
endmodule

module \$_XNOR_ (input A, input B, output Y);
  XNOR2x2_ASAP7_6t_@S@ _TECHMAP_REPLACE_ (.A(A), .B(B), .Y(Y));
endmodule

module \$_NAND_ (input A, input B, output Y);
  NAND2x1_ASAP7_6t_@S@ _TECHMAP_REPLACE_ (.A(A), .B(B), .Y(Y));
endmodule

module \$_NOR_ (input A, input B, output Y);
  NOR2x1_ASAP7_6t_@S@ _TECHMAP_REPLACE_ (.A(A), .B(B), .Y(Y));
endmodule

module \$_ANDNOT_ (input A, input B, output Y);
  wire bn;
  INVx2_ASAP7_6t_@S@ u_n (.A(B), .Y(bn));
  AND2x2_ASAP7_6t_@S@ u_g (.A(A), .B(bn), .Y(Y));
endmodule

module \$_ORNOT_ (input A, input B, output Y);
  wire bn;
  INVx2_ASAP7_6t_@S@ u_n (.A(B), .Y(bn));
  OR2x2_ASAP7_6t_@S@ u_g (.A(A), .B(bn), .Y(Y));
endmodule

// ASAP7 has no 2:1 mux: Y = S ? B : A as AO22 with an inverted select
module \$_MUX_ (input A, input B, input S, output Y);
  wire sn;
  INVx2_ASAP7_6t_@S@ u_n (.A(S), .Y(sn));
  AO22x2_ASAP7_6t_@S@ u_g (.A1(A), .A2(sn), .B1(B), .B2(S), .Y(Y));
endmodule

module \$_NMUX_ (input A, input B, input S, output Y);
  wire sn;
  INVx2_ASAP7_6t_@S@ u_n (.A(S), .Y(sn));
  AOI22xp5_ASAP7_6t_@S@ u_g (.A1(A), .A2(sn), .B1(B), .B2(S), .Y(Y));
endmodule
