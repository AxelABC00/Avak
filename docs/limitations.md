# Known limits

## The argument

1. **It is a demonstration, not a certified system.** AVAK does not show that a drone is safe,
   and it claims no compliance with EASA or any other rules. It shows how an argument can be
   computed from evidence, and what happens when the evidence is missing or weak.
2. **Two parts are not written.** Robustness (`Sn-ROB`) and comparison with a previous model
   (`Sn-REG`) have a requirement but no measurement. They stay UNDEVELOPED.
3. **Most acceptance numbers are our own choice.** The `rationale` field in
   `specs/requirements.yaml` says so for each one. No standard was used to set them.
4. **Hashes detect change, not forgery.** Evidence files are not signed. Someone who edits a
   metric in an evidence file by hand can turn a node green.
5. **Fault injection tests the generator only.** It starts from synthetic evidence that passes
   everything. It says nothing about the detector or the monitor.
6. **The second checker is not a second author.** It was written separately from the monitor,
   from the same `ODD.yaml`, but in the same project. A shared misunderstanding stays hidden.

## The demo result

7. **HOLD comes mostly from the confidence rule.** 33 of the 47 recorded segments reach HOLD.
   Without the per-class `min_confidence` rules it would be 3. So in this recording HOLD
   usually means "the detector is unsure", not "the drone left its envelope". With these
   settings a real drone would keep stopping. The thresholds were not changed after seeing this.
8. **The recording covers only part of the ODD.** The top ground speed is 3.7 m/s, while the
   ODD says 0-15 m/s. Of 10 equal bins, those with at least 30 frames are 2 for speed, 7 for
   altitude and 5 for brightness. Nothing can be said about fast flight.
9. **The stock detector is weak here.** `yolo11n` (COCO) reaches recall 0.25 and precision 0.22
   on the 1,000 frames. COCO has no Van or Trailer class, so those objects are always missed.
   The author's earlier measurements of a YOLO11n fine-tuned on AU-AIR were mAP50 0.186 on the
   validation set, and precision 0.56 / recall 0.19 on a sample. Those weights are not included,
   so the numbers cannot be reproduced from this repository.
10. **Latency was recorded on a laptop** (Apple M1 Pro), not on flight hardware. `avak demo`
    reads the recorded values; it does not time your machine.
11. **The HOLD timing test injects its excursions.** The recorded time stamps are real, the
    437 ODD violations added to them are not.

## The monitor

12. **Weather and viewing angle are not checked.** They are written in the ODD as assumptions;
    AU-AIR has no labels for them.
13. **The monitor sees objects only through the detector.** An object that is not detected
    cannot raise a class alarm.
14. **"Nearest valid value" is a simple clamp** to the allowed range, not an explanation method.
15. **Class rules know eight names only**, those of AU-AIR. `ODD.yaml` refuses any other name,
    so that a typing error cannot switch a rule off. Objects of other classes are measured and
    checked against the system limits, but cannot have their own band.
16. **Replay only.** Nothing was tested on a drone or in a closed-loop simulator.

## Licences

17. This repository is Apache-2.0. Ultralytics YOLO, needed only for `avak run`,
    `scripts/record_demo.py` and training, is **AGPL-3.0**. Check its terms, or use another
    detector, before you build a product on it.
18. The files in `demo/` come from AU-AIR and are **not** Apache-2.0. The dataset's licence
    statements contradict each other; see `demo/NOTICE.md`.
