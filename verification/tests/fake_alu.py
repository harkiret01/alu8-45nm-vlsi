"""A stand-in for the simulator: writes the CSVs sim_sample.il would write for an
ideal ALU, optionally with one injected fault. Used only to test the checkers."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import alu_model as m  # noqa: E402

FAULTS = {
    "none": "ideal ALU",
    "done_late": "done rises one cycle late",
    "nop_loads": "an ignored opcode (000/111) still loads the result register",
    "shl_carry": "C flag not masked by arith on SHL (C = bit shifted out)",
    "glitch": "result bit 3 settles late (wrong at 40 % of the cycle) in every DONE cycle",
    "reset_sync": "reset is synchronous: result clears only at the next edge",
    "state_wrong": "state bits read 111 one cycle early (no operation state)",
    "ld_twice": "ld_res stays high in DONE",
}


def cycles(vec, fault="none"):
    """Return list of (edge_ns, values) for the cycle after each rising edge."""
    _, rows = m.read_vec(vec)
    mach = m.Machine()
    out = []
    prev_clk = rows[0][1]["clk"]
    last_ignored = False
    for t, r in rows:
        if r["rst"] and fault != "reset_sync":
            mach.reset()
        rising = prev_clk == 0 and r["clk"] == 1
        prev_clk = r["clk"]
        if not rising:
            continue
        op, a, b = m.bus(r, "op", 3), m.bus(r, "A", 8), m.bus(r, "B", 8)
        if r["rst"]:
            mach.reset()
        else:
            if fault == "nop_loads" and mach.state == m.IDLE and r["start"] and op in (0, 7) and not last_ignored:
                mach.regs = (0x5A, 0, 0, 0, 0)
                last_ignored = True
            mach.edge(r["start"], op, a, b)
            if fault == "shl_carry" and mach.state == m.DONE and op == 6:
                res, z, n, c, v = mach.regs
                mach.regs = (res, z, n, (a << (b & 7)) >> 8 & 1, v)
        res, z, n, c, v = mach.regs
        val = {"result": res, "Z": z, "N": n, "C": c, "V": v, "done": mach.done,
               "state": mach.state, "ld_res": mach.ld_res}
        out.append((t, val))
    if fault == "done_late":
        dones = [v["done"] for _, v in out]
        for i, (_, v) in enumerate(out):
            v["done"] = dones[i - 1] if i else 0
    if fault == "state_wrong":
        for i in range(len(out) - 1):
            if out[i + 1][1]["state"] == m.DONE and out[i][1]["state"] not in (m.IDLE, m.DONE):
                out[i][1]["state"] = m.DONE
                break
    if fault == "ld_twice":
        for _, v in out:
            if v["state"] == m.DONE:
                v["ld_res"] = 1
    return out


def volts(b):
    return "0.9987" if b else "0.0012"


def _rst_rows(vec):
    _, rows = m.read_vec(vec)
    return [t for t, r in rows if r["rst"]]


def write_samples(vec, prefix, fault="none", internals=True, period=10.0, n_slots=None):
    cyc = cycles(vec, fault)
    rst_times = _rst_rows(vec)

    def async_reset(edge, ts):
        """A real async reset clears the outputs as soon as rst rises, even between edges."""
        if fault == "reset_sync":
            return False
        return any(edge < tr <= ts for tr in rst_times)

    zero = {"result": 0, "Z": 0, "N": 0, "C": 0, "V": 0, "done": 0, "state": m.IDLE, "ld_res": 0}
    cols = [f"result{i}" for i in range(8)] + ["Z", "N", "C", "V", "done"]
    if internals:
        cols += ["s0", "s1", "s2", "ld_res"]
    with open(prefix + "_cycles.csv", "w") as f:
        f.write("edge_ns,phase,time_ns," + ",".join(cols) + "\n")
        for e, v in cyc:
            for ph, frac in (("early", 0.4), ("late", 0.9)):
                vals = dict(zero) if async_reset(e, e + frac * period) else dict(v)
                if fault == "glitch" and ph == "early" and v["done"]:
                    vals["result"] ^= 0x08
                bits = [(vals["result"] >> i) & 1 for i in range(8)] + [vals[k] for k in ("Z", "N", "C", "V", "done")]
                if internals:
                    bits += [(vals["state"] >> i) & 1 for i in range(3)] + [vals["ld_res"]]
                f.write(f"{e:g},{ph},{e + frac * period:g}," + ",".join(volts(x) for x in bits) + "\n")
    # strobes: the late sample of the cycle that contains slot start + 24 ns
    if n_slots:
        by_edge = {round(e, 6): v for e, v in cyc}
        with open(prefix + "_strobes.csv", "w") as f:
            f.write("strobe_ns," + ",".join(cols[:13]) + "\n")
            for k in range(1, n_slots + 1):
                ts = m.strobe_ns(k, period)
                e = max(x for x in by_edge if x <= ts)
                v = zero if async_reset(e, ts) else by_edge[e]
                bits = [(v["result"] >> i) & 1 for i in range(8)] + [v[k2] for k2 in ("Z", "N", "C", "V", "done")]
                f.write(f"{ts:g}," + ",".join(volts(x) for x in bits) + "\n")
