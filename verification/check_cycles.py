#!/usr/bin/env python3
"""Check the ALU's outputs in EVERY clock cycle, not just at the 20 strobes.

  python3 verification/check_cycles.py --vec t9_alu8.vec --samples t9_cycles.csv [--json out.json]

--vec      the stimulus that was simulated (official T9 or one from gen_vectors.py)
--samples  written by verification/sim_sample.il: for every rising clock edge, two
           rows of sampled voltages, "early" (40 % into the cycle) and "late" (90 %,
           just before the next edge). Columns: edge_ns, phase, time_ns, result0..7,
           Z, N, C, V, done, plus any of these internal nets if you saved them:
           s0 s1 s2 (state bits), ld_res, S_IDLE S_ADD S_SUB S_AND S_OR S_XOR S_SHL S_DONE.

The expected value of every output in every cycle comes from replaying the vector
file through the cycle model in alu_model.py. These rules are checked:

  reset       rst is asynchronous: from the moment it rises (even mid-cycle, between
              edges) result, flags and done read 0, not only after the next edge
  done        done is 1 exactly in the DONE cycle(s) of a valid operation, never for 000/111
  hold        result and flags change only at the edge that ends an operation cycle;
              they keep their value through DONE, IDLE and ignored opcodes
  value       result and flags equal the reference model in every cycle
  settle      each output has its final value by 40 % of the cycle and keeps it
              until the next edge (no late settling, no glitch before the next edge)
  state       (if s0..s2 saved) the state code matches the model every cycle
  onehot      (if S_* saved) exactly one state wire is high, and it is the right one
  ld_res      (if saved) high only in an operation cycle: one pulse per valid
              operation, none for 000/111

Exit status: 0 all rules pass, 1 a rule failed, 2 the check could not run.
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alu_model as m  # noqa: E402

VTH = 0.5
STATE_WIRES = ["S_IDLE", "S_ADD", "S_SUB", "S_AND", "S_OR", "S_XOR", "S_SHL", "S_DONE"]


class NotRun(Exception):
    pass


def bit(v):
    return 1 if float(v) > VTH else 0


def expected_cycles(vec_path):
    """{edge_ns: expected values in the cycle right after that rising edge}."""
    try:
        _, rows = m.read_vec(vec_path)
    except (OSError, ValueError) as e:
        raise NotRun(str(e))
    for need in ["clk", "rst", "start", "op0", "op1", "op2"] + [f"A{i}" for i in range(8)] + [f"B{i}" for i in range(8)]:
        if need not in rows[0][1]:
            raise NotRun(f"{vec_path} has no {need} column")
    mach = m.Machine()
    exp = {}
    prev_clk = rows[0][1]["clk"]
    last_edge = None
    for t, r in rows:
        if r["rst"]:
            mach.reset()
        rising = prev_clk == 0 and r["clk"] == 1
        prev_clk = r["clk"]
        if not rising:
            if r["rst"] and last_edge is not None and exp[last_edge]["rst_at"] is None:
                exp[last_edge]["rst_at"] = t  # reset rose inside this cycle
            continue
        last_edge = round(t, 6)
        if not r["rst"]:
            mach.edge(r["start"], m.bus(r, "op", 3), m.bus(r, "A", 8), m.bus(r, "B", 8))
        res, z, n, c, v = mach.regs
        exp[last_edge] = {"rst": r["rst"], "rst_at": t if r["rst"] else None,
                          "state": mach.state, "done": mach.done,
                            "ld_res": mach.ld_res, "result": res, "Z": z, "N": n, "C": c, "V": v,
                            "op": m.bus(r, "op", 3), "start": r["start"]}
    if not exp:
        raise NotRun(f"{vec_path}: no rising clock edges")
    return exp


def read_samples(path):
    try:
        with open(path, newline="") as f:
            rows = list(csv.DictReader(f))
    except OSError as e:
        raise NotRun(f"cannot read {path}: {e}")
    if not rows:
        raise NotRun(f"{path} has no rows")
    need = ["edge_ns", "phase"] + [f"result{i}" for i in range(8)] + ["Z", "N", "C", "V", "done"]
    missing = [c for c in need if c not in rows[0]]
    if missing:
        raise NotRun(f"{path} is missing columns {missing}")
    by_edge = {}
    for r in rows:
        by_edge.setdefault(round(float(r["edge_ns"]), 6), {})[r["phase"]] = r
    return rows[0].keys(), by_edge


def observed(r):
    o = {"result": sum(bit(r[f"result{i}"]) << i for i in range(8))}
    for f in ("Z", "N", "C", "V", "done"):
        o[f] = bit(r[f])
    return o


def check(vec_path, samples_path):
    exp = expected_cycles(vec_path)
    header, by_edge = read_samples(samples_path)
    has_state = all(f"s{i}" in header for i in range(3))
    has_onehot = all(w in header for w in STATE_WIRES)
    has_ld = "ld_res" in header

    edges = sorted(exp)
    sampled = [e for e in edges if e in by_edge]
    if len(sampled) < len(edges) - 1:  # the last edge may fall after the stop time
        missing = [e for e in edges if e not in by_edge][:5]
        raise NotRun(f"samples cover {len(sampled)} of {len(edges)} clock edges; first missing: {missing} ns")

    fails = {k: [] for k in ("reset", "done", "hold", "value", "settle", "state", "onehot", "ld_res")}
    reset_vals = {"state": m.IDLE, "done": 0, "ld_res": 0, "result": 0, "Z": 0, "N": 0, "C": 0, "V": 0}
    flags = ("result", "Z", "N", "C", "V")
    prev_obs = None
    prev_want = None
    ld_pulses = 0
    expected_pulses = 0
    for e in sampled:
        x = exp[e]
        ph = by_edge[e]
        if "late" not in ph or "early" not in ph:
            raise NotRun(f"edge {e} ns: need both an early and a late sample")

        def at(phase):
            """What every signal should read at this sample's time (reset is asynchronous)."""
            try:
                ts = float(ph[phase].get("time_ns") or "nan")
            except ValueError:
                ts = float("nan")
            in_reset = x["rst_at"] is not None and (ts != ts or ts >= x["rst_at"])
            return dict(reset_vals) if in_reset else x, in_reset

        def fail(rule, detail):
            fails[rule].append({"edge_ns": e, **detail})

        xl, late_rst = at("late")
        xe, _ = at("early")
        late, early = observed(ph["late"]), observed(ph["early"])
        want = {k: xl[k] for k in flags}
        got = {k: late[k] for k in flags}

        if late_rst and (got != want or late["done"]):
            fail("reset", {"rst_rose_ns": x["rst_at"], "got": {**got, "done": late["done"]}})
        elif got != want:
            fail("value", {"expected": want, "got": got})
        if late["done"] != xl["done"] and not late_rst:
            fail("done", {"expected": xl["done"], "got": late["done"], "state": m.op_name(xl["state"])
                          if xl["state"] not in (m.IDLE, m.DONE) else ("IDLE", "DONE")[xl["state"] == m.DONE]})
        if prev_obs is not None:
            changed = {k for k in flags if got[k] != prev_obs[k]}
            allowed = {k for k in flags if want[k] != prev_want[k]}
            if changed - allowed:
                bad = sorted(changed - allowed)
                fail("hold", {"changed": bad, "from": {k: prev_obs[k] for k in bad}, "to": {k: got[k] for k in bad}})
        want_e = {k: xe[k] for k in flags + ("done",)}
        got_e = {k: early[k] for k in flags + ("done",)}
        late_ok = got == want and late["done"] == xl["done"]
        if late_ok and got_e != want_e:
            fail("settle", {"at_40pct": {k: got_e[k] for k in got_e if got_e[k] != want_e[k]},
                            "expected": {k: want_e[k] for k in got_e if got_e[k] != want_e[k]}})
        if has_state:
            st = sum(bit(ph["late"][f"s{i}"]) << i for i in range(3))
            if st != xl["state"]:
                fail("state", {"expected": xl["state"], "got": st})
        if has_onehot:
            hot = [w for w in STATE_WIRES if bit(ph["late"][w])]
            if hot != [STATE_WIRES[xl["state"]]]:
                fail("onehot", {"expected": STATE_WIRES[xl["state"]], "high": hot})
        if has_ld:
            ld = bit(ph["late"]["ld_res"])
            ld_pulses += ld
            expected_pulses += xl["ld_res"]
            if ld != xl["ld_res"]:
                fail("ld_res", {"expected": xl["ld_res"], "got": ld})
        prev_obs, prev_want = got, want

    rules = {}
    for k, v in fails.items():
        applies = {"state": has_state, "onehot": has_onehot, "ld_res": has_ld}.get(k, True)
        rules[k] = "n/a" if not applies else ("pass" if not v else "fail")
    report = {"status": "fail" if "fail" in rules.values() else "pass",
              "cycles_checked": len(sampled), "rules": rules,
              "failures": {k: v[:10] for k, v in fails.items() if v},
              "failure_counts": {k: len(v) for k, v in fails.items() if v}}
    if has_ld:
        report["ld_res_pulses"] = {"expected": expected_pulses, "got": ld_pulses}
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vec", required=True)
    ap.add_argument("--samples", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    try:
        rep = check(a.vec, a.samples)
        code = 0 if rep["status"] == "pass" else 1
    except NotRun as e:
        rep, code = {"status": "not_run", "error": str(e)}, 2
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rep, f, indent=2)
    if code == 2:
        print(f"CYCLES NOT_RUN: {rep['error']}")
    else:
        print(f"CYCLES {rep['status'].upper()}: {rep['cycles_checked']} cycles; "
              + ", ".join(f"{k} {v}" for k, v in rep["rules"].items()))
        for k, lst in rep["failures"].items():
            print(f"  {k}: {rep['failure_counts'][k]} cycle(s), first at {lst[0]['edge_ns']} ns: "
                  f"{ {kk: vv for kk, vv in lst[0].items() if kk != 'edge_ns'} }")
    sys.exit(code)


if __name__ == "__main__":
    main()
