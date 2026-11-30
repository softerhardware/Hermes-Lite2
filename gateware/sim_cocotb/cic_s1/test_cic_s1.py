"""cocotb bench for cic_s1, the first CIC of the cicfir receivers.

Every output the production receiver_nco (CIC_SHARED) logs must equal the
bit-exact model at one delay, the same for I and Q, and hold between strobes.
"""

import numpy as np

import cocotb
from cocotb.triggers import RisingEdge

import model

WARMUP = 8          # outputs skipped: the comb chain needs its last 5 inputs
MAX_DELAY = 8 * model.R


def read_log(path="out.txt"):
    a = np.loadtxt(path, dtype=np.int64, ndmin=2)
    return a[:, 0], a[:, 1], a[:, 2]


@cocotb.test()
async def test_bit_exact(dut):
    while not int(dut.done.value):
        await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)

    clk, yi, yq = read_log()
    assert len(clk) >= model.FRAMES - 2, f"only {len(clk)} strobes for {model.FRAMES} frames"
    gaps = np.unique(np.diff(clk))
    assert list(gaps) == [model.R], f"strobe spacing {gaps}, want {model.R}"
    hv = int(dut.hold_violations.value)
    assert hv == 0, f"outputs changed {hv} times between strobes"

    # After the stimulus the bench drives 0, and the later integrators keep
    # integrating the earlier ones, so model the zeros too.
    si, sq = model.stimulus()
    pad = np.zeros(int(clk[-1]) + model.R + 1 - len(si) + 1, dtype=np.int64)
    i4i = model.integrators(np.concatenate((si, pad)))
    i4q = model.integrators(np.concatenate((sq, pad)))
    n = len(i4i)

    def sample(i4, d):
        idx = clk - d
        out = np.zeros(len(idx), dtype=np.int64)
        ok = (idx >= 0) & (idx < n)
        out[ok] = i4[idx[ok]]
        return model.combs(out)

    matches = []
    for d in range(-model.R, MAX_DELAY):
        mi, mq = sample(i4i, d), sample(i4q, d)
        if np.array_equal(mi[WARMUP:], yi[WARMUP:]) and np.array_equal(mq[WARMUP:], yq[WARMUP:]):
            matches.append(d)
    if len(matches) != 1:
        # best candidate, for diagnosis
        best = max(range(-model.R, MAX_DELAY),
                   key=lambda d: np.sum(sample(i4i, d)[WARMUP:] == yi[WARMUP:]))
        mi = sample(i4i, best)
        bad = np.nonzero(mi[WARMUP:] != yi[WARMUP:])[0]
        dut._log.info("best delay %d: %d of %d I outputs differ, first at %s",
                      best, len(bad), len(yi) - WARMUP, bad[:5] + WARMUP)
        for k in (bad[:5] + WARMUP):
            dut._log.info("  output %d (clock %d): rtl %d model %d", k, clk[k], yi[k], mi[k])
    assert len(matches) == 1, f"delays matching every output: {matches}"

    # The stimulus must reach the top of the output range.
    peak = int(max(np.max(np.abs(yi)), np.max(np.abs(yq))))
    assert peak > 0.9 * model.FULL, f"outputs peak at {peak} only"
    dut._log.info("%d outputs x 2 (I, Q) bit-exact at delay %d clocks (%d frames + %d); "
                  "peak |out| %d; no changes between strobes",
                  len(yi) - WARMUP, matches[0], matches[0] // model.R, matches[0] % model.R, peak)
