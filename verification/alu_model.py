#!/usr/bin/env python3
"""Reference model of the EE477 alu8, and the T9-style vector format.

Everything here comes from the project handout:
  * ADD  A+B          SUB  A-B = A + not(B) + 1 (C = carry out, 1 = no borrow)
  * AND, OR, XOR      SHL  A << B[2:0], zeros in, top bits lost
  * Z = result is 0, N = result[7], C = c8 and arith, V = (c7 xor c8) and arith
    (arith is 1 only for ADD and SUB, so C = V = 0 for every other operation)
  * opcodes 000 and 111 are ignored: result, flags and done do not change
  * FSM: IDLE -> (start=1 and valid op) -> <op> for one cycle -> DONE while start=1 -> IDLE;
    the result register loads at the clock edge that ends the <op> cycle;
    rst is asynchronous, active high, and clears the state and every register.

The vector format matches AKWANG/vectors/t9_alu8/t9_alu8.vec byte for byte:
rows every half clock period, reset for the first 30 ns, one operation per
60 ns slot (op/A/B set at the slot start, start high for the first 10 ns),
results read at slot start + 24 ns. All times scale by period/10 for other
clock periods, the same way the course's make_vectors.py stretches them.

A slot is (op, A, B) or (op, A, B, reset) where reset adds an asynchronous
reset pulse inside that slot (not in the official T9; used by gen_vectors.py):
  "rst_exec"  rst high from slot+10 to slot+20 ns: during the operation cycle,
              before the edge that would load the result (like T8's reset test).
              The operation is cancelled; done never rises; everything reads 0.
  "rst_done"  rst high from slot+40 to slot+50 ns: after the result is shown.
              The register holds data, so a synchronous reset would be late.
"""

RESET_PULSES = {"rst_exec": (10, 20), "rst_done": (40, 50)}

OPCODES = {"ADD": 1, "SUB": 2, "AND": 3, "OR": 4, "XOR": 5, "SHL": 6}
NAMES = {v: k for k, v in OPCODES.items()}
IDLE, DONE = 0, 7

VNAMES = ([f"A{i}" for i in range(8)] + [f"B{i}" for i in range(8)]
          + ["op0", "op1", "op2", "start", "rst", "clk"])


def op_name(op):
    return NAMES.get(op, "NOP")


def alu(op, a, b):
    """(result, Z, N, C, V) for a valid opcode, or None for 000/111 (ignored)."""
    a &= 0xFF
    b &= 0xFF
    if op in (1, 2):  # rca8: B xor sub, carry-in = sub
        sub = 1 if op == 2 else 0
        bb = b ^ (0xFF if sub else 0)
        s = a + bb + sub
        r = s & 0xFF
        c8 = s >> 8
        c7 = ((a & 0x7F) + (bb & 0x7F) + sub) >> 7
        c, v = c8, c7 ^ c8
    elif op == 3:
        r, c, v = a & b, 0, 0
    elif op == 4:
        r, c, v = a | b, 0, 0
    elif op == 5:
        r, c, v = a ^ b, 0, 0
    elif op == 6:
        r, c, v = (a << (b & 7)) & 0xFF, 0, 0
    else:
        return None
    return r, int(r == 0), r >> 7, c, v


class Machine:
    """Cycle model of fsm_ctrl + result_stage. Call edge() at every rising clock edge."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.state = IDLE
        self.regs = (0, 0, 0, 0, 0)  # result, Z, N, C, V

    def edge(self, start, op, a, b):
        if self.state == IDLE:
            self.state = op if (start and op not in (0, 7)) else IDLE
        elif self.state == DONE:
            self.state = DONE if start else IDLE
        else:  # an operation state: its result loads at this edge
            self.regs = alu(self.state, a, b)
            self.state = DONE

    @property
    def done(self):
        return int(self.state == DONE)

    @property
    def ld_res(self):
        return int(self.state not in (IDLE, DONE))


# ---------------------------------------------------------------- vector files

def _fmt_time(t):
    return str(int(t)) if float(t).is_integer() else f"{t:.6g}"


def vec_rows(slots, period_ns=10.0):
    """Yield (time_ns, values-in-VNAMES-order) rows for a list of (op, A, B) slots."""
    scale = period_ns / 10.0
    n = len(slots)
    for step in range(0, 12 * (n + 1) + 1):  # one row per 5 ns (unscaled) up to 60*(n+1)
        t = 5 * step
        k = min(t // 60, n)
        op, a, b, kind = (0, 0, 0, None) if k == 0 else _slot(slots[k - 1])
        start = int(k >= 1 and t - 60 * k < 10)
        rst = int(t < 30)
        if kind and k <= n and t < 60 * (k + 1):
            lo, hi = RESET_PULSES[kind]
            rst |= int(60 * k + lo <= t < 60 * k + hi)
        clk = int(t % 10 == 5)
        bits = [(a >> i) & 1 for i in range(8)] + [(b >> i) & 1 for i in range(8)]
        bits += [op & 1, (op >> 1) & 1, (op >> 2) & 1, start, rst, clk]
        yield t * scale, bits


def write_vec(path, slots, period_ns=10.0, comment=None):
    head = [
        "radix " + " ".join("1" * 22),
        "io    " + " ".join("i" * 22),
        "vname " + " ".join(VNAMES),
        "",
    ]
    if comment:
        head.append("; " + comment)
    head += ["; --- Timing information ---", "tunit 1ns", "trise 0.01", "tfall 0.01",
             "vih   1.0", "vil   0.0", "", "; time(ns)  " + " ".join(VNAMES)]
    lines = []
    for t, v in vec_rows(slots, period_ns):
        s = f"{_fmt_time(t):<9}" + "".join(f"{x:<3}" for x in v[:16])
        s += f"{v[16]:<4}{v[17]:<4}{v[18]:<4}{v[19]:<6}{v[20]:<4}{v[21]}"
        lines.append(s)
    with open(path, "w") as f:
        f.write("\n".join(head + lines) + "\n")


def stop_ns(n_slots, period_ns=10.0):
    return (60 * (n_slots + 1) + 10) * period_ns / 10.0


def strobe_ns(k, period_ns=10.0):
    """Strobe time of slot k (1-based): slot start + 24 ns, scaled."""
    return (60 * k + 24) * period_ns / 10.0


def _slot(s):
    if len(s) == 3:
        return s[0], s[1], s[2], None
    if s[3] not in (None,) + tuple(RESET_PULSES):
        raise ValueError(f"unknown reset kind {s[3]!r}")
    return s[0], s[1], s[2], s[3]


def expected_rows(slots, period_ns=10.0):
    """Expected result/flags/done at every slot's strobe, like expected.csv."""
    zero = (0, 0, 0, 0, 0)
    prev = zero
    rows = []
    for k, s in enumerate(slots, 1):
        op, a, b, kind = _slot(s)
        r = alu(op, a, b)
        if kind == "rst_exec":          # cancelled before the result loads
            r, done = zero, 0
        elif r is None:                 # ignored opcode: nothing changes
            r, done = prev, 0
        else:
            done = 1
        prev = zero if kind else r      # any reset pulse clears the registers
        name = op_name(op) + (f"+{kind}" if kind else "")
        rows.append({"strobe_ns": strobe_ns(k, period_ns), "op": name, "A": a, "B": b,
                     "result": r[0], "Z": r[1], "N": r[2], "C": r[3], "V": r[4], "done": done})
    return rows


def write_expected(path, rows):
    with open(path, "w") as f:
        f.write("strobe_ns,op,A,B,result[7:0],Z,N,C,V,done\n")
        for r in rows:
            f.write(f"{r['strobe_ns']:.1f},{r['op']},{r['A']:02X},{r['B']:02X},{r['result']:02X},"
                    f"{r['Z']},{r['N']},{r['C']},{r['V']},{r['done']}\n")


def read_vec(path):
    """Return (names, rows) where rows are (time_ns, {name: 0/1})."""
    names, rows = None, []
    with open(path) as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith(";"):
                continue
            tok = s.split()
            if tok[0] == "vname":
                names = tok[1:]
            elif tok[0][0].isdigit() or tok[0][0] == ".":
                if names is None:
                    raise ValueError(f"{path}: data before the vname line")
                if len(tok) != len(names) + 1:
                    raise ValueError(f"{path}: row at {tok[0]} has {len(tok) - 1} values, expected {len(names)}")
                rows.append((float(tok[0]), dict(zip(names, (int(x) for x in tok[1:])))))
    if not rows:
        raise ValueError(f"{path}: no vector rows")
    return names, rows


def bus(row, prefix, width):
    return sum(row[f"{prefix}{i}"] << i for i in range(width))
