# viz-scenes: test review findings (Phase 10)

Reviewer: `mason:reviewer`, read only, in two passes. Saved by the orchestrator. The first pass had no base copy of the
existing tests (the orchestrator's export lacked them) and had not read all the code; the second pass covered both.

| # | Severity | Finding | Outcome |
|---|---|---|---|
| T-1 | NIT | `test_r13_deep_wraps_round_a_long_list_of_slots`: the comments give the wrong slot numbers (3600 s is slot 20, 3780 s is slot 21); the asserted values are right | comments corrected |
| T-2 | MINOR, withdrawn | No controller test with a track index outside the title list | the view already gives an empty title, so the named break changes nothing; a test is added all the same |
| T-3 | MINOR, withdrawn | R25 uses real time | both sides are timed in turn, call by call, best of four rounds; not run under deliberate load |
| T-4 | question, refuted | Could a scene stay in a holder that is cancelled during its build? | no: `Builder.step` clears `frames` after the build, before `finished` is set; three tests cover before, during and after |
| T-5 | NIT | `test_ui_engine.py`: `TIMES ={...}` has its space on the wrong side | corrected |
| T-6 | NIT, question | `SCRATCH` in `test_ui_engine.py` names `view`, `px` and `py`, which the spec's list does not | left: those buffers are redrawn each frame (`view` is the shown part of `pad`), so they are scratch; `view` is recorded in D-606 |

Existing tests (`test_ui_engine.py`, `test_ui_app.py`): every changed line was compared with R27. No test removed, nothing
loosened; three assertions are stronger than before.

R1 to R26: proven, each of them, by reading. R25 is accepted as a real-time test. The scene bodies were not read line by
line in this review, as R1 to R4 compare their pixels with the design's.

Also corrected here: seven section comments in `test_viz_scenes.py` that carried requirement numbers (`phase.sh 9`).

Verdict for Phase 10: PASS.
