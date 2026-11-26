# cic_s1: first CIC of the cicrx and cicfir receivers

`cic_s1` in `rtl/radio_openhpsdr1/receiver_ciconly.v` is each receiver's
first decimator: CIC N=4, R=16, 76.8 MHz to 4.8 MHz, 18 bits in and out,
with Hogenauer pruning (integrators 33/30/27/24 bits, combs 23/22/21/20).
With `CIC_SHARED` the receiver exports its output and strobe to the shared
second stage (`cic_fir_shared` or `cic_s2_shared`), which reads the streams
one per clock in the 16 clocks after the strobe.

`many_rx` checks the receivers end to end by retuning, not bit for bit; this
bench checks the first stage exactly.

## Bench

`tb_cic_s1.sv` instantiates the production `receiver_nco` with `CIC_SHARED`,
so the strobe counter is the production one, and replays `stim.mem` into
`mixdata_I/Q` from the first clock. It logs every output after its strobe and
counts output changes on any other clock.

`model.py` writes the stimulus and models the CIC bit for bit: integrators as
exclusive running sums, every shift a floor, every register wrapping at its
width. The combs are modeled with no pipeline delay; the test searches the
delay, which must be unique and the same for I and Q. Stimulus segments: full
scale random, quiet random, DC at both limits (the integrators wrap), the
alternating +-full-scale null, square waves, a ramp, a tone, and random blocks
with full-scale runs.

The test checks:

- every output from the 9th on equals the model, I and Q, at one delay;
- strobes exactly 16 clocks apart;
- no output change between strobes (the shared stage reads them up to 12
  clocks later);
- outputs reach above 0.9 of full scale.

```sh
make                       # 3000 frames, about 1 s
make RX_V=path/to/other.v  # a candidate receiver_ciconly.v in its place
```

## Results

    2995 outputs x 2 (I, Q) bit-exact at delay 49 clocks (3 frames + 1);
    peak |out| 130963; no changes between strobes

The 3 frames are the registered comb chain's pipeline.

Five hand-made mutations all fail: a comb's input truncated from the wrong
bit, the last integrator one bit narrower, the output taken one bit lower, Q
fed from I, and the combs strobed on the wrong clock.
