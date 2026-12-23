# Data Model: eMMC Backup and Image Burning

## Device profile (extends feature 002)

| Field | `camera` | `hi3798mv100` |
|---|---|---|
| `emmc` | none: the new actions are refused | see below |
| `emmc.protected` | - | `fastboot`, `bootargs`, `deviceinfo`, `private` |
| `emmc.not_in_default_backup` | - | `userdata`, `cache`, `sdcard` |

## Partition

| Field | Rule |
|---|---|
| `name` | unique, only letters, digits and `_` (it becomes a file name) |
| `offset`, `size` | bytes; multiples of 512; `size` > 0 |
| `protected`, `in_default_backup` | from the device profile |

Layout rules: partitions follow each other without overlap; only the last may have no size, and it gets
the rest of the storage; the end is not past the storage capacity; every `emmc.protected` name exists.

## Backup

A folder with `<partition>.img` files and `backup.json`:

| Field | Rule |
|---|---|
| `version` | 1; others are refused |
| `device` | `hi3798mv100` |
| `box_id` | SHA-256 of the box's `ethaddr`; the address itself is never stored |
| `capacity`, `layout` | as reported by the box |
| `partitions.<name>.size`, `.offset` | equal to the layout |
| `partitions.<name>.sha256` | of the whole file |

- Files are readable by their owner only. Under `sudo` they are given to the user who ran it.
- Data goes to `<partition>.img.part`. It is renamed, and only then recorded, once every piece matches.
- A partition is *verified* if it is recorded and its file has the recorded size and SHA-256.

## Image

`path`; `size` > 0, a multiple of 512, at most the partition's size and at most 960 MiB; not a packed type
(research R10).

## Burn states

```text
checked -> uploaded -> writing -> written -> matched (exit 0)
   |          |           |          |
   +----------+           +----------+--> damaged (exit 1, restore command shown)
   |
   +--> refused or failed, nothing written (exit 1)
```

Any error from the first `mmc write` on, including Ctrl-C from the user, ends in *damaged*.
