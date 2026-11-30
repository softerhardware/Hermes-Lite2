"""Timing diagrams of the debouncers.

  make traces                 # cocotb: writes traces_<dut>.json, one per design
  python plot_traces.py       # writes debounce_traces.png

Top two rows: hand-made sequences of 1 ms samples, i.e. the pin as the FPGA
samples it after the key jack's RC filter. They show what each design does
once bounce gaps are long enough to get past the RC. Bottom row: hand-made key
contacts through the RC model (test_debounce.rc_demo), the pin voltage, the
1 ms samples, and each design's output. Every clean_pb trace is the RTL's.
The grey band is the keyed element; the note on each row gives press delay
and width error (output width minus keyed width), or what a spike became.
"""
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Fixed order and colour per design (categorical slots 1..4, never cycled).
DESIGNS = [
    ("committed", "committed debounce.v", "#2a78d6"),
    ("fixed", "comment's intent", "#eb6834"),
    ("cl", "confirm 2, lock out 6", "#1baf7a"),
    ("integ", "integrator 0..4", "#eda100"),
]
PANELS = [
    ("clean", "Clean press and release"),
    ("press_bounce", "Press bounce"),
    ("release_bounce", "Release bounce"),
    ("spike", "1 ms spike, key up"),
    ("dropout", "1 ms dropout, key down"),
]
WIDE = ("dits_40wpm", "Three dits at 40 WPM (30 ms on, 30 ms off), 3 to 5 ms of bounce at the pin")
RC_TITLE = ("Key contacts through the RC (100 Ω, 2.2 kΩ, 1 µF), sampled every 1 ms. "
            "A: sub-millisecond chatter.  B: press and release gaps of 0.4 to 2.5 ms.")
INK, MUTED, BAND, GRID = "#1f1f1e", "#6b6a64", "#e4e3de", "#efeee9"
VBAND = "#d9e6ee"
HIGH = 0.62          # trace height in row units
NOTE_IN = 1.25       # width of the note column, inches
PIN_LABEL = "pin as sampled"


def edges(trace):
    t = [0] + trace
    rises = [i - 1 for i in range(1, len(t)) if t[i] and not t[i - 1]]
    falls = [i - 1 for i in range(1, len(t)) if t[i - 1] and not t[i]]
    return rises, falls


def fmt_range(v, prec=0):
    f = (lambda x: f"{x:+.{prec}f}")
    return f(min(v)) if abs(min(v) - max(v)) < 1e-9 else f"{f(min(v))}..{f(max(v))}"


def note(clean, keyed):
    rises, falls = edges(clean)
    if not keyed:
        if not rises:
            return "ignored"
        return " + ".join(f"{f - r} ms pulse" for r, f in zip(rises, falls))
    extra = len(rises) + len(falls) - 2 * len(keyed)
    if extra:
        return f"{extra} extra edges"
    d = [r - s for r, (s, _) in zip(rises, keyed)]
    w = [(f - r) - (e - s) for r, f, (s, e) in zip(rises, falls, keyed)]
    return f"{fmt_range(d).lstrip('+')} ms, {fmt_range(w)} ms"


def rc_note(clean, marks, phase):
    """Delay from first contact and width error, A / B, in ms."""
    rises, falls = edges(clean)
    extra = len(rises) + len(falls) - 2 * len(marks)
    if extra:
        return f"{extra} extra edges"
    d = [phase + r - p for r, (p, _) in zip(rises, marks)]
    w = [(f - r) - (q - p) for r, f, (p, q) in zip(rises, falls, marks)]
    return "\n".join(f"{tag}: {a:.1f} ms, {b:+.1f} ms"
                     for tag, a, b in zip("AB", d, w))


def setup_axes(fig, ax, n, nrows, title, labels, row_labels, xstep):
    ax_in = ax.get_position().width * fig.get_figwidth()
    extra = n * NOTE_IN / (ax_in - NOTE_IN)
    for k in range(nrows):
        ax.hlines(nrows - 1 - k, 0, n, color=GRID, lw=0.6, zorder=1)
    ax.set_xlim(0, n + extra)
    ax.set_ylim(-0.25, nrows - 0.05)
    ax.set_yticks([nrows - 1 - k + HIGH / 2 for k in range(nrows)])
    ax.set_yticklabels(row_labels if labels else [], fontsize=8.5, color=INK)
    ax.tick_params(axis="y", length=0)
    ax.set_xticks(range(0, int(n) + 1, xstep))
    ax.tick_params(axis="x", labelsize=7.5, colors=MUTED, length=2)
    ax.set_xlabel("ms", fontsize=7.5, color=MUTED, labelpad=1)
    ax.set_title(title, fontsize=9.5, color=INK, loc="left")
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color("#c9c8c1")
    ax.spines["bottom"].set_bounds(0, n)
    ax.xaxis.set_label_coords(n / (2 * (n + extra)), -0.07 if n < 100 else -0.05)
    return extra


def put_note(ax, x, y0, text, header=False):
    ax.text(x, y0 + HIGH / 2, text, ha="left", va="center", fontsize=7.5,
            color=MUTED if header else INK, zorder=4,
            style="italic" if header else "normal")


def step(ax, xs0, trace, y0, col, lw, dx=1.0):
    xs = [xs0 + dx * i for i in range(len(trace) + 1)]
    ys = [y0 + HIGH * v for v in trace] + [y0 + HIGH * trace[-1]]
    ax.step(xs, ys, where="post", color=col, lw=lw, solid_joinstyle="miter", zorder=3)


def panel(fig, ax, name, title, traces, labels):
    first = traces[DESIGNS[0][0]]["scenarios"][name]
    pb, keyed = first["pb"], first["keyed"]
    n = len(pb)
    rows = [(PIN_LABEL, pb, INK)] + [
        (lab, traces[key]["scenarios"][name]["clean"], col) for key, lab, col in DESIGNS]
    extra = setup_axes(fig, ax, n, len(rows), title, labels, [r[0] for r in rows],
                       30 if n > 100 else 10)
    for s, e in keyed:
        ax.axvspan(s, e, color=BAND, lw=0, zorder=0)
    for k, (lab, tr, col) in enumerate(rows):
        y0 = len(rows) - 1 - k
        step(ax, 0, tr, y0, col, 1.8 if k else 1.4)
        put_note(ax, n + 0.12 * extra, y0,
                 note(tr, keyed) if k else ("delay, width" if keyed else "comes out as"),
                 header=not k)


def rc_panel(fig, ax, traces):
    demo = traces[DESIGNS[0][0]]["rc_demo"]
    dt, phase, vth = demo["dt"], demo["phase"], demo["vth"]
    contact, volts, pb, marks = demo["contact"], demo["volts"], demo["pb"], demo["marks"]
    n = len(contact) * dt
    labels = ["key contact (high = closed)", "pin voltage (low = down)", PIN_LABEL] + [d[1] for d in DESIGNS]
    nrows = len(labels)
    extra = setup_axes(fig, ax, n, nrows, RC_TITLE, True, labels, 10)
    for p, q in marks:
        ax.axvspan(p, q, color=BAND, lw=0, zorder=0)
    xnote = n + 0.12 * extra
    # contacts
    y0 = nrows - 1
    step(ax, 0, contact, y0, INK, 1.0, dx=dt)
    put_note(ax, xnote, y0, "delay, width", header=True)
    # pin voltage: 0 V at the row base, 3.3 V at the top; the threshold
    # range of the input buffer shaded, the modelled threshold dashed
    y0 = nrows - 2
    sc = HIGH / 3.3
    ax.axhspan(y0 + 0.8 * sc, y0 + 1.7 * sc, xmin=0, xmax=n / (n + extra), color=VBAND,
               lw=0, zorder=1)
    ax.hlines(y0 + vth * sc, 0, n, color=MUTED, lw=0.8, ls=(0, (3, 2)), zorder=2)
    ax.plot([i * dt for i in range(len(volts))], [y0 + v * sc for v in volts],
            color=INK, lw=1.1, zorder=3)
    put_note(ax, xnote, y0, f"dashed: {vth} V\nband: 0.8\u20131.7 V", header=True)
    # samples: sample i is taken at phase + i ms
    y0 = nrows - 3
    step(ax, phase, pb, y0, INK, 1.4)
    ax.plot([phase + i for i in range(len(pb))], [y0 - 0.06] * len(pb), ls="none",
            marker="|", ms=3, color=MUTED, zorder=3)
    for k, (key, _, col) in enumerate(DESIGNS):
        y0 = nrows - 4 - k
        clean = traces[key]["rc_demo"]["clean"]
        step(ax, phase, clean, y0, col, 1.8)
        put_note(ax, xnote, y0, rc_note(clean, marks, phase))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    traces = {}
    for key, _, _ in DESIGNS:
        path = os.path.join(here, f"traces_{key}.json")
        if not os.path.exists(path):
            sys.exit(f"missing {path}: run `make traces` first")
        traces[key] = json.load(open(path))
        if "rc_demo" not in traces[key]:
            sys.exit(f"{path} has no rc_demo: rerun `make traces`")
    fig = plt.figure(figsize=(17, 13.4))
    gs = fig.add_gridspec(3, len(PANELS), height_ratios=[1, 1, 1.45], hspace=0.34,
                          wspace=0.06, left=0.115, right=0.995, top=0.905,
                          bottom=0.04)
    for i, (name, title) in enumerate(PANELS):
        panel(fig, fig.add_subplot(gs[0, i]), name, title, traces, labels=(i == 0))
    panel(fig, fig.add_subplot(gs[1, :]), WIDE[0], WIDE[1], traces, labels=True)
    rc_panel(fig, fig.add_subplot(gs[2, :]), traces)
    fig.text(0.01, 0.975, "CW key debounce: RTL output on the same key sequences",
             fontsize=13, color=INK, weight="bold")
    fig.text(0.01, 0.955, "cocotb + Verilator, one sample per 1 ms msec_pulse. Top two rows: "
             "hand-made sequences of the pin as sampled after the RC, with gaps long enough "
             "to get past it.", fontsize=9, color=MUTED)
    fig.text(0.01, 0.94, "Bottom row: key contacts through the RC model, 1.25 V threshold. "
             "Grey band: the keyed element. Right of each trace: press delay and width error "
             "(output minus keyed).", fontsize=9, color=MUTED)
    out = os.path.join(here, "debounce_traces.png")
    fig.savefig(out, dpi=130, facecolor="white")
    print("wrote", out)


if __name__ == "__main__":
    main()
