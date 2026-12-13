# Phase 6 review findings: test-harness

Verdict: PASS, no blockers, no major issues. R1-R11 all met (R9c by a weaker test, finding 5).

1. MINOR, medium. test/conftest.py: `FakeArchive.year_list()` includes 1970, which has no shows; the real one returns only years with shows. [fixed]
2. MINOR, medium. test/conftest.py: `FakeMPV.command()` silently ignores every command but `loadfile`, and an unset property reads as None; a later player test could pass on a no-op. [fixed: unknown commands raise; the None for an unset property is documented]
3. MINOR, medium. timemachine/utils.py:46,96: importing the program runs `cat /etc/os-release` and `board_version.sh`, which the `os.system` recorder does not stop. [rejected: both only read text files; `board_version.sh` greps the boot config and touches no hardware or audio]
4. MINOR, high. DEVELOP.md: the archive tests are "skipped otherwise"; they are not collected at all. [fixed]
5. MINOR, medium. test/test_harness.py: the empty-year test would also pass if `_skip_empty_dates` were deleted. [rejected: the spec asks for exactly this no-change result, and the day and month tests fail without the skip logic]
6. MINOR, medium. test/test_harness_hooks.py: child runs inherit `PYTEST_ADDOPTS`, so an inherited `--junitxml` would overwrite the parent's report. [fixed]
7. Unverified by the reviewer: whether naming `test/test_archivary.py` on the command line bypasses the opt-in rule and runs `sudo`. [fixed: it did bypass the rule; a second hook now blocks the import, with a regression test]

## Re-review of the fixes

Verdict: PASS, all fixes correct.

8. MINOR, medium. test/test_harness_hooks.py: no test names the file by absolute path, or names it with the opt-in set. [rejected: the rule matches on file name only, and pytest calls the same hook for folder runs, so the existing opt-in test fails if the hook always blocks]
