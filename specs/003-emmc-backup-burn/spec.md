# Feature Specification: eMMC Backup and Image Burning for Hi3798MV100

**Feature Branch**: `003-emmc-backup-burn`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "start the separate burn image feature, backup first". Agreed scope: a feature separate from 002 that first backs up the eMMC, then burns chosen partitions, never the bootloader.

## Background

HiBurn currently changes only the box's temporary memory (RAM), so a power cycle undoes everything.
Users also want to install an image permanently. A bad permanent write can stop the installed system from
starting, so a verified backup has to exist before anything is written.

As long as the bootloader and its settings are intact, HiBurn can still reach the box and restore a
backup. Protecting those areas is what makes this feature recoverable.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See what is on the box (Priority: P1)

A developer lists the box's partitions with their names, positions, sizes, and whether each is included
in a backup by default and may be burned.

**Why this priority**: Backup and burning both depend on a correct partition map. It only reads.

**Independent Test**: Replay the box's recorded variables and compare the list with the known layout of
22 partitions. Repeat once on the real box.

**Acceptance Scenarios**:

1. **Given** a box at its bootloader prompt, **When** the user lists partitions, **Then** all 22 appear
   with their names, positions and sizes, and protected ones are marked.
2. **Given** a layout that is missing, malformed or larger than the storage, **When** the user lists
   partitions, **Then** HiBurn reports the problem, and refuses to back up or burn.

---

### User Story 2 - Back up the box (Priority: P1)

A developer saves the box's partitions to files on the computer, and knows that the files match what is
stored on the box.

**Why this priority**: The backup is the way back if burning goes wrong. It is also useful alone, and
only reads from the box.

**Independent Test**: Back up one small partition twice and confirm that the files are identical. Then
make a default backup and check it with the verification action, without the box.

**Acceptance Scenarios**:

1. **Given** the box at its prompt, **When** the user makes a backup without naming partitions, **Then**
   every partition except `userdata`, `cache` and `sdcard` is saved and verified.
2. **Given** partition names, **When** the user makes a backup, **Then** only those are saved.
3. **Given** a backup that was interrupted, **When** the user runs it again, **Then** partitions already
   saved and verified are kept, and incomplete ones are saved again.
4. **Given** too little free disk space, **When** the user starts a backup, **Then** HiBurn says how much
   is needed and stops before reading from the box.
5. **Given** a backup file that was changed or damaged, **When** the user verifies the backup, **Then**
   HiBurn names the file and exits with a failure status.

---

### User Story 3 - Burn an image to a partition (Priority: P2)

A developer permanently writes an image file to one named partition. HiBurn first checks everything it
can, shows exactly what will be replaced, and afterwards confirms that the box holds the image.

**Why this priority**: This is the goal of the feature, but it is safe only once Story 2 works.

**Independent Test**: On the real box, burn a partition's own unchanged backup back to it. The content is
identical before and after, so the test exercises writing with the least risk.

**Acceptance Scenarios**:

1. **Given** a verified backup of the partition from this box, **When** the user burns an image and
   confirms explicitly, **Then** it is written, read back and reported as matching.
2. **Given** no verified backup of that partition from this box, **When** the user tries to burn,
   **Then** HiBurn refuses and says how to make one.
3. **Given** a protected partition, **When** the user tries to burn it, **Then** HiBurn refuses, and no
   option overrides this.
4. **Given** an image larger than the partition, or an unsupported file type, **When** the user tries to
   burn it, **Then** HiBurn refuses before anything is written.
5. **Given** no explicit confirmation, **When** the user runs the burn action, **Then** HiBurn shows what
   it would do and writes nothing.
6. **Given** a write that fails or does not match when read back, **When** the action ends, **Then**
   HiBurn says that the partition is damaged, warns against restarting the box, gives the exact restore
   command, and exits with a failure status.

---

### User Story 4 - Restore from the backup (Priority: P2)

A developer whose system no longer starts puts a partition back from the backup.

**Why this priority**: A backup is only worth relying on if restoring it is proven to work. It must be
delivered together with Story 3.

**Independent Test**: Burn a harmless change to a non-essential partition, restore it from the backup,
and confirm that the partition matches the backup again.

**Acceptance Scenarios**:

1. **Given** a verified backup from this box, **When** the user restores a partition and confirms,
   **Then** its content matches the backup.
2. **Given** a backup from a different box, **When** the user tries to restore it, **Then** HiBurn
   refuses.
3. **Given** a system that no longer starts, but a working bootloader, **When** the user restores the
   affected partition, **Then** the original system starts.

### Edge Cases

- Power or the connection is lost while writing: the partition may be damaged. The next run MUST NOT
  assume that it is intact, and restoring MUST still work.
- The box reports a read error for part of a partition: the backup fails for it, and does not contain
  invented data.
- The box restarts between two steps and starts Android: HiBurn stops, and types nothing into its shell.
- A command is garbled on the serial line: a write command MUST be checked before the box runs it.
- The box holds a saved fast-start (Hibernate) state: burning `system`, `userdata`, `cache` or `kernel`
  could make it out of date. HiBurn warns about this until it is understood on the real box.
- The image is smaller than the partition: only the image's length is replaced; the user is told that the
  rest keeps its old content.
- The image is a compressed or packed update file rather than a raw partition image: it is refused.
- `sdcard` has no fixed size in the layout: its size comes from the storage size.
- Another file with the same name exists where a backup is to be saved: it is not overwritten.

## Requirements *(mandatory)*

### Functional Requirements

**Partitions**

- **FR-001**: HiBurn MUST list the box's partitions from the layout the box itself reports, and MUST NOT
  rely on a built-in copy of it.
- **FR-002**: HiBurn MUST refuse to back up or burn if the layout is missing, malformed, overlapping or
  larger than the storage.

**Backup**

- **FR-003**: Users MUST be able to back up all default partitions, or chosen ones, to a folder.
- **FR-004**: `userdata`, `cache` and `sdcard` MUST be left out unless the user names them.
- **FR-005**: Each saved partition MUST be compared with the box's content by checksum before it counts
  as verified.
- **FR-006**: A backup MUST record each partition's name, position, size and checksum, and which box it
  came from.
- **FR-007**: Users MUST be able to verify a backup later without the box.
- **FR-008**: An interrupted backup MUST be resumable, and MUST never present incomplete data as good.
- **FR-009**: Backing up MUST NOT write to the box's eMMC.
- **FR-010**: HiBurn MUST warn that a backup holds data that identifies the box and may include personal
  data, and MUST make its files readable by their owner only.

**Burn and restore**

- **FR-011**: Burning and restoring MUST each be a separate action. Each MUST need an explicit
  confirmation option on every run, and describe the risk in its help text and in the README.
- **FR-012**: `fastboot`, `bootargs`, `deviceinfo` and `private` MUST never be written, by any action or
  option.
- **FR-013**: HiBurn MUST refuse to burn a partition without a verified backup of it from the same box.
- **FR-014**: Before the first write, HiBurn MUST check that the file is a raw image, that it fits the
  partition, and that it arrived in the box's memory intact.
- **FR-015**: Writes MUST stay within the chosen partition.
- **FR-016**: After writing, HiBurn MUST read the data back from the eMMC and compare it with the image.
- **FR-017**: If writing or the comparison fails, HiBurn MUST report the partition as damaged and give
  the exact command that restores it.
- **FR-018**: Restoring MUST accept only a verified backup from the same box, and MUST be checked in the
  same way as burning.

**General**

- **FR-019**: These actions MUST be available only with `--device hi3798mv100`. All other actions and
  devices MUST remain unable to write to permanent storage.
- **FR-020**: HiBurn MUST show progress, and the expected amount of data, for long operations.

### Key Entities

- **Partition**: A named area of the eMMC with a position, size, whether it is backed up by default, and
  whether it is protected.
- **Backup**: A folder with one file per partition and a record of checksums, layout and source box.
- **Box identity**: What tells one box from another, so that a backup is not restored to the wrong one.
- **Image**: A raw file whose bytes are written unchanged from the start of a partition.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the real box, all 22 partitions are listed with the correct position and size.
- **SC-002**: Two backups of the same unchanged partition are identical in 5 out of 5 tries.
- **SC-003**: A default backup (about 1.4 GB) finishes in one unattended run, and passes verification.
- **SC-004**: In automated tests, 100% of attempts to write to a protected partition, outside the chosen
  partition, without confirmation or without a verified backup are refused with nothing written.
- **SC-005**: On the real box, burning a partition's own backup and restoring it both match in 3 out of 3
  tries, and Android still starts.
- **SC-006**: Every failed write ends with a message that names the partition and the restore command.

## Assumptions

- An image must fit in the box's free memory (960 MiB) so that it can be checked completely before the
  first write. `userdata` and `sdcard` are larger: they can be backed up, but a full copy of them can't be
  restored by this feature.
- Images are raw partition images, such as the files a backup creates. Update packages, Android sparse
  images and whole-storage images are out of scope.
- The target is the same box model as in feature 002: Hi3798MV100, 8 GB eMMC, Fastboot 3.3.0.
- **Out of scope**: writing the bootloader, its settings or identity data; changing the partition layout;
  other devices; and bypassing signature checks. An image that the box refuses to start for that reason
  can be undone by restoring.
- Feature 002 is a prerequisite. Its rule that no action writes to the eMMC (002 FR-012) changes to "no
  action except burn and restore", and its safety test must be adapted without weakening it.
- The power supply is reliable while writing. HiBurn cannot protect against power loss.

### Dependencies: facts to confirm on the box

Confirmed on the box on 2026-12-23:

1. The bootloader has commands to read and write the eMMC by block.
2. It can calculate a CRC32 checksum of its memory.
3. Its variables include the partition layout, and an address that identifies the box.

Still to confirm, without writing to the eMMC:

4. The network transfer speed, to estimate how long a backup takes. Reading the eMMC itself is fast:
   88 MB/s, or about 17 seconds for a default backup.
5. Whether the box holds a saved "Hibernate" fast-start state, which could be out of step with a changed
   `system` partition.

### Hardware verification procedure

Do these in order, and stop at the first failure:

1. List partitions, and compare with the known layout (SC-001).
2. Back up `logobak` 5 times, and compare the files (SC-002).
3. Make a default backup and verify it (SC-003). **No write is allowed before this passes.** Copy the
   backup to a second place.
4. Burn the unchanged backup of `logobak` to `logobak`, 3 times, and restore it 3 times (SC-005).
5. Power cycle without HiBurn. Expected: Android starts normally.
6. Only then burn a different image.
