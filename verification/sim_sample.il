; verification/sim_sample.il - run any T9-style vector file on alu8_tb and sample it
; for verification/check_cycles.py (every cycle) and scripts/check_vectors.py (strobes).
;
; Same simulator setup as AKWANG/scripts/p1_t9.il (vec_include stimulus, the VDD / VDD_DUT / GND
; sources, tran with maxstep 20p, save allpub), so results are comparable with Andrew's T9 runs.
;
; Usage (CIW or virtuoso -nograph -replay), after alu8_tb is bound to the real alu8:
;   load("verification/sim_sample.il")
;   VERrun("EE477_ALU8_P1" "alu8_tb" "schematic"           ; or "config" for the extracted view
;          "/home/you/ee477/verification/vectors/rand_s1.vec"  ; absolute path
;          100 10.0                                         ; number of slots, clock period (ns)
;          "/home/you/work_gpdk045/VER/rand_s1"             ; results dir and CSV prefix
;          "/home/ee577@vlab.usc.edu/CDS_GPDK45/gpdk045_v_5_0/models/spectre/gpdk045.scs" "mc"
;          nil)                                             ; or internal nets, see below
; then, in a shell:
;   python3 verification/check_cycles.py --vec <vec> --samples <prefix>_cycles.csv
;   python3 scripts/check_vectors.py --samples <prefix>_strobes.csv --expected <vec minus .vec>_expected.csv \
;       --outputs 'result[7:0]' --outputs Z --outputs N --outputs C --outputs V --outputs done
;
; Internal nets (optional): a list of (column net) pairs, e.g.
;   list(list("s0" "/DUT/I_fsm/s<0>") list("s1" "/DUT/I_fsm/s<1>") list("s2" "/DUT/I_fsm/s<2>")
;        list("ld_res" "/DUT/ld_res"))
; Use the instance names of the real alu8 schematic. Column names must be the ones
; check_cycles.py knows: s0 s1 s2, ld_res, S_IDLE ... S_DONE.

procedure(VERrun(lib tb view vec nSlots periodNs prefix modelPath section internals)
  let((stim p stopNs)
    stopNs = (60.0 * (nSlots + 1) + 10.0) * periodNs / 10.0
    stim = strcat(prefix "_stim.scs")
    p = outfile(stim "w")
    unless(p error("VERrun: cannot write %s" stim))
    fprintf(p "simulator lang=spectre\nvec_include \"%s\"\n" vec)
    fprintf(p "PVDD (VDD 0) vsource dc=1\nPDUT (VDD_DUT 0) vsource dc=1\nPGND (GND 0) vsource dc=0\n")
    close(p)
    simulator('spectre)
    design(lib tb view)
    resultsDir(prefix)
    modelFile(list(modelPath section))
    stimulusFile(?xlate nil stim)
    analysis('tran ?stop sprintf(nil "%gn" stopNs) ?maxstep "20p")
    temp(27)
    saveOption('save "allpub")
    foreach(n internals save('v cadr(n)))
    run()
    VERsample(prefix nSlots periodNs stopNs internals)))

procedure(VERsample(prefix nSlots periodNs stopNs internals)
  let((outs p q te tm k)
    outs = list("result0" "result1" "result2" "result3" "result4" "result5" "result6" "result7"
                "Z" "N" "C" "V" "done")
    openResults(strcat(prefix "/psf"))
    selectResult('tran)
    ; every rising clock edge (at half a period, then every period): an early and a late sample
    p = outfile(strcat(prefix "_cycles.csv") "w")
    fprintf(p "edge_ns,phase,time_ns")
    foreach(s outs fprintf(p ",%s" s))
    foreach(n internals fprintf(p ",%s" car(n)))
    fprintf(p "\n")
    te = periodNs / 2.0
    while(te + 0.9 * periodNs < stopNs
      foreach(ph list(list("early" 0.4) list("late" 0.9))
        tm = te + cadr(ph) * periodNs
        fprintf(p "%g,%s,%g" te car(ph) tm)
        foreach(s outs fprintf(p ",%.4f" value(VT(strcat("/" s)) tm * 1e-9)))
        foreach(n internals fprintf(p ",%.4f" value(VT(cadr(n)) tm * 1e-9)))
        fprintf(p "\n"))
      te = te + periodNs)
    close(p)
    ; the official strobes: slot start + 24 ns, scaled with the period
    q = outfile(strcat(prefix "_strobes.csv") "w")
    fprintf(q "strobe_ns")
    foreach(s outs fprintf(q ",%s" s))
    fprintf(q "\n")
    for(k 1 nSlots
      tm = (60.0 * k + 24.0) * periodNs / 10.0
      fprintf(q "%g" tm)
      foreach(s outs fprintf(q ",%.4f" value(VT(strcat("/" s)) tm * 1e-9)))
      fprintf(q "\n"))
    close(q)
    printf("VERsample: wrote %s_cycles.csv and %s_strobes.csv\n" prefix prefix)
    t))

printf("sim_sample.il loaded: VERrun(lib tb view vec nSlots periodNs prefix modelPath section internals)\n")
