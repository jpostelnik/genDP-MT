// Two-entry elastic register slice: all outputs registered (spec 13.5). buf_v_o and buf_o show the
// second entry, so a user can tell what the slice holds.
module gmt_skid #(
  parameter int W = 32
) (
  input  logic         clk_i,
  input  logic         rst_ni,
  input  logic         s_valid_i,
  output logic         s_ready_o,
  input  logic [W-1:0] s_data_i,
  output logic         m_valid_o,
  input  logic         m_ready_i,
  output logic [W-1:0] m_data_o,
  output logic         buf_v_o,
  output logic [W-1:0] buf_o
);
  logic [W-1:0] buf_q;
  logic         buf_v;
  always_ff @(posedge clk_i) begin
    if (!rst_ni) begin
      m_valid_o <= 1'b0;
      s_ready_o <= 1'b0;
      buf_v     <= 1'b0;
    end else begin
      s_ready_o <= 1'b1;
      if (m_ready_i || !m_valid_o) begin
        if (buf_v) begin
          m_valid_o <= 1'b1;
          m_data_o  <= buf_q;
          buf_v     <= 1'b0;
          s_ready_o <= 1'b1;
        end else begin
          m_valid_o <= s_valid_i && s_ready_o;
          m_data_o  <= s_data_i;
        end
      end else if (s_valid_i && s_ready_o) begin
        buf_q     <= s_data_i;
        buf_v     <= 1'b1;
        s_ready_o <= 1'b0;
      end else begin
        s_ready_o <= !buf_v;
      end
    end
  end
  assign buf_v_o = buf_v;
  assign buf_o   = buf_q;
endmodule
