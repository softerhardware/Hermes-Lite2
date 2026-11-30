///////////////////////////////////////////////
// Many-receiver bench: the production radio.v with NR receivers.
//
// Unlike rx_chain, which wires mix2 and receiver_nco itself, this instantiates
// radio.v, so its mixer-pair mapping, frequency-register decode, channel
// arrays and upstream output multiplexer are all the production code.
// Which receiver_nco is compiled (full chain or CIC only) is chosen in the
// Makefile, as the variant .qsf files do.
//
// With NT = 1, raising `tx_run` keys PTT (ds_cmd_ptt and tx_tuser[3]) and
// offers tx_stim.mem, {I, Q} 16 bits each, one sample per tx_tready, in a
// loop; while `tx_capture` is high every tx_data_dac word is written to
// tx_dac.bin as a 32-bit word.
//
// Python sets frequencies, rate and receiver count over the command bus, then
// raises `capture`. The ADC replays stim.mem in a loop. Every upstream word
// (rx_tvalid) is written to rx_stream.bin as two 32-bit words: the 24-bit
// data, and {clk_count[29:0], rx_tlast, 1'b1}.

`timescale 1ps/1ps

module tb_many_rx #(
  parameter NR  = 12,
  parameter NT  = 0,   // 1 builds the transmitter too (idle here)
  parameter VNA = 1
) (
  input  logic        rst,
  input  logic        load_stim,
  input  logic        capture,
  input  logic        tx_run,
  input  logic        tx_capture,
  // TX sequencing (test_tx_sequencing); all 0 leaves the other tests as before.
  input  logic        ext_keydown_in,   // debounced key, control-clock side
  input  logic        ext_ptt_in,       // debounced PTT input, control-clock side
  input  logic        qmsec_en,         // run radio.v's quarter-ms pulse
  input  logic        seq_log,          // write tx_seq.log while high
  input  logic [ 5:0] cmd_addr,
  input  logic [31:0] cmd_data,
  input  logic        cmd_rqst,
  output logic        clk,
  output logic        clk_2x,
  output logic [31:0] clk_count,
  output logic [31:0] words,
  output logic [31:0] tx_samples,
  output logic [31:0] dac_words
);

  localparam STIM_LEN = 65536;

  initial begin
    clk    = 1'b0;
    clk_2x = 1'b0;
  end

  always begin
    #3250;
    clk_2x = ~clk_2x;
    if (clk_2x) clk = ~clk;
  end

  logic signed [11:0] stim [0:STIM_LEN-1];
  logic        [15:0] stim_index = 16'd0;
  logic signed [11:0] adc = 12'sd0;
  logic               rst_r = 1'b1;

  always @(posedge load_stim) $readmemh("stim.mem", stim);

  always @(posedge clk) begin
    rst_r <= rst;
    if (rst_r) begin
      stim_index <= 16'd0;
      adc        <= 12'sd0;
      clk_count  <= 32'd0;
    end else begin
      stim_index <= stim_index + 16'd1;
      adc        <= stim[stim_index];
      clk_count  <= clk_count + 32'd1;
    end
  end

  // Transmit stimulus
  localparam TX_STIM_LEN = 4096;
  logic [31:0] tx_stim [0:TX_STIM_LEN-1];
  logic [11:0] tx_index = 12'd0;
  logic        tx_tready;
  logic [11:0] tx_data_dac;
  always @(posedge load_stim) if (NT != 0) $readmemh("tx_stim.mem", tx_stim);
  initial tx_samples = 32'd0;
  always @(posedge clk) begin
    if (tx_run && tx_tready) begin
      tx_index   <= tx_index + 12'd1;
      tx_samples <= tx_samples + 32'd1;
    end
  end

  logic [23:0] rx_tdata;
  logic        rx_tlast, rx_tvalid;
  logic [ 1:0] rx_tuser;

  // ---- TX sequencing: as hermeslite_core.v and control.v wire it ----------
  // Quarter-millisecond pulse in the radio clock (76.8 MHz / 19200).
  logic [14:0] qms_count = 15'd0;
  logic        qmsec_pulse = 1'b0;
  always @(posedge clk) begin
    qmsec_pulse <= 1'b0;
    if (!qmsec_en) qms_count <= 15'd0;
    else if (qms_count == 15'd19199) begin
      qms_count   <= 15'd0;
      qmsec_pulse <= 1'b1;
    end else qms_count <= qms_count + 15'd1;
  end

  // cw_keydown and ext_ptt cross into the AD9866 clock through sync (2 flops).
  logic [1:0] key_sync = 2'b00, ptt_sync = 2'b00;
  always @(posedge clk) begin
    key_sync <= {ext_keydown_in, key_sync[1]};
    ptt_sync <= {ext_ptt_in, ptt_sync[1]};
  end

  // tx_on crosses back into the 2.5 MHz control clock through sync (2 flops);
  // control.v: pa_exttr = int_tx_on = (tx_on_iosync | ext_ptt) & ... (the
  // other terms are 1 while transmitting normally).
  logic       clk_ctrl = 1'b0;
  always #200000 clk_ctrl = ~clk_ctrl;
  logic       tx_on, cw_on;
  logic [1:0] txon_sync = 2'b00;
  always @(posedge clk_ctrl) txon_sync <= {tx_on, txon_sync[1]};
  wire        pa_exttr = txon_sync[0] | ext_ptt_in;

  radio #(
    .NR      (NR),
    .NT      (NT),
    .VNA     (VNA),
    .LRDATA  (0),
    .CLK_FREQ(76800000),
    .HL2LINK (0)
  ) radio_i (
    .clk                    (clk),
    .clk_2x                 (clk_2x),
    .rst_all                (rst_r),
    .rst_nco                (rst_r),
    .link_running           (1'b0),
    .link_master            (1'b0),
    .lm_data                (24'h0),
    .lm_valid               (1'b0),
    .ls_valid               (),
    .ls_done                (1'b0),
    .ds_cmd_ptt             (tx_run),
    .run                    (1'b1),
    .qmsec_pulse            (qmsec_pulse),
    .ext_keydown            (key_sync[0]),
    .ext_ptt                (ptt_sync[0]),
    .tx_on                  (tx_on),
    .cw_on                  (cw_on),
    .cw_profile             (),
    .tx_tdata               (tx_stim[tx_index]),
    .tx_tlast               (1'b1),
    .tx_tready              (tx_tready),
    .tx_tvalid              (tx_run),
    .tx_tuser               ({tx_run, 3'b000}),
    .tx_twait               (),
    .tx_data_dac            (tx_data_dac),
    .clk_envelope           (1'b0),
    .tx_envelope_pwm_out    (),
    .tx_envelope_pwm_out_inv(),
    .lr_tdata               (32'h0),
    .lr_tid                 (3'h0),
    .lr_tlast               (1'b1),
    .lr_tready              (),
    .lr_tvalid              (1'b0),
    .rx_data_adc            (adc),
    .rx_tdata               (rx_tdata),
    .rx_tlast               (rx_tlast),
    .rx_tready              (1'b1),
    .rx_tvalid              (rx_tvalid),
    .rx_tuser               (rx_tuser),
    .cmd_addr               (cmd_addr),
    .cmd_data               (cmd_data),
    .cmd_rqst               (cmd_rqst),
    .cmd_ack                (),
    .debug_out              ()
  );

  // Upstream capture, written from the simulator so Python need not wake on
  // every clock.
  integer fd = 0;
  initial words = 32'd0;
  always @(posedge capture) begin
    fd = $fopen("rx_stream.bin", "wb");
    words = 32'd0;
  end
  always @(negedge capture) begin
    if (fd != 0) $fclose(fd);
    fd = 0;
  end

  always @(posedge clk) begin
    if (capture && fd != 0 && rx_tvalid) begin
      $fwrite(fd, "%u", {8'h00, rx_tdata});
      $fwrite(fd, "%u", {clk_count[29:0], rx_tlast, 1'b1});
      words <= words + 32'd1;
    end
  end

  integer tfd = 0;
  initial dac_words = 32'd0;
  always @(posedge tx_capture) begin
    tfd = $fopen("tx_dac.bin", "wb");
    dac_words = 32'd0;
  end
  always @(negedge tx_capture) begin
    if (tfd != 0) $fclose(tfd);
    tfd = 0;
  end
  always @(posedge clk) begin
    if (tx_capture && tfd != 0) begin
      $fwrite(tfd, "%u", {20'h0, tx_data_dac});
      dac_words <= dac_words + 32'd1;
    end
  end

  // ---- TX sequencing log (tx_seq.log), times in ns ------------------------
  //   E <ns> <name> <value>   an edge of KEY, PTT, TXON, CWON or EXTTR
  //   R <ns> START|STOP       first / last non-zero word reaching the AD9866 (a
  //                           burst ends after 768 clocks, 10 us, of zeros)
  //   B <ns> <peak>           peak |DAC word| over each 192-clock block
  integer sfd = 0;
  always @(posedge seq_log) sfd = $fopen("tx_seq.log", "w");
  always @(negedge seq_log) begin
    if (sfd != 0) $fclose(sfd);
    sfd = 0;
  end
  task automatic seq_edge(input string name, input logic v);
    if (sfd != 0) $fwrite(sfd, "E %0.1f %s %0d\n", $realtime / 1000.0, name, v);
  endtask
  always @(ext_keydown_in) seq_edge("KEY", ext_keydown_in);
  always @(ext_ptt_in)     seq_edge("PTT", ext_ptt_in);
  always @(tx_on)          seq_edge("TXON", tx_on);
  always @(cw_on)          seq_edge("CWON", cw_on);
  always @(pa_exttr)       seq_edge("EXTTR", pa_exttr);

  // What reaches the AD9866: ad9866.v registers tx_en (tx_on here) and
  // tx_data once and drives the TX bus only while tx_en_d1 is high.
  logic        tx_en_d1 = 1'b0;
  logic [11:0] dac_d1 = 12'd0;
  always @(posedge clk) begin
    tx_en_d1 <= tx_on;
    dac_d1   <= tx_data_dac;
  end
  wire signed [11:0] dac_s = tx_en_d1 ? dac_d1 : 12'sd0;
  wire        [11:0] dac_mag = dac_s[11] ? -dac_s : dac_s;
  logic [11:0] blk_peak = 12'd0;
  logic [ 7:0] blk_n = 8'd0;
  logic [ 9:0] quiet = 10'd768;
  realtime     last_nz = 0;
  always @(posedge clk) begin
    if (sfd != 0) begin
      if (dac_mag != 0) begin
        if (quiet >= 10'd768) $fwrite(sfd, "R %0.1f START\n", $realtime / 1000.0);
        quiet   <= 10'd0;
        last_nz <= $realtime;
      end else if (quiet < 10'd768) begin
        quiet <= quiet + 10'd1;
        if (quiet == 10'd767) $fwrite(sfd, "R %0.1f STOP\n", last_nz / 1000.0);
      end
      if (blk_n == 8'd191) begin
        $fwrite(sfd, "B %0.1f %0d\n", $realtime / 1000.0,
                (dac_mag > blk_peak) ? dac_mag : blk_peak);
        blk_n    <= 8'd0;
        blk_peak <= 12'd0;
      end else begin
        blk_n    <= blk_n + 8'd1;
        blk_peak <= (dac_mag > blk_peak) ? dac_mag : blk_peak;
      end
    end
  end

endmodule
