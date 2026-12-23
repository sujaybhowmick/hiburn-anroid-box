# CLI Contract: eMMC actions

All need `--device hi3798mv100`. Errors go to stderr with exit code 1 and no traceback.

| Action | Options | Writes to eMMC |
|---|---|---|
| `partitions` | - | no |
| `backup` | `--dir DIR` (required), `--partition NAME` (repeatable) | no |
| `verify_backup` | `--dir DIR` (required). Doesn't connect to the box | no |
| `burn` | `--partition NAME`, `--image FILE`, `--backup DIR` (all required), `--confirm NAME` | **yes** |
| `restore` | `--partition NAME`, `--backup DIR` (both required), `--confirm NAME` | **yes** |

- `--confirm` must repeat the partition name. Without it, the action makes all its checks, prints what it
  would replace, writes nothing and exits with 1. A different name is refused.
- `burn` and `restore` state in `--help` that they permanently replace data, and that a wrong image or a
  power loss can stop the system from starting.

## Refusals before anything is written

| Situation | Message includes |
|---|---|
| Another device | the action and the device |
| Layout missing or invalid | what is wrong with it |
| Unknown partition | the known names |
| Protected partition | that no option allows it |
| No verified backup of the partition | the `backup` command to run |
| Backup from another box, or box not identifiable (`backup` too) | that they don't match |
| Image empty, too large, packed, or not a multiple of 512 bytes | the reason and the limit |
| Too little disk space (`backup`) | needed and free space |
| Backup file exists but isn't recorded | its name; it isn't overwritten |
| Checksum differs after upload | the piece that differs |
| Echo of the first `mmc write` differs | expected and received text |

## Failure after writing has started

The message names the partition, says that it is damaged, warns not to restart the box, and gives the full
`restore` command.

## Commands sent to the box

| Action | Allowed commands |
|---|---|
| `partitions` | `printenv`, `mmcinfo` |
| `backup` | the above, `setenv`, `mmc read`, `crc32`, `tftp` |
| `burn`, `restore` | the above, `mw.l`, `mmc write` |
| all others | unchanged from feature 002 |
