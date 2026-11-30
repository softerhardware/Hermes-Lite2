// cic_s1 bench: the production receiver_nco of receiver_ciconly.v, built
// with CIC_SHARED as in hl2b5up_cicfir, so its outputs are the first CIC
// stage (N=4, R=16) and its own strobe counter. From the first clock,
// mixdata_I/Q replay stim.mem ({I, Q}, 18 bits each, hex), then hold 0.
//
// After every strobe the bench logs the new output to out.txt, one line per
// strobe: "<clock of the strobe> <I> <Q>". It also counts output changes on
// any other clock edge (hold_violations): cic_fir_shared reads the outputs
// up to 12 clocks after the strobe, so they must hold for the whole frame.

`timescale 1ps/1ps

module tb_cic_s1 #(
  parameter STIM_LEN = 4096
) (
  output logic        clk,
  output logic [31:0] clk_count,
  output logic [31:0] strobes,
  output logic [31:0] hold_violations,
  output logic        done
);

  initial clk = 1'b0;
  always #6510 clk = ~clk;                  // 76.8 MHz (13.02 ns)

  logic [35:0] stim [0:STIM_LEN-1];
  initial $readmemh("stim.mem", stim);

  logic signed [17:0] mix_i = 18'sd0, mix_q = 18'sd0;
  initial begin
    clk_count       = 32'd0;
    strobes         = 32'd0;
    hold_violations = 32'd0;
    done            = 1'b0;
  end

  always @(posedge clk) begin
    clk_count <= clk_count + 32'd1;
    {mix_i, mix_q} <= (clk_count < STIM_LEN) ? stim[clk_count] : 36'd0;
  end

  wire               cic_strobe;
  wire signed [17:0] cic_i, cic_q;
  wire               out_strobe;
  wire signed [23:0] out_i, out_q;
  wire [33:0]        debug;

  receiver_nco dut (
    .rst_all    (1'b0),
    .clock      (clk),
    .clock_2x   (1'b0),
    .rate       (6'd0),
    .mixdata_I  (mix_i),
    .mixdata_Q  (mix_q),
    .out_strobe (out_strobe),
    .out_data_I (out_i),
    .out_data_Q (out_q),
    .debug      (debug),
    .cic_strobe (cic_strobe),
    .cic_i      (cic_i),
    .cic_q      (cic_q),
    .shr_strobe (1'b0),
    .shr_i      (24'sd0),
    .shr_q      (24'sd0)
  );

  integer fd;
  initial fd = $fopen("out.txt", "w");

  logic               strobe_d = 1'b0;
  logic signed [17:0] last_i = 18'sd0, last_q = 18'sd0;
  logic               primed = 1'b0;

  always @(posedge clk) begin
    strobe_d <= cic_strobe;
    last_i   <= cic_i;
    last_q   <= cic_q;
    primed   <= 1'b1;
    // The outputs move on the edge that ends a strobe clock, and only then.
    if (strobe_d) begin
      strobes <= strobes + 32'd1;
      $fwrite(fd, "%0d %0d %0d\n", clk_count - 32'd1, cic_i, cic_q);
    end else if (primed && (cic_i != last_i || cic_q != last_q)) begin
      hold_violations <= hold_violations + 32'd1;
    end
    if (clk_count == STIM_LEN + 64) begin
      $fflush(fd);
      done <= 1'b1;
    end
  end

endmodule
