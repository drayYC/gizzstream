# ASSUMPTIONS

Purpose: what these docs do not know for sure. Only the owner, or a real box, can settle these.
Style: one header per item with confidence and the file an answer would change. Delete an item once it is settled and that file is updated.

## Questions for the owner

### Is the phish.in key in `update.sh` known and accepted?

Git history shows upstream committed it in 2021-2022. Assumed: nobody has reviewed it for this fork. Confidence: low.
Changes: `docs/ARCHITECTURE.md` (Traps)

### Is the 20 s date revert meant to be display only?

The screen returns to the playing date, but Select still loads the date the knobs were left on. Assumed: upstream behaviour, not a decision. Confidence: medium.
Changes: `docs/CONTEXT.md`, `docs/ARCHITECTURE.md` (State)

### Is it acceptable that logs hold Plex login details?

All options are logged at startup. Assumed: a defect not yet fixed, not a choice. Confidence: medium.
Changes: `docs/ARCHITECTURE.md` (Traps)

### Which formatter is right?

The settings disagree: autopep8 at 180 columns, yapf at 128. Assumed: neither is enforced; match the file you edit. Confidence: low.
Changes: `docs/TECHSTACK.md`

## Inferred, not confirmed

### How many boxes there are

"First unit, a second, a gift" comes from the design spec and the Sonos brief, not from the owner directly. Confidence: medium.
Changes: `docs/CONTEXT.md`

### gpiozero uses one thread for all callbacks

Taken from the `button_handler` docstring and the freeze it fixed. Not measured on a box. Confidence: high.
Changes: `docs/ARCHITECTURE.md` (Threads and locks)

### Traps found by reading

The `KeyError` exit, the empty-archive crash and the `free_event` race were read in the source, not reproduced. Confidence: high for the first two, medium for the race.
Changes: `docs/ARCHITECTURE.md` (Traps, Threads and locks)

### Plans for the new screen

Build order and design rules come from `plans/ui-engine/` and may change as builds are approved. Confidence: medium.
Changes: `docs/CONTEXT.md`, `docs/ARCHITECTURE.md`
