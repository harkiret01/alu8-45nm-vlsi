# 8-bit ALU + FSM in 45 nm CMOS: full-custom layout to sign-off

**[Open the interactive 3D layout viewer →](https://harkiret01.github.io/alu8-45nm-vlsi/)** (runs in the browser; drag to orbit, click any shape to inspect it)

![The final ALU layout extruded in 3D: transistors and Metal1 at the bottom, Metal2–Metal6 routing above](figures/hero_3d.png)

A transistor-level 8-bit ALU with its own control FSM, designed in Cadence Virtuoso on the 45 nm gpdk045 process and taken from schematic through full-custom layout, DRC/LVS sign-off, parasitic extraction and post-layout timing. It was the final project of USC's EE 477 (MOS VLSI Circuit Design, Fall 2026), built by a team of five. **I was the integration lead:** I assembled and routed the full chip, signed it off, ran the post-layout verification, and led the 13-version optimization. From the first full layout (version 1) to the final one, area fell 88 % (4,292 → 495 µm²) and the clock period 69 % (4.5 → 1.4 ns); from version 2, the first build with the team's compact cells, area fell 38 % (804 → 495 µm²) and the clock period 48 % (2.7 → 1.4 ns).

| Final design (version 13) | |
|---|---|
| Area | **495.4 µm²** (22.72 × 21.81 µm, rails included) |
| Smallest clock period, post-layout | **1.4 ns** (≈ 714 MHz); all 20 official test rows pass on the extracted layout |
| Power | **12.0 µW** (extracted, 10 ns clock, official test) |
| Sign-off | DRC **0 errors** (562 rule checks), LVS **match** (37/37 pins), Quantus RC extraction |
| Verification | Official test 20/20 on schematic and extracted; my 200-operation random test checked in **every one of 1,206 clock cycles** |
| From the first full layout (v1) | 4,292 → 495 µm² (−88 %), 4.5 → 1.4 ns (−69 %) |
| From the compact-cell build (v2) | 804 → 495 µm² (−38 %), 2.7 → 1.4 ns (−48 %) |

---

## What the chip does

- **8-bit ALU:** ADD, SUB, AND, OR, XOR and SHL, with Z (zero), N (negative), C (carry) and V (overflow) flags. Opcodes 000 and 111 must be ignored.
- **8-state FSM:** a start/done handshake. The FSM waits in IDLE, runs one operation, holds the result and flags in DONE, and returns to IDLE.
- **Asynchronous reset, registered outputs:** every output resets at once and changes only at the clock edge that ends an operation.
- **Blocks:** ripple-carry adder (`rca8`), logic unit (`logic8`), shifter (`shift8`), result stage (result mux, flag logic, MUX-latch flip-flops), FSM. Every block is drawn transistor by transistor, with no standard cells.

## My role

On a five-person team, each person owned one block (adder, logic unit and shifter, result stage, FSM). I owned **everything above the blocks**:

- **Full-chip integration:** the floorplan, the top-level wiring on Metal1–Metal6, power rails, pins and the test bench.
- **Sign-off:** Pegasus DRC and LVS, and Quantus RC extraction on the full chip.
- **Post-layout verification:** the official test on the extracted layout, delay measurement and clock-period sweeps.
- **Timing closure and area optimization:** finding each new limit from the failing test rows and fixing it, over 13 versions.
- **Verification beyond the spec:** a Python reference model, a random-test generator and an every-cycle checker.

## Team

| Member | Block |
|---|---|
| Andrew Wang ([@wandrew002](https://github.com/wandrew002)) | Arithmetic unit (ripple-carry adder) and test bench |
| Nadeem Alabed ([@n4ddo](https://github.com/n4ddo)) | Logic unit, shifter and the shared layout conventions |
| Kevin Lee ([@kevindlee84](https://github.com/kevindlee84)) | Flip-flops and result stage |
| Meheer Rele ([@meheeeeer](https://github.com/meheeeeer)) | Control FSM |
| Harkiret Singh ([@harkiret01](https://github.com/harkiret01)) | Integration, sign-off, verification and optimization |

## Floorplan

![Floorplan of version 13: datapath blocks abutted on shared 1.71 µm rows, the FSM and decode row on top, the result stage on the right](figures/floorplan.png)

- **One shared row height (1.71 µm) for every block.** The datapath blocks abut with no wiring channel between them. Rails, n-wells and the A/B/result tracks continue straight through them, bit 0 at the bottom.
- **The FSM sits directly on the datapath.** Its control wires run on Metal5/Metal6 over it, so no separate routing band was needed.
- **My early-decode row** (`p5_esub`, `p5_elog`, below) sits on top of the FSM in space that was already empty.

![The version 13 layout in Virtuoso, with the block names](figures/layout_virtuoso.png)

## Timing closure: 2.7 → 1.4 ns

The handout's speed metric is the **smallest clock period at which every row of the official test still passes on the extracted layout**. I swept the period down, read which rows and outputs failed first, traced that path from the clock edge to the register input, and fixed it.

1. **Start the subtraction before the clock edge (2.7 → 1.8 ns).**
   - The failing rows were SUB. In IDLE the FSM drives `sub = 0`, so the B inversion and the full carry ripple both had to happen after the edge.
   - I added a 6-gate block, `p5_esub`, which asserts `sub` early when the opcode is SUB and the FSM is in IDLE. The adder now computes A − B while the FSM is still waiting.
   - It can't glitch: IDLE → SUB flips only one state bit, and that bit isn't in the early term.
2. **Switch the logic unit and result mux early (1.8 → 1.5 ns).**
   - XOR rows failed next, because the logic-unit and result-mux selects also changed only after the edge.
   - I brought the FSM's **next-state** bits out as pins and added `p5_elog` (16 gates), which sets the selects one cycle early.
   - Next state is used instead of the opcode because it is guaranteed to be DONE in every compute state, so a changing opcode mid-operation can't corrupt the selects.
3. **Shorten the clock-edge path (1.5 → 1.4 ns).**
   - What was left was a general path: clock → FSM state → `arith`/`ld_res` → flag logic → hold mux → register.
   - Shorter control wiring, a narrower FSM and removing a wiring jog brought it down to 1.4 ns.

![Critical path of the final design: the carry ripple finishes before the clock edge; the clock-edge path (1,192 ps extracted) sets the period](figures/critical_path.png)

- **The adder path is critical**: A0 → C-flag register D, 6,192 ps extracted (5,457 ps on the schematic).
  - The carry ripple finishes 4 ns before the clock edge.
  - The 1,192 ps from the clock edge to the register input is what sets the 1.4 ns period.
- **At 1.3 ns, 3 of 20 rows fail, all on result bit 7 / N.** Bigger drivers on `arith`/`ld_res` are the next step I'd try.

![Post-layout adder delay measurement: markers at the A0 edge, the clock edge and the C-flag register D crossing](figures/delay_adder_extracted.png)

## Area: 4,292 → 495 µm²

![Area per version (bars, log scale) and smallest passing clock period (line)](figures/optimization_history.png)

| Version | Change | Area | Period |
|---|---|---:|---:|
| 1 | Course lab cells, first floorplan | 4,291.5 µm² | 4.5 ns |
| 2 | Compact cells redrawn on one shared row; blocks abutted | 804.1 | 2.7 |
| 3–4 | Early subtract and early decode (timing work above) | 804.1 | 1.5 |
| 5–8 | Wires moved over the blocks; 2-row flag logic; narrower, lower FSM | 771.7 → 626.8 | 1.5 |
| 9 | FSM packed to 17.97 µm; wiring jog removed | 607.0 | 1.4 |
| 10–12 | Teammates' smaller result stage and FSM; FSM placed on the datapath; result stage abutting the shifter | 597.8 → 561.9 | 1.4 |
| **13** | Compact shifter (3.18 µm wide); decode row re-packed 17.97 → 14.79 µm | **495.4** | **1.4** |

Each version kept the previous one as a working fallback and went through the whole flow before it counted: schematic test, DRC 0, LVS match, extraction, post-layout test, then the period sweep. The full engineering log, with the limit found and the fix at every step, is in [`docs/optimization_log.md`](docs/optimization_log.md).

## Sign-off

![Pegasus DRC summary (562 rule checks, 0 results) and LVS report (match, 37/37 ports, extraction clean)](figures/drc_lvs.png)

- **DRC:** Pegasus with the course rule deck, 562 rule checks, 0 results.
- **LVS:** Pegasus, layout vs. schematic match on all 37 ports.
- **Extraction:** Quantus RC (coupled capacitance, typical corner). The test bench binds the ALU to its extracted view, and the test buffers stay at schematic level, as the spec requires.

## Verification

![The official test on the extracted layout: clock, reset, start, opcode, A, B, result and the four flags](figures/t9_extracted.png)

The official test reads 20 results at 20 instants. To check more than that, I built a small verification flow in Python ([`verification/`](verification/)):

- **A reference model** of the ALU and FSM, written from the spec. It regenerates the official test file byte for byte and all 20 expected rows.
- **A random-test generator.** It produces 200 operations with corner-value operands (00, 7F, 80, FF, 55, AA, …), opcodes the ALU must ignore, and asynchronous reset pulses, including ones in the middle of an operation. The official test has none of these.
- **An every-cycle checker.** It samples every output at 40 % and 90 % of **every** clock cycle, not just at the strobes, and checks:
  - reset behavior,
  - that `done` rises only in DONE,
  - that results and flags hold between operations,
  - that values match the model,
  - that outputs settle in time.
- **Self-tests with planted bugs.** A stand-in ALU carries seven deliberate bugs. The every-cycle checker catches all seven. A strobe-only check, like the official test, **misses four of them**: late settling, a synchronous reset, a wrong state code, and the load-enable left high.

**Result on the real chip:** the 200-operation random test passes on both the schematic and the extracted layout, in all 1,206 cycles and at all 200 strobes. Run the checker's own self-test with `python3 verification/tests/run_tests.py` (31/31; Python 3 standard library only).

## Automation

- **Script-generated layout.** The top-level layout of every version was generated rather than drawn by hand: block placement, the Metal1–Metal6 wiring, via stacks and pins.
  - A Python generator emits Cadence SKILL.
  - The generator keeps its own geometry model and checks spacing, shorts and via clearances before anything reaches the server, so most builds were DRC-clean on the first run.
  - That made each optimization step a matter of hours, not days.
- **Command-line flows** for DRC, LVS, extraction and simulation.
  - Clock-period sweeps in SKILL/OCEAN: [`scripts/p5_period_sweep.il`](scripts/p5_period_sweep.il).
  - The 200-operation random run: [`scripts/p5_rand200.ocn`](scripts/p5_rand200.ocn).

## The 3D viewer

[`index.html`](index.html) is a single-file web app I made to show the layout: **[open it here](https://harkiret01.github.io/alu8-45nm-vlsi/)**.

![The same layout with the layers pulled apart](figures/exploded_3d.png)

- **A GDSII reader written from scratch in JavaScript.** It handles hierarchy flattening with rotation, mirroring and arrays, converts paths to polygons, and reads text labels.
- **Extrusion and rendering.** Every layer is extruded at its height in the metal stack and drawn with three.js.
- **Controls:**
  - toggle and recolor layers;
  - stretch or explode the stack;
  - cut a cross-section;
  - outline and name the placed blocks;
  - click a shape to see its layer, cell and size;
  - search pin labels;
  - measure distances.
- **Any GDS file:** drop in another `.gds` or `.gds.gz` to view it.

## What's in this repository

| Path | Contents |
|---|---|
| [`index.html`](index.html) | The 3D layout viewer (also served as the GitHub Pages site) |
| [`gds/alu8_v13.gds.gz`](gds/alu8_v13.gds.gz) | GDSII of the final chip (65 cells), streamed out of Virtuoso |
| [`verification/`](verification/) | Reference model, random-vector generator, every-cycle checker, self-tests |
| [`scripts/`](scripts/) | Clock-period sweep (SKILL), random-test run (OCEAN), strobe checker |
| [`docs/optimization_log.md`](docs/optimization_log.md) | The step-by-step optimization log |
| [`figures/`](figures/) | Layout, sign-off and waveform figures |

The course handout, the professor's test vectors and the team's Cadence libraries aren't included.

## Team

| Block | Owner |
|---|---|
| Ripple-carry adder `rca8`; power measurement | Andrew Wang |
| Logic unit `logic8`, shifter `shift8` (including the compact version) | Nadeem Alabed |
| Result stage, MUX-latch flip-flop, compact result stage | Kevin Lee |
| FSM (including the compact version) | Meheer Rele |
| Full-chip integration, sign-off, timing closure, early-decode logic, verification flow, 3D viewer | **Harkiret Singh** |

**Tools:** Cadence Virtuoso (Schematic, Layout XL, ADE Explorer/Maestro), Pegasus DRC/LVS, Quantus extraction, Spectre, SKILL, OCEAN, Python, JavaScript/three.js. Process: Cadence gpdk045 (45 nm generic PDK), VDD = 1.0 V.
