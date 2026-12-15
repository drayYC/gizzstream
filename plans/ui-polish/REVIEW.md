# Phase 6 review: ui-polish (code + tests, Small)

Reviewer verdict: PASS, no major findings. Static read only.

1. Minor 65. test/test_ui_polish.py:411-412 main wiring test only greps source for "on_shown="; capture Renderer kwargs instead. [fixed]
2. Minor 60. test/test_ui_polish.py:455-457 the 4 live Opening frames are checked only for size; compare to a live run with no prebuilt data. [fixed]
3. Minor 60. docs/UI.md demo paragraph (~560) mixes 20 fps (36 frames, 1.8 s) with the 6.4 s read; state the 10 fps worst case (5.9 s). [fixed]
4. Nit 60. test/test_sonos.py:1094-1097 fake add_to_queue silently drops position/as_next; take **kwargs so any other argument raises. [fixed]
5. Nit 60. AMENDMENTS does not list the 4 test_ui_menus.py power tests changed for the old immediate reboot; record in REPORT. [fixed: listed in REPORT.md]
6. Nit 60. docs/UI.md ~786 over-long line after reflow. [fixed]
