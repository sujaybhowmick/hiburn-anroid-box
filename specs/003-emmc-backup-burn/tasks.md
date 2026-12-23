# Tasks: eMMC Backup and Image Burning for Hi3798MV100

**Input**: Design documents from `specs/003-emmc-backup-burn/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, quickstart.md

**Tests**: Required. Constitution IV (NON-NEGOTIABLE): write each story's tests first, run them, and record
in `specs/003-emmc-backup-burn/test-evidence.md` that they fail because the behaviour is missing.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **HARDWARE**: Needs the user at the box. Tasks marked **WRITES eMMC** also need the user's go-ahead

---

## Phase 1: Setup

- [X] T001 Run `make test` on the unchanged branch and record the result as the baseline in `specs/003-emmc-backup-burn/test-evidence.md`

---

## Phase 2: Foundational (blocks all stories)

- [X] T002 Add `FakeBox` to `tests/fakes.py`, based on `FakeConsole`: sparse memory and eMMC contents; `printenv`, `setenv`, `mmcinfo`, `mmc read`, `mmc write`, `crc32`, `mw.l` and `tftp` replying exactly as in research.md "Output of the real box"; hexadecimal input and decimal output (R1); a record of all commands. It can be told to fail: read or write `ERROR`, no reply, garbled echo, changed data in memory, silent write failure
- [X] T003 Add a TFTP stand-in for `FakeBox` to `tests/fakes.py` that moves real bytes between files and its memory, and can fail at a chosen piece

**Checkpoint**: Existing tests still pass

---

## Phase 3: User Story 1 - See what is on the box (Priority: P1) 🎯 MVP

**Goal**: `partitions` lists names, positions, sizes, and what is protected or backed up by default

**Independent Test**: The simulated box with the recorded layout gives the 22 known partitions

### Tests for User Story 1

- [X] T004 [P] [US1] Tests in `tests/test_emmc.py` for layout parsing: the 22 partitions of the recorded layout, `kernel` at 150 MiB, `sdcard` of 4408 MiB; and refusal of layouts that are missing, malformed, past the capacity, have repeated names, names with `/` or `..`, a size-less partition that isn't last, or no `private` (FR-001, FR-002)
- [X] T005 [P] [US1] Tests in `tests/test_console.py` for `UBootClient.mmc_info`: the capacity from the real output, and an error if there is none
- [X] T006 [P] [US1] Tests in `tests/test_devices.py`: `partitions` prints the table and marks protected ones; it is refused for `camera` before connecting (FR-019)
- [X] T007 [US1] Run T004-T006, confirm that they fail for the expected reason, and record it in `specs/003-emmc-backup-burn/test-evidence.md`

### Implementation for User Story 1

- [X] T008 [US1] Add the eMMC part of the profiles to `hiburn/devices.py`, following `data-model.md` `Device profile.emmc`, `Device profile.emmc.protected` and `Device profile.emmc.not_in_default_backup`
- [X] T009 [P] [US1] Add `mmc_info` to `hiburn/u_boot_client.py`
- [X] T010 [US1] Create `hiburn/emmc.py` with layout parsing that enforces `data-model.md` `Partition.name`, `Partition.offset`, `Partition.size` and its layout rules, and sets `Partition.protected` and `Partition.in_default_backup`
- [X] T011 [US1] Add the `partitions` action to `hiburn/actions.py`, with a shared check that refuses devices without `emmc`, and register it in `hiburn_app.py`
- [X] T012 [US1] Run `make test` (targets in `Makefile`); all pass
- [X] T013 [US1] HARDWARE: Run H1 of `specs/003-emmc-backup-burn/quickstart.md` and record the result in `specs/003-emmc-backup-burn/research.md` (SC-001)

**Checkpoint**: The partition map is proven on the real box

---

## Phase 4: User Story 2 - Back up the box (Priority: P1)

**Goal**: `backup` saves verified partitions; `verify_backup` checks them later without the box

**Independent Test**: A backup of the simulated box equals its eMMC content, and a changed file is found

### Tests for User Story 2

- [ ] T014 [P] [US2] Tests in `tests/test_console.py` for `UBootClient.mmc_read` and `crc32`: numbers sent with `0x`; an error on `ERROR`, a missing result, or a reply for another block, count or address
- [ ] T015 [P] [US2] Tests in `tests/test_emmc.py` for the backup folder: every rule of `data-model.md` `Backup`; no MAC address in any file; modes `0600` and `0700`; ownership under `sudo`; damaged, short, missing and unrecorded files; invalid `backup.json`
- [ ] T016 [P] [US2] Tests in `tests/test_backup.py` for the action: default and named partitions; content equal to the box's; pieces of 16 MiB and a shorter last one; a checksum difference and a read `ERROR` fail and leave nothing recorded; resuming keeps verified partitions and repeats incomplete ones; a folder of another box, an existing unrecorded file and too little disk space are refused before reading; progress and the privacy warning (FR-003 to FR-010, FR-020)
- [ ] T017 [US2] Tests in `tests/test_backup.py` that `verify_backup` works without `--serial`, exits with 1 and names a damaged file, and that every other action still requires `--serial` or `--serial-over-telnet`
- [ ] T018 [US2] Change the storage guard in `tests/test_devices.py` to one allow-list per action, as in contracts/cli.md "Commands sent to the box". Existing actions keep their list, `backup` must not send `mmc write`, and `crc32` must have exactly two arguments (FR-009)
- [ ] T019 [US2] Run T014-T018, confirm that they fail for the expected reason, and record it in `specs/003-emmc-backup-burn/test-evidence.md`

### Implementation for User Story 2

- [ ] T020 [P] [US2] Add `mmc_read` and `crc32` to `hiburn/u_boot_client.py`
- [ ] T021 [US2] Add the backup folder to `hiburn/emmc.py`, enforcing `data-model.md` `Backup.version`, `Backup.device`, `Backup.box_id`, `Backup.capacity`, `Backup.layout`, `Backup.partitions.<name>.size`, `Backup.partitions.<name>.offset` and `Backup.partitions.<name>.sha256`
- [ ] T022 [US2] Add copying from eMMC to file in 16 MiB pieces to `hiburn/emmc.py`: read, checksum in memory, download, compare, append to `.part`; rename and record at the end (research R2, R3)
- [ ] T023 [US2] Add the `backup` and `verify_backup` actions to `hiburn/actions.py`
- [ ] T024 [US2] Register both in `hiburn_app.py`, and let an action declare that it needs no connection
- [ ] T025 [US2] Run `make test` and `make check-dist` (targets in `Makefile`); all pass
- [ ] T026 [US2] Document listing, backing up, the privacy warning and what a default backup leaves out in `README.md`
- [ ] T027 [US2] HARDWARE: Run H2 of `specs/003-emmc-backup-burn/quickstart.md` and record the result in `specs/003-emmc-backup-burn/research.md` (SC-002)
- [ ] T028 [US2] HARDWARE: Run H3 of `specs/003-emmc-backup-burn/quickstart.md`, copy the backup to a second place, and record the result and duration in `specs/003-emmc-backup-burn/research.md` (SC-003)

**Checkpoint**: Useful alone, and can be merged alone. **No task after this may write to the real eMMC
until T028 has passed.**

---

## Phase 5: User Story 3 - Burn an image to a partition (Priority: P2)

**Goal**: `burn` replaces one partition after all checks, and proves the result by reading it back

**Independent Test**: On the simulated box, only the chosen partition changes, and every refusal leaves the
eMMC unchanged

### Tests for User Story 3

- [ ] T029 [P] [US3] Tests in `tests/test_console.py` for `UBootClient.mmc_write` and `fill`: the line ending is sent only after a correct echo; a garbled echo sends Ctrl-C and never the line ending; an error on `ERROR`, a missing result, or another block or count (research R6)
- [ ] T030 [P] [US3] Tests in `tests/test_emmc.py` for image checks: empty, larger than the partition, larger than 960 MiB, not a multiple of 512 bytes, and every packed type in research R10 are refused; a raw image and an Android boot image are accepted
- [ ] T031 [P] [US3] Tests in `tests/test_burn.py` that each row of contracts/cli.md "Refusals before anything is written" exits with 1, gives its message and leaves the simulated eMMC unchanged, for every protected partition too (FR-012 to FR-014, SC-004)
- [ ] T032 [US3] Tests in `tests/test_burn.py` for success: the whole image is uploaded and checked before the first write; only the chosen blocks change; a smaller image leaves the rest and says so; the read-back area is filled first (FR-014 to FR-016); the Hibernate warning is shown (research R9)
- [ ] T033 [US3] Tests in `tests/test_burn.py` for failure after the first write: `ERROR`, no reply, a silent write failure, and Ctrl-C by the user all report damage, warn against restarting, and print a `restore` command that parses (FR-017, SC-006)
- [ ] T034 [US3] Extend the storage guard in `tests/test_devices.py` for `burn`: `mmc write` only inside the chosen partition, and never `mmc erase`, `mmc bootwrite`, `mmc write.ext4sp`, `saveenv`, `clear_bootf`, `nand` or `otp...`
- [ ] T035 [US3] Run T029-T034, confirm that they fail for the expected reason, and record it in `specs/003-emmc-backup-burn/test-evidence.md`

### Implementation for User Story 3

- [ ] T036 [P] [US3] Add `mmc_write` and `fill` to `hiburn/u_boot_client.py`
- [ ] T037 [US3] Add image checks to `hiburn/emmc.py`, enforcing `data-model.md` `Image.path` and `Image.size`
- [ ] T038 [US3] Add writing to `hiburn/emmc.py` following `data-model.md` "Burn states": upload and check all pieces, write, fill, read back, compare. Protected partitions are refused here as well as in the action
- [ ] T039 [US3] Add the `burn` action with `--confirm` and the risk in its help text to `hiburn/actions.py`, and register it in `hiburn_app.py`
- [ ] T040 [US3] Run `make test` (targets in `Makefile`); all pass

**Checkpoint**: Works on the simulated box. Not used on the real box before Story 4 is done

---

## Phase 6: User Story 4 - Restore from the backup (Priority: P2)

**Goal**: `restore` puts a partition back from a verified backup of the same box

**Independent Test**: On the simulated box, burn a changed image, restore, and compare with the original

### Tests for User Story 4

- [ ] T041 [P] [US4] Tests in `tests/test_burn.py`: restoring after a burn, and after a write that failed halfway, gives the original content; a damaged backup, another box's backup, a partition that isn't in it, a protected one and a missing `--confirm` are refused with nothing written; partitions above 960 MiB give the reason (FR-011, FR-018)
- [ ] T042 [US4] Extend the storage guard in `tests/test_devices.py` for `restore`, then run T041 and T042, confirm that they fail for the expected reason, and record it in `specs/003-emmc-backup-burn/test-evidence.md`

### Implementation for User Story 4

- [ ] T043 [US4] Add the `restore` action to `hiburn/actions.py`, using the writing code of T038, and register it in `hiburn_app.py`
- [ ] T044 [US4] Document burning, restoring, their risks and limits, and the commands never to run by hand (`otp...`) in `README.md`
- [ ] T045 [US4] Run `make test` and `make check-dist` (targets in `Makefile`); all pass
- [ ] T046 [US4] Run `/code-review` on the changes since T028, and fix what it confirms, with a failing test first in `tests/test_burn.py`
- [ ] T047 [US4] HARDWARE: Run H4 (refusals, nothing written) of `specs/003-emmc-backup-burn/quickstart.md` and record the result in `specs/003-emmc-backup-burn/research.md`
- [ ] T048 [US4] HARDWARE, **WRITES eMMC**: Run H5 of `specs/003-emmc-backup-burn/quickstart.md` with the unchanged `logobak`, and record the result and the real `mmc write` reply in `specs/003-emmc-backup-burn/research.md` (SC-005)
- [ ] T049 [US4] HARDWARE: Run H6 of `specs/003-emmc-backup-burn/quickstart.md`: Android starts normally. Record it in `specs/003-emmc-backup-burn/research.md`

**Checkpoint**: Burning and restoring are proven with content that doesn't change

---

## Phase 7: Polish & Cross-Cutting Concerns

- [ ] T050 [P] Note in `specs/002-hi3798mv100-support/spec.md` that FR-012 there now means "no action except `burn` and `restore`"
- [ ] T051 Decide with the user whether their image is supported, and only then run H7 of `specs/003-emmc-backup-burn/quickstart.md`. HARDWARE, **WRITES eMMC**
- [ ] T052 Prepare the pull request text from `specs/003-emmc-backup-burn/test-evidence.md` and `specs/003-emmc-backup-burn/research.md`, with the device-safety statement and the request for reviewer sign-off that Constitution I and the quality gates require

---

## Dependencies & Execution Order

```text
Setup -> Foundational -> US1 -> US2 -> [T028 passed] -> US3 -> US4 -> T047 -> T048 -> T049 -> T051
```

- **US1** needs only the simulated box. **US2** needs the layout from US1.
- **US3** needs the backups of US2, because burning without one is refused.
- **US4** needs the writing code of US3. On the real box, US3 and US4 are used only together.
- US3 and US4 can be *coded* before T027 and T028 have been run, but not used on the box.
- Within a story: tests, recorded failure, implementation, full test run, hardware.

### Parallel Opportunities

[P] tasks touch different files. Tasks that share a file are done one after the other:

- US1: T004, T005 and T006 together; then T009 beside T008
- US2: T014, T015 and T016 together, then T017; T020 beside T021
- US3: T029, T030 and T031 together, then T032 and T033; T036 beside T037

## Parallel Example: User Story 2

```text
T014 in tests/test_console.py | T015 in tests/test_emmc.py | T016 in tests/test_backup.py
```

## Implementation Strategy

1. **MVP**: Phases 1-3 (T001-T013). Listing partitions proves the map everything else relies on.
2. **First useful release**: Phase 4 (to T028). A verified backup, still without any way to write.
3. **Burn and restore**: Phases 5 and 6 together.
4. **The user's own image**: T051, last.

## Notes

- Commit tests before the implementation (`test(red): ...`, then `feat(green): ...`).
- Never weaken the storage guard to make a test pass.
