# many_rx: production radio.v with up to 12 receivers

## Overview

`rx_chain` tests one mixer and four receivers that its testbench wires up
itself. This bench instantiates `rtl/radio_openhpsdr1/radio.v`, so the code
that only matters with many receivers is the production code:

- the frequency-register decode (`CMDA_RXFREQ0..11`, `nco_index`);
- the mixer-pair mapping (pair 0 serves channels 0 and 2, pair 1 serves 1 and
  3, pair p >= 2 serves 2p and 2p+1);
- the per-channel arrays and the ADC fanout `adcpipe`;
- the upstream multiplexer, which sends every channel's I and Q each time
  channel 0's strobe fires.

The command bus is driven directly, as `usopenhpsdr1.v` would drive it. The
ADC replays `stim.mem` in a loop, and the testbench writes every upstream word
to `rx_stream.bin`.

```sh
make                     # CHAIN=full NR=12: cic, varcic_mem, firX8R8 at 192 ksps
make CHAIN=cic NR=12     # receiver_ciconly.v, the hl2b5up_cicrx chain
make compare-shared NR=12   # CHAIN=cic, then CHAIN=cicshared (CIC_SHARED),
                         # which must match it bit for bit, capture by capture
make CHAIN=cicfir NR=12  # CIC_SHARED + CIC_FIR: cic_fir_shared, the hl2b5up_cicfir chain
make compare-builds      # 10-receiver hl2b5up_cicrx vs the 12-receiver builds,
                         # channel by channel (see "Cross-build comparison")
make NR=4                # 4 receivers: radio.v uses CALCTYPE 3 at NR <= 5, 0 above
make RADIO_V=/path/to/radio.v   # test another copy of radio.v
make CHAIN=cicfir NR=10 TX=1    # as hl2b5up_cicfir_tx: NT=1 (tx_nco_upconv, block-RAM
                                # TX CIC combs), VNA=0; adds test_transmit_through_radio
make CHAIN=cicfir NR=10 TX=cordic   # the same with the stock cpl_cordic upconverter
```

A run of the four tests takes about 1 to 2.5 minutes.

## Tests

| Test | Checks |
| --- | --- |
| `test_same_tuning_slot_classes_identical` | All channels tuned to one frequency. Channels in the same mix2 time slot give bit-identical output, and the two slots agree in power within 0.01 dB |
| `test_stream_format_and_mapping` | One tone per channel. Each tone appears in its own channel only, at the right frequency. The stream carries 2 x NR words per output with `tlast` on the last, one output every 400 clocks |
| `test_frequency_response` | One ADC tone, with channel c tuned so the tone sits at offset c. This measures NR points of the response in one run, including offsets that alias. `CHAIN=cic` must match the analytic CIC response within 0.2 dB, and `CHAIN=cicfir` the analytic CIC and FIR response (from `../cic_fir/coefs.txt`), with aliases at least 80 dB down from 125 kHz. `CHAIN=full` must be flat within 0.5 dB to 20 kHz, with aliases at least 80 dB down from 125 kHz |
| `test_spurs` | One tone in every channel. The worst spur within ±0.4 x the sample rate must be below -95 dBc |
| `test_transmit_through_radio` | Only with `TX`. Keys PTT (`ds_cmd_ptt`, `tx_tuser[3]`) with the TX buffer latency and PTT hang set to 0, and feeds a 1.5 kHz complex tone (I = cos, Q = sin), one sample per `tx_tready`, with the transmitter at 7.1 MHz. The DAC must be silent before PTT and after release, take samples at 48 kHz, and carry the tone at the level the FIR, CIC and upconverter gains predict (within 0.5 dB), with the other sideband below -100 dBc and every other spur below -85 dBc |
| `test_cross_build_capture` | Only with `XBUILD=1`, alone (`make compare-builds`). Two captures with channels 0-9 tuned the same whatever NR is, and channels 10 and 11 copying 8 and 9, which must match them bit for bit. Saves channels 0-9 for `compare_builds.py` |

The slot test must be the first capture after power-up. `radio.v` never
resets the receivers' filter state, and the pruned CICs do not cancel
arbitrary leftover state exactly, so channels with different histories need
not match bit for bit afterwards. The test checks that it ran first.

The bench relies on retuning instead of a bit-exact model. `rx_chain`
(CALCTYPE 3) and `sincos` (CALCTYPE 0 and 3) already check the arithmetic bit
for bit.

## Results

All four tests pass for `CHAIN=full NR=12`, `CHAIN=cic NR=12`,
`CHAIN=cicfir NR=12` and `CHAIN=full NR=4`.

**A bug found above 10 receivers.** `adcpipe`, the per-pair ADC fanout, had
five entries. With 11 or 12 receivers the sixth mixer pair read past its end,
so channels 10 and 11 got no signal. Quartus stops on it with error 10251, so
no bitstream was ever built that way. Running the bench against the earlier
`radio.v` (via `RADIO_V`) fails `test_stream_format_and_mapping` with
"channel 10: tone not where it should be".

Frequency response at 192 ksps, relative to a 5 kHz offset. An "output" in
brackets is where an offset past ±96 kHz aliases to:

| Offset | Full chain | CIC only (measured) | CIC only (analytic) | CIC + FIR (measured) | CIC + FIR (analytic) |
| --- | --- | --- | --- | --- | --- |
| 20 kHz | -0.07 dB | -0.58 dB | -0.58 dB | -0.03 dB | -0.03 dB |
| 40 kHz | -0.07 dB | -2.48 dB | -2.48 dB | -0.10 dB | -0.10 dB |
| 60 kHz | -0.11 dB | -5.73 dB | -5.73 dB | -0.22 dB | -0.22 dB |
| 75 kHz | | -9.17 dB | -9.17 dB | -0.35 dB | -0.35 dB |
| 85 kHz | -0.29 dB | -11.99 dB | -11.99 dB | -1.69 dB | -1.69 dB |
| 95 kHz | -5.95 dB | -15.29 dB | -15.29 dB | -8.43 dB | -8.43 dB |
| 110 kHz (-82 kHz) | -90.6 dB | -21.30 dB | -21.30 dB | -40.96 dB | -40.96 dB |
| 125 kHz (-67 kHz) | -97.0 dB | -28.89 dB | -28.89 dB | -99.1 dB | -99.4 dB |
| 150 kHz (-42 kHz) | -99.8 dB | -46.97 dB | -46.97 dB | -111.5 dB | -115.6 dB |
| 175 kHz (-17 kHz) | -94.1 dB | -81.44 dB | -81.42 dB | -110.0 dB | -112.5 dB |
| 250 kHz (+58 kHz) | -94.9 dB | -56.10 dB | -56.10 dB | -105.5 dB | -106.8 dB |

The CIC-only chain droops 12 dB by 85 kHz, and signals from 96 to 150 kHz
away alias into the band only 15 to 47 dB down. With `cic_fir_shared`
(`CHAIN=cicfir`) the band is flat to -0.35 dB at 75 kHz and the same signals
are 99 dB or more down; below about -100 dB the measurement reaches the
bench's noise floor, so it reads a little above the analytic value. The 82 kHz
point is the FIR's transition band, outside the +-75 kHz it is designed for. The
full chain stays the better filter (flat to 85 kHz).

Worst spur over all channels: -103.3 dBc for full, NR=4 (CALCTYPE 3);
-103.0 dBc for full, NR=12 (CALCTYPE 0); -104.6 dBc for CIC only, NR=12;
-103.8 dBc for CIC + FIR, NR=12. In
this test the cheaper CALCTYPE 0 sine and cosine cost under 0.5 dB.

**Shared second CIC stage.** `CHAIN=cicshared` builds the CIC-only chain
with `CIC_SHARED`, so one `cic_s2_shared` does every receiver's second stage
(see `../cic_s2_shared/README.md`). Each capture is saved by the `CHAIN=cic`
run and compared with it; `test_every_capture_matched_cic` fails if any
reference is missing. With 12 receivers all four captures match, up to 4,091
frames x 12 channels. The first whole frame may be one output apart, because
the shared stage's strobe comes 59 clocks later in the output period.

**Cross-build comparison.** `make compare-builds` checks that going from 10
to 12 receivers changes nothing for the first 10. It runs
`test_cross_build_capture` for the 10-receiver `hl2b5up_cicrx` chain
(`CHAIN=cic NR=10`), the same chain with 12 receivers (`CHAIN=cic NR=12`) and
the 12-receiver build as shipped (`CHAIN=cicshared NR=12`). The ADC input is a
tone near every channel plus seeded noise, the same for every build.
`compare_builds.py` then compares channels 0-9 with the 10-receiver run's.

Result: both 12-receiver builds match the 10-receiver build bit for bit, in
both captures (2,043 frames x 10 channels each, no frame shift), and in both
channels 10 and 11 equal channels 8 and 9.

Commands take 7 clocks each and the ADC replay runs during reset, so with more
receivers to tune, reset used to end later in the stimulus. The first run of
this comparison failed on every frame for that reason (14 clocks for 2 extra
receivers), which also shows that it catches a difference. The test now pads
the command sequence to 12 commands, so reset ends on the same clock for any
NR.

These are simulation results. Nothing here has been measured on a radio.

## Transmit (hl2b5up_cicfir_tx)

`tx_chain` tests the TX modules on their own; this runs them inside
`radio.v`, through the PTT state machine, the TX frequency register and the
DAC word. With `CHAIN=cicfir NR=10 TX=1` all five tests pass: the receivers
are unchanged with the transmitter and without the VNA scanner. The transmit
test, with each upconverter (Kaiser window, beta 20, 146 Hz bins):

| Measurement | `TX=cordic` (cpl_cordic) | `TX=1` (tx_nco_upconv) |
| --- | --- | --- |
| Tone level against the predicted 998.7 codes | -0.017 dB | -0.017 dB |
| Other sideband | -123.7 dBc | -121.3 dBc |
| Worst spur, DC to 38.4 MHz | -94.7 dBc | -95.0 dBc |

A tone with I = cos and Q = sin comes out 1.5 kHz *below* the carrier with
both upconverters. That is the stock HL2 convention, which client software
already follows, so the test expects it.

## External amplifier sequencing (`make txseq`)

`test_tx_sequencing` checks that `pa_exttr`, the external amplifier's T/R
line, is on before RF reaches the AD9866 and off only after it stops. The
bench drives the key and PTT inputs through 2-flop syncs, as
`hermeslite_core.v` does, and runs radio.v's quarter-ms pulse. It models
`pa_exttr` as `control.v` does: `tx_on` synced into the 2.5 MHz control clock,
ORed with `ext_ptt`. RF is the DAC word gated the way `ad9866.v` gates it,
driven only while the registered `tx_on` is high. `make txseq` runs the
scenarios for this build's TX chain (`TX=1`) and the stock one (`TX=stock`:
`cpl_cordic` and the register-comb `CicInterpM5`), and writes
`txseq_<build>.json`.

| Scenario | Enable leads RF | Enable trails RF |
| --- | --- | --- |
| key, latency 20 ms | 19.94 ms | 0.80 µs |
| key, latency 10 ms, CW hang 10 ms | 9.87 ms | 9.85 ms |
| key, latency 0 | −0.03 µs (first word at −66 dB; −60 dBc after 3.6 µs) | 0.61 µs |
| PTT 5 ms before key, released 5 ms after | 5.00 ms | 0.87 ms |
| PTT and key together | 0.78 µs | 0.66 µs |
| host PTT with audio, PTT hang 12 ms | 10.16 ms | 0.53 µs |
| host PTT with audio, immediate exit | 10.15 ms | 0.51 µs |

"Latency" is `tx_buffer_latency`. Leads and trails are measured from the
enable edge to the first and last non-zero word reaching the AD9866. Both
builds give identical numbers: radio.v's TX state machine is unchanged from
stock, CW bypasses the FIR and CIC, and `tx_nco_upconv` keeps the CORDIC's
20-clock delay.

- With the key alone, the enable leads by `tx_buffer_latency`. CW ramps down
  over 4.1 ms, so the trail is only the sync delay, but the RF is already at
  the bottom of the ramp. A CW hang time adds to the trail.
- With PTT asserted at the same moment as the key, radio.v skips the buffer
  wait (`ext_keydown & ext_ptt`) and the CW ramp starts within a microsecond
  of the enable. An amplifier relay that takes milliseconds to close sees the
  start of the 4.1 ms ramp. A keyer must give PTT lead time; any debounce
  delays the key and PTT lines alike, so it does not change this.
- On host PTT, the last I/Q sample sent with PTT set is held through the PTT
  hang, and RF is cut abruptly at that level when `tx_on` drops, about 0.5 µs
  before the enable. The order is right, but a non-zero final sample gives a
  steady carrier for the hang time, then a hard cut. This bench sends a full
  tone up to release, the worst case.

## Files

| File | Purpose |
| --- | --- |
| `tb_many_rx.sv` | Clocks, ADC replay, `radio.v`, upstream capture to `rx_stream.bin` |
| `test_many_rx.py` | Command-bus driver, spectrum analysis, the tests |
| `compare_builds.py` | Compares two `test_cross_build_capture` runs, channels 0-9 |
| `Makefile` | `NR`, `CHAIN` and `RADIO_V`. Reuses `../rx_chain/altsyncram_model.v` and `mif2mem.py` |
