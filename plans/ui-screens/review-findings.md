# Review findings: ui-screens, Phase 3 round one

Spec blob reviewed: 09123021a7693783cda7c716ebb2cf8cca46d00b. Reviewer's verdict: changes requested, no blockers. Validation files: no egress; the dry run is safe to run (pin fb80d195).

1. MAJOR, high. spec S3 and section 4: a mean over the whole picture cannot catch a small icon in the wrong colour, a 4 px move of a small label or a 12 px font off by one, which the spec says `screen_parity` must catch. Fix: keep the limit of 2, add a cap on the count of clearly different pixels, and name those mutations in `parity_can_fail`. [fixed]
2. MAJOR, high. V1 accepts one empty test per key. Fix: require counts visible in the XML: 46 screen cases, 6 strip cases, the title-table cases. [fixed]
3. MAJOR, medium. S13 and PLAN T7: the tool tests need a temporary copy of the references, but no way to point the tool at one is named. Fix: name one seam; the refusal stays tied to the repo's `test/`. [fixed]
4. MINOR, high. Unstated details: collecting count's width, dots in the searching row, floor or round for seconds, characters allowed in a file-name prefix, how `text_stays_in_picture` captures text boxes. [fixed]
5. MINOR, medium. S8: a 150 px title runs under the menu counter, under confirm's black box, and into the Dial's TAPES label. Fix: limit titles to the free room, and test for overlap. [fixed]
6. MINOR, medium. The card must say plainly that S15's method differs from the approved one, and list S7 and S9 as behaviour the brief did not ask for. [fixed]
7. MINOR, high. Ruling 8 (docstrings name the spec state and the reference PNG) has no requirement. [fixed]
8. MINOR, medium. The suite's time may be tight against V1's 155 s; 15 s for the new tests is only a "should". [fixed]
9. MINOR, medium. `--update-references` with no names rewrites every file that differs at all; S6 and the memo say only failing ones. [fixed]
10. MINOR, medium. S15: where raqm rejects breaks, the classic selection lists may be spaced differently from the box. Nothing regresses (it crashed before), but the text should say so. [fixed]
