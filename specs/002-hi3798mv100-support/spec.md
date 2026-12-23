# Feature Specification: Hi3798MV100 Set-Top Box Support

**Feature Branch**: `002-hi3798mv100-support` (proposed; not created by this command)

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "make the script work for Chip: Hi3798MV100, a set-top box chip, with 1 GB RAM and 8 GB eMMC; Firmware: HiSTBAndroidV600R001..., HiSilicon's Android set-top box SDK; Bootloader: Fastboot 3.3.0, HiSilicon's U-Boot variant"

## Background

HiBurn was built for HiSilicon IP cameras. On a Hi3798MV100 box it receives the boot log clearly but
never reports that it has the bootloader console, and it waits forever without saying why. A later
log from the box shows that Ctrl+C is the key that stops startup and that the wiring works in both
directions. The console prompt itself has not yet been seen on this box.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Reach the bootloader console and read its variables (Priority: P1)

A developer with a Hi3798MV100 box on a serial adapter runs HiBurn's `printenv` action, power cycles
the box when asked, and sees the bootloader's environment variables.

**Why this priority**: Every other action depends on reaching the console, and this is where HiBurn
currently gets stuck. It is useful alone and changes nothing on the box.

**Independent Test**: Replay a recorded Hi3798MV100 startup log ending in its console prompt and
confirm that the variables are printed. Repeat once on the real box.

**Acceptance Scenarios**:

1. **Given** a powered-off box, **When** the user runs `printenv` and powers it on, **Then** HiBurn
   stops the normal startup, prints the variables and exits successfully.
2. **Given** a box already at its console prompt, **When** the user runs `printenv` with the existing
   option to skip the power cycle, **Then** the variables are printed without a restart.
3. **Given** a bootloader whose prompt HiBurn does not know, **When** the user supplies the prompt as
   an option, **Then** HiBurn recognises it without any change to its source.

---

### User Story 2 - Find out why the console was not reached (Priority: P2)

When HiBurn cannot reach the console, it stops after a limited wait and tells the developer what it
saw, so they can tell a wiring fault from an unknown prompt or a missed startup interruption.

**Why this priority**: The endless silent wait is what the user hit. A clear failure also makes it
practical to support boards that have not been tried before.

**Independent Test**: Replay a silent connection, a log that continues into the operating system, and
a log ending at an unknown prompt. Each ends within the time limit with a fitting message.

**Acceptance Scenarios**:

1. **Given** no data arrives, **When** the time limit passes, **Then** HiBurn reports that nothing was
   received, suggests checking power and wiring, and exits with a failure status.
2. **Given** data arrives but no known prompt appears, **When** the time limit passes, **Then** HiBurn
   shows the last lines received, explains how to supply a prompt, and exits with a failure status.

---

### User Story 3 - Check the network and transfer data to and from memory (Priority: P3)

A developer selects the Hi3798MV100 device, checks the network link, and copies data to or from the
box's memory using values that suit this box rather than a camera.

**Why this priority**: Transfers are HiBurn's main purpose, but need Story 1 and a confirmed memory
layout first.

**Independent Test**: On the real box, run the network check, upload a file to a safe address,
download it again and confirm that the two files are identical.

**Acceptance Scenarios**:

1. **Given** a network connection, **When** the user runs the network check, **Then** HiBurn reports
   whether the box can reach the host.
2. **Given** a valid address, **When** the user uploads a file and downloads the same range, **Then**
   the contents are identical.
3. **Given** a range outside the box's memory or overlapping the running bootloader, **When** the user
   requests an upload, **Then** HiBurn refuses before sending anything to memory.

---

### User Story 4 - Boot a custom Linux from memory (Priority: P4)

A developer supplies a kernel and root filesystem built for Hi3798MV100 and boots them from memory,
leaving the installed Android system untouched.

**Why this priority**: It completes the existing workflow, but relies on all earlier stories and on
the user having compatible images.

**Independent Test**: Boot known-compatible images on the real box, see kernel output on the serial
console, then power cycle and confirm that Android still starts.

**Acceptance Scenarios**:

1. **Given** compatible images and the Hi3798MV100 device selected, **When** the user runs `boot`,
   **Then** the kernel starts with settings suited to this box and no camera-specific flash layout.
2. **Given** a box booted this way, **When** it is power cycled, **Then** the original system starts.
3. **Given** images that do not fit in the available memory, **When** the user runs `boot`, **Then**
   HiBurn refuses before uploading anything.

### Edge Cases

- Null or unreadable bytes at power-on must not be mistaken for a prompt or stop the attempt.
- A command may print retry messages forever; that MUST NOT count as progress.
- The prompt may arrive without a line ending, or with leftover input after it.
- Text resembling a prompt in the middle of a startup line must not count as the prompt.
- If startup interruption is disabled on the box, HiBurn must fail clearly, not try to bypass it.
- If the bootloader lacks a command that an action needs, HiBurn must report this, not claim success.
- If camera serial-flash reading (`download_sf`) is requested for this eMMC-only box, HiBurn must
  explain that it does not apply.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: HiBurn MUST recognise the console prompt of the Hi3798MV100 Fastboot 3.3.0 bootloader.
- **FR-002**: HiBurn MUST interrupt this box's normal startup using the input its bootloader accepts,
  when the bootloader permits interruption.
- **FR-003**: Users MUST be able to supply a console prompt as an option.
- **FR-004**: Waiting for the console MUST end after a time limit, 60 seconds by default, that the
  user can change.
- **FR-005**: On timeout, HiBurn MUST distinguish "nothing received" from "data received but no known
  prompt", show the last lines received in the second case, and exit with a failure status.
- **FR-006**: Users MUST be able to select Hi3798MV100 as the target device, which supplies defaults
  for memory, console and boot settings. Each default MUST remain individually overridable.
- **FR-007**: `printenv` MUST work on this box without selecting a device.
- **FR-008**: The network check, memory upload and memory download MUST work on this box.
- **FR-009**: With Hi3798MV100 selected, HiBurn MUST refuse memory writes that fall outside the box's
  memory, overlap the running bootloader or start at a misaligned address, before sending any data.
- **FR-010**: If HiBurn sees a Hi3798MV100 startup log while camera defaults are in effect, it MUST
  refuse `upload` and `boot` and tell the user how to select the right device.
- **FR-011**: `boot` MUST support user-supplied kernel and root filesystem images on this box, without
  passing camera-specific flash settings to the kernel.
- **FR-012**: No action in this feature may write to or erase the eMMC, including saving bootloader
  variables permanently.
- **FR-013**: `download_sf` MUST be refused with an explanation when Hi3798MV100 is selected.
- **FR-014**: Existing camera commands and defaults MUST keep working unchanged, apart from the new
  time limit.
- **FR-015**: The help text and README MUST cover the supported box, the new options and their
  defaults, and which actions apply to it.
- **FR-016**: A transfer MUST be reported as failed, with a failure status, unless the whole file is
  confirmed to have arrived. An incomplete download MUST NOT be saved, and `boot` MUST stop.
- **FR-017**: No bootloader command may be waited for indefinitely: ordinary commands end after 60
  seconds, and transfers after 60 seconds without progress.

### Key Entities

- **Device profile**: A named target with its memory range, reserved bootloader area, kernel console
  and boot settings. Cameras remain the default.
- **Console prompt**: The text showing that the bootloader is ready for a command; built in or
  supplied by the user.
- **Startup log**: The box's output from power-on, used to identify the chip and explain failures.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the real box, `printenv` succeeds in 10 out of 10 power cycles, within 30 seconds of
  power being applied.
- **SC-002**: Every failed attempt to reach the console ends within 5 seconds of the time limit and
  gives a cause and a next step.
- **SC-003**: A 10 MB file uploaded to the box and downloaded again is identical in 5 out of 5 tries.
- **SC-004**: After all supported actions have been tried, the original Android system still starts
  following a power cycle.
- **SC-005**: All existing automated checks still pass, and existing camera commands need no changes.

## Assumptions

- "Work" means HiBurn's existing serial-console and memory-based actions. The stories are ordered so
  that Story 1 can be delivered alone.
- **Out of scope**: writing to eMMC, reading or backing up eMMC, flashing Android images, supplying
  kernel or root filesystem images, and bypassing locked or secured startup.
- Other Hi3798 variants and Fastboot versions may work but are not verified here.
- 115200 baud is correct for this box, as shown by the readable log.
- The user has the box, a serial adapter and a network cable for the hardware checks.

### Dependencies: facts to confirm on the box

Research during planning found expected values for all of these (see [research.md](./research.md)):

1. **Console prompt, and that Ctrl+C is accepted in time** (blocks completion of Story 1).
2. **Start of free memory** (must be confirmed before the first upload in Stories 3 and 4).
3. **Network and transfer commands** (blocks completion of Stories 3 and 4).

If startup cannot be interrupted on this box, Stories 1, 3 and 4 are not achievable over serial and
only Story 2 and the user-supplied prompt remain deliverable.

### Hardware verification procedure

Device: Hi3798MV100, 1 GB RAM, 8 GB eMMC, Fastboot 3.3.0. Record results in the pull request.

1. Run `printenv` through 10 power cycles. Expected: variables printed every time (SC-001).
2. Disconnect the adapter's receive wire and run `printenv`. Expected: "nothing received" failure.
3. Run the network check, then upload and download a 10 MB file 5 times. Expected: identical files.
4. Boot compatible images, if available. Expected: kernel output on the serial console.
5. Power cycle without HiBurn. Expected: Android starts normally.
