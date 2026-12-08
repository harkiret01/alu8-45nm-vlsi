#!/usr/bin/env python3
"""Self-test for verification/: run before trusting the tools on real simulations.

  python3 verification/tests/run_tests.py

Standard library only. Uses random vectors from the reference model and a stand-in ALU
(fake_alu.py) with injected faults, to show what each checker can and cannot catch.
"""
import csv
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VER = os.path.dirname(HERE)
REPO = os.path.dirname(VER)
sys.path[:0] = [VER, HERE]
import alu_model as m  # noqa: E402
import fake_alu  # noqa: E402

PY = sys.executable
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   ({detail})" if detail and not ok else ""))


def run(*args):
    r = subprocess.run([PY] + list(args), cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True)
    return r.returncode, r.stdout


def cycles(vec, samples):
    return run(os.path.join(VER, "check_cycles.py"), "--vec", vec, "--samples", samples)


def strobes(samples, expected):
    args = [os.path.join(REPO, "scripts/check_vectors.py"), "--samples", samples, "--expected", expected]
    for o in ("result[7:0]", "Z", "N", "C", "V", "done"):
        args += ["--outputs", o]
    return run(*args)


def failed_rules(out):
    first = out.strip().splitlines()[0] if out.strip() else ""
    if ";" not in first:
        return set()
    return {x.split()[0] for x in first.split(";", 1)[1].split(",") if x.strip().endswith("fail")}


def main():
    tmp = tempfile.mkdtemp(prefix="ver_tests_")
    print("reference model")
    check("SUB 80-01 overflows (V=1), 7F+01 overflows, FF+01 carries",
          m.alu(2, 0x80, 0x01)[4] == 1 and m.alu(1, 0x7F, 0x01)[4] == 1 and m.alu(1, 0xFF, 0x01)[3] == 1)
    check("SHL uses only B[2:0] (A5 << F9 = 4A)", m.alu(6, 0xA5, 0xF9)[0] == 0x4A)
    check("stop time for 20 slots at 10 ns is 1270 ns", m.stop_ns(20) == 1270)

    print("random vectors")
    code, out = run(os.path.join(VER, "gen_vectors.py"), "--n", "150", "--seed", "3", "--out", os.path.join(tmp, "rand"))
    check("gen_vectors.py runs", code == 0, out)
    rvec, rexp = os.path.join(tmp, "rand.vec"), os.path.join(tmp, "rand_expected.csv")
    check("random run contains reset pulses and ignored opcodes", "rst_" in out and "NOP" in out, out)
    code, out = run(os.path.join(VER, "gen_vectors.py"), "--n", "40", "--seed", "3", "--period", "8",
                    "--out", os.path.join(tmp, "p8"))
    names, vrows = m.read_vec(os.path.join(tmp, "p8.vec"))
    check("--period 8 scales the rows (4 ns steps) and the stop time (1976 ns)",
          code == 0 and vrows[1][0] == 4.0 and "stop time 1976" in out, out)
    check("20 ns clock: T9 stop time 2540 ns and first strobe 168 ns, as in the handout",
          m.stop_ns(20, 20.0) == 2540 and m.strobe_ns(1, 20.0) == 168)

    print("every-cycle and strobe checks against a stand-in ALU with injected faults")
    expect = {  # fault: (rules the cycle check must flag, does the strobe check catch it?)
        "none": (set(), False), "done_late": ({"done"}, True), "nop_loads": ({"value"}, True),
        "shl_carry": ({"value"}, True), "glitch": ({"settle"}, False), "reset_sync": ({"reset"}, False),
        "state_wrong": ({"state"}, False), "ld_twice": ({"ld_res"}, False),
    }
    for fault, (rules, strobe_catches) in expect.items():
        pre = os.path.join(tmp, f"r_{fault}")
        fake_alu.write_samples(rvec, pre, fault, n_slots=150)
        c_code, c_out = cycles(rvec, pre + "_cycles.csv")
        s_code, _ = strobes(pre + "_strobes.csv", rexp)
        got = failed_rules(c_out)
        if fault == "none":
            check("ideal ALU passes the every-cycle and the strobe check", c_code == 0 and s_code == 0, c_out)
        else:
            check(f"{fault}: every-cycle check flags {sorted(rules)}", c_code == 1 and rules <= got, c_out.splitlines()[0])
            check(f"{fault}: strobe-only check {'catches' if strobe_catches else 'misses'} it",
                  (s_code == 1) == strobe_catches)
    code, out = cycles(rvec, os.path.join(tmp, "missing.csv"))
    check("missing samples file -> not_run (exit 2)", code == 2, out)

    print("strobe checker: sample values that are not results")
    exp1 = os.path.join(tmp, "one_exp.csv")
    with open(exp1, "w") as f:
        f.write("strobe_ns,c8\n9,0\n")
    for label, val, want in (("NaN", "nan", 2), ("+inf", "inf", 2), ("exactly 0.5 V", "0.5", 2),
                             ("0.505 V (inside the 10 mV band)", "0.505", 2), ("0.12 V reads as 0", "0.12", 0),
                             ("0.88 V reads as 1 and fails", "0.88", 1)):
        smp = os.path.join(tmp, "one_smp.csv")
        with open(smp, "w") as f:
            f.write(f"strobe_ns,c8\n9,{val}\n")
        code, out = run(os.path.join(REPO, "scripts/check_vectors.py"), "--samples", smp, "--expected", exp1,
                        "--outputs", "c8")
        check(f"check_vectors: {label} -> exit {want}", code == want, out)
    exp2 = os.path.join(tmp, "hex_exp.csv")
    with open(exp2, "w") as f:
        f.write("strobe_ns,y[7:0]\n9,0D\n19,0B\n")
    smp2 = os.path.join(tmp, "hex_smp.csv")
    with open(smp2, "w") as f:
        f.write("strobe_ns,y[7:0]\n9,13\n19,11\n")
    code, out = run(os.path.join(REPO, "scripts/check_vectors.py"), "--samples", smp2, "--expected", exp2,
                    "--outputs", "y[7:0]")
    check("check_vectors: expected bare hex 0D/0B are 13/11", code == 0, out)
    exp3 = os.path.join(tmp, "bin_exp.csv")
    with open(exp3, "w") as f:
        f.write("strobe_ns,s[2:0],grp[1:0],y[7:0]\n9,111,10,10\n19,010,01,0B\n")
    smp3 = os.path.join(tmp, "bin_smp.csv")
    with open(smp3, "w") as f:
        f.write("strobe_ns,s[2:0],grp[1:0],y[7:0]\n9,7,2,16\n19,2,1,11\n")
    code, out = run(os.path.join(REPO, "scripts/check_vectors.py"), "--samples", smp3, "--expected", exp3,
                    "--outputs", "s[2:0]", "--outputs", "grp[1:0]", "--outputs", "y[7:0]")
    check("check_vectors: FSM-style binary buses (s=111, grp=10) and hex bytes (10 = 16) in one file", code == 0, out)

    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
