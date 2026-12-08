# Verification: a reference model and an every-cycle checker

The official test reads 20 results at 20 strobe times. These tools check much more of the design against a reference model.

| File | What it does |
|---|---|
| [`alu_model.py`](alu_model.py) | Reference model of the ALU and FSM, written from the spec; reads and writes the `.vec` stimulus format |
| [`gen_vectors.py`](gen_vectors.py) | Random stimulus plus expected values: corner-value operands, ignored opcodes, asynchronous reset pulses, any clock period |
| [`check_cycles.py`](check_cycles.py) | Checks every output in **every** clock cycle (at 40 % and 90 % of the cycle): reset, `done`, hold, value, settling |
| [`../scripts/check_vectors.py`](../scripts/check_vectors.py) | Strobe-only check (what the official test does); rejects NaN and samples within 10 mV of the 0.5 V threshold |
| [`sim_sample.il`](sim_sample.il) | Cadence SKILL: runs a `.vec` on the test bench in Spectre and samples every cycle and every strobe |
| [`tests/`](tests/) | Self-test: a stand-in ALU with seven planted bugs, and what each checker catches |

```bash
python3 verification/tests/run_tests.py          # 31/31; Python 3, standard library only
python3 verification/gen_vectors.py --n 200 --seed 1 --out /tmp/rand_s1
```

**What the self-test shows:** the every-cycle check catches all seven planted bugs. A strobe-only check misses four of them: late settling, a synchronous reset, a wrong state code, and the load enable left high in DONE.

**On the real chip** (`vectors/rand_s1.vec`, 200 operations, 1,206 cycles): every-cycle PASS and strobes 200/200, on both the schematic and the extracted layout.

`sim_sample.il` needs Cadence and the course test bench, which aren't included.
