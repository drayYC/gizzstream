---
feature: init-workspace
---
# Spec: init-workspace

size: small
build-type: feature
release: docs/CONTEXT.md
release: docs/ARCHITECTURE.md
release: docs/TECHSTACK.md
release: docs/CODEMAP.md
release: docs/DEPENDENCIES.md
release: docs/ASSUMPTIONS.md
release: agents/IMPLEMENTATION.md
release: agents/MEMORY.md
release: agents/init-workspace-flow-state.md
release: .gitignore
Ungated: none

**TLDR.** Put the eight reviewed context docs from `plans/init-workspace/drafts/` in place, so later sessions start with
the facts. No program file, test or existing doc changes.

## Delta

- **Added** `docs/CONTEXT.md`, `docs/ARCHITECTURE.md`, `docs/TECHSTACK.md`, `docs/CODEMAP.md`, `docs/DEPENDENCIES.md`,
  `docs/ASSUMPTIONS.md`: copied from the drafts.
- **Added** `agents/IMPLEMENTATION.md`, `agents/MEMORY.md`: copied from the drafts.
- **Added** `agents/init-workspace-flow-state.md`: the flow's state file. Transient; may be deleted afterwards.
- **Modified** `.gitignore`: add `# Mason` and `agents/TEMP/` at the end.
- **Removed** `plans/init-workspace/drafts/`, once the copies are confirmed equal.

## Requirements

- **R1** Each file in place is byte-equal to its draft, apart from the state file, which is marked COMPLETE.
- **R2** `git status` shows no change outside the released paths and `plans/`.
- **R3** `.gitignore` differs only by the two added lines and a blank line before them.
- **R4** Nothing is committed or pushed unless the owner asks.
