#!/usr/bin/env python3
"""Compare simulated samples with the official expected values, independently.

This re-derives every 0/1 from the sampled data itself (0.5 V threshold, as the
handout requires) instead of trusting a simulation script's own "OK"/"MISMATCH"
column, and it fails on anything missing rather than skipping it.

Usage:
  check_vectors.py --samples S.csv --expected E.csv --outputs 'y[7:0]' [--outputs Z ...]
                   [--tol-ns 0.5] [--json out.json]

--expected  the official expected values for the test: a CSV with a strobe_ns
            column and one column per signal. A bus column is named like
            'y[7:0]' and holds hex ('FF', '0D'; a 0x prefix is optional), or binary
            when it has exactly as many 0/1 digits as the bus is wide ('111' for s[2:0]).
            A single-bit column ('c8', 'done') holds 0 or 1.
--samples   what the simulation produced, one row per strobe time:
            strobe_ns plus, for every checked output, either
              * one column per bit holding the sampled VOLTAGE, named y7 / y<7> / y[7]
                (preferred: the threshold is applied here), or
              * one column for the whole bus or bit holding its logic value
                (decimal, or 0x.. hex), named y / y[7:0] / c8.
--outputs   the outputs to check (repeat). Required, so a typo can never make
            the check silently pass with nothing compared.

Exit status: 0 every row matches, 1 a mismatch, 2 the check could not run.
"""
import argparse
import csv
import math
import json
import re
import sys

VTH = 0.5
VAMB = 0.01   # a sample within 10 mV of the threshold is ambiguous: not_run, never a 0 or a 1
BUS = re.compile(r"^([A-Za-z_]\w*)\[(\d+):(\d+)\]$")


class NotRun(Exception):
    pass


def parse_signal(name):
    m = BUS.match(name)
    if m:
        msb, lsb = int(m.group(2)), int(m.group(3))
        if msb < lsb:
            raise NotRun(f"bus {name}: write it as [msb:lsb]")
        return m.group(1), msb, lsb
    if not re.match(r"^[A-Za-z_]\w*$", name):
        raise NotRun(f"bad output name {name!r}")
    return name, None, None


def parse_expected(text, width):
    """width None: a single bit, 0 or 1. Otherwise a bus of that many bits, written the way the
    official expected.csv files write it: in binary when it has exactly `width` digits that are
    all 0/1 (the FSM tests: s[2:0] = '111', grp[1:0] = '10'), else in hex ('FF', '0D' is 13,
    '0B' is 11; an optional 0x prefix)."""
    t = text.strip()
    try:
        if width is None:
            return int(t, 10)
        if t.lower().startswith("0x") and len(t) > 2:
            return int(t[2:], 16)
        if len(t) == width and set(t) <= {"0", "1"}:
            return int(t, 2)
        return int(t, 16)
    except ValueError:
        raise NotRun(f"cannot read expected value {text!r}")


def read_csv(path):
    try:
        with open(path, newline="") as f:
            rows = list(csv.DictReader(f))
    except OSError as e:
        raise NotRun(f"cannot read {path}: {e}")
    if not rows:
        raise NotRun(f"{path} has no data rows")
    if "strobe_ns" not in rows[0]:
        raise NotRun(f"{path} has no strobe_ns column")
    return rows


def find_col(header, *names):
    for n in names:
        if n in header:
            return n
    return None


def sample_value(row, header, base, msb, lsb):
    """Logic value of one output in one sample row, plus the raw text used."""
    if msb is None:  # single bit
        whole = find_col(header, base)
        if whole is None:
            raise NotRun(f"samples have no column {base!r}")
        return to_bit_or_value(row[whole], single_bit=True), row[whole]
    bits = []
    for i in range(msb, lsb - 1, -1):
        col = find_col(header, f"{base}{i}", f"{base}<{i}>", f"{base}[{i}]")
        if col is None:
            bits = None
            break
        bits.append(col)
    if bits:
        value = 0
        for col in bits:
            value = (value << 1) | volt_to_bit(row[col], col)
        return value, " ".join(row[c] for c in bits)
    whole = find_col(header, f"{base}[{msb}:{lsb}]", base)
    if whole is None:
        raise NotRun(f"samples have neither per-bit columns {base}{msb}..{base}{lsb} nor a {base} column")
    return to_bit_or_value(row[whole], single_bit=False), row[whole]


def volt_to_bit(text, col):
    try:
        v = float(text)
    except ValueError:
        raise NotRun(f"column {col}: {text!r} is not a voltage")
    return bit_of(v, col)


def bit_of(v, col):
    """0.5 V threshold. NaN/inf (a missing or failed sample) and values at the threshold
    are not results: they stop the check (not_run) instead of being read as 0."""
    if not math.isfinite(v):
        raise NotRun(f"column {col}: sample {v!r} is not a finite voltage")
    if abs(v - VTH) < VAMB:
        raise NotRun(f"column {col}: {v:.4f} V is within {VAMB * 1000:.0f} mV of the {VTH} V threshold (not settled)")
    return 1 if v > VTH else 0


def to_bit_or_value(text, single_bit):
    t = text.strip()
    if t.lower().startswith("0x"):
        return int(t, 16)
    try:
        return int(t)
    except ValueError:
        pass
    try:  # a voltage in a single-bit column
        v = float(t)
    except ValueError:
        raise NotRun(f"cannot read sample value {text!r}")
    if not single_bit:
        raise NotRun(f"bus column holds {text!r}; give per-bit voltages or an integer")
    return bit_of(v, "sample")


def check(samples_path, expected_path, outputs, tol_ns):
    exp_rows = read_csv(expected_path)
    smp_rows = read_csv(samples_path)
    smp_header = list(smp_rows[0].keys())
    exp_header = list(exp_rows[0].keys())

    signals = []
    for out in outputs:
        base, msb, lsb = parse_signal(out)
        exp_col = find_col(exp_header, out, base)
        if exp_col is None:
            raise NotRun(f"expected file has no column {out!r}")
        signals.append((out, base, msb, lsb, exp_col))

    def strobe(row, path):
        try:
            return float(row["strobe_ns"])
        except ValueError:
            raise NotRun(f"{path}: bad strobe_ns {row['strobe_ns']!r}")

    results = []
    for er in exp_rows:
        t = strobe(er, expected_path)
        match = [sr for sr in smp_rows if abs(strobe(sr, samples_path) - t) <= tol_ns]
        if len(match) != 1:
            raise NotRun(f"strobe {t} ns: found {len(match)} sample rows (need exactly 1)")
        sr = match[0]
        row = {"strobe_ns": t, "pass": True, "signals": {}}
        for out, base, msb, lsb, exp_col in signals:
            expected = parse_expected(er[exp_col], None if msb is None else msb - lsb + 1)
            got, raw = sample_value(sr, smp_header, base, msb, lsb)
            ok = got == expected
            row["signals"][out] = {"expected": expected, "got": got, "raw": raw, "pass": ok}
            row["pass"] &= ok
        results.append(row)
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--samples", required=True)
    ap.add_argument("--expected", required=True)
    ap.add_argument("--outputs", required=True, action="append")
    ap.add_argument("--tol-ns", type=float, default=0.5)
    ap.add_argument("--json")
    a = ap.parse_args()

    try:
        rows = check(a.samples, a.expected, a.outputs, a.tol_ns)
        passed = sum(r["pass"] for r in rows)
        report = {"status": "pass" if passed == len(rows) else "fail",
                  "passed": passed, "total": len(rows), "rows": rows}
        code = 0 if passed == len(rows) else 1
    except NotRun as e:
        report = {"status": "not_run", "error": str(e)}
        code = 2

    if a.json:
        with open(a.json, "w") as f:
            json.dump(report, f, indent=2)
    if code == 2:
        print(f"VECTORS NOT_RUN: {report['error']}")
    else:
        for r in report["rows"]:
            if not r["pass"]:
                bad = {k: (v["expected"], v["got"]) for k, v in r["signals"].items() if not v["pass"]}
                print(f"MISMATCH at {r['strobe_ns']} ns (expected, got): {bad}")
        print(f"VECTORS {report['status'].upper()}: {report['passed']}/{report['total']} rows match")
    sys.exit(code)


if __name__ == "__main__":
    main()
