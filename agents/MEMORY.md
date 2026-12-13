# AGENT MEMORY

Generalized reusable lessons from agent sessions.
Root causes converted into preventive rules, not incident-specific notes.
Entries are h3 headers with [ACTIVE|RETIRED] status.
Content: brief, grep-friendly, MECE across sections.
Style: one-liner per entry, optional sub-bullets for context.
Keep template entries so that AI knows how to fill them in later on.

## Preventive Rules

### <Generalized Preventive Rule> [ACTIVE|RETIRED]
[Root cause, Reasons, Problems]

### Guard an opt-in test against being named directly [ACTIVE]
pytest skips collection rules for files named on the command line, so `pytest test/test_archivary.py` would have run `sudo`. (test-harness D-16)

### Make fakes raise on anything they do not implement [ACTIVE]
A silent no-op lets a test pass on a command that did nothing. (test-harness D-17)

### Log network errors by type and code, never their text [ACTIVE]
The text can hold a full address, and a Plex address holds an access key. (sonos D-55, D-68)

### Do not let one bad device hide the others [ACTIVE]
Skip a speaker that cannot be read and return the rest. (sonos D-64, D-65)

### Keep branch names out of docs [ACTIVE]
They go stale. (ui-engine D-44)

## What Worked

### <Generalized What Worked> [ACTIVE|RETIRED]
[Root cause, Reasons, Problems]

### Break the code on purpose to test the tests [ACTIVE]
Passing tests had missed real failures. Planted mistakes showed gaps in the harness (test-harness D-10) and three kinds of port error out of 35 planted (ui-engine D-49).

### Test button handlers without threads [ACTIVE]
Run the press directly so results do not depend on timing. Use real threads only to prove a lock holds. (sonos D-82, D-84)

### Run import-order tests in a child process with a short environment and a time limit [ACTIVE]
The result then does not depend on the owner's shell, and a hang cannot stop the suite. (ui-engine D-43)

### Make generated fixtures byte-identical [ACTIVE]
Fixed zip dates and sorted keys mean a second run gives the same file. (ui-engine D-33)

## What Failed

### <Generalized What Failed> [ACTIVE|RETIRED]
[Hypothesis, Root cause, Reasons, Problems]

### A "nothing was sent" test that cannot fail [ACTIVE]
`test_follow_player__observer_sends_nothing_to_the_room` passes whatever the code does. Check that such a test fails when the call is made. (sonos REPORT, open findings)

## Discoveries

### <Generalized Discovery> [ACTIVE|RETIRED]
[Usage, Reasons, Problems]

### Mason's approval gate cannot read a release path with a space [ACTIVE]
The line is dropped. Release the folder instead, such as `docs/` for `docs/Trixie Setup.md`. (sonos D-63)

### Import `config` before `utils` [ACTIVE]
They import each other, and `utils` first fails. (test-harness D-6)

### archive.org download addresses redirect [ACTIVE]
A player may report a different address from the one it was given, so compare file names. (sonos D-29)
