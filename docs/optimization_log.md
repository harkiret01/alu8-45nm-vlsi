# Optimization log: how the ALU was made faster and smaller

> The engineering log kept during the project, unchanged. File paths, branches and pull-request numbers in it refer to the team's private project repository.

This log records each optimization step for the EE477 final project `alu8`: what limited the design, what we changed, how we checked it and what it gained. It is written for the report. Each step keeps the previous version as a working fallback.

**Method used for every step**
1. Run the official T9 test on the **extracted** layout (Quantus RC, rc_coupled, as in Lab 1) at shorter and shorter clock periods. Vectors come from the professor's `make_vectors.py` with the period option.
2. At the first failing period, read which rows and outputs miss (`period_sweep/extracted_v<k>_p<P>_check.txt`). Trace that row's path from the clock edge to the register D input.
3. Change the circuit so that path gets shorter or starts earlier. Check the schematic (T9 at 10 ns), then the layout (DRC 0, LVS MATCH, extraction), then T9 at 10 ns extracted, then the sweep again.
4. Record the numbers here and in `HARKIRET/results/POST_LAYOUT.md`.

## Summary

| Version | What changed | Area (ruler, rails included) | Delay (smallest period, T9 20/20, extracted) | Branch / library |
|---|---|---|---|---|
| 1 | Lab cells as built, first floorplan | 4,291.5 µm² | 4.5 ns | `EE477_ALU8_P5_V1` |
| 2 | Compact cells (all five blocks), tight floorplan | 804.1 µm² | 2.7 ns | `EE477_ALU8_P5` |
| 3 | Early subtract (`p5_esub`) | 804.1 µm² | **1.8 ns** | `p5/v3`, `EE477_ALU8_P5_V3` |
| 4 | Early logic-unit / result-mux selects (`p5_elog`) | 804.1 µm² | **1.5 ns** | `p5/v4`, `EE477_ALU8_P5_V4` |
| 5 | Version 4's circuit; no wires left of / below the blocks | 771.7 µm² | **1.5 ns** | `p5/v5`, `EE477_ALU8_P5_V5` |
| 6 | Compact result stage (`result_stage_c`, flag logic in 2 rows with Meheer's gates) | 708.0 µm² | **1.5 ns** | `p5/v6`, `EE477_ALU8_P5_V6` |
| 7 | Narrower FSM (Meheer's gates re-packed, 18.83 µm), result stage moved left | 673.0 µm² | **1.5 ns** | `p5/v7`, `EE477_ALU8_P5_V7` |
| 8 | 13-row result stage (NOR3s in the empty flag-row spots), FSM 0.8 µm lower | 626.8 µm² | 1.5 ns | `p5/v8`, `EE477_ALU8_P5_V8` |
| 9 | FSM 17.97 µm (fixed state tracks, output drops in a right strip); no jog channel: adder/logic drop inside the result stage, shift8's output lined up with `shift_i` | 607.0 µm² | 1.4 ns | `p5/v9`, `EE477_ALU8_P5_V9` |
| 10 | Kevin's `result_stage_c10` (12 rows, no strap channel, 7.67 × 21.26) and Meheer's FSM (14.52 µm, `fsm_dec` + `fsm_out` merged, outputs on Metal4) | 597.8 µm² | 1.4 ns | `p5/v10`, `EE477_ALU8_P5_V10` |
| 11 | No control band: the FSM sits on the datapath (0.14 µm rail gap); the band's wires run on Metal5 / Metal6 over the FSM | 567.1 µm² | 1.4 ns | `p5/v10`, `EE477_ALU8_P5_V11` |
| 12 | No joint: the result stage abuts shift8 (the 0.24 µm strap gap is gone; the FSM's VDD reaches the result stage's rail in Metal1) | 561.9 µm² | 1.4 ns | `p5/v10`, `EE477_ALU8_P5_V12` |
| 13 | Andrew's compact shift8 (6.23 → 3.18 µm, PR #56); the result stage abuts it at x 15.03; the `p5_esub` + `p5_elog` row re-packed from 17.97 to 14.79 µm | **495.4 µm²** | **1.4 ns** | `p5/v10`, `EE477_ALU8_P5_V13` |

## Step 1 → 2: compact cells and floorplan (area −81 %, delay −40 %)

Version 2 uses the team's compact blocks on the shared 1.71 µm row (rca8 from P1, logic8 and shift8 from P2, result_stage from P3, the FSM from P4) and a tight floorplan. The blocks abut, and the FSM sits above the datapath in the space the result stage's height already paid for. Shorter wires also cut the carry chain's extracted delay (A0 → `c8`: 1,441 → 926 ps).

## Step 2 → 3 (D1): start the subtraction before the clock edge (2.7 → 1.8 ns)

- **Limit found:** at 2.6 ns the SUB rows fail (row 10, 55 − 55, Z). In IDLE the FSM drives `sub = 0`. The adder only starts the B inversion and the 8-bit carry ripple after the edge that enters SUB, and all of that must fit in one period.
- **Change:** `p5_esub`, 6 gates: `sub_e = sub + (op == 010)·¬s<2>·¬s<0>`.
  - While the FSM waits in IDLE with a SUB op, the adder already computes A − B.
  - IDLE (000) → SUB (010) changes only s<1>, so the extra term holds through the edge (no glitch).
  - In every other state `sub_e = sub`.
- **Layout:** one row on top of the FSM, in space that was empty, so the bounding box doesn't change. Wired on Metal5/6 above the FSM.
- **Result:** DRC 0, LVS MATCH, T9 20/20 extracted at 10 ns and at **1.8 ns** (fails at 1.7 ns).

## Step 3 → 4 (D2): switch the logic unit and result mux before the edge (1.8 → 1.5 ns)

- **Limit found:** at 1.7 and 1.6 ns only the XOR FF ⊕ FF row (Z) fails; at 1.5 ns both XOR rows fail; at 1.4 ns seven rows of every kind fail.
  - In IDLE the FSM drives `fn = 00` (AND) and `grp = 00` (adder). For XOR, the logic unit and the result mux switch only after the edge.
  - So XOR is the only thing between us and about 1.5 ns. At 1.4 ns everything fails at once, which points to the general path through the FSM and result registers, not the logic unit. Going below about 1.5 ns would need a redesign of that path.
- **Change:** take the FSM's **next state** `NS<2:0>` (the flip-flop D inputs) out as new pins (`fsm_ctrl_ns`, Meheer's FSM unchanged inside). `p5_elog` (16 gates) drives:
  - `fl<1> = fn<1> + (NS == XOR)` and `fl<0> = fn<0> + (NS == OR)` into logic8.
  - `gl<0> = grp<0> + (NS ∈ {AND, OR, XOR})` and `gl<1> = grp<1> + (NS == SHL)` into result_stage.
- **Why the next state and not op:** NS equals op only in IDLE with start. In every compute state NS is DONE (111), so the early term can't be fooled by op changing during an operation.
- **Why it doesn't glitch:** after the edge the early term only ends once NS has gone to 111 (about 5 gate delays: state decode → E → XB → NS), while the FSM's own `fn`/`grp` are already up (about 4). The extracted sweep passing at 1.5 ns confirms it.
- **Layout:** one row left of `p5_esub` (they abut, so rails and wells continue), on the FSM again. Metal5 tracks above the cells are packed by span. The generator checks Metal1–6 before vlab.
- **Result:** first build clean: DRC 0 (alu8, `p5_elog`, `fsm_ctrl_ns`), LVS MATCH on all three, extraction done. T9 20/20 extracted at 10 ns, and at **1.8, 1.7, 1.6 and 1.5 ns**; 1.4 ns fails 15/20. Area unchanged, 804.1 µm².
- **What limits version 4:** at 1.4 ns every failing row misses only result bit 7 (and N, which is bit 7): ADD 7F+01, SUB 03−05, OR, XOR F0⊕3C, SHL FF<<4. The logic-unit fix worked; the next limit is a general one, bit 7 of the result in every kind of operation. The measured clock-edge → register-D delay (about 1.27–1.32 ns extracted, same as versions 2–3) points the same way: the register's D follows its load-enable mux, and the FSM's load enable `ld_res` still rises only after the edge.
- **Possible next steps (not done):**
  - Trace bit 7's path into its register and shorten or buffer it, or drive `ld_res` harder.
  - An early `ld_res` would load the result one cycle earlier, which changes when the outputs update. Check that with the TA first.

## Step 4 → 5 (area step A): no wires outside the blocks on the left and bottom (804.1 → 771.7 µm²)

- **clk / rst:** the alu8 pins now sit on the FSM's own left-edge pins (like start and op). Each signal goes up a Via3–4 stack on the FSM's clk/rst Metal3, then along Metal5 over the FSM to result_stage. The Metal2 strip left of x = 0 is gone, and so are the two Metal5 tracks under the FSM.
- **B<2:0> → shifter selects:** the B Metal5 tracks of rows 0–2 continue over logic8 and shift8 and drop onto shift8's select lines. Those lines run in Metal2 through the whole block, so a Via2–4 stack between its two Metal3 tracks reaches them. The three Metal3 tracks under the datapath are gone.
- **Result:** bounding box (0, 0)–(28.6885, 26.9) = 771.7 µm² (−4.0 %). DRC 0, LVS MATCH, T9 20/20 extracted at 10 ns and 1.5 ns. Same netlist, same delay.

## Step 5 → 6 (area step B): a shorter result stage (771.7 → 708.0 µm²)

- **Limit found:** after step A the chip's height (26.9 µm) is set by Kevin's `result_stage` (8.07 × 26.39 µm), the tallest block. Its flag logic (zero detect for Z, and the C and V logic) took 3 rows of 1.71 µm.
- **Change:** `result_stage_c` = Kevin's 8 result-bit registers and flag registers unchanged, plus `p5_rflags`, a new flag-logic block (7.485 × 4.02 µm, **2 rows instead of 3**) built from Meheer's compact NOR3 / NOR2 / NAND3 gates. Same logic function, same pins.
  - Block: 14 rows, 8.07 × 24.68 µm = 199.2 µm² instead of 8.07 × 26.39 = 213.0 µm² (−6.5 %). Width unchanged, so nothing to the left moves.
  - alu8: the version 3/4 wires over the FSM move to lower Metal5 tracks (the left side now ends at y = 23.79, below the new top). `c7`, `c8` and `arith` reach the result stage as Metal4 pins on its top edge; clk/rst stay on the FSM's left edge as in version 5.
- **Checks:** `result_stage_c` DRC 0, LVS MATCH (46/46 pins), T4 10/10 on its own. alu8 schematic T9 20/20. Layout DRC 0, LVS MATCH 37/37, Quantus extraction done. T9 extracted 20/20 at 10 ns, 1.6 ns and **1.5 ns**; 1.4 ns 18/20.
- **Result:** bounding box (0, 0)–(28.6885, 24.68) = **708.0 µm²** (−8.3 % vs version 5, −11.9 % vs version 2). Delay unchanged at 1.5 ns; the measured critical paths are 10 ps shorter than version 5 (A0 → C flag D 6,286 ps, B2 → bit-7 D 6,235 ps extracted), so the new flag logic costs nothing. At 1.4 ns version 6 misses fewer rows than version 5 (2 vs 4), and both misses are again only result bit 7 (and N): ADD 7F + 01 and one logic row. The limit is still bit 7's path into its register (see step 3 → 4).
- **Kevin's block was modified:** his cells are reused as they are; only the flag-logic rows were replaced. `result_stage` itself in `EE477_ALU8_P3` is untouched; the new cell lives in `EE477_ALU8_P5_V6`.

## Step 6 → 7 (area step C): a narrower FSM, so the result stage moves left (708.0 → 673.0 µm²)

- **Limit found:** the result stage starts right of the FSM (x 20.60), not right of the datapath (18.08): the 2.52 µm jog channel between shift8 and the result stage was as wide as it was only because the FSM is 20.25 µm wide. The jogs themselves need about 1 µm (columns at 18.25 / 18.50 / 18.75).
- **Where the FSM's width went:** each of its blocks (`fsm_next`, 3 flip-flops, `fsm_dec`, `fsm_out`, 3 rows each) is as wide as its longest row, and some rows were half empty:

| Block | Rows before (µm of gates) | Change | Rows after | Width |
|---|---|---|---|---|
| `fsm_next` | 2.26 / 2.90 / 3.69 | one NAND2 (`op<2>`·G → n2) row 2 → row 0; no strap of its own (the other blocks' straps tie the same rails) | 2.87 / 2.90 / 3.08 | 4.51 → 3.50 |
| `fsm_dec` | 4.76 / 4.76 / 3.31 | the `s<0>` / `s<1>` inverters → row 2 | 4.35 / 4.35 / 4.13 | 5.58 → 5.17 |
| `fsm_out` | unchanged | (moving one buffer would save 0.20 µm more, but it moves `fsm_out`'s outputs relative to `p5_esub` above it: the `done` wire lands on `p5_esub`'s op<2> pin) | | 5.91 |
| **`fsm_ctrl`** | | same gates, nets and logic | | **20.25 → 18.83** |

- **How:** `HARKIRET/scripts/p5_fsm_compact.py` wraps Meheer's `gen_p4.py` (his file is unchanged) and only reorders rows; his checker runs on every block. The layout is `EE477_ALU8_P5_V7/fsm_ctrl_ns` (schematic and symbol copied from version 4, so the alu8 netlist is version 6's).
- **alu8 wiring:** `p5_v7_layout.py` is version 6's script with the FSM's output positions shifted (−1.42 µm, the state-bit taps −1.01 µm), the result stage at x = FW + 0.35 = 19.18 (channel 2.52 → 1.10 µm), and a few routing-order changes the router needed (NS taps first, then op, then the state bits; fl columns found by search instead of fixed). Its Metal1–6 geometry check passed before vlab; `p5_layout.il` got three options for this (FSM pin shift, VDD strap x, start/op pin y) whose defaults keep versions 2–6 unchanged.
- **Checks:** `fsm_ctrl_ns` DRC 0, LVS MATCH 22/22 pins. alu8 DRC 0, LVS MATCH 37/37, Quantus done. T9 extracted 20/20 at 10 ns, 1.6 and **1.5 ns**; 1.4 ns 16/20. All first try.
- **Result:** 27.2685 × 24.68 = **673.0 µm²** (−5.0 % vs version 6). Delay unchanged.

## Step 7 → 8 (area step D): a 13-row result stage and a lower FSM (673.0 → 626.8 µm²)

These two changes only pay off together. The chip's height is the taller of the result stage (24.68) and the left stack (datapath, control band, FSM, `p5_esub`/`p5_elog` row and their wires: 23.785):

| Change alone | Result stage | Left side | Chip height |
|---|---|---|---|
| Version 7 | 24.68 | 23.785 | 24.68 |
| Shorter result stage only | ~22.9 | 23.785 | 23.785 (−0.9 µm) |
| Lower FSM only | 24.68 | ~23.0 | 24.68 (no gain) |
| **Both (version 8)** | **22.97** | **22.985** | **22.985 (−1.7 µm)** |

- **Result stage (`result_stage_c8`, `HARKIRET/scripts/p5_rs_compact8.py`):** the left 2.04 µm of each flag row (rows 8–11) held no cells, only wires passing through. The zero detect's two NOR3s (version 6's row 12) now sit there, in rows 11 and 10 at x 0.80. That spot keeps all their pins at least 0.16 µm from the `grp<0>`/`grp<1>` Metal2 lines (x 0.155 / 1.175) that run through those rows. Their inputs come off the `res` Metal4 columns that already pass overhead; z1/z2 go up to the flag row on new Metal4 columns at x 0.40 / 0.56. The rest of the flag logic is one row (`p5_rflags1`). 14 rows → 13.
  - **First vlab build: 7 DRC results (CONT.W.1, contact size).** Each filler or cell frame centres its substrate taps along its rails. Row 10's new pieces (a 0.80 µm filler and the NOR3's 1.04 µm frame) put their taps 0.005 µm off those of Kevin's 1.02 µm fillers in row 9, and on the GND rail the two rows share, the overlapping contacts merged into 0.065 µm ones. Rows 10 and 11 are re-packed the same way, so their shared VDD rail was fine.
  - **Fix:** a 0.14 µm gap between rows 9 and 10 (the stage already has one between rows 11 and 12), so they no longer share that rail. 8.07 × 22.97 µm (version 6: 24.68). LVS, T4 and T9 were already passing before the fix.
- **Lower FSM (`p5_v8_layout.py`):** the FSM moves from y 15.80 to 15.00. Below it, the control band keeps version 7's wiring. The limit is `ld_res`'s via stack in the band (its Metal3 pad tops out at y 15.30) against the FSM's lowest Metal3 (S_SHL, 0.39 µm above its bottom): the geometry check passes down to 14.99, and 15.00 is used. The left side then ends at 22.985. Going lower would need the band's via stacks re-arranged; that would save at most 0.15 µm more (~4 µm²).
- **Checks:** `result_stage_c8` DRC 0, LVS MATCH, T4 10/10. alu8 DRC 0, LVS MATCH 37/37, Quantus done. T9 extracted 20/20 at 10 ns; sweep 1.6 and **1.5 ns** pass, 1.4 ns 19/20 (the closest any version has come to 1.4).
- **Result:** 27.2685 × 22.985 = **626.8 µm²** (−6.9 % vs version 7, −11.5 % vs version 6, −22.1 % vs version 2). Delay unchanged at 1.5 ns. Required delays, extracted: A0 → C flag D 6,261 ps (version 7: 6,277), B2 → bit-7 D 6,239 ps (6,254).

## Step 12 → 13: compact shift8 and a packed decode row (561.9 → 495.4 µm²)

- **Limit found:** step 11 → 12 measured shift8 at 49 % gates. Each 6.23 µm row held three MUX2 (3.06 µm); the rest was Metal2 channels for the shifted bits. Shrinking it only pays if the `p5_esub` + `p5_elog` row above the FSM (17.97 µm, 14.43 µm of gates) also fits the narrower left side.
- **shift8 (Andrew, PR #56, commit 18e50a0, library `EE477_ALU8_P2_COMPACT`):**
  - Same 24 muxes, schematic, 1.71 µm row and template. The shifted-bit wires run on Metal4 over the mux columns, the three columns abut, and there is one VDD/GND strap pair: **3.18 × 14.14 µm (88.1 → 45.0 µm²)**.
  - Its Metal4 is routed around the 11 chip-level stacks (A landings, B → `sh` drops). A probe cell (block + stacks) passed DRC 0 / LVS.
  - On its own: DRC 0, LVS MATCH 21/21 against the unchanged `EE477_ALU8_P2/shift8` schematic, T3 12/12 schematic and extracted.
- **Chip (`p5_v13_layout.py`; `p5_layout.il` option `P5L_SH8OUT`):**
  - The result stage moves from x 18.08 to **15.03** and abuts the compact shift8.
  - The `sh<2:0>` drops move to the block's select lines (0.155 / 1.175 / 2.195).
  - `p5_esub` and `p5_elog` are rebuilt in `EE477_ALU8_P5_V13` with the same gates and nets. `p5_esub` sits at x 0 and `p5_elog` right of it, with no spacers. The pins drop on Metal4 over the gates (instead of Metal2 in spacers), kept 0.2 µm clear of the FSM outputs' Metal6 columns. The row is **14.79 µm** (was 17.97), over the 14.52 µm FSM.
  - The Metal5 tracks over the cells are at 0.16 µm pitch.
  - The model check passed, and the left side's top is unchanged at 21.805.
- **Checks:** DRC 0 and LVS MATCH on the **first build**; Quantus done. T9 at 10 ns, extracted: **20/20**. Extracted sweep: **1.4 ns 20/20**, 1.3 ns 17/20 (version 12: 15/20).
- **Result: 22.7185 × 21.805 = 495.4 µm²** (−11.8 % vs version 12, **−38.4 % vs version 2**). Required delays, extracted: A0 → C flag D **6,192 ps** (version 12: 6,203), B2 → bit-7 D **6,172 ps** (6,194).

## Step 11 → 12: no joint (567.1 → 561.9 µm²)

- **Limit found:** between shift8 (right edge 18.08) and the result stage sat a 0.24 µm joint that held only the FSM's Metal2 VDD strap (x 18.145) down to the datapath. With the control band gone (version 11), the FSM's top VDD rail (y 15.76) is at the same height as the result stage's row 8/9 VDD rail (1.71 × 9 + 0.23 + 0.14 = 15.76), so the strap is no longer needed.
- **Change (`p5_v12_layout.py`; `p5_layout.il` option `P5L_NOVDDSTRAP` leaves out the strap):**
  - The result stage moves from x 18.32 to **18.08** and abuts shift8.
  - A Metal1 bridge (x 14.42–18.18, y 15.70–15.82) joins the FSM's VDD rail to the result stage's. The generator checks that the two rails line up.
  - **First build: 3 DRC results** (NW.SP.1, PIMP.SP.1, NIMP.SP.1) where `p5_esub`'s right end (x 17.97) now sits 0.11 µm from the result stage. Nwell, P-implant and N-implant are bridged over that gap where the two blocks' shapes face each other (same potential). Second build: DRC 0.
- **Checks:**
  - alu8: DRC 0, LVS MATCH 37/37, Quantus done.
  - T9 at 10 ns, extracted: 20/20.
  - Extracted sweep: 1.4 ns 20/20, 1.3 ns 15/20 (the same five result<7>/N rows as version 11).
  - Same cells and schematic as version 10.
- **Result: 25.7685 × 21.805 = 561.9 µm²** (−0.9 % vs version 11, −30.1 % vs version 2). Required delays, extracted: A0 → C flag D 6,203 ps (version 11: 6,204), B2 → bit-7 D 6,194 ps (6,196).
- **What's left (per-block fill, gate length per row ÷ row length):** rca8 98 %, logic8 98 %, shift8 **49 %** (3 MUX2 per 6.23 µm row; the rest is the shifted-bit wiring channels), `p5_elog` 83 %, `p5_esub` 74 %. Moving `p5_esub` into the empty space right of the FSM (3.56 × ~6 µm) saves nothing by itself: the `p5_elog` row still sets the left side's height, and the space holds only ~10.7 µm of row length against the ~14.4 µm that `p5_elog` + `p5_esub` need. The bigger lever is shift8's wiring channels: with shift8 about 3 µm narrower, and the `p5_elog` + `p5_esub` row packed from 17.97 to ≤ 15.1 µm (it holds 14.43 µm of gates), the chip would be about (15.08 + 7.67) × 21.805 ≈ 496 µm² (each µm off the left side saves ~21.8 µm²).

## Step 10 → 11: no control band (597.8 → 567.1 µm²)

- **Limit found:** after version 10, the chip's height is set by the left side, not the result stage (21.26 µm). The left side is the datapath (13.96), a 1.04 µm control band holding only wires, the FSM and the early-decode row, topping out at 22.985. The empty space right of the FSM (3.56 µm × 3 rows) can't take `p5_elog` + `p5_esub`: their gates need about 14.4 µm of row length, and the space holds about 10.7. So the band was the part to remove.
- **Change (`p5_v11_layout.py`; `p5_layout.il` option `P5L_V11` makes `P5layoutControl` leave these wires to the generated file):**
  - **The FSM moves from y 15.00 to 13.82.** Its bottom GND rail sits 0.14 µm above the datapath's top GND rail (13.91). Sharing one rail put the two blocks' cellTmpl tap contacts on top of each other: the first build had 67 DRC results (CONT.W.1, CONT.SP.1). The two rails are joined as Kevin joins his result-stage rows: one Metal1 strip (x 0–14.58, ending past the FSM rail's end, or there is a METAL1.SP.1.1 notch), plus tap oxide and P-implant over it.
  - **`arith` / `ld_res`:** a Via4 on the FSM output's own Metal4 column, then a Metal5 track over the FSM to the result stage.
  - **`sub`, `fn<1:0>`, `grp<1:0>`:** a Via4–5 stack on their Metal4 columns, then the usual route to the early-decode cells' pins.
  - **`gl<1:0>`:** from the empty space right of the FSM, Metal5 to the result stage.
  - **`c7` / `c8`:** Metal5 up from rca8's Metal4 pins, then Metal5 tracks over the FSM's bottom row.
  - **Result-stage connections:** Via5, then Metal6 up to its top Metal4 pins, then Via5 + Via4.
  - **`sub_e` and `fl<1:0>`:** they start on rca8's / logic8's top pins themselves. Only 0.085 µm lies between the datapath's top edge (13.96) and the FSM's lowest Metal2/Metal3, so a Via2–5 stack sits right on the pin, under the FSM.
  - Every placement is searched against the FSM's real shapes, so nothing is hand-placed.
- **Checks:**
  - alu8: DRC 0, LVS MATCH 37/37, Quantus done.
  - T9 at 10 ns, extracted: 20/20.
  - Extracted sweep: 1.4 ns 20/20, 1.3 ns 15/20 (result<7>/N rising, as in versions 9 and 10).
  - Same cells and schematic as version 10 (the schematic T9 is version 10's).
- **Result: 26.0085 × 21.805 = 567.1 µm²** (−5.1 % vs version 10, −29.5 % vs version 2). The height drops 1.18 µm. The chip's height is still set by the left side (21.805), which is now only 0.545 µm taller than the result stage (21.26). Required delays, extracted: A0 → C flag D 6,204 ps (version 10: 6,204), B2 → bit-7 D 6,196 ps (6,177, 18 ps slower, probably from the wires that now run over the FSM next to the result stage's inputs).

## Step 9 → 10: Kevin's and Meheer's smaller blocks (607.0 → 597.8 µm²)

The first step done by the whole team (`docs/V10_TASKS_KEVIN_MEHEER.md`): Kevin and Meheer each made their block from version 9 as small as possible, and Harkiret integrated both.

- **Result stage, Kevin (`result_stage_c10`, `HARKIRET/scripts/p5_rs_compact10.py`, PR #53):** 8.07 × 22.97 → **7.67 × 21.26 µm** (185.4 → 163.1 µm², −12 %).
  - The VDD/GND straps now run on Metal2 over the cells. That removes the 0.40 µm strap channel.
  - Row 12's gates moved into the empty left ends of the flag rows, so the block is 12 rows instead of 13.
  - To fit, the zero detect uses one gate fewer: Zd = NOR3(NAND2(z1, z2), r6, r7), with the same function. **This is a gate change, so it is a design modification for the report.**
  - Checks: DRC 0, LVS MATCH 46/46 and T4 10/10, in Kevin's account and again in Harkiret's.
- **FSM, Meheer (`MRELE/scripts/p5_fsm_compact10.py`, PR #52):** 17.97 × 5.87 → **14.52 × 5.87 µm** (105.5 → 85.2 µm², −19 %).
  - `fsm_dec` and `fsm_out` are merged into one 3-row block packed as tightly as possible.
  - Outputs drop on Metal4 over the gates, the supply straps are Metal4, and the empty edge strips are gone.
  - Same gates, nets and logic. Checks: DRC 0 and LVS MATCH in both accounts; extracted T8 29/29 and T10 10/10 in Meheer's.
- **alu8 (`p5_v10_layout.py` for step 1, `p5_v10b_layout.py` for step 2; `p5_layout.il` options `P5L_RSW`, `P5L_FSMM4`, `P5L_FSMPINLY`):**
  - **Step 1 (result stage only):** new top-pin x for the Metal6 control columns, which end at 21.11. The output pins use the new 7.67 width.
  - **Step 2 (plus the FSM):**
    - The FSM outputs reach the control tracks on Metal4 risers with one Via4 each.
    - The `start`/`op` alu8 pins are Metal3.
    - The `gl<1:0>` columns sit right of the FSM outputs, and `sub_e` gets a searched column.
    - The FSM's VDD reaches the joint strap over a Metal1 bridge. The early-decode cells' GND rail gets a Metal2 strap from the datapath's top GND rail, right of the FSM.
    - First build: 5 DRC results (OXIDE.X.1, NIMP.E.2, NW.E.1). The tap fill between the FSM's top rail and the cells' rail ran past the FSM's right edge (14.52), where no FSM implant or N-well covers it. Fix: the fill's oxide, N-implant and N-well stop at the FSM's edge; its Metal1 still spans the row.
- **Checks (Harkiret's account, step 2):**
  - FSM: DRC 0, LVS MATCH 22/22.
  - alu8: DRC 0, LVS MATCH 37/37, Quantus done.
  - T9 20/20 at 10 ns, schematic and extracted.
  - Extracted sweep: 1.4 ns 20/20, 1.3 ns 16/20 (one more row than version 9: SHL FF<<4 now passes). Step 1 alone: 1.4 ns 20/20, 1.3 ns 15/20.
- **Result: 26.0085 × 22.985 = 597.8 µm²** (−1.5 % vs version 9, −25.7 % vs version 2). The clock stays at **1.4 ns**. Required delays, extracted: A0 → C flag D 6,204 ps (version 9: 6,236), B2 → bit-7 D 6,177 ps (6,228).
  - At 1.3 ns, result bit 7 / N still fail 0 → 1 in the same five rows as version 9, so the lighter res<7> load didn't fix that path.
- **Why only −1.5 %:**
  - The width shrinks by Kevin's 0.40 µm.
  - The height (22.985) is still set by the left side: datapath + control band + FSM + early-decode row. Meheer's FSM got narrower, not shorter, and is no longer the widest thing in its row. Kevin's block is now 1.72 µm shorter than that left side.
  - Both blocks are smaller, but the box isn't, so white space grows from 21.5 to 54.9 µm². It sits right of the FSM (3.56 × 5.87 µm) and above the result stage (7.67 × 1.72 µm).
  - The next height gain needs the left side shorter: the control band onto Metal5/6 (−1.04 µm) and the FSM + early decode in fewer rows.

## Step 8 → 9 (area step E): no jog channel, narrower FSM (626.8 → 607.0 µm², and 1.4 ns)

- **Limit found:** the chip is the datapath (18.08 µm) + the channel in front of the result stage + the result stage (8.07). Version 8's channel was 1.10 µm ("space B") for two reasons: the three datapath outputs had to jog in it (adder and logic outputs come in on Metal5 at other heights than the result stage's `add_i` / `logic_i` pins; shift8's Metal3 output sits on a different track than `shift_i`), and the result stage could not move left of the FSM's right edge (18.83 µm, wider than the datapath, with an empty strip on its right: "space C").
- **FSM (`HARKIRET/scripts/p5_fsm_compact9.py`, wraps Meheer's `gen_p4.py`, his file unchanged):**
  - The six state lines run on fixed high Metal3 tracks (1.16 / 1.32 / 1.48 µm, above the composites' own Metal3, which ends at 1.00) in both `fsm_dec` and `fsm_out`, so the two blocks need no connecting columns between them.
  - `fsm_out`'s seven outputs (`sub`, `arith`, `grp<1>`, `fn<0>`, `fn<1>`, `grp<0>`, `ld_res`) drop to the bottom edge in one 0.16 µm-pitch strip at its right end instead of between the gates; one buffer (B3) moves to row 2.
  - `done` leaves the FSM's top edge and goes up on Metal4 (x 13.13) over `p5_elog` / `p5_esub`, which use only Metal1–3.
  - Width 18.83 → 17.59 µm minimum; it is padded to 17.97 µm, the width of the `p5_elog` + `p5_esub` row above it (`p5_elog` is 12.69 µm now that it keeps no clear right end for `done`). The FSM is now narrower than the datapath, so it no longer sets the chip's width.
  - Same gates, nets and logic. DRC 0, LVS MATCH.
- **Result stage (`result_stage_c9`, `HARKIRET/scripts/p5_rs_compact9.py`):** Kevin's bit row with its three input tracks fixed (`shift_i` 0.36, `logic_i` 0.52, `add_i` 0.68 µm). In each bit row, a Via3 + short Metal4 riser inside the left mux area (x 0.40 for `add_i`, 0.20 for `logic_i`) brings the pin up to where the adder's and logic unit's Metal5 lines arrive, so they drop straight down through a via stack inside the block. shift8's Metal3 output already runs on the `shift_i` track, so it goes straight across. Same 8.07 × 22.97 µm, DRC 0, LVS MATCH, T4 10/10.
- **alu8 wiring (`p5_v9_layout.py`, `p5_layout.il` option `P5L_V9IN`):** no jogs; the result stage sits at x 18.32, a 0.24 µm channel (version 8: 1.10).
  - **First vlab build: 4 DRC results (NW.SP.1).** At the four VDD rails, shift8's and the result stage's N-wells were 0.24 µm apart (rule: merge them or keep 0.3 µm). Fix in `P5layoutPlace`: for joints narrower than 0.8 µm, an N-well bridge across the joint at each VDD rail (rail ± 0.89 µm, the cells' own N-well height). Versions 2–8 have no such joint and are unchanged. N-well is not extracted, so it doesn't change T9 or the delays.
- **Checks:** FSM DRC 0, LVS MATCH. `result_stage_c9` DRC 0, LVS MATCH, T4 10/10. alu8 DRC 0, LVS MATCH 37/37, Quantus done. T9 extracted 20/20 at 10 ns; sweep 1.6, 1.5 and **1.4 ns** pass (20/20; version 8 missed one row at 1.4); 1.3 ns 15/20, 1.2 ns 4/20.
- **Result:** 26.4085 × 22.985 = **607.0 µm²** (−3.2 % vs version 8, −24.5 % vs version 2). Clock **1.5 → 1.4 ns**, most likely from the shorter wires into the result stage (the adder and logic outputs no longer jog through the channel). Required delays, extracted: A0 → C flag D 6,236 ps (version 8: 6,261), B2 → bit-7 D 6,228 ps (6,239).

## Area: where the 804 µm² goes, and what could shrink it (after the delay work)

Ruler box 29.12 × 27.62 µm. To scale (µm):

| Region | Size | What's there |
|---|---|---|
| Datapath row: rca8, logic8, shift8 | 18.08 × 13.96 | cells |
| Channel between shift8 and result_stage | 2.52 × 13.96 = 35 µm² | jog wires only |
| result_stage (sets the height) | 8.07 × 26.2 = 211 µm² | cells, full height |
| Control wiring between datapath and FSM | 20.25 × 1.84 = 37 µm² | wires only |
| FSM | 20.25 × 5.87 | cells |
| Above the FSM (version 3) | 20.25 × 5.23 = 106 µm² | `p5_esub` uses 11 µm², wires on Metal5/6 the rest; version 4's `p5_elog` uses another 29 µm² |
| Left pin strip (clk, rst) | 0.43 × 27.6 = 12 µm² | two Metal2 pins |
| Bottom strip (shifter select wires) | 0.715 × 29.1 = 21 µm² | three Metal3 tracks |

About 200 µm² (a quarter) holds wires but no transistors. Ideas, biggest first (estimates, not yet tried):

1. **Re-fold result_stage to the height of the datapath + FSM stack (about −9 %).**
   - It is 8.07 wide × 26.2 tall and sets the chip height. Folded to about 9.0 × 23.5 (same cell area), the height drops to about 24.4 µm and the width grows by about 1 µm: about 730 µm².
   - Needs Kevin's generator with fewer, longer rows.
2. **Remove the 2.52 µm channel (about −9 %, −70 µm²).**
   - The channel holds the Metal4 jogs that bring the adder and logic outputs (on Metal5 over the blocks) down to result_stage's input tracks. Doing those drops on Metal6 over shift8 instead (the datapath doesn't use Metal6) would let result_stage abut shift8.
3. **Pull the edge strips inside (about −4 %, −33 µm²).**
   - Put clk/rst on Metal2 inside the FSM's left edge.
   - Run the three shifter-select wires on Metal5 over the datapath instead of under it.
4. **Drop the 1.84 µm control channel (about −5 %, −40 to −50 µm², if the height is set by this stack after step 1).**
   - Put the FSM directly on the datapath's top rail.
   - Run the FSM-to-datapath controls on Metal5/6 over the cells, as `p5_esub` / `p5_elog` already do.
5. **Layout tricks behind these:**
   - Abut rows and share rails (already used).
   - Wire on Metal5/6 over cells instead of in channels (used from version 3 on).
   - Fill empty corners with logic that otherwise needs its own space (version 3 / 4 cells).
   - Fold tall blocks to match the neighbour's height.
   - Keep pins on the block edge instead of in separate strips.

Idea 3 is done (version 5, 771.7 µm²). Building it showed that ideas 1, 2 and 4 are tied to each other, so the 600–650 µm² estimate above was too optimistic:

- **Idea 2 (channel):** the FSM is 20.25 µm wide and sits above the datapath. result_stage runs the full height, so it starts right of the FSM (x 20.60). Without the channel it would start at x 18.08 and overlap the FSM.
  - So the channel can only go if the FSM gets narrower than 18.08 µm (Meheer's block, now three rows of four sub-blocks), or if result_stage's flag rows (rows 8–14) move off its top.
- **Ideas 1 and 4 (height):** the box height is result_stage (top 26.9), but the stack on the left is almost as tall: datapath 13.96, control band 1.84, FSM 5.87, the version 3/4 cell row to 23.52, then their Metal5 tracks to 26.4.
  - A shorter result_stage only pays off if that stack shrinks too: the band removed, and the version 3/4 tracks moved down over the FSM.
- **What a real gain would take:** a new floorplan. result_stage would be split (bit rows next to shift8; flag registers and flag logic refolded into rows beside the FSM) or the FSM reshaped, with all the control wiring redone.
  - Our estimate: about 690–740 µm² (another 5–10 %), for a rewrite of two teammates' block generators plus a full re-verification. That is several hours with real risk this close to the deadline.

Each has to pass DRC, LVS and the extracted T9 again, so they come after the delay step is finished.
