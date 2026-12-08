#!/usr/bin/env python3
"""Generate random ALU test vectors with expected values from the reference model.

  python3 verification/gen_vectors.py --n 200 --seed 1 --out verification/vectors/rand_s1
  python3 verification/gen_vectors.py --t9 AKWANG/vectors/t9_alu8/expected.csv --out /tmp/t9_check

Writes <out>.vec (same format as the official t9_alu8.vec, ready for alu8_tb),
<out>_expected.csv (for scripts/check_vectors.py) and prints the stop time and a
coverage table. --t9 rebuilds the official T9 from its expected.csv instead: the
.vec must come out identical to the official file, which is how we know the
format and the model are right.

Operands are half random, half corner values (00 01 7F 80 FF 55 AA 0F F0), so
carries, overflows, zero results and sign changes come up often. About 1 in 12
slots is an ignored opcode (000 or 111). For SHL, B[7:3] is random, so the
shifter must ignore it. About 1 in 20 slots also gets an asynchronous reset pulse
(see alu_model.py: rst_exec cancels the operation, rst_done clears a held
result), which the official T9 never exercises. --no-reset turns them off.
"""
import argparse
import csv
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alu_model as m  # noqa: E402

CORNERS = [0x00, 0x01, 0x7F, 0x80, 0xFF, 0x55, 0xAA, 0x0F, 0xF0]


def operand(rng):
    return rng.choice(CORNERS) if rng.random() < 0.5 else rng.randrange(256)


def random_slots(n, rng, resets=True):
    slots = []
    for _ in range(n):
        if rng.random() < 1 / 12:
            op = rng.choice([0, 7])
        else:
            op = rng.randrange(1, 7)
        kind = rng.choice(["rst_exec", "rst_done"]) if resets and rng.random() < 1 / 20 else None
        slots.append((op, operand(rng), operand(rng), kind))
    return slots


def t9_slots(expected_csv):
    with open(expected_csv) as f:
        return [(m.OPCODES.get(r["op"], 0), int(r["A"], 16), int(r["B"], 16)) for r in csv.DictReader(f)]


def coverage(rows):
    """Count which interesting outcomes each operation reached."""
    cov = {}
    for r in rows:
        if "+rst" in r["op"]:
            kind = r["op"].split("+")[1]
            cov.setdefault(kind, {"count": 0})["count"] += 1
            if kind == "rst_exec":
                continue
        if r["done"] == 0:
            cov.setdefault("NOP", {"count": 0})["count"] += 1
            continue
        c = cov.setdefault(r["op"].split("+")[0], {"count": 0, "Z=1": 0, "N=1": 0, "C=1": 0, "V=1": 0})
        c["count"] += 1
        for f in "ZNCV":
            c[f"{f}=1"] += r[f]
    return cov


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--n", type=int, default=100, help="random operations (default 100)")
    src.add_argument("--t9", help="rebuild the official T9 from this expected.csv")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--no-reset", action="store_true", help="no reset pulses inside slots")
    ap.add_argument("--period", type=float, default=10.0, help="clock period in ns (default 10)")
    ap.add_argument("--out", required=True, help="output path without extension")
    a = ap.parse_args()

    if a.t9:
        slots, comment = t9_slots(a.t9), None
    else:
        slots = random_slots(a.n, random.Random(a.seed), resets=not a.no_reset)
        comment = (f"random ALU vectors: verification/gen_vectors.py --n {a.n} --seed {a.seed} "
                   f"--period {a.period:g}" + (" --no-reset" if a.no_reset else ""))

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    m.write_vec(a.out + ".vec", slots, a.period, comment)
    rows = m.expected_rows(slots, a.period)
    m.write_expected(a.out + "_expected.csv", rows)

    print(f"wrote {a.out}.vec and {a.out}_expected.csv: {len(slots)} operations, "
          f"clock {a.period:g} ns, stop time {m.stop_ns(len(slots), a.period):g} ns")
    print("coverage:")
    for op, c in sorted(coverage(rows).items()):
        print(f"  {op:4} " + "  ".join(f"{k} {v:3}" for k, v in c.items()))


if __name__ == "__main__":
    main()
