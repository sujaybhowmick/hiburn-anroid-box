# Research: eMMC Backup and Image Burning

Sources: the box's `help`, `help mmc` and `help crc32` output (2026-12-23), the startup log from feature
002, and the public SDK source (`common/cmd_mmc.c`, `common/cmd_mem.c`, `net/tftp.c`). The box may run a
slightly different build, so facts marked *source only* are confirmed by quickstart steps that only read.

## R1. eMMC commands

- **Decision**: `mmc read 0 <addr> <block> <count>` and `mmc write 0 <addr> <block> <count>`.
- **Facts**: Both exist on the box. A block is 512 bytes: the startup log reads the kernel at block
  307200, which is exactly the 150 MiB where the layout puts it. *Source only*: address, block and count
  are parsed as **hexadecimal**, with or without `0x`, but printed in **decimal**. The reply ends with
  `<n> blocks read: OK` or `<n> blocks written: OK`, or `ERROR` if fewer blocks were processed.
- **Consequence**: Always send `0x`. Success needs `OK` and the block and count that were requested. A
  missing reply is a failure.
- **Rejected**: `write.ext4sp` (Android sparse images, out of scope), `erase` (not needed), `bootwrite`
  (writes the boot areas), `nand`, `usb`.

## R2. Checksums

- **Decision**: `crc32 <addr> <size>` for every piece in memory, compared with `zlib.crc32`. The backup
  record also holds a SHA-256 of each file.
- **Facts**: The command exists on the box. *Source only*: it is the standard CRC32, takes hexadecimal
  numbers and prints `CRC32 for <start> ... <end> ==> <crc>`. The optional third argument writes to
  memory and is never used.
- **Rationale**: CRC32 finds accidental damage, which is the risk here. SHA-256 covers later storage.

## R3. Piece size

- **Decision**: 16 MiB for every transfer, read and write.
- **Rationale**: TFTP counts blocks with 16 bits. With the smallest block size (512 bytes) the count wraps
  at 32 MiB, and both ends would have to handle that identically. 10 MB transfers matched 5 of 5 times in
  feature 002. A default backup (1424 MiB) is 100 pieces, because every partition
  ends with its own shorter one, which also gives natural progress steps.
- **Rejected**: Whole partitions in one transfer (untested, wraps, a failure repeats everything).

## R4. Upload the whole image before the first write

- **Decision**: Send all pieces to consecutive addresses, check every checksum, then write.
- **Rationale**: After the first write starts, nothing depends on the network, so the time in which a
  partition is incomplete is as short as possible.
- **Consequence**: The largest image is the safe memory window (976 MiB) minus one 16 MiB piece for
  reading back: 960 MiB. Only `userdata` (1024 MiB) and `sdcard` are larger.
- **Rejected**: Alternating upload and write (a cable fault would leave a half-written partition).

## R5. Reading back

- **Decision**: After writing, fill the separate 16 MiB area with a pattern (`mw.l`), read each piece from
  the eMMC into it, and compare checksums.
- **Rationale**: Reading into the image's own area would pass even if the read did nothing.

## R6. Check a write command before it runs

- **Decision**: For `mmc write`, send the text without the line ending, compare the echo, then send the
  line ending. On a mismatch send Ctrl-C and stop.
- **Rationale**: `UBootClient.write_command` compares the echo only after the command has been sent, and a
  garbled digit could address another partition. Other commands are harmless and stay as they are.

## R7. Partition layout

- **Decision**: Read `blkdevparts=mmcblk0:...` from the box's variables, and the capacity from `mmcinfo 0`.
- **Facts**: The startup log shows 22 partitions: fixed ones up to 3048 MiB, then `sdcard`. The box
  reports 7.28 GiB in total.
- **Confirmed on the box (P1, 2026-12-23)**: the user reported that `printenv` shows `blkdevparts=`. Its
  exact value is first compared with the known layout in H1.

## R8. Box identity

- **Decision**: SHA-256 of the `ethaddr` variable. Only the hash is recorded.
- **Confirmed on the box (P1, 2026-12-23)**: the user reported that `ethaddr` exists. On a box without it,
  HiBurn refuses to back up, burn or restore: such a backup could never be restored.
- **Rejected**: `mmcinfo` output (the source prints maker and model, not a serial number).

## R9. Hibernate (fast start)

- **Facts**: The startup log prints Hibernate addresses matching `qbflag` and `qbdata`, then starts Android
  normally. The bootloader has `hibernate` and `clear_bootf`.
- **Risk**: A saved state restored over a changed `system` could damage data or fail to start.
- **Decision**: Warn, and include both partitions in the default backup. `clear_bootf` is not used: it
  probably writes to the eMMC and isn't understood yet.

## R10. Image types

- **Decision**: Refuse files that start like an Android sparse image, zip, gzip, xz, bzip2 or lz4, and
  files that are empty or not a multiple of 512 bytes. Accept everything else.
- **Limit**: HiBurn can't tell whether a raw image is the *right* one for a partition.

## Output of the real box (P2, 2026-12-23)

The simulated box in the tests must reply in exactly this form. It confirms the *source only* facts of R1
(for `mmc read`) and R2: `0x19000` was printed as 102400 and `0x8000` as 32768. The form of the
`mmc write` reply is still *source only*; H5 is the first time it is seen.

```text
fastboot# mmcinfo 0
Device: himci v200
Manufacturer ID: 15
OEM: 100
Name: 8GTF4 
Tran Speed: 52000000
Rd Block Len: 512
MMC version 4.0
High Capacity: Yes
Capacity: 7818182656
Bus Width: 8-bit
fastboot# mmc read 0 0x2000000 0x19000 0x8000

MMC read: dev # 0, block # 102400, count 32768 ... 32768 blocks read: OK

88288745 Bytes/s
fastboot# crc32 0x2000000 0x1000000
CRC32 for 02000000 ... 02ffffff ==> 86175ebf
```

The capacity is exactly 7456 MiB, so `sdcard` is 4408 MiB.

## Hardware results

**H1, 2026-12-23: passed (SC-001, T013).** The user ran `partitions` on the box. All 22 partitions have the
expected names, positions and sizes, identical to the layout in the startup log and in the tests.

## Commands that must never be sent

`otp_burntoecurechipset`, `otpwrite` and `otp_setstbprivdata` change the chip **permanently**, and no backup
can undo that. `saveenv`, `mmc erase`, `mmc bootwrite`, `mmc write.ext4sp`, `nand` and `clear_bootf` change
storage. The allow-list test refuses all of them.
