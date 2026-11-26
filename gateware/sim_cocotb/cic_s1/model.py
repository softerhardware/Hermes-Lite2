"""Stimulus and bit-exact model for cic_s1 (receiver_ciconly.v).

cic_s1 is CIC N=4, R=16, 18 bits in and out, with Hogenauer pruning:

    integrators (every clock): 33, 30, 27, 24 bits; each takes the one
        before it shifted right by 0, 3, 3, 3 bits
    combs (every 16th clock):  23, 22, 21, 20 bits; each takes the one
        before it shifted right by 1; the output is the last >> 2

All arithmetic wraps at each register's width and every shift floors, as in
the RTL. The model gives the output for the comb input sampled at any set of
clocks, with the combs applied without pipeline delay; the bench finds the
delay of the RTL. The comb chain depends only on its last 5 inputs, so any
output from the 5th on is exact whatever the RTL's comb state started at.

Run as a script, it writes stim.mem ({I, Q} hex, 18 bits each) for FRAMES
(environment) frames of 16 clocks.
"""

import os

import numpy as np

FRAMES = int(os.environ.get("FRAMES", "3000"))
R = 16
STIM_LEN = FRAMES * R
FULL = 1 << 17                     # 18-bit signed range is -FULL .. FULL - 1

INTEG_W = (33, 30, 27, 24)
INTEG_SHIFT = (0, 3, 3, 3)          # applied to the previous stage's output
COMB_W = (23, 22, 21, 20)
COMB_SHIFT = (1, 1, 1, 1)           # first one applies to the last integrator
OUT_SHIFT = 2


def wrap(v, bits):
    """Signed two's complement value of v's low `bits` bits."""
    m = (1 << bits) - 1
    v = np.asarray(v, dtype=np.int64) & m
    return np.where(v >= (1 << (bits - 1)), v - (1 << bits), v)


def integrators(x):
    """Last integrator's value during each clock, for input x[t] in clock t.

    A registered integrator's value in clock t is the sum of its inputs in
    clocks before t, so each stage is an exclusive running sum.
    """
    v = np.asarray(x, dtype=np.int64)
    for w, sh in zip(INTEG_W, INTEG_SHIFT):
        v = v >> sh
        s = np.concatenate(([0], np.cumsum(v)[:-1]))
        v = wrap(s, w)
    return v


def combs(i4):
    """cic_s1's output for each sampled last-integrator value, no delay."""
    v = np.asarray(i4, dtype=np.int64)
    for w, sh in zip(COMB_W, COMB_SHIFT):
        v = wrap(v >> sh, w)
        prev = np.concatenate(([0], v[:-1]))
        v = wrap(v - prev, w)
    return wrap(v >> OUT_SHIFT, 18)


def stimulus(seed=20261126):
    """{I, Q} pairs, STIM_LEN of each, in segments of FRAMES // 8 frames:

    0  full-scale random, I and Q independent
    1  quiet random, +-300
    2  DC at +FULL - 1 on I, -FULL on Q (the integrators wrap many times)
    3  full-scale alternating +-, one clock each (the CIC's null)
    4  full-scale square waves, I and Q of different periods
    5  a slow ramp across the full range
    6  a complex tone at 37 kHz offset, 0.9 of full scale
    7  random amplitude in blocks, with runs of full-scale samples
    """
    rng = np.random.default_rng(seed)
    n = STIM_LEN
    seg = (FRAMES // 8) * R
    t = np.arange(n)
    i = np.zeros(n, dtype=np.int64)
    q = np.zeros(n, dtype=np.int64)
    for k in range(8):
        s = slice(k * seg, (k + 1) * seg if k < 7 else n)
        m = len(t[s])
        if k == 0:
            i[s] = rng.integers(-FULL, FULL, m)
            q[s] = rng.integers(-FULL, FULL, m)
        elif k == 1:
            i[s] = rng.integers(-300, 301, m)
            q[s] = rng.integers(-300, 301, m)
        elif k == 2:
            i[s] = FULL - 1
            q[s] = -FULL
        elif k == 3:
            alt = np.where(t[s] % 2 == 0, FULL - 1, -FULL)
            i[s] = alt
            q[s] = -alt - 1
        elif k == 4:
            i[s] = np.where((t[s] // 23) % 2 == 0, FULL - 1, -FULL)
            q[s] = np.where((t[s] // 57) % 2 == 0, -FULL, FULL - 1)
        elif k == 5:
            r = np.linspace(-FULL, FULL - 1, m)
            i[s] = r.astype(np.int64)
            q[s] = r[::-1].astype(np.int64)
        elif k == 6:
            ph = 2 * np.pi * 37e3 / 76.8e6 * t[s]
            i[s] = np.round(0.9 * (FULL - 1) * np.cos(ph)).astype(np.int64)
            q[s] = np.round(0.9 * (FULL - 1) * np.sin(ph)).astype(np.int64)
        else:
            amp = np.repeat(rng.integers(1, FULL, m // 64 + 1), 64)[:m]
            v = (rng.random(m) * 2 - 1) * amp
            runs = rng.random(m) < 0.02
            i[s] = np.clip(np.where(runs, FULL - 1, v), -FULL, FULL - 1).astype(np.int64)
            q[s] = np.clip(np.where(np.roll(runs, 7), -FULL, -v), -FULL, FULL - 1).astype(np.int64)
    return i, q


def write_mem(path="stim.mem"):
    i, q = stimulus()
    with open(path, "w") as f:
        for a, b in zip(i, q):
            f.write(f"{((int(a) & 0x3FFFF) << 18) | (int(b) & 0x3FFFF):09x}\n")


if __name__ == "__main__":
    write_mem()
