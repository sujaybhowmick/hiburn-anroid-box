---
description: "Task list for Hi3798MV100 set-top box support"
---

# Tasks: Hi3798MV100 Set-Top Box Support

**Input**: Design documents from `specs/002-hi3798mv100-support/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, quickstart.md

**Tests**: Required. Constitution Principle IV: write each test, run it, and see it fail for the
expected reason before implementing. Keep the failing output for the pull request.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on unfinished tasks)
- **[Story]**: The user story the task belongs to
- **HARDWARE**: Needs the box and a person to power cycle it; cannot be done by an agent alone

## Phase 1: Setup

**Purpose**: Clean starting point and safe test data

- [X] T001 Create and switch to branch `002-hi3798mv100-support` from the current `HEAD`, then run `make test` and confirm the existing suite passes
- [X] T002 Add `/box.log` and `/hiburn-debug.txt` to `.gitignore`, because raw captures contain the box's MAC address
- [X] T003 Create `tests/fixtures/hi3798mv100_boot.log` from `box.log`: keep the lines from power-on through `Starting kernel ...`, preserve the CRLF line endings, and replace the MAC with `00:00:00:00:00:00`. Confirm that no other MAC or serial number remains
- [X] T004 HARDWARE: Run the "before any code is written" capture in step H1 of `specs/002-hi3798mv100-support/quickstart.md`. Record in `specs/002-hi3798mv100-support/research.md` (R1, R2) whether `fastboot#` appeared or startup continued. Does not block T005-T017

---

## Phase 2: Foundational

**Purpose**: Test support used by every story

- [X] T005 Create `tests/fakes.py` with a `FakeConsole` offering the connection interface used by `hiburn/u_boot_client.py` (`readline`, `read`, `write`, `reset_input_buffer`, `timeout`) and a fake clock. It must replay scripted chunks, return partial lines on timeout, advance the clock instead of sleeping, record all writes with their times, and answer commands with scripted replies followed by a prompt

**Checkpoint**: Story work can begin

---

## Phase 3: User Story 1 - Reach the console and read variables (Priority: P1) 🎯 MVP

**Goal**: `printenv` works on the box, with or without a power cycle, and unknown prompts can be supplied

**Independent Test**: Replay the fixture up to the autoboot message, then a `fastboot# ` prompt; the variables are printed. Repeat on the real box (T017)

### Tests for User Story 1 (write first, must fail)

- [X] T006 [US1] In `tests/test_console.py`, test that `fetch_console` succeeds when the fixture, cut after `Press Ctrl+C to stop autoboot`, is followed by `fastboot# ` with no newline. Mark the prompt as constructed, not captured
- [X] T007 [US1] In `tests/test_console.py`, test prompt matching: split across reads; preceded by null bytes; followed by leftover input. Test that prompt-like text mid-line and `root@Hi3798MV100:/ # ` do not match
- [X] T008 [US1] In `tests/test_console.py`, test that Ctrl-C is sent at least every 50 ms while waiting, including during silence, and is not sent after the prompt is found
- [X] T009 [US1] In `tests/test_console.py`, test that several leftover prompts after repeated Ctrl-C are drained, so that `printenv` then returns exactly the variable lines
- [X] T010 [US1] In `tests/test_console.py`, test that `--prompt` accepts a new prompt, can be repeated, ignores surrounding spaces, rejects an empty value with exit status 2, and keeps the built-in prompts. Test that `--no-fetch` `printenv` works at `fastboot#` without `--device`
- [X] T011 [US1] In `tests/test_console.py`, add a regression test that a camera prompt (`hisilicon #`) is still reached and `printenv` output is unchanged. This may pass at once: it protects existing behaviour (FR-014) and is not a "Red" test

### Implementation for User Story 1

- [X] T012 [US1] Add `fastboot#` to `PROMPTS` in `hiburn/u_boot_client.py`
- [X] T013 [US1] Let `UBootClient` in `hiburn/u_boot_client.py` take extra prompts through both `create_with_serial` and `create_with_serial_over_telnet`, plus an injectable clock (default `time.monotonic`), implementing `data-model.md` `Console session.prompts`
- [X] T014 [US1] Rewrite `fetch_console` in `hiburn/u_boot_client.py` as the WAITING, DRAINING and READY states in `data-model.md`: short reads that keep Ctrl-C at most 50 ms apart, Ctrl-C after each read, partial lines joined, leading nulls dropped, match only at line start, and bounded draining. Restore `READ_TIMEOUT` afterwards. Store received lines in `startup_log` (`data-model.md` `Console session.startup_log`)
- [X] T015 [US1] Add `--prompt` to `hiburn_app.py` per `specs/002-hi3798mv100-support/contracts/cli.md` and pass its values to the client
- [X] T016 [US1] Run `make test` and confirm that T006-T011 and the existing suite pass
- [ ] T017 [US1] HARDWARE: Run the 10 power cycles in step H1 of `specs/002-hi3798mv100-support/quickstart.md` and record the results in `specs/002-hi3798mv100-support/research.md`. Replace the constructed prompt in the test with captured output. **Progress: 1 of 10 power cycles passed; captured prompt is in the test.** If startup is never interrupted, use the H1 fallback, finish Story 2, and stop before Story 3

**Checkpoint**: `printenv` works on the box. This is a usable release

---

## Phase 4: User Story 2 - Find out why the console was not reached (Priority: P2)

**Goal**: Every failed attempt ends in time, with a cause and a next step

**Independent Test**: Replay silence, an unknown prompt and a full startup; each ends in time with its own message

### Tests for User Story 2 (write first, must fail)

- [X] T018 [US2] In `tests/test_console.py`, test the three failures of `fetch_console`: silence gives "nothing received"; an unknown prompt gives the last 10 lines and mentions `--prompt`; the full fixture fails as soon as `Starting kernel` appears. The first two must end within 5 seconds of the limit on the fake clock
- [X] T019 [US2] In `tests/test_console.py`, test that `--no-fetch` fails within 5 seconds if no known prompt answers Ctrl-C, including when the Android shell prompt answers, and that no command is sent
- [X] T020 [US2] In `tests/test_console.py`, test at the command line: `--console-timeout` defaults to 60 and rejects 0 and negative values with status 2; a console failure prints to stderr with no traceback and exits with status 1

### Implementation for User Story 2

- [X] T021 [US2] Add a `HiburnError` exception to `hiburn/utils.py` for expected failures. In `hiburn_app.py`, catch it in `main`, print the message to stderr and exit with status 1
- [X] T022 [US2] Add the time limit and the FAILED transitions from `data-model.md` to `fetch_console` in `hiburn/u_boot_client.py`, with the messages required by `specs/002-hi3798mv100-support/contracts/cli.md`
- [X] T023 [US2] Add `check_console` to `hiburn/u_boot_client.py`: send Ctrl-C (not a newline: an empty line repeats the last command) and wait up to 5 seconds for a known prompt
- [X] T024 [US2] In `hiburn_app.py`, add `--console-timeout`, start the limit after `reset_power` returns, and call `check_console` when `--no-fetch` is given
- [X] T025 [US2] Run `make test` and confirm that all tests pass
- [ ] T026 [US2] HARDWARE: Run step H4.1 of `specs/002-hi3798mv100-support/quickstart.md` and record the result in `specs/002-hi3798mv100-support/research.md`

**Checkpoint**: HiBurn no longer hangs while waiting for the console

---

## Phase 5: User Story 3 - Network check and memory transfers (Priority: P3)

**Goal**: `ping`, `upload` and `download` work on the box, and unsafe writes are refused

**Independent Test**: Unsafe writes are refused with nothing sent; on the box, a 10 MB file survives a round trip

### Tests for User Story 3 (write first, must fail)

- [X] T027 [P] [US3] In `tests/test_devices.py`, test both profiles against the table in `data-model.md`, and test the config precedence: defaults, profile, `--config` file, command line
- [X] T028 [US3] In `tests/test_devices.py`, test the write check: accepted at both exact ends of the window; refused one byte outside either end; refused for overlapping ranges; not weakened by `--mem-*` options; not applied to `camera`
- [X] T029 [US3] In `tests/test_devices.py`, test that a refused `upload` writes nothing to the console and starts no TFTP server, and that `download` is allowed outside the write window
- [X] T030 [US3] In `tests/test_devices.py`, test that with `--device camera` and the fixture as startup log, `upload` and `boot` are refused with a message naming `--device hi3798mv100`, while `printenv`, `ping` and `download` are allowed
- [X] T031 [US3] In `tests/test_devices.py`, test that `download_sf` and `upload_y` are refused for `hi3798mv100`, and that an `Unknown command` reply raises an error naming the command

### Implementation for User Story 3

- [X] T032 [US3] Create `hiburn/devices.py` with the `camera` and `hi3798mv100` profiles, taking every value from `data-model.md`: `Device profile.config.mem.start_addr`, `Device profile.config.mem.linux_size`, `Device profile.config.mem.alignment`, `Device profile.config.mem.uboot_size`, `Device profile.config.linux_console`, `Device profile.write_window`, `Device profile.mtdparts`, `Device profile.has_spi_flash` and `Device profile.chip_pattern`
- [X] T033 [US3] Add to `hiburn/devices.py` a write check enforcing the rules for `data-model.md` `Device profile.write_window`, and a function that detects the box from startup log lines using `data-model.md` `Device profile.chip_pattern`
- [X] T034 [US3] Let `get_config_from_args` in `hiburn/config.py` apply profile values between the defaults and the `--config` file
- [X] T035 [US3] In `hiburn_app.py`, add `--device`, pass the profile to actions, and refuse `upload` and `boot` when the box is detected under `camera`. The help text must say to pass `--device` when using `--no-fetch`
- [X] T036 [US3] In `hiburn/actions.py`, check the range in `upload` before configuring the network, and refuse `download_sf` and `upload_y` where the profile does not support them
- [X] T037 [US3] In `hiburn/u_boot_client.py`, raise `HiburnError` when a command's reply contains `Unknown command`
- [X] T038 [US3] Run `make test` and confirm that all tests pass
- [X] T039 [US3] HARDWARE: Run step H2 of `specs/002-hi3798mv100-support/quickstart.md`. If free memory starts above `0x1000000`, correct `hiburn/devices.py`, `tests/test_devices.py` and `data-model.md` before T040
- [ ] T040 [US3] HARDWARE: **Progress: ping, upload and download work; 5 matches and H4.2 not confirmed.** Run steps H3 and H4.2 of `specs/002-hi3798mv100-support/quickstart.md` and record the results in `specs/002-hi3798mv100-support/research.md`

**Checkpoint**: Data can be moved safely to and from the box's memory

---

## Phase 6: User Story 4 - Boot a custom Linux from memory (Priority: P4)

**Goal**: `boot` uses settings suited to the box and refuses images that do not fit

**Independent Test**: The commands sent for a box boot contain no camera settings and all ranges are in the window; on the box, a compatible kernel starts

### Tests for User Story 4 (write first, must fail)

- [X] T041 [US4] In `tests/test_devices.py`, test that `boot` for `hi3798mv100` sends `bootargs` with `mem=536870912`, `console=ttyAMA0,115200` and no `mtdparts`, and places both images inside the window
- [X] T042 [US4] In `tests/test_devices.py`, test that `boot` sends nothing when images do not fit, when `--upload-addr` is outside the window, or when `--initrd-size` pushes the range out of it, with both TFTP and `--ymodem`
- [X] T043 [US4] In `tests/test_devices.py`, add a regression test fixing the exact `bootargs` that `boot` sends for `camera` today. Write it before T044 changes `boot`; it should pass at once (FR-014)

### Implementation for User Story 4

- [X] T044 [US4] In `boot` in `hiburn/actions.py`, take the flash layout from `data-model.md` `Device profile.mtdparts`, leaving it out when there is none, and check both ranges before the first command
- [X] T045 [US4] Run `make test` and confirm that all tests pass
- [ ] T046 [US4] HARDWARE: Run step H5 of `specs/002-hi3798mv100-support/quickstart.md` if compatible images are available, and record the result, or that it was not run, in `specs/002-hi3798mv100-support/research.md`

**Checkpoint**: All stories complete

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T047 [P] Add a test to `tests/test_devices.py` that runs every supported action against the fake console and asserts that no `saveenv`, `mmc`, `sf`, `nand` or `otp` command is sent for `hi3798mv100` (FR-012). It should pass at once: it is a safety guard
- [X] T048 [P] Update `README.md`: the supported box, `--device`, `--prompt`, `--console-timeout`, the actions-by-device table, a refreshed `--help` listing, and the `dialout` group as the way to avoid `sudo` for serial-only actions
- [X] T049 Run `make test` and `make check-dist`, and confirm that `tests/fakes.py` and the fixture are in the sdist
- [ ] T050 HARDWARE: Run step H6 of `specs/002-hi3798mv100-support/quickstart.md` and confirm that Android still starts (SC-004)
- [ ] T051 Prepare the pull request text: the device-safety statement (Principle I), failing-test evidence (Principle IV) and the hardware results from `specs/002-hi3798mv100-support/research.md`

---

## Phase 8: Findings of the consistency analysis

**Purpose**: Constitution Principles I and II, and the stuck `ping` seen on the box

- [X] T052 [P] Test in `tests/test_devices.py` that misaligned writes are refused for `hi3798mv100`, and that the address used by the box's own `bootcmd` is accepted (FR-009)
- [X] T053 [P] Test in `tests/test_transfer.py` that unconfirmed, short and refused transfers fail, that `boot` stops, and that an incomplete download isn't saved (FR-016)
- [X] T054 Test in `tests/test_transfer.py` that silent and endlessly retrying commands are stopped, and that a slow transfer with progress isn't (FR-017)
- [X] T055 Enforce `data-model.md` `Device profile.write_alignment` in `hiburn/devices.py`
- [X] T056 Check the size of each transfer in `hiburn/utils.py`, reading downloads only after the server has stopped
- [X] T057 Add time limits to `read_response` in `hiburn/u_boot_client.py`
- [X] T058 Record the unchecked camera writes in Complexity Tracking in `specs/002-hi3798mv100-support/plan.md`
- [ ] T059 HARDWARE: Repeat step H3 of `specs/002-hi3798mv100-support/quickstart.md`, because the transfer code changed after it passed. Counts towards T040

---

## Dependencies & Execution Order

```text
Setup (T001-T003) -> Foundational (T005) -> US1 -> US2 -> US3 -> US4 -> Polish
T004 (hardware) can run at any time after T002
```

- **US1** needs only Phase 2.
- **US2** extends the wait loop from US1 (T014).
- **US3** uses `HiburnError` (T021) and `startup_log` (T014).
- **US4** uses the profiles and write check from US3 (T032, T033).
- **Hardware gates**: T017 must succeed before T039. T039 must succeed before any upload (T040, T046).
  Code and automated tests for later stories can go ahead while a gate is pending.
- Within a story: tests, then implementation, then the full suite, then hardware.

## Parallel Opportunities

These are limited, because most tasks in a story share a file.

- T004 can run alongside T003 and T005.
- T027 can be written while US2 is in progress, since it uses a different test file.
- T047 and T048 can run together.

### Parallel Example: Polish

```text
Task: "T047 Add the no-persistent-write guard in tests/test_devices.py"
Task: "T048 Update README.md"
```

## Implementation Strategy

1. **MVP**: T001-T017. `printenv` works on the box. Stop and check on hardware.
2. **Add US2** (T018-T026): no more silent hangs. Useful for every board, even if this box cannot be interrupted.
3. **Add US3** (T027-T040), then **US4** (T041-T046): each can be released separately.
4. **Polish** (T047-T051) before the pull request.

Commit after each Red and each Green step, so that the history shows tests came first.
