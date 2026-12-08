; HARKIRET/scripts/p5_period_sweep.il - T9 clock-period sweep (delay bonus, handout p. 51).
; load from the CIW, then  P5sweep(list(1 2) list(8 6 5 4 3 2.5 2 1.5 1.2 1) "schematic")
; Each run: alu8_tb with the version's alu8, the OFFICIAL T9 at period P from the professor's
; make_vectors.py with the period option (vectors/official/t9_period/t9_p<P>/, received 2026-11-26),
; strobes at slot start + 2.4 P, check_vectors.py. Periods without an official folder fall back to the
; team-generated file in verification/vectors/t9_sweep (same stimulus) and are marked "team" in the log. Writes HARKIRET/results/period_sweep/<view>_v<k>_p<P>_*
; and summary_<view>.csv (version, period, PASS/FAIL, rows matched), then commits and pushes.
procedure(P5sweep(versions periods view)
  let((repo out sum p tag vec exp pre line)
    repo = strcat(getShellEnvVar("HOME") "/ee477-alu8-final-project")
    out = strcat(repo "/HARKIRET/results/period_sweep")
    createDir(out)
    ; the summary accumulates across calls (a finer sweep adds rows); header only for a new file
    sum = sprintf(nil "%s/summary_%s.csv" out view)
    unless(isFile(sum) sum = outfile(sum "w") fprintf(sum "alu_version,period_ns,result,rows\n") close(sum))
    foreach(v versions
      P5useVersion(v)
      ; "extracted": the test bench config with the DUT bound to alu8 av_extracted (p5_extracted.il)
      when(view == "extracted" P5cfg(v))
      foreach(per periods
        tag = if(floatp(per) && per != fix(per) sprintf(nil "%g" per) sprintf(nil "%d" fix(per)))
        vec = sprintf(nil "%s/vectors/official/t9_period/t9_p%s/t9_alu8.vec" repo tag)
        exp = sprintf(nil "%s/vectors/official/t9_period/t9_p%s/expected.csv" repo tag)
        unless(isFile(vec)
          printf("SWEEP| %g ns: no official file, using the team-generated one\n" float(per))
          vec = sprintf(nil "%s/verification/vectors/t9_sweep/t9_p%s.vec" repo tag)
          exp = sprintf(nil "%s/verification/vectors/t9_sweep/t9_p%s_expected.csv" repo tag))
        ; raw Spectre data (~330 MB a run) and the per-cycle samples stay outside the repo, in
        ; ~/work_gpdk045/p5_sweep; only the strobes, the check and the stimulus are copied in
        createDir(strcat(P5WORK "/p5_sweep"))
        pre = sprintf(nil "%s/p5_sweep/%s_v%d_p%s" P5WORK view v tag)
        errset(VERrun(P5LIB "alu8_tb" if(view == "extracted" "config" view) vec 20 float(per) pre P5MODEL "mc" nil) t)
        system(sprintf(nil "cd %s && env -u PYTHONHOME -u PYTHONPATH -u LD_LIBRARY_PATH /usr/bin/python3 -E scripts/check_vectors.py --samples %s_strobes.csv --expected %s --outputs 'result[7:0]' --outputs Z --outputs N --outputs C --outputs V --outputs done > %s_check.txt 2>&1; echo \"%d,%s,$(tail -1 %s_check.txt | sed 's/,/;/g')\" >> %s/summary_%s.csv; cp %s_strobes.csv %s_check.txt %s_stim.scs %s/ 2>/dev/null"
                       repo pre exp pre v tag pre out view pre pre pre out))
        line = nil
        let((p l) p = infile(sprintf(nil "%s/summary_%s.csv" out view)) while(gets(l p) line = l) close(p))
        printf("SWEEP| %s" line)))
    P5useVersion(2)
    system(sprintf(nil "cd %s && git pull -q --rebase origin $(git rev-parse --abbrev-ref HEAD); git add HARKIRET/results/period_sweep && git commit -qm 'P5: T9 clock-period sweep (%s view, vlab)' && git push -q > /tmp/sweep_push.log 2>&1; git log --oneline -1 >> /tmp/sweep_push.log" repo view))
    let((p l) p = infile("/tmp/sweep_push.log") while(gets(l p) printf("SWEEP| push %s" l)) close(p))
    t))
printf("p5_period_sweep loaded\n")
