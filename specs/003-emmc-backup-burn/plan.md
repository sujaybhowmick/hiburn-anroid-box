# Implementation Plan: eMMC Backup and Image Burning for Hi3798MV100

**Branch**: `003-emmc-backup-burn` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## Summary

Add five actions: `partitions`, `backup`, `verify_backup`, `burn` and `restore`. Data moves in 16 MiB pieces
through the box's memory with the existing TFTP code, and every piece is compared by checksum. An image is
completely uploaded and checked before the first write, and read back afterwards.

## Technical Context

**Language/Version**: Python >= 3.14

**Primary Dependencies**: pyserial, tftpy (existing). Nothing new: `zlib`, `hashlib` and `json` are standard.

**Storage**: Files on the computer; the box's eMMC through its bootloader

**Testing**: pytest with a simulated box that has memory and an eMMC, and can fail on request

**Target Platform**: GNU/Linux; Hi3798MV100 with Fastboot 3.3.0

**Project Type**: CLI

**Performance Goals**: None fixed. Progress per piece; duration of a default backup measured in H3

**Constraints**: Only `burn` and `restore` may write to the eMMC; images up to 960 MiB

**Scale/Scope**: 22 partitions, 1.4 GB default backup

## Constitution Check

| Principle | Status | How |
|---|---|---|
| I. Device Safety | PASS | Separate actions, `--confirm NAME`, risk in help and README, validated ranges, protected partitions. The pull request needs explicit reviewer sign-off |
| II. CLI-First | PASS | No questions asked at run time; exit code 1 on every refusal and failure |
| III. Abstraction | PASS | New bootloader commands are `UBootClient` methods; actions use only those |
| IV. Test-First | PASS | Failing tests first; hardware procedure written before implementation |
| V. Simplicity | PASS | No new dependency; one new module |

**After design**: re-checked, still PASS. No deviations.

## Project Structure

### Documentation (this feature)

```text
specs/003-emmc-backup-burn/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/cli.md
├── checklists/requirements.md
└── tasks.md             # created by /speckit-tasks
```

### Source Code (repository root)

```text
hiburn/
├── emmc.py              # new: layout parsing, backup folder, image checks, piece-by-piece copying
├── u_boot_client.py     # mmc_info, mmc_read, mmc_write (echo checked first), crc32, fill
├── devices.py           # `emmc` part of the profile
└── actions.py           # the five actions
hiburn_app.py            # register them; let verify_backup run without a connection
tests/
├── fakes.py             # simulated box with memory and eMMC
├── test_emmc.py         # new: layout, backup and image checks
├── test_burn.py         # new: refusals, writing, failures, restoring
└── test_devices.py      # storage guard: one allow-list per action
README.md                # backup, burn, restore and their risks
```

**Structure Decision**: The existing flat package, plus one module for eMMC logic.

## Order of work

1. P1 and P2 on the box, because research R1, R2, R7 and R8 depend on them.
2. Stories 1 and 2, then H1-H3. This is useful alone and can be merged alone.
3. Stories 3 and 4 together, then H4-H7.
