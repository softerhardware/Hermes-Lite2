// 512 x 9 fine sine ROM with two clocks of read latency.
//
// The read register becomes the M9K address register and q becomes the M9K
// output register, so sincos.v connects its unregistered address here. Without
// the output register, the M9K read feeding the sincos multipliers is the
// slowest path on clock_153p6MHz.

module finerom (
  address,
  clock,
  q);

  parameter init_file = "missing.txt";

  input [8:0]  address;
  input   clock;
  output reg [8:0]  q;

  reg [8:0] rom[511:0];
  reg [8:0] q_rd;

  initial
  begin
    $readmemb(init_file, rom);
  end

  always @ (posedge clock)
  begin
    q_rd <= rom[address];
    q    <= q_rd;
  end

endmodule
