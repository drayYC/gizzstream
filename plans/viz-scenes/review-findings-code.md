# viz-scenes: code review findings (Phase 6)

Reviewer: `mason:reviewer`, read only, on the uncommitted build over 0ded49c. Saved by the orchestrator.

## Pass 1 (partial: the reviewer stopped before reading all of it, and was resumed)

| id | severity | where | finding | outcome |
|---|---|---|---|---|
| O-1 | MAJOR (found by the orchestrator in Phase 5) | `artpack._decode` | Only the first IHDR of a PNG is checked; Pillow also takes a later one, so a crafted file could be decoded past the 1024 px limit | open |
| V-1 | MINOR | `artpack.pack_for`, `icon_mask` | The module lock is held for the whole read, decode and resize, so the render thread can wait on the builder thread, or convert a pack itself | open |
| V-2 | MINOR | `artpack._sprite` | The width after the whole-number upscale has no cap: a 1024x1 pixel-art PNG with height 48 becomes 49152x48 | open |
| V-3 | NIT | `artpack.icon_mask` | A failed icon decode is not cached and is tried again on each `Dvd` | open |

Not read in pass 1: the scenes from Fire on, scenes.py 1-295, both test files, the docs, states.py from 1238, the scope check, the R1-R29 table.

## Pass 2 (the rest)

| id | severity | where | finding | outcome |
|---|---|---|---|---|
| V-4 | MINOR | `docs/UI.md` | "Five scenes build on their earlier frames" leaves out `scope`, `strings` and `infinity` (reviewer's reading of `_Glow`) | open |
| V-5 | MAJOR | `artpack._decode` | The same as O-1. Checking the opened image's size before `convert` is enough: `Image.open` allocates no pixels | open |
| N-1 | NIT | `scenes.Fuse` | `self.drag` is set and never used | open |
| N-2 | NIT | `scenes.Lino` | int64 products would differ on a 32-bit Python; the reference does the same | left: the box runs a 64-bit system and the reference wins for pixels |

## Fix round

- O-1 / V-5: fixed. Before: a crafted 79 KB file (8x8 header, then 9000x9000) was decoded, 769 MB peak. After: refused with one line, "too large", memory 34 to 36 MB.
- V-1: left, with the reason in D-615. Measured: built-in packs 4 to 50 ms, the largest allowed about 0.55 s, once per start, on the Mac.
- V-2: fixed, width at most 120 px; wide art is shrunk, not dropped (D-614, second turn of the fix round). That turn's report was not delivered, so the orchestrator checked it by running: 1024x1 at height 48 gives 122x3 with a peak of 66 KB, 800x100 gives 122x17, six ordinary sizes and all 22 built-in sprite frames are identical to before.
- V-3: not reproduced. A failed icon is already remembered: 4 calls made 1 decode and 1 log line. A test guards it.
- V-4: fixed. Measured over 28 scenes: five differ at every time, `scope`, `strings` and `infinity` only in their first two seconds.
- N-1: fixed; frames of `fuse` identical. N-2: left (see above).

Reviewer's table: R4 to R7, R9 to R11, R13 to R16, R18, R21 to R24, R26, R27 met by reading; R1 to R3, R8, R12, R17, R25, R28 by test; R19 met with V-1 to V-3; R20 met but for V-5; R29 met but for V-4. No test loosened, nothing outside the scope list. Verdict: PASS, fix V-5 before release.

## Re-review of the fix round

No findings. V-3: the reviewer agrees that a failed icon is decoded once. Verdict for Phase 6: PASS (by reading; the measurements are the engineer's and the orchestrator's).
