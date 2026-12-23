# Implementation Plan: Hi3798MV100 Set-Top Box Support

**Branch**: `002-hi3798mv100-support` (proposed; work is currently on `venv-fix`) | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Summary

Make HiBurn reach the bootloader console on a Hi3798MV100 box, fail clearly when it cannot, and use
safe memory and boot settings for it. The box's log and the public SDK source give the key facts:

- The prompt is expected to be `fastboot#`, which HiBurn does not know.
- Ctrl-C is the right key, but the window may be very short, so it must be sent more often.
- RAM starts at 0, not `0x80000000`, so camera defaults must not be used for writes.

The change adds one small module (`devices.py`), three options (`--device`, `--prompt`,
`--console-timeout`), and a rewritten console-wait loop. See [research.md](./research.md).

## Technical Context

**Language/Version**: Python >=3.14

**Primary Dependencies**: pyserial, tftpy, standard-telnetlib (all existing; none added)

**Storage**: N/A

**Testing**: pytest with a fake serial connection and a sanitised startup log; manual hardware checks

**Target Platform**: GNU/Linux host; Hi3798MV100 box with Fastboot 3.3.0

**Project Type**: CLI tool, single project

**Performance Goals**: Ctrl-C at least every 50 ms while waiting; console within 30 seconds of power-on

**Constraints**: No eMMC writes; camera behaviour unchanged; tests must not wait in real time (use an
injectable clock)

**Scale/Scope**: One new device profile; about four source files

No unknowns block the design. Four facts await hardware confirmation (research.md, last section).

## Constitution Check

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Device Safety First | PASS | RAM only. Writes on the box are checked against a safe window first. Camera writes stay unchecked: see Complexity Tracking |
| II. CLI-First Automation | PASS | Everything is an option; errors go to stderr with a non-zero status |
| III. Transport Abstraction | PASS | Console logic stays in `UBootClient` and works for serial and telnet |
| IV. Test-First | PASS | Tests come first in each story; hardware steps are already written in quickstart.md |
| V. Simplicity | PASS | No new dependencies; profiles are plain dictionaries |

**After design**: re-checked, PASS with one recorded deviation (Complexity Tracking).

## Project Structure

### Documentation (this feature)

```text
specs/002-hi3798mv100-support/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/cli.md
├── checklists/requirements.md
└── tasks.md             # created by /speckit-tasks
```

### Source Code (repository root)

```text
hiburn/
├── devices.py           # NEW: profiles, write-window check, chip detection
├── u_boot_client.py     # prompt, console wait, --no-fetch check, "Unknown command" errors
├── actions.py           # window checks, mtdparts from profile, download_sf refusal
└── config.py            # apply profile values between defaults and the config file
hiburn_app.py            # new options, device mismatch check, clean error exit
tests/
├── fixtures/hi3798mv100_boot.log   # NEW: sanitised log, bootloader part only
├── test_console.py                 # NEW: Stories 1 and 2
└── test_devices.py                 # NEW: Stories 3 and 4
README.md                # supported box, new options, which actions apply
```

**Structure Decision**: Keep the flat layout. Only device facts get a new module.

## Implementation Approach

1. **Story 1**: fixture and failing tests, then `fastboot#`, `--prompt` and the new wait loop.
   Test split prompts, null bytes, prompt-like text mid-line, the Android shell prompt, and leftover
   prompts after repeated Ctrl-C. Run H1 before moving on.
2. **Story 2**: time limit, the three failure causes, the `--no-fetch` check and clean exits.
3. **Story 3**: `--device`, config precedence, window checks, mismatch refusal, `download_sf` refusal
   and `Unknown command` errors. Run H2 before H3.
4. **Story 4**: `mtdparts` from the profile and range checks in `boot`. Assert that the camera's boot
   arguments stay exactly the same.
5. **Docs**: README and help text.

**Fixture rule**: remove the MAC and everything after `Starting kernel`. The `fastboot#` ending is
constructed, not captured; mark it so until H1 supplies a real one. Do not commit `box.log`.

## Risks

| Risk | Response |
|------|----------|
| `bootdelay=0` makes the Ctrl-C window tiny | Send every 50 ms from power-on; measure in H1 |
| Interruption is disabled in this firmware | Stop after Story 2 and `--prompt`; use the H1 fallback to learn why |
| Memory facts come from a related SDK | H2 must pass before the first upload |
| Secure Boot rejects custom kernels | Story 4 is last and independent of the others |

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Principle I: writes to `camera` devices are not validated | `camera` stands for many boards whose RAM size and bootloader location are unknown, and existing commands must keep working (FR-014) | One window for all cameras would refuse valid addresses on some boards and allow unsafe ones on others. It needs a profile per board |
