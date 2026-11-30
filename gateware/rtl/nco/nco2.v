
`timescale 1us/1ns

module nco2 (
  state,
  clk_2x,
  clk,
  rst,
  phi0,
  phi1,
  cos,
  sin
);

input             state;
input             clk_2x;
input             clk;
input             rst;
input     [31:0]  phi0;
input     [31:0]  phi1;
output    [18:0]  sin;
output    [18:0]  cos;

logic [31:0]      angle0 = 32'h00;
logic [31:0]      angle1 = 32'h00;

parameter         CALCTYPE = 0;

// The increment for the next clk_2x cycle is selected a cycle early, into a
// register: angle1's adder then starts from registers only, and state's
// fanout leaves the 153.6 MHz carry path. state toggles every cycle, so the
// increment for the next cycle is phi0 when state is 1 now, phi1 when it is 0.
logic [31:0]      phi_next = 32'h00;

always @(posedge clk_2x) begin
  phi_next <= state ? phi0 : phi1;
  angle1   <= angle0 + phi_next;
  angle0   <= rst ? 32'h00 : angle1;
end

sincos #(.CALCTYPE(CALCTYPE)) sincos_i (
  .clk(clk_2x),
  .angle(angle1[31:12]),
  .cos(cos),
  .sin(sin)
);

endmodule


